import functools
import itertools
import operator
from collections import ChainMap
from fractions import Fraction

import libsbml
from libsbml import ASTNode
from symbolite.abstract import Boolean, real
from symbolite.core.symbolite_object import get_symbolite_info
from symbolite.core.value import Value

from ..substitute_by_name import substitute_by_name
from .symbol import MathMLSpecialSymbol, MathMLSymbol, rate_of


def as_symbol(node: libsbml.ASTNode):
    return MathMLSymbol(node.getName())


def as_special_symbol(node: libsbml.ASTNode):
    return MathMLSpecialSymbol(node.getName())


def get_value(cast_to: type):
    def getter(x: ASTNode):
        value = x.getValue()
        return cast_to(value)

    return getter


def get_fraction(node: ASTNode):
    return Fraction(node.getNumerator(), node.getDenominator())


def power(func):
    def impl(base, exponent):
        # Numbers are real by default in MathML, so x**2 is usually read as x**2.0,
        # which symbolic libraries do not treat as a polynomial.
        if isinstance(exponent, float) and exponent.is_integer():
            exponent = int(exponent)
        return func(base, exponent)

    return impl


def minus(*args):
    if len(args) == 1:
        (arg,) = args
        return -arg if isinstance(arg, int | float | Fraction) else real.neg(arg)
    elif len(args) == 2:
        return real.sub(*args)
    else:
        raise TypeError("Received AST_MINUS with more than 2 children.")


def root(*args):
    match args:
        case (arg,) | (2, arg):
            return real.sqrt(arg)
        case (exp, arg):
            return real.pow_op(arg, real.truediv(1, exp))
        case _:
            raise TypeError(f"unexpected number of arguments: {len(args)}")


def log(*args):
    match args:
        case (10, x) | (x,):
            return real.log10(x)
        case _:
            raise TypeError(f"unexpected arguments for log: {args}")


def quotient(dividend, divisor):
    # MathML rounds towards zero: the remainder has the sign of the dividend.
    return real.trunc(real.truediv(dividend, divisor))


def _is_condition(x) -> bool:
    return isinstance(x, Boolean | bool)


def as_condition(x):
    """A condition from MathML, where a number is true if it is not zero."""
    if _is_condition(x):
        return x
    if isinstance(x, int | float | Fraction):
        return x != 0
    return real.ne(x, 0)


def as_number(x):
    """A number from MathML, where true is 1 and false is 0."""
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, Boolean):
        return real.piecewise((1, x), 0)
    return x


def piecewise(*args):
    """MathML piecewise: value, condition pairs, then an optional otherwise value.

    If every value is a condition, the result is a condition too, written with
    and, or and not.
    """
    pieces = list(zip(args[0::2], map(as_condition, args[1::2])))
    otherwise = args[-1] if len(args) % 2 == 1 else None
    values = [v for v, _ in pieces] + ([] if otherwise is None else [otherwise])
    if all(_is_condition(v) for v in values):
        # Undefined when no condition holds: take false.
        result = False if otherwise is None else otherwise
        for value, condition in reversed(pieces):
            result = _or(_and(condition, value), _and(logical_not(condition), result))
        return result
    if otherwise is None:
        # Undefined when no condition holds.
        otherwise = real.nan
    return real.piecewise(*((as_number(v), c) for v, c in pieces), as_number(otherwise))


def _and(a, b):
    """a and b, without literal true or false operands."""
    for x, y in ((a, b), (b, a)):
        if x is True:
            return y
        if x is False:
            return False
    return a & b


def _or(a, b):
    """a or b, without literal true or false operands."""
    for x, y in ((a, b), (b, a)):
        if x is False:
            return y
        if x is True:
            return True
    return a | b


def chained(compare):
    """A MathML relation with several arguments holds between each pair in turn."""

    def impl(*args):
        pairs = [compare(a, b) for a, b in itertools.pairwise(args)]
        return functools.reduce(operator.and_, pairs)

    return impl


def logical(boolean_op):
    """A logical operator, where a number is true if it is not zero."""

    def impl(*args):
        return functools.reduce(boolean_op, map(as_condition, args))

    return impl


def logical_not(arg):
    arg = as_condition(arg)
    return (not arg) if isinstance(arg, bool) else ~arg


def reduced(func):
    def impl(*args):
        return functools.reduce(func, args)

    return impl


