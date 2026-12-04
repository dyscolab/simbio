from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Literal

from poincare import System
from poincare.printing._line_breaks import PAGE_WIDTH, break_lines, estimate_width
from poincare.printing.latex import (
    Latex,
    ToLatex,
    align_blocks,
    default_sections,
    normalize_eq,
)
from poincare.printing.latex import model_report as _model_report
from poincare.printing.notebook_display import Markdown, default_notebook_sections
from poincare.printing.notebook_display import notebook_report as _notebook_report
from poincare.reactions import RateLaw, Reactant


def reaction_to_latex(reaction: RateLaw, latex: ToLatex) -> tuple[Latex, Latex, Latex]:
    """Reactants, products and rate of a reaction."""
    reactants = " + ".join(reactant_to_latex(x, latex) for x in reaction.reactants)
    products = " + ".join(reactant_to_latex(x, latex) for x in reaction.products)
    rate = normalize_eq(reaction.rate_law, latex.transform, base=latex.system)
    return reactants, products, f"\\text{{rate:}}\\ {rate}"


def reactant_to_latex(reactant: Reactant, latex: ToLatex) -> Latex:
    name = normalize_eq(reactant.variable, latex.transform, base=latex.system)
    if reactant.stoichiometry == 1:
        return name
    return f"{reactant.stoichiometry} {name}"


def latex_reactions(
    model: type[System],
    transform: dict | None = None,
    latex: ToLatex | None = None,
    format: Literal["latex", "markdown"] = "latex",
) -> Latex:
    if latex is None:
        transform = transform if transform is not None else {}
        latex = ToLatex(model, transform=transform)
    reactions = [reaction_to_latex(x, latex) for x in model._yield(RateLaw)]
    # Half a line between reactions.
    return align_blocks(reaction_lines(reactions), format=format, spacing="0.6em")


def reaction_lines(
    reactions: Sequence[tuple[Latex, Latex, Latex]],
) -> list[list[Latex]]:
    """Lines of each reaction, aligned at the arrows if each one fits in a line.

    Otherwise, they all start at the beginning of the line,
    and the rates that do not fit next to their reaction go in their own line.
    """
    aligned = [
        (reactants, f"\\rightarrow {products},\\quad {rate}")
        for reactants, products, rate in reactions
    ]
    width = sum(max(map(estimate_width, side), default=0) for side in zip(*aligned))
    if width <= PAGE_WIDTH:
        return [[f"{lhs} &{rhs}"] for lhs, rhs in aligned]

    # Leave space for the indentation of the lines after the first.
    width = PAGE_WIDTH - estimate_width("\\quad")
    groups = []
    for (reactants, products, rate), (lhs, rhs) in zip(reactions, aligned):
        lines = [f"{lhs} {rhs}"]
        if estimate_width(lines[0]) > width:
            lines = [f"{reactants} \\rightarrow {products}", rate]
        groups.append([])
        for line in lines:
            start, *end = break_lines(line, width)
            groups[-1] += [f"&{start}", *(f"&\\quad {x}" for x in end)]
    return groups


def model_report(
    model: type[System],
    path: str | None = None,
    transform: dict | None = None,
    descriptions: dict | None = None,
    standalone: bool = True,
    replace_algebraics: bool = False,
    sections: Mapping[
        str, Callable[[type[System], ToLatex], str]
    ] = {"Reactions": latex_reactions} | default_sections 
) -> Latex | None:
    return _model_report(
        model=model,
        path=path,
        transform=transform,
        descriptions=descriptions,
        standalone=standalone,
        replace_algebraics=replace_algebraics,
        sections=sections,
    )


def notebook_report(
    model: type[System],
    transform: dict | None = None,
    descriptions: dict | None = None,
    replace_algebraics: bool = False,
    sections: Mapping[str, Callable[[type[System], ToLatex], Markdown]] = {
        "Reactions": partial(latex_reactions, format="markdown")
    }
    | default_notebook_sections,
    level: int = 2,
    show: bool = True,
) -> Markdown | None:
    return _notebook_report(
        model=model,
        transform=transform,
        descriptions=descriptions,
        replace_algebraics=replace_algebraics,
        sections=sections,
        level=level,
        show=show,
    )
