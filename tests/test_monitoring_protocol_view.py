import base64
import json
import time
import tempfile
import tkinter as tk
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, call, patch

try:
    import winsound
except ModuleNotFoundError as exc:
    raise unittest.SkipTest("The Prompted BP Assistant currently requires Windows.") from exc

from bp_app.appearance import center_window
from bp_app.display import ReadingDisplay
from bp_app.monitoring_protocol_view import (
    MonitoringProtocolDialog,
    discover_windows_voices,
    installed_modern_voices,
    installed_voices,
)


class MonitoringProtocolTests(unittest.TestCase):
    def setUp(self):
        voices = patch.object(MonitoringProtocolDialog, "discover_voices")
        voices.start()
        self.addCleanup(voices.stop)
        sounds = patch("bp_app.monitoring_protocol_view.winsound.PlaySound")
        sounds.start()
        self.addCleanup(sounds.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.dialog = MonitoringProtocolDialog(self.root, lambda _window, _parent: None)
        self.addCleanup(self.close_dialog)

    def close_dialog(self):
        if self.dialog.winfo_exists():
            self.dialog.close()

    def test_timer_boundaries_prompts_pause_and_reset(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel") as cancel,
            patch.object(dialog, "play_chime") as chime,
        ):
            clock.return_value = 1000
            dialog.start_button.invoke()
            self.assertEqual(dialog.clock_text.get(), "00:00")
            self.assertTrue(dialog.start_button.instate(["disabled"]))

            clock.return_value = 1299.9
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "04:59")
            self.assertEqual(dialog.phase, "rest")
            clock.return_value = 1300
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "05:00")
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            self.assertEqual(dialog.phase, "pause")

            clock.return_value = 1359
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "05:59")
            self.assertEqual(dialog.phase, "pause")
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            clock.return_value = 1360
            dialog.tick()
            self.assertEqual(dialog.phase, "interval")
            self.assertEqual(dialog.clock_text.get(), "06:00")
            self.assertEqual(dialog.prompt_text.get(), "Remain still and relaxed")
            clock.return_value = 1539
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "08:59")
            clock.return_value = 1540
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "09:00")
            self.assertEqual(dialog.prompt_text.get(), "Take second blood pressure reading")
            self.assertEqual(dialog.phase, "reading")
            self.assertEqual(dialog.start_button.cget("text"), "Finish session")
            clock.return_value = 1585
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "09:45")
            clock.return_value = 1590
            dialog.start_button.invoke()
            self.assertEqual(dialog.clock_text.get(), "09:50")
            self.assertEqual(dialog.phase, "complete")
            self.assertEqual(dialog.prompt_text.get(), "Session complete")
            self.assertIn("session has ended", dialog.phase_text.get())
            self.assertIsNone(dialog.timer_id)
            self.assertEqual(chime.call_count, 2)

            dialog.reset()
            self.assertEqual(dialog.clock_text.get(), "00:00")
            self.assertEqual(dialog.start_button.cget("text"), "Start")
            self.assertTrue(dialog.start_button.instate(["!disabled"]))
            clock.return_value = 2000
            dialog.start_button.invoke()
            dialog.reset()
            self.assertEqual(cancel.call_args_list, [call("scheduled"), call("scheduled")])
            self.assertEqual(dialog.phase, "ready")

    def test_delayed_callback_does_not_skip_first_prompt_or_pause(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            clock.return_value = 0
            dialog.start()
            clock.return_value = 1000
            dialog.tick()
            self.assertEqual(dialog.phase, "pause")
            self.assertEqual(dialog.clock_text.get(), "16:40")
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            clock.return_value = 1059
            dialog.tick()
            self.assertEqual(dialog.phase, "pause")
            clock.return_value = 1060
            dialog.tick()
            self.assertEqual(dialog.phase, "interval")

    def test_breathing_guidance_follows_rest_timer_and_can_be_toggled(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
            patch.object(dialog, "bell"),
        ):
            dialog.breathing_button.invoke()
            self.assertIn("press Start", dialog.breathing_text.get())
            clock.return_value = 0
            dialog.start()
            self.assertEqual(dialog.breathing_title.get(), "Settle into position")
            for seconds, title, count in (
                (59, "Settle into position", ""),
                (60, "Find your natural rhythm", ""),
                (119, "Find your natural rhythm", ""),
                (120, "Slow, comfortable breathing", "Breathe in gently: 1"),
                (124, "Slow, comfortable breathing", "Breathe in gently: 5"),
                (125, "Slow, comfortable breathing", "Breathe out gently: 1"),
                (129, "Slow, comfortable breathing", "Breathe out gently: 5"),
                (130, "Slow, comfortable breathing", "Breathe in gently: 1"),
                (239, "Slow, comfortable breathing", "Breathe out gently: 5"),
                (240, "Return to normal breathing", ""),
                (299, "Return to normal breathing", ""),
            ):
                with self.subTest(seconds=seconds):
                    clock.return_value = seconds
                    dialog.tick()
                    self.assertEqual(dialog.breathing_title.get(), title)
                    self.assertEqual(dialog.breathing_count.get(), count)
            dialog.breathing_button.invoke()
            self.assertFalse(dialog.breathing_card.winfo_manager())
            self.assertEqual(dialog.phase, "rest")
            clock.return_value = 300
            dialog.tick()
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            self.assertFalse(dialog.breathing_card.winfo_manager())

    def test_enabling_guidance_mid_rest_and_reset(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            clock.return_value = 0
            dialog.start()
            self.assertFalse(dialog.breathing_card.winfo_manager())
            clock.return_value = 126
            dialog.breathing_button.invoke()
            self.assertEqual(dialog.breathing_count.get(), "Breathe out gently: 2")
            dialog.reset()
            self.assertIn("press Start", dialog.breathing_text.get())
            self.assertEqual(dialog.breathing_count.get(), "")
            self.assertEqual(dialog.phase, "ready")

    def test_slow_breathing_text_is_displayed_and_spoken(self):
        dialog = self.dialog
        dialog.phase = "rest"
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        expected = (
            "If it feels comfortable, place your free hand on your lower belly. Breathe in gently through your nose, "
            "then breathe out slowly through your nose or mouth. You can follow the on-screen count, taking about "
            "five seconds for each breath in and five seconds for each breath out. Keep your shoulders relaxed. "
            "Do not force your breathing, and stop if you feel uncomfortable."
        )
        with patch.object(dialog, "speak") as speak:
            dialog.update_breathing(120)
        self.assertEqual(dialog.breathing_text.get(), expected)
        speak.assert_called_once_with(f"Slow, comfortable breathing. {expected}")

    def test_spoken_guidance_is_independent_of_pink_noise_and_stops(self):
        dialog = self.dialog
        first = Mock()
        second = Mock()
        first.poll.return_value = None
        second.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=[first, second]) as launch,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.breathing_button.invoke()
            dialog.speech_button.invoke()
            dialog.noise_button.invoke()
            clock.return_value = 0
            dialog.start()
            self.assertEqual(launch.call_count, 1)
            self.assertTrue(dialog.noise_playing)
            clock.return_value = 60
            dialog.tick()
            first.terminate.assert_called_once()
            first.wait.assert_called_once()
            self.assertEqual(launch.call_count, 2)
            dialog.speech_button.invoke()
            second.terminate.assert_called_once()
            self.assertTrue(dialog.noise_playing)
            self.assertTrue(dialog.breathing_enabled.get())
            dialog.reset()
            self.assertEqual(play.call_args_list[-1], call(None, 0))

    def test_spoken_guidance_failure_is_visible_without_stopping_timer(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic", return_value=0),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=OSError("unavailable")),
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.breathing_button.invoke()
            dialog.speech_button.invoke()
            dialog.start()
            self.assertFalse(dialog.speech_enabled.get())
            self.assertIn("unavailable", dialog.speech_status.get())
            self.assertIn("Visual guidance continues", dialog.speech_status.get())
            self.assertEqual(dialog.phase, "rest")
            self.assertEqual(dialog.breathing_title.get(), "Settle into position")

    def test_spoken_guidance_process_failure_and_close_retry(self):
        dialog = self.dialog
        process = Mock()
        process.poll.side_effect = [None, 9]
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic", return_value=0),
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process),
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.breathing_button.invoke()
            dialog.speech_button.invoke()
            dialog.start()
            dialog.tick()
            dialog.tick()
            self.assertFalse(dialog.speech_enabled.get())
            self.assertIn("error 9", dialog.speech_status.get())
            self.assertEqual(dialog.phase, "rest")

            process.poll.side_effect = None
            process.poll.return_value = None
            process.wait.side_effect = OSError("stop failed")
            dialog.speech_button.invoke()
            self.assertFalse(dialog.close())
            self.assertTrue(dialog.winfo_exists())
            self.assertIn("stop failed", dialog.speech_status.get())
            process.wait.side_effect = None
            self.assertTrue(dialog.close())

    def test_voice_selection_is_passed_to_windows_speech(self):
        dialog = self.dialog
        dialog.voice_results.put(([
            {"name": "Ava's Voice", "gender": "Female"},
            {"name": "Test Voice", "gender": "Male"},
        ], None))
        dialog.speech_enabled.set(True)
        dialog.receive_voices()
        self.assertIn("Test Voice (Male)", dialog.voice_picker.cget("values"))
        dialog.voice_choice.set("Ava's Voice (Female)")
        process = Mock()
        process.poll.return_value = None
        with patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process) as launch:
            self.assertTrue(dialog.speak("Stay still."))
        command = launch.call_args.args[0]
        script = base64.b64decode(command[-1]).decode("utf-16le")
        self.assertIn("$voice.SelectVoice('Ava''s Voice')", script)
        self.assertIn("$voice.Speak('Stay still.')", script)
        dialog.stop_speech()

    def test_voice_selector_reports_when_no_male_voice_is_available(self):
        dialog = self.dialog
        dialog.speech_enabled.set(True)
        dialog.voice_results.put(([{"name": "Example", "gender": "Female"}], None))
        dialog.receive_voices()
        self.assertIn("No Windows voice labelled male", dialog.voice_status.get())
        self.assertEqual(str(dialog.voice_picker.cget("state")), "readonly")

    def test_modern_voice_can_be_selected_alongside_desktop_and_default(self):
        dialog = self.dialog
        dialog.speech_enabled.set(True)
        dialog.voice_results.put(([
            {"name": "Hazel", "gender": "Female", "engine": "desktop"},
            {"name": "George", "gender": "Male", "language": "en-GB",
             "id": "voice'identifier", "engine": "modern"},
        ], None))
        dialog.receive_voices()
        self.assertEqual(dialog.voice_choice.get(), "Windows default")
        self.assertIn("Hazel (Female)", dialog.voice_picker.cget("values"))
        label = "George (Male, en-GB, Windows modern)"
        self.assertIn(label, dialog.voice_picker.cget("values"))
        self.assertEqual(dialog.voice_status.get(), "")
        dialog.voice_choice.set(label)
        process = Mock()
        process.poll.return_value = None
        with patch("bp_app.monitoring_protocol_view.subprocess.Popen", return_value=process) as launch:
            self.assertTrue(dialog.speak("Don't move."))
        script = base64.b64decode(launch.call_args.args[0][-1]).decode("utf-16le")
        self.assertIn("$_.Id -eq 'voice''identifier'", script)
        self.assertIn("$voice.SynthesizeTextToStreamAsync('Don''t move.')", script)
        self.assertIn("$player.PlaySync()", script)
        dialog.stop_speech()

    def test_partial_voice_discovery_keeps_available_choices_and_reports_error(self):
        dialog = self.dialog
        dialog.speech_enabled.set(True)
        dialog.voice_results.put(([
            {"name": "Hazel", "gender": "Female", "engine": "desktop"},
        ], "Modern voices: unavailable"))
        dialog.receive_voices()
        self.assertIn("Hazel (Female)", dialog.voice_picker.cget("values"))
        self.assertEqual(str(dialog.voice_picker.cget("state")), "readonly")
        self.assertIn("Modern voices: unavailable", dialog.voice_status.get())
        self.assertNotIn("No Windows voice labelled male", dialog.voice_status.get())

    def test_installed_voices_are_discovered_without_requiring_a_gender(self):
        voices = [{"name": "Test Voice", "gender": "Male"}, {"name": "Other", "gender": "NotSet"}]
        result = Mock(returncode=0, stdout=json.dumps(voices))
        with patch("bp_app.monitoring_protocol_view.subprocess.run", return_value=result):
            self.assertEqual(installed_voices(), voices)
        result.returncode = 1
        result.stderr = "No speech service"
        with patch("bp_app.monitoring_protocol_view.subprocess.run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "No speech service"):
                installed_voices()

    def test_discovery_keeps_the_other_engine_when_one_fails(self):
        desktop = [{"name": "Hazel", "gender": "Female"}]
        modern = [{"name": "George", "gender": "Male", "language": "en-GB", "id": "george"}]
        with (
            patch("bp_app.monitoring_protocol_view.installed_voices", return_value=desktop),
            patch("bp_app.monitoring_protocol_view.installed_modern_voices", return_value=modern),
        ):
            voices, error = discover_windows_voices()
        self.assertEqual([voice["engine"] for voice in voices], ["desktop", "modern"])
        self.assertIsNone(error)

        for failing in ("installed_voices", "installed_modern_voices"):
            with self.subTest(failing=failing):
                with (
                    patch("bp_app.monitoring_protocol_view.installed_voices", return_value=desktop) as old,
                    patch("bp_app.monitoring_protocol_view.installed_modern_voices", return_value=modern) as new,
                ):
                    (old if failing == "installed_voices" else new).side_effect = RuntimeError("unavailable")
                    voices, error = discover_windows_voices()
                self.assertEqual(len(voices), 1)
                self.assertEqual(voices[0]["engine"], "modern" if failing == "installed_voices" else "desktop")
                self.assertIn("unavailable", error)

    def test_modern_voice_discovery_rejects_missing_identifiers(self):
        result = Mock(returncode=0, stdout=json.dumps([{
            "name": "George", "gender": "Male", "language": "en-GB",
        }]))
        with patch("bp_app.monitoring_protocol_view.subprocess.run", return_value=result):
            with self.assertRaisesRegex(ValueError, "invalid voice list"):
                installed_modern_voices()

    def test_reading_prompts_use_voice_without_chime_at_both_readings(self):
        dialog = self.dialog
        processes = [Mock(), Mock(), Mock()]
        for process in processes:
            process.poll.return_value = None
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=processes),
            patch.object(dialog, "play_chime") as chime,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.breathing_button.invoke()
            dialog.speech_button.invoke()
            clock.return_value = 0
            dialog.start()
            clock.return_value = 300
            dialog.tick()
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            clock.return_value = 360
            dialog.tick()
            clock.return_value = 540
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "09:00")
            self.assertEqual(dialog.prompt_text.get(), "Take second blood pressure reading")
            self.assertTrue(dialog.speech_is_reading)
            chime.assert_not_called()
            clock.return_value = 555
            dialog.start_button.invoke()
            self.assertEqual(dialog.phase, "complete")
            self.assertEqual(dialog.clock_text.get(), "09:15")
            self.assertEqual(dialog.timer_id, "scheduled")
            processes[2].poll.return_value = 1
            clock.return_value = 560
            dialog.tick()
            self.assertEqual(dialog.clock_text.get(), "09:15")
            self.assertIsNone(dialog.timer_id)
            chime.assert_called_once()
            dialog.reset()

    def test_failed_reading_speech_uses_chime(self):
        dialog = self.dialog
        dialog.phase = "pause"
        dialog.speech_enabled.set(True)
        dialog.speech_is_reading = True
        dialog.speech_process = Mock()
        dialog.speech_process.poll.return_value = 1
        with patch.object(dialog, "play_chime") as chime:
            dialog.check_speech()
        self.assertFalse(dialog.speech_enabled.get())
        self.assertIn("error 1", dialog.speech_status.get())
        chime.assert_called_once()

    def test_reading_speech_start_failure_uses_chime(self):
        dialog = self.dialog
        dialog.breathing_enabled.set(True)
        dialog.speech_enabled.set(True)
        with (
            patch("bp_app.monitoring_protocol_view.subprocess.Popen", side_effect=OSError("unavailable")),
            patch.object(dialog, "play_chime") as chime,
        ):
            dialog.prompt_reading("Take the reading.")
        self.assertFalse(dialog.speech_enabled.get())
        self.assertIn("unavailable", dialog.speech_status.get())
        chime.assert_called_once()

    def test_chime_asset_is_a_short_audible_wav(self):
        with wave.open(str(self.dialog.chime_file), "rb") as sound:
            duration = sound.getnframes() / sound.getframerate()
            self.assertGreater(duration, 0.5)
            self.assertLess(duration, 3)
            self.assertTrue(any(sound.readframes(sound.getnframes())))

    def test_reading_chime_failure_reports_and_uses_system_alert(self):
        dialog = self.dialog
        dialog.chime_file = Path(tempfile.gettempdir()) / "missing-mea-tabula-chime.wav"
        with patch.object(dialog, "bell") as bell:
            dialog.play_chime()
        self.assertIn("chime is missing", dialog.speech_status.get())
        bell.assert_called_once()

    def test_real_scheduled_callback_and_close(self):
        dialog = self.dialog
        with patch("bp_app.monitoring_protocol_view.time.monotonic") as clock:
            clock.return_value = 0
            dialog.start()
            clock.return_value = 300
            time.sleep(0.15)
            self.root.update()
            self.assertEqual(dialog.prompt_text.get(), "Take first blood pressure reading")
            self.assertIsNotNone(dialog.timer_id)
            dialog.close()
            self.root.update()
            self.assertFalse(dialog.winfo_exists())

    def test_timer_continues_while_guidance_is_open(self):
        self.root.attributes("-alpha", 0)
        self.root.deiconify()
        self.dialog.center_window = center_window
        self.root.update()
        with patch("bp_app.monitoring_protocol_view.time.monotonic") as clock:
            clock.return_value = 0
            self.dialog.start()
            self.dialog.show_guidance()
            clock.return_value = 5
            time.sleep(0.15)
            self.root.update()
            self.assertEqual(self.dialog.clock_text.get(), "00:05")
            self.dialog.guidance_window.destroy()

    def test_audio_error_restores_guidance_modal_grab(self):
        self.root.attributes("-alpha", 0)
        self.root.deiconify()
        self.dialog.center_window = center_window
        self.root.update()
        self.dialog.show_guidance()
        guidance = self.dialog.guidance_window
        closed = []

        def close_error():
            for child in self.dialog.winfo_children():
                if isinstance(child, tk.Toplevel) and child.title() == "Could not stop pink noise":
                    closed.append(child)
                    child.destroy()

        self.root.after(50, close_error)
        self.dialog.show_error("Could not stop pink noise", "Audio error")
        self.assertEqual(len(closed), 1)
        self.assertIs(guidance.grab_current(), guidance)
        guidance.destroy()

    def test_pink_noise_follows_timer_phases_and_toggle(self):
        dialog = self.dialog
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
            patch.object(dialog, "after", return_value="scheduled"),
            patch.object(dialog, "after_cancel"),
        ):
            dialog.noise_file = Path(folder) / "noise.wav"
            dialog.noise_file.write_bytes(b"synthetic")
            flags = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT
            dialog.noise_button.invoke()
            play.assert_not_called()
            clock.return_value = 0
            dialog.start()
            play.assert_called_once_with(str(dialog.noise_file), flags)
            clock.return_value = 300
            dialog.tick()
            self.assertEqual(play.call_args_list[-2], call(None, 0))
            self.assertEqual(play.call_args_list[-1], call(
                str(dialog.chime_file), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT))
            clock.return_value = 359
            dialog.tick()
            self.assertEqual(play.call_count, 3)
            clock.return_value = 360
            dialog.tick()
            self.assertEqual(play.call_args_list[-1], call(str(dialog.noise_file), flags))
            dialog.noise_button.invoke()
            self.assertEqual(play.call_args_list[-1], call(None, 0))
            dialog.noise_button.invoke()
            self.assertEqual(play.call_args_list[-1], call(str(dialog.noise_file), flags))
            clock.return_value = 540
            dialog.tick()
            self.assertEqual(play.call_args_list[-2], call(None, 0))
            self.assertEqual(play.call_args_list[-1], call(
                str(dialog.chime_file), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT))
            self.assertFalse(dialog.noise_playing)
            self.assertEqual(play.call_count, 8)

    def test_default_recording_is_available_without_file_picker(self):
        dialog = self.dialog
        with (
            patch("bp_app.monitoring_protocol_view.filedialog.askopenfilename") as choose,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
        ):
            dialog.noise_button.invoke()
            dialog.start()
            choose.assert_not_called()
            self.assertTrue(dialog.noise_file.is_file())
            self.assertEqual(play.call_args.args[0], str(dialog.noise_file))
            dialog.reset()

    def test_missing_file_selection_and_playback_failure_are_visible(self):
        dialog = self.dialog
        with tempfile.TemporaryDirectory() as folder:
            dialog.noise_file = Path(folder) / "missing.wav"
            with patch("bp_app.monitoring_protocol_view.filedialog.askopenfilename", return_value=""):
                dialog.noise_button.invoke()
            self.assertFalse(dialog.noise_enabled.get())
            chosen = Path(folder) / "chosen.wav"
            chosen.write_bytes(b"synthetic")
            with patch("bp_app.monitoring_protocol_view.filedialog.askopenfilename", return_value=str(chosen)):
                dialog.noise_button.invoke()
            self.assertEqual(dialog.noise_file, chosen)
            with (
                patch("bp_app.monitoring_protocol_view.winsound.PlaySound", side_effect=RuntimeError("audio error")),
                patch.object(dialog, "show_error") as error,
                patch.object(dialog, "after", return_value="scheduled"),
                patch.object(dialog, "after_cancel"),
            ):
                dialog.start()
                error.assert_called_once_with("Could not play pink noise", "audio error")
                self.assertFalse(dialog.noise_enabled.get())
                self.assertEqual(dialog.phase, "rest")
                dialog.reset()

    def test_removed_file_reports_error_without_stopping_timer(self):
        dialog = self.dialog
        with tempfile.TemporaryDirectory() as folder:
            dialog.noise_file = Path(folder) / "noise.wav"
            dialog.noise_file.write_bytes(b"synthetic")
            dialog.noise_button.invoke()
            dialog.noise_file.unlink()
            with (
                patch.object(dialog, "show_error") as error,
                patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
                patch.object(dialog, "after", return_value="scheduled"),
                patch.object(dialog, "after_cancel"),
            ):
                dialog.start()
                error.assert_called_once_with(
                    "Could not play pink noise",
                    "The selected WAV file is no longer available. Tick Pink noise to choose a file.",
                )
                play.assert_not_called()
                self.assertFalse(dialog.noise_enabled.get())
                self.assertEqual(dialog.phase, "rest")
                dialog.reset()

    def test_reset_and_close_stop_playback(self):
        dialog = self.dialog
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
        ):
            dialog.noise_file = Path(folder) / "noise.wav"
            dialog.noise_file.write_bytes(b"synthetic")
            dialog.noise_button.invoke()
            dialog.start()
            dialog.reset()
            self.assertEqual(play.call_args_list[-1], call(None, 0))
            dialog.start()
            self.assertTrue(dialog.close())
            self.assertEqual(play.call_args_list[-1], call(None, 0))

    def test_stop_failure_keeps_window_open_for_retry(self):
        dialog = self.dialog
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
            patch.object(dialog, "show_error") as error,
        ):
            dialog.noise_file = Path(folder) / "noise.wav"
            dialog.noise_file.write_bytes(b"synthetic")
            dialog.noise_button.invoke()
            dialog.start()
            play.side_effect = RuntimeError("stop failed")
            self.assertFalse(dialog.close())
            self.assertTrue(dialog.winfo_exists())
            self.assertTrue(dialog.noise_playing)
            error.assert_called_once_with("Could not stop pink noise", "stop failed")
            play.side_effect = None
            self.assertTrue(dialog.close())

    def test_application_close_stops_protocol_audio(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("bp_app.monitoring_protocol_view.winsound.PlaySound") as play,
            patch.object(self.root, "destroy") as destroy,
        ):
            path = Path(folder)
            app = ReadingDisplay(self.root, path, path, path / "readings.sqlite3")
            app.open_monitoring_protocol()
            dialog = app.monitoring_protocol_dialog
            dialog.noise_file = path / "noise.wav"
            dialog.noise_file.write_bytes(b"synthetic")
            dialog.noise_button.invoke()
            dialog.start()
            app.close()
            self.assertEqual(play.call_args_list[-1], call(None, 0))
            self.assertFalse(dialog.winfo_exists())
            destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
