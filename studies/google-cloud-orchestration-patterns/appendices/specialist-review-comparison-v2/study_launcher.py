"""One-shot launcher for the fresh 384-completion comparison. Authority and review are inputs.

Ownership and invariants:
- ``execution/`` is created once by ``prepare`` and bound by an immutable plan and lock.
- ``execution/run/`` is created once by ``execute``; any existing run directory refuses a restart.
- Each operation folder is exclusive. A worker writes ``dispatch.json`` exclusively immediately
  before its single physical request, so a folder can never send twice. Nothing is resent.
- The whole USD 3.84 batch hold is recorded before the first catalog GET and is never released.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True
if (_here := __file__.rpartition("/")[0]) not in sys.path:
    sys.path.insert(0, _here)  # Isolated mode (-I) omits the script directory.

import argparse
import ctypes
import errno
import fcntl
import hashlib
import http.client
import multiprocessing
import os
import re
import signal
import socket
import ssl
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO, Literal, Protocol, cast

import study_cases as sc
import study_packets as sp
import study_reports as sr
from transport import JSON, Object, canonical, checksum, digest, utc

HERE = sc.HERE
PROTECTED = (sc.APPENDICES / "specialist-review", sc.JUDGE_CONTRACT)
CARRIED_RECORD = PROTECTED[0] / "supplements/measurement-validity/revised-launcher/execution/run/start.json"
CARRIED_RECORD_SHA256 = "91c4710b4ae9b6efb94a7c037a5fe1612f6b3d1f03d98e212659bd2f4bdb12be"
CARRIED_USD = Decimal("0.522418935")
CEILING_USD = Decimal("50.00")
COMPLETIONS = 384
BATCH_HOLD_USD = COMPLETIONS * sr.CALL_RESERVATION
API_HOST = "openrouter.ai"
API_PREFIX = "/api/v1"
COMPLETION_PATH = API_PREFIX + "/chat/completions"
CATALOG_PATHS = {model.key: API_PREFIX + "/models/" + model.alias + "/endpoints" for model in sp.MODELS}
COMPLETION_WATCHDOG_SECONDS = 180
CATALOG_WATCHDOG_SECONDS = 30
RUN_WALL_CAP_SECONDS = 14400
FAILURE_PAUSE_SECONDS = 15
MAX_CONSECUTIVE_FAILURES = 3
MAX_TOTAL_FAILURES = 8
DEEP_VERIFY_EVERY = 48
RESPONSE_BYTE_CAP = 262144
ERROR_BODY_CAP = 65536
JUDGE_BATCH_CLAIMS = 8
MAX_JUDGE_POSTS = (COMPLETIONS * 4 + JUDGE_BATCH_CLAIMS - 1) // JUDGE_BATCH_CLAIMS + 2
SOURCE_NAMES = ("study_references.py", "study_cases.py", "study_packets.py", "study_reports.py", "study_launcher.py",
                "study_judging.py", "study_judge_wire.py", "study_analysis.py", "test_study.py", "test_judge_wire.py",
                "pyrightconfig.json", "protocol.md")
TRANSIENT_HTTP = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529})
# Network-phase exception classes only. Local storage errors are wrapped as StorageFailure before
# classification, and a bare OSError is transient only with one of the network errno codes below.
TRANSIENT_ERRORS = frozenset({"RequestWatchdog", "TimeoutError", "ConnectionError", "ConnectionResetError",
                              "ConnectionRefusedError", "ConnectionAbortedError", "BrokenPipeError", "gaierror",
                              "RemoteDisconnected", "IncompleteRead", "BadStatusLine", "ResponseTooLarge",
                              "SSLEOFError", "SSLZeroReturnError"})
TRANSIENT_ERRNOS = frozenset({"ECONNRESET", "ECONNREFUSED", "ECONNABORTED", "ETIMEDOUT", "ENETUNREACH", "ENETDOWN",
                              "EHOSTUNREACH", "EHOSTDOWN", "EPIPE"})
ENVELOPE_FAILURES = frozenset({"invalid_json", "expected_object", "generation_id_missing"})
OPERATION_FILES = frozenset({"intent.json", "dispatch.json", "response.body", "handoff.json", "receipt.json",
                             "failure.json", "error.body"})
RUN_FILES = frozenset({"start.json", "end.json", "stop.json"})
DISPATCH_FIELDS = frozenset({"utc", "method", "host", "path", "wire_sha256"})
PARTIAL_SUFFIX = ".partial"


class Stopped(RuntimeError):
    """Safe, fixed reason code. Never carries provider bodies or credentials."""


class RequestFailed(Stopped):
    def __init__(self, details: Object):
        super().__init__(str(details.get("error_type")))
        self.details = details


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Stopped(reason)


def load(path: Path) -> Object:
    require(not path.is_symlink(), "symlink_refused")
    require(not partial(path).exists(), "record_publication_incomplete")
    publication_barrier(path.parent)
    return sr.obj(sr.strict_json(path.read_bytes()))


def committed_record(path: Path) -> Object:
    """A published record. Because publication is atomic, an unreadable one was altered, not torn."""
    try:
        return load(path)
    except Stopped:
        raise
    except (OSError, sr.Invalid):
        raise Stopped("committed_record_unreadable") from None


def errno_name(error: BaseException) -> str | None:
    code = getattr(error, "errno", None)
    return errno.errorcode.get(code) if type(code) is int else None


def best_effort(action: Callable[[], None]) -> None:
    """For records written while already stopping; the original error is re-raised by the caller."""
    try:
        action()
    except Exception:  # noqa: BLE001, S110 - the run is already stopping; never mask the original error
        pass


# Durable, exclusive, atomic persistence -------------------------------------------------------

def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def durable_directory(path: Path) -> None:
    path.mkdir(mode=0o700, exist_ok=False)
    sync_directory(path.parent)


def publication_barrier(folder: Path) -> None:
    """Persist the reader's marker-free namespace before returning any committed record.

    Writer cleanup may have been visible but unsynced when its final fsync failed. A read must
    establish durability itself, or raise without credit. This creates, removes, and repairs no files.
    """
    with storage("publication_read_sync"):
        sync_directory(folder)


def partial(path: Path) -> Path:
    return path.with_name("." + path.name + PARTIAL_SUFFIX)


def save_bytes(path: Path, data: bytes) -> None:
    """Exclusive atomic publication.

    Bytes are synced under a hidden partial name, then hard-linked to the final name. The partial
    marker remains until that link is directory-synced. Its removal is also synced before returning.
    A final name with its partial marker is uncommitted. The commit point is a successful directory
    sync after marker removal, performed here or by a reader's publication barrier. A failed cleanup
    sync stops execution; visibility alone never proves durable acceptance.
    """
    temporary = partial(path)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.link(temporary, path)
    sync_directory(path.parent)
    os.unlink(temporary)
    sync_directory(path.parent)


def save(path: Path, value: object) -> None:
    save_bytes(path, (canonical(value) + "\n").encode())


def entries(folder: Path, allowed: frozenset[str], reason: str, *, directories: frozenset[str] = frozenset()) -> set[str]:
    """Durably visible records and allowed directories; partial records remain uncommitted."""
    published: set[str] = set()
    pending: set[str] = set()
    for path in folder.iterdir():
        name = path.name
        if name in directories:
            require(path.is_dir() and not path.is_symlink(), reason)
            published.add(name)
            continue
        require(path.is_file() and not path.is_symlink(), reason)
        if name.startswith(".") and name.endswith(PARTIAL_SUFFIX):
            target = name[1:-len(PARTIAL_SUFFIX)]
            require(target in allowed, reason)
            pending.add(target)
            if (folder / target).exists():
                require(path.samefile(folder / target), "publication_marker_changed")
        else:
            require(name in allowed, reason)
            published.add(name)
    committed = published - pending
    if committed:
        publication_barrier(folder)
    return committed


@dataclass(frozen=True)
class Layout:
    root: Path

    @property
    def plan(self) -> Path:
        return self.root / "plan.json"

    @property
    def lock(self) -> Path:
        return self.root / "lock.json"

    @property
    def lease(self) -> Path:
        return self.root / ".lease"

    @property
    def run(self) -> Path:
        return self.root / "run"

    @property
    def judge(self) -> Path:
        return self.root / "judge"


DEFAULT_LAYOUT = Layout(HERE / "execution")


# Bound apparatus and authority ------------------------------------------------------------------

def tree_digest(roots: tuple[Path, ...]) -> tuple[str, int]:
    """Every file, including any stray bytecode, so an accidental write is detected."""
    rows = {str(p.relative_to(sc.APPENDICES)): checksum(p) for root in roots for p in sorted(root.rglob("*")) if p.is_file()}
    return digest(rows), len(rows)


def historical_ids() -> list[str]:
    found: set[str] = set()
    for root in PROTECTED:
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in {".json", ".jsonl", ".md", ".txt", ".body"}:
                found.update(re.findall(r"\bgen-[0-9A-Za-z-]+", path.read_text(encoding="utf-8", errors="replace")))
    return sorted(found)


def carried_account() -> Decimal:
    require(checksum(CARRIED_RECORD) == CARRIED_RECORD_SHA256, "carried_record_changed")
    record = load(CARRIED_RECORD)
    require(record.get("cumulative_charged_or_reserved_usd") == str(CARRIED_USD), "carried_amount_changed")
    return CARRIED_USD


def scope_record() -> Object:
    return {"scope": "fresh-specialist-generalist-comparison-v2",
            "experimental_routes": [{"model": m.alias, "endpoint": m.endpoint, "catalog_version": m.catalog_version,
                                     "catalog_precision_claim": m.quantization_claim} for m in sp.MODELS],
            "maximum_completion_posts": COMPLETIONS, "maximum_catalog_gets": 2, "maximum_metadata_gets": 0,
            "per_completion_hold_usd": str(sr.CALL_RESERVATION), "batch_hold_usd": str(BATCH_HOLD_USD),
            "total_non_subscription_ceiling_usd": str(CEILING_USD),
            "completion_watchdog_seconds": COMPLETION_WATCHDOG_SECONDS, "catalog_watchdog_seconds": CATALOG_WATCHDOG_SECONDS,
            "run_wall_cap_seconds": RUN_WALL_CAP_SECONDS, "failure_pause_seconds": FAILURE_PAUSE_SECONDS,
            "max_consecutive_failures": MAX_CONSECUTIVE_FAILURES, "max_total_failures": MAX_TOTAL_FAILURES,
            "judge_route": {"requested_model": "gpt-6-astra-900k", "provider": "openai-codex", "expected_wire_model": "gpt-6-astra",
                            "reasoning_effort": "high", "billing": "subscription_included", "paid_fallback": False},
            "judge_batch_claims": JUDGE_BATCH_CLAIMS, "maximum_judge_posts": MAX_JUDGE_POSTS,
            "restart_authorized": False, "retries_authorized": False, "replacement_calls_authorized": False,
            "journal_settlement_authorized": False, "historical_regrading_authorized": False,
            "persistent_routing_changes_authorized": False}


def apparatus() -> Object:
    protected, files = tree_digest(PROTECTED)
    return {"sources": {name: checksum(HERE / name) for name in SOURCE_NAMES},
            "case_audit_sha256": digest(sc.audit()), "schedule_sha256": digest(sp.schedule_record()),
            # Historical generation IDs are derived from these bound bytes and stored in the plan.
            "protected_trees_sha256": protected, "protected_file_count": files,
            "carried_record_sha256": CARRIED_RECORD_SHA256}


def offline_namespace() -> None:
    require(all(name == "lo" for _, name in socket.if_nameindex()), "isolated_network_namespace_required")


def nonempty(record: Object, field: str) -> bool:
    value = record.get(field)
    return isinstance(value, str) and bool(value.strip())


def verify_authority(authorization: Object, review: Object, current: Object, extras: list[Object], *,
                     offline: bool, controls: Path | None) -> Decimal:
    if offline:
        offline_namespace()
    kind = "authored_offline_fixture" if offline else "operator_authorization"
    require(authorization.get("kind") == kind and authorization.get("execution_authorized") is True, "explicit_authority_required")
    require(canonical(authorization.get("scope")) == canonical(scope_record()), "authorization_scope_mismatch")
    require(authorization.get("apparatus_sha256") == digest(current), "authorization_apparatus_mismatch")
    require(authorization.get("review_sha256") == digest(review), "authorization_review_mismatch")
    require(authorization.get("additional_account_sha256") == digest(cast(JSON, extras)), "additional_account_mismatch")
    require(nonempty(authorization, "authority_record"), "authority_provenance_required")
    review_kind = "authored_offline_fixture" if offline else "independent_apparatus_review"
    require(review.get("kind") == review_kind and review.get("apparatus_sha256") == digest(current), "current_review_required")
    require(review.get("disposition") == "no_unresolved_blockers" and review.get("fresh_context") is True
            and review.get("implementing_agent") is False, "independent_review_incomplete")
    require(all(nonempty(review, f) for f in ("actual_model", "actual_provider", "record", "reviewer_context")), "review_provenance_required")
    if not offline:
        require(controls is not None and controls.is_file() and not controls.is_symlink(), "controls_receipt_required")
        assert controls is not None
        require(review.get("controls_sha256") == checksum(controls), "reviewed_controls_required")
        result = sr.obj(load(controls).get("result"))
        require(result.get("successful") is True and result.get("apparatus_sha256") == digest(current), "current_passing_controls_required")
    total = carried_account()
    for extra in extras:
        require(extra.get("kind") == "non_subscription_charge_or_hold" and nonempty(extra, "record"), "unrecognized_additional_account")
        total += sr.money(extra.get("charged_or_reserved_usd"))
    require(total + BATCH_HOLD_USD <= CEILING_USD, "workflow_budget_exhausted")
    return total


def authorization_template(review: Object, extras: list[Object]) -> Object:
    """Print-only helper. Authority is never inferred: the operator must set the flag and provenance."""
    return {"kind": "operator_authorization", "execution_authorized": False, "scope": scope_record(),
            "apparatus_sha256": digest(apparatus()), "review_sha256": digest(review),
            "additional_account_sha256": digest(cast(JSON, extras)), "authority_record": ""}


def prepare(layout: Layout, authorization: Object, review: Object, extras: list[Object], *, offline: bool = False,
            controls: Path | None = HERE / "controls-results.json") -> None:
    current = apparatus()
    carried = verify_authority(authorization, review, current, extras, offline=offline, controls=controls)
    require(not layout.root.exists(), "prepared_or_orphaned_state_refuses_replacement")
    durable_directory(layout.root)
    save_bytes(layout.lease, b"")
    save(layout.plan, {"scope": scope_record(), "apparatus": current, "authorization": authorization, "review": review,
                       "additional_account": cast(JSON, extras), "carried_charged_or_reserved_usd": str(carried),
                       "cumulative_with_batch_hold_usd": str(carried + BATCH_HOLD_USD),
                       "historical_ids": cast(JSON, historical_ids()), "schedule": sp.schedule_record(),
                       "offline_fixture": offline, "controls_record": None if controls is None else controls.name})
    save(layout.lock, {"plan_sha256": checksum(layout.plan), "utc": utc(), "independent_preregistration": False})


def verify_light(layout: Layout, plan: Object) -> None:
    """Before every request: plan, lock, every bound source file, and the reviewed controls receipt.

    The plan embeds the authorization and review, so an unchanged locked plan is unchanged authority.
    ``verify`` additionally rehashes the protected historical trees; callers run it periodically.
    """
    require(load(layout.lock).get("plan_sha256") == checksum(layout.plan), "plan_changed")
    sources = sr.obj(sr.obj(plan["apparatus"])["sources"])
    require(all(sources.get(name) == checksum(HERE / name) for name in SOURCE_NAMES), "bound_source_changed")
    record = plan.get("controls_record")
    if record is not None:
        require(checksum(HERE / str(record)) == sr.obj(plan["review"]).get("controls_sha256"), "controls_receipt_changed")


def verify(layout: Layout, *, offline: bool = False) -> Object:
    plan = load(layout.plan)
    require(load(layout.lock).get("plan_sha256") == checksum(layout.plan), "plan_changed")
    require(plan.get("offline_fixture") is offline, "fixture_live_boundary")
    current = apparatus()
    require(canonical(plan["apparatus"]) == canonical(current), "bound_source_or_history_changed")
    require(canonical(plan["schedule"]) == canonical(sp.schedule_record()), "schedule_changed")
    extras = plan.get("additional_account")
    require(isinstance(extras, list), "invalid_additional_account")
    record = plan.get("controls_record")
    controls = None if record is None else HERE / str(record)
    total = verify_authority(sr.obj(plan["authorization"]), sr.obj(plan["review"]), current,
                             [sr.obj(row) for row in cast(list[JSON], extras)], offline=offline, controls=controls)
    require(str(total) == plan["carried_charged_or_reserved_usd"], "carried_account_changed")
    require(isinstance(plan.get("historical_ids"), list) and len(cast(list[JSON], plan["historical_ids"])) > 0, "historical_ids_missing")
    return plan


@contextmanager
def lease(layout: Layout) -> Generator[None, None, None]:
    """Exclusive non-blocking lease over the prepared state; never shared with historical runners."""
    with layout.lease.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stopped("concurrent_execution_refused") from None
        previous = signal.getsignal(signal.SIGTERM)

        def stop(_signum: int, _frame: object) -> None:
            raise Stopped("operator_stop")

        signal.signal(signal.SIGTERM, stop)
        try:
            yield
        finally:
            signal.signal(signal.SIGTERM, previous)
            fcntl.flock(handle, fcntl.LOCK_UN)


# The wire boundary ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Wire:
    method: Literal["GET", "POST"]
    path: str
    body: bytes | None
    timeout: float

    def sha256(self) -> str:
        return hashlib.sha256(canonical([self.method, API_HOST, self.path]).encode() + b"\n" + (self.body or b"")).hexdigest()


@dataclass(frozen=True)
class WireStatus:
    status: int
    retry_after: str | None = None
    error_body: bytes = b""


class Sink(Protocol):
    def write(self, data: bytes, /) -> int: ...

    def flush(self) -> None: ...


Transport = Callable[[Wire, Sink], WireStatus]


class ResponseTooLarge(OSError):
    pass


class StorageFailure(Exception):
    """A local persistence or durability failure. Always systemic: never treated as a network error."""

    def __init__(self, phase: str, error: BaseException):
        super().__init__(phase)
        self.details: Object = {"error_type": "StorageFailure", "phase": phase, "storage_error": type(error).__name__,
                                "errno": errno_name(error)}


@contextmanager
def storage(phase: str) -> Generator[None]:
    try:
        yield
    except StorageFailure:
        raise
    except Exception as error:  # noqa: BLE001 - classified by phase; never carries the message text
        raise StorageFailure(phase, error) from None


class GuardedSink:
    """The response file as seen by a transport. A local write failure is recorded so that it is
    classified as storage, even when it surfaces through the transport's own exception handling."""

    def __init__(self, stream: BinaryIO):
        self.stream = stream
        self.failure: BaseException | None = None

    def write(self, data: bytes, /) -> int:
        try:
            return self.stream.write(data)
        except BaseException as error:
            self.failure = self.failure or error
            raise

    def flush(self) -> None:
        try:
            self.stream.flush()
        except BaseException as error:
            self.failure = self.failure or error
            raise


