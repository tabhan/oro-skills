"""Git hooks that run the plugin's review checks (pre-commit, commit-msg, pre-push): install, state, uninstall.

The hooks only ever add a marked block to a hook file, right after its shebang. The block first re-runs the same file
with a guard set, so the original body runs unchanged (same $0, arguments and stdin; `exit`/`exec` in it are
harmless), and only after it succeeds runs the review check. Husky and other hook managers keep working.
A file the block cannot safely go into (tracked, symlink, not shell, not executable, shared hooks directory outside
the repository) is left alone and the line to add by hand is reported.
"""
import os
import re
import shlex
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", ".."))
BIN = os.path.join(ROOT, "bin", "aaxis-oro")
HOOKS = ("pre-commit", "commit-msg", "pre-push")
START = "# >>> aaxis-oro review hook"
END = "# <<< aaxis-oro review hook <<<"
BLOCK_RE = re.compile(r"^%s.*?^%s\n" % (re.escape(START), re.escape(END)), re.S | re.M)
SHEBANG = "#!/bin/sh\n"
SHELLS = ("sh", "bash", "dash", "zsh", "ksh", "ash")
DENY_EXIT = 20  # `review hook` exit code that blocks; any other failure means the check itself broke and never blocks
INSTALL_CMD = "aaxis-oro setup hooks"
OPT_OUT = "aaxis-oro.autoHooks"  # git config; "false" after an uninstall

BLOCK = """%(start)s (added by `aaxis-oro setup hooks`; remove: aaxis-oro setup hooks --uninstall) >>>
# Runs the rest of this file first, then the review check. Only a deny finding blocks.
if [ "${AAXIS_ORO_CHAIN:-}" != "$0:$PPID" ]; then
    AAXIS_ORO_CHAIN="$0:$$" "$0" "$@" || exit $?
    aaxis_bin=
    for aaxis_try in "$HOME/.local/bin/aaxis-oro" %(bin)s "$(command -v aaxis-oro 2>/dev/null)"; do
        if [ -x "$aaxis_try" ]; then aaxis_bin=$aaxis_try; break; fi
    done
    if [ -z "$aaxis_bin" ] || ! command -v python3 >/dev/null 2>&1; then
        echo "aaxis-oro: WARNING: %(name)s review check skipped (plugin or python3 not found)" >&2
        exit 0
    fi
    aaxis_rc=0
    "$aaxis_bin" review hook %(name)s --rel %(rel)s -- "$@" || aaxis_rc=$?
    if [ "$aaxis_rc" -eq %(deny)d ]; then exit 1; fi
    if [ "$aaxis_rc" -ne 0 ]; then
        echo "aaxis-oro: WARNING: %(name)s review check did not run (exit $aaxis_rc); not blocking" >&2
    fi
    exit 0
fi
%(end)s
"""


def git(root, *args):
    p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def strip(text):
    """`text` without the review block."""
    return BLOCK_RE.sub("", text)


def is_empty(text):
    """True for a hook that does nothing apart from the review block."""
    return strip(text).strip() in ("", SHEBANG.strip())


def _under(path, parent):
    return os.path.realpath(path) == os.path.realpath(parent) or os.path.realpath(path).startswith(os.path.realpath(parent) + os.sep)


def layout(root):
    """(toplevel, common git dir, hooks dir git uses for this worktree), or None outside a work tree."""
    top = git(root, "rev-parse", "--show-toplevel")
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not top or not common:
        return None
    configured = git(root, "config", "--path", "--get", "core.hooksPath")
    return top, common, os.path.normpath(os.path.join(top, configured) if configured else os.path.join(common, "hooks"))


def owner(root):
    """Why the hooks directory is not ours to create files in ('husky', 'shared'), else None."""
    lay = layout(root)
    if not lay:
        return None
    top, common, directory = lay
    main = os.path.dirname(common) if os.path.basename(common) == ".git" else common
    if not any(_under(directory, p) for p in (top, common, main)):
        return "shared"
    return "husky" if ".husky" in os.path.realpath(directory).split(os.sep) else None


def rel_project(root):
    top = git(root, "rev-parse", "--show-toplevel")
    return os.path.relpath(os.path.realpath(root), os.path.realpath(top)) if top else "."


def block(root, name):
    return BLOCK % {"start": START, "end": END, "name": name, "bin": shlex.quote(BIN), "rel": shlex.quote(rel_project(root)),
                    "deny": DENY_EXIT}


def manual_line(root, name):
    """What to add to a hook we may not edit; blocks on a deny finding only."""
    rel = rel_project(root)
    opt = "" if rel == "." else " --rel %s" % shlex.quote(rel)
    return ('"$HOME/.local/bin/aaxis-oro" review hook %s%s -- "$@" || [ $? -ne %d ] || exit 1' % (name, opt, DENY_EXIT))


