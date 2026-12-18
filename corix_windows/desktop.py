"""Start the local Hermes Desktop backend and send its single-use URL to the parent."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from start import configure, verify


def launch():
    home = Path(os.environ["LOCALAPPDATA"]) / "HermesQwenChat" / "profile"
    home.mkdir(parents=True, exist_ok=True)
    agent = BASE / "agent"
    os.environ.update(HERMES_HOME=str(home), HERMES_DISABLE_LAZY_INSTALLS="1",
                      HERMES_WEBAPP_DIST=str(agent / "apps/desktop/dist-webapp"),
                      PYTHONPATH=str(agent))
    for var in ("HERMES_RUNTIME_DIR", "HERMES_TUI_GATEWAY_URL", "HERMES_PROFILE", "HERMES_ACTIVE_PROFILE"):
        os.environ.pop(var, None)
    endpoint = (BASE / "endpoint.txt").read_text().strip()
    cert = BASE / "office.pem"
    for name in ("NO_PROXY", "no_proxy"):
        os.environ[name] = ",".join(filter(None, [os.environ.get(name), urlsplit(endpoint).hostname,
                                                 "localhost", "127.0.0.1"]))
    key = os.environ.get("ONYX_API_KEY", "").strip()
    if not key or not verify(endpoint, cert, key):
        raise SystemExit("Ключ ONYX отклонён. Обратитесь к администратору.")
    configure(home, endpoint, cert, desktop=True)
    sys.path.insert(0, str(agent))
    sys.argv = ["hermes", "webapp", "--skip-build", "--no-open"]
    import hermes_bootstrap
    from hermes_cli.gateway_runtime import attachable, ensure_gateway_runtime
    from hermes_cli.webapp_launcher import _control, _settled_status

    from hermes_cli.ui_preferences import write_preferences

    # Skip the full-page introduction on a new install. The user can reopen it from notifications.
    write_preferences({"hermes.desktop.guidance.v1": json.dumps({
        "renameSplash": "not_applicable", "firstTimeSplash": "seen",
    })}, seed=True)
    gateway = ensure_gateway_runtime(home, timeout=110, idle_exit=True)
    if not attachable(gateway):
        raise SystemExit(f"Не удалось запустить Hermes. {gateway.reason_code or gateway.state}")
    status = _settled_status(home)
    if status.get("state") != "serving":
        raise SystemExit(f"Чат Hermes недоступен. {status.get('reason') or status.get('state', '')}")
    link = _control(home, "webapp-launch")
    if not link.get("ok"):
        raise SystemExit("Не удалось открыть сессию Hermes. Перезапустите приложение.")
    url = link["result"]["url"]
    if urlsplit(url).hostname != "127.0.0.1":
        raise SystemExit("Hermes вернул внешний адрес вместо локального.")
    print("HERMES_CHAT " + json.dumps(url), flush=True)


if __name__ == "__main__":
    launch()
