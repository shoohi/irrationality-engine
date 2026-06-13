"""Unit tests for the pure (Streamlit-free) experiment helpers."""

from src import experiments


def test_parse_numeric_handles_messy_input():
    assert experiments.parse_numeric_estimate("2400") == 2400.0
    assert experiments.parse_numeric_estimate("2,400 miles") == 2400.0
    assert experiments.parse_numeric_estimate("~2400") == 2400.0
    assert experiments.parse_numeric_estimate("12.5") == 12.5
    assert experiments.parse_numeric_estimate("-3") == -3.0


def test_parse_numeric_returns_none_for_unparseable():
    # Unparseable input becomes missing data (None), NOT a misleading 0.
    for bad in ("", "abc", None, "...", "-"):
        assert experiments.parse_numeric_estimate(bad) is None


def test_localized_stimuli_differ_by_language():
    he = experiments.anchoring_anchor_prompt("high_anchor", "he")
    en = experiments.anchoring_anchor_prompt("high_anchor", "en")
    assert he != en and "5000" in he and "5000" in en  # same anchor, different text


def test_framing_options_have_sure_and_risky():
    opts = experiments.framing_options("gain_frame", "en")
    assert set(opts.keys()) == {"sure", "risky"}


def test_decoy_with_decoy_has_three_options():
    assert set(experiments.decoy_options("with_decoy", "en")) == {"competitor", "decoy", "target"}
    assert set(experiments.decoy_options("no_decoy", "en")) == {"competitor", "target"}
