"""Own code: PHP classes and JS/TS components under src/, each with the first line of its doc comment."""
import os
import re

NAME = "code"

SKIP_DIRS = {"Tests", "tests", "node_modules", "Migrations", ".git"}
JS_EXT = (".js", ".ts", ".jsx", ".tsx")
JS_SKIP = re.compile(r"(?:\.min\.js|\.d\.ts|\.steps\.ts|\.(?:spec|test)\.[jt]sx?)$")
SUMMARY_MAX = 160

NAMESPACE = re.compile(r"^namespace\s+([\w\\]+)", re.M)
DECLARATION = re.compile(r"^[ \t]*(?:(?:final|abstract|readonly)[ \t]+)*(class|interface|trait|enum)[ \t]+(\w+)", re.M)
ATTRIBUTE = re.compile(r"^[ \t]*#\[.*?\][ \t]*$", re.M | re.S)
DOCBLOCK = re.compile(r"/\*\*(?:(?!\*/).)*\*/", re.S)
JS_COMMENT = re.compile(r"^[ \t]*(?:/\*(.*?)\*/|//([^\n]*(?:\n[ \t]*//[^\n]*)*))", re.M | re.S)
JS_PUBLIC = re.compile(r"(?:^|/)(\w+?)Bundle/Resources/public/(.+)$")
BOILERPLATE = re.compile(r"(?i)^(?:copyright|\(c\)|this file is part|eslint|jshint|global\b|istanbul|prettier)")


def first_line(comment):
    """First line of prose in a comment body; '' when it only holds tags or boilerplate."""
    for raw in comment.splitlines():
        line = raw.strip().lstrip("/*").strip()
        if line and not line.startswith("@") and not BOILERPLATE.match(line) and re.search(r"\w", line):
            return line[:SUMMARY_MAX]
    return ""


def php_summary(head):
    """First line of the docblock that directly precedes the declaration (attributes between them are allowed)."""
    tail = ATTRIBUTE.sub("", head).rstrip()
    blocks = list(DOCBLOCK.finditer(tail))
    return first_line(blocks[-1].group(0)[3:-2]) if blocks and blocks[-1].end() == len(tail) else ""


def php_record(text, rel):
    decl = DECLARATION.search(text)
    if not decl:
        return None
    kind, short = decl.group(1), decl.group(2)
    namespace = NAMESPACE.search(text)
    fqcn = "%s\\%s" % (namespace.group(1), short) if namespace else short
    summary = php_summary(text[:decl.start()])
    return {"id": fqcn, "keys": [short], "kind": kind, "text": "%s: %s" % (kind, summary) if summary else kind,
            "file": rel, "line": text.count("\n", 0, decl.start()) + 1}


def js_record(text, rel):
    public = JS_PUBLIC.search(rel)
    path = os.path.splitext(rel)[0]
    ident = "%s/%s" % (public.group(1).lower(), os.path.splitext(public.group(2))[0]) if public else path
    summary = ""
    for m in JS_COMMENT.finditer(text[:4000]):
        summary = first_line(m.group(1) if m.group(1) is not None else m.group(2))
        if summary:
            break
    return {"id": ident, "keys": [os.path.basename(path)], "kind": "component",
            "text": "component: %s" % summary if summary else "component", "file": rel, "line": 1}


def extract(ctx):
    top = os.path.join(ctx.root, "src")
    for base, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            php = name.endswith(".php")
            if not php and not (name.endswith(JS_EXT) and not JS_SKIP.search(name)):
                continue
            path = os.path.join(base, name)
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as fh:
                    text = fh.read(200000)
            except OSError:
                continue
            rel = os.path.relpath(path, ctx.root)
            record = php_record(text, rel) if php else js_record(text, rel)
            if record:
                yield record
