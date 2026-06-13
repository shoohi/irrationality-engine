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

A "session" here = one browser tab connection. The flow is fully resumable
within a session: refresh-free interactions keep all progress, condition
assignments, and answers in session_state. (Refreshing the page starts a new
session — new UUID, new assignment — which is acceptable and noted in ETHICS.md.)
============================================================================
"""

import time
import uuid

import streamlit as st

from src import config, db, experiments, randomize

# Ensure the database schema exists before anything tries to write to it.
db.init_db()

st.set_page_config(page_title="The Irrationality Engine", page_icon="🧠")

# The fixed order participants experience the experiments in. We keep it fixed
# (not randomized) for simplicity. NOTE: randomizing/counterbalancing this order
# would control for "order effects" (fatigue, carry-over); because each
# experiment is independently randomized between subjects, a fixed order biases
# all conditions of a given experiment equally, so it is a minor concern here.
EXPERIMENT_ORDER = config.EXPERIMENT_KEYS  # ['anchoring', 'framing', 'decoy']


# ---------------------------------------------------------------------------
# Session-state initialization
# ---------------------------------------------------------------------------
def init_session_state():
    """Create our session_state keys exactly once per browser session."""
    if "session_uuid" not in st.session_state:
        # The ONLY identifier we keep. Random + anonymous (see ETHICS.md).
        st.session_state.session_uuid = str(uuid.uuid4())
    if "step" not in st.session_state:
        st.session_state.step = "consent"          # 'consent'|'experiment'|'debrief'
    if "participant_id" not in st.session_state:
        st.session_state.participant_id = None
    if "assignments" not in st.session_state:
        st.session_state.assignments = None        # fixed condition per experiment
    if "exp_index" not in st.session_state:
        st.session_state.exp_index = 0             # which experiment we're on
    if "anchoring_substep" not in st.session_state:
        st.session_state.anchoring_substep = "anchor"  # 'anchor'|'estimate'
    if "shown_at" not in st.session_state:
        st.session_state.shown_at = None           # when current answer screen rendered


def _stamp_shown():
    """Record the time the current answer screen first rendered (once).

    Because every interaction reruns the script, we only set the timestamp if it
    is currently None; we clear it back to None when we advance, so each screen
    re-stamps fresh. response_time = submit_time - shown_at.
    """
    if st.session_state.shown_at is None:
        st.session_state.shown_at = time.time()


def _elapsed_ms():
    """Milliseconds since the current screen rendered (deliberation time)."""
    return int((time.time() - st.session_state.shown_at) * 1000)


def _advance_experiment():
    """Move to the next experiment, or to the debrief if we've done them all."""
    st.session_state.exp_index += 1
    st.session_state.shown_at = None
    st.session_state.anchoring_substep = "anchor"  # reset sub-state for safety
    if st.session_state.exp_index >= len(EXPERIMENT_ORDER):
        db.mark_completed(st.session_state.session_uuid)
        st.session_state.step = "debrief"
    st.rerun()


def _progress():
    """Draw a progress bar across the experiment sequence."""
    total = len(EXPERIMENT_ORDER)
    i = st.session_state.exp_index
    st.progress(i / total, text=f"Question {min(i + 1, total)} of {total}")


# ---------------------------------------------------------------------------
# Screen 1: Consent
# ---------------------------------------------------------------------------
def render_consent():
    st.title("🧠 The Irrationality Engine")
    st.subheader("A short study on how we make judgments and choices")
    st.markdown(
        """
        You are invited to take part in a brief study (about 2 minutes). You will
        answer a few questions involving estimates and choices.

        **Your privacy**
        - We collect **no personal information** — no name, email, or anything
          that identifies you. You are recorded only as a random anonymous id.
        - Participation is **voluntary**: you can stop at any time by closing the
          tab, and partial data is not used in our reported results.

        **About the study**
        - This is a **student data-science portfolio project** studying classic
          decision-making effects. Some questions are worded in particular ways
          on purpose; everything is fully explained at the end.
        - Questions? Contact: *(researcher contact email — see ETHICS.md)*.
        """
    )
    if st.button("I understand and consent — begin", type="primary"):
        st.session_state.participant_id = db.create_participant(
            st.session_state.session_uuid
        )
        st.session_state.assignments = randomize.assign_all_conditions()
        st.session_state.step = "experiment"
        st.rerun()


