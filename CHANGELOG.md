# Changelog

## 0.38.0

Plans start from what exists and what binds them. The rule blocks update themselves; the permission allow rules for
`atlas code`, `binds` and `check-doc` reach a project's `.claude/settings.json` only through `aaxis-oro setup sync`
(until then these commands prompt).

- `atlas binds [module]`: every ADR, project coding rule, decision note and standing gotcha as one line; with a module
  its `BR-n` lines. New `code` shard (`atlas code <term>`): classes and components of `src/`.
- `atlas check-doc <file>`: a `## Binding records` section, cited record IDs that `binds` lists (open decisions
  included), cited `file:line` that exist. `task check` runs it on `plan.md`; an unwritten section only warns.
- Plans and reviews require it (rule blocks rev 2): records that apply, per task "reuses `file:line`" or "new:
  `<query>` found nothing"; both reviewers run `binds` and one query per new class. A stale index counts as usable.
- Fix: the atlas command records its own query, so a quoted path, a variable, a loop or a query without hits opens the
  edit gate.
- Removed: the prompt nudge and the rebuild advice for subagents; the subagent text is one line.
- Telemetry: subcommand, hits, index state, agent type, `before_write`, `hook_fired`, plugin name; a failed command is
  counted too (`docs/TELEMETRY_API.md`; the ingest service has to accept the new fields and type).

## 0.37.1

- Fix: the automatic block update writes a temp file and renames it over `CLAUDE_project.md`, so a failed write (full
  disk, quota) no longer truncates the file; a symlink stays one, the mode is kept, a read-only file is left alone.

## 0.37.0

- Managed rule blocks in `CLAUDE_project.md` update themselves at session start (set-up projects; the agent is told to
  commit the file). No `setup sync` needed. Off: `AAXIS_ORO_NO_AUTO_RULES=1` or `git config aaxis-oro.autoRules false`.
- Blocks carry `<!-- rev N -->`; a newer revision is never overwritten by an older plugin from 0.37.0 on.
- `setup sync` now refuses repeated, reordered, overlapping or merge-conflicted block markers instead of replacing
  across your text.

## 0.36.3

- e2e: no full or unfiltered delete, truncate or purge, with no exceptions; `@fixture-fresh` is no longer allowed for
  keyless entities. Each feature purges its own, feature-exclusive fixtures in teardown (the harness does not).
- e2e: no manual `rabbitmqctl purge_queue`; the harness's own poison handling described as it is (it does not fail).
- e2e: how a logout test gets its separate context, also in CDP mode.

## 0.36.2

- Plan sources: any one of an atlas hit, a `solutions` reference or an Oro docs page is enough per extension-point
  choice (`plan-rules` now matches review rule 1; run `aaxis-oro setup sync` to update the project blocks).
- e2e: `@serial` is normally not written; allowed only when the feature under test is the shared global state, after
  the parallel-safe options failed, with a comment naming the mechanism.
- e2e: browser isolation restated: new context per test but one seeded server session per worker (never log it out;
  replaces "log out after each feature"); CDP shares one context and tab, so scenarios restore their own state.
- e2e: data hygiene stated once (rules.md 3): test data must not leak; a test cleans what it created, also on failure.
- `aaxis-reviewer`: "queries in repositories" is attributed to `service-overrides.md`, not the Review rules.

## 0.36.1

- Fix (task subagents): a check the plan leaves red until a later task no longer blocks acceptance; a blocked task is
  re-dispatched, also after a resume, with its unfinished work named; the task's start commit is kept in `plan.md`.
- `aaxis-oro task build start` again switches the mode of an open build, or reopens an ended one without a second event.

## 0.36.0

- A plan with 8 or more tasks: the agent asks whether to build it with task subagents or without; no default. With them,
  one `aaxis-oro:task-builder` per task, one at a time, from short briefs in `.oro-ai/task/<KEY>/`. No `setup sync` needed.
- New `aaxis-oro task build start|end` and one `task_build` telemetry event per big task (numbers and the mode only;
  tokens and compactions are counted from the local transcripts; limits: README "Usage telemetry").

## 0.35.2

- Rule text stated twice now points to one statement; no rule changes. `setup sync` refreshes the `plan-rules` block.
- No fixed checkout or project path left in the agents or `atlas/eval` (`run_eval.py --project` is required).

## 0.35.1

