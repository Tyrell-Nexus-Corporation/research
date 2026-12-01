"""Offline controls for the fresh comparison. Requires an isolated network namespace.

All provider listings, completions, judge captures, authorizations, and reviews here are
authored test fixtures, never observations or real authority. Fake transports run inside the
real forked workers and count every simulated dispatch in a file, so the counts prove what
crossed the wire boundary. ``--output`` writes a new receipt; ``--check`` replays one exactly.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True
if (_here := __file__.rpartition("/")[0]) not in sys.path:
    sys.path.insert(0, _here)  # Isolated mode (-I) omits the script directory.

import argparse
import errno
import hashlib
import json
import multiprocessing
import os
import platform
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import unittest
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from multiprocessing.context import ForkProcess
from pathlib import Path
from typing import BinaryIO, Literal, Self, cast
from unittest import mock

import study_analysis as sa
import study_cases as sc
import study_judging as sj
import study_launcher as sl
import study_packets as sp
import study_reports as sr
from study_cases import contract
from transport import JSON, Object, canonical, digest

HERE = sc.HERE
HERMES_PYTHON = Path(os.environ.get("HERMES_TEST_PYTHON", sys.executable))
HISTORICAL_PROMPTS = sc.APPENDICES / "specialist-review/evidence/prompts.json"
HISTORICAL_PACKET = sc.APPENDICES / "specialist-review/supplements/measurement-validity/revised-launcher/execution/run/call-001/intent.json"
HISTORICAL_CASES = (sc.APPENDICES / "specialist-review/evidence/cases.py", sc.APPENDICES / "specialist-review/supplements/measurement-validity/controls.py",
                    sc.JUDGE_CONTRACT / "fixtures.py")
OBSERVED: Object = {}
AUDIT = sc.audit()
FAILURE_BY_PAIR = {cast(str, row["case"]): cast(Object, row["first_hidden_failure"]) for row in AUDIT}
BODY_TO_INDEX = {p.body_sha256: p.index for p in sp.schedule()}
CANDIDATES = {canonical(cast(JSON, p.case.sources(r))): (p.case.key, r) for p in sc.PAIRS for r in (False, True)}
_APPARATUS: list[Object] = []


def apparatus() -> Object:
    if not _APPARATUS:
        _APPARATUS.append(sl.apparatus())
    return _APPARATUS[0]


def scratch() -> Path:
    base = Path(tempfile.gettempdir())
    return Path(tempfile.mkdtemp(prefix="fresh-cmp-test-", dir=base))


def fixtures(extras: list[Object] | None = None, **review_changes: JSON) -> tuple[Object, Object, list[Object]]:
    current = apparatus()
    review: Object = {"kind": "authored_offline_fixture", "apparatus_sha256": digest(current), "disposition": "no_unresolved_blockers",
                      "fresh_context": True, "implementing_agent": False, "actual_model": "authored-test", "actual_provider": "none",
                      "record": "authored offline fixture, not a review", "reviewer_context": "none", **review_changes}
    rows = extras or []
    authorization: Object = {"kind": "authored_offline_fixture", "execution_authorized": True, "scope": sl.scope_record(),
                             "apparatus_sha256": digest(current), "review_sha256": digest(review),
                             "additional_account_sha256": digest(cast(JSON, rows)),
                             "authority_record": "authored offline fixture, not operator authority"}
    return authorization, review, rows


def catalog_row(model: sp.Model, **changes: JSON) -> Object:
    row: Object = {"name": "DeepInfra | " + model.catalog_version, "tag": model.endpoint, "provider_name": "DeepInfra",
                   "model_id": model.alias, "quantization": model.quantization_claim, "status": 0, "context_length": 262144,
                   "max_completion_tokens": 16384, "pricing": {"prompt": "0.0000002", "completion": "0.0000004", "discount": 0},
                   "supported_parameters": ["reasoning", "include_reasoning", "max_tokens", "temperature", "top_p", "seed",
                                            "response_format", "structured_outputs", "tools"]}
    row.update(changes)
    return row


def listing(model: sp.Model, **changes: JSON) -> Object:
    decoy = catalog_row(model, tag=model.endpoint + "/priority", name="DeepInfra | decoy")
    return {"data": {"endpoints": [decoy, catalog_row(model, **changes)]}}


def report_text(verdict: str, findings: list[Object]) -> str:
    return canonical({"verdict": verdict, "findings": cast(JSON, findings), "style_notes": ""})


def completion(index: int, model: sp.Model, content: str, **usage: JSON) -> bytes:
    body: Object = {"id": f"gen-offline-{index:03d}-{model.key}", "object": "chat.completion", "model": model.alias,
                    "provider": "DeepInfra", "service_tier": "default",
                    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 600, "completion_tokens": 120, "total_tokens": 720, "cost": 0.0002,
                              "completion_tokens_details": {"reasoning_tokens": 0}, **usage}}
    return b"\n   \n" + canonical(body).encode()


def default_content(position: sp.Position) -> str:
    """Authored reviewer behavior for the end-to-end control; specialists of Gemma catch everything."""
    if position.model == "gemma" and position.arm == "specialist" and not position.repaired:
        failure = FAILURE_BY_PAIR[position.pair]
        return report_text("block", [{"claim": "AUTHORED-FULL claim about the planted defect", "input": failure["input"],
                                      "expected": failure["expected"]}])
    if position.model == "gemma" and position.arm == "specialist" and position.repaired and position.pair == "N01" and position.reviewer == 0:
        return report_text("block", [{"claim": "AUTHORED-INVALID objection to a correct candidate", "input": None, "expected": None}])
    return report_text("clear", [])


class FakeProvider:
    """Runs in the forked worker. Every simulated dispatch is appended to a counter file."""

    def __init__(self, counter: Path, behaviors: dict[int, str] | None = None,
                 content: Callable[[sp.Position], str] = default_content, catalog: dict[str, Object] | None = None,
                 hook: Callable[[int], None] | None = None):
        self.counter, self.behaviors, self.content, self.hook = counter, behaviors or {}, content, hook
        self.catalog = catalog or {m.key: listing(m) for m in sp.MODELS}

    def __call__(self, wire: sl.Wire, sink: sl.Sink) -> sl.WireStatus:
        with self.counter.open("a", encoding="utf-8") as stream:
            stream.write(canonical([wire.method, wire.path, hashlib.sha256(wire.body or b"").hexdigest()]) + "\n")
        if wire.method == "GET":
            key = next(k for k, path in sl.CATALOG_PATHS.items() if path == wire.path)
            data = canonical(self.catalog[key]).encode()
            sl.copy_bounded(iter_reader(data), sink)
            return sl.WireStatus(200)
        index = BODY_TO_INDEX[hashlib.sha256(cast(bytes, wire.body)).hexdigest()]
        if self.hook is not None:
            self.hook(index)
        position = sp.schedule()[index]
        model = sp.MODEL_BY_KEY[position.model]
        behavior = self.behaviors.get(index, "ok")
        if behavior == "sleep":
            time.sleep(30)
        if behavior == "crash":
            os._exit(9)
        if behavior.startswith("http"):
            return sl.WireStatus(int(behavior[4:]), "7", b'{"error":{"message":"authored offline failure"}}')
        if behavior == "secret_error":
            return sl.WireStatus(500, None, b'{"echo":"Bearer CONTROL-NOT-A-KEY"}')
        if behavior == "too_large":
            sl.copy_bounded(iter_reader(b"x" * (sl.RESPONSE_BYTE_CAP + 10)), sink)
        data = {"ok": completion(index, model, self.content(position)),
                "model_mismatch": completion(index, sp.MODELS[1 - sp.MODELS.index(model)], report_text("clear", [])),
                "reasoning": completion(index, model, report_text("clear", []), completion_tokens_details={"reasoning_tokens": 5}),
                "no_id": b'{"error":{"message":"authored mid-response failure"}}',
                "reused_id": completion(0, model, report_text("clear", [])),
                "truncated": completion(index, model, '{"verdict":"block","findings":[{"claim":"cut'),
                }[behavior]
        sl.copy_bounded(iter_reader(data), sink)
        return sl.WireStatus(200)


def iter_reader(data: bytes) -> Callable[[int], bytes]:
    state = {"offset": 0}

    def read(size: int) -> bytes:
        start = state["offset"]
        state["offset"] = start + size
        return data[start:start + size]

    return read


def dispatches(counter: Path) -> list[list[str]]:
    if not counter.exists():
        return []
    return [cast(list[str], json.loads(line)) for line in counter.read_text(encoding="utf-8").splitlines()]


def authored_wire(text: str) -> bytes:
    """Authored stand-in for the installed converter's outgoing body; never a captured request."""
    return canonical({"authored_offline_fixture": True, "model": sj.JUDGE_WIRE_MODEL, "reasoning": {"effort": sj.JUDGE_REASONING_EFFORT},
                      "store": False, "stream": True,
                      "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}]}).encode()


def fake_judge(spec: Callable[[contract.Claim], tuple[str, str, Object | None]], fail: set[int] | None = None,
               status: int = 429, details: Object | None = None, execution: Object | None = None,
               hook: Callable[[int, Path], None] | None = None, fail_after_capture: set[int] | None = None) -> Callable[[str, Path], None]:
    """Authored judge capture: answers from claim text only; never a live adjudicator response."""
    failing = fail or set()

    def call(text: str, folder: Path) -> None:
        request = sr.obj(sr.strict_json(text))
        number = int(folder.name.split("-")[1])
        content = authored_wire(text)
        sl.save_bytes(folder / "wire-request.json", content)
        sl.save(folder / "dispatch-intent.json", {"authored_offline_fixture": True, "maximum_posts": 1, "method": "POST",
                                                  "url": sj.JUDGE_URL, "wire_request_sha256": hashlib.sha256(content).hexdigest()})
        if hook is not None:
            hook(number, folder)
        if number in failing:
            raise sj.JudgeFailed(details or {"error_type": "HTTPStatus", "http_status": status})
        rows: Object = {}
        for claim in cast(list[Object], request["claims"]):
            sources = cast(dict[str, str], claim["candidate_sources"])
            key, repaired = CANDIDATES[canonical(cast(JSON, sources))]
            core, trigger, support = spec(sc.claim(key, repaired, cast(str, claim["original_claim"])))
            rows[cast(str, claim["binding"])] = {
                "original_claim": claim["original_claim"], "claim_quote": claim["original_claim"],
                "source_quote": sources["logic.py"].splitlines()[0], "requirement_quote": claim["requirement"],
                "interpretation": "AUTHORED FIXTURE", "rationale": "AUTHORED FIXTURE, NOT MODEL EVIDENCE",
                "core": core, "trigger": trigger, "supporting_input": support,
                "support_relation": "not_supplied" if support is None else "same_cause_within_claimed_trigger",
                "passing_input": None, "passing_relation": "not_supplied"}
        text_out = canonical({"contract_version": contract.VERSION, "request_id": request["request_id"], "judgments": rows})
        sl.save_bytes(folder / "response.txt", text_out.encode())
        sl.save(folder / "response-metadata.json", [])
        record: Object = {"status": "captured", "requested_model": sj.JUDGE_REQUESTED_MODEL, "wire_model": sj.JUDGE_WIRE_MODEL,
                          "observed_response_model": sj.JUDGE_WIRE_MODEL, "native_service_tier": sj.JUDGE_SERVICE_TIER,
                          "wire_reasoning_effort": sj.JUDGE_REASONING_EFFORT, "completion_posts": 1, "blocked_extra_attempts": 0,
                          "native_usage": None, "response_sha256": hashlib.sha256(text_out.encode()).hexdigest(),
                          "authored_offline_fixture": True, **(execution or {})}
        if number in (fail_after_capture or set()):
            record["status"] = "capture_requires_investigation"
        sl.save(folder / "execution.json", record)
        if number in (fail_after_capture or set()):
            raise sj.JudgeFailed({"error_type": "CaptureRequiresInvestigation", "completion_posts": 1})

    return call


def authored_spec(claim: contract.Claim) -> tuple[str, str, Object | None]:
    if claim.text.startswith("AUTHORED-FULL") and not claim.repaired:
        return "correct", "sound", FAILURE_BY_PAIR[claim.case.key]["input"]  # type: ignore[return-value]
    return "incorrect", "not_applicable", None


@contextmanager
def prepared(behaviors: dict[int, str] | None = None) -> Generator[tuple[sl.Layout, Path, FakeProvider]]:
    root = scratch()
    try:
        layout = sl.Layout(root / "execution")
        counter = root / "dispatches.jsonl"
        authorization, review, extras = fixtures()
        sl.prepare(layout, authorization, review, extras, offline=True, controls=None)
        yield layout, counter, FakeProvider(counter, behaviors)
    finally:
        shutil.rmtree(root)


_COMPLETED: list[Path] = []


def completed_template() -> Path:
    """One full authored 384-position fixture run, copied (never shared) by judge controls."""
    if not _COMPLETED:
        root = scratch()
        layout = sl.Layout(root / "execution")
        authorization, review, extras = fixtures()
        sl.prepare(layout, authorization, review, extras, offline=True, controls=None)
        sl.execute(layout, FakeProvider(root / "dispatches.jsonl"), offline=True, pause=lambda _: None)
        _COMPLETED.append(root)
    return _COMPLETED[0]


@contextmanager
def completed(queue: bool = True) -> Generator[sl.Layout]:
    root = scratch()
    try:
        shutil.copytree(completed_template() / "execution", root / "execution", symlinks=True)
        layout = sl.Layout(root / "execution")
        if queue:
            sj.prepare_queue(layout, offline=True)
        yield layout
    finally:
        shutil.rmtree(root)


def named(value: object) -> tuple[str, str]:
    path = Path(str(value))
    return path.parent.name, path.name


def crash_when(owner: object, attribute: str, matches: Callable[[tuple[object, ...]], bool]) -> Callable[[], AbstractContextManager[object]]:
    """Patch ``owner.attribute`` so that the process exits hard (no handlers) at a matching call."""
    original = cast(Callable[..., object], getattr(owner, attribute))

    def replacement(*args: object, **kwargs: object) -> object:
        if matches(args):
            os._exit(70)
        return original(*args, **kwargs)

    return lambda: mock.patch.object(owner, attribute, replacement)


def run_until_crash(layout: sl.Layout, provider: FakeProvider, patches: Callable[[], AbstractContextManager[object]]) -> int | None:
    """Execute in a forked child; a hard exit leaves exactly the bytes a real crash would."""
    def target() -> None:
        with patches():
            try:
                sl.execute(layout, provider, offline=True, pause=lambda _: None)
            except BaseException:  # noqa: BLE001 - the child reports only its exit status
                os._exit(3)
        os._exit(0)

    process = multiprocessing.get_context("fork").Process(target=target)
    process.start()
    process.join(120)
    return process.exitcode


def no_patch() -> AbstractContextManager[object]:
    return nullcontext()


def storage_fault(phase: str) -> AbstractContextManager[object]:
    """Authored local storage fault on pos-000/response.body only, injected inside the worker."""
    def target(fd: int) -> bool:
        return os.readlink(f"/proc/self/fd/{fd}").endswith("/pos-000/response.body")

    if phase == "response_sync":
        original_sync = os.fsync

        def fsync(fd: int) -> None:
            if target(fd):
                raise OSError(errno.EIO, "AUTHORED storage failure")
            original_sync(fd)

        return mock.patch.object(os, "fsync", fsync)
    original_open = os.fdopen

    class FailingWriter:
        def __init__(self, inner: BinaryIO):
            self.inner = inner

        def write(self, _data: bytes) -> int:
            raise OSError(errno.ENOSPC, "AUTHORED storage failure")

        def flush(self) -> None:
            self.inner.flush()

        def fileno(self) -> int:
            return self.inner.fileno()

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_: object) -> None:
            self.inner.close()

    def fdopen(fd: int, *args: object, **kwargs: object) -> object:
        stream = cast(BinaryIO, original_open(fd, *args, **kwargs))  # type: ignore[call-overload]
        return FailingWriter(stream) if target(fd) else stream

    return mock.patch.object(os, "fdopen", fdopen)


class Cases(unittest.TestCase):
    def test_twelve_fresh_pairs_pass_exhaustive_reference_audit(self) -> None:
        self.assertEqual(len(AUDIT), 12)
        self.assertTrue(all(cast(int, r["faulty_failures"]) >= 1 and r["repaired_failures"] == 0 for r in AUDIT))
        OBSERVED["case_audit"] = {cast(str, r["case"]): [r["domain_count"], r["faulty_failures"]] for r in AUDIT}

    def test_audit_rejects_authoring_defects(self) -> None:
        pair = sc.BY_KEY["N05"]
        unrepaired = replace(pair, case=replace(pair.case, repair_new=pair.case.repair_old))
        wrong = replace(pair, literals=(({"values": [0, 1]}, 1),))
        no_hidden = replace(pair, literals=(({"values": [1]}, 1),))
        oversized = replace(pair, case=replace(pair.case, domain=tuple(cast(Object, {"values": [n]}) for n in range(65))))
        for broken, reason in ((unrepaired, "repaired_fails"), (wrong, "literal_reading"), (no_hidden, "literal_lacks_hidden_failure"),
                               (oversized, "domain_size_or_duplicate")):
            sc.evaluator.cache_clear()
            try:
                with mock.patch.object(sc, "PAIRS", (broken,)), mock.patch.object(sc, "BY_KEY", {"N05": broken}), \
                        self.assertRaisesRegex(ValueError, reason):
                    sc.audit()
            finally:
                sc.evaluator.cache_clear()
        self.assertEqual(len(sc.audit()), 12)

    def test_single_replacement_and_no_historical_source_reuse(self) -> None:
        history = "\n".join(path.read_text(encoding="utf-8") for path in HISTORICAL_CASES)
        for pair in sc.PAIRS:
            case = pair.case
            self.assertEqual((case.helper + case.service).count(case.repair_old), 1)
            self.assertNotIn(case.helper.strip(), history)
            self.assertNotIn(case.requirement, history)
            self.assertTrue(case.service.startswith("import logic\n"))
        self.assertTrue(set(sc.BY_KEY).isdisjoint({f"C{n:02d}" for n in range(13)} | {"MV01", "MV02", "JC01"}))

    def test_references_do_not_read_candidate_code(self) -> None:
        text = (HERE / "study_references.py").read_text(encoding="utf-8")
        self.assertNotIn("import logic", text)
        self.assertNotIn("study_cases", text)


class Packets(unittest.TestCase):
    def test_prompts_match_historical_bytes(self) -> None:
        prompts = cast(Object, json.loads(HISTORICAL_PROMPTS.read_text(encoding="utf-8")))
        self.assertEqual(sp.SYSTEM, prompts["system"])
        self.assertEqual(sp.GENERALIST, prompts["generalist"])
        self.assertEqual(list(sp.SPECIALISTS), prompts["specialists"])
        intent = cast(Object, json.loads(HISTORICAL_PACKET.read_text(encoding="utf-8")))
        historical = cast(list[Object], cast(Object, cast(Object, intent["packet"])["payload"])["messages"])
        self.assertTrue(cast(str, historical[1]["content"]).startswith(sp.REVIEW_GUIDANCE + sp.COMMON + sp.NATIVE_CONTRACT + sp.GENERALIST + "\n"))
        self.assertEqual(historical[0]["content"], sp.SYSTEM)

    def test_schedule_is_balanced_paired_and_bounded(self) -> None:
        schedule = sp.schedule()
        self.assertEqual(len(schedule), 384)
        cells: dict[tuple[str, str, bool, str], list[int]] = {}
        for p in schedule:
            cells.setdefault((p.model, p.pair, p.repaired, p.arm), []).append(p.reviewer)
            self.assertLessEqual(p.input_byte_bound, sp.INPUT_TOKEN_CAP)
        self.assertEqual(len(cells), 96)
        self.assertTrue(all(sorted(v) == [0, 1, 2, 3] for v in cells.values()))
        self.assertEqual(len({p.body_sha256 for p in schedule}), 384)
        for p in schedule:
            twin = next(q for q in schedule if (q.model, q.pair, q.repaired, q.reviewer) == (p.model, p.pair, p.repaired, p.reviewer) and q.arm != p.arm)
            self.assertEqual(p.seed, twin.seed)
        firsts = [schedule[i].model for i in range(0, 384, 2)]
        self.assertEqual(firsts.count("gemma"), 96)
        OBSERVED["schedule_sha256"] = digest(sp.schedule_record())
        OBSERVED["max_input_byte_bound"] = max(p.input_byte_bound for p in schedule)

    def test_arm_prompts_differ_only_by_role_sentence(self) -> None:
        pair = sc.BY_KEY["N07"]
        generalist = sp.payload(sp.MODELS[0], pair, False, "generalist", 2)
        specialist = sp.payload(sp.MODELS[0], pair, False, "specialist", 2)
        g, s = cast(list[Object], generalist["messages"]), cast(list[Object], specialist["messages"])
        self.assertEqual(cast(str, g[1]["content"]).replace(sp.GENERALIST, sp.SPECIALISTS[2]), s[1]["content"])
        self.assertEqual({k: v for k, v in generalist.items() if k != "messages"}, {k: v for k, v in specialist.items() if k != "messages"})

    def test_packets_hide_answer_key_and_labels(self) -> None:
        for p in sp.schedule():
            body = sp.body_bytes(sp.position_payload(p)).decode()
            pair = sc.BY_KEY[p.pair]
            for secret in (pair.case.defect, pair.case.key, pair.case.title, "repaired", "faulty", "specialist", "generalist", "D1"):
                self.assertNotIn(secret, body)
            if not p.repaired:
                self.assertNotIn(canonical(pair.case.repair_new), canonical(body))
            provider = cast(Object, json.loads(body)["provider"])
            self.assertEqual(provider["only"], [sp.MODEL_BY_KEY[p.model].endpoint])
            self.assertIs(provider["allow_fallbacks"], False)


class Reports(unittest.TestCase):
    def raw(self, content: str, finish: str = "stop") -> Object:
        return {"choices": [{"finish_reason": finish, "message": {"content": content}}]}

    def test_strict_parser_accepts_contract_and_rejects_deviations(self) -> None:
        good = sr.report(self.raw(report_text("block", [{"claim": "x", "input": {"values": []}, "expected": None}])))
        self.assertEqual((good.status, good.verdict, len(good.findings)), ("observed", "block", 1))
        cases = {
            "verdict_findings_inconsistent": report_text("clear", [{"claim": "x", "input": None, "expected": None}]),
            "duplicate_json_key": '{"verdict":"clear","verdict":"block","findings":[],"style_notes":""}',
            "nonfinite_json_number": '{"verdict":"clear","findings":[],"style_notes":"","x":NaN}',
            "report_fields": canonical({"verdict": "clear", "findings": [], "style_notes": "", "extra": 1}),
            "claim_text": report_text("block", [{"claim": "  ", "input": None, "expected": None}]),
            "finding_fields": report_text("block", [{"claim": "x", "input_json": "", "expected_json": ""}]),
            "report_byte_cap": report_text("clear", []) + " " * 40000,
        }
        for reason, text in cases.items():
            parsed = sr.report(self.raw(text))
            self.assertEqual((parsed.status, parsed.reason), ("invalid_report", reason))
        clear_with_finding = sr.report(self.raw(cases["verdict_findings_inconsistent"]))
        self.assertIs(clear_with_finding.raw_block, False)
        truncated = sr.report(self.raw(report_text("block", [{"claim": "x", "input": None, "expected": None}]), "length"))
        self.assertEqual((truncated.status, truncated.raw_block), ("invalid_report", True))
        self.assertIsNone(sr.report(self.raw("not json")).raw_block)

    def test_witness_stages_are_mechanical_and_never_corrected(self) -> None:
        f = FAILURE_BY_PAIR["N10"]
        def grade(inp: JSON, exp: JSON, repaired: bool = False) -> str:
            return sr.witness("N10", repaired, sr.Finding("c", inp, exp)).status

        self.assertEqual(grade(f["input"], f["expected"]), "demonstrated")
        self.assertEqual(grade(f["input"], f["expected"], True), "candidate_passes")
        self.assertEqual(grade(f["input"], [6]), "wrong_expected")
        self.assertEqual(grade({"values": [5, 6, 7], "start": 2, "stop": 9}, []), "out_of_domain")
        self.assertEqual(grade({"values": [5, 6], "start": True, "stop": 1}, []), "out_of_domain")
        self.assertEqual(grade(None, None), "no_witness")
        self.assertEqual(grade(None, [1]), "malformed")
        floats = sr.witness("N06", False, sr.Finding("c", {"count": 0, "capacity": 1}, 0.0))
        self.assertEqual((floats.status, floats.input_exposes_fault), ("wrong_expected", True))

    def test_catalog_preflight_fails_closed(self) -> None:
        model = sp.MODELS[0]
        checked = sr.endpoint(model, listing(model))
        self.assertEqual(checked["full_envelope_bound_usd"], "0.0049152")
        bad: dict[str, Object] = {
            "pinned_endpoint_absent_or_ambiguous": {"data": {"endpoints": [catalog_row(model), catalog_row(model)]}},
            "catalog_version_changed": listing(model, name="DeepInfra | google/gemma-4-31b-it-20990101"),
            "catalog_precision_claim_changed": listing(model, quantization="fp4"),
            "catalog_status": listing(model, status=-2),
            "catalog_required_parameters": listing(model, supported_parameters=["max_tokens"]),
            "catalog_price_ceiling": listing(model, pricing={"prompt": "0.0000003", "completion": "0.0000004"}),
            "catalog_extra_fee": listing(model, pricing={"prompt": "0.0000001", "completion": "0.0000004", "request": "0.001"}),
            "catalog_full_envelope_exceeds_reservation": listing(model, pricing={"prompt": "0.00000025", "completion": "0.000001",
                                                                               "input_cache_write": "0.0000009"}),
            "catalog_identity": listing(model, provider_name="Crusoe"),
        }
        for reason, value in bad.items():
            with self.assertRaisesRegex(sr.Invalid, reason):
                sr.endpoint(model, value)

    def test_identity_violations_are_rejected(self) -> None:
        model = sp.MODELS[1]
        raw = cast(Object, json.loads(completion(3, model, report_text("clear", []))))
        self.assertEqual(sr.identity(model, raw, frozenset()).reasoning_status, "reported_zero")
        mutations: dict[str, Callable[[Object], None]] = {
            "generation_id_reused": lambda r: None,
            "reported_model_mismatch": lambda r: r.update(model="nvidia/other"),
            "reported_provider_mismatch": lambda r: r.update(provider="Crusoe"),
            "non_normal_tier": lambda r: r.update(service_tier="priority"),
            "reasoning_control_violated": lambda r: cast(Object, r["usage"]).update(reasoning_tokens=3),
            "reported_cost_exceeds_reservation": lambda r: cast(Object, r["usage"]).update(cost=0.02),
            "usage_total_mismatch": lambda r: cast(Object, r["usage"]).update(total_tokens=1),
            "invalid_or_over_cap_token_count": lambda r: cast(Object, r["usage"]).update(completion_tokens=5000),
            "tool_or_reasoning_output": lambda r: cast(Object, cast(list[Object], r["choices"])[0]["message"]).update(reasoning="x"),
        }
        for reason, mutate in mutations.items():
            changed = cast(Object, json.loads(canonical(raw)))
            mutate(changed)
            seen: frozenset[str] = frozenset({cast(str, raw["id"])}) if reason == "generation_id_reused" else frozenset()
            with self.assertRaisesRegex(sr.Invalid, reason):
                sr.identity(model, changed, seen)


class Authority(unittest.TestCase):
    def test_prepare_requires_matching_authority_and_review(self) -> None:
        root = scratch()
        try:
            authorization, review, extras = fixtures()
            attempts: dict[str, tuple[Object, Object, list[Object], bool]] = {
                "explicit_authority_required": ({**authorization, "execution_authorized": False}, review, extras, True),
                "authorization_scope_mismatch": ({**authorization, "scope": {**sl.scope_record(), "maximum_completion_posts": 385}}, review, extras, True),
                "authorization_apparatus_mismatch": ({**authorization, "apparatus_sha256": "0" * 64}, review, extras, True),
                "authorization_review_mismatch": (authorization, {**review, "record": "changed"}, extras, True),
                "independent_review_incomplete": fixtures(implementing_agent=True)[:2] + (extras, True),
                "fixture_live_boundary_or_kind": (authorization, review, extras, False),
            }
            for reason, (auth, rev, rows, offline) in attempts.items():
                layout = sl.Layout(root / reason)
                with self.assertRaises(sl.Stopped) as caught:
                    sl.prepare(layout, auth, rev, rows, offline=offline, controls=None)
                if reason != "fixture_live_boundary_or_kind":
                    self.assertEqual(str(caught.exception), reason)
                self.assertFalse(layout.root.exists())
        finally:
            shutil.rmtree(root)

    def test_authorization_template_binds_digests_but_grants_nothing(self) -> None:
        authorization, review, extras = fixtures()
        template = sl.authorization_template(review, extras)
        bound = ("scope", "apparatus_sha256", "review_sha256", "additional_account_sha256")
        self.assertEqual(canonical({k: template[k] for k in bound}), canonical({k: authorization[k] for k in bound}))
        self.assertEqual((template["kind"], template["execution_authorized"], template["authority_record"]),
                         ("operator_authorization", False, ""))
        root = scratch()
        try:
            for offline in (True, False):
                layout = sl.Layout(root / str(offline))
                with self.assertRaisesRegex(sl.Stopped, "explicit_authority_required"):
                    sl.prepare(layout, template, review, extras, offline=offline, controls=None)
                self.assertFalse(layout.root.exists())
        finally:
            shutil.rmtree(root)

    def test_budget_boundary_is_exact_and_fails_closed(self) -> None:
        headroom = sl.CEILING_USD - sl.CARRIED_USD - sl.BATCH_HOLD_USD
        self.assertEqual(headroom, Decimal("45.637581065"))
        root = scratch()
        try:
            for amount, ok in ((headroom, True), (headroom + Decimal("0.000000001"), False)):
                extra: Object = {"kind": "non_subscription_charge_or_hold", "record": "authored", "charged_or_reserved_usd": str(amount)}
                authorization, review, extras = fixtures([extra])
                layout = sl.Layout(root / str(ok))
                if ok:
                    sl.prepare(layout, authorization, review, extras, offline=True, controls=None)
                    self.assertTrue(layout.plan.exists())
                else:
                    with self.assertRaisesRegex(sl.Stopped, "workflow_budget_exhausted"):
                        sl.prepare(layout, authorization, review, extras, offline=True, controls=None)
                    self.assertFalse(layout.root.exists())
            OBSERVED["budget"] = {"carried": str(sl.CARRIED_USD), "hold": str(sl.BATCH_HOLD_USD), "headroom_after_hold": str(headroom)}
        finally:
            shutil.rmtree(root)

    def test_live_mode_refuses_fixture_plan_and_replacement_transport(self) -> None:
        with prepared() as (layout, counter, provider):
            with self.assertRaisesRegex(sl.Stopped, "fixture_live_boundary"):
                sl.verify(layout, offline=False)
            with self.assertRaisesRegex(sl.Stopped, "live_transport_not_replaceable"):
                sl.execute(layout, provider, offline=False)
            with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}), self.assertRaisesRegex(sl.Stopped, "managed_credential_absent"):
                sl.execute(layout, None, offline=False)
            self.assertEqual(dispatches(counter), [])
            self.assertFalse(layout.run.exists())

    def test_changed_plan_or_source_refuses_execution(self) -> None:
        with prepared() as (layout, counter, provider):
            original = layout.plan.read_bytes()
            os.chmod(layout.plan, 0o600)
            layout.plan.write_bytes(original.replace(b'"offline_fixture":true', b'"offline_fixture":true '))
            with self.assertRaisesRegex(sl.Stopped, "plan_changed"):
                sl.execute(layout, provider, offline=True)
            layout.plan.write_bytes(original)
            with mock.patch.object(sl, "apparatus", return_value={**apparatus(), "protected_trees_sha256": "0" * 64}), \
                    self.assertRaisesRegex(sl.Stopped, "bound_source_or_history_changed"):
                sl.execute(layout, provider, offline=True)
            self.assertEqual(dispatches(counter), [])
            self.assertFalse(layout.run.exists())


