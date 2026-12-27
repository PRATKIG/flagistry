import contextlib
import io
import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from flagistry import Arm, Experiment, compare, load_experiment, load_results, srm_p_value, users_needed
from flagistry.cli import main
from flagistry.stats import always_valid, chance_to_beat, chi2_tail, fixed_sample

EXAMPLES = Path(__file__).parent.parent / "examples"


class Assignment(unittest.TestCase):
    def test_stable_and_close_to_the_weights(self):
        test = Experiment("x", {"a": 1, "b": 3})
        users = [str(i) for i in range(20_000)]
        first = [test.assign(u) for u in users]
        self.assertEqual(first, [test.assign(u) for u in users])
        self.assertAlmostEqual(Counter(first)["b"] / len(users), 0.75, delta=0.01)

    def test_raising_coverage_moves_nobody(self):
        small, large = (Experiment("x", {"a": 1, "b": 1}, c) for c in (0.2, 0.6))
        before = {u: v for u in map(str, range(5000)) if (v := small.assign(u))}
        self.assertAlmostEqual(len(before) / 5000, 0.2, delta=0.02)
        self.assertTrue(all(large.assign(u) == v for u, v in before.items()))

    def test_experiments_are_independent(self):
        one, two = Experiment("one", {"a": 1, "b": 1}), Experiment("two", {"a": 1, "b": 1})
        same = sum(one.assign(str(i)) == two.assign(str(i)) for i in range(10_000))
        self.assertAlmostEqual(same / 10_000, 0.5, delta=0.02)

    def test_zero_weight_gets_nobody(self):
        self.assertEqual({Experiment("x", {"a": 1, "b": 0}).assign(str(i)) for i in range(500)}, {"a"})

    def test_bad_settings(self):
        for settings in ({"variants": {"a": 1}}, {"variants": {"a": 0, "b": 0}},
                         {"variants": {"a": 1, "b": 1}, "coverage": 2}):
            with self.assertRaises(ValueError):
                Experiment("x", **settings)


class Statistics(unittest.TestCase):
    def test_chi_squared_table_values(self):
        for x, df in ((3.841, 1), (5.991, 2), (7.815, 3), (18.307, 10)):
            self.assertAlmostEqual(chi2_tail(x, df), 0.05, places=4)

    def test_split_check(self):
        self.assertGreater(srm_p_value([Arm("a", 5050, 0), Arm("b", 4950, 0)], [1, 1]), 0.3)
        self.assertLess(srm_p_value([Arm("a", 5300, 0), Arm("b", 4700, 0)], [1, 1]), 0.001)

    def test_chance_to_win(self):
        same = Arm("a", 200, 20)
        self.assertAlmostEqual(chance_to_beat(same, same), 0.5, places=6)
        low, high = Arm("a", 1000, 100), Arm("b", 1000, 130)
        self.assertAlmostEqual(chance_to_beat(low, high) + chance_to_beat(high, low), 1, places=6)
        rng = random.Random(1)
        wins = sum(rng.betavariate(131, 871) > rng.betavariate(101, 901) for _ in range(40_000)) / 40_000
        self.assertAlmostEqual(chance_to_beat(low, high), wins, delta=0.01)

    def test_interval_and_p_value_agree(self):
        for difference in (0.01, 0.02, 0.03, 0.05):
            half, p = always_valid(difference, 0.01, 4000, 0.05)
            self.assertEqual(p < 0.05, difference > half)

    def test_verdicts(self):
        control = Arm("a", 5000, 500)
        for arm, expected in ((Arm("b", 5000, 700), "better"), (Arm("b", 5000, 330), "worse"),
                              (Arm("b", 5000, 510), "no clear difference"), (Arm("b", 50, 40), "too early")):
            self.assertEqual(compare([control, arm])[0].verdict, expected)

    def test_no_conversions(self):
        result = compare([Arm("a", 500, 0), Arm("b", 500, 0)])[0]
        self.assertEqual((result.lift, result.verdict), (None, "no clear difference"))

    def test_sample_size(self):
        self.assertAlmostEqual(users_needed(0.10, 0.2), 3839, delta=5)
        with self.assertRaises(ValueError):
            users_needed(0.6, 1.0)

    def test_peeking_breaks_the_fixed_test_but_not_the_sequential_one(self):
        """400 experiments with no real difference, each checked 20 times."""
        rng = random.Random(5)
        false_alarms = Counter()
        for _ in range(400):
            a = b = 0
            alarms = set()
            for look in range(1, 21):
                a += sum(rng.random() < 0.2 for _ in range(200))
                b += sum(rng.random() < 0.2 for _ in range(200))
                n = 200 * look
                pa, pb = a / n, b / n
                error = ((pa * (1 - pa) + pb * (1 - pb)) / n) ** 0.5
                if fixed_sample(pb - pa, error, 0.05)[1] < 0.05:
                    alarms.add("fixed")
                if always_valid(pb - pa, error, 2 * n, 0.05)[1] < 0.05:
                    alarms.add("sequential")
            false_alarms.update(alarms)
        self.assertGreater(false_alarms["fixed"] / 400, 0.15)
        self.assertLessEqual(false_alarms["sequential"] / 400, 0.05)


class Files(unittest.TestCase):
    def results(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "r.csv"
            path.write_text("user,variant,converted\n" + text)
            return load_results(path, Experiment("x", {"a": 1, "b": 1}))

    def test_users_count_once_and_mixed_users_are_left_out(self):
        arms, mixed = self.results("1,a,0\n1,a,1\n2,b,yes\n3,a,1\n3,b,0\n")
        self.assertEqual((arms, mixed), ([Arm("a", 1, 1), Arm("b", 1, 1)], 1))

    def test_unknown_variant_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            self.results("1,z,0\n")

    def test_example(self):
        arms, _ = load_results(EXAMPLES / "results.csv", load_experiment(EXAMPLES / "experiment.json"))
        self.assertEqual(compare(arms)[0].verdict, "better")
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(["analyse", str(EXAMPLES / "experiment.json"), str(EXAMPLES / "results.csv"), "--json"])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
