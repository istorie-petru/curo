"""Builds Curo's .deb packages and a signed apt repository without dpkg, debhelper or reprepro (an Arch machine has none).

    python3 deb.py WHEEL OUT --key FINGERPRINT

The packages follow packaging/debian/control and its .install files; the wheel is pure Python, so its files go to
/usr/lib/python3/dist-packages and its console scripts to /usr/bin. OUT gets the layout apt reads:
pool/main/*.deb, dists/stable/main/binary-{all,amd64,arm64}/Packages(.gz), dists/stable/Release, InRelease and Release.gpg.
"""

from __future__ import annotations

import argparse
import configparser
import glob
import gzip
import hashlib
import io
import os
import re
import subprocess
import tarfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parents[1]
DEBIAN = HERE.parent / "debian"
EPOCH = int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))
# What dh_python3 would write for ${python3:Depends}; the rest of the substitutions as debhelper fills them.
SUBST = {"${misc:Depends}": "", "${python3:Depends}": "python3 (>= 3.11)"}


def stanzas(text: str) -> list[dict[str, str]]:
    out, cur, key = [], {}, None
    for line in text.splitlines() + [""]:
        if not line.strip():
            if cur:
                out.append(cur)
            cur, key = {}, None
        elif line[0] in " \t" and key:
            cur[key] += "\n" + line
        else:
            key, _, value = line.partition(":")
            cur[key] = value.strip()
    return out


def depends(value: str, version: str) -> str:
    for k, v in SUBST.items():
        value = value.replace(k, v)
    value = value.replace("${binary:Version}", version)
    parts = [p.strip() for p in value.replace("\n", " ").split(",")]
    return ", ".join(p for p in parts if p)


