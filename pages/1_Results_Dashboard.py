"""Results dashboard (a Streamlit multipage page), bilingual (Hebrew/English).

Shows, per experiment: n per condition, the outcome visual, the test result with
effect size + CI, the power status, and a clear replication verdict — with honest
caveats about how the sample was collected.

It lives in pages/ so Streamlit adds it to the sidebar automatically. NOTE: a
participant could open this before being debriefed; seeing results could bias
their answers. For a portfolio demo that's an acceptable trade-off, but in a
"live data collection" deployment you'd gate this page.

The analysis core (src/analysis.py) returns numbers + an English interpretation.
Localization (Hebrew labels + a Hebrew reading of the result) is done HERE, in
the presentation layer, so the stats code stays language-neutral.
"""

import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.stats.proportion import proportion_confint

from src import analysis, config, db, i18n

# Use the hosted DB in the cloud (see app.py for the rationale); SQLite locally.
try:
    if "DATABASE_URL" in st.secrets:
        os.environ.setdefault("DATABASE_URL", st.secrets["DATABASE_URL"])
except Exception:
    pass

st.set_page_config(page_title="Results — The Irrationality Engine",
                   page_icon="📊", layout="wide")


# ---------------------------------------------------------------------------
# Cached data access (see comment: cache avoids re-querying + re-bootstrapping
# on every rerun; the Refresh button clears it when new responses arrive).
# ---------------------------------------------------------------------------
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
    return db.count_by_status()


# ---------------------------------------------------------------------------
# Verdict + localized interpretation
# ---------------------------------------------------------------------------
def verdict(result, lang):
    """Return (label, explanation) localized. Decision tree:
       insufficient -> significant&right -> significant&wrong ->
       not-sig&underpowered -> not-sig&powered.
    """
    pw = result.extra.get("power", {})
    if result.test_name == "(insufficient data)":
        return i18n.t("v_insufficient", lang), i18n.t("v_insufficient_exp", lang)
    if result.significant():
        if result.effect_value > 0:
            return i18n.t("v_replicated", lang), i18n.t("v_replicated_exp", lang)
        return i18n.t("v_reversed", lang), i18n.t("v_reversed_exp", lang)
    if not pw.get("powered", False):
        return i18n.t("v_underpowered", lang), i18n.t("v_underpowered_exp", lang)
    return i18n.t("v_noeffect", lang), i18n.t("v_noeffect_exp", lang)


def localized_interpretation(result, lang):
    """English: reuse the analysis sentence. Hebrew: rebuild it from the
    structured result fields so the stats core needn't know about languages."""
    if lang == "en":
        return result.interpretation
    sig = i18n.t("sig_yes", lang) if result.significant() else i18n.t("sig_no", lang)
    if result.experiment == "anchoring":
        gs = result.extra["group_stats"]
        hi_c, lo_c = analysis.DIRECTION["anchoring"]
        return i18n.t(
            "interp_anchoring", lang,
            m_hi=f"{gs[hi_c]['mean']:,.0f}", m_lo=f"{gs[lo_c]['mean']:,.0f}",
            diff=f"{result.effect_value:,.0f}",
            unit=config.EXPERIMENTS["anchoring"]["unit_he"],
            sig=sig, t=f"{result.statistic:.2f}", p=analysis._fmt_p(result.p_value),
            dlabel=result.extra["d_label"], d=f"{result.extra['cohens_d']:.2f}",
            mwp=analysis._fmt_p(result.extra["mann_whitney"]["p"]),
        )
    a_c, b_c = analysis.DIRECTION[result.experiment]
    props = result.extra["proportions"]
    label = i18n.t("label_sure", lang) if result.experiment == "framing" else i18n.t("label_target", lang)
    return i18n.t(
        "interp_proportion", lang,
        p_a=f"{props[a_c]*100:.0f}", p_b=f"{props[b_c]*100:.0f}",
        label=label, a=i18n.cond_name(a_c, lang), b=i18n.cond_name(b_c, lang),
        diff=f"{result.effect_value*100:.0f}", sig=sig,
        z=f"{result.statistic:.2f}", p=analysis._fmt_p(result.p_value),
        chip=analysis._fmt_p(result.extra["chi_square"]["p"]),
        h=f"{result.extra['cohens_h']:.2f}", hlabel=result.extra["h_label"],
    )


