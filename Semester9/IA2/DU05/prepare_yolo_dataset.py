#!/usr/bin/env python3
"""
DU05/prepare_yolo_dataset.py - Kontrola, rozdělení YOLO datasetu a volitelné předznačkování.

Načte obrázky + YOLO .txt anotace ze složky data/yolo_dataset/raw/ (nebo --input-dir),
vytvoří rozdělení train/val v data/yolo_dataset/ a zapíše dataset.yaml pro Ultralytics YOLO.

Volitelný režim --pseudo-label použije předtrénovaný YOLO11 pro vygenerování návrhů
anotačních .txt souborů pro obrázky bez štítků (připravené pro úpravu v makesense.ai).
"""

import argparse
import glob
import os
import random
import shutil
import sys
import cv2

DU05_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU05_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from common.device import get_device, ultralytics_device


def find_images(folder: str) -> list:
    files = []
    for ext in ("*.jpg", "*.jpeg", "*.png", "*.bmp"):
        files.extend(glob.glob(os.path.join(folder, "**", ext), recursive=True))
    return sorted(set(files))


def validate_yolo_label(txt_path: str) -> tuple:
    """Ověří formát YOLO štítku (5 hodnot na řádek, normalizované souřadnice v [0..1])."""
    if not os.path.isfile(txt_path):
        return False, 0
    count = 0
    with open(txt_path, "r") as f:
        for line in f:
            parts = line.strip().split()
            if not parts:
                continue
            if len(parts) != 5:
                return False, count
            _, cx, cy, w, h = [float(x) for x in parts]
            if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
                return False, count
            count += 1
    return True, count


def generate_pseudo_labels(images: list, weights: str = "yolo11n.pt", conf: float = 0.25, device_str: str = "auto"):
    """Vygeneruje předběžné YOLO anotace pomocí předtrénovaného modelu pro třídy vozidel."""
    from ultralytics import YOLO

    device = get_device(device_str)
    model = YOLO(weights)
    vehicle_classes = {2, 3, 5, 7}  # COCO car, motorcycle, bus, truck -> mapujeme vše na třídu 0 ('vehicle')
    created = 0

    for img_path in images:
        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        if os.path.exists(txt_path):
            continue
        img = cv2.imread(img_path)
        if img is None:
            continue
        h, w = img.shape[:2]
        res = model.predict(img, conf=conf, imgsz=1280, device=ultralytics_device(device), verbose=False)[0]
        lines = []
        if res.boxes is not None and len(res.boxes) > 0:
            xyxy = res.boxes.xyxy.detach().cpu().numpy()
            clss = res.boxes.cls.detach().cpu().numpy().astype(int)
            for (x1, y1, x2, y2), cls_id in zip(xyxy, clss):
                if cls_id not in vehicle_classes:
                    continue
                cx = max(0.0, min(1.0, ((x1 + x2) * 0.5) / w))
                cy = max(0.0, min(1.0, ((y1 + y2) * 0.5) / h))
                bw = max(1e-4, min(1.0, (x2 - x1) / w))
                bh = max(1e-4, min(1.0, (y2 - y1) / h))
                lines.append(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        with open(txt_path, "w") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        created += 1
    print(f"Generated draft pseudo-label .txt files for {created} image(s). Refine them in makesense.ai!")


def main():
    parser = argparse.ArgumentParser(description="DU05 - Příprava a kontrola vlastního YOLO datasetu.")
    parser.add_argument(
        "--input-dir",
        default=os.path.join(PROJECT_ROOT, "data", "yolo_dataset", "raw"),
        help="Složka se surovými trénovacími obrázky a .txt anotacemi.",
    )
    parser.add_argument(
        "--output-dir",
        default=os.path.join(PROJECT_ROOT, "data", "yolo_dataset"),
        help="Výstupní YOLO složka (vytvoří images/{train,val}, labels/{train,val}, dataset.yaml).",
    )
    parser.add_argument("--val-ratio", type=float, default=0.20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--class-name", default="vehicle")
    parser.add_argument(
        "--pseudo-label",
        action="store_true",
        help="Vytvořit návrhy .txt štítků pomocí předtrénovaného YOLO11.",
    )
    parser.add_argument("--pseudo-weights", default="yolo11n.pt")
    args = parser.parse_args()

    if not os.path.isdir(args.input_dir):
        print(f"ERROR: Input directory '{args.input_dir}' does not exist.")
        print("Download first with: python data/download_data.py --only yolo")
        sys.exit(1)

    all_images = [
        p for p in find_images(args.input_dir)
        if "/images/train/" not in p and "/images/val/" not in p
    ]
    if not all_images:
        print(f"ERROR: No images found under '{args.input_dir}'.")
        sys.exit(1)

    if args.pseudo_label:
        generate_pseudo_labels(all_images, weights=args.pseudo_weights)

    labeled_pairs = []
    missing_labels = 0
    invalid_labels = 0
    total_boxes = 0

    for img_path in all_images:
        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        if not os.path.isfile(txt_path):
            missing_labels += 1
            continue
        ok, n_boxes = validate_yolo_label(txt_path)
        if not ok:
            invalid_labels += 1
            continue
        labeled_pairs.append((img_path, txt_path))
        total_boxes += n_boxes

    print(
        f"Found {len(all_images)} images | valid labeled={len(labeled_pairs)} "
        f"(boxes={total_boxes}), missing={missing_labels}, invalid={invalid_labels}"
    )

    if not labeled_pairs:
        print(
            "\nNo valid YOLO .txt label files found yet!\n"
            "Annotate images with makesense.ai (export YOLO format) OR run:\n"
            "  python DU05/prepare_yolo_dataset.py --pseudo-label"
        )
        sys.exit(1)

    rng = random.Random(args.seed)
    rng.shuffle(labeled_pairs)
    n_val = max(1, int(round(len(labeled_pairs) * args.val_ratio))) if len(labeled_pairs) > 1 else 0
    val_pairs = labeled_pairs[:n_val]
    train_pairs = labeled_pairs[n_val:] if n_val < len(labeled_pairs) else labeled_pairs

    for split, pairs in (("train", train_pairs), ("val", val_pairs)):
        img_out = os.path.join(args.output_dir, "images", split)
        lbl_out = os.path.join(args.output_dir, "labels", split)
        os.makedirs(img_out, exist_ok=True)
        os.makedirs(lbl_out, exist_ok=True)
        for img_p, txt_p in pairs:
            shutil.copy2(img_p, os.path.join(img_out, os.path.basename(img_p)))
            shutil.copy2(txt_p, os.path.join(lbl_out, os.path.basename(txt_p)))

    yaml_path = os.path.join(args.output_dir, "dataset.yaml")
    yaml_content = (
        f"path: {os.path.abspath(args.output_dir)}\n"
        f"train: images/train\n"
        f"val: images/val\n"
        f"nc: 1\n"
        f"names:\n"
        f"  0: {args.class_name}\n"
    )
    with open(yaml_path, "w") as f:
        f.write(yaml_content)

    print(f"\nDataset prepared: {len(train_pairs)} train, {len(val_pairs)} val.")
    print(f"Wrote '{yaml_path}'. Ready to train with: python DU05/train.py --data {yaml_path}")


if __name__ == "__main__":
    main()
