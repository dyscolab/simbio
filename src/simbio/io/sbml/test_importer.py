import math
import warnings

import libsbml
import numpy as np
from poincare.solvers import LSODA
from pytest import mark, param, raises, warns

from ... import (
    MassAction,
    Parameter,
    RateLaw,
    Simulator,
    System,
    Variable,
    assign,
    initial,
)
from . import types
from .importer import convert, loads, nan_to_none


@mark.parametrize("value", [None, math.nan, 1.0])
@mark.parametrize("units", [None])
@mark.parametrize("constant", [False, True])
def test_parameter(value, units, constant):
    name = types.ID("p")
    model = types.Model(
        parameters=[
            types.Parameter(
                id=name,
                value=value,
                units=units,
                constant=constant,
            )
        ],
    )

    compartment = convert(model, name="model")
    p = getattr(compartment, name)
    assert isinstance(p, Parameter)
    assert p.default == nan_to_none(value)


@mark.parametrize("initial_amount", [None, math.nan, 0, 1])
@mark.parametrize("initial_concentration", [None, math.nan, 0, 1])
@mark.parametrize("substance_units", [None])
@mark.parametrize("has_only_substance_units", [False, True])
@mark.parametrize("boundary_condition", [False, True])
@mark.parametrize("constant", [False, True])
@mark.parametrize("conversion_factor", [None])
def test_variable(
    initial_amount,
    initial_concentration,
    substance_units,
    has_only_substance_units,
    boundary_condition,
    constant,
    conversion_factor,
):
    name = types.ID("s")
    compartment = types.ID("c")
    model = types.Model(
        species=[
            types.Species(
                id=name,
                compartment=compartment,
                initial_amount=initial_amount,
                initial_concentration=initial_concentration,
                substance_units=substance_units,
                has_only_substance_units=has_only_substance_units,
                boundary_condition=boundary_condition,
                constant=constant,
                conversion_factor=conversion_factor,
            )
        ],
    )

    initial_amount = nan_to_none(initial_amount)
    initial_concentration = nan_to_none(initial_concentration)
    if initial_amount is not None and initial_concentration is not None:
        with raises(ValueError):
            convert(model, name="model")
    else:
        compartment = convert(model, name="model")
        s = getattr(compartment, name)
        from ... import Variable
        if initial_amount is None:
            assert s.initial == initial_concentration
        else:
            assert s.initial == initial_amount


@mark.parametrize("spatial_dimensions", [None, 3])
@mark.parametrize(
    "size",
    [
        param(None, marks=mark.xfail(reason="compartment size must be 1")),
        param(math.nan, marks=mark.xfail(reason="compartment size must be 1")),
        1,
        param(1.5, marks=mark.xfail(reason="compartment size must be 1")),
    ],
)
@mark.parametrize("units", [None])
@mark.parametrize("constant", [False, True])
def test_compartment(spatial_dimensions, size, units, constant):
    name = types.ID("c")
    model = types.Model(
        compartments=[
            types.Compartment(
                id=name,
                spatial_dimensions=spatial_dimensions,
                size=size,
                units=units,
                constant=constant,
            )
        ],
    )

    compartment = convert(model, name="model")
    p = getattr(compartment, name)
    assert isinstance(p, Parameter)
    assert p.default == nan_to_none(size)


def _sbml(body: str, *, model_annotation: str = "") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<sbml xmlns="http://www.sbml.org/sbml/level3/version2/core" level="3" version="2">
  <model id="m">
    {model_annotation}
    <listOfCompartments>
      <compartment id="c" size="1" constant="true" spatialDimensions="3"/>
    </listOfCompartments>
    {body}
  </model>
