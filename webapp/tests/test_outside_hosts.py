"""QA-6 (Q5 Nothing leaves unasked): every host the server's code names is listed in src/outside_hosts.py, with its job."""

import re
from pathlib import Path

from src import outside_hosts

SRC = Path(__file__).resolve().parents[1] / "src"
ADDRESS = re.compile(r"https?://([a-zA-Z0-9.-]+\.[a-z]{2,})")


def test_every_host_named_in_the_code_is_listed():
    named = {}
    for path in SRC.rglob("*.py"):
        for host in ADDRESS.findall(path.read_text(encoding="utf-8")):
            named.setdefault(host.lower(), path.relative_to(SRC).as_posix())
    unknown = {h: where for h, where in named.items() if not outside_hosts.job(h) and h not in outside_hosts.NAMED_ONLY}
    assert unknown == {}, "list these in src/outside_hosts.py (CONTACTED with its job, or NAMED_ONLY)"


def test_the_cover_hosts_are_listed_too():
    from src.plugins.curotrack import media_metadata

    for host in media_metadata.COVER_HOSTS + media_metadata.COVER_HOST_SUFFIXES:
        assert outside_hosts.job(host.lstrip(".") if not host.startswith(".") else "x" + host), host