def allowed(wire: Wire) -> bool:
    if wire.method == "GET":
        return wire.path in CATALOG_PATHS.values() and wire.body is None
    return wire.path == COMPLETION_PATH and wire.body is not None


def https(wire: Wire, sink: Sink) -> WireStatus:
    """Exactly one HTTP exchange on a fresh TLS connection. No proxy, redirect, retry, or compression."""
    if not allowed(wire):
        raise Stopped("unapproved_route")
    headers = {"Accept": "application/json", "Accept-Encoding": "identity", "Connection": "close"}
    if wire.method == "POST":
        key = os.environ.get("OPENROUTER_API_KEY", "")
        if not key.strip():
            raise Stopped("managed_credential_absent")
        headers.update({"Content-Type": "application/json", "Authorization": "Bearer " + key})
    connection = http.client.HTTPSConnection(API_HOST, 443, timeout=wire.timeout, context=ssl.create_default_context())
    try:
        connection.request(wire.method, wire.path, body=wire.body, headers=headers)
        response = connection.getresponse()
        if response.getheader("Content-Encoding") not in (None, "identity"):
            raise Stopped("unexpected_content_encoding")
        if response.status != 200:
            return WireStatus(response.status, response.getheader("Retry-After"), response.read(ERROR_BODY_CAP))
        copy_bounded(response.read, sink)
        return WireStatus(200)
    finally:
        connection.close()