def _interpreter(text):
    first = text.split("\n", 1)[0]
    if not first.startswith("#!"):
        return None
    words = [os.path.basename(w) for w in first[2:].split() if not w.startswith("-")]
    return words[1] if words[:1] == ["env"] and len(words) > 1 else (words[0] if words else None)


def _blocked(root, lay, path):
    """Why the existing or missing hook file at `path` may not be edited, else None."""
    top = lay[0]
    why = None
    if os.path.islink(path):
        why = "is a symlink"
    elif owner(root) == "shared":
        why = "is in a hooks directory outside this repository (core.hooksPath)"
    elif os.path.exists(path):
        cur = _read(path)
        if _under(path, top) and git(top, "ls-files", "--", os.path.realpath(path)):
            why = "is tracked by the project"
        elif cur is None or _interpreter(cur) not in SHELLS:
            why = "is not a shell script"
        elif not os.access(path, os.X_OK):
            why = "is not executable (git ignores it; chmod +x it or remove it first)"
    return why


def state(root, name):
    """(state, path, detail): skipped | ok | missing | outdated | manual."""
    lay = layout(root)
    if not lay:
        return "skipped", "", "not a git work tree"
    path = os.path.join(lay[2], name)
    cur = _read(path) or ""
    if START not in cur and re.search(r"review hook %s\b" % re.escape(name), cur) and os.access(path, os.X_OK):
        return "ok", path, "added by hand"
    why = _blocked(root, lay, path)
    if why:
        found = START in cur
        return ("ok" if found else "manual"), path, why
    if START not in cur:
        return "missing", path, ""
    return ("ok" if block(root, name) in cur and os.access(path, os.X_OK) else "outdated"), path, ""


def states(root):
    return [(name,) + state(root, name) for name in HOOKS]


def _exclude(root, path):
    """Keep a hook created inside the work tree (e.g. .githooks/) out of commits; it holds a local path."""
    top, common, _ = layout(root)
    if not _under(path, top) or _under(path, common):
        return
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(top))
    if subprocess.run(["git", "-C", top, "check-ignore", "-q", rel], capture_output=True).returncode == 0:
        return
    target = os.path.join(common, "info", "exclude")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    cur = _read(target) or ""
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(("" if not cur or cur.endswith("\n") else "\n") + "/%s\n" % rel.replace(os.sep, "/"))


def opted_out(root):
    return git(root, "config", "--bool", "--get", OPT_OUT) == "false"


def opt_in(root):
    """An explicit `setup hooks`/`sync` turns the automatic install back on."""
    if opted_out(root):
        git(root, "config", "--unset", OPT_OUT)


def install(root, dry):
    """Add or refresh the block in the three hooks. Idempotent. Returns output lines."""
    lines = []
    for name, st, path, detail in states(root):
        if st == "skipped":
            return ["review hooks: skipped (%s)" % detail]
        if st == "ok":
            lines.append("review hook %s: unchanged (%s)" % (name, path))
        elif st == "manual":
            lines.append("review hook %s: NOT installed, %s %s; add this line to it (after its own checks):\n  %s"
                         % (name, path, detail, manual_line(root, name)))
        else:
            cur = _read(path)
            new_file = cur is None
            body = strip(cur) if cur is not None else SHEBANG
            head, _, tail = body.partition("\n")
            if not dry:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(head + "\n" + block(root, name) + tail)
                if new_file:
                    os.chmod(path, 0o755)
                    _exclude(root, path)
            how = "updated" if st == "outdated" else "created" if new_file else "chained after the existing hook"
            lines.append("review hook %s: %s%s (%s)" % (name, "would be " if dry else "", how, path))
    return lines


def uninstall(root, dry):
    lines = []
    if not dry and layout(root):
        git(root, "config", OPT_OUT, "false")
    for name in HOOKS:
        st, path, detail = state(root, name)
        if st == "skipped":
            return ["review hooks: skipped (%s)" % detail]
        cur = _read(path) or ""
        if START in cur and not os.path.islink(path):
            gone = strip(cur) == SHEBANG
            if not dry:
                if gone:
                    os.remove(path)
                else:
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(strip(cur))
            lines.append("review hook %s: %s%s (%s)" % (name, "would be " if dry else "", "removed" if gone else "removed from the hook", path))
        elif re.search(r"review hook %s\b" % re.escape(name), cur):
            lines.append("review hook %s: added by hand; delete the 'review hook' line from %s yourself" % (name, path))
        else:
            lines.append("review hook %s: not installed" % name)
    return lines