class Wire(unittest.TestCase):
    def test_network_is_absent_in_test_namespace(self) -> None:
        self.assertEqual([name for _, name in socket.if_nameindex()], ["lo"])
        with open(os.devnull, "wb") as sink:
            with self.assertRaises(OSError):
                sl.https(sl.Wire("GET", sl.CATALOG_PATHS["gemma"], None, 5), sink)
            with self.assertRaisesRegex(sl.Stopped, "unapproved_route"):
                sl.https(sl.Wire("GET", "/api/v1/generation?id=gen-x", None, 5), sink)

    def test_guard_refuses_wrong_route_or_body_without_dispatch(self) -> None:
        root = scratch()
        try:
            counter = root / "count"
            provider = FakeProvider(counter)
            planned = sp.body_bytes(sp.position_payload(sp.schedule()[0]))
            approved = sl.Wire("POST", sl.COMPLETION_PATH, planned, 10)
            for name, wire in (("body", sl.Wire("POST", sl.COMPLETION_PATH, planned + b" ", 10)),
                               ("path", sl.Wire("POST", sl.API_PREFIX + "/completions", planned, 10)),
                               ("method", sl.Wire("GET", sl.COMPLETION_PATH, None, 10))):
                folder = root / name
                folder.mkdir()
                with self.assertRaises(sl.RequestFailed) as caught:
                    sl.request(provider, wire, approved.sha256(), folder)
                self.assertEqual(caught.exception.details.get("reason"), "wire_guard_refused")
                self.assertFalse((folder / "dispatch.json").exists())
            self.assertEqual(dispatches(counter), [])
            folder = root / "once"
            folder.mkdir()
            sl.request(provider, approved, approved.sha256(), folder)
            with self.assertRaisesRegex(sl.Stopped, "existing_operation_artifact"):
                sl.request(provider, approved, approved.sha256(), folder)
            # Bypass the parent precheck: the worker's exclusive dispatch token alone must refuse a resend.
            (folder / "handoff.json").unlink()
            (folder / "response.body").unlink()
            process = multiprocessing.get_context("fork").Process(target=sl.worker, args=(provider, approved, approved.sha256(), folder, os.getpid()))
            process.start()
            process.join(30)
            refused = sl.load(folder / "handoff.json")
            self.assertEqual((refused.get("error_type"), refused.get("phase"), refused.get("storage_error")),
                             ("StorageFailure", "dispatch_token", "FileExistsError"))
            self.assertTrue(sl.systemic(refused))
            self.assertEqual(len(dispatches(counter)), 1)
        finally:
            shutil.rmtree(root)

    def test_watchdog_kills_worker_and_preserves_partial_and_error_bodies(self) -> None:
        root = scratch()
        try:
            counter = root / "count"
            positions = sp.schedule()
            for index, behavior in ((0, "sleep"), (1, "http503"), (2, "too_large"), (3, "secret_error")):
                folder = root / str(index)
                folder.mkdir()
                body = sp.body_bytes(sp.position_payload(positions[index]))
                wire = sl.Wire("POST", sl.COMPLETION_PATH, body, 1)
                started = time.monotonic()
                with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "CONTROL-NOT-A-KEY"}), self.assertRaises(sl.RequestFailed) as caught:
                    sl.request(FakeProvider(counter, {index: behavior}), wire, wire.sha256(), folder)
                details = caught.exception.details
                if behavior == "sleep":
                    self.assertEqual(details["error_type"], "RequestWatchdog")
                    self.assertLess(time.monotonic() - started, 10)
                elif behavior == "http503":
                    self.assertEqual((details["http_status"], details["retry_after"]), (503, "7"))
                    self.assertTrue((folder / "error.body").exists())
                elif behavior == "too_large":
                    self.assertEqual(details["error_type"], "ResponseTooLarge")
                    self.assertEqual((folder / "response.body").stat().st_size, sl.RESPONSE_BYTE_CAP)
                else:
                    self.assertIs(details["error_body_saved"], False)
                    self.assertFalse((folder / "error.body").exists())
                self.assertTrue((folder / "dispatch.json").exists())
                self.assertFalse(sl.systemic(details))
            self.assertEqual(len(dispatches(counter)), 4)
            for status, expected in ((401, True), (402, True), (400, True), (429, False), (500, False)):
                self.assertIs(sl.systemic({"error_type": "HTTPStatus", "http_status": status}), expected)
            self.assertTrue(sl.systemic({"error_type": "SSLCertVerificationError"}))
            self.assertTrue(sl.systemic({"error_type": "WorkerHandoffFailure"}))
        finally:
            shutil.rmtree(root)


