"""Condition assignment (randomization).

Randomization is the single most important idea in experimental design: by
assigning each participant to a condition *by chance*, we make the groups
statistically equivalent on average — both on things we measured and, crucially,
on things we didn't (confounders). That is what lets us attribute any later
difference in outcomes to the manipulation rather than to who happened to be in
which group. Without randomization we have a correlational study, not an
experiment.

This module defaults to **simple randomization** and documents the main
alternatives so the choice is deliberate.
"""

import random

from src import config


# ---------------------------------------------------------------------------
# Randomization strategies — the design decision, explained
# ---------------------------------------------------------------------------
# SIMPLE randomization (what we use): for each participant, flip a fair coin
#   independently. Pros: trivial, unbiased, no bookkeeping. Cons: with SMALL
#   samples the group sizes can drift apart by chance (like 7 heads in 10 flips),
#   which lowers statistical power.
#
# BLOCK randomization (the main alternative): shuffle within fixed-size blocks
#   (e.g. blocks of 4 = [A,A,B,B] shuffled). This guarantees the groups stay
#   nearly balanced in size at every block boundary, recovering the power we
#   might lose to chance imbalance in small samples. Cost: you must track
#   position within the current block across participants (shared state), which
#   is awkward in a stateless web app where users arrive concurrently.
#
# STRATIFIED randomization: randomize *separately within* levels of a known
#   confounder (e.g. desktop vs. mobile, or age band) so each condition is
#   balanced on that variable. Useful when a covariate strongly affects the
#   outcome. We collect no such covariates (no PII), so stratification doesn't
#   apply here.
#
# DECISION: simple randomization. Our experiments are independent and
# participants arrive one at a time over a web session, so the concurrency-free
# simplicity wins. We *check* the resulting balance empirically in the Phase 7
# tests (over many draws the split should be ~50/50), which is the honest way to
# justify simple randomization rather than just asserting it.


def assign_condition(experiment_key, rng=None):
    """Return a randomly chosen condition for one experiment.

    `rng` lets callers inject a seeded `random.Random` instance for
    reproducible tests; production calls use the module's default RNG.
    """
    conditions = config.EXPERIMENTS[experiment_key]["conditions"]
    rng = rng or random
    # random.choice over the listed conditions = a fair draw across the arms
    # (uniform because each condition is equally likely). For 2 conditions this
    # is exactly a fair coin flip.
    return rng.choice(conditions)


def assign_all_conditions(rng=None):
    """Assign a condition for *every* registered experiment at once.

    We assign all conditions up front (when the participant first arrives)
    rather than lazily per experiment. Why: it makes the participant's whole
    "treatment profile" a single fixed object we can stash in session_state and
    reuse across reruns, so nothing about what they see can change mid-session.
    """
    return {key: assign_condition(key, rng=rng) for key in config.EXPERIMENT_KEYS}
