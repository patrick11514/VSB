#!/usr/bin/env python3
"""
DU07/compare_augmentation.py - Řízený A/B experiment: trénink bez GAN dat vs. s GAN daty (syntetická auta).

Podporuje jak třídně vyváženou GAN sadu (free/ + full/), tak generování čistě nových aut (pouze full/),
včetně vyhodnocení realističnosti vygenerovaných aut pomocí natrénované vlastní CNN z DU03!

Příklady:
  python DU07/compare_augmentation.py \
    --arch my_resvgg_se --img-size 96 --norm gn --augment weather --epochs 20 \
    --pretrained-cnn DU03/models/my_resvgg_se_iter09_resvgg_se.pt --tag full_data

  python DU07/compare_augmentation.py \
    --arch my_resvgg_se --img-size 96 --norm gn --augment weather --epochs 20 \
    --train-fraction 0.20 --tag frac20
"""

import argparse
import glob
import json
import os
import sys
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from sklearn.metrics import accuracy_score, f1_score

DU07_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU07_DIR)
for p in (PROJECT_ROOT, DU07_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import PyTorchPatchAdapter
from common.dataset import get_dataloaders, load_test_frames
from common.device import get_device, print_device_info, seed_everything
from common.metrics import (
    compare_predictions,
    evaluate_adapter,
    log_experiment,
    plot_metrics_comparison,
    write_leaderboard,
)
from common.models_base import UnifiedTorchPackage
from DU03.models import build_model


def load_gan_patches(gan_dir: str, max_per_class: int = None):
    """
    Načte syntetické GAN výřezy z gan_dir.
    Podporuje:
      - gan_dir/free/ (třída 0) a/nebo gan_dir/full/ (třída 1) — funguje i když existuje jen full/!
      - plochou složku gan_dir/*.png (vše bráno jako třída 1 = full / auto).
    """
    images, labels = [], []
    free_dir = os.path.join(gan_dir, "free")
    full_dir = os.path.join(gan_dir, "full")

    def _gather(folder):
        if not os.path.isdir(folder):
            return []
        files = []
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.bmp"):
            files.extend(glob.glob(os.path.join(folder, ext)))
        return sorted(files)

    free_files = _gather(free_dir)
    full_files = _gather(full_dir)

    if not free_files and not full_files:
        # Plochá složka aut
        full_files = _gather(gan_dir)

    if max_per_class is not None:
        free_files = free_files[:max_per_class]
        full_files = full_files[:max_per_class]

    for lbl, flist in ((0, free_files), (1, full_files)):
        for p in flist:
            im = cv2.imread(p)
            if im is not None:
                images.append(im)
                labels.append(lbl)

    if not images:
        raise FileNotFoundError(f"No synthetic GAN images found under '{gan_dir}'. Run DU07/generate.py first.")
    return images, np.array(labels, dtype=np.int64)


def evaluate_gan_cars_with_cnn(cnn_path: str, car_images: list, results_dir: str, device: str = "auto"):
    """
    Otestuje vygenerovaná syntetická auta pomocí naší natrénované vlastní CNN z DU03.
    Měří, jaké procento GAN aut CNN klasifikuje jako skutečné obsazené místo ('full') a s jakou jistotou.
    """
    pkg = UnifiedTorchPackage.load(cnn_path, device=device)
    probs_2d = pkg.predict_proba(car_images, batch_size=64)
    p_full = probs_2d[:, 1]
    preds = np.argmax(probs_2d, axis=1)

    accepted_pct = float(np.mean(preds == 1) * 100.0)
    mean_conf = float(np.mean(p_full))
    median_conf = float(np.median(p_full))
    high_conf_pct = float(np.mean(p_full >= 0.80) * 100.0)

    print("\n" + "=" * 75)
    print(f"DU03 Custom CNN Realism Check on {len(car_images)} GAN-Generated Cars")
    print(f"  Classifier          : {os.path.basename(cnn_path)} ({pkg.name})")
    print(f"  Classified as 'full': {accepted_pct:.2f}% ({int(np.sum(preds == 1))}/{len(car_images)})")
    print(f"  High-conf (>= 0.80) : {high_conf_pct:.2f}%")
    print(f"  Mean P(full)        : {mean_conf:.4f} | Median P(full): {median_conf:.4f}")
    print("=" * 75)

    # Histogram jistoty klasifikátoru na vygenerovaných autech
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.hist(p_full, bins=25, range=(0.0, 1.0), color="#2b6cb0", edgecolor="white", alpha=0.88)
    ax.axvline(0.5, color="red", linestyle="--", linewidth=1.8, label="Decision Threshold (0.50)")
    ax.set_title(
        f"DU03 CNN ({os.path.basename(cnn_path)}) Confidence on {len(car_images)} GAN Cars\n"
        f"Recognized as Car ('full'): {accepted_pct:.1f}% | Mean P(full)={mean_conf:.3f}",
        fontsize=11,
        fontweight="bold",
    )
    ax.set_xlabel("Predicted Probability P(occupied / car)")
    ax.set_ylabel("Number of Generated Images")
    ax.grid(True, linestyle="--", alpha=0.45)
    ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(results_dir, "gan_cars_cnn_confidence.png"), dpi=200)
    plt.close()

    summary = {
        "cnn_model": os.path.basename(cnn_path),
        "cnn_name": pkg.name,
        "num_generated_cars": len(car_images),
        "classified_as_full_count": int(np.sum(preds == 1)),
        "classified_as_full_pct": round(accepted_pct, 2),
        "high_conf_ge_080_pct": round(high_conf_pct, 2),
        "mean_p_full": round(mean_conf, 4),
        "median_p_full": round(median_conf, 4),
    }
    with open(os.path.join(results_dir, "gan_cars_cnn_eval.json"), "w") as f:
        json.dump(summary, f, indent=2)
    return summary