- Fix: `review check --range=--output=<file>` overwrote any file. Option-like values are refused.
- The test runners are allowed only without arguments; `setup sync` removes the two wildcard rules 0.35.0 added.
- A new branch whose HEAD another remote branch holds pushes without a recorded base; `task base` warns when the branch
  has no commits beyond the base given.

## 0.35.0

- `setup sync` adds allow rules for read-only and test/check commands to the project's `.claude/settings.json`
  (list: README "Permission allowlist"), so they stop prompting. Run it and commit the file.

## 0.34.0

- The base branch is asked, never guessed: `aaxis-oro task base <branch>` records it per branch; `task init` and
  `/aaxis-oro:review` have the agent ask. Branches in flight are asked the first time they need it.
- A branch with no recorded base, or whose recorded base is gone, is no longer read as "no changes": `task check`
  fails, the push gate requires a covering review, and the message says what to run.
- The merge reminder is silent only for the recorded base (before: any `develop`/`main`/`master`).
- `setup sync` is optional; it only refreshes the rule block's wording.

## 0.33.2

- A plan with any high-risk item needs the person's approval, even when the change is SMALL.
- `design_review` category values match medusa: `data-model` (was `module_or_table`), `core-override` (was `core_override`).
- Run `aaxis-oro setup sync` to update the rule blocks.

## 0.33.1

- The person approves the plan of non-SMALL changes only (`aaxis-oro task small` decides).
- `architect-gate` is back as a thin alias of `design-reviewer`, so projects that have not run `setup sync` keep working; it gives no verdict and a saved one is not needed.
- The `design_review` telemetry field is `high_risk` (CLI `--high-risk`), not `categories`.

## 0.33.0

- The architect gate is gone: no `architect-gate.md` verdict, no plan section hashes, no `task gate-diff`/`gate-record`, and neither commit nor `task check` asks for one. Old files are ignored; the two commands now only say they are retired.
- New: plans carry `High-risk items: none` or the list; a high-risk plan gets one advisory review by `aaxis-oro:design-reviewer` (was `architect-gate`), and the person approves the plan before implementation when the change is not SMALL or lists a high-risk item.
- New telemetry event `design_review` (counts and category names only), recorded with `aaxis-oro task design-review`. The ingest service must accept it first, else it is dropped. Remove the review if after about 10 of them findings are basically never adopted.
- Run `aaxis-oro setup sync` to update the rule blocks; until then old rule text still names the removed agent.

## 0.32.0

- Cheaper review: a change under `config/` no longer expires a verdict by itself (security, ACL, workflow files and added risk constructs still do; the 20-line limit still applies).
- A review covers only the commits made on the current branch, so merges stay free. Claude's Bash hook now asks before a `git merge` of a non-base branch, whose commits are not covered.
- Run `aaxis-oro setup sync` to update the process-rules block.

## 0.31.0

- Fix: a verdict stayed valid after high-risk changes (security config, a dropping migration, a `composer.json` dependency), and `Verdict: skipped` covered any later change. Now any change after the review to migrations, permissions/ACL/security, workflow definitions, interceptors, `config/`, `composer.json`/`composer.lock` or an added risk construct makes it stale at any size; other changes stay free up to 20 production lines, merges from the base stay free.
- `Verdict: skipped - <reason>` now needs `Range: <base>..<head>` and expires by the same rule. Existing `skipped` files without it are stale: add `Range: <git merge-base <base> HEAD>..<git rev-parse HEAD>` if the change is still trivial, else run `/aaxis-oro:review`.
- Review policy: only functional, security and data problems block a verdict; other findings are listed only. A `changes-requested` review gets a delta re-review (round 2, `Round:` line); after that the person decides.
- Run `aaxis-oro setup sync` to update the process-rules block.

## 0.30.1

- Session start installs and refreshes the git review hooks of a set-up project silently; nobody has to run setup. It stays off after `setup hooks --uninstall`, or with `AAXIS_ORO_NO_AUTO_HOOKS=1`.

## 0.30.0

