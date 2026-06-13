"""Central configuration: filesystem paths, constants, and the experiment registry.

Everything that the rest of the app needs to *agree on* lives here so there is a
single source of truth. If we add an experiment or change a condition name, we
change it in one place and every other module (db, randomize, analysis,
dashboard) picks it up automatically.

Bilingual note: participant-facing stimulus *text* is stored as a small dict
{"en": ..., "he": ...}. The experiment DESIGN (condition names, anchor values,
benchmark numbers, citations) is language-neutral and stays as plain values, so
the analysis code never has to know about languages. Hebrew (he) is the default
because the study is published locally; English stays available via a toggle.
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
# Languages
# ---------------------------------------------------------------------------
LANGUAGES = {"he": "עברית", "en": "English"}   # code -> display name
DEFAULT_LANG = "he"
RTL_LANGS = {"he"}                              # languages that read right-to-left

# ---------------------------------------------------------------------------
# Experiment registry
# ---------------------------------------------------------------------------
# Each experiment carries:
#   - key:        stable string id stored in the DB (never change once data exists)
#   - name / name_he: human-readable title (English used by analysis prints)
#   - outcome:    "continuous" | "binary" | "categorical" — drives which test
#   - conditions: the experimental arms a participant can be randomized into
#   - benchmark:  the published effect we compare our replication against
# Stimulus text fields are {"en":..,"he":..}; values/numbers are language-neutral.
EXPERIMENTS = {
    # -------------------------------------------------------------------
    # 1. ANCHORING — continuous outcome -> two-sample (Welch) t-test
    # -------------------------------------------------------------------
    "anchoring": {
        "key": "anchoring",
        "name": "Anchoring",
        "name_he": "עיגון (Anchoring)",
        "outcome": "continuous",
        "conditions": ["low_anchor", "high_anchor"],
        "question": {
            "en": ("The Mississippi River is the longest river in the United "
                   "States. In miles, how long do you think it is?"),
            "he": ("נהר המיסיסיפי הוא הנהר הארוך ביותר בארצות הברית. "
                   "לפי דעתך, מהו אורכו במייל?"),
        },
        "anchors": {
            "low_anchor": {
                "value": 200,
                "prompt": {
                    "en": "Is the Mississippi River longer or shorter than 200 miles?",
                    "he": "האם נהר המיסיסיפי ארוך יותר או קצר יותר מ-200 מייל?",
                },
            },
            "high_anchor": {
                "value": 5000,
                "prompt": {
                    "en": "Is the Mississippi River longer or shorter than 5000 miles?",
                    "he": "האם נהר המיסיסיפי ארוך יותר או קצר יותר מ-5000 מייל?",
                },
            },
        },
        "unit": "miles",            # English, used by analysis text
        "unit_he": "מייל",          # for display in the Hebrew UI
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
        "name_he": "מסגור (בעיית המחלה האסייתית)",
        "outcome": "binary",
        "conditions": ["gain_frame", "loss_frame"],
        "scenario": {
            "en": ("Imagine the U.S. is preparing for an outbreak of an unusual "
                   "disease expected to kill 600 people. Two alternative programs "
                   "have been proposed."),
            "he": ("דמיינו שמדינה נערכת להתפרצות של מחלה יוצאת דופן שצפויה לגרום "
                   "למותם של 600 אנשים. הוצעו שתי תוכניות חלופיות להתמודדות."),
        },
        "frames": {
            "gain_frame": {
                "option_sure": {
                    "en": "Program A: 200 people will be saved.",
                    "he": "תוכנית א': 200 אנשים יינצלו.",
                },
                "option_risky": {
                    "en": ("Program B: 1/3 probability that 600 people will be "
                           "saved, and 2/3 probability that no one will be saved."),
                    "he": ("תוכנית ב': סיכוי של 1/3 ש-600 אנשים יינצלו, וסיכוי של "
                           "2/3 שאיש לא יינצל."),
                },
            },
            "loss_frame": {
                "option_sure": {
                    "en": "Program A: 400 people will die.",
                    "he": "תוכנית א': 400 אנשים ימותו.",
                },
                "option_risky": {
                    "en": ("Program B: 1/3 probability that nobody will die, and "
                           "2/3 probability that 600 people will die."),
                    "he": ("תוכנית ב': סיכוי של 1/3 שאיש לא ימות, וסיכוי של 2/3 "
                           "ש-600 אנשים ימותו."),
                },
            },
        },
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
        "name_he": "אפקט הפיתיון (דומיננטיות א-סימטרית)",
        "outcome": "categorical",
        "conditions": ["no_decoy", "with_decoy"],
        "scenario": {
            "en": "You are choosing a magazine subscription. Which do you pick?",
            "he": "אתם בוחרים מנוי לכתב עת. במה תבחרו?",
        },
        "options": {
            "no_decoy": {
                "choices": {
                    "competitor": {
                        "en": "Web-only subscription — ₪59",
                        "he": "מנוי דיגיטלי בלבד — 59 ₪",
                    },
                    "target": {
                        "en": "Print + Web subscription — ₪125",
                        "he": "מנוי דיגיטלי + מודפס — 125 ₪",
                    },
                },
            },
            "with_decoy": {
                "choices": {
                    "competitor": {
                        "en": "Web-only subscription — ₪59",
                        "he": "מנוי דיגיטלי בלבד — 59 ₪",
                    },
                    "decoy": {
                        "en": "Print-only subscription — ₪125",
                        "he": "מנוי מודפס בלבד — 125 ₪",
                    },
                    "target": {
                        "en": "Print + Web subscription — ₪125",
                        "he": "מנוי דיגיטלי + מודפס — 125 ₪",
                    },
                },
            },
        },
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


def name(experiment_key, lang=DEFAULT_LANG):
    """Localized experiment title."""
    exp = EXPERIMENTS[experiment_key]
    return exp["name_he"] if lang == "he" else exp["name"]
