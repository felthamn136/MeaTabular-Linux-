# MeaTabularBP for Linux

This is a work-in-progress Linux adaptation of the existing MeaTabularBP
application. It includes local measurement history, manual entry, CSV import,
charts, and reports. Bluetooth pairing and import with an Omron Evolv have
been tested under WSLg; other Linux systems and monitors still need testing.
On Linux the Prompted BP
Assistant uses the bundled reading chime and pink-noise recording with `paplay`,
`pw-play`, or `aplay`, and uses eSpeak NG or optionally Piper for spoken guidance. If chime playback
fails, it displays an error and uses the system alert, which may be muted. Printing the
bundled guide is Windows-only; the guide still describes the Windows version.
Some window-position tests are unreliable under WSLg, so Linux window
positioning needs further validation.

### Versioning

The Linux edition has its own version sequence, starting with
`0.1.0-alpha.1` for the first AppImage prototype. Alpha builds are early tests;
beta versions will follow broader testing. Application versions are separate
from database schema versions. The reset sorts below earlier Linux package
versions, so replacing a higher-numbered Debian package may require an
explicit downgrade.

### Local-test AppImage

The x86_64 AppImage is a local-test prototype, **not yet cleared for
redistribution**. The licences and permissions for Piper, the Cori voice and
the bundled audio still need review. It contains Python, the application
dependencies, Piper/Cori, eSpeak NG, an audio player and report fonts; no
existing database is bundled. It was built on Ubuntu 26.04 and has not been
verified on older distributions or other architectures. A graphical desktop,
compatible host libraries, an audio service, a PDF viewer, and Bluetooth
services and hardware are still needed where applicable.

On first launch it creates an empty database at
`~/.local/share/meatabular-bp-appimage/SQLite_UserDate/readings.sqlite3`.
Later launches reuse it. This is separate from the source installation's
database, which is not imported or changed. Back up the AppImage database
separately; it can contain unencrypted personal information.

To build a local prototype on Debian-family x86_64 Linux, supply a dedicated
relocatable Python runtime with Tk, `uv`, the official x86_64 `appimagetool`,
and the previously downloaded Cori files and `MODEL_CARD` (see below). The
build also requires `dpkg-query`, `ldd`, `mksquashfs`, eSpeak NG, PulseAudio
utilities, and DejaVu fonts. Dependencies are downloaded at build time; running
the resulting app does not download them.

```sh
python3 tools/build_linux_appimage.py \
  --runtime /path/to/standalone-python \
  --uv /path/to/uv \
  --appimagetool /path/to/appimagetool-x86_64.AppImage \
  --voice-dir "$HOME/.local/share/meatabular-bp/piper/voices"
./dist/MeaTabular-BP-0.1.0-alpha.1-x86_64.AppImage
```

The builder checks the tested Cori model hashes and refuses to overwrite an
existing output. Use the version printed by the builder in the launch command.
If FUSE is unavailable, run the image with
`APPIMAGE_EXTRACT_AND_RUN=1`; this extracts it temporarily on each launch.
The bundled Cori voice uses the tested slower pacing. The standalone runtime
and Python packages must be suitable for the build system; this is not yet a
reproducible, distribution-ready release process.

### Ubuntu/Debian installation

Build the package from the source checkout, then install it with APT:

```sh
python3 tools/build_linux_deb.py
sudo apt install ./dist/meatabular-bp_*_all.deb
```

APT installs the application and its available system and Python dependencies,
including the audio player, speech engine, PDF viewer, and Bluetooth support. Building needs
Python 3 and `dpkg-deb`; installation needs administrator permission, enabled
package repositories and an internet connection. Launch **MeaTabular BP** from
the application menu or run `meatabular-bp`. A graphical desktop, working audio
service and Bluetooth hardware are still needed for those features.

For source development on Ubuntu, install Python with Tkinter, a PDF opener,
and the DejaVu fonts, then install the Python dependencies:

```sh
sudo apt install python3 python3-venv python3-tk fonts-dejavu-core xdg-utils pulseaudio-utils espeak-ng bluez dbus
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bp_test_display.py
```

The application requires a graphical desktop (or WSLg). It stores the source
version's database at `~/SQLite_UserDate/readings.sqlite3` and other working
data under `~/.mea-tabular-bp/readings`. These files and exported reports can
contain unencrypted health information; protect the account, device and backups.
Measurements and assessments are not diagnoses.
PDF previews open in the system's default PDF viewer. Under WSL the app uses
`gio` when available so the Linux viewer association is respected.

