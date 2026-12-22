"""requirements.txt is compiled from requirements.in; catch a missed compile."""

from __future__ import annotations

import unittest
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[2]


def read_requirements(name: str) -> dict[str, Requirement]:
    lines = (line.split("#")[0].strip() for line in (ROOT / name).read_text().splitlines())
    parsed = [Requirement(line) for line in lines if line]
    return {canonicalize_name(requirement.name): requirement for requirement in parsed}


class TestRequirements(unittest.TestCase):
    def test_every_pin_is_exact_and_matches_the_ranges(self) -> None:
        pins = read_requirements("requirements.txt")
        versions = {}
        for name, pin in pins.items():
            (spec,) = pin.specifier
            self.assertEqual(spec.operator, "==", name)
            versions[name] = spec.version
        for name, wanted in read_requirements("requirements.in").items():
            self.assertIn(name, versions, "run pip-compile")
            self.assertTrue(wanted.specifier.contains(versions[name]), f"{name}: run pip-compile")


if __name__ == "__main__":
    unittest.main()