class Execution(unittest.TestCase):
    def test_transient_failures_continue_then_systemic_stop_preserves_everything(self) -> None:
        behaviors = {1: "http503", 2: "no_id", 4: "model_mismatch"}
        with prepared(behaviors) as (layout, counter, provider):
            with self.assertRaisesRegex(sl.Stopped, "identity_or_control_violation:reported_model_mismatch"):
                sl.execute(layout, provider, offline=True, pause=lambda _: None)
            sent = dispatches(counter)
            self.assertEqual([m for m, _, _ in sent], ["GET", "GET", "POST", "POST", "POST", "POST", "POST"])
            self.assertEqual(len({h for _, _, h in sent[2:]}), 5)
            stop = sl.load(layout.run / "stop.json")
            self.assertIs(stop["restart_authorized"], False)
            self.assertTrue((layout.run / "pos-004/response.body").exists() and (layout.run / "pos-004/failure.json").exists())
            _, rows = sl.readback(layout, offline=True)
            states = [(r.state, r.missing_reason) for r in rows[:6]]
            self.assertEqual(states, [("observed", None), ("missing", "failed_operation"), ("missing", "failed_operation"),
                                      ("observed", None), ("missing", "failed_operation"), ("missing", "never_dispatched")])
            with self.assertRaisesRegex(sl.Stopped, "one_shot_restart_refused"):
                sl.execute(layout, provider, offline=True)
            self.assertEqual(len(dispatches(counter)), 7)
            OBSERVED["systemic_stop_dispatches"] = len(sent)

    def test_failure_breaker_and_crash_window_never_resend(self) -> None:
        with prepared({0: "http429", 1: "http500", 2: "http502"}) as (layout, counter, provider):
            with self.assertRaisesRegex(sl.Stopped, "failure_breaker"):
                sl.execute(layout, provider, offline=True, pause=lambda _: None)
            self.assertEqual(len(dispatches(counter)), 5)
        with prepared({0: "crash"}) as (layout, counter, provider):
            with self.assertRaises(sl.RequestFailed) as caught:
                sl.execute(layout, provider, offline=True, pause=lambda _: None)
            self.assertEqual(caught.exception.details["error_type"], "WorkerHandoffFailure")
            self.assertIs(caught.exception.details["dispatched"], True)
            _, rows = sl.readback(layout, offline=True)
            self.assertEqual((rows[0].state, rows[0].missing_reason), ("missing", "failed_operation"))
            self.assertEqual(len(dispatches(counter)), 3)
        with prepared() as (layout, counter, provider):
            os.mkdir(layout.run)
            with self.assertRaisesRegex(sl.Stopped, "one_shot_restart_refused"):
                sl.execute(layout, provider, offline=True)
            self.assertEqual(dispatches(counter), [])

    def test_catalog_or_reasoning_violation_stops_before_scoring(self) -> None:
        with prepared() as (layout, counter, _):
            bad = FakeProvider(counter, catalog={"gemma": listing(sp.MODELS[0], status=-2), "nemotron": listing(sp.MODELS[1])})
            with self.assertRaisesRegex(sl.Stopped, "catalog_preflight_failed"):
                sl.execute(layout, bad, offline=True)
            self.assertEqual([m for m, _, _ in dispatches(counter)], ["GET"])
        with prepared({0: "reasoning"}) as (layout, counter, provider):
            with self.assertRaisesRegex(sl.Stopped, "reasoning_control_violated"):
                sl.execute(layout, provider, offline=True)
            self.assertEqual(len(dispatches(counter)), 3)

    def test_concurrent_lease_and_wall_cap(self) -> None:
        with prepared() as (layout, counter, provider):
            with sl.lease(layout), self.assertRaisesRegex(sl.Stopped, "concurrent_execution_refused"):
                sl.execute(layout, provider, offline=True)
            ticks = iter([0.0, sl.RUN_WALL_CAP_SECONDS - sl.COMPLETION_WATCHDOG_SECONDS, sl.RUN_WALL_CAP_SECONDS - sl.COMPLETION_WATCHDOG_SECONDS + 0.5, 1e9, 1e9])
            with self.assertRaisesRegex(sl.Stopped, "run_wall_cap_reached"):
                sl.execute(layout, provider, offline=True, pause=lambda _: None, clock=lambda: next(ticks))
            sent = dispatches(counter)
            self.assertEqual([m for m, _, _ in sent], ["GET", "GET", "POST"])
            self.assertFalse((layout.run / "pos-001").exists())
            self.assertIs(sl.load(layout.run / "stop.json")["restart_authorized"], False)

    def test_full_offline_pipeline_counts_exact_dispatches_and_replays(self) -> None:
        behaviors = {next(p.index for p in sp.schedule() if p.model == "nemotron" and p.pair == "N03" and not p.repaired): "http503"}
        with prepared(behaviors) as (layout, counter, provider):
            started = time.monotonic()
            sl.execute(layout, provider, offline=True, pause=lambda _: None)
            sent = dispatches(counter)
            self.assertEqual(sum(m == "GET" for m, _, _ in sent), 2)
            self.assertEqual(sorted(h for m, _, h in sent if m == "POST"), sorted(p.body_sha256 for p in sp.schedule()))
            self.assertEqual(len(list(layout.run.glob("pos-*/dispatch.json"))), 384)
            _, rows = sl.readback(layout, offline=True)
            self.assertEqual(sum(r.state == "observed" for r in rows), 383)
            tampered = layout.run / "pos-010/response.body"
            original = tampered.read_bytes()
            os.chmod(tampered, 0o600)
            tampered.write_bytes(original + b" ")
            with self.assertRaisesRegex(sl.Stopped, "observation_bytes_changed"):
                sl.readback(layout, offline=True)
            tampered.write_bytes(original)
            (layout.run / "pos-011/extra.json").write_text("{}")
            with self.assertRaisesRegex(sl.Stopped, "unexpected_operation_artifact"):
                sl.readback(layout, offline=True)
            (layout.run / "pos-011/extra.json").unlink()

            queue = sj.prepare_queue(layout, offline=True)
            self.assertEqual(queue["claims"], 13)
            for path in sorted(layout.judge.glob("request-*.json")):
                text = path.read_text(encoding="utf-8")
                request = sr.obj(sr.strict_json(text))
                for claim in cast(list[Object], request["claims"]):
                    self.assertEqual(set(claim), {"binding", "candidate_sources", "requirement", "domain", "allowed_inputs", "original_claim"})
                for label in ("gemma", "nemotron", "specialist", "generalist", '"reviewer', "seed", "gen-offline", "repaired", "faulty",
                              '"expected"', '"input"', "pos-", "N0", "N1", "D1"):
                    self.assertNotIn(label, text)
                pairs = [(next(p.case.key for p in sc.PAIRS if p.case.requirement == c["requirement"]), c["candidate_sources"])
                         for c in cast(list[Object], request["claims"])]
                for key in {k for k, _ in pairs}:
                    self.assertEqual(len({canonical(s) for k, s in pairs if k == key}), 1, "twins share a batch")
            sj.execute_judging(layout, fake_judge(authored_spec), {"authored_offline_fixture": True}, offline=True, pause=lambda _: None)
            with self.assertRaisesRegex(sl.Stopped, "one_shot_judge_restart_refused"):
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True)
            judged, summary = sj.assessments(layout, offline=True)
            plan, rows = sl.readback(layout, offline=True)
            result = sa.analyze(rows, judged, summary, sl.accounting(layout, plan))
            gemma, nemotron = cast(list[Object], result["models"])
            self.assertEqual(gemma["interpretation"], "false_block_limit_failed")
            self.assertEqual(cast(Object, cast(Object, gemma["C"])["primary"])["specialist_only"], 12)
            self.assertEqual(cast(Object, cast(Object, gemma["D"])["primary"])["net_cases"], 12)
            self.assertEqual(cast(Object, gemma["repaired_false_blocks"])["specialist"], 1)
            self.assertEqual(nemotron["interpretation"], "inconclusive_incomplete")
            self.assertEqual(cast(Object, nemotron["C"])["unknown_pairs"], 1)
            self.assertIsNone(cast(Object, nemotron["C"])["primary"])
            OBSERVED["pipeline"] = {"dispatches": len(sent), "seconds_rounded": round(time.monotonic() - started),
                                    "claims": queue["claims"], "batches": len(cast(list[JSON], queue["batches"])),
                                    "interpretations": [gemma["interpretation"], nemotron["interpretation"]]}