def copy_bounded(read: Callable[[int], bytes], sink: Sink) -> None:
    """Stream a 200 body to durable storage; bytes read before an overflow stay preserved."""
    total = 0
    while chunk := read(65536):
        allowed_bytes = max(0, RESPONSE_BYTE_CAP - total)
        sink.write(chunk[:allowed_bytes])
        sink.flush()
        total += len(chunk)
        if total > RESPONSE_BYTE_CAP:
            raise ResponseTooLarge("response_byte_cap")


def failure_details(exc: BaseException) -> Object:
    if isinstance(exc, RequestFailed):
        return exc.details
    result: Object = {"error_type": type(exc).__name__}
    if isinstance(exc, (Stopped, sr.Invalid)):
        result["reason"] = str(exc)
    return result


def network_failure(error: BaseException) -> Object:
    """Classification fields for an exception raised by the transport itself (never local storage)."""
    if isinstance(error, (Stopped, sr.Invalid)):
        return failure_details(error)
    return {"error_type": type(error).__name__, "errno": errno_name(error)}


def worker(transport: Transport, wire: Wire, allowed_sha256: str, folder: Path, parent_pid: int) -> None:
    """One physical request. Persistence steps and the network exchange are classified separately."""
    try:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        prctl = ctypes.CDLL(None, use_errno=True).prctl
        if prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
            os._exit(71)
        if wire.sha256() != allowed_sha256 or not allowed(wire):
            raise Stopped("wire_guard_refused")
        with storage("dispatch_token"):
            # The exclusive token is the physical one-request guard: a second dispatch for this folder fails here.
            save(folder / "dispatch.json", {"utc": utc(), "method": wire.method, "host": API_HOST, "path": wire.path,
                                            "wire_sha256": allowed_sha256})
        with storage("response_open"):
            descriptor = os.open(folder / "response.body", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            stream = os.fdopen(descriptor, "wb")
        result: Object | None = None
        status = WireStatus(0)
        with stream:
            sink = GuardedSink(stream)
            try:
                status = transport(wire, sink)
            except Exception as error:  # noqa: BLE001 - sanitized across the process boundary
                if sink.failure is None:
                    result = {"status": "failed", **network_failure(error)}
            if sink.failure is not None:
                raise StorageFailure("response_write", sink.failure)
            with storage("response_sync"):  # Partial bytes from a failed exchange are preserved too.
                stream.flush()
                os.fsync(stream.fileno())
        with storage("response_sync"):
            sync_directory(folder)
        if result is None and status.status != 200:
            key = os.environ.get("OPENROUTER_API_KEY", "").strip().encode()
            redacted = bool(key) and key in status.error_body
            if not redacted:
                with storage("error_body"):
                    save_bytes(folder / "error.body", status.error_body)
            result = {"status": "failed", "error_type": "HTTPStatus", "http_status": status.status,
                      "retry_after": status.retry_after, "error_body_saved": not redacted,
                      "error_body_sha256": hashlib.sha256(status.error_body).hexdigest()}
        elif result is None:
            with storage("capture_digest"):
                result = {"status": "saved", "sha256": checksum(folder / "response.body"),
                          "bytes": (folder / "response.body").stat().st_size}
    except StorageFailure as exc:
        result = {"status": "failed", **exc.details}
    except BaseException as exc:  # noqa: BLE001 - sanitized across the process boundary
        result = {"status": "failed", **failure_details(exc)}
    try:
        save(folder / "handoff.json", result)
    except BaseException:  # noqa: BLE001 - fail closed without printing exception text
        os._exit(72)


def request(transport: Transport, wire: Wire, allowed_sha256: str, folder: Path) -> bytes:
    require(not any((folder / name).exists() or partial(folder / name).exists() for name in ("dispatch.json", "response.body", "handoff.json")),
            "existing_operation_artifact")
    process = multiprocessing.get_context("fork").Process(target=worker, args=(transport, wire, allowed_sha256, folder, os.getpid()))
    try:
        process.start()
        process.join(wire.timeout)
        if process.is_alive():
            raise RequestFailed({"error_type": "RequestWatchdog", "dispatched": (folder / "dispatch.json").exists()})
        if process.exitcode != 0 or not (folder / "handoff.json").is_file():
            raise RequestFailed({"error_type": "WorkerHandoffFailure", "dispatched": (folder / "dispatch.json").exists()})
        handoff = load(folder / "handoff.json")
        if handoff.get("status") != "saved":
            raise RequestFailed({**handoff, "dispatched": (folder / "dispatch.json").exists()})
        data = (folder / "response.body").read_bytes()
        require(handoff.get("sha256") == hashlib.sha256(data).hexdigest(), "response_capture_changed")
        return data
    finally:
        if process.pid is not None:
            if process.is_alive():
                process.kill()
            process.join()
        process.close()


def systemic(details: Object) -> bool:
    """Default-deny: only the explicit network allowlist continues. Route, credential, budget, guard,
    TLS-verification, and storage failures stop the run."""
    kind = details.get("error_type")
    if kind == "HTTPStatus":
        status = details.get("http_status")
        return not (type(status) is int and status in TRANSIENT_HTTP)
    if kind == "OSError":
        return details.get("errno") not in TRANSIENT_ERRNOS
    return kind not in TRANSIENT_ERRORS


# Execution -------------------------------------------------------------------------------------

def catalog_operation(layout: Layout, transport: Transport, model: sp.Model) -> None:
    folder = layout.run / ("catalog-" + model.key)
    durable_directory(folder)
    wire = Wire("GET", CATALOG_PATHS[model.key], None, CATALOG_WATCHDOG_SECONDS)
    save(folder / "intent.json", {"utc": utc(), "method": "GET", "path": wire.path, "wire_sha256": wire.sha256(),
                                  "plan_sha256": checksum(layout.plan)})
    started = time.monotonic()
    try:
        data = request(transport, wire, wire.sha256(), folder)
        checked = sr.endpoint(model, sr.obj(sr.strict_json(data)))
    except (Stopped, sr.Invalid) as error:
        save(folder / "failure.json", {"utc": utc(), **failure_details(error), "elapsed_seconds": time.monotonic() - started})
        raise Stopped("catalog_preflight_failed") from None
    save(folder / "receipt.json", {"utc": utc(), **checked, "elapsed_seconds": time.monotonic() - started, **acceptance(folder)})


def acceptance(folder: Path) -> Object:
    """The parent's commit record: binds the intent, the dispatch token, the worker handoff, and the bytes."""
    return {"response_sha256": checksum(folder / "response.body"), "intent_sha256": checksum(folder / "intent.json"),
            "dispatch_sha256": checksum(folder / "dispatch.json"), "handoff_sha256": checksum(folder / "handoff.json")}


def execute(layout: Layout, transport: Transport | None = None, *, offline: bool = False,
            pause: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> None:
    """Run the fixed schedule once. ``clock`` measures only the run wall cap (injectable for tests)."""
    if offline:
        offline_namespace()
        require(transport is not None, "offline_transport_required")
    else:
        require(transport is None, "live_transport_not_replaceable")
        require(bool(os.environ.get("OPENROUTER_API_KEY", "").strip()), "managed_credential_absent")
    send = transport or https
    with lease(layout):
        plan = verify(layout, offline=offline)
        require(not layout.run.exists(), "one_shot_restart_refused")
        durable_directory(layout.run)
        carried = Decimal(str(plan["carried_charged_or_reserved_usd"]))
        save(layout.run / "start.json", {"utc": utc(), "plan_sha256": checksum(layout.plan), "carried_usd": str(carried),
                                         "retained_batch_hold_usd": str(BATCH_HOLD_USD),
                                         "cumulative_charged_or_reserved_usd": str(carried + BATCH_HOLD_USD),
                                         "hold_policy": "retain_entire_batch_even_if_unattempted", "offline_fixture": offline})
        started = clock()
        failures = consecutive = 0
        active: Path | None = None
        try:
            for model in sp.MODELS:
                catalog_operation(layout, send, model)
            seen = set(cast(list[str], plan["historical_ids"]))
            for position in sp.schedule():
                active = None
                if position.index % DEEP_VERIFY_EVERY == 0:
                    verify(layout, offline=offline)  # Also rehashes the protected historical trees.
                verify_light(layout, plan)
                elapsed = clock() - started
                require(elapsed + COMPLETION_WATCHDOG_SECONDS <= RUN_WALL_CAP_SECONDS, "run_wall_cap_reached")
                body = sp.body_bytes(sp.position_payload(position))
                require(hashlib.sha256(body).hexdigest() == position.body_sha256, "body_changed")
                wire = Wire("POST", COMPLETION_PATH, body, COMPLETION_WATCHDOG_SECONDS)
                active = layout.run / f"pos-{position.index:03d}"
                durable_directory(active)
                save(active / "intent.json", {"utc": utc(), "position": position.record(), "wire_sha256": wire.sha256(),
                                              "allocated_from_batch_hold_usd": str(sr.CALL_RESERVATION),
                                              "plan_sha256": checksum(layout.plan)})
                operation_started = time.monotonic()
                try:
                    data = request(send, wire, wire.sha256(), active)
                    raw = sr.obj(sr.strict_json(data))
                    found = sr.identity(sp.MODEL_BY_KEY[position.model], raw, frozenset(seen))
                except sr.Invalid as error:
                    if str(error) not in ENVELOPE_FAILURES:
                        raise Stopped("identity_or_control_violation:" + str(error)) from None
                    details: Object = {"error_type": "UnattributedResponse", "reason": str(error)}
                except RequestFailed as error:
                    details = error.details
                    if systemic(details):
                        raise
                else:
                    seen.add(found.generation_id)
                    parsed = sr.report(raw)
                    save(active / "receipt.json", {"utc": utc(), "identity": found.record(), "report": parsed.record(),
                                                   "elapsed_seconds": time.monotonic() - operation_started, **acceptance(active),
                                                   "accounting": "hold_retained_inline_cost_not_invoice"})
                    consecutive = 0
                    continue
                save(active / "failure.json", {"utc": utc(), **details, "elapsed_seconds": time.monotonic() - operation_started,
                                               "resend_authorized": False, "hold_retained_usd": str(sr.CALL_RESERVATION)})
                active = None
                failures += 1
                consecutive += 1
                require(consecutive < MAX_CONSECUTIVE_FAILURES and failures < MAX_TOTAL_FAILURES, "failure_breaker")
                pause(FAILURE_PAUSE_SECONDS)
            active = None
            verify(layout, offline=offline)
            save(layout.run / "end.json", {"utc": utc(), "plan_sha256": checksum(layout.plan), "positions": COMPLETIONS,
                                           "failed_operations": failures, "elapsed_seconds": clock() - started,
                                           "batch_hold_retained_usd": str(BATCH_HOLD_USD)})
        except BaseException as exc:
            # Stop records are best effort: storage may be the failure. The run directory and start
            # record already refuse a restart, and replay treats any unrecorded operation as missing.
            details = failure_details(exc)
            folder = active
            if folder is not None and not (folder / "failure.json").exists() and not (folder / "receipt.json").exists():
                best_effort(lambda: save(folder / "failure.json", {"utc": utc(), **details, "resend_authorized": False,
                                                                   "hold_retained_usd": str(sr.CALL_RESERVATION)}))
            best_effort(lambda: save(layout.run / "stop.json", {"utc": utc(), **details, "elapsed_seconds": clock() - started,
                                                                "failed_operations": failures,
                                                                "batch_hold_retained_usd": str(BATCH_HOLD_USD),
                                                                "restart_authorized": False}))
            raise


# Replay (directory-sync barriers, no record edits) ------------------------------------------------

@dataclass(frozen=True)
class Observation:
    position: sp.Position
    state: Literal["observed", "invalid_report", "missing"]
    missing_reason: str | None
    report: sr.Report | None
    identity: sr.Identity | None
    elapsed_seconds: float | None


@dataclass(frozen=True)
class Operation:
    """Replay classification of one operation folder. ``reason`` is None only for a committed receipt."""
    reason: str | None
    receipt: Object | None
    failure: Object | None


def read_operation(folder: Path, layout: Layout, wire: Wire, position: Object | None = None) -> Operation:
    """Classify one operation from its published records.

    The parent publishes intent, the worker publishes the dispatch token and handoff, and the parent
    commits a receipt or failure record. Each legitimate crash window therefore leaves a recognizable
    prefix of published records (plus possibly an unpublished partial), which is missing data. Altered,
    inconsistent, or unreadable published records stop replay instead.
    """
    names = entries(folder, OPERATION_FILES, "unexpected_operation_artifact")
    failure = committed_record(folder / "failure.json") if "failure.json" in names else None
    if "intent.json" not in names:
        require(names <= {"failure.json"}, "operation_without_intent")
        return Operation("failed_before_intent" if failure is not None else "interrupted_before_intent", None, failure)
    intent = committed_record(folder / "intent.json")
    require(intent.get("plan_sha256") == checksum(layout.plan) and intent.get("wire_sha256") == wire.sha256()
            and (position is None or canonical(intent.get("position")) == canonical(position)), "intent_binding")
    if "dispatch.json" not in names:
        require(names <= {"intent.json", "failure.json", "handoff.json"}, "capture_without_dispatch")
        if "handoff.json" in names:
            require(committed_record(folder / "handoff.json").get("status") == "failed", "capture_without_dispatch")
        return Operation("failed_operation" if failure is not None else "interrupted_before_dispatch", None, failure)
    dispatch = committed_record(folder / "dispatch.json")
    require(frozenset(dispatch) == DISPATCH_FIELDS and dispatch.get("method") == wire.method and dispatch.get("host") == API_HOST
            and dispatch.get("path") == wire.path and dispatch.get("wire_sha256") == wire.sha256(), "dispatch_binding")
    handoff = committed_record(folder / "handoff.json") if "handoff.json" in names else None
    receipt = committed_record(folder / "receipt.json") if "receipt.json" in names else None
    require(receipt is None or failure is None, "receipt_and_failure_conflict")
    if receipt is None:
        return Operation("failed_operation" if failure is not None else "interrupted_after_dispatch", None, failure)
    require("response.body" in names and handoff is not None, "observation_bytes_changed")
    assert handoff is not None
    body = checksum(folder / "response.body")
    require(handoff.get("status") == "saved" and handoff.get("sha256") == body
            and all(receipt.get(k) == v for k, v in acceptance(folder).items()), "observation_bytes_changed")
    return Operation(None, receipt, None)


def start_record(layout: Layout, plan: Object) -> Object | None:
    """The run-start hold record, bound to the verified plan; None if the run never started."""
    path = layout.run / "start.json"
    if not path.exists() or partial(path).exists():
        return None
    start = committed_record(path)
    require(start.get("plan_sha256") == checksum(layout.plan) and start.get("offline_fixture") is plan.get("offline_fixture")
            and start.get("retained_batch_hold_usd") == str(BATCH_HOLD_USD)
            and start.get("carried_usd") == plan.get("carried_charged_or_reserved_usd")
            and start.get("cumulative_charged_or_reserved_usd") == plan.get("cumulative_with_batch_hold_usd"), "start_binding")
    return start


def accounting(layout: Layout, plan: Object) -> Object:
    """Exposure from the verified plan and run-start record, kept in separate parts; nothing is settled."""
    extras = [sr.obj(row) for row in cast(list[JSON], plan["additional_account"])]
    additional = sum((sr.money(row.get("charged_or_reserved_usd")) for row in extras), Decimal(0))
    carried = sr.money(plan.get("carried_charged_or_reserved_usd"))
    require(carried == CARRIED_USD + additional and plan.get("cumulative_with_batch_hold_usd") == str(carried + BATCH_HOLD_USD),
            "carried_account_changed")
    hold = BATCH_HOLD_USD if start_record(layout, plan) is not None else Decimal(0)
    return {"historical_carried_usd": str(CARRIED_USD), "additional_retained_usd": str(additional), "carried_total_usd": str(carried),
            "new_batch_hold_retained_usd": str(hold), "cumulative_charged_or_reserved_usd": str(carried + hold),
            "verified_billing_usd": None, "settlement_authorized": False}


def readback(layout: Layout, *, offline: bool = False) -> tuple[Object, list[Observation]]:
    """Replay bound observations and valid interrupted prefixes. Missing measurements stay missing."""
    plan = verify(layout, offline=offline)
    positions = sp.schedule()
    if not layout.run.exists():
        return plan, [Observation(p, "missing", "never_dispatched", None, None, None) for p in positions]
    folders = {"catalog-" + m.key for m in sp.MODELS} | {f"pos-{p.index:03d}" for p in positions}
    present = {p.name: p for p in layout.run.iterdir()}
    for name, path in present.items():
        if name in folders:
            require(path.is_dir() and not path.is_symlink(), "unexpected_run_artifact")
        else:
            stem = name[1:-len(PARTIAL_SUFFIX)] if name.startswith(".") and name.endswith(PARTIAL_SUFFIX) else name
            require(stem in RUN_FILES and path.is_file() and not path.is_symlink(), "unexpected_run_artifact")
    if start_record(layout, plan) is None:
        require(set(present) <= {"start.json", partial(layout.run / "start.json").name}, "run_without_start")
        return plan, [Observation(p, "missing", "run_not_started", None, None, None) for p in positions]
    for name in ("end.json", "stop.json"):
        if name in present and not partial(layout.run / name).exists():
            committed_record(layout.run / name)
    catalog_ok = True
    for model in sp.MODELS:
        folder = layout.run / ("catalog-" + model.key)
        if not folder.exists():
            catalog_ok = False
            continue
        require(catalog_ok, "non_prefix_catalog")
        operation = read_operation(folder, layout, Wire("GET", CATALOG_PATHS[model.key], None, CATALOG_WATCHDOG_SECONDS))
        if operation.receipt is None:
            catalog_ok = False
            continue
        checked = sr.endpoint(model, sr.obj(sr.strict_json((folder / "response.body").read_bytes())))
        require(all(canonical(operation.receipt.get(k)) == canonical(v) for k, v in checked.items()), "catalog_receipt_changed")
    seen = set(cast(list[str], plan["historical_ids"]))
    rows: list[Observation] = []
    attempted_prefix = True
    failures = consecutive = 0
    for position in positions:
        folder = layout.run / f"pos-{position.index:03d}"
        if not folder.exists():
            attempted_prefix = False
            rows.append(Observation(position, "missing", "never_dispatched", None, None, None))
            continue
        require(attempted_prefix and catalog_ok, "non_prefix_or_unpreflighted_execution")
        body = sp.body_bytes(sp.position_payload(position))
        require(hashlib.sha256(body).hexdigest() == position.body_sha256, "body_changed")
        operation = read_operation(folder, layout, Wire("POST", COMPLETION_PATH, body, COMPLETION_WATCHDOG_SECONDS), position.record())
        receipt = operation.receipt
        if receipt is None:
            failure = operation.failure
            failures += 1
            consecutive += 1
            transient = failure is not None and (not systemic(failure) or (
                failure.get("error_type") == "UnattributedResponse" and failure.get("reason") in ENVELOPE_FAILURES))
            attempted_prefix = transient and failures < MAX_TOTAL_FAILURES and consecutive < MAX_CONSECUTIVE_FAILURES
            elapsed = None if failure is None else failure.get("elapsed_seconds")
            rows.append(Observation(position, "missing", operation.reason, None, None,
                                    float(elapsed) if isinstance(elapsed, (int, float)) else None))
            continue
        consecutive = 0
        raw = sr.obj(sr.strict_json((folder / "response.body").read_bytes()))
        found = sr.identity(sp.MODEL_BY_KEY[position.model], raw, frozenset(seen))
        parsed = sr.report(raw)
        require(canonical(found.record()) == canonical(receipt.get("identity"))
                and canonical(parsed.record()) == canonical(receipt.get("report")), "receipt_changed")
        seen.add(found.generation_id)
        rows.append(Observation(position, "observed" if parsed.status == "observed" else "invalid_report", None, parsed, found,
                                cast(float, receipt["elapsed_seconds"])))
    if "end.json" in present and not partial(layout.run / "end.json").exists():
        require(attempted_prefix, "end_after_incomplete_or_stopped_operation")
    return plan, rows


def run_status(layout: Layout) -> Object:
    terminal = "end" if (layout.run / "end.json").exists() else "stop" if (layout.run / "stop.json").exists() else None
    return {"prepared": layout.root.exists(), "run_started": layout.run.exists(), "terminal_record": terminal,
            "attempted_positions": len(list(layout.run.glob("pos-*"))) if layout.run.exists() else 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "authorization-template", "prepare", "verify", "execute", "status"))
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--controls", type=Path, default=HERE / "controls-results.json")
    parser.add_argument("--additional-account", type=Path, action="append", default=[])
    parser.add_argument("--execute-authorized-comparison", action="store_true")
    args = parser.parse_args()
    if args.command == "inspect":
        carried = carried_account()
        print(canonical({"scope": scope_record(), "apparatus_sha256": digest(apparatus()), "carried_usd": str(carried),
                         "batch_hold_usd": str(BATCH_HOLD_USD), "cumulative_with_hold_usd": str(carried + BATCH_HOLD_USD),
                         "ceiling_headroom_after_hold_usd": str(CEILING_USD - carried - BATCH_HOLD_USD),
                         **run_status(DEFAULT_LAYOUT), "authority_inferred": False}))
    elif args.command == "authorization-template":
        if not args.review:
            parser.error("the completed independent review record is required")
        print(canonical(authorization_template(load(args.review), [load(p) for p in args.additional_account])))
    elif args.command == "status":
        print(canonical(run_status(DEFAULT_LAYOUT)))
    elif args.command == "prepare":
        if not args.authorization or not args.review:
            parser.error("recorded authorization and completed independent review are required")
        prepare(DEFAULT_LAYOUT, load(args.authorization), load(args.review), [load(p) for p in args.additional_account],
                controls=args.controls)
    elif args.command == "verify":
        verify(DEFAULT_LAYOUT)
        print(canonical({"verified": True, **run_status(DEFAULT_LAYOUT)}))
    else:
        if not args.execute_authorized_comparison:
            parser.error("explicit live execution flag required")
        execute(DEFAULT_LAYOUT)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - never print arbitrary exception text
        print(canonical(failure_details(error)), file=sys.stderr)
        raise SystemExit(1) from None
