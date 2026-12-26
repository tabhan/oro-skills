"""`aaxis-oro task`: per-ticket process evidence under `.oro-ai/task/<KEY>/`, shared by the CLI, `review check` and hooks.

Only setup projects (`.oro-ai/config.json` present) are in scope; everything else is a no-op.
Mechanics and the escape hatch: README "Ticket process".
"""
import argparse
import os
import re
import subprocess
import sys

KEY = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]+-\d+)(?![0-9])")
WORDS = r"(approved|pass(?:ed)?|rejected?|fail(?:ed)?|changes[- ]requested|skipped|in[- ]progress)"
# A `Verdict: <word>` line anywhere, or the verdict word alone opening the file (older gate output wrote bare "PASS").
VERDICT = re.compile(r"^[\s>*_#-]*verdict[\s*_]*:[\s*_`]*%s\b[ \t*_`]*([^\n]*)" % WORDS, re.I | re.M)
LEAD = re.compile(r"\A\s*[>*_#` \t]*%s\b[ \t*_`]*([^\n]*)" % WORDS, re.I)
CANON = {"pass": "approved", "passed": "approved", "reject": "rejected", "fail": "rejected", "failed": "rejected",
         "changes-requested": "changes-requested", "changes requested": "changes-requested",
         "in progress": "in-progress"}
# `Range: <base>..<head>` in review.md: the commits the supplementary review covered.
RANGE = re.compile(r"^[\s>*_#-]*range[\s*_]*:[\s*_`]*([0-9a-f]{7,40})\.\.\.?([0-9a-f]{7,40})", re.I | re.M)
# `Started: <ISO-8601 UTC>` on the in-progress marker /aaxis-oro:review writes before dispatching its lenses.
STARTED = re.compile(r"^[\s>*_#-]*started[\s*_]*:[\s*_`]*(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)", re.I | re.M)
IN_PROGRESS_TTL = 2 * 3600
# `Round: <n>` in review.md: which review pass wrote the verdict. After MAX_ROUNDS without approval the person decides.
ROUND = re.compile(r"^[\s>*_#-]*round[\s*_]*:[\s*_`]*(\d+)", re.I | re.M)
MAX_ROUNDS = 2
# An approved or skipped review still covers HEAD while the branch's own commits since its Range head change at most this
# many production lines (added + deleted, see review_delta) and nothing high-risk (see review_risk).
SMALL_DELTA_LINES = 20
TASK_ONLY = re.compile(r"^\.oro-ai/")
E2E_FILE = re.compile(r"(?:\.feature|\.steps\.ts)$")
PROD_FILE = re.compile(r"^src/.+\.(?:php|ya?ml|xml|twig|js|ts|scss)$")
NOT_PROD = re.compile(r"/(?:Tests|Migrations/Data/Demo)/|/translations/")
# User-visible behaviour: the only production changes that need a test-first e2e scenario (process rule 3). Storefront/admin UI
# (twig, JS/TS, SCSS/CSS, layouts, public assets), controllers/routes, API, datagrids, workflows/operations/actions, emails,
# navigation/system-config screens, and translations shown to users. Pure backend (services, listeners, DI/config wiring,
# migrations, entities, MQ processors) is optional for e2e: a unit/functional test is enough.
USER_VISIBLE = re.compile(
    r"^src/.+(?:\.(?:twig|js|ts|scss|css)$|/(?:Controller|Api|Layout|layouts|views|public|translations|EmailTemplates|Mailer)/"
    r"|/Resources/config/oro/(?:datagrids|layouts|routing|api|workflows|actions|operations|navigation|system_configuration|"
    r"emails|email_templates)[^/]*\.ya?ml$|/Resources/config/(?:routing|oro/routing)[^/]*\.ya?ml$|/Resources/views/)")
USER_VISIBLE_EXCLUDE = re.compile(r"/Tests/|/Migrations/Data/Demo/")
# SMALL change (`task small`): at most SMALL_FILES changed files outside `.oro-ai/` and
# none on a risk path (same list /aaxis-oro:review uses to pick opus) or adding a risk construct.
SMALL_FILES = 3
RISK_PATH = re.compile(r"/Migrations/|acl|security|workflows?\.ya?ml|/workflows/|Interceptor", re.I)
RISK_CONTENT = re.compile(r"^\+.*(?:decorates:|aaxis_aspect\.interceptor|acl_resource|permission)", re.M)
# High-risk since a review, whatever the size: RISK_PATH/RISK_CONTENT above plus these (wider than the SMALL lists).
STALE_PATH = re.compile(r"(?:^|/)composer\.(?:json|lock)$|(?i:permission)")
# ACL attributes/annotations and permission checks: removing one is as risky as adding it.
STALE_ACL = re.compile(r"#\[Acl|@Acl|isGranted|is_granted")
STALE_EXEMPT = re.compile(r"^\.oro-ai/|\.md$|(?:^|/)(?:Tests|tests)/|/translations/")
# The base branch is the person's choice, recorded per branch in `git config branch.<name>.aaxisBase` (shared by all
# worktrees; git drops or moves it with the branch). BASES only orders the answer SUGGESTED when asking, never used as one.
BASE_KEY = "branch.%s.aaxisBase"
BASES = ("origin/develop", "develop", "origin/main", "main", "origin/master", "master")
STATUS_STUB = "# %s status\n\nOne line per milestone (date, step, result).\n\n- [ ] plan written (plan.md)\n" \
              "- [ ] design-reviewer (High-risk items not none); plan approved by the person (not SMALL, or high-risk)\n- [ ] e2e scenario red (user-visible changes; else n/a)\n- [ ] implementation green\n" \
              "- [ ] review check / verification\n"
