# Process and review rules: rationale

The synced `CLAUDE_project.md` blocks ("Ticket process", "Review rules") keep each rule to a checkable line. This file
holds the why and the detail; open it when a rule is disputed or a reviewer needs the reasoning.

## Ticket process

- **Fast paths.** A command's fast path may skip extra documents, phase lists and their approvals; it never skips the
  numbered steps: the push and Stop hooks read their evidence (`task check`, `review.md`), and the plan approval is the
  person's.
- **Step 2, design review.** A wrong design costs most on high-risk items, so only those get one fresh-context review.
  It advises the person who approves the plan instead of blocking, and is not repeated unless they ask. It is counted
  (`task design-review`) and removed if after about 10 reviews findings are basically never adopted.
- **Step 5, review.** `git push` and `aaxis-oro task check` fail until an approved (or skipped) verdict covers HEAD;
  the Stop hook only warns. High-risk content expires a verdict at any size because a few lines there (ACL, a migration,
  a dependency) can break security or data. Only functional, security and data problems block, and a second
  `changes-requested` round goes to the person, so review does not loop on taste.
- **Step 6, root cause before fix.** Stated in full in the block; nothing is added here. Layers:
  code / test / data / environment / config / upstream.
- **Step 7.** Standard deploy steps (cache clear/warmup, `oro:migration:load`, `oro:migration:data:load`, assets
  build, cron/consumers) are never listed; only the reviewers' Deploy notes are.

## Review rules: the failure each prevents

1. Cited extension points: prevents reinventing an OOTB hook.
2. Interceptor instead of `decorates:` / class swap: prevents container TypeErrors where a consumer typehints the
   concrete class.
3. `entity_extend.yml` for standard-entity schema, index, unique or repository changes: prevents drifting duplicates of
   what the Aaxis mechanism already does.
4. `entity_configs.yml` plus an `AbstractSetEntityConfigs` fixture with a version bump: prevents config that never
   reaches existing databases.
5. No project namespace under `src/Aaxis/`: prevents Aaxis bundles that cannot be reused in other projects.
6. Nothing under `AppBundle/`: prevents leaking spike code.
7. File I/O through the Oro/Gaufrette file manager: prevents breakage on shared or remote storage.
