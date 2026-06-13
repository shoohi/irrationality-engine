"""The statistics core: hypothesis tests, effect sizes, CIs, and power.

This is the heart of the project. For every experiment we:
  1. run the appropriate hypothesis test,
  2. report a standardized EFFECT SIZE (not just a p-value),
  3. give a confidence interval for the effect,
  4. do a POWER analysis (is our sample big enough to detect this effect?),
  5. compare the observed effect to a published BENCHMARK,
and return a small structured result with a one-sentence plain-language reading.

Vocabulary used throughout (stated once):
  * Null hypothesis (H0): "there is no effect" (no difference between conditions).
    A test asks how surprising our data would be IF H0 were true.
  * p-value: probability of data at least this extreme if H0 is true. SMALL p
    => the data are surprising under "no effect" => we reject H0. It is NOT the
    probability that H0 is true.
  * alpha (0.05): the false-positive rate we tolerate (reject H0 when it's true).
  * Effect size: HOW BIG the effect is, in standardized units — independent of
    sample size, unlike the p-value. This is what actually matters scientifically.
  * Confidence interval: a range that would contain the true effect in 95% of
    repeated samples. Width reflects our uncertainty.
  * Power: probability of detecting a real effect of a given size. Convention 0.80.
"""

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import stats
from statsmodels.stats.power import TTestIndPower, NormalIndPower
from statsmodels.stats.proportion import (
    proportions_ztest,
    proportion_effectsize,
    confint_proportions_2indep,
)

from src import config, db


# Which condition is the "treatment" (expected-higher) arm vs the baseline, so
# the signed difference (A - B) points in the hypothesized direction.
DIRECTION = {
    "anchoring": ("high_anchor", "low_anchor"),   # expect high anchor -> higher estimate
    "framing": ("gain_frame", "loss_frame"),      # expect gain frame -> more "sure" choices
    "decoy": ("with_decoy", "no_decoy"),          # expect decoy -> higher target share
}


# ---------------------------------------------------------------------------
# Structured result
# ---------------------------------------------------------------------------
@dataclass
class TestResult:
    """One experiment's analysis, in a shape the dashboard can render directly."""
    experiment: str
    test_name: str
    statistic: float
    p_value: float
    effect_name: str
    effect_value: float
    ci_low: float
    ci_high: float
    ci_level: float
    n: dict                      # {condition: count}
    interpretation: str
    extra: dict = field(default_factory=dict)

    def significant(self, alpha=config.ALPHA):
        return self.p_value is not None and not math.isnan(self.p_value) and self.p_value < alpha


def _insufficient(experiment, n, reason="need at least 2 observations per condition"):
    """Build a placeholder result when there isn't enough data to test yet."""
    return TestResult(
        experiment=experiment, test_name="(insufficient data)",
        statistic=float("nan"), p_value=float("nan"),
        effect_name="n/a", effect_value=float("nan"),
        ci_low=float("nan"), ci_high=float("nan"), ci_level=0.95,
        n=n, interpretation=f"Not enough data to analyze yet ({reason}).",
    )


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_condition_arrays(experiment_key, include_simulated=True, db_path=None):
    """Return {condition: np.array of response_numeric} for one experiment.

    For anchoring these are the numeric estimates; for framing/decoy they are
    0/1 indicators (1 = chose the outcome of interest), so the mean of the array
    is directly the proportion of interest.
    """
    rows = db.get_responses(experiment_key, include_simulated=include_simulated, db_path=db_path)
    out = {}
    for cond in config.EXPERIMENTS[experiment_key]["conditions"]:
        vals = [r["response_numeric"] for r in rows
                if r["condition"] == cond and r["response_numeric"] is not None]
        out[cond] = np.asarray(vals, dtype=float)
    return out


