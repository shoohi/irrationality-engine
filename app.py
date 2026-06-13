"""Entry point for the Streamlit app: consent -> experiments -> debrief.

Phase 1 placeholder. The full flow (session-state management, experiment engine,
randomization, debrief) is built in Phase 2 onward. Kept minimal so the
repository structure is complete and runnable from day one.
"""

import streamlit as st

from src import db

# Make sure the database schema exists the moment the app starts.
db.init_db()

st.set_page_config(page_title="The Irrationality Engine", page_icon="🧠")
st.title("🧠 The Irrationality Engine")
st.info("Scaffolding is in place. The experiment flow arrives in Phase 2.")