</sbml>
"""


def test_libsbml_warnings_do_not_fail():
    # Text directly inside an annotation is a libsbml warning (99406),
    # as in BIOMD0000000094.
    sbml = _sbml(
        "",
        model_annotation='<annotation>text<a:b xmlns:a="http://a"/></annotation>',
    )
    document = libsbml.readSBMLFromString(sbml)
    assert document.getNumErrors() > 0
    assert document.getNumErrors(libsbml.LIBSBML_SEV_ERROR) == 0
    loads(sbml, name="model")


def test_libsbml_errors_fail_with_message():
    sbml = _sbml("").replace('size="1" constant="true"', 'size="1"')
    with raises(RuntimeError, match="constant"):
        loads(sbml, name="model")


def _parameter(id: str, value: float) -> types.Parameter:
    return types.Parameter(id=types.ID(id), value=value, units=None, constant=True)


def test_python_keyword_identifiers():
    model = types.Model(
        parameters=[_parameter("lambda", 1.0), _parameter("lambda_", 2.0)],
    )
    system = convert(model, name="model")
    # "lambda" is renamed, and "lambda_" is already taken by another parameter.
    assert system.lambda__.default == 1.0
    assert system.lambda_.default == 2.0


def test_python_keyword_identifiers_in_math():
    sbml = _sbml(
        """
    <listOfParameters>
      <parameter id="lambda" value="3" constant="true"/>
      <parameter id="x" constant="true"/>
    </listOfParameters>
    <listOfInitialAssignments>
      <initialAssignment symbol="x">
        <math xmlns="http://www.w3.org/1998/Math/MathML"><ci> lambda </ci></math>
      </initialAssignment>
    </listOfInitialAssignments>
    """
    )
    system = loads(sbml, name="model")
    assert system.x.default is system.lambda_


_REACTION = """
    <listOfSpecies>
      <species id="A" compartment="c" initialAmount="1" hasOnlySubstanceUnits="true"
               boundaryCondition="false" constant="false"/>
      <species id="B" compartment="c" initialAmount="0" hasOnlySubstanceUnits="true"
               boundaryCondition="false" constant="false"/>
    </listOfSpecies>
    <listOfReactions>
      <reaction id="R1" reversible="false">
        <listOfReactants>
          <speciesReference species="A" stoichiometry="1" constant="true"/>
        </listOfReactants>
        <listOfProducts>
          <speciesReference species="B" stoichiometry="1" constant="true"/>
        </listOfProducts>
        {kinetic_law}
      </reaction>
    </listOfReactions>
