"""The Missouri ELA standards for people to
look up: every row of the state file (`standard_catalog`, from AgenticAI migration V11 and
`python -m agentic load-standards --reference`), with `reviewable` = SASS reviews work against it.
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from app import db
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["standards"])

_COLUMNS = "code, grade, grade_min, grade_max, strand_code, strand, concept, description, sub_expectation, reviewable"


def _like(text: str) -> str:
    """A literal substring pattern: %, _ and \\ in the search match themselves."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("/standards")
def standards(
    grade: int | None = Query(None, ge=0, le=12, description="Standards for this grade (bands like 9-10 included)"),
    strand: str | None = Query(None, description="Strand code: R, RL, RI, RF, W, L, SL"),
    q: str | None = Query(None, max_length=100, description="Search code, description and sub-expectation"),
    reviewable: bool | None = Query(None, description="Only standards SASS does (true) or doesn't (false) review"),
    limit: int = Query(200, ge=1, le=1000),
    _user: CurrentUser = Depends(current_user),
) -> dict:
    """Any logged-in user. Ordered by grade, then code. `total` counts every match; `standards` is the first
    `limit` of them."""
    if not db.query("SELECT to_regclass('standard_catalog') IS NOT NULL AS ok")[0]["ok"]:
        raise HTTPException(503, "standards reference not loaded")
    where, params = ["true"], []
    if grade is not None:
        where.append("grade_min <= %s AND %s <= grade_max")
        params += [grade, grade]
    if strand:
        where.append("strand_code = %s")
        params.append(strand.strip().upper())
    if q and q.strip():
        where.append("(code ILIKE %s OR description ILIKE %s OR COALESCE(sub_expectation, '') ILIKE %s)")
        params += [_like(q.strip())] * 3
    if reviewable is not None:
        where.append("reviewable = %s")
        params.append(reviewable)
    cond = " AND ".join(where)
    total = db.query(f"SELECT COUNT(*) AS n FROM standard_catalog WHERE {cond}", tuple(params))[0]["n"]
    rows = db.query(f"SELECT {_COLUMNS} FROM standard_catalog WHERE {cond} ORDER BY grade_min, code LIMIT %s",
                    (*params, limit))
    return {"total": total, "standards": rows}
