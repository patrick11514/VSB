#!/usr/bin/env python3
"""
test.py - Testing & Benchmarking Pipeline for PyTorch Models.

Evaluates all trained PyTorch models in `models/*.pt` on the benchmark test set
of 24 full surveillance images (1,344 labeled parking slots).

Computes:
- Accuracy, Precision, Recall, F1-Score, ROC-AUC
- Slot inference latency (ms), full-frame latency (ms), and FPS

Generates:
- results/test_metrics.csv
- results/test_metrics.md
- results/roc_curves.png
- results/confusion_matrices.png
- results/metrics_comparison.png
- results/latency_vs_accuracy.png
"""

import os
import sys
import time
import glob
import csv
import argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    roc_curve,
    confusion_matrix,
    ConfusionMatrixDisplay,
)

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.dataset import load_test_data, resolve_path
from src.models import PyTorchPackage


def evaluate_model(pkg, test_patches, y_true):
    """
    Evaluates a PyTorchPackage on test patches, measures inference latency,
    and calculates classification metrics.
    """
    n_samples = len(test_patches)

    # Warm-up run with 16 samples
    _ = pkg.predict(test_patches[:16])

    t0 = time.time()
    y_pred = pkg.predict(test_patches)
    total_time = time.time() - t0

    latency_per_slot_ms = (total_time / n_samples) * 1000.0
    latency_per_frame_ms = latency_per_slot_ms * 56.0  # 56 slots per surveillance frame
    fps_slots = n_samples / max(total_time, 0.0001)
    fps_frames = fps_slots / 56.0

    # Probabilities for ROC-AUC
    probs = pkg.predict_proba(test_patches)
    y_prob = probs[:, 1]

    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    auc = roc_auc_score(y_true, y_prob)

    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "auc": auc,
        "slot_latency_ms": latency_per_slot_ms,
        "frame_latency_ms": latency_per_frame_ms,
        "fps_slots": fps_slots,
        "fps_frames": fps_frames,
        "y_pred": y_pred,
        "y_prob": y_prob,
    }


def plot_roc_curves(eval_dict, y_true, output_path):
    """
    Plots ROC curves for evaluated models.
    """
    plt.figure(figsize=(9, 7))
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2"]

    for (name, res), color in zip(eval_dict.items(), colors):
        fpr, tpr, _ = roc_curve(y_true, res["y_prob"])
        plt.plot(fpr, tpr, color=color, linewidth=2.2, label=f"{name} (AUC = {res['auc']:.4f})")

    plt.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random Guess (AUC = 0.50)")
    plt.xlim([-0.01, 1.0])
    plt.ylim([0.0, 1.02])
    plt.xlabel("False Positive Rate (1 - Specificity)", fontsize=12)
    plt.ylabel("True Positive Rate (Sensitivity / Recall)", fontsize=12)
    plt.title("ROC Curves Comparison on 1,344 Test Parking Slots (PyTorch)", fontsize=13, fontweight="bold")
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(loc="lower right", fontsize=9)
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"ROC curves saved to '{output_path}'.")