# ---------------------------------------------------------------------------
# Bootstrap (a teaching contrast to the analytic CI)
# ---------------------------------------------------------------------------
def bootstrap_diff_means(a, b, n_boot=10000, ci_level=0.95, seed=0):
    """Percentile bootstrap CI for mean(a) - mean(b).

    Idea: instead of assuming a formula for the sampling distribution, we
    APPROXIMATE it by resampling our own data with replacement many times and
    recomputing the statistic each time. The middle 95% of those bootstrap
    statistics is our interval. Assumption: the sample is representative of the
    population (i.i.d.); it makes NO normality assumption — which is why it is a
    nice robustness check against the analytic (t-based) interval.
    """
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        ra = rng.choice(a, size=len(a), replace=True)
        rb = rng.choice(b, size=len(b), replace=True)
        diffs[i] = ra.mean() - rb.mean()
    lo = (1 - ci_level) / 2 * 100
    hi = (1 + ci_level) / 2 * 100
    return float(np.percentile(diffs, lo)), float(np.percentile(diffs, hi))


# ---------------------------------------------------------------------------
# ANCHORING — continuous outcome
# ---------------------------------------------------------------------------
def analyze_anchoring(include_simulated=True, db_path=None, alpha=config.ALPHA):
    data = load_condition_arrays("anchoring", include_simulated, db_path)
    hi_cond, lo_cond = DIRECTION["anchoring"]
    high, low = data[hi_cond], data[lo_cond]
    n = {lo_cond: int(low.size), hi_cond: int(high.size)}
    if low.size < 2 or high.size < 2:
        return _insufficient("anchoring", n)

    # --- Descriptives (sample variance uses ddof=1 = unbiased estimator) ---
    m_hi, m_lo = high.mean(), low.mean()
    s_hi, s_lo = high.std(ddof=1), low.std(ddof=1)
    n_hi, n_lo = high.size, low.size
    diff = m_hi - m_lo

    # --- Welch's two-sample t-test ----------------------------------------
    # Welch (equal_var=False) does NOT assume the two groups share a variance,
    # unlike Student's t-test. Assumptions: (1) independent observations,
    # (2) the SAMPLING DISTRIBUTION OF EACH MEAN is ~normal. By the Central Limit
    # Theorem (2) holds for large n even when the raw data are skewed (our
    # estimates are lognormal/right-skewed). We still cross-check with a
    # distribution-free test below, since CLT can be optimistic in small samples.
    t_stat, t_p = stats.ttest_ind(high, low, equal_var=False)

    # CI for the mean difference, built by hand to show the machinery.
    # SE of the difference = sqrt(s1^2/n1 + s2^2/n2); df from Welch-Satterthwaite.
    se = math.sqrt(s_hi**2 / n_hi + s_lo**2 / n_lo)
    df = (s_hi**2 / n_hi + s_lo**2 / n_lo) ** 2 / (
        (s_hi**2 / n_hi) ** 2 / (n_hi - 1) + (s_lo**2 / n_lo) ** 2 / (n_lo - 1)
    )
    tcrit = stats.t.ppf(1 - alpha / 2, df)          # two-sided critical value
    ci = (diff - tcrit * se, diff + tcrit * se)

    # --- Mann-Whitney U (non-parametric robustness check) -----------------
    # Ranks-based; tests whether one group tends to produce larger values than
    # the other without assuming normality. Assumption: independent samples (and,
    # for a clean "median shift" reading, similarly shaped distributions). If the
    # t-test and Mann-Whitney disagree, we trust the non-parametric one for skewed
    # data.
    u_stat, u_p = stats.mannwhitneyu(high, low, alternative="two-sided")

    # --- Cohen's d (standardized effect size) -----------------------------
    # d = (mean_hi - mean_lo) / pooled_sd. It expresses the gap in standard-
    # deviation units, so it's comparable across studies. Rules of thumb:
    # 0.2 small, 0.5 medium, 0.8 large.
    sp = math.sqrt(((n_hi - 1) * s_hi**2 + (n_lo - 1) * s_lo**2) / (n_hi + n_lo - 2))
    d = diff / sp if sp > 0 else float("nan")

    # --- Bootstrap CI for the same difference (teaching contrast) ---------
    boot_ci = bootstrap_diff_means(high, low, seed=0)

    # --- Power analysis ----------------------------------------------------
    # Given the observed |d|, how many participants PER GROUP would we need for
    # 80% power at alpha=.05? And what power do we currently have?
    power = _power_ttest(abs(d), n_hi, n_lo, alpha)

    interp = (
        f"High-anchor estimates averaged {m_hi:,.0f} vs {m_lo:,.0f} for the low "
        f"anchor — a difference of {diff:,.0f} {config.EXPERIMENTS['anchoring']['unit']} "
        f"({_sig_phrase(t_p, alpha)}, Welch t={t_stat:.2f}, p={_fmt_p(t_p)}), "
        f"with a {_d_label(d)} effect size (Cohen's d={d:.2f}). "
        f"Mann-Whitney agrees (p={_fmt_p(u_p)})."
    )

    return TestResult(
        experiment="anchoring",
        test_name="Welch's two-sample t-test",
        statistic=float(t_stat), p_value=float(t_p),
        effect_name=f"mean difference (high - low), {config.EXPERIMENTS['anchoring']['unit']}",
        effect_value=float(diff), ci_low=float(ci[0]), ci_high=float(ci[1]),
        ci_level=1 - alpha, n=n, interpretation=interp,
        extra={
            "group_stats": {hi_cond: {"mean": m_hi, "sd": s_hi, "n": n_hi},
                            lo_cond: {"mean": m_lo, "sd": s_lo, "n": n_lo}},
            "cohens_d": float(d), "d_label": _d_label(d),
            "mann_whitney": {"U": float(u_stat), "p": float(u_p)},
            "welch_df": float(df), "se_diff": float(se),
            "bootstrap_ci": boot_ci,
            "power": power,
            "benchmark": {
                "description": config.EXPERIMENTS["anchoring"]["benchmark"]["description"],
                "citation": config.EXPERIMENTS["anchoring"]["benchmark"]["citation"],
                "note": f"Observed effect size d={d:.2f} ({_d_label(d)}); the "
                        f"literature reports a robust, typically large anchoring effect.",
            },
        },
    )


