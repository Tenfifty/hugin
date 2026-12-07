"""Suggestions from the tools to the user: the inbox section of the GTD file.

A tool that finds something the user may want to do (a commitment made in a
meeting, a booking with a deadline) does not put it among the user's own tasks.
It appends a line to one section of ``gtd.md``, the inbox, and the user moves
or deletes it. Each line links to where it came from::

    - [ ] Skicka offerten till Anna `2026-12-03` [[summary-20261127-140122|möte 27/11]]

The date token is optional. See CONVENTIONS.md, "The inbox".

Nothing is suggested twice. Once a line is in the user's file it is theirs to
reword, move or delete, so the file cannot say what has been suggested before.
A ledger outside the vault does: one JSON line per suggestion, keyed by a
stable key the calling tool derives from the source (``meeting:<ts>:<n>``).

The feature is off until the GTD file is configured: ``gtd_path`` at the top
level of ``hugin.yaml`` (or ``agenda.gtd_path``, for a tool whose merged config
has the agenda section). ``add`` then returns an empty list and writes nothing.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

INBOX_HEADING_BY_LANGUAGE = {"en": "Inbox", "sv": "Inkorg"}
# The section the user promotes suggestions to. A new inbox is created just
# above it, so the two sit together; above the dated section when there is
# one, since the scheduling macros keep that directly above Soon.
SOON_HEADING = "Soon"
SCHEDULED_HEADINGS = ("Tidssatt", "Scheduled")
DEFAULT_STATE_DIR = Path.home() / ".hugin"
LEDGER_NAME = "inbox-ledger.jsonl"

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_LEADING_BULLET_RE = re.compile(r"^\s*[-*]\s+(\[[ xX]\]\s+)?")


@dataclass(frozen=True)
class Suggestion:
    """One line for the inbox.

    ``key`` identifies the suggestion across runs, whatever happens to its
    wording: derive it from the source, not from the text.
    """

    key: str
    text: str
    link_target: str = ""
    link_label: str = ""
    date: date | None = None


def gtd_path(cfg: Any) -> Path | None:
    """The configured GTD file, or None when the inbox is off."""
    raw = getattr(cfg, "raw", None) or {}
    value = raw.get("gtd_path")
    if not value and isinstance(raw.get("agenda"), dict):
        value = raw["agenda"].get("gtd_path")
    return Path(value).expanduser() if value else None


def enabled(cfg: Any) -> bool:
    return gtd_path(cfg) is not None


def state_dir(cfg: Any) -> Path:
    raw = getattr(cfg, "raw", None) or {}
    inbox = raw.get("inbox") if isinstance(raw.get("inbox"), dict) else {}
    value = inbox.get("state_dir")
    return Path(value).expanduser() if value else DEFAULT_STATE_DIR


def ledger_path(cfg: Any) -> Path:
    return state_dir(cfg) / LEDGER_NAME


def section_heading(language: str) -> str:
    return INBOX_HEADING_BY_LANGUAGE.get(language, INBOX_HEADING_BY_LANGUAGE["en"])


def format_line(suggestion: Suggestion) -> str:
    """The markdown line for a suggestion: checkbox, text, date, source link."""
    text = _LEADING_BULLET_RE.sub("", " ".join(suggestion.text.split()))
    parts = [f"- [ ] {text}"]
    if suggestion.date is not None:
        parts.append(f"`{suggestion.date.isoformat()}`")
    if suggestion.link_target:
        label = f"|{suggestion.link_label}" if suggestion.link_label else ""
        parts.append(f"[[{suggestion.link_target}{label}]]")
    return " ".join(parts)


# --------------------------------------------------------------------------- #
# Ledger
# --------------------------------------------------------------------------- #


def seen_keys(cfg: Any) -> set[str]:
    """Keys of everything already suggested or deliberately left out."""
    path = ledger_path(cfg)
    if not path.exists():
        return set()
    keys: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            keys.add(json.loads(line)["key"])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}:{number}: unreadable ledger line") from exc
    return keys


def unseen(cfg: Any, suggestions: Iterable[Suggestion]) -> list[Suggestion]:
    """The suggestions the ledger does not know, first occurrence of each key."""
    seen = seen_keys(cfg)
    out: list[Suggestion] = []
    for suggestion in suggestions:
        if suggestion.key in seen:
            continue
        seen.add(suggestion.key)
        out.append(suggestion)
    return out


def mark(cfg: Any, suggestions: Iterable[Suggestion], status: str) -> None:
    """Record suggestions in the ledger without writing them to the inbox.

    For what a tool decided not to suggest (``status="covered"``: the user
    already has a line for it), so a later run does not bring it back.
    """
    rows = [
        {
            "key": s.key,
            "status": status,
            "text": " ".join(s.text.split()),
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        for s in suggestions
    ]
    if not rows:
        return
    path = ledger_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------- #
# Writing the section
# --------------------------------------------------------------------------- #


def _find_heading(lines: list[str], name: str) -> int | None:
    for idx, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if match and match.group(1) == "##" and match.group(2) == name:
            return idx
    return None


def _section_end(lines: list[str], start: int) -> int:
    """Index of the first line after the section that starts at ``start``."""
    for idx in range(start + 1, len(lines)):
        match = _HEADING_RE.match(lines[idx])
        if match and len(match.group(1)) <= 2:
            return idx
    return len(lines)


def insert_lines(text: str, new_lines: list[str], language: str) -> str:
    """``text`` with ``new_lines`` last in the inbox section.

    A missing section is created directly above ``## Tidssatt`` (``##
    Scheduled``) or ``## Soon``, whichever comes first, or at the end of the
    file when there is neither. Everything else is left as it was.
    """
    if not new_lines:
        return text
    heading = section_heading(language)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    start = _find_heading(lines, heading)

    if start is not None:
        end = _section_end(lines, start)
        insert_at = end
        while insert_at > start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        addition = list(new_lines)
        if insert_at == len(lines):
            # The section runs to the end of a file with no final newline.
            addition.append("")
        lines[insert_at:insert_at] = addition
        return newline.join(lines)

    block = [f"## {heading}", *new_lines]
    found = [
        at
        for name in (*SCHEDULED_HEADINGS, SOON_HEADING)
        if (at := _find_heading(lines, name)) is not None
    ]
    soon = min(found) if found else None
    if soon is not None:
        lines[soon:soon] = block
        return newline.join(lines)

    while lines and not lines[-1].strip():
        lines.pop()
    return newline.join([*lines, *block, ""])


def _write_atomically(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def add(cfg: Any, suggestions: Iterable[Suggestion]) -> list[Suggestion]:
    """Append the suggestions the ledger has not seen to the inbox.

    Returns the ones written. With no GTD file configured the inbox is off and
    the result is empty. A configured file that does not exist is an error.
    """
    path = gtd_path(cfg)
    if path is None:
        return []
    fresh = unseen(cfg, suggestions)
    if not fresh:
        return []
    if not path.exists():
        raise FileNotFoundError(f"GTD file not found: {path}")

    new_lines = [format_line(s) for s in fresh]
    language = getattr(cfg, "language", "en")
    # The file is usually open in an editor that saves on its own. Read and
    # replace as close together as possible, and start over if it changed in
    # between, so an edit made meanwhile is not written over.
    for _ in range(3):
        before = path.stat()
        with path.open("r", encoding="utf-8", newline="") as fh:
            text = fh.read()
        updated = insert_lines(text, new_lines, language)
        after = path.stat()
        if (after.st_mtime_ns, after.st_size) != (before.st_mtime_ns, before.st_size):
            continue
        _write_atomically(path, updated)
        break
    else:
        raise RuntimeError(f"{path} kept changing while the inbox was being written")

    mark(cfg, fresh, "written")
    return fresh
