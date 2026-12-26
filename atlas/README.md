# atlas

Python 3 (stdlib only) generator and query CLI for an index of Oro extension points.

## Build

```bash
aaxis-oro atlas build --project /path/to/oro-project            # all categories
aaxis-oro atlas build --project /path/to/oro-project --only events,tags
```

Reads `vendor/oro*`, `vendor/oroinc`, the vendored Aaxis packages, `node_modules/@oroinc` and `src/`, plus
`php bin/console debug:container` / `debug:event-dispatcher` (`--env=prod`, JSON, cached once per
build in `.oro-ai/atlas/raw/`). Output goes to `<project>/.oro-ai/atlas/`: one `<category>.jsonl` shard per
extractor and `index.json` (composer.lock sha256, oro/platform version, timestamp, counts).
The directory carries its own `.gitignore` (`*`). An index left at the older `.claude/atlas/` or `var/atlas/` is
migrated automatically: the SessionStart hook (`hooks/sessionstart_migrate.py`, also `aaxis-oro atlas migrate`) rebuilds
into `.oro-ai/atlas/` in the background (about a minute on a large project), then deletes the old directory, rewrites
old index paths in `.claude/settings.local.json` hook commands, and creates `.oro-ai/.gitignore` (`*`, `!.gitignore`,
`!config.json`) when missing and `.oro-ai/` has no tracked content. A failed build keeps the old index and retries next session.
Test directories (`**/Tests/**`) are not part of the staleness hash.

## Staying fresh (no daemon, no token cost)
- Staleness is per shard: a shard is STALE only when an input it ingests changed (composer.lock/vendor
  state, the src files of its kind, the compiled container cache, or the extractor code).
  `aaxis-oro atlas status` lists each shard and exits 0 (fresh), 2 (STALE/MISSING) or non-zero when no index exists;
  `--quiet` prints nothing.
- `aaxis-oro atlas build --incremental` rebuilds only stale/missing shards (full build stays the default);
  vendor scans are memoised in `cache/`, so one edited file refreshes in ~2-3s.
- Index states. **Fresh**: silent. **Stale-usable** (only src/config/cache/notes/extractor inputs moved): edits proceed
  with one "may be stale" notice per session, queries answer from the old index plus one `STALE: ...` stderr line, and
  Stop/SessionStart start ONE detached low-priority `atlas build --incremental --background` (not while `.lock` is held
  or the last kick is alive or under 60 s old; `ORO_ATLAS_AUTO_REBUILD=0` disables). It builds in `<index>.staging`, then
  publishes it as `<index>/gen/<id>` and flips the `<index>/current` symlink atomically (queries resolve it once, so
  they see one complete generation; the previous one is kept, older ones removed). Failure keeps the old index,
  records `.rebuild-failed.json` and retries at the next trigger with a warning. **Unusable** (`index.json` missing or
  unreadable, `schema_version` mismatch, `composer.lock`/vendor changed) denies extension-file edits
  (`atlas-index-fresh`). `--no-rebuild` is a deprecated no-op.
- `aaxis-oro atlas setup` builds once and removes the background git hooks (post-checkout/post-merge/post-rewrite) that
  earlier versions installed; foreign hooks are left alone.

## Setup (once per project)

```bash
aaxis-oro atlas setup /path/to/oro-project             # legacy cleanup, build index
aaxis-oro atlas setup /path/to/oro-project --no-build  # without the build
```

The hooks come from the plugin (`hooks/hooks.json`). Setup removes aaxis-oro atlas entries left in
`<project>/.claude/settings.local.json` by older versions (they would fire twice), then runs `aaxis-oro atlas build`.

## Hooks

- `userpromptsubmit.py`: on a ticket prompt or branch of a set-up project, names the ticket process once. It no longer
  nudges to query the atlas (no nudged session ever did).
- `subagentstart.py`: injects a one-line "query atlas before reading vendor/ or adding a class" instruction into
  every subagent of an indexed Oro project (Claude Code delivers `additionalContext` from
  `SubagentStart` to the subagent). Silent without an index; never blocks.