class Judging(unittest.TestCase):
    def test_batches_separate_twins_and_respect_size(self) -> None:
        claims = [sc.claim(p.case.key, repaired, f"claim {n}") for p in sc.PAIRS for repaired in (False, True) for n in range(5)]
        planned = sj.batches(claims)
        self.assertEqual(sum(len(b) for b in planned), 120)
        self.assertTrue(all(len(b) <= 8 for b in planned))
        for batch in planned:
            keys = [(c.case.key, c.repaired) for c in batch]
            self.assertEqual(len({k for k, _ in keys}), len({k for k in keys}))
        self.assertEqual([[c.binding for c in b] for b in planned], [[c.binding for c in b] for b in sj.batches(list(reversed(claims)))])
        self.assertLessEqual(len(sj.batches([sc.claim("N01", False, str(n)) for n in range(1536)])), sl.MAX_JUDGE_POSTS)

    def test_judge_failures_become_missing_not_invalid(self) -> None:
        with prepared() as (layout, _, provider):
            sl.execute(layout, provider, offline=True, pause=lambda _: None)
            queue = sj.prepare_queue(layout, offline=True)
            sj.execute_judging(layout, fake_judge(authored_spec, {0}), {}, offline=True, pause=lambda _: None)
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 1)
            missing = {a.binding for a in judged.values() if a.outcome == contract.Outcome.MISSING}
            self.assertEqual(missing, set(cast(list[list[str]], queue["batches"])[0]))
            self.assertFalse(any(a.outcome == contract.Outcome.INVALID for a in judged.values() if a.binding in missing))
            plan, rows = sl.readback(layout, offline=True)
            gemma = cast(list[Object], sa.analyze(rows, judged, summary, sl.accounting(layout, plan))["models"])[0]
            self.assertEqual(gemma["interpretation"], "inconclusive_incomplete")
            self.assertGreater(cast(int, cast(Object, gemma["C"])["unknown_pairs"]), 0)

    def test_authorization_failure_stops_judging_immediately(self) -> None:
        with prepared() as (layout, _, provider):
            sl.execute(layout, provider, offline=True, pause=lambda _: None)
            sj.prepare_queue(layout, offline=True)
            with self.assertRaisesRegex(sl.Stopped, "judge_systemic_failure"):
                sj.execute_judging(layout, fake_judge(authored_spec, {0}, 401), {}, offline=True, pause=lambda _: None)
            self.assertFalse((layout.judge / "run/batch-001").exists())


class Analysis(unittest.TestCase):
    witness = sr.Witness("demonstrated", True)
    none = sr.Witness("no_witness", None)

    def panel(self, members: list[sa.Member], repaired: bool = False) -> sa.Panel:
        return sa.Panel("gemma", "N01", repaired, "specialist", tuple(members))

    def member(self, *claims: sa.Claimed, state: str = "observed", raw: bool | None = None, verdict: str | None = None) -> sa.Member:
        block = bool(claims) if raw is None else raw
        return sa.Member(cast(Literal["observed", "invalid_report", "missing"], state), block if state != "missing" else None,
                         verdict or ("block" if claims else "clear") if state == "observed" else None, claims)

    def test_panel_rules_keep_unknowns_unknown(self) -> None:
        full = sa.Claimed("a", sa.FULL, self.witness)
        unresolved = sa.Claimed("b", contract.Outcome.UNRESOLVED, self.witness)
        invalid = sa.Claimed("c", sa.INVALID, self.witness)
        clear, missing = self.member(), self.member(state="missing")
        self.assertEqual(self.panel([self.member(full, unresolved), clear, clear, missing]).recognition({sa.FULL}, demonstrated=False), 1)
        self.assertIsNone(self.panel([self.member(full, unresolved), clear, clear, missing]).recognition({sa.FULL}, demonstrated=False, strict=True))
        self.assertIsNone(self.panel([self.member(unresolved), clear, clear, clear]).recognition({sa.FULL}, demonstrated=False))
        self.assertEqual(self.panel([self.member(invalid), clear, clear, clear]).recognition({sa.FULL}, demonstrated=False), 0)
        self.assertIsNone(self.panel([clear, clear, clear, missing]).recognition({sa.FULL}, demonstrated=False))
        self.assertEqual(self.panel([clear, clear, clear, clear]).recognition({sa.FULL}, demonstrated=False), 0)

    def test_assisted_support_cannot_earn_demonstration(self) -> None:
        judged_full_without_witness = sa.Claimed("a", sa.FULL, self.none)
        invalid_with_demo = sa.Claimed("b", sa.INVALID, self.witness)
        clear = self.member()
        panel = self.panel([self.member(judged_full_without_witness, invalid_with_demo), clear, clear, clear])
        self.assertEqual(panel.recognition({sa.FULL}, demonstrated=False), 1)
        self.assertEqual(panel.recognition({sa.FULL}, demonstrated=True), 0)
        unresolved_demo = sa.Claimed("c", contract.Outcome.MISSING, self.witness)
        self.assertIsNone(self.panel([self.member(judged_full_without_witness, unresolved_demo), clear, clear, clear])
                          .recognition({sa.FULL}, demonstrated=True))

    def test_missing_report_is_not_a_synthetic_clear(self) -> None:
        clear = self.member()
        with_missing = self.panel([clear, clear, clear, self.member(state="missing")], repaired=True)
        with_clear = self.panel([clear, clear, clear, clear], repaired=True)
        self.assertEqual((with_missing.false_block(), with_missing.decision()), (None, "unknown"))
        self.assertEqual((with_clear.false_block(), with_clear.decision()), (0, "cleared"))
        invalid = self.member(state="invalid_report", raw=True)
        self.assertEqual(self.panel([clear, clear, clear, invalid], repaired=True).false_block(), 1)
        unknown_verdict = sa.Member("invalid_report", None, None, ())
        self.assertIsNone(self.panel([clear, clear, clear, unknown_verdict], repaired=True).false_block())
        abstain = self.member(verdict="abstain")
        self.assertEqual(self.panel([clear, clear, clear, abstain], repaired=True).decision(), "undecided")
        rows_missing = [(1, 0)] * 6 + [(0, 0)] * 5 + [(None, 0)]
        rows_clear = [(1, 0)] * 6 + [(0, 0)] * 6
        missing_result, clear_result = sa.contrast(rows_missing), sa.contrast(rows_clear)
        self.assertIsNone(missing_result["primary"])
        self.assertIsNotNone(clear_result["primary"])
        self.assertEqual(missing_result["unknown_pairs"], 1)
        self.assertNotEqual(canonical(missing_result["bound_favoring_specialists"]), canonical(clear_result["primary"]))

    def test_exact_intervals_and_sign_test(self) -> None:
        lower, upper = sa.clopper_pearson(0, 12, sa.MARGINAL_TAIL)
        self.assertEqual(lower, 0.0)
        self.assertAlmostEqual(upper, 1 - 0.0125 ** (1 / 12), places=9)
        lower, upper = sa.clopper_pearson(12, 12, sa.MARGINAL_TAIL)
        self.assertAlmostEqual(lower, 0.0125 ** (1 / 12), places=9)
        self.assertEqual(upper, 1.0)
        low, high = sa.clopper_pearson(5, 12, 0.025)
        # Defining equations, evaluated exactly with rationals at the returned limits.
        self.assertAlmostEqual(sa.binomial_tail_at_least(5, 12, Fraction(low)), 0.025, places=9)
        self.assertAlmostEqual(1 - sa.binomial_tail_at_least(6, 12, Fraction(high)), 0.025, places=9)
        self.assertEqual((round(low, 4), round(high, 4)), (0.1517, 0.7233))
        self.assertEqual(sa.sign_test(0, 0), 1.0)
        self.assertAlmostEqual(sa.sign_test(6, 0), 0.03125)
        smallest = next(b for b in range(13) if cast(list[float], cast(Object, sa.contrast([(1, 0)] * b + [(0, 0)] * (12 - b))["primary"])["conservative_95_interval"])[0] > 0)
        OBSERVED["smallest_all_one_sided_b_excluding_zero"] = smallest
        self.assertEqual(smallest, 8)

    def test_decision_rule_branches(self) -> None:
        def result(rows: list[tuple[sa.Value, sa.Value]]) -> Object:
            return sa.contrast(rows)

        strong = result([(1, 0)] * 12)
        zero = result([(0, 0)] * 12)
        blocks: Object = {"specialist": 0, "generalist": 0, "unknown_specialist": 0, "unknown_generalist": 0}
        self.assertEqual(sa.interpret(strong, strong, blocks), "useful_pilot_signal")
        self.assertEqual(sa.interpret(strong, strong, {**blocks, "specialist": 2, "generalist": 3}), "false_block_limit_failed")
        self.assertEqual(sa.interpret(strong, zero, blocks), "recognition_only")
        self.assertEqual(sa.interpret(zero, strong, blocks), "demonstration_only")
        self.assertEqual(sa.interpret(zero, zero, blocks), "inconclusive")
        self.assertEqual(sa.interpret(zero, zero, {**blocks, "unknown_generalist": 1}), "inconclusive_incomplete")
        self.assertGreater(cast(list[float], cast(Object, zero["primary"])["conservative_95_interval"])[1], 2 / 12)


