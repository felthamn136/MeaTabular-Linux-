import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.build_linux_deb import ROOT, build


@unittest.skipUnless(shutil.which("dpkg-deb"), "dpkg-deb is required")
class LinuxPackageTests(unittest.TestCase):
    def test_package_contains_runtime_assets_and_declares_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            package = build(folder)
            depends = subprocess.check_output(
                ["dpkg-deb", "--field", str(package), "Depends"], text=True,
            )
            for name in (
                "python3-tk", "python3-bleak", "python3-dbus-fast", "python3-terminaltables", "python3-reportlab",
                "python3-pil.imagetk", "fonts-dejavu-core", "xdg-utils", "evince",
                "pulseaudio-utils", "espeak-ng", "bluez",
            ):
                with self.subTest(dependency=name):
                    self.assertIn(name, depends)

            extracted = folder / "extracted"
            subprocess.run(["dpkg-deb", "--extract", str(package), str(extracted)], check=True)
            app = extracted / "usr/share/meatabular-bp"
            self.assertEqual(
                (app / "bp_app/assets/reading_chime.wav").read_bytes(),
                (ROOT / "bp_app/assets/reading_chime.wav").read_bytes(),
            )
            for name in (
                "bp_app/assets/user_guide.zip",
                "deviceSpecific/hem-7600t.py",
                "omblepy.py",
                "sharedDriver.py",
                "requirements-piper.txt",
            ):
                self.assertTrue((app / name).is_file(), name)
            self.assertTrue((extracted / "usr/bin/meatabular-bp").stat().st_mode & 0o111)
            self.assertTrue((extracted / "usr/share/applications/meatabular-bp.desktop").is_file())
            result = subprocess.run(
                [sys.executable, str(app / "bp_test_display.py"), "--help"],
                cwd=folder, capture_output=True, text=True, check=True,
            )
            self.assertIn("--omblepy", result.stdout)

    def test_invalid_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "bp_app/assets"
            assets.mkdir(parents=True)
            (assets / "app_version.txt").write_text("../invalid", encoding="utf-8")
            with patch("tools.build_linux_deb.ROOT", root), self.assertRaises(ValueError):
                build(root / "output")


if __name__ == "__main__":
    unittest.main()