"""


def test_reaction_without_kinetic_law():
    system = loads(_sbml(_REACTION.format(kinetic_law="")), name="model")
    rate = system.R1__rate
    assert isinstance(rate, Parameter)
    assert rate.default is None
    assert system.R1.rate_law is rate

    result = (
        Simulator(system)
        .with_values({rate: 0.25})
        .solve(save_at=np.linspace(0, 2, 3))
    )
    np.testing.assert_allclose(result["A"], [1, 0.75, 0.5])
    np.testing.assert_allclose(result["B"], [0, 0.25, 0.5])


def test_reaction_id_in_math_is_its_rate():
    kinetic_law = """
        <kineticLaw>
          <math xmlns="http://www.w3.org/1998/Math/MathML">
            <apply><times/><ci> k </ci><ci> A </ci></apply>
          </math>
        </kineticLaw>"""
    body = _REACTION.format(kinetic_law=kinetic_law) + """
    <listOfParameters>
      <parameter id="k" value="0.5" constant="true"/>
      <parameter id="flux" constant="false"/>
    </listOfParameters>
    <listOfRules>
      <assignmentRule variable="flux">
        <math xmlns="http://www.w3.org/1998/Math/MathML">
          <apply><times/><cn> 2 </cn><ci> R1 </ci></apply>
        </math>
      </assignmentRule>
    </listOfRules>
    """
    system = loads(_sbml(body), name="model")
    result = (
        Simulator(system)
        .with_transform({"A": system.A, "flux": system.flux})
        .solve(save_at=np.linspace(0, 2, 5))
    )
    np.testing.assert_allclose(result["flux"], 2 * 0.5 * result["A"])


def _with_root_attributes(attributes: str) -> str:
    return _sbml("").replace('level="3" version="2"', f'level="3" version="2" {attributes}')


def test_annotation_namespaces_are_ignored():
    sbml = _with_root_attributes(
        'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:html="http://www.w3.org/1999/xhtml" '
        'xmlns:celldesigner="http://www.sbml.org/2001/ns/celldesigner"'
    )
    loads(sbml, name="model")


@mark.parametrize("prefix", ["fbc", "other"])
def test_unsupported_package(prefix):
    # The prefix is arbitrary: the package is identified by its URI.
    sbml = _with_root_attributes(
        f'xmlns:{prefix}="http://www.sbml.org/sbml/level3/version1/fbc/version2" '
        f'{prefix}:required="false"'
    ).replace('<model id="m">', f'<model id="m" {prefix}:strict="false">')
    with raises(NotImplementedError, match="fbc"):
        loads(sbml, name="model")
    loads(sbml, name="model", ignore_namespaces=["fbc"])


@mark.parametrize("prefix", ["arrays", "other"])
def test_required_package_unknown_to_libsbml(prefix):
    sbml = _with_root_attributes(
        f'xmlns:{prefix}="http://www.sbml.org/sbml/level3/version1/arrays/version1" '
        f'{prefix}:required="true"'
    )
    with raises(NotImplementedError, match="arrays"):
        loads(sbml, name="model")
    loads(sbml, name="model", ignore_namespaces=["arrays"])


def test_unrequired_package_unknown_to_libsbml():
    # required="false" means that the package does not change the core math.
    sbml = _with_root_attributes(
        'xmlns:new="http://www.sbml.org/sbml/level3/version1/new/version1" '
        'new:required="false"'
    )
    with warns(UserWarning, match="Ignored non-required SBML packages: new"):
        loads(sbml, name="model")
    # No warning if it is ignored deliberately.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        loads(sbml, name="model", ignore_namespaces=["new"])


def _math(content: str) -> str:
    return f'<math xmlns="http://www.w3.org/1998/Math/MathML">{content}</math>'


def _initial_assignments(**kwargs: str) -> str:
    assignments = "".join(
        f'<initialAssignment symbol="{k}">{_math(v)}</initialAssignment>'
        for k, v in kwargs.items()
    )
    return f"<listOfInitialAssignments>{assignments}</listOfInitialAssignments>"


# A decays into B with rate k * A.
_DECAY = _REACTION.format(
    kinetic_law="<kineticLaw>"
    + _math("<apply><times/><ci> k </ci><ci> A </ci></apply>")
    + "</kineticLaw>"
)
_K = '<parameter id="k" value="0.5" constant="true"/>'


def _solve(system, values=None):
    return Simulator(system).with_values(values or {}).solve(save_at=np.linspace(0, 2, 5))


def test_initial_assignment_of_variable_from_variable():
    body = (
        _DECAY
        + f"<listOfParameters>{_K}</listOfParameters>"
        + _initial_assignments(B="<apply><times/><cn> 2 </cn><ci> A </ci></apply>")
    )
    system = loads(_sbml(body), name="model")
    assert _solve(system)["B"][0] == 2
    assert _solve(system, {system.A: 5.0})["B"][0] == 10
    assert _solve(system, {system.B: 7.0})["B"][0] == 7


@mark.parametrize(
    "math",
    [
        "<apply><times/><cn> 2 </cn><ci> A </ci></apply>",
        "<ci> twice </ci>",  # assignment rule: 2 * A
        "<apply><times/><cn> 4 </cn><ci> R1 </ci></apply>",  # reaction: 0.5 * A
        """<apply><plus/>
        <apply><times/><cn> 2 </cn><ci> A </ci></apply>
        <csymbol encoding="text" definitionURL="http://www.sbml.org/sbml/symbols/time"> t </csymbol>
        </apply>""",
    ],
)
def test_initial_assignment_of_parameter_is_constant(math):
    body = (
        _DECAY
        + f"""<listOfParameters>{_K}
        <parameter id="p" constant="true"/>
        <parameter id="twice" constant="false"/>
        <parameter id="z" value="0" constant="false"/>
        </listOfParameters>"""
        + _initial_assignments(p=math)
        + '<listOfRules><assignmentRule variable="twice">'
        + _math("<apply><times/><cn> 2 </cn><ci> A </ci></apply>")
        + '</assignmentRule><rateRule variable="z">'
        + _math("<ci> p </ci>")
        + "</rateRule></listOfRules>"
    )
    system = loads(_sbml(body), name="model")

    # z' = p is a line only if p does not follow A.
    result = _solve(system)
    np.testing.assert_allclose(result["z"], 2 * result["time"], atol=1e-6)
    np.testing.assert_allclose(result["A"], np.exp(-0.5 * result["time"]), rtol=1e-3)

    # A__initial sets both the variable and what was computed from it.
    result = _solve(system, {system.A__initial: 5.0})
    np.testing.assert_allclose(result["z"], 10 * result["time"], atol=1e-6)
    assert result["A"][0] == 5


@mark.parametrize("initials", [{"A": "A"}, {"A": "B", "B": "A"}])
def test_circular_initial_assignments(initials):
    body = (
        _DECAY
        + f'<listOfParameters>{_K}<parameter id="p" constant="true"/></listOfParameters>'
        + _initial_assignments(
            p="<ci> A </ci>",
            **{
                k: f"<apply><times/><cn> 2 </cn><ci> {v} </ci></apply>"
                for k, v in initials.items()
            },
        )
    )
    with raises(ValueError, match="initial value of A depends on itself"):
        loads(_sbml(body), name="model")


@mark.parametrize("via_rule", [False, True])
def test_time_in_initial_assignments_is_zero(via_rule):
    time = (
        '<csymbol encoding="text" '
        'definitionURL="http://www.sbml.org/sbml/symbols/time"> t </csymbol>'
    )
    value = "<ci> q </ci>" if via_rule else f"<apply><plus/><cn> 3 </cn>{time}</apply>"
    body = (
        _DECAY
        + f"""<listOfParameters>{_K}
        <parameter id="q" constant="false"/>
        </listOfParameters>"""
        + _initial_assignments(A=value, k=value)
        + '<listOfRules><assignmentRule variable="q">'
        + _math(f"<apply><plus/><cn> 3 </cn>{time}</apply>")
        + "</assignmentRule></listOfRules>"
    )
    sim = Simulator(loads(_sbml(body), name="model"))
    for t_span in [(0, 1), (10, 11)]:
        problem = sim.create_problem(t_span=t_span)
        np.testing.assert_allclose(problem.y, [3, 0])  # A, B
        np.testing.assert_allclose(problem.p, [3])  # k


def _rate_of(id: str) -> str:
    return (
        '<apply><csymbol encoding="text" '
        'definitionURL="http://www.sbml.org/sbml/symbols/rateOf"> rateOf </csymbol>'
        f"<ci> {id} </ci></apply>"
    )


def _rules(**rules: str) -> str:
    return (
        '<listOfParameters><parameter id="p" value="1" constant="false"/>'
        '<parameter id="q" value="1" constant="false"/></listOfParameters><listOfRules>'
        + "".join(
            f'<rateRule variable="{k}">{_math(v)}</rateRule>' for k, v in rules.items()
        )
        + "</listOfRules>"
    )


def test_rate_of_component_with_later_rule():
    model = loads(_sbml(_rules(p=_rate_of("q"), q="<cn> 3 </cn>")), name="model")
    ds = Simulator(model).solve(save_at=np.linspace(0, 1, 3))
    np.testing.assert_allclose(ds["p"], [1, 2.5, 4])


@mark.parametrize("rules", [{"p": "p"}, {"p": "q", "q": "p"}])
def test_circular_rate_of(rules):
    body = _rules(**{k: _rate_of(v) for k, v in rules.items()})
    with raises(ValueError, match="the rate of p depends on itself"):
        loads(_sbml(body), name="model")


def test_circular_assignment_rules():
    # SBML forbids this; poincare reports the cycle instead of recursing forever.
    time = (
        '<csymbol encoding="text" '
        'definitionURL="http://www.sbml.org/sbml/symbols/time"> t </csymbol>'
    )
    body = (
        '<listOfParameters><parameter id="p" constant="false"/>'
        '<parameter id="q" constant="false"/></listOfParameters><listOfRules>'
        f'<assignmentRule variable="p">{_math(f"<apply><plus/><ci> q </ci>{time}</apply>")}'
        "</assignmentRule>"
        f'<assignmentRule variable="q">{_math("<ci> p </ci>")}</assignmentRule>'
        "</listOfRules>"
    )
    system = loads(_sbml(body), name="model")
    with raises(ValueError, match="circular definition: (p -> q -> p|q -> p -> q)"):
        Simulator(system)


def _event(trigger: str, assignments: dict[str, str], *, attributes: str = "") -> str:
    listed = "".join(
        f'<eventAssignment variable="{k}">{_math(v)}</eventAssignment>'
        for k, v in assignments.items()
    )
    return f"""
      <event id="refill" useValuesFromTriggerTime="true" {attributes}>
        <trigger initialValue="true" persistent="true">{_math(trigger)}</trigger>
        <listOfEventAssignments>{listed}</listOfEventAssignments>
      </event>"""


_REFILL = """
    <listOfSpecies>
      <species id="S" compartment="c" initialAmount="10" hasOnlySubstanceUnits="true"
        boundaryCondition="false" constant="false"/>
    </listOfSpecies>
    <listOfParameters>
      <parameter id="k" value="1" constant="false"/>
    </listOfParameters>
    <listOfReactions>
      <reaction id="decay" reversible="false">
        <listOfReactants>
          <speciesReference species="S" stoichiometry="1" constant="true"/>
        </listOfReactants>
        <kineticLaw>{math}</kineticLaw>
      </reaction>
    </listOfReactions>
    <listOfEvents>{events}</listOfEvents>
