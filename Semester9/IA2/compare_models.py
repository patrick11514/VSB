#!/usr/bin/env python3
"""
compare_models.py - Jednotný benchmark napříč DU01-DU07 a sledování posunů mezi iteracemi.

Příklady:
  # Vyhodnotit všechny nalezené modely napříč DU01-DU07
  python compare_models.py --all

  # Vyhodnotit všechny iterace uvnitř jednoho úkolu
  python compare_models.py --du DU03

  # Porovnat konkrétní modely (vypíše přesné delty i počet opravených/zhoršených míst vůči baseline)
  python compare_models.py --model DU01/models/rf_lbp_n100.joblib --model DU03/models/my_resnet.pt

  # Zobrazit historii všech experimentů
  python compare_models.py --history
"""

import argparse
import csv
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from common.dataset import load_test_frames
from common.metrics import (
    compare_predictions,
    evaluate_adapter,
    plot_confusion_matrices,
    plot_du_progression,
    plot_latency_vs_accuracy,
    plot_metrics_comparison,
    plot_roc_curves,
    write_leaderboard,
)
from common.registry import ModelRegistry


def print_history(log_path: str, limit: int = 30):
    """Vypíše poslední zaznamenané experimenty ze souboru experiments/history.csv."""
    if not os.path.isfile(log_path):
        print(f"No experiment history found yet at '{log_path}'.")
        return
    with open(log_path, "r") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("Experiment history is empty.")
        return

    print(f"\nRecent Experiment Runs (last {min(limit, len(rows))} of {len(rows)}):")
    print("-" * 115)
    print(f"{'Timestamp':19s} | {'DU':4s} | {'Model File':26s} | {'Arch':14s} | {'ValAcc':7s} | {'TestAcc':7s} | {'TestF1':7s} | {'ms/fr':6s} | {'Tag'}")
    print("-" * 115)
    for r in rows[-limit:]:
        print(
            f"{r.get('timestamp','')[:19]:19s} | {r.get('du',''):4s} | {r.get('model_file','')[:26]:26s} | "
            f"{r.get('arch','')[:14]:14s} | {str(r.get('val_acc',''))[:7]:7s} | {str(r.get('test_acc',''))[:7]:7s} | "
            f"{str(r.get('test_f1',''))[:7]:7s} | {str(r.get('frame_ms',''))[:6]:6s} | {r.get('tag','')}"
        )


