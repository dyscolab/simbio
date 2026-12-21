import numpy as np
import pint
import pytest
from poincare import Event, Independent, System, Variable
from poincare import units
from poincare.analysis import SteadyState
from poincare.solvers import LSODA

from . import (
    AbsoluteMassAction,
    AbsoluteRateLaw,
    Compartment,
    MassAction,
    Parameter,
    RateLaw,
    Simulator,
    Species,
    as_concentration,
    assign,
    initial,
    Reactant,
    reaction_initial,
)
from .core import (
    ParameterVolume,
    VariableVolume,
    Volume,
    amount,
    compensate_volume,
    concentration,
    get_volume,
    make_concentration,
    reaction_amount,
    reaction_concentration,
    volume,
)
from .reactions.enzymatic import MichaelisMentenEqApprox


SOLVER = LSODA(rtol=1e-9, atol=1e-9)
u = pint.get_application_registry()


def test_no_external_species_in_nested_compartment():
    class Nested(Compartment):
        V: Volume = volume(default=1)
        A: Species = amount(default=1)

        eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)

    try:

        class Model(Compartment):
            V: Volume = volume(default=1)
            A: Species = amount(default=1)

            nested = Nested(A=A)
            eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)
    except TypeError:
        assert True
        return
    assert False


def test_external_ic_in_nested_compartment():
    class Nested(Compartment):
        V: Volume = volume(default=1)
        A: Species = amount(default=1)

        eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)

    class Model(Compartment):
        V: Volume = volume(default=1)
        A: Species = amount(default=1)

        nested = Nested(A=2)
        eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)

    assert Model.nested.A.initial == 2


def test_no_volume_in_compartment():
    try:

        class Model(Compartment):
            A: Species = amount(default=1)

            eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)
    except AttributeError:
        assert True
        return
    assert False


def test_more_than_one_volume_in_compartment():
    try:

        class Model(Compartment):
            V1: Volume = volume(default=1)
            V2: Volume = volume(default=1)
            A: Species = amount(default=1)

            eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)
    except AttributeError:
        assert True
        return
    assert False