def train_classifier(arch, train_loader, val_loader, device, epochs=15, lr=1e-3, norm="bn", dropout=0.25):
    """Společná trénovací smyčka klasifikátoru pro férové srovnání obou variant."""
    model = build_model(arch=arch, in_channels=3, num_classes=2, dropout=dropout, norm=norm).to(device)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(epochs, 1))

    best_f1 = -1.0
    best_val_loss = float("inf")
    best_state = None
    for epoch in range(1, epochs + 1):
        model.train()
        for x, y in train_loader:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            optimizer.zero_grad()
            loss = criterion(model(x), y)
            loss.backward()
            optimizer.step()
        scheduler.step()

        model.eval()
        vp, vt = [], []
        va_loss = 0.0
        with torch.no_grad():
            for x, y in val_loader:
                x = x.to(device, non_blocking=True)
                y_dev = y.to(device, non_blocking=True)
                out = model(x)
                va_loss += criterion(out, y_dev).item() * x.size(0)
                vp.extend(torch.argmax(out, dim=1).cpu().numpy())
                vt.extend(y.numpy())
        va_loss /= max(len(vt), 1)
        vf1 = f1_score(vt, vp, zero_division=0)
        vacc = accuracy_score(vt, vp)
        is_better = (vf1 > best_f1 + 1e-6) or (abs(vf1 - best_f1) <= 1e-6 and va_loss < best_val_loss)
        if is_better:
            best_f1 = vf1
            best_val_loss = va_loss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        if epoch == 1 or epoch % 5 == 0 or epoch == epochs:
            print(f"    Epoch [{epoch:2d}/{epochs:2d}] Val Loss={va_loss:.4f} Acc={vacc*100:.2f}% F1={vf1:.4f}")

    if best_state is not None:
        model.load_state_dict(best_state)
    return model, best_f1


