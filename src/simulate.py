"""Generate synthetic participants with KNOWN, tunable effects.

Why simulate?
-------------
Real web traffic starts at ~zero, but we need data NOW to build and test the
analysis and dashboard. By simulating from a data-generating process (DGP) whose
true effect we choose, we get *ground truth*: we can check that our Phase-5 tests
recover the effect we put in, and that they correctly find ~nothing when we
simulate a null (no-effect) world.

Teaching point: to simulate data you must understand BOTH the phenomenon and the
statistical model behind it. Each experiment below states its DGP explicitly —
that DGP is exactly the model the matching hypothesis test assumes.

Safety
------
Every simulated participant is written with status='simulated'. The analysis and
dashboard can exclude these rows, so synthetic data is never silently mixed into
reported (real) results. Re-running this script CLEARS previously simulated rows
first (unless --append), so it never duplicates data.

CLI
---
    py -m src.simulate --n 400 --seed 7        # default effect sizes
    py -m src.simulate --n 400 --null          # NO-effect world (for tests)
    py -m src.simulate --n 400 --append        # keep existing simulated rows
"""

import argparse
import math

import numpy as np

from src import config, db, experiments


# ---------------------------------------------------------------------------
# Ground-truth parameters (the "true" effects we inject). All tunable.
# ---------------------------------------------------------------------------
def default_params():
    """Realistic effects, loosely matching the published benchmarks."""
    return {
        # ANCHORING DGP: log(estimate) ~ Normal(mu_c, sigma), i.e. estimate is
        # LOGNORMAL — positive and right-skewed, like real magnitude estimates.
        # We choose mu_c so the *mean* estimate equals the target for each
        # condition (mu = ln(mean) - sigma^2/2, since E[lognormal]=exp(mu+s^2/2)).
        # The high anchor produces a higher mean -> that gap IS the anchoring effect.
        "anchoring": {"mean_low": 1000.0, "mean_high": 2500.0, "log_sigma": 0.5},

        # FRAMING DGP: choose SURE option ~ Bernoulli(p), p depends on the frame.
        # Gain frame -> mostly risk-averse (high p_sure); loss frame -> mostly
        # risk-seeking (low p_sure). The gap is the framing effect.
        "framing": {"p_sure_gain": 0.72, "p_sure_loss": 0.22},

        # DECOY DGP: choice ~ Categorical over the options available in each
        # condition. Adding the dominated decoy raises the TARGET share.
        "decoy": {
            "no_decoy": {"competitor": 0.68, "target": 0.32},
            "with_decoy": {"competitor": 0.15, "decoy": 0.01, "target": 0.84},
        },
    }


def null_params():
    """A world with NO effect: both conditions share the same distribution.

    Used to confirm our tests DON'T cry wolf — on null data they should fail to
    reject the null hypothesis most of the time (only ~alpha false positives).
    """
    return {
        "anchoring": {"mean_low": 1750.0, "mean_high": 1750.0, "log_sigma": 0.5},
        "framing": {"p_sure_gain": 0.50, "p_sure_loss": 0.50},
        "decoy": {
            "no_decoy": {"competitor": 0.68, "target": 0.32},
            "with_decoy": {"competitor": 0.68, "target": 0.32},  # decoy absent, same target share
        },
    }


# ---------------------------------------------------------------------------
# Per-experiment draws from the DGP
# ---------------------------------------------------------------------------
def _draw_anchoring(rng, condition, p):
    """Return (raw_string, numeric_estimate) for one anchoring response."""
    mean = p["mean_low"] if condition == "low_anchor" else p["mean_high"]
    sigma = p["log_sigma"]
    mu = math.log(mean) - sigma ** 2 / 2.0          # so E[estimate] == mean
    estimate = float(rng.lognormal(mean=mu, sigma=sigma))
    estimate = max(1.0, estimate)                    # estimates are positive
    return str(int(round(estimate))), estimate


def _draw_framing(rng, condition, p):
    """Return (raw_key, numeric) where numeric=1 if SURE option chosen."""
    p_sure = p["p_sure_gain"] if condition == "gain_frame" else p["p_sure_loss"]
    chose_sure = rng.random() < p_sure               # Bernoulli(p_sure)
    return ("sure", 1.0) if chose_sure else ("risky", 0.0)


def _draw_decoy(rng, condition, p):
    """Return (raw_key, numeric) where numeric=1 if TARGET option chosen."""
    probs = p[condition]
    keys = list(probs.keys())
    weights = np.array([probs[k] for k in keys], dtype=float)
    weights = weights / weights.sum()                # normalize to sum 1
    chosen = rng.choice(keys, p=weights)             # Categorical draw
    return chosen, (1.0 if chosen == "target" else 0.0)