- The review checks run from git hooks (`pre-commit`, `commit-msg`, `pre-push`), not from a regex on Claude's command text, which ordinary forms slipped past (`FOO=1 git push`, `/usr/bin/git`, `git commit -am`, a newline before `git`). Run `aaxis-oro setup sync` (or `setup hooks`) in each project; until then nothing checks commits and pushes, and session start says so. Existing hooks are chained, never replaced; a broken or missing plugin only warns. Pushes from a human shell are now gated too. Remove with `setup hooks --uninstall`.
- The Claude Bash hook now only denies what git hooks cannot: `--no-verify`, `commit -n`, changing `core.hooksPath`, and setting `ORO_ATLAS_ENFORCE`.
- The managed static pre-commit no longer replaces husky or shared (outside the repository) hooks, and drops the `precommit.atlas` step so checks do not run twice.
- The plugin self-update is silent: no `updated X->Y` line and no `version X is available` notice, also on failure (retried after 1h, recorded in `~/.claude/aaxis-oro-update-check.json`). Opt-out variables unchanged.
- Fix: `aaxis-oro env switch` ignored unknown arguments (`switch <project> --dryrun` performed a real switch); it now exits 64.

## 0.29.9

- Fix: local-env scripts no longer ignore arguments they do not know (`reset.sh --dryrun` ran a real reset). Each script declares its flags, value options and positional count; anything else, or a missing value, prints usage, exits 64 and does nothing. `--json` is accepted by `check` only.

## 0.29.8

- Principle: core logic + configuration (data) driven design. New `solutions/references/config-driven-design.md` (checklist, e2e worked example, limits, sources: Twelve-Factor, Raymond, Fowler, Hadlow, Oro system config and feature toggle docs); the architect-gate and the aaxis reviewer lens flag requirements translated into code branches (and needless settings); `plan-rules.md` carries the rule.

## 0.29.7

- Budget: the `e2e` skill gains a Budget section: after fixes re-run only the affected features (the full suite stays on demand), and say so before a long or token-heavy step (full suite, refresh/cache warm, a wave of agents), offering the lighter option.

## 0.29.6

- Fix: `install.sh` no longer re-enables globally disabled plugins. `claude plugin install` writes `enabledPlugins[<key>]=true` into the user settings, so install.sh snapshots the keys it touches (aaxis-oro and the official orocommerce-*), restores every key that was explicitly `false` afterwards (merge-only; invalid JSON is skipped with a warning), and uses `plugin update` instead of `install` for plugins already installed.

## 0.29.5

- Consistency: `plan-rules.md` now carries the SMALL exemption from the architect-gate (as `process-rules.md` and `task.py` do); `/aaxis-oro:review` stops with "review already covers HEAD" when an approved review covers it; new `aaxis-oro task small [KEY]` prints `SMALL` or `not SMALL: <reason>` using `is_small_change`; review's opus grep verified identical to `task.RISK_PATH`/`RISK_CONTENT` and now points at them. Also: `aaxis-oro dev refresh --target local|local-test|both` (default both; the e2e gate now suggests `--target local-test`, and a target-only refresh leaves the other stack due), and `aaxis-oro task phase`/`task timing` for per-phase timing.

## 0.29.4

- One CLI version: `install.sh` installs a `~/.local/bin/aaxis-oro` shim that runs the installed plugin's `bin/aaxis-oro` (user-scope install, else highest version; `ORO_SKILLS_DIR` overrides; the clone is a warned fallback) so CLI and hooks agree; e2e done-rule is related features only (full suite on demand); the atlas skill no longer asks for a synchronous rebuild of a stale-usable index; plugin tests no longer depend on a personal repo.

## 0.29.3

- The SessionStart hook now updates the plugin itself instead of only announcing a new version (native Claude Code autoUpdate was spiked and rejected: interactive sessions only, after a random 0-10 min delay). When the remote check (every 6h, 1h after a failure) finds a newer version and the plugin is installed through the marketplace, the detached refresher runs `claude plugin marketplace update aaxis-oro`, then `claude plugin update aaxis-oro@aaxis-oro --scope S --json` for the user scope and for the current project's local/project scope (no prompts, `BatchMode` ssh, per-call timeout, lock-guarded, old version directories kept), records `{from,to,ok,ts,scopes}` in `~/.claude/aaxis-oro-update-check.json`, and the next session prints `[aaxis-oro] updated X->Y (restart to apply)` once. No `claude` binary, no marketplace install or a failed update falls back to the manual-upgrade notice. Skipped in subagents. Opt out of the update only: `AAXIS_ORO_NO_AUTO_UPDATE=1`; of everything: `AAXIS_ORO_NO_UPDATE_CHECK=1`.

## 0.29.2

