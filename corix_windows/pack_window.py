"""Combine the official Hermes Desktop renderer with a sandboxed Electron window."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent / "apps/desktop"
ELECTRON_HASH = "7af18e85a1537b832924ae3b0e5146602f2f4f4b0c77c74e4ae0dc251ca338f9"


def pack_window(z, work, renderer, smoke):
    version = json.loads((DESKTOP / "package.json").read_text())["devDependencies"]["electron"]
    electron = work / "electron.zip"
    if not electron.exists():
        url = f"https://github.com/electron/electron/releases/download/v{version}/electron-v{version}-win32-x64.zip"
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", str(electron)], check=True)
    if hashlib.sha256(electron.read_bytes()).hexdigest() != ELECTRON_HASH:
        raise ValueError("Electron digest mismatch")
    with zipfile.ZipFile(electron) as runtime:
        for name in runtime.namelist():
            if name.endswith("/") or name == "resources/default_app.asar":
                continue
            if name.startswith("locales/") and name not in ("locales/en-US.pak", "locales/ru.pak"):
                continue
            target = "Hermes Chat.exe" if name == "electron.exe" else name
            z.writestr("window/" + target, runtime.read(name))
    prefix = "window/resources/app/"
    z.writestr(prefix + "package.json", json.dumps({
        "name": "hermes-qwen-chat", "productName": "Hermes Qwen", "version": "1.0.0", "main": "window.cjs"}))
    for name in ("icon.ico", "icon.png"):
        z.write(DESKTOP / "assets" / name, prefix + name)
    z.write(HERE / "desktop.py", "desktop.py")
    z.write(HERE / "loading.html", prefix + "loading.html")
    host = (HERE / "window.cjs").read_text(encoding="utf-8")
    if smoke:
        host = host.replace("// UI_TEST_HOOK", "await require('./test-window.cjs')(win, app)")
        host = host.replace("if (win.isDestroyed()) return",
                            "fs.writeFileSync(path.join(process.env.TEST_OUTPUT, 'result.txt'), "
                            "String(e).split('#')[0]); app.quit(); return")
        z.write(HERE / "test-window.cjs", prefix + "test-window.cjs")
    z.writestr(prefix + "window.cjs", host)
    if not (renderer / "index.html").is_file() or not (renderer / "renderer-manifest.json").is_file():
        raise ValueError("Run node apps/desktop/scripts/build-webapp.mjs first")
    for f in renderer.rglob("*"):
        if f.is_file():
            z.write(f, "agent/apps/desktop/dist-webapp/" + f.relative_to(renderer).as_posix())


def icon(work):
    out = work / "icon.syso"
    subprocess.run(["go", "run", "github.com/akavel/rsrc@v0.10.2", "-arch", "amd64",
                    "-ico", str(DESKTOP / "assets/icon.ico"), "-o", str(out)], check=True,
                   env=dict(os.environ, GOCACHE=str(work / "icon-cache"), GOPATH=str(work / "icon-go")))
    return out