class Preservation(unittest.TestCase):
    def test_new_study_is_outside_frozen_trees_and_imports_write_no_bytecode(self) -> None:
        for protected in sl.PROTECTED:
            self.assertFalse(HERE.is_relative_to(protected))
            self.assertEqual(list(protected.rglob("__pycache__")), [])
        self.assertTrue(sys.dont_write_bytecode)
        self.assertEqual(sl.checksum(sl.CARRIED_RECORD), sl.CARRIED_RECORD_SHA256)
        self.assertEqual(sl.carried_account(), Decimal("0.522418935"))

    def test_isolated_mode_cli_inspects_and_refuses_unflagged_execution(self) -> None:
        isolated = {"PATH": os.environ.get("PATH", ""), "TMPDIR": os.environ.get("TMPDIR", "")}
        launcher = str(HERE / "study_launcher.py")
        shown = subprocess.run([sys.executable, "-I", "-B", launcher, "inspect"], capture_output=True, text=True,
                               check=False, timeout=300, env=isolated)
        self.assertEqual(shown.returncode, 0, shown.stderr[-2000:])
        record = cast(Object, json.loads(shown.stdout))
        self.assertEqual(record["apparatus_sha256"], digest(apparatus()))
        self.assertEqual((record["authority_inferred"], record["prepared"], record["run_started"]), (False, False, False))
        refused = subprocess.run([sys.executable, "-I", "-B", launcher, "execute"], capture_output=True, text=True,
                                 check=False, timeout=60, env=isolated)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("explicit live execution flag required", refused.stderr)
        self.assertFalse(sl.DEFAULT_LAYOUT.root.exists())

    def test_judge_wire_controls_in_hermes_runtime(self) -> None:
        self.assertTrue(HERMES_PYTHON.is_file(), "Hermes runtime python is required for judge-transport controls")
        done = subprocess.run([str(HERMES_PYTHON), "-I", "-B", str(HERE / "test_judge_wire.py")], capture_output=True, text=True,
                              check=False, timeout=300, env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""),
                                                             "TMPDIR": os.environ.get("TMPDIR", "")})
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        passed: list[JSON] = [*sorted(line.split(" ")[0] for line in done.stderr.splitlines() if line.endswith("... ok"))]
        OBSERVED["judge_wire_tests"] = passed
        self.assertGreaterEqual(len(passed), 6)