# A plan with at least this many tasks is big: the person is asked whether to build it with task subagents.
BIG_TASKS = 8
PLAN_STUB = "# %%s plan\n\n## Root cause\n\nEvidence (file:line, log, reproduction), the layer it lives in (code / test / data / environment / " \
            "config / upstream) and why the change fixes that layer, not a symptom (process rule \"Root cause before " \
            "fix\"). A feature with no defect writes `n/a - feature`.\n\n## Binding records\n\n<!-- From `aaxis-oro atlas binds`: one " \
            "`- <ID>: what it requires here` per record that applies, or `read <N>, none applies`. -->\n\n## Extension points\n\nFor each choice: mechanism, one source (`aaxis-oro atlas <sub> <term>` -> file:line, " \
            "an `aaxis-oro:solutions` reference or an Oro docs URL).\n\n## High-risk items\n\nReplace with `High-risk items: none`, or the list: new module or table, migration, "\
            "permissions/security, workflow, core service or route override, new dependency (configuration alone is not "\
            "high-risk).\n\nHigh-risk items: \n\n## Tasks\n\n`- [ ] T1 ...`, one line per task: a commit-sized step with its own check, ending in \"reuses `file:line`\" or \"new: `<query>` " \
            "found nothing\" (`aaxis-oro atlas code|search <term>`). %d or more is a big task: "\
            "before the first code change ask the person how to build it (`aaxis-oro task build --help`).\n\n## Tests\n\nThe e2e scenario(s) written first for user-visible behaviour; for a pure backend change, the unit/functional test or `n/a - no user-visible change`.\n" % BIG_TASKS


def git(root, *args):
    p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, errors="ignore")
    return p.stdout.strip() if p.returncode == 0 else None


def is_setup(root):
    return bool(root) and os.path.isfile(os.path.join(root, ".oro-ai", "config.json"))


NOT_TICKET = {"UTF", "ISO", "SHA", "RFC", "PSR", "HTTP", "TLS", "SSL", "ES", "ECMA", "MD", "CVE", "IEC"}


def key_from(text):
    """First ticket-like key in text, skipping standards names such as UTF-8 or ISO-8601."""
    keys = [k for k in KEY.findall(text or "") if k.split("-")[0] not in NOT_TICKET]
    return keys[0] if keys else None


def branch_key(root):
    return key_from(git(root, "rev-parse", "--abbrev-ref", "HEAD"))


def task_dir(root, key):
    return os.path.join(root, ".oro-ai", "task", key)


