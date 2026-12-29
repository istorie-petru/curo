"""Where books, music and films live: each in its player's own files folder (MG-6, István 2026-12-29).

    music  -> <data>/plugins/curosound/files   (was libraries/Music, with MusicCache, MusicBin and MusicIncoming beside it)
    books  -> <data>/plugins/curoread/files    (was files/Collections/Books)
    films  -> <data>/plugins/curofinn/files    (was files/Collections/Videos)

Collections/Pictures and Collections/Photos become ordinary folders inside α at the same start (`fold_into_alpha`).
They are not in the Explorer: a book is found in Curoread and Curotrack, a song in Curosound, a film in Curofinn (István picked
that on 2026-12-29). The folders move once, by rename, at the first start of this version (`move_waiting`), each checked by a
list of every file with its size before and after and the hash of a sample. A move that cannot be a rename (another disk), or
whose new place already holds files, is not made: the old place is left as it is and the start says so in the log and the bell.
`python -m src.media_places check` shows what would move and changes nothing; `curo-ctl media check` runs it.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .log import get_logger

logger = get_logger(__name__)

PLAYERS = {"music": "curosound", "books": "curoread", "films": "curofinn"}
SAMPLE = 64  # files hashed before and after a move


def data_dir(db_path: str | Path) -> Path:
    return Path(db_path).expanduser().parent


def files_root(db_path: str | Path) -> Path:
    override = os.environ.get("CC_FILES_DIR", "").strip()
    return Path(override).expanduser() if override else data_dir(db_path) / "files"


def player_dir(db_path: str | Path, kind: str) -> Path:
    return data_dir(db_path) / "plugins" / PLAYERS[kind]


def place(db_path: str | Path, kind: str) -> Path:
    """The folder that holds a kind's own files: music, books or films."""
    return player_dir(db_path, kind) / "files"


def music_side(db_path: str | Path, name: str) -> Path:
    """Curosound's folders beside the music, never inside it, so nothing syncs them: cache, bin and incoming."""
    return player_dir(db_path, "music") / name


def moves(db_path: str | Path) -> list[tuple[str, Path, Path]]:
    """Every (kind, old, new) folder pair the move makes, in order."""
    data, files = data_dir(db_path), files_root(db_path)
    return [
        ("music", data / "libraries" / "Music", place(db_path, "music")),
        ("music", data / "libraries" / "MusicCache", music_side(db_path, "cache")),
        ("music", data / "libraries" / "MusicBin", music_side(db_path, "bin")),
        ("music", data / "libraries" / "MusicIncoming", music_side(db_path, "incoming")),
        ("books", files / "Collections" / "Books", place(db_path, "books")),
        ("films", files / "Collections" / "Videos", place(db_path, "films")),
    ]


@dataclass
class Step:
    kind: str
    old: Path
    new: Path
    files: int = 0
    size: int = 0
    action: str = ""  # move, nothing, refused
    why: str = ""
    sample: dict[str, str] = field(default_factory=dict)


def _listing(root: Path) -> dict[str, int]:
    """Every file under `root` (links not followed) with its size, by path relative to it."""
    out: dict[str, int] = {}
    for folder, dirs, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(folder) / name
            try:
                out[path.relative_to(root).as_posix()] = path.lstat().st_size
            except OSError:
                continue
    return out


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _empty(path: Path) -> bool:
    """Nothing there but Syncthing's own marker and folders that hold nothing."""
    if not path.exists():
        return True
    if path.is_symlink() or not path.is_dir():
        return False
    return not any(n for n in _listing(path) if not n.startswith(".stfolder"))


def _same_disk(old: Path, new: Path) -> bool:
    probe = new
    while not probe.exists():
        probe = probe.parent
    return os.stat(old).st_dev == os.stat(probe).st_dev


def plan(db_path: str | Path) -> list[Step]:
    """What the move would do, read only."""
    steps = []
    for kind, old, new in moves(db_path):
        step = Step(kind, old, new)
        if not old.exists() and not old.is_symlink():
            step.action, step.why = "nothing", "not there"
        elif old.is_symlink():  # a local build's link to its own folder: the link itself moves, what it points at stays
            if new.is_symlink() and new.resolve() == old.resolve():
                step.action, step.why = "nothing", "already linked there"
            elif new.exists() or new.is_symlink():
                step.action, step.why = "refused", f"{old} is a link and {new} is already there"
            else:
                step.action, step.why = "move", "the link"
        elif not _empty(new):
            step.action, step.why = "refused", f"{new} already holds files"
        elif not _same_disk(old, new):
            step.action, step.why = "refused", f"{old} is on another disk than {new}: a move would copy instead of rename"
        else:
            listing = _listing(old)
            step.files, step.size, step.action = len(listing), sum(listing.values()), "move"
        steps.append(step)
    return steps


