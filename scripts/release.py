#!/usr/bin/env python3
"""Build a reproducible source archive from the exact tracked Git tree."""
import hashlib
from pathlib import Path
import subprocess
import zipfile

from toolkit import VERSION

ROOT = Path(__file__).resolve().parents[1]


def main():
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    archive = out / f"1c-agent-toolkit-{VERSION}.zip"
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name in sorted(x for x in files if x):
            if name.startswith((".toolkit/", ".git/", "dist/")):
                raise RuntimeError("Private/generated state must never be tracked")
            data = (ROOT / name).read_bytes()
            info = zipfile.ZipInfo(f"1c-agent-toolkit/{name}", date_time=(2026, 12, 11, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            z.writestr(info, data)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"Built {archive.name}: {archive.stat().st_size} bytes; SHA256 {digest}")


if __name__ == "__main__":
    main()
