<!-- aaxis-oro:plan-rules:start -->
<!-- rev 1 -->
## Extension design rules

- Designing or implementing an Oro extension (event, DI tag, service override, datagrid, workflow/operation, MQ,
  config, layout, JS) means consulting a source first and citing it in the plan. Any one valid source is enough per
  choice: an atlas hit, an `aaxis-oro:solutions` reference or an Oro docs page (review rule 1).
- Core logic + configuration: a client requirement becomes a value (env parameter, system config, feature toggle, data
  row), not a code branch on a mode, environment or client name; mind the limits (`solutions/references/config-driven-design.md`).
- `High-risk items:`, the design review and the person's plan approval: Ticket process step 2.
<!-- aaxis-oro:plan-rules:end -->