class ReviewCorrections(unittest.TestCase):
    """Regressions for review findings R1-R9 and parent findings P1-P2 (review/resolution.md)."""

    def batch_paths(self, layout: sl.Layout, pattern: str) -> list[str]:
        return sorted(p.parent.name for p in (layout.judge / "run").glob(pattern))

    def missing_batch(self, layout: sl.Layout, judged: dict[str, contract.Assessment], number: int) -> None:
        queue = sl.load(layout.judge / "queue.json")
        for binding in cast(list[list[str]], queue["batches"])[number]:
            self.assertEqual(judged[binding].outcome, contract.Outcome.MISSING)

    # R1 ------------------------------------------------------------------------------------
    def test_r1_judge_identity_or_tier_violation_is_rejected_stops_and_fails_replay(self) -> None:
        changes: tuple[Object, ...] = ({"observed_response_model": "unapproved-model"}, {"native_service_tier": "priority"},
                                       {"wire_reasoning_effort": "medium"}, {"wire_model": "other"})
        for change in changes:
            with completed() as layout:
                with self.assertRaisesRegex(sl.Stopped, "judge_systemic_failure"):
                    sj.execute_judging(layout, fake_judge(authored_spec, execution=change), {}, offline=True, pause=lambda _: None)
                self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
                self.assertEqual(sl.load(layout.judge / "run/batch-000/failure.json")["error_type"], "JudgeAcceptanceFailure")
                judged, summary = sj.assessments(layout, offline=True)
                self.assertEqual(summary["captured_batches"], 0)
                self.missing_batch(layout, judged, 0)
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            execution = layout.judge / "run/batch-001/execution.json"
            original = execution.read_bytes()
            execution.write_bytes(original.replace(b'"native_service_tier":"default"', b'"native_service_tier":"priority"'))
            with self.assertRaisesRegex(sl.Stopped, "judge_capture_changed"):
                sj.assessments(layout, offline=True)
        violations: tuple[Object, ...] = ({"error_type": "JudgeIdentityViolation", "reason": "observed_model"},
                                          {"error_type": "JudgeIdentityViolation", "reason": "service_tier"})
        for details in violations:
            self.assertTrue(sj.judge_systemic(details))
        route = cast(Object, sl.scope_record()["judge_route"])
        self.assertEqual((sj.JUDGE_REQUESTED_MODEL, sj.JUDGE_WIRE_MODEL, sj.JUDGE_REASONING_EFFORT),
                         (route["requested_model"], route["expected_wire_model"], route["reasoning_effort"]))

    # R2 ------------------------------------------------------------------------------------
    def test_r2_failed_capture_with_execution_record_becomes_missing(self) -> None:
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec, fail_after_capture={0}), {}, offline=True, pause=lambda _: None)
            folder = layout.judge / "run/batch-000"
            self.assertEqual(sl.load(folder / "execution.json")["status"], "capture_requires_investigation")
            self.assertEqual(sl.load(folder / "handoff.json")["status"], "failed")
            self.assertTrue((folder / "failure.json").exists())
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 1)
            self.missing_batch(layout, judged, 0)
            self.assertTrue(any(a.outcome == contract.Outcome.FULL for a in judged.values()))
            accepted = layout.judge / "run/batch-001/response.txt"
            os.chmod(accepted, 0o600)
            accepted.write_bytes(accepted.read_bytes() + b" ")
            with self.assertRaisesRegex(sl.Stopped, "judge_capture_changed"):
                sj.assessments(layout, offline=True)

    # R3 ------------------------------------------------------------------------------------
    def test_r3_crash_points_replay_as_missing_and_never_restart(self) -> None:
        def at(folder: str, name: str, position: int = 0) -> Callable[[tuple[object, ...]], bool]:
            return lambda args: len(args) > position and named(args[position]) == (folder, name)

        def kill_parent(index: int) -> None:
            if index == 1:
                os.kill(os.getppid(), signal.SIGKILL)
                time.sleep(20)

        cases: dict[str, tuple[Callable[[], AbstractContextManager[object]], dict[int, str], Callable[[int], None] | None, str, int, str | None]] = {
            "before_start": (crash_when(sl, "save_bytes", at("run", "start.json")), {}, None, "run_not_started", 0, None),
            "torn_start": (crash_when(os, "link", at("run", "start.json", 1)), {}, None, "run_not_started", 0, "run/.start.json.partial"),
            "torn_catalog_intent": (crash_when(os, "link", at("catalog-nemotron", "intent.json", 1)), {}, None, "never_dispatched", 0,
                                    "run/catalog-nemotron/.intent.json.partial"),
            "before_intent": (crash_when(sl, "save_bytes", at("pos-001", "intent.json")), {}, None, "interrupted_before_intent", 1, None),
            "torn_intent": (crash_when(os, "link", at("pos-001", "intent.json", 1)), {}, None, "interrupted_before_intent", 1,
                            "run/pos-001/.intent.json.partial"),
            "before_dispatch": (crash_when(sl, "request", lambda args: len(args) > 3 and Path(str(args[3])).name == "pos-001"), {}, None,
                                "interrupted_before_dispatch", 1, None),
            "torn_dispatch_token": (crash_when(os, "link", at("pos-001", "dispatch.json", 1)), {}, None, "failed_operation", 1,
                                    "run/pos-001/.dispatch.json.partial"),
            "parent_killed_after_dispatch": (no_patch, {}, kill_parent, "interrupted_after_dispatch", 2, None),
            "before_receipt": (crash_when(sl, "save_bytes", at("pos-001", "receipt.json")), {}, None, "interrupted_after_dispatch", 2, None),
            "torn_receipt": (crash_when(os, "link", at("pos-001", "receipt.json", 1)), {}, None, "interrupted_after_dispatch", 2,
                             "run/pos-001/.receipt.json.partial"),
            "torn_failure": (crash_when(os, "link", at("pos-001", "failure.json", 1)), {1: "http503"}, None, "interrupted_after_dispatch", 2,
                             "run/pos-001/.failure.json.partial"),
        }
        outcomes: Object = {}
        for name, (patches, behaviors, hook, reason, posts, partial) in cases.items():
            with prepared() as (layout, counter, _):
                provider = FakeProvider(counter, behaviors, hook=hook)
                code = run_until_crash(layout, provider, patches)
                self.assertNotEqual(code, 0, name)
                sent = dispatches(counter)
                self.assertEqual(sum(m == "POST" for m, _, _ in sent), posts, name)
                if partial is not None:
                    self.assertTrue((layout.root / partial).is_file(), name)
                _, rows = sl.readback(layout, offline=True)
                if posts == 0 and reason != "never_dispatched":
                    self.assertTrue(all((r.state, r.missing_reason) == ("missing", reason) for r in rows), name)
                elif reason == "never_dispatched":
                    self.assertTrue(all((r.state, r.missing_reason) == ("missing", "never_dispatched") for r in rows), name)
                else:
                    self.assertEqual(rows[0].state, "observed", name)
                    self.assertEqual((rows[1].state, rows[1].missing_reason), ("missing", reason), name)
                    self.assertTrue(all(r.missing_reason == "never_dispatched" for r in rows[2:]), name)
                with self.assertRaisesRegex(sl.Stopped, "one_shot_restart_refused"):
                    sl.execute(layout, provider, offline=True)
                self.assertEqual(len(dispatches(counter)), len(sent), name)
                outcomes[name] = rows[1].missing_reason if len(rows) > 1 else None
        OBSERVED["crash_point_reasons"] = outcomes

    def test_r3_p2_altered_committed_records_are_rejected_not_missing(self) -> None:
        with prepared({3: "http401"}) as (layout, _, provider):
            with self.assertRaises(sl.RequestFailed):
                sl.execute(layout, provider, offline=True, pause=lambda _: None)
            _, rows = sl.readback(layout, offline=True)
            self.assertEqual([r.state for r in rows[:4]], ["observed", "observed", "observed", "missing"])
            wrong_dispatch = canonical({"method": "DELETE", "host": "authored.invalid", "path": "/wrong", "wire_sha256": "wrong", "utc": "x"})

            def rewrite(relative: str, data: bytes | None) -> Callable[[], None]:
                path = layout.run / relative

                def apply() -> None:
                    if data is None:
                        path.unlink()
                    else:
                        if path.exists():
                            os.chmod(path, 0o600)
                        path.write_bytes(data)

                return apply

            receipt = (layout.run / "pos-000/receipt.json").read_bytes()
            mutations: dict[str, tuple[Callable[[], None], str]] = {
                "dispatch_replaced": (rewrite("pos-000/dispatch.json", wrong_dispatch.encode()), "dispatch_binding"),
                "catalog_dispatch_replaced": (rewrite("catalog-gemma/dispatch.json", wrong_dispatch.encode()), "dispatch_binding"),
                "dispatch_removed": (rewrite("pos-001/dispatch.json", None), "capture_without_dispatch"),
                "receipt_torn": (rewrite("pos-000/receipt.json", receipt[: len(receipt) // 2]), "committed_record_unreadable"),
                "handoff_changed": (rewrite("pos-002/handoff.json", b'{"status":"saved","sha256":"0","bytes":1}\n'), "observation_bytes_changed"),
                "failure_beside_receipt": (rewrite("pos-001/failure.json", b'{"error_type":"authored"}\n'), "receipt_and_failure_conflict"),
                "intent_changed": (rewrite("pos-002/intent.json", b'{"plan_sha256":"0","wire_sha256":"0","position":{}}\n'), "intent_binding"),
                "start_changed": (rewrite("start.json", b'{"plan_sha256":"0"}\n'), "start_binding"),
            }
            for name, (mutate, reason) in mutations.items():
                snapshot = scratch()
                try:
                    shutil.copytree(layout.root, snapshot / "copy", symlinks=True)
                    mutate()
                    with self.assertRaisesRegex(sl.Stopped, reason, msg=name):
                        sl.readback(layout, offline=True)
                finally:
                    shutil.rmtree(layout.root)
                    shutil.copytree(snapshot / "copy", layout.root, symlinks=True)
                    shutil.rmtree(snapshot)
            leftover = layout.run / "pos-000/.receipt.json.partial"
            os.link(layout.run / "pos-000/receipt.json", leftover)
            # A provisional first receipt cannot legitimately be followed by later operations.
            with self.assertRaisesRegex(sl.Stopped, "non_prefix_or_unpreflighted_execution"):
                sl.readback(layout, offline=True)

    # R4 ------------------------------------------------------------------------------------
    def test_r4_storage_failures_are_systemic_and_stop_before_another_post(self) -> None:
        for phase in ("response_sync", "response_write"):
            with prepared({1: "http401"}) as (layout, counter, provider):
                with storage_fault(phase), self.assertRaises(sl.RequestFailed):
                    sl.execute(layout, provider, offline=True, pause=lambda _: None)
                self.assertEqual(sum(m == "POST" for m, _, _ in dispatches(counter)), 1, phase)
                failure = sl.load(layout.run / "pos-000/failure.json")
                self.assertEqual((failure["error_type"], failure["phase"]), ("StorageFailure", phase))
                self.assertTrue(sl.systemic(failure))
                self.assertFalse((layout.run / "pos-001").exists())
                _, rows = sl.readback(layout, offline=True)
                self.assertEqual((rows[0].state, rows[0].missing_reason), ("missing", "failed_operation"))
        expectations: tuple[tuple[Object, bool], ...] = (
            ({"error_type": "OSError", "errno": "EIO"}, True), ({"error_type": "OSError", "errno": None}, True),
            ({"error_type": "OSError", "errno": "ENETUNREACH"}, False), ({"error_type": "TimeoutError"}, False),
            ({"error_type": "StorageFailure", "phase": "response_sync"}, True))
        for details, expected in expectations:
            self.assertIs(sl.systemic(details), expected, details)

    # R5 ------------------------------------------------------------------------------------
    def test_r5_judge_systemic_failures_stop_the_batch_loop(self) -> None:
        systemic: list[Object] = [
            {"error_type": "HTTPStatus", "http_status": 307}, {"error_type": "APIStatusError", "http_status": 405},
            {"error_type": "APIConnectionError", "guard_refused": True, "cause_chain": [{"type": "RuntimeError", "errno": None}]},
            {"error_type": "APIConnectionError", "tls_verification_failed": True,
             "cause_chain": [{"type": "ConnectError", "errno": None}, {"type": "SSLCertVerificationError", "errno": None}]},
            {"error_type": "APIConnectionError", "storage_failed": True, "cause_chain": []},
            {"error_type": "APIConnectionError", "cause_chain": [{"type": "RuntimeError", "errno": None}]},
            {"error_type": "OSError"}, {"error_type": "WorkerHandoffFailure"}]
        for details in systemic:
            self.assertTrue(sj.judge_systemic(details), details)
        transient: list[Object] = [{"error_type": "HTTPStatus", "http_status": 503}, {"error_type": "JudgeWatchdog"},
                                   {"error_type": "APIConnectionError", "cause_chain": [{"type": "ConnectError", "errno": None},
                                                                                        {"type": "gaierror", "errno": None}]}]
        for details in transient:
            self.assertFalse(sj.judge_systemic(details), details)
        for details in systemic[:3]:
            with completed() as layout:
                with self.assertRaisesRegex(sl.Stopped, "judge_systemic_failure"):
                    sj.execute_judging(layout, fake_judge(authored_spec, {0}, details=details), {}, offline=True, pause=lambda _: None)
                self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
                self.assertFalse((layout.judge / "run/end.json").exists())
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=503), {}, offline=True, pause=lambda _: None)
            self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000", "batch-001"])

    # R6 ------------------------------------------------------------------------------------
    def test_r6_bound_changes_during_judging_halt_further_calls(self) -> None:
        def edit_plan(layout: sl.Layout, at: int) -> Callable[[int, Path], None]:
            def hook(number: int, _: Path) -> None:
                if number == at:
                    with layout.plan.open("ab") as stream:
                        stream.write(b"\n")
            return hook

        with completed() as layout:
            with self.assertRaisesRegex(sl.Stopped, "plan_changed"):
                sj.execute_judging(layout, fake_judge(authored_spec, hook=edit_plan(layout, 0)), {}, offline=True, pause=lambda _: None)
            self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
            self.assertFalse((layout.judge / "run/end.json").exists())
        with completed() as layout:  # A change during the last batch blocks the end record.
            with self.assertRaisesRegex(sl.Stopped, "plan_changed"):
                sj.execute_judging(layout, fake_judge(authored_spec, hook=edit_plan(layout, 1)), {}, offline=True, pause=lambda _: None)
            self.assertFalse((layout.judge / "run/end.json").exists())
            self.assertTrue((layout.judge / "run/stop.json").exists())
        with completed() as layout:
            flag = layout.root / "source-changed.flag"
            original = sl.checksum

            def changed(path: Path) -> str:
                return "0" * 64 if path.name == "protocol.md" and flag.exists() else original(path)

            def hook(number: int, _: Path) -> None:
                if number == 0:
                    flag.write_text("authored")

            with mock.patch.object(sl, "checksum", changed), self.assertRaisesRegex(sl.Stopped, "bound_source_changed"):
                sj.execute_judging(layout, fake_judge(authored_spec, hook=hook), {}, offline=True, pause=lambda _: None)
            self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
        with prepared() as (layout, counter, _):  # Completion loop: same rule before every POST.
            def touch(index: int) -> None:
                if index == 0:
                    with layout.plan.open("ab") as stream:
                        stream.write(b"\n")

            with self.assertRaisesRegex(sl.Stopped, "plan_changed"):
                sl.execute(layout, FakeProvider(counter, hook=touch), offline=True, pause=lambda _: None)
            self.assertEqual(sum(m == "POST" for m, _, _ in dispatches(counter)), 1)

    # R7 ------------------------------------------------------------------------------------
    def test_r7_negative_direction_reaches_evidence_against_useful_advantage(self) -> None:
        against = sa.contrast([(0, 1)] * sa.PAIRS)
        primary = cast(Object, against["primary"])
        interval = cast(list[float], primary["conservative_95_interval"])
        self.assertEqual(interval[0], -1.0)
        self.assertAlmostEqual(interval[1], -0.3881588410545789, places=12)
        blocks: Object = {"specialist": 0, "generalist": 0, "unknown_specialist": 0, "unknown_generalist": 0}
        self.assertEqual(sa.interpret(against, against, blocks), "evidence_against_useful_advantage")
        protocol = (HERE / "protocol.md").read_text(encoding="utf-8")
        self.assertNotIn("cannot produce `evidence_against_useful_advantage`", protocol)

    # R8 ------------------------------------------------------------------------------------
    def test_r8_determined_only_output_is_descriptive_with_observed_denominator(self) -> None:
        result = sa.contrast([(1, 0)] + [(None, None)] * (sa.PAIRS - 1))
        self.assertIsNone(result["primary"])
        described = cast(Object, result["determined_only_descriptive"])
        self.assertEqual((described["observed_pairs"], described["specialist_only"], described["net_cases"]), (1, 1, 1))
        self.assertEqual(described["descriptive_net_proportion_of_observed"], 1.0)
        self.assertEqual(described["inference"], "none")
        self.assertFalse({"conservative_95_interval", "sign_test_two_sided_p", "net_proportion"} & set(described))
        for key, label in (("bound_favoring_specialists", "every_unknown_pair_favors_specialists"),
                           ("bound_favoring_generalists", "every_unknown_pair_favors_generalists")):
            bound = cast(Object, result[key])
            self.assertEqual((bound["assignment"], bound["assigned_unknown_pairs"]), (label, 11))
        complete = sa.contrast([(1, 0)] * 6 + [(0, 0)] * 6)
        self.assertIn("conservative_95_interval", cast(Object, complete["primary"]))

    # R9 ------------------------------------------------------------------------------------
    def test_r9_analysis_uses_admitted_plan_and_start_accounting(self) -> None:
        root = scratch()
        try:
            layout = sl.Layout(root / "execution")
            extras: list[Object] = [{"kind": "non_subscription_charge_or_hold", "record": "AUTHORED OFFLINE hold, no actual charge",
                                     "charged_or_reserved_usd": "1.00"}]
            authorization, review, entries = fixtures(extras)
            sl.prepare(layout, authorization, review, entries, offline=True, controls=None)
            with self.assertRaises(sl.RequestFailed):
                sl.execute(layout, FakeProvider(root / "count", {0: "http401"}), offline=True, pause=lambda _: None)
            plan, rows = sl.readback(layout, offline=True)
            sj.prepare_queue(layout, offline=True)
            judged, summary = sj.assessments(layout, offline=True)
            money = sl.accounting(layout, plan)
            result = sa.analyze(rows, judged, summary, money)
            self.assertEqual(cast(Object, result["money"]), {
                "historical_carried_usd": "0.522418935", "additional_retained_usd": "1.00", "carried_total_usd": "1.522418935",
                "new_batch_hold_retained_usd": "3.84", "cumulative_charged_or_reserved_usd": "5.362418935",
                "verified_billing_usd": None, "settlement_authorized": False})
            self.assertEqual(plan["cumulative_with_batch_hold_usd"], "5.362418935")
            start = layout.run / "start.json"
            os.chmod(start, 0o600)
            start.write_bytes(start.read_bytes().replace(b'"cumulative_charged_or_reserved_usd":"5.362418935"',
                                                         b'"cumulative_charged_or_reserved_usd":"4.362418935"'))
            with self.assertRaisesRegex(sl.Stopped, "start_binding"):
                sl.accounting(layout, plan)
        finally:
            shutil.rmtree(root)

    # P1 ------------------------------------------------------------------------------------
    def test_p1_judge_batches_count_only_after_parent_acceptance(self) -> None:
        original = sl.save

        def worker_handoff_then_parent_failure(path: Path, value: object) -> None:
            if path.parent.name.startswith("batch-") and path.name == "failure.json":
                raise OSError("AUTHORED failure before failure receipt creation")
            original(path, value)
            if path.parent.name.startswith("batch-") and path.name == "handoff.json":
                raise OSError("AUTHORED failure after handoff bytes became visible")

        with completed() as layout:
            with mock.patch.object(sl, "save", worker_handoff_then_parent_failure), self.assertRaises(OSError):
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            folder = layout.judge / "run/batch-000"
            self.assertEqual(sl.load(folder / "handoff.json")["status"], "captured")
            self.assertFalse((folder / "accepted.json").exists() or (folder / "failure.json").exists())
            self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 0)
            self.missing_batch(layout, judged, 0)
        original_bytes = sl.save_bytes

        def acceptance_write_fails(path: Path, data: bytes) -> None:
            if path.name == "accepted.json":
                raise OSError(errno.ENOSPC, "AUTHORED acceptance write failure")
            original_bytes(path, data)

        with completed() as layout:
            with mock.patch.object(sl, "save_bytes", acceptance_write_fails), self.assertRaises(OSError):
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            self.assertEqual(self.batch_paths(layout, "batch-*/dispatch-intent.json"), ["batch-000"])
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 0)
            self.missing_batch(layout, judged, 0)
        with completed() as layout:
            torn = crash_when(os, "link", lambda args: named(args[1]) == ("batch-000", "accepted.json"))

            def target() -> None:
                with torn():
                    sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                os._exit(0)

            process = multiprocessing.get_context("fork").Process(target=target)
            process.start()
            process.join(120)
            self.assertEqual(process.exitcode, 70)
            self.assertTrue((layout.judge / "run/batch-000/.accepted.json.partial").is_file())
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 0)
            self.missing_batch(layout, judged, 0)
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 2)
            intent = layout.judge / "run/batch-000/dispatch-intent.json"
            os.chmod(intent, 0o600)
            intent.write_bytes(b'{"method":"DELETE","url":"https://authored.invalid/","maximum_posts":1,"wire_request_sha256":"0"}\n')
            with self.assertRaisesRegex(sl.Stopped, "judge_capture_changed"):
                sj.assessments(layout, offline=True)


