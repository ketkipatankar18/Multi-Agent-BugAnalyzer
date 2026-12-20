# """
# jobs.py
# -------
# Background job execution + per-job event log, powering real-time progress (SSE).

# Flow:
#   POST /analyze          → create_job(), submit() to the worker pool, return job_id (~ms)
#   worker thread          → runs the LangGraph pipeline; agents call emit() as they progress
#   GET /jobs/{id}/stream  → replays all past events, then streams new ones as they arrive

# Design notes:
#   - Events are appended to an in-memory, per-job list. Late or reconnecting
#     subscribers replay from any event id (SSE Last-Event-ID), so a dropped
#     connection or a page refresh never loses progress.
#   - A bounded worker pool runs the blocking pipeline off the web server's threads.
#   - Backpressure: pending_count() lets the API refuse new work when the queue is full.
#   - Finished jobs are kept for JOB_TTL_SECS, then cleaned up.
#   - Single-process by design. Scaling to multiple server processes means moving
#     this event log to Redis pub/sub — the emit()/events_since() interface stays the same.
# """

# import os
# import time
# import threading
# from dataclasses import dataclass, field
# from concurrent.futures import ThreadPoolExecutor

# from logger import get_logger

# log = get_logger(__name__)

# JOB_WORKERS     = int(os.environ.get("JOB_WORKERS", "8"))
# JOB_MAX_PENDING = int(os.environ.get("JOB_MAX_PENDING", "50"))
# JOB_TTL_SECS    = int(os.environ.get("JOB_TTL_SECS", "3600"))

# _executor = ThreadPoolExecutor(max_workers=JOB_WORKERS, thread_name_prefix="analysis")


# @dataclass
# class Job:
#     id         : str
#     status     : str = "queued"            # queued → running → done | failed
#     created_at : float = field(default_factory=time.time)
#     finished_at: float | None = None
#     events     : list = field(default_factory=list)
#     lock       : threading.Lock = field(default_factory=threading.Lock, repr=False)


# _jobs: dict[str, Job] = {}
# _registry_lock = threading.Lock()


# def _cleanup_expired() -> None:
#     cutoff = time.time() - JOB_TTL_SECS
#     with _registry_lock:
#         expired = [jid for jid, j in _jobs.items() if j.finished_at and j.finished_at < cutoff]
#         for jid in expired:
#             del _jobs[jid]


# def create_job(job_id: str) -> Job:
#     _cleanup_expired()
#     job = Job(id=job_id)
#     with _registry_lock:
#         _jobs[job_id] = job
#     emit(job_id, "queued", {})
#     return job


# def get_job(job_id: str) -> Job | None:
#     with _registry_lock:
#         return _jobs.get(job_id)


# def pending_count() -> int:
#     with _registry_lock:
#         return sum(1 for j in _jobs.values() if j.status in ("queued", "running"))


# def emit(job_id: str, event: str, data: dict | None = None) -> None:
#     """Append an event to a job's log. No-op if the job doesn't exist (e.g. CLI tests)."""
#     if not job_id:
#         return
#     job = get_job(job_id)
#     if job is None:
#         return
#     with job.lock:
#         job.events.append({"id": len(job.events), "event": event, "data": data or {}})


# def events_since(job: Job, index: int) -> list[dict]:
#     with job.lock:
#         return job.events[index:]


# def submit(job_id: str, fn, *args) -> None:
#     """Run fn(*args) on the worker pool. fn returns True on success, False on handled failure."""
#     job = get_job(job_id)

#     def run():
#         job.status = "running"
#         try:
#             ok = fn(*args)
#             job.status = "done" if ok else "failed"
#         except Exception as e:
#             log.exception(f"[Jobs] {job_id[:8]} crashed: {e}")
#             emit(job_id, "error", {"detail": "Analysis failed unexpectedly. Please try again."})
#             job.status = "failed"
#         finally:
#             job.finished_at = time.time()

#     _executor.submit(run)


# def shutdown() -> None:
#     _executor.shutdown(wait=False, cancel_futures=True)

"""
services/jobs.py — Redis-backed job queue (replaces in-memory dict)

Public API is identical to the original so app.py and agents.py need no changes.

Redis key layout
----------------
  job:{id}:meta    HASH   status, created_at, finished_at
  job:{id}:events  LIST   JSON-encoded {event, data} entries

Env vars
--------
REDIS_URL       redis://[:password@]host:port/db   (default redis://localhost:6379/0)
JOB_WORKERS     ThreadPoolExecutor workers          (default 8)
JOB_MAX_PENDING backpressure limit (queued+running) (default 50)
JOB_TTL_SECS    expire keys after N seconds         (default 3600)
DEDUPE_TTL_SECS how long an identical bug keeps pointing at its job (default = JOB_TTL_SECS)
ESCALATION_DEDUPE_TTL_SECS window in which repeat reports of one bug are grouped (default 24 hours)
ESCALATION_MAX_REPORTS max Slack/Jira escalations per bug per window (default 10)
RESULT_CACHE_TTL_SECS how long a finished analysis is reused for identical bugs (default 24 hours)
"""

