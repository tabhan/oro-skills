"""What git hooks cannot see: a Claude command that skips them (`--no-verify`, `commit -n`) or re-points core.hooksPath.

The command is tokenised like a shell reads it, not matched as text: newlines, env prefixes, wrappers, absolute git
paths, `bash -c` strings and clustered short options all count; quoted messages and heredoc bodies do not.
"""
import os
import re
import shlex

PUNCT = "();<>|&\n"
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*\\?(['\"]?)([A-Za-z_]\w*)\1")
SHELL_LINE = re.compile(r"(?:^|[\s;&|/])(?:ba|z|da)?sh(?:\s|$)")
ASSIGN = re.compile(r"^[A-Za-z_]\w*\+?=")
KEYWORDS = ("if", "then", "elif", "else", "do", "while", "until", "!", "{", "}")
WRAPPERS = ("env", "command", "builtin", "exec", "sudo", "doas", "nohup", "nice", "ionice", "stdbuf", "setsid", "time",
            "timeout", "xargs", "flock", "rtk")
SHELLS = ("sh", "bash", "zsh", "dash")
GIT_VALUE_OPTS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix")
COMMIT_VALUE_LONG = ("--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date",
                     "--fixup", "--squash", "--trailer", "--cleanup", "--pathspec-from-file")
HOOKS_PATH = "core.hookspath"
CONFIG_FILE = re.compile(r"(?:\.git/config(?:\.worktree)?|\.gitconfig|\.config/git/config)$")


def code_only(cmd):
    """`cmd` without shell comments and heredoc bodies (data, unless fed to a shell). Quoted `#` and `<<` are text;
    inside `"$(...)"` the shell parses again, so they count there."""
    out, stack, waiting, i, start = [], [], [], 0, 0
    while i < len(cmd):
        ch, top = cmd[i], stack[-1] if stack else ""
        step = 1
        if ch == "\\" and top != "'":
            step = 2
        elif top in ("'", "$'"):
            if ch == "'":
                stack.pop()
        elif cmd.startswith("$(", i):
            stack.append("(")
            step = 2
        elif top == '"':
            if ch == '"':
                stack.pop()
        elif cmd.startswith("$'", i):
            stack.append("$'")
            step = 2
        elif ch in "'\"(":
            stack.append(ch)
        elif ch == ")" and top == "(":
            stack.pop()
        elif ch == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            end = cmd.find("\n", i)
            i = len(cmd) if end < 0 else end
            continue
        elif ch == "<":
            m = HEREDOC.match(cmd, i)
            if m and not SHELL_LINE.search(cmd[start:i]):
                waiting.append(m.group(2))
            step = m.end() - i if m else len(cmd[i:]) - len(cmd[i:].lstrip("<"))
        elif ch == "\n":
            out.append(ch)
            i += 1
            while waiting and i < len(cmd):
                end = cmd.find("\n", i)
                end = len(cmd) if end < 0 else end
                if cmd[i:end].strip() == waiting[0]:
                    waiting.pop(0)
                i = end + 1
            start = i
            continue
        out.append(cmd[i:i + step])
        i += step
    return "".join(out)


def simple_commands(text):
    """(words, redirect targets) of each simple command. Raises ValueError on unbalanced quotes."""
    lex = shlex.shlex(text.replace("`", " ; "), posix=True, punctuation_chars=PUNCT)
    lex.whitespace, lex.commenters, lex.whitespace_split = " \t\r", "", True
    out, words, targets, redirect = [], [], [], False
    for token in lex:
        if token and all(ch in PUNCT for ch in token):
            if ("<" in token or ">" in token) and "\n" not in token and "(" not in token:
                redirect = ">" in token
                continue
            out.append((words, targets))
            words, targets, redirect = [], [], False
        elif redirect:
            targets.append(token)
            redirect = False
        else:
            words.append(token)
    out.append((words, targets))
    return [c for c in out if c[0] or c[1]]


def _writes_config(program, args, targets):
    """The command puts something into a git config file."""
    hit = [a for a in args if CONFIG_FILE.search(a)]
    if any(CONFIG_FILE.search(t) for t in targets):
        return True
    if program == "tee":
        return bool(hit)
    if program in ("sed", "perl"):
        return bool(hit) and any(re.match(r"^(?:--in-place|-[A-Za-z]*i)", a) for a in args)
    if program in ("cp", "mv", "install"):
        return bool(args) and bool(CONFIG_FILE.search(args[-1]))
    return program.startswith(("python", "ruby", "node")) and any("hookspath" in a.lower() for a in hit)


def _head(words):
    """Index of the program word, past assignments, shell keywords and wrappers such as env, sudo or timeout."""
    i = 0
    while i < len(words):
        if ASSIGN.match(words[i]) or words[i] in KEYWORDS:
            i += 1
        elif os.path.basename(words[i]) in WRAPPERS:
            i = next((j for j in range(i + 1, len(words)) if os.path.basename(words[j]) in ("git", "eval") + SHELLS
                      and words[j - 1] not in ("-u", "--user", "-g", "--group")), len(words))
        else:
            break
    return i


def _no_verify(arg):
    """`--no-verify` or an abbreviation git accepts."""
    return arg.startswith("--no-veri") and "--no-verify".startswith(arg)


def _commit(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            break
        if _no_verify(a):
            return "git commit --no-verify"
        if a in COMMIT_VALUE_LONG:
            i += 1
        elif a.startswith("-") and not a.startswith("--"):
            for k, flag in enumerate(a[1:], 1):
                if flag == "n":
                    return "git commit -n (--no-verify)"
                if flag in "mFcCt":
                    i += 1 if k == len(a) - 1 else 0
                    break
                if flag in "Su":
                    break
        i += 1
    return None


def _config(args):
    flags, words, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a in ("-f", "--file", "--blob", "--type", "--default"):
            i += 1
        elif a.startswith("-"):
            flags.append(a)
        else:
            words.append(a)
        i += 1
    if any(f in ("--remove-section", "--rename-section") for f in flags) and "core" in [w.lower() for w in words]:
        return "git config: removing the core section"
    verb = words.pop(0) if words[:1] and words[0] in ("set", "unset", "get", "list") else None
    lower = [w.lower() for w in words]
    if HOOKS_PATH not in lower or verb == "get" or any(f.startswith("--get") for f in flags):
        return None
    writes = verb in ("set", "unset") or any(f in ("--unset", "--unset-all", "--add", "--replace-all") for f in flags) \
        or lower.index(HOOKS_PATH) + 1 < len(words)
    return "git config core.hooksPath" if writes else None


MERGE_VALUE_OPTS = ("--message", "--file", "--strategy", "--strategy-option", "--into-name", "--cleanup")


def _merge_refs(args):
    """The commits a `git merge` names; None for --abort/--continue/--quit, [] when it names none (the upstream)."""
    refs, i = [], 0
    while i < len(args):
        a = args[i]
        if a in ("--abort", "--continue", "--quit"):
            return None
        if a in MERGE_VALUE_OPTS:
            i += 1
        elif a.startswith("-") and not a.startswith("--"):
            k = next((k for k, flag in enumerate(a[1:], 1) if flag in "mFsXS"), None)
            i += 1 if k == len(a) - 1 and a[k] != "S" else 0
        elif not a.startswith("--") and not a.isdigit():  # a lone digit is the fd of `2>&1`
            refs.append(a)
        i += 1
    return refs


def _git(args, dirs, merges):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        opt, _, attached = args[i].partition("=")
        value = attached
        if args[i] in GIT_VALUE_OPTS and i + 1 < len(args):
            value = args[i + 1]
            i += 1
        if opt in ("-c", "--config-env") and value.lower().startswith(HOOKS_PATH):
            return "git %s core.hooksPath" % opt
        if opt == "-C" and value:
            dirs.append(value)
        i += 1
    sub, rest = (args[i], args[i + 1:]) if i < len(args) else (None, [])
    refs = _merge_refs(rest) if sub == "merge" else None
    if refs is not None:
        merges.append((list(dirs), refs))
    if sub == "commit":
        return _commit(rest)
    if sub in ("push", "merge") and any(_no_verify(a) for a in rest):
        return "git %s --no-verify" % sub
    if sub == "config":
        return _config(rest)
    return None


def find(cmd, depth=0, merges=None):
    """(what was found or None, directories the command names with cd or git -C).

    Pass a list as `merges` to also collect (directories in effect, refs) of each `git merge` that starts a merge.
    """
    dirs, found = [], None
    merges = [] if merges is None else merges
    text = code_only(cmd.replace("\\\n", ""))
    try:
        commands = simple_commands(text)
    except ValueError:  # unbalanced quoting: fall back to the plain text
        commands = []
        if re.search(r"\bgit\b[\s\S]*\b(?:commit|push)\b[\s\S]*--no-veri", text):
            found = "git commit/push --no-verify"
    for words, targets in commands:
        if any(w.startswith("GIT_CONFIG") and "hookspath" in w.lower() for w in words):
            found = found or "core.hooksPath through GIT_CONFIG_*"
        nested = [w.split("$(", 1)[1] for w in words if "$(" in w]
        i = _head(words)
        program = os.path.basename(words[i]) if i < len(words) else ""
        args = words[i + 1:]
        if "hookspath" in cmd.lower() and _writes_config(program, args, targets):
            found = found or "writing core.hooksPath into a git config file"
        if program == "git":
            found = found or _git(args, dirs, merges)
        elif program == "cd" and args:
            dirs.append(args[-1])
        elif program == "eval":
            nested.append(" ".join(args))
        elif program in SHELLS:
            flag = next((k for k, a in enumerate(args) if re.match(r"^-[a-z]*c[a-z]*$", a)), None)
            nested += args[flag + 1:flag + 2] if flag is not None else []
        for inner_cmd in nested if depth < 3 else ():
            nested_merges = []
            inner, more = find(inner_cmd, depth + 1, nested_merges)
            merges += [(dirs + d, refs) for d, refs in nested_merges]
            found, dirs = found or inner, dirs + more
    return found, dirs
