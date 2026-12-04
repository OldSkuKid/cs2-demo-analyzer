"""Command line interface: cs2a {ui,list,players,analyze,parse}."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _load(args):
    from .library import load_cached
    from .loader import load_demo

    def loader(p):
        return load_demo(p, source=args.source, tickrate=args.tickrate)
    if args.no_cache:
        return loader(args.demo)
    return load_cached(args.demo, loader)


def cmd_serve(args):
    from .server import main as serve
    serve(port=args.port or 8765, open_browser=not args.no_browser)


def cmd_list(args):
    from .library import default_demo_dir, list_demos
    folder = args.folder or default_demo_dir()
    demos = list_demos(folder)
    if not demos:
        print(f"No .dem/.zip files in {folder}")
    for d in demos:
        print(f"{d['modified']:%Y-%m-%d %H:%M}  {d['size_mb']:>7} MB  {d['map'] or '':12}  {d['path']}")


def cmd_players(args):
    from .report import analyze
    r = analyze(_load(args))
    for p in r["scoreboard"]:
        print(f"{p['steamid']}  {p['name']}")


def cmd_analyze(args):
    from .report import analyze, format_text, to_json
    r = analyze(_load(args), player=args.player)
    if args.out:
        Path(args.out).write_text(to_json(r), encoding="utf-8")
        print(f"wrote {args.out}", file=sys.stderr)
    print(to_json(r) if args.json else format_text(r))


def cmd_parse(args):
    """Phase 1 raw dump: every event table (and optionally tick data) to parquet/csv."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    data = _load(args)
    for name, df in data.events.items():
        if df is not None and len(df):
            _write(df, out / name, args.format)
    if data.round_teams is not None:
        _write(data.round_teams, out / "round_teams", args.format)
    if args.ticks:
        from .loader import extract_ticks
        _write(extract_ticks(args.demo), out / "ticks", args.format)
    print(f"wrote tables to {out}")


def _write(df, stem, fmt):
    if fmt == "parquet":
        df.to_parquet(str(stem) + ".parquet", index=False)
    else:
        df.to_csv(str(stem) + ".csv", index=False, encoding="utf-8-sig")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cs2a", description="Local CS2 demo timing analyzer")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def demo_args(p):
        p.add_argument("demo", help=".dem file or Perfect World .zip")
        p.add_argument("--source", help="override platform detection (perfectworld, 5e, faceit, valve)")
        p.add_argument("--tickrate", type=float, default=None)
        p.add_argument("--no-cache", action="store_true")

    for name in ("serve", "ui"):
        p = sub.add_parser(name, help="start the app and open it in your browser" + (" (alias of serve)" if name == "ui" else ""))
        p.add_argument("--port", type=int)
        p.add_argument("--no-browser", action="store_true")
        p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("list", help="list demos in a folder (default: Perfect World folder)")
    p.add_argument("folder", nargs="?")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("players", help="list players in a demo")
    demo_args(p)
    p.set_defaults(fn=cmd_players)
    p = sub.add_parser("analyze", help="timing insights for a player")
    demo_args(p)
    p.add_argument("--player", "-p", help="name, part of name, or steamid64")
    p.add_argument("--out", "-o", help="write JSON report here")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.set_defaults(fn=cmd_analyze)
    p = sub.add_parser("parse", help="dump raw event tables (Phase 1)")
    demo_args(p)
    p.add_argument("--out", "-o", required=True)
    p.add_argument("--ticks", action="store_true", help="also dump full tick data (large)")
    p.add_argument("--format", choices=["csv", "parquet"], default="csv")
    p.set_defaults(fn=cmd_parse)
    args = ap.parse_args(argv)
    try:
        args.fn(args)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
