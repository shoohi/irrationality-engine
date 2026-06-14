# 🧠 The Irrationality Engine

A bilingual (Hebrew/English) web app that runs three classic behavioral-economics
experiments on real visitors, **randomly** assigns each participant to a
condition, stores anonymous responses, and then analyzes whether the famous
effects **replicate** — with proper hypothesis tests, effect sizes, confidence
intervals, and power analysis, compared against the published findings.

This is a data-science portfolio project focused on **experimental design and
statistical inference**: every statistical choice is documented and defensible.

---

## The three experiments

Each was chosen to exercise a *different* statistical test.

| Experiment | Bias studied | Outcome | Test | Original research |
|-----------|--------------|---------|------|-------------------|
| **Anchoring** | An arbitrary number pulls numeric estimates toward it | continuous | Welch's two-sample *t*-test (+ Mann–Whitney robustness check) | Tversky & Kahneman (1974), *Science* 185 |
| **Framing** (Asian Disease) | "Lives saved" vs "lives lost" wording flips risk preference | binary | two-proportion *z*-test (+ χ² cross-check) | Tversky & Kahneman (1981), *Science* 211 |
| **Decoy effect** | A deliberately dominated option shifts choice share toward a target | categorical | proportion / χ² test | Huber, Payne & Puto (1982), *JCR* 9; Ariely (2008) |

Privacy, consent, deception, and debrief commitments are documented in
[ETHICS.md](ETHICS.md). In short: **no PII is ever collected** — a participant is
only a random anonymous session UUID — and every participant is fully debriefed.

---

## Architecture

```mermaid
flowchart TD
    V[Visitor] --> APP["app.py<br/>consent → experiments → debrief"]
    APP -->|assign one arm per experiment| RAND[randomize.py]
    APP -->|one row per response| DB[("SQLite<br/>data/engine.db")]
    SIM["simulate.py<br/>(status='simulated')"] --> DB
    DB --> AN["analysis.py<br/>tests · effect sizes · CIs · power"]
    AN --> DASH["Results Dashboard<br/>(pages/)"]
    CFG["config.py<br/>registry · bilingual stimuli · benchmarks"] -.-> APP
    CFG -.-> AN
    I18N["i18n.py<br/>he / en + RTL"] -.-> APP
    I18N -.-> DASH
```

### Participant flow (a `st.session_state` step machine)

```mermaid
stateDiagram-v2
    [*] --> consent
    consent --> anchoring: create participant + randomize all conditions
    anchoring --> framing
    framing --> decoy
    decoy --> debrief: mark completed
    debrief --> [*]
```

Streamlit re-runs the whole script on every interaction, so all progress (the
session UUID, current step, condition assignments) is kept in `st.session_state`.
This is commented in depth at the top of [app.py](app.py).

---

## How the randomization works

Each arriving participant is independently assigned a condition per experiment by
**simple randomization** (a fair draw across the arms). We chose simple over
*block* randomization (which guarantees balanced group sizes) because the app
serves users concurrently and one at a time, where block-position bookkeeping is
awkward — and we *verify* balance empirically in the tests instead of assuming
it. The trade-offs (simple vs block vs stratified) are written out in
[src/randomize.py](src/randomize.py).

## How the analysis works

For each experiment, [src/analysis.py](src/analysis.py) returns a structured
result with a plain-language interpretation:

- **Anchoring** — Welch's *t*-test (no equal-variance assumption); a hand-built
  CI on the mean difference (Welch–Satterthwaite df); **Cohen's d**; a
  **Mann–Whitney U** non-parametric check (our estimates are right-skewed, so the
  *t*-test leans on the CLT); and a **percentile bootstrap CI** as a contrast to
  the analytic one.
- **Framing & Decoy** — two-proportion *z*-test + a **Newcombe CI** on the
  difference in proportions; a **χ²** test as an equivalent cross-check
  (z² ≈ χ²); **Cohen's h** effect size.
- **Power analysis** — for each, the n/group needed for 80% power at α=0.05 vs.
  the current n, yielding a "powered / not yet powered" verdict.
- **Benchmarks** — each observed effect is compared to the published value
  (stored with citations in [src/config.py](src/config.py)).

