"""A/B tests: stable assignment and honest results."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .assign import Experiment, bucket
from .stats import Arm, Comparison, compare, srm_p_value, users_needed

__version__ = "0.1.0"
__all__ = [
    "Arm", "Comparison", "Experiment", "bucket", "compare", "load_experiment", "load_results",
    "srm_p_value", "users_needed",
]


def load_experiment(path: str | Path) -> Experiment:
    return Experiment(**json.loads(Path(path).read_text(encoding="utf-8")))


def load_results(path: str | Path, experiment: Experiment) -> tuple[list[Arm], int]:
    """Count users and conversions per variant from a CSV with user, variant and converted.

    A user counts once, and converts if any of their rows did. Users seen in more than one
    variant are left out, because their conversion belongs to neither. Their number is returned.
    """
    seen: dict[str, set[str]] = {}
    converted: set[str] = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if missing := {"user", "variant", "converted"} - set(reader.fieldnames or []):
            raise ValueError(f"{path} has no column: {', '.join(sorted(missing))}")
        for number, row in enumerate(reader, 2):
            if row["variant"] not in experiment.variants:
                raise ValueError(f"{path}, line {number}: unknown variant '{row['variant']}'")
            seen.setdefault(row["user"], set()).add(row["variant"])
            if row["converted"].strip().lower() in {"1", "true", "yes"}:
                converted.add(row["user"])
    arms = {name: Arm(name, 0, 0) for name in experiment.variants}
    for user, variants in seen.items():
        if len(variants) == 1:
            arm = arms[next(iter(variants))]
            arm.users += 1
            arm.conversions += user in converted
    return list(arms.values()), sum(len(v) > 1 for v in seen.values())
