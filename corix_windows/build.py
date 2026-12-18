"""Cross-build a self-contained Windows x64 edition from the Hermes lockfiles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tarfile
import tempfile
import tomllib
from urllib.parse import urlsplit
import zipfile

from pack_window import icon, pack_window

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def artifact(name, path):
    lock = json.loads((ROOT / "pm/lock.json").read_text(encoding="utf-8"))
    item = lock["packages"][name]["artifacts"]["win32-x64"]
    if not path.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "3", item["url"].replace("+", "%2B"),
                        "-o", str(path)], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(f"Bad digest for {name}")
    return path


def dependencies(work):
    requirements = work / "requirements.txt"
    target = work / "win/Lib/site-packages"
    subprocess.run(["uv", "export", "--frozen", "--no-dev", "--no-emit-project",
                    "-o", str(requirements)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["uv", "pip", "install", "--python-platform", "x86_64-pc-windows-msvc",
                    "--python-version", "3.14", "--only-binary=:all:", "--target", str(target),
                    "--require-hashes", "-r", str(requirements)], cwd=ROOT, check=True)
    return target


def source_files():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dirs = set(project["tool"]["setuptools"]["packages"]["find"]["include"])
    dirs.update(["skills", "plugin-catalog", "locales"])
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    for name in files:
        if name.split("/")[0] in dirs or ("/" not in name and name.endswith(".py")) or name in {
            "LICENSE", "pyproject.toml", "uv.lock", "SOUL.md", "hermes", "README.md",
        }:
            yield name


def pack(work, cert, endpoint, renderer, smoke):
    packages = dependencies(work)
    python = artifact("python", work / "python.tgz")
    ripgrep = artifact("ripgrep", work / "rg.zip")
    with zipfile.ZipFile(work / "payload.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        with tarfile.open(python, "r:gz") as archive:
            for f in archive:
                if f.isfile() and not f.name.endswith((".pdb", ".pyc")) and not f.name.startswith(
                    ("python/Lib/site-packages/", "python/Lib/test/", "python/Lib/ensurepip/")
                ):
                    z.writestr(f.name, archive.extractfile(f).read())
        with zipfile.ZipFile(ripgrep) as rg:
            for name in rg.namelist():
                if name.endswith(("/rg.exe", "/COPYING", "/LICENSE-MIT", "/UNLICENSE")):
                    z.writestr("bin/" + name.split("/")[-1], rg.read(name))
        for file in sorted(packages.rglob("*")):
            if file.is_file() and "__pycache__" not in file.parts:
                z.write(file, "python/Lib/site-packages/" + file.relative_to(packages).as_posix())
        for name in source_files():
            z.write(ROOT / name, "agent/" + name)
        z.write(HERE / "start.py", "start.py")
        z.writestr("office.pem", cert)
        z.writestr("endpoint.txt", endpoint)
        if renderer:
            pack_window(z, work, renderer, smoke)


def compile_exe(work, key_file, desktop):
    # Never include the access key in the archive unpacked onto the target PC,
    # command-line arguments, shared compiler cache or repository.
    key = key_file.read_bytes().strip() if key_file else b""
    if key_file and (not key or not all(33 <= c <= 126 for c in key)):
        raise ValueError("Expected one nonempty ASCII token")
    with tempfile.TemporaryDirectory(dir=work) as folder:
        temp = Path(folder)
        (temp / "go.mod").write_text("module hermeslauncher\n\ngo 1.24\n")
        shutil.copyfile(HERE / "unpack.go", temp / "unpack.go")
        shutil.copyfile(HERE / ("desktop.go" if desktop else "main.go"), temp / "main.go")
        if desktop:
            shutil.copyfile(icon(work), temp / "icon.syso")
        shutil.copyfile(work / "payload.zip", temp / "payload.zip")
        (temp / "access.txt").write_bytes(key)
        exe = temp / "Hermes-Qwen.exe"
        env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                   GOCACHE=str(temp / "cache"), GOTELEMETRY="off")
        flags = "-s -w -H=windowsgui" if desktop else "-s -w"
        subprocess.run(["go", "build", "-trimpath", "-ldflags=" + flags, "-o", str(exe), "."],
                       cwd=temp, env=env, check=True)
        if key_file:
            exe.chmod(0o600)
        output = work / ("Hermes-Qwen-Personal.exe" if key_file else exe.name)
        if desktop:
            output = work / "Hermes-Qwen-Chat.exe"
        os.replace(exe, output)
        print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--key-file", type=Path,
                        help="Private build only. Anyone with the EXE can recover this key.")
    parser.add_argument("--renderer", type=Path, help="dist-webapp directory for the GUI edition")
    parser.add_argument("--smoke", action="store_true", help="Exercise the test-only Electron UI")
    args = parser.parse_args()
    if args.smoke and (args.endpoint != "https://127.0.0.1:19876/v1" or not args.key_file
                       or args.key_file.read_bytes().strip() != b"dummy-test-token"):
        parser.error("UI smoke is restricted to the local fixture")
    url = urlsplit(args.endpoint)
    if (url.scheme != "https" or not url.hostname or url.username or url.password or
            url.path != "/v1" or url.query or url.fragment):
        parser.error("Expected https://host[:port]/v1")
    cert = args.cert.read_bytes()
    if b"PRIVATE KEY" in cert or cert.count(b"BEGIN CERTIFICATE") != 1:
        parser.error("Expected a single public PEM certificate")
    ssl.PEM_cert_to_DER_cert(cert.decode("ascii"))
    work = args.out.resolve()
    work.mkdir(parents=True, exist_ok=True)
    pack(work, cert, args.endpoint, args.renderer, args.smoke)
    compile_exe(work, args.key_file, bool(args.renderer))


if __name__ == "__main__":
    main()
