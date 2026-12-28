# Piper speech settings

Reference for reproducing the Prompted BP Assistant's preferred voice and
calming pacing, including in the future Windows version. Recorded on
2026-12-28.

## Final settings

| Setting | Value |
| --- | --- |
| Engine | Piper (`piper-tts`); tested with version 1.9.2 |
| Voice | `en_GB-cori-high` (British English, single speaker) |
| Phoneme length scale | `1.3` |
| Additional sentence silence | `0.6` seconds between sentences |
| Output | WAV audio, played locally |

The intent is a slower, calm and reassuring voice, with time to absorb each
instruction. The user listened to these settings and confirmed they were
appropriate.

Piper's length scale adjusts phoneme duration: a larger number makes speech
slower. The model's default is `1.0`. It does not imply that every complete
prompt will be exactly 30% longer: sentence boundaries, natural timing and
synthesis variation affect the result. Sentence silence is additional to the
voice's natural pauses and is inserted between sentences.

## How the settings evolved

1. Cori high was introduced using the model's default speed.
2. The length scale was set to `1.2` for a slightly slower delivery. A sample
   of guidance and reading prompts was approximately 11% slower overall than
   the default in one measurement.
3. After listening, the user requested more slowing and longer pauses. The
   final settings are `1.3` and `0.6` seconds of additional sentence silence.

## Exact model

- Model: `en_GB-cori-high.onnx`
- Configuration: `en_GB-cori-high.onnx.json`
- Source revision: `6992629d6fdfcf57cbf19cae34e747a532a390f6`
- Model SHA-256:
  `470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903`
- Configuration SHA-256:
  `9e7fb5b5671612c22f3c81cbe46c1ae87b031a4632bcb509e499dad6f1e2adec`
- [Model card](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/MODEL_CARD)

The version range recorded in [requirements-piper.txt](requirements-piper.txt)
is `piper-tts>=1.9.2,<2`. Different engine or model versions may sound or
behave differently; recheck pacing before changing them.

## Piper command

The Linux app launches Piper with an argument list equivalent to:

```text
python -m piper_tts -m <path-to-en_GB-cori-high.onnx> --length-scale 1.3 --sentence-silence 0.6 -f - -- <prompt-text>
```

`-f -` writes WAV data to standard output. On Linux the application pipes that
data to the first available player of `paplay`, `pw-play` and `aplay`. The
model configuration file must be next to the model. Piper synthesis is local;
the model and engine must be installed before offline use.

For a standalone Windows listening test, with Piper installed and the model
and configuration in the current directory:

```powershell
python -m piper_tts -m .\en_GB-cori-high.onnx --length-scale 1.3 --sentence-silence 0.6 -f .\cori-sample.wav -- "Sit comfortably. Breathe naturally."
```

Play the resulting WAV file using a local audio player. This command is a
listening example, not a completed Windows integration.

## Application behaviour and timing

- Current Piper integration is Linux-only, in
  [monitoring_protocol_view.py](bp_app/monitoring_protocol_view.py). Windows
  continues to use its existing Windows speech engines.
- When the local Piper environment and both model files exist, Cori is the
  Linux default. eSpeak NG remains selectable; its speed is unchanged.
- Spoken guidance is optional. Reading prompts use speech when enabled;
  otherwise they use a chime. If speech fails, the app reports the error and
  uses the reading alert. eSpeak can be selected manually afterward; switching
  to it is not automatic.
- Speech has a timeout of 30 seconds plus one second per prompt word. Visual
  guidance and the timer remain important if audio is unavailable or muted.
  Do not allow slower speech or pauses to delay the reading prompt or change
  the session's 5-minute, 1-minute and 3-minute timer sequence.
- In a local synthesis check, the four breathing-stage prompts were
  approximately 18.8, 16.8, 30.0 and 13.3 seconds long; the two reading
  prompts were approximately 8.9 and 5.2 seconds. Each had inserted silent
  pauses and fit within its stage. These are sample audio durations, not
  guarantees of startup or playback time on other hardware.

For Windows, preserve the existing voice choices and timer behaviour, and
test startup latency, playback, cancellation, timeout, muted or unavailable
audio and chime fallback. Listen to the full prompts on the target machine;
the desired calming effect is subjective.

## Distribution and permissions

Piper is GPL-3.0-or-later. The Cori high creator describes the model as public
domain, but engine, model, source-recording and redistribution terms should
be reviewed for the intended Windows and Linux distribution. Keep the
model card and permission records with the release documentation. See
[todo.md](todo.md) and [Piper's licensing guidance](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md).
