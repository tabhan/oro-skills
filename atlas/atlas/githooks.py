"""`aaxis-oro review hook <pre-commit|commit-msg|pre-push>`: the review checks, run by the project's git hooks.

Exit: 0 pass (warnings on stderr), 20 deny finding (the hook blocks), anything else: the check could not run.
"""
import argparse
import os
import sys

from . import review, task
from projsetup.reviewhooks import DENY_EXIT, HOOKS, git

import _common as c
import projroot

MAX_FILES = 300
SCISSORS = "------------------------ >8 ------------------------"


def say(text):
    sys.stderr.write("[review] %s\n" % text)


def pre_commit(root, args):
    n = len((task.git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR") or "").splitlines())
    if n > MAX_FILES:
        say("review check skipped (%d files); run: aaxis-oro review check --staged" % n)
        return 0, "skip-large"
    found, notes, count = review.run(root, "staged")
    if not found:
        return 0, "skip"
    for line in review.render(root, found, notes, count, limit=6, clip=200):
        say(line)
    deny = any(f.severity == "deny" for f in found)
    return (DENY_EXIT, "deny-review") if deny else (0, "context-review")


def message_text(root, path):
    """The commit message as git will keep it: no comment lines, nothing below the scissors line."""
    char = git(root, "config", "--get", "core.commentChar") or "#"
    char = "#" if char == "auto" else char
    with open(path, encoding="utf-8", errors="ignore") as fh:
        text = fh.read()
    text = text.split("%s %s" % (char, SCISSORS))[0]
    return "\n".join(line for line in text.splitlines() if not line.startswith(char))


def commit_msg(root, args):
    verdict = review.gate(root)["review-no-appbundle"]
    if verdict == "skip" or not args or not review.APPBUNDLE.search(message_text(root, args[0])):
        return 0, "skip"
    say("review-no-appbundle: the commit message references AppBundle/")
    if verdict == "warn" or c.enforcement_off():
        return 0, "context-review"
    return DENY_EXIT, "deny-review"


def pre_push(root, args):
    """Setup project, ticket branch, code committed: a fresh review.md verdict is required."""
    key = task.branch_key(root) if task.is_setup(root) else None
    problem = task.review_problem(root, key) if key else None
    if not problem:
        return 0, "skip"
    d = review.resolve.check_decision(review.resolve.load_registry(review.REGISTRY), "review-ticket-push",
                                      review.detect(root).version)
    if not d["run"]:
        return 0, "skip"
    say("review-ticket-push: " + problem)
    if c.enforcement_off() or d["severity"] == "warn":
        return 0, "context-push"
    return DENY_EXIT, "deny-push"


def main(argv):
    ap = argparse.ArgumentParser(prog="aaxis-oro review hook")
    ap.add_argument("hook", choices=HOOKS)
    ap.add_argument("--rel", default=".", help="the Oro project directory, relative to the work tree")
    cut = argv.index("--") if "--" in argv else len(argv)
    try:
        a = ap.parse_args(argv[:cut])  # what follows `--` is what git gave the hook
    except SystemExit as exc:
        return 64 if exc.code else 0
    top = git(os.getcwd(), "rev-parse", "--show-toplevel") or os.getcwd()
    root = projroot.find(os.path.join(top, a.rel))
    if not root:
        return 0
    code, verdict = {"pre-commit": pre_commit, "commit-msg": commit_msg, "pre-push": pre_push}[a.hook](root, argv[cut + 1:])
    if verdict != "skip":
        c.log_decision(None, "git " + a.hook, root, verdict)
    return code
