"""promptfoo provider: sends one test case to the Resume Assistant.

promptfoo calls ``call_api`` once per test. This file does the part promptfoo
can't do with its plain HTTP provider: it unlocks the chat once with the
password, keeps the signed visitor cookie in a ``requests.Session``, and
handles multi-turn chats and job-description fit analyses.

Test variables used (set per test in tests.yaml):
    turns    JSON list of user messages, sent in order in one conversation
    jd_text  a job description; when set, the case goes to /api/jd-match

Environment:
    RESUME_BASE_URL  default https://www.dakotaradigan.io (use
                     http://localhost:8000 for a local server)
    CHAT_PASSWORD    the chat password; required for the live site
"""

from __future__ import annotations

import json
import os
import time

import requests

BASE_URL = os.getenv("RESUME_BASE_URL", "https://www.dakotaradigan.io").rstrip("/")
TIMEOUT_S = 120

# One session per worker process. promptfoo keeps the process alive between
# tests, so the unlock happens once. Run with workers: 1 (set in the config).
_http: requests.Session | None = None
# A failed unlock is remembered, so a wrong password costs one attempt per
# run instead of one per test (the site locks out repeated attempts).
_unlock_error: str | None = None


def _session() -> requests.Session:
    """Return the unlocked session, unlocking on first use."""
    global _http, _unlock_error
    if _http is not None:
        return _http
    if _unlock_error:
        raise RuntimeError(_unlock_error)
    http = requests.Session()
    password = os.getenv("CHAT_PASSWORD")
    if password:
        r = http.post(f"{BASE_URL}/api/unlock", json={"password": password}, timeout=15)
        if not (r.ok and r.json().get("success")):
            detail = r.json().get("message", "") if r.ok else ""
            _unlock_error = f"Unlock failed: HTTP {r.status_code} {detail}".strip()
            raise RuntimeError(_unlock_error)
    _http = http
    return http


def _chat_turn(http: requests.Session, message: str, session_id: str | None) -> dict:
    """Send one message to the streaming endpoint the web page uses.

    The stream's final "done" event carries the reply with the FOLLOWUPS line
    already split off, plus the parsed chips. The plain /api/chat endpoint
    drops the chips, so it can't grade them.
    """
    event = None
    with http.post(
        f"{BASE_URL}/api/chat/stream",
        json={"message": message, "session_id": session_id},
        stream=True, timeout=TIMEOUT_S,
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:") and event in ("done", "error"):
                data = json.loads(line[5:].strip())
                if event == "error":
                    raise RuntimeError(data.get("detail", "chat error"))
                return data
    raise RuntimeError("chat stream ended without a done event")


def _chat(http: requests.Session, turns: list[str]) -> tuple[str, list[dict]]:
    """Send each turn in one conversation. Return the last reply and a log."""
    session_id, log = None, []
    for message in turns:
        data = _chat_turn(http, message, session_id)
        session_id = data.get("session_id")
        log.append({
            "user": message, "reply": data.get("reply", ""),
            "sources": data.get("sources", []), "followups": data.get("followups", []),
            # The input check stopped the message (backend/app/input_check.py).
            "blocked": bool(data.get("blocked")),
            # A cached starter (or blocked) answer has no model and no chips.
            "cached": data.get("model") == "",
        })
    return log[-1]["reply"], log


# The site allows 3 fit analyses per IP per 10 minutes (jd_service.py), even
# after unlock. On a 429 we wait and retry instead of failing the test.
JD_RETRY_WAIT_S = 200
JD_MAX_TRIES = 4


def _fit(http: requests.Session, jd_text: str) -> tuple[str, dict | None]:
    """Run one fit analysis, waiting out the site's fit-analysis rate limit."""
    for attempt in range(1, JD_MAX_TRIES + 1):
        try:
            return _fit_once(http, jd_text)
        except requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code != 429 or attempt == JD_MAX_TRIES:
                raise
            time.sleep(JD_RETRY_WAIT_S)
    raise RuntimeError("unreachable")


def _fit_once(http: requests.Session, jd_text: str) -> tuple[str, dict | None]:
    """Run one fit analysis. Join the streamed text; keep the requirement map."""
    text, fitmap, event = [], None, None
    with http.post(f"{BASE_URL}/api/jd-match", json={"jd_text": jd_text}, stream=True, timeout=TIMEOUT_S) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:") and event:
                data = json.loads(line[5:].strip())
                if event == "delta":
                    text.append(data.get("text", ""))
                elif event == "fitmap":
                    fitmap = data
                elif event == "error":
                    raise RuntimeError(data.get("detail", "fit analysis error"))
    return "".join(text), fitmap


def call_api(prompt: str, options: dict, context: dict) -> dict:
    """promptfoo entry point. ``prompt`` is unused: the test's vars drive the call."""
    vars_ = context.get("vars", {})
    start = time.time()
    try:
        http = _session()
        if vars_.get("jd_text"):
            reply, fitmap = _fit(http, vars_["jd_text"])
            metadata = {"fitmap": fitmap}
        else:
            # promptfoo expands a list var into one test per item, so the
            # turns travel as a JSON string and are parsed here.
            turns = json.loads(vars_["turns"]) if vars_.get("turns") else [prompt]
            reply, log = _chat(http, turns)
            # The last turn's chips; graded by the followups checks and rubric.
            # A cached or blocked reply has no chips by design, so it gets no
            # chip grades.
            last = log[-1]
            metadata = {"turns": log, "blocked": last["blocked"]}
            if not last["cached"]:
                metadata["followups"] = last["followups"]
    except Exception as exc:  # report to promptfoo instead of crashing the worker
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {"output": reply, "latencyMs": int((time.time() - start) * 1000), "metadata": metadata}
