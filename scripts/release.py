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
    entries = subprocess.check_output(["git", "ls-tree", "-rz", "HEAD"], cwd=ROOT)
    files = {}
    for line in entries.rstrip(b"\0").split(b"\0"):
        meta, path = line.split(b"\t", 1)
        mode, kind, oid = meta.split()
        name = path.decode()
        if (mode not in (b"100644", b"100755") or kind != b"blob"
                or set(Path(name).parts) & {".1c-toolkit", ".toolkit", ".git", "dist", ".env", ".v8-project.json", "__pycache__"}
                or name.lower().endswith((".epf", ".dt", ".cf", ".cfe", ".log", ".sqlite", ".pem", ".key"))):
            raise RuntimeError("Refusing local state, link or private artifact")
        files[name] = (int(mode, 8), oid)
    # Read committed bytes even with core.autocrlf or uncommitted local changes.
    blobs = subprocess.check_output(["git", "cat-file", "--batch"], cwd=ROOT,
                                    input=b"".join(files[n][1]+b"\n" for n in sorted(files)))
    offset = 0
    with zipfile.ZipFile(archive, "w") as z:
        for name in sorted(files):
            mode, oid = files[name]
            head = blobs.index(b"\n", offset)
            actual, kind, size = blobs[offset:head].split()
            if (actual, kind) != (oid, b"blob"):
                raise RuntimeError("Unexpected Git object")
            data = blobs[head+1:head+1+int(size)]
            offset = head+2+int(size)
            info = zipfile.ZipInfo(f"1c-agent-toolkit/{name}", date_time=(2026, 12, 11, 0, 0, 0))
            info.external_attr = mode << 16
            info.create_system = 3
            z.writestr(info, data)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n", encoding="utf-8", newline="\n")
    print(f"Built {archive.name}: {archive.stat().st_size} bytes; SHA256 {digest}")


if __name__ == "__main__":
    main()