# ---------------------------------------------------------------------------
# Visuals
# ---------------------------------------------------------------------------
def anchoring_figure(df, lang):
    """Violin + box of estimates per condition (also reveals the right-skew)."""
    sub = df[df.experiment_key == "anchoring"]
    fig = go.Figure()
    for cond in config.EXPERIMENTS["anchoring"]["conditions"]:
        vals = sub[sub.condition == cond]["response_numeric"]
        fig.add_trace(go.Violin(y=vals, name=i18n.cond_name(cond, lang),
                                box_visible=True, meanline_visible=True, points=False))
    fig.update_layout(
        yaxis_title=f"{config.EXPERIMENTS['anchoring']['unit_he'] if lang=='he' else config.EXPERIMENTS['anchoring']['unit']}",
        showlegend=False, height=380, margin=dict(t=20, b=20))
    return fig


def proportion_figure(experiment_key, df, result, lang):
    """Bar of the proportion of interest per condition, with 95% Wilson CIs."""
    sub = df[df.experiment_key == experiment_key]
    conditions, props, err_plus, err_minus = [], [], [], []
    for cond in config.EXPERIMENTS[experiment_key]["conditions"]:
        vals = sub[sub.condition == cond]["response_numeric"].to_numpy()
        if vals.size == 0:
            continue
        k, nn = int(vals.sum()), vals.size
        p = k / nn
        lo, hi = proportion_confint(k, nn, alpha=1 - result.ci_level, method="wilson")
        conditions.append(i18n.cond_name(cond, lang))
        props.append(p)
        err_plus.append(hi - p)
        err_minus.append(p - lo)
    label = (i18n.t("label_sure", lang) if experiment_key == "framing"
             else i18n.t("label_target", lang))
    fig = go.Figure(go.Bar(
        x=conditions, y=props,
        error_y=dict(type="data", symmetric=False, array=err_plus, arrayminus=err_minus),
        text=[f"{p*100:.0f}%" for p in props], textposition="outside",
    ))
    fig.update_layout(yaxis_title=f"P({label})", yaxis_range=[0, 1], height=380,
                      margin=dict(t=20, b=20))
    return fig