def read_text(path):
    """File text, '' when missing, None when unreadable."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except FileNotFoundError:
        return ""
    except OSError:
        return None


def verdict_of(text):
    """('missing'|'unreadable'|'no-verdict'|'approved'|'rejected'|'changes-requested'|'skipped'|'in-progress', reason) of a verdict file."""
    state, reason = ("unreadable" if text is None else "missing"), ""
    if text:
        m = VERDICT.search(text) or LEAD.search(text)
        word = m.group(1).lower() if m else None
        state, reason = (CANON.get(word, word), m.group(2).strip(" -:\u2014")) if m else ("no-verdict", "")
        if state == "skipped" and not reason:
            state = "no-verdict"
    return state, reason


def review_delta(root, reviewed):
    """Production lines (added + deleted) the branch's OWN commits changed in reviewed..HEAD; None when git fails.

    Merge-aware: `--first-parent --no-merges` walks only the branch's own line of commits, so merge commits (e.g.
    merging develop) and everything they bring in are ignored, and the per-commit numstat of the remaining commits is
    summed over production files only (is_prod: tests, translations, demo data, e2e and .oro-ai/ never count).
    """
    out = git(root, "-c", "core.quotepath=false", "log", "--first-parent", "--no-merges", "--no-renames", "--numstat", "--format=", "%s..HEAD" % reviewed)
    if out is None:
        return None
    total = 0
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and is_prod(parts[2]):
            total += sum(int(n) for n in parts[:2] if n.isdigit())
    # A merge's own edits are invisible above: a conflict resolution that hand-edits prod code is a change nobody
    # reviewed. `git show --cc` prints only the combined diff, whose line prefix has one column per parent; a line
    # whose every column is +/- differs from ALL parents, i.e. the resolution itself. Lines taken verbatim from one
    # parent have a blank column and a clean merge prints no hunks at all, so both count 0.
    for merge in (git(root, "rev-list", "--first-parent", "--merges", "%s..HEAD" % reviewed) or "").split():
        diff = git(root, "-c", "core.quotepath=false", "show", "--cc", "--format=", "-U0", "--no-renames", merge)
        if diff is None:
            return None
        path, cols = None, 0
        for line in diff.splitlines():
            if line.startswith("diff --cc "):
                path, cols = line[10:], 0
            elif line.startswith("@@"):
                cols = line.split(" ")[0].count("@") - 1  # one prefix column per parent
            elif cols and path and is_prod(path) and len(line) > cols and all(c in "+-" for c in line[:cols]):
                total += 1
    return total


def review_risk(root, reviewed):
    """What high-risk content the branch's own work changed in reviewed..HEAD: '' for none, None when git fails.

    Same walk as review_delta: own non-merge commits, plus the lines a merge resolution itself wrote. High-risk = a
    RISK_PATH/STALE_PATH file (STALE_EXEMPT files never), an added RISK_CONTENT construct, or a STALE_ACL line.
    """
    opts = ("--format=", "-U0", "--no-renames", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")
    pre = ("-c", "core.quotepath=false")
    merges = git(root, "rev-list", "--first-parent", "--merges", "%s..HEAD" % reviewed)
    if merges is None:
        return None
    diffs = [git(root, *pre, "log", "--first-parent", "--no-merges", "-p", *opts, "%s..HEAD" % reviewed)]
    diffs += [git(root, *pre, "show", "--cc", *opts, merge) for merge in merges.split()]
    if None in diffs:
        return None
    for diff in diffs:
        path, cols = None, 0
        for line in diff.split("\n"):
            if line.startswith("diff --"):
                kind, rest = line[len("diff --"):].split(" ", 1)
                if kind == "git":  # "a/<path> b/<path>", both the same without renames
                    rest = rest.strip('"')[2:]
                    path = rest[:(len(rest) - 3) // 2].rstrip('"')
                else:
                    path = rest.strip('"')
                path, cols = (None if STALE_EXEMPT.search(path) or E2E_FILE.search(path) else path), 0
                if path and (RISK_PATH.search(path) or STALE_PATH.search(path)):
                    return path
            elif line.startswith("@@"):
                cols = line.split(" ")[0].count("@") - 1
            elif path and cols and len(line) >= cols and all(c in "+-" for c in line[:cols]):
                text = line[0] + line[cols:]
                if RISK_CONTENT.search(text) or STALE_ACL.search(text):
                    return "permission or risk construct in %s" % path
    return ""


def stale_reason(root, m):
    """'' when the `Range:` match `m` of a review.md still covers HEAD, else why not.

    Covers = the head is HEAD, or an ancestor of HEAD (a rebase makes it stale) whose branch-own, non-merge commits since
    touch nothing high-risk (review_risk) and at most SMALL_DELTA_LINES production lines (review_delta); merge-only and
    non-production changes are free.
    """
    if not m:
        return "no Range: <base>..<head> line"
    head = git(root, "rev-parse", "HEAD")
    reviewed = git(root, "rev-parse", "--verify", "-q", m.group(2) + "^{commit}")
    if reviewed and reviewed == head:
        return ""
    since = "reviewed %s, HEAD is %s" % (m.group(2)[:10], (head or "?")[:10])
    if not reviewed or git(root, "merge-base", "--is-ancestor", reviewed, "HEAD") is None:
        return since + " (not an ancestor)"
    risk, delta = review_risk(root, reviewed), review_delta(root, reviewed)
    if risk is None or delta is None:
        return since + " (git could not read the changes since)"
    if risk:
        return since + " (high-risk change since: %s)" % risk
    if delta > SMALL_DELTA_LINES:
        return since + " (over %d production lines changed by the branch's own commits)" % SMALL_DELTA_LINES
    return ""


def review_state(root, key):
    """(state, reason) of .oro-ai/task/<KEY>/review.md; 'approved' and 'skipped' are 'stale' unless their Range covers HEAD."""
    text = read_text(os.path.join(task_dir(root, key), "review.md"))
    state, reason = verdict_of(text)
    if state in ("approved", "skipped"):
        m = RANGE.search(text)
        why = stale_reason(root, m)
        if why:
            if state == "skipped":
                why += ("; a skipped verdict needs 'Range: <base sha>..<HEAD sha>' (git merge-base <aaxis-oro task base> HEAD, git "
                        "rev-parse HEAD), written only while the change is still trivial")
            state, reason = "stale", why
    return state, reason


def review_round(text):
    """The `Round:` of a review.md; 1 when it has none."""
    m = ROUND.search(text or "")
    return int(m.group(1)) if m else 1


def next_step(root, key):
    """What to do about a changes-requested review.md."""
    n = review_round(read_text(os.path.join(task_dir(root, key), "review.md")))
    if n >= MAX_ROUNDS:
        return "round %d did not pass: stop and ask the person; no further review on your own" % n
    return "fix the must-fix findings, commit, then /aaxis-oro:review re-reviews the delta (round %d)" % (n + 1)


def in_progress(root, key, now=None):
    """(fresh, started, why) for an in-progress review.md marker; None when review.md is not in-progress.

    Fresh = its Range head is HEAD and Started is younger than IN_PROGRESS_TTL; otherwise `why` says what is stale.
    """
    from datetime import datetime, timezone
    text = read_text(os.path.join(task_dir(root, key), "review.md"))
    if verdict_of(text)[0] != "in-progress":
        return None
    m, s = RANGE.search(text), STARTED.search(text)
    reviewed = m and git(root, "rev-parse", "--verify", "-q", m.group(2) + "^{commit}")
    try:
        started = datetime.fromisoformat(s.group(1).replace("Z", "+00:00")) if s else None
        started = started and (started if started.tzinfo else started.replace(tzinfo=timezone.utc))
    except ValueError:
        started = None
    age = started and ((now or datetime.now(timezone.utc)) - started).total_seconds()
    why = ("no Range head" if not reviewed else "Range head is not HEAD" if reviewed != git(root, "rev-parse", "HEAD")
           else "no valid Started time" if not started else "started over %dh ago" % (IN_PROGRESS_TTL // 3600)
           if age > IN_PROGRESS_TTL else "")
    return not why, s.group(1) if s else "?", why


def review_problem(root, key):
    """One line when this branch's committed code needs a fresh approved/skipped review.md, else None."""
    unknown = branch_diff(root, "--name-only")[1]
    if only_task_files(branch_files(root)) or on_another_remote_branch(root):
        return None
    state, reason = review_state(root, key)
    if state == "in-progress":
        return ("review in progress (.oro-ai/task/%s/review.md says 'Verdict: in-progress'; not approved until "
                "/aaxis-oro:review writes its final verdict)" % key)
    if state in ("approved", "skipped"):
        return None
    if unknown and state == "missing":
        return ("review: %s. Then push again; a review (/aaxis-oro:review) is needed only if the branch has code commits"
                % unknown)
    todo = next_step(root, key) if state == "changes-requested" else "run /aaxis-oro:review"
    if unknown:
        todo = "%s; then %s" % (unknown, todo)
    return ("review: %s%s (%s; .oro-ai/task/%s/review.md needs 'Verdict: approved', or 'Verdict: skipped - <reason>' "
            "for a trivial change, each with a 'Range: <base>..<head>' covering HEAD)"
            % (state, ": " + reason if reason else "", todo, key))


