"""Shared setup for the summaries and analyst tests: create the spec's tables if the agentic
migration hasn't made them yet (tests/fixtures/summaries_schema.sql), and make throwaway logins."""
from pathlib import Path

from app import auth, db

SCHEMA = Path(__file__).parent / "fixtures" / "summaries_schema.sql"


def ensure_tables() -> bool:
    """True when the demo data is loaded and the summary tables exist (created here if missing)."""
    try:
        if not db.query("SELECT 1 FROM classroom WHERE id = 'classroom_2.00-control' AND teacher_id = 'demo-teacher'"):
            return False
        db.execute(SCHEMA.read_text())
        return True
    except db.DatabaseUnavailable:
        return False


def make_token(tag: str, name: str, role: str, teacher_id=None, student_id=None) -> dict:
    uid = db.execute("""INSERT INTO app_user (email, password_hash, role, teacher_id, student_id, display_name)
                        VALUES (%s, 'unused', %s, %s, %s, %s) RETURNING id""",
                     (f"{name}-{tag}@sass.test", role, teacher_id, student_id, name))[0]["id"]
    return {"Authorization": f"Bearer {auth.create_token(uid, role)}"}
