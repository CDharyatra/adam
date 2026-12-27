"""A local llama.cpp server and a streaming client for it. Loopback only."""

from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from pathlib import Path

from ..tools import ToolCall

HOST = "127.0.0.1"


class LlmError(Exception):
    pass


def parse_sse(lines: Iterable[bytes]) -> Iterator[str | ToolCall]:
    """Yield reply text, then any tool calls; reasoning is never passed on."""
    calls: dict[int, list[str]] = {}  # index -> [name, argument text]
    for line in lines:
        if not line.startswith(b"data: "):
            continue
        body = line[6:].strip()
        if body == b"[DONE]":
            break
        event = json.loads(body)
        if "error" in event:
            raise LlmError(event["error"].get("message", "server error"))
        for choice in event.get("choices", []):
            delta = choice.get("delta", {})
            if text := delta.get("content"):
                yield text
            for piece in delta.get("tool_calls") or []:
                call = calls.setdefault(piece.get("index", 0), ["", ""])
                function = piece.get("function", {})
                call[0] += function.get("name") or ""
                call[1] += function.get("arguments") or ""
    for name, arguments in calls.values():
        try:
            yield ToolCall(name, json.loads(arguments or "{}"))
        except json.JSONDecodeError:
            yield ToolCall(name, None)


class LlamaServer:
    def __init__(self, exe: Path, model: Path, port: int, log: Path, context: int = 8192):
        self._args = [str(exe), "--model", str(model), "--host", HOST, "--port", str(port),
                      "--ctx-size", str(context), "--n-gpu-layers", "99", "--jinja",
                      "--offline",
                      "--log-verbosity", "4"]  # load details, not what was said
        self._port, self._log = port, Path(log)
        self._url = f"http://{HOST}:{port}"
        # Never send local traffic through a system proxy.
        self._http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._process: subprocess.Popen | None = None

    def start(self, timeout: float = 180) -> None:
        with socket.socket() as probe:
            busy = probe.connect_ex((HOST, self._port)) == 0
        if busy:
            if self._serves_our_model():
                return  # Adam's other half started it; it is not ours to stop
            raise LlmError(f"Port {self._port} is already in use; not talking to an unknown server")
        with self._log.open("wb") as log:
            self._process = subprocess.Popen(self._args, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise LlmError(f"llama-server exited during start; see {self._log}")
            try:
                with self._http.open(f"{self._url}/health", timeout=2):
                    return
            except OSError:
                time.sleep(0.25)
        self.stop()
        raise LlmError(f"llama-server did not become ready; see {self._log}")

    def _serves_our_model(self) -> bool:
        try:
            with self._http.open(f"{self._url}/v1/models", timeout=5) as response:
                served = json.load(response)["data"][0]["id"]
        except (OSError, ValueError, KeyError, IndexError):
            return False
        return Path(served) == Path(self._args[2])

    @property
    def gpu_layers(self) -> tuple[int, int]:
        """(layers on the GPU, total layers) as reported in the server log."""
        found = re.search(r"offloaded (\d+)/(\d+) layers to GPU",
                          self._log.read_text(encoding="utf-8", errors="replace"))
        return (int(found[1]), int(found[2])) if found else (0, 1)

    def stream(self, messages: list[dict], max_tokens: int = 512,
               tools: list[dict] | None = None) -> Iterator[str | ToolCall]:
        body = {"messages": messages, "stream": True, "max_tokens": max_tokens,
                "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False}}
        if tools:
            # a low temperature chooses more steadily; parallel calls give every step at once
            body.update(tools=tools, temperature=0.3, parallel_tool_calls=True)
        request = urllib.request.Request(
            f"{self._url}/v1/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json"})
        try:
            response = self._http.open(request, timeout=120)
        except urllib.error.URLError as e:
            if self._process or not isinstance(e.reason, ConnectionRefusedError):
                raise
            self.start()  # whoever was sharing theirs has closed it
            response = self._http.open(request, timeout=120)
        with response:
            yield from parse_sse(response)

    def stop(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