def plot_confusion_matrices(eval_dict, y_true, output_path):
    """
    Plots normalized confusion matrices side-by-side for models.
    """
    n_models = len(eval_dict)
    cols = min(n_models, 3)
    rows = (n_models + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=(4.5 * cols, 4.0 * rows))
    axes = np.array(axes).reshape(-1)

    for idx, (name, res) in enumerate(eval_dict.items()):
        ax = axes[idx]
        cm = confusion_matrix(y_true, res["y_pred"], normalize="true")
        disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=["Free", "Full"])
        disp.plot(ax=ax, cmap="Blues", values_format=".2%", colorbar=False)
        ax.set_title(name, fontsize=10, fontweight="bold")
        ax.set_xlabel("Predicted", fontsize=9)
        ax.set_ylabel("True", fontsize=9)

    # Hide unused axes
    for idx in range(n_models, len(axes)):
        axes[idx].axis("off")

    plt.suptitle("Normalized Confusion Matrices on Test Set (1,344 Slots)", fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Confusion matrices saved to '{output_path}'.")


def plot_metrics_comparison(eval_dict, output_path):
    """
    Grouped bar chart comparing Accuracy, Precision, Recall, and F1 across methods.
    """
    names = list(eval_dict.keys())
    accs = [eval_dict[n]["accuracy"] * 100 for n in names]
    precs = [eval_dict[n]["precision"] * 100 for n in names]
    recs = [eval_dict[n]["recall"] * 100 for n in names]
    f1s = [eval_dict[n]["f1"] * 100 for n in names]

    x = np.arange(len(names))
    width = 0.2

    fig, ax = plt.subplots(figsize=(max(10, len(names) * 1.8), 6))
    ax.bar(x - 1.5 * width, accs, width, label="Accuracy (%)", color="#1f77b4")
    ax.bar(x - 0.5 * width, precs, width, label="Precision (%)", color="#2ca02c")
    ax.bar(x + 0.5 * width, recs, width, label="Recall (%)", color="#ff7f0e")
    ax.bar(x + 1.5 * width, f1s, width, label="F1-Score (%)", color="#d62728")

    ax.set_ylabel("Percentage (%)", fontsize=12)
    ax.set_title("Performance Comparison of PyTorch Neural Network Models", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right", fontsize=9)
    ax.set_ylim(min(70, min(accs) - 5), 102)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(loc="lower right", fontsize=10)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Metrics comparison chart saved to '{output_path}'.")


def plot_latency_vs_accuracy(eval_dict, output_path):
    """
    Scatter plot of Frame Inference Latency (ms) vs. Test Accuracy (%).
    """
    fig, ax = plt.subplots(figsize=(9, 6))

    for name, res in eval_dict.items():
        x = res["frame_latency_ms"]
        y = res["accuracy"] * 100
        ax.scatter(x, y, s=120, zorder=3)
        ax.annotate(
            name,
            (x, y),
            textcoords="offset points",
            xytext=(7, 5),
            fontsize=9,
            fontweight="bold",
        )

    ax.set_xlabel("Full-Frame Latency for 56 Slots (ms)", fontsize=12)
    ax.set_ylabel("Test Accuracy (%)", fontsize=12)
    ax.set_title("Trade-off: Full-Frame Inference Latency vs. Accuracy", fontsize=13, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Latency vs Accuracy plot saved to '{output_path}'.")


def main():
    parser = argparse.ArgumentParser(description="PyTorch Model Testing & Benchmarking on 1,344 Slots.")
    parser.add_argument("--test-dir", default="parking_template/test_images", help="Path to test images dir.")
    parser.add_argument("--coords", default="parking_template/parking_map_python.txt", help="Path to parking map.")
    parser.add_argument("--models-dir", default="models", help="Directory containing .pt models.")
    parser.add_argument("--results-dir", default="results", help="Directory to save CSV/plots.")
    args = parser.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)

    print("=" * 70)
    print("DU02 - PyTorch Neural Network Benchmark (1,344 Test Slots)")
    print("=" * 70)

    # 1. Load test data
    print("\n[1/3] Loading test frames and slot annotations...")
    t0 = time.time()
    test_data = load_test_data(test_dir=args.test_dir, coords_path=args.coords)
    print(f"Loaded {len(test_data)} test frames in {time.time() - t0:.2f}s.")

    all_patches = []
    y_true = []
    for frame_info in test_data:
        for slot in frame_info["slots"]:
            all_patches.append(slot["patch"])
            y_true.append(slot["gt_label"])

    y_true = np.array(y_true, dtype=np.int64)
    print(f"Total test instances: {len(all_patches)} slots (Free: {np.sum(y_true == 0)}, Full: {np.sum(y_true == 1)})")

    # 2. Discover .pt models
    model_paths = sorted(glob.glob(os.path.join(args.models_dir, "*.pt")))
    if not model_paths:
        print(f"ERROR: No .pt models found in '{args.models_dir}'. Run 'python train.py' first.")
        sys.exit(1)

    print(f"\n[2/3] Evaluating {len(model_paths)} models...")
    eval_dict = {}
    test_records = []

    for path in model_paths:
        filename = os.path.basename(path)
        pkg = PyTorchPackage.load(path)
        res = evaluate_model(pkg, all_patches, y_true)
        eval_dict[filename] = res

        record = {
            "model_file": filename,
            "model_name": getattr(pkg, "name", filename),
            "architecture": getattr(pkg, "arch", "unknown"),
            "color_mode": getattr(pkg, "color_mode", "rgb"),
            "accuracy": round(res["accuracy"], 4),
            "precision": round(res["precision"], 4),
            "recall": round(res["recall"], 4),
            "f1": round(res["f1"], 4),
            "auc": round(res["auc"], 4),
            "slot_latency_ms": round(res["slot_latency_ms"], 3),
            "frame_latency_ms": round(res["frame_latency_ms"], 2),
            "fps_slots": round(res["fps_slots"], 1),
            "fps_frames": round(res["fps_frames"], 1),
        }
        test_records.append(record)
        print(
            f"  - {filename:22s} -> Acc: {res['accuracy']*100:6.2f}%, F1: {res['f1']:.4f}, "
            f"AUC: {res['auc']:.4f}, Latency: {res['frame_latency_ms']:.1f}ms/frame ({res['fps_frames']:.0f} FPS)"
        )

    # Sort records by Test F1
    test_records = sorted(test_records, key=lambda x: x["f1"], reverse=True)

    # 3. Export to CSV
    csv_path = os.path.join(args.results_dir, "test_metrics.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(test_records[0].keys()))
        writer.writeheader()
        writer.writerows(test_records)
    print(f"\n[3/3] Exported benchmark metrics to '{csv_path}'.")

    # 4. Export to Markdown
    md_path = os.path.join(args.results_dir, "test_metrics.md")
    with open(md_path, "w") as f:
        f.write("# PyTorch Neural Network Test Benchmark (1,344 Slots)\n\n")
        f.write("| Rank | Model File | Architecture | Color | Accuracy | Precision | Recall | F1-Score | ROC-AUC | Frame Latency | FPS |\n")
        f.write("| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")
        for rank, r in enumerate(test_records, 1):
            f.write(
                f"| **{rank}** | `{r['model_file']}` | {r['architecture']} | {r['color_mode'].upper()} | "
                f"**{r['accuracy']*100:.2f}%** | {r['precision']*100:.2f}% | {r['recall']*100:.2f}% | "
                f"**{r['f1']:.4f}** | {r['auc']:.4f} | {r['frame_latency_ms']} ms | {r['fps_frames']} |\n"
            )
    print(f"Test metrics markdown saved to '{md_path}'.")

    # 5. Generate Visual Charts
    plot_roc_curves(eval_dict, y_true, os.path.join(args.results_dir, "roc_curves.png"))
    plot_confusion_matrices(eval_dict, y_true, os.path.join(args.results_dir, "confusion_matrices.png"))
    plot_metrics_comparison(eval_dict, os.path.join(args.results_dir, "metrics_comparison.png"))
    plot_latency_vs_accuracy(eval_dict, os.path.join(args.results_dir, "latency_vs_accuracy.png"))

    # Print summary table
    print("\n" + "=" * 105)
    print(f"{'Rank':4s} | {'Model File':22s} | {'Arch':12s} | {'Test Acc':9s} | {'Test F1':8s} | {'AUC':7s} | {'Latency (56 slots)':18s} | {'FPS'}")
    print("-" * 105)
    for rank, r in enumerate(test_records, 1):
        print(
            f"{rank:4d} | {r['model_file']:22s} | {r['architecture']:12s} | "
            f"{r['accuracy']*100:7.2f}% | {r['f1']:8.4f} | {r['auc']:6.4f} | "
            f"{r['frame_latency_ms']:8.1f} ms/frame   | {r['fps_frames']:4.0f}"
        )
    print("=" * 105)


if __name__ == "__main__":
    main()
