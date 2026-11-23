"""
device.py - Výběr výpočetního zařízení (AMD ROCm / CPU) a nastavení reprodukovatelnosti.
"""

import os
import random
import numpy as np
import torch


def get_device(prefer: str = "auto") -> torch.device:
    """
    Vybere výpočetní zařízení. V ROCm PyTorch buildech je AMD GPU dostupné pod torch.cuda.
    prefer: 'auto' | 'cuda' | 'rocm' | 'gpu' | 'cpu'
    """
    pref = (prefer or "auto").lower()
    if pref == "cpu":
        return torch.device("cpu")
    if pref in ("auto", "cuda", "rocm", "gpu"):
        if torch.cuda.is_available():
            return torch.device("cuda")
        if pref in ("cuda", "rocm", "gpu"):
            print("[warn] GPU requested but torch.cuda.is_available() is False. Falling back to CPU.")
    return torch.device("cpu")


def print_device_info(device: torch.device, prefix: str = "") -> None:
    """Vypíše název GPU, dostupnou VRAM a verzi ROCm/PyTorch."""
    if device.type == "cuda":
        idx = device.index if device.index is not None else 0
        name = torch.cuda.get_device_name(idx)
        props = torch.cuda.get_device_properties(idx)
        vram_gb = props.total_memory / (1024 ** 3)
        rocm_ver = getattr(torch.version, "hip", None)
        backend = f"ROCm {rocm_ver}" if rocm_ver else f"CUDA {torch.version.cuda}"
        print(f"{prefix}Device: {device} ({name}, {vram_gb:.1f} GB VRAM, {backend}, torch {torch.__version__})")
    else:
        print(f"{prefix}Device: cpu (torch {torch.__version__})")


def seed_everything(seed: int = 42) -> None:
    """Nastaví deterministické seedy pro Python, NumPy a PyTorch."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def get_dataloader_kwargs(device: torch.device, num_workers: int = 2) -> dict:
    """Vrátí parametry DataLoaderu optimalizované pro CPU nebo ROCm GPU."""
    if device.type == "cuda":
        return {"num_workers": min(num_workers, os.cpu_count() or 2), "pin_memory": True}
    return {"num_workers": 0, "pin_memory": False}


def ultralytics_device(device: torch.device):
    """Převede torch.device na identifikátor pro Ultralytics YOLO."""
    return 0 if device.type == "cuda" else "cpu"
