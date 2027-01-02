"""scripts/seed_preview_plugins.py (WS-2): the preview's Feeds, Tracker, Music and Money data, run for real against a temp
database, so a change that breaks it shows here and not on the next preview start."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_MODULES = "notebook,library,pineart,finance,academic,teaching,captures,accounts,texign"


def _run(script: str, db: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CC_", "CURODAV_"))}
    env.update(CC_MODULES=_MODULES, CC_SKIP_AUTH="1", PYTHONPATH=str(_SCRIPTS.parent / "src"))
    return subprocess.run([sys.executable, str(_SCRIPTS / script), str(db), "--force"], capture_output=True, text=True, env=env, check=False,
                          cwd=_SCRIPTS.parent, timeout=240)


def test_money_gets_accounts_tagged_spending_and_a_limit_once(tmp_path):
    db = tmp_path / "preview.sqlite"
    assert _run("seed_preview.py", db).returncode == 0
    first = _run("seed_preview_plugins.py", db)
    assert first.returncode == 0, first.stderr[-800:]
    purse = next((tmp_path / "plugins" / "purse").glob("*.sqlite"))
    count = lambda sql: sqlite3.connect(purse).execute(sql).fetchone()[0]
    assert count("SELECT COUNT(*) FROM finance_accounts") == 2
    made = count("SELECT COUNT(*) FROM finance_transactions")
    assert made >= 12 and count("SELECT COUNT(*) FROM finance_limits") == 1
    tagged = sqlite3.connect(db).execute("SELECT COUNT(*) FROM object_labels WHERE object_type = 'transaction'").fetchone()[0]
    assert tagged >= 10  # the tags exist before the transactions are made, so they stay on them
    assert _run("seed_preview_plugins.py", db).returncode == 0
    assert count("SELECT COUNT(*) FROM finance_transactions") == made
