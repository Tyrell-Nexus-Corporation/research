"""Included-subscription judge transport for the fresh comparison. Run only in the Hermes runtime.

This adapts the calibrated single-call route (``live-smoke/runner-source.py``) without
modifying it: the installed Hermes credential resolver and request conversion build the wire
body, and a request-local guard admits exactly that body once at the Codex responses endpoint.
SDK and HTTP retries are disabled and redirects are refused. A guard instance exists per batch,
inside a killable worker owned by ``study_judging``.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True
if (_here := __file__.rpartition("/")[0]) not in sys.path:
    sys.path.insert(0, _here)  # Isolated mode (-I) omits the script directory.

import argparse
import hashlib
import importlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any, Self, cast

import study_judging as sj
import study_launcher as sl
from transport import JSON, Object, canonical, checksum, utc

MODEL = sj.JUDGE_REQUESTED_MODEL
WIRE_MODEL = sj.JUDGE_WIRE_MODEL
BASE = sj.JUDGE_ENDPOINT
CAUSE_CHAIN_LIMIT = 6
HERMES_ROOT = Path(root_value) if (root_value := os.environ.get("HERMES_AGENT_ROOT")) else None
HARNESS_MODULES = ("agent/auxiliary_client.py", "agent/codex_headers.py", "agent/codex_runtime.py",
                   "agent/codex_responses_adapter.py", "agent/transports/codex.py")


def module(name: str) -> ModuleType:
    return importlib.import_module(name)


def harness_record() -> Object:
    root = HERMES_ROOT
    if root is None:
        raise WireInvariant("HERMES_AGENT_ROOT_required_for_reference_transport")
    openai, httpx = module("openai"), module("httpx")
    return {"requested_model": MODEL, "provider": "openai-codex", "endpoint": BASE,
            "openai_sdk_version": str(openai.__version__), "httpx_version": str(httpx.__version__),
            "harness_module_sha256": {name: checksum(root / name) for name in HARNESS_MODULES if (root / name).is_file()}}


class WireInvariant(sl.Stopped):
    pass


def check(condition: bool, reason: str) -> None:
    if not condition:
        raise WireInvariant(reason)


class SinglePost:
    """Duck-typed httpx transport admitting one exact POST; every other request is refused unsent."""

    def __init__(self, inner: Any, expected: Object, output: Path):
        self.inner, self.expected, self.output = inner, expected, output
        self.posts = 0
        self.blocked = 0
        self.storage_failed = False

    def handle_request(self, request: Any) -> Any:
        content = cast(bytes, request.content)
        try:
            body = canonical(json.loads(content))
        except (ValueError, TypeError):
            body = None
        if (self.posts or str(request.method) != "POST" or str(request.url) != sj.JUDGE_URL
                or body != canonical(self.expected)):
            self.blocked += 1
            raise RuntimeError("one_post_scope_guard")
        try:
            sl.save_bytes(self.output / "wire-request.json", content)
            sl.save(self.output / "dispatch-intent.json", {"utc": utc(), "maximum_posts": 1, "method": "POST", "url": str(request.url),
                                                            "wire_request_sha256": hashlib.sha256(content).hexdigest()})
        except Exception:
            self.storage_failed = True  # Classified as storage even if the SDK wraps the exception.
            raise
        self.posts += 1
        return self.inner.handle_request(request)

    def close(self) -> None:
        self.inner.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def build_wire(client: Any, text: str) -> Object:
    adapter_type = module("agent.auxiliary_client")._CodexCompletionsAdapter
    wire, requested, _ = adapter_type(client, MODEL)._build_responses_kwargs({
        "model": MODEL, "messages": [{"role": "user", "content": text}], "tools": [],
        "extra_body": {"reasoning": {"effort": "high"}}})
    wire = cast(dict[str, Any], wire)
    wire.pop("_issuer_kind", None)
    wire.pop("_wire_aliases", None)
    wire["stream"] = True
    check(requested == MODEL and wire["model"] == WIRE_MODEL, "unexpected_installed_model_mapping")
    reasoning = wire.get("reasoning")
    check(isinstance(reasoning, dict) and cast(dict[str, Any], reasoning).get("effort") == sj.JUDGE_REASONING_EFFORT, "reasoning_effort")
    check(wire.get("store") is False and not wire.get("tools"), "store_or_tools")
    check(wire.get("service_tier") in (None, "default"), "service_tier")
    check(not wire.get("previous_response_id"), "history")
    items = cast(list[dict[str, Any]], wire["input"])
    users = [item for item in items if item.get("role") == "user"]
    check(len(users) == 1, "user_messages")
    check("".join(part["text"] for part in users[0]["content"] if part["type"] == "input_text") == text, "user_text_changed")
    for item in items:
        check(item.get("role") in ("user", "system", "developer"), "unexpected_role")
        if item["role"] != "user":
            check("".join(part["text"] for part in item["content"]) == "You are a helpful assistant.", "injected_instructions")
    check(wire.get("instructions") in (None, "", "You are a helpful assistant."), "injected_instructions")
    return cast(Object, json.loads(json.dumps(wire)))


def cause_chain(error: BaseException) -> list[JSON]:
    """Bounded chain of exception class names and errno codes; never messages or arguments."""
    rows: list[JSON] = []
    seen: set[int] = set()
    current = error.__cause__ or error.__context__
    while current is not None and len(rows) < CAUSE_CHAIN_LIMIT and id(current) not in seen:
        seen.add(id(current))
        rows.append({"type": type(current).__name__, "errno": sl.errno_name(current)})
        current = current.__cause__ or current.__context__
    return rows


def failure_record(error: BaseException, guard: SinglePost, *, storage_failed: bool) -> Object:
    """Sanitized classification fields for a failed exchange, robust to SDK exception wrapping."""
    chain = cause_chain(error)
    names = {type(error).__name__, *(str(cast(dict[str, JSON], row)["type"]) for row in chain)}
    status = getattr(error, "status_code", None)
    return {"error_type": type(error).__name__, "http_status": status if type(status) is int else None, "cause_chain": chain,
            "guard_refused": guard.blocked > 0, "tls_verification_failed": "SSLCertVerificationError" in names,
            "storage_failed": storage_failed or guard.storage_failed, "completion_posts": guard.posts,
            "blocked_extra_attempts": guard.blocked}


def live_call(private: Path) -> Callable[[str, Path], None]:
    """One guarded subscription call per batch. Native events stay outside the repository."""

    def call(text: str, folder: Path) -> None:
        openai, httpx = module("openai"), module("httpx")
        auxiliary, headers_module, runtime = module("agent.auxiliary_client"), module("agent.codex_headers"), module("agent.codex_runtime")
        token, base = auxiliary._resolve_codex_credential_and_base(MODEL)
        if not token or str(base).rstrip("/") != BASE:
            raise sj.JudgeFailed({"error_type": "CredentialUnavailable"})
        headers = headers_module.codex_cloudflare_headers(token, base_url=base)
        with openai.OpenAI(api_key=token, base_url=base, max_retries=0, default_headers=headers) as builder:
            wire = build_wire(builder, text)
        guard = SinglePost(httpx.HTTPTransport(retries=0), wire, folder)
        meta: list[JSON] = []
        final: list[dict[str, Any]] = []
        kinds: list[JSON] = []
        local = {"storage_failed": False}
        events_path = private / (folder.parent.parent.parent.name + "-" + folder.name + "-native-events.jsonl")
        try:
            try:
                events = events_path.open("x", encoding="utf-8")
            except Exception:
                local["storage_failed"] = True
                raise
            with events:
                def capture(event: Any) -> None:
                    data = cast(dict[str, Any], event.model_dump(mode="json"))
                    try:
                        events.write(json.dumps(data, ensure_ascii=False) + "\n")
                        events.flush()
                    except Exception:
                        local["storage_failed"] = True
                        raise
                    kind = str(data.get("type", ""))
                    response = data.get("response")
                    if isinstance(response, dict):
                        native = cast(dict[str, Any], response)
                        meta.append(cast(JSON, {"event": kind, **{k: native.get(k) for k in (
                            "id", "model", "status", "created_at", "usage", "service_tier", "incomplete_details", "error")}}))
                    if kind == "response.output_item.done":
                        item = cast(dict[str, Any], data["item"])
                        kinds.append(str(item["type"]))
                        if item["type"] == "message" and item.get("role") == "assistant" and item.get("phase") in (None, "final_answer"):
                            final.append(item)

                with httpx.Client(transport=guard, follow_redirects=False, timeout=httpx.Timeout(550, connect=30)) as transport, \
                        openai.OpenAI(api_key=token, base_url=base, max_retries=0, default_headers=headers, http_client=transport) as client, \
                        client.responses.create(**wire) as stream:
                    runtime._consume_codex_event_stream(stream, model=str(wire["model"]), on_event=capture)
        except Exception as error:  # noqa: BLE001 - sanitized; never includes response or token text
            raise sj.JudgeFailed(failure_record(error, guard, storage_failed=local["storage_failed"])) from None
        text_out = "".join(part["text"] for item in final for part in item.get("content", []) if part["type"] == "output_text")
        sl.save_bytes(folder / "response.txt", text_out.encode())
        sl.save(folder / "response-metadata.json", meta)
        terminal = [cast(dict[str, Any], row) for row in meta if cast(dict[str, Any], row)["event"] in
                    ("response.completed", "response.failed", "response.incomplete")]
        observed = terminal[0].get("model") if terminal else None
        tier = terminal[0].get("service_tier") if terminal else None
        identity = observed == WIRE_MODEL and tier == sj.JUDGE_SERVICE_TIER
        clean = (len(terminal) == 1 and terminal[0]["event"] == "response.completed" and len(final) == 1
                 and set(cast(list[str], kinds)) <= {"reasoning", "message"} and guard.posts == 1 and guard.blocked == 0 and bool(text_out))
        status = "identity_violation" if terminal and not identity else "captured" if clean else "capture_requires_investigation"
        sl.save(folder / "execution.json", {
            "utc": utc(), "status": status, "requested_model": MODEL,
            "wire_model": wire["model"], "wire_reasoning_effort": cast(dict[str, Any], wire["reasoning"])["effort"],
            "observed_response_model": observed, "native_service_tier": tier,
            "native_usage": terminal[0].get("usage") if terminal else None, "completion_posts": guard.posts,
            "blocked_extra_attempts": guard.blocked, "sdk_max_retries": 0, "http_transport_retries": 0, "redirects_allowed": False,
            "fresh_context": True, "tools": [], "input_user_messages": 1, "billing_basis": "Hermes-managed OAuth subscription endpoint",
            "native_charge_usd": None, "response_sha256": checksum(folder / "response.txt"),
            "native_event_log_sha256": checksum(events_path), "output_item_types": kinds})
        if status == "identity_violation":
            raise sj.JudgeFailed({"error_type": "JudgeIdentityViolation", "reason": "observed_model" if observed != WIRE_MODEL else "service_tier",
                                  "completion_posts": guard.posts})
        if status != "captured":
            raise sj.JudgeFailed({"error_type": "CaptureRequiresInvestigation", "completion_posts": guard.posts})

    return call


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-authorized-adjudication", action="store_true", required=True)
    parser.add_argument("--private-dir", type=Path, required=True, help="existing directory outside the repository")
    args = parser.parse_args()
    private = cast(Path, args.private_dir).resolve()
    repository = sl.HERE.parents[3]
    sl.require(private.is_dir() and not private.is_relative_to(repository), "private_dir_must_exist_outside_repository")
    sj.execute_judging(sl.DEFAULT_LAYOUT, live_call(private), harness_record())


if __name__ == "__main__":
    if HERMES_ROOT is not None and HERMES_ROOT.is_dir() and str(HERMES_ROOT) not in sys.path:
        sys.path.insert(0, str(HERMES_ROOT))
        setattr(sys, "_hermes_pin_default_home", True)  # noqa: B010 - attribute unknown to type checkers
        module("hermes_bootstrap")
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001
        print(canonical(sl.failure_details(error)), file=sys.stderr)
        raise SystemExit(1) from None
