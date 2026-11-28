"""Private data never goes into git.

The WhatsApp questions and the student guide live in data/local/ (gitignored).
.gitignore alone is not enough: a file that was tracked before it was moved
into data/local/ stays tracked (this happened once, see the git history
cleanup on 2026-11-25). These tests look at what git actually tracks.

Where the private question file exists (the author's machine), every tracked
file is also searched for the private question texts. In CI it does not exist,
so only the structural checks run.
"""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_FILES = [ROOT / "data" / "local" / "eval" / "questions_whatsapp_v1.jsonl",
                 ROOT / "data" / "local" / "eval" / "backlog_modules.jsonl",
                 ROOT / "data" / "local" / "eval" / "questions_holdout_whatsapp_v1.jsonl"]


def tracked_files() -> list[str] | None:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None  # not a git checkout (e.g. a source archive)
    return out.stdout.splitlines()


class PrivateDataNotTracked(unittest.TestCase):
    def setUp(self):
        self.files = tracked_files()
        if self.files is None:
            self.skipTest("not a git checkout")

    def test_nothing_under_data_local_is_tracked(self):
        self.assertEqual([f for f in self.files if f.startswith("data/local/")], [])

    def test_no_tracked_question_row_comes_from_whatsapp(self):
        bad = []
        for f in self.files:
            if not f.endswith(".jsonl"):
                continue
            with (ROOT / f).open(encoding="utf-8") as fh:
                for n, line in enumerate(fh, 1):
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    # result rows may name the source, but never carry text for it
                    if row.get("source") == "whatsapp_group" and (row.get("text") or row.get("query")):
                        bad.append(f"{f}:{n}")
        self.assertEqual(bad, [])

    def test_private_question_texts_appear_in_no_tracked_file(self):
        texts = set()
        for p in PRIVATE_FILES:
            if p.exists():
                with p.open(encoding="utf-8") as fh:
                    texts |= {json.loads(line)["text"].strip() for line in fh if line.strip()}
        if not texts:
            self.skipTest("private question files not present (CI)")
        hits = []
        for f in self.files:
            try:
                content = (ROOT / f).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            hits += [f for t in texts if len(t) > 15 and t in content]
        self.assertEqual(sorted(set(hits)), [])


if __name__ == "__main__":
    unittest.main()
