# Engine setup and optional integrations

Run `envcheck.py --project "<game>" --engine <engine> --json`. Each item reports its requirement level, result, path, detected version when available, and remediation hint. Exit 1 identifies missing or incompatible requirements. The phase 4 toolchain gate uses the same check. Confirm readiness with a real hello-project run, test, capture and export. Record tested commands in `.studioigor/ENV.md`.

| Stack | Verify locally |
|---|---|
| Godot / Godot .NET | Editor/headless executable, import, export presets and templates, matching .NET SDK for C# |
| Unity | Hub editor and modules, licensing, EditMode/PlayMode tests, batchmode build and capture |
| Web | Node for tools if needed, browser, Playwright input/capture, static build |
| Unreal | Editor version, platform toolchain, automation tests and package |
| Defold | Editor, matching bob.jar Java runtime, target bundle and fixture |
| Bevy | Rust toolchain, `cargo test`, release build and graphics requirements |

For the upstream web toolchain, diagnostics check Node, npm/npx, Vite, TypeScript, Vitest, ESLint, a project Playwright package and its matching Chromium revisions. A package-free static game uses its HTML entry point and Playwright CLI. Run the actual browser test in either case. [Vite runtime requirements](https://vite.dev/guide/) · [Playwright browser installations](https://playwright.dev/docs/browsers)

Use native Windows executables and paths from PATH or installation directories. When tools are missing, review official installers or platform package manager IDs. Use native channels on macOS and Linux.

## Optional Codex MCP

Review the source and executable arguments before enabling a server. Project configuration lives in `.codex/config.toml`, with trust managed by Codex. Default diagnostics inventory configured names and transports. For a trusted project, add `--probe-mcp` to request runtime evidence from Codex app-server. Enabled configured servers must report a connection or expose an inventory for this check to pass. Exercise an editor tool in the actual game session to verify editor control. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp)

[Example TOML](mcp.example.toml) contains disabled samples for Godot, Unity, Playwright and a generic local HTTP editor. Import only reviewed stanzas. For stdio on Windows, use a real executable and an argument array. For Node packages, use the reviewed local entry point with `node.exe` if the command shim is unsuitable. Use Codex-managed OAuth or environment variable references for credentials.

- For the live Godot AI v4 addon, use the installed dock's exact version, ports and stdio attach command. Coding-Solo is an optional headless alternative. [Godot AI client configuration](https://github.com/hi-godot/godot-ai/blob/main/docs/client-configuration.md) · [Coding-Solo source](https://github.com/Coding-Solo/godot-mcp)
- For Unity, inspect `unity mcp configure codex --dry-run` if supported by the installed CLI. Apply only the reviewed MCP stanza, retaining the workspace's existing network and sandbox decisions. [Unity CLI documentation](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli)
- For browser checks, use Playwright CLI when already available. Use the Playwright MCP example for a reviewed installation that needs MCP tool calls. [Playwright MCP configuration](https://github.com/microsoft/playwright-mcp#standard-config)

- Use ImageGen when exposed and needed. Alternatives include original Canvas/SVG assets, licensed local art and placeholders.
- Use browser/Playwright when available for repeatable input and visual capture. Otherwise use engine tests and CLI capture, and report what gameplay could not be observed.
- Use headless Blender for scripted models and GLB previews. If unavailable, use engine primitives or licensed GLB and record the substitution.
- Godot, Blender, Unity and web capture templates are in `scripts/templates/`. For web capture use `--dir` on a dedicated build folder or `--url` on a separately started local server.
