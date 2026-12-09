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
# Request shapes follow contracts/agentic-api.yaml (AgenticAI/src/agentic/service/analyst_routes.py):
#   POST /classrooms/{cid}/analyst/messages               {"teacher_id", "text"}                      -> SSE
#   POST /classrooms/{cid}/analyst/confirmations/{id}     {"teacher_id", "decision", "args"?, "message"?} -> SSE
#   GET  /classrooms/{cid}/analyst/thread?teacher_id=                                                  -> JSON
#   POST /classrooms/{cid}/analyst/reports                {"teacher_id", "assignment_id"}             -> JSON
# The teacher id always comes from the backend's login token, never from the browser's request.
# Errors come back as {"error": {"code", "message"}}; SSE ends with "event: done".


def _auth() -> dict:
    return {"Authorization": f"Bearer {settings.agentic_api_token}"}


def _analyst_error(resp: httpx.Response) -> AgenticError:
    """Map an analyst error to what the browser should see. 400/403/404/409/422 keep the agentic
    service's own message (e.g. "the analyst is still answering in this conversation"), which never
    holds student text."""
    if resp.status_code == 401:
        return AgenticError(502, "the agentic service rejected our token (check AGENTIC_API_TOKEN)")
    if resp.status_code == 429:
        return AgenticError(429, "the AI service is busy right now; try again in a minute")
    if resp.status_code in (400, 403, 404, 409, 422):
        try:
            err = resp.json().get("error")
            message = err.get("message") if isinstance(err, dict) else None
        except (ValueError, AttributeError):
            message = None
        if not isinstance(message, str) or not message:
            message = {404: "the analyst doesn't know this class", 409: "the analyst is busy or that was already answered"}.get(
                resp.status_code, "the analyst could not accept this request")
        return AgenticError(resp.status_code, message)
    return AgenticError(502, f"the agentic service returned {resp.status_code}")


def _analyst_call(method: str, path: str, json: dict | None = None, params: dict | None = None) -> dict:
    try:
        resp = httpx.request(method, settings.agentic_base_url.rstrip("/") + path,
                             json=json, params=params, headers=_auth(), timeout=60.0)
    except httpx.TransportError:
        raise AgenticError(503, "the agentic service is not reachable") from None
    if resp.status_code >= 400:
        raise _analyst_error(resp)
    return resp.json()


# Sent if the agentic service drops mid-reply, in the service's own event format.
STREAM_DROPPED = b'event: error\ndata: {"type": "AgenticDisconnected"}\n\nevent: done\ndata: {}\n\n'


def _analyst_stream(path: str, body: dict):
    """POST to an analyst endpoint that answers with SSE and return an iterator over the bytes.

    Errors (unreachable, refused, 4xx/5xx) are raised here, before any byte is sent, so the
    backend can still answer with a normal JSON error. After that the bytes are passed on as they
    arrive (no buffering); the connection closes when the iterator is closed or runs out."""
    headers = _auth() | {"Accept": "text/event-stream"}
    url = settings.agentic_base_url.rstrip("/") + path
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
            yield STREAM_DROPPED
        finally:
            resp.close()
            client.close()

    return chunks()


def analyst_stream(classroom_id: str, teacher_id: str, text: str):
    """Send the teacher's message; returns the SSE reply (text, tool, confirm, step, error, done)."""
    return _analyst_stream(f"/classrooms/{classroom_id}/analyst/messages",
                           {"teacher_id": teacher_id, "text": text})


def analyst_confirm(classroom_id: str, teacher_id: str, confirmation_id: str, decision: str,
                    args: dict | None = None, message: str | None = None):
    """Approve, edit (with the tool's new `args`) or reject (with an optional `message` saying why)
    a pending write. The analyst then carries on, so this also returns an SSE reply."""
    body = {"teacher_id": teacher_id, "decision": decision}
    if args is not None:
        body["args"] = args
    if message is not None:
        body["message"] = message
    return _analyst_stream(f"/classrooms/{classroom_id}/analyst/confirmations/{confirmation_id}", body)


def analyst_thread(classroom_id: str, teacher_id: str) -> dict:
    """The conversation so far, the open report's steps and any pending confirmation."""
    return _analyst_call("GET", f"/classrooms/{classroom_id}/analyst/thread", params={"teacher_id": teacher_id})


def analyst_start_report(classroom_id: str, teacher_id: str, assignment_id: str) -> dict:
    """Start a report for one assignment; returns {"report_id"}."""
    return _analyst_call("POST", f"/classrooms/{classroom_id}/analyst/reports",
                         json={"teacher_id": teacher_id, "assignment_id": assignment_id})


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