from __future__ import annotations

import json
import os
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import redis

from logger import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

JOB_WORKERS     = int(os.environ.get("JOB_WORKERS",     "8"))
JOB_MAX_PENDING = int(os.environ.get("JOB_MAX_PENDING", "50"))
JOB_TTL_SECS    = int(os.environ.get("JOB_TTL_SECS",   "3600"))
REDIS_URL        = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
DEDUPE_TTL_SECS  = int(os.environ.get("DEDUPE_TTL_SECS", str(JOB_TTL_SECS)))


def _safe_url(url: str) -> str:
    """The Redis address without its password, safe to write to logs."""
    try:
        p = urlsplit(url)
        if not p.hostname:
            return "redis"
        return f"{p.scheme}://{p.hostname}" + (f":{p.port}" if p.port else "") + (p.path or "")
    except Exception:
        return "redis"

# ---------------------------------------------------------------------------
# Redis client (module-level singleton, thread-safe)
# ---------------------------------------------------------------------------

_redis: redis.Redis | None = None


def _r() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(
            REDIS_URL,
            decode_responses=True,   # all keys/values come back as str
            socket_connect_timeout=5,
            socket_timeout=5,
            retry_on_timeout=True,
        )
        _redis.ping()   # fail fast on misconfiguration
        log.info(f"[Jobs] Redis connected: {_safe_url(REDIS_URL)}")
    return _redis


# ---------------------------------------------------------------------------
# Redis key helpers
# ---------------------------------------------------------------------------

def _meta_key(job_id: str) -> str:
    return f"job:{job_id}:meta"


def _events_key(job_id: str) -> str:
    return f"job:{job_id}:events"


def _set_ttl(job_id: str) -> None:
    """Refresh TTL on both keys (called when job reaches a terminal state)."""
    r = _r()
    r.expire(_meta_key(job_id),   JOB_TTL_SECS)
    r.expire(_events_key(job_id), JOB_TTL_SECS)


# ---------------------------------------------------------------------------
# RedisJob — thin proxy so callers can do `job.status`, `job.id`
# ---------------------------------------------------------------------------

class RedisJob:
    """
    Mimics the original Job dataclass interface.
    `.status`  → reads/writes the 'status' field in the Redis hash.
    `.id`      → the job UUID string.

    `events_since()` reads the Redis list directly, so the `.events` list
    attribute from the old in-memory Job is NOT needed here.
    """

    __slots__ = ("id",)

    def __init__(self, job_id: str) -> None:
        self.id = job_id

    # -- status property --------------------------------------------------- #

    @property
    def status(self) -> str:
        val = _r().hget(_meta_key(self.id), "status")
        return val if val is not None else "unknown"

    @status.setter
    def status(self, value: str) -> None:
        r = _r()
        r.hset(_meta_key(self.id), "status", value)
        if value in ("done", "failed"):
            r.hset(_meta_key(self.id), "finished_at", str(time.time()))
            _set_ttl(self.id)

    # -- convenience ------------------------------------------------------- #

    def exists(self) -> bool:
        return bool(_r().exists(_meta_key(self.id)))

    def __repr__(self) -> str:
        return f"<RedisJob id={self.id[:8]}… status={self.status}>"


# ---------------------------------------------------------------------------
# Thread pool (unchanged from original — Redis replaces storage, not workers)
# ---------------------------------------------------------------------------

_executor = ThreadPoolExecutor(
    max_workers=JOB_WORKERS, thread_name_prefix="analysis"
)

# ---------------------------------------------------------------------------
# Public API — signatures identical to the original jobs.py
# ---------------------------------------------------------------------------


def create_job(job_id: str) -> RedisJob:
    """Register a new job in Redis and emit the initial 'queued' event."""
    r = _r()
    pipe = r.pipeline()
    pipe.hset(_meta_key(job_id), mapping={
        "status"    : "queued",
        "created_at": str(time.time()),
        "last_event_at": str(time.time()),
    })
    pipe.expire(_meta_key(job_id), JOB_TTL_SECS)
    # push the initial queued event into the list atomically
    pipe.rpush(_events_key(job_id), json.dumps({"event": "queued", "data": {}}))
    pipe.expire(_events_key(job_id), JOB_TTL_SECS)
    pipe.execute()
    return RedisJob(job_id)