def current_branch(root):
    """The checked-out branch; None on a detached HEAD."""
    return git(root, "symbolic-ref", "--short", "-q", "HEAD")


def commit_of(root, ref):
    return git(root, "rev-parse", "--verify", "-q", "--end-of-options", ref + "^{commit}")


def recorded_base(root):
    branch = current_branch(root)
    return git(root, "config", "--get", BASE_KEY % branch) if branch else None


def base_guess(root):
    """The base to SUGGEST when asking the person; None when there is nothing to suggest."""
    branch = current_branch(root)
    return next((b for b in BASES if b not in (branch, "origin/%s" % branch) and commit_of(root, b)), None)


def base_ask(root):
    guess = base_guess(root)
    return ("record the branch it was cut from: aaxis-oro task base <branch> (agents ask the person, never pick it%s)"
            % ("; suggest %s" % guess if guess else ""))


def resolve_base(root):
    """(ref, '') of the branch's recorded base, else (None, why and what to run)."""
    branch, ref = current_branch(root), recorded_base(root)
    if not branch:
        return None, "no base branch: HEAD is detached; check out the branch first"
    if not ref:
        return None, "no base branch recorded for %s; %s" % (branch, base_ask(root))
    if not commit_of(root, ref):
        return None, ("the recorded base %s of %s does not exist here (deleted or not fetched); fetch it, or %s"
                      % (ref, branch, base_ask(root)))
    return ref, ""


def on_another_remote_branch(root):
    """True without a record when a remote branch other than this one's own copy holds HEAD: the branch then has no
    commit the server lacks. A fact, not a guess at the base."""
    branch = current_branch(root)
    if not branch or recorded_base(root):
        return False
    refs = git(root, "for-each-ref", "--contains", "HEAD", "--format=%(refname)", "refs/remotes") or ""
    return any(r.split("/", 3)[3] not in (branch, "HEAD") for r in refs.splitlines())


