"""Run on Windows or POSIX with python -B -m unittest discover -s tests -v."""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

PORT = Path(__file__).resolve().parents[1]
SCRIPTS = PORT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import autopilot
import refs


class PortTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studioigor-port-")
        self.addCleanup(temp.cleanup)
        self.scratch = Path(temp.name)
        self.game = self.scratch / "Relay Garden"
        self.env = dict(os.environ, STUDIOIGOR_UC=str(self.scratch / "choices"))
        self.script("studio", "init", str(self.game), "--name", "Relay Garden", cwd=self.scratch)
        self.git("config", "user.name", "StudioIgor test")
        self.git("config", "user.email", "local@example.invalid")
        self.git("config", "core.autocrlf", "false")

    def run_command(self, *args, cwd=None, check=True):
        process = subprocess.run(args, cwd=cwd or self.game, env=self.env, capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=30)
        if check:
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        return process

    def script(self, name, *args, **kwargs):
        return self.run_command(sys.executable, "-B", str(SCRIPTS / f"{name}.py"), *args, **kwargs)

    def git(self, *args, **kwargs):
        return self.run_command("git", *args, **kwargs).stdout.strip()

    def pilot(self, mode="native", failures=2, code="pass"):
        self.git("add", "--", ".")
        self.git("commit", "-m", "test baseline")
        pilot = autopilot.Pilot(self.game)
        pilot.start(argparse.Namespace(mode=mode, goal="Playable slice", minutes=5,
                    tick_minutes=1, max_ticks=5, max_failures=failures,
                    test=[json.dumps([sys.executable, "-c", code])]))
        return pilot

    def test_project_creation_resume_and_preference_scope(self):
        self.assertTrue((self.game / "AGENTS.md").is_file())
        role_files = list((self.game / ".codex/agents").glob("*.toml"))
        self.assertEqual(len(role_files), 10)
        for role in role_files:
            parsed = tomllib.loads(role.read_text(encoding="utf-8"))
            self.assertEqual(parsed["name"], role.stem)
            self.assertTrue(parsed["developer_instructions"].strip())
        self.script("studio", "status")
        self.script("studio", "decide", "Keyboard first", "--by", "user", "--why", "Accessible input")
        self.script("studio", "note", "Created the project", "Implement the relay grid")
        self.script("learn", "prefer", "Keyboard accessibility", "--root", str(self.game))
        state = self.game / ".studioigor/STATE.md"
        before = state.read_bytes()
        self.script("studio", "init", str(self.game), "--name", "Relay Garden")
        status = self.script("studio", "status", "--no-run").stdout
        prefs = self.script("learn", "for-phase", "1", "--root", str(self.game)).stdout
        self.assertIn("Implement the relay grid", status)
        self.assertIn("Keyboard accessibility", prefs)
        self.assertEqual(before, state.read_bytes())
        self.assertFalse((self.scratch / "choices/preferences.md").exists())
        self.assertIn(str(self.game), self.script("studio", "projects").stdout)

    def test_legacy_gate_requires_explicit_trust(self):
        pipe = self.game / ".studioigor/PIPELINE.md"
        body = pipe.read_text(encoding="utf-8").replace("builtin:git", "echo smoke > marker.txt")
        pipe.write_text(body, encoding="utf-8")
        self.script("studio", "status")
        self.assertFalse((self.game / "marker.txt").exists())
        self.assertNotEqual(self.script("studio", "tick", "project under git", check=False).returncode, 0)
        self.script("studio", "tick", "project under git", "--trust-checks")
        self.assertTrue((self.game / "marker.txt").is_file())

    def test_worktree_isolation_and_native_commit(self):
        pilot = self.pilot()
        linked = self.scratch / "parallel branch"
        self.git("worktree", "add", "-b", "studio/parallel", str(linked))
        (linked / "parallel.txt").write_text("separate", encoding="utf-8")
        self.assertFalse((self.game / "parallel.txt").exists())
        self.assertEqual(pilot.home, autopilot.Pilot(linked).home)
        with self.assertRaises(autopilot.PilotError):
            autopilot.Pilot(linked).claim("native")
        with concurrent.futures.ThreadPoolExecutor() as pool:
            claims = list(pool.map(lambda _: autopilot.Pilot(self.game).claim("native"), range(2)))
        self.assertEqual(sum(claim["claimed"] for claim in claims), 1)
        lease = next(claim for claim in claims if claim["claimed"])
        (self.game / "feature.txt").write_text("feature", encoding="utf-8")
        with self.assertRaises(autopilot.PilotError):
            pilot.finish(lease["token"], "passed", "work", [])
        result = autopilot.Pilot(self.game).finish(lease["token"], "passed", "work", ["feature.txt"])
        self.assertEqual(self.git("show", "--format=", "--name-only", "HEAD"), "feature.txt")
        self.assertEqual(result["history"][0]["commit"], self.git("rev-parse", "HEAD"))
        second = pilot.claim("native")
        result = pilot.finish(second["token"], "complete", "goal checked", [])
        self.assertEqual(result["status"], "complete")
        self.assertTrue(Path(result["report"]).is_file())
        self.assertTrue((linked / "parallel.txt").exists())

    def test_failing_tests_preserve_dirty_changes_and_halt(self):
        pilot = self.pilot(code="raise SystemExit(17)")
        head = self.git("rev-parse", "HEAD")
        first = pilot.claim("native")
        (self.game / "changed.txt").write_text("preserve me", encoding="utf-8")
        result = pilot.finish(first["token"], "passed", "experiment", ["changed.txt"])
        self.assertEqual(result["failures"], 1)
        self.assertEqual(result["status"], "active")
        second = autopilot.Pilot(self.game).claim("native")
        self.assertTrue(second["claimed"])
        result = pilot.finish(second["token"], "passed", "retry", ["changed.txt"])
        self.assertEqual(result["reason"], "consecutive failure limit reached")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertTrue((self.game / "changed.txt").exists())
        self.assertIn("Test 1 exited with code 17", Path(result["report"]).read_text(encoding="utf-8"))

    def test_expired_lease_recovery_and_stop(self):
        pilot = self.pilot()
        lease = pilot.claim("native")
        state = pilot.load()
        state["lease"]["deadline"] = time.time() - 1
        pilot.save(state)
        restarted = autopilot.Pilot(self.game)
        self.assertEqual(restarted.status()["status"], "attention")
        self.assertFalse(restarted.claim("native")["claimed"])
        self.assertEqual(restarted.recover()["history"][0]["outcome"], "interrupted")
        self.assertNotEqual(restarted.claim("native")["token"], lease["token"])
        self.assertEqual(restarted.stop()["status"], "attention")
        self.assertEqual(restarted.recover()["reason"], "manual stop")
        self.assertFalse(restarted.claim("native")["claimed"])

    def test_passing_test_must_not_change_a_reviewed_file(self):
        pilot = self.pilot(code="from pathlib import Path; Path('work.txt').write_text('changed by test')")
        head = self.git("rev-parse", "HEAD")
        lease = pilot.claim("native")
        (self.game / "work.txt").write_text("reviewed", encoding="utf-8")
        with self.assertRaises(autopilot.PilotError):
            pilot.finish(lease["token"], "passed", "work", ["work.txt"])
        self.assertEqual(pilot.status()["status"], "attention")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertFalse(autopilot.staged(self.game))

    def test_stop_terminates_running_test_process(self):
        pilot = self.pilot(code="import time; time.sleep(60)")
        lease = pilot.claim("native")
        (self.game / "pending.txt").write_text("pending", encoding="utf-8")
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(pilot.finish, lease["token"], "passed", "pending", ["pending.txt"])
            until = time.monotonic() + 10
            while not pilot.load()["lease"]["verifying"] and time.monotonic() < until:
                time.sleep(0.02)
            self.assertTrue(pilot.load()["lease"]["verifying"])
            time.sleep(0.4)
            pilot.stop()
            result = future.result(timeout=20)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["history"][0]["outcome"], "stopped")
        self.assertFalse(autopilot.staged(self.game))

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI is needed to select CLI mode")
    def test_cli_contract_with_fake_worker(self):
        pilot = self.pilot(mode="cli")
        run_process = pilot.run_process

        def worker(argv, lease, log, prompt=None):
            if prompt is None:
                return run_process(argv, lease, log)
            self.assertIn("--approve-for-me", argv)
            self.assertEqual(argv[-1], "-")
            self.assertIn(str(self.game), argv)
            self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", argv)
            name = f"worker-{lease['tick']}.txt"
            (self.game / name).write_text("stub edit", encoding="utf-8")
            outfile = Path(argv[argv.index("--output-last-message") + 1])
            result = "passed" if lease["tick"] == 1 else "complete"
            outfile.write_text(json.dumps({"result": result, "detail": "stub",
                                           "paths": [name]}), encoding="utf-8")
            return 0, ""

        with patch.object(pilot, "run_process", side_effect=worker):
            result = pilot.run_cli()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(len(result["history"]), 2)
        self.assertEqual(self.git("show", "--format=", "--name-only", "HEAD~1"), "worker-1.txt")
        self.assertEqual(self.git("show", "--format=", "--name-only", "HEAD"), "worker-2.txt")

    def test_deadline_terminates_verification(self):
        pilot = self.pilot(code="import time; time.sleep(60)")
        started = pilot.claim("native")
        with autopilot.file_lock(pilot.lock):
            state = pilot.load()
            state["lease"]["deadline"] = time.time() + 1.2
            pilot.save(state)
        (self.game / "timeout.txt").write_text("pending", encoding="utf-8")
        result = pilot.finish(started["token"], "passed", "pending", ["timeout.txt"])
        self.assertEqual(result["history"][0]["outcome"], "timed out")
        self.assertEqual(result["failures"], 1)
        self.assertTrue((pilot.home / result["id"] / "1-test-1.log").is_file())
        self.assertFalse(autopilot.staged(self.game))

    def test_reference_metadata_cannot_point_outside_set(self):
        mood = self.game / "mood"
        mood.mkdir()
        (mood / "sources.json").write_text('{"items":[{"file":"../AGENTS.md"}]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            refs.RefSet(mood)
        for url in ("file:///etc/hosts", "http://127.0.0.1/", "http://[::1]/"):
            with self.assertRaises(refs.FetchError):
                refs.public_url(url)

    def test_board_serves_only_spec_media_and_same_origin_feedback(self):
        board = self.game / ".studioigor/boards/test"
        board.mkdir()
        spec = {"title": "Relay", "options": [{"id": "a", "title": "A", "images": ["tile.png"]}]}
        (board / "board.json").write_text(json.dumps(spec), encoding="utf-8")
        (board / "tile.png").write_bytes(b"sample media")
        command = [sys.executable, "-B", str(SCRIPTS / "board.py"), "serve", str(board),
                   "--port", "0", "--until-feedback", "--timeout", "12"]
        proc = subprocess.Popen(command, cwd=self.game, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            first = proc.stdout.readline()
            self.assertIn("board built:", first)
            url = proc.stdout.readline().strip().removeprefix("board: ")
            origin = url.split("/", 3)[0] + "//" + url.split("/", 3)[2]
            with urllib.request.urlopen(url, timeout=4) as result:
                self.assertIn(b"Relay", result.read())
            with urllib.request.urlopen(url.rsplit("/", 1)[0] + "/tile.png", timeout=4) as result:
                self.assertEqual(result.read(), b"sample media")
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(origin + "/AGENTS.md", timeout=4)
            self.assertEqual(denied.exception.code, 404)
            payload = json.dumps({"selected": ["a"], "comment": "Choose A"}).encode()
            for source, expected in (("https://example.invalid", 403), (origin, 200)):
                request = urllib.request.Request(origin + "/api/feedback", data=payload,
                    headers={"Content-Type": "application/json", "Origin": source})
                if expected == 403:
                    with self.assertRaises(urllib.error.HTTPError) as denied:
                        urllib.request.urlopen(request, timeout=4)
                    self.assertEqual(denied.exception.code, 403)
                else:
                    with urllib.request.urlopen(request, timeout=4) as result:
                        self.assertEqual(result.status, 200)
            proc.communicate(timeout=8)
            self.assertEqual(proc.returncode, 0)
            result = json.loads((board / "feedback.json").read_text(encoding="utf-8"))
            self.assertEqual(result["latest"]["comment"], "Choose A")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
