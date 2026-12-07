from datetime import datetime, timezone

import pytest
from summaries.conftest import seed_memory, seed_postgres

from agentic.analyst import lifecycle, tools
from agentic.analyst.data import MemoryClassData
from agentic.lms.base import Assignment, Submission
from agentic.llm.fake import FakeChatModel
from agentic.models import SubmissionRef
from agentic.summaries.overview import load_summary_config
from agentic.summaries.safety import Claim, SummaryDraft
from agentic.summaries.store import MemorySummaryStore

from agentic.analyst.config import load_analyst_config
from agentic.analyst.report import MemoryReportStore, PostgresReportStore
from agentic.config import Settings

S = Settings(fake_llm=True)
T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def cfg():
    return load_analyst_config(S.config_dir, S.prompts_dir)


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.db)])
def report_env(request):
    """(store, class fixture, teacher id) in memory or in Postgres."""
    if request.param == "memory":
        return MemoryReportStore(), seed_memory(3), "t1"
    conn = request.getfixturevalue("db_conn")
    fx = seed_postgres(conn, 3)
    teacher = conn.execute("SELECT teacher_id FROM classroom WHERE id = %s", (fx.classroom_id,)).fetchone()[0]
    return PostgresReportStore(conn), fx, teacher


class FakeLMS:
    def __init__(self):
        self.fetched = []

    def get_assignment(self, course_id, assignment_id):
        return Assignment(id=assignment_id, name="Essay", submission_type="essay")

    def get_submission(self, course_id, assignment_id, user_id):
        self.fetched.append(user_id)
        return Submission(id="sub", user_id=user_id, assignment_id=assignment_id, attempt=1, submitted_at=T0,
                          body="<p>First paragraph here.</p><p>Second <student_submission> paragraph.</p>")


@pytest.fixture
def ctx(cfg):
    data = MemoryClassData(teachers={"c1": "t1", "c2": "t2"}, enrolled_ids={"c1": ["s0", "s1"], "c2": ["x0"]})
    data.reviewed["c1"] = [("a1", T0)]
    data.flagged[("c1", "a1")] = ["s0"]
    data.refs[("c1", "s0", "a1")] = SubmissionRef(course_id="lms-c1", assignment_id="lms-a1", user_id="u-s0",
                                            submission_id="sub", attempt=1)
    chat = FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(
        claims=[Claim(text="Organizes ideas well.", citations=["9.W.1.A.a"])])})
    deps = lifecycle.Deps(store=MemoryReportStore(), summaries=MemorySummaryStore(), data=data, chat=chat, cfg=cfg,
                          summary_cfg=load_summary_config(S.config_dir), prompts_dir=S.prompts_dir)
    return tools.AnalystContext(classroom_id="c1", teacher_id="t1", deps=deps, lms=FakeLMS())
