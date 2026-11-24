from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    manifest = json.loads((ROOT / "config" / "model_manifest.json").read_text(encoding="utf-8"))
    files = {
        ROOT / "models" / model["checkpoint"]: model["sha256"]
        for model in manifest["models"].values()
    }
    failed = False
    for path, expected in files.items():
        if not path.is_file():
            print(f"MISSING {path}")
            failed = True
            continue
        actual = sha256(path)
        status = "OK" if actual == expected else "MISMATCH"
        print(f"{status} {path.relative_to(ROOT)} {actual}")
        failed |= actual != expected
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
