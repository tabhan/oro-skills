"""SessionStart step: say so when the git review hooks are not installed (nothing else runs the review checks)."""
import os

import _common as c
from projsetup import reviewhooks


def decide(payload):
    root = c.project_root(payload.get("cwd") or os.getcwd())
    missing = [name for name, st, _, _ in reviewhooks.states(root) if st in ("missing", "manual")] if root else []
    if not missing:
        return None
    text = ("[review] git review hooks not installed (%s): commits and pushes are not checked. Ask the user, then run: "
            "%s setup hooks --project %s" % (", ".join(missing), c.CLI, root))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
