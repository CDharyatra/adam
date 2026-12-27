import json
import socket

import pytest

from adam_voice.config import load_config
from adam_voice.setup import ROOT
from adam_voice.stages.llm import LlamaServer, LlmError, parse_sse
from adam_voice.tools import ToolCall


def chunk(**delta):
    return b"data: " + json.dumps({"choices": [{"delta": delta}]}).encode() + b"\n"


def test_parse_sse_yields_content_only():
    lines = [chunk(role="assistant", content=None), chunk(reasoning_content="hmm"), b"\n",
             chunk(content="Hel"), chunk(content="lo"), b"data: [DONE]\n"]
    assert list(parse_sse(lines)) == ["Hel", "lo"]


def test_parse_sse_reports_server_errors():
    with pytest.raises(LlmError, match="boom"):
        list(parse_sse([b'data: {"error": {"message": "boom"}}\n']))


def test_start_refuses_busy_port(tmp_path):
    exe, model = tmp_path / "s.exe", tmp_path / "m.gguf"
    exe.touch(), model.touch()
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        with pytest.raises(LlmError, match="already in use"):
            LlamaServer(exe, model, other.getsockname()[1], tmp_path / "log").start()


config = load_config(ROOT / "config.toml")
have_llm = all((config.models_dir / config["llm"][k]).is_file() for k in ("server", "model"))


@pytest.mark.skipif(not have_llm, reason="LLM not downloaded")
def test_server_answers_on_gpu_without_reasoning(tmp_path):
    llm = config["llm"]
    exe, model = config.require(llm["server"], llm["model"])
    server = LlamaServer(exe, model, llm["port"], tmp_path / "server.log", llm["context"])
    server.start()
    try:
        reply = "".join(server.stream(
            [{"role": "user", "content": "What is the capital of France? Reply with one word."}]))
        assert "Paris" in reply and "<think>" not in reply
        done, total = server.gpu_layers
        assert done == total
    finally:
        server.stop()


def test_parse_sse_joins_a_tool_call_from_its_pieces():
    def call(**function):
        return chunk(tool_calls=[{"index": 0, "function": function}])

    lines = [call(name="set_timer", arguments="{"), call(arguments='"minutes": 5}'), b"data: [DONE]\n"]
    assert list(parse_sse(lines)) == [ToolCall("set_timer", {"minutes": 5})]
    assert list(parse_sse([call(name="media", arguments="{oops"), b"data: [DONE]\n"])) == [
        ToolCall("media", None)]
