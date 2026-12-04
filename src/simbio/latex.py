from collections.abc import Callable, Mapping
from functools import partial
from typing import Literal

from poincare import System
from poincare.printing.latex import (
    Latex,
    ToLatex,
    default_sections,
    equation_blocks,
    normalize_eq,
)
from poincare.printing.latex import model_report as _model_report
from poincare.printing.notebook_display import Markdown, default_notebook_sections
from poincare.printing.notebook_display import notebook_report as _notebook_report
from poincare.reactions import RateLaw, Reactant


def reaction_to_latex(reaction: RateLaw, latex: ToLatex) -> tuple[Latex, Latex]:
    """Left and right sides of a reaction. The right side includes the rate."""
    lhs = " + ".join(reactant_to_latex(x, latex) for x in reaction.reactants)
    rhs = " + ".join(reactant_to_latex(x, latex) for x in reaction.products)
    rate_law = normalize_eq(reaction.rate_law, latex.transform, base=latex.system)
    return lhs, f"{rhs},\\quad \\text{{rate:}}\\ {rate_law}"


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
    reactions = (reaction_to_latex(x, latex) for x in model._yield(RateLaw))
    return equation_blocks(reactions, format=format, relation="\\rightarrow")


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