def _move(step: Step) -> None:
    if step.old.is_symlink():
        step.new.parent.mkdir(parents=True, exist_ok=True)
        os.rename(step.old, step.new)
        return
    before = _listing(step.old)
    picked = random.Random(str(step.old)).sample(sorted(before), min(SAMPLE, len(before)))
    step.sample = {rel: _hash(step.old / rel) for rel in picked}
    step.new.parent.mkdir(parents=True, exist_ok=True)
    if step.new.exists():  # empty (checked in plan): Syncthing's marker at most
        for leftover in sorted(step.new.rglob("*"), reverse=True):
            leftover.rmdir() if leftover.is_dir() else leftover.unlink()
        step.new.rmdir()
    os.rename(step.old, step.new)
    after = _listing(step.new)
    wrong = [rel for rel, h in step.sample.items() if _hash(step.new / rel) != h]
    if after != before or wrong:  # cannot happen with a rename; if it does, the files go back where they were
        os.rename(step.new, step.old)
        raise OSError(f"{step.old}: the files after the move differ from before ({len(wrong)} hash, "
                      f"{len(set(before) ^ set(after))} names); left where it was")
    if step.kind == "books":  # the Explorer's cards for the books (files_tree): the books left the Explorer, their cards go
        for rel in after:
            if rel.endswith(".centry"):
                (step.new / rel).unlink(missing_ok=True)


# Rows that name a song by its full path (Curosound keeps songs, plays, favourites and lyrics by path). A moved folder makes
# them point at nothing ("That is no longer here"), so they follow the folder: the old prefix is swapped for the new one.
# Playlists, books and films keep paths relative to their folder and need nothing.
PATH_ROWS = {"music": (("music_tracks", "path"), ("music_plays", "path"), ("music_favourites", "path"), ("music_lyrics", "path"),
                       ("music_lyrics_state", "path"), ("music_changes", "path"), ("music_moves", "old"), ("music_moves", "new"))}


def _prefixes(old: Path) -> list[str]:
    """The ways the old folder may be spelled in a stored path: as named, and with links resolved."""
    out = [str(old)]
    try:
        real = str(old.parent.resolve() / old.name)
    except OSError:
        real = ""
    return out + ([real] if real and real not in out else [])


