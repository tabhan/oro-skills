# A big task: one builder subagent per planned task

Followed after `aaxis-oro task build start --mode subagents`: the person chose it. One branch, one writer at a time.
The main session prepares, dispatches and asks; it writes no code.

1. **Settle the person's part first**, in the main session: open questions, the base branch, the design review and the
   plan approval (Ticket process steps 1 and 2). A builder cannot ask.
2. **Write the briefs** in `.oro-ai/task/<KEY>/`. Point at `file:line`; never copy code.
   - `overview.md`: the goal, the path of `plan.md`, the task order, what one task hands to another, the decisions made.
   - `task-<n>.md`: goal, acceptance, files with line numbers, the extension point and what to reuse (atlas hits,
     `aaxis-oro:solutions` references), what not to touch, the rule documents to read, the exact checks for this task
     only, each with its expected result: pass, or red until `T<m>` when the plan says so (an e2e scenario written
     first); the brief of `T<m>` then lists that check as pass. A red PHPUnit test stays in one task with its fix: the
     pre-commit hook runs PHPUnit. Write it just before its dispatch: earlier tasks move lines.
   - `progress.md`: starts empty; the builders append to it.

   They are disposable. `plan.md` wins over a brief and is the only place with task status: `[ ]`, `[~]` being built,
   `[!]` blocked, `[x]` accepted. Only the main session sets `[~]` and `[x]`.
3. **Dispatch** `aaxis-oro:task-builder` with the project root and the path of one brief, in dependency order: set the
   task to `[~] from <HEAD sha>` in `plan.md`, wait for the builder and touch no file meanwhile. Never two at once.
4. **`done` is a claim; check it by command** before anything else: `git log <that sha>..HEAD` shows the task's commit,
   `git status --porcelain` shows nothing outside `.oro-ai/`, `aaxis-oro review check --range <that sha>..HEAD` passes,
   and the brief's check commands give their expected result when you run them yourself (red for the reason the brief
   names, not another). All good: set `[x]`, then the next task. Anything else: send it back with the output; a new
   builder is also told what the tree holds. **`blocked`:** ask the person, write the answer in `plan.md`, refresh the
   brief, set `[~]` again (keep the sha) and dispatch the same task, told that the tree holds unfinished work of this
   task, to be read and continued, not discarded. No other task starts in between. Keep count of the blocked returns.
5. **After the last task:** `aaxis-oro task check` and `aaxis-oro review check`, then `/aaxis-oro:review` once for the
   whole branch, from the main session. Reviewers get the diff and the code, never the briefs or `progress.md`. Findings
   to fix become one new task with its own brief and builder (not the review's `--fix` waves), then the delta review.
6. **Approved or skipped:** `aaxis-oro task build end --blocked <n>`.

## Resuming (compaction, crash, new session)

1. Look for a live builder first (your running agents; another open session of this ticket: ask the person). One is
   running: wait for it, dispatch nothing.
2. None is running: read `plan.md`, `progress.md`, `git status` and `git log`. A `[~]` task whose commit exists is
   checked as in step 4. A `[!]` task gets the person's answer first, if `plan.md` does not hold it yet. Then it, or any
   other `[~]` task, goes to a new builder, told that the tree holds unfinished work of this task, to be read and
   continued, not discarded.
3. Rewrite any brief that is missing, then continue at step 3 of the flow.
