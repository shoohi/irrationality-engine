"""Experiment behavior: turn the static definitions in config into the exact
text a participant sees, and parse what they type back.

We keep the *data* (wording, conditions, benchmarks) in `config.EXPERIMENTS`
and the *behavior* (build a prompt for a condition, parse a response) here. This
split keeps these functions free of any Streamlit imports, so they can be unit
tested in plain pytest without spinning up a UI.
"""

from src import config


def get_experiment(experiment_key):
    """Fetch one experiment's definition dict from the registry."""
    return config.EXPERIMENTS[experiment_key]


# ---------------------------------------------------------------------------
# Anchoring
# ---------------------------------------------------------------------------
def anchoring_anchor_prompt(condition):
    """The 'is it more or less than X?' question that plants the anchor.

    `condition` is 'low_anchor' or 'high_anchor'; the only thing that differs
    between the two arms is the anchor number embedded in this prompt.
    """
    exp = get_experiment("anchoring")
    return exp["anchors"][condition]["prompt"]


def anchoring_anchor_value(condition):
    """The numeric anchor shown in this condition (e.g. 200 vs 5000)."""
    return get_experiment("anchoring")["anchors"][condition]["value"]


def anchoring_estimate_question():
    """The follow-up question asking for the actual numeric estimate."""
    return get_experiment("anchoring")["question"]


def parse_numeric_estimate(text):
    """Parse a free-text numeric estimate into a float, or return None.

    Web inputs are messy: people type "2,400", "2400 miles", "~2400". We strip
    everything except digits, a single decimal point, and a leading minus so a
    reasonable answer still becomes a number. Returning None (rather than 0)
    lets the caller treat unparseable input as missing data instead of silently
    recording a wrong value — important for data quality.
    """
    if text is None:
        return None
    cleaned = []
    seen_dot = False
    for i, ch in enumerate(str(text).strip()):
        if ch.isdigit():
            cleaned.append(ch)
        elif ch == "." and not seen_dot:
            cleaned.append(ch)
            seen_dot = True
        elif ch == "-" and i == 0:
            cleaned.append(ch)
    s = "".join(cleaned)
    if s in ("", "-", ".", "-."):
        return None
    try:
        return float(s)
    except ValueError:
        return None