mapper = {
    libsbml.AST_PLUS: real.add,
    libsbml.AST_MINUS: minus,
    libsbml.AST_TIMES: real.mul,
    libsbml.AST_DIVIDE: real.truediv,
    libsbml.AST_POWER: power(real.pow_op),
    libsbml.AST_INTEGER: get_value(int),
    libsbml.AST_REAL: get_value(float),
    libsbml.AST_REAL_E: get_value(float),
    libsbml.AST_RATIONAL: get_fraction,
    libsbml.AST_NAME: as_symbol,
    libsbml.AST_NAME_AVOGADRO: "AST_NAME_AVOGADRO",
    libsbml.AST_NAME_TIME: as_special_symbol,
    libsbml.AST_CONSTANT_E: real.e,
    libsbml.AST_CONSTANT_FALSE: False,
    libsbml.AST_CONSTANT_PI: real.pi,
    libsbml.AST_CONSTANT_TRUE: True,
    libsbml.AST_LAMBDA: "AST_LAMBDA",
    libsbml.AST_FUNCTION: "AST_FUNCTION",
    libsbml.AST_FUNCTION_ABS: real.abs,
    libsbml.AST_FUNCTION_ARCCOS: real.acos,
    libsbml.AST_FUNCTION_ARCCOSH: real.acosh,
    libsbml.AST_FUNCTION_ARCCOT: "AST_FUNCTION_ARCCOT",
    libsbml.AST_FUNCTION_ARCCOTH: "AST_FUNCTION_ARCCOTH",
    libsbml.AST_FUNCTION_ARCCSC: "AST_FUNCTION_ARCCSC",
    libsbml.AST_FUNCTION_ARCCSCH: "AST_FUNCTION_ARCCSCH",
    libsbml.AST_FUNCTION_ARCSEC: "AST_FUNCTION_ARCSEC",
    libsbml.AST_FUNCTION_ARCSECH: "AST_FUNCTION_ARCSECH",
    libsbml.AST_FUNCTION_ARCSIN: real.asin,
    libsbml.AST_FUNCTION_ARCSINH: real.asinh,
    libsbml.AST_FUNCTION_ARCTAN: real.atan,
    libsbml.AST_FUNCTION_ARCTANH: real.atanh,
    libsbml.AST_FUNCTION_CEILING: real.ceil,
    libsbml.AST_FUNCTION_COS: real.cos,
    libsbml.AST_FUNCTION_COSH: real.cosh,
    libsbml.AST_FUNCTION_COT: "AST_FUNCTION_COT",
    libsbml.AST_FUNCTION_COTH: "AST_FUNCTION_COTH",
    libsbml.AST_FUNCTION_CSC: "AST_FUNCTION_CSC",
    libsbml.AST_FUNCTION_CSCH: "AST_FUNCTION_CSCH",
    libsbml.AST_FUNCTION_DELAY: "AST_FUNCTION_DELAY",
    libsbml.AST_FUNCTION_EXP: real.exp,
    libsbml.AST_FUNCTION_FACTORIAL: real.factorial,
    libsbml.AST_FUNCTION_FLOOR: real.floor,
    libsbml.AST_FUNCTION_LN: real.log,
    libsbml.AST_FUNCTION_LOG: log,
    libsbml.AST_FUNCTION_PIECEWISE: piecewise,
    libsbml.AST_FUNCTION_POWER: power(real.pow),
    libsbml.AST_FUNCTION_ROOT: root,
    libsbml.AST_FUNCTION_SEC: "AST_FUNCTION_SEC",
    libsbml.AST_FUNCTION_SECH: "AST_FUNCTION_SECH",
    libsbml.AST_FUNCTION_SIN: real.sin,
    libsbml.AST_FUNCTION_SINH: real.sinh,
    libsbml.AST_FUNCTION_TAN: real.tan,
    libsbml.AST_FUNCTION_TANH: real.tanh,
    libsbml.AST_LOGICAL_AND: logical(operator.and_),
    libsbml.AST_LOGICAL_NOT: logical_not,
    libsbml.AST_LOGICAL_OR: logical(operator.or_),
    libsbml.AST_LOGICAL_XOR: logical(operator.xor),
    libsbml.AST_RELATIONAL_EQ: chained(real.eq),
    libsbml.AST_RELATIONAL_GEQ: chained(real.ge),
    libsbml.AST_RELATIONAL_GT: chained(real.gt),
    libsbml.AST_RELATIONAL_LEQ: chained(real.le),
    libsbml.AST_RELATIONAL_LT: chained(real.lt),
    libsbml.AST_RELATIONAL_NEQ: real.ne,
    libsbml.AST_END_OF_CORE: "AST_END_OF_CORE",
    libsbml.AST_FUNCTION_MAX: real.max,
    libsbml.AST_FUNCTION_MIN: real.min,
    libsbml.AST_FUNCTION_QUOTIENT: quotient,
    libsbml.AST_FUNCTION_RATE_OF: rate_of,
    libsbml.AST_FUNCTION_REM: real.fmod,
    libsbml.AST_LOGICAL_IMPLIES: "AST_LOGICAL_IMPLIES",
    libsbml.AST_CSYMBOL_FUNCTION: "AST_CSYMBOL_FUNCTION",
    libsbml.AST_DISTRIB_FUNCTION_NORMAL: "AST_DISTRIB_FUNCTION_NORMAL",
    libsbml.AST_DISTRIB_FUNCTION_UNIFORM: "AST_DISTRIB_FUNCTION_UNIFORM",
    libsbml.AST_DISTRIB_FUNCTION_BERNOULLI: "AST_DISTRIB_FUNCTION_BERNOULLI",
    libsbml.AST_DISTRIB_FUNCTION_BINOMIAL: "AST_DISTRIB_FUNCTION_BINOMIAL",
    libsbml.AST_DISTRIB_FUNCTION_CAUCHY: "AST_DISTRIB_FUNCTION_CAUCHY",
    libsbml.AST_DISTRIB_FUNCTION_CHISQUARE: "AST_DISTRIB_FUNCTION_CHISQUARE",
    libsbml.AST_DISTRIB_FUNCTION_EXPONENTIAL: "AST_DISTRIB_FUNCTION_EXPONENTIAL",
    libsbml.AST_DISTRIB_FUNCTION_GAMMA: "AST_DISTRIB_FUNCTION_GAMMA",
    libsbml.AST_DISTRIB_FUNCTION_LAPLACE: "AST_DISTRIB_FUNCTION_LAPLACE",
    libsbml.AST_DISTRIB_FUNCTION_LOGNORMAL: "AST_DISTRIB_FUNCTION_LOGNORMAL",
    libsbml.AST_DISTRIB_FUNCTION_POISSON: "AST_DISTRIB_FUNCTION_POISSON",
    libsbml.AST_DISTRIB_FUNCTION_RAYLEIGH: "AST_DISTRIB_FUNCTION_RAYLEIGH",
    libsbml.AST_LINEAR_ALGEBRA_VECTOR: "AST_LINEAR_ALGEBRA_VECTOR",
    libsbml.AST_LINEAR_ALGEBRA_SELECTOR: "AST_LINEAR_ALGEBRA_SELECTOR",
    libsbml.AST_LINEAR_ALGEBRA_MATRIX: "AST_LINEAR_ALGEBRA_MATRIX",
    libsbml.AST_LINEAR_ALGEBRA_MATRIXROW: "AST_LINEAR_ALGEBRA_MATRIXROW",
    libsbml.AST_LINEAR_ALGEBRA_DETERMINANT: "AST_LINEAR_ALGEBRA_DETERMINANT",
    libsbml.AST_LINEAR_ALGEBRA_TRANSPOSE: "AST_LINEAR_ALGEBRA_TRANSPOSE",
    libsbml.AST_LINEAR_ALGEBRA_VECTOR_PRODUCT: "AST_LINEAR_ALGEBRA_VECTOR_PRODUCT",
    libsbml.AST_LINEAR_ALGEBRA_SCALAR_PRODUCT: "AST_LINEAR_ALGEBRA_SCALAR_PRODUCT",
    libsbml.AST_LINEAR_ALGEBRA_OUTER_PRODUCT: "AST_LINEAR_ALGEBRA_OUTER_PRODUCT",
    libsbml.AST_LOGICAL_EXISTS: "AST_LOGICAL_EXISTS",
    libsbml.AST_LOGICAL_FORALL: "AST_LOGICAL_FORALL",
    libsbml.AST_STATISTICS_MEAN: "AST_STATISTICS_MEAN",
    libsbml.AST_STATISTICS_MEDIAN: "AST_STATISTICS_MEDIAN",
    libsbml.AST_STATISTICS_MODE: "AST_STATISTICS_MODE",
    libsbml.AST_STATISTICS_MOMENT: "AST_STATISTICS_MOMENT",
    libsbml.AST_STATISTICS_SDEV: "AST_STATISTICS_SDEV",
    libsbml.AST_STATISTICS_VARIANCE: "AST_STATISTICS_VARIANCE",
    libsbml.AST_STATISTICS_MOMENTABOUT: "AST_STATISTICS_MOMENTABOUT",
    libsbml.AST_SERIES_PRODUCT: "AST_SERIES_PRODUCT",
    libsbml.AST_SERIES_SUM: "AST_SERIES_SUM",
    libsbml.AST_SERIES_LIMIT: "AST_SERIES_LIMIT",
    libsbml.AST_SERIES_TENDSTO: "AST_SERIES_TENDSTO",
    libsbml.AST_ALGEBRA_GCD: "AST_ALGEBRA_GCD",
    libsbml.AST_ALGEBRA_CONJUGATE: "AST_ALGEBRA_CONJUGATE",
    libsbml.AST_ALGEBRA_ARG: "AST_ALGEBRA_ARG",
    libsbml.AST_ALGEBRA_REAL: "AST_ALGEBRA_REAL",
    libsbml.AST_ALGEBRA_IMAGINARY: "AST_ALGEBRA_IMAGINARY",
    libsbml.AST_ALGEBRA_LCM: "AST_ALGEBRA_LCM",
    libsbml.AST_RELATIONS_EQUIVALENT: "AST_RELATIONS_EQUIVALENT",
    libsbml.AST_RELATIONS_APPROX: "AST_RELATIONS_APPROX",
    libsbml.AST_RELATIONS_FACTOROF: "AST_RELATIONS_FACTOROF",
    libsbml.AST_CALCULUS_INT: "AST_CALCULUS_INT",
    libsbml.AST_CALCULUS_DIFF: "AST_CALCULUS_DIFF",
    libsbml.AST_CALCULUS_PARTIALDIFF: "AST_CALCULUS_PARTIALDIFF",
    libsbml.AST_CALCULUS_LOWLIMIT: "AST_CALCULUS_LOWLIMIT",
    libsbml.AST_CALCULUS_UPLIMIT: "AST_CALCULUS_UPLIMIT",
    libsbml.AST_CALCULUS_DIVERGENCE: "AST_CALCULUS_DIVERGENCE",
    libsbml.AST_CALCULUS_GRAD: "AST_CALCULUS_GRAD",
    libsbml.AST_CALCULUS_CURL: "AST_CALCULUS_CURL",
    libsbml.AST_CALCULUS_LAPLACIAN: "AST_CALCULUS_LAPLACIAN",
    libsbml.AST_SET_THEORY_SET: "AST_SET_THEORY_SET",
    libsbml.AST_SET_THEORY_LIST: "AST_SET_THEORY_LIST",
    libsbml.AST_SET_THEORY_UNION: "AST_SET_THEORY_UNION",
    libsbml.AST_SET_THEORY_INTERSECT: "AST_SET_THEORY_INTERSECT",
    libsbml.AST_SET_THEORY_IN: "AST_SET_THEORY_IN",
    libsbml.AST_SET_THEORY_NOTIN: "AST_SET_THEORY_NOTIN",
    libsbml.AST_SET_THEORY_SUBSET: "AST_SET_THEORY_SUBSET",
    libsbml.AST_SET_THEORY_PRSUBSET: "AST_SET_THEORY_PRSUBSET",
    libsbml.AST_SET_THEORY_NOTSUBSET: "AST_SET_THEORY_NOTSUBSET",
    libsbml.AST_SET_THEORY_NOTPRSUBSET: "AST_SET_THEORY_NOTPRSUBSET",
    libsbml.AST_SET_THEORY_SETDIFF: "AST_SET_THEORY_SETDIFF",
    libsbml.AST_SET_THEORY_CARD: "AST_SET_THEORY_CARD",
    libsbml.AST_SET_THEORY_CARTESIANPRODUCT: "AST_SET_THEORY_CARTESIANPRODUCT",
    libsbml.AST_CONSTANT_IMAGINARYI: "AST_CONSTANT_IMAGINARYI",
    libsbml.AST_CONSTANTS_INTEGERS: "AST_CONSTANTS_INTEGERS",
    libsbml.AST_CONSTANTS_REALS: "AST_CONSTANTS_REALS",
    libsbml.AST_CONSTANTS_RATIONALS: "AST_CONSTANTS_RATIONALS",
    libsbml.AST_CONSTANTS_NATURALNUMBERS: "AST_CONSTANTS_NATURALNUMBERS",
    libsbml.AST_CONSTANTS_COMPLEXES: "AST_CONSTANTS_COMPLEXES",
    libsbml.AST_CONSTANTS_PRIMES: "AST_CONSTANTS_PRIMES",
    libsbml.AST_CONSTANTS_EMPTYSET: "AST_CONSTANTS_EMPTYSET",
    libsbml.AST_CONSTANTS_EULERGAMMA: "AST_CONSTANTS_EULERGAMMA",
    libsbml.AST_BASIC_CONTENT_INTERVAL: "AST_BASIC_CONTENT_INTERVAL",
    libsbml.AST_BASIC_CONTENT_INVERSE: "AST_BASIC_CONTENT_INVERSE",
    libsbml.AST_BASIC_CONTENT_CONDITION: "AST_BASIC_CONTENT_CONDITION",
    libsbml.AST_BASIC_CONTENT_DECLARE: "AST_BASIC_CONTENT_DECLARE",
    libsbml.AST_BASIC_CONTENT_COMPOSE: "AST_BASIC_CONTENT_COMPOSE",
    libsbml.AST_BASIC_CONTENT_IDENT: "AST_BASIC_CONTENT_IDENT",
    libsbml.AST_BASIC_CONTENT_DOMAIN: "AST_BASIC_CONTENT_DOMAIN",
    libsbml.AST_BASIC_CONTENT_CODOMAIN: "AST_BASIC_CONTENT_CODOMAIN",
    libsbml.AST_BASIC_CONTENT_IMAGE: "AST_BASIC_CONTENT_IMAGE",
    libsbml.AST_BASIC_CONTENT_DOMAINOFAPPLICATION: "AST_BASIC_CONTENT_DOMAINOFAPPLICATION",
    libsbml.AST_UNKNOWN: "AST_UNKNOWN",
}


