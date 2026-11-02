"""Run the Google Workspace CLI (``gws``) the way every hugin-* tool should.

``gws_bin`` and ``gws_config_dir`` come from the shared config (hugin.yaml),
so all tools talk to the same account. Calls return the parsed JSON payload
or raise ``GwsError``; ``GwsOfflineError`` marks a call that never reached
Google, which is worth retrying, unlike a refusal such as ``invalid_grant``.
A missing binary raises ``FileNotFoundError``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from hugin.config import SharedConfig


class GwsError(RuntimeError):
    """gws failed, or answered with something other than a JSON object."""


class GwsOfflineError(GwsError):
    """gws never reached Google: no network, not a refusal. Worth retrying."""


# How gws (reqwest/hyper) words a request that never got an answer. An auth
# refusal such as invalid_grant does not match, and retrying it would not help.
OFFLINE_ERROR_RE = re.compile(
    r"connection failure|dns error|client error \(connect\)|timed out", re.IGNORECASE
)


def gws_environment(cfg: SharedConfig) -> dict[str, str]:
    """The process environment for gws.

    ``gws_config_dir`` from the config wins over a ``GOOGLE_WORKSPACE_CLI_CONFIG_DIR``
    inherited from the shell, so a tool reads the account its config names.
    """
    env = os.environ.copy()
    if cfg.gws_config_dir:
        env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = str(cfg.gws_config_dir)
    # Let gws use its encrypted store (credentials.enc) via the file keyring
    # backend. Never point GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE at the
    # plaintext credentials.json: gws prefers that file when the variable is
    # set, and a stale refresh token in it produces a persistent invalid_grant
    # that re-running `gws auth login` cannot fix (diagnosed 2026-06-27).
    env.pop("GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE", None)
    env.setdefault("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", "file")
    return env


def resolve_gws_bin(cfg: SharedConfig) -> str:
    """``HUGIN_GWS_BIN`` if set, else ``gws_bin``; an absolute path or a PATH name."""
    preferred = os.environ.get("HUGIN_GWS_BIN") or cfg.gws_bin
    preferred_path = Path(preferred).expanduser()
    if (
        preferred_path.is_absolute()
        and preferred_path.exists()
        and os.access(preferred_path, os.X_OK)
    ):
        return str(preferred_path)
    if shutil.which(preferred):
        return preferred
    raise FileNotFoundError(
        f"gws binary {preferred!r} not found on PATH. "
        "Install the Google Workspace CLI or set gws_bin / HUGIN_GWS_BIN."
    )


def _error_message(payload: dict[str, Any], default: str) -> str:
    error = payload.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or default)
    return str(error or default)


def run_gws(cfg: SharedConfig, *args: str) -> dict[str, Any]:
    """Run ``gws <args>`` and return its JSON object."""
    gws_bin = resolve_gws_bin(cfg)
    result = subprocess.run(
        [gws_bin, *args],
        capture_output=True,
        text=True,
        env=gws_environment(cfg),
    )

    payload: dict[str, Any] | None = None
    stdout = result.stdout.strip()
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            payload = parsed

    if result.returncode != 0:
        message = result.stderr.strip()
        if payload and "error" in payload:
            message = _error_message(payload, message)
        message = message or f"{gws_bin} {' '.join(args)} failed"
        if OFFLINE_ERROR_RE.search(message):
            raise GwsOfflineError(message)
        raise GwsError(message)

    if payload is None:
        raise GwsError(f"Unexpected {gws_bin} output for {' '.join(args)}")
    if "error" in payload:
        raise GwsError(_error_message(payload, "gws returned an error"))
    return payload


def list_events(
    cfg: SharedConfig,
    calendar_id: str,
    time_min: datetime,
    time_max: datetime,
    **params: Any,
) -> list[dict[str, Any]]:
    """Events from one calendar, recurring ones expanded, in start order.

    ``params`` are added to (or override) the Calendar API query. One page of
    at most 250 events; no caller has needed more.
    """
    query: dict[str, Any] = {
        "calendarId": calendar_id,
        "timeMin": time_min.isoformat(),
        "timeMax": time_max.isoformat(),
        "singleEvents": True,
        "orderBy": "startTime",
        "showDeleted": False,
        "maxResults": 250,
        **params,
    }
    payload = run_gws(cfg, "calendar", "events", "list", "--params", json.dumps(query))
    return payload.get("items", [])


def parse_event_time(raw: dict[str, Any]) -> tuple[datetime | None, bool]:
    """An event's ``start`` or ``end`` as a local-time aware datetime.

    Returns ``(when, all_day)``. A timed event is converted to the local zone
    with the offset that applies on its own date, so wall-clock formatting is
    right across a DST change. An all-day ``date`` becomes local midnight.
    """
    if "dateTime" in raw:
        value = raw["dateTime"].replace("Z", "+00:00")
        return datetime.fromisoformat(value).astimezone(), False
    if "date" in raw:
        return datetime.fromisoformat(raw["date"]).astimezone(), True
    return None, False