def get_job(job_id: str) -> RedisJob | None:
    """Return a RedisJob proxy, or None if the key does not exist / has expired."""
    if not _r().exists(_meta_key(job_id)):
        return None
    return RedisJob(job_id)


def pending_count() -> int:
    """
    Count jobs whose status is 'queued' or 'running'.

    Uses SCAN so it never blocks the Redis event loop; acceptable at our
    scale (≤ JOB_MAX_PENDING ≈ 50 live keys at any moment).
    """
    r   = _r()
    cnt = 0
    for key in r.scan_iter("job:*:meta", count=100):
        status = r.hget(key, "status")
        if status in ("queued", "running"):
            cnt += 1
    return cnt


# ---------------------------------------------------------------------------
# Duplicate-submission guard
#
# One Redis key per bug fingerprint points at the job that analyses it. A second,
# identical submission (a double click, a second tab) reuses that job instead of
# running the whole pipeline again, so it costs no tokens and cannot escalate twice.
# ---------------------------------------------------------------------------

def _fp_key(fp: str) -> str:
    return f"analyze:fp:{fp}"


# Delete the key only if it still points at the job we looked at (compare-and-delete)
_RELEASE_IF_SAME = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"
)


def fingerprint_job(fp: str) -> str | None:
    """The job id currently registered for this fingerprint, if any."""
    return _r().get(_fp_key(fp))


def claim_fingerprint(fp: str, job_id: str) -> tuple[bool, str | None]:
    """
    Atomically register job_id for this fingerprint.
    Returns (True, None) if we now own it, or (False, existing_job_id) if another job got there first.
    existing_job_id is None only if the key expired between the two steps; callers just retry.
    """
    r   = _r()
    key = _fp_key(fp)
    if r.set(key, job_id, nx=True, ex=DEDUPE_TTL_SECS):
        return True, None
    return False, r.get(key)


def release_fingerprint(fp: str, job_id: str) -> None:
    """Forget the fingerprint, but only if it still points at job_id."""
    _r().eval(_RELEASE_IF_SAME, 1, _fp_key(fp), job_id)


def job_status(job_id: str) -> str | None:
    """'queued' | 'running' | 'done' | 'failed', or None if the job is gone (expired / never created)."""
    job = get_job(job_id)
    return None if job is None else job.status


STALE_JOB_SECS = int(os.environ.get("STALE_JOB_SECS", "120"))


def is_stale(job_id: str) -> bool:
    """
    A queued or running job that has produced nothing for STALE_JOB_SECS. A live analysis emits something every
    few seconds, so silence this long means its worker is gone (the service was restarted or redeployed while
    it was running). Finished jobs are never stale.
    """
    try:
        status, last, created = _r().hmget(_meta_key(job_id), "status", "last_event_at", "created_at")
        if status not in ("queued", "running"):
            return False
        t = float(last or created or 0)
        return t > 0 and (time.time() - t) > STALE_JOB_SECS
    except Exception:
        return False


def emit(job_id: str, event: str, data: dict | None = None) -> None:
    """
    Append one SSE event to the job's Redis list.

    RPUSH is atomic; no lock needed.  Silently no-ops if the job is gone
    (expired or never created) so callers don't need to guard.
    """
    if not job_id:
        return
    r = _r()
    if not r.exists(_meta_key(job_id)):
        return
    pipe = r.pipeline()
    pipe.rpush(_events_key(job_id), json.dumps({"event": event, "data": data or {}}))
    pipe.hset(_meta_key(job_id), "last_event_at", str(time.time()))   # proof the worker is alive
    pipe.execute()


def events_since(job: RedisJob, index: int) -> list[dict]:
    """
    Return all events from `index` onward (0-based).

    The returned dicts include an `id` field equal to the event's absolute
    list index, which the SSE stream uses as the Last-Event-ID.
    """
    raw = _r().lrange(_events_key(job.id), index, -1)
    result = []
    for i, item in enumerate(raw):
        ev = json.loads(item)
        ev["id"] = index + i      # absolute list position = SSE id
        result.append(ev)
    return result


