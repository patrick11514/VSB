#!/usr/bin/env python3
"""
DU04/run_detectors.py - Vytvoření a vyhodnocení předtrénovaných detektorů a segmentačních modelů.

Vytváří lehké .json specifikace v DU04/models/ (načitatelné v parking_explorer.py i compare_models.py)
a volitelně je ihned otestuje na 1 344 testovacích místech.

Příklady:
  python DU04/run_detectors.py --backend yolo --weights yolo11n.pt --mapping-mode ios --overlap-thresh 0.22 --eval
  python DU04/run_detectors.py --backend fasterrcnn --weights fasterrcnn_mobilenet_v3_large_fpn --eval
  python DU04/run_detectors.py --backend deeplab --weights deeplabv3_resnet50 --fill-thresh 0.20 --eval
  python DU04/run_detectors.py --backend yolo_seg --weights yolo11n-seg.pt --fill-thresh 0.20 --eval
"""

import argparse
import json
import os
import sys

DU04_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU04_DIR)
for p in (PROJECT_ROOT, DU04_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import load_adapter
from common.dataset import load_test_frames
from common.metrics import evaluate_adapter, log_experiment


def main():
    parser = argparse.ArgumentParser(description="DU04 - Generátor a evaluátor předtrénovaných detektorů/segmentací.")
    parser.add_argument(
        "--backend",
        required=True,
        choices=["yolo", "fasterrcnn", "ssd", "deeplab", "lraspp", "yolo_seg"],
        help="Backend pro detekci nebo segmentaci.",
    )
    parser.add_argument(
        "--weights",
        default=None,
        help="Název nebo cesta k vahám (např. yolo11n.pt, fasterrcnn_resnet50_fpn_v2, deeplabv3_resnet50).",
    )
    parser.add_argument("--conf", type=float, default=0.25, help="Práh spolehlivosti detekce.")
    parser.add_argument("--imgsz", type=int, default=640, help="Rozlišení vstupu pro Ultralytics YOLO.")
    parser.add_argument(
        "--mapping-mode",
        default="ios",
        choices=["ios", "iou", "bottom_center"],
        help="Způsob převodu detekčních boxů na 56 parkovacích polygonů.",
    )
    parser.add_argument("--overlap-thresh", type=float, default=0.22, help="Min. překryv IoS/IoU pro obsazené místo.")
    parser.add_argument("--fill-thresh", type=float, default=0.20, help="Min. podíl masky pro segmentační modely.")
    parser.add_argument("--tag", default="", help="Volitelná přípona názvu výstupního .json souboru.")
    parser.add_argument("--models-dir", default=os.path.join(DU04_DIR, "models"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--eval", action="store_true", help="Ihned změřit přesnost na test_images.")
    args = parser.parse_args()

    os.makedirs(args.models_dir, exist_ok=True)

    default_weights = {
        "yolo": "yolo11n.pt",
        "fasterrcnn": "fasterrcnn_mobilenet_v3_large_fpn",
        "ssd": "ssdlite320_mobilenet_v3_large",
        "deeplab": "deeplabv3_resnet50",
        "lraspp": "lraspp_mobilenet_v3_large",
        "yolo_seg": "yolo11n-seg.pt",
    }
    weights = args.weights or default_weights[args.backend]
    w_stem = os.path.splitext(os.path.basename(weights))[0]

    if args.backend in ("deeplab", "lraspp", "yolo_seg"):
        seg_backend = "deeplabv3_resnet50" if args.backend == "deeplab" else (
            "lraspp_mobilenet_v3_large" if args.backend == "lraspp" else "yolo_seg"
        )
        spec = {
            "adapter": "segmentation",
            "du": "DU04",
            "name": f"{seg_backend} (fill>={args.fill_thresh})",
            "backend": seg_backend,
            "weights": weights,
            "conf_thresh": args.conf,
            "fill_thresh": args.fill_thresh,
        }
        base_fname = f"seg_{w_stem}"
    else:
        det_backend = "ultralytics" if args.backend == "yolo" else args.backend
        spec = {
            "adapter": "detector",
            "du": "DU04",
            "name": f"{w_stem} ({args.mapping_mode}>={args.overlap_thresh})",
            "backend": det_backend,
            "weights": weights,
            "conf_thresh": args.conf,
            "imgsz": args.imgsz,
            "mapping_mode": args.mapping_mode,
            "overlap_thresh": args.overlap_thresh,
        }
        base_fname = f"det_{w_stem}_{args.mapping_mode}"

    if args.tag:
        base_fname = f"{base_fname}_{args.tag}"
    spec_path = os.path.join(args.models_dir, f"{base_fname}.json")

    with open(spec_path, "w") as f:
        json.dump(spec, f, indent=2)
    print(f"Saved DU04 model spec -> '{spec_path}'")

    if args.eval:
        frames, coords = load_test_frames()
        labeled = [f for f in frames if f["gt_labels"] is not None]
        adapter = load_adapter(spec_path, device=args.device)
        res = evaluate_adapter(adapter, labeled, coords)
        print(
            f"\nEvaluation ({adapter.id}): Acc={res['accuracy']*100:.2f}% | "
            f"Prec={res['precision']*100:.2f}% | Rec={res['recall']*100:.2f}% | "
            f"F1={res['f1']:.4f} | AUC={res['auc']:.4f} | Errors={res['errors']} | "
            f"{res['frame_latency_ms']:.1f} ms/frame"
        )
        log_experiment({
            "du": "DU04",
            "model_file": os.path.basename(spec_path),
            "arch": adapter.model_type,
            "tag": args.tag or args.mapping_mode,
            "test_acc": round(res["accuracy"], 4),
            "test_f1": round(res["f1"], 4),
            "test_auc": round(res["auc"], 4),
            "frame_ms": round(res["frame_latency_ms"], 2),
            "notes": f"conf={args.conf},ov={args.overlap_thresh}",
        })


if __name__ == "__main__":
    main()
