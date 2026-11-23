#!/usr/bin/env python3
"""
DU04/build_hybrid.py - Spojení detektoru/segmentace a klasifikátoru výřezů do hybridního modelu.

Příklad:
  python DU04/build_hybrid.py \
    --detector DU04/models/det_yolo11n_ios.json \
    --classifier DU03/models/my_resnet_aug_strong.pt \
    --strategy weighted --alpha 0.5 --eval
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
from common.metrics import compare_predictions, evaluate_adapter, log_experiment


def main():
    parser = argparse.ArgumentParser(description="DU04 - Sestavení a vyhodnocení hybridního modelu (Detektor + Klasifikátor).")
    parser.add_argument("--detector", required=True, help="Cesta k .json nebo .pt detektoru/segmentace.")
    parser.add_argument("--classifier", required=True, help="Cesta ke klasifikátoru výřezů (.joblib/.pt/.onnx).")
    parser.add_argument("--strategy", default="weighted", choices=["weighted", "gated", "max"])
    parser.add_argument("--alpha", type=float, default=0.5, help="Váha detektoru při fúzi weighted/gated.")
    parser.add_argument("--gate-low", type=float, default=0.25)
    parser.add_argument("--gate-high", type=float, default=0.75)
    parser.add_argument("--tag", default="", help="Volitelná přípona výstupního názvu.")
    parser.add_argument("--models-dir", default=os.path.join(DU04_DIR, "models"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--eval", action="store_true", help="Porovnat hybrid vůči oběma složkám.")
    args = parser.parse_args()

    os.makedirs(args.models_dir, exist_ok=True)
    det_rel = os.path.relpath(os.path.abspath(args.detector), PROJECT_ROOT)
    cls_rel = os.path.relpath(os.path.abspath(args.classifier), PROJECT_ROOT)

    det_stem = os.path.splitext(os.path.basename(args.detector))[0]
    cls_stem = os.path.splitext(os.path.basename(args.classifier))[0]
    fname = f"hybrid_{det_stem}_{cls_stem}_{args.strategy}"
    if args.tag:
        fname = f"{fname}_{args.tag}"
    spec_path = os.path.join(args.models_dir, f"{fname}.json")

    spec = {
        "adapter": "hybrid",
        "du": "DU04",
        "name": f"Hybrid ({det_stem} + {cls_stem}, {args.strategy} a={args.alpha})",
        "detector": det_rel,
        "classifier": cls_rel,
        "strategy": args.strategy,
        "alpha": args.alpha,
        "gate_low": args.gate_low,
        "gate_high": args.gate_high,
    }
    with open(spec_path, "w") as f:
        json.dump(spec, f, indent=2)
    print(f"Saved Hybrid model spec -> '{spec_path}'")

    if args.eval:
        frames, coords = load_test_frames()
        labeled = [f for f in frames if f["gt_labels"] is not None]

        det_ad = load_adapter(args.detector, device=args.device)
        cls_ad = load_adapter(args.classifier, device=args.device)
        hyb_ad = load_adapter(spec_path, device=args.device)

        res_det = evaluate_adapter(det_ad, labeled, coords)
        res_cls = evaluate_adapter(cls_ad, labeled, coords)
        res_hyb = evaluate_adapter(hyb_ad, labeled, coords)

        diff_vs_det = compare_predictions(res_det, res_hyb)
        diff_vs_cls = compare_predictions(res_cls, res_hyb)

        print("\nHead-to-Head Evaluation:")
        for label, r in (("Detector", res_det), ("Classifier", res_cls), ("Hybrid", res_hyb)):
            print(f"  {label:12s} | Acc={r['accuracy']*100:6.2f}% | F1={r['f1']:.4f} | AUC={r['auc']:.4f} | Err={r['errors']}")
        print(f"  Hybrid vs Detector  : +{diff_vs_det['fixed_slots']} fixed / -{diff_vs_det['regressed_slots']} regressed")
        print(f"  Hybrid vs Classifier: +{diff_vs_cls['fixed_slots']} fixed / -{diff_vs_cls['regressed_slots']} regressed")

        log_experiment({
            "du": "DU04",
            "model_file": os.path.basename(spec_path),
            "arch": f"hybrid_{args.strategy}",
            "tag": args.tag or f"a={args.alpha}",
            "test_acc": round(res_hyb["accuracy"], 4),
            "test_f1": round(res_hyb["f1"], 4),
            "test_auc": round(res_hyb["auc"], 4),
            "frame_ms": round(res_hyb["frame_latency_ms"], 2),
        })


if __name__ == "__main__":
    main()