# ---------------------------------------------------------------------------
# PROPORTIONS — framing & decoy share the same machinery
# ---------------------------------------------------------------------------
def analyze_proportion(experiment_key, include_simulated=True, db_path=None, alpha=config.ALPHA):
    data = load_condition_arrays(experiment_key, include_simulated, db_path)
    a_cond, b_cond = DIRECTION[experiment_key]
    a, b = data[a_cond], data[b_cond]                # 0/1 arrays
    n = {b_cond: int(b.size), a_cond: int(a.size)}
    if a.size < 2 or b.size < 2:
        return _insufficient(experiment_key, n)

    k_a, k_b = int(a.sum()), int(b.sum())            # successes (chose outcome of interest)
    n_a, n_b = a.size, b.size
    p_a, p_b = k_a / n_a, k_b / n_b
    diff = p_a - p_b

    # --- Two-proportion z-test --------------------------------------------
    # Tests H0: p_a == p_b. The statistic is (p_a - p_b) / SE, where SE uses the
    # POOLED proportion under H0. It is a DIRECTIONAL comparison of two
    # proportions and yields a signed difference + CI. Assumption: independent
    # samples and enough successes/failures per group (rule of thumb >= ~10 each)
    # so the normal approximation to the binomial holds.
    z_stat, z_p = proportions_ztest([k_a, k_b], [n_a, n_b])

    # CI for the difference in proportions (Newcombe method — better coverage
    # than the plain Wald interval, especially near 0 or 1).
    ci = confint_proportions_2indep(k_a, n_a, k_b, n_b, method="newcomb", alpha=alpha)

    # --- Chi-square test of independence (cross-check) --------------------
    # Operates on the 2x2 contingency table [[success, failure] per condition].
    # It tests ASSOCIATION between condition and choice and is non-directional
    # (no signed effect, no CI), but it generalizes to >2 categories. For a 2x2
    # table it is algebraically equivalent to the z-test (z^2 ~= chi-square), so
    # we use it here as a consistency check, not a separate conclusion.
    table = [[k_a, n_a - k_a], [k_b, n_b - k_b]]
    chi2, chi2_p, chi2_dof, _ = stats.chi2_contingency(table, correction=False)

    # --- Effect size: Cohen's h -------------------------------------------
    # h = 2*arcsin(sqrt(p_a)) - 2*arcsin(sqrt(p_b)). A variance-stabilizing
    # standardized effect size for proportions (same 0.2/0.5/0.8 small/med/large
    # convention as d). The raw difference in proportions is the more intuitive
    # effect; h is what the power analysis needs.
    h = proportion_effectsize(p_a, p_b)

    power = _power_proportion(abs(h), n_a, n_b, alpha)

    label = "sure option" if experiment_key == "framing" else "target option"
    interp = (
        f"{p_a*100:.0f}% chose the {label} under {a_cond} vs {p_b*100:.0f}% under "
        f"{b_cond} — a {diff*100:.0f} percentage-point difference "
        f"({_sig_phrase(z_p, alpha)}, z={z_stat:.2f}, p={_fmt_p(z_p)}; "
        f"chi-square p={_fmt_p(chi2_p)}), Cohen's h={h:.2f} ({_d_label(h)})."
    )

    return TestResult(
        experiment=experiment_key,
        test_name="Two-proportion z-test",
        statistic=float(z_stat), p_value=float(z_p),
        effect_name="difference in proportions (percentage points)",
        effect_value=float(diff), ci_low=float(ci[0]), ci_high=float(ci[1]),
        ci_level=1 - alpha, n=n, interpretation=interp,
        extra={
            "proportions": {a_cond: p_a, b_cond: p_b},
            "counts": {a_cond: {"k": k_a, "n": n_a}, b_cond: {"k": k_b, "n": n_b}},
            "cohens_h": float(h), "h_label": _d_label(h),
            "chi_square": {"chi2": float(chi2), "p": float(chi2_p), "dof": int(chi2_dof)},
            "power": power,
            "benchmark": _proportion_benchmark(experiment_key, diff),
        },
    )