def repoint_rows(db_path: str | Path) -> int:
    """Swaps the old folder for the new one in every stored full path of a moved kind; safe to run at every start. A row that
    a scan already made again at the new path gives way to the old one, which keeps the song's id, plays and edits."""
    from . import db

    changed = 0
    try:
        with db.connect(Path(db_path), reuse_schema=True) as conn:
            for kind, old, new in moves(db_path):
                rows = PATH_ROWS.get(kind)
                if not rows or new != place(db_path, kind) or not new.exists():
                    continue
                for prefix in _prefixes(old):
                    for table, column in rows:
                        try:
                            cur = conn.execute(f"UPDATE OR REPLACE {table} SET {column} = ? || substr({column}, ?) "  # noqa: S608  names are ours
                                               f"WHERE {column} LIKE ? ESCAPE '\\'",
                                               (str(new), len(prefix) + 1, prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"))
                        except sqlite3.OperationalError:  # the plugin's table is not there (its database not made yet)
                            continue
                        changed += cur.rowcount
            conn.commit()
    except Exception:  # noqa: BLE001  the next start tries again
        logger.exception("Could not point the stored song paths at the moved music folder")
        return changed
    if changed:
        logger.info("Pointed %d stored paths at the moved media folders", changed)
    return changed


def move_waiting(db_path: str | Path) -> list[Step]:
    """Moves every folder still in its old place, once each; returns the steps (moved, refused or nothing)."""
    fold_into_alpha(db_path)
    steps = plan(db_path)
    todo = [s for s in steps if s.action == "move"]
    if not todo and not [s for s in steps if s.action == "refused"]:
        repoint_rows(db_path)  # a folder moved by an earlier start whose rows did not follow (6.0.0-dev before this fix)
        return steps
    from . import syncthing_service

    paused = syncthing_service.pause_paths(db_path, [s.old for s in todo])
    try:
        for step in todo:
            try:
                _move(step)
                logger.info("Moved %s (%d files, %d bytes) to %s", step.old, step.files, step.size, step.new)
            except OSError as exc:
                step.action, step.why = "refused", str(exc)
                logger.error("Not moved: %s", exc)
    finally:
        syncthing_service.repoint_paths(db_path, {s.old: s.new for s in todo if s.action == "move"}, paused)
    repoint_rows(db_path)
    refused = [s for s in steps if s.action == "refused"]
    if refused:
        _tell(db_path, refused)
    return steps


# Pictures and Photos were app folders beside α; they become ordinary folders inside it (István 2026-12-29). Their files move
# one by one, by rename; a song or video goes to Curofinn's folder instead, since no media live in α (D33).
INTO_ALPHA = ("Pictures", "Photos", "Maps")  # Maps: what Atlas left (István 2026-12-29: an ordinary folder that can be deleted)
VIDEOS_ASIDE = "Phone videos"


def _free(path: Path) -> Path:
    """`path`, or "name (2).ext", "name (3).ext"... when that is taken."""
    found, n = path, 1
    while found.exists() or found.is_symlink():
        n += 1
        found = path.with_name(f"{path.stem} ({n}){path.suffix}")
    return found


def fold_into_alpha(db_path: str | Path) -> dict[str, int]:
    """Moves what Collections/Pictures and Collections/Photos hold into α (Collections/Notes/Pictures, .../Photos), songs and
    videos into Curofinn's files folder; an empty old folder goes. A folder on another disk than α is left and said."""
    from . import volumes

    files = files_root(db_path)
    alpha = files / "Collections" / "Notes"
    done = {"files": 0, "videos": 0, "left": 0}
    for name in INTO_ALPHA:
        old = files / "Collections" / name
        if not old.is_dir() or old.is_symlink():
            continue
        alpha.mkdir(parents=True, exist_ok=True)
        if not _same_disk(old, alpha):
            done["left"] += 1
            logger.error("Not moved into α: %s is on another disk", old)
            continue
        for rel, _size in sorted(_listing(old).items()):
            src = old / rel
            if Path(rel).name.startswith(".st"):  # Syncthing's own marker and versions: not the user's files
                continue
            video = src.suffix.lower() in volumes.AUDIO_VIDEO
            dest = _free((place(db_path, "films") / VIDEOS_ASIDE / name / rel) if video else (alpha / name / rel))
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dest)
            done["videos" if video else "files"] += 1
        for folder, _dirs, _names in os.walk(old, topdown=False):  # the emptied folders go, deepest first
            marker = Path(folder) / ".stfolder"
            if marker.is_dir() and not any(marker.iterdir()):
                marker.rmdir()
            try:
                Path(folder).rmdir()
            except OSError:
                pass
    if done["files"] or done["videos"]:
        logger.info("Moved into α: %d files; %d songs and videos to Curofinn's folder", done["files"], done["videos"])
    return done


def _tell(db_path: str | Path, refused: list[Step]) -> None:
    body = "\n".join(f"{s.kind}: {s.why}" for s in refused)
    logger.warning("Media folders left in their old place:\n%s", body)
    try:
        from . import db, notifications

        with db.connect(Path(db_path), reuse_schema=True) as conn:
            notifications.problem(conn, "Some media folders could not move", body, key="media-places")
    except Exception:  # noqa: BLE001  the log has it
        logger.exception("Could not note the media folders in the bell")


def _report(steps: list[Step]) -> dict:
    return {"steps": [{"kind": s.kind, "from": str(s.old), "to": str(s.new), "files": s.files, "bytes": s.size, "action": s.action,
                       "why": s.why} for s in steps]}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("check", "move"):
        sys.stderr.write("usage: python -m src.media_places check|move <curo.sqlite>\n")
        return 2
    db_path = Path(argv[1])
    steps = plan(db_path) if argv[0] == "check" else move_waiting(db_path)
    sys.stdout.write(json.dumps(_report(steps), indent=1) + "\n")
    return 1 if any(s.action == "refused" for s in steps) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
