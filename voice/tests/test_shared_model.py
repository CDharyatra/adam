"""Laptop voice and the phone server run side by side, on one model server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from adam_voice.stages.llm import LlamaServer, LlmError


def serving(model_id):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"data": [{"id": model_id}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_a_server_with_the_same_model_is_shared_and_not_stopped(tmp_path):
    model = tmp_path / "model.gguf"
    other = serving(str(model))
    mine = LlamaServer(tmp_path / "no.exe", model, other.server_port, tmp_path / "l.log")
    mine.start()  # would fail if it tried to run no.exe
    mine.stop()
    other.shutdown()


def test_anything_else_on_the_port_is_still_refused(tmp_path):
    other = serving("somebody-elses-model")
    mine = LlamaServer(tmp_path / "no.exe", tmp_path / "model.gguf", other.server_port,
                       tmp_path / "l.log")
    with pytest.raises(LlmError, match="already in use"):
        mine.start()
    other.shutdown()
