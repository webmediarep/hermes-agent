"""Run the packaged Windows CLI against a local OpenAI-compatible TLS server."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread


TOKEN = "dummy-test-token"
MODEL = "onyx-1"
PROMPT = "Reply with the mock server's unique confirmation."
REPLY = "CORIX_WINDOWS_SMOKE_7ECC52"
PORT = 19876


class MockOpenAI(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_body(self, body, content_type="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.send_body(json.dumps(payload).encode("utf-8"), status=status)

    def verify_request_path(self, path):
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self.send_json({"error": {"message": "Unexpected authorization"}}, 401)
            return False
        if self.path != path:
            self.send_json({"error": {"message": "Unexpected request path"}}, 404)
            return False
        return True

    def do_GET(self):
        if self.verify_request_path("/v1/models"):
            self.send_json({"object": "list", "data": [{"id": MODEL, "object": "model"}]})

    def do_POST(self):
        if not self.verify_request_path("/v1/chat/completions"):
            return
        try:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            has_prompt = any(
                message.get("role") == "user" and PROMPT in str(message.get("content"))
                for message in request["messages"]
            )
            valid = request.get("model") == MODEL and has_prompt
        except (AttributeError, KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            self.send_json({"error": {"message": "Unexpected model or prompt"}}, 400)
            return

        completion = {"id": "chatcmpl-smoke", "created": 1, "model": MODEL}
        usage = {"prompt_tokens": 10, "completion_tokens": 7, "total_tokens": 17}
        if request.get("stream"):
            completion["object"] = "chat.completion.chunk"
            chunks = [
                {"choices": [{"index": 0, "delta": {"role": "assistant", "content": REPLY},
                              "finish_reason": None}]},
                {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            ]
            if (request.get("stream_options") or {}).get("include_usage"):
                chunks.append({"choices": [], "usage": usage})
            events = "".join(f"data: {json.dumps(completion | chunk)}\n\n" for chunk in chunks)
            self.send_body((events + "data: [DONE]\n\n").encode("utf-8"), "text/event-stream")
        else:
            completion.update(
                object="chat.completion",
                choices=[{
                    "index": 0,
                    "message": {"role": "assistant", "content": REPLY},
                    "finish_reason": "stop",
                }],
                usage=usage,
            )
            self.send_json(completion)
        self.server.completed_request.set()


def run(executable):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("cert.pem", "key.pem")

    with ThreadingHTTPServer(("127.0.0.1", PORT), MockOpenAI) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.completed_request = Event()
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with TemporaryDirectory(prefix="Hermes Проверка ", ignore_cleanup_errors=True) as local_app_data:
                env = os.environ | {
                    "LOCALAPPDATA": local_app_data,
                    "ONYX_API_KEY": "wrong-environment-key",
                    "PYTHONIOENCODING": "utf-8",
                }
                try:
                    result = subprocess.run(
                        [str(executable), "-Q", "-q", PROMPT],
                        env=env,
                        cwd=local_app_data,
                        capture_output=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=120,
                    )
                    if result.returncode or not server.completed_request.is_set():
                        logs = Path(local_app_data) / "HermesQwen" / "profile" / "logs"
                        for name in ("gateway-stdio.log", "errors.log", "agent.log"):
                            path = logs / name
                            if path.exists():
                                print(path.read_text(encoding="utf-8", errors="replace")[-1800:].replace(TOKEN, "***"))
                    if not result.returncode and REPLY in result.stdout and server.completed_request.is_set():
                        print("Single query passed. Checking an interactive Windows console.", flush=True)
                        server.completed_request.clear()
                        python = next(Path(local_app_data).glob("HermesQwen/v-*/python/python.exe"))
                        with TemporaryDirectory(prefix="Qwen Chat ", ignore_cleanup_errors=True) as second:
                            result = subprocess.run(
                                [str(python), "-I", "-X", "utf8", str(Path(__file__).with_name("terminal.py").resolve()),
                                 str(executable), PROMPT, REPLY],
                                cwd=second, env=env | {"LOCALAPPDATA": second},
                                capture_output=True, encoding="utf-8", errors="replace", timeout=140)
                except subprocess.TimeoutExpired:
                    raise SystemExit("Packaged CLI timed out") from None
        finally:
            server.shutdown()
            worker.join()

    if TOKEN in result.stdout or TOKEN in result.stderr:
        raise SystemExit("Packaged CLI exposed the API key")
    if result.returncode or REPLY not in result.stdout or not server.completed_request.is_set():
        raise SystemExit(
            f"Packaged CLI smoke failed (exit {result.returncode}, "
            f"validated request: {server.completed_request.is_set()})\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    print("Packaged CLI smoke passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    run(parser.parse_args().executable.resolve(strict=True))
