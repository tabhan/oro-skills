"""atlas query CLI: compact one-line-per-hit lookups over the JSONL shards."""
import argparse
import json
import re
import sys

import os

from . import build, checkdoc, extractors, index, journal, migrate, notesindex, records, rollup, store
from .common import AtlasError, Context, MissingShard, NotOroProject, atlas_dir, require_project_root

# subcommand -> shard filename stem
SHARDS = {
    "event": "events",
    "tag": "tags",
    "service": "services",
    "unsafe": "unsafe",
    "grid": "grids",
    "layout": "layouts",
    "workflow": "workflows",
    "operation": "operations",
    "mq": "mq",
    "config": "config",
    "entity": "entities",
    "js": "js",
    "code": "code",
}
# Agents often guess the plural form; accept it rather than fail on argparse.
PLURALS = {c: c + "s" for c in ("operation", "event", "tag", "service", "grid", "layout", "workflow", "config")}
PLURALS["entity"] = "entities"
CANONICAL = {v: k for k, v in PLURALS.items()}


# Commands that count as a query for the edit gate.
QUERY_SUBS = frozenset(SHARDS) | {"search", "notes"}
# Commands reported to telemetry with their subcommand name (the maintenance ones count as plain `atlas`).
REPORTED_SUBS = QUERY_SUBS | {"binds", "check-doc", "status"}


PRIMARY_FIELDS = ("id", "keys", "file")
_SLASHES = re.compile(r"\\+")


def normalize(text):
    """Collapse backslash runs so 'Oro\\\\Bundle', 'Oro\\Bundle' and '\\Oro\\Bundle' all compare equal."""
    low = str(text).lower()
    return (_SLASHES.sub("\\\\", low) if "\\" in low else low).lstrip("\\")


