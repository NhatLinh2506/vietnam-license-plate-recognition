"""Local model loading and hardware reporting for YOLO training tools."""

import csv
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from ai.scripts.plate_dataset import OUTPUT_HOME


def setup_local_runtime():
    os.environ["YOLO_CONFIG_DIR"] = str(OUTPUT_HOME / ".ultralytics")
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ["YOLO_VERBOSE"] = "false"
    os.environ["MPLCONFIGDIR"] = str(OUTPUT_HOME / ".matplotlib")


def nvidia_hardware():
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"driver_max_cuda": None, "adapters": []}

    try:
        summary = subprocess.check_output([executable], text=True, timeout=5)
        entries = subprocess.check_output([
            executable, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits",
        ], text=True, timeout=5)
    except (subprocess.SubprocessError, OSError):
        return {"driver_max_cuda": None, "adapters": []}

    match = re.search(r"CUDA Version:\s*([\d.]+)", summary)
    return {
        "driver_max_cuda": match[1] if match else None,
        "adapters": [
            {"name": name.strip(), "vram_mib": int(memory), "driver": driver.strip()}
            for name, memory, driver in csv.reader(entries.splitlines())
        ],
    }


def runtime_info():
    setup_local_runtime()
    import torch
    import ultralytics
    from ultralytics.utils import USER_CONFIG_DIR

    if os.name == "nt" and (windows := os.environ.get("WINDIR")):
        local_font = Path(windows) / "Fonts" / "arial.ttf"
        cached_font = USER_CONFIG_DIR / "Arial.ttf"
        if local_font.is_file() and not cached_font.is_file():
            cached_font.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local_font, cached_font)

    cuda = torch.cuda.is_available()
    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "ultralytics": ultralytics.__version__,
        "torch_cuda_version": torch.version.cuda,
        "torch_cuda_available": cuda,
        "torch_cuda_devices": [
            {
                "name": torch.cuda.get_device_name(index),
                "vram_mib": round(torch.cuda.get_device_properties(index).total_memory / 1024 ** 2),
            }
            for index in range(torch.cuda.device_count())
        ] if cuda else [],
        "nvcc_on_path": shutil.which("nvcc") is not None,
        **nvidia_hardware(),
    }


def pick_device(value, hardware):
    gpus = hardware["torch_cuda_devices"]
    if value == "auto":
        return 0 if gpus else "cpu"
    if value == "cpu":
        return value
    if re.fullmatch(r"[0-9]+", value) and int(value) < len(gpus):
        return int(value)
    raise ValueError("Thiết bị CUDA đã yêu cầu chưa có trong PyTorch hiện tại. Dùng auto hoặc cpu.")


def load_local_detector(checkpoint):
    if checkpoint.suffix.lower() != ".pt" or not checkpoint.is_file():
        raise ValueError(f"Checkpoint .pt cục bộ không tồn tại: {checkpoint}")

    from ultralytics import YOLO

    model = YOLO(str(checkpoint.resolve()))
    if model.task != "detect" or dict(model.names) != {0: "license_plate"}:
        raise ValueError("Checkpoint phải là YOLO Detection với một lớp license_plate.")
    return model
