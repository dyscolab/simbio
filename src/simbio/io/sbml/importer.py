import keyword
import math
import warnings
from dataclasses import replace
from functools import reduce, singledispatchmethod
from operator import add, mul
from os import PathLike
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import TypeVar
from itertools import chain

import libsbml
import pint
from poincare.compile import depends_on_at_least_one_variable_or_time
from symbolite import Real, substitute
from symbolite.abstract import Boolean
from symbolite.core.call import Call
from symbolite.core.symbolite_object import get_symbolite_info
from symbolite.core.value import Name, ValueInfo
from symbolite.ops.traversal import KEEP, transform

from ... import (
    System,
    Constant,
    Event,
    Independent,
    Parameter,
    RateLaw,
    Reactant,
    initial,
)
from ... import Variable as Species # TODO: handle propperly
from ..mathML.symbol import MathMLSpecialSymbol, MathMLSymbol, rate_of
from . import from_libsbml, types
from .mass_action import to_mass_action
from ..substitute_by_name import substitute_by_name

T = TypeVar("T")

# SBML packages that can be ignored. Any other package raises.
# libsbml reports l3v2extendedmath for every L3V2 model. Its operators are
# checked one by one when converting the math.
_IGNORED_PACKAGES = {"layout", "render", "l3v2extendedmath"}


def _get_packages(document: libsbml.SBMLDocument) -> tuple[set[str], set[str]]:
    """Names of the SBML packages used by a document, and of those safe to ignore.

    Other XML namespaces, such as those of annotations and notes, are not packages.
    Packages that libsbml does not implement are safe to ignore if the document marks
    them as not required, which means that they do not change the core math.
    """
    known = {
        document.getPlugin(i).getPackageName() for i in range(document.getNumPlugins())
    }
    # Packages that libsbml does not implement have no plugin, only a URI:
    # http://www.sbml.org/sbml/level3/version1/<name>/version1
    unknown = {True: set(), False: set()}
    for i in range(document.getNumUnknownPackages()):
        uri = document.getUnknownPackageURI(i)
        unknown[document.getPackageRequired(uri)].add(uri.split("/")[-2])
    return known | unknown[True], unknown[False]


def nan_to_none(x):
    if x is None or math.isnan(x):
        return None
    else:
        return x


class DynamicSystem:
    def __init__(
        self,
        *,
        name_mapper: Callable[[str], str] = lambda x: x,
        reserved: Iterable[str] = (),
    ):
        self.name_mapping: dict[str, str] = {}
        self.name_mapper = name_mapper
        self.reserved = set(reserved)
        self.namespace = System.__prepare__(None, ())
        self._annotations = self.namespace.setdefault("__annotations__", {})

    def build(self, name: str):
        return type(name, (System,), self.namespace)

    def add(self, name: str, value, *, init: bool = True):
        new_name = self.name_mapper(name)
        # A renamed identifier (e.g. a keyword) must not clash with another one.
        if new_name != name:
            taken = self.reserved | set(self.name_mapping.values())
            while new_name in taken:
                new_name += "_"
        self.name_mapping[name] = new_name
        self.namespace[new_name] = value
        if init:
            self._annotations[new_name] = type(value)

    def pop(self, name: str):
        new_name = self.name_mapping.pop(name)
        self._annotations.pop(new_name, None)
        return self.namespace.pop(new_name)

    def __getattr__(self, name):
        try:
            new_name = self.name_mapping[name]
            return self.namespace[new_name]
        except KeyError as e:
            raise AttributeError(*e.args)


def load(
    file: PathLike,
    *,
    name: str | None = None,
    identity_mapper: Callable[[str], str] = lambda x: x,
    split_reversible: bool = True,
    constant_species_as_parameters: bool = False,
):
    """Import an SBML file as a System. See `loads` for the options."""
    with open(file) as f:
        text = f.read()
    return loads(
        text,
        name=name,
        identity_mapper=identity_mapper,
        split_reversible=split_reversible,
        constant_species_as_parameters=constant_species_as_parameters,
    )


