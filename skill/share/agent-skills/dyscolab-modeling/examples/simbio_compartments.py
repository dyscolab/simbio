"""Reversible binding A + B <-> AB in a simbio Compartment.

Checks: mass conservation, the analytic equilibrium, that declaring AB as an
amount in a 2 L compartment gives the same concentration as declaring it as a
concentration, and the exchange between two compartments of different volumes.
"""

import numpy as np
import pint

from poincare import SteadyState, solvers  # simbio does not re-export these
from simbio import (
    Compartment,
    AbsoluteMassAction,  # newer than simbio 1.3.1
    MassAction,
    Parameter,
    Simulator,
    Species,
    System,
    Volume,
    amount,
    assign,
    concentration,
    volume,
)
from simbio.reactions import ReversibleSynthesis

u = pint.get_application_registry()
TIGHT = solvers.LSODA(rtol=1e-9, atol=1e-12)


class Binding(Compartment):
    V: Volume = volume(default=2 * u.L)
    A: Species = concentration(default=1 * u.mM)
    B: Species = concentration(default=0.5 * u.mM)
    AB: Species = concentration(default=0 * u.mM)
    kon: Parameter = assign(default=1 / u.mM / u.s)
    koff: Parameter = assign(default=0.1 / u.s)

    binding = ReversibleSynthesis(A=A, B=B, AB=AB, forward_rate=kon, reverse_rate=koff)


class BindingAmountAB(Compartment):
    """Same system, but AB is declared as an amount (mmol) instead of a concentration.

    In simbio 1.3.1 and older, motifs from simbio.reactions do not see the volume, so
    write the reactions of amount species directly in the Compartment, as here.
    """

    V: Volume = volume(default=2 * u.L)
    A: Species = concentration(default=1 * u.mM)
    B: Species = concentration(default=0.5 * u.mM)
    AB: Species = amount(default=0 * u.mmol)
    kon: Parameter = assign(default=1 / u.mM / u.s)
    koff: Parameter = assign(default=0.1 / u.s)

    binding = MassAction(reactants=[A, B], products=[AB], rate=kon)
    unbinding = MassAction(reactants=[AB], products=[A, B], rate=koff)


save_at = np.linspace(0, 30, 61) * u.s
conc = Simulator(Binding).with_solver(TIGHT).with_times(save_at=save_at).solve()

# Conservation: A + AB and B + AB are constant.
total_A = (conc["A"] + conc["AB"]).pint.to(u.mM).pint.dequantify().values
np.testing.assert_allclose(total_A, 1.0, rtol=1e-8)

# Equilibrium: AB = (A0 - AB)(B0 - AB) / Kd, with Kd = koff / kon = 0.1 mM.
a0, b0, kd = 1.0, 0.5, 0.1
ab_eq = ((a0 + b0 + kd) - np.sqrt((a0 + b0 + kd) ** 2 - 4 * a0 * b0)) / 2
steady = SteadyState().solve(Simulator(Binding).with_solver(TIGHT))
np.testing.assert_allclose(steady["AB"].pint.to(u.mM).pint.dequantify().item(), ab_eq, rtol=1e-6)

# Amount vs concentration bookkeeping: AB_amount / V == AB_concentration.
amt = (
    Simulator(BindingAmountAB)
    .with_solver(TIGHT)
    .with_times(save_at=save_at)
    .with_transform({"AB_conc": BindingAmountAB.AB / BindingAmountAB.V}, append=True)
    .solve()
)
np.testing.assert_allclose(
    amt["AB_conc"].pint.to(u.mM).pint.dequantify().values,
    conc["AB"].pint.to(u.mM).pint.dequantify().values,
    rtol=1e-6,
    atol=1e-12,
)


# Passive exchange. The rate is the permeability times the area of the membrane, in
# volume/time. Its reactions are absolute, as each species is in its own volume.
class Medium(Compartment):
    V: Volume = volume(default=10 * u.pL)
    A: Species = concentration(default=1 * u.mM)


class Cell(Compartment):
    V: Volume = volume(default=1 * u.pL)
    A: Species = concentration(default=0 * u.mM)


class Exchange(System):
    medium = Medium()
    cell = Cell()
    PS: Parameter = assign(default=0.5 * u.pL / u.s)
    enter = AbsoluteMassAction(reactants=[medium.A], products=[cell.A], rate=PS)
    leave = AbsoluteMassAction(reactants=[cell.A], products=[medium.A], rate=PS)


A_out, A_in = Exchange.medium.A, Exchange.cell.A
exchange = (
    Simulator(Exchange)
    .with_tolerances(rtol=1e-9, atol=1e-9 * u.mM)
    .with_times(save_at=save_at)
    .with_transform(
        {
            "out": A_out,
            "in": A_in,
            "total": A_out * Exchange.medium.V + A_in * Exchange.cell.V,
        }
    )
    .solve()
)
total = exchange["total"].pint.to(u.fmol).pint.dequantify().values
np.testing.assert_allclose(total, 10, rtol=1e-6)  # 1 mM in 10 pL
for name in ("out", "in"):  # the same concentration on both sides
    final = exchange[name].pint.to(u.mM).pint.dequantify().values[-1]
    np.testing.assert_allclose(final, 10 / 11, rtol=1e-5)

if __name__ == "__main__":
    import matplotlib.pyplot as plt

    conc.pint.dequantify().to_dataframe()[["A", "B", "AB"]].plot()
    plt.show()
