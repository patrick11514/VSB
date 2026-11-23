"""
metrics.py - Jednotné vyhodnocení, porovnání modelů, logování experimentů a grafy.
"""

import csv
from datetime import datetime
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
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

from common.paths import PROJECT_ROOT


def evaluate_adapter(adapter, test_frames, coords) -> dict:
    """
    Vyhodnotí libovolný BaseParkingAdapter na celých testovacích snímcích s ground-truth štítky.
    Vrací přesnost, precision, recall, F1, ROC-AUC, latenci a kompletní predikce.
    """
    all_preds = []
    all_probs = []
    all_gt = []
    latencies = []
    per_frame = []

    # Zahřívací průchod na prvním snímku pro přesnější měření GPU latence
    if test_frames:
        _ = adapter.predict_frame(test_frames[0]["frame"], coords)

    for item in test_frames:
        gt = item.get("gt_labels")
        if gt is None:
            continue
        res = adapter.predict_frame(item["frame"], coords)
        n = min(len(gt), len(res.preds))
        gt_arr = np.asarray(gt[:n], dtype=np.int64)
        pred_arr = np.asarray(res.preds[:n], dtype=np.int64)
        prob_arr = np.asarray(res.probs[:n], dtype=np.float32)

        all_gt.append(gt_arr)
        all_preds.append(pred_arr)
        all_probs.append(prob_arr)
        latencies.append(res.latency_ms)
        per_frame.append({
            "image_name": item["image_name"],
            "accuracy": float(np.mean(pred_arr == gt_arr)),
            "errors": int(np.sum(pred_arr != gt_arr)),
            "latency_ms": float(res.latency_ms),
        })

    y_true = np.concatenate(all_gt)
    y_pred = np.concatenate(all_preds)
    y_prob = np.concatenate(all_probs)

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(x) for x in cm.ravel()]

    try:
        auc = float(roc_auc_score(y_true, y_prob))
    except Exception:
        auc = 0.5

    mean_frame_ms = float(np.mean(latencies)) if latencies else 0.0
    slots_per_frame = len(coords) if coords else 56
    slot_ms = mean_frame_ms / max(slots_per_frame, 1)
    fps = 1000.0 / max(mean_frame_ms, 1e-4)

    return {
        "id": adapter.id,
        "du": adapter.du,
        "name": adapter.name,
        "model_type": adapter.model_type,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "auc": auc,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "errors": fp + fn,
        "total_slots": int(len(y_true)),
        "frame_latency_ms": mean_frame_ms,
        "slot_latency_ms": slot_ms,
        "fps": fps,
        "y_true": y_true,
        "y_pred": y_pred,
        "y_prob": y_prob,
        "per_frame": per_frame,
    }


def compare_predictions(res_a: dict, res_b: dict) -> dict:
    """
    Porovná model B proti modelu A (baseline) na úrovni jednotlivých parkovacích míst.
    Vrací přesné delty metrik i počty opravených (fixed) a zhoršených (regressed) slotů.
    """
    y_true = res_a["y_true"]
    pa = res_a["y_pred"]
    pb = res_b["y_pred"]

    a_right = pa == y_true
    b_right = pb == y_true

    fixed = int(np.sum((~a_right) & b_right))
    regressed = int(np.sum(a_right & (~b_right)))
    both_wrong = int(np.sum((~a_right) & (~b_right)))

    return {
        "delta_accuracy": res_b["accuracy"] - res_a["accuracy"],
        "delta_precision": res_b["precision"] - res_a["precision"],
        "delta_recall": res_b["recall"] - res_a["recall"],
        "delta_f1": res_b["f1"] - res_a["f1"],
        "delta_auc": res_b["auc"] - res_a["auc"],
        "delta_latency_ms": res_b["frame_latency_ms"] - res_a["frame_latency_ms"],
        "fixed_slots": fixed,
        "regressed_slots": regressed,
        "net_slots": fixed - regressed,
        "both_wrong": both_wrong,
    }


def log_experiment(record: dict, log_path: str = None):
    """Připíše záznam experimentu / tréninku / testu do souboru experiments/history.csv."""
    if log_path is None:
        log_path = os.path.join(PROJECT_ROOT, "experiments", "history.csv")
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)

    fieldnames = [
        "timestamp",
        "du",
        "model_file",
        "arch",
        "tag",
        "val_acc",
        "val_f1",
        "test_acc",
        "test_f1",
        "test_auc",
        "frame_ms",
        "notes",
    ]
    row = {k: record.get(k, "") for k in fieldnames}
    if not row["timestamp"]:
        row["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    file_exists = os.path.isfile(log_path) and os.path.getsize(log_path) > 0
    with open(log_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def write_leaderboard(records: list, csv_path: str, md_path: str, title: str = "Benchmark Leaderboard"):
    """Uloží žebříček výsledků do CSV a Markdown tabulky."""
    if not records:
        return
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(md_path)), exist_ok=True)

    keys = list(records[0].keys())
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(records)

    with open(md_path, "w") as f:
        f.write(f"# {title}\n\n")
        f.write("| " + " | ".join(keys) + " |\n")
        f.write("| " + " | ".join(["---"] * len(keys)) + " |\n")
        for r in records:
            vals = []
            for k in keys:
                v = r[k]
                if isinstance(v, float):
                    vals.append(f"{v:.4f}")
                else:
                    vals.append(str(v))
            f.write("| " + " | ".join(vals) + " |\n")


