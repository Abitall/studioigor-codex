# Bounded StudioIgor autopilot

Confirm the checkout/branch, goal, permitted edits, approved test commands, time and failure limits, and local commits. Offer native Automations (recommended), CLI ticks or assisted development. Use a clean named branch with a baseline commit. The helper uses Git common metadata to enforce one lease across all linked worktrees.

## Native Codex Desktop Automations

After approval, open a native local project automation for the same persistent checkout on each tick. If isolated, add the persistent worktree as a project and use its local mode. Use an existing sandboxed execution profile and preserve its approval rules. The same prompt can be tested manually in a regular chat. [Scheduled tasks](https://learn.chatgpt.com/docs/automations?surface=app)

```powershell
$pilot = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.agents/skills/studioigor-codex/scripts/autopilot.py'
python $pilot start --confirm --goal slice --test '["node","--test","game.test.mjs"]' --minutes 60 --tick-minutes 10 --max-ticks 6 --max-failures 2
```

Start initializes disk state. Scheduling is a separate action. Use the native Automations tool if exposed, with the confirmed project and cadence. This example prompt assumes the skill path is resolved.

Use PowerShell 7.3+ with standard native argument passing for the inline JSON example. The CLI expects each test argument to contain a JSON array, including its double quotes.

## Acceptance criteria

| Goal | Evidence at finish |
|---|---|
| `slice` | Phases 0–7 closed and their required documents filled |
| `game` | Phases 0–9 closed and a fresh content count passes |
| `build` | Phases 0–10 closed, the content count passes and each promised target has a nonempty local build output |

The runner also executes every approved iteration test. A milestone can finish after a successful iteration even if the worker reports only progress. An open or blocked phase prevents completion. Use intentional, recorded skips for inapplicable gates.

For a custom brief, pair `--goal "…"` with `--milestone slice|game|build` or an independently verifiable `--goal-test` (JSON argv, repeatable). Add a goal test to a release to unpack or launch the actual game. Presence of a file alone verifies only that it exists. Older runs with recognizable goal names are mapped on load. Stop and restart a legacy free-form run with explicit acceptance criteria if its goal cannot be identified.

List release platforms in TECH.md. In ENV.md, record a path to one output file per target, for example `BUILD ARTIFACT windows: packages/Relay.zip` and `BUILD ARTIFACT web: dist/index.html`. Common platform formats are also discovered under build/, builds/, export/ and dist/. Other targets require explicit paths (e.g. `BUILD ARTIFACT console: …`). For the final content check, use file globs or authorize each exact reviewed shell counter at start with `--allow-count`.

Codex Desktop and the tested Codex CLI expose time and iteration controls through this runner. A hard per-tick USD ceiling is available in the upstream Claude worker only. If the user requires a hard spending cap, use an execution backend that enforces it before starting unattended work.

## Proxy playtests and handoff

Choose proxy decisions from the brief, then the game's saved preferences, then genre references. Log the alternative and rationale in DECISIONS.md and the review list in .studioigor/autopilot/REVIEW.md. Script the player's inputs, capture the result, compare metrics against the mechanic spec and record the verdict as a proxy playtest in PLAYTESTS.md. Stop for a pivot or any decision outside the approved scope.

At the final milestone, capture the playable loop, build a results board and record the run command in ENV.md. The generated REPORT.md contains the run command when available and the iteration history. On return, show the board, game and outstanding proxy decisions. Reopen decisions the user wants changed and confirm the rest in the project records.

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
