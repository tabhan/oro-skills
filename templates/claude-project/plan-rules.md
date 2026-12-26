<!-- aaxis-oro:plan-rules:start -->
<!-- rev 2 -->
## Extension design rules

- Before designing: `aaxis-oro atlas binds`; records that apply go under `## Binding records`. Each task says
  "reuses `file:line`" or "new: `<query>` found nothing" (one query per new class; a stale index counts).
- Cite what you got from consulting a source for each extension choice; any one valid source is enough: atlas hit,
  `aaxis-oro:solutions` reference or Oro docs page (review rule 1).
- A requirement becomes a value (env, system config, toggle, data row), not a code branch on a mode, environment or
  client name (`solutions/references/config-driven-design.md`).
- `High-risk items:`, design review, plan approval: Ticket process step 2.
<!-- aaxis-oro:plan-rules:end -->