- `aaxis-oro setup sync` enables the Oro plugins (`aaxis-oro` and the six `orocommerce-*`) in `<root>/.claude/settings.local.json` for projects where they are disabled globally: merges `enabledPlugins`, never sets false and warns on an explicit false, skips invalid JSON, adds the file to `.git/info/exclude` when not ignored.

## 0.29.1

- Tighter `solutions/references` (incl. `dialog-forms/*` and `entities/*`): duplicated rules, history and rationale prose removed, one canonical home per rule, no rule or snippet lost; `dialog-forms/README.md` merged into `flow.md`.

## 0.29.0

- Review dispatch brief (goal, range, files, acceptance, skills, model) for every dispatch; the aaxis-reviewer must be told to read `aaxis-oro:solutions`. Explicit models: `model: sonnet` on aaxis-reviewer, `model: opus` on architect-gate, sonnet for the delta reviewer; opus escalation stays the orchestrator's grep. Findings that contradict the user's or ticket's instructions or non-goals are listed as `declined: <why>` before `--fix`. At most 4 refuters per message; no status polling. e2e rule 12: scenarios come from ACs (`@spec:<ID>:AC-n`), red first, final green run by an agent that did not write them. Text tightening, no rule removed: the interceptor/`decorates:` rule is stated in `override-core-service.md` only (pointers elsewhere); e2e `SKILL.md` is a routing index and `checklist.md` cites rule numbers; README, env, setup and solutions de-duplicated.

## 0.28.9

- Leaner review: Blockers only are refuted (Risks self-checked), a small diff (at most 3 files, no risk path) runs only the official lenses, `--fix` uses one delta check, e2e is mandatory only for user-visible behaviour (`task.is_user_visible`), and a replan re-gates only changed plan sections (`task gate-diff`/`gate-record`; SMALL changes need no gate). Rules: `process-rules.md`. Atlas freshness is three-state (fresh / stale-usable / unusable). Stale-usable never blocks and starts one detached incremental rebuild, published as a new `gen/<id>` generation by an atomic `current` symlink flip (readers see one complete generation; failure keeps the old index). Hooks survive a corrupt `index.json`. Also (0.28.8): Fewer repeated full reviews. An approved `review.md` now keeps covering HEAD when the branch's own non-merge commits since its Range head (`git log --first-parent --no-merges`, so merging develop is ignored) changed at most `task.SMALL_DELTA_LINES` (20) production lines (`is_prod`; tests, translations, `.oro-ai/` do not count). A rebase (head not an ancestor) is still stale. Push gate and `task check` use the same `review_state`. `/aaxis-oro:review` runs a single-reviewer DELTA review of `<reviewed head>..HEAD` when the delta exceeds the threshold, refutes only Blockers, and `--fix` does one delta check instead of a rerun. `review-ticket-stop` is now `warn` (a reminder, never blocks); the push gate stays `deny`.

## 0.28.7

- Telemetry dedupe is now per agent. Claude Code also fires PostToolUse inside subagents, and those inputs carry an `agent_id`; the 0.28.6 marker keyed on (session, skill) let a main-session skill call and a subagent's call to the same skill drop each other. The marker is now keyed on (session, `agent_id`, skill): the main session (absent or empty `agent_id`) is one bucket and each subagent its own, so subagent and main-session usage are counted separately, not filtered. Window (120 s), skill_used-only dedupe, the Oro-root gate and the endpoint are unchanged. `agent_id` is used for the key only and is not sent (the wire contract is unchanged).

## 0.28.6