def _flatten(value):
    if isinstance(value, dict):
        return [s for v in value.values() for s in _flatten(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _flatten(v)]
    return [] if value is None else [normalize(value)]


def _haystack(rec, fields=None):
    # Plain values, not json.dumps: JSON escaping doubles backslashes and breaks FQCN queries.
    picked = rec if fields is None else {f: rec.get(f) for f in fields}
    return "\n".join(_flatten(picked))


def score(rec, terms):
    """Lower is better; None when any term is missing from the record."""
    best = None
    if all(t in _haystack(rec) for t in terms):
        keys = _flatten([rec.get("id", "")] + list(rec.get("keys", [])))
        q = " ".join(terms)
        primary = _haystack(rec, PRIMARY_FIELDS)
        if q in keys:
            best = 0
        elif any(k.startswith(q) for k in keys):
            best = 1
        elif any(q in k for k in keys):
            best = 2
        else:
            # The summary text and list fields (e.g. exclude_datagrids) can echo huge lists, so rank them last.
            text = _haystack(rec, PRIMARY_FIELDS + ("text",))
            best = 3 if all(t in primary for t in terms) else (4 if all(t in text for t in terms) else 5)
        # Dynamic mediator names are just a literal prefix, so they match too eagerly.
        best += 2 if rec.get("dynamic") else 0
    return best


SRC_EXTRA_MAX = 20


def _is_project(rec):
    return str(rec.get("file") or "").startswith("src/")


def search_records(records, query, limit, keep_src=True):
    """Best matches first, project (src/) before vendor on ties; every src hit survives truncation (capped)."""
    terms = [normalize(t) for t in query.split()]
    scored = [(s, not _is_project(r), i, r) for i, r in enumerate(records) for s in [score(r, terms)] if s is not None]
    scored.sort(key=lambda x: x[:3])
    ranked = [r for _, _, _, r in scored]
    shown = ranked[:limit]
    extra = [r for r in ranked[limit:] if _is_project(r)][:SRC_EXTRA_MAX] if keep_src else []
    return shown + extra, len(ranked)


def format_hit(rec, shard=None):
    loc = ""
    if rec.get("file"):
        loc = "  %s%s" % (rec["file"], ":%s" % rec["line"] if rec.get("line") else "")
    head = "[%s] " % shard if shard else ""
    return "%s%s  %s%s" % (head, rec.get("id", "?"), rec.get("text", ""), loc)


def collect(out_dir, shards, query, limit):
    """[(shard, hits, total)] for every shard with at least one hit."""
    terms = [normalize(t) for t in query.split()]
    # The code shard is all src/: keeping "every src hit" there would only defeat --limit.
    found = [(shard,) + search_records(store.read_shard(out_dir, shard, terms), query, max(1, limit), shard != "code")
             for shard in shards]
    return [row for row in found if row[1]]


def attach_notes(rows, notes, version):
    """{(shard, record id): [note]}: each note is listed once, under its first matching hit, capped per query."""
    shown, left, seen = {}, notesindex.NOTE_LINES_PER_QUERY, set()
    for shard, hits, _ in rows:
        for rec in hits:
            fresh = [n for n in notesindex.anchored_for_hit(notes, rec, version) if n["id"] not in seen][:left]
            seen.update(n["id"] for n in fresh)
            left -= len(fresh)
            if fresh:
                shown[(shard, rec.get("id"))] = fresh
    return shown


def render_text(rows, query, scope, tagged, out, rollups=None, attached=None):
    for shard, hits, total in rows:
        for rec in hits:
            out.write(format_hit(rec, shard if tagged else None) + "\n")
            for n in (attached or {}).get((shard, rec.get("id")), []):
                out.write("    note: %s - %s\n" % (n["id"], n["title"]))
            if rollups and rec["id"] in rollups:
                rollup.render(rollups[rec["id"]], out)
        if total > len(hits):
            out.write(("[%s] ... %d more\n" % (shard, total - len(hits))) if tagged else "... %d more (use --limit)\n" % (total - len(hits)))
    if not rows:
        out.write("no hits for '%s' in %s\n" % (query, scope))


def run_lookup(out_dir, shards, query, limit):
    if not shards:
        raise MissingShard("no shards in %s; run aaxis-oro atlas build" % out_dir)
    return collect(out_dir, shards, query, limit)


def _state_text(st):
    return {"fresh": "fresh", "missing": "MISSING"}.get(st["state"], "STALE (%s changed)" % " and ".join(st["reasons"]))


def run_status(root, out_dir, out, as_json=False, quiet=False):
    """Print per-shard freshness; returns 0 when every shard is fresh, 2 when any is STALE or MISSING."""
    idx = index.read_index(out_dir) or {"shards": {}}
    status = index.shard_status(root, out_dir, sorted(set(SHARDS.values()) | set(idx["shards"])))
    bad = {n: st for n, st in status.items() if st["state"] != "fresh"}
    if as_json:
        json.dump({"index": idx, "shards": status, "stale": sorted(n for n, s in bad.items() if s["state"] == "stale"),
                   "not_built": sorted(n for n, s in bad.items() if s["state"] == "missing")}, out, ensure_ascii=False)
        out.write("\n")
    elif not quiet:
        out.write("oro/platform %s  generated %s  lock %s\n" % (
            idx.get("platform_version"), idx.get("generated_at"), (idx.get("composer_lock_sha256") or "-")[:12]))
        for name, st in status.items():
            meta = idx["shards"].get(name, {})
            out.write("  %-12s %7s  %s  %s\n" % (name, meta.get("count", "-"), meta.get("generated_at", "-"), _state_text(st)))
        if bad:
            out.write("run: aaxis-oro atlas build --incremental\n")
    return 2 if bad else 0


EPILOG = ("`atlas build/setup/precommit/adoption` are maintenance subcommands. Exit status: 0 on hits, 1 when a query finds no hits or the index is missing; "
          "`status` exits 0 when every shard is fresh and 2 when any is STALE or MISSING.")


def _common_flags(suppress):
    """Global flags, also accepted after the subcommand (SUPPRESS keeps the pre-subcommand value)."""
    p = argparse.ArgumentParser(add_help=False)
    default = argparse.SUPPRESS if suppress else None
    p.add_argument("--project", default=default, help="project root (default: walk up from cwd)")
    p.add_argument("--json", action="store_true", default=default if suppress else False, help="machine-readable JSON output")
    p.add_argument("--no-rebuild", action="store_true", default=default if suppress else False,
                   help="deprecated no-op: queries never rebuild")
    return p


def build_parser():
    ap = argparse.ArgumentParser(prog="aaxis-oro atlas", description="Query the atlas extension-point index (also: build, setup, precommit, adoption)",
                                 epilog=EPILOG, parents=[_common_flags(False)])
    sub = ap.add_subparsers(dest="cmd", required=True)
    late = _common_flags(True)
    for cmd in list(SHARDS) + ["search"]:
        p = sub.add_parser(cmd, aliases=[PLURALS[cmd]] if cmd in PLURALS else [], help="search the %s shard" % SHARDS.get(cmd, "all"), parents=[late], epilog=EPILOG)
        p.add_argument("query", nargs="+")
        p.add_argument("--limit", type=int, default=5)
    st = sub.add_parser("status", help="show per-shard freshness (exit 2 when any shard is STALE/MISSING)", parents=[late])
    st.add_argument("--quiet", action="store_true", help="no output, exit status only")
    nt = sub.add_parser("notes", help="list or search project notes (.oro-ai/notes)", parents=[late])
    nt.add_argument("query", nargs="*", help="words matched against slug, title, kind, anchors and body")
    tier = nt.add_mutually_exclusive_group()
    tier.add_argument("--always", action="store_true", help="the always tier (what SessionStart injects)")
    tier.add_argument("--anchored", action="store_true", help="only anchored notes")
    tier.add_argument("--lint", action="store_true", help="list notes that fail validation and would be skipped")
    nt.add_argument("--all", action="store_true", help="include notes whose oro range excludes this project")
    nt.add_argument("--limit", type=int, default=None)
    bd = sub.add_parser("binds", help="every binding record: ADRs, project rules, decision notes (no ranking, no index)", parents=[late])
    bd.add_argument("module", nargs="?", help="also the business rules (BR-n) of this module")
    cd = sub.add_parser("check-doc", help="check a design/plan: its Binding records section, cited IDs and file:line (exit 1 per fault)", parents=[late])
    cd.add_argument("file")
    sub.add_parser("migrate", help="rebuild the index under .oro-ai/atlas and remove the legacy directory", parents=[late])
    return ap


ROLLUP_MAX = 3


def _entity_rollups(out_dir, rows, query):
    """{record id: sections} for the best-matching entity hits: the top hit and any exact key match."""
    terms = [normalize(t) for t in query.split()]
    found = {}
    for shard, hits, _ in rows:
        for pos, rec in enumerate(hits):
            if shard == "entities" and rec.get("kind") in rollup.ENTITY_KINDS and len(found) < ROLLUP_MAX and (pos == 0 or score(rec, terms) == 0):
                found[rec["id"]] = rollup.build(out_dir, rec)
    return found


def _unsafe_hint(out_dir, query):
    """Explain an empty `unsafe` answer: unknown class vs known class nobody typehints."""
    q = normalize(query)
    hits = []
    for shard in ("services", "entities"):
        try:
            hits += [r for r in store.read_shard(out_dir, shard, [q]) if q in _flatten([r.get("id", "")] + list(r.get("keys", [])))]
        except MissingShard:
            pass
    try:
        entities = list(store.read_shard(out_dir, "entities"))
    except MissingShard:
        entities = []
    over = next((r["repository_override"] for r in entities if r.get("repository_override") and normalize(r.get("repository") or "") == q), None)
    hits += [r for r in entities if normalize(r.get("repository") or "") == q]
    if over:
        msg = "'%s' is replaced via entity_extend by %s; try: atlas unsafe %s" % (query.lstrip("\\"), over, over)
    elif hits:
        msg = "'%s' is a known class/service, but no consumer typehints it: not flagged by the index" % query.lstrip("\\")
    else:
        msg = "'%s' is not a known service/entity class; check the FQCN (leading backslash is optional)" % query.lstrip("\\")
    return msg


def _query_shards(out_dir):
    """Shards `search` covers; notes have their own command."""
    return [n for n in store.list_shards(out_dir) if n != "notes"]


def _query(root, out_dir, args, out):
    query = " ".join(args.query)
    shards = _query_shards(out_dir) if args.cmd == "search" else [SHARDS[args.cmd]]
    rows = run_lookup(out_dir, shards, query, args.limit)
    if args.cmd == "unsafe" and "\\" in query:
        # A fully qualified name is exact intent; other records only echo it inside their summary text.
        rows = [(s, [h for h in hits if score(h, [normalize(query)]) == 0] or hits, t) for s, hits, t in rows]
    rollups = _entity_rollups(out_dir, rows, query) if args.cmd == "entity" else {}
    attached = attach_notes(rows, notesindex.load(out_dir), (index.read_index(out_dir) or {}).get("oro_version"))
    if args.json:
        def hit_json(s, h):
            h = dict(h, rollup=rollups[h["id"]]) if h["id"] in rollups else h
            found = attached.get((s, h["id"]))
            return dict(h, notes=[{"slug": n["id"], "title": n["title"], "file": n["file"]} for n in found]) if found else h
        results = [{"shard": s, "total": t, "hits": [hit_json(s, h) for h in hits]} for s, hits, t in rows]
        json.dump({"query": query, "results": results}, out, ensure_ascii=False)
        out.write("\n")
    else:
        render_text(rows, query, "all shards" if args.cmd == "search" else shards[0], args.cmd == "search", out, rollups, attached)
        if not rows and args.cmd == "unsafe":
            out.write(_unsafe_hint(out_dir, query) + "\n")
    args.hits = sum(len(hits) for _, hits, _ in rows)
    return shards, (0 if rows else 1)


def run_notes(root, out_dir, args, out):
    """atlas notes: 0 when something is listed, 1 when nothing matches."""
    if args.lint:
        bad = notesindex.lint(root)
        for slug, reason in bad:
            out.write("%s: %s\n" % (slug, reason))
        out.write("%d note(s) fail validation\n" % len(bad) if bad else "all notes valid\n")
        return 1 if bad else 0
    line = index.stale_line(root, out_dir, ["notes"])
    if line:
        sys.stderr.write(line + "\n")
    notes = notesindex.load(out_dir)
    version = (index.read_index(out_dir) or {}).get("oro_version")
    term = " ".join(args.query)
    if term:
        found = notesindex.search(notes, term, version, args.all)
    else:
        found = notesindex.by_recency(notes if args.all else notesindex.active_notes(notes, version))
    if args.always:
        found = [n for n in found if n["surface"] == "always"]
    elif args.anchored:
        found = [n for n in found if n["surface"] == "anchored"]
    limit = args.limit or (notesindex.ALWAYS_CAP if (args.always or not term) else 5)
    if os.path.isfile(store.shard_path(out_dir, "notes")):  # without the shard nothing was searched
        args.hits = len(found[:limit])
    if args.json:
        json.dump({"query": term, "total": len(found), "notes": found[:limit]}, out, ensure_ascii=False)
        out.write("\n")
    else:
        for n in found[:limit]:
            out.write(notesindex.format_note(n, version) + "\n")
        if len(found) > limit:
            out.write("... %d more (use --limit)\n" % (len(found) - limit))
        if args.always and len(found) > notesindex.ALWAYS_CAP:
            out.write("warning: %d always notes exceed the cap of %d\n" % (len(found), notesindex.ALWAYS_CAP))
        if not found:
            out.write("no notes%s\n" % (" for '%s'" % term if term else ""))
    return 0 if found else 1


def run_binds(root, out_dir, args, out):
    """atlas binds: one `<ID> | <status> | <decision> | <path>` line per record; always exit 0. Returns the count."""
    try:
        version = (index.read_index(out_dir) or {}).get("oro_version")
    except (ValueError, OSError, AttributeError):
        version = None
    found = records.binds(root, args.module, version)
    if args.json:
        json.dump({"module": args.module, "records": found}, out, ensure_ascii=False)
        out.write("\n")
    else:
        for rec in found:
            out.write(records.format_line(rec) + "\n")
        if not found:
            out.write(records.NONE_LINE + "\n")
        if args.module and not any("/BR-" in r["id"] for r in found):
            out.write("no business rules (BR-n) found for module '%s'\n" % args.module)
    return len(found)


def run_check_doc(root, args, out):
    """atlas check-doc: 0 clean, 1 with one line per fault."""
    found = checkdoc.faults(root, args.file)
    if args.json:
        json.dump({"file": args.file, "faults": found}, out, ensure_ascii=False)
        out.write("\n")
    else:
        out.write("".join(f + "\n" for f in found) or "check-doc: ok\n")
    return 1 if found else 0


def index_state(root, out_dir, reasons=None):
    """'ok', 'stale' (usable), 'unusable' or 'missing', as telemetry reports it."""
    try:
        if not index.read_index(out_dir):
            return "missing"
        reasons = index.stale_reasons(root, out_dir) if reasons is None else reasons
    except (ValueError, OSError, AttributeError, TypeError):
        return "unusable"
    seen = {r for rs in reasons.values() for r in rs}
    return "unusable" if seen & index.HARD_REASONS else "stale" if seen else "ok"


def main(argv=None, out=None):
    record = out is None  # a caller that captures the output (review check) is not a query of the agent
    out = out or sys.stdout
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["build"]:
        return build.main(argv[1:])
    if argv[:1] == ["setup"]:
        from . import setup
        return setup.main(argv[1:])
    if argv[:1] == ["precommit"]:
        from . import precommit
        return precommit.main(argv[1:])
    if argv[:1] == ["adoption"]:
        from . import adoption
        sys.argv = ["aaxis-oro atlas adoption"] + argv[1:]
        return adoption.main()
    args = build_parser().parse_args(argv)
    args.cmd = CANONICAL.get(args.cmd, args.cmd)
    code, args.hits, reasons, root = 0, None, None, None
    try:
        root = require_project_root(args.project)
        out_dir = atlas_dir(root)
        if args.cmd == "migrate":
            return migrate.run(root, out)
        if migrate.pending(root):
            if migrate.may_auto_spawn(root) and not migrate.running(root):
                migrate.spawn(root)
            sys.stderr.write("atlas: the index is moving to .oro-ai/atlas; answering from the old index%s\n" % (
                " (migration failed %d times; run: %s)" % (migrate.failures(root)["count"], migrate.manual_command(root)) if migrate.gave_up(root) else ""))
        if args.cmd == "notes":
            code = run_notes(root, out_dir, args, out)
        elif args.cmd == "binds":
            args.hits = run_binds(root, out_dir, args, out)
        elif args.cmd == "check-doc":
            code = run_check_doc(root, args, out)
        elif args.cmd == "status":
            code = run_status(root, out_dir, out, args.json, args.quiet)
        else:
            used, code = _query(root, out_dir, args, out)
            reasons = index.stale_reasons(root, out_dir)
            line = index.stale_line(root, out_dir, reasons={n: r for n, r in reasons.items() if n in used})
            if line:
                sys.stderr.write(line + "\n")
        if record and args.cmd in QUERY_SUBS and args.hits is not None:  # it answered, even with nothing
            journal.mark_queried(root)
    except AtlasError as exc:
        sys.stderr.write("atlas: %s\n" % exc)
        code = 1
    except NotOroProject as exc:
        sys.stderr.write("aaxis-oro: %s\n" % exc)
        code = 64
    if record and root and args.cmd in REPORTED_SUBS:
        journal.log_command(args.cmd, query=args.cmd in QUERY_SUBS and args.hits is not None, hits=args.hits,
                            index_state=index_state(root, atlas_dir(root), reasons),
                            ok=code == 0 if args.cmd == "check-doc" else None)
    return code
