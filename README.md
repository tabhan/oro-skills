# aaxis-oro

Claude Code plugin for OroCommerce teams: task-indexed solution knowledge, the atlas extension-point index, e2e and
local-environment tooling, and enforcement hooks. One CLI, `aaxis-oro`, fronts all deterministic work. It layers on
the official [`oroinc/ai-dev-platform`](https://github.com/oroinc/ai-dev-platform) plugins; it does not replace them.

## Install

```bash
claude plugin marketplace add git@github.com:tabhan/oro-skills.git
claude plugin install aaxis-oro@aaxis-oro
claude plugin list                                    # aaxis-oro@aaxis-oro enabled
```

Update: `claude plugin marketplace update aaxis-oro && claude plugin update aaxis-oro@aaxis-oro`.
`./install.sh` (in a clone) does the same plus the official plugins, a `~/.local/bin/aaxis-oro` shim (runs the installed plugin; set `ORO_SKILLS_DIR` to a clone to run that instead) and the git

Re-running `install.sh` keeps plugins you disabled globally (`enabledPlugins` set to `false` in `~/.claude/settings.json`) disabled; enable them per project via setup.
hook; flags are documented in its header. No SSH key: see `bootstrap.sh`. Local plugin dev:
`claude --plugin-dir <clone>`, validate with `claude plugin validate <clone>`.

First use in a project: run `/aaxis-oro:setup`.

## CLI

`aaxis-oro --help` is the reference (the plugin's `bin/` is on the Bash tool PATH while enabled).

```
atlas   <entity|event|service|tag|unsafe|grid|workflow|operation|mq|config|layout|js|search|notes|status> <term> | build | setup
memory  inventory|apply              project auto-memory -> .oro-ai/notes
env     setup|render|check|repair|reset|baseline|import-attachments|restore|workers|switch
test    [--project P] [--no-refresh-check] <local|local-test> <phpunit|e2e|console|verify>
review  check [--staged|--range A..B|--files F...]
task    init|check [KEY]             per-ticket evidence in .oro-ai/task/<KEY>/
version [diff|applies]               detected Oro version and which guidance applies
spec    coverage|report              spec AC traceability
setup   status|sync|rules|apply-rules
dev     lint | refresh [--all]       lint this plugin | refresh derived state after switch/pull
```

## Skills, agent, commands

| Name | Use |
|------|-----|
| [atlas](atlas/) | Index of events, tags, services, grids, workflows, MQ, config, layouts, JS and the classes of `src/` (`code`); `binds` lists ADRs, project rules and decision notes; `check-doc` checks a plan; `unsafe <Class>` before any `decorates:`. Query before reading `vendor/`. |
| [solutions](solutions/) | Task-indexed knowledge: dialog/content-widget forms, core service overrides (interceptor), entity schema/config, enums, datagrids, migrations, dev loop, Aaxis bundles. |
| [e2e](e2e/) | Playwright-BDD authoring and run rules. |
| [spec](spec/) | Spec per feature under `/spec`, AC ids, test tags, coverage reports. |
| [env](env/) | Local and local-test stack: check, repair, reset, baseline, worker sizing. |
| agent `design-reviewer` | One-off advisory review of a high-risk plan; findings go to the person approving it. |
| agent `task-builder` | Builds one planned task of a big ticket from its brief; one at a time ([flow](solutions/references/task-subagents.md)). |
| agent `architect-gate` | Old name of `design-reviewer`, for rules not yet re-synced; no verdict. |
| `/aaxis-oro:setup` | Foundation setup, `CLAUDE_project.md` rules, `.oro-ai/config.json`, atlas and env hand-off. Idempotent. |
| `/aaxis-oro:review` | Mandatory supplementary review before push (official pack + Aaxis lenses), verdict in `.oro-ai/task/<KEY>/review.md`. |
| `/aaxis-oro:notes-migrate` | Project auto-memory to `.oro-ai/notes` (classify, confirm, apply). |

## Hooks

Shipped in `hooks/hooks.json`, never per project; each injects a few lines at most:
SessionStart (atlas freshness, notes, version, open big-task build, legacy/memory migration prompts, outdated managed rule blocks, new-plugin-version auto-update), UserPromptSubmit (ticket process
reminder) and SubagentStart (one atlas line), PreToolUse (atlas/decorator checks on edits, Bash guard for the enforcement switch, memory-write
block, anchored notes), PostToolUse Bash, Stop (end-of-session reminders, supplementary-review gate).
`ORO_ATLAS_ENFORCE=0` is a human-only escape hatch; Claude never sets it.

Auto-update: the SessionStart hook never touches the network itself. When its cached remote check (every 6h, 1h after a
failure, ~30s budget, lock-guarded) finds a newer version and the plugin is installed through the marketplace, a detached
background refresher runs `claude plugin marketplace update aaxis-oro` and `claude plugin update aaxis-oro@aaxis-oro` for
the user scope and the current project's local/project scope (no prompts, old version directories are kept). It is silent:
the new version applies from the next restart, and results and failures (retried after 1h) are recorded only in
`~/.claude/aaxis-oro-update-check.json`. Not run in subagents. `AAXIS_ORO_NO_AUTO_UPDATE=1` checks without updating;
`AAXIS_ORO_NO_UPDATE_CHECK=1` disables both.
Versions up to 0.29.2 do not update themselves: run once `claude plugin marketplace update aaxis-oro && claude plugin update aaxis-oro@aaxis-oro` to get 0.29.3, which then keeps itself current.

Upgrading from the pre-plugin install: stale `oro-atlas/hooks/*.py` entries in Claude settings keep resolving to
shims in `oro-atlas/hooks/` that remove those entries from project and `~/.claude` settings (atlas entries only),
print nothing and exit 0. `install.sh` and `atlas setup --cleanup-only` do the same cleanup.

## Usage telemetry

The plugin reports usage metadata to an internal AAXIS endpoint (`acp-api.aaxis.io`) so usage can be monitored: who
(git name and email, OS user, hostname, OS), which project (repo URL without credentials, branch, commit, Oro version),
when, and what (session start/end with duration and prompt/tool counts; skills used and whether before the first code
write; `aaxis-oro` subcommands run, for atlas queries with the number of records returned and the index state; hooks
that asked for something and whether it was done; main session or subagent type), plus the plugin name, plugin and
Claude Code versions and the model. No query, search term, path or symbol is sent. It never sends prompt text, file or code contents, environment variables,
transcripts or credentials. Telemetry is active only when the working directory is inside an Oro project (an application root with `bin/console` and `composer.lock`); anywhere else nothing is collected, spawned or sent. Sending runs in a detached background process, never delays a session and fails silently.
Field list and format: `docs/TELEMETRY_API.md`.

Each design review also sends one `design_review` event: the high-risk categories (fixed names), the number of findings
and the number the person adopted; no text, paths, ticket content or branch name. The agent records it with
`aaxis-oro task design-review` after the person decides, only inside an Oro project like all telemetry. The ingest
service must accept the type and its `data` keys, else the event is dropped silently (see `docs/TELEMETRY_API.md`).
Exit criterion: after about 10 reviews, if findings are basically never adopted, remove the design review.

Each big task also sends one `task_build` event, to compare building with task subagents and without: the mode, planned
tasks, blocked count, review rounds, compactions, and input, output, cache-read and cache-write tokens; no text, paths,
ticket key or branch name. `aaxis-oro task build end` sends it after the review, under the same activation rule. The agent
types the mode, planned tasks and blocked count; the review rounds come from `review.md`. Compactions and tokens are
counted by the background sender from the transcripts in `~/.claude/projects` (or `$CLAUDE_CONFIG_DIR/projects`), which
stay on the machine:

- Counted: every main session and subagent, reviewers included, whose records carry the build's branch and this repository
  (or a worktree), from `task build start` to `task build end`. Each model response counts once.
- Not counted: the request that writes a compaction summary (Claude Code records no usage for it), work on another
  machine or by another person, transcripts already deleted, sessions started outside the repository, planning before the
  start. Other work on the same branch in that time is counted.
- Tokens of different models are added together, so the totals are not a cost. The transcript format is internal to Claude
  Code; when nothing matches or a file is unreadable, the event leaves these numbers out instead of sending 0.

## Git review hooks

`aaxis-oro setup sync` (or `setup hooks` alone) makes git itself run the review checks, so they apply however the commit
or push is made. `pre-commit` runs `review check` on the staged diff (over 300 files: skipped with a line), `commit-msg`
rejects `AppBundle/` in the message, `pre-push` is the ticket review gate. Only a deny finding blocks; warnings are
printed. The human-only `ORO_ATLAS_ENFORCE=0` turns a deny into a warning.

- Existing hooks are kept: a marked block goes right after the shebang, runs the rest of the file first (same name,
  arguments and stdin; its failure stops there), then the check. This covers husky and other shell hooks. Husky
  regenerates `.husky/_` on `npm install`; the next session start puts the block back.
- Left untouched, with the line to add by hand printed: a tracked hook, a symlink, a non-shell or non-executable file,
  and a `core.hooksPath` outside the repository (shared by other projects).
- A missing plugin or `python3`, or a check that crashes, prints a warning and lets git continue.
- The default `.git/hooks` is shared by all worktrees; a relative `core.hooksPath` is per worktree, so run setup in each.
  Hooks created inside the work tree are added to `.git/info/exclude`.
- Automatic: in a project that has `.oro-ai/config.json`, session start installs and refreshes the hooks silently.
- Remove: `aaxis-oro setup hooks --uninstall` (stays removed until `setup hooks` or `setup sync`; hand-added lines are
  reported, delete them yourself). `AAXIS_ORO_NO_AUTO_HOOKS=1` turns the automatic install off.
- Claude cannot skip them: its Bash hook denies `--no-verify`, `git commit -n` and changing `core.hooksPath` in an Oro
  project. It asks before a `git merge` of anything but the branch's recorded base (every merge when none is
  recorded): a review reads only the commits made on the current branch, so merged commits are not covered. Session start notes a hook it cannot install, and `setup status` has a `review-hooks` row.

## Permission allowlist

`setup sync` appends these to `permissions.allow` in the project's `.claude/settings.json` (commit it to share). Existing
entries and `deny`/`ask` rules are kept, `--dry-run` writes nothing, invalid JSON is left alone. `:*` allows any arguments:

- `aaxis-oro atlas <entity|event|service|tag|unsafe|grid|workflow|operation|mq|config|layout|js|code|search|notes|binds|check-doc|status>:*`
- `aaxis-oro version:*`, `review check:*`, `task check:*`, `task small:*`, `task timing:*`, `setup status:*`,
  `env check:*`, `spec coverage:*`
- Exact, no arguments: `aaxis-oro task base`, `spec report`, `test local-test verify`, `test local verify`,
  `test local-test phpunit`, `test local-test e2e` (their flags can overwrite or delete files)

A project set up before 0.38.0 gets the `code`, `binds` and `check-doc` entries only by running `setup sync` again;
until then those commands prompt. Permissions are never added automatically.

Everything else still prompts, as do calls by the plugin's absolute path or with flags before the subcommand.

## Git pre-commit hook (static checks)

`aaxis-oro setup sync` also enables the seven Oro plugins in the project's git-excluded `.claude/settings.local.json` (they are disabled globally). It installs a managed `pre-commit` (template `templates/git-hooks/pre-commit.sh`, header
`aaxis-oro:managed-pre-commit`) running static/quality checks only: PHPCS, PHP-CS-Fixer, PHPMD, PHPStan, Psalm, PHPUnit,
ESLint, Stylelint, YamlLint. Commands come from CI first (`bitbucket-pipelines.yml`, `.gitlab-ci.yml`,
`.github/workflows`; installs, Sonar and `pipe:` steps are ignored), else composer/package.json scripts, else
`vendor/bin` tools that have their config file. Non-git or non-Oro projects are skipped.