- `pretooluse_edit.py` / `posttooluse_bash.py`: deny unsafe `decorates:` and add context at edit time.
- `pretooluse_bash.py`: denies skipping the git review hooks; asks before a `git merge` of anything but the branch's recorded base.
- `sessionstart.py`: the single registered SessionStart hook (matcher `startup|resume|compact`). It runs
  `sessionstart_legacy`, `_migrate`, `_version` only for `startup`/`resume` and `_atlas`, `_notes` for all three, joins their
  outputs and swallows failures; the step modules stay separately runnable.
- `sessionstart_notes.py`: injects the always-tier notes (one line each, cap 40), a one-line build command when notes
  exist but the shard is missing (never auto-builds), and `run /aaxis-oro:notes-migrate` while project auto-memory
  files without `scope: global` remain.
- `pretooluse_notes.py` (Read|Edit|Write): titles of anchored notes covering the file (max 5, once per file per session).
- `pretooluse_memory.py` (Write|Edit): in an Oro project, denies writes to the project's own auto-memory dir
  (`~/.claude/projects/<slugified path>/memory/`) unless the content has `scope: global`; project knowledge goes to
  `.oro-ai/notes/`. All three swallow errors and stay silent when unsure.
- `/aaxis-oro:notes-migrate` (`commands/`) + `aaxis-oro memory inventory|apply --plan F`: classify, confirm, write
  notes, back up and delete migrated memories, rewrite `MEMORY.md`, rebuild the notes shard. Idempotent.

### Enforcement

- `sessionstart_atlas.py` (startup|resume|compact): Oro projects only; injects one status line, and for a stale
  or missing index `atlas index stale (<reason>); rebuild: <exact command>` without building. `posttooluse_bash.py`
  prints the same hint after `composer install|update|require|remove`.
- The query mark is written by the CLI itself (`atlas/journal.py`), so every spelling of the command and an empty
  answer count. It is keyed by `CLAUDE_CODE_SESSION_ID`, so subagents share the parent's; when `~/.claude` is not
  writable it lands in `.oro-ai/atlas/`, and without a session id that project mark counts for 12h.
- `pretooluse_edit.py` denies edits to extension files when no atlas query ran this session, or when the index is
  missing or really out of date (composer.lock, vendor or index-format change; the deny names the exact rebuild
  command). Staleness caused only by project src/config edits, container cache, notes or extractor code never
  denies: one line per session, `atlas index behind your src edits (...); rebuild when convenient: <cmd>`.
  Each deny is gated by `aaxis-oro version applies --check <id>` (`hooks/checks.yml`): out of range skips, unknown Oro version
  downgrades to warn. Hook errors are swallowed; nothing blocks on a broken hook.
- Extension files (the only ones enforced): `services*.yml`, `services/*.yml`, `entity_extend.yml`, `datagrids.yml`,
  `workflows.yml` and `workflows/*.yml`, `actions.yml`/`operations.yml`, `system_configuration.yml`, `jsmodules.yml`,
  `message_queue.yml`, `oro/app.yml`, layout update ymls under `Resources/views/layouts/`, and PHP classes named
  `*Listener|*Subscriber|*Interceptor|*Decorator|*Extension` (not under `Tests/` or `Twig/`). Routing, validation,
  translations, `search.yml`, entities and templates are not. Classes that are only tag-registered under another
  name are not detected (the atlas query-first habit covers them).