---

## Setup & run

Requires Python 3.10+ (developed on 3.12). On Windows the launcher is `py`.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1            # Windows PowerShell  (use source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
py check_setup.py                        # verify scaffolding (imports + DB round-trip)
```

Run the participant app (consent → experiments → debrief). Use the **שפה /
Language** toggle in the sidebar; Hebrew renders right-to-left:

```powershell
streamlit run app.py
```

To collect real responses, **share a public link** (data persists in local
SQLite; needs `cloudflared` — `winget install --id Cloudflare.cloudflared`):

```powershell
.\share.ps1     # prints a https://<random>.trycloudflare.com link to share
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for how this works and the optional always-on
Postgres upgrade.

The **Results Dashboard** is the second page in the sidebar. To develop/test it
before real traffic arrives, generate synthetic participants with known effects:

```powershell
py -m src.simulate --n 600 --seed 7      # realistic effects, tagged status='simulated'
py -m src.simulate --n 600 --null        # a NO-effect world, for sanity checks
py -m src.analysis                        # print the analysis to the console
```

Run the test suite:

```powershell
py -m pytest -q
```

---

## Screenshots

> _Placeholder — add captures of the consent screen, an experiment, the debrief,
> and the dashboard (Hebrew + English) here._
>
> - `reports/consent_he.png`
> - `reports/dashboard_he.png`
> - `reports/dashboard_en.png`

---

## Results summary

> ⚠️ **Illustrative — generated from simulated data** (`--seed 7`, n=600) while
> real responses are being collected. Real results will replace this. Simulated
> rows are always tagged `status='simulated'` and can be excluded in the
> dashboard, so they never silently enter reported findings.

| Experiment | Observed effect | p | Effect size | Powered? | Verdict |
|-----------|-----------------|---|-------------|----------|---------|
| Anchoring | +1,440 miles (high vs low) | < .001 | d = 1.50 (large) | yes | ✅ replicates |
| Framing | +56 pp chose "sure" (gain vs loss) | < .001 | h = 1.18 (large) | yes | ✅ replicates |
| Decoy | +49 pp chose target (with vs without decoy) | < .001 | h = 1.03 (large) | yes | ✅ replicates |

On null-simulated data (no injected effect) the same tests correctly find
nothing significant — confirming they don't manufacture effects.

---

## What I learned / limitations / future work

**What this project taught me**
- The difference between a *p-value* (surprise under the null) and an *effect
  size* (how big the effect actually is), and why power analysis ties them
  together with sample size.
- When the *t*-test's normality assumption is shaky and why a non-parametric
  check (Mann–Whitney) and a distribution-free **bootstrap** CI are worth
  reporting alongside the analytic one.
- Why **randomization** is what turns a correlational comparison into a causal
  one, and the simple-vs-block trade-off.
- That simulating data forces you to write down the **data-generating process** —
  which is exactly the model the matching test assumes.

**Limitations (read results with care)**
- **Convenience sample / self-selection.** Participants are whoever visits the
  link, not a random sample of any population. Estimates may be biased and do not
  generalize broadly.
- **Multiple comparisons.** Running three tests inflates the family-wise chance
  of at least one false positive; with three tests at α=0.05 that's ≈14%. A
  Bonferroni/Holm correction would be the principled fix if we treated these as
  one confirmatory family.
- **Between-subjects, single session.** Each person sees one arm per experiment
  (correct for framing/decoy), so we can't measure within-person reversals.
- **Ephemeral storage in the cloud.** SQLite on Streamlit Community Cloud resets
  when the container restarts (see *Deployment*), so a hosted database is needed
  to retain real responses.

**Future work**
- Add a multiple-comparisons correction and report adjusted p-values.
- Counterbalance experiment order to rule out order effects.
- Collect (with consent) a coarse, non-identifying covariate (e.g. device type)
  to enable stratified analysis.
- A real persistence layer (e.g. hosted Postgres) for live data collection.

---

_Student data-science portfolio project. Not IRB-approved research; see
[ETHICS.md](ETHICS.md) for the scope of its human-subjects protections._
