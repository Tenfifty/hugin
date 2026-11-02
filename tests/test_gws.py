from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from hugin import gws
from hugin.config import SharedConfig


def make_cfg(**overrides) -> SharedConfig:
    return SharedConfig(**{"gws_bin": "/usr/bin/gws", **overrides})


class EnvironmentTests(unittest.TestCase):
    def test_config_dir_from_config_wins_over_the_shell(self) -> None:
        cfg = make_cfg(gws_config_dir=Path("/cfg/gws-tenfifty"))
        with patch.dict(os.environ, {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": "/cfg/gws-personal"}):
            env = gws.gws_environment(cfg)
        self.assertEqual(env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"], "/cfg/gws-tenfifty")

    def test_without_a_config_dir_the_shell_value_is_kept(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": "/cfg/gws-personal"}):
            env = gws.gws_environment(make_cfg())
        self.assertEqual(env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"], "/cfg/gws-personal")

    def test_plaintext_credentials_file_is_never_passed_on(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE": "/x/credentials.json"}):
            env = gws.gws_environment(make_cfg())
        self.assertNotIn("GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE", env)

    def test_keyring_backend_defaults_to_file(self) -> None:
        with patch.dict(os.environ, {}):
            os.environ.pop("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", None)
            env = gws.gws_environment(make_cfg())
        self.assertEqual(env["GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND"], "file")


class ResolveBinTests(unittest.TestCase):
    def test_env_override_wins(self) -> None:
        with patch.dict(os.environ, {"HUGIN_GWS_BIN": "other-gws"}), patch.object(
            gws.shutil, "which", return_value="/opt/other-gws"
        ):
            self.assertEqual(gws.resolve_gws_bin(make_cfg()), "other-gws")

    def test_missing_binary_is_file_not_found(self) -> None:
        with patch.dict(os.environ, {}), patch.object(gws.shutil, "which", return_value=None):
            os.environ.pop("HUGIN_GWS_BIN", None)
            with self.assertRaises(FileNotFoundError):
                gws.resolve_gws_bin(make_cfg(gws_bin="/nonexistent/gws"))


class RunGwsTests(unittest.TestCase):
    # What gws printed on 2026-10-15, seven seconds after the lid closed.
    OFFLINE = (
        "Authentication failed: Failed to get token: Connection failure: Hyper error: "
        "client error (Connect): dns error: failed to lookup address information"
    )

    def run_with(self, returncode: int, stdout: str = "", stderr: str = "") -> dict:
        done = subprocess.CompletedProcess(["gws"], returncode, stdout=stdout, stderr=stderr)
        with patch.object(gws, "resolve_gws_bin", return_value="gws"), patch.object(
            gws.subprocess, "run", return_value=done
        ) as run:
            result = gws.run_gws(make_cfg(), "calendar", "calendarList", "list")
        self.last_call = run.call_args
        return result

    def test_returns_the_json_object(self) -> None:
        self.assertEqual(self.run_with(0, stdout='{"items": []}'), {"items": []})

    def test_no_network_is_told_apart_so_it_can_be_retried(self) -> None:
        with self.assertRaises(gws.GwsOfflineError):
            self.run_with(1, stderr=self.OFFLINE)

    def test_a_refusal_is_not_mistaken_for_no_network(self) -> None:
        with self.assertRaises(gws.GwsError) as caught:
            self.run_with(1, stderr="Authentication failed: invalid_grant")
        self.assertNotIsInstance(caught.exception, gws.GwsOfflineError)

    def test_error_message_in_payload_is_preferred(self) -> None:
        with self.assertRaisesRegex(gws.GwsError, "Not Found"):
            self.run_with(1, stdout='{"error": {"message": "Not Found"}}', stderr="noise")

    def test_error_in_payload_with_exit_zero_still_raises(self) -> None:
        with self.assertRaisesRegex(gws.GwsError, "quota"):
            self.run_with(0, stdout='{"error": {"message": "quota"}}')

    def test_non_json_output_raises(self) -> None:
        with self.assertRaisesRegex(gws.GwsError, "Unexpected"):
            self.run_with(0, stdout="hello")

    def test_runs_with_the_gws_environment(self) -> None:
        self.run_with(0, stdout="{}")
        self.assertIn("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", self.last_call.kwargs["env"])


class ListEventsTests(unittest.TestCase):
    def test_query_and_items(self) -> None:
        start = datetime(2026, 11, 2, tzinfo=timezone.utc)
        with patch.object(gws, "run_gws", return_value={"items": [{"id": "a"}]}) as run:
            items = gws.list_events(make_cfg(), "primary", start, start + timedelta(days=1))
        self.assertEqual(items, [{"id": "a"}])
        args = run.call_args.args
        self.assertEqual(args[1:5], ("calendar", "events", "list", "--params"))
        self.assertEqual(
            json.loads(args[5]),
            {
                "calendarId": "primary",
                "timeMin": "2026-11-02T00:00:00+00:00",
                "timeMax": "2026-11-03T00:00:00+00:00",
                "singleEvents": True,
                "orderBy": "startTime",
                "showDeleted": False,
                "maxResults": 250,
            },
        )

    def test_extra_params_override(self) -> None:
        start = datetime(2026, 11, 2, tzinfo=timezone.utc)
        with patch.object(gws, "run_gws", return_value={}) as run:
            self.assertEqual(gws.list_events(make_cfg(), "x", start, start, maxResults=5), [])
        self.assertEqual(json.loads(run.call_args.args[5])["maxResults"], 5)


class ParseEventTimeTests(unittest.TestCase):
    def test_timed_event_is_the_same_instant_in_local_time(self) -> None:
        when, all_day = gws.parse_event_time({"dateTime": "2026-11-02T15:15:00Z"})
        self.assertFalse(all_day)
        self.assertEqual(when, datetime(2026, 11, 2, 15, 15, tzinfo=timezone.utc))
        self.assertEqual(when.utcoffset(), datetime(2026, 11, 2, 15, 15).astimezone().utcoffset())

    def test_all_day_is_local_midnight(self) -> None:
        when, all_day = gws.parse_event_time({"date": "2026-11-02"})
        self.assertTrue(all_day)
        self.assertEqual(when.replace(tzinfo=None), datetime(2026, 11, 2))
        self.assertIsNotNone(when.tzinfo)

    def test_missing(self) -> None:
        self.assertEqual(gws.parse_event_time({}), (None, False))


class LazyPackageTests(unittest.TestCase):
    def test_config_import_does_not_load_llm(self) -> None:
        code = "import sys, hugin.config; print('hugin.llm' in sys.modules, 'hugin.prompts' in sys.modules)"
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        ).stdout.strip()
        self.assertEqual(out, "False False")

    def test_reexports_still_resolve(self) -> None:
        import hugin
        from hugin.llm import run_prompt

        self.assertIs(hugin.run_prompt, run_prompt)


if __name__ == "__main__":
    unittest.main()
