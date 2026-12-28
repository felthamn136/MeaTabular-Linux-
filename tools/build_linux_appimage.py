"""Build a local-test x86_64 AppImage on a Debian-family Linux system."""

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .build_linux_deb import ASSETS, ROOT
else:
    from build_linux_deb import ASSETS, ROOT


VOICE_HASHES = {
    "en_GB-cori-high.onnx": "470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903",
    "en_GB-cori-high.onnx.json": "9e7fb5b5671612c22f3c81cbe46c1ae87b031a4632bcb509e499dad6f1e2adec",
}
HOST_LIBRARIES = re.compile(r"^(?:libc|libm|libmvec|libpthread|libdl|libutil|librt|libresolv|libanl)\.so(?:\..*)?$")


def verified_voice(voice_dir):
    for name, expected in VOICE_HASHES.items():
        path = voice_dir / name
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != expected:
            raise ValueError(f"Voice file does not match the tested version: {path}")
    if not (voice_dir / "MODEL_CARD").is_file():
        raise FileNotFoundError(f"Voice model card not found: {voice_dir / 'MODEL_CARD'}")


def copy_application(appdir):
    app = appdir / "usr/share/meatabular-bp"
    for name in ("bp_app", "deviceSpecific"):
        destination = app / name
        destination.mkdir(parents=True)
        for source in (ROOT / name).glob("*.py"):
            shutil.copy2(source, destination / source.name)
    assets = app / "bp_app/assets"
    assets.mkdir()
    for name in ASSETS:
        shutil.copy2(ROOT / "bp_app/assets" / name, assets / name)
    for name in ("bp_test_display.py", "omblepy.py", "sharedDriver.py", "requirements-piper.txt"):
        shutil.copy2(ROOT / name, app / name)


def package_for(path):
    result = subprocess.run(
        ["dpkg-query", "-S", str(path)], check=True, capture_output=True, text=True
    )
    return result.stdout.split(": ", 1)[0].split(", ")[0].split(":")[0]


