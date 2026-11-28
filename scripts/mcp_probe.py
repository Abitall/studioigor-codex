"""Read MCP connection evidence from a local Codex app-server session."""
import json
import queue
import shutil
import subprocess
import threading
import time


def probe(project):
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex CLI is unavailable for MCP discovery")
    process = subprocess.Popen([executable, "app-server", "--stdio"], cwd=project, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    messages = queue.Queue()
    deadline = time.monotonic() + 30

    def collect():
        try:
            for line in process.stdout:
                messages.put(json.loads(line))
        except (OSError, ValueError):
            pass
        finally:
            messages.put(None)

    def request(method, params, identifier=None):
        packet = {"method": method, "params": params}
        if identifier is not None:
            packet["id"] = identifier
        process.stdin.write(json.dumps(packet) + "\n")
        process.stdin.flush()
        if identifier is None:
            return
        while time.monotonic() < deadline:
            try:
                reply = messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if not isinstance(reply, dict):
                raise RuntimeError("Codex MCP discovery ended unexpectedly")
            if reply.get("id") == identifier:
                if not isinstance(reply.get("result"), dict):
                    raise RuntimeError(f"Codex could not complete {method}")
                return reply["result"]
        raise RuntimeError("Codex MCP discovery timed out")

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    try:
        request("initialize", {"clientInfo": {"name": "studioigor", "version": "1"}}, 1)
        request("initialized", {})
        cursor = None
        servers = {}
        identifier = 2
        while True:
            page = request("mcpServerStatus/list", {"cursor": cursor}, identifier)
            for item in page.get("data", []):
                status = item.get("runtimeStatus")
                if not status:
                    status = "connected" if item.get("tools") or item.get("serverInfo") else "unverified"
                servers[item["name"]] = status
            cursor = page.get("nextCursor")
            if not cursor:
                return servers
            identifier += 1
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        reader.join(timeout=2)
        process.stdout.close()