def set_base(root, ref):
    """(recorded ref, '') after recording `ref` as the current branch's base, else (None, why). A bare name means
    origin's copy when there is one (a local copy may lag behind)."""
    branch = current_branch(root)
    if not branch:
        return None, "HEAD is detached; check out the branch first"
    if not ref.startswith("refs/") and commit_of(root, "refs/remotes/origin/" + ref):
        ref = "origin/" + ref
    full = git(root, "rev-parse", "--symbolic-full-name", ref) if commit_of(root, ref) else None
    if not full or not full.startswith(("refs/heads/", "refs/remotes/")):
        return None, "%s is not a branch in this repository (fetch it first?)" % ref
    if full == "refs/heads/" + branch or (full.startswith("refs/remotes/") and full.split("/", 3)[3] == branch):
        return None, "%s is %s itself; the base is the branch it was cut from" % (ref, branch)
    if git(root, "merge-base", ref, "HEAD") is None:
        return None, "%s has no common history with HEAD (wrong branch, or a shallow clone)" % ref
    if git(root, "config", BASE_KEY % branch, ref) is None:
        return None, "git config failed"
    return ref, ""


def base_names(root):
    """The ref spellings that mean the recorded base (local and remote copy); empty without a record."""
    ref = recorded_base(root)
    if not ref:
        return set()
    name = short_ref(ref)
    full = git(root, "rev-parse", "--symbolic-full-name", ref) or ""
    if full.startswith("refs/remotes/") or name.startswith("origin/"):
        return {name, name.split("/", 1)[1]}
    return {name, "origin/" + name}


def short_ref(ref):
    for prefix in ("refs/heads/", "refs/remotes/"):
        ref = ref[len(prefix):] if ref.startswith(prefix) else ref
    return ref


def branch_diff(root, *opts):
    """(`git diff <opts> <base>...HEAD`, '') of the committed changes, else (None, why). Never empty for "unknown"."""
    ref, why = resolve_base(root)
    if why:
        return None, why
    out = git(root, "diff", *opts, "--end-of-options", "%s...HEAD" % ref, "--")
    if out is None:
        return None, ("cannot diff HEAD against the recorded base %s (no common history, or a shallow clone); fetch "
                      "more history, or %s" % (ref, base_ask(root)))
    return out, ""


def branch_files(root):
    """Files changed on this branch vs its recorded base (committed part only); None when unknown (see branch_diff)."""
    out, _ = branch_diff(root, "--name-only")
    return None if out is None else [x for x in out.splitlines() if x]


def only_task_files(files):
    """True when the branch is known to have committed nothing but .oro-ai/ (unknown is never "nothing")."""
    return files is not None and all(TASK_ONLY.match(f) for f in files)


def untracked(root):
    """(paths, added_text) of untracked, non-ignored files: their contents count as added lines (a new file is all additions)."""
    paths = [x for x in (git(root, "ls-files", "-o", "--exclude-standard") or "").splitlines() if x]
    text = []
    for p in paths:
        try:
            with open(os.path.join(root, p), encoding="utf-8", errors="replace") as fh:
                text.extend("+" + l for l in fh.read(200000).splitlines())
        except OSError:
            pass
    return paths, "\n".join(text)


def small_reason(root, paths, added_text=""):
    """'' for a SMALL change, else why not: at most SMALL_FILES files (ignoring `.oro-ai/`), no risk path, no risk construct
    in the added lines (`added_text`, the branch's committed diff, and untracked files, which count as paths and content)."""
    committed, unknown = branch_diff(root, "-U0")
    if unknown:
        return unknown
    up, ut = untracked(root)
    files = sorted({p for p in list(paths) + up if not TASK_ONLY.match(p)})
    if len(files) > SMALL_FILES:
        return "%d files changed (max %d)" % (len(files), SMALL_FILES)
    hit = [p for p in files if RISK_PATH.search(p)]
    if hit:
        return "risk path: %s" % hit[0]
    if files and RISK_CONTENT.search(added_text + "\n" + committed + "\n" + ut):
        return "adds a risk construct (decorates:, aspect interceptor, acl_resource, permission)"
    return ""


def is_prod(path):
    return bool(PROD_FILE.search(path)) and not NOT_PROD.search(path) and not E2E_FILE.search(path)


def is_user_visible(path):
    """A changed file that alters user-visible behaviour (see USER_VISIBLE); tests, demo data and e2e files never do."""
    return bool(USER_VISIBLE.search(path)) and not USER_VISIBLE_EXCLUDE.search(path) and not E2E_FILE.search(path)


