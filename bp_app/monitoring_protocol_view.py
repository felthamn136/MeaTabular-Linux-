"""Timed prompts for a home blood pressure measurement session."""

import base64
import json
import os
import queue
import shutil
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .appearance import apply_current_appearance

if os.name == "nt":
    import winsound
else:
    winsound = None

BREATHING_STAGES = (
    ("Settle into position",
     "Sit back with your spine supported, feet flat and legs uncrossed. Rest your cuffed arm on the table "
     "at heart level, palm up. Relax your shoulders, jaw and hands. Stay still and quiet."),
    ("Find your natural rhythm",
     "Close your eyes gently or soften your gaze. Notice the air moving in and out through your nose. "
     "Feel your body against the chair and your feet on the floor. Let any tension settle."),
    ("Slow, comfortable breathing",
     "If it feels comfortable, place your free hand on your lower belly. Breathe in gently through your nose, "
     "then breathe out slowly through your nose or mouth. You can follow the on-screen count, taking about "
     "five seconds for each breath in and five seconds for each breath out. Keep your shoulders relaxed. "
     "Do not force your breathing, and stop if you feel uncomfortable."),
    ("Return to normal breathing",
     "Let go of counting and breathe normally. Keep your arm relaxed, back supported and feet flat. "
     "Sit quietly until the first reading."),
)


