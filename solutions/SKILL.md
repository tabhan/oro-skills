---
name: solutions
description: >-
  Task-indexed OroCommerce solution knowledge, supplementing Oro's docs. Consult BEFORE designing, implementing or
  reviewing: dialog/drawer or content-widget forms; overriding a core service method (aspect interceptor vs
  `decorates:`); standard-entity schema/index/unique/repository changes (`entity_extend.yml`); entity config on
  existing DBs (`entity_configs.yml`); enum fields; datagrids and report grids; migrations, jsonb, workflow data;
  storefront localization; PHPUnit stubs; cache invalidation, aliases, dev loop; asset busting; cron config fields;
  external providers; Aaxis bundles (src/Aaxis); spikes and POC code; core logic + configuration driven design
  (modes, environments, per-client variants as values, not code branches).
---

# solutions

Pick the task, open the reference, then check Oro's docs for mechanics the reference does not cover. Cite in
the plan the source of each extension-point choice; any one of an atlas hit, a reference here or an Oro doc page is
enough. Run `aaxis-oro atlas ...` first for "which hook exists".

| Task | Reference (in `references/`) |
|---|---|
| Dialog/drawer form, content-widget form, AJAX submit | `dialog-forms/flow.md`, then `controller.md`, `form-handler.md`, `layout.md`, `form-template.md`, `javascript-trigger.md`, `pitfalls.md` |
| Override or wrap a core service method; decorator vs interceptor; repository swap | `override-core-service.md`, `dev-loop/service-overrides.md` |
| Change a standard entity's schema, index, unique, repository | `entities/entity-extend-indexes.md`, `aaxis/rules.md` |
| Entity config (dataaudit, form, importexport) on existing entity/field | `entity-config.md` |
| Enum options, serialized enum field storage/filter/grid | `entities/extend-entities.md` |
| Datagrid or report grid (cache, `apply_callback`, GROUP BY, toolbar) | `datagrid.md` |
| Migration, jsonb column, workflow item data | `jsonb-and-workflow-data.md` |
| Storefront localized values | `storefront-localization.md` |
| PHPUnit for entities, what unit tests are for | `phpunit.md` |
| Trace runtime behaviour with logger levels | `runtime-debugging.md` |
| Cache clear, aliases (`c`, `cc`, `ccw`), services.yml policy, cron config groups | `dev-loop/README.md` (aliases, cache-invalidation, system-config-groups) |
| Assets rebuilt but browser serves old/blocked JS | `asset-cache-busting.md` |
| File access, external providers, Aaxis independence, Oro precedent | `design-rules.md` |
| A requirement adds a mode, environment, variant, website or domain layout; env/client checks in code; per-variant copies | `config-driven-design.md` |
| Situation -> lever -> forbidden move table (CI, import, Backbone, workflow, DQL) | `decision-tables.md` |
| Need an Aaxis bundle? (need -> bundle) | `aaxis/catalogue.md`, rules in `aaxis/rules.md` |
| Spike, experiment, one-off | `poc-appbundle.md` |
| Why a Ticket process or Review rule exists (root-cause detail, failure each rule prevents) | `process-rules-rationale.md` |
| Build a big task (8+ planned tasks) with one builder subagent per task | `task-subagents.md` |

## Oro docs pointers

Mechanics the references skip (entities, ACL, API, MQ, bundles, layouts) live in Oro's official documentation and
the oroinc/ai-dev-platform plugin references. Open them for the API; use this skill for the project decisions.

## Aaxis bundles (`src/Aaxis/Bundle`)

Before custom code, check `aaxis/catalogue.md`, then `ls src/Aaxis/Bundle`. If the needed bundle is missing: name the
bundle and the task that needs it, say "install Aaxis <X> manually; contact hantab@aaxis.io", state the fallback and
its risk, and stop on that need until the user confirms. Never reimplement it silently.

## Rules that apply everywhere

Stated once, in the references from the table: service overrides (`override-core-service.md`), entity config and
mapping (`aaxis/rules.md`), Aaxis independence and the POC `AppBundle` rule (`aaxis/rules.md`, `poc-appbundle.md`),
the process and review rule rationale (`process-rules-rationale.md`). Never edit `vendor/`.
