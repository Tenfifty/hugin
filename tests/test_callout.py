from __future__ import annotations

import io
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from hugin import callout

NOW = datetime(2026, 12, 4, 5, 12)


def link_params(text: str) -> dict[str, str]:
    url = text.rsplit("](", 1)[1].rstrip(")\n")
    parsed = urlparse(url)
    assert parsed.scheme == "claude-cli" and parsed.hostname == "open", url
    return {k: v[0] for k, v in parse_qs(parsed.query).items()}


class RecordCalloutTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.journal = Path(self.dir.name) / "journal.md"
        self.journal.write_text("## <2026-12-04 Fri>\n", encoding="utf-8")
        os.chmod(self.journal, 0o640)

    def tearDown(self):
        self.dir.cleanup()

    def test_prepends_quoted_body(self):
        callout.record_callout(self.journal, "failure", "Backup", "line one\n\nline two\n", now=NOW)
        self.assertEqual(
            self.journal.read_text(encoding="utf-8"),
            "> [!failure] Backup — 2026-12-04 05:12\n> line one\n>\n> line two\n\n## <2026-12-04 Fri>\n",
        )
        self.assertEqual(self.journal.stat().st_mode & 0o777, 0o640)
        self.assertEqual(list(Path(self.dir.name).iterdir()), [self.journal])

    def test_no_link_without_fix(self):
        callout.record_callout(self.journal, "note", "Kivra", "Run it.", now=NOW)
        self.assertNotIn("claude-cli://", self.journal.read_text(encoding="utf-8"))

    def test_fix_link_round_trips(self):
        body = "`hugin-sessions sync` met (new) types & more: `claude type:x`."
        callout.record_callout(self.journal, "warning", "Entry types", body,
                               fix="", cwd=Path("/home/u/vault"), source="backup.sh", now=NOW)
        lines = self.journal.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "> [!warning] Entry types — 2026-12-04 05:12")
        self.assertTrue(lines[2].startswith("> [Open in Claude Code](claude-cli://open?cwd=/home/u/vault&q="))
        params = link_params(lines[2])
        self.assertEqual(params["cwd"], "/home/u/vault")
        q = params["q"]
        self.assertTrue(q.startswith(callout.DEFAULT_FIX_PROMPT))
        self.assertIn(f"remove the callout from `{self.journal}`", q)
        self.assertIn("written by `backup.sh`", q)
        self.assertTrue(q.endswith(f"> [!warning] Entry types — 2026-12-04 05:12\n> {body}"))

    def test_custom_prompt(self):
        callout.record_callout(self.journal, "todo", "Repo hygiene", "x", fix="Clean up.", now=NOW)
        q = link_params(self.journal.read_text(encoding="utf-8").splitlines()[2])["q"]
        self.assertTrue(q.startswith("Clean up.\n\n"))

    def test_long_body_cut_in_prompt_only(self):
        body = "\n".join(f"line {i} " + "x" * 80 for i in range(200))
        callout.record_callout(self.journal, "todo", "Long", body, fix="", now=NOW)
        text = self.journal.read_text(encoding="utf-8")
        self.assertIn("line 199", text.split("claude-cli://")[0])
        q = link_params(text.split("\n\n## ")[0].splitlines()[-1])["q"]
        self.assertLessEqual(len(q), callout.MAX_PROMPT)
        self.assertTrue(q.endswith("(cut; the whole callout is in the journal)"))


class MainTest(unittest.TestCase):
    def test_stdin_body_and_fix_last(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d) / "journal.md"
            journal.write_text("", encoding="utf-8")
            with mock.patch("sys.stdin", io.StringIO("a\nb\n")):
                rc = callout.main(["todo", "T", "-", "--journal", str(journal), "--cwd", d, "--fix"])
            self.assertEqual(rc, 0)
            lines = journal.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[1:3], ["> a", "> b"])
            self.assertIn("claude-cli://open", lines[3])

    def test_missing_journal_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch("sys.stderr", io.StringIO()) as err:
                rc = callout.main(["failure", "T", "body", "--journal", str(Path(d) / "none.md")])
            self.assertEqual(rc, 1)
            self.assertIn("T: body", err.getvalue())


if __name__ == "__main__":
    unittest.main()
