"""Durable, cross-process stage admission and deterministic freezing."""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

TOOLS = {"list_inputs", "read_text", "write_candidate", "run_candidate", "submit"}
LIMITS = {
    "model_requests_per_stage": 20,
    "total_output_tokens_per_stage": 32768,
    "per_response_output_tokens": 8192,
    "candidate_checks_per_stage": 3,
    "candidate_timeout_seconds": 600,
    "stage_wall_seconds": 2400,
}


def digest(content):
    return hashlib.sha256(content.encode()).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w") as out:
        json.dump(value, out, indent=2)
        out.flush()
        os.fsync(out.fileno())
    temporary.replace(path)


class Refused(RuntimeError):
    pass


class State:
    def __init__(self, run, uid, stage, clock=time.time):
        if stage not in {"processing", "visualization"}:
            raise ValueError(stage)
        # UIDs are validated before becoming path components.
        if not uid or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in uid
        ):
            raise ValueError("Unsafe UID")
        self.run = Path(run)
        self.uid = uid
        self.stage = stage
        self.clock = clock
        self.directory = self.run / "private/states" / uid / stage
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "state.json"

    def event(self, event_type, **fields):
        now = self.clock()
        event = dict(
            type=event_type,
            uid=self.uid,
            stage=self.stage,
            time=now,
            utc=datetime.fromtimestamp(now, timezone.utc).isoformat(),
            **fields,
        )
        with (self.run / "generation_events.jsonl").open("a") as out:
            fcntl.flock(out, fcntl.LOCK_EX)
            out.write(json.dumps(event) + "\n")
            out.flush()
            os.fsync(out.fileno())

    @contextlib.contextmanager
    def locked(self):
        with (self.directory / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            s = (
                json.loads(self.path.read_text())
                if self.path.exists()
                else {
                    "uid": self.uid,
                    "stage": self.stage,
                    "started": None,
                    "deadline": None,
                    "requests": 0,
                    "tokens": 0,
                    "unknown_usage": False,
                    "inflight": None,
                    "checks": [],
                    "latest": None,
                    "terminal": None,
                    "active_check": False,
                    "quota_pauses": [],
                    "paused_provider_quota": None,
                    "conversation_id": None,
                    "provider_failures": [],
                    "provider_retry_pauses": [],
                    "relay_wait": None,
                    "provider_review": None,
                }
            )
            try:
                yield s
            finally:
                write_json(self.path, s)

    def view(self):
        with self.locked() as s:
            return dict(s)

    def start(self):
        with self.locked() as s:
            if s["started"] is None:
                s["started"] = self.clock()
                s["deadline"] = s["started"] + 2400
                self.event("stage_started", deadline=s["deadline"])
            return s["deadline"]

    def solver_stop(self, cause):
        with self.locked() as s:
            if (
                cause not in ("tool_validation", "max_output_tokens")
                or s["terminal"]
                or s["inflight"]
                or s["active_check"]
                or s["unknown_usage"]
                or any(f["reported_output_tokens"] is None for f in s["provider_failures"])
            ):
                raise Refused("Unsettled solver outcome; operator review required")
            self.event("solver_stop", cause=cause, requests=s["requests"], tokens=s["tokens"])
            # Use existing T1 terminal vocabulary; the event records the trigger.
            reason = (
                "output_token_limit"
                if cause == "max_output_tokens"
                else "submitted"
                if s["latest"]
                else "no_complete_candidate"
            )
            return self.freeze(s, reason)

    def freeze(self, s, reason):
        if s["terminal"] is None:
            if s.get("paused_provider_quota") or s.get("relay_wait") or s.get("provider_review"):
                raise Refused("Stage is paused, not terminal")
            checked = s["checks"][-1]["sha256"] if s["checks"] else None
            code = checked or s["latest"]
            wall = max(0, self.clock() - (s["started"] or self.clock()))
            excluded = sum(
                p["end_elapsed_seconds"] - p["start_elapsed_seconds"]
                for p in s["quota_pauses"] + s["provider_retry_pauses"]
            )
            s["terminal"] = {
                "status": "submitted" if code else "missing",
                "terminal_reason": reason,
                "code_sha256": code,
                "last_checked_code_sha256": checked,
                "latest_complete_code_sha256": s["latest"],
                "model_requests": s["requests"],
                "output_tokens": None if s["unknown_usage"] else s["tokens"],
                "candidate_checks": len(s["checks"]),
                "elapsed_seconds": wall - excluded,
                "wall_elapsed_seconds": wall,
                "quota_pauses": s["quota_pauses"],
                "provider_failures": s["provider_failures"],
                "provider_retry_pauses": s["provider_retry_pauses"],
            }
            self.event("stage_frozen", **s["terminal"])
        return s["terminal"]

    def ensure_open(self, s):
        if s["terminal"]:
            raise Refused("Stage closed")
        if s.get("paused_provider_quota") or s.get("relay_wait") or s.get("provider_review"):
            raise Refused("Provider pause; solver work forbidden")
        if s["deadline"] is None:
            raise Refused("Stage not started")
        if self.clock() < s["started"] or self.clock() >= s["deadline"]:
            self.freeze(s, "stage_wall_limit")
            raise Refused("Stage deadline reached")
        if s["unknown_usage"]:
            self.freeze(s, "infrastructure_failure")
            raise Refused("Unknown provider usage; operator review required")

    def write(self, content):
        if not isinstance(content, str) or not content.strip():
            raise Refused("Empty candidate")
        if len(content.encode()) > 262144:
            raise Refused("Candidate too large")
        sha = digest(content)
        with self.locked() as s:
            self.ensure_open(s)
            if s["active_check"] or len(s["checks"]) >= 3:
                raise Refused("Edits locked")
            path = self.directory / "snapshots" / f"{sha}.py"
            path.parent.mkdir(exist_ok=True)
            if path.exists() and path.read_text() != content:
                raise Refused("Snapshot tampering")
            if not path.exists():
                with path.open("x") as out:
                    out.write(content)
                    out.flush()
                    os.fsync(out.fileno())
            s["latest"] = sha
            self.event("candidate_written", sha256=sha)
        return sha

    def reserve_check(self):
        with self.locked() as s:
            self.ensure_open(s)
            if s["active_check"] or s["inflight"] is not None:
                raise Refused("Concurrent action")
            if not s["latest"]:
                raise Refused("No candidate")
            if len(s["checks"]) >= 3:
                raise Refused("Check limit")
            check = {
                "number": len(s["checks"]) + 1,
                "sha256": s["latest"],
                "timeout": min(600, max(0, s["deadline"] - self.clock())),
            }
            s["checks"].append(check)
            s["active_check"] = True
            self.event("check_admitted", **check)
            return check

    def complete_check(self, feedback):
        with self.locked() as s:
            s["active_check"] = False
            self.event("check_completed", **feedback)
            if len(s["checks"]) >= 3:
                self.freeze(s, "candidate_check_limit")
            elif self.clock() >= s["deadline"]:
                self.freeze(s, "stage_wall_limit")

    def submit(self):
        with self.locked() as s:
            if s["terminal"]:
                return s["terminal"]
            self.ensure_open(s)
            if s["active_check"]:
                raise Refused("Active check")
            return self.freeze(s, "submitted" if s["latest"] else "no_complete_candidate")

    def finish(self, reason):
        with self.locked() as s:
            return self.freeze(s, reason)

    def set_conversation(self, id_):
        with self.locked() as s:
            if s.get("conversation_id") not in (None, id_):
                raise Refused("Conversation identity changed")
            s["conversation_id"] = id_

    def pause_quota(self, provider_error, evidence_ref, reset_at):
        with self.locked() as s:
            self.ensure_open(s)
            if s["inflight"] is not None or s["active_check"] or s["unknown_usage"]:
                raise Refused("Pause requires settled work and known usage")
            if s["requests"] >= 20 or s["tokens"] >= 32768 or len(s["checks"]) >= 3:
                raise Refused("Cannot pause exhausted benchmark budget")
            if not s.get("conversation_id"):
                raise Refused("Conversation must be durably checkpointed before quota pause")
            if not provider_error or not evidence_ref or type(reset_at) not in (int, float):
                raise Refused("Quota evidence/reset time required")
            before = digest(json.dumps(s, sort_keys=True))
            now = self.clock()
            s["paused_provider_quota"] = {
                "start_epoch": now,
                "start_elapsed_seconds": now - s["started"],
                "provider_error": provider_error,
                "evidence_ref": evidence_ref,
                "usage_known": True,
                "reset_at": reset_at,
                "remaining_seconds": s["deadline"] - now,
                "state_sha256": before,
                "preserved": {
                    "requests": s["requests"],
                    "tokens": s["tokens"],
                    "checks": s["checks"],
                    "latest": s["latest"],
                    "conversation_id": s["conversation_id"],
                },
            }
            self.event("paused_provider_quota", **s["paused_provider_quota"])
            return dict(s["paused_provider_quota"])

    def resume_quota(self, provider_available=False):
        with self.locked() as s:
            if s["terminal"]:
                raise Refused("Terminal stage cannot resume")
            p = s.get("paused_provider_quota")
            if not p or not provider_available or self.clock() < p["reset_at"]:
                raise Refused("Quota reset/availability not verified")
            current = {
                "requests": s["requests"],
                "tokens": s["tokens"],
                "checks": s["checks"],
                "latest": s["latest"],
                "conversation_id": s["conversation_id"],
            }
            if (
                current != p["preserved"]
                or s["unknown_usage"]
                or s["inflight"]
                or s["active_check"]
            ):
                raise Refused("Quota-paused state changed or usage is unknown")
            end = self.clock() - s["started"]
            duration = end - p["start_elapsed_seconds"]
            if duration <= 0:
                raise Refused("Invalid quota wait interval")
            interval = {
                k: p[k]
                for k in ("start_elapsed_seconds", "provider_error", "evidence_ref", "usage_known")
            }
            interval["end_elapsed_seconds"] = end
            s["quota_pauses"].append(interval)
            s["deadline"] += duration
            s["paused_provider_quota"] = None
            self.event(
                "resumed_provider_quota",
                interval=interval,
                remaining_seconds=s["deadline"] - self.clock(),
                requests=s["requests"],
                tokens=s["tokens"],
                checks=len(s["checks"]),
                state_sha256=digest(json.dumps(s, sort_keys=True)),
            )
            return dict(s)
