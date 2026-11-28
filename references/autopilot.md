# Bounded StudioIgor autopilot

Confirm the checkout/branch, goal, permitted edits, approved test commands, time and failure limits, and local commits. Offer native Automations (recommended), CLI ticks or assisted development. Use a clean named branch with a baseline commit. The helper uses Git common metadata to enforce one lease across all linked worktrees.

## Native Codex Desktop Automations

After approval, open a native local project automation for the same persistent checkout on each tick. If isolated, add the persistent worktree as a project and use its local mode. Use an existing sandboxed execution profile and preserve its approval rules. The same prompt can be tested manually in a regular chat. [Scheduled tasks](https://learn.chatgpt.com/docs/automations?surface=app)

```powershell
$pilot = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.agents/skills/studioigor-codex/scripts/autopilot.py'
python $pilot start --confirm --goal 'Reach a playable slice' --test '["node","--test","game.test.mjs"]' --minutes 60 --tick-minutes 10 --max-ticks 6 --max-failures 2
```

Start initializes disk state. Scheduling is a separate action. Use the native Automations tool if exposed, with the confirmed project and cadence. This example prompt assumes the skill path is resolved.

> Use $studioigor-codex and its autopilot reference. In the fixed game checkout run autopilot.py claim. If no claim is acquired, report any new stop or attention reason and make no edits. On success note the token and deadline. Inspect STATE.md and do one playable step toward the goal. Before each material write or long tool call, check status and stop if paused, expired or blocked. Reserve time to verify. Record evidence and the next step in STATE.md. Review the full diff, including new files. Call autopilot.py finish with the token, the result (passed, complete, blocked or failed), brief evidence and one --path per reviewed changed file, including deletions. The runner tests and commits. Use explicit proxy marks for eligible creative decisions, and log the rationale in DECISIONS.md. Stop for decisions outside the approved scope or permissions. Surface the report and pause the matching schedule when authorized and supported.

The native deadline governs claims, tests and commits. The model checks it cooperatively between tools. For an immediate stop, cancel the active Desktop turn. Expired leases remain exclusive until worker exit is confirmed.

## CLI fallback

Configure with `start --mode cli ...`. Run `python $pilot tick` for one iteration or `python $pilot run` to continue sequentially within the saved limits. The worker uses Codex automatic approval review with its documented workspace-write sandbox. The runner cancels its child tree on deadline or manual stop. In a manual sequence, invoke the next tick while status remains active. [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)

Tests use JSON argument arrays and require an actual executable on Windows. Tests execute project code. Use only reviewed commands and a trusted checkout. The port does not install an OS scheduler.

## Stop and recovery

- `status` reports the lease, deadline, errors and report path. `stop` prevents future work. Pause the native schedule as well.
- Failed tests preserve working changes for the next attempt. Stop preserves pending work and the Git index. There is no force reset.
- Confirm the previous worker and its tools have exited, then run `recover --worker-exited`. Inspect staged changes or a moved HEAD before recovery. A runner commit with the matching token is recoverable. Otherwise the interruption is recorded against the failure limit.
- Find `REPORT.md` in `.studioigor/autopilot/`. Private command logs are below `studioigor-autopilot` in the Git common directory. Review proxy decisions and gates with the user.