def test_rate_law_with_amount():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=2)

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = amount(default=1)
        B: Species = amount(default=2)
        AB: Species = amount(default=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_rate_law_with_concentration():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = concentration(default=1)
        B: Species = concentration(default=2)
        AB: Species = concentration(default=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_absolute_rate_law_with_amount():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = AbsoluteRateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = amount(default=1)
        B: Species = amount(default=2)
        AB: Species = amount(default=0)

        eq = AbsoluteRateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_absolute_rate_law_with_concentration():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = AbsoluteRateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1 / 2)

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = concentration(default=1)
        B: Species = concentration(default=2)
        AB: Species = concentration(default=0)

        eq = AbsoluteRateLaw(reactants=[A, 2 * B], products=[AB], rate_law=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_mass_action_with_amount():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = RateLaw(
            reactants=[A, 2 * B], products=[AB], rate_law=(A / 2) * (B / 2) ** 2 * 2
        )

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = amount(default=1)
        B: Species = amount(default=2)
        AB: Species = amount(default=0)

        eq = MassAction(reactants=[A, 2 * B], products=[AB], rate=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_mass_action_with_concentration():
    class Model(System):
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=A * B**2)

    sim1 = Simulator(Model)
    result_1 = sim1.solve(save_at=np.linspace(0, 10, 10))

    class VolumeModel(Compartment):
        V: Volume = volume(default=2)
        A: Species = concentration(default=1)
        B: Species = concentration(default=2)
        AB: Species = concentration(default=0)

        eq = MassAction(reactants=[A, 2 * B], products=[AB], rate=1)

    sim2 = Simulator(VolumeModel)
    result_2 = sim2.solve(save_at=np.linspace(0, 10, 10))[["A", "AB", "B"]]
    assert np.all((result_1 == result_2).to_array().to_numpy())


def test_changing_volume():
    """Concentrations are diluted when the volume grows."""

    class Model(System):
        t: Independent = Independent()
        V: Parameter = assign(default=t**2 / 2 + 1)
        A: Variable = Variable(initial=1)
        B: Variable = Variable(initial=2)
        AB: Variable = Variable(initial=0)

        eq = RateLaw(reactants=[A, 2 * B], products=[AB], rate_law=A * B**2 / V**3 * V)

    class VolumeModel(Compartment):
        t: Independent = Independent()
        V: Volume = volume(default=1, dynamic=True)
        A: Species = concentration(default=1)
        B: Species = concentration(default=2)
        AB: Species = concentration(default=0)

        eq = MassAction(reactants=[A, 2 * B], products=[AB], rate=1)
        vol_eq = V.derive() << t

    times = np.linspace(0, 10, 10)
    V = times**2 / 2 + 1
    amounts = Simulator(Model).with_solver(SOLVER).solve(save_at=times)
    result = Simulator(VolumeModel).with_solver(SOLVER).solve(save_at=times)
    np.testing.assert_allclose(result["V"], V, rtol=1e-6)
    for name in ("A", "B", "AB"):
        np.testing.assert_allclose(
            result[name], amounts[name] / V, rtol=1e-6, atol=1e-7
        )


def test_nested_compartments():
    class Nested(Compartment):
        V: Volume = volume(default=1)
        A: Species = amount(default=1)

        eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)

    class Model(Compartment):
        V: Volume = volume(default=1)
        A: Species = amount(default=1)

        nested = Nested()
        eq = RateLaw(reactants=[A], products=[2 * A], rate_law=1)

    sim = Simulator(Model)
    sim.solve(save_at=np.linspace(0, 10, 10))

    assert Model.A in sim.used_variables
    assert Model.nested.A in sim.used_variables
    assert get_volume(Model.A) is Model.V
    assert get_volume(Model.nested.A) is Model.nested.V


def test_species_in_reactant():
    class Nested(Compartment):
        V: Volume = VariableVolume(initial=2)
        A: Reactant = reaction_amount(default=0.5)
        B: Reactant = reaction_concentration(default=2)
        AB: Reactant = reaction_concentration(default=0)

        eq = RateLaw(reactants=[A, B], products=[AB], rate_law=2)

    assert make_concentration(Nested.A.variable) == Nested.A.variable / Nested.V
    assert make_concentration(Nested.B.variable) == Nested.B.variable
    assert (
        compensate_volume(
            Nested.A.variable, rhs=2 * Nested.A.variable, reaction_is_concentration=True
        )
        == 2 * Nested.A.variable * Nested.V
    )
    assert (
        compensate_volume(
            Nested.B.variable, rhs=2 * Nested.B.variable, reaction_is_concentration=True
        )
        == 2 * Nested.B.variable
    )
    nsim = Simulator(Nested)
    nsim.solve(save_at=np.linspace(0, 10, 10))

    class Model(Compartment):
        V: Volume = VariableVolume(initial=4)
        A: Reactant = reaction_amount(default=1)
        B: Reactant = reaction_concentration(default=3)
        nested = Nested()
        eq = AbsoluteMassAction(products=[A, B], reactants=[nested.AB], rate=1)

    sim = Simulator(Model)
    sim.solve(save_at=np.linspace(0, 10, 10))


def test_species_in_reactant_with_external_stoichiometry():
    class Nested(System):
        A: Reactant = reaction_initial(default=0.5)
        B: Reactant = reaction_initial(default=2)
        AB: Reactant = reaction_concentration(default=0)

        eq = RateLaw(reactants=[A, B], products=[AB], rate_law=2)

    nsim = Simulator(Nested)
    nsim.solve(save_at=np.linspace(0, 10, 10))

    class Model(Compartment):
        V: Volume = VariableVolume(initial=4)
        A: Reactant = reaction_amount(default=1)
        B: Reactant = reaction_concentration(default=3)
        nested = Nested(A=2 * A, B=3 * B)

        eq = MassAction(products=[nested.A, B], reactants=[nested.AB], rate=1)

    assert Model.nested.A.stoichiometry == 2
    assert Model.nested.B.stoichiometry == 3
    assert (
        make_concentration(Model.nested.A.variable) == Model.nested.A.variable / Model.V
    )
    assert make_concentration(Model.nested.B.variable) == Model.nested.B.variable
    assert (
        compensate_volume(
            Model.nested.A.variable,
            2 * Model.nested.A.variable,
            reaction_is_concentration=True,
        )
        == 2 * Model.nested.A.variable * Model.V
    )
    assert (
        compensate_volume(
            Model.nested.B.variable,
            2 * Model.nested.B.variable,
            reaction_is_concentration=True,
        )
        == 2 * Model.nested.B.variable
    )
    sim = Simulator(Model)
    sim.solve(save_at=np.linspace(0, 10, 10))


TIMES = np.linspace(0, 2, 5)


def solve(model, transform=None, *, times=TIMES, values=None):
    sim = Simulator(model).with_solver(SOLVER).with_values(values or {})
    return sim.with_transform(transform).solve(save_at=times)


def growing_cell(species):
    """The same model with its species declared as amounts or as concentrations."""
    V0 = 2

    class Cell(Compartment):
        V: Volume = volume(default=V0, dynamic=True)
        A: Species = species(default=3 * (V0 if species is amount else 1))
        B: Species = species(default=0)
        growth = V.derive() << 0.5
        r = MassAction(reactants=[2 * A], products=[B], rate=0.7)

    return Cell


def test_amounts_and_concentrations_are_equivalent():
    a, c = growing_cell(amount), growing_cell(concentration)
    ds_a, ds_c = solve(a), solve(c)
    for name in ("A", "B"):
        np.testing.assert_allclose(ds_a[name] / ds_a["V"], ds_c[name], atol=1e-7)
    np.testing.assert_allclose(ds_a["A"] + 2 * ds_a["B"], 6, rtol=1e-7)
    np.testing.assert_allclose((ds_c["A"] + 2 * ds_c["B"]) * ds_c["V"], 6, rtol=1e-7)


@pytest.mark.parametrize("species", [amount, concentration])
def test_transform_uses_declared_quantity(species):
    Cell = growing_cell(species)
    A, V = Cell.A, Cell.V
    default = solve(Cell)
    ds = solve(Cell, {"A": A, "A*V": A * V, "A/V": A / V, "f": A**2 / (1 + A) + Cell.B})
    a, v = default["A"], default["V"]
    np.testing.assert_allclose(ds["A"], a)
    np.testing.assert_allclose(ds["A*V"], a * v)
    np.testing.assert_allclose(ds["A/V"], a / v)
    np.testing.assert_allclose(ds["f"], a**2 / (1 + a) + default["B"])


def test_kinds_of_volume():
    assert isinstance(volume(default=1), ParameterVolume)
    assert isinstance(volume(default=1, dynamic=True), VariableVolume)
    assert isinstance(volume(default=1), Volume)

    with pytest.raises(TypeError, match="dynamic=True"):

        class Cell(Compartment):
            V: Volume = volume(default=1)
            growth = V.derive() << 1


@pytest.mark.parametrize("dynamic", [False, True])
def test_with_values(dynamic):
    class Cell(Compartment):
        V = volume(default=2, dynamic=dynamic)
        A: Species = concentration(default=3)
        N: Species = amount(default=3)
        r = AbsoluteRateLaw(reactants=[A, N], products=[], rate_law=1)

    transform = {"A": Cell.A, "N": Cell.N, "V": Cell.V}
    ds = solve(Cell, transform)
    np.testing.assert_allclose(ds["A"], 3 - ds.time / 2)
    ds = solve(Cell, transform, values={Cell.V: 4})
    np.testing.assert_allclose(ds["A"], 3 - ds.time / 4)
    np.testing.assert_allclose(ds["N"], 3 - ds.time)
    ds = solve(Cell, transform, values={Cell.V: 4, Cell.A: 5})
    np.testing.assert_allclose(ds["A"], 5 - ds.time / 4)


def test_volume_given_by_an_expression():
    class Cell(Compartment):
        t: Independent = Independent()
        V: Volume = volume(default=1 + t)
        A: Species = concentration(default=1)
        N: Species = amount(default=1)
        r = AbsoluteRateLaw(reactants=[A], products=[N], rate_law=0.1)

    ds = solve(Cell)
    np.testing.assert_allclose(ds["A"], (1 - 0.1 * ds.time) / (1 + ds.time))
    np.testing.assert_allclose(ds["N"], 1 + 0.1 * ds.time)


def test_volume_that_follows_an_outside_variable():
    class Cell(Compartment):
        V: Volume = volume(default=2)
        A: Species = concentration(default=1)
        r = MassAction(reactants=[A], products=[], rate=1)

    class Model(System):
        size: Variable = initial(default=1)
        growth = size.derive() << 1
        cell = Cell(V=size)

    ds = solve(Model)
    np.testing.assert_allclose(
        ds["cell.A"], np.exp(-ds.time) / (1 + ds.time), rtol=1e-6
    )


def test_volume_that_depends_on_its_concentration():
    class Cell(Compartment):
        k: Parameter = assign(default=1)
        A: Species = concentration(default=1)
        V: Volume = volume(default=k * A)
        r = AbsoluteRateLaw(reactants=[A], products=[], rate_law=0.1)

    with pytest.raises(ValueError, match="circular definition"):
        Simulator(Cell)


@pytest.mark.parametrize("dynamic", [False, True])
@pytest.mark.parametrize("added", [False, True])
def test_events(dynamic, added):
    """As in the SBML test case 01779: new values use the volume before the event."""

    def event(cell, change):
        return Event(cell.t > 1, change)

    class Base(Compartment, abstract=True):
        t: Independent = Independent()
        V = volume(default=0.5, dynamic=dynamic)
        A: Species = concentration(default=2)
        N: Species = amount(default=2)
        r = AbsoluteRateLaw(reactants=[A, N], products=[A, N], rate_law=1)

    changes = {
        "dilute": lambda c: {c.V: 0.2},
        "both": lambda c: {c.V: 0.2, c.A: 0.2},
        "add": lambda c: {c.A: c.A + 1, c.N: c.N + 1},
    }
    expected = {"dilute": (5, 2), "both": (0.5, 2), "add": (3, 3)}
    for name, change in changes.items():

        class Cell(Base):
            pass

        if added:
            sim = Simulator(Cell).with_events([event(Cell, change(Cell))])
        else:

            class Outer(System):
                t: Independent = Independent()
                cell = Cell()
                e = Event(t > 1, change(cell))

            Cell = Outer.cell
            sim = Simulator(Outer)
        sim = sim.with_transform({"A": Cell.A, "N": Cell.N, "A2": Cell.A**2})
        ds = sim.with_solver(SOLVER).solve(save_at=np.array([0, 0.9, 1.5]))
        A, N = expected[name]
        np.testing.assert_allclose(ds["A"][[0, 1, -1]], [2, 2, A], rtol=1e-6)
        np.testing.assert_allclose(ds["N"][[0, 1, -1]], [2, 2, N], rtol=1e-6)
        np.testing.assert_allclose(ds["A2"][-1], A**2, rtol=1e-6)


@pytest.mark.parametrize("kept, concentrations", [(1, (1, 2)), (0.5, (1, 1))])
def test_division(kept, concentrations):
    """The new concentration is that in the volume before the event."""

    class Cell(Compartment):
        t: Independent = Independent()
        V: Volume = volume(default=2, dynamic=True)
        A: Species = concentration(default=1)
        divide = Event(t > 1, {V: V / 2, A: kept * A})

    ds = solve(Cell, {"A": Cell.A, "n": Cell.A * Cell.V}, times=np.array([0, 2]))
    np.testing.assert_allclose(ds["A"][[0, -1]], concentrations)
    np.testing.assert_allclose(ds["n"][[0, -1]], [2, 2 * kept])


def test_event_triggered_by_a_diluted_concentration():
    class Cell(Compartment):
        V: Volume = volume(default=1, dynamic=True)
        A: Species = concentration(default=1)
        growth = V.derive() << 1
        r = AbsoluteRateLaw(reactants=[A], products=[A], rate_law=1)
        divide = Event(A < 0.5, {V: V / 2, A: A / 2})

    ds = solve(Cell)
    (time,) = ds.attrs["events"]["divide"]
    np.testing.assert_allclose(time, 1, rtol=1e-6)


def test_units():
    class Cell(Compartment):
        t: Independent = Independent(default=0 * u.s)
        V: Volume = volume(default=2 * u.pL, dynamic=True)
        A: Species = concentration(default=3 * u.uM)
        N: Species = amount(default=6 * u.amol)
        k: Parameter = assign(default=1 / u.s)
        growth = V.derive() << 1 * u.pL / u.s
        r = MassAction(reactants=[A], products=[N], rate=k)

    sim = Simulator(Cell).with_tolerances(rtol=1e-9, atol=1e-9 * u.uM)
    ds = sim.with_transform({"A": Cell.A, "N": Cell.N, "n": Cell.A * Cell.V}).solve(
        save_at=np.linspace(0, 2, 5) * u.s
    )
    t = np.linspace(0, 2, 5)
    assert ds["A"].pint.units == u.uM
    assert ds["N"].pint.units == u.amol
    A = ds["A"].pint.dequantify().values
    n = ds["n"].pint.to("amol").pint.dequantify().values
    np.testing.assert_allclose(A, 6 * np.exp(-t) / (2 + t), rtol=1e-6)
    np.testing.assert_allclose(n, 6 * np.exp(-t), rtol=1e-6)


def exchange(law, **kwargs):
    class Medium(Compartment):
        V: Volume = volume(default=10)
        A: Species = concentration(default=1)

    class Cell(Compartment):
        V: Volume = volume(default=1)
        A: Species = concentration(default=0)

    class Model(System):
        medium = Medium()
        cell = Cell()
        enter = law(reactants=[medium.A], products=[cell.A], **kwargs)
        leave = law(reactants=[cell.A], products=[medium.A], **kwargs)

    return Model


def test_passive_exchange():
    Model = exchange(AbsoluteMassAction, rate=2)
    ds = solve(Model, times=np.linspace(0, 10, 5))
    total = ds["medium.A"] * 10 + ds["cell.A"]
    np.testing.assert_allclose(total, 10, rtol=1e-7)
    np.testing.assert_allclose(ds["cell.A"][-1], ds["medium.A"][-1], rtol=1e-6)


@pytest.mark.parametrize(
    "law,kwargs", [(MassAction, {"rate": 1}), (RateLaw, {"rate_law": 1})]
)
def test_relative_rates_need_a_single_volume(law, kwargs):
    with pytest.raises(ValueError, match=f"Use Absolute{law.__name__}"):
        exchange(law, **kwargs)


@pytest.mark.parametrize("species", [amount, concentration])
def test_motifs_use_the_volume(species):
    n = 2 if species is amount else 1

    class Direct(Compartment):
        V: Volume = volume(default=2)
        A: Species = species(default=1 * n)
        B: Species = species(default=0)
        r = MassAction(reactants=[2 * A], products=[B], rate=1)

    class Motif(System):
        X: Reactant = reaction_initial()
        Y: Reactant = reaction_initial()
        r = MassAction(reactants=[2 * X], products=[Y], rate=1)

    class WithMotif(Compartment):
        V: Volume = volume(default=2)
        A: Species = species(default=1 * n)
        B: Species = species(default=0)
        r = Motif(X=A, Y=B)

    d, m = solve(Direct), solve(WithMotif)
    np.testing.assert_allclose(d["A"], m["A"])
    np.testing.assert_allclose(d["A"], n / (1 + 2 * d.time), rtol=1e-6)


def test_motif_with_amounts_and_units():
    class Cell(Compartment):
        t: Independent = Independent(default=0 * u.s)
        V: Volume = volume(default=2 * u.L)
        S: Species = amount(default=2 * u.mol)
        P: Species = amount(default=0 * u.mol)
        r = MichaelisMentenEqApprox(
            S=S,
            P=P,
            maximum_velocity=1 * u.M / u.s,
            dissociation_constant=1 * u.M,
        )

    times = np.linspace(0, 1, 3)
    ds = solve(Cell, times=times * u.s)
    S = ds["S"].pint.dequantify().values / 2
    # Implicit solution of dS/dt = -S / (1 + S)
    np.testing.assert_allclose(S - 1 + np.log(S), -times, atol=1e-6)


def test_as_concentration():
    class Cell(Compartment):
        V: Volume = volume(default=2)
        A: Species = amount(default=4)
        B: Species = concentration(default=2)
        r = RateLaw(
            reactants=[A, B],
            products=[],
            rate_law=as_concentration(A) - as_concentration(B),
        )

    ds = solve(Cell)
    np.testing.assert_allclose(ds["A"], 4)
    np.testing.assert_allclose(ds["B"], 2)


def test_species_in_a_system_inside_a_compartment():
    class Inner(System):
        A: Species = concentration(default=1)
        r = AbsoluteRateLaw(reactants=[A], products=[], rate_law=1)

    class Cell(Compartment):
        V: Volume = volume(default=2)
        inner = Inner()

    np.testing.assert_allclose(solve(Cell)["inner.A"], 1 - np.linspace(0, 2, 5) / 2)


def test_nested_rate_law_keeps_its_units():
    class Cell(Compartment):
        V: Volume = volume(default=2)
        A: Species = concentration(default=1)
        r = RateLaw(reactants=[A], products=[], rate_law=1, concentration=False)

    class Model(System):
        cell = Cell()

    np.testing.assert_allclose(solve(Model)["cell.A"], solve(Cell)["A"])


def test_initials_from_outer_parameters():
    class Cell(Compartment):
        V: Volume = volume(default=1)
        A: Species = concentration(default=1)
        r = AbsoluteRateLaw(reactants=[A], products=[], rate_law=0)

    class Model(System):
        p: Parameter = assign(default=3)
        a = Cell(A=p)
        b = Cell(A=2 * p, V=p)

    ds = solve(Model, [Model.a.A, Model.b.A, Model.b.V])
    assert [float(ds[k][0]) for k in ("a.A", "b.A", "b.V")] == [3, 6, 3]
    ds = solve(Model, [Model.b.A], values={Model.p: 5})
    assert float(ds["b.A"][0]) == 10


def test_equation_of_a_concentration():
    """The equation adds to reactions and dilution, as the rate of a reaction."""

    class Cell(Compartment):
        V: Volume = volume(default=1, dynamic=True)
        A: Species = concentration(default=1)
        growth = V.derive() << 1
        eq = A.derive() << 1

    ds = solve(Cell)
    # dn/dt = V
    np.testing.assert_allclose(
        ds["A"], (1 + ds.time + ds.time**2 / 2) / (1 + ds.time), rtol=1e-6
    )


def test_small_volumes_keep_the_accuracy():
    def model(V0):
        class Cell(Compartment):
            V: Volume = volume(default=V0)
            A: Species = concentration(default=1)
            r = MassAction(reactants=[2 * A], products=[], rate=1)

        return (
            Simulator(Cell)
            .with_solver(LSODA(rtol=1e-9))
            .solve(save_at=np.linspace(0, 5, 5))["A"]
        )

    exact = 1 / (1 + 2 * np.linspace(0, 5, 5))
    np.testing.assert_allclose(model(1e-15), exact, rtol=1e-4)
    np.testing.assert_allclose(model(1e-15), model(1), rtol=1e-6)


def test_strip_units():
    class Cell(Compartment):
        t: Independent = Independent(default=0 * u.s)
        V: Volume = volume(default=2 * u.L)
        A: Species = concentration(default=1 * u.mM)
        N: Species = amount(default=0 * u.mmol)
        r = MassAction(reactants=[A], products=[N], rate=1 / u.s)

    ds = solve(Cell, times=np.linspace(0, 1, 3) * u.s)
    stripped = solve(units.strip_units(Cell), times=np.linspace(0, 1, 3))
    for name in ("A", "N"):
        unit = (1 * ds[name].pint.units).to_base_units().units
        base = ds[name].pint.to(unit).pint.dequantify().values
        np.testing.assert_allclose(stripped[name], base)


def test_steady_state_sweep():
    class Cell(Compartment):
        V: Volume = volume(default=1e-3)
        k: Parameter = assign(default=1)
        A: Species = concentration(default=1)
        make = MassAction(reactants=[], products=[A], rate=k)
        decay = MassAction(reactants=[A], products=[], rate=1)

    sim = Simulator(Cell).with_solver(SOLVER)
    ds = SteadyState().sweep_up_and_down(sim, variable=Cell.k, values=[1, 2, 3])
    for direction in ("up", "down"):
        np.testing.assert_allclose(
            ds["A"].sel(direction=direction), [1, 2, 3], rtol=1e-5
        )


@pytest.mark.parametrize("species", [amount, concentration])
@pytest.mark.parametrize("law", [MassAction, RateLaw])
@pytest.mark.parametrize("dynamic", [False, True])
def test_rebop(species, law, dynamic):
    rebop = pytest.importorskip("simbio.rebop")
    n = 100 if species is amount else 1

    class Cell(Compartment):
        V: Volume = volume(default=100, dynamic=dynamic)
        A: Species = species(default=100 * n)
        B: Species = species(default=0)
        if law is MassAction:
            r = law(reactants=[2 * A], products=[B], rate=1e-3)
        else:
            r = law(
                reactants=[2 * A],
                products=[B],
                rate_law=1e-3 * as_concentration(A) ** 2,
            )

    times = np.linspace(0, 5, 6)
    expected = solve(Cell, times=times)["A"]
    ds = rebop.RebopSimulator(Cell).solve(upto_t=5, n_points=5, rng=0, n_runs=10)
    np.testing.assert_allclose(ds["A"], expected, rtol=0.02)
    if dynamic:
        np.testing.assert_allclose(ds["V"], 100)


def test_rebop_exchange():
    rebop = pytest.importorskip("simbio.rebop")
    Model = exchange(AbsoluteMassAction, rate=2)
    values = {Model.medium.A: 1000}
    ds = (
        rebop.RebopSimulator(Model)
        .with_values(values)
        .solve(upto_t=10, n_points=5, rng=0, n_runs=20)
    )
    np.testing.assert_allclose(ds["medium.A"] * 10 + ds["cell.A"], 10000)
    np.testing.assert_allclose(ds["cell.A"][-1], 10000 / 11, rtol=0.03)


def test_rebop_volume_that_changes_with_time():
    rebop = pytest.importorskip("simbio.rebop")

    class Cell(Compartment):
        t: Independent = Independent()
        V: Volume = volume(default=1 + t)
        A: Species = concentration(default=100)
        r = MassAction(reactants=[2 * A], products=[], rate=1)

    with pytest.raises(TypeError, match="depend on time"):
        rebop.RebopSimulator(Cell).solve(upto_t=1, n_points=2, rng=0)
