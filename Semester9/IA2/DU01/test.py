#!/usr/bin/env python3
"""
DU01/test.py - Benchmark všech klasických modelů DU01 (.joblib) na 1 344 testovacích místech.
"""

import argparse
import glob
import os
import sys

DU01_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU01_DIR)
for p in (PROJECT_ROOT, DU01_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import ClassicalJoblibAdapter
from common.dataset import load_test_frames
from common.metrics import (
    evaluate_adapter,
    log_experiment,
    plot_confusion_matrices,
    plot_metrics_comparison,
    plot_roc_curves,
    write_leaderboard,
)


def main():
    parser = argparse.ArgumentParser(description="DU01 - Benchmark klasických modelů.")
    parser.add_argument("--test-dir", default=None, help="Cesta ke složce test_images.")
    parser.add_argument("--coords", default=None, help="Cesta k parking_map_python.txt.")
    parser.add_argument("--models-dir", default=os.path.join(DU01_DIR, "models"), help="Složka s .joblib modely.")
    parser.add_argument("--results-dir", default=os.path.join(DU01_DIR, "results"), help="Výstupní složka výsledků.")
    args = parser.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)
    frames, coords = load_test_frames(test_dir=args.test_dir, coords_path=args.coords)
    labeled = [f for f in frames if f["gt_labels"] is not None]
    model_paths = sorted(glob.glob(os.path.join(args.models_dir, "*.joblib")))
    if not model_paths:
        print(f"ERROR: No .joblib models found in '{args.models_dir}'. Run 'python DU01/train.py' first.")
        sys.exit(1)

    print(f"Benchmarking {len(model_paths)} DU01 models on {len(labeled)} frames...")
    eval_results = []
    for path in model_paths:
        adapter = ClassicalJoblibAdapter(path)
        res = evaluate_adapter(adapter, labeled, coords)
        eval_results.append(res)
        log_experiment({
            "du": "DU01",
            "model_file": os.path.basename(path),
            "arch": adapter.model_type,
            "tag": "du01_test",
            "test_acc": round(res["accuracy"], 4),
            "test_f1": round(res["f1"], 4),
            "test_auc": round(res["auc"], 4),
            "frame_ms": round(res["frame_latency_ms"], 2),
        })
        print(
            f"  {os.path.basename(path):24s} | Acc: {res['accuracy']*100:6.2f}% | "
            f"F1: {res['f1']:.4f} | AUC: {res['auc']:.4f} | {res['frame_latency_ms']:6.1f} ms/frame"
        )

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
            "frame_latency_ms": round(r["frame_latency_ms"], 2),
        }
        for r in eval_results
    ]
    write_leaderboard(
        records,
        csv_path=os.path.join(args.results_dir, "test_metrics.csv"),
        md_path=os.path.join(args.results_dir, "test_metrics.md"),
        title="DU01 Classical CV Test Benchmark (1,344 Slots)",
    )

    top_dict = {r["id"].split("/")[-1]: r for r in eval_results[:6]}
    plot_roc_curves(top_dict, os.path.join(args.results_dir, "roc_curves.png"), title="DU01 ROC Curves")
    plot_confusion_matrices(top_dict, os.path.join(args.results_dir, "confusion_matrices.png"))
    plot_metrics_comparison(top_dict, os.path.join(args.results_dir, "metrics_comparison.png"))
    print(f"\nSaved DU01 benchmark results to '{args.results_dir}/'.")


if __name__ == "__main__":
    main()