class mathMLImporter:
    def __init__(self) -> None:
        self.mapper = ChainMap({libsbml.AST_FUNCTION: {}}, mapper)

    def convert(self, node: libsbml.ASTNode):
        func = self.mapper[node.getType()]
        if isinstance(func, str):
            raise NotImplementedError(func)
        elif isinstance(func, dict):
            name = node.getName()
            if name not in func:
                raise NotImplementedError(f"function {name!r} is not defined")
            func = func[name]

        if node.getNumChildren() > 0:
            return func(*self.yield_children(node))
        elif callable(func):
            return func(node)
        else:
            return func

    def yield_children(self, node: libsbml.ASTNode) -> real.Real:
        for i in range(node.getNumChildren()):
            yield self.convert(node.getChild(i))

    def compile_function(self, func_name: str, node: libsbml.ASTNode):
        *params, body = self.yield_children(node)
        param_names = tuple(get_symbolite_name(p) for p in params)

        def func(*args, **kwargs):
            if len(args) > len(param_names):
                raise TypeError(
                    f"{func_name}() takes {len(param_names)} positional arguments but {len(args)} were given"
                )
            mapping = dict(zip(param_names, args))
            for k, v in kwargs.items():
                if k in mapping:
                    raise TypeError(
                        f"{func_name}() got multiple values for argument {k!r}"
                    )
                if k not in param_names:
                    raise TypeError(
                        f"{func_name}() got an unexpected keyword argument {k!r}"
                    )
                mapping[k] = v
            if len(mapping) != len(param_names):
                missing = [p for p in param_names if p not in mapping]
                raise TypeError(
                    f"{func_name}() missing {len(missing)} required positional argument(s): {', '.join(missing)}"
                )
            return substitute_by_name(body, **mapping)

        func.__name__ = func_name
        self.add_function(func_name, func)
        return func

    def add_function(self, name: str, func):
        self.mapper[libsbml.AST_FUNCTION][name] = func


def get_symbolite_name(obj: Value | str) -> str:
    if isinstance(obj, str):
        return obj
    try:
        value = get_symbolite_info(obj).value
        return value.name
    except AttributeError:
        raise TypeError(f"{obj} does not have name, its value is a {type(obj)}")