def plot_training_curves(histories: dict, output_path: str, title: str = "Training Curves"):
    """Vykreslí průběh trénovací/validační ztráty a validační přesnosti."""
    if not histories:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    colors = plt.cm.tab10.colors

    for idx, (name, h) in enumerate(histories.items()):
        c = colors[idx % len(colors)]
        epochs_arr = np.arange(1, len(h["train_loss"]) + 1)
        ax1.plot(epochs_arr, h["train_loss"], label=f"{name} (Train)", color=c, linestyle="--", alpha=0.7)
        ax1.plot(epochs_arr, h["val_loss"], label=f"{name} (Val)", color=c, linewidth=2)
        ax2.plot(epochs_arr, [x * 100 for x in h["val_acc"]], label=name, color=c, linewidth=2)

    ax1.set_title(f"{title} - Loss", fontsize=12, fontweight="bold")
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Loss")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(fontsize=8)

    ax2.set_title(f"{title} - Validation Accuracy", fontsize=12, fontweight="bold")
    ax2.set_xlabel("Epoch")
    ax2.set_ylabel("Accuracy (%)")
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.legend(fontsize=8)

    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()


def plot_roc_curves(eval_dict: dict, output_path: str, title: str = "ROC Curves Comparison"):
    if not eval_dict:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    plt.figure(figsize=(9, 7))
    colors = plt.cm.tab10.colors

    for idx, (label, res) in enumerate(eval_dict.items()):
        fpr, tpr, _ = roc_curve(res["y_true"], res["y_prob"])
        plt.plot(fpr, tpr, color=colors[idx % len(colors)], linewidth=2.2, label=f"{label} (AUC={res['auc']:.4f})")

    plt.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random (0.50)")
    plt.xlim([-0.01, 1.0])
    plt.ylim([0.0, 1.02])
    plt.xlabel("False Positive Rate")
    plt.ylabel("True Positive Rate (Recall)")
    plt.title(title, fontsize=13, fontweight="bold")
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(loc="lower right", fontsize=8)
    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()


def plot_confusion_matrices(eval_dict: dict, output_path: str, title: str = "Normalized Confusion Matrices"):
    if not eval_dict:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    items = list(eval_dict.items())[:9]
    n = len(items)
    cols = min(n, 3)
    rows = (n + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=(4.3 * cols, 3.8 * rows))
    axes = np.array(axes).reshape(-1)
    for idx, (label, res) in enumerate(items):
        ax = axes[idx]
        cm = confusion_matrix(res["y_true"], res["y_pred"], normalize="true")
        disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=["Free", "Full"])
        disp.plot(ax=ax, cmap="Blues", values_format=".2%", colorbar=False)
        ax.set_title(label, fontsize=9, fontweight="bold")

    for idx in range(n, len(axes)):
        axes[idx].axis("off")

    plt.suptitle(title, fontsize=12, fontweight="bold", y=1.01)
    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()


def plot_metrics_comparison(eval_dict: dict, output_path: str, title: str = "Model Performance Comparison"):
    if not eval_dict:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    names = list(eval_dict.keys())
    accs = [eval_dict[n]["accuracy"] * 100 for n in names]
    precs = [eval_dict[n]["precision"] * 100 for n in names]
    recs = [eval_dict[n]["recall"] * 100 for n in names]
    f1s = [eval_dict[n]["f1"] * 100 for n in names]

    x = np.arange(len(names))
    w = 0.2
    fig, ax = plt.subplots(figsize=(max(10, len(names) * 1.5), 6))
    ax.bar(x - 1.5 * w, accs, w, label="Accuracy (%)")
    ax.bar(x - 0.5 * w, precs, w, label="Precision (%)")
    ax.bar(x + 0.5 * w, recs, w, label="Recall (%)")
    ax.bar(x + 1.5 * w, f1s, w, label="F1-Score (%)")

    ax.set_ylabel("Score (%)")
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=20, ha="right", fontsize=8)
    ax.set_ylim(max(0, min(accs + f1s) - 10), 102)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(loc="lower right", fontsize=9)
    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()


def plot_latency_vs_accuracy(eval_dict: dict, output_path: str, title: str = "Latency vs. Accuracy"):
    if not eval_dict:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 6))
    for label, res in eval_dict.items():
        x = res["frame_latency_ms"]
        y = res["accuracy"] * 100.0
        ax.scatter(x, y, s=110, zorder=3)
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(6, 4), fontsize=8)

    ax.set_xlabel("Full-Frame Latency (ms)")
    ax.set_ylabel("Test Accuracy (%)")
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()


def plot_du_progression(eval_results: list, output_path: str, title: str = "Best Model Progression Across Assignments (DU01-DU07)"):
    """Vykreslí progresi nejlepší přesnosti a F1-skóre napříč jednotlivými úkoly DU01-DU07."""
    if not eval_results:
        return
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    best_by_du = {}
    for res in eval_results:
        du = res["du"]
        if du not in best_by_du or res["f1"] > best_by_du[du]["f1"]:
            best_by_du[du] = res

    dus = sorted(best_by_du.keys())
    accs = [best_by_du[d]["accuracy"] * 100.0 for d in dus]
    f1s = [best_by_du[d]["f1"] * 100.0 for d in dus]

    x = np.arange(len(dus))
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(x, accs, "o-", linewidth=2.5, markersize=8, label="Best Accuracy (%)")
    ax.plot(x, f1s, "s--", linewidth=2.5, markersize=8, label="Best F1-Score (%)")

    for xi, d, acc, f1 in zip(x, dus, accs, f1s):
        ax.annotate(f"{acc:.1f}%", (xi, acc), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels([f"{d}\n({best_by_du[d]['id'].split('/')[-1]})" for d in dus], fontsize=8)
    ax.set_ylabel("Percentage (%)")
    ax.set_ylim(max(0, min(accs + f1s) - 10), 103)
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend(loc="lower right")
    plt.tight_layout()
    plt.savefig(output_path, dpi=220)
    plt.close()