- SessionStart now tells you when a newer plugin version exists: one line (`[aaxis-oro] version X is available (installed Y). Upgrade: ...`) shown to the user, nothing added to the model context, and it never updates anything. Installed version = this copy's `plugin.json`. Latest = the highest of the marketplace clone's `plugin.json` and the cached result of the last remote check; the hook itself never touches the network. When the cache is stale (24h after a success, 1h after a failure) it spawns a fully detached background refresher (same script, `--refresh`, own session, stdio to `/dev/null`) and returns at once; the refresher does a depth-1 `git fetch` of that clone's own origin into a throwaway bare repo (so it reuses the SSH/credential setup Claude Code cloned with) within a ~30s budget and writes the cache atomically, guarded by a lock file with stale-lock expiry. A newer version is announced on the next session after it is found. The repo has no release tags, so `ls-remote --tags` cannot answer. `GIT_TERMINAL_PROMPT=0`, no askpass, SSH `BatchMode` with `ConnectTimeout=10`; any failure is silent and retried after 1h. Cache: `~/.claude/aaxis-oro-update-check.json`. Opt out with `AAXIS_ORO_NO_UPDATE_CHECK=1`. Usage telemetry: the plugin reports usage metadata to AAXIS's ingest endpoint (`POST https://acp-api.aaxis.io/telemetry/events`, contract in `docs/TELEMETRY_API.md`). One hook script, `atlas/hooks/telemetry.py`, registered for SessionStart (all sources), SessionEnd, PostToolUse `Skill` and `Bash`, and UserPromptSubmit; it emits `session_start`, `session_end` (reason, `duration_s` from a start time kept under `~/.claude/aaxis-oro-telemetry/`, `prompt_count`/`tool_count` counted locally from the transcript, omitted when unavailable), `skill_used` (Skill tool calls and typed `/aaxis-oro:*` commands) and `command_used` (`aaxis-oro <subcommand>` run through Bash, subcommand only). Fields and the never-sent list: `docs/TELEMETRY_API.md`. The hook returns at once and prints nothing (no model context); a fully detached sender (own session, stdio to `/dev/null`) gathers the details and POSTs once within 3s with no Origin header and no cookies; any failure drops the event silently, no retry. Telemetry runs only inside an Oro project (the shared `lib/projroot.py` root detection on the hook's `cwd`); outside one nothing is spawned or sent, for every event type. The endpoint is fixed (no environment override). A typed `/aaxis-oro:x` (UserPromptSubmit) and the Skill tool call it triggers (PostToolUse) are one `skill_used`: a per-session, per-skill marker under `~/.claude/aaxis-oro-telemetry/` drops the second within 120 s. README has a Usage telemetry section.

## 0.28.5

- Every project-scoped entry point is now root-gated. Root cause: 0.28.4 gated `env|test|setup|task|review|version|memory|dev refresh` but `atlas` still resolved its root through `find_project_root` (outside a root it exited 1, and an explicit `--project` was never checked, so a non-root directory got a MISSING-filled status with exit 0/2), and `spec coverage|report` took `--root` (default `.`) without any check. `atlas` (queries, `status`, `notes`, `migrate`, `build`, `setup`) uses `projroot.require`: outside a project exit 64 with "no Oro project found from <dir> (need bin/console and composer.lock); cd into one or pass --project", and a non-root `--project` exits 64 "is not an Oro application root". `spec coverage|report` default `--root` to the nearest root above the cwd and gate it the same way; `env switch <name>` refuses a target that is not a root (64). Real roots and worktrees behave as before; hooks still resolve with the non-raising `projroot.find`, so they stay silent with exit 0 outside a project (now covered by a test). `dev lint`, `atlas adoption` and the bare `atlas precommit` no-op operate on no project and stay ungated.

## 0.28.4

- Project root is detected from the fixed Oro application layout, not from where `.oro-ai/` exists. Root cause: 0.28.3 `lib/projroot.py` took the nearest ancestor holding `.oro-ai/config.json`, else the git toplevel, else the cwd, so a stray `.oro-ai/` under `src/` (or any non-Oro directory) could still become the root and receive `.oro-ai/local-env/`. The root is now the nearest ancestor holding `bin/console` and `composer.lock` (the pair atlas and the hooks already used; neither exists below the root, and git worktrees carry both, so each worktree is its own root). With no such ancestor, `aaxis-oro env|test|setup|task|review|version|memory|dev refresh` exit 64 with a clear message and create nothing; there is no cwd fallback. `--project` is kept and must itself be an Oro root. One implementation for every entry point: `atlas`, the hooks, `version`, `review`, `task`, `memory`, `setup`, `env`, `test` and `dev refresh` all call `lib/projroot.py`. The SessionStart version hook now resolves the root (it used the raw cwd for its marker file), the legacy-cleanup hook uses the root for project settings, and the staged pre-commit review is a no-op outside an Oro checkout.

## 0.28.3

- `.stylelintignore` is now the only exclusion list for every linter; the hook no longer builds exclusions from git-ignored and untracked paths. Root cause: the hook turned every ignored path into `--ignore-pattern "dir/**"`, and Oro's stylelint proxy (`oro-stylelint-proxy.mjs`) respawns stylelint with `shell:true` unescaped, so `/bin/sh` expanded the patterns into real directories and stylelint linted about 460k files (OOM). It also wrongly skipped the git-ignored `src/Aaxis/Bundle/AppBundle`. Stylelint now gets no ignore arguments (it reads `.stylelintignore` itself); ESLint gets the entries as quoted `--ignore-pattern` arguments; a negation or unsupported line fails loudly. `precommit.exclude` is retired (sync prints a note). - PHPCS and PHPMD run through a generated, tracked `lint-php.sh` (`.bitbucket/`, `.gitlab/`, `.github/` or `.ci/`) that CI and the hook share, reading `.stylelintignore` and `lint.phpcs-standard` from `.oro-ai/config.json`. `setup sync` fills the standard only when missing (CI's `--standard`, else the old hook's, else PSR12) and creates/refreshes the script; CI keeps its `$HOME` phpcs/phpmd caches, local runs use the git dir. A missing script fails the hook step with a pointer instead of skipping. Removed: the per-command phpcs/phpmd rewriting (`--parallel`, `--cache`, `error_reporting`, PHPMD cache flags) now lives in the script. - Project root: `aaxis-oro env|test|setup|task|review|version|memory` run from a subdirectory resolved the project to the cwd and created `.oro-ai/local-env/` there (for example under `src/.../Tests/`). Root cause: the `--project` defaults were `$PWD`/`os.getcwd()`. They now use `lib/projroot.py`: nearest ancestor holding `.oro-ai/config.json`, else the git toplevel, else the cwd.

## 0.28.2

- The managed hook now replaces CI's PHPMD `--cache`, `--cache-strategy` and `--cache-file` (a `$HOME` path shared by every checkout) with its own per-checkout `<git dir>/phpmd.result-cache.php`, as it already did for phpcs. Root cause: 0.28.1 kept any CI-set `--cache*` flag, so once CI carried them the hook inherited the shared path.

## 0.28.1

- Managed pre-commit hook is faster and quieter. phpcs runs with `--parallel` (nproc, then `getconf _NPROCESSORS_ONLN`, then 1) and `--cache` at `<git dir>/phpcs.cache` (per checkout, nothing to git-ignore, no worktree collisions); CI's own `--parallel`/`--cache` values (a `$HOME` cache shared by every checkout) are replaced in the hook. PHPMD runs as `php -d error_reporting="E_ALL & ~E_DEPRECATED"` (pdepend 2.16.2 prints PHP 8.5 deprecation noise; violations still fail) with `--cache --cache-strategy content --cache-file <git dir>/phpmd.result-cache.php` (assumes PHPMD >= 2.13). Direct tool calls only; wrappers such as `composer run-script` are left as written.
- Repair needs no new mechanism: the hook is rendered, so an installed hook without these flags differs from the render, `setup status` reports `outdated` and `setup sync` rewrites it.

## 0.28.0

- Managed pre-commit hook now matches CI for the tracked tree. Root cause: the steps are CI's whole-tree commands (`phpcs ./src`, `phpmd ./src`, `eslint src`, `yamllint ./src/`) rendered verbatim (`lib/projsetup/precommit.py` `render`), so any file under `src/` that git ignores or excludes (for example a local-only `src/Aaxis/Bundle/AppBundle` in `.git/info/exclude`) was linted locally but never in CI, and could fail the commit. The hook now computes the ignored/excluded/untracked paths at run time and merges them into PHPCS `--ignore`, PHPMD `--exclude`, ESLint/Stylelint `--ignore-pattern`, and feeds YamlLint the tracked YAML files only. New `.oro-ai/config.json` `precommit.exclude` (paths or globs) adds explicit exclusions.
- New opt-out-able `schema-drift` step (`doctrine:schema:update --dump-sql`, local database only, refuses the test stack, noise filtered, incomplete-database message). Root cause of its absence: `steps()` only knew lint/test tools, so the old hand-written hook's drift check had no managed equivalent and vanished on `setup sync`. Opt out with `precommit.skip: ["schema-drift"]`. - Steps are gated by the staged file types (`AAXIS_ORO_PRECOMMIT_ALL=1` or nothing staged runs all). - `setup sync` lists the old hook's steps that have no managed equivalent before replacing it.
- The old buckman hook's exact drift noise filters could not be recovered (its `pre-commit.bak-20261114220450` file no longer exists), so the filters are the ones documented in `env/references/ci-parity.md` and `entity-extend-indexes.md`.

## 0.27.4

- Synced rule blocks trimmed conservatively (`templates/claude-project/process-rules.md`, `review-rules.md`: 5554 to 4945 chars in every session's `CLAUDE_project.md`). Only rationale and the "Prevents ..." clauses moved to `solutions/references/process-rules-rationale.md`; every rule that encodes a non-standard project practice stays in the block, per ETH "Evaluating AGENTS.md" (arXiv 2602.11988: context files add about 20% cost without raising success, keep only non-discoverable rules), Anthropic "Effective context engineering" (2025-09: start minimal, add back what testing shows is needed) and Lulla et al. (arXiv 2601.20404: good context files cut runtime, so keep the anti-wandering rules). Regression guard: `tests/projsetup/rule_inventory.json` lists every command token and key phrase of the pre-trim blocks (all must remain in the blocks or the rationale file; enforcement tokens must stay in the blocks) and pins each block's sha256, so the text is byte-stable (an edit invalidates the prompt-cache prefix and must be deliberate). Run `aaxis-oro setup sync` to refresh projects.
- `/aaxis-oro:review` isolation (arXiv 2603.18740, "When AI Agrees Too Much": PR-description framing made LLM reviewers, Claude Code included, miss vulnerabilities): lenses and refuters judge from the diff, the code and the deterministic check output; PR text, commit messages, ticket text and the author's summary are never passed. The INTENTIONAL block is built from code WHY-comments, READMEs and notes only, labelled untrusted, and honored only after the lens confirms it in code; `plan.md`/`architect-gate.md` go to the plan-drift item only, as untrusted claims. Refuter briefs carry the finding, range and `file:line` only and require an empirical check (run, grep, read callers) over agreement, reporting the check run (arXiv 2604.19049, "Refute-or-Promote"). `agents/aaxis-reviewer.md` states the same rule. The official `review-changes` skill is outside this plugin and still reads the range itself.
- Atlas queries prefilter raw JSONL lines before decoding (`store.read_shard(out_dir, name, terms=None)`): 1.4x-3x faster on buckman (`search kernel` 1101 to 372 ms, `unsafe` 455 to 175 ms), identical output; hook shard reads use it too.
- `aaxis-oro dev refresh` verifies each test target once and hands its sub-steps a private token (`AAXIS_VERIFIED_DIR`): 13 kernel boots down to 3 per refresh. The token must match project and resolved stack; standalone `aaxis-oro test` and `verify` still boot and compare every time.
- SessionStart: one dispatcher (`atlas/hooks/sessionstart.py`) replaces five registered hooks, same matcher semantics and outputs (about 160 ms less per startup).
- `atlas` and `solutions` skill descriptions shortened (about 430 chars less in every session); `atlas/eval/run_eval.py` gained `--plugin-dir` to evaluate one checkout alone.
- `/aaxis-oro:review`: the `aaxis` lens runs on sonnet by default and on opus for high-risk diffs (migrations, ACL/security, workflow transitions, aspect interceptors, `decorates:`), decided by a documented grep.

## 0.27.3

- Token/time economy, no behaviour change to any gate: atlas staleness check walks `src/`+`config/` with `scandir` (about 2.3x faster; it runs in the SessionStart, Edit/Write and Bash hooks), `atlas` queries skip the backslash regex for plain strings, the PostToolUse Bash hook skips its post-hoc `git diff` scan for command lines made only of read-only tools, SubagentStart no longer injects the atlas reminder into this plugin's own agents, and the atlas and ticket-process prompt reminders are shorter (the process one no longer repeats the Ticket process block).

## 0.27.2

- `dev refresh`: a `Migrations/` change now also runs `oro:migration:data:load` (new `data-load` step, prod kernel) and reports the fixtures it loaded; `migrate` alone is schema only.
- `env check` / `env repair --only media`: new `sitemap-shadow` item. With a remote public gaufrette adapter, stale files under `public/media/sitemaps/` are served by nginx instead of the generated GridFS sitemap; repair moves them to `moved-aside/`.
- `aaxis-oro test` guard: an empty `database_dsn` from a kernel booted right after a cache clear is retried once, and `live-target.php` falls back to the live connection's parameters instead of reporting an empty DSN.