def copy_system_tools(appdir):
    libexec = appdir / "usr/libexec"
    libraries = appdir / "usr/lib"
    wrappers = appdir / "usr/bin"
    notices = appdir / "usr/share/licenses/system"
    for folder in (libexec, libraries, wrappers, notices):
        folder.mkdir(parents=True)
    packages = set()
    for name in ("paplay", "espeak-ng"):
        binary = Path("/usr/bin") / name
        packages.add(package_for(binary))
        shutil.copy2(binary, libexec / name)
        result = subprocess.run(["ldd", str(binary)], check=True, capture_output=True, text=True)
        for line in result.stdout.splitlines():
            if "=> not found" in line:
                raise RuntimeError(f"Missing library for {binary}: {line.strip()}")
            match = re.match(r"\s*(\S+)\s+=>\s+(/\S+)", line)
            if not match or HOST_LIBRARIES.fullmatch(match.group(1)):
                continue
            soname, source = match.groups()
            source = Path(source).resolve()
            packages.add(package_for(source))
            shutil.copy2(source, libraries / soname)
        extra = ' --path="$HERE/../share"' if name == "espeak-ng" else ""
        wrapper = wrappers / name
        wrapper.write_text(
            '#!/bin/sh\n'
            'HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
            'LD_LIBRARY_PATH="$HERE/../lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\n'
            'export LD_LIBRARY_PATH\n'
            f'exec "$HERE/../libexec/{name}"{extra} "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
    speech_data = Path("/usr/lib/x86_64-linux-gnu/espeak-ng-data")
    packages.add(package_for(speech_data))
    shutil.copytree(speech_data, appdir / "usr/share/espeak-ng-data", symlinks=True)
    fonts = appdir / "usr/share/fonts/truetype/dejavu"
    fonts.mkdir(parents=True)
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        source = Path("/usr/share/fonts/truetype/dejavu") / name
        packages.add(package_for(source))
        shutil.copy2(source, fonts / name)
    for package in sorted(packages):
        source = Path("/usr/share/doc") / package / "copyright"
        if not source.is_file():
            raise FileNotFoundError(f"Copyright notice for {package} not found: {source}")
        shutil.copy2(source, notices / f"{package}.copyright")


def copy_runtime(appdir, runtime, uv):
    if runtime in (Path("/"), Path("/usr"), Path("/usr/local"), Path.home(), ROOT):
        raise ValueError("Provide a dedicated standalone Python runtime, not a system or home directory.")
    python = runtime / "bin/python3"
    if not python.is_file() or not (runtime / "lib").is_dir():
        raise ValueError(f"Not a standalone Python runtime: {runtime}")
    for link in runtime.rglob("*"):
        if link.is_symlink() and not link.resolve().is_relative_to(runtime):
            raise ValueError(f"Runtime contains an external symlink: {link}")
    destination = appdir / "usr/python"
    shutil.copytree(runtime, destination, symlinks=True, ignore=shutil.ignore_patterns("site-packages", "__pycache__"))
    bundled_python = destination / "bin/python3"
    version = subprocess.run(
        [str(bundled_python), "-I", "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    site = destination / "lib" / f"python{version}" / "site-packages"
    site.mkdir()
    subprocess.run(
        [str(uv), "pip", "install", "--python", str(bundled_python), "--target", str(site),
         "-r", str(ROOT / "requirements.txt"), "-r", str(ROOT / "requirements-piper.txt"),
         "piper-tts==1.9.2"],
        check=True,
    )


def create_appdir(appdir, runtime, voice_dir, uv):
    verified_voice(voice_dir)
    copy_application(appdir)
    copy_runtime(appdir, runtime, uv)
    voices = appdir / "usr/voices"
    voices.mkdir()
    for name in (*VOICE_HASHES, "MODEL_CARD"):
        shutil.copy2(voice_dir / name, voices / name)
    copy_system_tools(appdir)
    icon = ROOT / "bp_app/assets/mea_tabula_application_icon.png"
    shutil.copy2(icon, appdir / "meatabular-bp.png")
    (appdir / "meatabular-bp.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=MeaTabular BP\n"
        "Comment=Record and review blood pressure readings\n"
        "Exec=meatabular-bp\nIcon=meatabular-bp\nTerminal=false\nCategories=Office;\n",
        encoding="utf-8",
    )
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\n'
        'APPDIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
        'export MEATABULAR_APPIMAGE=1 MEATABULAR_APPIMAGE_ROOT="$APPDIR"\n'
        'export PATH="$APPDIR/usr/bin:$PATH" PYTHONNOUSERSITE=1\n'
        'unset PYTHONHOME PYTHONPATH\n'
        'exec "$APPDIR/usr/python/bin/python3" "$APPDIR/usr/share/meatabular-bp/bp_test_display.py" "$@"\n',
        encoding="utf-8",
    )
    apprun.chmod(0o755)


def build(output_directory, runtime, voice_dir, uv, appimagetool):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise RuntimeError("The prototype builder requires x86_64 Linux.")
    version = (ROOT / "bp_app/assets/app_version.txt").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*(?:-[A-Za-z0-9.]+)?", version):
        raise ValueError(f"Unsupported application version: {version!r}")
    output_directory.mkdir(parents=True, exist_ok=True)
    output = output_directory / f"MeaTabular-BP-{version}-x86_64.AppImage"
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite an existing AppImage: {output}")
    with tempfile.TemporaryDirectory(prefix="meatabular-appimage-") as directory:
        appdir = Path(directory) / "MeaTabular.AppDir"
        appdir.mkdir()
        create_appdir(appdir, runtime, voice_dir, uv)
        env = os.environ.copy()
        env.update({"ARCH": "x86_64", "APPIMAGE_EXTRACT_AND_RUN": "1"})
        subprocess.run([str(appimagetool), "--no-appstream", str(appdir), str(output)], env=env, check=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True, help="Dedicated standalone Python runtime")
    parser.add_argument("--voice-dir", type=Path, required=True, help="Directory containing the tested Cori voice")
    parser.add_argument("--uv", type=Path, required=True, help="Path to uv")
    parser.add_argument("--appimagetool", type=Path, required=True, help="Path to the x86_64 appimagetool")
    parser.add_argument("--output-directory", type=Path, default=Path("dist"))
    args = parser.parse_args()
    print(build(*(path.resolve() for path in (
        args.output_directory, args.runtime, args.voice_dir, args.uv, args.appimagetool
    ))))
