#!/usr/bin/env python3
"""
test.py - Testing & benchmarking pipeline for all exported models.

Evaluates all models in `models/*.joblib` on the 24 surveillance test images
(1,344 total parking slots) with ground truth annotations.

Computes:
- Accuracy, Precision, Recall, F1-Score, ROC-AUC
- Slot inference latency (ms) and full-frame analysis time (ms)

Generates:
- results/test_metrics.csv
- results/test_metrics.md
- results/parameter_sweep_rf.png
- results/roc_curves.png
- results/confusion_matrices.png
- results/metrics_comparison.png
"""

import os
import sys
import time
import glob
import csv
import joblib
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
from src.dataset import load_test_data
from train import ModelPackage, EnsemblePackage  # needed for unpickling


def evaluate_model(pkg, test_patches, y_true):
    """
    Evaluates a model package on all test patches and records latency.
    """
    n_samples = len(test_patches)

    t0 = time.time()
    y_pred = pkg.predict(test_patches)
    total_time = time.time() - t0

    latency_per_slot_ms = (total_time / n_samples) * 1000.0
    latency_per_frame_ms = latency_per_slot_ms * 56.0  # 56 slots per full image

    # Compute probabilities if available
    try:
        y_prob = pkg.predict_proba(test_patches)[:, 1]
        auc = roc_auc_score(y_true, y_prob)
    except Exception:
        y_prob = y_pred.astype(np.float32)
        auc = roc_auc_score(y_true, y_prob)

    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)

    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "auc": auc,
        "slot_latency_ms": latency_per_slot_ms,
        "frame_latency_ms": latency_per_frame_ms,
        "y_pred": y_pred,
        "y_prob": y_prob,
    }