### Bluetooth pairing on Linux and WSL

Turn on Linux Bluetooth, select the exact monitor in **Device Setup**, and use
**Find nearby devices**. For an Evolv, hold the Bluetooth button until `-P-`
blinks, then select **Pair monitor**. Approve only the intended monitor in your
desktop's Bluetooth prompt. If no prompt is available, select **Use in-app
Linux pairing confirmation** before pairing; the app asks for permission rather
than automatically approving requests. This option temporarily becomes the
system's default Bluetooth agent and rejects requests for other devices. An
existing desktop agent may need restarting afterward. The in-app agent supports
authorization and numeric confirmation, not PIN entry.

Pairing can change the monitor's pairing configuration and affect other
connections. Do not reset the monitor as a routine troubleshooting step.
Once paired, put it in normal transfer mode and select **Connect and save
device**. This imports monitor user 1 into the current person's database.
Pairing does not itself import readings.

WSL needs a Bluetooth USB adapter attached to Linux; Windows Bluetooth is not
automatically shared with WSL. With `usbipd-win` installed, run `usbipd list` in
Windows PowerShell to identify the adapter and its current bus ID. In an
administrator PowerShell, use `usbipd bind --busid <BUSID>` and then
`usbipd attach --wsl --busid <BUSID>`. The adapter is unavailable to Windows
while attached, so do not transfer one needed for a keyboard, mouse or other
connection. If Windows reports the device is busy, investigate before using
`usbipd bind --busid <BUSID> --force`; forced binding makes it unavailable to
Windows and is persistent. No administrator commands should be run from the
app.

When finished, `usbipd detach --busid <BUSID>` in Windows returns an ordinarily
bound adapter to Windows and disconnects it from all WSL distributions. If a
forced binding keeps it unavailable, an administrator can use `usbipd unbind
--busid <BUSID>` to stop sharing and restore Windows use. Only unbind a device
when you intend to remove its persistent sharing configuration. These commands
do not intentionally remove the Linux Bluetooth bond or application readings.
USB attachment and Bluetooth behavior can vary between WSL versions and
adapters.

### Optional natural speech on Linux

The Prompted BP Assistant can use the offline Piper voice Cori high instead of
eSpeak NG. Piper is GPL-3.0-or-later; check its licence and the voice's model
card before redistributing them. Install it separately in a user-local
environment and download the voice and its model card. Run these commands
from the source checkout; for the Debian package, replace
`requirements-piper.txt` with `/usr/share/meatabular-bp/requirements-piper.txt`:

```sh
python3 -m venv ~/.local/share/meatabular-bp/piper/venv
~/.local/share/meatabular-bp/piper/venv/bin/python -m pip install -r requirements-piper.txt
mkdir -p ~/.local/share/meatabular-bp/piper/voices
cd ~/.local/share/meatabular-bp/piper/voices
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/en_GB-cori-high.onnx
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/en_GB-cori-high.onnx.json
curl -fLO https://huggingface.co/rhasspy/piper-voices/resolve/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_GB/cori/high/MODEL_CARD
```

Reopen the app after installation. Cori becomes the default voice when Piper
and both model files are present, with slower speech and longer pauses between
sentences for guidance; eSpeak NG remains selectable. If speech fails, the
app reports the error and a failed spoken reading prompt falls back to the
reading alert. Select eSpeak NG manually to continue with spoken guidance.

