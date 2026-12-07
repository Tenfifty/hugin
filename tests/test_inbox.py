from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from hugin import inbox
from hugin.config import SharedConfig
from hugin.inbox import Suggestion

GTD = """\
# Todo
## Vecka
### Måndag
- [ ] Boka hotell, Lund
## Soon
- [ ] Kontakta Robin
## Later
- Måla om altantrappan
"""


class InboxTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.gtd = self.base / "gtd.md"
        self.state = self.base / "state"

    def cfg(self, *, language: str = "sv", gtd: bool = True, **extra) -> SharedConfig:
        merged = {"language": language, "inbox": {"state_dir": str(self.state)}, **extra}
        if gtd:
            merged["gtd_path"] = str(self.gtd)
        return SharedConfig(**SharedConfig.fields_from_merged(merged))

    def ledger_rows(self) -> list[dict]:
        path = self.state / inbox.LEDGER_NAME
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class FormatLineTests(unittest.TestCase):
    def test_text_date_and_link(self) -> None:
        line = inbox.format_line(
            Suggestion(
                key="k",
                text="Skicka offerten",
                link_target="summary-20261127-140122",
                link_label="möte 27/11",
                date=date(2026, 12, 3),
            )
        )
        self.assertEqual(
            line, "- [ ] Skicka offerten `2026-12-03` [[summary-20261127-140122|möte 27/11]]"
        )

    def test_text_alone(self) -> None:
        self.assertEqual(inbox.format_line(Suggestion("k", "Ring Anna")), "- [ ] Ring Anna")

    def test_bullet_and_line_breaks_in_the_source_text_are_dropped(self) -> None:
        line = inbox.format_line(Suggestion("k", "- [ ] Ring\n  Anna", link_target="not"))
        self.assertEqual(line, "- [ ] Ring Anna [[not]]")


class InsertLinesTests(unittest.TestCase):
    def test_new_section_goes_directly_above_soon(self) -> None:
        out = inbox.insert_lines(GTD, ["- [ ] Ny"], "sv")
        self.assertEqual(
            out,
            GTD.replace("## Soon\n", "## Inkorg\n- [ ] Ny\n## Soon\n"),
        )

    def test_new_section_goes_above_the_dated_section(self) -> None:
        text = "# Todo\n## Tidssatt\n- [ ] Ett `2026-12-08`\n## Soon\n- [ ] Två\n"
        out = inbox.insert_lines(text, ["- [ ] Ny"], "sv")
        self.assertEqual(out, text.replace("## Tidssatt\n", "## Inkorg\n- [ ] Ny\n## Tidssatt\n"))

    def test_new_section_goes_last_when_there_is_no_soon(self) -> None:
        out = inbox.insert_lines("# Todo\n- [ ] Ett\n\n", ["- [ ] Ny"], "en")
        self.assertEqual(out, "# Todo\n- [ ] Ett\n## Inbox\n- [ ] Ny\n")

    def test_lines_go_last_in_an_existing_section(self) -> None:
        text = "## Inkorg\n- [ ] Gammal\n\n## Soon\n- [ ] Kontakta Robin\n"
        out = inbox.insert_lines(text, ["- [ ] Ny", "- [ ] Nyare"], "sv")
        self.assertEqual(
            out, "## Inkorg\n- [ ] Gammal\n- [ ] Ny\n- [ ] Nyare\n\n## Soon\n- [ ] Kontakta Robin\n"
        )

    def test_empty_section_between_two_headings(self) -> None:
        out = inbox.insert_lines("## Inkorg\n## Soon\n- [ ] Ett\n", ["- [ ] Ny"], "sv")
        self.assertEqual(out, "## Inkorg\n- [ ] Ny\n## Soon\n- [ ] Ett\n")

    def test_section_ends_at_a_level_one_heading_but_not_at_a_subheading(self) -> None:
        text = "## Inkorg\n### Från möten\n- [ ] Gammal\n# Annat\ntext\n"
        out = inbox.insert_lines(text, ["- [ ] Ny"], "sv")
        self.assertEqual(out, "## Inkorg\n### Från möten\n- [ ] Gammal\n- [ ] Ny\n# Annat\ntext\n")

    def test_section_last_in_a_file_without_final_newline(self) -> None:
        out = inbox.insert_lines("## Soon\n- [ ] Ett\n## Inkorg\n- [ ] Gammal", ["- [ ] Ny"], "sv")
        self.assertEqual(out, "## Soon\n- [ ] Ett\n## Inkorg\n- [ ] Gammal\n- [ ] Ny\n")

    def test_section_last_in_a_file_with_final_newline(self) -> None:
        out = inbox.insert_lines("## Inkorg\n- [ ] Gammal\n", ["- [ ] Ny"], "sv")
        self.assertEqual(out, "## Inkorg\n- [ ] Gammal\n- [ ] Ny\n")

    def test_crlf_files_keep_their_line_endings(self) -> None:
        out = inbox.insert_lines("## Inkorg\r\n- [ ] Gammal\r\n## Soon\r\n", ["- [ ] Ny"], "sv")
        self.assertEqual(out, "## Inkorg\r\n- [ ] Gammal\r\n- [ ] Ny\r\n## Soon\r\n")

    def test_nothing_to_add_leaves_the_text_alone(self) -> None:
        self.assertEqual(inbox.insert_lines(GTD, [], "sv"), GTD)


