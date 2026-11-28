"""Read-only checks for engine toolchains and project-specific export targets."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def parse_targets(text):
    aliases = {"browser": "web", "html5": "web", "macos": "mac", "win64": "windows",
               "pc": "windows", "iphone": "ios", "ipad": "ios"}
    tokens = re.findall(r"[\w]+", text.casefold())
    targets = {aliases.get(token, token) for token in tokens}
    if "mobile" in targets:
        targets.update(("ios", "android"))
    return targets & {"web", "windows", "mac", "linux", "android", "ios", "console"}


def release_targets(text):
    targets = set()
    for part in re.split(r"[,;/+|]|\s+(?:and|и|&)\s+", text.casefold()):
        part = part.strip()
        if part and not part.startswith("<"):
            targets.update(parse_targets(part) or {re.sub(r"\W+", "-", part).strip("-")})
    return targets


def output(executable, *args):
    if not executable:
        return ""
    try:
        proc = subprocess.run([executable, *args], capture_output=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (proc.stdout + proc.stderr).strip() if proc.returncode == 0 else ""


def version(text):
    match = re.search(r"(?<!\d)\d+\.\d+(?:\.\d+)?(?:[abfp]\d+)?", text)
    return match.group() if match else ""


def numbers(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def matches(actual, wanted):
    pin = version(wanted) or (wanted.strip() if wanted.strip().isdigit() else "")
    return bool(actual) and (not pin or actual == pin or actual.startswith(pin + "."))


def mapping(file):
    try:
        value = json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def data_home(windows, macos, linux, *, cache=False):
    home = Path.home()
    if os.name == "nt":
        key = "LOCALAPPDATA" if cache else "APPDATA"
        base = home / "AppData" / ("Local" if cache else "Roaming")
        return Path(os.environ.get(key, base)) / windows
    if sys.platform == "darwin":
        return home / "Library" / ("Caches" if cache else "Application Support") / macos
    key = "XDG_CACHE_HOME" if cache else "XDG_DATA_HOME"
    return Path(os.environ.get(key, home / (".cache" if cache else ".local/share"))) / linux


class Checks:
    def __init__(self):
        self.items = []

    def add(self, name, path=None, required=False, hint="", *, ok=None, version=""):
        self.items.append({"name": name, "path": str(path) if path else None, "version": version,
                           "required": required, "ok": bool(path) if ok is None else ok, "hint": hint})

    def tool(self, name, executable, *args, required=True, minimum=(), wanted=""):
        path = shutil.which(executable)
        actual = version(output(path, *(args or ("--version",))))
        self.add(name, path, required, f"Check {executable} and its required version {wanted}".rstrip(),
                 ok=matches(actual, wanted) and numbers(actual) >= minimum, version=actual)
        return actual


def check_web(checks, root, binary, wanted):
    node = version(output(binary, "--version"))
    libraries = {"phaser": "phaser", "three": "three", "pixi": "pixi.js", "babylon": "@babylonjs/core",
                 "playcanvas": "playcanvas", "vite": "vite"}
    library = next((package for name, package in libraries.items() if name in wanted.casefold()), None)
    major_minor = numbers(node)[:2]
    supported = ((20, 19) <= major_minor < (21, 0) or major_minor >= (22, 12))
    checks.add("Node version", binary, True, "Studio web toolchain requires Node 20.19.x+ on 20.x or 22.12+",
          ok=supported and matches(node, "" if library else wanted), version=node)
    for tool in ("npm", "npx"):
        checks.add(tool, shutil.which(tool), True)
    package = root / "package.json"
    if not package.exists():
        checks.add("static web entry point", root / "index.html", True, "Create the hello project",
              ok=(root / "index.html").is_file())
        checks.add("static browser test tooling", shutil.which("playwright-cli"), True,
              "Provide Playwright CLI for a package-free project or install project dependencies")
        if library:
            checks.add("pinned web library " + library, None, True, "Record the installed library version")
        return
    pkg = mapping(package)
    deps = {}
    for field in ("dependencies", "devDependencies"):
        if isinstance(pkg.get(field), dict):
            deps.update(pkg[field])
    modules = root / "node_modules"
    if library:
        actual = mapping(modules / library / "package.json").get("version", "")
        checks.add("pinned web library " + library, modules / library, True,
              ok=isinstance(actual, str) and matches(actual, wanted), version=actual)
    checks.add("package.json", package, True, "Expected a valid package manifest", ok=bool(pkg))
    for name in ("vite", "typescript", "vitest", "eslint", "prettier", "playwright"):
        choices = ("playwright", "@playwright/test", "playwright-core") if name == "playwright" else (name,)
        installed = next((modules / n for n in choices if n in deps and
                          (modules / n / "package.json").is_file()), None)
        label = "project Playwright" if name == "playwright" else "project " + name
        checks.add(label, installed, name != "prettier", "Declare and install the project dependency")
    core = modules / "playwright-core"
    manifest = mapping(core / "browsers.json")
    browsers = manifest.get("browsers", [])
    cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    cache_dir = (core / ".local-browsers" if cache == "0" else
                 (root / cache).resolve() if cache else data_home("ms-playwright", "ms-playwright", "ms-playwright", cache=True))
    for name in ("chromium", "chromium-headless-shell"):
        revision = next((str(b.get("revision", "")) for b in browsers
                         if isinstance(b, dict) and b.get("name") == name), "") if isinstance(browsers, list) else ""
        directory = cache_dir / (name.replace("-", "_") + "-" + revision)
        executable_names = {"chrome", "chrome.exe", "Chromium", "Google Chrome for Testing",
                            "headless_shell", "headless_shell.exe", "chrome-headless-shell", "chrome-headless-shell.exe"}
        found = next((p for p in directory.rglob("*") if p.name in executable_names and p.is_file()), None) if revision.isdigit() else None
        checks.add("Playwright " + name, found, True, "Install the Chromium revision for the project Playwright", version=revision)


def check_godot(checks, root, binary, engine, wanted, targets):
    info = output(binary, "--version")
    match = re.search(r"^(\d+\.\d+(?:\.\d+)?)\.([a-z]+\d*)", info, re.M)
    actual = match[1] if match else ""
    mono = engine == "godot-mono"
    checks.add("Godot version", binary, True, "Use the editor version and edition recorded in TECH.md",
          ok=matches(actual, wanted) and (not mono or ".mono" in info), version=actual)
    if mono:
        checks.tool(".NET SDK", "dotnet", minimum=(9 if "android" in targets else 8,))
        if "web" in targets and numbers(actual)[:1] == (4,):
            checks.add("Godot 4 C# web export", None, True, "Choose a supported export target")
    for tool in ("gdlint", "gdformat"):
        checks.add(tool, shutil.which(tool), not mono)
    if (root / "project.godot").exists():
        addon = next((root / "addons" / n for n in ("gut", "gdUnit4") if (root / "addons" / n / "plugin.cfg").is_file()), None)
        checks.add("Godot test addon", addon, True, "Install GUT or gdUnit4 matching the editor")
    if not match:
        return
    folder = match[0] + (".mono" if mono else "")
    templates = data_home("Godot", "Godot", "godot") / "export_templates" / folder
    marker = templates / "version.txt"
    checks.add("Godot export templates", templates, True, "Install matching export templates",
          ok=marker.is_file() and marker.read_text(encoding="utf-8").strip() == folder)
    patterns = {"web": "web*nothreads*release*.zip", "android": "android_release.apk", "ios": "ios.zip",
                "windows": "windows_release*.exe", "mac": "macos.zip", "linux": "linux_release*"}
    for target in targets & patterns.keys():
        checks.add("Godot export " + target, next((p for p in templates.glob(patterns[target]) if p.is_file()), None), True)


def check_unity(checks, root, binary, wanted, targets):
    pinned = root / "ProjectSettings/ProjectVersion.txt"
    actual = ""
    contents = None
    if binary:
        path = Path(binary)
        actual = next((p.name for p in path.parents if re.fullmatch(r"\d+\.\d+\.\d+[abfp]\d+", p.name)), "")
        contents = next((p for p in path.parents if p.name == "Contents"), path.parent / "Data")
    pin = re.search(r"^m_EditorVersion:\s*(\S+)", pinned.read_text(encoding="utf-8"), re.M) if pinned.is_file() else None
    checks.add("Unity editor version", binary, True, "Install the project editor through Unity Hub",
          ok=matches(actual, pin[1] if pin else wanted), version=actual)
    if pinned.is_file():
        deps = mapping(root / "Packages/manifest.json").get("dependencies", {})
        for package in ("com.unity.test-framework", "com.unity.pipeline"):
            checks.add(package, root / "Packages/manifest.json", True, ok=isinstance(deps, dict) and package in deps)
        settings = root / "ProjectSettings"
        for name, filenames, token in (("Force Text", ["EditorSettings.asset"], "m_SerializationMode: 2"),
                ("Visible Meta Files", ["VersionControlSettings.asset", "EditorSettings.asset"], "Visible Meta Files")):
            checks.add(name, settings, True, ok=any(token in (settings / f).read_text(encoding="utf-8", errors="replace")
                                               for f in filenames if (settings / f).is_file()))
    modules = {"android": "AndroidPlayer", "ios": "iOSSupport", "web": "WebGLSupport",
               "windows": "WindowsStandaloneSupport", "linux": "LinuxStandaloneSupport", "mac": "MacStandaloneSupport"}
    for target in targets & modules.keys():
        module = contents / "PlaybackEngines" / modules[target] if contents else None
        checks.add("Unity export " + target, module if module and module.is_dir() else None, True)
    cli = shutil.which("unity")
    if cli and (Path(cli).parent.name in ("Editor", "MacOS") or binary and Path(cli).resolve() == Path(binary).resolve()):
        cli = None
    checks.add("Unity CLI", cli, True, "Install the Unity CLI separately from the editor")
    license_info = output(cli, "license", "status", "--format", "json")
    checks.add("Unity license", None, True, "Check the active Unity license",
          ok=bool(re.search(r'"active"\s*:\s*true\b', license_info)))


def check_unreal(checks, root, binary, wanted, targets):
    engine = next((p for p in Path(binary).parents if p.name == "Engine"), None) if binary else None
    build = mapping(engine / "Build/Build.version") if engine else {}
    actual = ".".join(str(build[k]) for k in ("MajorVersion", "MinorVersion", "PatchVersion") if k in build)
    project = next(root.glob("*.uproject"), None)
    pin = mapping(project).get("EngineAssociation") if project else ""
    checks.add("Unreal version", binary, True, "Check Build.version against the engine pin",
          ok=matches(actual, wanted) and (not isinstance(pin, str) or not re.fullmatch(r"\d+(?:\.\d+)+", pin)
                                          or matches(actual, pin)), version=actual)
    script = "RunUAT.bat" if os.name == "nt" else "RunUAT.sh"
    uat = engine / "Build/BatchFiles" / script if engine else None
    checks.add("Unreal AutomationTool", uat if uat and uat.is_file() else None, True)
    if os.name == "nt":
        vs = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio/Installer/vswhere.exe"
        compiler = shutil.which("cl") or (output(str(vs), "-latest", "-products", "*", "-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath") if vs.is_file() else "")
        checks.add("MSVC C++ tools", compiler, True)
    elif sys.platform == "darwin":
        checks.tool("Xcode", "xcodebuild", "-version")
    else:
        checks.tool("Clang", "clang++")
    checks.add("100 GiB available", root, False, ok=shutil.disk_usage(root).free >= 100 * 2**30)


def check_engines(checks, root, binary, engine, wanted, targets):
    if engine == "web":
        check_web(checks, root, binary, wanted)
    elif engine in ("godot", "godot-mono"):
        check_godot(checks, root, binary, engine, wanted, targets)
    elif engine == "unity":
        check_unity(checks, root, binary, wanted, targets)
    elif engine == "unreal":
        check_unreal(checks, root, binary, wanted, targets)
    elif engine == "bevy":
        for tool in ("rustc", "cargo", "rustup", "rust-analyzer"):
            checks.tool(tool, tool, required=tool in ("rustc", "cargo"))
        if "web" in targets:
            installed = output(shutil.which("rustup"), "target", "list", "--installed").splitlines()
            checks.add("wasm32-unknown-unknown", None, True, ok="wasm32-unknown-unknown" in installed)
        lock = root / "Cargo.lock"
        if lock.is_file() or version(wanted):
            import tomllib
            try:
                packages = tomllib.loads(lock.read_text(encoding="utf-8")).get("package", [])
                actual = next((p["version"] for p in packages if p["name"] == "bevy"), "")
            except (OSError, ValueError, TypeError, KeyError):
                actual = ""
            checks.add("Bevy version", lock, True, ok=isinstance(actual, str) and matches(actual, wanted), version=actual)
    elif engine == "defold":
        bob = next((p for p in (root / "bob.jar", root / "tools/bob.jar", Path.home() / ".local/share/defold/bob.jar")
                    if p.is_file()), None)
        checks.add("bob.jar", bob, True, "Install the builder matching the editor")
        checks.tool("Defold JDK", "javac", "-version", minimum=(25,))
        if bob and version(wanted):
            from zipfile import BadZipFile, ZipFile
            try:
                with ZipFile(bob) as jar:
                    manifest = jar.read("META-INF/MANIFEST.MF").decode("utf-8", errors="replace")
                pin = re.search(r"^(?:Implementation-Version|Bob-Version):\s*(\S+)", manifest, re.M)
                actual = version(pin[1]) if pin else ""
            except (OSError, BadZipFile, KeyError):
                actual = ""
            if not actual:
                # javap reads constant metadata without loading or executing the project's JAR.
                constants = output(shutil.which("javap"), "-constants", "-classpath", str(bob),
                                   "com.dynamo.bob.archive.EngineVersion")
                pin = re.search(r'\bversion\s*=\s*"([^"]+)"', constants)
                actual = version(pin[1]) if pin else ""
            checks.add("Defold builder version", bob, True, ok=matches(actual, wanted), version=actual)
    if "android" in targets and engine != "web":
        sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
        if sdk:
            sdk = Path(sdk)
        elif os.name == "nt":
            sdk = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Android/Sdk"
        else:
            sdk = Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
        adb = "adb.exe" if os.name == "nt" else "adb"
        checks.add("Android SDK", sdk, True, "Install platform-tools, build-tools and a target platform",
              ok=(sdk / "platform-tools" / adb).is_file() and any((sdk / "build-tools").glob("*/aapt*"))
              and any((sdk / "platforms").glob("*/android.jar")))
        checks.tool("Android JDK", "javac", "-version", minimum=(17,))
    if "ios" in targets and engine != "web":
        checks.tool("Xcode CLI", "xcodebuild", "-version")
