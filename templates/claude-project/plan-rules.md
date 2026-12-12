<!-- aaxis-oro:plan-rules:start -->
## Extension design rules

- Designing or implementing an Oro extension (event, DI tag, service override, datagrid, workflow/operation, MQ,
  config, layout, JS) means consulting `aaxis-oro:solutions` and the Oro docs first, and citing both in the plan.
- Core logic + configuration: a client requirement becomes a value (env parameter, system config, feature toggle, data
  row), not a code branch on a mode, environment or client name; mind the limits (`solutions/references/config-driven-design.md`).
- After the plan is written and before Execute, run `aaxis-oro:architect-gate` on it and save its verdict to
  `.oro-ai/task/<TICKET>/architect-gate.md`. REJECT blocks Execute until the plan is fixed and the gate passes. A SMALL change (`aaxis-oro task small`) needs no gate.
<!-- aaxis-oro:plan-rules:end -->
