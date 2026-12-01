"""Blinded claim queue, bounded judge batches, and binding of judgments with the calibrated contract.

The judge sees only exact original claims with their candidate sources, requirement, domain,
and allowed inputs (``contract.Claim``). It never sees model, arm, role, position, twin label,
original witnesses, prior judgments, or the answer key. No batch mixes the faulty and repaired
twin of one pair. Each batch is one fresh call in a killable worker; nothing is resent.

A batch counts only after the parent validates the worker's capture and publishes
``accepted.json``. Legitimate unaccepted prefixes are missing; inconsistent later work stops replay.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True
if (_here := __file__.rpartition("/")[0]) not in sys.path:
    sys.path.insert(0, _here)  # Isolated mode (-I) omits the script directory.

import argparse
import ctypes
import hashlib
import json
import multiprocessing
import os
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

import study_cases as sc
import study_launcher as sl
import study_reports as sr
from study_cases import contract
from transport import JSON, Object, canonical, checksum, digest, utc

_ROUTE = cast(Object, sl.scope_record()["judge_route"])
JUDGE_REQUESTED_MODEL = str(_ROUTE["requested_model"])
JUDGE_WIRE_MODEL = str(_ROUTE["expected_wire_model"])
JUDGE_REASONING_EFFORT = str(_ROUTE["reasoning_effort"])
JUDGE_SERVICE_TIER = "default"  # The calibrated native tier; anything else, including absent, is rejected.
JUDGE_ENDPOINT = "https://chatgpt.com/backend-api/codex"
JUDGE_URL = JUDGE_ENDPOINT + "/responses"
JUDGE_WATCHDOG_SECONDS = 600
JUDGE_DEEP_VERIFY_EVERY = 16
MAX_CONSECUTIVE_JUDGE_FAILURES = 2
BATCH_FILES = frozenset({"intent.json", "wire-request.json", "dispatch-intent.json", "response.txt", "response-metadata.json",
                         "execution.json", "handoff.json", "failure.json", "accepted.json"})
CAPTURE_FILES = frozenset({"intent.json", "wire-request.json", "dispatch-intent.json", "response.txt", "execution.json", "handoff.json"})
# Default-deny judge failure policy: only these continue to the next batch (subject to the breaker).
TRANSIENT_JUDGE_ERRORS = frozenset({"JudgeWatchdog", "CaptureRequiresInvestigation"})
NETWORK_ERRORS = frozenset({"APIConnectionError", "APITimeoutError", "ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout",
                            "PoolTimeout", "ReadError", "WriteError", "RemoteProtocolError", "TimeoutError", "ConnectionResetError",
                            "ConnectionRefusedError", "ConnectionAbortedError", "gaierror"})
SYSTEMIC_FLAGS = ("guard_refused", "tls_verification_failed", "storage_failed")
JudgeCall = Callable[[str, Path], None]  # Runs in the worker; writes response files exclusively or raises.
FailureOrigin = Literal["worker_handoff", "parent_watchdog", "parent_handoff", "parent_acceptance"]


class JudgeFailed(sl.Stopped):
    def __init__(self, details: Object, *, origin: FailureOrigin = "worker_handoff"):
        super().__init__(str(details.get("error_type")))
        self.details = details
        self.origin = origin


@dataclass(frozen=True)
class Source:
    position: int
    finding: int


def judge_text(request: Object) -> str:
    """Byte format of the calibrated delivery: two-space indented JSON plus a newline."""
    return json.dumps(request, indent=2, allow_nan=False) + "\n"


def claim_index(observations: list[sl.Observation]) -> dict[str, tuple[contract.Claim, tuple[Source, ...]]]:
    found: dict[str, tuple[contract.Claim, list[Source]]] = {}
    for row in observations:
        if row.state != "observed" or row.report is None:
            continue
        for number, finding in enumerate(row.report.findings):
            item = sc.claim(row.position.pair, row.position.repaired, finding.claim)
            found.setdefault(item.binding, (item, []))[1].append(Source(row.position.index, number))
    return {key: (item, tuple(sources)) for key, (item, sources) in found.items()}


def batches(claims: list[contract.Claim], size: int = sl.JUDGE_BATCH_CLAIMS) -> list[tuple[contract.Claim, ...]]:
    """Two pools so that no batch contains both twins of a pair; content-hash order within pools."""
    pools: list[list[contract.Claim]] = [[], []]
    for item in sorted(claims, key=lambda c: c.binding):
        pools[(int(item.case.key[1:]) + int(item.repaired)) % 2].append(item)
    chunks = [[tuple(pool[i:i + size]) for i in range(0, len(pool), size)] for pool in pools]
    result: list[tuple[contract.Claim, ...]] = []
    for index in range(max(len(chunks[0]), len(chunks[1]))):
        result.extend(chunk[index] for chunk in chunks if index < len(chunk))
    sl.require(len(result) <= sl.MAX_JUDGE_POSTS, "judge_post_cap")
    return result


def queue_value(observations: list[sl.Observation]) -> tuple[list[tuple[contract.Claim, ...]], Object]:
    index = claim_index(observations)
    planned = batches([item for item, _ in index.values()])
    return planned, {"batch_size": sl.JUDGE_BATCH_CLAIMS, "claims": len(index), "batches": [[c.binding for c in b] for b in planned],
                     "request_ids": [contract.request(b)["request_id"] for b in planned]}


def prepare_queue(layout: sl.Layout, *, offline: bool = False) -> Object:
    with sl.lease(layout):
        _, observations = sl.readback(layout, offline=offline)
        planned, queue = queue_value(observations)
        terminal = sl.run_status(layout)["terminal_record"]
        sl.durable_directory(layout.judge)
        sl.save(layout.judge / "queue.json", {**queue, "terminal_record": terminal, "plan_sha256": checksum(layout.plan)})
        for number, batch in enumerate(planned):
            sl.save_bytes(layout.judge / f"request-{number:03d}.json", judge_text(contract.request(batch)).encode())
        return queue


def verify_queue(layout: sl.Layout, *, offline: bool = False) -> list[tuple[tuple[contract.Claim, ...], Object, str]]:
    _, observations = sl.readback(layout, offline=offline)
    planned, queue = queue_value(observations)
    saved = sl.load(layout.judge / "queue.json")
    sl.require(all(canonical(saved.get(k)) == canonical(v) for k, v in queue.items())
               and saved.get("plan_sha256") == checksum(layout.plan), "judge_queue_changed")
    result: list[tuple[tuple[contract.Claim, ...], Object, str]] = []
    for number, batch in enumerate(planned):
        request = contract.request(batch)
        text = judge_text(request)
        sl.require((layout.judge / f"request-{number:03d}.json").read_bytes() == text.encode(), "judge_request_changed")
        result.append((batch, request, text))
    expected = {"queue.json", "run", *(f"request-{n:03d}.json" for n in range(len(planned)))}
    sl.require({p.name for p in layout.judge.iterdir()} <= expected, "unexpected_judge_artifact")
    return result


def judge_worker(call: JudgeCall, text: str, folder: Path, parent_pid: int) -> None:
    try:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        prctl = ctypes.CDLL(None, use_errno=True).prctl
        if prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
            os._exit(71)
        call(text, folder)
        result: Object = {"status": "captured", "response_sha256": checksum(folder / "response.txt")}
    except BaseException as exc:  # noqa: BLE001 - sanitized across the process boundary
        result = {"status": "failed", **(exc.details if isinstance(exc, JudgeFailed) else sl.failure_details(exc))}
    try:
        sl.save(folder / "handoff.json", result)
    except BaseException:  # noqa: BLE001
        os._exit(72)


def dispatch(call: JudgeCall, text: str, folder: Path) -> Object:
    process = multiprocessing.get_context("fork").Process(target=judge_worker, args=(call, text, folder, os.getpid()))
    try:
        process.start()
        process.join(JUDGE_WATCHDOG_SECONDS)
        if process.is_alive():
            raise JudgeFailed({"error_type": "JudgeWatchdog", "dispatched": (folder / "dispatch-intent.json").exists()}, origin="parent_watchdog")
        if process.exitcode != 0 or not (folder / "handoff.json").is_file():
            raise JudgeFailed({"error_type": "WorkerHandoffFailure", "dispatched": (folder / "dispatch-intent.json").exists()}, origin="parent_handoff")
        handoff = sl.load(folder / "handoff.json")
        if handoff.get("status") != "captured":
            raise JudgeFailed({**handoff, "dispatched": (folder / "dispatch-intent.json").exists()})
        return handoff
    finally:
        if process.pid is not None:
            if process.is_alive():
                process.kill()
            process.join()
        process.close()


def network_link(row: JSON) -> bool:
    if not isinstance(row, dict):
        return False
    kind, code = row.get("type"), row.get("errno")
    return kind in NETWORK_ERRORS or (kind == "OSError" and code in sl.TRANSIENT_ERRNOS)


def judge_systemic(details: Object) -> bool:
    """Default-deny: everything except an explicit transient allowlist stops the judge run.

    Guard refusal, TLS verification failure, and local storage failure stop it even when the SDK
    wraps them in a connection error. Any HTTP status outside the transient set (including redirects)
    stops it. Identity, tier, acceptance, credential, and handoff failures are not on the allowlist.
    """
    if any(details.get(flag) is True for flag in SYSTEMIC_FLAGS):
        return True
    status = details.get("http_status")
    if status is not None:
        return not (type(status) is int and status in sl.TRANSIENT_HTTP)
    kind = details.get("error_type")
    if kind in TRANSIENT_JUDGE_ERRORS:
        return False
    chain = details.get("cause_chain")
    return not (kind in NETWORK_ERRORS and isinstance(chain, list) and all(network_link(row) for row in chain))


def wire_user_text(body: Object) -> str | None:
    items = body.get("input")
    if not isinstance(items, list):
        return None
    users = [cast(Object, item) for item in items if isinstance(item, dict) and item.get("role") == "user"]
    if len(users) != 1 or not isinstance(content := users[0].get("content"), list):
        return None
    parts = [cast(Object, part) for part in content if isinstance(part, dict)]
    return "".join(str(part.get("text")) for part in parts if part.get("type") == "input_text")


def capture_record(layout: sl.Layout, folder: Path, claims: int, request: Object, text: str) -> Object:
    """Exact bindings of an eligible capture. Raises ``Stopped`` with a fixed reason on any deviation."""
    names = sl.entries(folder, BATCH_FILES, "unexpected_judge_artifact")
    sl.require("failure.json" not in names and CAPTURE_FILES <= names, "judge_capture_incomplete")
    intent = sl.committed_record(folder / "intent.json")
    handoff = sl.committed_record(folder / "handoff.json")
    execution = sl.committed_record(folder / "execution.json")
    dispatched = sl.committed_record(folder / "dispatch-intent.json")
    wire_bytes = (folder / "wire-request.json").read_bytes()
    try:
        wire = sr.obj(sr.strict_json(wire_bytes))
    except sr.Invalid:
        raise sl.Stopped("judge_wire_request_unreadable") from None
    response = checksum(folder / "response.txt")
    sl.require(intent.get("request_id") == request["request_id"] and intent.get("claims") == claims
               and intent.get("text_sha256") == digest(text) and intent.get("plan_sha256") == checksum(layout.plan), "judge_intent_binding")
    sl.require(handoff == {"status": "captured", "response_sha256": response}, "judge_handoff_binding")
    sl.require(dispatched.get("method") == "POST" and dispatched.get("url") == JUDGE_URL and dispatched.get("maximum_posts") == 1
               and dispatched.get("wire_request_sha256") == hashlib.sha256(wire_bytes).hexdigest(), "judge_dispatch_binding")
    reasoning = wire.get("reasoning")
    sl.require(wire.get("model") == JUDGE_WIRE_MODEL and isinstance(reasoning, dict)
               and cast(Object, reasoning).get("effort") == JUDGE_REASONING_EFFORT and wire.get("stream") is True
               and wire.get("store") is False and not wire.get("tools") and wire.get("service_tier") in (None, "default")
               and wire_user_text(wire) == text, "judge_wire_binding")
    sl.require(execution.get("status") == "captured" and execution.get("requested_model") == JUDGE_REQUESTED_MODEL
               and execution.get("wire_model") == JUDGE_WIRE_MODEL and execution.get("wire_reasoning_effort") == JUDGE_REASONING_EFFORT
               and execution.get("completion_posts") == 1 and execution.get("blocked_extra_attempts") == 0
               and execution.get("response_sha256") == response, "judge_execution_binding")
    sl.require(execution.get("observed_response_model") == JUDGE_WIRE_MODEL, "judge_identity")
    sl.require(execution.get("native_service_tier") == JUDGE_SERVICE_TIER, "judge_service_tier")
    record: Object = {name.replace(".", "_").replace("-", "_") + "_sha256": checksum(folder / name) for name in sorted(CAPTURE_FILES)}
    record["plan_sha256"] = checksum(layout.plan)
    return record


def accept(layout: sl.Layout, folder: Path, claims: int, request: Object, text: str) -> None:
    """Parent commit after a successful worker exit: validate, then publish ``accepted.json``."""
    try:
        record = capture_record(layout, folder, claims, request, text)
    except sl.Stopped as error:
        raise JudgeFailed({"error_type": "JudgeAcceptanceFailure", "reason": str(error)}, origin="parent_acceptance") from None
    sl.save(folder / "accepted.json", {"utc": utc(), "accepted_after_worker_exit": True, **record})


def recheck(layout: sl.Layout, plan: Object, queue_sha256: str, number: int, text: str, *, offline: bool) -> None:
    """Before every judge dispatch: plan/lock, bound sources, controls, queue, and request bytes.

    Every ``JUDGE_DEEP_VERIFY_EVERY`` batches (and before the first batch and the end record) the full
    ``verify`` also rehashes the protected historical trees and rechecks authority and budget.
    """
    if number and number % JUDGE_DEEP_VERIFY_EVERY == 0:
        sl.verify(layout, offline=offline)
    sl.verify_light(layout, plan)
    sl.require(checksum(layout.judge / "queue.json") == queue_sha256, "judge_queue_changed")
    sl.require((layout.judge / f"request-{number:03d}.json").read_bytes() == text.encode(), "judge_request_changed")


def execute_judging(layout: sl.Layout, call: JudgeCall, harness: Object, *, offline: bool = False,
                    pause: Callable[[float], None] = time.sleep) -> None:
    if offline:
        sl.offline_namespace()
    with sl.lease(layout):
        plan = sl.verify(layout, offline=offline)
        planned = verify_queue(layout, offline=offline)
        run = layout.judge / "run"
        sl.require(not run.exists(), "one_shot_judge_restart_refused")
        sl.durable_directory(run)
        queue_sha256 = checksum(layout.judge / "queue.json")
        sl.save(run / "start.json", {"utc": utc(), "plan_sha256": checksum(layout.plan), "queue_sha256": queue_sha256,
                                     "batches": len(planned), "harness": harness, "offline_fixture": offline,
                                     "deep_verify_every_batches": JUDGE_DEEP_VERIFY_EVERY})
        consecutive = failures = 0
        started = time.monotonic()
        try:
            for number, (batch, request, text) in enumerate(planned):
                recheck(layout, plan, queue_sha256, number, text, offline=offline)
                folder = run / f"batch-{number:03d}"
                sl.durable_directory(folder)
                sl.save(folder / "intent.json", {"utc": utc(), "request_id": request["request_id"], "claims": len(batch),
                                                 "text_sha256": digest(text), "plan_sha256": checksum(layout.plan)})
                operation = time.monotonic()
                try:
                    try:
                        dispatch(call, text, folder)
                    finally:
                        # A failed transport must not skip the integrity gate before continuation.
                        recheck(layout, plan, queue_sha256, number, text, offline=offline)
                    accept(layout, folder, len(batch), request, text)
                except JudgeFailed as error:
                    sl.save(folder / "failure.json", {"utc": utc(), **error.details, "elapsed_seconds": time.monotonic() - operation,
                                                      "resend_authorized": False, "failure_origin": error.origin})
                    failures += 1
                    consecutive += 1
                    sl.require(not judge_systemic(error.details), "judge_systemic_failure")
                    sl.require(consecutive < MAX_CONSECUTIVE_JUDGE_FAILURES, "judge_failure_breaker")
                    pause(sl.FAILURE_PAUSE_SECONDS)
                    continue
                consecutive = 0
            sl.verify(layout, offline=offline)
            sl.require(checksum(layout.judge / "queue.json") == queue_sha256, "judge_queue_changed")
            sl.require(all((layout.judge / f"request-{number:03d}.json").read_bytes() == text.encode()
                           for number, (_, _, text) in enumerate(planned)), "judge_request_changed")
            sl.save(run / "end.json", {"utc": utc(), "batches": len(planned), "failed_batches": failures,
                                       "elapsed_seconds": time.monotonic() - started})
        except BaseException as exc:
            details = sl.failure_details(exc)
            sl.best_effort(lambda: sl.save(run / "stop.json", {"utc": utc(), **details, "failed_batches": failures,
                                                               "elapsed_seconds": time.monotonic() - started,
                                                               "restart_authorized": False}))
            raise


def assessments(layout: sl.Layout, *, offline: bool = False) -> tuple[dict[str, contract.Assessment], Object]:
    """Bind each planned claim to its raw judgment, or to an explicit missing measurement.

    Only parent-accepted batches are scored, and their bindings are recomputed exactly. Continuation
    requires an acceptance or a committed eligible transient failure below the breaker. Interrupted
    prefixes remain missing, but later work or normal completion after one is inconsistent evidence.
    """
    planned = verify_queue(layout, offline=offline)
    run = layout.judge / "run"
    terminal: set[str] = set()
    if run.exists():
        folders = frozenset(f"batch-{n:03d}" for n in range(len(planned)))
        names = sl.entries(run, sl.RUN_FILES, "unexpected_judge_artifact", directories=folders)
        terminal = names & {"end.json", "stop.json"}
        if "start.json" in names:
            start = sl.committed_record(run / "start.json")
            sl.require(start.get("plan_sha256") == checksum(layout.plan) and start.get("queue_sha256") == checksum(layout.judge / "queue.json")
                       and start.get("batches") == len(planned) and start.get("offline_fixture") is offline, "judge_start_binding")
        else:
            sl.require({p.name for p in run.iterdir()} <= {"start.json", sl.partial(run / "start.json").name},
                       "judge_run_without_start")
    result: dict[str, contract.Assessment] = {}
    captured = 0
    failures = consecutive = 0
    prefix = True
    usage: list[JSON] = []
    for number, (batch, request, text) in enumerate(planned):
        folder = run / f"batch-{number:03d}"
        accepted = False
        if folder.exists():
            sl.require(prefix, "non_prefix_judge_execution")
            names = sl.entries(folder, BATCH_FILES, "unexpected_judge_artifact")
            if "accepted.json" in names:
                try:
                    record = capture_record(layout, folder, len(batch), request, text)
                    saved = sl.committed_record(folder / "accepted.json")
                except sl.Stopped:
                    raise sl.Stopped("judge_capture_changed") from None
                sl.require(saved.get("accepted_after_worker_exit") is True and all(saved.get(k) == v for k, v in record.items()),
                           "judge_capture_changed")
                accepted = True
                consecutive = 0
            else:
                prefix = False
                if "failure.json" in names:
                    failure = sl.committed_record(folder / "failure.json")
                    sl.require("intent.json" in names and failure.get("resend_authorized") is False
                               and sl.nonempty(failure, "error_type"), "judge_failure_binding")
                    intent = sl.committed_record(folder / "intent.json")
                    sl.require(intent.get("request_id") == request["request_id"] and intent.get("claims") == len(batch)
                               and intent.get("text_sha256") == digest(text) and intent.get("plan_sha256") == checksum(layout.plan),
                               "judge_intent_binding")
                    handoff = sl.committed_record(folder / "handoff.json") if "handoff.json" in names else None
                    origin = failure.get("failure_origin")
                    if origin == "worker_handoff":
                        sl.require(handoff is not None and handoff.get("status") == "failed"
                                   and all(failure.get(k) == v for k, v in handoff.items()), "judge_failure_binding")
                    else:
                        # The parent may time out or lose the worker after it publishes a handoff.
                        # Validate the parent's own decision, never credit the unconsumed capture.
                        fields = {"utc", "error_type", "elapsed_seconds", "resend_authorized", "failure_origin"}
                        if origin in ("parent_watchdog", "parent_handoff"):
                            expected = "JudgeWatchdog" if origin == "parent_watchdog" else "WorkerHandoffFailure"
                            sl.require(set(failure) == fields | {"dispatched"} and failure.get("error_type") == expected
                                       and type(failure.get("dispatched")) is bool, "judge_failure_binding")
                        elif origin == "parent_acceptance":
                            sl.require(set(failure) == fields | {"reason"} and failure.get("error_type") == "JudgeAcceptanceFailure"
                                       and sl.nonempty(failure, "reason"), "judge_failure_binding")
                        else:
                            raise sl.Stopped("judge_failure_binding")
                    failures += 1
                    consecutive += 1
                    prefix = not judge_systemic(failure) and consecutive < MAX_CONSECUTIVE_JUDGE_FAILURES
        else:
            prefix = False
        if accepted:
            captured += 1
            usage.append(sl.load(folder / "execution.json").get("native_usage"))
            for row in contract.assess(batch, (folder / "response.txt").read_text(encoding="utf-8"), request):
                result[row.binding] = row
        else:
            note = "judge_batch_not_accepted" if folder.exists() else "judge_call_absent"
            for item in batch:
                result[item.binding] = contract.Assessment(item.binding, contract.Outcome.MISSING, note)
    if "end.json" in terminal:
        end = sl.committed_record(run / "end.json")
        sl.require(prefix, "judge_end_after_incomplete_or_stopped_batch")
        sl.require(end.get("batches") == len(planned) and end.get("failed_batches") == failures, "judge_end_binding")
    if "stop.json" in terminal:
        stop = sl.committed_record(run / "stop.json")
        sl.require(stop.get("restart_authorized") is False and sl.nonempty(stop, "error_type"), "judge_stop_binding")
    return result, {"planned_batches": len(planned), "captured_batches": captured, "native_usage": usage}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("queue", "verify-queue"))
    args = parser.parse_args()
    if args.command == "queue":
        print(canonical(prepare_queue(sl.DEFAULT_LAYOUT)))
    else:
        print(canonical({"batches": len(verify_queue(sl.DEFAULT_LAYOUT)), "verified": True}))


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001
        print(canonical(sl.failure_details(error)), file=sys.stderr)
        raise SystemExit(1) from None
