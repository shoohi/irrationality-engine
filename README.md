# The Irrationality Engine

A web app that runs classic behavioral-economics experiments on real visitors,
randomly assigns each participant to a condition, stores anonymous responses,
and then analyzes whether the famous effects **replicate** — with proper
hypothesis tests, effect sizes, confidence intervals, and power analysis,
compared against published findings.

> Data-science portfolio project focused on **experimental design and
> statistical inference**. The README is fleshed out fully in Phase 7; this is a
> working stub.

## The three experiments

| Experiment | Bias studied | Outcome type | Statistical test |
|-----------|--------------|--------------|------------------|
| **Anchoring** | Estimates pulled toward an arbitrary number | continuous | Welch's two-sample *t*-test (+ Mann–Whitney) |
| **Framing** (Asian Disease) | Gain/loss wording flips risk preference | binary | two-proportion *z*-test |
| **Decoy effect** | A dominated option shifts choice share | categorical | proportion / chi-square test |

## Setup

```bash
py -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
py check_setup.py             # verify the scaffolding works
```

## Project layout

```
src/        config, db, randomization, analysis, simulation
pages/      Streamlit pages (experiment flow + results dashboard)
data/       SQLite database (gitignored)
tests/      pytest suite
app.py      entry point: consent -> experiments -> debrief
```

See [ETHICS.md](ETHICS.md) for the privacy, consent, and debrief commitments.