# ---------------------------------------------------------------------------
# Per-experiment section
# ---------------------------------------------------------------------------
def render_experiment_section(experiment_key, df, result, lang):
    st.header(config.name(experiment_key, lang))
    left, right = st.columns([3, 2])

    with left:
        if experiment_key == "anchoring":
            st.plotly_chart(anchoring_figure(df, lang), width="stretch")
        else:
            st.plotly_chart(proportion_figure(experiment_key, df, result, lang),
                            width="stretch")

    with right:
        cols = st.columns(len(result.n))
        for col, (cond, nn) in zip(cols, result.n.items()):
            col.metric(i18n.t("n_label", lang, cond=i18n.cond_name(cond, lang)), nn)

        if result.test_name == "(insufficient data)":
            st.info(i18n.t("v_insufficient_exp", lang))
            st.divider()
            return

        st.markdown(f"**{i18n.t('test_label', lang)}:** {result.test_name}")
        c1, c2 = st.columns(2)
        c1.metric(i18n.t("statistic", lang), f"{result.statistic:.2f}")
        c2.metric(i18n.t("pvalue", lang), analysis._fmt_p(result.p_value))
        effect_name = (i18n.t("effect_anchoring", lang,
                              unit=config.EXPERIMENTS['anchoring']['unit_he'] if lang == 'he'
                              else config.EXPERIMENTS['anchoring']['unit'])
                       if experiment_key == "anchoring"
                       else i18n.t("effect_proportion", lang))
        st.metric(effect_name, f"{result.effect_value:,.3g}")
        st.caption(i18n.t("ci_caption", lang, level=int(result.ci_level * 100),
                          lo=f"{result.ci_low:,.3g}", hi=f"{result.ci_high:,.3g}"))

    # --- Verdict + power ---------------------------------------------------
    label, explanation = verdict(result, lang)
    pw = result.extra.get("power", {})
    st.subheader(label)
    st.write(explanation)

    m1, m2, m3 = st.columns(3)
    m1.metric(i18n.t("power_current", lang), pw.get("current_n_per_group", "—"))
    m2.metric(i18n.t("power_needed", lang), pw.get("n_needed_per_group", "—"))
    ap = pw.get("achieved_power")
    m3.metric(i18n.t("power_achieved", lang),
              "—" if ap is None or np.isnan(ap) else f"{ap:.2f}")
    if pw.get("achieved_power_approx"):
        m3.caption(i18n.t("power_approx", lang))

    es_key = "cohens_d" if experiment_key == "anchoring" else "cohens_h"
    es_name = "Cohen's d" if experiment_key == "anchoring" else "Cohen's h"
    if es_key in result.extra:
        lbl = result.extra.get("d_label", result.extra.get("h_label", ""))
        st.caption(i18n.t("effect_size_label", lang, name=es_name,
                          value=f"{result.extra[es_key]:.2f}", label=lbl))
    st.write(localized_interpretation(result, lang))

    bm = result.extra.get("benchmark", {})
    if bm:
        with st.expander(i18n.t("benchmark_expander", lang)):
            st.write(bm.get("note", ""))
            st.caption(i18n.t("source", lang, citation=bm.get("citation", "")))

    with st.expander(i18n.t("robustness_expander", lang)):
        if experiment_key == "anchoring":
            mw, bc = result.extra["mann_whitney"], result.extra["bootstrap_ci"]
            st.write(i18n.t("mw_text", lang, u=f"{mw['U']:.0f}", p=analysis._fmt_p(mw["p"])))
            st.write(i18n.t("boot_text", lang, lo=f"{bc[0]:,.0f}", hi=f"{bc[1]:,.0f}",
                            alo=f"{result.ci_low:,.0f}", ahi=f"{result.ci_high:,.0f}"))
        else:
            cs = result.extra["chi_square"]
            st.write(i18n.t("chi_text", lang, dof=cs["dof"], chi2=f"{cs['chi2']:.2f}",
                            p=analysis._fmt_p(cs["p"])))
    st.divider()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
def main():
    lang = i18n.language_selector()
    i18n.apply_direction(lang)

    st.title(i18n.t("dash_title", lang))
    st.write(i18n.t("dash_intro", lang))
    with st.expander(i18n.t("legend_expander", lang)):
        st.markdown(i18n.t("legend_body", lang))

    counts = participant_counts()
    real = counts.get(config.STATUS_COMPLETED, 0) + counts.get(config.STATUS_IN_PROGRESS, 0)
    sim = counts.get(config.STATUS_SIMULATED, 0)

    top1, top2, top3 = st.columns([2, 2, 3])
    top1.metric(i18n.t("real_participants", lang), real)
    top2.metric(i18n.t("simulated_participants", lang), sim)
    with top3:
        include_sim = st.toggle(i18n.t("include_simulated", lang), value=True,
                                help=i18n.t("include_simulated_help", lang))
        if st.button(i18n.t("refresh", lang)):
            st.cache_data.clear()
            st.rerun()

    if include_sim and sim > 0:
        st.warning(i18n.t("sim_warning", lang))
    st.info(i18n.t("caveat", lang))

    df = load_dataframe(include_sim)
    results = load_results(include_sim)
    for key in config.EXPERIMENT_KEYS:
        render_experiment_section(key, df, results[key], lang)


if __name__ == "__main__":
    main()