class AddTests(InboxTestCase):
    def test_off_without_a_configured_gtd_file(self) -> None:
        cfg = self.cfg(gtd=False)
        self.assertFalse(inbox.enabled(cfg))
        self.assertEqual(inbox.add(cfg, [Suggestion("a", "Ett")]), [])
        self.assertFalse(self.state.exists())

    def test_agenda_section_is_a_fallback_for_the_path(self) -> None:
        cfg = self.cfg(gtd=False, agenda={"gtd_path": str(self.gtd)})
        self.assertEqual(inbox.gtd_path(cfg), self.gtd)

    def test_shared_key_wins_over_the_agenda_section(self) -> None:
        cfg = self.cfg(agenda={"gtd_path": str(self.base / "annan.md")})
        self.assertEqual(inbox.gtd_path(cfg), self.gtd)

    def test_configured_but_missing_file_is_an_error(self) -> None:
        with self.assertRaises(FileNotFoundError):
            inbox.add(self.cfg(), [Suggestion("a", "Ett")])
        self.assertFalse((self.state / inbox.LEDGER_NAME).exists())

    def test_writes_the_lines_and_records_them(self) -> None:
        self.gtd.write_text(GTD, encoding="utf-8")
        written = inbox.add(
            self.cfg(),
            [
                Suggestion("meeting:1:0", "Fråga Erik om skärmen", "summary-1", "möte 23/11"),
                Suggestion("meeting:1:1", "Skriv till Kim", "summary-1", "möte 23/11"),
            ],
        )
        self.assertEqual([s.key for s in written], ["meeting:1:0", "meeting:1:1"])
        self.assertEqual(
            self.gtd.read_text(encoding="utf-8"),
            GTD.replace(
                "## Soon\n",
                "## Inkorg\n"
                "- [ ] Fråga Erik om skärmen [[summary-1|möte 23/11]]\n"
                "- [ ] Skriv till Kim [[summary-1|möte 23/11]]\n"
                "## Soon\n",
            ),
        )
        rows = self.ledger_rows()
        self.assertEqual([(r["key"], r["status"]) for r in rows], [("meeting:1:0", "written"), ("meeting:1:1", "written")])
        self.assertEqual(list(self.base.glob(".gtd.md.*")), [])

    def test_a_suggestion_is_never_written_twice(self) -> None:
        self.gtd.write_text(GTD, encoding="utf-8")
        cfg = self.cfg()
        inbox.add(cfg, [Suggestion("a", "Ett")])
        # The user deletes the line: the file no longer shows it was suggested.
        self.gtd.write_text(GTD, encoding="utf-8")
        written = inbox.add(cfg, [Suggestion("a", "Ett, omformulerat"), Suggestion("b", "Två")])
        self.assertEqual([s.key for s in written], ["b"])
        self.assertNotIn("Ett", self.gtd.read_text(encoding="utf-8"))
        self.assertIn("- [ ] Två\n", self.gtd.read_text(encoding="utf-8"))

    def test_same_key_twice_in_one_call_is_written_once(self) -> None:
        self.gtd.write_text(GTD, encoding="utf-8")
        written = inbox.add(self.cfg(), [Suggestion("a", "Ett"), Suggestion("a", "Ett igen")])
        self.assertEqual([s.text for s in written], ["Ett"])

    def test_marked_suggestions_are_not_written_later(self) -> None:
        self.gtd.write_text(GTD, encoding="utf-8")
        cfg = self.cfg()
        inbox.mark(cfg, [Suggestion("a", "Ett")], "covered")
        self.assertEqual(inbox.add(cfg, [Suggestion("a", "Ett")]), [])
        self.assertEqual(self.gtd.read_text(encoding="utf-8"), GTD)
        self.assertEqual(self.ledger_rows()[0]["status"], "covered")

    def test_file_mode_survives_the_replace(self) -> None:
        self.gtd.write_text(GTD, encoding="utf-8")
        self.gtd.chmod(0o640)
        inbox.add(self.cfg(), [Suggestion("a", "Ett")])
        self.assertEqual(self.gtd.stat().st_mode & 0o777, 0o640)

    def test_english_heading(self) -> None:
        self.gtd.write_text("## Soon\n- [ ] One\n", encoding="utf-8")
        inbox.add(self.cfg(language="en"), [Suggestion("a", "Two")])
        self.assertEqual(self.gtd.read_text(encoding="utf-8"), "## Inbox\n- [ ] Two\n## Soon\n- [ ] One\n")

    def test_unreadable_ledger_line_is_an_error_not_a_reset(self) -> None:
        self.state.mkdir()
        (self.state / inbox.LEDGER_NAME).write_text("not json\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            inbox.seen_keys(self.cfg())


if __name__ == "__main__":
    unittest.main()
