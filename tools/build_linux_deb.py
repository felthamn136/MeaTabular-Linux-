"""Build an Ubuntu/Debian package whose dependencies are installed by APT."""

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "meatabular-bp"
DEPENDENCIES = (
    "python3 (>= 3.10)",
    "python3-tk",
    "python3-bleak",
    "python3-dbus-fast",
    "python3-terminaltables",
    "python3-reportlab (>= 4)",
    "python3-reportlab (<< 6)",
    "python3-pil (>= 10)",
    "python3-pil (<< 14)",
    "python3-pil.imagetk",
    "fonts-dejavu-core",
    "xdg-utils",
    "evince",
    "pulseaudio-utils",
    "espeak-ng",
    "bluez",
    "dbus",
)
ASSETS = (
    "app_version.txt",
    "arm.png",
    "heart.png",
    "report_logo.png",
    "mea_tabula_dashboard.png",
    "mea_tabula_application_icon.png",
    "audiocheck.net_pinknoise.wav",
    "reading_chime.wav",
    "user_guide.zip",
)


def build(output_directory):
    source_version = (ROOT / "bp_app/assets/app_version.txt").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*(?:-[A-Za-z0-9.]+)?", source_version):
        raise ValueError(f"Unsupported application version: {source_version!r}")
    version = source_version.replace("-", "~", 1)
    output_directory = Path(output_directory).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    output = output_directory / f"{PACKAGE}_{version}_all.deb"

    with tempfile.TemporaryDirectory(prefix="meatabular-deb-") as directory:
        staging = Path(directory)
        control = staging / "DEBIAN"
        control.mkdir()
        (control / "control").write_text(
            f"Package: {PACKAGE}\n"
            f"Version: {version}\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Maintainer: MeaTabular contributors\n"
            f"Depends: {', '.join(DEPENDENCIES)}\n"
            "Description: Local blood pressure readings and reports\n"
            " A desktop application for recording and reviewing blood pressure readings.\n",
            encoding="utf-8",
        )
        app = staging / "usr/share/meatabular-bp"
        app.mkdir(parents=True)
        for name in ("bp_app", "deviceSpecific"):
            destination = app / name
            destination.mkdir()
            for source in (ROOT / name).glob("*.py"):
                shutil.copy2(source, destination / source.name)
        assets = app / "bp_app/assets"
        assets.mkdir()
        for name in ASSETS:
            shutil.copy2(ROOT / "bp_app/assets" / name, assets / name)
        for name in ("bp_test_display.py", "omblepy.py", "sharedDriver.py", "requirements-piper.txt"):
            shutil.copy2(ROOT / name, app / name)

        binary = staging / "usr/bin/meatabular-bp"
        binary.parent.mkdir(parents=True)
        binary.write_text(
            '#!/bin/sh\nexec /usr/bin/python3 /usr/share/meatabular-bp/bp_test_display.py "$@"\n',
            encoding="utf-8",
        )
        binary.chmod(0o755)
        applications = staging / "usr/share/applications"
        applications.mkdir(parents=True)
        (applications / "meatabular-bp.desktop").write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=MeaTabular BP\n"
            "Comment=Record and review blood pressure readings\n"
            "Exec=meatabular-bp\n"
            "Icon=/usr/share/meatabular-bp/bp_app/assets/mea_tabula_application_icon.png\n"
            "Terminal=false\n"
            "Categories=Office;MedicalSoftware;\n",
            encoding="utf-8",
        )
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(staging), str(output)], check=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", nargs="?", default="dist", help="Directory for the generated package")
    args = parser.parse_args()
    print(build(args.output_directory))
