#!/usr/bin/env python3
"""
DU07/compare_augmentation.py - Řízený A/B experiment: trénink bez GAN dat vs. s GAN daty.

Trénuje identické klasifikátory na naprosto stejném stratifikovaném rozdělení (bez úniku GAN dat do validace/testu):
  A) Baseline: pouze reálná trénovací data (volitelně zmenšená přes --train-fraction)
  B) GAN-Augmented: stejná reálná data + syntetické výřezy z DU07/generated_data/

Uloží oba modely do DU07/models/, vyhodnotí je na 1 344 testovacích místech
a vypíše přesné delty i počet opravených/zhoršených míst.

Příklad:
  python DU07/compare_augmentation.py --arch my_small_cnn --epochs 15 --train-fraction 0.25 --tag frac25
"""

import argparse
import os
import sys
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
from common.dataset import get_dataloaders, load_test_frames, load_train_data
from common.device import get_device, print_device_info, seed_everything
from common.metrics import compare_predictions, evaluate_adapter, log_experiment, plot_metrics_comparison, write_leaderboard
from common.models_base import UnifiedTorchPackage
from DU03.models import build_model


def train_classifier(arch, train_loader, val_loader, device, epochs=15, lr=1e-3, img_size=64):
    """Společná trénovací smyčka klasifikátoru pro férové srovnání obou variant."""
    model = build_model(arch=arch, in_channels=3, num_classes=2, dropout=0.25, norm="bn").to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(epochs, 1))

    best_f1 = -1.0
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
        with torch.no_grad():
            for x, y in val_loader:
                out = model(x.to(device, non_blocking=True))
                vp.extend(torch.argmax(out, dim=1).cpu().numpy())
                vt.extend(y.numpy())
        vf1 = f1_score(vt, vp, zero_division=0)
        vacc = accuracy_score(vt, vp)
        if vf1 > best_f1:
            best_f1 = vf1
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        if epoch == 1 or epoch % 5 == 0 or epoch == epochs:
            print(f"    Epoch [{epoch:2d}/{epochs:2d}] Val Acc={vacc*100:.2f}% F1={vf1:.4f}")

    if best_state is not None:
        model.load_state_dict(best_state)
    return model, best_f1


