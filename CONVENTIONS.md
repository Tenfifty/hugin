# Hugin Conventions

The shared contract every `hugin-*` tool is expected to honour. If you write
a new tool in the stack, read this first.

## Config

- Config lives in `~/.config/hugin/`. Override with `HUGIN_CONFIG_DIR`.
- Two files per tool:
  - `hugin.yaml`        — shared across all tools
  - `<toolname>.yaml`   — tool-specific (e.g. `meetings.yaml`, `agenda.yaml`)
- The tool file wins on overlap. Deep-merge: nested mappings are merged
  recursively; lists and scalars are replaced wholesale.
- `~` and `$VARS` are expanded automatically in string values.

## Shared fields

These live at the top level of `hugin.yaml` and may be relied on by any tool:

| Field | Type | Notes |
|-------|------|-------|
| `language` | `en` \| `sv` | First-class languages. Drives weekday names, prompt selection, etc. |
| `user_name` | string | Used in personal sections, summaries |
| `vault_path` | path | Root of your Obsidian / notes vault |
| `journal_path` | path | Daily journal file inside the vault |
| `gws_bin` | string | `gws` (Google Workspace CLI) binary on PATH |
| `gws_config_dir` | path | `gws`'s own config dir, i.e. which Google account. When set it wins over a `GOOGLE_WORKSPACE_CLI_CONFIG_DIR` in the environment. Call `gws` through `hugin.gws.run_gws`, which applies both fields and never passes `GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE` on |
| `archive_root` | path | Root of every tool's archive, default `~/.archive`. See "Output, archive and state" |
| `gtd_path` | path | The GTD file whose inbox section tools write suggestions to. Unset turns the inbox off. See "The inbox" |

A tool may **read** these from the merged config but must not require them
to be present — pick sensible defaults when they're missing.

## Vault layout (suggested)

`hugin-init` scaffolds this. Tools should default to these paths but let
the user override.

```
<vault_path>/
  journal/
    journal.md                  # current year, header "# Journal YYYY"
    archive/                    # rotated archives (or `arkiv/` when language: sv)
  meetings/
    transcripts/
    summaries/
  projects/                     # one .md per project / account / client: its running log
    <Project>.md
    <Project>/                  # optional folder named after the project
      <Project> - <topic>.md    # generated pages about the project
      working_documents/        # documents agents write for it (`arbetsdokument/` when language: sv)
  agenda_templates/             # optional user override of packaged templates
```

Only the files directly in `projects/` are projects. A folder with the same
name as a project holds what belongs to it. Generated pages sit directly in
that folder and start their file name with the project's name, because
Obsidian shows file names without their folder when linking and switching.
Working documents go one level down, so they do not mix with the pages.

## Markdown header conventions

| Where | Header pattern |
|-------|----------------|
| Agenda day | `## <YYYY-MM-DD>` (auto-rewritten by hugin-agenda) |
| GTD week | `## Week` (en) / `## Vecka` (sv) |
| GTD day | `### Monday` (en) / `### Måndag` (sv); localised by `language` |
| Journal year | `# Journal YYYY` |
| Meeting summary section | `## Meeting Summary` (en) / `## Mötessammanfattning` (sv); configurable |
| Personal carve-out inside summary | `### For Me` (en) / `### För <Name>` (sv); optional |
| GTD inbox | `## Inbox` (en) / `## Inkorg` (sv); written through `hugin.inbox` |
| GTD dated line | a bare `` `YYYY-MM-DD` `` on a checkbox line, in any section and anywhere on the line; hugin-agenda shows the line from that day until it is ticked |
| GTD promoted tasks | `## Soon`; the scheduling macros move lines to its top, and a new inbox is created above it |
| GTD dated tasks | `## Tidssatt` (sv) / `## Scheduled` (en), directly above `## Soon`: every top-level block with an unticked dated line, sorted by its earliest such date. Kept by the scheduling macros, which create it when missing; a new inbox goes above it |
| GTD dated tasks, far ahead | `## Tidssatt senare` (sv) / `## Scheduled later` (en), anywhere: dated blocks the user puts there by hand. The macros keep a dated block there and sort the section on its own; they never move a block into it |

Tools that rewrite vault files must touch only their designated section and
preserve everything around it.

## The inbox

