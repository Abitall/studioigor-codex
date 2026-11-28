#!/usr/bin/env python3
"""Verify the selected engine toolchain and optionally probe trusted Codex MCP servers."""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import sys
import tomllib
from pathlib import Path

from engine_checks import Checks, check_engines, parse_targets, version
from portable import configure_console

ENGINES = ("godot", "godot-mono", "unity", "unreal", "web", "defold", "bevy")
TOOLS = {
    "godot": ("godot", "godot4"),
    "godot-mono": ("godot-mono", "godot-mono4", "godot_mono", "godot"),
    "unity": ("unity-editor", "Unity"),
    "unreal": ("UnrealEditor",),
    "web": ("node",),
    "defold": ("Defold",),
    "bevy": ("cargo",),
}
INSTALL_SITES = {
    "godot": "https://godotengine.org/download/", "godot-mono": "https://godotengine.org/download/",
    "unity": "https://unity.com/download", "unreal": "https://www.unrealengine.com/download",
    "web": "https://nodejs.org/", "defold": "https://defold.com/download/",
    "bevy": "https://rustup.rs/",
}


def find_tool(*names: str, patterns: tuple[tuple[Path, str], ...] = ()) -> str | None:
    for name in names:
        if hit := shutil.which(name):
            return hit
    for directory, pattern in patterns:
        hits = sorted((p for p in directory.glob(pattern) if p.is_file()), reverse=True)
        if hits:
            return str(hits[0])
    return None


def engine_patterns(engine: str) -> tuple[tuple[Path, str], ...]:
    if os.name == "nt":
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        patterns = {
            "unity": "Unity/Hub/Editor/*/Editor/Unity.exe",
            "unreal": "Epic Games/UE_*/Engine/Binaries/Win64/UnrealEditor.exe",
            "defold": "Defold/Defold.exe",
        }
    elif sys.platform == "darwin":
        program_files = Path("/Applications")
        patterns = {
            "godot": "Godot.app/Contents/MacOS/Godot",
            "godot-mono": "Godot_mono.app/Contents/MacOS/Godot",
            "unity": "Unity/Hub/Editor/*/Unity.app/Contents/MacOS/Unity",
            "unreal": "UE_*/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor",
            "defold": "Defold.app/Contents/MacOS/Defold",
        }
        if engine == "unreal":
            return tuple((p, patterns[engine]) for p in (Path("/Users/Shared/Epic Games"), Path.home() / "Epic Games", program_files))
    else:
        program_files = Path.home()
        patterns = {"unity": "Unity/Hub/Editor/*/Editor/Unity", "unreal": "UnrealEngine/Engine/Binaries/Linux/UnrealEditor"}
    return ((program_files, patterns[engine]),) if engine in patterns else ()


def configured_servers(project: Path) -> tuple[list[dict], list[str]]:
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
    servers = {}
    issues = []
    for scope, file in (("user", codex_home / "config.toml"), ("project", project / ".codex/config.toml")):
        try:
            with file.open("rb") as handle:
                config = tomllib.load(handle)
        except FileNotFoundError:
            continue
        except (OSError, tomllib.TOMLDecodeError):
            issues.append(f"{scope} config could not be read or parsed")
            continue
        table = config.get("mcp_servers", {})
        if not isinstance(table, dict):
            issues.append(f"{scope} mcp_servers is not a table")
            continue
        for name, fields in table.items():
            if isinstance(fields, dict):
                servers[name] = {"name": name, "scope": scope, "enabled": fields.get("enabled", True),
                                 "transport": "http" if "url" in fields else "stdio"}
    return list(servers.values()), issues