- Escape hatch: `ORO_ATLAS_ENFORCE=0` in the process environment (the human's shell, before `claude`) turns every
  deny into a warning, logs `bypass` to `~/.claude/atlas-hook.log` and makes `stop.py` print a reminder.
  `pretooluse_bash.py` and the edit hook deny any attempt by Claude to set it (commands, settings*.json/rc/.env files),
  including quote-split or concatenated spellings when a settings/rc/.env file is involved. Residual risk: a script
  that builds the name from encoded data, or a human-run command, is not caught; the hatch stays a trust boundary.

## Query

```bash
aaxis-oro atlas [--project ROOT] <event|tag|service|unsafe|grid|layout|workflow|operation|mq|config|entity|js|code|search> <query> [--limit N]
aaxis-oro atlas status
aaxis-oro atlas [--project ROOT] <command> <query> --json   # {"query", "results": [{shard, total, hits}]}
aaxis-oro atlas status --json                               # {"index", "stale", "not_built"}
```

`code` holds the project's own code: every PHP class and JS/TS component under `src/` (tests and migrations excluded)
with the first line of its doc comment. An index built before 0.38 gets it from the background reindex.

`aaxis-oro atlas binds [module]` needs no index: it reads the sources and prints every binding record as
`<ID> | <status> | <one-line decision> | <path>` (accepted and open only; a project without records prints one line).
Sources: `ADR-n` files under `docs/adr`, `docs/adrs`, `doc/adr`, `docs/architecture/decisions` (no status line counts as
accepted); project coding rules: the Review rules (`REVIEW-n`), and sections headed "rules" or "conventions" of `CLAUDE_project.md`
and `CLAUDE.md`, `.claude/rules/*.md` (`RULE-<first words>`, stable when rules are added; IDs never hold spaces); decision notes and `surface: always` gotchas (ID = slug; frontmatter `status: open`
or `superseded` is honoured); with a module, the `BR-n` lines of its specs and bundle documents (`<file>/BR-n`).

`aaxis-oro atlas check-doc <file>` checks a design or plan: it has a `## Binding records` section (record IDs, one line
each, or `read <N>, none applies`), every record ID it cites is one `binds` lists (accepted, standing or open; never proposed, rejected or superseded),
and every cited `file:line` exists. Records are read from unindented bullets and table rows of the section.
Exit 1 with one line per fault. `aaxis-oro task check` runs it on a ticket's `plan.md`; a plan written before the section
existed only gets a warning.

With `--json`, the STALE line goes to stderr so stdout stays parseable. `aaxis-oro atlas status` exits
non-zero when no project/index is found; prompts use that to gate the citation rule.

Run from anywhere inside the project, or pass `--project`. A `STALE` line is printed when
composer.lock differs from the one the index was built from.

## Review checks and the git hooks

`aaxis-oro review check [--staged|--range A..B|--files F...] [--plan FILE]` runs the deterministic review checks and
prints one line per finding plus a summary line (full detail in `.oro-ai/review/logs/`, `--json`, `--verbose`).
Exit: 0 pass (warnings allowed), 1 deny finding, 3 diff unreadable, 64 usage. Checks (ids in `hooks/checks.yml`,
gated by `oro:` range and severity):

- `decorates-unsafe-target` (deny): added `decorates:` / `decorates="..."` / `#[AsDecorator]` on an `unsafe` target.
- `review-atlas-citations` (deny, with `--plan`): every `atlas <sub> <term>` cited in the file has a hit and a cited
  `file:line` exists; skipped with a note when there is no index.
- `review-no-appbundle` (deny): no `AppBundle/` path in the diff, added lines or commit messages.
- `review-no-project-namespace` (deny): no `use <ProjectNamespace>\` under `src/Aaxis/`; the namespace comes from
  `project_namespace` in `.oro-ai/local-env/env.yml`, skipped with a note when unset.
- `review-direct-io` (warn): `fopen`/`file_put_contents`/`unlink` on non-temp paths or `%kernel.project_dir%` in
  touched `src/` (tests excluded).
- `review-test-weakening` (warn): in test files (`*/Tests/*`, `*Test.php`, `*.feature`, `*.steps.ts`, `*.spec.ts`), added
  skip/disable markers (`markTestSkipped`, `test.skip`, `.only(`, `@skip`/`@wip`/`@ignore`, ...) and removed assertion
  lines not matched by at least as many added ones; points to the Root cause rule. Never denies.

The project's git hooks run these checks (installed by `aaxis-oro setup sync` or `setup hooks`; see the top-level
README "Git review hooks"). `aaxis-oro atlas precommit` stays for hooks that already call it; remove that call once the
review hooks are installed, or the checks run twice. Without a built index the index-dependent checks pass.

## Install

Installed as part of the aaxis-oro plugin (see the top-level README). The plugin's `bin/` puts `aaxis-oro` (and so
`aaxis-oro atlas ...`) on the Bash tool PATH; `install.sh` also links it into
`~/.local/bin` (override with `ORO_ATLAS_BIN_DIR`) for normal shells.

## Notes

`.oro-ai/notes/*.md` project notes are indexed too (`aaxis-oro atlas notes`, anchored notes shown under query hits); format and hook API in [NOTES.md](NOTES.md).

## Tests

```bash
cd atlas && python3 -m unittest discover -s tests
```

Extractors live in `atlas/extractors/<category>.py`, one module each.