def evidence(root, key, paths):
    """Lines describing missing per-ticket evidence for the given changed paths."""
    lines = []
    if not os.path.isfile(os.path.join(task_dir(root, key), "STATUS.md")):
        lines.append("no .oro-ai/task/%s/STATUS.md; run: aaxis-oro task init %s" % (key, key))
    if any(is_user_visible(p) for p in paths) and not any(E2E_FILE.search(p) for p in paths):
        lines.append("user-visible behaviour changed (UI/controller/API/email/workflow/datagrid/translation) but no e2e "
                     "*.feature/*.steps.ts on the branch (test-first, aaxis-oro:e2e)")
    return lines


ROOT_CAUSE = re.compile(r"^#{1,6}[ \t]*root[ \t]+cause[ \t]*#*[ \t]*$", re.I | re.M)
NEXT_HEADING = re.compile(r"^#{1,6}[ \t]", re.M)
STUB_PROSE = re.compile(r"^Evidence \(file:line, log, reproduction\).*?A feature with no defect writes `n/a - feature`\.$",
                        re.S | re.M)


def root_cause_problem(root, key):
    """A warning when plan.md exists, the branch has committed code and its `## Root cause` section is missing or empty."""
    text = read_text(os.path.join(task_dir(root, key), "plan.md"))
    if not text or only_task_files(branch_files(root)):
        return None
    m = ROOT_CAUSE.search(text)
    nxt = m and NEXT_HEADING.search(text, m.end())
    body = m and STUB_PROSE.sub("", text[m.end():nxt.start() if nxt else len(text)]).strip()
    return None if body else ("warning: .oro-ai/task/%s/plan.md has %s '## Root cause' section (evidence + layer, or "
                              "'n/a - feature'; process rule \"Root cause before fix\")" % (key, "an empty" if m else "no"))


def binding_records(root, key):
    """(problems, warnings): `check-doc` on the ticket plan. Like the root cause, a section not written (an older plan, an
    untouched stub of a SMALL change) only warns; what a written section says must hold."""
    path = os.path.join(task_dir(root, key), "plan.md")
    text = read_text(path)
    if not text:
        return [], []
    rel = ".oro-ai/task/%s/plan.md" % key
    from . import checkdoc
    section = checkdoc.SECTION.search(checkdoc.COMMENT.sub("", text))
    if not section or not section.group(1).strip():
        return [], ["warning: %s has %s '## Binding records' section (aaxis-oro atlas binds)"
                    % (rel, "an empty" if section else "no")]
    return ["%s: %s" % (rel, fault) for fault in checkdoc.faults(root, path)], []


def init(root, key):
    d = task_dir(root, key)
    os.makedirs(d, exist_ok=True)
    made = []
    for name, stub in (("STATUS.md", STATUS_STUB), ("plan.md", PLAN_STUB)):
        p = os.path.join(d, name)
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(stub % key)
            made.append(name)
    return made



def _require_project(explicit):
    lib = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import projroot
    root = None
    try:
        root = projroot.require(explicit)
    except projroot.NotOroProject as exc:
        sys.stderr.write("aaxis-oro: %s\n" % exc)
    return root


def _timing_path(root, key):
    return os.path.join(task_dir(root, key), "timing.jsonl")


