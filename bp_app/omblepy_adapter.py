"""Retrieve readings with the separately maintained Omblepy application."""

import csv
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .device_connection import DEFAULT_MODEL, DEVICE_MODELS
from .readings import FIELDS


def load_readings(path):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or any(
            reader.fieldnames.count(field) != 1 for field in FIELDS
        ):
            raise ValueError(f"CSV must contain these columns once: {', '.join(FIELDS)}")
        rows = []
        for line, row in enumerate(reader, 2):
            if None in row or any(row[field] is None for field in FIELDS):
                raise ValueError(f"Invalid CSV column count on line {line}")
            rows.append(tuple(row[field] for field in FIELDS))
    return rows


def _run_omblepy(folder, data_folder, address, model, *, pair=False):
    if model not in DEVICE_MODELS:
        raise ValueError("Select an Omblepy-supported monitor model.")
    script = folder / "omblepy.py"
    if not script.is_file():
        raise FileNotFoundError(f"Omblepy script not found: {script}")
    data_folder.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    python_path = [str(folder / "deviceSpecific")]
    if env.get("PYTHONPATH"):
        python_path.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(python_path)
    if getattr(sys, "frozen", False):
        worker_name = "OmblepyWorker.exe" if os.name == "nt" else "OmblepyWorker"
        worker = Path(sys.executable).resolve().parent / worker_name
        if not worker.is_file():
            raise FileNotFoundError(f"Bundled Omblepy worker not found: {worker}")
        command = [str(worker), str(script)]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    else:
        command = [sys.executable, "-u", str(script)]
        creationflags = 0
    command.extend(["-d", model, "-m", address])
    if pair:
        command.append("-p")
    result = subprocess.run(
        command,
        cwd=data_folder,
        env=env,
        creationflags=creationflags,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        if pair:
            details = re.sub(
                r"Paired device successfully with new key[^\r\n]*",
                "Paired device successfully; key omitted.",
                details,
            )
        raise RuntimeError(f"Omblepy failed (exit {result.returncode}):\n{details}")


def pair_device(folder, address, model=DEFAULT_MODEL):
    with tempfile.TemporaryDirectory() as directory:
        _run_omblepy(folder, Path(directory), address, model, pair=True)


def download_readings(folder, data_folder, address, model=DEFAULT_MODEL):
    _run_omblepy(folder, data_folder, address, model)
    return load_readings(data_folder / "user1.csv")