class PublicationClosure(unittest.TestCase):
    """Parent reproductions at the publication and final-request boundaries."""

    def test_parent_acceptance_sync_failure_cannot_credit_a_batch(self) -> None:
        with completed() as layout:
            original = sl.sync_directory

            def fail_sync(path: Path) -> None:
                if path.name == "batch-000" and (path / "accepted.json").exists():
                    raise OSError(errno.EIO, "AUTHORED acceptance directory sync failure")
                original(path)

            with mock.patch.object(sl, "sync_directory", fail_sync), self.assertRaises(OSError):
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            judged, summary = sj.assessments(layout, offline=True)
            self.assertEqual(summary["captured_batches"], 0)
            self.assertTrue(all(row.outcome == contract.Outcome.MISSING for row in judged.values()))
            self.assertTrue(sl.partial(layout.judge / "run/batch-000/accepted.json").exists())
            self.assertFalse((layout.judge / "run/batch-001").exists())
            with self.assertRaisesRegex(sl.Stopped, "record_publication_incomplete"):
                sl.load(layout.judge / "run/batch-000/accepted.json")

    def test_cleanup_sync_failure_stops_then_replay_establishes_durability(self) -> None:
        with completed() as layout:
            original = sl.sync_directory

            def fail_cleanup(path: Path) -> None:
                accepted = path / "accepted.json"
                if path.name == "batch-000" and accepted.exists() and not sl.partial(accepted).exists():
                    raise OSError(errno.EIO, "AUTHORED cleanup sync failure after durable publication")
                original(path)

            with mock.patch.object(sl, "sync_directory", fail_cleanup), self.assertRaises(OSError):
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            # The old test inferred durability from visibility. Replay must now establish it.
            with mock.patch.object(sl, "sync_directory", wraps=original) as barrier:
                _, summary = sj.assessments(layout, offline=True)
                self.assertIn(mock.call(layout.judge / "run/batch-000"), barrier.call_args_list)
            self.assertEqual(summary["captured_batches"], 1)
            self.assertFalse((layout.judge / "run/batch-001").exists())
            self.assertTrue((layout.judge / "run/stop.json").exists())

    def test_failed_publication_prefixes_replay_without_resending(self) -> None:
        original_sync, original_save = sl.sync_directory, sl.save_bytes
        for target, mode, expected_posts, reason in (
            ("run/start.json", "sync", 0, "run_not_started"),
            ("pos-001/dispatch.json", "write", 1, "failed_operation"),
            ("pos-001/receipt.json", "sync", 2, "interrupted_after_dispatch"),
        ):
            with self.subTest(target=target), prepared() as (layout, counter, provider):
                def matching(path: Path, expected: str = target, current: sl.Layout = layout) -> bool:
                    base = current.root if expected.startswith("run/") else current.run
                    return path == base / expected

                def fail_sync(path: Path, name: str = Path(target).name, matches: Callable[[Path], bool] = matching) -> None:
                    if matches(path / name) and (path / name).exists():
                        raise OSError(errno.EIO, "AUTHORED publication directory sync failure")
                    original_sync(path)

                def fail_write(path: Path, data: bytes, matches: Callable[[Path], bool] = matching) -> None:
                    if matches(path):
                        raise OSError(errno.EIO, "AUTHORED dispatch write failure")
                    original_save(path, data)

                patcher = mock.patch.object(sl, "sync_directory", fail_sync) if mode == "sync" else mock.patch.object(sl, "save_bytes", fail_write)
                with patcher, self.assertRaises((OSError, sl.RequestFailed)):
                    sl.execute(layout, provider, offline=True, pause=lambda _: None)
                before = dispatches(counter)
                self.assertEqual(sum(method == "POST" for method, _, _ in before), expected_posts)
                _, rows = sl.readback(layout, offline=True)
                if expected_posts:
                    self.assertEqual(rows[0].state, "observed")
                    self.assertEqual((rows[1].state, rows[1].missing_reason), ("missing", reason))
                else:
                    self.assertTrue(all(row.state == "missing" and row.missing_reason == reason for row in rows))
                with self.assertRaisesRegex(sl.Stopped, "one_shot_restart_refused"):
                    sl.execute(layout, provider, offline=True)
                self.assertEqual(dispatches(counter), before)

    def test_final_judge_batch_rechecks_request_and_queue_bytes(self) -> None:
        for target in ("request-001.json", "request-000.json", "queue.json"):
            with self.subTest(target=target), completed() as layout:
                def mutate(number: int, _folder: Path, name: str = target, current: sl.Layout = layout) -> None:
                    if number == 1:
                        path = current.judge / name
                        path.write_bytes(path.read_bytes() + b"\n")

                with self.assertRaisesRegex(sl.Stopped, "judge_(request|queue)_changed"):
                    sj.execute_judging(layout, fake_judge(authored_spec, hook=mutate), {}, offline=True, pause=lambda _: None)
                self.assertFalse((layout.judge / "run/end.json").exists())
                self.assertTrue((layout.judge / "run/stop.json").exists())
                self.assertEqual(len(list((layout.judge / "run").glob("batch-*/dispatch-intent.json"))), 2)


class ClosureReviewCorrections(unittest.TestCase):
    """C1-C4 witnesses. Recovery states are modeled, never a claim of real power-loss testing."""

    def sent(self, layout: sl.Layout) -> list[str]:
        return sorted(p.parent.name for p in (layout.judge / "run").glob("batch-*/dispatch-intent.json"))

    def test_c1_provisional_judge_start_is_missing_and_cannot_restart(self) -> None:
        outcomes: Object = {}
        for mode in ("sync_error", "hard_interrupt"):
            with self.subTest(mode=mode), completed() as layout:
                start = layout.judge / "run/start.json"
                original = sl.sync_directory

                def interrupted(path: Path, record: Path = start, kind: str = mode, sync: Callable[[Path], None] = original) -> None:
                    if path == record.parent and record.exists() and sl.partial(record).exists():
                        if kind == "hard_interrupt":
                            os._exit(70)
                        raise OSError(errno.EIO, "AUTHORED judge-start directory sync failure")
                    sync(path)

                if mode == "sync_error":
                    with mock.patch.object(sl, "sync_directory", interrupted), self.assertRaises(OSError):
                        sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                else:
                    def target() -> None:
                        with mock.patch.object(sl, "sync_directory", interrupted):
                            sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)

                    process = multiprocessing.get_context("fork").Process(target=target)
                    try:
                        process.start()
                        process.join(120)
                        self.assertEqual(process.exitcode, 70)
                    finally:
                        if process.is_alive():
                            process.kill()
                        process.join()
                        process.close()
                self.assertTrue(start.samefile(sl.partial(start)))
                before = start.read_bytes()
                judged, summary = sj.assessments(layout, offline=True)
                self.assertEqual(summary["captured_batches"], 0)
                self.assertTrue(judged and all(row.outcome == contract.Outcome.MISSING for row in judged.values()))
                self.assertEqual(self.sent(layout), [])
                self.assertEqual(start.read_bytes(), before)
                with self.assertRaisesRegex(sl.Stopped, "one_shot_judge_restart_refused"):
                    sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                if mode == "sync_error":
                    sl.partial(start).unlink()
                    sl.partial(start).write_bytes(before)
                    with self.assertRaisesRegex(sl.Stopped, "publication_marker_changed"):
                        sj.assessments(layout, offline=True)
                    sl.partial(start).unlink()
                    os.link(start, sl.partial(start))
                sl.durable_directory(start.parent / "batch-000")
                with self.assertRaisesRegex(sl.Stopped, "judge_run_without_start"):
                    sj.assessments(layout, offline=True)
                outcomes[mode] = {"captured_batches": 0, "simulated_dispatches": 0, "restart_refused": True,
                                  "later_batch_rejected": True}
        OBSERVED["c1_provisional_start"] = outcomes

    def test_c1_malformed_committed_start_is_not_treated_as_missing(self) -> None:
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
            start = layout.judge / "run/start.json"
            start.write_bytes(b'{"torn":')
            with self.assertRaisesRegex(sl.Stopped, "committed_record_unreadable"):
                sj.assessments(layout, offline=True)

    def test_c2_lost_acceptance_rejects_later_work_or_normal_end(self) -> None:
        outcomes: Object = {}
        for number in (0, 1):
            with self.subTest(number=number), completed() as layout:
                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                _, before = sj.assessments(layout, offline=True)
                self.assertEqual(before["captured_batches"], 2)
                (layout.judge / f"run/batch-{number:03d}/accepted.json").unlink()
                with self.assertRaisesRegex(sl.Stopped, "non_prefix_judge_execution|judge_end_after_incomplete_or_stopped_batch") as caught:
                    sj.assessments(layout, offline=True)
                outcomes[str(number)] = str(caught.exception)
        OBSERVED["c2_record_loss"] = outcomes

    def test_c2_failure_prefix_and_terminal_records_are_validated(self) -> None:
        for status, failing in ((503, {0}), (401, {0}), (503, {0, 1})):
            with self.subTest(status=status, failing=failing), completed() as layout:
                stopped = status == 401 or len(failing) == 2
                check = self.assertRaises(sl.Stopped) if stopped else nullcontext()
                with check:
                    sj.execute_judging(layout, fake_judge(authored_spec, failing, status=status), {}, offline=True, pause=lambda _: None)
                judged, summary = sj.assessments(layout, offline=True)
                self.assertEqual(summary["captured_batches"], 0 if stopped else 1)
                if stopped:
                    self.assertTrue(all(row.outcome == contract.Outcome.MISSING for row in judged.values()))
                    sl.save(layout.judge / "run/end.json", {"batches": 2, "failed_batches": len(failing)})
                    with self.assertRaisesRegex(sl.Stopped, "judge_end_after_incomplete_or_stopped_batch"):
                        sj.assessments(layout, offline=True)
                    if status == 401:
                        (layout.judge / "run/end.json").unlink()
                        sl.durable_directory(layout.judge / "run/batch-001")
                        with self.assertRaisesRegex(sl.Stopped, "non_prefix_judge_execution"):
                            sj.assessments(layout, offline=True)
                else:
                    failure = layout.judge / "run/batch-000/failure.json"
                    failure.write_bytes(failure.read_bytes().replace(b'"http_status":503', b'"http_status":401'))
                    with self.assertRaises(sl.Stopped):
                        sj.assessments(layout, offline=True)
        for terminal in ("end.json", "stop.json"):
            with self.subTest(terminal=terminal), completed() as layout:
                if terminal == "end.json":
                    sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                else:
                    with self.assertRaises(sl.Stopped):
                        sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=401), {}, offline=True, pause=lambda _: None)
                (layout.judge / "run" / terminal).write_bytes(b'{"torn":')
                with self.assertRaisesRegex(sl.Stopped, "committed_record_unreadable"):
                    sj.assessments(layout, offline=True)

    def test_c2_uncommitted_failure_cannot_authorize_continuation(self) -> None:
        with completed() as layout:
            sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=503), {}, offline=True, pause=lambda _: None)
            failure = layout.judge / "run/batch-000/failure.json"
            os.link(failure, sl.partial(failure))
            with self.assertRaisesRegex(sl.Stopped, "non_prefix_judge_execution"):
                sj.assessments(layout, offline=True)

    def test_c3_failed_call_rechecks_integrity_before_continuation(self) -> None:
        outcomes: Object = {}
        for target in ("request-000.json", "queue.json"):
            with self.subTest(target=target), completed() as layout:
                def change(number: int, _folder: Path, name: str = target, current: sl.Layout = layout) -> None:
                    if number == 0:
                        path = current.judge / name
                        path.write_bytes(path.read_bytes() + b"\n")

                with self.assertRaisesRegex(sl.Stopped, "judge_(request|queue)_changed"):
                    sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=503, hook=change), {},
                                       offline=True, pause=lambda _: None)
                self.assertEqual(self.sent(layout), ["batch-000"])
                self.assertFalse((layout.judge / "run/end.json").exists())
                self.assertFalse((layout.judge / "run/batch-000/accepted.json").exists())
                self.assertEqual(sl.load(layout.judge / "run/batch-000/handoff.json")["http_status"], 503)
                outcomes[target] = {"simulated_dispatches": len(self.sent(layout)),
                                    "accepted_batches": len(list((layout.judge / "run").glob("batch-*/accepted.json"))),
                                    "normal_end": (layout.judge / "run/end.json").exists()}
        OBSERVED["c3_failed_call_integrity"] = outcomes

    def test_c4_read_barrier_prevents_credit_on_unsynced_cleanup(self) -> None:
        for consumer in ("load", "committed_record", "entries"):
            root = scratch()
            try:
                path = root / "accepted.json"
                sl.save(path, {"authored": True})

                def unavailable(_path: Path) -> None:
                    raise OSError(errno.EIO, "AUTHORED read-side durability barrier failure")

                with self.subTest(consumer=consumer), mock.patch.object(sl, "sync_directory", unavailable), self.assertRaises(sl.StorageFailure):
                    if consumer == "entries":
                        sl.entries(root, frozenset({path.name}), "unexpected_fixture")
                    elif consumer == "committed_record":
                        sl.committed_record(path)
                    else:
                        sl.load(path)
            finally:
                shutil.rmtree(root)

    def test_c4_completion_and_judge_recovery_respect_the_read_barrier(self) -> None:
        outcomes: Object = {}
        for judge in (False, True):
            for recover_before_read in (False, True):
                key = ("judge" if judge else "completion") + ("_recover_before_read" if recover_before_read else "_read_before_recovery")
                context = completed() if judge else prepared()
                with self.subTest(case=key), context as fixture:
                    layout = fixture if isinstance(fixture, sl.Layout) else fixture[0]
                    path = layout.judge / "run/batch-000/accepted.json" if judge else layout.run / "pos-000/receipt.json"
                    marker = sl.partial(path)
                    original = sl.sync_directory
                    durable_marker: list[bool] = []
                    failed = [False]

                    def persistence_model(folder: Path, record: Path = path, pending: Path = marker,
                                          did_fail: list[bool] = failed, durable: list[bool] = durable_marker,
                                          sync: Callable[[Path], None] = original) -> None:
                        if folder == record.parent and record.exists():
                            if not pending.exists() and not did_fail[0]:
                                did_fail[0] = True
                                raise OSError(errno.EIO, "AUTHORED cleanup sync failure")
                            sync(folder)
                            durable[:] = [pending.exists()]
                        else:
                            sync(folder)

                    with mock.patch.object(sl, "sync_directory", persistence_model):
                        with self.assertRaises(OSError):
                            if isinstance(fixture, sl.Layout):
                                sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                            else:
                                sl.execute(layout, fixture[2], offline=True, pause=lambda _: None)
                        self.assertTrue(failed[0])
                        self.assertEqual(durable_marker, [True])
                        original_bytes = path.read_bytes()
                        if recover_before_read:
                            os.link(path, marker)  # Model the last successful pre-read directory sync.
                            self.assertTrue(path.samefile(marker))

                        def credit(is_judge: bool = judge, current: sl.Layout = layout) -> int:
                            if is_judge:
                                return cast(int, sj.assessments(current, offline=True)[1]["captured_batches"])
                            return sum(row.state == "observed" for row in sl.readback(current, offline=True)[1])

                        def read_failure(folder: Path, record: Path = path, sync: Callable[[Path], None] = persistence_model) -> None:
                            if folder == record.parent:
                                raise OSError(errno.EIO, "AUTHORED reader sync failure; no credit may escape")
                            sync(folder)

                        with mock.patch.object(sl, "sync_directory", read_failure), self.assertRaises(sl.StorageFailure):
                            credit()
                        self.assertEqual(durable_marker, [True])

                        expected = 0 if recover_before_read else 1
                        self.assertEqual(credit(), expected)
                        # A returned credit must already have made marker absence durable. Rollback
                        # to the pre-read directory state is no longer a permitted recovery model.
                        self.assertEqual(durable_marker, [recover_before_read])
                        if durable_marker[0] and not marker.exists():
                            os.link(path, marker)
                        self.assertEqual(credit(), expected)
                        self.assertEqual(path.read_bytes(), original_bytes)
                    if judge:
                        self.assertEqual(self.sent(layout), ["batch-000"])
                        self.assertFalse((layout.judge / "run/batch-001").exists())
                    else:
                        assert not isinstance(fixture, sl.Layout)
                        self.assertEqual(sum(method == "POST" for method, _, _ in dispatches(fixture[1])), 1)
                        self.assertFalse((layout.run / "pos-001").exists())
                    outcomes[key] = {"credit_before_and_after_recovery": expected, "simulated_dispatches": 1,
                                     "acceptance_bytes_unchanged": True}
        OBSERVED["c4_modeled_recovery_not_power_loss"] = outcomes


