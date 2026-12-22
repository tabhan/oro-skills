# The rules


1. **Data fixtures first.** Load new test data with Nelmio **Alice YAML fixtures** via a
   `@fixture-<Bundle>:<file>.yml` feature tag (e.g. `@fixture-AcmeProductBundle:product_filters.yml`);
   the harness loads them in the test env before the feature runs. Prefer setting an entity's
   **native columns/JSON directly in the fixture** over driving runtime side effects — fixtures
   purge cleanly and are deterministic. Fall back to a **test-support action** only when the state
   can't be expressed as stored data (e.g. an Oro **workflow transition log**, which needs real
   transitions to exist; a datagrid export; a reindex through Oro's real delete/duplicate handlers;
   impersonating a user to read its scope).

   The action pattern (replacing one console command per bundle): each bundle drops an action class
   under `Tests/E2e/Action/` implementing a shared `E2eTestActionInterface` (`getName()` /
   `configure(InputDefinition)` / `execute()`), registered as a plain service in
   `Tests/E2e/Resources/config/actions.yml` — **no tag, no `_instanceof`, no per-bundle extension
   wiring**. An extension auto-discovers that one file in every bundle (test env only) and a compiler
   pass tags + indexes the services by `getName()`; a single entry command then runs them by name
   (`bin/console <prefix>:test:action <name> [args] --env=test --no-interaction`). Check the project's
   TestBundle for the exact command prefix and interface FQCN. (Supersedes the older
   `Tests/E2e/Command/*` console-command-per-bundle approach; migrate any such command into an action.)

2. **Always apply a filter when testing a grid.** A shared DB holds many pre-existing rows. Every
   grid scenario must first narrow the grid with a filter — typically a **stable code/SKU prefix the
   fixture owns** — so present/absent assertions are deterministic and the fixture rows are pinned
   to page 1. Never assert on an unfiltered grid.

3. **Data hygiene: test data must not leak.** A test cleans what it created, also on failure (an `After`/`AfterAll`
   hook or test-action teardown, never a last scenario step that a failure skips). This is the one statement of
   that rule. Re-runnability comes from the loader's **natural-key upsert**: on load it deletes the rows matching each
   fixture object's unique key (sku, username, product+localization, …) and re-persists them, so re-running never
   stacks duplicates. Give every fixture entity a **natural/unique key** so both this "purge-before" and the cleanup
   after are scoped to the test's own rows.
   ⚠️ **Do NOT use a "fresh"/truncate purge tag (e.g. `@fixture-fresh`) for fixtures that contain
   real/shared entities (Product, User, Role, Localization, …).** On a shared DB such a tag typically
   runs `DELETE <Entity>` with **no WHERE — a full table truncation** — and because the Playwright
   harness has **no DB isolation/rollback**, it would permanently wipe the entire catalog / all users.
   A truncating tag is only safe for **test-only entities that have no natural key** (autoincrement-id
   only) and whose table you genuinely want emptied. For real entities delete only your own rows by key or id —
   never truncate. The harness also **requires `@serial` with `@fixture-fresh`** and throws on an unpaired one
   (`support/hooks.ts`), so the tag is only available where `@serial` itself is justified (parallelism.md,
   "`@serial`"); it is never a reason to add `@serial`.

4. **Never log out the seeded session; each scenario restores its own state.** Every launched-browser context is
   seeded with one login state per worker, so those scenarios share one **server session**: no scenario signs it out
   (`I logout`, `/user/logout`). A logout test, or acting as another user, uses a **separate context** with its own
   login, closed afterwards. In CDP mode all scenarios share one context and tab, so each restores what it changed
   (login, dialogs, viewport), also on failure. Mechanics: `parallelism.md`, "Browser isolation".

5. **Always close the Change History dialog in any scenario that opens it.** Change History is a
   special Oro **dialog** (the audit popup, opened via an `a[data-url*="/audit/history/"]` link →
   `.ui-dialog`). Assertion steps that read the audit history usually return with the dialog **still
   open**, and in CDP mode (one shared tab, also the one the developer watches) it can linger into
   what follows. So every scenario that opens Change History ends with an **explicit, idempotent close
   step** that closes `.ui-dialog .ui-dialog-titlebar-close`. Applies to any new e2e that opens Change History.

## More rules

6. **Test through the real trigger.** When correctness rides an event plus flush ordering (a listener that
   materializes denormalized data by re-reading a durable log, e.g. on a workflow transition), a test that
   seeds the end state cannot catch the bug and stays falsely green. Write at least one scenario that
   drives the REAL transition or action end to end, red before the fix and green after; unit tests on
   complete inputs are necessary but not sufficient.
7. **Empty by construction.** A "zero results" assertion must be true regardless of the rest of the data: first
   narrow to the fixture's own rows with a keyword they own, then apply a facet or filter value those rows
   provably do not carry. Ask "would this still pass with ten thousand more rows?". The inverse holds too:
   assert that the fixture's rows came back, never a bare total.
8. **No ambient data.** A feature runs on a freshly installed environment plus its own fixtures. If it needs
   data its own fixture or action does not create, that is a defect in the feature, never to be fixed by
   restoring a data dump or reinstalling dev.
9. **Scoped operations only.** No unscoped `DELETE`, no full-catalog reindex, no whole cache-pool clear to reach a
   known state: they hit every concurrent worker. Reindex and purge by explicit id or natural key. An unscoped
   operation is no reason to tag `@serial` (parallelism.md, "`@serial`").
10. **One console helper.** Steps never hard-code `--env=...`; every console or Oro command goes through the
    single shared harness helper that picks the env and clears config caches when it writes global config.
11. **Wide admin grids.** Pin the headless viewport at 1920 wide: at 1280 a wide grid collapses responsively
    and hides its `<thead>`. When a grid is wider than the viewport, Oro's sticky-header plugin moves the live
    header into a separate sticky table and leaves a hidden, handler-less clone, so `table.grid thead ...`
    selectors hit the clone. Select rows with the row-checkbox hook, and exercise a mass action through
    its endpoint rather than the header UI when the header is unreachable.
12. **Test first, from the spec.** Write each scenario from the ticket or spec acceptance criteria, tagged
    `@spec:<ID>:AC-n` (`spec` skill), never from the implementation. Watch it fail for the right reason (red first),
    then implement until green; never write the e2e last. The final green run is made by an agent that did not write
    the scenario. Mandatory for user-visible behaviour, optional for pure backend work (process rule 3).