def main() -> int:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    parser.add_argument("--engine", choices=ENGINES)
    parser.add_argument("--dimension", choices=("2d", "3d"), type=str.lower)
    parser.add_argument("--platforms", help="comma-separated targets")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--probe-mcp", action="store_true",
                        help="ask Codex to discover tools for the configured servers in this trusted project")
    args = parser.parse_args()
    project = Path(args.project).resolve()
    if not project.is_dir():
        parser.error("project directory does not exist")
    tech = project / ".studioigor/TECH.md"
    fields = dict(re.findall(r"^([A-Z ]+):[ \t]*(.+)$", tech.read_text(encoding="utf-8"),
                             re.M)) if tech.is_file() else {}
    engine = args.engine or fields.get("ENGINE", "").split(" ")[0].lower()
    invalid_engine = engine and not engine.startswith("<") and engine not in ENGINES
    if engine not in ENGINES:
        engine = None
    dimension = args.dimension or fields.get("DIMENSION", "").lower()
    platforms = args.platforms or fields.get("PLATFORMS", "")
    checks = Checks()
    add = checks.add
    if invalid_engine:
        add("supported ENGINE in TECH.md", None, True, ", ".join(ENGINES))
    add("Python", sys.executable, True, ok=sys.version_info >= (3, 11), version=platform.python_version())
    checks.tool("Git", "git", minimum=(2, 31))
    checks.tool("git-lfs", "git-lfs", "version")
    for name in ("codex", "ffmpeg", "ffprobe", "yt-dlp", "magick", "playwright-cli", "gh"):
        add(name, shutil.which(name))
    if dimension != "2d":
        if os.name == "nt":
            program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            patterns = ((program_files, "Blender Foundation/Blender */blender.exe"),)
        elif sys.platform == "darwin":
            patterns = ((Path("/Applications"), "Blender.app/Contents/MacOS/Blender"),)
        else:
            patterns = ()
        add("Blender", find_tool("blender", patterns=patterns), hint="https://www.blender.org/download/")
    if engine:
        wanted = fields.get("ENGINE VERSION", "")
        binary = find_tool(*TOOLS[engine], patterns=engine_patterns(engine))
        if engine == "unity":
            # The CLI and editor may both be named Unity on a case-insensitive PATH.
            installed = [p for directory, pattern in engine_patterns(engine)
                         for p in directory.glob(pattern) if p.is_file()]
            settings = project / "ProjectSettings/ProjectVersion.txt"
            pin = version(settings.read_text(encoding="utf-8")) if settings.is_file() else version(wanted)
            if installed:
                binary = str(next((p for p in installed if pin and pin in p.parts), sorted(installed)[-1]))
        add(engine, binary, True, INSTALL_SITES[engine])
        check_engines(checks, project, binary, engine, wanted, parse_targets(platforms))
    servers, issues = configured_servers(project)
    if engine:
        key = {"web": "playwright", "bevy": "bevy|brp", "godot-mono": "godot"}.get(engine, engine)
        integrations = [s["name"] for s in servers if s["enabled"] and re.search(key, s["name"], re.I)]
        add("editor/browser MCP configuration", ", ".join(integrations), False,
            "Verify the editor integration in Codex or record the headless workflow")
    probed = False
    if args.probe_mcp:
        from mcp_probe import probe
        try:
            if issues:
                raise RuntimeError("Cannot verify MCP with unreadable configuration")
            runtime = probe(project)
            probed = True
            for server in servers:
                server["runtime"] = runtime.get(server["name"], "unavailable")
                if server["enabled"]:
                    add("MCP " + server["name"], None, True, ok=server["runtime"] == "connected")
        except (OSError, RuntimeError, ValueError) as exc:
            issues.append(str(exc))
            add("Codex MCP status probe", None, True)
    items = checks.items
    missing = [item["name"] for item in items if item["required"] and not item["ok"]]
    report = {"os": platform.system(), "engine": engine, "platforms": platforms,
              "ok": not missing, "missing_required": missing, "items": items,
              "missing_recommended": [i["name"] for i in items if not i["required"] and not i["ok"]],
              "mcp": servers, "mcp_probed": probed, "warnings": issues}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['os']} | engine: {engine or 'undecided'}")
        for item in items:
            label = "required" if item["required"] else "optional"
            print(f"  {item['name']} ({label}): {'OK' if item['ok'] else 'MISSING/INCOMPATIBLE'} "
                  f"{item['version']} {item['path'] or ''}"
                  + (f" — {item['hint']}" if not item["ok"] and item["hint"] else ""))
        for server in servers:
            print(f"  MCP {server['name']} ({server['scope']}, {server['transport']}): "
                  f"{'configured' if server['enabled'] else 'disabled'}; {server.get('runtime', 'runtime untested')}")
        for issue in issues:
            print(f"  warning: {issue}")
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main())
