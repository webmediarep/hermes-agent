"""Start the isolated Windows edition of Hermes with the office Qwen provider."""
import getpass
import http.client
import json
import os
from pathlib import Path
import ssl
import sys
import tempfile
from urllib.parse import urlsplit


def write_file(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def verify(endpoint, cert, key):
    url = urlsplit(endpoint)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=str(cert))
    conn = http.client.HTTPSConnection(url.hostname, url.port, context=context, timeout=10)
    try:
        conn.request("GET", url.path + "/models", headers={"Authorization": "Bearer " + key})
        response = conn.getresponse()
        if response.status == 401:
            return False
        if response.status == 403:
            raise SystemExit("Доступ запрещён (403). Проверьте офисную сеть или VPN и права ключа.")
        if response.status != 200:
            raise SystemExit(f"Сервер ONYX вернул HTTP {response.status}.")
        models = json.loads(response.read(1048576))["data"]
        if not any(item["id"] == "onyx-1" for item in models):
            raise SystemExit("Модель onyx-1 недоступна с этим ключом.")
    except ssl.SSLError as exc:
        raise SystemExit(f"Не удалось подтвердить сертификат ONYX. {exc}") from None
    except OSError as exc:
        raise SystemExit(f"Сервер ONYX недоступен. Проверьте офисную сеть или VPN. {exc}") from None
    finally:
        conn.close()
    return True


def credential(home, endpoint, cert, change):
    supplied = os.environ.get("ONYX_API_KEY", "").strip()
    if supplied and not change:
        if not verify(endpoint, cert, supplied):
            raise SystemExit("Сервер отклонил ONYX_API_KEY (401).")
        return supplied
    import win32crypt
    saved = home / "onyx.dpapi"
    if saved.is_file() and not change:
        try:
            key = win32crypt.CryptUnprotectData(saved.read_bytes(), None, None, None, 1)[1].decode()
        except win32crypt.error:
            print("Не удалось расшифровать ключ для этой учётной записи Windows.")
        else:
            if verify(endpoint, cert, key):
                return key
            print("Сохранённый ключ отклонён (401).")
    if not sys.stdin.isatty():
        raise SystemExit("Задайте ONYX_API_KEY или запустите EXE в терминале.")
    print("Ключ сохранится в зашифрованном виде для вашей учётной записи Windows.")
    while True:
        key = getpass.getpass("Вставьте личный ключ ONYX и нажмите Enter (ввод скрыт) > ").strip()
        if not key:
            raise SystemExit("Ключ не введён.")
        if key.isascii() and key.isprintable() and " " not in key and verify(endpoint, cert, key):
            write_file(saved, win32crypt.CryptProtectData(key.encode(), "Hermes Qwen", None, None, None, 1))
            return key
        print("Проверьте ключ. Вставьте только его значение без слова Bearer.")


def configure(home, endpoint, cert, *, desktop=False):
    from ruamel.yaml import YAML
    from io import StringIO
    yaml = YAML(typ="safe")
    path = home / "config.yaml"
    data = yaml.load(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = data or {"_config_version": 59}
    data.setdefault("telemetry", {}).setdefault(
        "shared_metrics", {"enabled": False, "send": False, "offer_version": 2})
    data["model"] = {"provider": "custom:onyx", "default": "onyx-1"}
    providers = [p for p in data.get("custom_providers", []) if p.get("name") != "onyx"]
    providers.append({
        "name": "onyx", "base_url": endpoint, "key_env": "ONYX_API_KEY",
        "api_mode": "chat_completions", "model": "onyx-1", "ssl_ca_cert": str(cert),
        "models": {"onyx-1": {"context_length": 1000000}},
    })
    data["custom_providers"] = providers
    data.setdefault("model_overrides", {})["custom:onyx"] = {
        "onyx-1": {"supports_vision": True, "supports_reasoning": True}}
    if desktop:
        data["webapp"] = {"enabled": True, "host": "127.0.0.1", "port": 19129}
        data.setdefault("onboarding", {}).update(run=False, profile_build="off")
        data.setdefault("display", {}).setdefault("language", "ru")
    else:
        data.setdefault("display", {})["interface"] = "cli"
    output = StringIO()
    yaml.default_flow_style = False
    yaml.dump(data, output)
    write_file(path, output.getvalue().encode("utf-8"))


def run():
    base = Path(__file__).resolve().parent
    home = Path(os.environ["LOCALAPPDATA"]) / "HermesQwen" / "profile"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["HERMES_HOME"] = str(home)
    os.environ["HERMES_DISABLE_LAZY_INSTALLS"] = "1"
    os.environ.pop("HERMES_RUNTIME_DIR", None)
    os.environ.pop("HERMES_TUI_GATEWAY_URL", None)
    endpoint = (base / "endpoint.txt").read_text().strip()
    cert = base / "office.pem"
    host = urlsplit(endpoint).hostname
    for name in ("NO_PROXY", "no_proxy"):
        os.environ[name] = ",".join(filter(None, [os.environ.get(name), host, "localhost", "127.0.0.1"]))
    args = sys.argv[1:]
    change = args[:1] == ["--change-key"]
    if change:
        args.pop(0)
    if not args:
        print("Hermes Agent  •  Qwen4  /  ONYX-1", flush=True)
    os.environ["ONYX_API_KEY"] = credential(home, endpoint, cert, change)
    configure(home, endpoint, cert)
    agent = str(base / "agent")
    sys.path.insert(0, agent)
    os.environ["PYTHONPATH"] = agent
    sys.argv = ["hermes", "chat", "--cli", *args]
    from hermes_cli.main import main
    return main()


if __name__ == "__main__":
    raise SystemExit(run())