def plot_rf_parameter_sweep(rf_results, output_path):
    """
    Plots Accuracy and F1 vs. Number of Trees in Random Forest.
    """
    rf_sorted = sorted(rf_results, key=lambda x: x["n_estimators"])
    trees = [r["n_estimators"] for r in rf_sorted]
    accs = [r["accuracy"] * 100 for r in rf_sorted]
    f1s = [r["f1"] * 100 for r in rf_sorted]

    fig, ax1 = plt.subplots(figsize=(8, 5))
    ax1.plot(trees, accs, "o-", color="#1f77b4", linewidth=2.5, markersize=8, label="Test Accuracy (%)")
    ax1.plot(trees, f1s, "s--", color="#ff7f0e", linewidth=2.5, markersize=8, label="Test F1-Score (%)")

    ax1.set_xlabel("Number of Trees (n_estimators)", fontsize=12)
    ax1.set_ylabel("Score (%)", fontsize=12)
    ax1.set_title("Random Forest Hyperparameter Sweep: Number of Trees vs. Performance", fontsize=13, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(loc="lower right", fontsize=11)

    for x, y in zip(trees, accs):
        ax1.annotate(f"{y:.2f}%", (x, y), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def plot_roc_curves(key_models, y_true, output_path):
    """
    Plots ROC curves for key representative models.
    """
    plt.figure(figsize=(9, 7))
    colors = ["#7f7f7f", "#2ca02c", "#1f77b4", "#9467bd", "#d62728"]

    for (name, res), color in zip(key_models.items(), colors):
        fpr, tpr, _ = roc_curve(y_true, res["y_prob"])
        plt.plot(fpr, tpr, color=color, linewidth=2.2, label=f"{name} (AUC = {res['auc']:.4f})")

    plt.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random Guess (AUC = 0.50)")
    plt.xlim([-0.01, 1.0])
    plt.ylim([0.0, 1.02])
    plt.xlabel("False Positive Rate (1 - Specificity)", fontsize=12)
    plt.ylabel("True Positive Rate (Sensitivity / Recall)", fontsize=12)
    plt.title("ROC Curves Comparison on 1,344 Test Parking Slots", fontsize=13, fontweight="bold")
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(loc="lower right", fontsize=10)
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def plot_confusion_matrices(key_models, y_true, output_path):
    """
    Plots normalized confusion matrices side-by-side for representative models.
    """
    n_models = len(key_models)
    fig, axes = plt.subplots(1, n_models, figsize=(4 * n_models, 3.8))
    if n_models == 1:
        axes = [axes]

    for ax, (name, res) in zip(axes, key_models.items()):
        cm = confusion_matrix(y_true, res["y_pred"], normalize="true")
        disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=["Free", "Full"])
        disp.plot(ax=ax, cmap="Blues", values_format=".2%", colorbar=False)
        ax.set_title(name, fontsize=10, fontweight="bold")
        ax.set_xlabel("Predicted", fontsize=9)
        ax.set_ylabel("True", fontsize=9)

    plt.suptitle("Normalized Confusion Matrices on Test Set (1,344 Slots)", fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def plot_metrics_comparison(key_models, output_path):
    """
    Grouped bar chart comparing Accuracy, Precision, Recall, and F1 across methods.
    """
    names = list(key_models.keys())
    metrics_names = ["Accuracy", "Precision", "Recall", "F1-Score"]

    accs = [key_models[n]["accuracy"] * 100 for n in names]
    precs = [key_models[n]["precision"] * 100 for n in names]
    recs = [key_models[n]["recall"] * 100 for n in names]
    f1s = [key_models[n]["f1"] * 100 for n in names]

    x = np.arange(len(names))
    width = 0.2

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.bar(x - 1.5 * width, accs, width, label="Accuracy (%)", color="#1f77b4")
    ax.bar(x - 0.5 * width, precs, width, label="Precision (%)", color="#2ca02c")
    ax.bar(x + 0.5 * width, recs, width, label="Recall (%)", color="#ff7f0e")
    ax.bar(x + 1.5 * width, f1s, width, label="F1-Score (%)", color="#d62728")

    ax.set_ylabel("Percentage (%)", fontsize=12)
    ax.set_title("Performance Comparison of Parking Lot Classification Approaches", fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right", fontsize=10)
    ax.set_ylim(80, 102)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(loc="lower right", fontsize=10)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def main():
    print("=" * 70)
    print("Parking Lot Analysis - Full Test Benchmark (1,344 Slots)")
    print("=" * 70)

    os.makedirs("results", exist_ok=True)

    # 1. Load all test images and sliced slot patches
    print("\n[1/3] Loading test frames from 'parking_template/test_images/'...")
    t0 = time.time()
    test_data = load_test_data()
    print(f"Loaded {len(test_data)} test frames in {time.time() - t0:.2f}s.")

    # Flatten all slots across frames
    all_patches = []
    y_true_all = []
    for frame_info in test_data:
        for slot in frame_info["slots"]:
            all_patches.append(slot["patch"])
            y_true_all.append(slot["gt_label"])

    y_true_all = np.array(y_true_all, dtype=np.int32)
    print(f"Total test instances: {len(all_patches)} slots "
          f"(Free: {np.sum(y_true_all == 0)}, Full: {np.sum(y_true_all == 1)})")

    # 2. Discover all exported models
    model_paths = sorted(glob.glob("models/*.joblib"))
    if not model_paths:
        print("ERROR: No trained models found in 'models/'! Please run 'python train.py' first.")
        sys.exit(1)

    print(f"\n[2/3] Evaluating {len(model_paths)} exported models on 1,344 test slots...")

    test_results = []
    full_eval_dict = {}
    rf_sweep_records = []

    for path in model_paths:
        filename = os.path.basename(path)
        pkg = joblib.load(path)
        res = evaluate_model(pkg, all_patches, y_true_all)
        full_eval_dict[filename] = res

        record = {
            "model_file": filename,
            "model_name": getattr(pkg, "name", filename),
            "model_type": getattr(pkg, "model_type", "unknown"),
            "test_accuracy": res["accuracy"],
            "test_precision": res["precision"],
            "test_recall": res["recall"],
            "test_f1": res["f1"],
            "test_auc": res["auc"],
            "slot_latency_ms": round(res["slot_latency_ms"], 3),
            "frame_latency_ms": round(res["frame_latency_ms"], 2),
        }
        test_results.append(record)

        # Track RF sweep
        if filename.startswith("rf_haar_n"):
            try:
                n_est = int(filename.split("_n")[1].split(".")[0])
                rf_sweep_records.append({
                    "n_estimators": n_est,
                    "accuracy": res["accuracy"],
                    "f1": res["f1"],
                })
            except Exception:
                pass

        print(f"  [{filename:22s}] Acc: {res['accuracy'] * 100:.2f}% | "
              f"F1: {res['f1'] * 100:.2f}% | "
              f"AUC: {res['auc']:.4f} | "
              f"Latency: {res['slot_latency_ms']:.2f} ms/slot ({res['frame_latency_ms']:.1f} ms/frame)")

    # 3. Save Metrics Table
    test_results = sorted(test_results, key=lambda x: x["test_f1"], reverse=True)

    csv_path = "results/test_metrics.csv"
    md_path = "results/test_metrics.md"

    fieldnames = [
        "model_file", "model_name", "model_type", "test_accuracy",
        "test_precision", "test_recall", "test_f1", "test_auc",
        "slot_latency_ms", "frame_latency_ms"
    ]

    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(test_results)

    # Format Markdown Table
    headers = ["Model File", "Model Name", "Type", "Test Acc", "Test Prec", "Test Rec", "Test F1", "AUC", "Slot (ms)", "Frame (ms)"]
    col_widths = [max(len(h), max(len(str(r.get(k, ""))) for r in test_results)) for h, k in zip(headers, fieldnames)]

    def make_row(items):
        return "| " + " | ".join(str(item).ljust(w) for item, w in zip(items, col_widths)) + " |"

    md_lines = [
        "# Full Test Set Evaluation Benchmark (1,344 Slots)\n",
        make_row(headers),
        "| " + " | ".join("-" * w for w in col_widths) + " |",
    ]
    for r in test_results:
        row_vals = [
            r["model_file"],
            r["model_name"],
            r["model_type"],
            f"{r['test_accuracy'] * 100:.2f}%",
            f"{r['test_precision'] * 100:.2f}%",
            f"{r['test_recall'] * 100:.2f}%",
            f"{r['test_f1'] * 100:.2f}%",
            f"{r['test_auc']:.4f}",
            f"{r['slot_latency_ms']:.2f}",
            f"{r['frame_latency_ms']:.1f}",
        ]
        md_lines.append(make_row(row_vals))

    with open(md_path, "w") as f:
        f.write("\n".join(md_lines) + "\n")

    print(f"\nSaved metrics table to '{csv_path}' and '{md_path}'.")

    # 4. Generate Diagnostic Plots
    print("\n[3/3] Generating diagnostic benchmark plots...")

    # A) RF parameter sweep
    if rf_sweep_records:
        plot_rf_parameter_sweep(rf_sweep_records, "results/parameter_sweep_rf.png")
        print("  - Generated results/parameter_sweep_rf.png")

    # B) Key representative models for ROC, Confusion Matrices, and Bar Chart
    representative_filenames = {
        "Canny Edge (th=500)": "edge_canny_th500.joblib",
        "Haar + RF (100 trees)": "rf_haar_n100.joblib",
        "HOG + LinearSVM": "svm_hog_c1.0.joblib",
        "LBP + RBF SVM": "svm_lbp_c1.0.joblib",
        "Ensemble (Haar+HOG+LBP)": "ensemble_best.joblib",
    }

    key_models = {}
    for display_name, fn in representative_filenames.items():
        if fn in full_eval_dict:
            key_models[display_name] = full_eval_dict[fn]

    if key_models:
        plot_roc_curves(key_models, y_true_all, "results/roc_curves.png")
        print("  - Generated results/roc_curves.png")

        plot_confusion_matrices(key_models, y_true_all, "results/confusion_matrices.png")
        print("  - Generated results/confusion_matrices.png")

        plot_metrics_comparison(key_models, "results/metrics_comparison.png")
        print("  - Generated results/metrics_comparison.png")

    print("\n" + "=" * 70)
    print("TEST EVALUATION LEADERBOARD (Top 10 Models):")
    print("=" * 70)
    print(f"{'Model File':24s} | {'Test Acc':8s} | {'Test F1':8s} | {'AUC':7s} | {'Slot (ms)':9s}")
    print("-" * 65)
    for r in test_results[:10]:
        print(f"{r['model_file']:24s} | {r['test_accuracy']*100:6.2f}% | {r['test_f1']*100:6.2f}% | {r['test_auc']:.4f} | {r['slot_latency_ms']:6.2f} ms")
    print("\nAll benchmark outputs ready in 'results/'.")


if __name__ == "__main__":
    main()
