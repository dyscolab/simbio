from fractions import Fraction
from functools import singledispatch as dispatch

import libsbml
from symbolite import Real
from symbolite.abstract import boolean, real
from symbolite.core.function import BinaryOperator
from symbolite.core.value import Value, Name
from symbolite.core.call import Call
from symbolite.core.symbolite_object import get_symbolite_info

from .symbol import rate_of

mapper = {
    real.add: libsbml.AST_PLUS,
    real.sub: libsbml.AST_MINUS,
    real.neg: libsbml.AST_MINUS,
    real.mul: libsbml.AST_TIMES,
    real.truediv: libsbml.AST_DIVIDE,
    real.pow_op: libsbml.AST_POWER,
    "libsbml.AST_INTEGER": libsbml.AST_INTEGER,
    "libsbml.AST_REAL": libsbml.AST_REAL,
    "libsbml.AST_REAL_E": libsbml.AST_REAL_E,
    "AST_RATIONAL": libsbml.AST_RATIONAL,
    "libsbml.AST_NAME": libsbml.AST_NAME,
    "AST_NAME_AVOGADRO": libsbml.AST_NAME_AVOGADRO,
    "libsbml.AST_NAME_TIME": libsbml.AST_NAME_TIME,
    real.e: libsbml.AST_CONSTANT_E,
    False: libsbml.AST_CONSTANT_FALSE,
    real.pi: libsbml.AST_CONSTANT_PI,
    True: libsbml.AST_CONSTANT_TRUE,
    "AST_LAMBDA": libsbml.AST_LAMBDA,
    "AST_FUNCTION": libsbml.AST_FUNCTION,
    real.abs: libsbml.AST_FUNCTION_ABS,
    real.acos: libsbml.AST_FUNCTION_ARCCOS,
    real.acosh: libsbml.AST_FUNCTION_ARCCOSH,
    "AST_FUNCTION_ARCCOT": libsbml.AST_FUNCTION_ARCCOT,
    "AST_FUNCTION_ARCCOTH": libsbml.AST_FUNCTION_ARCCOTH,
    "AST_FUNCTION_ARCCSC": libsbml.AST_FUNCTION_ARCCSC,
    "AST_FUNCTION_ARCCSCH": libsbml.AST_FUNCTION_ARCCSCH,
    "AST_FUNCTION_ARCSEC": libsbml.AST_FUNCTION_ARCSEC,
    "AST_FUNCTION_ARCSECH": libsbml.AST_FUNCTION_ARCSECH,
    real.asin: libsbml.AST_FUNCTION_ARCSIN,
    real.asinh: libsbml.AST_FUNCTION_ARCSINH,
    real.atan: libsbml.AST_FUNCTION_ARCTAN,
    real.atanh: libsbml.AST_FUNCTION_ARCTANH,
    real.ceil: libsbml.AST_FUNCTION_CEILING,
    real.cos: libsbml.AST_FUNCTION_COS,
    real.cosh: libsbml.AST_FUNCTION_COSH,
    "AST_FUNCTION_COT": libsbml.AST_FUNCTION_COT,
    "AST_FUNCTION_COTH": libsbml.AST_FUNCTION_COTH,
    "AST_FUNCTION_CSC": libsbml.AST_FUNCTION_CSC,
    "AST_FUNCTION_CSCH": libsbml.AST_FUNCTION_CSCH,
    "AST_FUNCTION_DELAY": libsbml.AST_FUNCTION_DELAY,
    real.exp: libsbml.AST_FUNCTION_EXP,
    real.factorial: libsbml.AST_FUNCTION_FACTORIAL,
    real.floor: libsbml.AST_FUNCTION_FLOOR,
    real.log: libsbml.AST_FUNCTION_LN,
    real.log10: libsbml.AST_FUNCTION_LOG,
    real.piecewise: libsbml.AST_FUNCTION_PIECEWISE,
    real.pow: libsbml.AST_FUNCTION_POWER,
    real.sqrt: libsbml.AST_FUNCTION_ROOT,
    "AST_FUNCTION_SEC": libsbml.AST_FUNCTION_SEC,
    "AST_FUNCTION_SECH": libsbml.AST_FUNCTION_SECH,
    real.sin: libsbml.AST_FUNCTION_SIN,
    real.sinh: libsbml.AST_FUNCTION_SINH,
    real.tan: libsbml.AST_FUNCTION_TAN,
    real.tanh: libsbml.AST_FUNCTION_TANH,
    real.and_: libsbml.AST_LOGICAL_AND,
    real.invert: libsbml.AST_LOGICAL_NOT,
    real.or_: libsbml.AST_LOGICAL_OR,
    real.xor: libsbml.AST_LOGICAL_XOR,
    boolean.and_: libsbml.AST_LOGICAL_AND,
    boolean.not_: libsbml.AST_LOGICAL_NOT,
    boolean.or_: libsbml.AST_LOGICAL_OR,
    boolean.xor: libsbml.AST_LOGICAL_XOR,
    real.eq: libsbml.AST_RELATIONAL_EQ,
    real.ge: libsbml.AST_RELATIONAL_GEQ,
    real.gt: libsbml.AST_RELATIONAL_GT,
    real.le: libsbml.AST_RELATIONAL_LEQ,
    real.lt: libsbml.AST_RELATIONAL_LT,
    real.ne: libsbml.AST_RELATIONAL_NEQ,
    "AST_END_OF_CORE": libsbml.AST_END_OF_CORE,
    real.max: libsbml.AST_FUNCTION_MAX,
    real.min: libsbml.AST_FUNCTION_MIN,
    "AST_FUNCTION_QUOTIENT": libsbml.AST_FUNCTION_QUOTIENT,
    rate_of: libsbml.AST_FUNCTION_RATE_OF,
    real.fmod: libsbml.AST_FUNCTION_REM,
    "AST_LOGICAL_IMPLIES": libsbml.AST_LOGICAL_IMPLIES,
    "AST_CSYMBOL_FUNCTION": libsbml.AST_CSYMBOL_FUNCTION,
    "AST_DISTRIB_FUNCTION_NORMAL": libsbml.AST_DISTRIB_FUNCTION_NORMAL,
    "AST_DISTRIB_FUNCTION_UNIFORM": libsbml.AST_DISTRIB_FUNCTION_UNIFORM,
    "AST_DISTRIB_FUNCTION_BERNOULLI": libsbml.AST_DISTRIB_FUNCTION_BERNOULLI,
    "AST_DISTRIB_FUNCTION_BINOMIAL": libsbml.AST_DISTRIB_FUNCTION_BINOMIAL,
    "AST_DISTRIB_FUNCTION_CAUCHY": libsbml.AST_DISTRIB_FUNCTION_CAUCHY,
    "AST_DISTRIB_FUNCTION_CHISQUARE": libsbml.AST_DISTRIB_FUNCTION_CHISQUARE,
    "AST_DISTRIB_FUNCTION_EXPONENTIAL": libsbml.AST_DISTRIB_FUNCTION_EXPONENTIAL,
    "AST_DISTRIB_FUNCTION_GAMMA": libsbml.AST_DISTRIB_FUNCTION_GAMMA,
    "AST_DISTRIB_FUNCTION_LAPLACE": libsbml.AST_DISTRIB_FUNCTION_LAPLACE,
    "AST_DISTRIB_FUNCTION_LOGNORMAL": libsbml.AST_DISTRIB_FUNCTION_LOGNORMAL,
    "AST_DISTRIB_FUNCTION_POISSON": libsbml.AST_DISTRIB_FUNCTION_POISSON,
    "AST_DISTRIB_FUNCTION_RAYLEIGH": libsbml.AST_DISTRIB_FUNCTION_RAYLEIGH,
    "AST_LINEAR_ALGEBRA_VECTOR": libsbml.AST_LINEAR_ALGEBRA_VECTOR,
    "AST_LINEAR_ALGEBRA_SELECTOR": libsbml.AST_LINEAR_ALGEBRA_SELECTOR,
    "AST_LINEAR_ALGEBRA_MATRIX": libsbml.AST_LINEAR_ALGEBRA_MATRIX,
    "AST_LINEAR_ALGEBRA_MATRIXROW": libsbml.AST_LINEAR_ALGEBRA_MATRIXROW,
    "AST_LINEAR_ALGEBRA_DETERMINANT": libsbml.AST_LINEAR_ALGEBRA_DETERMINANT,
    "AST_LINEAR_ALGEBRA_TRANSPOSE": libsbml.AST_LINEAR_ALGEBRA_TRANSPOSE,
    "AST_LINEAR_ALGEBRA_VECTOR_PRODUCT": libsbml.AST_LINEAR_ALGEBRA_VECTOR_PRODUCT,
    "AST_LINEAR_ALGEBRA_SCALAR_PRODUCT": libsbml.AST_LINEAR_ALGEBRA_SCALAR_PRODUCT,
    "AST_LINEAR_ALGEBRA_OUTER_PRODUCT": libsbml.AST_LINEAR_ALGEBRA_OUTER_PRODUCT,
    "AST_LOGICAL_EXISTS": libsbml.AST_LOGICAL_EXISTS,
    "AST_LOGICAL_FORALL": libsbml.AST_LOGICAL_FORALL,
    "AST_STATISTICS_MEAN": libsbml.AST_STATISTICS_MEAN,
    "AST_STATISTICS_MEDIAN": libsbml.AST_STATISTICS_MEDIAN,
    "AST_STATISTICS_MODE": libsbml.AST_STATISTICS_MODE,
    "AST_STATISTICS_MOMENT": libsbml.AST_STATISTICS_MOMENT,
    "AST_STATISTICS_SDEV": libsbml.AST_STATISTICS_SDEV,
    "AST_STATISTICS_VARIANCE": libsbml.AST_STATISTICS_VARIANCE,
    "AST_STATISTICS_MOMENTABOUT": libsbml.AST_STATISTICS_MOMENTABOUT,
    "AST_SERIES_PRODUCT": libsbml.AST_SERIES_PRODUCT,
    "AST_SERIES_SUM": libsbml.AST_SERIES_SUM,
    "AST_SERIES_LIMIT": libsbml.AST_SERIES_LIMIT,
    "AST_SERIES_TENDSTO": libsbml.AST_SERIES_TENDSTO,
    "AST_ALGEBRA_GCD": libsbml.AST_ALGEBRA_GCD,
    "AST_ALGEBRA_CONJUGATE": libsbml.AST_ALGEBRA_CONJUGATE,
    "AST_ALGEBRA_ARG": libsbml.AST_ALGEBRA_ARG,
    "AST_ALGEBRA_REAL": libsbml.AST_ALGEBRA_REAL,
    "AST_ALGEBRA_IMAGINARY": libsbml.AST_ALGEBRA_IMAGINARY,
    "AST_ALGEBRA_LCM": libsbml.AST_ALGEBRA_LCM,
    "AST_RELATIONS_EQUIVALENT": libsbml.AST_RELATIONS_EQUIVALENT,
    "AST_RELATIONS_APPROX": libsbml.AST_RELATIONS_APPROX,
    "AST_RELATIONS_FACTOROF": libsbml.AST_RELATIONS_FACTOROF,
    "AST_CALCULUS_INT": libsbml.AST_CALCULUS_INT,
    "AST_CALCULUS_DIFF": libsbml.AST_CALCULUS_DIFF,
    "AST_CALCULUS_PARTIALDIFF": libsbml.AST_CALCULUS_PARTIALDIFF,
    "AST_CALCULUS_LOWLIMIT": libsbml.AST_CALCULUS_LOWLIMIT,
    "AST_CALCULUS_UPLIMIT": libsbml.AST_CALCULUS_UPLIMIT,
    "AST_CALCULUS_DIVERGENCE": libsbml.AST_CALCULUS_DIVERGENCE,
    "AST_CALCULUS_GRAD": libsbml.AST_CALCULUS_GRAD,
    "AST_CALCULUS_CURL": libsbml.AST_CALCULUS_CURL,
    "AST_CALCULUS_LAPLACIAN": libsbml.AST_CALCULUS_LAPLACIAN,
    "AST_SET_THEORY_SET": libsbml.AST_SET_THEORY_SET,
    "AST_SET_THEORY_LIST": libsbml.AST_SET_THEORY_LIST,
    "AST_SET_THEORY_UNION": libsbml.AST_SET_THEORY_UNION,
    "AST_SET_THEORY_INTERSECT": libsbml.AST_SET_THEORY_INTERSECT,
    "AST_SET_THEORY_IN": libsbml.AST_SET_THEORY_IN,
    "AST_SET_THEORY_NOTIN": libsbml.AST_SET_THEORY_NOTIN,
    "AST_SET_THEORY_SUBSET": libsbml.AST_SET_THEORY_SUBSET,
    "AST_SET_THEORY_PRSUBSET": libsbml.AST_SET_THEORY_PRSUBSET,
    "AST_SET_THEORY_NOTSUBSET": libsbml.AST_SET_THEORY_NOTSUBSET,
    "AST_SET_THEORY_NOTPRSUBSET": libsbml.AST_SET_THEORY_NOTPRSUBSET,
    "AST_SET_THEORY_SETDIFF": libsbml.AST_SET_THEORY_SETDIFF,
    "AST_SET_THEORY_CARD": libsbml.AST_SET_THEORY_CARD,
    "AST_SET_THEORY_CARTESIANPRODUCT": libsbml.AST_SET_THEORY_CARTESIANPRODUCT,
    "AST_CONSTANT_IMAGINARYI": libsbml.AST_CONSTANT_IMAGINARYI,
    "AST_CONSTANTS_INTEGERS": libsbml.AST_CONSTANTS_INTEGERS,
    "AST_CONSTANTS_REALS": libsbml.AST_CONSTANTS_REALS,
    "AST_CONSTANTS_RATIONALS": libsbml.AST_CONSTANTS_RATIONALS,
    "AST_CONSTANTS_NATURALNUMBERS": libsbml.AST_CONSTANTS_NATURALNUMBERS,
    "AST_CONSTANTS_COMPLEXES": libsbml.AST_CONSTANTS_COMPLEXES,
    "AST_CONSTANTS_PRIMES": libsbml.AST_CONSTANTS_PRIMES,
    "AST_CONSTANTS_EMPTYSET": libsbml.AST_CONSTANTS_EMPTYSET,
    "AST_CONSTANTS_EULERGAMMA": libsbml.AST_CONSTANTS_EULERGAMMA,
    "AST_BASIC_CONTENT_INTERVAL": libsbml.AST_BASIC_CONTENT_INTERVAL,
    "AST_BASIC_CONTENT_INVERSE": libsbml.AST_BASIC_CONTENT_INVERSE,
    "AST_BASIC_CONTENT_CONDITION": libsbml.AST_BASIC_CONTENT_CONDITION,
    "AST_BASIC_CONTENT_DECLARE": libsbml.AST_BASIC_CONTENT_DECLARE,
    "AST_BASIC_CONTENT_COMPOSE": libsbml.AST_BASIC_CONTENT_COMPOSE,
    "AST_BASIC_CONTENT_IDENT": libsbml.AST_BASIC_CONTENT_IDENT,
    "AST_BASIC_CONTENT_DOMAIN": libsbml.AST_BASIC_CONTENT_DOMAIN,
    "AST_BASIC_CONTENT_CODOMAIN": libsbml.AST_BASIC_CONTENT_CODOMAIN,
    "AST_BASIC_CONTENT_IMAGE": libsbml.AST_BASIC_CONTENT_IMAGE,
    "AST_BASIC_CONTENT_DOMAINOFAPPLICATION": libsbml.AST_BASIC_CONTENT_DOMAINOFAPPLICATION,
    "AST_UNKNOWN": libsbml.AST_UNKNOWN,
}  # type: ignore


