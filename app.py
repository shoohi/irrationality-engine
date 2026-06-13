"""Entry point: the participant flow (consent -> experiment(s) -> thank you).

================================  READ THIS  ================================
HOW STREAMLIT STATE WORKS (the single trickiest engineering idea in this app)

Streamlit has no event handlers and no persistent page. Instead, EVERY time the
user interacts with ANY widget (clicks a button, types in a box, moves a
slider), Streamlit re-runs THIS ENTIRE SCRIPT from the top, line by line. A
"rerun" is a fresh top-to-bottom execution.

That means any plain Python variable you create is thrown away and recreated on
every interaction — it cannot remember anything between clicks. To carry
information across reruns you must put it in `st.session_state`, a dict-like
object that Streamlit preserves for the lifetime of the browser session.

So the pattern for a multi-step "wizard" like ours is:
  1. Keep a `step` value in session_state ('consent', 'anchoring', ...).
  2. On each rerun, read `step` and render only that screen.
  3. A button click updates session_state (e.g. advances `step`) and then we
     trigger one more rerun so the new screen draws cleanly.

Two gotchas this file handles explicitly:
  * A `st.button(...)` returns True ONLY on the rerun caused by its click, then
    False on every later rerun. So we must act on the click immediately and save
    the result to session_state, or it's lost.
  * We initialize every session_state key ONCE (init_session_state) guarded by
    `if key not in st.session_state`, so reruns don't overwrite live state.

A "session" here = one browser tab connection. Refreshing the page starts a new
session (new UUID, new random assignment) — acceptable for this study, and noted
in ETHICS.md.
============================================================================
"""

import time
import uuid

import streamlit as st

from src import config, db, experiments, randomize

# Ensure the database schema exists before anything tries to write to it.
db.init_db()

st.set_page_config(page_title="The Irrationality Engine", page_icon="🧠")


# ---------------------------------------------------------------------------
# Session-state initialization
# ---------------------------------------------------------------------------
def init_session_state():
    """Create our session_state keys exactly once per browser session.

    Each `if ... not in st.session_state` guard is essential: without it, every
    rerun would reset these back to their defaults and the wizard could never
    advance past the first screen.
    """
    if "session_uuid" not in st.session_state:
        # The ONLY identifier we keep. Random + anonymous (see ETHICS.md).
        st.session_state.session_uuid = str(uuid.uuid4())

    if "step" not in st.session_state:
        # Which screen to show. The whole flow is driven by this one value.
        st.session_state.step = "consent"

    if "participant_id" not in st.session_state:
        # DB row id; filled in when the participant consents.
        st.session_state.participant_id = None

    if "assignments" not in st.session_state:
        # The participant's fixed condition for each experiment. Assigned once at
        # consent and never changed, so reruns/refreshes within the session can't
        # move someone between groups.
        st.session_state.assignments = None

    if "anchoring_substep" not in st.session_state:
        # Anchoring has two screens: plant the anchor, then collect the estimate.
        st.session_state.anchoring_substep = "anchor"

    if "estimate_shown_at" not in st.session_state:
        # Wall-clock time the estimate screen first rendered, for response time.
        st.session_state.estimate_shown_at = None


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

    # The button returns True only on the rerun triggered by the click. We do all
    # the "starting" work right here, inside that one True branch.
    if st.button("I understand and consent — begin", type="primary"):
        # Create the participant row now (status = in_progress).
        st.session_state.participant_id = db.create_participant(
            st.session_state.session_uuid
        )
        # Randomly assign this participant's condition for every experiment, once.
        st.session_state.assignments = randomize.assign_all_conditions()
        # Advance the wizard and force a clean rerun onto the next screen.
        st.session_state.step = "anchoring"
        st.rerun()


# ---------------------------------------------------------------------------
# Screen 2: Anchoring experiment (two sub-steps)
# ---------------------------------------------------------------------------
def render_anchoring():
    condition = st.session_state.assignments["anchoring"]  # 'low_anchor' | 'high_anchor'

    st.progress(0.5, text="Question 1 of 1")

    # ---- Sub-step A: plant the anchor -------------------------------------
    if st.session_state.anchoring_substep == "anchor":
        st.markdown("#### A quick estimate")
        # The anchor itself: a high-vs-low comparison number is the manipulation.
        st.write(experiments.anchoring_anchor_prompt(condition))
        # We capture their more/less answer too (not analyzed, but a faithful
        # record of what they engaged with). `key=` ties the widget's value to
        # session_state so it survives reruns automatically.
        st.radio(
            "Your answer:",
            options=["Longer", "Shorter"],
            index=None,
            key="anchoring_more_less",
        )
        if st.button("Next", type="primary"):
            # Stamp the time the *estimate* screen is about to appear, so the
            # response time we record reflects deliberation on the estimate only.
            st.session_state.estimate_shown_at = time.time()
            st.session_state.anchoring_substep = "estimate"
            st.rerun()
        return

    # ---- Sub-step B: collect the numeric estimate -------------------------
    st.markdown("#### Your estimate")
    st.write(experiments.anchoring_estimate_question())
    # Free text (not a number widget) so we can accept messy input like "2,400"
    # and treat anything unparseable as missing data rather than a wrong 0.
    raw = st.text_input(
        f"Your estimate (in {config.EXPERIMENTS['anchoring']['unit']}):",
        key="anchoring_estimate_raw",
        placeholder="e.g. 2400",
    )

    if st.button("Submit", type="primary"):
        numeric = experiments.parse_numeric_estimate(raw)
        if numeric is None:
            # Validation: keep them on this screen until we have a usable number.
            st.error("Please enter a number (digits only, e.g. 2400).")
            return

        # Response time in milliseconds = now minus when this screen rendered.
        elapsed_ms = int((time.time() - st.session_state.estimate_shown_at) * 1000)

        # Write the response. We store the EXACT prompt shown (audit trail), the
        # raw string, the parsed number, the condition, and the reaction time.
        db.insert_response(
            participant_id=st.session_state.participant_id,
            experiment_key="anchoring",
            condition=condition,
            prompt_shown=experiments.anchoring_estimate_question(),
            response_raw=str(raw),
            response_numeric=numeric,
            response_time_ms=elapsed_ms,
        )
        # This participant has finished the (only, for now) experiment.
        db.mark_completed(st.session_state.session_uuid)
        st.session_state.step = "thankyou"
        st.rerun()


# ---------------------------------------------------------------------------
# Screen 3: Thank you (full debrief arrives in Phase 3)
# ---------------------------------------------------------------------------
def render_thankyou():
    st.title("✅ Thank you!")
    st.write(
        "Your anonymous response has been recorded. "
        "A full explanation of what each question was testing will appear here "
        "in a later version (the debrief screen)."
    )
    st.caption(f"Your anonymous session id: {st.session_state.session_uuid}")


# ---------------------------------------------------------------------------
# Router: read `step` and render the matching screen
# ---------------------------------------------------------------------------
def main():
    init_session_state()
    step = st.session_state.step
    if step == "consent":
        render_consent()
    elif step == "anchoring":
        render_anchoring()
    elif step == "thankyou":
        render_thankyou()
    else:
        # Defensive: an unknown step shouldn't happen, but never hard-crash on it.
        st.error(f"Unknown step: {step}")


if __name__ == "__main__":
    main()
