#!/usr/bin/env python3
"""
download_data.py - Stažení a sjednocení oficiálních datasetů předmětu IA2 do složky data/.

Odkazy vytažené z PDF zadání Analýza obrazu II (MRL VŠB-TUO):
- parking_template.zip       -> data/test_images/ + data/parking_map_python.txt
- train_images.zip           -> data/train_images/{free,full}/
- train-parking-for-yolo.zip -> data/yolo_dataset/raw/
- GAN-TRAIN-DATA-PARKING.zip -> data/gan_train_data/
"""

import argparse
import os
import shutil
import tempfile
import urllib.request
import zipfile

DATA_DIR = os.path.dirname(os.path.abspath(__file__))

DATASETS = {
    "parking_template": "https://mrl.cs.vsb.cz/data/vyuka/ano2/2024/parking_template.zip",
    "train_images": "https://mrl.cs.vsb.cz/data/vyuka/ano2/2024/train_images.zip",
    "yolo": "https://mrl.cs.vsb.cz/data/vyuka/ano2/2024/train-parking-for-yolo.zip",
    "gan": "https://mrl.cs.vsb.cz/data/vyuka/ano2/2024/GAN-TRAIN-DATA-PARKING.zip",
}


def download_file(url: str, dst_path: str) -> None:
    """Stáhne soubor z URL s průběžným výpisem velikosti."""
    print(f"Downloading {url} -> {dst_path}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dst_path, "wb") as out:
        total = resp.headers.get("Content-Length")
        total_mb = int(total) / (1024 * 1024) if total else None
        downloaded = 0
        chunk_size = 1024 * 256
        while True:
            chunk = resp.read(chunk_size)
            if not chunk:
                break
            out.write(chunk)
            downloaded += len(chunk)
            if total_mb:
                pct = min(100.0, downloaded / int(total) * 100.0)
                print(f"\r  {downloaded / (1024*1024):.1f} / {total_mb:.1f} MB ({pct:.1f}%)", end="", flush=True)
            else:
                print(f"\r  {downloaded / (1024*1024):.1f} MB", end="", flush=True)
    print()


def _find_dir_containing(root: str, target_name: str):
    for dirpath, dirnames, _ in os.walk(root):
        if target_name in dirnames:
            return os.path.join(dirpath, target_name)
    return None


def _find_file(root: str, filename: str):
    for dirpath, _, filenames in os.walk(root):
        if filename in filenames:
            return os.path.join(dirpath, filename)
    return None


def setup_parking_template(force: bool = False) -> None:
    test_dst = os.path.join(DATA_DIR, "test_images")
    coords_dst = os.path.join(DATA_DIR, "parking_map_python.txt")
    if not force and os.path.isdir(test_dst) and any(f.endswith(".jpg") for f in os.listdir(test_dst)):
        print(f"[skip] {test_dst} already populated.")
        return

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "parking_template.zip")
        download_file(DATASETS["parking_template"], zip_path)
        extract_dir = os.path.join(tmp, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        found_test = _find_dir_containing(extract_dir, "test_images")
        if found_test:
            if os.path.exists(test_dst):
                shutil.rmtree(test_dst)
            shutil.copytree(found_test, test_dst)
            print(f"[ok] Extracted test_images -> {test_dst}")
        else:
            raise RuntimeError("Could not find 'test_images' inside parking_template.zip")

        found_coords = _find_file(extract_dir, "parking_map_python.txt")
        if found_coords:
            shutil.copy2(found_coords, coords_dst)
            print(f"[ok] Copied parking_map_python.txt -> {coords_dst}")


def setup_train_images(force: bool = False) -> None:
    train_dst = os.path.join(DATA_DIR, "train_images")
    if not force and os.path.isdir(os.path.join(train_dst, "free")) and os.path.isdir(os.path.join(train_dst, "full")):
        n_free = len(os.listdir(os.path.join(train_dst, "free")))
        n_full = len(os.listdir(os.path.join(train_dst, "full")))
        if n_free > 0 and n_full > 0:
            print(f"[skip] {train_dst} already populated (free={n_free}, full={n_full}).")
            return

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "train_images.zip")
        download_file(DATASETS["train_images"], zip_path)
        extract_dir = os.path.join(tmp, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        free_src = _find_dir_containing(extract_dir, "free")
        full_src = _find_dir_containing(extract_dir, "full")
        if not free_src or not full_src:
            raise RuntimeError("Could not find 'free/' and 'full/' inside train_images.zip")

        if os.path.exists(train_dst):
            shutil.rmtree(train_dst)
        os.makedirs(train_dst, exist_ok=True)
        shutil.copytree(free_src, os.path.join(train_dst, "free"))
        shutil.copytree(full_src, os.path.join(train_dst, "full"))
        print(f"[ok] Extracted train_images -> {train_dst}")


def setup_yolo_data(force: bool = False) -> None:
    yolo_dst = os.path.join(DATA_DIR, "yolo_dataset", "raw")
    if not force and os.path.isdir(yolo_dst) and os.listdir(yolo_dst):
        print(f"[skip] {yolo_dst} already populated.")
        return

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "train-parking-for-yolo.zip")
        download_file(DATASETS["yolo"], zip_path)
        extract_dir = os.path.join(tmp, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        if os.path.exists(yolo_dst):
            shutil.rmtree(yolo_dst)
        os.makedirs(yolo_dst, exist_ok=True)
        # Odstranění zbytečné obalové složky z archivu, pokud existuje
        top_entries = [e for e in os.listdir(extract_dir) if not e.startswith("__MACOSX")]
        src_root = extract_dir
        if len(top_entries) == 1 and os.path.isdir(os.path.join(extract_dir, top_entries[0])):
            src_root = os.path.join(extract_dir, top_entries[0])
        for item in os.listdir(src_root):
            if item.startswith("__MACOSX"):
                continue
            s = os.path.join(src_root, item)
            d = os.path.join(yolo_dst, item)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
        print(f"[ok] Extracted YOLO dataset -> {yolo_dst}")


def setup_gan_data(force: bool = False) -> None:
    gan_dst = os.path.join(DATA_DIR, "gan_train_data")
    if not force and os.path.isdir(gan_dst) and os.listdir(gan_dst):
        print(f"[skip] {gan_dst} already populated.")
        return

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "GAN-TRAIN-DATA-PARKING.zip")
        download_file(DATASETS["gan"], zip_path)
        extract_dir = os.path.join(tmp, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        if os.path.exists(gan_dst):
            shutil.rmtree(gan_dst)
        os.makedirs(gan_dst, exist_ok=True)
        top_entries = [e for e in os.listdir(extract_dir) if not e.startswith("__MACOSX")]
        src_root = extract_dir
        if len(top_entries) == 1 and os.path.isdir(os.path.join(extract_dir, top_entries[0])):
            src_root = os.path.join(extract_dir, top_entries[0])
        for item in os.listdir(src_root):
            if item.startswith("__MACOSX"):
                continue
            s = os.path.join(src_root, item)
            d = os.path.join(gan_dst, item)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
        print(f"[ok] Extracted GAN dataset -> {gan_dst}")


def main():
    parser = argparse.ArgumentParser(description="Stažení datasetů IA2 do složky data/.")
    parser.add_argument(
        "--only",
        choices=["core", "yolo", "gan", "all"],
        default="core",
        help="Které datasety stáhnout (core = parking_template + train_images).",
    )
    parser.add_argument("--force", action="store_true", help="Znovu stáhnout a přepsat existující data.")
    args = parser.parse_args()

    if args.only in ("core", "all"):
        setup_parking_template(force=args.force)
        setup_train_images(force=args.force)
    if args.only in ("yolo", "all"):
        setup_yolo_data(force=args.force)
    if args.only in ("gan", "all"):
        setup_gan_data(force=args.force)

    print("\nDataset check:")
    test_dir = os.path.join(DATA_DIR, "test_images")
    if os.path.isdir(test_dir):
        jpgs = [f for f in os.listdir(test_dir) if f.endswith(".jpg")]
        txts = [f for f in os.listdir(test_dir) if f.endswith(".txt")]
        print(f"  data/test_images: {len(jpgs)} .jpg frames, {len(txts)} .txt label files")
    train_dir = os.path.join(DATA_DIR, "train_images")
    if os.path.isdir(train_dir):
        n_free = len(os.listdir(os.path.join(train_dir, "free"))) if os.path.isdir(os.path.join(train_dir, "free")) else 0
        n_full = len(os.listdir(os.path.join(train_dir, "full"))) if os.path.isdir(os.path.join(train_dir, "full")) else 0
        print(f"  data/train_images: free={n_free}, full={n_full}")


if __name__ == "__main__":
    main()