If system Tkinter cannot be installed, a user-local Python runtime can be
installed instead (this requires an existing Python installation with `venv`
and `pip`, DejaVu fonts, and a graphical desktop):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install uv
export UV_PYTHON_INSTALL_DIR="$PWD/.venv/python-runtime"
.venv/bin/uv python install --no-bin 3.14
.venv/bin/uv venv --managed-python --python 3.14 .venv/linux-app
.venv/bin/uv pip install --python .venv/linux-app/bin/python -r requirements.txt
.venv/linux-app/bin/python bp_test_display.py
```

The application was copied from `felthamn136/MeaTabular` at commit `c7f7f94`;
the following section documents the included Omblepy project.

# Omblepy

Cli tool to read records from Omron Bluetooth-LE measurement instruments

## OS support

| operating system / hardware | supported | install instruction / comment |
|---|---|---|
| win10/11    | ✅ | install <a href="https://www.python.org/downloads/">python</a>, enable installer checkbox `add to path` <br> in cmd `pip install terminaltables bleak` |
| nixos25.10  | ✅ | in configuration.nix, set `hardware.bluetooth.enable = true;`. For temporary python shell:<br> `nix-shell -p python3.13 python313Packages.bleak python313Packages.terminaltables` |
| debian13    | ✅ | Install python and packages with `apt install python3.13` `pip3 install bleak terminaltables` |
| raspberry pi os <br>+ PI 4B / 5 | ✅ | see debian 13 for install instructions |
| raspberry pi os 13 <br>+ PI Zero W (bt 4.1) | ✅ | tested with the HEM-7342T driver (pairing and readout) on BlueZ 5.82, see debian 13 for install instructions. Headless: see the pairing agent note under Troubleshooting → Linux. |
| debian11/12 | ❓/❌ | unreliable, depends on bt-hardware / bluez-version if pairing will work. <br>Install python and packages with `apt install python3.12` `pip3 install bleak terminaltables` |
| mac         | ✅ | Instead of bluetooth mac address, specify UUID. Thanks to deviantintegral for adding support. |
| all os <br>+ esp32 | ✅ | bluetooth communication handled by esp32, bride via usb serial, see semi finished [esp32 bridge version](https://github.com/userx14/omblepy/tree/esp32bridge). |

## Usage
### Basic Bluetooth connection test

With the dependencies from `requirements.txt` installed and your Bluetooth adapter enabled,
put the monitor into Bluetooth mode and scan for nearby devices:

```
python3 bluetooth_test.py
```

Find your monitor in the list, then scan again and connect using its address:

```
python3 bluetooth_test.py --address AA:BB:CC:DD:EE:FF
```

Use `--timeout 20` to allow more time for scanning and connecting. The test only checks
the BLE connection; it does not explicitly pair, read measurements, or write device data.
Your operating system may still display a pairing prompt. A successful connection does
not guarantee that omblepy can pair with or read the monitor. WSL needs a Bluetooth
adapter exposed to Linux, for example a USB adapter attached through usbipd-win.

### Reading records

For the first time pairing process you need to use the -p flag and enable pairing mode by holding the bluetooth button until you see the blinking -P- in the display:
```
python ./omblepy.py -p -d HEM-7322T
```
Linux might start python2.X, use the correct command to launch a python3.X interpreter on your machine e.g. `python3`.
After the first connection the -p flag can be omitted, even when executing omblepy on a different device:
```
python ./omblepy.py -d HEM-7322T
```
### Pairing for Universal Blood Pressure Manager (UBPM)

If you preform this pairing for <a href="https://codeberg.org/LazyT/ubpm/">Universal Blood Pressure Manager (UBPM)</a>, just use one of the supported devices (e.g. `-d HEM-7322T`), even if your device model is different. As far as I know the pairing process is similar for all omron devices. If you use an unsupported device it is expected that the pairing will work and that the `-P- `on the display of the omron device will change to a small square. But the tool will crash further in the readout, because the data format / readout commands for the stored records are different. Nevertheless your omron device is now bound to the mac address of your pc and UBPM should work without mac address spoofing. <br>
If you see the message "Could not enter key programming mode." or "Failure to program new key." the pairing procedure did NOT work. Please see the troubleshooting section and if the problem persists please open an issue. <br>
Success is indicated by the message "Paired device successfully with new key".

### Flags table
| flag  | alternative long flag  | always required | required on first connection | potentially dangerous eeprom write | description | usage example |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| `-h`  | `--help`        | - | - | - | display help for all possible flags, similar to this table | `python3 ./omblepy.py -h` |
| `-d`  | `--device`      | ✔️ | ✔️ | - | select which device library will be loaded from [here](deviceSpecific) | `python3 ./omblepy.py -d HEM-7322T` |
| `-p`  | `--pair`        | ❌ | ✔️ | - | use to write pairing key on first connection with this pc | `python3 ./omblepy.py -d HEM-7322T -p` |
| `-m`  | `--mac`         | ❌ | ❌ | - | select omron devices mac and skip bluetooth scan and device selection dialog | `python3 ./omblepy.py -d HEM-7322T -m 11:22:33:44:55:66` |
| `-n`  | `--newRecOnly`  | ❌ | ❌ | ❗ | instead of downloading all records, check and update the "new records couter" and only transfer new records | `python3 ./omblepy.py -d HEM-7322T -n` |
| `-t`  | `--timeSync`    | ❌ | ❌ | ❗ | synchronize omron internal clock with system time | `python3 ./omblepy.py -d HEM-7322T -t` |
|       |`--loggerDebug`  | ❌ | ❌ | - | displays every ingoing and outgoing data for debugging purposes | `python3 ./omblepy.py -d HEM-7322T --loggerDebug` |

Potentially dangerous, refers to the possibility to mess up the calibration data for the pressure sensor, which is likely stored in the eeprom in the settings region.<br>
This is most important when you are trying to add support for a new device.

## Omron device support matrix

| device model | sold under name |  pairing | basic data readout | new record counter | time sync | contributors / testers / help by |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| [HEM-7143T](deviceSpecific/hem-7143t.py)   | X2 Smart                                        | n/a| ✔️ | ❌ | ❌ | iu3qez |
| [HEM-7150T](deviceSpecific/hem-7150t.py)   | BP7250                                           | ✔️ | ✔️ | ❓ | ❓ | Toei79, userx14  |
| [HEM-7155T](deviceSpecific/hem-7155t.py)   | M400 / M4 / X4 smart	                            | ✔️ | ✔️ | ✔️ | ✔️ | dromie, RobertWojtowicz, Nwanko |
| [HEM-7156T](deviceSpecific/hem-7156t.py)   |                                                  | ✔️ | ✔️ | ✔️ | ✔️ | fernandeshenrique15 |
| [HEM-7280T](deviceSpecific/hem-7280t.py)   | MIT5s Connect                                    | ❓ | ✔️ | ✔️ | ✔️ | atlastimed |
| [HEM-7322T](deviceSpecific/hem-7322t.py)   | M700 Intelli IT                                  | ✔️ | ✔️ | ✔️ | ✔️ | userx14 |
| [HEM-7342T](deviceSpecific/hem-7342t.py)   | BP7450 / BP7455CAN (REF HEM-7342T1)              | ✔️ | ✔️ | ❓ | ❓ | Toei79, userx14 |
| [HEM-7361T](deviceSpecific/hem-7361t.py)   | M500 Intelli IT / M7 Intelli IT                  | ✔️ | ✔️ | ✔️ | ✔️ | LazyT, userx14, zivanfi, RobertWojtowicz |
| [HEM-7380T](deviceSpecific/hem-7380t.py)   | X7 Smart AFib / M7 Intelli IT AFib / EOSL / EBK  | n/a| ✔️ | ❌ | ❌ | thiagoko, paolotax |
| [HEM-7381T](deviceSpecific/hem-7381t.py)   | BP7465 (US 10 Series)                            | n/a| ✔️ (user 1) | ❌ | ❌ | emperorpenguin24 |
| [HEM-7377T](deviceSpecific/hem-7377t.py)   | BP5360                                           | n/a| ✔️ | ❌ | ✔️ | ojermo |
| [HEM-7530T](deviceSpecific/hem-7530t.py)   | Omron Complete                                   | ✔️ | ✔️ (no EKG) | ❌ | ❌ | Toei79, userx14  |
| [HEM-7600T](deviceSpecific/hem-7600t.py)   | Omron Evolv                                      | ✔️ | ✔️ | ✔️ | ✔️ | vulcainman |
| [HEM-6232T](deviceSpecific/hem-6232t.py)   | RS7 Intelli IT                                   | ✔️ | ✔️ | ❓ | ❓ |  invertedburger |
| HEM-7188T                                  | Omron M2+ Connect                                | ❌ (encrypted traffic) | ❌ (encrypted, see issues) | ❌ | ❌ | | 
| HEM-7196T                                  | M4/X4 Connect AFib                               | ❌ (encrypted traffic) | ❌ (encrypted, see issues) | ❌ | ❌ | |

✔️=tested working, ❓=not tested , ❌=not supported yet <br>

Please open an issue if you can test a feature or an currently unsupported device. <br>
It is potentially dangerous to write to the eeprom on devices where the eeprom layout is unknown (see Flags table), <br>
since the calibration data for the pressure sensor is likeley also stored there.

## Troubleshooting
- Remove the pairing with the omron device using your os bluetooth dialog.
- Use a bluetooth chipset/dongle which supports at least bluetooth 4.2, better 5.0
- On the devices I had available for testing, win10 did always work, while ubuntu didn't work on some versions.
- If the pairing works and there is an error in the readout use the `--loggerDebug` flag and please open an issue.
- Windows specific
  - Do not use the CSR harmony stack (CSR 8510 based usb dongles), it is incompatible.
- Linux specific
  - Preferably test on a device with only one bluetooth adapter connected.
  - on non gui systems open `bluetoothctl` in a second multiplexed terminal for the bluetooth pairing to work,
    for an automated solution see [this issue](https://github.com/userx14/omblepy/issues/25#issuecomment-2175493249)
  - On headless systems where nobody can answer the pairing prompt (see also [#22](https://github.com/userx14/omblepy/issues/22)), pairing fails even with `-P-` showing:
    `btmon` shows a `User Confirmation Request` that never gets a reply, omblepy logs `820f` for every key programming attempt, and the device disconnects (reason 0x13).
    A `NoInputNoOutput` agent from bluez-tools can answer it. It still asks "Authorize this device pairing (yes/no)?", so feed it `yes`:
    ```
    sudo apt install bluez-tools
    bluetoothctl remove XX:XX:XX:XX:XX:XX                                  # clear any half finished pairing
    tmux new -d -s agent 'yes yes | bt-agent -c NoInputNoOutput'           # registers itself as the default agent
    python3 ./omblepy.py -p -d HEM-7342T -m XX:XX:XX:XX:XX:XX              # right after holding the bt button until -P- blinks
    tmux kill-session -t agent                                             # stop it again, it accepts every pairing request
    ```
    PRs [#71](https://github.com/userx14/omblepy/pull/71) and [#72](https://github.com/userx14/omblepy/pull/72) aim to do this inside omblepy.
  - Restart the bluetooth stack `sudo systemctl restart bluetooth`.
  - Delete the bluetooth adapter cache with `sudo rm -r /var/lib/bluetooth/$yourBtCardMacAddress`.
  - If you have two bluetooth adapters in your system, open a second terminal alongside omblepy and use `bluetoothctl` to confirm pairing dialogs by typing `yes` when promped, some graphical interfaces will not show the pairing dialog for the second adapter.
  - When you are on ubuntu, install blueman, since it seems to be designed with multiple adapters in mind.
  - Try other versions of bluez, for me versions around bluez 5.55 worked best.

## Documentation
The general communication is handled in the first 250 lines of [omblepy.py](./omblepy.py).

### command types (bytes 1-3 of header):
PC -> omron device
 command type bytes | function | packet size
 --- | --- | ---
`0000` | start of transmission / read device id from eeprom | 0x08 bytes with checksum
`0100` | read data from eeprom | 0x08 bytes with checksum
`01c0` | write data to eeprom | 0x08 bytes + sizeof(data to write)
`0f00` | end of transmission | 0x08 bytes

omron device -> PC
response type bytes | function | packet size
 --- | --- | ---
`8000` | response start transmission | 0x18 bytes with checksum
`8100` | response read data | 0x08 bytes + sizeof(attached data read from eeprom)
`81c0` | response write data | same size as corresponding write command
`8f00` | response end transmission | 0x08 bytes

### Packet header for reads:
Example message sent to request a read of 0x26 bytes starting from address 0x0260:
messagelength | command type      | start address | readsize | padding     | crc, such that all bytes xored = 0
---           | ---               | ---           | ---      | ---         | ---
0x08          | 0x0100            | 0x0260        | 0x26     | 0x00        | 0x4d

## Related Projects
A huge thank you goes to LazyT and his <a href=https://codeberg.org/LazyT/ubpm>UBPM project</a>
which provided extremely usefull insight how the reception with multiple bluetooth channels works.

The <a href=https://github.com/RobertWojtowicz/export2garmin>export2garmin</a> project
can be used to import the data from the omron device into Garmin Connect.

The USB communication of selected omron medical equipment is implemented by <a href=https://github.com/openyou/libomron>libomron</a>
and shares some similarities with the bluetooth communication.

A related project provides a Home Assistant plugin for ESP32: <a href="https://github.com/eigger/hass-omron">hass-omron</a>.
