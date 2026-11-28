# {name} — StudioIgor project

Use the installed `studioigor-codex` skill for the full game pipeline. Start from the game root, read `.studioigor/STATE.md`, and use `studio.py status --no-run` to recover the current phase. Inspect relevant check commands before executing them.

Build the next playable improvement. Record the evidence and next step in `STATE.md`, player feedback in `PLAYTESTS.md`, and consequential decisions in `DECISIONS.md`. Keep the user's playtest separate from automated checks and agent playtests. Track third-party asset licenses in `ASSETS.md`.

Use the current chat for user decisions. Offer a small set of options with one recommendation. Follow the user's approvals for scope changes, local commits, external actions and unattended work. Read the autopilot status before editing a project with an ongoing run.

When delegation is available and authorized, use `.codex/agents/*.toml` with one Git worktree per writing agent. The lead reviews and integrates work, and owns shared studio records and the live editor. Use serial work when safe isolation is unavailable.
