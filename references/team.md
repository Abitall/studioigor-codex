# Team, Codex roles and worktrees

`studio.py init` populates `.codex/agents/*.toml`. Codex loads project configuration for trusted projects. Open a fresh project chat if the roles were just installed. Role names use underscores. The lead owns user communication, shared records, the live editor and integration. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)

| Role | Assignment |
|---|---|
| `game_designer` | Hooks, specs, game feel, economy and progression |
| `gameplay_programmer` | One system or isolated test scene |
| `art_director` | Style references, visual target and look-dev review |
| `tech_artist` | 2D/3D assets, Blender, shaders and integration |
| `qa_tester` | Acceptance evidence and reproduction steps |
| `performance_analyst` | Frame time, memory and build budgets |
| `producer` | Slice scope, sequencing, risks and milestone evidence |
| `level_designer`, `narrative_designer`, `sound_designer` | Independent content modules |

When a delegation tool lacks a named-role selector, pass the corresponding file's `developer_instructions` to an available general-purpose subagent. Without delegation or authorization, apply the roles serially. Read-only reviews may share a checkout.

1. Choose a committed base containing the necessary interfaces. Keep uncommitted user work in its checkout. Use a Desktop worktree when intentionally opening work in that environment, or use the Git commands below.
2. Assign each writing agent an absolute worktree and skill path, expected branch/base, owned files, acceptance checks and local commit authorization if granted. The default cwd can be the lead checkout. Set the tool workdir explicitly and use absolute paths for file tools. Verify the branch and root before writing.
3. The agent returns branch, commit if authorized, changed files, checks with outputs, evidence paths and blockers. The lead verifies on disk, reviews and integrates one branch at a time, and reruns checks in the destination. Preserve dirty or unmerged worktrees.

```powershell
git worktree add -b studio/drift-gym ../game-drift-gym HEAD
git worktree list
git -C ../game-drift-gym rev-parse --show-toplevel
git -C ../game-drift-gym branch --show-current
git diff HEAD...studio/drift-gym
```

Use a writable destination inside the approved scope. Install reviewed dependencies locally as needed. Keep credentials out of worktree setup. Use separate ports for browser/editor instances. [Codex worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees)