A tool that finds something the user may want to do, such as a commitment made
in a meeting or a booking with a deadline, does not put it among the user's own
tasks. It appends a line to the inbox section of the GTD file through
`hugin.inbox.add`, and the user moves the line or deletes it:

```markdown
## Inkorg
- [ ] Skicka offerten till Anna `2026-12-03` [[summary-20261127-140122|möte 27/11]]
```

- The line is a checkbox, the text, an optional date in backticks and a
  wikilink to where the suggestion came from. The link is what tells the user
  why the line is there, so every suggestion has one.
- New lines go last in the section. A missing section is created directly above
  `## Soon`, or at the end of the file when there is no such heading. Nothing
  else in the file is touched.
- Nothing is suggested twice. Once a line is in the file it is the user's to
  reword, move or delete, so the file cannot say what has been suggested. A
  ledger does: `~/.hugin/inbox-ledger.jsonl` (state; `inbox.state_dir` in
  `hugin.yaml` moves it), one JSON line per suggestion with the stable key the
  tool derived from its source, for example `meeting:<session>:<n>`. A tool
  that decides against a suggestion, because the user already has a line for
  it, records the key with `hugin.inbox.mark` so it does not come back.
- Wiping the ledger loses nothing that is in the file. Its only effect is that
  a source processed again afterwards is suggested again.
- The GTD file is `gtd_path` in `hugin.yaml`. A tool whose merged config has
  the agenda section falls back to `agenda.gtd_path`. With neither set the
  inbox is off, and `add` returns without writing.

## Journal callouts

