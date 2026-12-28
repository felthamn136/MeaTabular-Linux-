# MeaTabular BP for Linux

MeaTabular BP is a work-in-progress Linux desktop application for recording and
reviewing blood pressure readings locally. It is for record keeping and
information, not diagnosis or a substitute for professional advice.

## Current build

- **Linux version:** `0.1.0-alpha.1`, defined in
  [`bp_app/assets/app_version.txt`](bp_app/assets/app_version.txt). Application
  versions are independent of database schema versions.
- **AppImage:** x86_64 local-test prototype, built on Ubuntu 26.04. It has not
  been verified on older distributions or other architectures and is **not
  cleared for redistribution**: the licences and permissions for Piper, the
  Cori voice and bundled audio still need review.
- **Debian package:** built from source with system dependencies installed by
  APT. The alpha version is encoded as `0.1.0~alpha.1` in the package name.
  This version sorts below older, higher-numbered Linux packages, so replacing
  one may require an explicit downgrade.
- **Testing:** Bluetooth pairing and import with an Omron Evolv have been
  tested under WSLg; other Linux systems and monitors need further testing.
  Some window-position tests are unreliable under WSLg.

Both Linux package builders include application assets, not an existing
readings database. New installations create an empty database.

## Features

- Manual entry, CSV import, Bluetooth import, measurement history and notes.
- Charts, statistics, sessions, reviewed assessments and PDF reports.
- Personal details, medication information, agreed values and database backup.
- Prompted BP Assistant with audio alerts and offline spoken guidance.
- Searchable offline Help. Guide printing is not supported on Linux, and parts
  of the guide still describe the earlier Windows version.

## Run from source

The application needs Python 3.10 or later, Tkinter and a graphical Linux
desktop. On Ubuntu/Debian, install the system components and Python packages:

```sh
sudo apt install python3 python3-venv python3-tk fonts-dejavu-core xdg-utils pulseaudio-utils espeak-ng bluez dbus
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bp_test_display.py
```

An audio service is needed for sound, a PDF viewer for report previews, and
Bluetooth hardware and services for monitor connections. Other distributions
may use different package names. Under WSLg, PDF previews use `gio` when
available to respect the Linux viewer association.

## Build and install the Debian package

On Ubuntu/Debian, build from the repository root with Python 3 and
`dpkg-deb` available:

```sh
python3 tools/build_linux_deb.py
sudo apt install ./dist/meatabular-bp_0.1.0~alpha.1_all.deb
```

The builder prints the output path; use that path if the application version
has changed. Installation requires administrator permission and enabled APT
repositories containing the package dependencies. Launch **MeaTabular BP**
from the application menu or run `meatabular-bp`.

## Build the local-test AppImage

Build on Debian-family x86_64 Linux with Python 3.11 or later. Provide:

