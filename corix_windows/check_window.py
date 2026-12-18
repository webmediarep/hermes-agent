"""Run an actual packaged Windows window against the same TLS fixture as the CLI."""
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from threading import Event, Thread

from smoke import MockOpenAI, ThreadingHTTPServer, PORT

context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("cert.pem", "key.pem")
output = Path("ui-proof").resolve()
output.mkdir(exist_ok=True)
with ThreadingHTTPServer(("127.0.0.1", PORT), MockOpenAI) as server:
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.completed_request = Event()
    Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="Hermes Чат ", ignore_cleanup_errors=True) as home:
        env = os.environ | {"LOCALAPPDATA": home, "TEST_OUTPUT": str(output), "ONYX_API_KEY": "ignored"}
        try:
            subprocess.run([str(Path(sys.argv[1]).resolve())], env=env, cwd=home, timeout=215, check=True)
            result = (output / "result.txt").read_text(encoding="utf-8")
            if result != "ok" or not server.completed_request.is_set():
                raise SystemExit("Window did not receive the expected answer: " + ascii(result))
            print("Hermes Chat on Windows passed: new profile, typed prompt, ONYX response on screen.")
        finally:
            print("Validated request:", server.completed_request.is_set())
            if not (output / "reply.png").exists():
                for path in (Path(home) / "HermesQwenChat/profile/logs").glob("*.log"):
                    print(path.name, ascii(path.read_text(encoding="utf-8", errors="replace")[-1100:]))
            server.shutdown()
