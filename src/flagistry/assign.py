"""Decide which variant a user sees, without storing anything."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


def bucket(*parts: str) -> float:
    """A stable, evenly spread number from 0 up to 1."""
    digest = hashlib.sha256("\x1f".join(parts).encode()).digest()
    return int.from_bytes(digest[:7], "big") / 2**56


@dataclass(frozen=True)
class Experiment:
    key: str
    variants: dict[str, float]  # name -> weight; the first one is the control
    coverage: float = 1.0  # share of users who take part

    def __post_init__(self) -> None:
        if len(self.variants) < 2:
            raise ValueError("an experiment needs at least two variants")
        if any(w < 0 for w in self.variants.values()) or not sum(self.variants.values()):
            raise ValueError("weights must be zero or more, and not all zero")
        if not 0 <= self.coverage <= 1:
            raise ValueError("coverage must be between 0 and 1")

    def assign(self, user: str) -> str | None:
        """The user's variant, or None if they are not in the experiment.

        Taking part and choosing a variant use separate hashes, so raising coverage adds new
        users without moving anyone who already has a variant.
        """
        if bucket(self.key, "coverage", user) >= self.coverage:
            return None
        point = bucket(self.key, "variant", user) * sum(self.variants.values())
        for name, weight in self.variants.items():
            point -= weight
            if point < 0:
                return name
        return next(n for n, w in reversed(self.variants.items()) if w)
