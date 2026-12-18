"""Drive a fresh interactive EXE in a real Windows pseudoconsole using bundled pywinpty."""
import re
import sys
import time

from winpty import PtyProcess


def main(executable, prompt, reply):
    child = PtyProcess.spawn([executable], dimensions=(36, 140))
    child.fileobj.settimeout(1)
    output = ""
    sent = False
    deadline = time.monotonic() + 125
    try:
        while time.monotonic() < deadline:
            try:
                output += child.read(8192)
            except TimeoutError:
                continue
            except EOFError:
                break
            text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", output)
            if not sent and ("Ask anything" in text or "/ commands" in text):
                time.sleep(0.5)
                child.write(prompt + "\r")
                sent = True
            if sent and reply in text:
                child.write("/exit\r")
                time.sleep(2)
                print(output)
                return
        print(output[-3500:])
        raise SystemExit("Interactive reply missing")
    finally:
        child.close(force=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