def main():
    parser = argparse.ArgumentParser(description="Benchmark modelů napříč DU01-DU07 a srovnání delt.")
    parser.add_argument("--model", action="append", default=[], help="Opakovatelná cesta k modelu nebo složce.")
    parser.add_argument("--du", action="append", default=[], help="Filtrovat modely podle DU (např. DU03).")
    parser.add_argument("--all", action="store_true", help="Vyhodnotit všechny nalezené modely napříč DU01-DU07.")
    parser.add_argument("--baseline", default=None, help="Explicitní cesta k baseline modelu pro výpočet delt.")
    parser.add_argument("--history", action="store_true", help="Vypsat experiments/history.csv a ukončit.")
    parser.add_argument("--test-dir", default=None, help="Cesta ke složce test_images.")
    parser.add_argument("--coords", default=None, help="Cesta k parking_map_python.txt.")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"], help="Výpočetní zařízení.")
    parser.add_argument("--output-dir", default="results/comparison", help="Výstupní složka pro CSV/MD/grafy.")
    args = parser.parse_args()

    if args.history:
        print_history(os.path.join(PROJECT_ROOT, "experiments", "history.csv"))
        return

    frames, coords = load_test_frames(test_dir=args.test_dir, coords_path=args.coords)
    labeled_frames = [f for f in frames if f["gt_labels"] is not None]
    if not labeled_frames:
        print("ERROR: No labeled test frames (.jpg + .txt) found.")
        sys.exit(1)

    registry = ModelRegistry(max_cached=4)
    inputs = list(args.model) if args.model else None
    dus = list(args.du) if args.du else None
    if args.all:
        inputs = None

    entries = registry.discover(inputs=inputs, dus=dus)
    if not entries:
        print("ERROR: No models discovered matching your criteria.")
        sys.exit(1)

    print(f"Benchmarking {len(entries)} model(s) on {len(labeled_frames)} frames ({len(labeled_frames) * len(coords)} slots)...\n")

    eval_results = []
    eval_by_id = {}
    for entry in entries:
        try:
            adapter = registry.load(entry, device=args.device)
            res = evaluate_adapter(adapter, labeled_frames, coords)
            eval_results.append(res)
            eval_by_id[res["id"]] = res
            print(
                f"  {res['id']:36s} | Acc: {res['accuracy']*100:6.2f}% | "
                f"F1: {res['f1']:.4f} | AUC: {res['auc']:.4f} | "
                f"Err: {res['errors']:3d} | {res['frame_latency_ms']:6.1f} ms/frame"
            )
            adapter.release()
        except Exception as exc:
            print(f"  [skip] {entry.id}: {exc}")

    if not eval_results:
        print("ERROR: All model evaluations failed.")
        sys.exit(1)

    # Výběr baseline modelu pro výpočet rozdílů
    baseline_res = None
    if args.baseline:
        base_adapter = registry.load(args.baseline, device=args.device)
        baseline_res = eval_by_id.get(base_adapter.id) or evaluate_adapter(base_adapter, labeled_frames, coords)
    elif len(eval_results) >= 2:
        baseline_res = eval_results[0]

    sorted_results = sorted(eval_results, key=lambda r: (r["f1"], r["accuracy"]), reverse=True)

    records = []
    for rank, r in enumerate(sorted_results, 1):
        rec = {
            "rank": rank,
            "id": r["id"],
            "du": r["du"],
            "type": r["model_type"],
            "accuracy": round(r["accuracy"], 4),
            "precision": round(r["precision"], 4),
            "recall": round(r["recall"], 4),
            "f1": round(r["f1"], 4),
            "auc": round(r["auc"], 4),
            "errors": r["errors"],
            "frame_ms": round(r["frame_latency_ms"], 2),
            "fps": round(r["fps"], 1),
        }
        if baseline_res is not None:
            diff = compare_predictions(baseline_res, r)
            rec["delta_acc"] = round(diff["delta_accuracy"], 4)
            rec["delta_f1"] = round(diff["delta_f1"], 4)
            rec["fixed"] = diff["fixed_slots"]
            rec["regressed"] = diff["regressed_slots"]
        records.append(rec)

    out_dir = os.path.join(PROJECT_ROOT, args.output_dir) if not os.path.isabs(args.output_dir) else args.output_dir
    os.makedirs(out_dir, exist_ok=True)
    write_leaderboard(
        records,
        csv_path=os.path.join(out_dir, "leaderboard.csv"),
        md_path=os.path.join(out_dir, "leaderboard.md"),
        title="IA2 Cross-DU Benchmark Leaderboard",
    )

    # Grafy nejlepších modelů a celkové progrese napříč úkoly
    top_dict = {r["id"]: r for r in sorted_results[:8]}
    plot_roc_curves(top_dict, os.path.join(out_dir, "roc_curves.png"), title="Cross-DU ROC Curves (Top Models)")
    plot_confusion_matrices(top_dict, os.path.join(out_dir, "confusion_matrices.png"))
    plot_metrics_comparison(top_dict, os.path.join(out_dir, "metrics_comparison.png"))
    plot_latency_vs_accuracy(top_dict, os.path.join(out_dir, "latency_vs_accuracy.png"))
    plot_du_progression(sorted_results, os.path.join(out_dir, "du_progression.png"))

    print("\n" + "=" * 105)
    if baseline_res:
        print(f"LEADERBOARD (Deltas vs Baseline: {baseline_res['id']})")
    else:
        print("LEADERBOARD")
    print("=" * 105)
    for rec in records:
        delta_str = ""
        if baseline_res is not None:
            delta_str = f" | dAcc:{rec['delta_acc']*100:+5.2f}% | +{rec['fixed']}/-{rec['regressed']} slots"
        print(
            f"#{rec['rank']:2d} {rec['id']:34s} | Acc:{rec['accuracy']*100:6.2f}% | "
            f"F1:{rec['f1']:.4f} | AUC:{rec['auc']:.4f} | {rec['frame_ms']:6.1f}ms{delta_str}"
        )
    print("=" * 105)
    print(f"Saved leaderboard & charts to '{out_dir}/'.")


if __name__ == "__main__":
    main()
