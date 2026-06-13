"""Tests for condition assignment.

The key property we want from SIMPLE randomization is balance: over many draws,
each condition should appear ~equally often. If it didn't, our groups would be
systematically unequal and comparisons biased.
"""

import random
from collections import Counter

from src import config, randomize


def test_simple_randomization_is_balanced():
    """Over many draws each arm should appear ~50% of the time.

    For n=20000 fair draws the standard error of the observed proportion is
    sqrt(0.5*0.5/20000) ≈ 0.0035, so a ±0.03 tolerance is ~8.5 SE wide — it will
    essentially never fail by chance, yet would catch a real imbalance bug.
    """
    rng = random.Random(12345)            # seeded => deterministic, reproducible test
    n = 20000
    counts = Counter(randomize.assign_condition("anchoring", rng=rng) for _ in range(n))
    for cond in config.EXPERIMENTS["anchoring"]["conditions"]:
        prop = counts[cond] / n
        assert 0.47 < prop < 0.53, f"{cond} proportion {prop:.3f} is off-balance"


def test_assign_all_returns_valid_condition_per_experiment():
    """assign_all_conditions must return exactly one valid arm per experiment."""
    rng = random.Random(0)
    assignments = randomize.assign_all_conditions(rng=rng)
    assert set(assignments.keys()) == set(config.EXPERIMENT_KEYS)
    for key, cond in assignments.items():
        assert cond in config.EXPERIMENTS[key]["conditions"]


def test_all_arms_are_reachable():
    """Every condition of every experiment should occur over enough draws."""
    rng = random.Random(7)
    for key in config.EXPERIMENT_KEYS:
        seen = {randomize.assign_condition(key, rng=rng) for _ in range(200)}
        assert seen == set(config.EXPERIMENTS[key]["conditions"]), key
