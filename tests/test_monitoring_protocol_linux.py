import os
import tkinter as tk
import unittest
from unittest.mock import patch

from bp_app.monitoring_protocol_view import MonitoringProtocolDialog


@unittest.skipIf(os.name == "nt", "Linux visual-only guidance")
class MonitoringProtocolLinuxTests(unittest.TestCase):
    def test_visual_guidance_disables_unavailable_audio_and_alerts_at_reading(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        dialog = MonitoringProtocolDialog(root, lambda *_: None)
        self.addCleanup(dialog.close)

        self.assertTrue(dialog.noise_button.instate(["disabled"]))
        self.assertTrue(dialog.speech_button.instate(["disabled"]))
        self.assertEqual(dialog.voice_choice.get(), "Unavailable on Linux")
        self.assertIn("Watch the timer", dialog.safety_label.cget("text"))
        dialog.breathing_button.invoke()
        self.assertTrue(dialog.breathing_enabled.get())
        self.assertTrue(dialog.speech_button.instate(["disabled"]))
        dialog.breathing_button.invoke()
        self.assertIn("Watch the timer", dialog.safety_label.cget("text"))
        with patch.object(dialog, "bell") as bell:
            dialog.prompt_reading("Take a reading")
        bell.assert_called_once()

    def test_timer_reaches_both_reading_prompts(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        dialog = MonitoringProtocolDialog(root, lambda *_: None)
        self.addCleanup(dialog.close)
        with (
            patch("bp_app.monitoring_protocol_view.time.monotonic") as clock,
            patch.object(dialog, "after", return_value="timer"),
            patch.object(dialog, "after_cancel"),
            patch.object(dialog, "bell") as bell,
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
            self.assertEqual(bell.call_count, 2)
            dialog.finish()
            self.assertEqual(dialog.phase, "complete")


if __name__ == "__main__":
    unittest.main()
