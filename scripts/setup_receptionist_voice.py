"""Plan or explicitly install the hash-pinned, isolated noncommercial Hindi test voice."""

import argparse
import hashlib
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

REVISION = "5041a7a49ae5b3a0f30e6837769eb03fdbb231bd"  # pragma: allowlist secret
VOICE_BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}/hi/hi_IN/pratham/medium/"
FILES = [
    ("piper_tts-1.8.0-cp39-abi3-win_amd64.whl", "https://files.pythonhosted.org/packages/12/9c/c736d1961cf9ce0655278731b9430df41892ca2ded7b09dabcb340612158/piper_tts-1.8.0-cp39-abi3-win_amd64.whl", "5da9bfdb05dfe15da3536859d422e605483ffa6d2b3ec2c5b9593bae6b5aa6a4"),  # pragma: allowlist secret
    ("pathvalidate-3.3.1-py3-none-any.whl", "https://files.pythonhosted.org/packages/9a/70/875f4a23bfc4731703a5835487d0d2fb999031bd415e7d17c0ae615c18b7/pathvalidate-3.3.1-py3-none-any.whl", "5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f"),  # pragma: allowlist secret
    ("hi_IN-pratham-medium.onnx", VOICE_BASE + "hi_IN-pratham-medium.onnx", "169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693"),  # pragma: allowlist secret
    ("hi_IN-pratham-medium.onnx.json", VOICE_BASE + "hi_IN-pratham-medium.onnx.json", "b68edd2cd7950dd436314013b7cd12e9699e5a3f6fe5af5af94294cf6aa7b9fd"),  # pragma: allowlist secret
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Requires explicit user installation approval")
    args = parser.parse_args()
    root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/receptionist-voice"
    print("Free development setup: Piper 1.8.0 + pathvalidate 3.3.1; approximately 98 MB download")
    print("Runtime:", root / "python-1.8.0")
    print("Hindi voice license: CC BY-NC-SA 4.0; noncommercial controlled tests only")
    print("Engine license: GPL-3.0-or-later; no paid service or Windows configuration change")
    if not args.install:
        print("PLAN ONLY: nothing downloaded or installed")
        return
    root.mkdir(parents=True, exist_ok=True)
    for name, url, digest in FILES:
        target = root / name
        if not target.exists():
            with urllib.request.urlopen(url, timeout=60) as source, target.open("xb") as destination:
                while chunk := source.read(1024 * 1024):
                    destination.write(chunk)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise RuntimeError("Hash mismatch; file preserved for review: " + name)
        print("PASS verified SHA-256:", name, flush=True)
    runtime = root / "python-1.8.0"
    complete = runtime / ".complete"
    if not complete.exists():
        if runtime.exists() and any(runtime.iterdir()):
            raise RuntimeError("Existing incomplete runtime preserved; review before retrying")
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--target", str(runtime),
                        str(root / FILES[0][0]), str(root / FILES[1][0])], check=True)
        complete.write_text("piper-tts==1.8.0\npathvalidate==3.3.1\n")
    print("PASS isolated voice runtime prepared; shared environment untouched")


if __name__ == "__main__":
    main()
