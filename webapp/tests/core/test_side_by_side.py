"""L7.3: tests run side by side: no test takes a fixed port or writes to a fixed place that another test, or another run, could
hold at the same time (check.sh and the cloud run them with -n)."""

from __future__ import annotations

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
SHARED = (
    re.compile(r"\.bind\(\(\s*[\"'][^\"']*[\"']\s*,\s*[1-9]"),  # a socket on a fixed port (0 lets the system choose)
    re.compile(r"\bport\s*=\s*[1-9][0-9]{3,4}\b(?!.*(url|URL|Url))"),  # a server started on a fixed port
    re.compile(r"(open|Path)\(\s*[\"']/tmp/[^\"']+[\"']\s*(,\s*[\"'][wa]|\)\s*\.(write_|mkdir|touch))"),  # a file written at a fixed place
)


def test_no_test_takes_a_fixed_port_or_a_fixed_file():
    found = [f"{p.relative_to(TESTS)}:{n}: {line.strip()[:90]}" for p in sorted(TESTS.rglob("*.py")) if p.name != Path(__file__).name
             for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if any(r.search(line) for r in SHARED)]
    assert not found, "use tmp_path and port 0:\n" + "\n".join(found)
