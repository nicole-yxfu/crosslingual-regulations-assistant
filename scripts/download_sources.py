"""Download the corpus PDFs listed in data/sources.json into data/raw/.

The PDFs are public University of Stuttgart documents, but they are not
committed to the repo (data/raw/ is gitignored); this script is the
reproducible way to get them.

Usage:
    python scripts/download_sources.py            # download missing files
    python scripts/download_sources.py --force    # re-download everything

Writes data/raw/checksums.json (doc_id -> sha256, bytes, url) so later runs
can tell whether a source document changed upstream.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "sources.json"
RAW_DIR = ROOT / "data" / "raw"
CHECKSUMS = RAW_DIR / "checksums.json"

USER_AGENT = "crosslingual-regulations-assistant/0.1 (research corpus download)"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def looks_like(fmt: str, data: bytes) -> bool:
    if fmt == "pdf":
        return data.startswith(b"%PDF")
    return b"<html" in data[:2048].lower()


def fetch(url: str, dest: Path, fmt: str = "pdf", retries: int = 3) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if not looks_like(fmt, data):
                raise ValueError(f"response is not {fmt} (starts with {data[:16]!r})")
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return
        except Exception as exc:  # noqa: BLE001 - report and retry any failure
            if attempt == retries:
                raise
            print(f"  attempt {attempt} failed ({exc}); retrying", file=sys.stderr)
            time.sleep(2 * attempt)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="re-download existing files")
    args = parser.parse_args()

    docs = json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    checksums = json.loads(CHECKSUMS.read_text()) if CHECKSUMS.exists() else {}

    failed = []
    for doc in docs:
        if doc.get("local_only"):
            # Not downloadable and not redistributed: only check it is in place.
            local = ROOT / doc["local_file"]
            status = "present" if local.exists() else f"MISSING — copy it to {doc['local_file']}"
            print(f"local  {doc['doc_id']} ({status})")
            continue
        fmt = doc.get("format", "pdf")
        dest = RAW_DIR / f"{doc['doc_id']}.{fmt}"
        if dest.exists() and not args.force:
            print(f"skip   {doc['doc_id']} (exists)")
        else:
            print(f"fetch  {doc['doc_id']} <- {doc['url']}")
            try:
                fetch(doc["url"], dest, fmt)
            except Exception as exc:  # noqa: BLE001
                print(f"FAILED {doc['doc_id']}: {exc}", file=sys.stderr)
                failed.append(doc["doc_id"])
                continue
            time.sleep(1)  # be polite to the university server

        digest = sha256(dest)
        old = checksums.get(doc["doc_id"], {}).get("sha256")
        if old and old != digest:
            print(f"  NOTE: {doc['doc_id']} changed since last download")
        checksums[doc["doc_id"]] = {
            "sha256": digest,
            "bytes": dest.stat().st_size,
            "url": doc["url"],
        }

    CHECKSUMS.write_text(json.dumps(checksums, indent=2) + "\n", encoding="utf-8")
    remote = [d for d in docs if not d.get("local_only")]
    print(f"\n{len(remote) - len(failed)}/{len(remote)} downloadable documents in {RAW_DIR.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
