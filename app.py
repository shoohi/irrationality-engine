"""Entry point: the participant flow (consent -> experiments -> debrief).

================================  READ THIS  ================================
HOW STREAMLIT STATE WORKS (the single trickiest engineering idea in this app)

Streamlit has no event handlers and no persistent page. Instead, EVERY time the
user interacts with ANY widget (clicks a button, types in a box, picks a radio),
Streamlit re-runs THIS ENTIRE SCRIPT from the top, line by line. A "rerun" is a
fresh top-to-bottom execution.

That means any plain Python variable you create is thrown away and recreated on
every interaction — it cannot remember anything between clicks. To carry
information across reruns you must put it in `st.session_state`, a dict-like
object that Streamlit preserves for the lifetime of the browser session.

So the pattern for a multi-step "wizard" like ours is:
  1. Keep a `step` value in session_state ('consent', 'experiment', 'debrief').
  2. While in 'experiment', `exp_index` says which experiment we're on.
  3. On each rerun, read that state and render only the matching screen.
  4. A submit click writes to the DB, advances the state, then triggers one more
     rerun so the next screen draws cleanly.

Two gotchas this file handles explicitly:
  * `st.button(...)` returns True ONLY on the rerun caused by its click, then
    False forever after. So we act on the click immediately and persist results.
  * We initialize every session_state key ONCE (init_session_state) behind an
    `if key not in st.session_state` guard, so reruns don't reset live state.

Localization: the chosen language lives in st.session_state['lang']; all
user-facing text comes from src.i18n (chrome) or src.config (stimuli). Hebrew is
the default and renders right-to-left.
============================================================================
"""

import os
import time
import uuid

import streamlit as st

from src import config, db, experiments, i18n, randomize

# In the cloud we persist to hosted Postgres; locally we fall back to SQLite.
# If a DATABASE_URL secret is configured (Streamlit Cloud), expose it as an env
# var so db.py picks it up. Wrapped in try/except because there is no secrets
# file in local development, and accessing st.secrets then raises.
try:
    if "DATABASE_URL" in st.secrets:
        os.environ.setdefault("DATABASE_URL", st.secrets["DATABASE_URL"])
except Exception:
    pass

# Ensure the database schema exists before anything tries to write to it.
db.init_db()

st.set_page_config(page_title="The Irrationality Engine", page_icon="🧠")

EXPERIMENT_ORDER = config.EXPERIMENT_KEYS  # ['anchoring', 'framing', 'decoy']


# ---------------------------------------------------------------------------
# Session-state initialization
# ---------------------------------------------------------------------------
def init_session_state():
    """Create our session_state keys exactly once per browser session."""
    if "session_uuid" not in st.session_state:
        st.session_state.session_uuid = str(uuid.uuid4())   # only id we keep
    if "step" not in st.session_state:
        st.session_state.step = "consent"
    if "participant_id" not in st.session_state:
        st.session_state.participant_id = None
    if "assignments" not in st.session_state:
        st.session_state.assignments = None
    if "exp_index" not in st.session_state:
        st.session_state.exp_index = 0
    if "anchoring_substep" not in st.session_state:
        st.session_state.anchoring_substep = "anchor"
    if "shown_at" not in st.session_state:
        st.session_state.shown_at = None


def _stamp_shown():
    if st.session_state.shown_at is None:
        st.session_state.shown_at = time.time()


def _elapsed_ms():
    return int((time.time() - st.session_state.shown_at) * 1000)


def _advance_experiment():
    st.session_state.exp_index += 1
    st.session_state.shown_at = None
    st.session_state.anchoring_substep = "anchor"
    if st.session_state.exp_index >= len(EXPERIMENT_ORDER):
        db.mark_completed(st.session_state.session_uuid)
        st.session_state.step = "debrief"
    st.rerun()


def _progress(lang):
    total = len(EXPERIMENT_ORDER)
    i = st.session_state.exp_index
    st.progress(i / total, text=i18n.t("progress", lang, i=min(i + 1, total), n=total))


# ---------------------------------------------------------------------------
# Screen 1: Consent
# ---------------------------------------------------------------------------
def render_consent(lang):
    st.title(i18n.t("app_title", lang))
    st.subheader(i18n.t("app_subtitle", lang))
    st.markdown(i18n.t("consent_body", lang))
    if st.button(i18n.t("consent_button", lang), type="primary"):
        st.session_state.participant_id = db.create_participant(st.session_state.session_uuid)
        st.session_state.assignments = randomize.assign_all_conditions()
        st.session_state.step = "experiment"
        st.rerun()


