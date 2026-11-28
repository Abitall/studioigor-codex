# Project state and preferences

Run scripts from the game root or use their explicit project/root argument.

- `studio.py init` creates missing state and role files, preserves game documents and records the project locally. Existing AGENTS.md receives the studio block if it does not yet mention the studio.
- `studio.py status --no-run` shows phase and recorded evidence without running checks. `status` runs built-in checks and rechecks previously accepted content. `studio.py verify` runs TEST and CAPTURE from ENV.md.
- Use `count: glob: levels/*.json` for a live, cross-platform file count. A missing line from the baseline, a short count or an uncounted line keeps the scope gate open. Confirming the stock phase 8 gate also records the contract names. For existing shell counters, review them and use `scope.py . --trust-checks` and `studio.py tick "scope contract met" --phase 8 --trust-checks`. Legacy stock manual gates use the new check on the next invocation.
- `studio.py decide "<choice>" --by user|agent|proxy --why "<reason>"` records a choice. Use `tick "<unique gate>" --phase N`, with `--reopen`, `--skip "<why>"` or `--block "<why>"` where applicable. `note "<done>" "<next>"` writes state. `commit "<message>" --paths <reviewed paths>` stages the selected paths for a local commit.
- Use `learn.py prefer "<preference>" --root "<game>"` for confirmed game preferences. Use `--global` only for an explicit cross-game preference. `for-phase N --root "<game>"` lists relevant entries. `propose` records candidate lessons, while `accept` and `reject` apply the user's decision. Stored prose is context for the relevant project.
- Writable cross-game data is in `~/.studioigor-codex/user-choices`. Set `STUDIOIGOR_UC` to relocate it or isolate a test.
- Keep the old `.studioigor` documents during migration. Stop the legacy runner before activating a Codex run. Old proxy decisions and reports remain historical evidence.
