"""Talks to the agentic service (AgenticAI/, port 8000).

The only place that knows the agentic service's address and secret token. The token never
leaves the backend, so the browser can't call the agentic service directly.
"""
import httpx

from app.config import settings


class AgenticError(Exception):
    """The agentic service refused the call or couldn't be reached."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _call(method: str, path: str, json: dict | None = None) -> dict:
    headers = {"Authorization": f"Bearer {settings.agentic_api_token}"}
    try:
        resp = httpx.request(method, settings.agentic_base_url.rstrip("/") + path,
                             json=json, headers=headers, timeout=30.0)
    except httpx.TransportError:
        raise AgenticError(503, "the agentic service is not reachable") from None
    if resp.status_code == 401:
        raise AgenticError(502, "the agentic service rejected our token (check AGENTIC_API_TOKEN)")
    if resp.status_code == 404:
        raise AgenticError(404, "no such review run (runs are lost when the agentic service restarts)")
    if resp.status_code == 422:
        raise AgenticError(404, "the agentic service doesn't know this classroom")
    if resp.status_code == 429:
        raise AgenticError(429, "the AI service is busy right now; try again in a minute")
    if resp.status_code >= 400:
        raise AgenticError(502, f"the agentic service returned {resp.status_code}")
    return resp.json()


# ---------------------------------------------------------------- class analyst (spec 2026-12-03)
#
# The analyst endpoints take the service token plus the logged-in teacher's id, which the backend
# sends in the X-Teacher-Id header. The id always comes from the login token, never from the
# browser's request body. (Header name to be confirmed in contracts/agentic-api.yaml.)

TEACHER_HEADER = "X-Teacher-Id"


def _analyst_error(resp: httpx.Response) -> AgenticError:
    """Map an analyst error to what the browser should see. 400/404/409/422 keep the agentic
    service's own message (e.g. "that confirmation was already answered"), which holds no student text."""
    if resp.status_code == 401:
        return AgenticError(502, "the agentic service rejected our token (check AGENTIC_API_TOKEN)")
    if resp.status_code == 429:
        return AgenticError(429, "the AI service is busy right now; try again in a minute")
    if resp.status_code in (400, 404, 409, 422):
        try:
            detail = resp.json().get("detail")
        except ValueError:
            detail = None
        if not isinstance(detail, str):
            detail = {404: "the analyst doesn't know this", 409: "that was already answered"}.get(
                resp.status_code, "the analyst could not accept this request")
        return AgenticError(resp.status_code, detail)
    return AgenticError(502, f"the agentic service returned {resp.status_code}")


def _analyst_call(method: str, path: str, teacher_id: str, json: dict | None = None) -> dict:
    headers = {"Authorization": f"Bearer {settings.agentic_api_token}", TEACHER_HEADER: teacher_id}
    try:
        resp = httpx.request(method, settings.agentic_base_url.rstrip("/") + path,
                             json=json, headers=headers, timeout=60.0)
    except httpx.TransportError:
        raise AgenticError(503, "the agentic service is not reachable") from None
    if resp.status_code >= 400:
        raise _analyst_error(resp)
    return resp.json()


def analyst_stream(classroom_id: str, teacher_id: str, body: dict):
    """POST /classrooms/{cid}/analyst/messages and return an iterator over the SSE bytes.

    Errors (unreachable, refused, 4xx/5xx) are raised here, before any byte is sent, so the
    backend can still answer with a normal JSON error. After that the bytes are passed on as they
    arrive (no buffering); the connection closes when the iterator is closed or runs out."""
    headers = {"Authorization": f"Bearer {settings.agentic_api_token}", TEACHER_HEADER: teacher_id,
               "Accept": "text/event-stream"}
    url = settings.agentic_base_url.rstrip("/") + f"/classrooms/{classroom_id}/analyst/messages"
    # 10 s to connect; no read timeout, since an agent turn can pause while a tool runs.
    client = httpx.Client(timeout=httpx.Timeout(10.0, read=None))
    try:
        resp = client.send(client.build_request("POST", url, json=body, headers=headers), stream=True)
    except httpx.TransportError:
        client.close()
        raise AgenticError(503, "the agentic service is not reachable") from None
    if resp.status_code >= 400:
        resp.read()
        resp.close()
        client.close()
        raise _analyst_error(resp)

    def chunks():
        try:
            yield from resp.iter_bytes()
        except httpx.TransportError:
            # The agentic service dropped mid-reply: end the stream with an event the UI can show.
            yield b'event: error\ndata: {"message": "the analyst stopped answering; try again"}\n\n'
        finally:
            resp.close()
            client.close()

    return chunks()


def analyst_confirm(classroom_id: str, teacher_id: str, confirmation_id: str, body: dict) -> dict:
    """POST /classrooms/{cid}/analyst/confirmations/{id}: approve, edit or reject a pending write."""
    return _analyst_call("POST", f"/classrooms/{classroom_id}/analyst/confirmations/{confirmation_id}",
                         teacher_id, body)


def analyst_thread(classroom_id: str, teacher_id: str) -> dict:
    """GET /classrooms/{cid}/analyst/thread: the conversation so far and the open report's status."""
    return _analyst_call("GET", f"/classrooms/{classroom_id}/analyst/thread", teacher_id)


def analyst_start_report(classroom_id: str, teacher_id: str, assignment_id: str) -> dict:
    """POST /classrooms/{cid}/analyst/reports: start a report for one assignment."""
    return _analyst_call("POST", f"/classrooms/{classroom_id}/analyst/reports", teacher_id,
                         {"assignment_id": assignment_id})


def start_sweep(course_id: str) -> dict:
    """POST /sweeps: review every essay in the class in the background. Returns the run."""
    return _call("POST", "/sweeps", {"course_id": course_id})


def get_run(run_id: str) -> dict:
    """GET /runs/{run_id}: the run's status and counts."""
    return _call("GET", f"/runs/{run_id}")


def is_up() -> bool:
    """True if the agentic service answers GET /health within 2 seconds. Used by /health."""
    try:
        resp = httpx.get(settings.agentic_base_url.rstrip("/") + "/health", timeout=2.0)
    except httpx.TransportError:
        return False
    return resp.status_code == 200