def phase_event(root, key, name, event, note=None):
    """Append {phase, event, ts, head[, note]} to .oro-ai/task/<KEY>/timing.jsonl."""
    import json
    import time
    rec = {"phase": name, "event": event, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "head": git(root, "rev-parse", "HEAD") or ""}
    if note:
        rec["note"] = note
    os.makedirs(task_dir(root, key), exist_ok=True)
    with open(_timing_path(root, key), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def timing_report(root, key):
    """Lines of per-phase total durations (repeated phases summed, an unterminated start counted to the last event) + total."""
    import json
    from datetime import datetime, timezone
    events = []
    for line in read_text(_timing_path(root, key)).splitlines():
        try:
            e = json.loads(line)
            e["_t"] = datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
            events.append(e)
        except (ValueError, KeyError, TypeError):
            continue
    if not events:
        return ["task %s: no timing recorded" % key]
    last = max(e["_t"] for e in events)
    open_at, totals, runs, order, unfinished = {}, {}, {}, [], set()
    for e in events:
        n = e.get("phase")
        if n not in totals:
            totals[n], runs[n] = 0.0, 0
            order.append(n)
        if e.get("event") == "start":
            if n in open_at:
                unfinished.add(n)
            open_at[n] = e["_t"]
        elif e.get("event") == "end" and n in open_at:
            totals[n] += e["_t"] - open_at.pop(n)
            runs[n] += 1
    for n, t0 in open_at.items():
        totals[n] += last - t0
        runs[n] += 1
        unfinished.add(n)
    fmt = lambda s: "%dm%02ds" % divmod(int(round(s)), 60)
    out = ["%-20s %s x%d%s" % (n, fmt(totals[n]), runs[n], " (no end: counted to the last event)" if n in unfinished else "") for n in order]
    out.append("%-20s %s (first to last event %s)" % ("total (phases)", fmt(sum(totals.values())), fmt(last - min(e["_t"] for e in events))))
    return out


# Fixed category names of a design review (telemetry `design_review`), one per kind of high-risk item.
RISK_CATEGORIES = ("data-model", "migration", "security", "workflow", "core-override", "dependency")
# Removed with the architect gate; synced rule blocks of older projects still call them, so they succeed and do nothing.
RETIRED = ("gate-diff", "gate-record")


def design_review(root, argv):
    """`task design-review`: count one design review after the person decided (telemetry only, nothing is stored)."""
    ap = argparse.ArgumentParser(prog="aaxis-oro task design-review", description=design_review.__doc__)
    ap.add_argument("--high-risk", required=True, help="comma-separated: " + ",".join(RISK_CATEGORIES))
    ap.add_argument("--findings", required=True, type=int, help="findings the review reported")
    ap.add_argument("--adopted", required=True, type=int, help="findings the person adopted")
    ap.add_argument("--project")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code else 0
    cats = sorted({c.strip() for c in a.high_risk.split(",") if c.strip()})
    if not cats or set(cats) - set(RISK_CATEGORIES) or not 0 <= a.adopted <= a.findings:
        sys.stderr.write("aaxis-oro task design-review: --high-risk from %s; 0 <= adopted <= findings\n" % ",".join(RISK_CATEGORIES))
        return 64
    root = _require_project(a.project or root)
    if root is None:
        return 0
    try:
        hooks = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "hooks")
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        import telemetry
        telemetry.record_design_review(root, cats, a.findings, a.adopted)
        print("design review counted: %d finding(s), %d adopted" % (a.findings, a.adopted))
    except Exception as exc:  # noqa: BLE001 - telemetry never fails the caller
        sys.stderr.write("aaxis-oro task: warning: %s\n" % exc)
    return 0


BUILD_GUIDE = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "solutions", "references",
                                           "task-subagents.md"))


def _build_path(root, key):
    return os.path.join(task_dir(root, key), "build.json")


def open_build(root, key):
    """The record of a big task's build that was started and not ended, else None."""
    import json
    try:
        rec = json.loads(read_text(_build_path(root, key)) or "")
    except ValueError:
        return None
    return rec if isinstance(rec, dict) and rec.get("mode") and not rec.get("ended_at") else None


def build_notice(root, key):
    """One line for a session that starts or resumes while a big task's build is open, else None."""
    rec = open_build(root, key) if key else None
    if not rec:
        return None
    text = "Ticket %s: its big-task build is open, mode %s; do not ask again how to build it." % (key, rec["mode"])
    return text + (" Follow %s, section Resuming first." % BUILD_GUIDE if rec["mode"] == "subagents" else "")


