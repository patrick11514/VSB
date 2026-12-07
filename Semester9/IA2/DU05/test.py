#!/usr/bin/env python3
"""
DU05/test.py - Benchmark vlastních natrénovaných YOLO modelů (DU05/models/*.json) + srovnání s předtrénovaným DU04 YOLO.
"""

import argparse
import glob
import os
import sys

DU05_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU05_DIR)
for p in (PROJECT_ROOT, DU05_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import load_adapter
from common.dataset import load_test_frames
from common.metrics import (
    compare_predictions,
    evaluate_adapter,
    plot_confusion_matrices,
    plot_latency_vs_accuracy,
    plot_metrics_comparison,
    plot_roc_curves,
    write_leaderboard,
)


def main():
    parser = argparse.ArgumentParser(description="DU05 - Benchmark vlastních YOLO modelů na 1 344 parkovacích místech.")
    parser.add_argument("--test-dir", default=None)
    parser.add_argument("--coords", default=None)
    parser.add_argument("--models-dir", default=os.path.join(DU05_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU05_DIR, "results"))
    parser.add_argument("--baseline", default=None, help="Volitelný baseline model z DU04 pro výpočet +fixed/-regressed.")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    args = parser.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)
    frames, coords = load_test_frames(test_dir=args.test_dir, coords_path=args.coords)
    labeled = [f for f in frames if f["gt_labels"] is not None]

    model_paths = sorted(glob.glob(os.path.join(args.models_dir, "*.json")))
    if not model_paths:
        print(f"No custom YOLO .json specs found in '{args.models_dir}'.")
        print("1. Annotate images in data/yolo_dataset/raw/ (e.g., via makesense.ai)")
        print("2. Run: python DU05/prepare_yolo_dataset.py")
        print("3. Run: python DU05/train.py --base-model yolo11n.pt --epochs 50 --imgsz 1280 --tag custom_y11n --eval-test")
        sys.exit(0)

    base_res = None
    if args.baseline and os.path.isfile(args.baseline):
        b_ad = load_adapter(args.baseline, device=args.device)
        base_res = evaluate_adapter(b_ad, labeled, coords)
        b_ad.release()

    eval_results = []
    for path in model_paths:
        adapter = load_adapter(path, device=args.device)
        res = evaluate_adapter(adapter, labeled, coords)
        eval_results.append(res)
        diff_str = ""
        if base_res is not None:
            d = compare_predictions(base_res, res)
            diff_str = f" | vs base: dAcc={d['delta_accuracy']*100:+.2f}% (+{d['fixed_slots']}/-{d['regressed_slots']})"
        print(
            f"  {os.path.basename(path):30s} | Acc: {res['accuracy']*100:6.2f}% | "
            f"F1: {res['f1']:.4f} | AUC: {res['auc']:.4f} | Err: {res['errors']:3d} | "
            f"{res['frame_latency_ms']:6.1f} ms{diff_str}"
        )
        adapter.release()

    eval_results = sorted(eval_results, key=lambda r: (r["f1"], r["accuracy"]), reverse=True)
    records = [
        {
            "model_file": r["id"].split("/")[-1],
            "model_name": r["name"],
            "test_accuracy": round(r["accuracy"], 4),
            "test_precision": round(r["precision"], 4),
            "test_recall": round(r["recall"], 4),
            "test_f1": round(r["f1"], 4),
            "test_auc": round(r["auc"], 4),
            "errors": r["errors"],
            "frame_latency_ms": round(r["frame_latency_ms"], 2),
            "fps": round(r["fps"], 1),
        }
        for r in eval_results
    ]
    write_leaderboard(
        records,
        csv_path=os.path.join(args.results_dir, "test_metrics.csv"),
        md_path=os.path.join(args.results_dir, "test_metrics.md"),
        title="DU05 Custom YOLO Test Benchmark (1,344 Slots)",
    )
    top_dict = {r["id"].split("/")[-1].replace(".json", ""): r for r in eval_results[:8]}
    plot_roc_curves(top_dict, os.path.join(args.results_dir, "roc_curves.png"), title="DU05 Custom YOLO ROC Curves")
    plot_confusion_matrices(top_dict, os.path.join(args.results_dir, "confusion_matrices.png"))
    plot_metrics_comparison(top_dict, os.path.join(args.results_dir, "metrics_comparison.png"))
    plot_latency_vs_accuracy(top_dict, os.path.join(args.results_dir, "latency_vs_accuracy.png"))
    print(f"\nSaved DU05 benchmark results to '{args.results_dir}/'.")


if __name__ == "__main__":
    main()
