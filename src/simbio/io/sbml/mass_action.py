"""Recognize kinetic laws that follow mass action.

SBML gives the rate of a reaction as an expression. A law follows mass action if
it is the product of the reactants, each one raised to its stoichiometry, and of a
coefficient that does not depend on variables or time.

The same law can be written in many ways, so it is first expanded into a `Law`: the
signed coefficients of each product of variables. For example, `c * (k1*A*B**2 - k2*C)`
is `{A*B**2: [(+1, c*k1)], C: [(-1, c*k2)]}`. The products can then be compared with the
stoichiometry, and a negative sign tells a reverse reaction from an extra term.

The `_*_laws` functions do not calculate values. They give the `Law` of an operation from
those of its operands, or None if the result cannot be mass action.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from fractions import Fraction
from typing import Any

from poincare.types import Derivative
from symbolite.abstract import real
from symbolite.ops import yield_named
from symbolite.ops.traversal import KEEP, Layer, fold

from ... import (
    Constant,
    Independent,
    MassAction,
    Parameter,
    RateLaw,
    Reactant,
    Variable,
)

# Variables and their exponents.
Monomial = frozenset[tuple[Variable, int]]
# An expanded expression: the terms of each monomial, as their sign and coefficient.
# The coefficients are kept as they are written in the model.
Law = dict[Monomial, list[tuple[int, Any]]]

_ONE: Monomial = frozenset()
# An expression that does not depend on variables or time, to be kept as it is.
_CONSTANT = object()
# A law with more monomials cannot be mass action, not even a reversible one.
_MAX_MONOMIALS = 2


def to_mass_action(
    reaction: RateLaw, *, split_reversible: bool = True
) -> tuple[MassAction, ...] | None:
    """Equivalent MassAction reactions, or None if the law does not follow mass action.

    A law with the form `forward * reactants - reverse * products` gives two reactions,
    unless `split_reversible` is False.
    """
    reactants = _integer_stoichiometry(reaction.reactants)
    products = _integer_stoichiometry(reaction.products)
    if reactants is None or products is None:
        return None
    law = fold(reaction.rate_law, _combine, visit=_visit)
    if law is None:
        return None

    forward, reverse = _monomial(reactants), _monomial(products)
    if law.keys() == {forward}:
        rate = _add_terms(law[forward])
        if rate is None:
            return None
        return (_mass_action(reactants, products, rate),)
    if split_reversible and law.keys() == {forward, reverse}:
        rate = _add_terms(law[forward])
        reverse_rate = _add_terms(_negate_terms(law[reverse]))
        if rate is None or reverse_rate is None:
            return None
        return (
            _mass_action(reactants, products, rate),
            _mass_action(products, reactants, reverse_rate),
        )
    return None


def _mass_action(
    reactants: Iterable[tuple[Variable, int]],
    products: Iterable[tuple[Variable, int]],
    rate: Any,
) -> MassAction:
    return MassAction(
        reactants=[Reactant(v, st) for v, st in reactants],
        products=[Reactant(v, st) for v, st in products],
        rate=rate,
    )


def _integer_stoichiometry(
    reactants: Sequence[Reactant],
) -> list[tuple[Variable, int]] | None:
    # libsbml gives floats, but x**2.0 has worse derivatives than x**2.
    result = []
    for r in reactants:
        if r.stoichiometry <= 0 or r.stoichiometry != int(r.stoichiometry):
            return None
        result.append((r.variable, int(r.stoichiometry)))
    return result


def _monomial(powers: Iterable[tuple[Variable, int]]) -> Monomial:
    exponents: Counter[Variable] = Counter()
    for variable, exponent in powers:
        exponents[variable] += exponent
    return frozenset(exponents.items())


def _depends_on_state(node: Any) -> bool:
    """Whether a component changes with variables or time, also through its default."""
    pending, seen = [node], set()
    while pending:
        node = pending.pop()
        if isinstance(node, Variable | Derivative | Independent):
            return True
        # Circular definitions are reported when compiling the model.
        if isinstance(node, Parameter | Constant) and id(node) not in seen:
            seen.add(id(node))
            pending.extend(yield_named(node.default))
    return False


def _visit(node: Any) -> Any:
    match node:
        case Variable():
            return {frozenset({(node, 1)}): [(1, 1)]}
        case Parameter() | Constant() | Independent() | Derivative():
            return None if _depends_on_state(node) else {_ONE: [(1, node)]}
        case int() | float() | Fraction() if node < 0:
            return {_ONE: [(-1, -node)]}
        case int() | float() | Fraction():
            return {_ONE: [(1, node)]}
        case _:
            return KEEP


def _combine(layer: Layer, children: tuple[Any, ...]) -> Law | object | None:
    """Law of an expression from those of its parts, or None if it is not polynomial."""
    if any(x is None for x in children):
        return None
    match layer.kind:
        case "value":
            (law,) = children
            return {_ONE: [(1, layer.data)]} if law is _CONSTANT else law
        case "call":
            func, args = children[0], children[1:]
            law = _combine_laws(func, args)
            if law is not None:
                return law if len(law) <= _MAX_MONOMIALS else None
            children = args
        case "atom":
            # Functions are needed to combine their arguments.
            return layer.data
    return _CONSTANT if all(map(_is_constant, children)) else None


def _is_constant(law: Any) -> bool:
    return not isinstance(law, dict) or law.keys() == {_ONE}


def _combine_laws(func: Any, args: tuple[Any, ...]) -> Law | None:
    """Law of `func(*args)`, or None if it has no rule or the result is a constant."""
    if not all(isinstance(x, dict) for x in args):
        return None
    if all(_is_constant(x) and all(s > 0 for s, _ in x[_ONE]) for x in args):
        # Keep the expression as it is, except for the sign.
        return _negate_law(args[0]) if func is real.neg else None

    if func is real.pos:
        return args[0]
    if func is real.neg:
        return _negate_law(args[0])
    if func is real.add:
        return _add_laws(*args)
    if func is real.sub:
        return _add_laws(args[0], _negate_law(args[1]))
    if func is real.mul:
        return _multiply_laws(*args)
    if func is real.truediv:
        return _divide_laws(*args)
    if func is real.pow_op or func is real.pow:
        return _power_laws(*args)
    return None


def _negate_terms(terms: list[tuple[int, Any]]) -> list[tuple[int, Any]]:
    return [(-sign, coefficient) for sign, coefficient in terms]


def _negate_law(law: Law) -> Law:
    return {monomial: _negate_terms(terms) for monomial, terms in law.items()}


def _add_laws(a: Law, b: Law) -> Law:
    result = dict(a)
    for monomial, terms in b.items():
        result[monomial] = result.get(monomial, []) + terms
    return result


def _multiply_laws(a: Law, b: Law) -> Law:
    result: Law = {}
    for m1, terms1 in a.items():
        for m2, terms2 in b.items():
            result.setdefault(_monomial((*m1, *m2)), []).extend(
                (s1 * s2, c2 if _is_one(c1) else c1 if _is_one(c2) else c1 * c2)
                for s1, c1 in terms1
                for s2, c2 in terms2
            )
    return result


def _divide_laws(a: Law, b: Law) -> Law | None:
    if not _is_constant(b) or len(b[_ONE]) > 1:
        return None
    ((sign, divisor),) = b[_ONE]
    if _is_one(divisor):
        return a if sign > 0 else _negate_law(a)
    return {
        monomial: [(sign * s, c / divisor) for s, c in terms]
        for monomial, terms in a.items()
    }


def _power_laws(base: Law, exponent: Law) -> Law | None:
    if not _is_constant(exponent) or len(exponent[_ONE]) > 1 or len(base) > 1:
        return None
    ((exponent_sign, n),) = exponent[_ONE]
    ((monomial, terms),) = base.items()
    if (
        exponent_sign < 0
        or not isinstance(n, int | float)
        or n != int(n)
        or n == 0
        or len(terms) > 1
    ):
        return None
    n = int(n)
    ((sign, coefficient),) = terms
    return {
        frozenset((v, e * n) for v, e in monomial): [
            (sign**n, 1 if _is_one(coefficient) else coefficient**n)
        ]
    }


def _is_one(x: Any) -> bool:
    return isinstance(x, int | float | Fraction) and x == 1


def _add_terms(terms: list[tuple[int, Any]]) -> Any:
    """Sum of the terms, or None if all of them are negative."""
    positive = [c for sign, c in terms if sign > 0]
    if len(positive) == 0:
        return None
    result = positive[0]
    for c in positive[1:]:
        result = result + c
    for sign, c in terms:
        if sign < 0:
            result = result - c
    return result