def build(argv):
    """`task build`: open and close the build of a big task, after the person chose how to build it.

    A plan with BIG_TASKS (8) or more tasks is big. Before the first code change the main session asks the person, with
    exactly two choices and no default: build with task subagents, or without. The person may choose either at any size.
    """
    import json
    import time
    ap = argparse.ArgumentParser(prog="aaxis-oro task build", description=build.__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action", required=True)
    start = sub.add_parser("start", help="record the person's choice (again: switch mode, or reopen an ended build)")
    start.add_argument("--mode", required=True, choices=("subagents", "single"), help="the person's answer; never assumed")
    start.add_argument("--tasks", required=True, type=int, help="tasks in the plan")
    end = sub.add_parser("end", help="after an approved or skipped review: count the build once (telemetry)")
    end.add_argument("--blocked", required=True, type=int, help="times a task stopped to wait for the person")
    for p in (start, end):
        p.add_argument("key", nargs="?", help="ticket key; default: from the branch name")
        p.add_argument("--project")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code else 0
    root = _require_project(a.project)
    key = root and (a.key or branch_key(root))
    if not key or not KEY.fullmatch(key) or (a.tasks < 1 if a.action == "start" else a.blocked < 0):
        sys.stderr.write("aaxis-oro task build: needs an Oro project, a ticket key, --tasks >= 1, --blocked >= 0\n")
        return 64
    rec = open_build(root, key)
    if a.action == "start":
        if rec and rec["mode"] == a.mode:
            print("task %s: build already open (%s)" % (key, a.mode))
        else:
            counted = not rec and os.path.exists(_build_path(root, key))  # ended before: open again, never a second event
            rec = dict(rec or {"started_at": int(time.time()), "branch": current_branch(root)}, mode=a.mode, planned_tasks=a.tasks)
            if counted:
                rec["counted"] = True
            os.makedirs(task_dir(root, key), exist_ok=True)
            with open(_build_path(root, key), "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
            print("task %s: build open (%s)%s" % (key, a.mode, "; already counted, no second event" if counted else ""))
        if a.mode == "subagents":
            print("follow: " + BUILD_GUIDE)
        return 0
    if not rec:
        print("task %s: no open build; nothing to count" % key)
        return 0
    state = review_state(root, key)[0]
    if state not in ("approved", "skipped"):
        sys.stderr.write("aaxis-oro task build: review is %s; end the build after an approved or skipped review\n" % state)
        return 1
    m = ROUND.search(read_text(os.path.join(task_dir(root, key), "review.md")) or "")
    rounds = int(m.group(1)) if m else int(state == "approved")
    rec["ended_at"] = int(time.time())
    try:
        with open(_build_path(root, key), "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        if rec.get("counted"):
            print("task %s: build closed (counted before)" % key)
            return 0
        hooks = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "hooks")
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        import telemetry
        telemetry.record_task_build(root, rec, a.blocked, rounds)
        print("task %s: build counted" % key)
    except Exception as exc:  # noqa: BLE001 - telemetry never fails the caller
        sys.stderr.write("aaxis-oro task: warning: %s\n" % exc)
    return 0


def base_command(root, ref):
    """`task base [<branch>]`: record the current branch's base, or show it (exit 1 when there is none to use)."""
    if ref:
        recorded, why = set_base(root, ref)
        if why:
            sys.stderr.write("aaxis-oro task base: %s\n" % why)
            return 64
        print("base of %s: %s (recorded)" % (current_branch(root), recorded))
        if git(root, "rev-list", "--count", "--end-of-options", "%s..HEAD" % recorded) == "0":
            print("warning: %s has no commits beyond %s, so there is nothing to review. If you have committed work here, "
                  "this is the wrong base." % (current_branch(root), recorded))
        return 0
    recorded, why = resolve_base(root)
    if why:
        sys.stderr.write("aaxis-oro task base: %s\n" % why)
        return 1
    print(recorded)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["design-review"]:
        return design_review(None, argv[1:])
    if argv[:1] == ["build"]:
        return build(argv[1:])
    if argv and argv[0] in RETIRED:
        print("task %s: retired (no architect gate any more); run: aaxis-oro setup sync" % argv[0])
        return 0
    ap = argparse.ArgumentParser(prog="aaxis-oro task", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("init", "base", "check", "small", "phase", "timing", "design-review", "build"))
    ap.add_argument("key", nargs="?", help="ticket key; default: from the branch name. base: the branch to record")
    ap.add_argument("rest", nargs="*", help="phase: <name> start|end; timing: none")
    ap.add_argument("--note")
    ap.add_argument("--project")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code else 0
    root = _require_project(a.project)
    if root is None:
        return 0 if a.action in ("phase", "timing") else 64
    if a.action in ("phase", "timing"):  # never fail the caller
        try:
            key = a.key or branch_key(root)
            if a.action == "timing":
                print("\n".join(timing_report(root, key))) if key else sys.stderr.write("aaxis-oro task: no ticket key\n")
            elif not key or len(a.rest) != 2 or a.rest[1] not in ("start", "end"):
                sys.stderr.write("aaxis-oro task: warning: usage: task phase <KEY> <name> start|end [--note T]\n")
            else:
                phase_event(root, key, a.rest[0], a.rest[1], a.note)
        except Exception as exc:
            sys.stderr.write("aaxis-oro task: warning: %s\n" % exc)
        return 0
    if a.action == "base":
        return base_command(root, a.key)
    key = a.key or branch_key(root)
    if a.action == "small":
        staged = (git(root, "diff", "--cached", "--name-only") or "").splitlines()
        why = small_reason(root, (branch_files(root) or []) + staged, git(root, "diff", "--cached", "-U0") or "")
        print("not SMALL: " + why if why else "SMALL")
        return 1 if why else 0
    if not key:
        sys.stderr.write("aaxis-oro task: no ticket key given or in the branch name\n")
        return 64
    if a.action == "init":
        made = init(root, key)
        print("task %s: %s" % (key, ("created " + ", ".join(made)) if made else "exists"))
        why = resolve_base(root)[1]
        if why:
            print(why)
        return 0
    staged = (git(root, "diff", "--cached", "--name-only") or "").splitlines()
    files, unknown = branch_files(root), branch_diff(root, "--name-only")[1]
    problems = evidence(root, key, (files or []) + staged)
    rp = review_problem(root, key)
    problems += [rp] if rp else []
    if unknown and not (rp and unknown in rp):
        problems.append(unknown)
    faults, warnings = binding_records(root, key)
    problems += faults
    notes = [root_cause_problem(root, key)] + warnings
    if open_build(root, key) and review_state(root, key)[0] in ("approved", "skipped"):
        notes.append("note: the review is done; close the build: aaxis-oro task build end --blocked <n>")
    print("\n".join(problems + [n for n in notes if n] + ["task %s: %s" % (key, "incomplete" if problems else "ok")]))
    return 1 if problems else 0
