# Debugging: async audit and message queue


Oro **Data Audit is asynchronous** — a mutation enqueues an audit message that a consumer must
process before the audit row exists and the **Change History** grid shows it. The broker is
**env-specific**: the `test` env typically uses the **DBAL** transport (`message_queue_transport_dsn: 'dbal:'`
→ the `oro_message_queue` table), while the `prod` env (the one FPM serves the browser from) usually
uses **RabbitMQ** (`ORO_MQ_DSN=amqp://…`). So a **browser-driven** save enqueues on RabbitMQ, not
the DBAL table — drain the broker the mutation actually used before asserting.

⚠️ **Poison audit messages on a shared dev broker.** In dev **no consumer runs**, so the prod
RabbitMQ queue (`oro.default`) accumulates a backlog. Worse, it fills with **poison messages**: an
audit for a `LocalizedFallbackValue` whose `Localization` an earlier feature created then **deleted**.
Processing it walks `ChangeSetToAuditFieldsConverter → EntityNameProvider →
LocalizedFallbackValueNameProvider->getName() → Localization->getName()` on a missing entity →
`EntityNotFoundException` → **the consumer crashes**. A harness consume step that swallows the error
silently dies before reaching the scenario's own fresh audit message → the audit row never appears →
the Change History grid stays empty.

**Symptom signature:** the step times out on `locator.waitFor` for `.ui-dialog .grid-container` to
be **visible** (the grid mounts but stays *hidden* because it has **zero rows**) — NOT the step's own
"grid does not contain X" assertion. An empty/hidden audit grid means *no audit was recorded*, which
is an **async/broker** problem, not a selector, ACL, or `dataaudit.auditable` config problem. Confirm
the field/entity are auditable in the live `oro_entity_config[_field]` before suspecting config; if
they are, look at the queue.

**What the harness does by itself:** each feature's `AfterAll` runs `drainProdQueue`, which waits (bounded) until
the prod queue is idle. Only when messages are pending with no consumer attached does it run a short consume pass and
look for `EntityNotFoundException` in the output. On that poison it calls `purgeProdQueue()`, which empties the whole
queue, and the feature does **not** fail (`support/hooks.ts`, `support/steps/console.steps.ts`; read them for the
current timings). That full purge is existing harness behaviour, not a pattern to copy: no test, step or agent purges
a queue (rules.md 3). If a backlog or poison still blocks a run, report it to the person.