@dispatch
def to_mathML(x):
    try:
        return mapper[x]
    except KeyError:
        raise NotImplementedError(f"got type {type(x)}")


@to_mathML.register
def bool_to_mathML(x: bool):
    return libsbml.ASTNode(
        libsbml.AST_CONSTANT_TRUE if x else libsbml.AST_CONSTANT_FALSE
    )


@to_mathML.register
def int_to_mathML(x: int):
    node = libsbml.ASTNode(libsbml.AST_INTEGER)
    node.setValue(x)
    return node


@to_mathML.register
def float_to_mathML(x: float):
    node = libsbml.ASTNode(libsbml.AST_REAL)
    node.setValue(x)
    return node


@to_mathML.register
def fraction_to_mathML(x: Fraction):
    node = libsbml.ASTNode(libsbml.AST_RATIONAL)
    node.setValue(x.numerator, x.denominator)
    return node


@to_mathML.register
def value_to_mathML(x: Value):
    value  = get_symbolite_info(x).value
    if isinstance(value, Name):
        node = libsbml.ASTNode(libsbml.AST_NAME)
        node.setId(str(x))
        node.setName(value.name)
        return node
    elif isinstance(value, Call):
        callinfo = get_symbolite_info(value)
        if len(callinfo.kwargs_items) > 0:
            raise NotImplementedError("mathML does not support functions with kwargs")

        node = libsbml.ASTNode(to_mathML(callinfo.func))
        for arg in callinfo.args:
            node.addChild(to_mathML(arg))
        return node
    else:
        return to_mathML(value)

# @to_mathML.register
# def binop_to_mathML(x: BinaryOperator):
#     #
#     raise NotImplementedError(f"got type {type(BinaryOperator)}")