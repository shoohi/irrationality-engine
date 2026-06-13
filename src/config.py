"""Central configuration: filesystem paths, constants, and the experiment registry.

Everything that the rest of the app needs to *agree on* lives here so there is a
single source of truth. If we add an experiment or change a condition name, we
change it in one place and every other module (db, randomize, analysis,
dashboard) picks it up automatically.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# `__file__` is .../src/config.py, so .parent is src/ and .parent.parent is the
# project root. Building paths relative to this file (instead of the current
# working directory) means the app behaves identically no matter where it is
# launched from — important once Streamlit or pytest start the process for us.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"
DB_PATH = DATA_DIR / "engine.db"

# Participant lifecycle status values (stored in participants.status).
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETED = "completed"
# Marker that flags rows produced by src/simulate.py. Reported analyses must be
# able to *exclude* these so synthetic data never contaminates real findings.
STATUS_SIMULATED = "simulated"

# ---------------------------------------------------------------------------
# Experiment registry
# ---------------------------------------------------------------------------
# One dict per experiment. Each carries:
#   - key:        stable string id stored in the DB (never change once data exists)
#   - name:       human-readable title
#   - outcome:    "continuous" | "binary" | "categorical" — drives which test we use
#   - conditions: the experimental arms a participant can be randomized into
#   - benchmark:  the published effect we compare our replication against
#
# We keep stimuli *text* here too so the wording lives next to the design. The
# exact wording is part of the experiment — changing it changes the stimulus, so
# it belongs in version-controlled config, not scattered in the UI code.
EXPERIMENTS = {
    # -------------------------------------------------------------------
    # 1. ANCHORING — continuous outcome -> two-sample (Welch) t-test
    # -------------------------------------------------------------------
    "anchoring": {
        "key": "anchoring",
        "name": "Anchoring",
        "outcome": "continuous",
        "conditions": ["low_anchor", "high_anchor"],
        # The anchor is shown as a yes/no comparison question, then we ask for a
        # numeric estimate. Classic Tversky & Kahneman design.
        "question": (
            "The Mississippi River is the longest river in the United States. "
            "In miles, how long do you think it is?"
        ),
        "anchors": {
            # Each condition first asks "is it more or less than X?" to plant the anchor.
            "low_anchor": {"value": 200, "prompt": "Is the Mississippi River longer or shorter than 200 miles?"},
            "high_anchor": {"value": 5000, "prompt": "Is the Mississippi River longer or shorter than 5000 miles?"},
        },
        "unit": "miles",
        # Benchmark: anchoring reliably shifts estimates toward the anchor. There is
        # no single canonical number for this exact item, so we store a qualitative
        # benchmark plus the seminal citation; Phase 5 compares our effect size.
        "benchmark": {
            "description": "High anchor yields substantially higher estimates than low anchor (large effect).",
            "citation": "Tversky, A. & Kahneman, D. (1974). Judgment under Uncertainty: Heuristics and Biases. Science, 185(4157), 1124-1131.",
        },
    },

    # -------------------------------------------------------------------
    # 2. FRAMING (Asian Disease) — binary outcome -> two-proportion z-test
    # -------------------------------------------------------------------
    "framing": {
        "key": "framing",
        "name": "Framing (Asian Disease Problem)",
        "outcome": "binary",
        "conditions": ["gain_frame", "loss_frame"],
        # Both frames describe mathematically identical outcomes. Only the wording
        # (lives saved vs. deaths) changes. Outcome we record: did the participant
        # pick the SURE option (1) or the RISKY/gamble option (0)?
        "scenario": (
            "Imagine the U.S. is preparing for an outbreak of an unusual disease "
            "expected to kill 600 people. Two alternative programs have been proposed."
        ),
        "frames": {
            "gain_frame": {
                "option_sure": "Program A: 200 people will be saved.",
                "option_risky": "Program B: 1/3 probability that 600 people will be saved, and 2/3 probability that no one will be saved.",
            },
            "loss_frame": {
                "option_sure": "Program A: 400 people will die.",
                "option_risky": "Program B: 1/3 probability that nobody will die, and 2/3 probability that 600 people will die.",
            },
        },
        # Benchmark: in T&K 1981, ~72% chose the SURE option under the gain frame,
        # but only ~22% chose sure under the loss frame (preference reversal).
        "benchmark": {
            "p_sure_gain": 0.72,
            "p_sure_loss": 0.22,
            "description": "Gain frame -> majority risk-averse (choose sure); loss frame -> majority risk-seeking (choose gamble).",
            "citation": "Tversky, A. & Kahneman, D. (1981). The Framing of Decisions and the Psychology of Choice. Science, 211(4481), 453-458.",
        },
    },

    # -------------------------------------------------------------------
    # 3. DECOY EFFECT (asymmetric dominance) — categorical -> proportion test
    # -------------------------------------------------------------------
    "decoy": {
        "key": "decoy",
        "name": "Decoy Effect (Asymmetric Dominance)",
        "outcome": "categorical",
        "conditions": ["no_decoy", "with_decoy"],
        # Two-option control vs. three-option set where a decoy is added that is
        # dominated by the TARGET but not by the competitor. We measure the share
        # choosing the target option.
        "scenario": "You are choosing a magazine subscription. Which do you pick?",
        "options": {
            "no_decoy": {
                # Competitor (cheap, web-only) vs. Target (print+web).
                "choices": {
                    "competitor": "Web-only subscription — $59",
                    "target": "Print + Web subscription — $125",
                },
            },
            "with_decoy": {
                # Same two, plus a DECOY: print-only at the same price as print+web,
                # so the decoy is strictly dominated by the target -> pulls choices to target.
                "choices": {
                    "competitor": "Web-only subscription — $59",
                    "decoy": "Print-only subscription — $125",
                    "target": "Print + Web subscription — $125",
                },
            },
        },
        # Benchmark: Ariely's replication of the Economist study — adding the decoy
        # shifted target share from ~32% to ~84%.
        "benchmark": {
            "p_target_no_decoy": 0.32,
            "p_target_with_decoy": 0.84,
            "description": "Adding a dominated decoy increases the share choosing the target option.",
            "citation": "Huber, J., Payne, J.W. & Puto, C. (1982). Adding Asymmetrically Dominated Alternatives. Journal of Consumer Research, 9(1), 90-98; popularized in Ariely, D. (2008), Predictably Irrational.",
        },
    },
}

# Convenience: the canonical ordering / list of experiment keys.
EXPERIMENT_KEYS = list(EXPERIMENTS.keys())

# Statistical defaults used across the analysis module.
ALPHA = 0.05          # significance level (Type I error rate we tolerate)
POWER_TARGET = 0.80   # conventional target power (1 - Type II error rate)
