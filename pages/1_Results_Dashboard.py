"""Results dashboard (a Streamlit multipage page).

Shows, per experiment: n per condition, the outcome visual, the test result with
effect size + CI, the power status, and a clear replication verdict — with honest
caveats about how the sample was collected.

It lives in pages/ so Streamlit adds it to the sidebar automatically. NOTE: a
participant could open this before being debriefed; seeing results could bias
their answers. For a portfolio demo that's an acceptable trade-off, but in a
"live data collection" deployment you'd gate this page.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.stats.proportion import proportion_confint

from src import analysis, config, db

st.set_page_config(page_title="Results — The Irrationality Engine",
                   page_icon="📊", layout="wide")


# ---------------------------------------------------------------------------
# Cached data access
# ---------------------------------------------------------------------------
# st.cache_data memoizes a function's return keyed by its arguments, so we don't
# re-query the DB and re-run the bootstrap on every Streamlit rerun (which would
# happen on every widget click). Trade-off: the cache can go stale if new
# responses arrive — so we expose a "Refresh" button that clears it. The cache
# key here is `include_simulated`, so the real-only and with-simulated views are
# cached separately.
@st.cache_data
def load_dataframe(include_simulated):
    rows = db.get_responses(include_simulated=include_simulated)
    if not rows:
        return pd.DataFrame(columns=["experiment_key", "condition",
                                     "response_numeric", "response_raw"])
    return pd.DataFrame([dict(r) for r in rows])


@st.cache_data
def load_results(include_simulated):
    return analysis.analyze_all(include_simulated=include_simulated)


@st.cache_data
def participant_counts():
    conn = db.get_connection()
    try:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS n FROM participants GROUP BY status"
        ).fetchall()
    finally:
        conn.close()
    return {r["status"]: r["n"] for r in rows}


# ---------------------------------------------------------------------------
# Replication verdict (presentation logic, kept out of the analysis core)
# ---------------------------------------------------------------------------
def verdict(result):
    """Return (emoji_label, explanation) summarizing whether the effect replicated.

    Decision tree (expected direction = effect_value > 0, because DIRECTION lists
    the expected-higher arm first):
      * not enough data            -> "Not enough data"
      * significant & right way    -> "Replicated"
      * significant & wrong way    -> "Significant but reversed"
      * not significant & underpowered -> "Not yet powered" (absence of evidence)
      * not significant & powered  -> "No effect detected" (evidence of absence-ish)
    """
    pw = result.extra.get("power", {})
    if result.test_name == "(insufficient data)":
        return "⏳ Not enough data", "Collect more responses to run the test."
    powered = pw.get("powered", False)
    if result.significant():
        if result.effect_value > 0:
            return "✅ Replicated", "Effect is significant and in the predicted direction."
        return "↪️ Significant but reversed", "Significant, but opposite to the predicted direction."
    if not powered:
        return ("⏳ Not yet powered",
                "No significant effect — but we don't yet have enough data to "
                "reliably detect one (absence of evidence ≠ evidence of absence).")
    return ("➖ No effect detected",
            "No significant effect despite having adequate power to find one.")


# ---------------------------------------------------------------------------
# Visuals
# ---------------------------------------------------------------------------
def anchoring_figure(df):
    """Violin + box of estimates per condition (shows the right-skew, too)."""
    sub = df[df.experiment_key == "anchoring"]
    fig = go.Figure()
    for cond in config.EXPERIMENTS["anchoring"]["conditions"]:
        vals = sub[sub.condition == cond]["response_numeric"]
        fig.add_trace(go.Violin(y=vals, name=cond, box_visible=True,
                                meanline_visible=True, points=False))
    fig.update_layout(yaxis_title=f"estimate ({config.EXPERIMENTS['anchoring']['unit']})",
                      showlegend=False, height=380, margin=dict(t=20, b=20))
    return fig


def proportion_figure(experiment_key, df, result):
    """Bar of the proportion of interest per condition, with 95% Wilson CIs.

    The error bars are each condition's own CI for its proportion (Wilson method,
    which behaves well near 0/1) — a visual companion to the test's CI on the
    DIFFERENCE between them.
    """
    sub = df[df.experiment_key == experiment_key]
    conditions, props, err_plus, err_minus = [], [], [], []
    for cond in config.EXPERIMENTS[experiment_key]["conditions"]:
        vals = sub[sub.condition == cond]["response_numeric"].to_numpy()
        if vals.size == 0:
            continue
        k, nn = int(vals.sum()), vals.size
        p = k / nn
        lo, hi = proportion_confint(k, nn, alpha=1 - result.ci_level, method="wilson")
        conditions.append(cond)
        props.append(p)
        err_plus.append(hi - p)
        err_minus.append(p - lo)
    label = "P(sure option)" if experiment_key == "framing" else "P(target option)"
    fig = go.Figure(go.Bar(
        x=conditions, y=props,
        error_y=dict(type="data", symmetric=False, array=err_plus, arrayminus=err_minus),
        text=[f"{p*100:.0f}%" for p in props], textposition="outside",
    ))
    fig.update_layout(yaxis_title=label, yaxis_range=[0, 1], height=380,
                      margin=dict(t=20, b=20))
    return fig


# ---------------------------------------------------------------------------
# Per-experiment section
# ---------------------------------------------------------------------------
def render_experiment_section(experiment_key, df, result):
    exp = config.EXPERIMENTS[experiment_key]
    st.header(exp["name"])

    left, right = st.columns([3, 2])

    with left:
        if experiment_key == "anchoring":
            st.plotly_chart(anchoring_figure(df), width="stretch")
        else:
            st.plotly_chart(proportion_figure(experiment_key, df, result),
                            width="stretch")

    with right:
        # n per condition
        cols = st.columns(len(result.n))
        for col, (cond, nn) in zip(cols, result.n.items()):
            col.metric(f"n ({cond})", nn)

        if result.test_name == "(insufficient data)":
            st.info(result.interpretation)
            return

        # Test result + effect size + CI
        st.markdown(f"**Test:** {result.test_name}")
        c1, c2 = st.columns(2)
        c1.metric("statistic", f"{result.statistic:.2f}")
        c2.metric("p-value", analysis._fmt_p(result.p_value))
        st.metric(result.effect_name, f"{result.effect_value:,.3g}",
                  help="The estimated effect (treatment arm minus baseline).")
        st.caption(
            f"{int(result.ci_level*100)}% CI on the effect: "
            f"[{result.ci_low:,.3g}, {result.ci_high:,.3g}]"
        )

    # --- Verdict + power (full width) --------------------------------------
    label, explanation = verdict(result)
    pw = result.extra.get("power", {})
    st.subheader(label)
    st.write(explanation)

    m1, m2, m3 = st.columns(3)
    m1.metric("current n / group", pw.get("current_n_per_group", "—"))
    m2.metric("n / group for 80% power", pw.get("n_needed_per_group", "—"))
    ap = pw.get("achieved_power")
    m3.metric("achieved power", "—" if ap is None or np.isnan(ap) else f"{ap:.2f}")
    if pw.get("achieved_power_approx"):
        m3.caption("≈ (normal approximation)")

    # Effect size + plain-language reading + benchmark
    es_key = "cohens_d" if experiment_key == "anchoring" else "cohens_h"
    es_name = "Cohen's d" if experiment_key == "anchoring" else "Cohen's h"
    if es_key in result.extra:
        st.caption(f"**Effect size:** {es_name} = {result.extra[es_key]:.2f} "
                   f"({result.extra.get('d_label', result.extra.get('h_label',''))})")
    st.write(result.interpretation)

    bm = result.extra.get("benchmark", {})
    if bm:
        with st.expander("Compare to the published benchmark"):
            st.write(bm.get("note", ""))
            st.caption(f"Source: {bm.get('citation', '')}")

    # Robustness extras
    with st.expander("Robustness checks"):
        if experiment_key == "anchoring":
            mw = result.extra["mann_whitney"]
            bc = result.extra["bootstrap_ci"]
            st.write(f"- **Mann–Whitney U** (non-parametric): U={mw['U']:.0f}, "
                     f"p={analysis._fmt_p(mw['p'])} — agrees with the t-test.")
            st.write(f"- **Bootstrap 95% CI** on the mean difference: "
                     f"[{bc[0]:,.0f}, {bc[1]:,.0f}] — compare to the analytic CI "
                     f"[{result.ci_low:,.0f}, {result.ci_high:,.0f}].")
        else:
            cs = result.extra["chi_square"]
            st.write(f"- **Chi-square** test of independence: "
                     f"χ²({cs['dof']})={cs['chi2']:.2f}, p={analysis._fmt_p(cs['p'])} "
                     f"— equivalent cross-check of the z-test (z² ≈ χ²).")
    st.divider()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
def main():
    st.title("📊 Results Dashboard")
    st.write("Do the classic effects replicate in our sample? Below, per "
             "experiment: the data, the test, the effect size, and whether we're "
             "powered to draw a conclusion.")

    counts = participant_counts()
    real = counts.get(config.STATUS_COMPLETED, 0) + counts.get(config.STATUS_IN_PROGRESS, 0)
    sim = counts.get(config.STATUS_SIMULATED, 0)

    top1, top2, top3 = st.columns([2, 2, 3])
    top1.metric("real participants", real)
    top2.metric("simulated participants", sim)
    with top3:
        include_sim = st.toggle("Include simulated data", value=True,
                                help="Simulated rows are tagged in the DB and "
                                     "excluded when this is off, so they never "
                                     "silently enter reported results.")
        if st.button("🔄 Refresh data (clear cache)"):
            st.cache_data.clear()
            st.rerun()

    if include_sim and sim > 0:
        st.warning("⚠️ Showing **simulated** data (synthetic, for development/"
                   "testing). Turn off the toggle to see real responses only.")

    # Honest caveats about the sample — required context for any verdict.
    st.info(
        "**Read results with care.** Participants are self-selected web visitors "
        "(a *convenience sample*), not a random sample of any population, so "
        "estimates may be biased and don't generalize broadly. We also run three "
        "tests, which inflates the chance of at least one false positive "
        "(*multiple comparisons*)."
    )

    df = load_dataframe(include_sim)
    results = load_results(include_sim)
    for key in config.EXPERIMENT_KEYS:
        render_experiment_section(key, df, results[key])


if __name__ == "__main__":
    main()
