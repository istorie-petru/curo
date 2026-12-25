"""Bringing old Curodav's data into Curo, one plugin at a time, never changing the old data.

`curo-ctl import --from /srv/curodav` opens old Curodav's database read-only (SQLite `mode=ro`) and lets each enabled
plugin that has an importer copy what it owns into its own database and files. Every run can be a dry run: the same import
into a throwaway copy of Curo's data folder, ending in the same report, so nothing in the real Curo changes either.

A plugin's importer is `importer(ctx, old) -> Report`. It must be safe to run again (an item already brought is skipped,
matched by the old uid), so the import can grow phase by phase and be repeated on the final switch.
"""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from .config import Settings
from .log import get_logger

logger = get_logger(__name__)

OLD_DB_NAMES = ("curodav.sqlite",)


@dataclass
class Report:
    """What one importer did: counts per kind brought, kinds skipped as already there, and things it could not place."""
    plugin: str
    brought: dict[str, int] = field(default_factory=dict)
    already: dict[str, int] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def count(self, kind: str, n: int = 1) -> None:
        self.brought[kind] = self.brought.get(kind, 0) + n

    def skip(self, kind: str, n: int = 1) -> None:
        self.already[kind] = self.already.get(kind, 0) + n

    def problem(self, text: str) -> None:
        self.problems.append(text)

    def lines(self) -> list[str]:
        out = [f"{self.plugin}:"]
        for kind, n in sorted(self.brought.items()):
            out.append(f"  {kind}: {n} brought")
        for kind, n in sorted(self.already.items()):
            out.append(f"  {kind}: {n} already there")
        out.extend(f"  problem: {p}" for p in self.problems)
        if len(out) == 1:
            out.append("  nothing to bring")
        return out


@dataclass(frozen=True)
class OldCurodav:
    """Old Curodav's data folder, read-only."""
    folder: Path

    @property
    def db_path(self) -> Path:
        for name in OLD_DB_NAMES:
            if (self.folder / name).is_file():
                return self.folder / name
        raise FileNotFoundError(f"no old Curodav database in {self.folder}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def has_table(self, conn: sqlite3.Connection, name: str) -> bool:
        return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None

    def file(self, relative: str) -> Path:
        """A file under the old data folder; refuses paths that leave it."""
        path = (self.folder / relative).resolve()
        if self.folder.resolve() not in path.parents and path != self.folder.resolve():
            raise ValueError(f"{relative} is outside the old data folder")
        return path


def run(settings: Settings, old_folder: Path, dry_run: bool = True, only: set[str] | None = None,
        installed=None) -> list[Report]:
    """Runs every enabled plugin's importer (or only those named) and returns their reports."""
    from .app import prepare
    from .contract import discover

    old = OldCurodav(Path(old_folder))
    old.db_path  # fails early with a clear message
    installed = discover() if installed is None else installed
    work = settings
    temp = None
    if dry_run:
        temp = Path(tempfile.mkdtemp(prefix="curo-dry-"))
        if settings.data_dir.exists():
            shutil.copytree(settings.data_dir, temp / "data", ignore=shutil.ignore_patterns("backups"))
        work = Settings(data_dir=temp / "data", host=settings.host, port=settings.port, forced_plugins=settings.forced_plugins)
    try:
        runtime = prepare(work, installed)
        reports = []
        for key in sorted(runtime.enabled()):
            plugin = runtime.plugins[key]
            if plugin.importer is None or (only and key not in only):
                continue
            report = plugin.importer(runtime.contexts[key], old)
            reports.append(report)
            logger.info("import %s (%s): %s", key, "dry run" if dry_run else "real", "; ".join(report.lines()[1:]))
        return reports
    finally:
        if temp is not None:
            shutil.rmtree(temp, ignore_errors=True)
