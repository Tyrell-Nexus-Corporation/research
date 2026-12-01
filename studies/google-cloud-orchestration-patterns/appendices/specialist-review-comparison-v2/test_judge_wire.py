"""Offline judge-transport controls. Run with the Hermes runtime python (``-I -B``) in a netns.

Uses the real OpenAI SDK and httpx with mock transports and placeholder keys. No credential is
resolved and no provider is contacted; the credential resolver is patched where it is reached.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import errno
import functools
import json
import shutil
import socket
import ssl
import tempfile
import unittest
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

import study_judge_wire as wire
from transport import Object

if wire.HERMES_ROOT is not None and wire.HERMES_ROOT.is_dir() and str(wire.HERMES_ROOT) not in sys.path:
    sys.path.insert(0, str(wire.HERMES_ROOT))
    setattr(sys, "_hermes_pin_default_home", True)  # noqa: B010 - attribute unknown to type checkers
    wire.module("hermes_bootstrap")

import study_judging as sj

httpx: Any = wire.module("httpx")
openai: Any = wire.module("openai")
BASE = wire.BASE


def scratch() -> Path:
    return Path(tempfile.mkdtemp(prefix="fresh-cmp-wire-"))


class GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assertEqual([name for _, name in socket.if_nameindex()], ["lo"])
        self.folder = scratch()

    def tearDown(self) -> None:
        shutil.rmtree(self.folder)

    def test_exact_request_once_and_resend_blocked(self) -> None:
        calls: list[str] = []

        def respond(request: Any) -> Any:
            calls.append(str(request.url))
            return httpx.Response(200, json={})

        guard = wire.SinglePost(httpx.MockTransport(respond), {"model": "authored"}, self.folder)
        request = httpx.Request("POST", BASE + "/responses", json={"model": "authored"})
        guard.handle_request(request).close()
        with self.assertRaisesRegex(RuntimeError, "one_post_scope_guard"):
            guard.handle_request(request)
        self.assertEqual((len(calls), guard.posts, guard.blocked), (1, 1, 1))
        self.assertTrue((self.folder / "wire-request.json").is_file() and (self.folder / "dispatch-intent.json").is_file())

    def test_wrong_route_method_body_or_json_type_never_dispatched(self) -> None:
        attempts: tuple[tuple[str, str, dict[str, bool]], ...] = (
            ("GET", BASE + "/models", {}), ("POST", "https://example.invalid/responses", {}),
            ("POST", BASE + "/responses", {"changed": True}), ("POST", BASE + "/responses", {"n": True}))

        def refuse(_: Any) -> Any:
            self.fail("unexpected dispatch")

        for number, (method, url, body) in enumerate(attempts):
            folder = self.folder / str(number)
            folder.mkdir()
            guard = wire.SinglePost(httpx.MockTransport(refuse), {"n": 1}, folder)
            with self.assertRaisesRegex(RuntimeError, "one_post_scope_guard"):
                guard.handle_request(httpx.Request(method, url, json=body))
            self.assertEqual(guard.posts, 0)
            self.assertFalse((folder / "wire-request.json").exists())

    def test_real_sdk_status_is_one_attempt_and_redirect_not_followed(self) -> None:
        for status in (429, 500, 307):
            folder = self.folder / str(status)
            folder.mkdir()
            body: Object = {"model": "authored", "input": "fixture"}

            def respond(_: Any, code: int = status) -> Any:
                return httpx.Response(code, headers={"location": "https://example.invalid/forbidden"},
                                      json={"error": {"message": "authored offline failure"}})

            guard = wire.SinglePost(httpx.MockTransport(respond), body, folder)
            with httpx.Client(transport=guard, follow_redirects=False) as transport, \
                    openai.OpenAI(api_key="authored-offline-placeholder", base_url=BASE, max_retries=0, http_client=transport) as client, \
                    self.assertRaises(openai.APIStatusError):
                client.responses.create(**body)
            self.assertEqual((guard.posts, guard.blocked), (1, 0))

    def test_installed_wire_builder_preserves_exact_packet_without_history(self) -> None:
        text = json.dumps({"claims": [], "note": "authored offline packet \u00e9"}, indent=2) + "\n"
        with openai.OpenAI(api_key="authored-offline-placeholder", base_url=BASE, max_retries=0) as client:
            built = wire.build_wire(client, text)
        self.assertEqual(built["model"], wire.WIRE_MODEL)
        self.assertFalse(built.get("tools"))
        self.assertIs(built["stream"], True)

    def test_missing_subscription_credential_fails_before_any_request(self) -> None:
        auxiliary = wire.module("agent.auxiliary_client")
        private = self.folder / "private"
        private.mkdir()
        with mock.patch.object(auxiliary, "_resolve_codex_credential_and_base", return_value=(None, BASE)), \
                self.assertRaises(sj.JudgeFailed) as caught:
            wire.live_call(private)("{}", self.folder)
        self.assertEqual(caught.exception.details["error_type"], "CredentialUnavailable")
        self.assertEqual(list(self.folder.glob("*.json")), [])

    def test_offline_namespace_blocks_the_real_endpoint(self) -> None:
        auxiliary = wire.module("agent.auxiliary_client")
        private = self.folder / "private"
        private.mkdir()
        text = json.dumps({"claims": []}, indent=2) + "\n"
        with mock.patch.object(auxiliary, "_resolve_codex_credential_and_base", return_value=("authored-offline-placeholder", BASE)), \
                self.assertRaises(sj.JudgeFailed) as caught:
            wire.live_call(private)(text, self.folder)
        self.assertEqual(caught.exception.details["completion_posts"], 1)
        self.assertEqual(caught.exception.details["blocked_extra_attempts"], 0)
        self.assertFalse(sj.judge_systemic(caught.exception.details), caught.exception.details)
        self.assertNotIn("authored-offline-placeholder", json.dumps(caught.exception.details))
        self.assertFalse((self.folder / "response.txt").exists())

    def test_harness_record_names_versions(self) -> None:
        record = wire.harness_record()
        self.assertEqual(record["requested_model"], "gpt-6-astra-900k")
        self.assertTrue(cast(dict[str, str], record["harness_module_sha256"]))

    # Review corrections R1 and R5 at the wire layer (authored SSE streams; never a captured response).
    def live(self, reply: Any, number: int) -> tuple[list[str], Path, Any]:
        """Run the real live_call against an authored mock transport; returns requests, folder, failure."""
        auxiliary = wire.module("agent.auxiliary_client")
        private = self.folder / "private"
        private.mkdir(exist_ok=True)
        folder = self.folder / "execution" / "judge" / "run" / f"batch-{number:03d}"
        folder.mkdir(parents=True)
        requests: list[str] = []

        def recorded(request: Any) -> Any:
            requests.append(str(request.url))
            return reply(request)

        def transport(**_: object) -> Any:
            return httpx.MockTransport(recorded)

        failure: Any = None
        with mock.patch.object(auxiliary, "_resolve_codex_credential_and_base", return_value=("authored-offline-placeholder", BASE)), \
                mock.patch.object(httpx, "HTTPTransport", side_effect=transport):
            try:
                wire.live_call(private)(json.dumps({"claims": []}, indent=2) + "\n", folder)
            except sj.JudgeFailed as error:
                failure = error
        return requests, folder, failure

    def test_r1_identity_and_tier_violations_are_rejected_as_systemic(self) -> None:
        for number, (model, tier) in enumerate((("unapproved-model", "default"), (wire.WIRE_MODEL, "priority"))):
            requests, folder, failure = self.live(replying(functools.partial(authored_stream, model, tier)), number)
            self.assertEqual(len(requests), 1)
            self.assertIsNotNone(failure)
            details = cast(Object, failure.details)
            self.assertEqual(details["error_type"], "JudgeIdentityViolation")
            self.assertTrue(sj.judge_systemic(details))
            self.assertEqual(json.loads((folder / "execution.json").read_text())["status"], "identity_violation")

    def test_r1_clean_stream_is_captured_with_high_effort_in_outgoing_body(self) -> None:
        requests, folder, failure = self.live(replying(functools.partial(authored_stream, wire.WIRE_MODEL, "default")), 0)
        self.assertIsNone(failure)
        self.assertEqual(len(requests), 1)
        execution = json.loads((folder / "execution.json").read_text())
        self.assertEqual((execution["status"], execution["observed_response_model"], execution["native_service_tier"],
                          execution["wire_reasoning_effort"]), ("captured", wire.WIRE_MODEL, "default", "high"))
        sent = json.loads((folder / "wire-request.json").read_bytes())
        self.assertEqual((sent["model"], sent["reasoning"]["effort"]), (wire.WIRE_MODEL, "high"))

    def test_r1_built_wire_must_request_high_reasoning_effort(self) -> None:
        adapter = wire.module("agent.auxiliary_client")._CodexCompletionsAdapter
        original = adapter._build_responses_kwargs

        def lowered(self_: Any, request: Any) -> Any:
            built, requested, extra = original(self_, request)
            built["reasoning"] = {"effort": "low"}
            return built, requested, extra

        with openai.OpenAI(api_key="authored-offline-placeholder", base_url=BASE, max_retries=0) as client, \
                mock.patch.object(adapter, "_build_responses_kwargs", lowered), \
                self.assertRaisesRegex(wire.WireInvariant, "reasoning_effort"):
            wire.build_wire(client, "{}")

    def test_r5_redirect_and_tls_failures_are_systemic_through_live_call(self) -> None:
        requests, _, failure = self.live(replying(lambda: httpx.Response(307, headers={"location": "https://example.invalid/"}, json={})), 0)
        self.assertEqual(len(requests), 1)
        self.assertEqual(cast(Object, failure.details)["http_status"], 307)
        self.assertTrue(sj.judge_systemic(cast(Object, failure.details)))

        def tls(_: Any) -> Any:
            raise httpx.ConnectError("authored offline failure") from ssl.SSLCertVerificationError(1, "authored")

        requests, _, failure = self.live(tls, 1)
        details = cast(Object, failure.details)
        self.assertEqual((len(requests), details["tls_verification_failed"]), (1, True))
        self.assertTrue(sj.judge_systemic(details))

        def unreachable(_: Any) -> Any:
            raise httpx.ConnectError("authored offline failure") from OSError(errno.ENETUNREACH, "authored")

        _, _, failure = self.live(unreachable, 2)
        self.assertFalse(sj.judge_systemic(cast(Object, failure.details)), failure.details)

    def test_r5_guard_refusal_is_systemic_even_when_the_sdk_wraps_it(self) -> None:
        def refuse(_: Any) -> Any:
            self.fail("unexpected dispatch")

        guard = wire.SinglePost(httpx.MockTransport(refuse), {"different": True}, self.folder)
        details: Object = {}
        with httpx.Client(transport=guard, follow_redirects=False) as transport, \
                openai.OpenAI(api_key="authored-offline-placeholder", base_url=BASE, max_retries=0, http_client=transport) as client:
            try:
                client.responses.create(model="authored", input="fixture")
            except Exception as error:  # noqa: BLE001 - the SDK's wrapper type is what is under test
                details = wire.failure_record(error, guard, storage_failed=False)
        self.assertEqual((details["guard_refused"], guard.posts), (True, 0))
        self.assertTrue(sj.judge_systemic(details))

    def test_r4_local_storage_failure_before_dispatch_is_systemic_and_unsent(self) -> None:
        original = wire.sl.save_bytes

        def failing(path: Path, data: bytes) -> None:
            if path.name == "wire-request.json":
                raise OSError(errno.ENOSPC, "authored storage failure")
            original(path, data)

        with mock.patch.object(wire.sl, "save_bytes", failing):
            requests, _, failure = self.live(replying(functools.partial(authored_stream, wire.WIRE_MODEL, "default")), 0)
        self.assertEqual(requests, [])
        self.assertIs(cast(Object, failure.details)["storage_failed"], True)
        self.assertTrue(sj.judge_systemic(cast(Object, failure.details)))


def replying(response: Callable[[], Any]) -> Callable[[Any], Any]:
    def reply(_: Any) -> Any:
        return response()

    return reply


def authored_stream(model: str, tier: str) -> Any:
    """Authored SSE body for the installed stream consumer; never a captured provider response."""
    item: dict[str, Any] = {"id": "msg-offline", "type": "message", "status": "completed", "role": "assistant", "phase": "final_answer",
            "content": [{"type": "output_text", "text": '{"authored_offline_fixture":true}', "annotations": []}]}
    response: dict[str, Any] = {"id": "resp-offline", "object": "response", "created_at": 1, "status": "completed", "error": None,
                "incomplete_details": None, "model": model, "output": [item], "service_tier": tier,
                "usage": {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5,
                          "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}
    events: list[dict[str, Any]] = [{"type": "response.output_item.done", "sequence_number": 1, "output_index": 0, "item": item},
              {"type": "response.completed", "sequence_number": 2, "response": response}]
    body = "".join("data: " + json.dumps(event) + "\n\n" for event in events).encode()
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GuardTests))
    raise SystemExit(0 if result.wasSuccessful() else 1)