- A dedicated, relocatable standalone Python runtime with Tk.
- `uv` and the official x86_64 `appimagetool`.
- The tested Cori voice files and `MODEL_CARD` (see
  [Optional Piper voice](#optional-piper-voice)).
- `dpkg-query`, `ldd`, `mksquashfs`, eSpeak NG, PulseAudio utilities and
  DejaVu fonts.

```sh
python3 tools/build_linux_appimage.py \
  --runtime /path/to/standalone-python \
  --uv /path/to/uv \
  --appimagetool /path/to/appimagetool-x86_64.AppImage \
  --voice-dir "$HOME/.local/share/meatabular-bp/piper/voices"
./dist/MeaTabular-BP-0.1.0-alpha.1-x86_64.AppImage
```

Use the path printed by the builder if the version changes. The builder checks
the voice files against the tested hashes, downloads Python dependencies during
the build and refuses to overwrite an existing AppImage. The resulting image
bundles Python, application dependencies, Piper/Cori, eSpeak NG, an audio
player and report fonts; it does not download them at launch. This is not yet a
reproducible, distribution-ready release process.

The host still needs a graphical desktop and compatible libraries, plus an
audio service, PDF viewer and Bluetooth hardware and services as needed. If
FUSE is unavailable, launch with:

```sh
APPIMAGE_EXTRACT_AND_RUN=1 ./dist/MeaTabular-BP-0.1.0-alpha.1-x86_64.AppImage
```

## Data and backups

Source and Debian installations use `~/SQLite_UserDate/readings.sqlite3`
and working data under `~/.mea-tabular-bp/readings`. The AppImage uses its
own database at
`~/.local/share/meatabular-bp-appimage/SQLite_UserDate/readings.sqlite3`
and working data under `~/.local/share/meatabular-bp-appimage/readings`.
It does not automatically import the source installation's database.

Use **Settings > Back up database...** and keep separate backups for each
installation. Databases, temporary files, backups and exported reports can
contain unencrypted personal information: protect the account, device and
backups.

## Bluetooth on Linux

Enable Bluetooth, choose the exact monitor model in **Device Setup**, and
select **Find nearby devices**. For an Evolv, hold its Bluetooth button until
`-P-` blinks, then select **Pair monitor** and approve only the intended
monitor in the desktop Bluetooth prompt.

If no desktop prompt is available, select **Use in-app Linux pairing
confirmation** before pairing. The app asks for permission, temporarily
becomes the default Bluetooth agent and rejects requests for other devices.
It supports authorization and numeric confirmation, not PIN entry; an
existing desktop agent may need restarting afterward.

Pairing can change a monitor's pairing configuration and affect other
connections. Do not reset the monitor as routine troubleshooting. After
pairing, put it into normal transfer mode and select **Connect and save
device**. Pairing alone does not import readings; the connection imports
monitor user 1 into the current database.

WSLg requires a Bluetooth adapter attached to Linux; the host's Bluetooth is
not automatically shared. Bluetooth behavior varies by adapter and Linux
system. The included Omblepy drivers cover multiple Omron models, but their
presence does not mean they have been tested with this Linux application.

To check BLE discovery or a connection from a source checkout:

```sh
.venv/bin/python bluetooth_test.py
.venv/bin/python bluetooth_test.py --address AA:BB:CC:DD:EE:FF
```

This test does not explicitly pair, read measurements or write device data.
A successful connection does not guarantee that monitor import will work.

## Optional Piper voice

The Prompted BP Assistant can use eSpeak NG or the offline Piper Cori high
voice. For a source or Debian installation, install Piper separately and
download the voice and model card:

```sh
python3 -m venv ~/.local/share/meatabular-bp/piper/venv
~/.local/share/meatabular-bp/piper/venv/bin/python -m pip install -r requirements-piper.txt
mkdir -p ~/.local/share/meatabular-bp/piper/voices
cd ~/.local/share/meatabular-bp/piper/voices
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/en_GB-cori-high.onnx
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/en_GB-cori-high.onnx.json
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/MODEL_CARD
```

For the Debian package, use
`/usr/share/meatabular-bp/requirements-piper.txt` instead of the checkout's
requirements file. Reopen the app after installation. Cori becomes the default
when Piper and both model files are available; eSpeak NG remains selectable.
The AppImage already bundles Piper and Cori.

Piper is GPL-3.0-or-later. Review its licence and the voice model card before
redistribution. The assistant uses the bundled chime and pink-noise recording
with `paplay`, `pw-play` or `aplay`. If chime playback fails, the app reports
the error and uses the system alert, which may be muted.

## Development and documentation

Run the test suite from the repository root:

```sh
.venv/bin/python -m unittest discover
```

Some GUI tests require a graphical display. The current guide is available at
[`user_guides/Mea_Tabula_User_Guide_Current.pdf`](user_guides/Mea_Tabula_User_Guide_Current.pdf);
the bundled offline Help asset is
[`bp_app/assets/user_guide.zip`](bp_app/assets/user_guide.zip).

MeaTabular includes [Omblepy](https://github.com/userx14/omblepy) and its
device drivers for Omron Bluetooth communication. Thanks to its contributors
and to the related [UBPM project](https://codeberg.org/LazyT/ubpm).