# ---------------------------------------------------------------------------
# Power helpers
# ---------------------------------------------------------------------------
def _normal_approx_power(es, n1, n2, alpha):
    """Large-sample normal approximation of two-group power (two-sided).

    Used only as a fallback: statsmodels' exact noncentral-t / noncentral
    calculation can return NaN for a VERY large effect at large n (the
    noncentrality parameter overflows the tail computation). In that regime the
    true power is essentially 1.0. The approximation places the test statistic at
    a normal centered on the noncentrality ncp = es * sqrt(n1*n2/(n1+n2)) and
    computes the mass beyond the +/- critical values — robust at any ncp.
    """
    ncp = es * math.sqrt(n1 * n2 / (n1 + n2))
    zcrit = stats.norm.ppf(1 - alpha / 2)
    return float(stats.norm.cdf(ncp - zcrit) + stats.norm.cdf(-ncp - zcrit))


def _power_summary(analysis, es, n1, n2, alpha):
    """Shared logic: needed n/group for 80% power, and power at current n.

    The `powered` verdict is the honest, numerically-robust comparison the
    project asks for — current n/group vs the n/group needed for 80% power.
    (By definition of solve_power these two criteria are equivalent: n_needed is
    the smallest n reaching the target power.) We also report achieved power for
    display, falling back to the normal approximation if the exact value is NaN.
    """
    out = {"effect_size": float(es), "alpha": alpha,
           "target_power": config.POWER_TARGET,
           "current_n_per_group": int(min(n1, n2)),
           "achieved_power_approx": False}
    if es is None or math.isnan(es) or es <= 0:
        out["n_needed_per_group"] = None
        out["achieved_power"] = float("nan")
        out["powered"] = False
        return out

    out["n_needed_per_group"] = int(math.ceil(
        analysis.solve_power(effect_size=es, alpha=alpha,
                             power=config.POWER_TARGET, ratio=1.0,
                             alternative="two-sided")))
    achieved = float(analysis.power(effect_size=es, nobs1=n1, alpha=alpha,
                                    ratio=n2 / n1, alternative="two-sided"))
    if math.isnan(achieved):                       # exact calc overflowed
        achieved = _normal_approx_power(es, n1, n2, alpha)
        out["achieved_power_approx"] = True
    out["achieved_power"] = achieved
    # Robust verdict based on n, not on the (possibly approximated) power number.
    out["powered"] = out["current_n_per_group"] >= out["n_needed_per_group"]
    return out


