#!/usr/bin/env python3
"""
DU05/train.py - Trénovací pipeline vlastního YOLO detektoru vozidel (AMD ROCm GPU).

Natrénuje Ultralytics YOLO na vlastních anotacích parkoviště, zkopíruje best.pt
do DU05/models/<tag>.pt, zapíše DU05/models/<tag>.json (s konfigurací mapování na sloty)
a volitelně ihned vyhodnotí přesnost na 1 344 testovacích místech.

Příklad:
  python DU05/train.py --base-model yolo11n.pt --epochs 40 --imgsz 960 --tag y11n_960 --eval-test
"""

import argparse
import json
import os
import shutil
import sys

DU05_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU05_DIR)
for p in (PROJECT_ROOT, DU05_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import load_adapter
from common.dataset import load_test_frames
from common.device import get_device, print_device_info, ultralytics_device
from common.metrics import evaluate_adapter, log_experiment


def main():
    parser = argparse.ArgumentParser(description="DU05 - Vlastní YOLO trénovací pipeline (AMD ROCm).")
    parser.add_argument("--base-model", default="yolo11n.pt", help="Výchozí YOLO váhy (yolo11n.pt, yolo11s.pt, yolo26n.pt).")
    parser.add_argument(
        "--data",
        default=os.path.join(PROJECT_ROOT, "data", "yolo_dataset", "dataset.yaml"),
        help="Cesta k dataset.yaml vytvořenému přes prepare_yolo_dataset.py.",
    )
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--lr0", type=float, default=0.01)
    parser.add_argument("--mosaic", type=float, default=1.0)
    parser.add_argument("--freeze", type=int, default=0, help="Počet vrstev páteře ke zmrazení.")
    parser.add_argument("--conf", type=float, default=0.25, help="Práh spolehlivosti při vyhodnocení slotů.")
    parser.add_argument("--mapping-mode", default="ios", choices=["ios", "iou", "bottom_center"])
    parser.add_argument("--overlap-thresh", type=float, default=0.22)
    parser.add_argument("--tag", default="custom_yolo11n")
    parser.add_argument("--models-dir", default=os.path.join(DU05_DIR, "models"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--eval-test", action="store_true", help="Benchmark natrénovaného modelu na 1 344 místech.")
    args = parser.parse_args()

    if not os.path.isfile(args.data):
        print(f"ERROR: Dataset YAML not found at '{args.data}'.")
        print("Run first:\n  python data/download_data.py --only yolo\n  python DU05/prepare_yolo_dataset.py")
        sys.exit(1)

    from ultralytics import YOLO

    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    runs_dir = os.path.join(PROJECT_ROOT, "runs", "DU05")

    print("=" * 75)
    print(f"DU05 - Custom YOLO Training: base={args.base_model} | imgsz={args.imgsz} | epochs={args.epochs}")
    print_device_info(device)
    print("=" * 75)

    model = YOLO(args.base_model)
    results = model.train(
        data=os.path.abspath(args.data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        lr0=args.lr0,
        mosaic=args.mosaic,
        freeze=args.freeze,
        device=ultralytics_device(device),
        project=runs_dir,
        name=args.tag,
        exist_ok=True,
    )

    save_dir = str(getattr(results, "save_dir", os.path.join(runs_dir, args.tag)))
    best_src = os.path.join(save_dir, "weights", "best.pt")
    if not os.path.isfile(best_src):
        best_src = os.path.join(save_dir, "weights", "last.pt")

    pt_dst = os.path.join(args.models_dir, f"{args.tag}.pt")
    shutil.copy2(best_src, pt_dst)

    # Uložení .json specifikace se zvolenou geometrií mapování na 56 parkovacích míst
    spec_path = os.path.join(args.models_dir, f"{args.tag}.json")
    spec = {
        "adapter": "detector",
        "du": "DU05",
        "name": f"Custom YOLO {args.tag} ({args.mapping_mode}>={args.overlap_thresh})",
        "backend": "ultralytics",
        "weights": os.path.relpath(pt_dst, PROJECT_ROOT),
        "conf_thresh": args.conf,
        "imgsz": args.imgsz,
        "mapping_mode": args.mapping_mode,
        "overlap_thresh": args.overlap_thresh,
    }
    with open(spec_path, "w") as f:
        json.dump(spec, f, indent=2)

    print(f"\nExported custom weights -> '{pt_dst}'")
    print(f"Exported slot-mapper spec -> '{spec_path}'")

    test_res = None
    if args.eval_test:
        frames, coords = load_test_frames()
        labeled = [f for f in frames if f["gt_labels"] is not None]
        adapter = load_adapter(spec_path, device=args.device)
        test_res = evaluate_adapter(adapter, labeled, coords)
        print(
            f"Test Benchmark (1,344 slots): Acc={test_res['accuracy']*100:.2f}% | "
            f"F1={test_res['f1']:.4f} | AUC={test_res['auc']:.4f} | "
            f"Errors={test_res['errors']} | {test_res['frame_latency_ms']:.1f} ms/frame"
        )

    log_experiment({
        "du": "DU05",
        "model_file": f"{args.tag}.json",
        "arch": os.path.basename(args.base_model),
        "tag": args.tag,
        "test_acc": round(test_res["accuracy"], 4) if test_res else "",
        "test_f1": round(test_res["f1"], 4) if test_res else "",
        "test_auc": round(test_res["auc"], 4) if test_res else "",
        "frame_ms": round(test_res["frame_latency_ms"], 2) if test_res else "",
        "notes": f"imgsz={args.imgsz},ep={args.epochs},lr0={args.lr0}",
    })


if __name__ == "__main__":
    main()
