#!/usr/bin/env python3
"""
DU04/test.py - Souhrnný benchmark všech DU04 detektorů, segmentací a hybridních modelů (.json) na 1 344 místech.
"""

import argparse
import glob
import os
import sys

DU04_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU04_DIR)
for p in (PROJECT_ROOT, DU04_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import load_adapter
from common.dataset import load_test_frames
from common.metrics import (
    evaluate_adapter,
    plot_confusion_matrices,
    plot_latency_vs_accuracy,
    plot_metrics_comparison,
    plot_roc_curves,
    write_leaderboard,
)


def main():
    parser = argparse.ArgumentParser(description="DU04 - Benchmark detektorů, segmentací a hybridů.")
    parser.add_argument("--test-dir", default=None)
    parser.add_argument("--coords", default=None)
    parser.add_argument("--models-dir", default=os.path.join(DU04_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU04_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    args = parser.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)
    frames, coords = load_test_frames(test_dir=args.test_dir, coords_path=args.coords)
    labeled = [f for f in frames if f["gt_labels"] is not None]

    model_paths = sorted(glob.glob(os.path.join(args.models_dir, "*.json")))
    if not model_paths:
        print(f"ERROR: No .json model specs found in '{args.models_dir}'. Run DU04/run_detectors.py first.")
        sys.exit(1)

    print(f"Benchmarking {len(model_paths)} DU04 models on {len(labeled)} frames...")
    eval_results = []
    for path in model_paths:
        adapter = load_adapter(path, device=args.device)
        res = evaluate_adapter(adapter, labeled, coords)
        eval_results.append(res)
        print(
            f"  {os.path.basename(path):42s} | Acc: {res['accuracy']*100:6.2f}% | "
            f"Prec: {res['precision']*100:5.2f}% | Rec: {res['recall']*100:5.2f}% | "
            f"F1: {res['f1']:.4f} | AUC: {res['auc']:.4f} | Err: {res['errors']:3d} | {res['frame_latency_ms']:6.1f} ms"
        )
        adapter.release()

    eval_results = sorted(eval_results, key=lambda r: (r["f1"], r["accuracy"]), reverse=True)
    records = [
        {
            "model_file": r["id"].split("/")[-1],
            "model_name": r["name"],
            "type": r["model_type"],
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
        title="DU04 Object Detection, Segmentation & Hybrid Benchmark (1,344 Slots)",
    )

    top_dict = {r["id"].split("/")[-1].replace(".json", ""): r for r in eval_results[:9]}
    plot_roc_curves(top_dict, os.path.join(args.results_dir, "roc_curves.png"), title="DU04 Detection/Seg/Hybrid ROC Curves")
    plot_confusion_matrices(top_dict, os.path.join(args.results_dir, "confusion_matrices.png"))
    plot_metrics_comparison(top_dict, os.path.join(args.results_dir, "metrics_comparison.png"))
    plot_latency_vs_accuracy(top_dict, os.path.join(args.results_dir, "latency_vs_accuracy.png"))
    print(f"\nSaved DU04 benchmark results to '{args.results_dir}/'.")


if __name__ == "__main__":
    main()
