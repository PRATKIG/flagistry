"""Statistics for conversion experiments, using only the standard library."""

from __future__ import annotations

from dataclasses import dataclass
from math import erfc, exp, gamma, lgamma, log, sqrt
from statistics import NormalDist

SRM_ALPHA = 0.001
MIN_USERS = 100


@dataclass
class Arm:
    name: str
    users: int
    conversions: int

    @property
    def rate(self) -> float:
        return self.conversions / self.users if self.users else 0.0


@dataclass
class Comparison:
    name: str
    lift: float | None  # relative to control
    difference: float
    low: float
    high: float
    p_value: float
    chance_to_win: float
    verdict: str


def chi2_tail(x: float, df: int) -> float:
    """P(chi-squared > x), by recurrence on whole and half degrees of freedom."""
    half = x / 2
    a, tail = (0.5, erfc(sqrt(half))) if df % 2 else (1.0, exp(-half))
    while a < df / 2:
        tail += half**a * exp(-half) / gamma(a + 1)
        a += 1
    return min(tail, 1.0)


def srm_p_value(arms: list[Arm], weights: list[float]) -> float:
    """Sample ratio mismatch: how surprising is this split if traffic was divided as planned?"""
    total, share = sum(a.users for a in arms), sum(weights)
    if not total:
        return 1.0
    if any(a.users and not w for a, w in zip(arms, weights, strict=True)):
        return 0.0  # users in an arm that should be empty
    pairs = [(a.users, total * w / share) for a, w in zip(arms, weights, strict=True) if w]
    return chi2_tail(sum((o - e) ** 2 / e for o, e in pairs), len(pairs) - 1) if len(pairs) > 1 else 1.0


def _rho(alpha: float, tuned_for: int) -> float:
    inner = -2 * log(alpha)
    return sqrt((inner + log(inner + 1)) / tuned_for)


def always_valid(difference: float, error: float, n: int, alpha: float, tuned_for: int = 5000) -> tuple[float, float]:
    """Half-width and p-value that stay valid however often you look.

    Asymptotic confidence sequence from Waudby-Smith et al., arXiv:2103.06476. It is tightest
    around `tuned_for` users, and wider than a fixed-size test everywhere.
    """
    if not error:
        return 0.0, 1.0
    rho2 = _rho(alpha, tuned_for) ** 2
    grow = n * rho2 + 1
    half_width = error * sqrt(2 * grow / (n * rho2) * log(sqrt(grow) / alpha))
    evidence = rho2 * n * (difference / error) ** 2 / (2 * grow) - log(grow) / 2
    return half_width, min(1.0, exp(-evidence))


def fixed_sample(difference: float, error: float, alpha: float) -> tuple[float, float]:
    """Classic z-test. Valid for one look, at a sample size chosen in advance."""
    if not error:
        return 0.0, 1.0
    return NormalDist().inv_cdf(1 - alpha / 2) * error, erfc(abs(difference / error) / sqrt(2))


def chance_to_beat(control: Arm, arm: Arm) -> float:
    """Exact P(arm's rate > control's rate) with flat Beta(1, 1) priors."""
    a1, b1 = control.conversions + 1, control.users - control.conversions + 1
    a2, b2 = arm.conversions + 1, arm.users - arm.conversions + 1

    def beta(x: float, y: float) -> float:
        return lgamma(x) + lgamma(y) - lgamma(x + y)

    base = beta(a1, b1)
    total = sum(exp(beta(a1 + i, b1 + b2) - log(b2 + i) - beta(1 + i, b2) - base) for i in range(a2))
    return min(max(total, 0.0), 1.0)


def compare(
    arms: list[Arm], *, alpha: float = 0.05, sequential: bool = True, tuned_for: int = 5000
) -> list[Comparison]:
    """Compare every arm with the first one. Alpha is shared between comparisons (Bonferroni)."""
    control, *others = arms
    level = alpha / max(len(others), 1)
    results = []
    for arm in others:
        error = sqrt(sum(a.rate * (1 - a.rate) / a.users if a.users else 0 for a in (control, arm)))
        difference, n = arm.rate - control.rate, control.users + arm.users
        if sequential:
            half, p = always_valid(difference, error, n, level, tuned_for)
        else:
            half, p = fixed_sample(difference, error, level)
        if min(control.users, arm.users) < MIN_USERS:
            verdict = "too early"
        elif p > level:
            verdict = "no clear difference"
        else:
            verdict = "better" if difference > 0 else "worse"
        results.append(Comparison(
            arm.name, difference / control.rate if control.rate else None, difference,
            difference - half, difference + half, p, chance_to_beat(control, arm), verdict,
        ))
    return results


def users_needed(rate: float, lift: float, *, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per variant for a fixed-size test to detect a relative lift."""
    other = rate * (1 + lift)
    if not (0 < rate < 1 and 0 < other < 1 and lift):
        raise ValueError("rates must stay between 0 and 1, and the lift cannot be zero")
    z = NormalDist().inv_cdf
    spread = rate * (1 - rate) + other * (1 - other)
    return int((z(1 - alpha / 2) + z(power)) ** 2 * spread / (other - rate) ** 2) + 1
