# Parallelism and shared-state flakiness


Scenarios run in parallel across workers; the exact projects, worker counts, holds and fixture-load locking are in
the harness README's "Parallelism model"; read them there rather than assuming. What matters here is
the consequence: three whole classes of failure come from state shared across scenarios — all
look like ordinary assertion failures but are really isolation / timing bugs, so **fixing them
per-feature with sleeps or extra cleanup usually makes them worse.**

## `@serial`: normally not written

`@serial` is strictly limited. It is allowed only when **all** of these hold:

1. the feature under test **IS** the shared global state (e.g. it tests the system-config switch, the web-catalog
   tree or the global queue itself);
2. the parallel-safe options below were tried and failed;
3. a comment on the tag names the mechanism (quote the query or action), never copied from a neighbouring feature.

A feature that merely reads global state, or writes it incidentally (setup, a reindex, a drain, a config toggle
on the way to what it tests), must be **made parallel-safe** instead.

## Browser isolation

**1. Shared sessions and shared tabs.** What scenarios share depends on the browser target:

- **Launched** (`chromium` / `chrome`): the `context` fixture is **per test** — every scenario gets a new
  `BrowserContext` (own cookie jar, storage, pages), even with one worker. But each context is **seeded with one
  per-worker login state** (`storageState`), so the cookie points at **one server session**. Closing the context
  does not undo server-side changes to it: a logout in one scenario leaves every later context of that worker with
  a dead session. Never log out the seeded session. For another user or a logout test, open a separate context with
  an empty state (`page.context().browser().newContext({ ignoreHTTPSErrors: true, storageState: { cookies: [],
  origins: [] } })`; the same call reaches the attached Chrome in CDP mode), log in there, close it.
- **CDP** (attach to a real Chrome, e.g. WSL→host Chrome on `:9222`): the harness pins **one worker**, and all
  scenarios reuse `contexts()[0]` and **one tab** — one cookie jar, shared with the developer's own session. The
  harness resets some page state between scenarios, not the login. Each scenario restores its own state (login,
  dialogs, viewport), also on failure, and establishes the login it needs instead of inheriting it.

  Symptom signatures: authenticated-only navigation leaking onto an anonymous assertion (e.g. the
  customer "My Account" `/customer/*` menu — which carries **no** locale prefix — appearing on an
  anonymous storefront "all links carry the locale prefix" check); or an admin-needing scenario
  suddenly bounced to the login page (→ `waitFor` timeout) because an earlier one ended the session.

  **Impersonation/preview features** (admin "Preview" → storefront via `ImpersonateUserBundle`) log
  an impersonation **frontend** session into the jar. Closing the preview *tab* is not enough — the
  step must also drop that cookie state (a separate context that is closed, or `page.context().clearCookies()`), or the
  impersonated session lingers and renders the authenticated menu on later anonymous storefront steps.

**2. ElasticSearch is eventually consistent — retry every storefront list/search/facet read.**
Storefront list/search/PLP pages read the website ES index. After a reindex (`oro:website-search:reindex`
or a project sync-index action), ES applies the writes only on its **next refresh** — a fixed
`waitForTimeout(2000)` is not enough under parallel load / a cold index. Any step that asserts
product or **facet** presence (or *absence*, e.g. a deleted "ghost" clone) on a storefront page must
**reload / re-request in a retry loop** until the expected state appears (or N attempts fail), the
same way the PDP / storefront-search steps already do. A single-load assertion right after a reindex
is inherently flaky — poll, don't sleep-once.

**3. Cross-feature shared-state race — passes in isolation, fails only in the full parallel run.**
The signature: a scenario is green under `--grep` / one worker / the debug flag's reduced set,
but fails in a full parallel run, and the failure looks like the data simply **isn't there at read
time** — a seeded storefront URL returns **404** (its slug was momentarily detached), an admin grid
shows **zero rows** / a seeded row is missing, or a value the feature created is gone mid-scenario.
This is almost never a selector/ACL/timing bug in the failing feature: while feature A asserts, a
*different* feature B on another worker mutates the same shared state — its `BeforeAll`/`AfterAll`
purge deletes A's rows, its re-seed upserts (delete-then-insert) the exact row A is reading, or its
queue drain runs the web-catalog `DirectUrlProcessor`, which regenerates and briefly detaches the
slug A's URL resolves through. A fixture-load file lock only serializes *loads* — it does not protect
a read in A from a write in B between loads.

**Diagnose:** (1) re-run the feature alone (`--grep "<title>"`, one worker) — if it passes alone but
fails in the full run, it's a parallel race, not a feature bug; (2) open the HTML report trace for the
failing step and read the **actual HTTP response** (a `404` document, or a datagrid XHR with
`totalRecords: 0`) to confirm the data was absent, not mis-located.
**Fix:** make it parallel-safe, roughly in this order:
1. Key-scope + upsert the fixture (worker-scoped natural key, re-loadable without a purge).
2. Make seed/purge idempotent and own-rows-only (never a full-table/global sweep).
3. **Simulate the effect via the DOM/network layer instead of mutating shared DB state.** When the
   thing under test is really "what does the storefront render when X is absent/disabled" and X is a
   global singleton (a fixed-alias content block, a system-config flag with no per-request override),
   don't toggle the real row — intercept the response instead (`page.route()` to strip the marker
   attribute/element the real disabled-state would omit, or `page.addInitScript()` to remove it
   client-side) and assert the same DOM contract the disabled state produces. This reproduces the
   effect other workers would see as "disabled" without ever writing to the shared row. Only worth the
   residual gap (it stops covering the *toggle write path itself* — keep that one write-path
   assertion, if it must exist, in a PHP/functional test instead) when no parallel-safe write exists.
4. Take a **named resource lock** where the harness provides one (e.g. `@lock:<name>` / `@lock-shared:<name>`,
   harness README): only scenarios on that resource wait for each other, the rest stays parallel.

If all of these fail and the feature under test IS the shared state, see "`@serial`" above.

**Fixture teardown.** The harness purges only `@fixture-fresh` specs, which are not used (rules.md 3), so rows
loaded by any other `@fixture-*` tag stay after the run unless the feature removes them. Every feature that loads
fixtures therefore has its own tagged `AfterAll` in its steps file that runs, through the shared console helper in the
test env, `aaxis:test:action load-alice-fixture <Bundle>:<file>.yml --purge-only` (deletes by natural key, from the
same worker; it fails on a class it cannot resolve by key, see rules.md 3).

**Fixtures are feature-exclusive:** no `@fixture-<Bundle>:<file>.yml` is loaded by two features (grep the filename
across every `.feature` file). Besides deleting another feature's rows, a purge leaves the loader's per-worker cache
(`loadedKeys` in `hooks.ts`) believing the set is still loaded, so a later load of the same set on that worker is
skipped. The same applies to repeating one feature in one worker (`--repeat-each`): its rows are not reloaded.
