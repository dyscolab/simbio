# simbio 1.2: chemical reaction networks

simbio models are poincare `System`s. `simbio` re-exports `System`, `Variable`,
`Parameter`, `Constant`, `Independent`, `Simulator`, `initial`, `assign`, the reaction
primitives and `model_report`. It does **not** re-export `SteadyState`, `Oscillations`
or `solvers`, so import those from `poincare`.

## Contents

- [Reactions](#reactions)
- [Reaction motifs](#reaction-motifs)
- [Compartments and volume](#compartments-and-volume)
- [SBML, BioModels and MathML](#sbml-biomodels-and-mathml)
- [Graphs, reports, stochastic runs](#graphs-reports-stochastic-runs)

## Reactions

```python
from simbio import MassAction, RateLaw, AbsoluteRateLaw, System, Variable, Parameter, initial, assign

class Network(System):
    A: Variable = initial(default=1)
    B: Variable = initial(default=1)
    C: Variable = initial(default=0)
    k: Parameter = assign(default=0.5)

    r1 = MassAction(reactants=[2 * A, B], products=[C], rate=k)   # rate = k·A²·B
    r2 = RateLaw(reactants=[C], products=[], rate_law=0.1 * C / (1 + C))  # any rate law
    feed = RateLaw(reactants=[], products=[A], rate_law=0.2)       # zero-order creation
```

- **Stoichiometry by multiplication:** `2 * A` means coefficient 2. Empty `reactants`
  gives creation, and empty `products` gives degradation.
- `MassAction(rate=k)`: the rate law is `k · Π reactant^stoichiometry`, and each species
  changes by `±stoichiometry · rate law`.
- `RateLaw(rate_law=expr)`: you supply the full rate law (Hill, Michaelis–Menten,
  inhibition…), interpreted as concentration/time.
- `AbsoluteRateLaw(rate_law=expr)` and, in newer simbio, `AbsoluteMassAction(rate=k)`: the
  rate is amount/time. They only differ from `RateLaw` and `MassAction` inside a
  `Compartment`, and are the ones to use between compartments.
- **Modulators (catalysts, repressors)** that appear in a rate law but are not consumed
  can be listed on both sides (`reactants=[p], products=[m, p]`). That keeps them visible
  to stochastic simulation and to the reaction graph. For ODEs alone it is optional.
- Reactions combine with plain poincare equations on the same model
  (`x.derive() << ...`). Rates add up.
- A pint quantity as `rate`/`rate_law` is wrapped automatically in a hidden parameter
  named `_<reaction>_rate_law`. Declare a named `Parameter` instead when you want to change
  it with `with_values`.

## Reaction motifs

`simbio.reactions` provides `System`s with `Reactant` fields (link them with keywords):

| Motif | Scheme | Arguments |
| --- | --- | --- |
| `Creation` | ∅ → A | `A, rate` |
| `AutoCreation` | A → 2A | `A, rate` |
| `Destruction` | A → ∅ | `A, rate` |
| `Conversion` | A → B | `A, B, rate` |
| `Synthesis` | A + B → AB | `A, B, AB, rate` |
| `Dissociation` | AB → A + B | `AB, A, B, rate` |
| `ReversibleSynthesis` | A + B ⇌ AB | `A, B, AB, forward_rate, reverse_rate` |
| `Equilibration` | A ⇌ B | `A, B, forward_rate, reverse_rate` |
| `CatalyzeConvert` | A + B ⇌ A:B → P | `A, B, AB, P, forward_rate, reverse_rate, conversion_rate` |
| `MichaelisMenten` | E + S ⇌ ES → E + P (mass action) | `E, S, ES, P, forward_rate, reverse_rate, catalytic_rate` |
| `MichaelisMentenEqApprox` | S → P, `v = Vmax·S/(Kd + S)` | `S, P, maximum_velocity, dissociation_constant` |
| `MichaelisMentenQuasiSSAprox` | S → P, `v = Vmax·S/(Km + S)` | `S, P, maximum_velocity, michaelis_constant` |

```python
from simbio.reactions import Destruction, ReversibleSynthesis, Synthesis

class Model(System):
    A: Variable = initial(default=10)
    B: Variable = initial(default=5)
    AB: Variable = initial(default=0)
    binding = ReversibleSynthesis(A=A, B=B, AB=AB, forward_rate=1, reverse_rate=0.1)
    decay = Destruction(A=AB, rate=0.01)
    dimer = Synthesis(A=2 * A, B=B, AB=AB, rate=2)   # scale stoichiometry from outside
```

All motif kinetics are mass action unless stated otherwise. `MichaelisMenten.to_eq_approx()`
and `to_qss_approx()` raise `NotImplementedError` in 1.2.0.

**Writing your own motif:** declare `Reactant` fields with `reaction_initial()` and rates
with `assign()`, then combine them with `MassAction`/`RateLaw`. Use `S.variable` in rate
law expressions:

```python
from simbio import Reactant, reaction_initial

class HillActivation(System):
    """Activator X drives ∅ -> Y with a Hill rate law."""
    X: Reactant = reaction_initial()
    Y: Reactant = reaction_initial()
    vmax: Parameter = assign(default=1)
    K: Parameter = assign(default=1)
    n: Parameter = assign(default=2)
    reaction = RateLaw(reactants=[X], products=[X, Y],
                       rate_law=vmax * X.variable**n / (K**n + X.variable**n))
```

## Compartments and volume

```python
from simbio import (Compartment, Species, Volume, amount, concentration, volume,
                    MassAction, RateLaw, AbsoluteRateLaw, Parameter, assign)
# newer: AbsoluteMassAction, as_concentration, ParameterVolume, VariableVolume

class Cell(Compartment):
    V: Volume = volume(default=2 * u.L)              # exactly one Volume per Compartment
    A: Species = concentration(default=2 * u.mM)     # a concentration
    B: Species = amount(default=3 * u.mmol)          # an amount
    AB: Species = concentration(default=0 * u.mM)
    kon: Parameter = assign(default=1 / u.mM / u.s)
    binding = MassAction(reactants=[A, B], products=[AB], rate=kon)
```

In newer simbio (not on PyPI yet), the simulation integrates the **amount** of every
species in a `Compartment`, so amounts are conserved. The species is still what you
declared, a concentration or an amount, in rate laws, events, initial values, outputs and
transforms: `Cell.A * Cell.V` is always the amount if `A` is a concentration.

| Reaction type | Its rate is | Species can be |
| --- | --- | --- |
| `MassAction` / `RateLaw` | concentration/time | in one compartment |
| `AbsoluteMassAction` *(newer)* / `AbsoluteRateLaw` | amount/time | in any compartments |

`MassAction` and `AbsoluteMassAction` use the concentration of each reactant, also if it is
an amount. In a `RateLaw`, each species is used as it was declared. Use
`as_concentration(S)` *(newer)* in a rate law to get the concentration of any species.

Rules and pitfalls (newer simbio):

- A `Compartment` needs **exactly one** volume. Zero or two raise `AttributeError`.
  `volume(default=...)` creates a `ParameterVolume`, given by a value or by an expression
  such as `1 + 0.1 * t`. Like other parameters, it is only in the output if a transform
  asks for it. `volume(default=..., dynamic=True)` creates a `VariableVolume`, needed for
  an equation (`V.derive() << ...`). Events can change both, but one that changes a
  `ParameterVolume` to an expression of itself, such as `{V: V / 2}`, needs
  `frozen=True`. Up to simbio 1.3.1, there is no `dynamic` argument: every volume can have
  an equation.
- **Reactions between compartments must be absolute.** `MassAction` and `RateLaw` raise
  `ValueError` if their species are in different volumes. For a passive exchange, the
  rate is the permeability times the contact area:

  ```python
  class Model(System):
      medium = Medium()  # Compartments with a species A each
      cell = Cell()
      PS: Parameter = assign(default=2 * u.fL / u.s)   # permeability × area
      enter = AbsoluteMassAction(reactants=[medium.A], products=[cell.A], rate=PS)
      leave = AbsoluteMassAction(reactants=[cell.A], products=[medium.A], rate=PS)
  ```

- **Growth dilutes.** With `dynamic=True` and `growth = V.derive() << rate`, concentrations go down as `V`
  grows. Do not add a dilution term. An event that changes `V` also keeps the amounts.
- **An event that changes `V` and a concentration in it** uses `V` from *before* the event
  to convert the new concentration to an amount, as in SBML. With `{V: V / 2, A: A / 2}`,
  half of the amount is left and the concentration `A` does not change (cell division).
  With `{V: V / 2, A: A}`, the amount stays and `A` doubles.
- An equation `A.derive() << f` of a concentration works as a reaction with rate `f`
  (concentration/time): it adds up with the reactions, and the dilution is on top.
- Motifs from `simbio.reactions` work with amounts and concentrations. In your own motifs
  with a `RateLaw`, write `as_concentration(S.variable)`. Species of a motif that are
  plain `Variable`s are not in the compartment: they are not diluted, and they raise
  `ValueError` in a reaction with amounts. Declare them as `Species`.
- Compartments can be nested, but **their `Species` and `Volume` cannot be linked to
  outside variables** (`TypeError`). Give them initial values: numbers, quantities,
  `Parameter`s or expressions of them, as in `Inner(A=2 * p, V=v0)`. Only a
  `ParameterVolume` can follow an outside variable.
- Small volumes need no special `atol`: it applies to the declared quantity, not to the
  amount that is integrated. Use
  `sim.with_tolerances(atol={Cell.A: 1 * u.pM, Cell.B: 1e-3 * u.amol})`.
- `reaction_amount()` and `reaction_concentration()` create `Reactant` fields backed by
  `Species`, for motif-style subsystems.
- Growing cell, Michaelis–Menten with amounts (tested pattern):

  ```python
  class Cell(Compartment):
      V: Volume = volume(default=1 * u.pL, dynamic=True)
      E: Species = amount(default=1e-18 * u.mol)
      S: Species = amount(default=1e-16 * u.mol)
      ES: Species = amount(default=0 * u.mol)
      P: Species = amount(default=0 * u.mol)
      growth_rate: Parameter = assign(default=0.1 * u.pL / u.min)
      growth = V.derive() << growth_rate
      binding = MassAction(reactants=[E, S], products=[ES], rate=1e6 / u.M / u.s)
      unbinding = MassAction(reactants=[ES], products=[E, S], rate=1 / u.s)
      catalysis = MassAction(reactants=[ES], products=[E, P], rate=10 / u.s)

  sim = (Simulator(Cell)
         .with_solver(solvers.LSODA(rtol=1e-9, atol=1e-27))   # atol in mol / m³
         .with_transform({"P_conc": Cell.P / Cell.V}, append=True))
  ```

  Setting `growth_rate` to 0 with `with_values` gives the constant-volume limit.

**In simbio 1.3.1 and older:**

- A concentration species keeps its concentration as `V` grows, which creates matter. Track
  amounts, and report concentrations with a transform.
- A `MassAction` or `RateLaw` between compartments does not conserve matter if their
  volumes are different. Use `AbsoluteRateLaw`.
- Motifs from `simbio.reactions` don't see the volume. With amount species, they fail with
  units (`PintError: Units are defined inconsistently`), and without units they
  **silently skip the volume conversion**. Write the reactions directly in the compartment.

## SBML, BioModels and MathML

These need `pip install "simbio[io]"`, which provides `python-libsbml` and `biomodels`.

**Known 1.2.0 bug:** `simbio.io.sbml` and `simbio.io.mathML` fail at import on
Python < 3.14 (`NameError: name 'types' is not defined`). Use Python 3.14, or tell the user
that SBML import needs a newer simbio or Python. Fixed in newer simbio (not on PyPI yet),
which also fixes the import of MathML function definitions.

```python
from simbio.io import sbml, biomodels

Model = sbml.load("model.xml")                       # returns a System class
Model = sbml.loads(text, name="MyModel")             # name required if the SBML has none
Model = biomodels.load("BIOMD0000000012")            # downloads from BioModels (network)
sim = Simulator(Model)                               # simulate like any other model
Model.k1, Model.X                                    # components named after SBML ids
```

- `load(path, *, name=None, identity_mapper=...)`.
- `loads(text, *, name=None, identity_mapper=..., ignore_namespaces=[])`.
- `biomodels.load(model_id, *, name=None, ignore_namespaces=[])`.
- `print(Model)` lists the imported variables, parameters (including compartments) and
  reactions.
- Imported models usually have no pint units. Time is in the model's SBML time units
  (seconds unless the file says otherwise), so pass plain `save_at` arrays.
- In newer simbio (not on PyPI yet): SBML ids that are Python keywords get a trailing
  `_` (`lambda` → `Model.lambda_`, or `lambda__` if `lambda_` is already an id). A
  reaction without a kinetic law gets a rate `Parameter` without a value,
  `Model.<reaction id>__rate`, which must be given with `Simulator(Model).with_values(...)`.
- In newer simbio (not on PyPI yet): if an SBML initial assignment computes a parameter from
  the initial value of `X`, that value becomes the parameter `Model.X__initial`. Set
  `X__initial` with `with_values` to update both. Setting `X` leaves the parameter unchanged.
- In newer simbio (not on PyPI yet): reactions whose kinetic law follows mass action are
  imported as `MassAction`, and the others as `RateLaw`. A reversible mass action reaction
  `R` becomes `Model.R` (forward only) and `Model.R__reverse`. `load`, `loads` and
  `biomodels.load` take `split_reversible=False`, to keep one `RateLaw` with the net rate,
  and `constant_species_as_parameters=True`, to import the species that nothing changes as
  `Parameter`s, so that more reactions can be `MassAction`. Older simbio always gives
  `RateLaw`.
- Imported species are plain `Variable`s (not `Species` in `Compartment`s), so volume
  conversions are handled the way the SBML specifies them.
- In newer simbio (not on PyPI yet): SBML events become poincare `Event`s
  (`Model.<event id>`, or `Model.event__<n>` without an id), and `piecewise` becomes
  `real.piecewise`. Events with a delay or a priority, triggers with
  `initialValue="false"`, and assignments to compartments raise `NotImplementedError`.
  A trigger true only in a short window can be missed between solver steps: pass
  `max_step` to the solver. Older simbio raises `NotImplementedError` for any event, and
  for `piecewise`.
- SBML packages (`comp`, `fbc`, `groups`, `multi`, `qual`, ...) and a global
  conversion factor raise `NotImplementedError`. `layout`/`render` are ignored, and
  so are, with a warning, packages unknown to libSBML marked `required="false"`. Pass
  `ignore_namespaces=["fbc"]` (for example) to skip a package deliberately. simbio 1.3 and
  older also reject annotation namespaces such as `rdf`; skip those the same way.
- MathML helpers (low level, libsbml AST ↔ symbolite): `simbio.io.mathML.to_mathML(expr)`
  and `simbio.io.mathML.mathMLImporter().convert(node)`.
- `simbio.io.sbml.substitute_by_name.substitute_by_name(expr, **{"name": value})`
  substitutes symbols by name in an expression. In newer simbio the module moved to
  `simbio.io.substitute_by_name`.

## Graphs, reports, stochastic runs

- `from simbio.io.graph.networkx import graph, to_Variable_graph, to_reaction_graph`:
  - `graph(Model)` builds a bipartite `networkx.DiGraph` of variables and reactions, with
    `stoichiometry` edge attributes.
  - The projections give species–species or reaction–reaction graphs.
  - Needs `networkx`.
- `simbio.model_report(Model, path=None, ...)` gives a LaTeX report with a reactions section
  (same arguments as poincare's).
- `simbio.notebook_report(Model, show=True, ...)` is the notebook version (Jupyter or
  marimo): reactions, then equations, variables and parameters, as Markdown (same arguments
  as `poincare.printing.notebook_report`). Requires simbio and poincare newer than the
  current PyPI releases.
- `simbio.latex.latex_reactions(Model)` returns only the reactions block as LaTeX. Newer
  simbio takes `format="markdown"` for `$$` display math.
- `from simbio.rebop import RebopSimulator` runs Gillespie simulations. See
  [analysis.md](analysis.md#stochastic-simulation-rebop). Copy numbers must be unitless
  integers.
