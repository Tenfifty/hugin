"""Callouts at the top of the journal: what an unattended job tells the user.

The anacron jobs, timers and tools of the Hugin stack report what needs a
person by prepending an Obsidian callout to the journal, where it is seen the
same day::

    > [!warning] Backup size — 2026-12-04 05:12
    > The archive grew 40 % since yesterday.
    > [Open in Claude Code](claude-cli://open?cwd=...&q=...)

With ``fix`` the callout ends in a link that opens a terminal with Claude Code
in the vault directory, its prompt prefilled with ``fix`` (or a default), the
callout itself, and where it came from. Claude Code's own ``claude-cli://``
handler does this; it only prefills, so nothing runs until the user presses
Enter, and it refuses a prompt over 5000 characters, so a long body is cut in
the prompt (not in the callout). See CONVENTIONS.md, "Journal callouts".

``hugin-callout`` is the command line for shell jobs::

    hugin-callout warning "Backup size" "The archive grew 40 %." --fix
    hugin-callout todo "Repo hygiene" - --fix "Clean up my repo hygiene." < findings

The journal is written to a temporary file beside it and renamed over it, so a
reader never sees half a file.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

DEFAULT_FIX_PROMPT = "Fix what this callout reports."
LINK_TEXT = "Open in Claude Code"
# Claude Code rejects a deep-link query longer than this.
MAX_PROMPT = 5000


def heading(kind: str, title: str, now: datetime) -> str:
    return f"> [!{kind}] {title} — {now:%Y-%m-%d %H:%M}"


def quoted(text: str) -> list[str]:
    return [f"> {line}" if line.strip() else ">" for line in text.rstrip("\n").splitlines()]


def fix_prompt(prompt: str, callout: str, journal: Path, source: str | None = None) -> str:
    """The prompt the link prefills: the request, where the callout is, and the
    callout itself, cut so that the whole fits Claude Code's limit."""
    head = prompt.strip() + f"\n\nWhen it is done, remove the callout from `{journal}`."
    if source:
        head += f" It was written by `{source}`."
    head += "\n\n"
    room = MAX_PROMPT - len(head)
    if len(callout) > room:
        cut = "\n… (cut; the whole callout is in the journal)"
        callout = callout[: room - len(cut)] + cut
    return head + callout


def fix_link(prompt: str, cwd: Path | None = None) -> str:
    query = f"q={quote(prompt, safe='')}"
    if cwd:
        query = f"cwd={quote(str(cwd))}&{query}"
    return f"[{LINK_TEXT}](claude-cli://open?{query})"


def record_callout(
    journal: Path,
    kind: str,
    title: str,
    body: str,
    *,
    fix: str | None = None,
    cwd: Path | None = None,
    source: str | None = None,
    now: datetime | None = None,
) -> None:
    """Prepend ``> [!kind] title — YYYY-MM-DD HH:MM`` with ``body`` quoted under it.

    ``fix`` is the prompt for a Claude Code link at the end of the callout
    (empty string: the default prompt); ``cwd`` is where that session starts,
    ``source`` the job that wrote the callout, named in the prompt.
    """
    now = now or datetime.now()
    block = [heading(kind, title, now), *quoted(body)]
    if fix is not None:
        prompt = fix_prompt(fix or DEFAULT_FIX_PROMPT, "\n".join(block), journal, source)
        block.append("> " + fix_link(prompt, cwd))
    existing = journal.read_text(encoding="utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".journal.md.", dir=journal.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(block) + "\n\n" + existing)
        os.chmod(tmp, journal.stat().st_mode & 0o777)
        os.replace(tmp, journal)
    except BaseException:
        os.unlink(tmp)
        raise


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="hugin-callout",
        description="Prepend an Obsidian callout to the journal.",
        epilog="Put --fix after KIND TITLE BODY: its prompt is optional, so it "
        "would take the next word as the prompt.",
    )
    p.add_argument("kind", help="callout type: note, todo, warning, failure, danger, ...")
    p.add_argument("title")
    p.add_argument("body", help="the text; - reads it from stdin")
    p.add_argument("--fix", nargs="?", const="", metavar="PROMPT",
                   help="end with a link that opens Claude Code on the callout, "
                   f"prompted with PROMPT (default: {DEFAULT_FIX_PROMPT!r})")
    p.add_argument("--journal", type=Path, help="default: journal_path in hugin.yaml")
    p.add_argument("--cwd", type=Path, help="where the Claude Code session starts; default: vault_path in hugin.yaml")
    p.add_argument("--source", help="the job writing the callout, named in the prompt")
    args = p.parse_args(argv)

    journal, cwd = args.journal, args.cwd
    if journal is None or (args.fix is not None and cwd is None):
        from .config import load_shared

        shared = load_shared()
        journal = journal or (Path(shared["journal_path"]) if shared.get("journal_path") else None)
        cwd = cwd or (Path(shared["vault_path"]) if shared.get("vault_path") else None)
    body = sys.stdin.read() if args.body == "-" else args.body
    if journal is None or not journal.is_file():
        print(f"hugin-callout: no journal at {journal}; the callout was:\n{args.title}: {body}", file=sys.stderr)
        return 1
    record_callout(journal, args.kind, args.title, body, fix=args.fix, cwd=cwd, source=args.source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
