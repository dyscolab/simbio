# Changelog

## Unreleased

- SBML reactions whose kinetic law follows mass action are imported as `MassAction` instead of `RateLaw`. A reversible one becomes two reactions, `R` (forward) and `R__reverse`; `split_reversible=False` keeps a single `RateLaw` with the net rate. In stochastic simulations, reactions with more than one molecule of a species now use mass action propensities (`k*n*(n-1)` instead of `k*n**2`).
- `constant_species_as_parameters=True` imports the SBML species that nothing in the model changes as `Parameter`s, which lets more reactions be `MassAction`. Both options are in `sbml.load`, `sbml.loads` and `biomodels.load`.
- SBML events are imported as poincare `Event`s. Their assignments use the values at the time of the trigger. Events with a delay or a priority, triggers with `initialValue="false"`, and assignments to compartments raise `NotImplementedError`. `Event` is re-exported from `simbio`.
- SBML and MathML `piecewise` are imported as `real.piecewise`, and exported back. Logical operators (`and`, `or`, `xor`, `not`) give conditions, and relations with more than two arguments (`lt(a, b, c)`) hold pairwise. As in SBML, a number used as a condition is true when it is not zero, and a condition used as a number is 1 or 0.
- fix: MathML `not`, `and`, `or` and `xor` on numbers were imported as bitwise operators.
- The SBML test-suite harness solves with tolerances 100 times stricter than those it compares with, and compares only at the requested times.
- Reports write the rates of long reactions in their own line, leave space between reactions, break lines that do not fit in the page, split long lists of reactions, and escape underscores in names.
- SBML initial assignments can depend on variables, time, reactions and components defined by rules. If a parameter is computed from the initial value of a variable `x`, that value becomes the parameter `x__initial`: change it instead of `x` to update both.
- SBML import no longer rejects models that declare annotation or notes namespaces (RDF, XHTML, CellDesigner, ...). Only SBML packages other than `layout` and `render` raise. Packages unknown to libSBML are ignored with a warning if the model marks them as not required. `ignore_namespaces` takes package names.
- SBML import fails only on libSBML errors, not on warnings, and the error message lists them.
- SBML ids that are Python keywords are imported with a trailing `_` (for example `lambda_`).
- A reaction without a kinetic law gets a rate `Parameter` without a value, named `<reaction id>__rate`.
- Whole-number exponents in SBML and MathML are imported as integers (`x**2` instead of `x**2.0`).
- A reaction id inside SBML math stands for that reaction's rate.
- SBML import supports `max`, `min`, `rem`, `quotient`, `rateOf` and rational numbers (as `Fraction`). Calls to functions that the model does not define raise an error with the function's name.
- Breaking: the simulation integrates the amount of every species in a `Compartment`, so amounts are conserved. Species declared as concentrations are diluted when the volume grows, by an equation or by an event. Before, they kept their concentration, which created matter. Inputs, outputs and transforms still use the quantity of each species. If an event changes a volume and a concentration in it, the new concentration is converted to an amount with the volume from before the event, as in SBML.
- Breaking: a `MassAction` or `RateLaw` with species in different compartments raises `ValueError`. It did not conserve matter if their volumes were different. Use the new `AbsoluteMassAction`, or `AbsoluteRateLaw`, whose rates are amounts per time.
- Breaking: `volume()` creates a `ParameterVolume`, given by a value or by an expression such as `1 + 0.1 * t`. It is a parameter, so it is only in the output if a transform asks for it. A volume with an equation needs `volume(dynamic=True)`, which creates a `VariableVolume`. An event that changes a `ParameterVolume` to an expression of itself, such as `{V: V / 2}`, needs `frozen=True`. `Volume` is now the union of both, for annotations and `isinstance`.
- Reactions and motifs in a `System` inside a `Compartment` use its volume, so the motifs of `simbio.reactions` work with amounts. Added `as_concentration` for the rate laws of motifs.
- A `Compartment` takes `Parameter`s and expressions as initial values of its species and volume.
- A reaction of amounts with a plain `Variable` in a `Compartment` raises `ValueError`, as its units are not defined. Declare the variable as a species.
- Reports show the equation of a concentration in a volume that changes as that of its amount, `1/V d(V A)/dt`.
- Requires an unreleased version of poincare.

## 1.3.1

- Requires poincare 1.3.1. `strip_units` now works on systems whose subsystems contain reactions, including reactions imported from SBML.

## 1.3.0

- Requires poincare 1.3.0.
- Added `notebook_report` to show a model report with a reactions section in marimo or Jupyter notebooks.
- Ships its part of the `dyscolab-modeling` agent skill. `python -m simbio.skill` is an alias of `python -m poincare.skill`.
- `latex_reactions` takes `format="markdown"` to use `$$` display math.
- `substitute_by_name` moved from `simbio.io.sbml` to `simbio.io`.
- fix: SBML and MathML import work on Python < 3.14.
- fix: MathML function definitions are imported correctly.
- fix: the reactions LaTeX block no longer starts with an empty line.

## 1.1.0

- Updated poincare dependency to 1.2.0, brings breaking changes in values, transform and simulator API (with_values/transform/simulator instead of as argument) and in switching warning on wrong simulation units to error.
- `model_report` now includes a reactions section.

## 1.1.0

- Exposed `model_report()` from poincare to generate reports with model's equations, variables and parameters in LaTeX.
- Added support for stochastic simulations with rebop in reactions.
- Update poincare dependency 1o 1.1.0.