# ---------------------------------------------------------------------------
# Experiment 1: Anchoring (two sub-steps)
# ---------------------------------------------------------------------------
def render_anchoring():
    condition = st.session_state.assignments["anchoring"]  # low_anchor|high_anchor

    # ---- Sub-step A: plant the anchor -------------------------------------
    if st.session_state.anchoring_substep == "anchor":
        st.markdown("#### A quick estimate")
        st.write(experiments.anchoring_anchor_prompt(condition))  # the manipulation
        st.radio("Your answer:", ["Longer", "Shorter"], index=None,
                 key="anchoring_more_less")
        if st.button("Next", type="primary"):
            st.session_state.shown_at = None          # so estimate screen re-stamps
            st.session_state.anchoring_substep = "estimate"
            st.rerun()
        return

    # ---- Sub-step B: collect the numeric estimate -------------------------
    _stamp_shown()
    st.markdown("#### Your estimate")
    st.write(experiments.anchoring_estimate_question())
    raw = st.text_input(
        f"Your estimate (in {config.EXPERIMENTS['anchoring']['unit']}):",
        key="anchoring_estimate_raw", placeholder="e.g. 2400",
    )
    if st.button("Submit", type="primary"):
        numeric = experiments.parse_numeric_estimate(raw)
        if numeric is None:
            st.error("Please enter a number (digits only, e.g. 2400).")
            return
        db.insert_response(
            participant_id=st.session_state.participant_id,
            experiment_key="anchoring",
            condition=condition,
            prompt_shown=experiments.anchoring_estimate_question(),
            response_raw=str(raw),
            response_numeric=numeric,
            response_time_ms=_elapsed_ms(),
        )
        _advance_experiment()


# ---------------------------------------------------------------------------
# Generic single-choice screen — used by Framing and Decoy
# ---------------------------------------------------------------------------
def _render_single_choice(experiment_key, scenario, intro, option_map, positive_key):
    """Render one categorical/binary choice and record it.

    option_map   : ordered {choice_key: label_text} (label is what the user sees)
    positive_key : the choice_key counted as the "1" in response_numeric, so the
                   mean of response_numeric is directly the proportion choosing
                   the outcome of interest (sure option / target option).
    """
    condition = st.session_state.assignments[experiment_key]
    _stamp_shown()
    st.markdown(f"#### {intro}")
    st.write(scenario)

    labels = list(option_map.values())
    label_to_key = {v: k for k, v in option_map.items()}
    chosen_label = st.radio("Choose one:", labels, index=None,
                            key=f"{experiment_key}_choice")

    if st.button("Submit", type="primary"):
        if chosen_label is None:
            st.error("Please choose an option.")
            return
        chosen_key = label_to_key[chosen_label]
        db.insert_response(
            participant_id=st.session_state.participant_id,
            experiment_key=experiment_key,
            condition=condition,
            prompt_shown=scenario,
            response_raw=chosen_key,                         # full category
            response_numeric=1.0 if chosen_key == positive_key else 0.0,  # binary
            response_time_ms=_elapsed_ms(),
        )
        _advance_experiment()


def render_framing():
    condition = st.session_state.assignments["framing"]  # gain_frame|loss_frame
    opts = experiments.framing_options(condition)        # {'sure':..,'risky':..}
    _render_single_choice(
        experiment_key="framing",
        scenario=experiments.framing_scenario(),
        intro="A public-health decision",
        option_map=opts,
        positive_key="sure",   # response_numeric mean = proportion choosing SURE
    )