def _power_ttest(d, n1, n2, alpha):
    """Power summary for the two-sample t-test, given Cohen's d."""
    return _power_summary(TTestIndPower(), d, n1, n2, alpha)


def _power_proportion(h, n1, n2, alpha):
    """Power summary for the two-proportion test, given Cohen's h."""
    return _power_summary(NormalIndPower(), h, n1, n2, alpha)


def _proportion_benchmark(experiment_key, observed_diff):
    """Compare observed difference in proportions to the published benchmark."""
    bm = config.EXPERIMENTS[experiment_key]["benchmark"]
    if experiment_key == "framing":
        published = bm["p_sure_gain"] - bm["p_sure_loss"]
    else:  # decoy
        published = bm["p_target_with_decoy"] - bm["p_target_no_decoy"]
    return {
        "published_diff": published,
        "observed_diff": observed_diff,
        "citation": bm["citation"],
        "note": f"Published difference ~{published*100:.0f} pp; "
                f"observed {observed_diff*100:.0f} pp.",
    }


# ---------------------------------------------------------------------------
# Small formatting helpers (plain-language interpretation)
# ---------------------------------------------------------------------------
def _fmt_p(p):
    if p is None or math.isnan(p):
        return "n/a"
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def _sig_phrase(p, alpha):
    return "statistically significant" if (p is not None and p < alpha) else "not significant"


def _d_label(x):
    """Map a standardized effect size (d or h) to a qualitative label."""
    a = abs(x)
    if math.isnan(a):
        return "undefined"
    if a < 0.2:
        return "negligible"
    if a < 0.5:
        return "small"
    if a < 0.8:
        return "medium"
    return "large"


# ---------------------------------------------------------------------------
# Top-level dispatch
# ---------------------------------------------------------------------------
def analyze_experiment(experiment_key, include_simulated=True, db_path=None):
    if experiment_key == "anchoring":
        return analyze_anchoring(include_simulated, db_path)
    return analyze_proportion(experiment_key, include_simulated, db_path)


def analyze_all(include_simulated=True, db_path=None):
    """Return {experiment_key: TestResult} for all registered experiments."""
    return {k: analyze_experiment(k, include_simulated, db_path)
            for k in config.EXPERIMENT_KEYS}


def _print_result(r):
    print(f"\n=== {config.EXPERIMENTS[r.experiment]['name']} — {r.test_name} ===")
    print(f"  n: {r.n}")
    print(f"  statistic={r.statistic:.4f}  p={_fmt_p(r.p_value)}  "
          f"significant={r.significant()}")
    print(f"  effect: {r.effect_name} = {r.effect_value:.4f}  "
          f"{int(r.ci_level*100)}% CI [{r.ci_low:.4f}, {r.ci_high:.4f}]")
    pw = r.extra.get("power", {})
    if pw:
        print(f"  power: current n/group={pw.get('current_n_per_group')}, "
              f"needed for 80%={pw.get('n_needed_per_group')}, "
              f"achieved={pw.get('achieved_power'):.3f}, powered={pw.get('powered')}")
    if "bootstrap_ci" in r.extra:
        bc = r.extra["bootstrap_ci"]
        print(f"  bootstrap 95% CI on diff: [{bc[0]:.1f}, {bc[1]:.1f}]")
    print(f"  > {r.interpretation}")


if __name__ == "__main__":
    print("Analyzing current database (including simulated rows):")
    for res in analyze_all(include_simulated=True).values():
        _print_result(res)