def main():
    parser = argparse.ArgumentParser(description="DU07 - Řízené A/B srovnání bez GAN vs. s GAN augmentací.")
    parser.add_argument("--arch", default="my_small_cnn")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--img-size", type=int, default=64)
    parser.add_argument("--train-fraction", type=float, default=1.0, help="Podíl reálných trénovacích dat (např. 0.25 pro nízkodatový režim).")
    parser.add_argument("--gan-dir", default=os.path.join(DU07_DIR, "generated_data"))
    parser.add_argument("--max-gan-per-class", type=int, default=None, help="Volitelný limit počtu GAN vzorků na třídu.")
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
    print(f"DU07 A/B Experiment: arch={args.arch} | train_fraction={args.train_fraction}")
    print_device_info(device)
    print("=" * 75)

    # Načtení vygenerovaných GAN obrázků
    gan_imgs, gan_lbls, _ = load_train_data(args.gan_dir, target_size=None)
    if args.max_gan_per_class is not None:
        keep_imgs, keep_lbls = [], []
        counts = {0: 0, 1: 0}
        for im, lb in zip(gan_imgs, gan_lbls):
            if counts[int(lb)] < args.max_gan_per_class:
                keep_imgs.append(im)
                keep_lbls.append(int(lb))
                counts[int(lb)] += 1
        gan_imgs = keep_imgs
        gan_lbls = np.array(keep_lbls, dtype=np.int64)
    print(f"Loaded {len(gan_imgs)} synthetic GAN patches (Free={np.sum(gan_lbls==0)}, Full={np.sum(gan_lbls==1)}).")

    # A) Baseline (pouze reálná data)
    seed_everything(args.seed)
    tr_base, va_base, ds_tr_base, _ = get_dataloaders(
        train_dir=args.train_dir,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        batch_size=args.batch_size,
        val_split=0.20,
        augment="basic",
        random_seed=args.seed,
        device=device,
        train_fraction=args.train_fraction,
    )
    print(f"\n[A] Training Baseline ({len(ds_tr_base)} real patches, NO GAN)...")
    m_base, vf1_base = train_classifier(args.arch, tr_base, va_base, device, epochs=args.epochs, lr=args.lr, img_size=args.img_size)

    base_path = os.path.join(args.models_dir, f"baseline_{args.arch}_{args.tag}.pt")
    UnifiedTorchPackage(
        name=f"DU07 Baseline {args.arch} (frac={args.train_fraction})",
        model=m_base,
        du="DU07",
        model_type="gan_baseline",
        arch=args.arch,
        arch_module="DU03.models",
        arch_kwargs={"in_channels": 3, "num_classes": 2, "dropout": 0.25, "norm": "bn"},
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        device=device,
    ).save(base_path)

    # B) GAN-Augmented (stejný seed a reálný split + GAN vzorky vložené jen do trénovací části)
    seed_everything(args.seed)
    tr_gan, va_gan, ds_tr_gan, _ = get_dataloaders(
        train_dir=args.train_dir,
        img_size=(args.img_size, args.img_size),
        color_mode="rgb",
        batch_size=args.batch_size,
        val_split=0.20,
        augment="basic",
        random_seed=args.seed,
        device=device,
        extra_train_images=gan_imgs,
        extra_train_labels=gan_lbls,
        train_fraction=args.train_fraction,
    )
    print(f"\n[B] Training GAN-Augmented ({len(ds_tr_gan)} total train patches)...")
    m_gan, vf1_gan = train_classifier(args.arch, tr_gan, va_gan, device, epochs=args.epochs, lr=args.lr, img_size=args.img_size)

    gan_path = os.path.join(args.models_dir, f"gan_aug_{args.arch}_{args.tag}.pt")
    UnifiedTorchPackage(
        name=f"DU07 GAN-Aug {args.arch} (frac={args.train_fraction})",
        model=m_gan,
        du="DU07",
        model_type="gan_aug",
        arch=args.arch,
        arch_module="DU03.models",
        arch_kwargs={"in_channels": 3, "num_classes": 2, "dropout": 0.25, "norm": "bn"},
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
    print(f"  Baseline (No GAN) : Acc={res_base['accuracy']*100:6.2f}% | F1={res_base['f1']:.4f} | AUC={res_base['auc']:.4f} | Err={res_base['errors']}")
    print(f"  GAN-Augmented     : Acc={res_gan['accuracy']*100:6.2f}% | F1={res_gan['f1']:.4f} | AUC={res_gan['auc']:.4f} | Err={res_gan['errors']}")
    print(
        f"  Delta (GAN - Base): dAcc={diff['delta_accuracy']*100:+5.2f}% | dF1={diff['delta_f1']:+.4f} | "
        f"+{diff['fixed_slots']} fixed / -{diff['regressed_slots']} regressed"
    )

    records = [
        {"variant": "baseline_no_gan", "acc": round(res_base["accuracy"], 4), "f1": round(res_base["f1"], 4), "auc": round(res_base["auc"], 4), "errors": res_base["errors"]},
        {"variant": "gan_augmented", "acc": round(res_gan["accuracy"], 4), "f1": round(res_gan["f1"], 4), "auc": round(res_gan["auc"], 4), "errors": res_gan["errors"]},
    ]
    write_leaderboard(
        records,
        csv_path=os.path.join(args.results_dir, f"ab_{args.tag}.csv"),
        md_path=os.path.join(args.results_dir, f"ab_{args.tag}.md"),
        title=f"DU07 GAN Augmentation A/B ({args.tag})",
    )
    plot_metrics_comparison(
        {"Baseline (No GAN)": res_base, "GAN-Augmented": res_gan},
        os.path.join(args.results_dir, f"ab_{args.tag}.png"),
        title=f"DU07 Baseline vs GAN-Augmented ({args.arch}, frac={args.train_fraction})",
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
