"""Phase-1 smoke test: prove the scaffolding actually works end to end.

Run from the project root:   py check_setup.py

It will:
  1. confirm the heavy scientific dependencies import,
  2. create the database schema,
  3. insert a dummy participant + response,
  4. read them back and assert the values round-tripped,
  5. clean up the dummy rows so the script is safely re-runnable.

It is intentionally chatty so you can see each step pass.
"""

import sys
import uuid


def check_imports():
    """Confirm scipy and statsmodels are importable (the trickiest deps)."""
    print("[1/5] Importing scientific stack...")
    import numpy        # noqa: F401
    import pandas       # noqa: F401
    import scipy        # noqa: F401
    import statsmodels  # noqa: F401
    print(f"      numpy {numpy.__version__}, pandas {pandas.__version__}, "
          f"scipy {scipy.__version__}, statsmodels {statsmodels.__version__}")


def check_db_roundtrip():
    """Create schema, insert dummy data, read it back, then clean up."""
    # Imported here (not at top) so an import failure in step 1 is reported first.
    from src import db, config

    print("[2/5] Creating schema (init_db)...")
    db.init_db()

    print("[3/5] Inserting dummy participant + response...")
    # A clearly fake UUID prefix so we can find and delete exactly our test rows.
    session_uuid = "SETUP-CHECK-" + uuid.uuid4().hex
    participant_id = db.create_participant(session_uuid)
    response_id = db.insert_response(
        participant_id=participant_id,
        experiment_key="anchoring",
        condition="low_anchor",
        prompt_shown="dummy prompt",
        response_raw="2400",
        response_numeric=2400.0,
        response_time_ms=1234,
    )

    print("[4/5] Reading rows back and verifying values...")
    participant = db.get_participant(session_uuid)
    assert participant is not None, "participant was not stored"
    assert participant["status"] == config.STATUS_IN_PROGRESS

    rows = db.get_responses(experiment_key="anchoring")
    mine = [r for r in rows if r["id"] == response_id]
    assert len(mine) == 1, "expected exactly one inserted response"
    assert mine[0]["response_numeric"] == 2400.0, "numeric value did not round-trip"
    assert mine[0]["condition"] == "low_anchor"
    print(f"      participant id={participant_id}, response id={response_id} OK")

    print("[5/5] Cleaning up dummy rows...")
    conn = db.get_connection()
    try:
        conn.execute("DELETE FROM responses WHERE participant_id = ?", (participant_id,))
        conn.execute("DELETE FROM participants WHERE id = ?", (participant_id,))
        conn.commit()
    finally:
        conn.close()
    print("      cleanup done.")


def main():
    try:
        check_imports()
        check_db_roundtrip()
    except Exception as exc:  # noqa: BLE001 — top-level guard for a friendly message
        print(f"\nSETUP CHECK FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
    print("\nALL CHECKS PASSED — Phase 1 scaffolding is working.")


if __name__ == "__main__":
    main()