An unattended job (anacron, a timer, a tool's scheduled run) that has something
for the user to see or act on prepends an Obsidian callout to the journal
(`journal_path`), where it is seen the same day:

```markdown
> [!failure] hugin-sources — 2026-12-04 05:12
> `hugin-garmin sync` exit 1: 401 Unauthorized
> [Open in Claude Code](claude-cli://open?cwd=...&q=...)
```

- Write it through `hugin.callout.record_callout`, or `hugin-callout` from a
  shell job, never with a local copy: the format and the link live in one place.
  The one exception is a security check such as a PATH tripwire, which must not
  depend on code in the user-writable directories it watches; it writes the
  same format with system tools.
- The heading is `> [!kind] Title — YYYY-MM-DD HH:MM`. A job silent on success
  writes nothing then; a failure also goes to journald.
- `--fix [PROMPT]` (`fix=` in Python) ends the callout with a link that opens
  Claude Code in `vault_path` with PROMPT, the callout and its source
  prefilled. Use it where an agent can do the work: a failure to diagnose, a
  list to clean up. Leave it off where only the user can act (a BankID scan, a
  setting in an app) or should judge first (a security tripwire). Claude Code
  only prefills the prompt; nothing runs until the user presses Enter.
- The user deletes a callout when it is dealt with; a session started from the
  link is asked to do the same.

## LLM provider naming

Tools that call coding-agent CLIs use these provider names:

| Provider | Binary | Notes |
|----------|--------|-------|
| `codex`  | `codex`  | Default. Honours `effort`. |
| `claude` | `claude` | Honours `effort`. Runs from a clean cwd so repo `CLAUDE.md`/`AGENTS.md` files are not discovered. |
| `agy`    | `agy`    | Google Antigravity CLI. Honours `effort`; runs in plan+sandbox mode from a clean cwd. |
| `local`  | (user-supplied command) | Prompt on stdin, response on stdout. Use for llama.cpp etc. |

`agy` replaced the former `gemini` provider when Google moved Business CLI
access to Antigravity. Update existing configs from `provider: gemini` to
`provider: agy`; the old name is not retained as an alias.
Hugin uses Antigravity's stream-JSON mode so prompts stay on stdin rather than
appearing in the process argument list.

`model: default` means "let the provider CLI pick its configured model" —
no `-m` / `--model` flag is passed.

`effort` values: `low` | `medium` | `high`. Ignored by providers that don't
support it.

See `hugin.llm.LLMConfig` for the full schema and `hugin.llm.run_prompt`
for the runner.

## Persistent sessions

`hugin.llm.run_prompt` is one-shot on purpose: it passes `--ephemeral` to codex
and `--no-session-persistence` to claude, so nothing is left behind. When a
tool needs a conversation that survives across turns, use `hugin.session`
instead.

`Session` keeps a provider-side conversation and resumes it by id, running one
process per turn. That does **not** cost prompt caching: the cache is
server-side and keyed on the content prefix, not on the client process.
Measured 2026-08-25, resumed turns in a fresh process read 26665 (claude),
16768 (codex) and 12193 (agy) tokens from cache. So there is no reason to drive
a pty or keep a long-lived child alive, and per-turn processes buy crash
isolation plus sessions the user can open by hand.

| Provider | Id minted by | Resume flag |
|----------|-------------|-------------|
| `claude` | us, `--session-id <uuid>` | `--resume <uuid>` |
| `codex`  | the CLI, `thread.started.thread_id` | `resume <id>` |
| `agy`    | the CLI, `init.conversation_id` | `--conversation <id>` |

Traps worth knowing:

- **codex options must precede the `resume` subcommand.** `codex exec resume
  <id> -s read-only` fails with `unexpected argument '-s'`.
- **agy bakes the reasoning level into the model slug** for gemini models
  (`gemini-3.7-flash-high`), and also has an `--effort` flag. Precedence is
  undocumented, so `Session` lets the slug win and only forwards `--effort`
  when the model is left at the provider default. Note `gemini-3.1-pro` has no
  `medium`, so the `low|medium|high` triple does not map cleanly onto it; a
  roster must be able to pass a raw slug through untouched.
- **Usage arithmetic differs per provider.** claude reports new and cached
  input separately; codex and agy report a total that already includes the
  cached prefix. `session.Usage` normalises to new-vs-cached, so don't compare
  raw provider numbers. `total_cost_usd` is claude-only.
- **`read_only` is a tool list for claude, not a permission mode.**
  `--permission-mode plan` is Claude Code's planning workflow: it writes the
  answer to `~/.claude/plans/` as a side effect and shapes it into an
  implementation plan. Read-only is `--tools=Read,Grep,Glob`
  plus `--strict-mcp-config --mcp-config={"mcpServers":{}}` — without the
  latter the session inherits the user's own MCP servers and can post to Slack.
  Both options are variadic, hence the `=` form: otherwise they swallow the
  prompt.
- **Watching a turn happen: `send(..., on_event=cb)`.** All three providers
  emit NDJSON, so one mechanism covers them: claude needs
  `--output-format stream-json --verbose` (it refuses stream-json in print mode
  without `--verbose`), codex `exec --json` and agy `--output-format
  stream-json` already do. Events are normalised to
  `Event(kind, name, detail)` with kind `tool`, `text` or `notice`. The
  per-provider shapes are: claude `assistant` messages carrying `tool_use`
  blocks; codex `item.started` with an `item.type` (`command_execution`,
  `agent_message`, …); agy `step_update` with `step_type: tool` and a `state`
  of `ACTIVE` or `DONE`. codex and agy report every step twice, so only the
  starting half is emitted. Streaming uses `Popen` with `start_new_session=True`
  and kills the **process group** on timeout: killing the CLI alone leaves its
  children holding the stdout pipe, and the read loop then waits for them
  rather than for the timeout that just fired.
- Unlike `run_prompt`, sessions run in a **caller-supplied cwd**, keep their
  tools, and can be widened past cwd with `extra_dirs` (`--add-dir` for claude
  and agy; codex needs nothing, its read-only sandbox already reads the disk). The clean-cwd rule in the provider table above exists so that one-shot
  prompts don't pick up a repo `CLAUDE.md` or `AGENTS.md`; a session whose whole point is that
  the agent can look things up itself needs the opposite. Pass the real
  directory deliberately.

See `hugin.session.Session` and `hugin.session.parse_spec` (the shared
`provider[:model[:effort]]` roster grammar used by both config files and CLI
flags).

## Languages

`en` and `sv` are first-class. A tool that ships language-dependent assets
(prompts, weekday names, templates) should:

- Ship the English version as the default.
- Ship the Swedish version alongside, picked when `language: sv`.
- Allow a user-supplied path to override either.

Other languages are welcome but treated as user-supplied overrides; the
project doesn't ship them.

## Prompt files

Tools that ship LLM prompt templates use this naming convention:

- ``<base>_default.md`` — the always-shipped fallback (English).
- ``<base>_<lang>.md`` — optional language variant, auto-picked when the
  shared ``language`` field matches.

A user-supplied explicit path in config (e.g. ``summarize_prompt_path``)
overrides both. Use `hugin.prompts.resolve_prompt` to get the right file for
the active language.

Files suffixed ``.example.md`` (e.g. ``summary_sv_personal.example.md``)
are starter templates — never auto-picked. They exist for users to copy
and adapt.

## Output, archive and state

- **Rendered artifacts** (PDFs, decks, images, exports a tool generates for
  sending or viewing) go into `~/out/<subject>/`, never the vault, which holds
  text only. They are regenerable, so they are not backed up.
- **Output** (transcripts, summaries, generated agendas) goes into
  `vault_path` — it's content the user wants to keep and read.
- **Archive** (raw data fetched from a source that may not hand it over again,
  or recorded and never obtainable again) goes into `<archive_root>/<tool>/`,
  by default `~/.archive/<tool>/` — it must be kept, but nobody reads it
  directly.
- **State** (caches, model weights, derived embeddings, work in progress) goes
  into `~/.<tool>/` or a configurable `state_dir` — it's safe to wipe.

Never mix them.

The test that separates archive from state is whether the data can be fetched
again, not whether it is raw. Documents from a mailbox that keeps them for as
long as the account exists are state. Health data behind a paid subscription or
an unofficial API is archive: once the subscription lapses or the API changes,
the local copy is the only one, and the vendor may never have kept full
resolution in the first place.

Archive files are written once and never modified. That is what lets them be
backed up incrementally: only what is new has to be copied, and a file that
changes after it was copied is an error, not an update. The daily backup of
`~/Documents` builds a full archive every run and keeps many copies of it, so
raw data placed there would be duplicated dozens of times across the backup
levels.

### The archive root

All archives share one root, `archive_root` in `hugin.yaml` (default
`~/.archive`), the way all config shares `~/.config`. The backup only needs to
know that one directory; a tool never decides how its archive is backed up.

```
~/.archive/
  <tool>/                       # one directory per tool, e.g. hugin-meetings/
    <source>/...                # a tool with several sources splits further,
                                # e.g. hugin-sources/garmin/
  <name>/                       # data no tool owns, e.g. 23andme/
```

- A tool gets its directory from `SharedConfig.archive_dir("<tool>")`. It may
  offer an override in its own config section (hugin-sources has
  `sources.<source>.archive_dir`), but not as a top-level `archive_dir` key,
  which would collide with the method. It never writes anywhere else under
  the root.
- Only finished files go in. Anything still being written (a recording in
  progress, a download, a month that is not yet closed) lives in `state_dir`
  and is moved into the archive when it is complete. Write to a temporary name
  in the same directory and rename, so a half-written file never appears under
  its final name. Name it `.<name>.tmp`, a pattern the backup must skip. The
  move from `state_dir` is a rename too, so `archive_root` and the tools'
  `state_dir`s must be on the same filesystem. A failed move is logged and the
  file stays in `state_dir`, never copied half-way.
- Nothing in the archive is rewritten. A tool that needs to correct something
  writes a new file beside it.
- Mutable state that is expensive to rebuild is not archive, because it
  changes, and it must not be the one thing in `state_dir` that is unsafe to
  wipe. Record the decisions behind it as write-once events in the archive and
  make the state a cache folded from them. hugin-meetings does this for
  enrolled speakers: `enrollments/` holds which segments of which recording
  belong to whom, and `speakers/` is rebuilt from it, so a new embedding model
  re-enrolls everyone automatically. A correction is a new event, never an
  edit. OAuth tokens need none of this; logging in again recreates them.
- Data that no tool owns, such as a one-off export from a service, goes in a
  directory of its own named after what it is (`deklaration/`,
  `profilbilder/`, `hus/`). A project that analyses it reaches it by symlink
  rather than keeping a copy. A tool that only files such data, like
  hugin-downloads, is the one exception to "never anywhere else under the
  root": it moves files into the subject directories its config names, under
  the same rules (whole files, by rename, never replacing one).
- Originals that are not text, such as signed PDFs, scans and photos, belong
  here and not in `~/Documents`, even when nothing else touches them.
  `~/Documents` is packed whole every day and kept in many copies, so 60 MB
  of PDFs and photos there doubled every daily backup (2026-10-08).
