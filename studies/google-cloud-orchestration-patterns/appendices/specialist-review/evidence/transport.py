"""Pinned, task-owned local inference. No credentials, downloads, or fallback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeAlias, cast
from urllib.error import URLError
from urllib.request import Request, urlopen

JSON: TypeAlias = None | bool | int | float | str | list["JSON"] | dict[str, "JSON"]
Object: TypeAlias = dict[str, JSON]
HERE = Path(__file__).resolve().parent


def read_json(path: Path) -> Object:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise TypeError(f"expected object: {path}")
    return cast(Object, value)


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def utc() -> str:
    return datetime.now(UTC).isoformat()


def save_new(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def model_specs() -> list[Object]:
    return cast(list[Object], read_json(HERE / "models.json")["models"])


class Server:
    def __init__(self, port: int, spec: Object, weight: Path, binary: Path):
        self.root = f"http://127.0.0.1:{port}"
        self.spec = spec
        self.weight = weight
        self.binary = binary
        self.identity: Object = {}

    def request(self, route: str, data: Object | None = None, timeout: float = 120) -> Object:
        request = Request(self.root + route, data=None if data is None else canonical(data).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=timeout) as response:
            result = json.load(response)
        if not isinstance(result, dict):
            raise TypeError("server returned a non-object")
        return cast(Object, result)

    def inspect(self) -> Object:
        props = self.request("/props")
        listing = cast(list[Object], self.request("/v1/models")["data"])
        if len(listing) != 1:
            raise ValueError("expected exactly one model")
        meta = cast(Object, listing[0]["meta"])
        if (props["model_alias"] != self.spec["alias"] or listing[0]["id"] != self.spec["alias"]
                or Path(str(props["model_path"])).resolve() != self.weight.resolve()
                or meta["n_ctx"] != 8192 or props["build_info"] != "b12110-cd959bae99"):
            raise ValueError("model, engine, path, or context identity mismatch")
        return {"requested_model": self.spec["alias"], "observed_model": listing[0]["id"],
                "weights_sha256": self.spec["sha256"], "engine_build": props["build_info"],
                "server_binary_sha256": checksum(self.binary),
                "template_sha256": hashlib.sha256(str(props["chat_template"]).encode()).hexdigest(),
                "model_meta": meta}

    def prepare(self, messages: list[Object], schema: Object, seed: int, cap: int) -> Object:
        if self.inspect() != self.identity:
            raise ValueError("live identity changed")
        rendered = self.request("/apply-template", {"messages": cast(JSON, messages),
                                                   "enable_thinking": False})
        prompt = str(rendered["prompt"])
        tokens = cast(list[JSON], self.request("/tokenize", {"content": prompt, "add_special": True})["tokens"])
        if len(tokens) > 8192 - cap:
            raise ValueError("input exceeds fixed context allowance")
        settings = cast(Object, read_json(HERE / "models.json")["sampling"])
        payload = settings.copy()
        payload.update({"prompt": prompt, "json_schema": schema, "seed": seed, "n_predict": cap, "n_keep": 0})
        return payload

    def complete(self, payload: Object, timeout: float = 120) -> Object:
        started = time.monotonic()
        raw = self.request("/completion", payload, timeout=timeout)
        return {"raw": raw, "elapsed_seconds": time.monotonic() - started}


@contextmanager
def launch(spec: Object, log: Path, load_timeout: float = 120) -> Generator[Server, None, None]:
    config = read_json(HERE / "models.json")
    weight = Path.home() / ".lmstudio/models" / str(spec["repository"]) / str(spec["filename"])
    if not weight.is_file() or weight.stat().st_size != spec["bytes"] or checksum(weight) != spec["sha256"]:
        raise ValueError("local weights do not match manifest")
    found = shutil.which("llama-server")
    if found is None:
        raise ValueError("llama-server missing")
    binary = Path(found).resolve()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [str(binary), "--offline", "--host", "127.0.0.1", "--port", str(port),
               "--model", str(weight), "--alias", str(spec["alias"]), "--ctx-size", "8192",
               "--parallel", "1", "--threads", str(config["threads"]), "--threads-batch", str(config["threads"]),
               "--device", str(config["device"]), "--gpu-layers", str(config["gpu_layers"]),
               "--fit", "off", "--no-mmproj", "--no-webui", "--no-agent", "--cache-ram", "0",
               "--no-cache-prompt", "--jinja", "--reasoning", "off", "--reasoning-budget", "0",
               "--chat-template-kwargs", '{"enable_thinking":false}', "--no-context-shift"]
    env = {k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "TMPDIR", "LD_LIBRARY_PATH", "XDG_RUNTIME_DIR"}}
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("x") as stream, subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, env=env) as process:
        try:
            server = Server(port, spec, weight, binary)
            deadline = time.monotonic() + load_timeout
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"server exited {process.returncode}; inspect {log}")
                try:
                    if server.request("/health", timeout=1).get("status") == "ok":
                        break
                except (URLError, TimeoutError):
                    pass
                time.sleep(0.25)
            else:
                raise TimeoutError("model load timeout")
            server.identity = server.inspect()
            yield server
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def canary(out: Path, report_format: bool = False) -> None:
    # Setup prompts contain no study code, cases, roles, or hidden examples.
    messages: list[Object] = [{"role": "system", "content": "Return only the requested JSON object."},
                             {"role": "user", "content": 'The label is "violet". Copy that exact label into the JSON field label.'}]
    schema: Object = {"type": "object", "properties": {"label": {"type": "string"}},
                      "required": ["label"], "additionalProperties": False}
    expected: Object = {"label": "violet"}
    if report_format:
        expected = {"verdict": "abstain", "findings": [], "style_notes": ""}
        messages = [{"role": "system", "content": "Return only the requested JSON object."},
                    {"role": "user", "content": "This is a transport-format check, not a review. Copy this JSON exactly: " + canonical(expected)}]
        schema = cast(Object, read_json(HERE / "prompts.json")["output_schema"])
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    for spec in model_specs():
        key = str(spec["key"])
        before = time.monotonic()
        if time.monotonic() - start > 480:
            raise TimeoutError("insufficient setup allowance remaining")
        with launch(spec, out / f"{key}-server.log") as server:
            payload = server.prepare(messages, schema, seed=22107, cap=256)
            result = server.complete(payload, timeout=min(120, 590 - (time.monotonic() - start)))
            raw = cast(Object, result["raw"])
            record = {"kind": "unrelated_format_canary" if report_format else "unrelated_identity_canary", "utc": utc(), "identity": server.identity,
                      "messages": messages, "payload": payload, "payload_sha256": digest(payload),
                      "result": result, "load_and_call_seconds": time.monotonic() - before,
                      "passed": raw.get("stop_type") == "eos" and not raw.get("truncated")
                      and raw.get("model") == spec["alias"]
                      and json.loads(str(raw["content"])) == expected}
            save_new(out / f"{key}.json", record)
            print(canonical({"model": key, "passed": record["passed"], "identity": server.identity,
                             "tokens": [raw.get("tokens_evaluated"), raw.get("tokens_predicted")],
                             "seconds": record["load_and_call_seconds"]}), flush=True)
            if not record["passed"]:
                raise ValueError("identity transport control failed; do not tune on study cases")
    save_new(out / "summary.json", {"calls": 2, "runtime_seconds": time.monotonic() - start,
                                    "hosted_charges_usd": 0, "scored_reviews": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new canary directory")
    parser.add_argument("--report-format", action="store_true")
    args = parser.parse_args()
    canary(args.output, args.report_format)