def add(tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    for i in range(1, name.count("/") + 1):  # the folders on the way, once each
        folder = "./" + "/".join(name.split("/")[:i])
        if folder not in tar.getnames():
            info = tarfile.TarInfo(folder)
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, EPOCH
            tar.addfile(info)
    info = tarfile.TarInfo("./" + name)
    info.size, info.mode, info.mtime = len(data), mode, EPOCH
    tar.addfile(info, io.BytesIO(data))


def wheel_files(wheel: Path) -> dict[str, tuple[bytes, int]]:
    files: dict[str, tuple[bytes, int]] = {}
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            if ".dist-info/" in name and not name.endswith(("METADATA", "entry_points.txt", "LICENSE", "top_level.txt")):
                continue
            files[f"usr/lib/python3/dist-packages/{name}"] = (z.read(name), 0o644)
        points = [n for n in z.namelist() if n.endswith(".dist-info/entry_points.txt")]
        if points:
            cp = configparser.ConfigParser()
            cp.read_string(z.read(points[0]).decode())
            for script, target in (cp["console_scripts"].items() if cp.has_section("console_scripts") else []):
                module, func = target.split(":")
                body = f"#!/usr/bin/python3\nimport sys\nfrom {module} import {func}\nsys.exit({func}())\n"
                files[f"usr/bin/{script}"] = (body.encode(), 0o755)
    return files


def install_files(package: str) -> dict[str, tuple[bytes, int]]:
    files: dict[str, tuple[bytes, int]] = {}
    path = DEBIAN / f"{package}.install"
    for line in path.read_text().splitlines() if path.exists() else []:
        if not line.strip():
            continue
        pattern, dest = line.split()
        for src in sorted(glob.glob(str(DESKTOP / pattern))):
            files[dest.rstrip("/") + "/" + Path(src).name] = (Path(src).read_bytes(), 0o644)
    return files


def build_deb(fields: dict[str, str], files: dict[str, tuple[bytes, int]], version: str, out: Path) -> Path:
    data_buf = io.BytesIO()
    with tarfile.open(fileobj=data_buf, mode="w:xz", format=tarfile.GNU_FORMAT) as tar:
        for name in sorted(files):
            add(tar, name, *files[name])
    md5 = "".join(f"{hashlib.md5(files[n][0]).hexdigest()}  {n}\n" for n in sorted(files))
    size_kb = sum(len(d) for d, _ in files.values()) // 1024 + 1
    control = {"Package": fields["Package"], "Version": version, "Architecture": fields["Architecture"],
               "Maintainer": SOURCE["Maintainer"], "Installed-Size": str(size_kb), "Section": SOURCE["Section"],
               "Priority": SOURCE["Priority"], "Homepage": "https://github.com/istorie-petru/curodesk"}
    for key in ("Depends", "Suggests", "Provides", "Replaces", "Breaks"):
        if key in fields:
            control[key] = depends(fields[key], version)
    control["Description"] = fields["Description"]
    text = "".join(f"{k}: {v}\n" for k, v in control.items())
    ctl_buf = io.BytesIO()
    with tarfile.open(fileobj=ctl_buf, mode="w:xz", format=tarfile.GNU_FORMAT) as tar:
        add(tar, "control", text.encode())
        add(tar, "md5sums", md5.encode())
    deb = out / f"{fields['Package']}_{version}_{fields['Architecture']}.deb"
    members = [("debian-binary", b"2.0\n"), ("control.tar.xz", ctl_buf.getvalue()), ("data.tar.xz", data_buf.getvalue())]
    with deb.open("wb") as f:  # an ar archive, as dpkg-deb writes it
        f.write(b"!<arch>\n")
        for name, data in members:
            f.write(f"{name:<16}{EPOCH:<12}0     0     100644  {len(data):<10}`\n".encode())
            f.write(data + (b"\n" if len(data) % 2 else b""))
    return deb


ARCHES = ("all", "amd64", "arm64")  # every package is "all"; apt on a PC asks for binary-amd64, so each list holds them all


def index(repo: Path, debs: list[tuple[Path, str]], key: str) -> None:
    entries = []
    for deb, control in debs:
        data = deb.read_bytes()
        entries.append(control.rstrip("\n") + f"\nFilename: {deb.relative_to(repo)}\nSize: {len(data)}\n"
                       f"MD5sum: {hashlib.md5(data).hexdigest()}\nSHA256: {hashlib.sha256(data).hexdigest()}\n")
    packages = "\n".join(entries).encode()
    for arch in ARCHES:
        binary = repo / f"dists/stable/main/binary-{arch}"
        binary.mkdir(parents=True, exist_ok=True)
        (binary / "Packages").write_bytes(packages)
        (binary / "Packages.gz").write_bytes(gzip.compress(packages, mtime=EPOCH))
    sums = {"MD5Sum": hashlib.md5, "SHA256": hashlib.sha256}
    lines = ["Origin: Curo", "Label: Curo", "Suite: stable", "Codename: stable", "Architectures: " + " ".join(ARCHES),
             "Components: main", "Description: Curo for GNOME",
             "Date: " + time.strftime("%a, %d %b %Y %H:%M:%S UTC", time.gmtime(EPOCH))]
    for title, fn in sums.items():
        lines.append(f"{title}:")
        for f in (f"main/binary-{a}/Packages{z}" for a in ARCHES for z in ("", ".gz")):
            blob = (repo / "dists/stable" / f).read_bytes()
            lines.append(f" {fn(blob).hexdigest()} {len(blob)} {f}")
    release = repo / "dists/stable/Release"
    release.write_text("\n".join(lines) + "\n")
    for path in ("InRelease", "Release.gpg"):
        (repo / "dists/stable" / path).unlink(missing_ok=True)
    gpg = ["gpg", "--batch", "--yes", "--local-user", key, "--digest-algo", "SHA256"]
    subprocess.run([*gpg, "--clearsign", "-o", str(release.with_name("InRelease")), str(release)], check=True)
    subprocess.run([*gpg, "--armor", "--detach-sign", "-o", str(release.with_name("Release.gpg")), str(release)], check=True)


SOURCE: dict[str, str] = {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("wheel", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--key", required=True)
    args = ap.parse_args()
    version = re.match(r"[^-]+-([^-]+)-", args.wheel.name).group(1) + "-1"
    source, *packages = stanzas((DEBIAN / "control").read_text())
    SOURCE.update(source)
    pool = args.out / "pool/main"
    pool.mkdir(parents=True, exist_ok=True)
    built = []
    for fields in packages:
        files = install_files(fields["Package"])
        if fields["Package"] == "curo-desktop":
            files |= wheel_files(args.wheel)
            files["usr/lib/systemd/user/curo-desktop.service"] = ((DESKTOP / "data/curo-desktop.service").read_bytes(), 0o644)
        deb = build_deb(fields, files, version, pool)
        with tarfile.open(fileobj=io.BytesIO(_member(deb, "control.tar.xz"))) as t:
            control = t.extractfile("./control").read().decode()
        built.append((deb, control))
        print(deb)
    index(args.out, built, args.key)


def _member(deb: Path, want: str) -> bytes:
    data, pos = deb.read_bytes(), 8
    while pos < len(data):
        name, size = data[pos:pos + 16].decode().strip(), int(data[pos + 48:pos + 58].decode())
        if name == want:
            return data[pos + 60:pos + 60 + size]
        pos += 60 + size + size % 2
    raise KeyError(want)


if __name__ == "__main__":
    main()
