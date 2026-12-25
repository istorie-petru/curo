"""Where Curo keeps its data and how it listens, read once from the environment.

Curo keeps everything under one data folder: the shell's own database (`curo.sqlite`), one folder per plugin
(`plugins/<key>/` with its database and its files) and the backups. It is a different folder from old Curodav's
(~/.curodav, /srv/curodav), so both can run side by side on one server until the switch.

    CURO_DATA   the data folder (default ~/.curo)
    CURO_HOST   address to listen on (default 127.0.0.1)
    CURO_PORT   port (default 8300; old Curodav uses 8000 and previews 8100+)
    CURO_PLUGINS  comma separated plugin keys forced on, for development and tests
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PORT = 8300


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT
    forced_plugins: frozenset[str] = field(default_factory=frozenset)

    @property
    def shell_db(self) -> Path:
        return self.data_dir / "curo.sqlite"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    def plugin_dir(self, key: str) -> Path:
        return self.data_dir / "plugins" / key


def load_settings(env: dict[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    data = Path(env.get("CURO_DATA") or Path.home() / ".curo").expanduser()
    forced = frozenset(k.strip() for k in (env.get("CURO_PLUGINS") or "").split(",") if k.strip())
    return Settings(data_dir=data, host=env.get("CURO_HOST") or "127.0.0.1", port=int(env.get("CURO_PORT") or DEFAULT_PORT),
                    forced_plugins=forced)
