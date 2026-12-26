<!-- aaxis-oro:review-rules:start -->
<!-- rev 2 -->
## Review rules

Check every plan and diff; each is checkable from its text (why: `aaxis-oro:solutions` `process-rules-rationale.md`).
Also name `contradicts <ID>` (`atlas binds`) and `rebuilds <file:line>`.

1. An uncited extension-point choice is a finding: cite an `aaxis-oro atlas` hit (`file:line`), an `aaxis-oro:solutions`
   reference or an Oro docs page (`aaxis-oro review check --plan`).
2. Override an Oro core service method with a stateless `aaxis_aspect.interceptor`; `decorates:` or a class swap only
   when `aaxis-oro atlas unsafe <Class>` lists no concrete-class consumer.
3. Schema, index, unique-constraint or repository changes on a standard Oro entity go in
   `Resources/config/aaxis/entity_extend.yml`, not a hand-written migration or ORM override.
4. Entity config changes go in `entity_configs.yml`, applied by an `AbstractSetEntityConfigs` fixture with a version
   bump, never a bare `config`/migration edit.
5. Code under `src/Aaxis/` does not `use` the project's own namespace.
6. Nothing under an `AppBundle/` path is committed or referenced.
7. File I/O goes through the Oro/Gaufrette file manager, never raw paths, `file_put_contents` or
   `%kernel.project_dir%`.

`aaxis-oro review check` verifies rules 2, 5, 6 and 7 mechanically; the others need judgment.
<!-- aaxis-oro:review-rules:end -->
