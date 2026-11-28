#!/usr/bin/env python3
"""Report usable local tools and configured MCP names without starting MCP servers."""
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

from portable import configure_console

ENGINES = ("godot", "godot-mono", "unity", "unreal", "web", "defold", "bevy")
TOOLS = {
    "godot": ("godot", "godot4"),
    "godot-mono": ("godot-mono", "godot-mono4"),
    "unity": ("Unity", "unity-editor"),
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
    else:
        return ()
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
    args = parser.parse_args()
    project = Path(args.project).resolve()
    if not project.is_dir():
        parser.error("project directory does not exist")
    tech = project / ".studioigor/TECH.md"
    fields = dict(re.findall(r"^([A-Z ]+):[ \t]*(.+)$", tech.read_text(encoding="utf-8"),
                             re.M)) if tech.is_file() else {}
    engine = args.engine or fields.get("ENGINE", "").split(" ")[0].lower()
    if engine not in ENGINES:
        engine = None
    dimension = args.dimension or fields.get("DIMENSION", "").lower()
    platforms = args.platforms or fields.get("PLATFORMS", "")
    items = []

    def add(name, path, required=False, hint=""):
        items.append({"name": name, "path": path, "required": required, "hint": hint})

    add("Python", sys.executable, True)
    add("Git", shutil.which("git"), True, "https://git-scm.com/downloads")
    for name in ("codex", "git-lfs", "ffmpeg", "ffprobe", "yt-dlp", "magick", "playwright-cli"):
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
        add(engine, find_tool(*TOOLS[engine], patterns=engine_patterns(engine)), True, INSTALL_SITES[engine])
    if engine == "godot-mono":
        add("dotnet", shutil.which("dotnet"), True, "https://dotnet.microsoft.com/download")
    if engine == "web":
        add("npm", shutil.which("npm"))
        add("project Playwright", str(project / "node_modules") if any(
            (project / "node_modules" / name / "package.json").is_file()
            for name in ("playwright", "playwright-core", "@playwright/test")) else None)
    if "android" in platforms.lower():
        add("Android SDK", os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"))
        add("Java", shutil.which("java"))
    if "ios" in platforms.lower():
        add("Xcode CLI", shutil.which("xcodebuild"))
    servers, issues = configured_servers(project)
    missing = [item["name"] for item in items if item["required"] and not item["path"]]
    report = {"os": platform.system(), "engine": engine, "platforms": platforms,
              "ok": not missing, "missing_required": missing, "items": items,
              "mcp": servers, "mcp_probed": False, "warnings": issues}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['os']} | engine: {engine or 'undecided'}")
        for item in items:
            label = "required" if item["required"] else "optional"
            print(f"  {item['name']} ({label}): {item['path'] or 'missing'}"
                  + (f" — {item['hint']}" if not item["path"] and item["hint"] else ""))
        for server in servers:
            print(f"  MCP {server['name']} ({server['scope']}, {server['transport']}): "
                  f"{'configured' if server['enabled'] else 'disabled'}; runtime untested")
        for issue in issues:
            print(f"  warning: {issue}")
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main())