""".replace("{math}", _math("<apply><times/><ci>k</ci><ci>S</ci></apply>"))


def test_event_resets_species_and_parameter():
    # S = 10 exp(-t) reaches 5 at ln 2. Then S = 10 and k = 2.
    event = _event(
        "<apply><lt/><ci>S</ci><cn>5</cn></apply>",
        {"S": "<cn>10</cn>", "k": "<apply><times/><cn>2</cn><ci>k</ci></apply>"},
    )
    system = loads(_sbml(_REFILL.replace("{events}", event)), name="model")
    t = np.log(2) + np.array([0.0, 0.1, 0.2])
    result = (
        Simulator(system)
        .with_solver(LSODA(rtol=1e-10, atol=1e-12))
        .with_transform({"S": system.S, "k": system.k})
        .solve(t_span=(0, t[-1]), save_at=np.concatenate([[0], t[1:]]))
    )
    after = result.sel(time=t[1:])
    np.testing.assert_allclose(
        after["S"], 10 * np.exp(-2 * (t[1:] - np.log(2))), rtol=1e-6
    )
    np.testing.assert_allclose(after["k"], 2)


def test_event_with_combined_trigger():
    # S < 5 and time > 1: S passes 5 at ln 2 < 1, so the event fires at t = 1.
    trigger = """<apply><and/>
        <apply><lt/><ci>S</ci><cn>5</cn></apply>
        <apply><gt/><csymbol encoding="text"
          definitionURL="http://www.sbml.org/sbml/symbols/time">t</csymbol><cn>1</cn></apply>
      </apply>"""
    event = _event(trigger, {"S": "<cn>10</cn>"})
    system = loads(_sbml(_REFILL.replace("{events}", event)), name="model")
    result = (
        Simulator(system)
        .with_solver(LSODA(rtol=1e-10, atol=1e-12, max_step=0.05))
        .solve(save_at=np.array([0, 1.5]))
    )
    np.testing.assert_allclose(result["S"].sel(time=1.5), 10 * np.exp(-0.5), rtol=1e-6)


@mark.parametrize(
    "attributes,trigger_attributes,match",
    [
        ("", 'initialValue="false"', "initialValue"),
        ("", "", "delay"),
        ("", "", "priority"),
    ],
)
def test_unsupported_events(attributes, trigger_attributes, match):
    event = _event("<apply><lt/><ci>S</ci><cn>5</cn></apply>", {"S": "<cn>10</cn>"})
    if match == "initialValue":
        event = event.replace('initialValue="true"', trigger_attributes)
    elif match == "delay":
        event = event.replace(
            "<trigger", f"<delay>{_math('<cn>1</cn>')}</delay><trigger"
        )
    else:
        event = event.replace(
            "<trigger", f"<priority>{_math('<cn>1</cn>')}</priority><trigger"
        )
    with raises(NotImplementedError, match=match):
        loads(_sbml(_REFILL.replace("{events}", event)), name="model")


def test_piecewise_rate_rule():
    # dx/dt = 1 until t = 1, then 0, so x(2) = 1.
    time = """<csymbol encoding="text"
        definitionURL="http://www.sbml.org/sbml/symbols/time">t</csymbol>"""
    rate = f"""<piecewise>
        <piece><cn>1</cn><apply><lt/>{time}<cn>1</cn></apply></piece>
        <otherwise><cn>0</cn></otherwise>
      </piecewise>"""
    body = f"""
    <listOfParameters>
      <parameter id="x" value="0" constant="false"/>
    </listOfParameters>
    <listOfRules>
      <rateRule variable="x">{_math(rate)}</rateRule>
    </listOfRules>"""
    system = loads(_sbml(body), name="model")
    result = (
        Simulator(system)
        .with_solver(LSODA(rtol=1e-10, atol=1e-12))
        .solve(save_at=np.array([0, 0.5, 2]))
    )
    np.testing.assert_allclose(result["x"], [0, 0.5, 1], atol=1e-8)


# A + 2 B <-> C, with a catalyst E and a constant species X.
_NETWORK = """
    <listOfSpecies>{species}</listOfSpecies>
    <listOfParameters>
      <parameter id="k1" value="0.5" constant="true"/>
      <parameter id="k2" value="0.25" constant="true"/>
      <parameter id="n" value="2" constant="true"/>
      <parameter id="total" constant="false"/>
    </listOfParameters>
    <listOfRules>
      <assignmentRule variable="total">{total}</assignmentRule>
    </listOfRules>
    <listOfReactions>
      <reaction id="R" reversible="true">
        <listOfReactants>
          <speciesReference species="A" stoichiometry="1" constant="true"/>
          <speciesReference species="B" stoichiometry="2" constant="true"/>
        </listOfReactants>
        <listOfProducts>
          <speciesReference species="C" stoichiometry="1" constant="true"/>
        </listOfProducts>
        {modifiers}
        <kineticLaw>{law}</kineticLaw>
      </reaction>
    </listOfReactions>