def powershell_path():
    system_root = os.environ.get("SystemRoot")
    if not system_root:
        raise OSError("Windows system path is unavailable")
    return Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def _read_windows_voices(script, fields):
    result = subprocess.run(
        [str(powershell_path()), "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, encoding="utf-8", timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError(f"Windows voice discovery failed (error {result.returncode}): {result.stderr.strip()}")
    voices = json.loads(result.stdout)
    if not isinstance(voices, list) or any(
        not isinstance(voice, dict) or any(not isinstance(voice.get(field), str) for field in fields)
        for voice in voices
    ):
        raise ValueError("Windows returned an invalid voice list")
    return voices


def installed_voices():
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Add-Type -AssemblyName System.Speech; "
        "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "try { $items = @($voice.GetInstalledVoices() | Where-Object { $_.Enabled } | "
        "ForEach-Object { @{name = $_.VoiceInfo.Name; gender = $_.VoiceInfo.Gender.ToString()} }); "
        "ConvertTo-Json -InputObject $items -Compress } finally { $voice.Dispose() }"
    )
    return _read_windows_voices(script, ("name", "gender"))


def installed_modern_voices():
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, "
        "Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
        "$items = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | "
        "ForEach-Object { @{name = $_.DisplayName; gender = $_.Gender.ToString(); "
        "id = $_.Id; language = $_.Language} }); "
        "ConvertTo-Json -InputObject $items -Compress"
    )
    return _read_windows_voices(script, ("name", "gender", "id", "language"))


def discover_windows_voices():
    voices = []
    errors = []
    for engine, discover in (("desktop", installed_voices), ("modern", installed_modern_voices)):
        try:
            voices.extend({**voice, "engine": engine} for voice in discover())
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{engine.capitalize()} voices: {exc}")
    return voices, "; ".join(errors) or None


def linux_audio_player():
    player = next((path for name in ("paplay", "pw-play", "aplay")
                   if (path := shutil.which(name))), None)
    if player is None:
        raise RuntimeError("Install paplay, pw-play, or aplay to play audio")
    return player


def piper_installation():
    appimage_root = os.environ.get("MEATABULAR_APPIMAGE_ROOT")
    if appimage_root:
        folder = Path(appimage_root) / "usr"
        python = folder / "python" / "bin" / "python3"
    else:
        folder = Path.home() / ".local" / "share" / "meatabular-bp" / "piper"
        python = folder / "venv" / "bin" / "python"
    model = folder / "voices" / "en_GB-cori-high.onnx"
    config = model.with_suffix(".onnx.json")
    if python.is_file() and model.is_file() and config.is_file():
        return python, model
    return None


def discover_linux_voices():
    try:
        result = subprocess.run(
            ["espeak-ng", "--voices"], capture_output=True, text=True, timeout=15, check=True,
        )
        voices = []
        for line in result.stdout.splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 5:
                voices.append({
                    "name": fields[3], "language": fields[1], "gender": fields[2],
                    "id": fields[4], "engine": "espeak",
                })
        if not voices:
            raise ValueError("No eSpeak NG voices were found")
        return voices, None
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return [], str(exc)


def modern_speech_script(voice_id, text):
    voice_id = voice_id.replace("'", "''")
    text = text.replace("'", "''")
    return (
        "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; "
        "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
        "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, "
        "Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
        "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, "
        "Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
        "$voice = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; "
        "try { $selected = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | "
        f"Where-Object {{ $_.Id -eq '{voice_id}' }}); "
        "if ($selected.Count -ne 1) { throw 'Selected Windows voice is unavailable.' }; "
        "$voice.Voice = $selected[0]; "
        "$method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { "
        "$_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and "
        "$_.GetParameters().Count -eq 1 -and "
        "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1; "
        "$task = $method.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])"
        f".Invoke($null, @($voice.SynthesizeTextToStreamAsync('{text}'))); "
        "$stream = $task.GetAwaiter().GetResult(); "
        "try { $audio = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream); "
        "try { $player = New-Object System.Media.SoundPlayer($audio); "
        "try { $player.PlaySync() } finally { $player.Dispose() } "
        "} finally { $audio.Dispose() } } finally { $stream.Dispose() } "
        "} finally { $voice.Dispose() }"
    )


class MonitoringProtocolDialog(tk.Toplevel):
    def __init__(self, parent, center_window):
        super().__init__(parent)
        self.withdraw()
        self.transient(parent)
        self.title("Prompted BP Assistant")
        self._prompted_bp_assistant = True
        self.center_window = center_window
        self.guidance_window = None
        self.phase = "ready"
        self.phase_started = 0.0
        self.started_at = 0.0
        self.timer_id = None
        self.noise_file = Path(__file__).parent / "assets" / "audiocheck.net_pinknoise.wav"
        self.chime_file = Path(__file__).parent / "assets" / "reading_chime.wav"
        self.noise_enabled = tk.BooleanVar(master=self, value=False)
        self.noise_playing = False
        self.noise_process = None
        self.noise_job = None
        self.breathing_enabled = tk.BooleanVar(master=self, value=False)
        self.speech_enabled = tk.BooleanVar(master=self, value=False)
        self.speech_process = None
        self.speech_synth_process = None
        self.speech_is_reading = False
        self.speech_deadline = None
        self.chime_process = None
        self.chime_job = None
        self.chime_started = None
        self.chime_speech_error = ""
        self.voice_results = queue.Queue()
        self.voice_job = None
        self.voices_started = False
        self.voice_names = {}
        self.piper = piper_installation() if winsound is None else None
        self.default_voice = (
            "Windows default" if winsound is not None
            else "Cori high (Piper)" if self.piper else "eSpeak NG default"
        )
        self.voice_choice = tk.StringVar(
            master=self, value=self.default_voice
        )
        self.voice_status = tk.StringVar(master=self)
        self.breathing_stage = None
        self.clock_text = tk.StringVar(master=self, value="00:00")
        self.phase_text = tk.StringVar(master=self, value="Press Start and remain seated.")
        self.prompt_text = tk.StringVar(master=self, value="Ready to begin")
        self.breathing_title = tk.StringVar(master=self)
        self.breathing_text = tk.StringVar(master=self)
        self.breathing_count = tk.StringVar(master=self)
        self.speech_status = tk.StringVar(master=self)

        content = ttk.Frame(self, padding=12)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Prompted BP Assistant", style="ProtocolHeading.TLabel").pack(anchor="w")
        ttk.Label(content, text="A timer to support your home blood pressure routine.",
                  style="ProtocolMuted.TLabel").pack(anchor="w", pady=(2, 8))
        buttons = ttk.Frame(content)
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Label(buttons, text="The timer does not save or detect readings.",
                  style="ProtocolMuted.TLabel").pack(side="left")
        ttk.Button(buttons, text="Close", command=self.close).pack(side="right")
        ttk.Button(buttons, text="Reset", command=self.reset).pack(side="right", padx=(0, 8))
        self.start_button = ttk.Button(buttons, text="Start", command=self.start, style="DashboardPrimary.TButton")
        self.start_button.pack(side="right", padx=(0, 8))

        body = ttk.Frame(content)
        body.pack(fill="both", expand=True)

        top = ttk.Frame(body)
        top.pack(fill="x", pady=(0, 8))
        top.columnconfigure(0, weight=1, uniform="protocol")
        top.columnconfigure(1, weight=1, uniform="protocol")
        self.timer_card = ttk.Frame(top, padding=12, style="ProtocolTimer.TFrame")
        self.timer_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(self.timer_card, text="SESSION TIMER · ELAPSED", style="ProtocolTimer.TLabel").pack(anchor="w")
        ttk.Label(self.timer_card, textvariable=self.clock_text, style="ProtocolTimer.TLabel",
                  font=("TkDefaultFont", 40, "bold")).pack(anchor="w")
        ttk.Label(self.timer_card, textvariable=self.prompt_text, style="ProtocolTimer.TLabel",
                  font=("TkDefaultFont", 13, "bold"), wraplength=380).pack(anchor="w")
        ttk.Label(self.timer_card, textvariable=self.phase_text, style="ProtocolTimer.TLabel",
                  wraplength=380).pack(anchor="w", pady=(2, 6))
        ttk.Label(self.timer_card, text="5 min rest → Reading 1 → 1 min wait + 3 min rest → Reading 2",
                  style="ProtocolTimer.TLabel", wraplength=380, justify="left").pack(anchor="w")

        self.options_card = ttk.Frame(top, padding=12, style="DashboardCard.TFrame", relief="solid", borderwidth=1)
        self.options_card.grid(row=0, column=1, sticky="nsew")
        ttk.Label(self.options_card, text="Guidance and sound", style="DashboardCard.TLabel",
                  font=("TkDefaultFont", 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 7))
        self.breathing_button = ttk.Checkbutton(
            self.options_card, text="Breathing guidance", variable=self.breathing_enabled,
            command=self.toggle_breathing, style="DashboardCard.TCheckbutton",
        )
        self.breathing_button.grid(row=1, column=0, sticky="w", padx=(0, 10), pady=2)
        self.noise_button = ttk.Checkbutton(
            self.options_card, text="Pink noise", variable=self.noise_enabled,
            command=self.toggle_noise, style="DashboardCard.TCheckbutton",
        )
        self.noise_button.grid(row=1, column=1, sticky="w", pady=2)
        self.speech_button = ttk.Checkbutton(
            self.options_card, text="Spoken guidance", variable=self.speech_enabled, command=self.toggle_speech,
            state="disabled", style="DashboardCard.TCheckbutton",
        )
        self.speech_button.grid(row=2, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(self.options_card, text="VOICE", style="DashboardMuted.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 2))
        self.voice_picker = ttk.Combobox(
            self.options_card, textvariable=self.voice_choice, values=(self.voice_choice.get(),), state="disabled", width=28,
        )
        self.voice_picker.grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Label(self.options_card, text="Voice changes apply at the next spoken prompt.",
                  style="DashboardMuted.TLabel", wraplength=360).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(self.options_card, textvariable=self.voice_status, style="DashboardCard.TLabel",
                  wraplength=360, justify="left").grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Label(self.options_card, textvariable=self.speech_status, style="DashboardCard.TLabel",
                  wraplength=360, justify="left").grid(row=7, column=0, columnspan=2, sticky="w")
        self.options_card.columnconfigure(0, weight=1)
        self.options_card.columnconfigure(1, weight=1)
        self.compact_layout = None
        top.bind("<Configure>", self.reflow, add="+")

        self.breathing_card = ttk.Frame(body, padding=10, style="ProtocolBreathing.TFrame")
        ttk.Label(self.breathing_card, text="Breathing guidance", style="ProtocolBreathing.TLabel",
                  font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        ttk.Label(self.breathing_card, textvariable=self.breathing_title, style="ProtocolBreathing.TLabel",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.breathing_description = ttk.Label(
            self.breathing_card, textvariable=self.breathing_text, style="ProtocolBreathing.TLabel",
            wraplength=850, justify="left")
        self.breathing_description.pack(fill="x")
        ttk.Label(self.breathing_card, textvariable=self.breathing_count, style="ProtocolBreathing.TLabel",
                  font=("TkDefaultFont", 18, "bold")).pack(anchor="w")
        self.safety_label = ttk.Label(
            body,
            text="IMPORTANT: The app cannot detect when you take a reading. Ensure actual readings are at least "
                 "one minute apart; if you miss a prompt, restart or follow your clinician's advice. "
                 "The timer sequence is a prompting aid, not a NICE requirement."
                 + (" Audio requires a working output device; watch the timer in case audio is muted."
                    if winsound is None else ""),
            wraplength=850, justify="left", padding=10, style="ProtocolSafety.TLabel",
        )
        self.safety_label.pack(fill="x", pady=(0, 8))
        self.guidance_button = ttk.Button(
            body, text="Show NICE home monitoring guidance (NG136)", command=self.show_guidance)
        self.guidance_button.pack(fill="x")
        body.bind("<Configure>", lambda event: (
            self.safety_label.configure(wraplength=max(1, event.width - 30)),
            self.breathing_description.configure(wraplength=max(1, event.width - 30)),
        ), add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)
        apply_current_appearance(self)
        self.geometry(f"{min(1000, self.winfo_screenwidth() - 40)}x{self.winfo_screenheight() - 100}")
        self.breathing_title.set(BREATHING_STAGES[2][0])
        self.breathing_text.set(BREATHING_STAGES[2][1])
        self.breathing_count.set("Breathe out gently: 5")
        self.voice_status.set("Some Windows voices could not be loaded. The other voices remain available.")
        self.speech_status.set("Spoken stage guidance is on; the breathing count is shown on screen.")
        self.breathing_card.pack(fill="x", before=self.safety_label, pady=(0, 10))
        self.update_idletasks()
        height = self.winfo_reqheight()
        self.breathing_card.pack_forget()
        self.breathing_title.set("")
        self.breathing_text.set("")
        self.breathing_count.set("")
        self.voice_status.set("")
        self.speech_status.set("")
        self.geometry(f"{min(1000, self.winfo_screenwidth() - 40)}x{height}")
        self.resizable(False, False)
        center_window(self, parent)
        self.deiconify()

    def reflow(self, event):
        compact = event.width < 700
        if compact == self.compact_layout:
            return
        self.compact_layout = compact
        if compact:
            self.timer_card.grid_configure(row=0, column=0, columnspan=2, padx=0, pady=(0, 8))
            self.options_card.grid_configure(row=1, column=0, columnspan=2)
        else:
            self.timer_card.grid_configure(row=0, column=0, columnspan=1, padx=(0, 8), pady=0)
            self.options_card.grid_configure(row=0, column=1, columnspan=1)

    def show_guidance(self):
        if self.guidance_window is not None and self.guidance_window.winfo_exists():
            self.guidance_window.lift()
            return
        window = tk.Toplevel(self)
        self.guidance_window = window
        window.withdraw()
        window.transient(self)
        window.title("NICE home monitoring guidance (NG136)")
        content = ttk.Frame(window, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="NICE home monitoring guidance (NG136)",
                  style="ProtocolHeading.TLabel").pack(anchor="w", pady=(0, 12))
        ttk.Label(
            content,
            text="For confirming a diagnosis: take two consecutive seated readings at least one minute apart, "
                 "twice daily, ideally morning and evening, for at least 4 days and ideally 7. Exclude day 1 "
                 "and average the remaining readings. Use a validated device and a suitable cuff in a quiet, "
                 "relaxed setting, with the arm supported.\n\n"
                 "The 5-minute, 1-minute and 3-minute timer sequence is a separate prompting aid, not a "
                 "NICE requirement. The app does not verify technique or diagnose hypertension. "
                 "Review results with your clinician.",
            wraplength=600, justify="left",
        ).pack(anchor="w")
        ttk.Label(
            content, text="Source: NICE NG136, recommendations 1.1.3-1.1.4 and 1.2.7",
            style="ProtocolMuted.TLabel",
        ).pack(anchor="w", pady=(12, 0))
        ttk.Button(content, text="Close", command=window.destroy).pack(anchor="e", pady=(12, 0))
        self.center_popup(window)
        window.grab_set()

    def center_popup(self, window):
        self.center_window(window, self)
        window.update_idletasks()
        x = window.winfo_x() + round(
            self.winfo_rootx() + self.winfo_width() / 2 - window.winfo_rootx() - window.winfo_width() / 2
        )
        y = window.winfo_y() + round(
            self.winfo_rooty() + self.winfo_height() / 2 - window.winfo_rooty() - window.winfo_height() / 2
        )
        window.geometry(f"{x:+d}{y:+d}")

    def show_error(self, title, message):
        previous_grab = self.grab_current()
        window = tk.Toplevel(self)
        window.withdraw()
        window.transient(self)
        window.title(title)
        content = ttk.Frame(window, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=title, style="ProtocolHeading.TLabel").pack(anchor="w", pady=(0, 12))
        ttk.Label(content, text=message, wraplength=500, justify="left").pack(anchor="w")
        ttk.Button(content, text="OK", command=window.destroy).pack(anchor="e", pady=(12, 0))
        self.center_popup(window)
        window.grab_set()
        try:
            self.wait_window(window)
        finally:
            if previous_grab is not None and previous_grab.winfo_exists():
                previous_grab.grab_set()

    def start(self):
        if self.phase != "ready":
            return
        self.phase = "rest"
        self.phase_started = time.monotonic()
        self.started_at = self.phase_started
        self.start_button.configure(state="disabled")
        self.phase_text.set("Resting before the first reading")
        self.prompt_text.set("Remain seated and relaxed")
        self.sync_noise()
        self.tick()

    def tick(self):
        self.timer_id = None
        self.check_speech()
        now = time.monotonic()
        elapsed = max(0, int(now - self.phase_started))
        if self.phase in ("rest", "pause", "interval", "reading"):
            total = max(0, int(now - self.started_at))
            self.clock_text.set(f"{total // 60:02d}:{total % 60:02d}")
        if self.phase == "rest":
            if elapsed >= 300:
                self.phase = "pause"
                self.phase_started = now
                self.phase_text.set("First reading: wait for one minute")
                self.prompt_text.set("Take first blood pressure reading")
                self.update_breathing()
                self.prompt_reading("Take the first blood pressure reading. Stay still and breathe normally. "
                                    "Wait at least one minute between readings.")
            else:
                self.update_breathing(elapsed)
        elif self.phase == "pause":
            if elapsed >= 60:
                self.phase = "interval"
                self.phase_started = now
                self.phase_text.set("Remain seated for another three minutes")
                self.prompt_text.set("Remain still and relaxed")
                self.sync_noise()
        elif self.phase == "interval":
            if elapsed >= 180:
                self.phase = "reading"
                self.phase_text.set("When the reading is finished, select Finish session.")
                self.prompt_text.set("Take second blood pressure reading")
                self.start_button.configure(text="Finish session", command=self.finish, state="normal")
                self.prompt_reading("Take the second blood pressure reading. Stay still and breathe normally.")
        if self.phase in ("rest", "pause", "interval", "reading") or self.speech_process is not None:
            self.timer_id = self.after(100, self.tick)

    def finish(self):
        if self.phase != "reading":
            return
        total = max(0, int(time.monotonic() - self.started_at))
        self.clock_text.set(f"{total // 60:02d}:{total % 60:02d}")
        self.phase = "complete"
        self.phase_text.set("The session has ended.")
        self.prompt_text.set("Session complete")
        self.start_button.configure(state="disabled")
        if self.timer_id is not None and self.speech_process is None:
            self.after_cancel(self.timer_id)
            self.timer_id = None

    def reset(self):
        if self.timer_id is not None:
            self.after_cancel(self.timer_id)
            self.timer_id = None
        self.phase = "ready"
        self.stop_speech()
        self.stop_chime()
        self.update_breathing()
        self.sync_noise()
        self.clock_text.set("00:00")
        self.phase_text.set("Press Start and remain seated.")
        self.prompt_text.set("Ready to begin")
        self.start_button.configure(text="Start", command=self.start, state="normal")

    def close(self):
        if self.timer_id is not None:
            self.after_cancel(self.timer_id)
            self.timer_id = None
        self.phase = "ready"
        speech_stopped = self.stop_speech()
        chime_stopped = self.stop_chime()
        noise_stopped = self.sync_noise()
        if not speech_stopped or not chime_stopped or not noise_stopped:
            return False
        if self.voice_job is not None:
            self.after_cancel(self.voice_job)
            self.voice_job = None
        self.destroy()
        return True

    def toggle_breathing(self):
        if not self.breathing_enabled.get():
            if not self.stop_speech():
                self.breathing_enabled.set(True)
                return
            self.speech_enabled.set(False)
            self.speech_button.configure(state="disabled")
            self.voice_picker.configure(state="disabled")
            self.speech_status.set("")
        else:
            self.speech_button.configure(state="normal")
        self.breathing_stage = None
        elapsed = max(0, int(time.monotonic() - self.phase_started)) if self.phase == "rest" else None
        self.update_breathing(elapsed)

    def update_breathing(self, elapsed=None):
        if not self.breathing_enabled.get() or self.phase not in ("ready", "rest"):
            self.breathing_card.pack_forget()
            self.breathing_stage = None
            return
        if not self.breathing_card.winfo_manager():
            self.breathing_card.pack(fill="x", before=self.safety_label, pady=(0, 10))
        if self.phase == "ready":
            self.breathing_title.set("Ready to begin")
            self.breathing_text.set("Guidance starts when you press Start. Follow your clinician's advice.")
            self.breathing_count.set("")
            self.breathing_stage = None
            return
        if elapsed is None:
            elapsed = max(0, int(time.monotonic() - self.phase_started))
        stage = 0 if elapsed < 60 else 1 if elapsed < 120 else 2 if elapsed < 240 else 3
        title, text = BREATHING_STAGES[stage]
        if stage == 2:
            cycle = (elapsed - 120) % 10
            direction = "Breathe in gently" if cycle < 5 else "Breathe out gently"
            count = f"{direction}: {cycle % 5 + 1}"
        else:
            count = ""
        if self.breathing_count.get() != count:
            self.breathing_count.set(count)
        if stage != self.breathing_stage:
            self.breathing_stage = stage
            self.breathing_title.set(title)
            self.breathing_text.set(text)
            if self.speech_enabled.get():
                self.speak(f"{title}. {text}")

    def toggle_speech(self):
        if not self.speech_enabled.get():
            if not self.stop_speech():
                self.speech_enabled.set(True)
                return
            self.speech_status.set("")
            self.voice_picker.configure(state="disabled")
        else:
            if not self.voices_started:
                self.discover_voices()
            elif self.voice_names:
                self.voice_picker.configure(state="readonly")
            if self.phase == "rest":
                self.breathing_stage = None
                self.update_breathing()

    def discover_voices(self):
        self.voices_started = True
        self.voice_status.set("Finding installed Windows voices..." if winsound is not None
                              else "Finding installed voices...")

        def worker():
            self.voice_results.put(discover_windows_voices() if winsound is not None else discover_linux_voices())

        try:
            threading.Thread(target=worker, daemon=True).start()
        except RuntimeError as exc:
            self.voices_started = False
            default = "Windows default" if winsound is not None else "The default voice"
            self.voice_status.set(f"Voice selection unavailable: {exc}. {default} will be used.")
            return
        self.voice_job = self.after(100, self.receive_voices)

    def receive_voices(self):
        self.voice_job = None
        try:
            voices, error = self.voice_results.get_nowait()
        except queue.Empty:
            self.voice_job = self.after(100, self.receive_voices)
            return
        self.voice_names = {}
        if self.piper:
            self.voice_names["eSpeak NG default"] = {"engine": "espeak", "id": None}
        for voice in voices:
            if voice.get("engine") == "modern":
                label = f"{voice['name']} ({voice['gender']}, {voice['language']}, Windows modern)"
            elif voice.get("engine") == "espeak":
                label = f"{voice['name']} ({voice['language']}, {voice['gender']})"
            else:
                label = f"{voice['name']} ({voice['gender']})"
            unique_label = label
            number = 2
            while unique_label in self.voice_names:
                unique_label = f"{label} [{number}]"
                number += 1
            self.voice_names[unique_label] = voice
        self.voice_picker.configure(values=(self.default_voice, *self.voice_names))
        if self.voice_names and self.speech_enabled.get():
            self.voice_picker.configure(state="readonly")
        if error:
            label = "Windows voices" if winsound is not None else "voices"
            self.voice_status.set(f"Some {label} could not be loaded: {error}.")
        elif not self.voice_names:
            self.voice_status.set("No compatible Windows voices were found." if winsound is not None
                                  else "No compatible voices were found.")
        elif winsound is not None:
            genders = {voice["gender"].casefold() for voice in voices}
            missing = [gender for gender in ("male", "female") if gender not in genders]
            self.voice_status.set(
                f"No Windows voice labelled {' or '.join(missing)} is available." if missing else ""
            )
        else:
            self.voice_status.set("")

    def speak(self, text, *, reading=False):
        if not self.stop_speech():
            self.speech_enabled.set(False)
            return False
        choice = self.voice_choice.get()
        selected = self.voice_names.get(choice)
        if choice != self.default_voice and selected is None:
            self.speech_enabled.set(False)
            self.voice_picker.configure(state="disabled")
            self.speech_status.set("The selected voice is unavailable. Visual guidance continues.")
            return False
        if winsound is None:
            return self.speak_linux(text, selected, reading)
        if selected and selected.get("engine") == "modern":
            script = modern_speech_script(selected["id"], text)
        else:
            name = selected["name"] if selected else None
            select = f"$voice.SelectVoice('{name.replace(chr(39), chr(39) * 2)}'); " if name else ""
            script = (
                "$ErrorActionPreference = 'Stop'; Add-Type -AssemblyName System.Speech; "
                "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"try {{ {select}$voice.Speak('{text.replace(chr(39), chr(39) * 2)}') }} "
                "finally { $voice.Dispose() }"
            )
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        try:
            self.speech_process = subprocess.Popen(
                [str(powershell_path()), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as exc:
            self.speech_enabled.set(False)
            self.voice_picker.configure(state="disabled")
            self.speech_status.set(f"Spoken guidance could not start: {exc}. Visual guidance continues.")
            return False
        self.speech_is_reading = reading
        self.speech_status.set("Spoken stage guidance is on; the breathing count is shown on screen.")
        return True

    def speak_linux(self, text, selected, reading):
        try:
            player = linux_audio_player()
            if selected is None and self.piper:
                python, model = self.piper
                command = [
                    str(python), "-m", "piper_tts", "-m", str(model),
                    "--length-scale", "1.3", "--sentence-silence", "0.6",
                    "-f", "-", "--", text,
                ]
            else:
                command = ["espeak-ng", "--stdout"]
                if selected and selected["id"]:
                    command.extend(["-v", selected["id"]])
                command.append(text)
            self.speech_synth_process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
            stream = self.speech_synth_process.stdout
            try:
                arguments = [player] if Path(player).name == "paplay" else [player, "-"]
                self.speech_process = subprocess.Popen(
                    arguments, stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            finally:
                stream.close()
        except (OSError, RuntimeError) as exc:
            stopped = self.stop_speech()
            stop_error = "" if stopped else f" {self.speech_status.get()}"
            self.speech_enabled.set(False)
            self.voice_picker.configure(state="disabled")
            self.speech_status.set(f"Spoken guidance could not start: {exc}.{stop_error} Visual guidance continues.")
            return False
        self.speech_is_reading = reading
        self.speech_deadline = time.monotonic() + 30 + len(text.split())
        self.speech_status.set("Spoken stage guidance is on; the breathing count is shown on screen.")
        return True

    def prompt_reading(self, text):
        noise_stopped = self.sync_noise()
        speech_attempted = self.breathing_enabled.get() and self.speech_enabled.get()
        if speech_attempted and self.speak(text, reading=True):
            return
        if noise_stopped:
            if speech_attempted:
                self.play_chime_after_speech_failure()
            else:
                self.play_chime()
        else:
            self.bell()

    def play_chime_after_speech_failure(self):
        speech_error = self.speech_status.get()
        self.play_chime()
        chime_status = self.speech_status.get()
        if chime_status != speech_error:
            self.speech_status.set(f"{speech_error} {chime_status}".strip())
        if self.chime_process is not None:
            self.chime_speech_error = speech_error

    def play_chime(self):
        try:
            if not self.chime_file.is_file():
                raise FileNotFoundError("The reading chime is missing")
            if winsound is None:
                if not self.stop_chime():
                    self.bell()
                    return
                player = linux_audio_player()
                self.chime_process = subprocess.Popen(
                    [player, str(self.chime_file)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self.chime_started = time.monotonic()
                self.speech_status.set("")
                self.chime_job = self.after(100, self.check_chime)
            else:
                winsound.PlaySound(
                    str(self.chime_file), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
        except (OSError, RuntimeError) as exc:
            self.speech_status.set(f"Could not play reading chime: {exc}. Using the system alert.")
            self.bell()

    def check_chime(self):
        self.chime_job = None
        result = self.chime_process.poll()
        if result is None:
            if time.monotonic() - self.chime_started >= 10:
                speech_error = self.chime_speech_error
                if self.stop_chime():
                    self.speech_status.set(
                        f"{speech_error} Reading chime timed out. Using the system alert.".strip()
                    )
                    self.bell()
                else:
                    if speech_error:
                        self.speech_status.set(f"{speech_error} {self.speech_status.get()}")
                    self.chime_job = self.after(500, self.check_chime)
                return
            self.chime_job = self.after(100, self.check_chime)
            return
        self.chime_process = None
        self.chime_started = None
        if result != 0:
            self.speech_status.set(
                f"{self.chime_speech_error} Reading chime failed (error {result}). Using the system alert.".strip()
            )
            self.bell()
        self.chime_speech_error = ""

    def stop_chime(self):
        if self.chime_process is None:
            self.chime_speech_error = ""
            return True
        try:
            if self.chime_process.poll() is None:
                self.chime_process.terminate()
                self.chime_process.wait(timeout=0.5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.speech_status.set(f"Could not stop reading chime: {exc}. Try again.")
            return False
        self.chime_process = None
        self.chime_started = None
        self.chime_speech_error = ""
        if self.chime_job is not None:
            self.after_cancel(self.chime_job)
            self.chime_job = None
        return True

    def check_speech(self):
        if self.speech_process is None:
            return
        if self.speech_deadline is not None and time.monotonic() >= self.speech_deadline:
            reading = self.speech_is_reading
            if self.stop_speech():
                self.speech_is_reading = reading
                self.speech_failed("Spoken guidance timed out. Visual guidance continues.")
            return
        result = self.speech_process.poll()
        if self.speech_synth_process is not None:
            synth_result = self.speech_synth_process.poll()
            if result is None or synth_result is None:
                return
            self.speech_synth_process = None
            result = result or synth_result
        if result is not None:
            self.speech_process = None
            self.speech_deadline = None
            if result != 0:
                self.speech_failed(f"Spoken guidance failed (error {result}). Visual guidance continues.")
            self.speech_is_reading = False

    def speech_failed(self, message):
        self.speech_enabled.set(False)
        self.voice_picker.configure(state="disabled")
        self.speech_status.set(message)
        if self.speech_is_reading and self.phase in ("pause", "reading", "complete"):
            if self.noise_playing:
                self.bell()
            else:
                self.play_chime_after_speech_failure()
        self.speech_is_reading = False

    def stop_speech(self):
        try:
            for process in (self.speech_process, self.speech_synth_process):
                if process is not None and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=0.5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.speech_status.set(f"Could not stop spoken guidance: {exc}. Try again.")
            return False
        self.speech_process = None
        self.speech_synth_process = None
        self.speech_is_reading = False
        self.speech_deadline = None
        return True

    def toggle_noise(self):
        if self.noise_enabled.get() and not self.noise_file.is_file():
            path = filedialog.askopenfilename(
                parent=self, title="Select a pink noise WAV file",
                filetypes=(("WAV audio", "*.wav"), ("All files", "*.*")),
            )
            if not path:
                self.noise_enabled.set(False)
                return
            self.noise_file = Path(path)
        self.sync_noise()

    def sync_noise(self):
        should_play = self.noise_enabled.get() and self.phase in ("rest", "interval")
        if should_play and not self.noise_playing:
            if not self.noise_file.is_file():
                self.noise_enabled.set(False)
                self.show_error(
                    "Could not play pink noise",
                    "The selected WAV file is no longer available. Tick Pink noise to choose a file.",
                )
                return False
            try:
                if winsound is None:
                    self.noise_process = subprocess.Popen(
                        [linux_audio_player(), str(self.noise_file)],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    self.noise_job = self.after(100, self.check_noise)
                else:
                    winsound.PlaySound(
                        str(self.noise_file),
                        winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT,
                    )
            except (OSError, RuntimeError) as exc:
                self.noise_enabled.set(False)
                if winsound is None:
                    self.speech_status.set(f"Could not play pink noise: {exc}.")
                else:
                    self.show_error("Could not play pink noise", str(exc))
                return False
            self.noise_playing = True
        elif not should_play and self.noise_playing:
            try:
                if winsound is None:
                    if self.noise_process.poll() is None:
                        self.noise_process.terminate()
                        self.noise_process.wait(timeout=0.5)
                    self.noise_process = None
                    if self.noise_job is not None:
                        self.after_cancel(self.noise_job)
                        self.noise_job = None
                else:
                    winsound.PlaySound(None, 0)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                if winsound is None:
                    self.speech_status.set(f"Could not stop pink noise: {exc}.")
                else:
                    self.show_error("Could not stop pink noise", str(exc))
                return False
            self.noise_playing = False
        return True

    def check_noise(self):
        self.noise_job = None
        result = self.noise_process.poll()
        if result is None:
            self.noise_job = self.after(100, self.check_noise)
            return
        self.noise_process = None
        self.noise_playing = False
        if result:
            self.noise_enabled.set(False)
            self.speech_status.set(f"Pink noise playback failed (error {result}).")
            return
        self.sync_noise()
