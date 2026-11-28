# StudioIgor upstream audit

Source: [studioigor/studioigor-skill](https://github.com/studioigor/studioigor-skill) at [14d9d09](https://github.com/studioigor/studioigor-skill/commit/14d9d09b9a36371a9f038cfe02d882ff8b11dc19), cloned separately. The MIT license preserves the original copyright. Repository objects, files and Git history were left intact.

The audit covered the two README files, skill instructions, phase references, the user-choice seeds, all nine Python entrypoints, Markdown project/role templates, three Blender scripts, Godot and Unity capture templates and the web capture module. The upstream distribution has no package or lock manifest. Python entrypoints use the standard library. Optional external tools include Git/Git LFS, Node/Playwright, ImageMagick or sips, ffmpeg/ffprobe, yt-dlp, Blender, engine CLIs and editor integrations.

| Upstream coupling or executable surface | Port |
|---|---|
| Skill assumes Claude path discovery, commands and the AskUserQuestion schema including preview and multiSelect | Agent Skills metadata and resource paths, structured choices or ordinary chat, separate visual board where helpful |
| Generated CLAUDE.md, .claude/agents Markdown, tool allowlists, color tags, worktree isolation property and path checks | AGENTS.md, ten project TOML roles, inherited permissions, explicit Git worktrees and assignment scope |
| Environment probes read Claude config and call Claude MCP commands. Setup examples install provider plugins, invoke remote shell installers or use macOS-only applications | Native tool inventory, Codex TOML integration examples, no automatic installs or MCP process probing |
| Autopilot invokes Claude CLI and maintains session cron plus optional OS scheduling, with Unix process inspection, locking, and host-specific sleep controls | Disk-backed Codex iteration lease, native scheduled-turn workflow and optional CLI worker with sandbox and automatic approval review |
| Remote reference downloads follow URLs and use external media decoders; metadata paths could escape the set. POSIX-only locking breaks on Windows | Public HTTP(S) destination checks on fetch and redirects, credential header stripping on cross-host redirects, size caps, portable locks and set-local media paths |
| Local board HTTP serves the project tree and accepts feedback POSTs broadly | Loopback, strict Host and same-origin JSON feedback, body cap, explicit media routes, CSP and atomic feedback writes |
| Web capture launches an arbitrary shell server string and uses text-prefix path checks | Dedicated static build root or separately launched server, canonical path containment and file checks |
| Status and scope summaries automatically execute shell commands stored in Markdown. Commit stages all repository files | Built-in portable checks by default, reviewed legacy checks require explicit opt-in, deliberate ENV verification and explicit commit paths |
| Blind comparison deletes every entry in its output directory | New round required when a pair already exists |
| Blender templates reset or transform the active scene and write output. Engine capture scripts run within their editor/runtime | Use isolated trusted fixtures and reviewed output paths. Templates are not independently sandboxed by Python. |

The reference network checks are best-effort desktop guardrails. DNS may change between validation and connection, and system proxies and external programs have their own trust model. Use public provider links and reviewed local assets. Third-party MCP packages and executables are not shipped or launched by the port. Their code, engine-generated scripts, Git hooks and user-authored tests must be trusted independently.

Primary Codex references: [Agent Skills](https://learn.chatgpt.com/docs/build-skills), [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees), [automations](https://learn.chatgpt.com/docs/automations?surface=app), [non-interactive CLI](https://learn.chatgpt.com/docs/non-interactive-mode), [MCP](https://learn.chatgpt.com/docs/extend/mcp).
