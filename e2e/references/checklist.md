# Authoring checklist

Rule numbers are `rules.md`; conventions are `conventions.md`.

- [ ] Scenarios come from ticket/spec ACs (`@spec:<ID>:AC-n`), seen red first; the final green run is by an agent that did not write them (rule 12).
- [ ] Data: Alice fixtures, runtime-only state via a `Tests/E2e/Action/` action (rule 1); natural keys; fixtures feature-exclusive and purged by the feature's own `AfterAll`; only own rows deleted, by key or id, also on failure; no `@fixture-fresh` (rule 3; parallelism.md, "Fixture teardown").
- [ ] Grid scenarios filter first and verify the actual rows, present and excluded (rules 2, 7).
- [ ] The seeded session is never logged out; other users and logout tests use a separate context; any Change History dialog opened is closed (rules 4, 5).
- [ ] Real transition scenario for event/flush behaviour; no ambient data; no global clear/reindex (rules 6, 8, 9); console via the shared helper (rule 10); wide grids per rule 11.
- [ ] Audit/Change History assertions account for the async broker (RabbitMQ for browser saves, DBAL for test-env actions; `debugging-audit-mq.md` for the `AfterAll` drain-and-poison contract); a timeout on a hidden empty grid means no audit was recorded, not a selector bug.
- [ ] CDP mode (one shared context and tab): each scenario restores login, dialogs and viewport; impersonation/preview steps drop the session, not just close the tab (`parallelism.md`).
- [ ] Storefront list/search/facet assertions after a reindex retry/reload until the expected state appears (ES is eventually consistent); no single load plus fixed sleep.
- [ ] No `@serial`, unless the feature under test IS the shared global state, the parallel-safe options failed and a comment names the mechanism (`parallelism.md`). Passes alone, fails in the full run: cross-feature race, fix the sharing, no sleeps.
- [ ] Related e2e green in a non-debug run; which features are related and when the full suite runs: conventions.md, "Iterate with the debug flag".
- [ ] Locators, env ids, wait ceilings (`@e2e/timeouts` consts) and `var/cache/test` clearing per conventions.md.
- [ ] Files are read and written only through the harness/Gaufrette storage, never by host path (solutions skill, design-rules.md).
