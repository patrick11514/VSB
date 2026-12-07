#!/usr/bin/env python3
"""
DU06/train.py - Trénovací pipeline pro Vision Transformer (ViT) na AMD ROCm GPU.

Příklady:
  python DU06/train.py --arch my_vit --img-size 64 --patch-size 8 --epochs 30 --eval-test
  python DU06/train.py --arch timm_vit_tiny --pretrained --img-size 224 --lr 3e-4 --epochs 12 --eval-test
"""

import argparse
import math
import os
import sys
import time
import torch
import torch.nn as nn
import torch.optim as optim
from sklearn.metrics import accuracy_score, f1_score

DU06_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU06_DIR)
for p in (PROJECT_ROOT, DU06_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import PyTorchPatchAdapter
from common.dataset import get_dataloaders, load_test_frames
from common.device import get_device, print_device_info, seed_everything
from common.metrics import evaluate_adapter, log_experiment, plot_training_curves
from common.models_base import UnifiedTorchPackage
from DU06.models import ARCH_REGISTRY, build_model


def main():
    parser = argparse.ArgumentParser(description="DU06 - Vision Transformer (ViT) trénovací pipeline.")
    parser.add_argument("--arch", default="my_vit", choices=list(ARCH_REGISTRY.keys()))
    parser.add_argument("--img-size", type=int, default=64)
    parser.add_argument("--patch-size", type=int, default=8)
    parser.add_argument("--embed-dim", type=int, default=128)
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--num-heads", type=int, default=4)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--warmup-epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=5e-4)
    parser.add_argument("--weight-decay", type=float, default=0.05)
    parser.add_argument("--augment", default="daynight", choices=["none", "basic", "strong", "weather", "daynight"])
    parser.add_argument("--pretrained", action="store_true")
    parser.add_argument("--freeze-backbone", action="store_true")
    parser.add_argument("--export-onnx", action="store_true")
    parser.add_argument("--eval-test", action="store_true")
    parser.add_argument("--tag", default="")
    parser.add_argument("--train-dir", default=None)
    parser.add_argument("--models-dir", default=os.path.join(DU06_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU06_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seed_everything(args.seed)
    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    # Předtrénované modely ViT z timm standardně vyžadují 224x224
    img_size = 224 if args.arch.startswith("timm_") and args.img_size == 64 else args.img_size

    print("=" * 75)
    print(f"DU06 - ViT Training: arch={args.arch} | img_size={img_size} | aug={args.augment}")
    print_device_info(device)
    print("=" * 75)

    train_loader, val_loader, train_ds, val_ds = get_dataloaders(
        train_dir=args.train_dir,
        img_size=(img_size, img_size),
        color_mode="rgb",
        batch_size=args.batch_size,
        val_split=0.20,
        augment=args.augment,
        random_seed=args.seed,
        device=device,
    )

    arch_kwargs = {
        "img_size": img_size,
        "patch_size": args.patch_size,
        "in_channels": 3,
        "num_classes": 2,
        "embed_dim": args.embed_dim,
        "depth": args.depth,
        "num_heads": args.num_heads,
        "dropout": args.dropout,
        "pretrained": args.pretrained,
        "freeze_backbone": args.freeze_backbone,
    }
    model = build_model(args.arch, **arch_kwargs).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"Parameters: {n_params:,} | Train={len(train_ds)}, Val={len(val_ds)}")

    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    optimizer = optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=args.weight_decay)

    # Lineární warmup v prvních epochách + kosinový pokles učícího kroku
    def lr_lambda(epoch):
        if epoch < args.warmup_epochs:
            return float(epoch + 1) / float(max(1, args.warmup_epochs))
        progress = float(epoch - args.warmup_epochs) / float(max(1, args.epochs - args.warmup_epochs))
        return max(0.05, 0.5 * (1.0 + math.cos(math.pi * progress)))

    scheduler = optim.lr_scheduler.LambdaLR(optimizer, lr_lambda=lr_lambda)

    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": [], "val_f1": []}
    best_val_f1 = -1.0
    best_val_loss = float("inf")
    best_state = None
    best_epoch = 0
    t0 = time.time()

    for epoch in range(args.epochs):
        model.train()
        tr_loss, tr_correct, tr_total = 0.0, 0, 0
        for x, y in train_loader:
            x = x.to(device, non_blocking=True)
            y = y.to(device, non_blocking=True)
            optimizer.zero_grad()
            out = model(x)
            loss = criterion(out, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)  # Oříznutí gradientů pro stabilitu Transformeru
            optimizer.step()
            tr_loss += loss.item() * x.size(0)
            tr_correct += (torch.argmax(out, dim=1) == y).sum().item()
            tr_total += y.size(0)
        scheduler.step()

        model.eval()
        va_loss = 0.0
        va_preds, va_targets = [], []
        with torch.no_grad():
            for x, y in val_loader:
                x = x.to(device, non_blocking=True)
                y = y.to(device, non_blocking=True)
                out = model(x)
                loss = criterion(out, y)
                va_loss += loss.item() * x.size(0)
                va_preds.extend(torch.argmax(out, dim=1).cpu().numpy())
                va_targets.extend(y.cpu().numpy())

        tr_l = tr_loss / max(tr_total, 1)
        tr_a = tr_correct / max(tr_total, 1)
        va_l = va_loss / max(len(va_targets), 1)
        va_a = accuracy_score(va_targets, va_preds)
        va_f1 = f1_score(va_targets, va_preds, zero_division=0)

        history["train_loss"].append(tr_l)
        history["train_acc"].append(tr_a)
        history["val_loss"].append(va_l)
        history["val_acc"].append(va_a)
        history["val_f1"].append(va_f1)

        mark = ""
        is_better = (va_f1 > best_val_f1 + 1e-6) or (
            abs(va_f1 - best_val_f1) <= 1e-6 and va_l < best_val_loss
        )
        if is_better:
            best_val_f1 = va_f1
            best_val_loss = va_l
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            best_epoch = epoch + 1
            mark = " [BEST]"

        print(
            f"  Epoch [{epoch + 1:2d}/{args.epochs:2d}] "
            f"TrAcc: {tr_a*100:.2f}% | VaLoss: {va_l:.4f} VaAcc: {va_a*100:.2f}% VaF1: {va_f1:.4f}{mark}"
        )

    train_time = time.time() - t0
    if best_state is not None:
        model.load_state_dict(best_state)

    save_kwargs = dict(arch_kwargs)
    save_kwargs["pretrained"] = False

    run_id = f"{args.arch}_{args.tag}" if args.tag else args.arch
    pt_path = os.path.join(args.models_dir, f"{run_id}.pt")
    pkg = UnifiedTorchPackage(
        name=f"ViT {run_id} ({img_size}x{img_size})",
        model=model,
        du="DU06",
        model_type="vit",
        arch=args.arch,
        arch_module="DU06.models",
        arch_kwargs=save_kwargs,
        img_size=(img_size, img_size),
        color_mode="rgb",
        params={"best_epoch": best_epoch, "epochs": args.epochs, "train_time_sec": round(train_time, 2)},
        device=device,
    )
    pkg.save(pt_path)
    print(f"\nSaved ViT -> '{pt_path}' ({train_time:.1f}s)")

    if args.export_onnx:
        onnx_path = os.path.join(args.models_dir, f"{run_id}.onnx")
        pkg.export_onnx(onnx_path)
        print(f"Exported ONNX -> '{onnx_path}'")

    plot_training_curves({run_id: history}, os.path.join(args.results_dir, f"curves_{run_id}.png"), title=f"DU06 {run_id}")

    test_res = None
    if args.eval_test:
        frames, coords = load_test_frames()
        labeled = [f for f in frames if f["gt_labels"] is not None]
        adapter = PyTorchPatchAdapter(pt_path, device=args.device)
        test_res = evaluate_adapter(adapter, labeled, coords)
        print(
            f"Test Benchmark (1,344 slots): Acc={test_res['accuracy']*100:.2f}% | "
            f"F1={test_res['f1']:.4f} | AUC={test_res['auc']:.4f} | Errors={test_res['errors']}"
        )

    log_experiment({
        "du": "DU06",
        "model_file": f"{run_id}.pt",
        "arch": args.arch,
        "tag": args.tag or args.augment,
        "val_acc": round(max(history["val_acc"]), 4),
        "val_f1": round(best_val_f1, 4),
        "test_acc": round(test_res["accuracy"], 4) if test_res else "",
        "test_f1": round(test_res["f1"], 4) if test_res else "",
        "test_auc": round(test_res["auc"], 4) if test_res else "",
        "frame_ms": round(test_res["frame_latency_ms"], 2) if test_res else "",
    })


if __name__ == "__main__":
    main()
