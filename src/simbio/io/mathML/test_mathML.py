from fractions import Fraction

import libsbml
from pytest import mark, raises
from symbolite import translate
from symbolite.abstract import boolean, real
from symbolite.impl import libstd

from . import mathMLImporter, to_mathML
from .symbol import MathMLSymbol as Symbol
from .symbol import rate_of

x, y = map(Symbol, ["x", "y"])


@mark.parametrize(
    "expr",
    [
        1,
        x,
        x * y,
        x + y,
        x * 2,
        2 * x,
        2 * x + y,
        x**2,
        x**0.5,
        x ** Fraction(1, 2),
        real.cos(x),
        real.sqrt(x),
        real.max(x, y, 1),
        real.min(x, y),
        real.fmod(x, y),
        rate_of(x),
        x < 1,
        x < y,
        real.piecewise((x, x < 1), y),
        real.piecewise((x, x < 1), (2 * x, x < y), y),
        (x < 1) & (y > 2),
        (x < 1) | (y > 2),
        (x < 1) ^ (y > 2),
        boolean.not_(x < 1),
    ],
)
def test_mathML_roundtrip(expr: Symbol):
    node = to_mathML(expr)
    expr2 = mathMLImporter().convert(node)
    assert expr2 == expr


@mark.parametrize(
    "formula,expected",
    [
        ("(1/2)", 0.5),
        ("max(-5, 2, 1)", 2),
        ("min(3)", 3),
        ("quotient(9, 2)", 4),
        ("quotient(-9, 2)", -4),
        ("rem(9, 2)", 1),
        ("rem(-9, 2)", -1),
        ("piecewise(1, 2 < 1, 3)", 3),
        ("piecewise(1, 0 < 1, 3)", 1),
        ("piecewise(1, 2 < 1, 3, 1 < 2, 4)", 3),
        # Chained relations hold pairwise.
        ("lt(1, 2, 3)", True),
        ("lt(1, 3, 2)", False),
        ("eq(2, 2, 2)", True),
        # Numbers as conditions are true when nonzero.
        ("piecewise(1, 0, 2)", 2),
        ("piecewise(1, 5, 2)", 1),
        ("and(1, 2 > 1)", True),
        ("and(2, 1 > 0)", True),
        ("or(0, 0.5)", True),
        ("xor(2, 3)", False),
        ("not(0)", True),
        ("not(2)", False),
        # Conditions as numbers are 1 or 0.
        ("(2 > 1) + 1", 2),
        # A piecewise with condition values is a condition.
        ("piecewise(1 < 2, 2 < 1, 2 < 1)", False),
        ("piecewise(1 < 2, 1 < 2, 2 < 1)", True),
    ],
)
def test_mathML_values(formula, expected):
    value = mathMLImporter().convert(libsbml.parseL3Formula(formula))
    assert translate(value, libstd) == expected


def test_logical_operators_on_numbers():
    # A number is a condition that is true when it is not zero.
    def convert(formula):
        return mathMLImporter().convert(libsbml.parseL3Formula(formula))

    assert convert("not(x)") == boolean.not_(real.ne(x, 0))
    assert convert("and(x, y > 1)") == real.ne(x, 0) & (y > 1)


@mark.parametrize(
    "formula,expected",
    [("x^2.0", x**2), ("x^-2.0", x**-2), ("x^2.5", x**2.5), ("2.0*x", 2.0 * x)],
)
def test_whole_number_exponents_are_integers(formula, expected):
    value = mathMLImporter().convert(libsbml.parseL3Formula(formula))
    assert repr(value) == repr(expected)  # 2 == 2.0


def test_undefined_function():
    with raises(NotImplementedError, match="'f' is not defined"):
        mathMLImporter().convert(libsbml.parseL3Formula("f(x)"))


def test_compile_function():
    ast = libsbml.parseL3Formula("lambda(a, b, a * b + 2)")
    importer = mathMLImporter()
    func = importer.compile_function("my_func", ast)

    assert func(x, y) == x * y + 2
    assert func(a=x, b=y) == x * y + 2
    assert func(b=y, a=x) == x * y + 2

    with raises(TypeError):
        func(x)
    with raises(TypeError):
        func(x, y, x)


def test_sbml_function_definition():
    from ..sbml import loads

    sbml = """<?xml version="1.0" encoding="UTF-8"?>
<sbml xmlns="http://www.sbml.org/sbml/level3/version2/core" level="3" version="2">
  <model id="test_func_model" name="test_func_model">
    <listOfFunctionDefinitions>
      <functionDefinition id="rate_func">
        <math xmlns="http://www.w3.org/1998/Math/MathML">
          <lambda>
            <bvar><ci> k </ci></bvar>
            <bvar><ci> s </ci></bvar>
            <apply>
              <times/>
              <ci> k </ci>
              <ci> s </ci>
            </apply>
          </lambda>
        </math>
      </functionDefinition>
    </listOfFunctionDefinitions>
    <listOfCompartments>
      <compartment id="c" spatialDimensions="3" size="1" constant="true"/>
    </listOfCompartments>
    <listOfSpecies>
      <species id="S1" compartment="c" initialConcentration="1.0" hasOnlySubstanceUnits="false" boundaryCondition="false" constant="false"/>
      <species id="S2" compartment="c" initialConcentration="0.0" hasOnlySubstanceUnits="false" boundaryCondition="false" constant="false"/>
    </listOfSpecies>
    <listOfParameters>
      <parameter id="k1" value="0.5" constant="true"/>
    </listOfParameters>
    <listOfReactions>
      <reaction id="r1" reversible="false">
        <listOfReactants>
          <speciesReference species="S1" constant="true"/>
        </listOfReactants>
        <listOfProducts>
          <speciesReference species="S2" constant="true"/>
        </listOfProducts>
        <kineticLaw>
          <math xmlns="http://www.w3.org/1998/Math/MathML">
            <apply>
              <ci> rate_func </ci>
              <ci> k1 </ci>
              <ci> S1 </ci>
            </apply>
          </math>
        </kineticLaw>
      </reaction>
    </listOfReactions>
  </model>
</sbml>"""

    model = loads(sbml)
    assert hasattr(model, "S1")
    assert hasattr(model, "S2")
    assert hasattr(model, "r1")

