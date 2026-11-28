---
name: studioigor-codex
description: Develop or continue a playable original game in Codex, from a design interview and reference board through engine selection, mechanic test scenes, playtesting, vertical slice, polish and builds. Use for staged game development or explicitly approved StudioIgor autopilot. Excludes isolated fixes and one-off asset requests.
---

# StudioIgor for Codex

Use the directory containing this file as `<skill>`. Quote paths and use tools available on the current OS. Scripts require Python 3.11+ and Git 2.31+. On Windows use PowerShell and `python` or `py -3`.

## Start or resume

1. Locate the intended game root. For a new game run `python "<skill>/scripts/studio.py" init "<game>" --name "<name>"`. For an existing game, inspect Git status and project instructions. Preserve its state and install missing templates through the same command.
2. Read `.studioigor/STATE.md` and run `studio.py status --no-run` in the game root. Check autopilot status before editing when a run exists. Pick the smallest improvement the player can try.
3. Read only the relevant references below. Run approved tests and capture or build when applicable. Record observed results, the next action, and consequential choices with `studio.py note`, `decide` and `tick`. Keep user verdicts and proxy decisions distinct.
4. Make authorized local commits with reviewed file paths. Obtain explicit approval for unattended work, external publication, paid tools and changes to trust or permissions.

For consequential creative decisions, ask one focused round of choices with a recommendation and tradeoffs. Use a structured question tool when available. Otherwise give numbered options in chat and accept free text. Show pitch cards, mockups and reference boards before asking. Record material inferred defaults as agent decisions.

Use project `.codex/agents/*.toml` when delegation is authorized and available. Give each writing agent a verified Git worktree and file ownership. Follow [team setup](references/team.md) for role loading, handoff and serial integration.

## Phase references

| Phase | Read when needed | Observable outcome |
|---|---|---|
| 1 · Idea | [Interview](references/interview.md), [design](references/design.md), [hooks](references/gamedesigner.md) | Agreed pitch, loop, pillars and playable hypothesis |
| 2 · Style | [Style](references/style.md) | Sourced references and agreed art direction |
| 3–4 · Stack and setup | [Stack](references/stack.md), [environment](references/environment.md) | Engine choice with reasons and verified run/test/build/capture |
| 5 · Assets | [Asset pipeline](references/assets.md) | 2D/3D samples in engine, credits and budgets |
| 6 · Mechanics | [Mechanics](references/mechanics.md), [code](references/code.md) | Isolated scene, live tuning, evidence and playtest |
| 7–8 · Slice and content | [Production](references/production.md), [narrative](references/narrative.md) | Menu-to-result loop, progression and story delivery |
| 9–10 · Polish and release | [Polish and release](references/polish-release.md) | Measured budgets and local release builds |

Before closing setup, run `envcheck.py --project "<game>"` and verify the hello project. Close phase 8 against live counts in SCOPE.md. For a release, record each promised target in TECH.md and its local build output in ENV.md. Select the autopilot milestone that matches the requested deliverable.

Use the [gauntlet](references/gauntlet.md) for a disputed high-impact quality decision. Consult [state and preferences](references/state.md) for script commands and migration. Use [autopilot](references/autopilot.md) only after explicit approval of scope, tests and local commits. Native Automations are the preferred scheduler. An installed Codex CLI is an optional runner.