def submit(job_id: str, fn, *args) -> None:
    """
    Submit `fn(*args)` to the thread pool.

    Mirrors the original: sets status→running before the call, then
    done/failed after.  The fn itself calls `emit()` for progress events;
    terminal status transitions trigger TTL refresh via the status setter.
    """
    def _run() -> None:
        job = get_job(job_id)
        if job is None:
            log.warning(f"[Jobs] submit: job {job_id[:8]}… not found in Redis")
            return
        job.status = "running"
        try:
            ok = fn(*args)
            job.status = "done" if ok else "failed"
        except Exception as exc:
            log.exception(f"[Jobs] {job_id[:8]}… crashed: {exc}")
            emit(job_id, "error", {"detail": "Analysis failed unexpectedly. Please try again."})
            job.status = "failed"

    _executor.submit(_run)


# ── Finished-analysis cache (shared by ALL visitors) ───────────────────────────
# The LLM agents are the only thing that costs money. Once one visitor's analysis of a bug has
# finished, every later identical bug reuses it: nothing is sent to the LLMs again. Each visitor still
# gets their OWN job, analysis row, chat and review-queue entry; only the pipeline's output is shared.

RESULT_TTL_SECS      = int(os.environ.get("RESULT_CACHE_TTL_SECS", str(24 * 3600)))
RESULT_MAX_BYTES     = int(os.environ.get("RESULT_CACHE_MAX_BYTES", str(1_500_000)))


def result_key(version: str, title: str | None, description: str | None,
               stack_trace: str | None, priority: str | None) -> str:
    """Same bug (and same pipeline version and priority) -> same key. Stores no bug text."""
    raw = "\x1f".join((version, _norm(title), _norm(description), _norm(stack_trace), _norm(priority)))
    return "analyze:result:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def has_cached_result(key: str) -> bool:
    return bool(_r().exists(key))


def get_cached_result(key: str) -> dict | None:
    raw = _r().get(key)
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def cache_result(key: str, result: dict) -> bool:
    """Store a finished pipeline result. Returns False (and stores nothing) if it is unusable or too big."""
    raw = json.dumps(result, default=str)
    if len(raw) > RESULT_MAX_BYTES:
        return False
    _r().set(key, raw, ex=RESULT_TTL_SECS)
    return True


# ── Escalation reports per bug ─────────────────────────────────────────────────
# Every real report of an escalated bug is escalated: its own Slack message and its own Jira ticket.
# The 2nd, 3rd... report of the SAME bug is labelled "Repeat report #n of <first ticket>" so the team
# can see they are one bug, and a per-bug cap stops a public demo being used to flood Slack/Jira.
# (The same browser re-submitting a bug never gets here: it is handed its first analysis back.)
# Stores only counters and the first ticket key, never bug text.

ESCALATION_TTL_SECS    = int(os.environ.get("ESCALATION_DEDUPE_TTL_SECS", str(24 * 3600)))
ESCALATION_MAX_REPORTS = int(os.environ.get("ESCALATION_MAX_REPORTS", "10"))


def _norm(x: str | None) -> str:
    return re.sub(r"\s+", " ", x or "").strip().casefold()


def escalation_key(title: str | None, description: str | None, stack_trace: str | None) -> str:
    """Same bug text -> same key. Case and extra spaces or line breaks don't matter."""
    raw = "\x1f".join((_norm(title), _norm(description), _norm(stack_trace)))
    return "escalated:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def register_report(key: str) -> tuple[int, dict]:
    """
    Count one more escalated report of this bug.
    Returns (n, original): n == 1 for the first report; original = {"jira_ticket_key", "jira_ticket_url"}
    of the first report's ticket (empty values while that ticket is still being created).
    """
    r = _r()
    n = int(r.incr(key + ":n"))
    if n == 1:
        r.expire(key + ":n", ESCALATION_TTL_SECS)
        return 1, {"jira_ticket_key": None, "jira_ticket_url": None}
    info = r.hgetall(key + ":info") or {}
    return n, {"jira_ticket_key": info.get("jira_ticket_key") or None,
               "jira_ticket_url": info.get("jira_ticket_url") or None}


def record_original(key: str, jira_key: str | None, jira_url: str | None) -> None:
    """Remember the first report's Jira ticket so later reports can point at it."""
    if not jira_key:
        return
    r = _r()
    r.hset(key + ":info", mapping={"jira_ticket_key": jira_key, "jira_ticket_url": jira_url or ""})
    r.expire(key + ":info", ESCALATION_TTL_SECS)


def withdraw_report(key: str, n: int) -> None:
    """Nothing went out for this report, so don't count it (the first one resets the bug entirely)."""
    r = _r()
    if n == 1:
        r.delete(key + ":n", key + ":info")
    else:
        r.decr(key + ":n")


def shutdown() -> None:
    """Graceful shutdown — mirrors original behaviour."""
    _executor.shutdown(wait=False, cancel_futures=True)
    log.info("[Jobs] Executor shut down")