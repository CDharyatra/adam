"""A local llama.cpp server and a streaming client for it. Loopback only."""

from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import urllib.request
from collections.abc import Iterable, Iterator
from pathlib import Path

HOST = "127.0.0.1"


class LlmError(Exception):
    pass


def parse_sse(lines: Iterable[bytes]) -> Iterator[str]:
    """Yield reply text only; reasoning is never passed on to speech."""
    for line in lines:
        if not line.startswith(b"data: "):
            continue
        body = line[6:].strip()
        if body == b"[DONE]":
            return
        event = json.loads(body)
        if "error" in event:
            raise LlmError(event["error"].get("message", "server error"))
        for choice in event.get("choices", []):
            if text := choice.get("delta", {}).get("content"):
                yield text


class LlamaServer:
    def __init__(self, exe: Path, model: Path, port: int, log: Path, context: int = 8192):
        self._args = [str(exe), "--model", str(model), "--host", HOST, "--port", str(port),
                      "--ctx-size", str(context), "--n-gpu-layers", "99", "--jinja",
                      "--offline", "--verbose"]
        self._port, self._log = port, Path(log)
        self._url = f"http://{HOST}:{port}"
        # Never send local traffic through a system proxy.
        self._http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._process: subprocess.Popen | None = None

    def start(self, timeout: float = 180) -> None:
        with socket.socket() as probe:
            if probe.connect_ex((HOST, self._port)) == 0:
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

    @property
    def gpu_layers(self) -> tuple[int, int]:
        """(layers on the GPU, total layers) as reported in the server log."""
        found = re.search(r"offloaded (\d+)/(\d+) layers to GPU",
                          self._log.read_text(encoding="utf-8", errors="replace"))
        return (int(found[1]), int(found[2])) if found else (0, 1)

    def stream(self, messages: list[dict], max_tokens: int = 512) -> Iterator[str]:
        body = {"messages": messages, "stream": True, "max_tokens": max_tokens,
                "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False}}
        request = urllib.request.Request(
            f"{self._url}/v1/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json"})
        with self._http.open(request, timeout=120) as response:
            yield from parse_sse(response)

    def stop(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
