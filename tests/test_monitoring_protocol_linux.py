import io
import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bp_app.monitoring_protocol_view import (
    MonitoringProtocolDialog, discover_linux_voices, piper_installation,
)


@unittest.skipIf(os.name == "nt", "Linux audio playback")
class MonitoringProtocolLinuxTests(unittest.TestCase):
    def setUp(self):
        piper = patch("bp_app.monitoring_protocol_view.piper_installation", return_value=None)
        piper.start()
        self.addCleanup(piper.stop)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        self.dialog = MonitoringProtocolDialog(root, lambda *_: None)
        self.addCleanup(lambda: self.dialog.close() if self.dialog.winfo_exists() else None)
        self.root = root

    def test_audio_options_and_system_alert_fallback(self):
        dialog = self.dialog
        self.assertFalse(dialog.noise_button.instate(["disabled"]))
        self.assertTrue(dialog.speech_button.instate(["disabled"]))
        self.assertEqual(dialog.voice_choice.get(), "eSpeak NG default")
        self.assertIn("watch the timer", dialog.safety_label.cget("text"))
        dialog.breathing_button.invoke()
        self.assertTrue(dialog.breathing_enabled.get())
        self.assertFalse(dialog.speech_button.instate(["disabled"]))
        dialog.breathing_button.invoke()
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value=None),
            patch.object(dialog, "bell") as bell,
        ):
            dialog.prompt_reading("Take a reading")
        bell.assert_called_once()
        self.assertIn("Install paplay", dialog.speech_status.get())

    def test_timer_reaches_both_reading_prompts(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="timer"),
            patch.object(dialog, "after_cancel"),
            patch.object(dialog, "play_chime") as chime,
        ):
            clock.return_value = 100
            dialog.start()
            clock.return_value = 400
            dialog.tick()
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            clock.return_value = 460
            dialog.tick()
            clock.return_value = 640
            dialog.tick()
            self.assertEqual(dialog.prompt_text.get(), "Take second blood pressure reading")
            self.assertEqual(chime.call_count, 2)
            dialog.finish()
            self.assertEqual(dialog.phase, "complete")

    def test_bundled_chime_is_passed_to_installed_player(self):
        dialog = self.dialog
        with tempfile.TemporaryDirectory() as folder:
            player = Path(folder) / "paplay"
            marker = Path(folder) / "played"
            player.write_text('#!/bin/sh\nprintf "%s" "$1" > "$MARKER"\n')
            player.chmod(0o755)
            with patch.dict(os.environ, {"PATH": folder, "MARKER": str(marker)}):
                dialog.play_chime()
                deadline = time.monotonic() + 5
                while dialog.chime_process is not None and time.monotonic() < deadline:
                    self.root.update()
                    time.sleep(0.01)
                self.assertIsNone(dialog.chime_process)
                self.assertEqual(marker.read_text(), str(dialog.chime_file))
                self.assertEqual(dialog.speech_status.get(), "")

    def test_player_failure_reports_and_uses_system_alert(self):
        dialog = self.dialog
        process = Mock()
        process.poll.return_value = 1
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
            patch.object(dialog, "bell") as bell,
        ):
            dialog.play_chime()
            deadline = time.monotonic() + 5
            while dialog.chime_process is not None and time.monotonic() < deadline:
                self.root.update()
                time.sleep(0.01)
            self.assertIsNone(dialog.chime_process)
            self.assertIn("failed (error 1)", dialog.speech_status.get())
            bell.assert_called_once()

    def test_hung_chime_times_out_and_uses_system_alert(self):
        dialog = self.dialog
        process = Mock()
        process.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
            patch.object(dialog, "after", return_value="job"),
            patch.object(dialog, "bell") as bell,
        ):
            clock.return_value = 0
            dialog.play_chime()
            clock.return_value = 10
            dialog.check_chime()
            process.terminate.assert_called_once()
            bell.assert_called_once()
            self.assertIn("timed out", dialog.speech_status.get())
            self.assertIsNone(dialog.chime_process)

    def test_missing_chime_and_player_start_error_use_system_alert(self):
        dialog = self.dialog
        with tempfile.TemporaryDirectory() as folder, patch.object(dialog, "bell") as bell:
            original = dialog.chime_file
            dialog.chime_file = Path(folder) / "missing.wav"
            dialog.play_chime()
            self.assertIn("chime is missing", dialog.speech_status.get())
            dialog.chime_file = original
            with (
                patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
                patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=OSError("cannot start")),
            ):
                dialog.play_chime()
            self.assertIn("cannot start", dialog.speech_status.get())
            self.assertEqual(bell.call_count, 2)

    def test_reset_stops_chime(self):
        dialog = self.dialog
        process = Mock()
        process.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
        ):
            dialog.play_chime()
            dialog.reset()
        process.terminate.assert_called_once()
        process.wait.assert_called_once_with(timeout=0.5)
        self.assertIsNone(dialog.chime_process)
        self.assertIsNone(dialog.chime_job)

    def test_close_retries_if_chime_cannot_be_stopped(self):
        dialog = self.dialog
        process = Mock()
        process.poll.return_value = None
        process.terminate.side_effect = [OSError("stop failed"), None]
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
        ):
            dialog.play_chime()
            self.assertFalse(dialog.close())
            self.assertTrue(dialog.winfo_exists())
            self.assertIn("stop failed", dialog.speech_status.get())
            self.assertTrue(dialog.close())

    def test_pink_noise_loops_and_stops_at_reading(self):
        dialog = self.dialog
        first = Mock()
        first.poll.return_value = 0
        second = Mock()
        second.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[first, second]) as launch,
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="job"),
            patch.object(dialog, "after_cancel"),
            patch.object(dialog, "play_chime") as chime,
        ):
            dialog.noise_button.invoke()
            clock.return_value = 0
            dialog.start()
            self.assertTrue(dialog.noise_playing)
            self.assertEqual(launch.call_args.args[0], ["/usr/bin/paplay", str(dialog.noise_file)])
            dialog.check_noise()
            self.assertEqual(launch.call_count, 2)
            clock.return_value = 300
            dialog.tick()
            second.terminate.assert_called_once()
            self.assertFalse(dialog.noise_playing)
            chime.assert_called_once()
            dialog.reset()

    def test_failed_noise_player_is_reported_without_stopping_timer(self):
        dialog = self.dialog
        process = Mock()
        process.poll.return_value = 1
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
            patch.object(dialog, "after", return_value="job"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.noise_button.invoke()
            dialog.start()
            dialog.check_noise()
            self.assertFalse(dialog.noise_enabled.get())
            self.assertFalse(dialog.noise_playing)
            self.assertEqual(dialog.phase, "rest")
            self.assertIn("failed (error 1)", dialog.speech_status.get())
            dialog.reset()

    def test_speech_pipes_selected_voice_to_player(self):
        dialog = self.dialog
        synth = Mock()
        synth.stdout = io.BytesIO()
        synth.poll.return_value = 0
        player = Mock()
        player.poll.return_value = 0
        dialog.voice_names = {"English": {"id": "en-gb", "engine": "espeak"}}
        dialog.voice_choice.set("English")
        dialog.speech_enabled.set(True)
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[synth, player]) as launch,
        ):
            self.assertTrue(dialog.speak("Take a reading.", reading=True))
            self.assertEqual(launch.call_args_list[0].args[0],
                             ["espeak-ng", "--stdout", "-v", "en-gb", "Take a reading."])
            self.assertEqual(launch.call_args_list[1].args[0], ["/usr/bin/paplay"])
            self.assertTrue(synth.stdout.closed)
            dialog.check_speech()
            self.assertIsNone(dialog.speech_process)
            self.assertIsNone(dialog.speech_synth_process)

    def test_piper_default_uses_cori_and_keeps_espeak_selectable(self):
        dialog = self.dialog
        dialog.piper = (Path("/piper/bin/python"), Path("/voices/cori.onnx"))
        dialog.default_voice = "Cori high (Piper)"
        dialog.voice_choice.set(dialog.default_voice)
        dialog.speech_enabled.set(True)
        dialog.voice_results.put(([], None))
        dialog.receive_voices()
        self.assertIn("eSpeak NG default", dialog.voice_names)
        synth = Mock()
        synth.stdout = io.BytesIO()
        synth.poll.return_value = 0
        player = Mock()
        player.poll.return_value = 0
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[synth, player]) as launch,
        ):
            self.assertTrue(dialog.speak("Take a reading.", reading=True))
            self.assertEqual(
                launch.call_args_list[0].args[0],
                ["/piper/bin/python", "-m", "piper_tts", "-m", "/voices/cori.onnx",
                 "--length-scale", "1.3", "--sentence-silence", "0.6",
                 "-f", "-", "--", "Take a reading."],
            )
            dialog.check_speech()
        dialog.voice_choice.set("eSpeak NG default")
        synth.stdout = io.BytesIO()
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[synth, player]) as launch,
        ):
            self.assertTrue(dialog.speak("Take a reading."))
            self.assertEqual(launch.call_args_list[0].args[0], ["espeak-ng", "--stdout", "Take a reading."])
            dialog.check_speech()

    def test_piper_installation_requires_engine_and_both_model_files(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            piper = home / ".local/share/meatabular-bp/piper"
            python = piper / "venv/bin/python"
            model = piper / "voices/en_GB-cori-high.onnx"
            python.parent.mkdir(parents=True)
            model.parent.mkdir(parents=True)
            with patch("bp_app.monitoring_protocol_view.Path.home", return_value=Path(folder)):
                self.assertIsNone(piper_installation())
                python.touch()
                model.touch()
                self.assertIsNone(piper_installation())
                model.with_suffix(".onnx.json").touch()
                self.assertEqual(piper_installation(), (python, model))

    def test_appimage_uses_bundled_piper_and_voice(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            python = root / "usr/python/bin/python3"
            model = root / "usr/voices/en_GB-cori-high.onnx"
            python.parent.mkdir(parents=True)
            model.parent.mkdir(parents=True)
            python.touch()
            model.touch()
            model.with_suffix(".onnx.json").touch()
            with patch.dict("os.environ", {"MEATABULAR_APPIMAGE_ROOT": folder}):
                self.assertEqual(piper_installation(), (python, model))

    def test_failed_spoken_reading_retains_error_after_chime_starts(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.speech_is_reading = True
        with patch.object(dialog, "play_chime", side_effect=lambda: dialog.speech_status.set("")):
            dialog.speech_failed("Spoken guidance failed.")
        self.assertEqual(dialog.speech_status.get(), "Spoken guidance failed.")

    def test_failed_spoken_reading_falls_back_to_chime(self):
        dialog = self.dialog
        synth = Mock()
        synth.poll.return_value = 1
        player = Mock()
        player.poll.return_value = 0
        dialog.phase = "pause"
        dialog.speech_enabled.set(True)
        dialog.speech_is_reading = True
        dialog.speech_synth_process = synth
        dialog.speech_process = player
        with patch.object(dialog, "play_chime") as chime:
            dialog.check_speech()
        self.assertFalse(dialog.speech_enabled.get())
        self.assertIn("failed (error 1)", dialog.speech_status.get())
        chime.assert_called_once()

    def test_speech_player_start_failure_stops_synth_and_uses_chime(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        synth = Mock()
        synth.stdout = io.BytesIO()
        synth.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[synth, OSError("failed")]),
            patch.object(dialog, "play_chime") as chime,
        ):
            dialog.prompt_reading("Take a reading.")
        synth.terminate.assert_called_once()
        synth.wait.assert_called_once_with(timeout=0.5)
        self.assertTrue(synth.stdout.closed)
        self.assertFalse(dialog.speech_enabled.get())
        self.assertIn("could not start", dialog.speech_status.get())
        chime.assert_called_once()

    def test_speech_start_error_is_retained_when_real_chime_starts_and_fails(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        chime = Mock()
        chime.poll.return_value = 1
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen",
                  side_effect=[OSError("synth unavailable"), chime]),
            patch.object(dialog, "after", return_value="job"),
            patch.object(dialog, "bell") as bell,
        ):
            dialog.prompt_reading("Take a reading.")
            self.assertFalse(dialog.speech_enabled.get())
            self.assertIs(dialog.chime_process, chime)
            self.assertIn("synth unavailable", dialog.speech_status.get())
            dialog.check_chime()
            self.assertIn("synth unavailable", dialog.speech_status.get())
            self.assertIn("chime failed", dialog.speech_status.get())
            bell.assert_called_once()

    def test_speech_and_chime_start_errors_are_both_reported(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        with (
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen",
                  side_effect=[OSError("synth unavailable"), OSError("player unavailable")]),
            patch.object(dialog, "bell") as bell,
        ):
            dialog.prompt_reading("Take a reading.")
        self.assertIn("synth unavailable", dialog.speech_status.get())
        self.assertIn("player unavailable", dialog.speech_status.get())
        bell.assert_called_once()

    def test_speech_error_is_retained_when_fallback_chime_times_out(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        chime = Mock()
        chime.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch("bp_app.monitoring_protocol_view.shutil.which", return_value="/usr/bin/paplay"),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen",
                  side_effect=[OSError("synth unavailable"), chime]),
            patch.object(dialog, "after", return_value="job"),
            patch.object(dialog, "after_cancel"),
            patch.object(dialog, "bell") as bell,
        ):
            clock.return_value = 0
            dialog.prompt_reading("Take a reading.")
            clock.return_value = 10
            dialog.check_chime()
        self.assertIn("synth unavailable", dialog.speech_status.get())
        self.assertIn("chime timed out", dialog.speech_status.get())
        bell.assert_called_once()

    def test_hung_spoken_reading_stops_and_falls_back_to_chime(self):
        dialog = self.dialog
        player = Mock()
        player.poll.return_value = None
        synth = Mock()
        synth.poll.return_value = None
        dialog.phase = "pause"
        dialog.speech_enabled.set(True)
        dialog.speech_is_reading = True
        dialog.speech_deadline = 10
        dialog.speech_process = player
        dialog.speech_synth_process = synth
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic", return_value=10),
            patch.object(dialog, "play_chime") as chime,
        ):
            dialog.check_speech()
        player.terminate.assert_called_once()
        synth.terminate.assert_called_once()
        self.assertIn("timed out", dialog.speech_status.get())
        self.assertFalse(dialog.speech_enabled.get())
        chime.assert_called_once()

    def test_linux_voice_discovery(self):
        result = Mock()
        result.stdout = "Pty Language Age/Gender VoiceName File\n 5 en-gb --/M English_(Great_Britain) gmw/en\n"
        with patch("bp_app.monitoring_protocol_view.subprocess.run", return_value=result):
            voices, error = discover_linux_voices()
        self.assertIsNone(error)
        self.assertEqual(voices[0]["id"], "gmw/en")
        self.assertEqual(voices[0]["language"], "en-gb")


if __name__ == "__main__":
    unittest.main()
