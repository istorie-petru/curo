"""curo-ctl: the one command for running and looking after Curo on a server.

    curo-ctl run                      start the web app (127.0.0.1 only until sign-in exists, phase 1)
    curo-ctl plugins                  list plugins and their switches
    curo-ctl plugins on|off KEY       switch one plugin
    curo-ctl import --from DIR        dry run of bringing old Curodav's data in (add --real to keep it, --only KEY to limit)
    curo-ctl doctor                   checks the data folder, databases and migrations
    curo-ctl version

It is called curo-ctl and keeps its data in its own folder (CURO_DATA, /srv/curo on a server), so it never touches old
Curodav's curodav-ctl or /srv/curodav while both run side by side.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import Settings, load_settings

# Sign-in arrives with the curodav core (phase 1). Until then the app refuses to listen on anything but loopback.
SIGN_IN_READY = False
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _runtime(settings: Settings):
    from .app import prepare
    from .contract import discover

    return prepare(settings, discover())


def cmd_run(settings: Settings, args) -> int:
    if settings.host not in LOOPBACK and not SIGN_IN_READY:
        print(f"Refusing to listen on {settings.host}: Curo has no sign-in yet. Use 127.0.0.1.", file=sys.stderr)
        return 2
    import uvicorn

    from .app import create_app

    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="info")
    return 0


def cmd_plugins(settings: Settings, args) -> int:
    from .contract import PluginError

    runtime = _runtime(settings)
    if args.action:
        if not args.key:
            print("Name the plugin: curo-ctl plugins on KEY", file=sys.stderr)
            return 2
        try:
            runtime.switch(args.key, args.action == "on")
        except PluginError as exc:
            print(exc, file=sys.stderr)
            return 1
    on = runtime.enabled()
    if not runtime.plugins:
        print("No plugins installed.")
    for key, plugin in runtime.plugins.items():
        needs = f" (needs {', '.join(plugin.needs)})" if plugin.needs else ""
        print(f"{'on ' if key in on else 'off'}  {key:<12} {plugin.name}{needs}")
    return 0


def cmd_import(settings: Settings, args) -> int:
    from . import importer

    reports = importer.run(settings, Path(args.source), dry_run=not args.real, only=set(args.only) if args.only else None)
    print("Dry run: nothing was kept." if not args.real else "Import done.")
    if not reports:
        print("No enabled plugin has an importer yet.")
    for report in reports:
        print("\n".join(report.lines()))
    return 1 if any(r.problems for r in reports) else 0


def cmd_doctor(settings: Settings, args) -> int:
    from . import migrations
    from .shell import schema as shell_schema

    problems = []
    try:
        runtime = _runtime(settings)
    except Exception as exc:  # report anything, never a traceback
        print(f"Could not start: {exc}", file=sys.stderr)
        return 1
    with runtime.shell() as conn:
        if migrations.pending(conn, shell_schema.SERIES):
            problems.append("shell has pending migrations")
    for key in sorted(runtime.enabled()):
        ctx = runtime.contexts[key]
        with ctx.connect() as conn:
            if migrations.pending(conn, ctx.plugin.migrations):
                problems.append(f"{key} has pending migrations")
    print(f"Data folder: {settings.data_dir}")
    print(f"Plugins on: {', '.join(sorted(runtime.enabled())) or 'none'}")
    for p in problems:
        print(f"problem: {p}")
    print("All good." if not problems else f"{len(problems)} problem(s).")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="curo-ctl", description="Run and look after Curo.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run")
    plugins = sub.add_parser("plugins")
    plugins.add_argument("action", nargs="?", choices=["on", "off"])
    plugins.add_argument("key", nargs="?")
    imp = sub.add_parser("import")
    imp.add_argument("--from", dest="source", required=True)
    imp.add_argument("--real", action="store_true")
    imp.add_argument("--only", action="append")
    sub.add_parser("doctor")
    sub.add_parser("version")
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.command == "version":
        print(__version__)
        return 0
    return {"run": cmd_run, "plugins": cmd_plugins, "import": cmd_import, "doctor": cmd_doctor}[args.command](settings, args)


if __name__ == "__main__":
    raise SystemExit(main())