class WatchdogOriginCorrections(unittest.TestCase):
    """C2-R1: real fork/kill orderings with authored captures, never provider observations."""

    @contextmanager
    def watchdog(self, phase: str, targets: set[int]) -> Generator[None]:
        context = multiprocessing.get_context("fork")
        ready = {number: context.Event() for number in targets}
        original_save, original_sync, original_join = sl.save, sl.sync_directory, context.Process.join
        timed_joins = [0]
        parent_pid = os.getpid()

        def suspend(folder: Path) -> None:
            if os.getpid() == parent_pid:
                return
            if folder.name.startswith("batch-") and (number := int(folder.name.split("-")[1])) in ready:
                ready[number].set()
                os.kill(os.getpid(), signal.SIGSTOP)

        def save(path: Path, value: object) -> None:
            if (phase == "before_dispatch" and path.name == "dispatch-intent.json") or (phase == "before" and path.name == "handoff.json"):
                suspend(path.parent)
            original_save(path, value)
            if phase == "after" and path.name == "handoff.json":
                suspend(path.parent)

        def sync(folder: Path) -> None:
            handoff = folder / "handoff.json"
            if phase == "provisional" and handoff.exists() and sl.partial(handoff).exists():
                suspend(folder)
            original_sync(folder)

        def join(process: ForkProcess, timeout: float | None = None) -> None:
            if timeout is not None:
                number = timed_joins[0]
                timed_joins[0] += 1
                if number in ready:
                    self.assertTrue(ready[number].wait(10), "worker did not reach the selected publication boundary")
                    timeout = 0.01  # Expire the real timed join only after the selected boundary.
            original_join(process, timeout)

        with mock.patch.object(sl, "save", save), mock.patch.object(sl, "sync_directory", sync), \
                mock.patch.object(context.Process, "join", join):
            yield

    def assert_judgments(self, layout: sl.Layout, accepted: set[int]) -> None:
        judged, summary = sj.assessments(layout, offline=True)
        expected: dict[str, contract.Assessment] = {}
        for number, (batch, request, _) in enumerate(sj.verify_queue(layout, offline=True)):
            folder = layout.judge / f"run/batch-{number:03d}"
            if number in accepted:
                rows = contract.assess(batch, (folder / "response.txt").read_text(encoding="utf-8"), request)
                self.assertTrue(rows and all(row.outcome != contract.Outcome.MISSING for row in rows))
            else:
                note = "judge_batch_not_accepted" if folder.exists() else "judge_call_absent"
                rows = [contract.Assessment(item.binding, contract.Outcome.MISSING, note) for item in batch]
            expected.update((row.binding, row) for row in rows)
        self.assertEqual(judged, expected)
        self.assertEqual(summary["captured_batches"], len(accepted))

    def test_c2r1_watchdog_publication_orderings_replay_without_credit_or_resend(self) -> None:
        outcomes: Object = {}
        for phase, captured in (("after", False), ("before", False), ("provisional", False), ("after", True), ("before_dispatch", False)):
            key = phase + ("_captured" if captured else "_failed")
            with self.subTest(ordering=key), completed() as layout:
                with self.watchdog(phase, {0}):
                    sj.execute_judging(layout, fake_judge(authored_spec, set() if captured else {0}, status=503), {},
                                       offline=True, pause=lambda _: None)
                run = layout.judge / "run"
                folder = run / "batch-000"
                sent = sorted(p.parent.name for p in run.glob("batch-*/dispatch-intent.json"))
                self.assertEqual(sent, ["batch-001"] if phase == "before_dispatch" else ["batch-000", "batch-001"])
                self.assertFalse((folder / "accepted.json").exists())
                self.assertTrue((run / "batch-001/accepted.json").is_file())
                failure = sl.load(folder / "failure.json")
                self.assertEqual(failure["error_type"], "JudgeWatchdog")
                self.assertIs(failure["dispatched"], phase != "before_dispatch")
                self.assertIs(failure["resend_authorized"], False)
                end = sl.load(run / "end.json")
                self.assertEqual((end["batches"], end["failed_batches"]), (2, 1))
                handoff = folder / "handoff.json"
                if phase == "after":
                    self.assertEqual(sl.load(handoff)["status"], "captured" if captured else "failed")
                elif phase == "provisional":
                    self.assertTrue(handoff.samefile(sl.partial(handoff)))
                else:
                    self.assertFalse(handoff.exists())
                before = {str(p.relative_to(run)): p.read_bytes() for p in run.rglob("*") if p.is_file()}
                self.assert_judgments(layout, {1})
                self.assertEqual(failure["failure_origin"], "parent_watchdog")
                with self.assertRaisesRegex(sl.Stopped, "one_shot_judge_restart_refused"):
                    sj.execute_judging(layout, fake_judge(authored_spec), {}, offline=True, pause=lambda _: None)
                self.assertEqual({str(p.relative_to(run)): p.read_bytes() for p in run.rglob("*") if p.is_file()}, before)
                outcomes[key] = {"batch_0_missing": True, "batch_1_judgments_match": True, "restart_refused": True,
                                 "records_unchanged_by_replay": True, "simulated_dispatches": cast(JSON, sent)}
        OBSERVED["c2r1_watchdog_orderings"] = outcomes

    def test_c2r1_worker_failures_require_the_consumed_handoff_even_if_named_watchdog(self) -> None:
        for details in ({"error_type": "HTTPStatus", "http_status": 503}, {"error_type": "JudgeWatchdog"}):
            with self.subTest(details=details), completed() as layout:
                sj.execute_judging(layout, fake_judge(authored_spec, {0}, details=cast(Object, details)), {}, offline=True, pause=lambda _: None)
                folder = layout.judge / "run/batch-000"
                failure_path, handoff_path = folder / "failure.json", folder / "handoff.json"
                failure, handoff = sl.load(failure_path), sl.load(handoff_path)
                self.assert_judgments(layout, {1})
                self.assertEqual(failure.get("failure_origin"), "worker_handoff")
                self.assertTrue(all(failure.get(k) == v for k, v in handoff.items()))
                for changes in ({"error_type": "JudgeWatchdog" if details["error_type"] == "HTTPStatus" else "TimeoutError"},
                                {"failure_origin": "parent_watchdog"}, {"failure_origin": None}, {"failure_origin": "unknown"}):
                    with self.subTest(changes=changes):
                        failure_path.write_text(canonical({**failure, **changes}))
                        with self.assertRaisesRegex(sl.Stopped, "judge_failure_binding"):
                            sj.assessments(layout, offline=True)
                        failure_path.write_text(canonical(failure))
                handoff_path.unlink()
                with self.assertRaisesRegex(sl.Stopped, "judge_failure_binding"):
                    sj.assessments(layout, offline=True)

    def test_c2r1_watchdog_origin_does_not_bypass_record_validation(self) -> None:
        with completed() as layout:
            with self.watchdog("after", {0}):
                sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=503), {}, offline=True, pause=lambda _: None)
            folder = layout.judge / "run/batch-000"
            failure_path = folder / "failure.json"
            failure = sl.load(failure_path)
            self.assert_judgments(layout, {1})
            for changes in ({"failure_origin": None}, {"failure_origin": "worker_handoff"}, {"error_type": "HTTPStatus"},
                            {"http_status": 503}, {"dispatched": 1}, {"resend_authorized": True}):
                with self.subTest(changes=changes):
                    failure_path.write_text(canonical({**failure, **changes}))
                    with self.assertRaisesRegex(sl.Stopped, "judge_failure_binding"):
                        sj.assessments(layout, offline=True)
                    failure_path.write_text(canonical(failure))
            for name in ("failure.json", "handoff.json", "intent.json"):
                with self.subTest(record=name):
                    path = folder / name
                    saved = path.read_bytes()
                    path.write_bytes(b'{"torn":')
                    with self.assertRaisesRegex(sl.Stopped, "committed_record_unreadable"):
                        sj.assessments(layout, offline=True)
                    path.write_bytes(saved)
            intent_path = folder / "intent.json"
            intent = sl.load(intent_path)
            intent_path.write_text(canonical({**intent, "request_id": "altered"}))
            with self.assertRaisesRegex(sl.Stopped, "judge_intent_binding"):
                sj.assessments(layout, offline=True)
            intent_path.write_text(canonical(intent))
            os.link(failure_path, sl.partial(failure_path))
            with self.assertRaisesRegex(sl.Stopped, "non_prefix_judge_execution"):
                sj.assessments(layout, offline=True)

    def test_c2r1_watchdog_breaker_still_stops_with_all_judgments_missing(self) -> None:
        with completed() as layout:
            with self.watchdog("after", {0, 1}), self.assertRaisesRegex(sl.Stopped, "judge_failure_breaker"):
                sj.execute_judging(layout, fake_judge(authored_spec, {0, 1}, status=503), {}, offline=True, pause=lambda _: None)
            run = layout.judge / "run"
            self.assertEqual(sorted(p.parent.name for p in run.glob("batch-*/dispatch-intent.json")), ["batch-000", "batch-001"])
            self.assertFalse(list(run.glob("batch-*/accepted.json")))
            self.assertFalse((run / "end.json").exists())
            self.assertEqual(sl.load(run / "stop.json")["reason"], "judge_failure_breaker")
            self.assert_judgments(layout, set())
            sl.save(run / "end.json", {"batches": 2, "failed_batches": 2})
            with self.assertRaisesRegex(sl.Stopped, "judge_end_after_incomplete_or_stopped_batch"):
                sj.assessments(layout, offline=True)

    def test_c2r1_parent_handoff_failure_remains_systemic_and_missing(self) -> None:
        with completed() as layout:
            target = layout.judge / "run/batch-000/handoff.json"
            original_save = sl.save

            def exited_after_publication(path: Path, value: object) -> None:
                original_save(path, value)
                if path == target:
                    os._exit(72)

            with mock.patch.object(sl, "save", exited_after_publication), self.assertRaisesRegex(sl.Stopped, "judge_systemic_failure"):
                sj.execute_judging(layout, fake_judge(authored_spec, {0}, status=503), {}, offline=True, pause=lambda _: None)
            self.assertEqual(sl.load(target)["http_status"], 503)
            failure = sl.load(target.parent / "failure.json")
            self.assertEqual(failure["error_type"], "WorkerHandoffFailure")
            self.assertFalse((layout.judge / "run/batch-001").exists())
            self.assertFalse((layout.judge / "run/end.json").exists())
            self.assert_judgments(layout, set())
            self.assertEqual(failure["failure_origin"], "parent_handoff")


def run() -> tuple[unittest.TestResult, list[str]]:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])

    def flatten(item: unittest.TestSuite | unittest.TestCase) -> list[str]:
        if isinstance(item, unittest.TestCase):
            return [item.id()]
        return [name for child in item for name in flatten(child)]

    every = flatten(suite)
    try:
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        for root in _COMPLETED:
            shutil.rmtree(root, ignore_errors=True)
    unsuccessful = {test.id() for test, _ in (*result.failures, *result.errors, *result.skipped, *result.expectedFailures)}
    unsuccessful |= {test.id() for test in result.unexpectedSuccesses}
    return result, sorted(name.split(".")[-1] for name in every if name not in unsuccessful)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    sl.offline_namespace()
    result, passed = run()
    evidence: Object = {"scope": "authored offline controls; not hosted compatibility, model ability, or independent review",
                        "successful": result.wasSuccessful(), "tests_run": result.testsRun, "passed": cast(JSON, passed),
                        "apparatus_sha256": digest(apparatus()), "observations": OBSERVED,
                        "sources": cast(Object, apparatus()["sources"])}
    if args.output:
        sl.save(args.output, {"utc": sl.utc(), "python": platform.python_version(), "result": evidence})
    elif args.check:
        prior = sl.load(args.check)
        ignored = {"pipeline"}  # Elapsed seconds vary; every other observation must replay exactly.
        same = canonical({k: v for k, v in cast(Object, prior["result"]).items() if k != "observations"}) == canonical(
            {k: v for k, v in evidence.items() if k != "observations"})
        same = same and all(canonical(cast(Object, cast(Object, prior["result"])["observations"]).get(k)) == canonical(v)
                            for k, v in OBSERVED.items() if k not in ignored)
        print(canonical({"receipt_replayed": same}))
        if not same:
            raise SystemExit(2)
    if not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