def loads(
    sbml: str,
    *,
    name: str | None = None,
    identity_mapper: Callable[[str], str] = lambda x: x,
    ignore_namespaces: Sequence[str] = [],
    split_reversible: bool = True,
    constant_species_as_parameters: bool = False,
):
    """Import an SBML model as a System.

    Reactions whose kinetic law follows mass action are imported as `MassAction`,
    and the others as `RateLaw`.

    With `split_reversible`, a reversible mass action reaction `R` becomes two:
    `R` is the forward reaction and `R__reverse` the reverse one. Otherwise, it is a
    single `RateLaw` with the net rate.

    With `constant_species_as_parameters`, species that nothing in the model changes
    (constant or boundary species without a rule or an event) are imported as
    `Parameter`s, so they can be part of the rate of a `MassAction`.
    """
    document: libsbml.SBMLDocument = libsbml.readSBMLFromString(sbml)
    errors = [
        document.getError(i)
        for i in range(document.getNumErrors())
        if document.getError(i).getSeverity()
        in (libsbml.LIBSBML_SEV_ERROR, libsbml.LIBSBML_SEV_FATAL)
        # Unknown required packages are checked below.
        and document.getError(i).getErrorId() != libsbml.RequiredPackagePresent
    ]
    if len(errors) > 0:
        messages = "\n".join(
            f"line {e.getLine()}: {e.getMessage().strip()}" for e in errors[:5]
        )
        if len(errors) > 5:
            messages += f"\n... and {len(errors) - 5} more"
        raise RuntimeError(f"error reading the SBML file:\n{messages}")

    packages, not_required = _get_packages(document)
    packages -= _IGNORED_PACKAGES.union(ignore_namespaces)
    if len(packages) > 0:
        raise NotImplementedError(
            f"Unsupported SBML packages: {', '.join(sorted(packages))}"
        )
    not_required.difference_update(ignore_namespaces)
    if len(not_required) > 0:
        warnings.warn(
            f"Ignored non-required SBML packages: {', '.join(sorted(not_required))}",
            stacklevel=2,
        )

    model: libsbml.Model = document.getModel()
    converted_model: types.Model = from_libsbml.Converter().convert(model)
    return convert(
        converted_model,
        name=name,
        identity_mapper=identity_mapper,
        split_reversible=split_reversible,
        constant_species_as_parameters=constant_species_as_parameters,
    )


def convert(
    model: types.Model,
    *,
    name: str | None = None,
    identity_mapper: Callable[[str], str] = lambda x: x,
    split_reversible: bool = True,
    constant_species_as_parameters: bool = False,
) -> type[System]:
    if name is None:
        name = model.name
        if name is None:
            raise ValueError("must provide a name for the model")
    importer = SBMLImporter(
        model,
        identity_mapper=identity_mapper,
        split_reversible=split_reversible,
        constant_species_as_parameters=constant_species_as_parameters,
    )
    return importer.simbio.build(name=name)


def _extra_check(func: Callable[[str], str]):
    def is_python_identifier(x: str) -> str:
        y: str = func(x)
        if keyword.iskeyword(y):
            return f"{y}_"
        else:
            return y

    return is_python_identifier


def _model_ids(model: types.Model) -> set[str]:
    components = chain(
        model.compartments,
        model.species,
        model.parameters,
        model.reactions,
        model.events,
    )
    return {x.id for x in components if x.id is not None}