# ---------------------------------------------------------------------------
# Insertion
# ---------------------------------------------------------------------------
def clear_simulated(db_path=None):
    """Delete all simulated participants and their responses. Returns count."""
    conn = db.get_connection(db_path)
    try:
        ids = [r["id"] for r in conn.execute(
            "SELECT id FROM participants WHERE status = ?", (config.STATUS_SIMULATED,)
        ).fetchall()]
        if ids:
            qmarks = ",".join("?" * len(ids))
            conn.execute(f"DELETE FROM responses WHERE participant_id IN ({qmarks})", ids)
            conn.execute(f"DELETE FROM participants WHERE id IN ({qmarks})", ids)
            conn.commit()
        return len(ids)
    finally:
        conn.close()


def simulate(n=400, seed=None, params=None, append=False, db_path=None):
    """Create `n` simulated participants, each answering all three experiments.

    Mirrors the real flow: each participant is independently, simply randomized
    to a condition per experiment, then a response is drawn from that condition's
    DGP. Everything is tagged status='simulated'.
    """
    params = params or default_params()
    rng = np.random.default_rng(seed)               # reproducible if seed given
    db.init_db(db_path)

    if not append:
        removed = clear_simulated(db_path)
        if removed:
            print(f"Cleared {removed} previously simulated participants.")

    conn = db.get_connection(db_path)
    try:
        for _ in range(n):
            session_uuid = "SIM-" + rng.integers(0, 2**63).__str__() + "-" + str(rng.integers(0, 10**9))
            cur = conn.execute(
                "INSERT INTO participants (session_uuid, started_at, completed_at, status) "
                "VALUES (?, ?, ?, ?)",
                (session_uuid, db._utc_now_iso(), db._utc_now_iso(), config.STATUS_SIMULATED),
            )
            pid = cur.lastrowid

            for key in config.EXPERIMENT_KEYS:
                # Simple randomization, matching production (uniform over arms).
                condition = rng.choice(config.EXPERIMENTS[key]["conditions"])
                if key == "anchoring":
                    raw, numeric = _draw_anchoring(rng, condition, params["anchoring"])
                    prompt = experiments.anchoring_estimate_question()
                elif key == "framing":
                    raw, numeric = _draw_framing(rng, condition, params["framing"])
                    prompt = experiments.framing_scenario()
                else:  # decoy
                    raw, numeric = _draw_decoy(rng, condition, params["decoy"])
                    prompt = experiments.decoy_scenario()

                # Plausible reaction time (lognormal, ~4s); not analyzed, kept realistic.
                rt = int(rng.lognormal(mean=math.log(4000), sigma=0.4))
                conn.execute(
                    "INSERT INTO responses (participant_id, experiment_key, condition, "
                    "prompt_shown, response_raw, response_numeric, response_time_ms, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, key, str(condition), prompt, str(raw), float(numeric), rt,
                     db._utc_now_iso()),
                )
        conn.commit()
    finally:
        conn.close()
    return n


# ---------------------------------------------------------------------------
# Summary (shows that the observed data matches the injected ground truth)
# ---------------------------------------------------------------------------
def summarize(db_path=None):
    """Print observed effects from simulated rows next to a plain description."""
    print("\nObserved in simulated data (sanity vs. the injected ground truth):")
    rows = db.get_responses(db_path=db_path)  # includes simulated
    # Keep only simulated participants.
    conn = db.get_connection(db_path)
    sim_pids = {r["id"] for r in conn.execute(
        "SELECT id FROM participants WHERE status=?", (config.STATUS_SIMULATED,)
    ).fetchall()}
    conn.close()
    rows = [r for r in rows if r["participant_id"] in sim_pids]

    for key in config.EXPERIMENT_KEYS:
        sub = [r for r in rows if r["experiment_key"] == key]
        print(f"\n  {config.EXPERIMENTS[key]['name']}:")
        for cond in config.EXPERIMENTS[key]["conditions"]:
            vals = [r["response_numeric"] for r in sub if r["condition"] == cond]
            if not vals:
                continue
            arr = np.array(vals)
            if key == "anchoring":
                print(f"    {cond:12s} n={len(arr):4d}  mean estimate = {arr.mean():8.1f}")
            else:
                label = "P(sure)" if key == "framing" else "P(target)"
                print(f"    {cond:12s} n={len(arr):4d}  {label} = {arr.mean():.3f}")


def main():
    parser = argparse.ArgumentParser(description="Simulate participants for The Irrationality Engine.")
    parser.add_argument("--n", type=int, default=400, help="number of participants (default 400)")
    parser.add_argument("--seed", type=int, default=None, help="RNG seed for reproducibility")
    parser.add_argument("--null", action="store_true", help="simulate a NO-effect world")
    parser.add_argument("--append", action="store_true", help="keep existing simulated rows")
    args = parser.parse_args()

    params = null_params() if args.null else default_params()
    mode = "NULL (no effect)" if args.null else "default effects"
    print(f"Simulating {args.n} participants [{mode}], seed={args.seed} ...")
    simulate(n=args.n, seed=args.seed, params=params, append=args.append)
    summarize()
    print(f"\nDone. Total participants in DB: {db.count_participants()} "
          f"(simulated rows are tagged status='simulated').")


if __name__ == "__main__":
    main()