def render_decoy():
    condition = st.session_state.assignments["decoy"]    # no_decoy|with_decoy
    opts = experiments.decoy_options(condition)          # {competitor,(decoy,)target}
    _render_single_choice(
        experiment_key="decoy",
        scenario=experiments.decoy_scenario(),
        intro="A subscription choice",
        option_map=opts,
        positive_key="target",  # response_numeric mean = proportion choosing TARGET
    )


# ---------------------------------------------------------------------------
# Experiment router
# ---------------------------------------------------------------------------
def render_current_experiment():
    _progress()
    key = EXPERIMENT_ORDER[st.session_state.exp_index]
    if key == "anchoring":
        render_anchoring()
    elif key == "framing":
        render_framing()
    elif key == "decoy":
        render_decoy()


# ---------------------------------------------------------------------------
# Screen: Debrief (the ethical counterpart to withholding purpose up front)
# ---------------------------------------------------------------------------
def render_debrief():
    st.title("✅ Thank you — here's what this was about")
    st.write(
        "Your anonymous responses are recorded. Below is the full explanation of "
        "each effect we studied, including the original researchers. Being "
        "influenced by these effects is completely normal — that's exactly why "
        "they're famous."
    )

    a = config.EXPERIMENTS["anchoring"]
    f = config.EXPERIMENTS["framing"]
    d = config.EXPERIMENTS["decoy"]

    with st.expander("1. Anchoring", expanded=True):
        st.markdown(
            f"""
            Before asking for your estimate, we showed you a comparison number (an
            **anchor**) — either a low one or a high one, chosen at random. People
            who see a higher anchor tend to give higher estimates, even though the
            anchor was arbitrary and irrelevant. That pull toward the anchor is
            the **anchoring effect**.

            *Benchmark:* {a['benchmark']['description']}
            *Source:* {a['benchmark']['citation']}
            """
        )

    with st.expander("2. Framing (the Asian Disease problem)", expanded=True):
        st.markdown(
            f"""
            You saw two programs to fight a disease. The two versions you might
            have seen describe **mathematically identical** outcomes — one in
            terms of lives *saved* (gain frame), the other in terms of lives
            *lost* (loss frame), assigned at random. People tend to avoid risk
            when outcomes are framed as gains and seek risk when framed as losses,
            even though the options are the same. That reversal is the **framing
            effect**.

            *Benchmark:* {f['benchmark']['description']}
            (≈{int(f['benchmark']['p_sure_gain']*100)}% chose the sure option in
            the gain frame vs. ≈{int(f['benchmark']['p_sure_loss']*100)}% in the
            loss frame.)
            *Source:* {f['benchmark']['citation']}
            """
        )

    with st.expander("3. Decoy effect (asymmetric dominance)", expanded=True):
        st.markdown(
            f"""
            In the subscription question, one random group saw an extra,
            deliberately worse option (a **decoy**) — for example print-only at the
            same price as print+web. Nobody picks the decoy, but its presence makes
            the option it resembles look like a great deal, shifting choices toward
            that **target** option. That's the **decoy / asymmetric-dominance
            effect**.

            *Benchmark:* {d['benchmark']['description']}
            (target share ≈{int(d['benchmark']['p_target_no_decoy']*100)}% without
            the decoy vs. ≈{int(d['benchmark']['p_target_with_decoy']*100)}% with
            it.)
            *Source:* {d['benchmark']['citation']}
            """
        )

    st.info(
        "We withheld the purpose up front because telling you 'we're testing "
        "whether wording changes your answer' would have removed the effect. No "
        "facts were misrepresented, and you can stop your data from being used by "
        "contacting us (see ETHICS.md)."
    )
    st.caption(f"Your anonymous session id: {st.session_state.session_uuid}")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def main():
    init_session_state()
    step = st.session_state.step
    if step == "consent":
        render_consent()
    elif step == "experiment":
        render_current_experiment()
    elif step == "debrief":
        render_debrief()
    else:
        st.error(f"Unknown step: {step}")


if __name__ == "__main__":
    main()