"""
_SPECIES = {"A": 1.5, "B": 0.75, "C": 2, "E": 3, "X": 1.25}


def _network(law: str, *, modifiers: str = "", **kwargs) -> type[System]:
    species = "".join(
        f'<species id="{k}" compartment="c" initialAmount="{v}" '
        f'hasOnlySubstanceUnits="true" boundaryCondition="{str(k == "X").lower()}" '
        f'constant="{str(k == "X").lower()}"/>'
        for k, v in _SPECIES.items()
    )
    references = "".join(
        f'<modifierSpeciesReference species="{m}"/>' for m in modifiers
    )
    body = _NETWORK.format(
        species=species,
        total=_math("<apply><plus/><ci> A </ci><ci> C </ci></apply>"),
        modifiers=f"<listOfModifiers>{references}</listOfModifiers>"
        if modifiers
        else "",
        law=_infix(law),
    )
    return loads(_sbml(body), name="model", **kwargs)


def _infix(formula: str) -> str:
    ast = libsbml.parseL3Formula(formula)
    assert ast is not None, libsbml.getLastParseL3Error()
    return libsbml.writeMathMLToString(ast).split("?>", 1)[1]


def _derivatives(system) -> dict[str, float]:
    simulator = Simulator(system)
    problem = simulator.create_problem()
    dy = problem.rhs(0.0, problem.y, problem.p, np.empty_like(problem.y))
    return dict(zip(map(str, simulator.compiled.variables), dy))


def _expected(rate: float) -> dict[str, float]:
    return {"A": -rate, "B": -2 * rate, "C": rate}


def _assert_derivatives(system, rate: float):
    actual = _derivatives(system)
    for name, value in _expected(rate).items():
        np.testing.assert_allclose(actual[name], value)


@mark.parametrize(
    "law, rate",
    [
        ("k1 * A * B^2", 0.5),
        ("A * B * k1 * B", 0.5),
        ("c * (A * B^2) / k2", 4),
        ("(k1 + k2) * A * B^2", 0.75),
        ("k1 * A * B^2 - k2 * B^2 * A", 0.25),
        ("exp(-k1) * A * B^2", math.exp(-0.5)),
        ("k1^n * A * B^2", 0.25),
        ("-(-k1 * A) * B^2", 0.5),
    ],
)
def test_mass_action(law, rate):
    system = _network(law)
    assert isinstance(system.R, MassAction)
    assert not hasattr(system, "R__reverse")
    assert [r.stoichiometry for r in system.R.reactants] == [1, 2]
    # x**2.0 has worse derivatives than x**2
    assert all(isinstance(r.stoichiometry, int) for r in system.R.reactants)
    _assert_derivatives(system, rate * 1.5 * 0.75**2)


@mark.parametrize(
    "law",
    [
        "k1 * A * B^2 - k2 * C",
        "c * (k1 * A * B^2 - k2 * C)",
        "-k2 * C + k1 * A * B^2",
        "k1 * (A * B^2 - C * k2 / k1)",
    ],
)
def test_reversible_mass_action(law):
    net = 0.5 * 1.5 * 0.75**2 - 0.25 * 2

    system = _network(law)
    assert isinstance(system.R, MassAction)
    assert isinstance(system.R__reverse, MassAction)
    assert [r.variable for r in system.R.reactants] == [system.A, system.B]
    assert [r.variable for r in system.R__reverse.reactants] == [system.C]
    _assert_derivatives(system, net)

    system = _network(law, split_reversible=False)
    assert type(system.R) is RateLaw
    assert not hasattr(system, "R__reverse")
    _assert_derivatives(system, net)


@mark.parametrize(
    "law",
    [
        "k1",
        "k1 * A * B",  # not the stoichiometry of B
        "k1 * A * B^2 / (k2 + A)",
        "k1 * A * B^n",  # the exponent can change
        "k1 * A * B^2 + k2 * C",  # not a reverse reaction
        "-k1 * A * B^2",
        "k1 * A * B^2 * time",
        "total * A * B^2",  # depends on variables through a later rule
        "k1 * E * A * B^2",  # E is not in the reaction
        "k1 * A * B^2 - k2 * C - k1 * E",
        "k1 * exp(A)",
    ],
)
def test_not_mass_action(law):
    system = _network(law)
    assert type(system.R) is RateLaw
    assert not hasattr(system, "R__reverse")


def test_mass_action_with_catalyst():
    # A modifier is both a reactant and a product.
    system = _network("k1 * E * A * B^2 - k2 * C * E", modifiers="E")
    assert isinstance(system.R, MassAction)
    assert isinstance(system.R__reverse, MassAction)
    _assert_derivatives(system, 3 * (0.5 * 1.5 * 0.75**2 - 0.25 * 2))
    assert _derivatives(system)["E"] == 0


def test_constant_species_as_parameters():
    law = "k1 * X * A * B^2"
    rate = 0.5 * 1.25 * 1.5 * 0.75**2

    system = _network(law)
    assert isinstance(system.X, Variable)
    assert type(system.R) is RateLaw
    _assert_derivatives(system, rate)

    system = _network(law, constant_species_as_parameters=True)
    assert isinstance(system.X, Parameter)
    assert system.X.default == 1.25
    assert isinstance(system.A, Variable)
    assert isinstance(system.R, MassAction)
    _assert_derivatives(system, rate)


def test_species_changed_by_event_is_not_a_parameter():
    trigger = "<apply><lt/><ci> S </ci><cn> 5 </cn></apply>"
    body = _REFILL.format(events=_event(trigger, {"S": "<cn> 10 </cn>"}))
    body = body.replace('boundaryCondition="false"', 'boundaryCondition="true"')
    system = loads(_sbml(body), name="model", constant_species_as_parameters=True)
    assert isinstance(system.S, Variable)


def test_reaction_id_in_math_is_the_net_rate_of_a_split_reaction():
    body = _DECAY.replace(
        _math("<apply><times/><ci> k </ci><ci> A </ci></apply>"), _infix("k*A - k*B")
    )
    body += f"""
    <listOfParameters>{_K}<parameter id="flux" constant="false"/></listOfParameters>
    <listOfRules>
      <assignmentRule variable="flux">{_math("<ci> R1 </ci>")}</assignmentRule>
    </listOfRules>"""
    system = loads(_sbml(body), name="model")
    assert isinstance(system.R1__reverse, MassAction)
    result = (
        Simulator(system)
        .with_transform({"A": system.A, "B": system.B, "flux": system.flux})
        .solve(save_at=np.linspace(0, 2, 5))
    )
    np.testing.assert_allclose(result["flux"], 0.5 * (result["A"] - result["B"]))


@mark.parametrize("law", ["k1 * A * B^2 - k2 * C", "k1 * A / (k2 + A)"])
def test_imported_reactions_in_subsystem(law):
    Model = _network(law)

    class Big(System):
        x: Variable = initial(default=1.5)
        k: Parameter = assign(default=0.5)
        model = Model(A=x, k1=k)

    inner, outer = _derivatives(Model), _derivatives(Big)
    np.testing.assert_allclose(outer["x"], inner["A"])
    np.testing.assert_allclose(outer["model.B"], inner["B"])
    np.testing.assert_allclose(outer["model.C"], inner["C"])
