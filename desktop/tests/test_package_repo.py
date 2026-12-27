"""packaging/repo/deb.py: the .deb packages and apt lists Curo builds without dpkg follow packaging/debian/control."""

import importlib.util
import io
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deb", ROOT / "packaging/repo/deb.py")
deb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deb)


def test_control_gives_three_packages_and_their_relations():
    source, *packages = deb.stanzas((ROOT / "packaging/debian/control").read_text())
    assert [p["Package"] for p in packages] == ["curo-desktop", "curo-notes", "curo-library"]
    notes = packages[1]
    assert deb.depends(notes["Depends"], "6.0-1").startswith("curo-desktop (= 6.0-1), python3-gi")
    assert "${" not in deb.depends(packages[0]["Depends"], "6.0-1") and "python3 (>= 3.11)" in deb.depends(packages[0]["Depends"], "6.0-1")


def test_a_deb_is_an_ar_archive_dpkg_reads(tmp_path):
    wheel = tmp_path / "curo_desktop-6.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as z:
        z.writestr("curo_desktop/__init__.py", "")
        z.writestr("curo_desktop-6.0.dist-info/entry_points.txt", "[console_scripts]\ncuro = curo_desktop.cli:main\n")
        z.writestr("curo_desktop-6.0.dist-info/RECORD", "")
    source, desktop, *_ = deb.stanzas((ROOT / "packaging/debian/control").read_text())
    deb.SOURCE.update(source)
    files = deb.install_files("curo-desktop") | deb.wheel_files(wheel)
    assert files["usr/bin/curo"][1] == 0o755 and "from curo_desktop.cli import main" in files["usr/bin/curo"][0].decode()
    assert "usr/share/applications/org.curo.Secretary.desktop" in files
    assert not any(name.endswith("RECORD") for name in files), "dpkg keeps its own list of files"
    built = deb.build_deb(desktop, files, "6.0-1", tmp_path)
    assert built.name == "curo-desktop_6.0-1_all.deb" and built.read_bytes().startswith(b"!<arch>\ndebian-binary   ")
    with tarfile.open(fileobj=io.BytesIO(deb._member(built, "control.tar.xz"))) as t:
        control = t.extractfile("./control").read().decode()
    assert "Package: curo-desktop\nVersion: 6.0-1\nArchitecture: all\n" in control
    with tarfile.open(fileobj=io.BytesIO(deb._member(built, "data.tar.xz"))) as t:
        assert "./usr/lib/python3/dist-packages/curo_desktop/__init__.py" in t.getnames()
