#!/usr/bin/env python3
"""Persist and verify one StudioIgor development iteration at a time."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import studio
from engine_checks import release_targets
from portable import atomic_json, atomic_text, configure_console, file_lock

STUDIO = ".studioigor"
STOP = "manual stop"
MILESTONES = {"slice": 7, "game": 9, "build": 10}
LEGACY_GOALS = {"playable slice": "slice", "reach a playable slice": "slice",
                "vertical slice": "slice", "full game": "game", "release build": "build"}


def named_goal(goal: str) -> str | None:
    name = goal.strip().casefold()
    return name if name in MILESTONES else LEGACY_GOALS.get(name)


def build_gap(root: Path) -> str:
    """Verify one local output per promised platform, including ignored build products."""
    tech = studio.read(root / STUDIO / "TECH.md")
    targets = release_targets(studio.field(tech, "PLATFORMS"))
    env = re.sub(r"<!--.*?-->", "", studio.read(root / STUDIO / "ENV.md"), flags=re.S)
    declared = {name.casefold(): value.strip() for name, value in
                re.findall(r"^BUILD ARTIFACT ([\w-]+):[ \t]*(.+)$", env, re.M)}
    targets.update(declared)
    if not targets:
        return "record release targets in TECH.md and BUILD ARTIFACT <target> in ENV.md"
    patterns = {"web": ("index.html",), "windows": ("*.exe", "*.msi", "*.msix"),
                "mac": ("*.dmg", "*.pkg", "*.app/Contents/MacOS/*"), "linux": ("*.AppImage", "*.x86_64", "*.deb"),
                "android": ("*.apk", "*.aab"), "ios": ("*.ipa",)}
    for target in sorted(targets):
        if target in declared:
            path = Path(declared[target])
            if path.anchor or ".." in path.parts:
                return f"BUILD ARTIFACT {target} must be project-relative"
            files = [root / path]
        else:
            files = (p for base in ("build", "builds", "dist", "export") for pat in patterns.get(target, ())
                     for p in (root / base).rglob(pat))
        if not any(p.resolve().is_relative_to(root) and p.is_file() and p.stat().st_size for p in files):
            return f"missing local build for {target}; record its output file as BUILD ARTIFACT {target} in ENV.md"
    return ""


def milestone_gap(root: Path, milestone: str, *, check_build=True) -> str:
    """Check the recorded production gates without executing project-authored commands."""
    phases = studio.parse_pipeline(studio.read(root / STUDIO / "PIPELINE.md"))
    target = MILESTONES[milestone]
    required = [p for p in phases if p["num"] <= target]
    if [p["num"] for p in required] != list(range(target + 1)):
        return f"PIPELINE.md must contain phases 0 through {target} in order"
    for phase in required:
        if not phase["gates"]:
            return f"phase {phase['num']} has no gates"
        if current := studio.current_phase(root, [phase]):
            gates = [g["label"] for g in current["gates"] if studio.gate_open(g)]
            gaps = [name for name, _ in current["file_gaps"]]
            return f"phase {phase['num']} still needs " + ", ".join(gates + gaps)
        for gate in phase["gates"]:
            if "BLOCKED:" in gate["text"]:
                return f"phase {phase['num']} is blocked: {gate['label']}"
    return build_gap(root) if check_build and milestone == "build" else ""


class PilotError(RuntimeError):
    pass


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8",
                          errors="replace", check=check, timeout=30)


def git_text(root: Path, *args: str) -> str:
    return git(root, *args).stdout.strip()


def changed(root: Path) -> set[str]:
    raw = git(root, "-c", "core.quotepath=false", "status", "--porcelain=v1", "-z",
              "--no-renames", "--untracked-files=all").stdout
    return {row[3:] for row in raw.split("\0") if row}


def staged(root: Path) -> bool:
    rc = git(root, "diff", "--cached", "--quiet", check=False).returncode
    if rc not in (0, 1):
        raise PilotError("Git could not inspect the index")
    return rc == 1


def fingerprint(root: Path, paths: set[str]) -> dict[str, tuple[int, object]]:
    result = {}
    for name in paths:
        path = root / name
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            result[name] = (0, None)
            continue
        if path.is_symlink():
            result[name] = (mode, os.readlink(path))
        elif path.is_file() and path.resolve().is_relative_to(root):
            with path.open("rb") as handle:
                result[name] = (mode, hashlib.file_digest(handle, "sha256").digest())
        else:
            raise PilotError("Review non-file changes manually before restarting autopilot")
    return result


def test_commands(values: list[str]) -> list[list[str]]:
    commands = []
    for value in values:
        argv = json.loads(value)
        if not isinstance(argv, list) or not argv or any(
            not isinstance(arg, str) or not arg or "\0" in arg for arg in argv
        ):
            raise PilotError("Each --test must be a JSON array of nonempty arguments")
        executable = shutil.which(argv[0])
        if not executable or (os.name == "nt" and Path(executable).suffix.lower() != ".exe"):
            raise PilotError("Use an installed standalone test executable, such as node.exe or python.exe")
        commands.append([executable, *argv[1:]])
    return commands


def terminate(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        result = subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                                capture_output=True, timeout=15)
        if result.returncode and process.poll() is None:
            raise PilotError("Child process tree did not stop. Verify it has exited before recovery.")
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=15)


class Pilot:
    def __init__(self, location: Path):
        self.root = Path(git_text(location, "rev-parse", "--show-toplevel")).resolve()
        if not (self.root / STUDIO / "STATE.md").is_file():
            raise PilotError("Initialize the game with studio.py first")
        common = Path(git_text(self.root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        self.home = common / "studioigor-autopilot"
        self.file = self.home / "state.json"
        self.lock = self.home / "state.lock"

    def load(self) -> dict:
        if not self.file.is_file():
            raise PilotError("No autopilot is configured")
        state = json.loads(self.file.read_text(encoding="utf-8"))
        if state.get("schema") != 1:
            raise PilotError("Unsupported autopilot state schema")
        state.setdefault("milestone", named_goal(state["goal"]))
        state.setdefault("goal_tests", [])
        state.setdefault("scope_counters", [])
        return state

    def save(self, state: dict) -> None:
        atomic_json(self.file, state)

    def report(self, state: dict) -> Path:
        out = Path(state["root"]) / STUDIO / "autopilot" / "REPORT.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        rows = [
            "# StudioIgor autopilot report", "", f"Goal: {state['goal']}", "",
            f"- Status: {state['status']}", f"- Reason: {state['reason'] or 'in progress'}",
            f"- Checkout: {state['root']}", f"- Branch: {state['branch']}",
            f"- Iterations: {len(state['history'])}/{state['max_ticks']}",
            f"- Consecutive failures: {state['failures']}/{state['max_failures']}", "",
            "## Iterations", "",
        ]
        for row in state["history"]:
            sha = f" | commit {row['commit']}" if row.get("commit") else ""
            rows.append(f"- {row['tick']}. {row['outcome']} | {row['detail']}{sha}")
        run = studio.field(studio.read(self.root / STUDIO / "ENV.md"), "RUN")
        if run and not studio.PLACEHOLDER.search(run):
            rows[2:2] = [f"How to play: `{run}`", ""]
        rows += ["", "Review the game, .studioigor/DECISIONS.md and any PROXY gates before sign-off.", ""]
        atomic_text(out, "\n".join(rows))
        return out

    def ensure_checkout(self, state: dict) -> None:
        if Path(state["root"]) != self.root or git_text(self.root, "branch", "--show-current") != state["branch"]:
            raise PilotError("Use the checkout and branch registered in autopilot status")

    def start(self, args) -> dict:
        with file_lock(self.lock):
            if self.file.is_file():
                previous = self.load()
                if previous["status"] in {"active", "attention"} or previous["lease"]:
                    raise PilotError("A run already owns this repository. Stop or recover it first.")
            head = git_text(self.root, "rev-parse", "HEAD")
            branch = git_text(self.root, "branch", "--show-current")
            if not branch or changed(self.root):
                raise PilotError("Start requires a clean, named branch with a baseline commit")
            if git(self.root, "check-ignore", "-q", "--", f"{STUDIO}/autopilot/REPORT.md",
                   check=False).returncode != 0:
                raise PilotError("Ignore .studioigor/autopilot/ in this repository before starting")
            if not args.goal.strip() or len(args.goal) > 1000 or "\n" in args.goal or "\r" in args.goal:
                raise PilotError("Use one nonempty goal line of at most 1000 characters")
            if min(args.minutes, args.tick_minutes, args.max_ticks, args.max_failures) < 1:
                raise PilotError("All limits must be positive")
            if args.mode == "cli" and not shutil.which("codex"):
                raise PilotError("codex CLI is unavailable")
            selected = getattr(args, "milestone", None)
            milestone = selected or named_goal(args.goal)
            if selected and named_goal(args.goal) not in (None, selected):
                raise PilotError("The named goal and --milestone disagree")
            goal_tests = test_commands(getattr(args, "goal_test", []))
            if not milestone and not goal_tests:
                raise PilotError("For a custom goal, specify --milestone or a goal-specific --goal-test")
            self.home.mkdir(parents=True, exist_ok=True)
            state = {
                "schema": 1, "id": uuid.uuid4().hex, "root": str(self.root), "branch": branch,
                "head": head, "goal": args.goal, "mode": args.mode, "status": "active",
                "reason": "", "deadline": time.time() + 60 * args.minutes, "stop": False,
                "tick_seconds": 60 * args.tick_minutes, "max_ticks": args.max_ticks,
                "max_failures": args.max_failures, "failures": 0, "lease": None,
                "tests": test_commands(args.test), "history": [], "dirty_retry": False,
                "milestone": milestone, "goal_tests": goal_tests, "scope_counters": getattr(args, "allow_count", []),
            }
            self.save(state)
            self.report(state)
            return self.public(state)

    def close(self, state: dict, status: str, reason: str) -> None:
        state.update(status=status, reason=reason)
        self.save(state)
        self.report(state)

    def public(self, state: dict) -> dict:
        result = {key: value for key, value in state.items() if key not in {"tests", "goal_tests", "scope_counters"}}
        result["test_count"] = len(state["tests"])
        result["report"] = str(Path(state["root"]) / STUDIO / "autopilot" / "REPORT.md")
        return result

    def refresh(self, state: dict) -> None:
        if state["status"] != "active":
            return
        lease = state["lease"]
        if lease and time.time() >= lease["deadline"]:
            # Keep the lease: an unattended agent may outlive a tool call or the host.
            self.close(state, "attention", "Iteration expired. Confirm its worker has exited, then recover.")
        elif not lease and time.time() >= state["deadline"]:
            self.close(state, "stopped", "time budget exhausted")

    def status(self) -> dict:
        with file_lock(self.lock):
            state = self.load()
            self.refresh(state)
            return self.public(state)

    def claim(self, mode: str) -> dict:
        with file_lock(self.lock):
            state = self.load()
            self.ensure_checkout(state)
            self.refresh(state)
            if state["mode"] != mode:
                raise PilotError(f"This run uses {state['mode']} mode")
            if state["status"] != "active" or state["lease"] or state["stop"]:
                return {"claimed": False, "status": state["status"], "reason": state["reason"] or "iteration busy"}
            if (git_text(self.root, "rev-parse", "HEAD") != state["head"] or staged(self.root)
                    or (changed(self.root) and not state["dirty_retry"])):
                self.close(state, "attention", "Checkout or index changed outside the run")
                return {"claimed": False, "status": state["status"], "reason": state["reason"]}
            lease = {"token": uuid.uuid4().hex, "tick": len(state["history"]) + 1,
                     "deadline": min(state["deadline"], time.time() + state["tick_seconds"]),
                     "verifying": False}
            state["lease"] = lease
            self.save(state)
            return {"claimed": True, "goal": state["goal"], "milestone": state["milestone"],
                    "root": state["root"], **lease}

    def require_lease(self, state: dict, token: str) -> dict:
        self.ensure_checkout(state)
        lease = state["lease"]
        if not lease or lease["token"] != token:
            raise PilotError("This iteration token is no longer active")
        return lease

    def outcome(self, state: dict, result: str, detail: str, commit: str = "") -> dict:
        lease = state["lease"]
        state["history"].append({"tick": lease["tick"], "outcome": result,
                                 "detail": " ".join(detail.splitlines())[:400], "commit": commit})
        state["lease"] = None
        state["dirty_retry"] = bool(changed(self.root))
        failure = result in {"failed", "interrupted", "timed out"}
        state["failures"] = state["failures"] + 1 if failure else 0
        if commit:
            state["head"] = commit
        if state["stop"]:
            self.close(state, "stopped", STOP)
        elif result == "complete":
            self.close(state, "complete", "goal checks passed; user review pending")
        elif result == "blocked":
            self.close(state, "stopped", "worker needs a user decision")
        elif state["failures"] >= state["max_failures"]:
            self.close(state, "stopped", "consecutive failure limit reached")
        elif len(state["history"]) >= state["max_ticks"]:
            self.close(state, "stopped", "iteration limit reached")
        elif time.time() >= state["deadline"]:
            self.close(state, "stopped", "time budget exhausted")
        else:
            self.close(state, "active", "")
        return self.public(state)

    def stop(self) -> dict:
        with file_lock(self.lock):
            state = self.load()
            self.ensure_checkout(state)
            if state["status"] == "complete" or state["status"] == "stopped":
                return self.public(state)
            state["stop"] = True
            if state["lease"]:
                self.close(state, "attention", "Stop requested. Await worker exit before recovery.")
            else:
                self.close(state, "stopped", STOP)
            return self.public(state)

    def recover(self) -> dict:
        with file_lock(self.lock):
            state = self.load()
            self.ensure_checkout(state)
            self.refresh(state)
            lease = state["lease"]
            if not lease:
                raise PilotError("No interrupted iteration to recover. Review the checkout and stop this run if needed.")
            head = git_text(self.root, "rev-parse", "HEAD")
            if staged(self.root):
                raise PilotError("Review and clear the Git index before recovery")
            if head != state["head"]:
                parent = git_text(self.root, "rev-parse", "HEAD^")
                body = git_text(self.root, "log", "-1", "--format=%B")
                if parent != state["head"] or f"StudioIgor-Iteration: {lease['token']}" not in body.splitlines():
                    raise PilotError("HEAD moved outside the run. Review it before recovery.")
                return self.outcome(state, "passed", "Recovered the verified local commit", head)
            return self.outcome(state, "interrupted", "Worker exit confirmed; uncommitted work preserved")

    def interruption(self, lease: dict) -> str | None:
        if self.load()["stop"]:
            return "stopped"
        if time.time() >= lease["deadline"]:
            return "timed out"
        return None

    def run_process(self, argv: list[str], lease: dict, log: Path, prompt: str | None = None) -> tuple[int, str]:
        if stopped := self.interruption(lease):
            return 1, stopped
        if prompt is not None:
            input_path = log.with_suffix(".prompt.txt")
            atomic_text(input_path, prompt)
            stdin = input_path.open("rb")
        else:
            stdin = open(os.devnull, "rb")
        env = {**os.environ, "STUDIOIGOR_AUTOPILOT": "1"} if prompt is not None else None
        with stdin, log.open("wb") as output:
            try:
                process = subprocess.Popen(argv, cwd=self.root, env=env, stdin=stdin, stdout=output,
                                           stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
            except OSError as exc:
                output.write(f"Could not launch {Path(argv[0]).name}: {exc.strerror}\n".encode("utf-8"))
                return 1, ""
            try:
                while process.poll() is None:
                    if stopped := self.interruption(lease):
                        terminate(process)
                        return 1, stopped
                    time.sleep(0.2)
                return process.returncode, ""
            except BaseException:
                terminate(process)
                raise

    def finish(self, token: str, result: str, detail: str, paths: list[str]) -> dict:
        with file_lock(self.lock):
            state = self.load()
            lease = self.require_lease(state, token)
            if lease["verifying"]:
                raise PilotError("Verification is already running; use status or confirmed recovery")
            interrupted = self.interruption(lease)
            if interrupted:
                return self.outcome(state, interrupted, "Iteration was stopped before verification")
            if result in {"failed", "blocked"}:
                return self.outcome(state, result, detail)
            if git_text(self.root, "rev-parse", "HEAD") != state["head"] or staged(self.root):
                self.close(state, "attention", "Unexpected HEAD or staged files during iteration")
                raise PilotError("Inspect the checkout; no commit was made")
            actual = changed(self.root)
            if set(paths) != actual:
                raise PilotError("Use --path once for each reviewed changed file (Git paths, including deletions)")
            if not actual and result != "complete" and not state["milestone"]:
                return self.outcome(state, "failed", "Iteration produced no tracked game progress")
            before_tests = fingerprint(self.root, actual)
            lease["verifying"] = True
            self.save(state)
        log_dir = self.home / state["id"]
        log_dir.mkdir(exist_ok=True)
        milestone = state["milestone"]
        # Approved build tests can produce ignored release artifacts during verification.
        gap = milestone_gap(self.root, milestone, check_build=False) if milestone else ""
        candidate = not gap and (bool(milestone) or result == "complete")
        if candidate and not milestone and not state["goal_tests"]:
            gap = "Legacy custom goal needs acceptance criteria. Restart with --goal-test or --milestone."
            candidate = False
        checks = list(state["tests"])
        scope_index = None
        if candidate:
            checks.extend(state["goal_tests"])
            if milestone in ("game", "build"):
                counter = [sys.executable, "-B", str(Path(__file__).with_name("scope.py")), str(self.root)]
                for command in state["scope_counters"]:
                    counter.extend(["--allow-count", command])
                checks.append(counter)
                scope_index = len(checks)
        for i, argv in enumerate(checks, 1):
            rc, stopped = self.run_process(argv, lease, log_dir / f"{lease['tick']}-test-{i}.log")
            if rc or stopped:
                with file_lock(self.lock):
                    state = self.load()
                    self.require_lease(state, token)
                    reason = f"Test {i} exited with code {rc}"
                    if i == scope_index:
                        reason = f"Content scope check failed; see iteration {lease['tick']} test {i} log"
                    return self.outcome(state, stopped or "failed", reason)
        with file_lock(self.lock):
            state = self.load()
            self.require_lease(state, token)
            if stopped := self.interruption(lease):
                return self.outcome(state, stopped, "Iteration was stopped before commit")
            if (staged(self.root) or changed(self.root) != actual
                    or fingerprint(self.root, actual) != before_tests
                    or git_text(self.root, "rev-parse", "HEAD") != state["head"]):
                self.close(state, "attention", "Tests changed reviewed content, the index or HEAD")
                raise PilotError("Tests must leave reviewed files and the Git index unchanged")
            if candidate and milestone:
                gap = milestone_gap(self.root, milestone)
                candidate = not gap
            if candidate:
                result = "complete"
            elif result == "complete" or not actual:
                result = "passed" if actual else "failed"
                detail = gap or "Iteration produced no tracked game progress"
            commit = ""
            if actual:
                # Exact pathspecs include deletions, without selecting unrelated files.
                git(self.root, "--literal-pathspecs", "add", "--", *sorted(actual))
                if self.interruption(lease):
                    self.close(state, "attention", "Interrupted with a staged index. Review before recovery.")
                    raise PilotError("Interrupted before commit")
                git(self.root, "commit", "-m", f"studioigor: iteration {lease['tick']}",
                    "-m", f"StudioIgor-Iteration: {token}")
                commit = git_text(self.root, "rev-parse", "HEAD")
            return self.outcome(state, result, detail, commit)

    def tick_cli(self) -> dict:
        lease = self.claim("cli")
        if not lease["claimed"]:
            return lease
        state = self.load()
        log_dir = self.home / state["id"]
        log_dir.mkdir(exist_ok=True)
        last = log_dir / f"{lease['tick']}-result.txt"
        prompt = (
            "Use $studioigor-codex. Do one bounded StudioIgor iteration in this checkout. "
            "Read AGENTS.md and .studioigor/STATE.md, select one step and update the state. "
            "Keep changes local. Do not stage, commit, push, publish, schedule or install tools. "
            "Use only available tools under existing permissions. Run lightweight checks and record next steps. "
            "Mark eligible taste decisions as proxy. Stop for other user decisions or permissions. "
            "The runner separately executes approved tests and creates the local commit. "
            "End with JSON only: {\"result\":\"passed|complete|blocked|failed\","
            "\"detail\":\"brief evidence\",\"paths\":[\"reviewed/Git-path\"]}. "
            "Include every changed file and no secrets. Use complete only if the agreed goal is reached. "
            f"\nAuthorized game goal: {state['goal']}\nIteration deadline (UTC epoch seconds): {lease['deadline']}\n"
            f"Production milestone: {state['milestone'] or 'custom acceptance test'}.\n"
        )
        cli = shutil.which("codex")
        if not cli:
            return self.finish(lease["token"], "failed", "codex CLI is unavailable", [])
        if os.name == "nt" and Path(cli).suffix.lower() != ".exe":
            return self.finish(lease["token"], "failed", "Use a standalone codex.exe on Windows", [])
        cmd = [cli, "exec", "--approve-for-me", "--cd", str(self.root), "--color", "never",
               "--output-last-message", str(last), "-"]
        rc, stopped = self.run_process(cmd, lease, log_dir / f"{lease['tick']}-codex.log", prompt)
        if stopped:
            with file_lock(self.lock):
                state = self.load()
                return self.outcome(state, stopped, "CLI worker terminated")
        if rc:
            return self.finish(lease["token"], "failed", f"codex exec exited with code {rc}", [])
        try:
            payload = json.loads(last.read_text(encoding="utf-8"))
            result, detail, paths = payload["result"], payload["detail"], payload["paths"]
            if (result not in {"passed", "complete", "blocked", "failed"} or not isinstance(detail, str)
                    or not isinstance(paths, list) or any(not isinstance(p, str) or "\0" in p for p in paths)):
                raise ValueError
        except (OSError, ValueError, TypeError, KeyError):
            return self.finish(lease["token"], "failed", "Invalid CLI worker result", [])
        try:
            return self.finish(lease["token"], result, detail, paths)
        except PilotError as exc:
            state = self.load()
            if not state["lease"] or state["lease"]["verifying"] or state["status"] != "active":
                raise
            return self.finish(lease["token"], "failed", str(exc), [])

    def run_cli(self) -> dict:
        while True:
            result = self.tick_cli()
            if result.get("claimed") is False or result["status"] != "active":
                return result


def main() -> int:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="action", required=True)
    start = sub.add_parser("start", help="activate persisted state; schedules and workers are separate")
    start.add_argument("--confirm", action="store_true", required=True,
                       help="the user approved this run, test commands and local commits")
    start.add_argument("--mode", choices=("native", "cli"), default="native")
    start.add_argument("--goal", required=True)
    start.add_argument("--milestone", choices=MILESTONES, help="production milestone for a free-form brief")
    start.add_argument("--goal-test", action="append", default=[], help="goal acceptance command as JSON argv")
    start.add_argument("--allow-count", action="append", default=[], help="exact reviewed shell counter for final scope verification")
    start.add_argument("--test", action="append", required=True, help="approved test command as JSON argv")
    start.add_argument("--minutes", type=int, default=60)
    start.add_argument("--tick-minutes", type=int, default=10)
    start.add_argument("--max-ticks", type=int, default=6)
    start.add_argument("--max-failures", type=int, default=2)
    sub.add_parser("status", help="inspect persistent state and expired iterations")
    sub.add_parser("stop", help="request a manual stop")
    sub.add_parser("claim", help="claim one iteration in a native Codex turn")
    finish = sub.add_parser("finish", help="verify and finalize a claimed native iteration")
    finish.add_argument("token")
    finish.add_argument("--result", choices=("passed", "complete", "failed", "blocked"), required=True)
    finish.add_argument("--detail", required=True)
    finish.add_argument("--path", action="append", default=[])
    sub.add_parser("tick", help="run one codex exec iteration")
    sub.add_parser("run", help="run consecutive CLI iterations within saved limits")
    recover = sub.add_parser("recover", help="close an interrupted lease after its worker exits")
    recover.add_argument("--worker-exited", action="store_true", required=True)
    args = parser.parse_args()
    try:
        pilot = Pilot(args.root)
        match args.action:
            case "start":
                value = pilot.start(args)
            case "claim":
                value = pilot.claim("native")
            case "finish":
                value = pilot.finish(args.token, args.result, args.detail, args.path)
            case "tick":
                value = pilot.tick_cli()
            case "run":
                value = pilot.run_cli()
            case _:
                value = getattr(pilot, args.action)()
        print(json.dumps(value, indent=2, ensure_ascii=False))
        return 0
    except (PilotError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"autopilot: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
