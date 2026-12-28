import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.build_linux_appimage import ASSETS, copy_application, copy_runtime, verified_voice


class LinuxAppImageTests(unittest.TestCase):
    def test_voice_requires_expected_bytes_and_model_card(self):
        with tempfile.TemporaryDirectory() as folder:
            voices = Path(folder)
            (voices / "voice").write_bytes(b"tested")
            hashes = {"voice": hashlib.sha256(b"tested").hexdigest()}
            with patch("tools.build_linux_appimage.VOICE_HASHES", hashes):
                with self.assertRaises(FileNotFoundError):
                    verified_voice(voices)
                (voices / "MODEL_CARD").write_text("model notice", encoding="utf-8")
                verified_voice(voices)
                (voices / "voice").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    verified_voice(voices)

    def test_application_copy_excludes_unlisted_local_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            for package in ("bp_app", "deviceSpecific"):
                (source / package).mkdir(parents=True)
                (source / package / "__init__.py").touch()
            assets = source / "bp_app/assets"
            assets.mkdir()
            for name in ASSETS:
                (assets / name).touch()
            for name in ("bp_test_display.py", "omblepy.py", "sharedDriver.py", "requirements-piper.txt"):
                (source / name).touch()
            (source / "bp_app/private.sqlite3").write_text("private", encoding="utf-8")
            (assets / "private.sqlite3").write_text("private", encoding="utf-8")
            destination = root / "appdir"
            with patch("tools.build_linux_appimage.ROOT", source):
                copy_application(destination)
            app = destination / "usr/share/meatabular-bp"
            self.assertTrue((app / "bp_test_display.py").is_file())
            self.assertTrue((app / "bp_app/assets/reading_chime.wav").is_file())
            self.assertFalse(list(app.rglob("*.sqlite3")))

    def test_runtime_rejects_external_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "runtime"
            (runtime / "bin").mkdir(parents=True)
            (runtime / "lib").mkdir()
            (runtime / "bin/python3").write_text("not executed", encoding="utf-8")
            (runtime / "lib/external").symlink_to("/etc")
            with self.assertRaisesRegex(ValueError, "external symlink"):
                copy_runtime(root / "appdir", runtime, Path("/unused"))


if __name__ == "__main__":
    unittest.main()
