<!-- aaxis-oro:plan-rules:start -->
## Extension design rules

- Designing or implementing an Oro extension (event, DI tag, service override, datagrid, workflow/operation, MQ,
  config, layout, JS) means consulting `aaxis-oro:solutions` and the Oro docs first, and citing both in the plan.
- Core logic + configuration: a client requirement becomes a value (env parameter, system config, feature toggle, data
  row), not a code branch on a mode, environment or client name; mind the limits (`solutions/references/config-driven-design.md`).
- Every plan carries a line `High-risk items: none` or the list. The person approves the plan before Execute when the
  change is not SMALL (`aaxis-oro task small`) or the list is not `none`; when the list is not `none`, `aaxis-oro:design-reviewer` reviews it once first and its findings go to the person with the plan
  (Ticket process step 2).
<!-- aaxis-oro:plan-rules:end -->
