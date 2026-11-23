"""
paths.py - Vyhledávání cest k datasetům a artefaktům nezávisle na aktuálním pracovním adresáři.
"""

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ensure_project_on_syspath():
    """Zajistí, aby kořen projektu byl v sys.path pro import common a DU0X modulů."""
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def _first_existing(candidates):
    for cand in candidates:
        if cand and os.path.exists(cand):
            return cand
    return None


def resolve_path(path, extra_candidates=None):
    """Vyhledá relativní nebo explicitní cestu vůči PROJECT_ROOT a starším složkám."""
    if path and os.path.exists(path):
        return path

    candidates = []
    if path:
        candidates.extend([
            os.path.join(PROJECT_ROOT, path),
            os.path.join(PROJECT_ROOT, "data", path),
            os.path.join(PROJECT_ROOT, "DU01", path),
            os.path.join(PROJECT_ROOT, "DU01", "parking_template", path),
            os.path.join(PROJECT_ROOT, "DU02", path),
        ])
    if extra_candidates:
        candidates.extend(extra_candidates)

    found = _first_existing(candidates)
    return found if found is not None else path


def resolve_coords_path(path=None):
    """Najde soubor parking_map_python.txt se souřadnicemi 56 parkovacích míst."""
    candidates = [
        path,
        os.path.join(PROJECT_ROOT, "data", "parking_map_python.txt"),
        os.path.join(PROJECT_ROOT, "DU01", "parking_template", "parking_map_python.txt"),
        os.path.join(PROJECT_ROOT, "parking_template", "parking_map_python.txt"),
    ]
    found = _first_existing(candidates)
    if not found:
        raise FileNotFoundError(f"Could not locate parking_map_python.txt. Searched: {candidates}")
    return found


def resolve_train_dir(path=None):
    """Najde složku train_images/ obsahující podsložky free/ a full/."""
    candidates = [
        path,
        os.path.join(PROJECT_ROOT, "data", "train_images"),
        os.path.join(PROJECT_ROOT, "train_images"),
        os.path.join(PROJECT_ROOT, "DU01", "train_images"),
        os.path.join(PROJECT_ROOT, "DU02", "train_images"),
    ]
    found = _first_existing(candidates)
    if not found:
        raise FileNotFoundError(
            "Could not locate train_images directory (expected free/ and full/). "
            "Run: python data/download_data.py --only core"
        )
    return found


def resolve_test_dir(path=None):
    """Najde složku test_images/ s testovacími snímky (.jpg) a anotacemi (.txt)."""
    candidates = [
        path,
        os.path.join(PROJECT_ROOT, "data", "test_images"),
        os.path.join(PROJECT_ROOT, "DU01", "parking_template", "test_images"),
        os.path.join(PROJECT_ROOT, "parking_template", "test_images"),
        os.path.join(PROJECT_ROOT, "test_images"),
    ]
    found = _first_existing(candidates)
    if not found:
        raise FileNotFoundError(
            "Could not locate test_images directory. "
            "Run: python data/download_data.py --only core"
        )
    return found


def resolve_yolo_dir(path=None):
    """Najde složku YOLO datasetu pro DU05."""
    candidates = [
        path,
        os.path.join(PROJECT_ROOT, "data", "yolo_dataset"),
        os.path.join(PROJECT_ROOT, "DU05", "yolo_dataset"),
    ]
    found = _first_existing(candidates)
    if not found:
        raise FileNotFoundError(
            "Could not locate data/yolo_dataset. "
            "Run: python data/download_data.py --only yolo"
        )
    return found


def resolve_gan_dir(path=None):
    """Najde trénovací obrázky pro DU07 GAN (s fallbackem na data/train_images)."""
    candidates = [
        path,
        os.path.join(PROJECT_ROOT, "data", "gan_train_data"),
        os.path.join(PROJECT_ROOT, "data", "train_images"),
    ]
    found = _first_existing(candidates)
    if not found:
        raise FileNotFoundError(
            "Could not locate GAN training images. "
            "Run: python data/download_data.py --only core (or --only gan)"
        )
    return found
