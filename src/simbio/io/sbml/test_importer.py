import math
import warnings

import libsbml
import numpy as np
from pytest import mark, param, raises, warns

from ... import Parameter, Simulator, Variable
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
