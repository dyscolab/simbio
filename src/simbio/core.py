from __future__ import annotations

from numbers import Number
from typing import Any

from poincare import (
    Constant,
    Derivative,
    Parameter,
    Variable,
    units,
)
from poincare._node import Node, NodeMapper
from poincare.reactions import (
    Reactant,
)
from poincare.reactions.reactions import (
    compensate_volume,
    get_size,
    make_concentration,
)
from poincare.types import (
    Initial,
    System,
    state_factor,
)
from symbolite import Real, substitute


def is_instance_or_subclass(obj: Any, cls: type):
    try:
        return issubclass(obj, cls) or isinstance(obj, cls)
    except TypeError:
        return isinstance(obj, cls)


def get_volume(obj: Any) -> VariableVolume | ParameterVolume | None:
    """Volume of the innermost Compartment that contains a component, or None."""
    while isinstance(obj, Node):
        obj = getattr(obj, "parent", None)
        if is_instance_or_subclass(obj, Compartment):
            return _own_volume(obj)
    return None


def _own_volume(compartment: Compartment | type[Compartment]):
    volumes = set(compartment._yield(Volume, recursive=False))
    if len(volumes) == 0:
        raise AttributeError("Compartments must have a Volume")
    elif len(volumes) > 1:
        raise AttributeError("Compartments can only have one Volume")
    return volumes.pop()


def concentration(*, default: Initial | None = None):
    return Species(initial=default, concentration=True)


def amount(*, default: Initial | None = None):
    return Species(initial=default, concentration=False)


def reaction_concentration(*, default: Initial | None = None):
    return Reactant(
        variable=Species(initial=default, concentration=True), stoichiometry=1
    )


def reaction_amount(*, default: Initial | None = None):
    return Reactant(
        variable=Species(initial=default, concentration=False), stoichiometry=1
    )


# TODO: how should all volume related items be named? Volume and Dynamic volume, created by the same or
# different constructors, should it be volume or size?
def volume(
    *, default: Initial | Real | None = None, dynamic: bool = False
) -> VariableVolume | ParameterVolume:
    """Volume of a Compartment.

    By default, it is a `ParameterVolume`, given by a value or by an expression, such as
    f(t). If `dynamic`, it is a `VariableVolume`, which can have an equation, and
    `default` is its initial value.
    """
    if dynamic:
        return VariableVolume(initial=default)
    return ParameterVolume(default=default)


def _set_initial(component: Variable, obj: Node, value: Any) -> bool:
    """Set an expression as an initial value of a component of a Compartment.

    A Compartment owns its species and volume, so Parameters and expressions given to
    it are initial values, evaluated once, and not links to other components.
    """
    if not isinstance(obj, Compartment) or not isinstance(value, Real):
        return False
    if isinstance(value, Node) and not isinstance(value, Parameter | Constant):
        return False
    variable = getattr(obj, component.name)
    units.check_units(variable, value)
    variable.initial = value
    return True


class Species(Variable):
    """A species declared as an amount or as a concentration.

    Its symbol means that quantity everywhere: in rate laws, events, initial values,
    outputs and transforms. Inside a Compartment, the simulation integrates its
    amount, so a concentration is diluted when the volume grows. An event that sets a
    concentration converts it to an amount with the volume from before the event.
    """

    def __init__(self, *, initial: Initial, concentration: bool):
        self.concentration = concentration
        super().__init__(initial=initial)

    def _copy_from(self, parent: Node):
        mapper = NodeMapper(parent)
        copy = self.__class__(
            initial=substitute(self.initial, mapper), concentration=self.concentration
        )
        for order, der in self.derivatives.items():
            copy.derivatives[order] = Derivative(
                copy, initial=substitute(der.initial, mapper), order=order
            )
        copy.equation_order = self.equation_order
        return copy

    def __set__(self, obj, value):
        if not _set_initial(self, obj, value):
            super().__set__(obj, value)


@units.strip_node.register
def strip_species(node: Species, stripper: units.UnitStripper) -> Species:
    copy = Species(
        initial=stripper.substitute(node.initial), concentration=node.concentration
    )
    for order, der in node.derivatives.items():
        copy.derivatives[order] = Derivative(
            copy, initial=stripper.substitute(der.initial), order=order
        )
    copy.equation_order = node.equation_order
    return copy


@state_factor.register
def state_factor_species(species: Species) -> Real | Number:
    """The state of every species in a Compartment is its amount."""
    volume = get_volume(species)
    return volume if species.concentration and volume is not None else 1


@get_size.register
def get_size_species(species: Species) -> Real | None:
    return get_volume(species)


@compensate_volume.register
def compensate_volume_species(
    species: Species, rhs: Real | Initial, reaction_is_concentration: bool
) -> Real | Initial:
    volume = get_volume(species)
    if volume is None or species.concentration == reaction_is_concentration:
        return rhs
    return rhs / volume if species.concentration else rhs * volume


@make_concentration.register
def make_concentration_species(species: Species) -> Real | Initial:
    volume = get_volume(species)
    if volume is None or species.concentration:
        return species
    return species / volume


class VariableVolume(Variable):
    """Volume of a Compartment that can have an equation, `volume(dynamic=True)`."""

    def __set__(self, obj, value):
        if not _set_initial(self, obj, value):
            super().__set__(obj, value)


class ParameterVolume(Parameter):
    """Volume of a Compartment given by a value or by an expression, such as f(t)."""

    def derive(self, **kwargs):
        raise TypeError(
            f"the volume {self} cannot have an equation, "
            "declare it with volume(..., dynamic=True)"
        )

    def __set__(self, obj, value):
        # A Parameter is the value of the volume. It does not replace it.
        volume = getattr(obj, self.name)
        if not isinstance(value, Initial | Real):
            raise TypeError(f"unexpected type {type(value)} for {self.name}")
        units.check_units(volume, value)
        volume.default = value


Volume = VariableVolume | ParameterVolume


class Compartment(System, abstract=True):
    """A System with a single volume, which contains the species declared in it.

    The volume is declared with `volume`. It also applies to the species of
    the Systems inside the Compartment, except for those in other Compartments.
    """

    def __init_subclass__(cls, **kwargs) -> None:
        _own_volume(cls)  # raises unless there is exactly one
        super().__init_subclass__(**kwargs)

    def __init__(self, *args, **kwargs):
        for key, value in kwargs.items():
            if isinstance(getattr(self.__class__, key, None), Species | VariableVolume):
                if isinstance(value, Node) and not isinstance(
                    value, Parameter | Constant
                ):
                    raise TypeError(
                        "Compartment Species and VariableVolume cannot be linked to external variables, only initials can be passed on instantiation"
                    )
        super().__init__(*args, **kwargs)
