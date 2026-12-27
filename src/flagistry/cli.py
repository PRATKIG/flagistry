from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from . import __version__, compare, load_experiment, load_results, srm_p_value, users_needed
from .stats import SRM_ALPHA


def percent(chance: float) -> str:
    """Never print 0% or 100%: the data cannot show certainty."""
    return "over 99.9%" if chance > 0.999 else "under 0.1%" if chance < 0.001 else f"{chance:.1%}"


def assign(args) -> int:
    experiment = load_experiment(args.experiment)
    for user in args.users:
        print(f"{user}\t{experiment.assign(user) or '(not in experiment)'}")
    return 0


def analyse(args) -> int:
    experiment = load_experiment(args.experiment)
    arms, mixed = load_results(args.results, experiment)
    split = srm_p_value(arms, list(experiment.variants.values()))
    results = compare(arms, alpha=args.alpha, sequential=not args.fixed)
    broken = split < SRM_ALPHA
    if args.json:
        print(json.dumps({
            "experiment": experiment.key, "split_ok": not broken, "split_p_value": split, "mixed_users": mixed,
            "arms": [{**asdict(a), "rate": a.rate} for a in arms], "comparisons": [asdict(c) for c in results],
        }, indent=2))
        return int(broken)
    print(f"{experiment.key}: {sum(a.users for a in arms):,} users\n")
    for arm in arms:
        print(f"  {arm.name:<12}{arm.conversions:>6,} / {arm.users:<7,}{arm.rate:>7.2%}")
    print(f"\nTraffic split: {'BROKEN' if broken else 'ok'} (p = {split:.3g})")
    if mixed:
        print(f"Left out: {mixed} users seen in more than one variant")
    if broken:
        print("The split does not match the plan. Fix assignment or logging before reading any result.")
        return 1
    for c in results:
        lift = f"{c.lift:+.1%} lift" if c.lift is not None else "no conversions in control"
        print(f"\n{c.name} vs {arms[0].name}: {c.verdict}")
        print(f"  {lift}, difference {c.difference * 100:+.2f} points ({c.low * 100:+.2f} to {c.high * 100:+.2f})")
        print(f"  p = {c.p_value:.4f}, chance to win {percent(c.chance_to_win)}")
    print("\nFixed-size test: valid for one look only." if args.fixed else "\nSafe to check at any time.")
    return 0


def size(args) -> int:
    each = users_needed(args.rate, args.lift, alpha=args.alpha, power=args.power)
    print(f"{each:,} users per variant to detect a {args.lift:+.0%} lift on {args.rate:.2%}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flagistry", description="Run and read A/B tests.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True, metavar="command")
    a = commands.add_parser("assign", help="show which variant users get")
    a.add_argument("experiment", help="JSON with key, variants and coverage")
    a.add_argument("users", nargs="+")
    a.set_defaults(run=assign)
    r = commands.add_parser("analyse", help="compare variants")
    r.add_argument("experiment")
    r.add_argument("results", help="CSV with user, variant, converted")
    r.add_argument("--alpha", type=float, default=0.05)
    r.add_argument("--fixed", action="store_true", help="classic z-test, for one look at a planned size")
    r.add_argument("--json", action="store_true")
    r.set_defaults(run=analyse)
    s = commands.add_parser("size", help="users needed for a fixed-size test")
    s.add_argument("--rate", type=float, required=True, help="current conversion rate, e.g. 0.05")
    s.add_argument("--lift", type=float, required=True, help="relative lift to detect, e.g. 0.1")
    s.add_argument("--alpha", type=float, default=0.05)
    s.add_argument("--power", type=float, default=0.8)
    s.set_defaults(run=size)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (OSError, ValueError, TypeError) as error:
        print(f"flagistry: {error}", file=sys.stderr)
        return 1