class SBMLImporter:
    def __init__(
        self,
        model: types.Model,
        *,
        identity_mapper: Callable[[str], str] = lambda x: x,
        units: bool = False,
        split_reversible: bool = True,
        constant_species_as_parameters: bool = False,
    ):
        if model.conversion_factor is not None:
            raise NotImplementedError("global conversion factor")

        self.model = model
        self.split_reversible = split_reversible
        self.constant_species_as_parameters = constant_species_as_parameters
        self.simbio = DynamicSystem(
            name_mapper=_extra_check(identity_mapper),
            reserved=_model_ids(model),
        )

        self.use_units = units
        if self.use_units:
            self.unit_registry = pint.get_application_registry()
            self.units = {
                u.id: reduce(mul, map(self.get_unit_from_registry, u.units))
                for u in model.units
            }

        self.species = {s.id: s for s in model.species}
        self.initials = {i.id: i for i in model.initial_assignments}
        self.rates: dict[types.ID, Real | float | None] = {}
        self.rates_in_progress: set[types.ID] = set()
        self.initial_parameters: dict[str, Parameter | None] = {}
        self.algebraic_rules: Sequence[types.AlgebraicRule] = []
        self.assignment_rules: Mapping[types.ID, types.AssignmentRule] = {}
        self.rate_rules: Mapping[types.ID, types.RateRule] = {}
        for r in model.rules:
            match r:
                case types.AssignmentRule():
                    self.assignment_rules[r.variable] = r
                case types.RateRule():
                    self.rate_rules[r.variable] = r
                case types.AlgebraicRule():
                    self.algebraic_rules.append(r)
                case _:
                    raise NotImplementedError(type(r))

        for x in model.compartments:
            self.add_compartment(x)
        for x in model.parameters:
            self.add_parameter(x)
        for x in model.species:
            self.add_species(x)
        for x in model.reactions:
            self.add_reaction(x)
        for r in model.rules:
            self.add(r)
        # Initial assignments can refer to reactions and to components defined by rules.
        # Parameters go last, as they can use the initial values of variables.
        for x in sorted(
            model.initial_assignments,
            key=lambda x: not isinstance(self.get_symbol(x.symbol), Species),
        ):
            self.add_initial_assignment(x)
        for a in model.constraints:
            self.add_constaint(a)
        for i, a in enumerate(model.events):
            self.add_event(a, i)
        # Last, as rules define which parameters change with variables or time,
        # and a reaction id in SBML math stands for the net rate.
        self.recognize_mass_action()

    def get(self, item, default=None):
        match item:
            case Real(__symboilte_info__=ValueInfo(name=None)):
                return item
            case MathMLSymbol(__symbolite_info__ = ValueInfo(value = Name(name = name))):
                value = getattr(self.simbio, name)
                if isinstance(value, RateLaw):
                    # In SBML math, a reaction id stands for its rate.
                    return value.rate_law
                return value
            case MathMLSpecialSymbol(__symbolite_info__ = ValueInfo(value = Name(name = name))):
                return self.get_or_create_independent(name)
            case _:
                return item

    def resolve(self, math):
        """Replace the symbols in SBML math by the components of the model."""
        value = substitute(math, GetAsVariable(self.get))
        return transform(value, self.replace_rate_of)

    def replace_rate_of(self, node):
        if not isinstance(node, Real):
            return KEEP
        call = get_symbolite_info(node).value
        if not isinstance(call, Call) or get_symbolite_info(call).func is not rate_of:
            return KEEP
        (component,) = get_symbolite_info(call).args
        return self.get_rate_of(component)

    def get_rate_of(self, component) -> Real | float:
        """Time derivative of a component, as an expression that can be used anywhere."""
        if not isinstance(component, Species | Parameter):
            raise NotImplementedError(f"rateOf of {type(component)}")
        id = self.get_id(component)
        if id in self.assignment_rules:
            raise NotImplementedError("rateOf a component with an assignment rule")
        if id in self.rate_rules:
            rate = self.get_rate(self.rate_rules[id])
            return 0 if rate is None else rate

        species = self.species.get(id)
        if species is None or species.boundary_condition or species.constant:
            return 0
        terms = []
        for r in self.model.reactions:
            stoichiometry = sum(
                sign * (1 if s.stoichiometry is None else s.stoichiometry)
                for sign, references in ((-1, r.reactants), (1, r.products))
                for s in references
                if s.species == id
            )
            if stoichiometry != 0:
                terms.append(stoichiometry * self.get_rate(r))
        return reduce(add, terms) if len(terms) > 0 else 0

    def get_rate(self, x: types.Reaction | types.RateRule):
        """Rate of a reaction or rate rule, which rateOf can need before it is added."""
        id = x.id if isinstance(x, types.Reaction) else x.variable
        if id not in self.rates:
            if id in self.rates_in_progress:
                raise ValueError(f"the rate of {id} depends on itself")
            self.rates_in_progress.add(id)
            if isinstance(x, types.Reaction):
                self.rates[id] = self.create_reaction_rate(x)
            else:
                self.rates[id] = self.resolve(x.math)
        return self.rates[id]

    def get_id(self, component: Species | Parameter) -> types.ID:
        """SBML id of a component, which can have a different name."""
        ids = {v: k for k, v in self.simbio.name_mapping.items()}
        return ids[component.name]

    def get_unit_from_registry(self, u: types.Unit) -> pint.Quantity:
        unit = getattr(self.unit_registry, u.kind.name)
        return (u.multiplier * 10**u.scale * unit) ** u.exponent

    @singledispatchmethod
    def add(self, x):
        raise NotImplementedError(type(x))

    def get_or_create_independent(self, name: str):
        try:
            return getattr(self.simbio, name)
        except AttributeError:
            value = Independent(default=0)
            self.simbio.add(name, value)
            return value

    @add.register
    def add_compartment(self, c: types.Compartment):
        # if c.spatial_dimensions is not None:
        # raise NotImplementedError("spatial_dimensions in compartment")
        size = nan_to_none(c.size)
        if self.use_units and c.units is not None and size is not None:
            size *= self.units[c.units]

        if size != 1:
            raise NotImplementedError(f"compartment with size = {size} != 1.")

        self.simbio.add(c.id, Parameter(default=size))

    @add.register
    def add_parameter(self, p: types.Parameter):
        if p.id in self.initials or p.id in self.assignment_rules:
            default = None  # add assignment later
        else:
            default = nan_to_none(p.value)

        if self.use_units and p.units is not None and default is not None:
            default *= self.units[p.units]

        if p.id in self.rate_rules:
            value = initial(default=default)
        else:
            value = Parameter(default=default)

        self.simbio.add(p.id, value)

    @add.register
    def add_species(self, s: types.Species):
        # compartment: ID
        # has_only_substance_units: bool
        if s.conversion_factor is not None:
            raise NotImplementedError("conversion_factor in species")

        match [nan_to_none(s.initial_amount), nan_to_none(s.initial_concentration)]:
            case [None, None]:
                default = None
            case [default, None]:
                pass
            case [None, default]:
                if self.use_units and s.substance_units is not None:
                    default *= self.units[s.substance_units]
            case _:
                raise ValueError(
                    f"both amount an concentration specified for Species {s.id}"
                )

        if s.id in self.assignment_rules or (
            self.constant_species_as_parameters and self.is_unchanged(s)
        ):
            value = Parameter(default=default)
        else:
            value = initial(default=default)
        self.simbio.add(s.id, value)

    def is_unchanged(self, s: types.Species) -> bool:
        """Whether reactions, rules and events leave a species constant."""
        return (
            (s.boundary_condition or s.constant)
            and s.id not in self.rate_rules
            and not any(
                a.variable == s.id for e in self.model.events for a in e.assignments
            )
        )

    def get_symbol(self, name: str, expected_type: type[T] = object) -> T:
        value = getattr(self.simbio, name)
        if not isinstance(value, expected_type):
            raise TypeError(f"unexpected type: {type(value)}")
        return value

    def get_species_reference(self, s: types.SimpleSpeciesReference) -> Reactant:
        # s.constant: bool
        species = self.get_symbol(s.species, Species)
        if isinstance(s, types.SpeciesReference) and s.stoichiometry is not None:
            return Reactant(species, s.stoichiometry)
        else:
            return Reactant(species)

    def create_reaction_rate(self, r: types.Reaction) -> Real | float:
        kinetic_law = r.kinetic_law
        if kinetic_law is None:
            # SBML leaves the rate undefined: use a Parameter without a value,
            # to be given when simulating.
            rate = Parameter(default=None)
            self.simbio.add(f"{r.id}__rate", rate)
            return rate

        mapping = {}
        for p in kinetic_law.parameters:
            new_id = f"{r.id}__{p.id}"
            self.add_parameter(replace(p, id=new_id))
            mapping[p.id] = MathMLSymbol(new_id)
        return self.resolve(substitute_by_name(kinetic_law.math, **mapping))

    @add.register
    def add_reaction(self, r: types.Reaction):
        if r.fast:
            raise NotImplementedError("fast reactions")

        # r.compartment
        def yield_species(references: Sequence[types.SimpleSpeciesReference]):
            for r in references:
                s = self.species[r.species]
                if not (
                    s.boundary_condition or s.constant or s.id in self.assignment_rules
                ):
                    yield self.get_species_reference(r)

        reactants = list(yield_species(r.reactants))
        products = list(yield_species(r.products))
        modifiers = list(yield_species(r.modifiers))
        for m in modifiers:
            reactants.append(m)
            products.append(m)
        formula = self.get_rate(r)
        rate_law = RateLaw(reactants=reactants, products=products, rate_law=formula)
        for reactant in chain(rate_law.reactants, rate_law.products):
            reactant.__set_name__(cls= rate_law,name= reactant.variable.name,)

        self.simbio.add(
            r.id,
            RateLaw(reactants=reactants, products=products, rate_law=formula),
        )

    def recognize_mass_action(self):
        """Replace the reactions that follow mass action, keeping their order."""
        for r in self.model.reactions:
            reaction = self.simbio.pop(r.id)
            mass_action = to_mass_action(
                reaction, split_reversible=self.split_reversible
            )
            if mass_action is None:
                self.simbio.add(r.id, reaction)
                continue
            self.simbio.add(r.id, mass_action[0])
            for reverse in mass_action[1:]:
                self.simbio.add(f"{r.id}__reverse", reverse)

    @add.register
    def add_initial_assignment(self, a: types.InitialAssignment):
        component = self.get_symbol(a.symbol)
        value = self.resolve(a.math)

        if value is None:
            return
        if isinstance(component, Species):
            # It can follow changes to the initial values of other variables.
            component.initial = self.at_initial_time(value, keep_variables=True)
        elif isinstance(component, Constant | Parameter):
            component.default = self.at_initial_time(value)
        else:
            raise TypeError(
                f"cannot perform initial assignment for {a.symbol} of type {type(component)}"
            )

    def at_initial_time(self, value, *, keep_variables: bool = False):
        """Replace variables and time in an expression by their initial values.

        A Parameter that depends on variables or time changes during the simulation,
        but an SBML initial assignment is evaluated only once, at time 0.
        The initial value of a variable is also evaluated once, so it can keep variables.
        """
        if not depends_on_at_least_one_variable_or_time(value):
            return value

        def get(item, default=None):
            match item:
                case Independent():
                    return 0
                case Species():
                    return item if keep_variables else self.get_or_create_initial(item)
                case Parameter() if depends_on_at_least_one_variable_or_time(item):
                    return self.at_initial_time(
                        item.default, keep_variables=keep_variables
                    )
                case _:
                    return item

        return substitute(value, GetAsVariable(get))

    def get_or_create_initial(self, variable: Species) -> Parameter:
        """Parameter with the initial value of a variable, shared with the variable."""
        if variable.name not in self.initial_parameters:
            self.initial_parameters[variable.name] = None  # in progress
            parameter = Parameter(default=self.at_initial_time(variable.initial))
            self.simbio.add(f"{self.get_id(variable)}__initial", parameter)
            variable.initial = parameter
            self.initial_parameters[variable.name] = parameter
        parameter = self.initial_parameters[variable.name]
        if parameter is None:
            raise ValueError(f"the initial value of {variable.name} depends on itself")
        return parameter

    @add.register
    def add_assignment_rule(self, r: types.AssignmentRule):
        component = self.get_symbol(r.variable, Parameter)
        if any(r.variable == c.id for c in self.model.compartments):
            raise NotImplementedError("assignment rules for compartments")

        value = self.resolve(r.math)
        if value is None:
            return
        elif isinstance(value, RateLaw):
            raise NotImplementedError("RateRule in AssignmentRule")
        else:
            component.default = value

    @add.register
    def add_rate_rule(self, r: types.RateRule):
        species = self.get_symbol(r.variable, Species)
        value = self.get_rate(r)
        if value is None:
            return
        elif isinstance(value, RateLaw):
            raise NotImplementedError("RateRule in AssignmentRule")
        else:
            eq = species.derive() << value

        name = r.id
        if name is None or name == r.variable:
            name = f"{r.variable}__rate_rule"
        self.simbio.add(name, eq)

    @add.register
    def add_algebraic_rule(self, r: types.AlgebraicRule):
        raise NotImplementedError("algebraic rules are not yet supported")

    def add_event(self, e: types.Event, index: int):
        """Add an SBML event as a poincare Event.

        Without a delay, an SBML event changes its targets when the trigger
        becomes true, with values computed at that time. So persistence and
        useValuesFromTriggerTime make no difference. Parameters keep the value
        they are given (frozen), as in SBML.
        """
        name = e.id if e.id is not None else f"event__{index}"
        if e.delay is not None:
            raise NotImplementedError("event with a delay")
        if e.prority is not None:
            raise NotImplementedError("event with a priority")
        if e.trigger is None or e.trigger.math is None:
            raise NotImplementedError("event without a trigger")
        if not e.trigger.initial_value:
            # The event fires at t0 if the trigger is true there.
            raise NotImplementedError("event trigger with initialValue=false")

        trigger = self.resolve(e.trigger.math)
        if not isinstance(trigger, Boolean):
            raise NotImplementedError(
                f"event trigger that is not a condition: {trigger}"
            )

        compartments = {c.id for c in self.model.compartments}
        changes = {}
        for a in e.assignments:
            if a.variable in compartments:
                raise NotImplementedError("event assignment to a compartment")
            try:
                target = getattr(self.simbio, a.variable)
            except AttributeError:
                raise NotImplementedError(
                    f"event assignment to {a.variable}, which is not a species "
                    "or a parameter"
                ) from None
            if a.math is None:
                continue
            changes[target] = self.resolve(a.math)

        self.simbio.add(name, Event(trigger, changes, frozen=True))

    @add.register
    def add_constaint(self, r: types.Constraint):
        raise NotImplementedError("Constraint")


class GetAsVariable:
    def __init__(self, getter):
        self.getter = getter

    def get(self, key, default=None):
        value = self.getter(key, default=None)
        return value
