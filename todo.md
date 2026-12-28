# Audio and Piper audit

Audit date: 2026-12-28. Scope: the Linux Prompted BP Assistant audio work,
its package and the permissions needed to distribute it. This is not a legal
opinion or a full audit of the application.

## What is in place

- The assistant uses `paplay`, `pw-play` or `aplay` for its reading chime,
  pink noise and speech output. It chooses the first player found, not the
  first player that successfully plays audio.
- eSpeak NG provides offline speech. When the separately installed Piper
  environment and Cori high model files are present, Cori is the default;
  eSpeak remains selectable. Piper and the model are **not** bundled in the
  Debian package.
- The model and Python environment were installed locally for testing. The
  user confirmed that the chime, pink noise, eSpeak and Cori speech work in
  the tested WSLg environment. That does not establish behaviour on other
  systems or constitute clinical validation.
- The focused Linux audio and Debian package tests passed: 20 tests on
  2026-12-28. An actual Cori reading prompt also played through the app.
- The work is currently uncommitted. The README contains optional Piper setup
  instructions; the Debian package includes the Piper requirements file, but
  installs neither Piper nor a voice model automatically.

## Permission and licence checklist

- [ ] **Decide the distribution model:** keep Piper and Cori as separate
  user downloads, or distribute them with the app. Record which files,
  platforms and download channels the decision covers.
- [ ] **Piper engine:** review the [Piper licence guidance][piper-licence]
  and GPL-3.0-or-later terms for the actual distribution and integration
  approach. Work out required copyright notices, licence texts, source
  availability and any compatibility obligations. A separate permission is
  not automatically needed if the applicable licence terms are met; seek
  clarification or alternative terms if needed.
- [ ] **Cori high model:** preserve the [pinned model card][cori-card] and
  [creator's public-domain statement][cori-creator]. The creator describes
  Cori high as trained from scratch on LibriVox recordings and labels it
  public domain. Piper itself makes no licence grant over voice models and
  notes that model/training-data rights may be legally uncertain. Confirm
  that the statement covers the exact model and intended redistribution in
  relevant jurisdictions; request written clarification from the creator if
  desired or advised. Do not treat this checklist as legal clearance.
- [ ] **AudioCheck pink noise:** identify the exact source and rights holder
  of `bp_app/assets/audiocheck.net_pinknoise.wav`, and obtain written
  permission to bundle and redistribute that recording with this
  non-commercial app, or replace it with an independently created or
  appropriately licensed recording. [AudioCheck][audiocheck] says its
  tests are for personal and educational use and commercial use requires
  permission; that statement alone does not establish redistribution rights.
  The current Debian builder includes the recording.
- [ ] **Reading chime:** establish the source and licence of
  `bp_app/assets/reading_chime.wav`; retain evidence of permission to
  redistribute it, or replace it with an appropriately licensed sound.
- [ ] **Application and dependencies:** establish the licence and rights for
  the application and its upstream code, including Omblepy, and audit the
  notices and licences for distributed dependencies and assets. No tracked
  `LICENSE`, `COPYING` or `NOTICE` file was found in this checkout during
  this audit. eSpeak NG is installed as a system package; separately review
  its and the other packaged dependencies' distribution obligations.
- [ ] Keep permission replies, licence versions, attribution wording, model
  cards and a record of what is shipped together with the release records.
  Obtain legal advice where needed, especially for redistribution.

## Permission request notes

Use the placeholders below and retain the reply. Do not claim that permission
has already been granted.

### Piper project

> We are developing a non-commercial Linux blood-pressure logging application.
> It invokes the separately installed Piper CLI for offline spoken prompts.
> We are considering [user-installed / bundled] Piper and [user-downloaded /
> bundled] voice models in [distribution format]. Please confirm the
> recommended licensing and source/notice obligations for this arrangement,
> and whether any separate permissions or additional terms apply.

Reference: [Piper licensing guidance][piper-licence].

### Cori high creator

> We would like to use the exact Cori high Piper model identified below for
> offline spoken guidance in a non-commercial Linux application. We are
> considering [linking users to the model / bundling and redistributing it].
> Your website describes Cori high as public domain. Could you confirm that
> this covers the model weights and our intended use and redistribution, and
> tell us whether any attribution or other conditions are requested?

Model: `en_GB-cori-high.onnx`, repository revision
`6992629d6fdfcf57cbf19cae34e747a532a390f6`, SHA-256
`470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903`.
This hash was verified against the locally downloaded model.

### AudioCheck

> We would like to include and redistribute the pink-noise recording
> `audiocheck.net_pinknoise.wav` with a non-commercial Linux blood-pressure
> logging application, for optional offline background playback during a
> timed session. Does the exact recording and our intended distribution
> qualify for your permission? If so, please specify the allowed distribution,
> attribution, conditions and any fee.

First verify the recording's provenance and provide the rights holder with
the exact file or an agreed identifier.

## Engineering and release follow-up

- [x] **Fix the speech error-reporting gap:** preserve the speech error when
  the fallback chime starts or fails, with regression tests covering the real
  chime path. See [`prompt_reading` and `play_chime`](bp_app/monitoring_protocol_view.py).
- [ ] Test the full timed session, both reading prompts, reset/close,
  disconnects, muted audio, missing/corrupt model, slow synthesis, and the
  fallback on supported Linux/PulseAudio/PipeWire configurations. Confirm
  that a failed player is reported; the implementation does not retry another
  installed player automatically.
- [ ] Verify Piper installation and package instructions on a clean supported
  Ubuntu/Debian system, including Python/ONNX compatibility and an offline
  session after setup. Consider pinning reviewed dependency versions and
  verifying downloaded model checksums.
- [x] Update the bundled user guide's speech section for Linux eSpeak NG and
  optional Piper, and rebuild the guide through the existing guide tooling.
- [ ] Hardware-test the new in-app Linux Bluetooth confirmation, denial and
  cleanup on supported systems. Evolv pairing and user 1 import worked under
  WSLg using a separately started `bluetoothctl` agent; that does not verify
  the new in-app agent or other Linux configurations.
- [ ] Review the uncommitted changes and release assets before distribution;
  ensure pending third-party permissions are resolved first.
- [ ] For Flatpak and other releases, ship an empty database or initialise one
  for each user. Never include the local test database or its dummy patient,
  GP details, sessions or readings in a distribution.

[piper-licence]: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md
[cori-card]: https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/MODEL_CARD
[cori-creator]: https://brycebeattie.com/files/tts/
[audiocheck]: https://www.audiocheck.net/