def main():
    parser = argparse.ArgumentParser(description="DU07 - Řízené A/B srovnání bez GAN vs. s GAN augmentací.")
    parser.add_argument("--arch", default="my_small_cnn")
    parser.add_argument("--norm", default="bn", choices=["bn", "gn", "in", "none"])
    parser.add_argument("--dropout", type=float, default=0.25)
    parser.add_argument("--augment", default="daynight", choices=["none", "basic", "strong", "weather", "daynight"])
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--img-size", type=int, default=64)
    parser.add_argument("--train-fraction", type=float, default=1.0, help="Podíl reálných trénovacích dat (např. 0.20).")
    parser.add_argument("--gan-dir", default=os.path.join(DU07_DIR, "generated_data"))
    parser.add_argument("--max-gan-per-class", type=int, default=None, help="Volitelný limit počtu GAN vzorků na třídu.")
    parser.add_argument("--pretrained-cnn", default=None, help="Cesta k vlastní CNN z DU03 pro kontrolu kvality GAN aut.")
    parser.add_argument("--tag", default="exp")
    parser.add_argument("--train-dir", default=None)
    parser.add_argument("--models-dir", default=os.path.join(DU07_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU07_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    print("=" * 75)
    print(f"DU07 A/B Experiment: arch={args.arch} | norm={args.norm} | aug={args.augment} | frac={args.train_fraction}")
    print_device_info(device)
    print("=" * 75)

    gan_imgs, gan_lbls = load_gan_patches(args.gan_dir, max_per_class=args.max_gan_per_class)
    print(f"Loaded {len(gan_imgs)} synthetic GAN patches (Free={int(np.sum(gan_lbls==0))}, Full/Cars={int(np.sum(gan_lbls==1))}).")

    if args.pretrained_cnn and os.path.isfile(args.pretrained_cnn):
        car_imgs = [im for im, lb in zip(gan_imgs, gan_lbls) if lb == 1]
        if car_imgs:
            evaluate_gan_cars_with_cnn(args.pretrained_cnn, car_imgs, args.results_dir, device=args.device)

    arch_kwargs = {"in_channels": 3, "num_classes": 2, "dropout": args.dropout, "norm": args.norm}

    # A) Baseline (pouze reálná data)
    seed_everything(args.seed)
    tr_base, va_base, ds_tr_base, _ = get_dataloaders(
        train_dir=args.train_dir,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        batch_size=args.batch_size,
        val_split=0.20,
        augment=args.augment,
        random_seed=args.seed,
        device=device,
        train_fraction=args.train_fraction,
    )
    print(f"\n[A] Training Baseline ({len(ds_tr_base)} real patches, NO GAN)...")
    m_base, vf1_base = train_classifier(
        args.arch, tr_base, va_base, device,
        epochs=args.epochs, lr=args.lr, norm=args.norm, dropout=args.dropout,
    )

    base_path = os.path.join(args.models_dir, f"baseline_{args.arch}_{args.tag}.pt")
    UnifiedTorchPackage(
        name=f"DU07 Baseline {args.arch} (frac={args.train_fraction})",
        model=m_base,
        du="DU07",
        model_type="gan_baseline",
        arch=args.arch,
        arch_module="DU03.models",
        arch_kwargs=arch_kwargs,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        device=device,
    ).save(base_path)

    # B) GAN-Augmented (stejný seed a reálný split + syntetická GAN auta vložená jen do trénovací části)
    seed_everything(args.seed)
    tr_gan, va_gan, ds_tr_gan, _ = get_dataloaders(
        train_dir=args.train_dir,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        batch_size=args.batch_size,
        val_split=0.20,
        augment=args.augment,
        random_seed=args.seed,
        device=device,
        extra_train_images=gan_imgs,
        extra_train_labels=gan_lbls,
        train_fraction=args.train_fraction,
    )
    print(f"\n[B] Training GAN-Augmented ({len(ds_tr_gan)} total train patches, +{len(gan_imgs)} GAN cars)...")
    m_gan, vf1_gan = train_classifier(
        args.arch, tr_gan, va_gan, device,
        epochs=args.epochs, lr=args.lr, norm=args.norm, dropout=args.dropout,
    )

    gan_path = os.path.join(args.models_dir, f"gan_aug_{args.arch}_{args.tag}.pt")
    UnifiedTorchPackage(
        name=f"DU07 GAN-Aug {args.arch} (frac={args.train_fraction})",
        model=m_gan,
        du="DU07",
        model_type="gan_aug",
        arch=args.arch,
        arch_module="DU03.models",
        arch_kwargs=arch_kwargs,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        device=device,
    ).save(gan_path)

    # Vyhodnocení obou variant na testovací sadě 1 344 míst
    frames, coords = load_test_frames()
    labeled = [f for f in frames if f["gt_labels"] is not None]
    res_base = evaluate_adapter(PyTorchPatchAdapter(base_path, device=args.device), labeled, coords)
    res_gan = evaluate_adapter(PyTorchPatchAdapter(gan_path, device=args.device), labeled, coords)
    diff = compare_predictions(res_base, res_gan)

    print("\n" + "=" * 75)
    print("DU07 A/B RESULT (1,344 Test Slots)")
    print("=" * 75)
    print(f"  Baseline (No GAN) : Acc={res_base['accuracy']*100:6.2f}% | Prec={res_base['precision']*100:5.2f}% | Rec={res_base['recall']*100:5.2f}% | F1={res_base['f1']:.4f} | AUC={res_base['auc']:.4f} | Err={res_base['errors']}")
    print(f"  GAN-Augmented     : Acc={res_gan['accuracy']*100:6.2f}% | Prec={res_gan['precision']*100:5.2f}% | Rec={res_gan['recall']*100:5.2f}% | F1={res_gan['f1']:.4f} | AUC={res_gan['auc']:.4f} | Err={res_gan['errors']}")
    print(
        f"  Delta (GAN - Base): dAcc={diff['delta_accuracy']*100:+5.2f}% | dF1={diff['delta_f1']:+.4f} | "
        f"+{diff['fixed_slots']} fixed / -{diff['regressed_slots']} regressed"
    )

    records = [
        {
            "variant": "baseline_no_gan",
            "train_samples": len(ds_tr_base),
            "acc": round(res_base["accuracy"], 4),
            "precision": round(res_base["precision"], 4),
            "recall": round(res_base["recall"], 4),
            "f1": round(res_base["f1"], 4),
            "auc": round(res_base["auc"], 4),
            "errors": res_base["errors"],
        },
        {
            "variant": "gan_augmented_cars",
            "train_samples": len(ds_tr_gan),
            "acc": round(res_gan["accuracy"], 4),
            "precision": round(res_gan["precision"], 4),
            "recall": round(res_gan["recall"], 4),
            "f1": round(res_gan["f1"], 4),
            "auc": round(res_gan["auc"], 4),
            "errors": res_gan["errors"],
        },
    ]
    write_leaderboard(
        records,
        csv_path=os.path.join(args.results_dir, f"ab_{args.tag}.csv"),
        md_path=os.path.join(args.results_dir, f"ab_{args.tag}.md"),
        title=f"DU07 GAN Car Augmentation A/B ({args.arch}, {args.tag})",
    )
    plot_metrics_comparison(
        {"Baseline (No GAN)": res_base, "GAN-Augmented (+Cars)": res_gan},
        os.path.join(args.results_dir, f"ab_{args.tag}.png"),
        title=f"DU07 Baseline vs GAN-Augmented Cars ({args.arch}, frac={args.train_fraction})",
    )

    for variant_file, r, vf1 in ((os.path.basename(base_path), res_base, vf1_base), (os.path.basename(gan_path), res_gan, vf1_gan)):
        log_experiment({
            "du": "DU07",
            "model_file": variant_file,
            "arch": args.arch,
            "tag": args.tag,
            "val_f1": round(vf1, 4),
            "test_acc": round(r["accuracy"], 4),
            "test_f1": round(r["f1"], 4),
            "test_auc": round(r["auc"], 4),
            "frame_ms": round(r["frame_latency_ms"], 2),
        })


if __name__ == "__main__":
    main()
