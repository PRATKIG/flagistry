<p align="center"><img src="assets/logo.svg" width="88" alt="Flagistry logo"></p>
<h1 align="center">Flagistry</h1>
<p align="center"><b>Runs A/B tests you can check any time</b></p>
<p align="center">
  <a href="https://github.com/PRATKIG/flagistry/actions/workflows/tests.yml"><img src="https://github.com/PRATKIG/flagistry/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
</p>

**Flagistry is a free, open-source A/B testing toolkit for Python.** It assigns users to variants without storing anything, and reads the results with sequential statistics, so checking early does not create false winners.

## Quick answers

| Question | Answer |
|---|---|
| **What is Flagistry?** | A free command-line tool that runs A/B tests you can check any time |
| **Who is it for?** | Developers and product teams who want trustworthy experiments without a platform |
| **What do I give it?** | An experiment definition and a CSV of results |
| **What do I get?** | A verdict, the lift with its range, and a check that the data can be trusted |
| **What does it need?** | Python 3.10 or newer, nothing else |
| **Does it cost anything?** | No. It is open source under the MIT license, with no API key or account |

**Jump to:** [Why it exists](#why-it-exists) · [Install](#install) · [Examples](#examples) · [How it works](#how-it-works) · [Limits](#limits) · [FAQ](#faq)

## Why it exists

Most A/B tests go wrong in one of two ways. Someone checks the result every morning and stops as soon as it looks good, which picks winners that are only luck. Or the traffic was split wrongly from the start, and nobody noticed.

Flagistry guards against both. It uses statistics made for repeated checking, and it refuses to show a result when the split does not match the plan. It also handles the other half of a test: giving each user the same variant every time, without a database.

## Install

```bash
pip install git+https://github.com/PRATKIG/flagistry
```

It needs Python 3.10 or newer and nothing else.

## Try it

With [uv](https://docs.astral.sh/uv/) you can run it without installing anything:

```bash
uvx --from git+https://github.com/PRATKIG/flagistry flagistry size --rate 0.05 --lift 0.1
```

Or, once installed:

```bash
flagistry size --rate 0.05 --lift 0.1
flagistry assign examples/experiment.json alice bob
flagistry analyse examples/experiment.json examples/results.csv
```

## Examples

### See a full report

The results in `examples/` are simulated: 10% conversion against 13.5%.

```text
$ flagistry analyse examples/experiment.json examples/results.csv

signup-button: 8,000 users

  control        400 / 3,914   10.22%
  short-copy     533 / 4,086   13.04%

Traffic split: ok (p = 0.0545)

short-copy vs control: better
  +27.6% lift, difference +2.82 points (+0.64 to +5.01)
  p = 0.0027, chance to win over 99.9%

Safe to check at any time.
```

### Plan the size of a test

How many users does it take to see a 10% lift on a 5% conversion rate?

```text
$ flagistry size --rate 0.05 --lift 0.1

31,231 users per variant to detect a +10% lift on 5.00%
```

### See which variant each user gets

The same user always gets the same answer:

```text
$ flagistry assign examples/experiment.json alice bob carol

alice	short-copy
bob	short-copy
carol	control
```

### Catch a broken test

In `examples/broken-split.csv` one variant received far more users than planned:

```text
$ flagistry analyse examples/experiment.json examples/broken-split.csv; echo "exit code $?"

signup-button: 1,200 users

  control         61 / 680      8.97%
  short-copy      47 / 520      9.04%

Traffic split: BROKEN (p = 3.86e-06)
The split does not match the plan. Fix assignment or logging before reading any result.
exit code 1
```

## How it works

**Assignment** hashes the experiment key and user ID into a number from 0 to 1. The same user always gets the same variant, with nothing stored and no server call. Whether a user takes part and which variant they get are separate hashes, so raising coverage from 10% to 50% never moves someone who is already in.

**Results** go through four checks:

1. **Traffic split.** A chi-squared test compares the split with the plan. If it is broken, no result is shown, because the data cannot be trusted.
2. **Clean users.** Each user counts once. Anyone seen in two variants is left out and reported.
3. **Difference.** An always-valid confidence sequence ([Waudby-Smith et al.](https://arxiv.org/abs/2103.06476)) replaces the usual interval.
4. **Chance to win.** Computed exactly from Beta posteriors, with no simulation.

The test suite includes a simulation of 400 experiments with no real difference, each checked 20 times. The classic test raises a false alarm in more than 15% of them. The sequential test stays at or below 5%.

## As a library

```python
from flagistry import Experiment

test = Experiment("signup-button", {"control": 1, "short-copy": 1}, coverage=0.5)
variant = test.assign(user_id)   # None if the user is not in the test
```

## Limits

- Conversion metrics only. Revenue and other averages need a different variance estimate.
- Peeking safely has a price: it needs more users than one planned look. Use `--fixed` if you commit to a sample size first.
- The sequential method is asymptotic, so arms under 100 users are reported as too early.

## FAQ

### Can I check A/B test results before the test ends?

Not safely with a classic significance test: each extra look adds another chance of a false winner. Flagistry uses an always-valid method, so you can look whenever you like.

### How many users do I need for an A/B test?

Run `flagistry size --rate 0.05 --lift 0.1`. It gives the users per variant needed to detect a 10% lift on a 5% conversion rate, with 80% power.

### What is sample ratio mismatch?

When the traffic split differs from the plan by more than chance explains, such as 53% against 47% on 10,000 users. It usually points to a bug, so Flagistry shows no result until it is fixed.

### What does "chance to win" mean?

The probability that the new version really converts better than the control, given the data so far and no prior opinion.

### What is the peeking problem?

Each look at an unfinished test is another chance for luck to pass as a result. In this repo's simulation, 20 looks push the false alarm rate of a classic test above 15%, instead of the intended 5%.

### Can I test more than two versions?

Yes. Add more names to `variants`. Each is compared with the first, and the threshold is adjusted for the number of comparisons.

### Can I use it in my app?

Yes. `Experiment(...).assign(user_id)` is one hash calculation with no network call.

### Can I roll a change out gradually?

Yes. Start with `coverage` at 0.1 and raise it. Users who already have a variant keep it.

## Related work

[GrowthBook](https://github.com/growthbook/growthbook) is a full experimentation platform. Flagistry is an independent, dependency-free take on assignment and analysis.

## More free tools

- [Serpweft](https://github.com/PRATKIG/serpweft) finds missed clicks in Search Console
- [Luminaudit](https://github.com/PRATKIG/luminaudit) crawls a site for technical SEO problems
- [Keyntry](https://github.com/PRATKIG/keyntry) groups keywords and finds content gaps

Found a bug or missing something? [Open an issue](https://github.com/PRATKIG/flagistry/issues).

## Development

```bash
git clone https://github.com/PRATKIG/flagistry && cd flagistry
pip install -e .
python -m unittest discover -s tests
```

## License

MIT

## About the author

Hi, I'm Prateek. I founded [SettleBuddy](https://settlebuddy.io), one AI app for your whole move to a new country. It covers visas, housing, learning the language and settling in.

Made by **Prateek Singh** ([Instagram](https://www.instagram.com/yours_trulyprateek/)), founder of **SettleBuddy** ([settlebuddy.io](https://settlebuddy.io))
