from poincare.printing._line_breaks import PAGE_WIDTH, estimate_width

from . import MassAction, System, Variable, initial, model_report, notebook_report
from .latex import latex_reactions, reaction_lines


class Model(System):
    A: Variable = initial(default=1)
    B: Variable = initial(default=0)
    conversion = MassAction(reactants=[A], products=[2 * B], rate=1)


def test_model_report_reactions():
    output = model_report(Model)
    assert "\\subsection{Reactions}" in output
    assert "\\rightarrow" in output


def test_notebook_report_reactions():
    output = notebook_report(Model, show=False)
    assert output.startswith("## Reactions\n\n$$")
    assert "\\rightarrow" in output
    assert "\\[" not in output


def test_reactions_that_fit_are_aligned_at_the_arrow():
    reactions = [("A", "B", "k"), ("A + B", "C", "q")]
    assert reaction_lines(reactions) == [
        [r"A &\rightarrow B,\quad k"],
        [r"A + B &\rightarrow C,\quad q"],
    ]


def test_space_between_reactions():
    class TwoReactions(System):
        A: Variable = initial(default=1)
        B: Variable = initial(default=0)
        forward = MassAction(reactants=[A], products=[B], rate=1)
        backward = MassAction(reactants=[B], products=[A], rate=1)

    for format in ("latex", "markdown"):
        assert latex_reactions(TwoReactions, format=format).count("\\\\[0.6em]") == 1


def test_long_rates_start_at_the_beginning_of_their_own_line():
    rate = " + ".join(["k"] * 40)
    assert estimate_width(rate) > PAGE_WIDTH

    short, long = reaction_lines([("A", "B", "k"), ("A", "C", rate)])
    assert short == [r"&A \rightarrow B,\quad k"]
    assert long[0] == r"&A \rightarrow C"
    assert long[1].startswith("&k + k")
    assert all(line.startswith(r"&\quad") for line in long[2:])
