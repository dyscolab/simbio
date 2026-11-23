"""simbio's part of the dyscolab-modeling agent skill (see poincare.skill)."""

import importlib.util
from pathlib import Path
from runpy import run_path

import pytest
from poincare import skill

SOURCE = Path(__file__).parents[2] / skill.SOURCE_PATH
EXAMPLES = sorted((SOURCE / "examples").glob("*.py"))
NEEDS = {"simbio_sbml.py": "libsbml", "simbio_stochastic.py": "rebop"}


def test_part_is_found():
    part = skill.find_part("simbio")
    assert {"references/simbio.md", "references/simbio-api.md"} <= set(part.files)
    assert all(Path(f).name.startswith("simbio") or "/data/" in f for f in part.files)


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.stem)
def test_example(example: Path):
    if (module := NEEDS.get(example.name)) and importlib.util.find_spec(module) is None:
        pytest.skip(f"needs {module}")
    run_path(str(example), run_name="test")
