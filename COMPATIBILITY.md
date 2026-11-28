# Compatibility and verification

Ported from StudioIgor upstream commit `14d9d09b9a36371a9f038cfe02d882ff8b11dc19`. The package is a local Codex skill with optional runtime integrations. See the [upstream audit](references/upstream-audit.md) for implementation differences and executable surfaces.

## Feature matrix

| Area | Port | Verification |
|---|---|---|
| Agent Skills and AGENTS.md | Compact entrypoint, phase references, generated project instructions | Bundled skill-creator validator passed. Local Codex App Server discovered the enabled user skill. An explicit invocation received the resume instruction. |
| Interview, design, art direction, narrative, progression, vertical slice and polish | Phase guides, gates and state templates retained and adapted | Independent forward-test exercised initiation, recording a decision and resuming the next playable step. The full production pipeline has runtime dependencies and was not run end to end. |
| State, decisions and preferences | `.studioigor` project state, project and opt-in cross-game preferences, local project index | Creation, decision, note, per-game preference and reload passed in a separate session and in automated tests. Re-init preserved existing state. |
| References and playtest evidence | Reference helper, local board feedback, gauntlet, engine capture templates | Local image import, reference board rendering, HTTP feedback, A/B reveal and safety regressions passed. Live third-party reference services were not exercised. |
| Engine selection and setup | Engine/version pins, SDKs, export modules, project packages, browser revisions and optional MCP discovery | Windows web checks and an isolated local MCP server were exercised. Other engine checks used fixtures. Real editor connections, native builds and Blender were not exercised. |
| 2D/3D asset creation | Procedural 2D, model/GLB templates, optional image generation and editor tools | Original game UI and 2D fixture rendered. Blender and engine-specific modeling/import templates were syntax-reviewed where applicable. |
| Roles and worktrees | Ten Codex TOML roles, assigned checkout and serial review | Role TOML/schema checks and real named Git worktree passed. A native subagent independently completed the forward-test. The producer role answered the Codex CLI read-only smoke test with a process-local role override. |
| Content and autopilot | Live counts, legacy gates, phase-bound slice/game/build goals, per-target outputs and custom acceptance commands | Disposable projects exercised short and deleted content, incomplete milestones, missing platform artifacts, approved tests and local commits. A simulated CLI worker exercised consecutive iterations. |
| Browser game | Relay Garden, keyboard and touch, local build and capture | Three Node rule tests. Playwright passed at 1366×768, 792×840 and 390×700, including keyboard victory, emulated touch victory and restart. Headless capture confirmed victory in eight moves, zero reported errors and generated five frames plus a contact sheet. |

## Runtime notes

- Host verified on Windows with Python 3.13.1, Git 2.54.0.windows.1, Node 26.13.0, Playwright CLI 0.1.25 and Codex CLI 0.171.0-alpha.13.2. Python helpers require 3.11 or later. macOS and Linux were not tested here.
- The Python suite covers the controller, content gates and toolchains. The Node suite checks three fixture game rules. The validator checks the skill package. Ten role files and five disabled MCP samples were parsed as TOML.
- An untrusted disposable project did not expose project-local custom roles to Codex CLI. The named-role smoke test supplied the same TOML file via a process-local config override. The CLI's ephemeral mode returned a rollout error on this version, and the regular read-only run passed. No persistent project trust was changed. Use a trusted project and a fresh chat for normal project-local loading. When a named selector is absent, pass the TOML instructions to an available subagent.
- No live schedule was created or activated. The native Automation prompt and lifecycle were reviewed against the official docs. Its lease/test/commit backend was exercised locally. Native model/tool deadlines are cooperative, and an active Desktop turn can be cancelled from the app.
- Read-only Codex CLI prompts were exercised. In the explicit skill invocation, the standalone Windows CLI could not launch a shell child because the app runtime provisioning service was unavailable. The model still received the installed skill's instructions. The state-changing autopilot worker and automatic approval reviewer were not run against a live game. The fake worker verified arguments, result parsing, test execution and local commits.
- Python tests use disposable repositories with locally configured test identities. A normal project needs an existing commit, Git identity and reviewed test commands. A linked worktree needs access to its Git common metadata for autopilot locking.

## Reproduce

From the skill package, run the bundled skill-creator validator, then:

```powershell
python -B -m unittest discover -s tests -v
node --test assets/web-smoke/rules.test.mjs
node --check scripts/templates/web/capture.mjs
```

For the browser check, run `python assets/web-smoke/serve.py --port 18764`, start a dedicated Playwright CLI session, and pass `tests/browser-smoke.js` to `playwright-cli run-code --filename`. The test expects Chromium with mobile context emulation. It uses no physical mobile device.
