<!-- aaxis-oro:process-rules:start -->
<!-- rev 1 -->
## Ticket process

Required for every ticket. These steps override any command's or workflow's "fast path": a fast path may skip extra
documents, phase lists and their approvals, never the steps below (the plan approval of step 2, where it applies, included). Rationale and detail: `aaxis-oro:solutions`
`process-rules-rationale.md`.

1. `aaxis-oro task init <TICKET>` creates `.oro-ai/task/<TICKET>/` (`STATUS.md`, `plan.md`); keep `STATUS.md` current.
   When it says no base branch is recorded, ask the person which branch this one was cut from (the suggestion is not an
   answer), then `aaxis-oro task base <branch>`; asked once per branch.
2. `plan.md` records each extension-point choice (event, DI tag, service override, datagrid, workflow/operation, MQ,
   config, layout, JS) with its source (Extension design rules) and always carries `High-risk items: none` or the list:
   new module or table, migration, permissions/security, workflow, core service or route override, new dependency
   (configuration alone is not high-risk). If not `none`, dispatch `aaxis-oro:design-reviewer` once; it advises and gives
   no verdict. When the change is not SMALL (`aaxis-oro
   task small` decides; before any code, judge the planned files by the same limits) or `High-risk items:` is not `none`,
   show the person the plan, with any findings, and wait for their approval before implementing. A later big
   plan change is re-reviewed only if they ask. After they decide, record a review with `aaxis-oro task design-review
   --high-risk <list> --findings <n> --adopted <n>` (list: `data-model`, `migration`, `security`, `workflow`,
   `core-override`, `dependency`).
3. Test-first Playwright-BDD e2e (`aaxis-oro:e2e`) for user-visible behaviour (UI, routes, API responses, emails,
   workflow/checkout, Twig/JS/SCSS, datagrids, shown translations): scenario written and seen red before the fix.
   Optional for pure backend refactors, DI/config wiring, internal services. Behat is deprecated; a unit test
   supplements, never replaces, a required e2e scenario.
4. Before commit: `aaxis-oro task check` and `aaxis-oro review check`. The commit hook warns on missing `STATUS.md` or
   e2e.
5. Before push: `/aaxis-oro:review` (official `orocommerce-review` pack plus the Aaxis lenses) writes
   `.oro-ai/task/<TICKET>/review.md` (`Verdict:`, `Range: <base>..<head>`); the `git push` hook and `aaxis-oro task
   check` fail until an approved verdict covers HEAD. It keeps covering HEAD while the branch's own commits since change
   at most 20 production lines and nothing high-risk (migrations, permissions/ACL/security, workflows, interceptors,
   `composer.json`/`composer.lock`, risk constructs); merges, tests, translations, `.oro-ai/` do not
   count. Otherwise a single-reviewer delta review of `<reviewed head>..HEAD`. Only functional, security and data
   problems block; after two rounds without approval, stop and ask. The Stop hook warns (never blocks) once the code is
   committed and the tree is clean, until reviewed or findings are fixed and re-reviewed. A trivial change records
   `Verdict: skipped - <reason>` with its `Range:`; it expires the same way.
6. Root cause before fix, for every problem (bug, CI/test failure, review finding, data issue): state the root cause
   with evidence (file:line, log, reproduction) and its layer (code / test / data / environment / config / upstream)
   before proposing a fix, and change that layer. A change that only hides the symptom (skip, suppress, catch-all,
   retry, loosened assertion, mocked-away dependency, special-cased data) is a workaround: label it and get the user's
   approval; "out of scope" never justifies it: say so and let the user decide. A delegated diagnosis returns the layer
   and a root-cause fix. After three failed fix attempts for the same problem, stop and report what failed, what was
   tried and the current hypothesis. Never weaken, skip or delete a test to make a run pass; if it is wrong, say why in
   `plan.md` and get approval. `plan.md` records the root cause under `## Root cause` (`n/a - feature` when no defect).
7. When reporting work, list deploy actions only when `review.md` has Deploy notes, never the standard steps.
<!-- aaxis-oro:process-rules:end -->
