"""
common - Sdílené pomocné moduly projektu IA2 pro analýzu parkoviště napříč DU01-DU07.
"""

from common.paths import (
    PROJECT_ROOT,
    ensure_project_on_syspath,
    resolve_coords_path,
    resolve_train_dir,
    resolve_test_dir,
    resolve_yolo_dir,
    resolve_gan_dir,
)
from common.device import (
    get_device,
    print_device_info,
    seed_everything,
    get_dataloader_kwargs,
    ultralytics_device,
)

__all__ = [
    "PROJECT_ROOT",
    "ensure_project_on_syspath",
    "resolve_coords_path",
    "resolve_train_dir",
    "resolve_test_dir",
    "resolve_yolo_dir",
    "resolve_gan_dir",
    "get_device",
    "print_device_info",
    "seed_everything",
    "get_dataloader_kwargs",
    "ultralytics_device",
]
