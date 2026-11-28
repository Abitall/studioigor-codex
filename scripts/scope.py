#!/usr/bin/env python3
"""Scope count: what exists versus what .studioigor/SCOPE.md promises.

Each contract line carries a project-relative file glob or a reviewed shell
command that prints one integer. The script compares each count with its target.
It keeps a baseline of line names: if a line disappeared, it says so — deleting a
contract line is the quietest way to lower the bar.

Usage:
  scope.py [<project root>] [--json]

Exit 0 — everything MET or BLOCKED (works as a gate command), otherwise 1.
"""
from __future__ import annotations

import argparse
import json
from portable import atomic_json, configure_console
import re
import subprocess
import sys
from pathlib import Path

GATE = re.compile(r"^-\s+\[( |x|X)\]\s+(.*)$")
PLACEHOLDER = re.compile(r"<[^<>\n]{2,}>")
BASELINE = "scope-baseline.json"


def parse(text: str) -> list[dict]:
    """One dict per contract line: name, target, unit, count command, state."""
    lines = []
    m = re.search(r"^##\s+Contract\s*$", text, re.M)
    body = re.split(r"^##\s+", text[m.end():], maxsplit=1, flags=re.M)[0] if m else text
    for raw in body.splitlines():
        g = GATE.match(raw.strip())
        if not g:
            continue
        t = g.group(2).strip()
        cm = re.search(r"—\s*count:\s*(.*)$", t)
        head = t[: cm.start()].strip() if cm else t
        nm = re.match(r"(.+?):\s*(\S+)\s*(.*)$", head)
        lines.append({
            "raw": t,
            "name": (nm.group(1) if nm else head).strip(),
            "target": (nm.group(2) if nm else "").strip(),
            "unit": (nm.group(3) if nm else "").strip(),
            "count": cm.group(1).strip() if cm else "",
            "ticked": g.group(1).lower() == "x",
            "blocked": bool(re.search(r"\bBLOCKED:\s*\S", head)),
        })
    return lines


def run_count(cmd: str, cwd: Path, trusted: bool) -> tuple[int | None, str]:
    """Evaluate a local glob or an explicitly approved integer-producing command."""
    if not cmd or cmd.startswith("manual:") or PLACEHOLDER.search(cmd):
        return None, "not counted"
    if cmd.startswith("glob:"):
        pattern = cmd[5:].strip()
        if not pattern or Path(pattern).anchor or ".." in Path(pattern).parts:
            return None, "expected a project-relative file glob"
        try:
            return sum(1 for p in cwd.glob(pattern) if p.is_file()
                       and p.resolve().is_relative_to(cwd)), ""
        except (OSError, ValueError, RuntimeError) as exc:
            return None, f"invalid file glob: {exc}"
    if not trusted:
        return None, "review this counter before using --trust-checks"
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True,
                           text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    count = p.stdout.strip()
    # grep -c reports no matches with a single zero and status 1.
    if p.returncode != 0 and not (p.returncode == 1 and count == "0" and not p.stderr.strip()):
        return None, f"exit {p.returncode}: {(p.stderr or p.stdout).strip()[:60]}"
    if not re.fullmatch(r"[0-9]{1,18}", count):
        return None, "counter must print one nonnegative integer"
    return int(count), ""


def evaluate(root: Path, *, trust=False, approved=(), record=False):
    run = root / ".studioigor"
    src = run / "SCOPE.md"
    lines = parse(src.read_text(encoding="utf-8", errors="replace"))

    results = []
    for line in lines:
        target = int(line["target"]) if re.fullmatch(r"[0-9]{1,12}", line["target"]) else None
        have, note = (None, "")
        if line["blocked"]:
            status = "BLOCKED"
        elif target is None or PLACEHOLDER.search(line["name"]):
            status, note = "UNCOUNTED", "incomplete contract line or invalid target"
        else:
            have, note = run_count(line["count"], root, trust or line["count"] in approved)
            if have is None:
                status = "UNCOUNTED"
            else:
                status = "MET" if have >= target else "SHORT"
        results.append({**line, "have": have, "target_n": target,
                        "status": status, "note": note})

    # Tamper check: a contract line that used to exist and no longer does.
    bl = run / BASELINE
    baseline = json.loads(bl.read_text(encoding="utf-8")) if bl.is_file() else {"names": []}
    if not isinstance(baseline, dict) or not isinstance(baseline.get("names"), list) or not all(
        isinstance(name, str) for name in baseline["names"]
    ):
        raise ValueError(f"invalid scope baseline: {bl.name}")
    known = baseline["names"]
    names = [line["name"] for line in lines if not PLACEHOLDER.search(line["name"])]
    gone = [k for k in known if k not in names]
    if record and names and not gone and set(names) != set(known):
        atomic_json(bl, {"names": sorted(set(names))})
    return results, gone


def problem(results, gone):
    if gone:
        return "missing contract lines: " + ", ".join(gone)
    if not results:
        return "no contract lines"
    return "; ".join(f"{r['name']}: {r['status']} ({r['note'] or str(r['have']) + '/' + str(r['target_n'])})"
                     for r in results if r["status"] not in ("MET", "BLOCKED"))


def main() -> int:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--trust-checks", action="store_true", help="execute reviewed shell counters")
    parser.add_argument("--allow-count", action="append", default=[], help="one exact reviewed counter")
    parser.add_argument("--dry-run", action="store_true", help="read-only file counts without shell execution")
    args = parser.parse_args()
    root = args.root.resolve()
    root = next((p for p in (root, *root.parents) if (p / ".studioigor").is_dir()), root)
    try:
        results, gone = evaluate(root, trust=args.trust_checks and not args.dry_run,
                                 approved=() if args.dry_run else args.allow_count,
                                 record=args.trust_checks and not args.dry_run)
    except (OSError, ValueError) as exc:
        print(f"scope: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"lines": results, "deleted": gone}, indent=2, ensure_ascii=False))
    else:
        print(f"scope — {root.name}")
        if not results:
            print("  no contract lines yet — SCOPE.md is still the template.")
            return 1
        width = max(len(l["name"]) for l in results)
        for r in results:
            have = "?" if r["have"] is None else r["have"]
            mark = {"MET": "✓", "SHORT": "·", "BLOCKED": "▪", "UNCOUNTED": "?"}[r["status"]]
            tail = f"   {r['note']}" if r["note"] else ""
            print(f"  {mark} {r['name']:<{width}}  {have}/{r['target_n']} {r['unit']}"
                  f"   {r['status']}{tail}")
            if r["status"] == "MET" and not r["ticked"]:
                print(f"      → target reached; tick the line in SCOPE.md")
            if r["status"] == "SHORT" and r["ticked"]:
                print(f"      → ticked, but short. Ticking a line that is short is "
                      f"the same as deleting it.")
        met = sum(1 for r in results if r["status"] in ("MET", "BLOCKED"))
        print(f"\n  {met}/{len(results)} lines met or BLOCKED")
        if gone:
            print(f"\n  ! contract lines missing: {len(gone)}")
            for g in gone:
                print(f"      {g}")
            print("    Lines are never deleted — only ticked or marked BLOCKED: <why>.")
            print("    Restore them or mark them BLOCKED with a reason.")

    return int(bool(problem(results, gone)))


if __name__ == "__main__":
    sys.exit(main())
