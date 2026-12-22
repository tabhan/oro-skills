"""SessionStart step: install or refresh the git review hooks of a set-up project, silently, so nobody has to run setup.

Speaks only for a hook file that may not be edited. Off: AAXIS_ORO_NO_AUTO_HOOKS=1, or `setup hooks --uninstall` in the
repository (recorded in its git config; `setup hooks` turns it on again).
"""
import os

import _common as c
from atlas import task
from projsetup import reviewhooks


def decide(payload):
    root = c.project_root(payload.get("cwd") or os.getcwd())
    if not root or os.environ.get("AAXIS_ORO_NO_AUTO_HOOKS") or reviewhooks.opted_out(root):
        return None
    if task.is_setup(root):
        try:
            reviewhooks.install(root, False)
        except OSError:
            pass  # read-only checkout and the like: reported below
    missing = [name for name, st, _, _ in reviewhooks.states(root) if st in ("missing", "manual")]
    if not missing:
        return None
    text = ("[review] git review hooks not installed (%s): commits and pushes are not checked. Details: "
            "%s setup hooks --project %s" % (", ".join(missing), c.CLI, root))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
