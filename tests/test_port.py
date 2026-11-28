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
import engine_checks
import refs
import studio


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

    def pilot(self, mode="native", failures=2, code="pass", goal="reviewed fixture", goal_test="pass"):
        self.git("add", "--", ".")
        self.git("commit", "-m", "test baseline")
        pilot = autopilot.Pilot(self.game)
        pilot.start(argparse.Namespace(mode=mode, goal=goal, minutes=5, milestone=None, allow_count=[],
                    goal_test=[json.dumps([sys.executable, "-c", goal_test])] if goal_test else [],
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

    def test_content_gate_counts_files_in_new_and_existing_projects(self):
        pipe = self.game / ".studioigor/PIPELINE.md"
        contract = self.game / ".studioigor/SCOPE.md"
        contract.write_text("## Contract\n- [x] Levels: 2 pieces — count: glob: levels/*.json\n", encoding="utf-8")
        levels = self.game / "levels"
        levels.mkdir()
        (levels / "1.json").write_text("{}")
        tick = ("studio", "tick", "--phase", "8", "scope contract met")
        for check in ("builtin:scope", "manual", "python3 {skill}/scripts/scope.py ."):
            with self.subTest(check=check):
                line = f"- [ ] scope contract met — check: {check}"
                pipe.write_text(f"## Phase 8 — Content\n{line}\n", encoding="utf-8")
                self.assertNotEqual(self.script(*tick, check=False).returncode, 0)
                self.script("studio", "status")
                self.assertIn(line, pipe.read_text(encoding="utf-8"))
                (levels / "2.json").write_text("{}")
                self.script("studio", "status")
                self.assertIn("[x] scope contract met", pipe.read_text(encoding="utf-8"))
                (levels / "2.json").unlink()
                regression = self.script("studio", "status", "--full", check=False)
                self.assertEqual(regression.returncode, 1)
                self.assertIn("REGRESSION", regression.stdout)
        contract.write_text("## Contract\n- [ ] Maps: 1 piece — count: glob: levels/*.json\n", encoding="utf-8")
        self.assertIn("missing contract lines", self.script(*tick, check=False).stdout)

    def test_shell_counter_needs_exact_approval(self):
        contract = self.game / ".studioigor/SCOPE.md"
        cmd = "echo ran > marker.txt && echo 1"
        contract.write_text(f"## Contract\n- [ ] Levels: 1 pc — count: {cmd}\n", encoding="utf-8")
        self.assertNotEqual(self.script("scope", "--allow-count", "echo 1", check=False).returncode, 0)
        self.assertFalse((self.game / "marker.txt").exists())
        self.script("scope", "--allow-count", cmd)
        self.assertTrue((self.game / "marker.txt").exists())

    def test_ambiguous_or_failed_counter_is_not_a_count(self):
        contract = self.game / ".studioigor/SCOPE.md"
        counter = self.game / "counter.py"
        cmd = f'"{sys.executable}" counter.py'
        contract.write_text(f"## Contract\n- [ ] Levels: 3 pc — count: {cmd}\n", encoding="utf-8")
        for code, expected in (("print('one level (scanner v3)')", "UNCOUNTED"),
                               ("print(3)\nraise SystemExit(1)", "UNCOUNTED"),
                               ("print(0)\nraise SystemExit(1)", "SHORT")):
            with self.subTest(code=code):
                counter.write_text(code)
                result = self.script("scope", "--json", "--trust-checks", check=False)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stdout)["lines"][0]["status"], expected)

    def close_phases(self, limit):
        folder = self.game / ".studioigor"
        pipe = folder / "PIPELINE.md"
        text = pipe.read_text(encoding="utf-8")
        for phase in studio.parse_pipeline(text):
            if phase["num"] <= limit:
                for gate in phase["gates"]:
                    text = text.replace(gate["line"], gate["line"].replace("[ ]", "[x]", 1))
                for name in phase["files"]:
                    (folder / name).write_text("Verified in the local fixture.\n", encoding="utf-8")
        pipe.write_text(text, encoding="utf-8")

    def test_milestone_accepts_only_closed_phases_and_resumes_old_state(self):
        pilot = self.pilot(goal="Playable slice", goal_test=None)
        old = pilot.load()
        del old["milestone"], old["goal_tests"], old["scope_counters"]
        pilot.save(old)
        claim = pilot.claim("native")
        early = pilot.finish(claim["token"], "complete", "claimed slice", [])
        self.assertEqual(early["status"], "active")
        self.assertIn("phase 0", early["history"][-1]["detail"])
        claim = pilot.claim("native")
        self.close_phases(7)
        result = pilot.finish(claim["token"], "passed", "playthrough recorded", sorted(autopilot.changed(self.game)))
        self.assertEqual(result["status"], "complete")
        self.assertIn("phase 8", autopilot.milestone_gap(self.game, "game"))
        (self.game / ".studioigor/PIPELINE.md").write_text("")
        self.assertTrue(autopilot.milestone_gap(self.game, "slice"))

    def test_release_recounts_scope_and_requires_all_target_outputs(self):
        self.close_phases(10)
        st = self.game / ".studioigor"
        (st / "TECH.md").write_text("PLATFORMS: windows, web\n")
        (st / "SCOPE.md").write_text("## Contract\n- [x] Levels: 1 pcs — count: glob: levels/*.json\n", encoding="utf-8")
        (self.game / "build").mkdir()
        (self.game / "build/index.html").write_text("play")
        self.assertIn("windows", autopilot.milestone_gap(self.game, "build"))
        (self.game / "build/game.exe").write_bytes(b"fixture")
        pilot = self.pilot(goal="build", goal_test=None)
        check = pilot.claim("native")
        denied = pilot.finish(check["token"], "complete", "release", [])
        self.assertNotEqual(denied["status"], "complete")
        check = pilot.claim("native")
        (self.game / "levels").mkdir()
        (self.game / "levels/one.json").write_text("{}")
        passed = pilot.finish(check["token"], "complete", "release", ["levels/one.json"])
        self.assertEqual(passed["status"], "complete")
        (st / "TECH.md").write_text("PLATFORMS: windows, console (store)\n")
        self.assertIn("console", autopilot.build_gap(self.game))
        with (st / "ENV.md").open("a", encoding="utf-8") as env:
            env.write("BUILD ARTIFACT console: bundles/console.zip\n")
        self.assertIn("console", autopilot.build_gap(self.game))
        (self.game / "bundles").mkdir()
        (self.game / "bundles/console.zip").write_bytes(b"fixture")
        self.assertEqual(autopilot.build_gap(self.game), "")

    def test_failed_custom_acceptance_prevents_completion(self):
        pilot = self.pilot(goal_test="raise SystemExit(4)")
        check = pilot.claim("native")
        result = pilot.finish(check["token"], "complete", "done", [])
        self.assertEqual(result["history"][-1]["outcome"], "failed")
        self.assertNotEqual(result["status"], "complete")

    def test_incomplete_web_toolchain_and_wrong_version(self):
        (self.game / "package.json").write_text('{"name":"fixture"}')
        process = self.script("envcheck", "--engine", "web", "--json", check=False)
        self.assertEqual(process.returncode, 1)
        self.assertIn("project Playwright", json.loads(process.stdout)["missing_required"])
        c = engine_checks.Checks()
        with patch.object(engine_checks, "output", return_value="v22.10.0"):
            engine_checks.check_web(c, self.game, "node", "")
        self.assertFalse(next(i["ok"] for i in c.items if i["name"] == "Node version"))

    def test_old_manual_environment_gate_rechecks_the_project(self):
        folder = self.game / ".studioigor"
        pipe = folder / "PIPELINE.md"
        pipe.write_text(pipe.read_text(encoding="utf-8").replace("builtin:toolchain", "manual"), encoding="utf-8")
        (folder / "TECH.md").write_text("ENGINE: web\nDIMENSION: 2d\n")
        (self.game / "package.json").write_text('{"name":"fixture"}')
        check = self.script("studio", "tick", "tools verified", "--phase", "4", check=False)
        self.assertEqual(check.returncode, 1)
        self.assertIn("project Playwright", check.stdout)

    def test_web_dependencies_and_matching_chromium_revisions(self):
        deps = {name: "1" for name in ("vite", "typescript", "vitest", "eslint", "@playwright/test")}
        (self.game / "package.json").write_text(json.dumps({"devDependencies": deps}))
        modules = self.game / "node_modules"
        for name in (*deps, "playwright-core"):
            folder = modules / name
            folder.mkdir(parents=True)
            (folder / "package.json").write_text('{"version":"1.0.0"}')
        browsers = [{"name": name, "revision": "50"} for name in ("chromium", "chromium-headless-shell")]
        (modules / "playwright-core/browsers.json").write_text(json.dumps({"browsers": browsers}))
        cache = self.scratch / "browser-cache"
        for name, binary in (("chromium-50", "chrome.exe"), ("chromium_headless_shell-50", "headless_shell.exe")):
            (cache / name).mkdir(parents=True)
            (cache / name / binary).write_bytes(b"fixture")
        with patch("engine_checks.os.environ", dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(cache))), \
                patch("engine_checks.output", return_value="v22.12.1"), patch("engine_checks.shutil.which", return_value="fixture"):
            c = engine_checks.Checks()
            engine_checks.check_web(c, self.game, "node", "22.12")
            self.assertFalse([i["name"] for i in c.items if i["required"] and not i["ok"]])
            (cache / "chromium-50/chrome.exe").unlink()
            c = engine_checks.Checks()
            engine_checks.check_web(c, self.game, "node", "22.12")
            self.assertEqual([i["name"] for i in c.items if i["required"] and not i["ok"]], ["Playwright chromium"])

    def test_engine_specific_requirements(self):
        checks = {"godot": "gdformat", "godot-mono": ".NET SDK", "bevy": "wasm32-unknown-unknown",
                  "unity": "Unity license", "unreal": "Unreal AutomationTool", "defold": "bob.jar"}
        for engine, evidence in checks.items():
            c = engine_checks.Checks()
            with self.subTest(engine=engine), patch("engine_checks.shutil.which", return_value=None):
                engine_checks.check_engines(c, self.game, None, engine, "", {"web", "android"})
                missing = [i["name"] for i in c.items if i["required"] and not i["ok"]]
                self.assertIn(evidence, missing)
                self.assertIn("Android SDK", [i["name"] for i in c.items if i["required"]])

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