# ---------------------------------------------------------------------------
# Experiment 1: Anchoring (two sub-steps)
# ---------------------------------------------------------------------------
def render_anchoring(lang):
    condition = st.session_state.assignments["anchoring"]

    if st.session_state.anchoring_substep == "anchor":
        st.markdown(f"#### {i18n.t('anchor_heading', lang)}")
        st.write(experiments.anchoring_anchor_prompt(condition, lang))   # the manipulation
        st.radio(i18n.t("anchor_radio_label", lang),
                 [i18n.t("opt_longer", lang), i18n.t("opt_shorter", lang)],
                 index=None, key="anchoring_more_less")
        if st.button(i18n.t("next", lang), type="primary"):
            st.session_state.shown_at = None
            st.session_state.anchoring_substep = "estimate"
            st.rerun()
        return

    _stamp_shown()
    st.markdown(f"#### {i18n.t('estimate_heading', lang)}")
    st.write(experiments.anchoring_estimate_question(lang))
    raw = st.text_input(
        i18n.t("estimate_input_label", lang, unit=experiments.anchoring_unit(lang)),
        key="anchoring_estimate_raw",
        placeholder=i18n.t("estimate_placeholder", lang),
    )
    if st.button(i18n.t("submit", lang), type="primary"):
        numeric = experiments.parse_numeric_estimate(raw)
        if numeric is None:
            st.error(i18n.t("estimate_error", lang))
            return
        db.insert_response(
            participant_id=st.session_state.participant_id,
            experiment_key="anchoring", condition=condition,
            prompt_shown=experiments.anchoring_estimate_question(lang),
            response_raw=str(raw), response_numeric=numeric,
            response_time_ms=_elapsed_ms(),
        )
        _advance_experiment()


# ---------------------------------------------------------------------------
# Generic single-choice screen — used by Framing and Decoy
# ---------------------------------------------------------------------------
def _render_single_choice(experiment_key, scenario, intro, option_map, positive_key, lang):
    """Render one categorical/binary choice and record it.

    option_map   : ordered {choice_key: localized_label}
    positive_key : the choice_key counted as the "1" in response_numeric, so the
                   mean of response_numeric is directly the proportion of interest.
    """
    condition = st.session_state.assignments[experiment_key]
    _stamp_shown()
    st.markdown(f"#### {intro}")
    st.write(scenario)

    labels = list(option_map.values())
    label_to_key = {v: k for k, v in option_map.items()}
    chosen_label = st.radio(i18n.t("choose_one", lang), labels, index=None,
                            key=f"{experiment_key}_choice")

    if st.button(i18n.t("submit", lang), type="primary"):
        if chosen_label is None:
            st.error(i18n.t("choose_error", lang))
            return
        chosen_key = label_to_key[chosen_label]
        db.insert_response(
            participant_id=st.session_state.participant_id,
            experiment_key=experiment_key, condition=condition,
            prompt_shown=scenario, response_raw=chosen_key,
            response_numeric=1.0 if chosen_key == positive_key else 0.0,
            response_time_ms=_elapsed_ms(),
        )
        _advance_experiment()


def render_framing(lang):
    condition = st.session_state.assignments["framing"]
    _render_single_choice(
        experiment_key="framing",
        scenario=experiments.framing_scenario(lang),
        intro=i18n.t("framing_intro", lang),
        option_map=experiments.framing_options(condition, lang),
        positive_key="sure", lang=lang,
    )


def render_decoy(lang):
    condition = st.session_state.assignments["decoy"]
    _render_single_choice(
        experiment_key="decoy",
        scenario=experiments.decoy_scenario(lang),
        intro=i18n.t("decoy_intro", lang),
        option_map=experiments.decoy_options(condition, lang),
        positive_key="target", lang=lang,
    )


def render_current_experiment(lang):
    _progress(lang)
    key = EXPERIMENT_ORDER[st.session_state.exp_index]
    if key == "anchoring":
        render_anchoring(lang)
    elif key == "framing":
        render_framing(lang)
    elif key == "decoy":
        render_decoy(lang)


# ---------------------------------------------------------------------------
# Screen: Debrief
# ---------------------------------------------------------------------------
def render_debrief(lang):
    f = config.EXPERIMENTS["framing"]["benchmark"]
    d = config.EXPERIMENTS["decoy"]["benchmark"]
    st.title(i18n.t("debrief_title", lang))
    st.write(i18n.t("debrief_intro", lang))

    with st.expander(i18n.t("debrief_anchor_title", lang), expanded=True):
        st.markdown(i18n.t("debrief_anchor_body", lang))
        st.caption(config.EXPERIMENTS["anchoring"]["benchmark"]["citation"])

    with st.expander(i18n.t("debrief_framing_title", lang), expanded=True):
        st.markdown(i18n.t("debrief_framing_body", lang,
                           p_gain=int(f["p_sure_gain"] * 100),
                           p_loss=int(f["p_sure_loss"] * 100)))
        st.caption(f["citation"])

    with st.expander(i18n.t("debrief_decoy_title", lang), expanded=True):
        st.markdown(i18n.t("debrief_decoy_body", lang,
                           p_no=int(d["p_target_no_decoy"] * 100),
                           p_with=int(d["p_target_with_decoy"] * 100)))
        st.caption(d["citation"])

    st.info(i18n.t("debrief_withheld", lang))
    st.caption(i18n.t("session_id_caption", lang, uuid=st.session_state.session_uuid))


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def main():
    init_session_state()
    lang = i18n.language_selector()      # sidebar radio; persists in session_state
    i18n.apply_direction(lang)           # RTL when Hebrew

    step = st.session_state.step
    if step == "consent":
        render_consent(lang)
    elif step == "experiment":
        render_current_experiment(lang)
    elif step == "debrief":
        render_debrief(lang)
    else:
        st.error(i18n.t("unknown_step", lang, step=step))


if __name__ == "__main__":
    main()