- Location: `core.hooksPath` when set (e.g. `.githooks`, keep it in `.git/info/exclude`), else `.git/hooks`. Setup never
  sets `core.hooksPath` and never writes tracked files. A husky directory or one outside the repository is left alone.
- PHPCS and PHPMD run through one generated, tracked script that CI and the hook both call: `.bitbucket/lint-php.sh`
  (Bitbucket), `.gitlab/lint-php.sh`, `.github/lint-php.sh`, else `.ci/lint-php.sh` (header `aaxis-oro:managed-lint-php`;
  sync creates and refreshes it, never overwrites an unmanaged file of that name). It runs phpcs (`--parallel` by CPU
  count, `--cache`) and phpmd (`php -d error_reporting="E_ALL & ~E_DEPRECATED"`, content-hash result cache, PHPMD >= 2.13)
  over the source dir and PHPMD ruleset it was generated from. Caches: `$HOME/.phpcs-cache/phpcs.cache` and
  `$HOME/.phpmd-cache/result-cache.php` when `CI` is set (so a pipeline's custom caches keep working), else `<git dir>/`.
  Point the CI step at it (`bash .bitbucket/lint-php.sh`; optional argument `phpcs` or `phpmd`). Other CI commands are
  rendered as written; wrappers such as `composer run-script phpcs` are left alone.
- Foreign hook: an unmanaged hook is copied to `pre-commit.bak-<timestamp>` and replaced; a git-tracked one is left
  alone and reported. A managed hook that differs from the current render is `outdated` and rewritten.
- `.oro-ai/config.json` `precommit`: `path-prefix` (dir prepended to PATH, e.g. the project Node bin; default: `nvm use`
  from `.nvmrc` when nvm is installed), `skip` (step keys: the tool keys above plus `schema-drift`). `atlas: true` is
  retired (the review check is its own hook, above). `precommit.exclude`
  is retired (sync prints a note): exclusions live in `.stylelintignore` only. `lint.phpcs-standard` (the PHPCS standard
  the script uses) is filled by sync only when missing: CI's `--standard`, else the old hook's, else `PSR12`; an existing
  value is never overwritten and a missing one makes the script fail rather than guess. There is no separate JSON schema
  file for this config; this list is the reference.
- One exclusion list: `.stylelintignore` (repo root, tracked) drives every linter. Stylelint reads it natively and gets no
  ignore arguments (Oro's stylelint proxy respawns with `shell:true`, so shell-expanded patterns would lint whole trees);
  the lint script turns it into PHPCS `--ignore` and PHPMD `--exclude` patterns; the hook passes it to ESLint as quoted
  `--ignore-pattern` arguments (ESLint keeps its own `.eslintignore` too; CI's own ESLint flags are unchanged).
  Supported lines: blank, `#` comments, and plain paths or `*`/`**` globs (`[A-Za-z0-9_./*-]`). A negation (`!`) or any
  other character fails the hook and the script loudly, naming the line. Git-ignored and untracked paths are not
  excluded automatically: CI lints the tracked tree, so a local-only bundle that must not be linted is listed in
  `.stylelintignore` or kept out of `src/`. YamlLint has no ignore flag, so directory arguments become the tracked
  `*.yml`/`*.yaml` files under them.
- Staged-type gate: a step runs only when the commit stages a file of its type (PHP tools: `.php`, `.xml`, `.neon`,
  `.dist`, `composer.json|lock`; ESLint: JS/TS/Vue and `package.json`; Stylelint: SCSS/CSS and `package.json`;
  YamlLint: `.yml`/`.yaml`; schema drift: `Entity/`, `Migrations/`, `entity_extend.yml`, `entity_configs.yml`,
  `composer.lock`). Nothing staged, or `AAXIS_ORO_PRECOMMIT_ALL=1`, runs every step.
- Schema drift (`schema-drift`, on by default for Oro projects that have `bin/console`; opt out with
  `"skip": ["schema-drift"]`): runs `php bin/console doctrine:schema:update --dump-sql --env=prod`, i.e. the LOCAL
  database. It refuses (exit 1) when `ORO_ENV`/`APP_ENV` is `test`/`behat_test` or the DSN names `oro_test*`, so it never
  measures the test stack. Blank lines, SQL comments and the "Nothing to update" banner are ignored; 50 or more
  `ADD CONSTRAINT` lines are reported as an incomplete database (install or migration still running), not as drift; a
  console that cannot run fails the step (unrun is not passed). Fixing real drift: `solutions/references/entities/entity-extend-indexes.md`.
- `setup sync` over an unmanaged hook first lists its steps that have no managed equivalent (printed with the backup path).
- yamllint: installed user-level with `pipx install yamllint`, else `python3 -m pip install --user yamllint`, never sudo;
  without either the hook uses the `cytopia/yamllint` docker image. `setup status` rows `pre-commit` and `hook-tools`
  report missing/outdated/foreign hooks and absent tools (yamllint, vendor tools, node) with the fix.

## Ticket process

`/aaxis-oro:setup` writes the `process-rules` block (`templates/claude-project/process-rules.md`, the single statement
of the steps) into the project's `CLAUDE_project.md`. Enforcement applies only to setup projects (`.oro-ai/config.json`
exists) on a branch whose name holds a ticket key (`[A-Z][A-Z0-9]+-<n>`); elsewhere nothing changes.

- `aaxis-oro task init [KEY]` creates `.oro-ai/task/<KEY>/STATUS.md` and `plan.md` stubs (never overwrites);
  `aaxis-oro task check [KEY]` lists missing evidence (exit 1). KEY defaults to the branch's key. Once the branch has
  committed code, a `plan.md` whose `## Root cause` section is missing or empty (the stub's guidance prose alone counts
  as empty) prints a warning without changing the exit code; features write `n/a - feature`.
- Base branch: the person's choice, never guessed. `aaxis-oro task base <branch>` records it for the current branch
  (`git config branch.<name>.aaxisBase`, shared by worktrees; a bare name means `origin/<name>` when it exists);
  `aaxis-oro task base` prints it (exit 1 with what to run when there is none). `task init` tells the agent to ask.
  Without a record, or when the recorded branch is gone, the branch's changes are unknown, never "none": `task check`
  fails, `task small` says not SMALL, the commit hook warns, the push gate requires a covering review and the Stop
  hook warns.
  A branch whose HEAD another remote branch already holds has nothing to review and pushes without a record.
  Branches already in flight are asked the first time; no `setup sync` needed.
- Plan approval (process rule 2): no hook enforces it and there is no
  verdict file; old `architect-gate.md` files are ignored, and `task gate-diff`/`gate-record` only say they are retired.
- `aaxis-oro task small [KEY]` prints `SMALL` (exit 0) or `not SMALL: <reason>` (exit 1): at most 3 files outside
  `.oro-ai/`, no risk path or added `decorates:`/interceptor/ACL construct.
- `aaxis-oro task design-review --high-risk <list> --findings <n> --adopted <n>` counts one design review (telemetry).
- Big task: a plan with 8 or more tasks (`task.BIG_TASKS`). Before the first code change the agent asks the person, with
  two choices and no default: build with task subagents, or without; the person may choose either at any size. The ticket
  reminder and the `plan.md` stub carry this, so no `setup sync` is needed. `aaxis-oro task build start --mode
  subagents|single --tasks <n>` records the answer in `.oro-ai/task/<KEY>/build.json` (run again to switch mode or reopen
  an ended build; the event carries the last mode and is sent once); for `subagents` it prints the flow
  to follow (`solutions/references/task-subagents.md`). `aaxis-oro task build end --blocked <n>` closes it once, only
  after an approved or skipped review; `task check` reminds. Session start (compaction included) points back to an open build.
- `aaxis-oro task phase <KEY> <name> start|end [--note T]` appends timing events to `.oro-ai/task/<KEY>/timing.jsonl`; `task timing <KEY>` prints per-phase durations and the total (both never fail the caller).
- `review check --staged` (and so the git `pre-commit` hook): `review-ticket-evidence` warns when `STATUS.md` is missing, or production `src/` code changed on the branch
  (vs the recorded base) touches user-visible behaviour
  (`task.is_user_visible`: Twig/JS/TS/SCSS/CSS, `Controller/`, `Resources/views|public|translations`, datagrid/layout/
  routing/api/workflow/action/operation/navigation/system_configuration/email yml; never `Tests/`) with no
  `*.feature`/`*.steps.ts`.
- Supplementary review (`/aaxis-oro:review`; flow, verdict and marker formats, delta mode: `commands/review.md`) writes
  `.oro-ai/task/<KEY>/review.md` (`Verdict: approved|changes-requested|skipped - <reason>`, `Range: <base>..<head>`,
  `Round: <n>`). What blocks and how many rounds: process rule 5. An approved or skipped review covers HEAD when its head is HEAD, or an ancestor (a rebase is
  stale) whose branch-own commits since touch nothing high-risk (`task.review_risk`; the list is in process rule 5) and change at most
  `task.SMALL_DELTA_LINES` (20) production lines (`is_prod`; tests, translations, `.oro-ai/` do not count). Only the branch's own commits are read (`git log
  --first-parent --no-merges`), so merging develop is ignored. Once
  the branch has committed code, `task check` fails without a covering approved/skipped review and
  `review-ticket-push` (git `pre-push` hook) denies the push, from Claude or from a shell.
- `review-ticket-stop` (Stop hook, `atlas/hooks/stop.py`) only warns (never blocks): run `/aaxis-oro:review` or record a
  skipped verdict, under the push-gate condition plus a clean tree (nothing uncommitted or untracked outside
  `.oro-ai/`); a `changes-requested` review asks for the must-fix findings (or, after round 2, for the person) instead. A
  `Verdict: in-progress` marker whose head is HEAD and under 2h old (`task.IN_PROGRESS_TTL`) only warns "review in
  progress since <t>"; it is never approved. It exempts subagents (`agent_id`), only warns under the human-only
  enforcement switch, and any error allows the stop (logged to `~/.claude/atlas-hook.log`).
- UserPromptSubmit injects one reminder per ticket key per session (key from the prompt, else the branch); keys inside
  harness wrappers (`<task-notification>`, `<system-reminder>`, `[SYSTEM NOTIFICATION`) are ignored.
- Escape hatches: `Verdict: skipped - <reason>` with `Range: <base>..<head>` for a trivial change (expires like an approval); the human-only `ORO_ATLAS_ENFORCE=0` downgrades
  the push deny to a warning.

The managed blocks (`process-rules`, `review-rules`, `plan-rules`) update themselves: at session start, in a set-up
project, a block of an older revision (`<!-- rev N -->`) is rewritten in place and the agent is told to commit the file.
Text outside the blocks is never touched, the file is never created or committed, and no block is added. A newer
revision is never reverted (also by `setup sync`). A damaged block (markers missing, repeated, overlapping, or a merge
conflict) is left alone; `setup status` then reports `blocks out of sync`. Off: `AAXIS_ORO_NO_AUTO_RULES=1`, or
`git config aaxis-oro.autoRules false`.

## Principles

- Token efficiency: deterministic work lives in scripts with quiet output (one line per step, documented exit codes,
  `--verbose`/`--json`, detail in `.oro-ai/.../logs`). Skills are short indexes of judgment; mechanics that mirror
  code stay in the README beside that code. Generic Oro documentation stays with the official plugins.
- Never copy: a skill states a decision and its incident, then points at the docs.
- Shell-agnostic (bash/POSIX sh); idempotent commands; no prompts except documented asks.

## Versioning and contributing

Guidance can be scoped to Oro versions (`docs/VERSIONING.md`). Every push to `main` bumps `version` in
`.claude-plugin/plugin.json`; without a bump installed copies never update. The owner pushes `main` directly after
`git pull --rebase`, the unit suites (`python3 -m unittest discover -s <dir>` for `tests/*` and `atlas/tests`) and
`aaxis-oro dev lint` pass. Everyone else opens a PR; CI (`.github/workflows/lint.yml`) is the gate.
