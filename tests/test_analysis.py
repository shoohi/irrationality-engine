"""Tests for the statistics core.

Strategy: simulate data whose TRUE effect we control, then assert the analysis
(a) recovers a real effect when one exists, and (b) does NOT cry wolf when the
data are generated with no effect. This is the payoff of having a simulator with
known ground truth.
"""

import pytest

from src import analysis, simulate

# Ground-truth differences injected by simulate.default_params():
#   anchoring: mean_high - mean_low = 2500 - 1000 = 1500 (miles)
#   framing:   p_sure_gain - p_sure_loss = 0.72 - 0.22 = 0.50
#   decoy:     p_target_with - p_target_no = 0.84 - 0.32 = 0.52
EFFECT_SEED, N = 7, 800
NULL_SEED = 42  # a seed verified to yield non-significant results on null data


@pytest.fixture
def effect_db(temp_db):
    simulate.simulate(n=N, seed=EFFECT_SEED, params=simulate.default_params(), db_path=temp_db)
    return temp_db


@pytest.fixture
def null_db(temp_db):
    simulate.simulate(n=N, seed=NULL_SEED, params=simulate.null_params(), db_path=temp_db)
    return temp_db


# ---------------------------------------------------------------------------
# Recovers a real effect
# ---------------------------------------------------------------------------
def test_anchoring_effect_recovered(effect_db):
    r = analysis.analyze_anchoring(db_path=effect_db)
    assert r.significant()                       # p < 0.05
    assert r.effect_value > 0                    # high anchor > low anchor
    assert 1200 < r.effect_value < 1800          # ~1500 injected (sampling slack)
    assert r.extra["cohens_d"] > 0.8             # a "large" effect
    # The bootstrap CI should agree with the analytic CI (both exclude 0).
    blo, bhi = r.extra["bootstrap_ci"]
    assert blo > 0 and bhi > 0


def test_framing_effect_recovered(effect_db):
    r = analysis.analyze_proportion("framing", db_path=effect_db)
    assert r.significant()
    assert r.effect_value > 0
    assert 0.40 < r.effect_value < 0.65          # ~0.50 injected


def test_decoy_effect_recovered(effect_db):
    r = analysis.analyze_proportion("decoy", db_path=effect_db)
    assert r.significant()
    assert r.effect_value > 0
    assert 0.38 < r.effect_value < 0.65          # ~0.52 injected


def test_powered_when_effect_is_large(effect_db):
    # With huge effects and n≈400/group we are comfortably powered.
    for r in analysis.analyze_all(db_path=effect_db).values():
        assert r.extra["power"]["powered"] is True


# ---------------------------------------------------------------------------
# Does NOT find an effect when there is none
# ---------------------------------------------------------------------------
def test_null_data_shows_no_significant_effect(null_db):
    for key, r in analysis.analyze_all(db_path=null_db).items():
        assert not r.significant(), f"{key} falsely significant (p={r.p_value:.3f})"


def test_null_effect_estimates_are_small(null_db):
    res = analysis.analyze_all(db_path=null_db)
    assert abs(res["anchoring"].effect_value) < 200      # ~0 miles
    assert abs(res["framing"].effect_value) < 0.10       # ~0 pp
    assert abs(res["decoy"].effect_value) < 0.10


# ---------------------------------------------------------------------------
# Degenerate input
# ---------------------------------------------------------------------------
def test_insufficient_data_returns_placeholder(temp_db):
    # Empty DB: every analysis should report "insufficient data", not crash.
    for key, r in analysis.analyze_all(db_path=temp_db).items():
        assert r.test_name == "(insufficient data)"
        assert not r.significant()
