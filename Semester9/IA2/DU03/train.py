#!/usr/bin/env python3
"""
DU03/train.py - Trénovací a experimentální pipeline pro konvoluční sítě (CNN) na AMD ROCm GPU.

Příklady:
  python DU03/train.py --arch my_small_cnn --epochs 15 --tag baseline
  python DU03/train.py --arch my_resnet --augment strong --norm bn --dropout 0.25 --epochs 20 --eval-test
  python DU03/train.py --arch my_inception --loss focal --scheduler cosine --export-onnx --tensorboard
  python DU03/train.py --arch tl_resnet18 --pretrained --img-size 128 --epochs 10 --lr 3e-4 --eval-test
"""

import argparse
import json
import os
import sys
import time
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

DU03_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU03_DIR)
for p in (PROJECT_ROOT, DU03_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.adapters import PyTorchPatchAdapter
from common.dataset import get_dataloaders, load_test_frames
from common.device import get_device, print_device_info, seed_everything
from common.metrics import evaluate_adapter, log_experiment, plot_training_curves
from common.models_base import UnifiedTorchPackage
from DU03.models import ARCH_REGISTRY, build_model


class FocalLoss(nn.Module):
    """Focal Loss: tlumí ztrátu u snadných příkladů a soustředí trénink na těžká parkovací místa."""

    def __init__(self, gamma=2.0, weight=None):
        super().__init__()
        self.gamma = gamma
        self.weight = weight

    def forward(self, logits, targets):
        ce = F.cross_entropy(logits, targets, weight=self.weight, reduction="none")
        pt = torch.exp(-ce)
        return (((1.0 - pt) ** self.gamma) * ce).mean()


def build_criterion(loss_name: str, train_labels: np.ndarray, device: torch.device) -> nn.Module:
    """Sestaví vybranou ztrátovou funkci (CE, váženou CE, Focal Loss nebo Label Smoothing)."""
    key = (loss_name or "ce").lower()
    if key == "weighted_ce":
        counts = np.bincount(train_labels, minlength=2).astype(np.float32)
        weights = counts.sum() / (2.0 * np.maximum(counts, 1.0))
        return nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device=device))
    if key == "focal":
        return FocalLoss(gamma=2.0)
    if key == "label_smooth":
        return nn.CrossEntropyLoss(label_smoothing=0.05)
    return nn.CrossEntropyLoss()


def main():
    parser = argparse.ArgumentParser(description="DU03 - CNN trénovací a ablační pipeline (AMD ROCm).")
    parser.add_argument("--arch", default="my_small_cnn", choices=list(ARCH_REGISTRY.keys()))
    parser.add_argument("--img-size", type=int, default=64, help="Velikost čtvercového vstupu (např. 64, 96, 128).")
    parser.add_argument("--color-mode", default="rgb", choices=["rgb", "gray"])
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--optimizer", default="adamw", choices=["adam", "adamw", "sgd"])
    parser.add_argument("--scheduler", default="cosine", choices=["cosine", "plateau", "none"])
    parser.add_argument("--loss", default="ce", choices=["ce", "weighted_ce", "focal", "label_smooth"])
    parser.add_argument("--dropout", type=float, default=0.25)
    parser.add_argument("--norm", default="bn", choices=["bn", "gn", "in", "none"])
    parser.add_argument("--augment", default="basic", choices=["none", "basic", "strong", "weather", "daynight"])
    parser.add_argument("--mixup", type=float, default=0.0, help="Mixup Beta(alpha, alpha) regularizace (0 = vypnuto).")
    parser.add_argument("--pretrained", action="store_true", help="Použít ImageNet váhy u tl_* architektur.")
    parser.add_argument("--freeze-backbone", action="store_true", help="Zmrazit extraktor příznaků u tl_* modelů.")
    parser.add_argument("--amp", action="store_true", help="Povolit smíšenou přesnost (autocast) na GPU.")
    parser.add_argument("--tensorboard", action="store_true", help="Logovat průběh do runs/DU03/.")
    parser.add_argument("--export-onnx", action="store_true", help="Exportovat i .onnx + .meta.json pro Netron/Explorer.")
    parser.add_argument("--eval-test", action="store_true", help="Ihned vyhodnotit na 1 344 testovacích místech.")
    parser.add_argument("--tag", default="", help="Volitelná přípona názvu výstupního souboru.")
    parser.add_argument("--train-dir", default=None)
    parser.add_argument("--models-dir", default=os.path.join(DU03_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU03_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seed_everything(args.seed)
    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    print("=" * 75)
    print(f"DU03 - CNN Training: arch={args.arch} | size={args.img_size} | aug={args.augment} | norm={args.norm}")
    print_device_info(device)
    print("=" * 75)

    color_mode = "rgb" if args.arch.startswith("tl_") else args.color_mode
    in_channels = 3 if color_mode == "rgb" else 1
    img_size = (args.img_size, args.img_size)

    train_loader, val_loader, train_ds, val_ds = get_dataloaders(
        train_dir=args.train_dir,
        img_size=img_size,
        color_mode=color_mode,
        batch_size=args.batch_size,
        val_split=0.20,
        augment=args.augment,
        random_seed=args.seed,
        device=device,
    )
    print(f"Dataset split: {len(train_ds)} train, {len(val_ds)} val patches.")

    arch_kwargs = {
        "in_channels": in_channels,
        "num_classes": 2,
        "dropout": args.dropout,
        "norm": args.norm,
        "pretrained": args.pretrained,
        "freeze_backbone": args.freeze_backbone,
    }
    model = build_model(args.arch, **arch_kwargs).to(device)

    try:
        from torchinfo import summary
        summary(model, input_size=(1, in_channels, args.img_size, args.img_size), device=device, verbose=1)
    except Exception:
        n_params = sum(p.numel() for p in model.parameters())
        print(f"Model parameters: {n_params:,}")

    criterion = build_criterion(args.loss, train_ds.labels, device)
    trainable = [p for p in model.parameters() if p.requires_grad]
    if args.optimizer == "sgd":
        optimizer = optim.SGD(trainable, lr=args.lr, momentum=0.9, weight_decay=args.weight_decay)
    elif args.optimizer == "adam":
        optimizer = optim.Adam(trainable, lr=args.lr, weight_decay=args.weight_decay)
    else:
        optimizer = optim.AdamW(trainable, lr=args.lr, weight_decay=args.weight_decay)

    if args.scheduler == "cosine":
        scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1))
    elif args.scheduler == "plateau":
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=2)
    else:
        scheduler = None

    writer = None
    run_id = f"{args.arch}_{args.tag}" if args.tag else args.arch
    if args.tensorboard:
        from torch.utils.tensorboard import SummaryWriter
        tb_dir = os.path.join(PROJECT_ROOT, "runs", "DU03", run_id)
        writer = SummaryWriter(log_dir=tb_dir)
        print(f"TensorBoard logging -> '{tb_dir}'")

    use_amp = bool(args.amp and device.type == "cuda")
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp) if device.type == "cuda" else None

    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": [], "val_f1": [], "lr": []}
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

            use_mixup = args.mixup > 0.0 and x.size(0) > 1
            if use_mixup:
                lam = float(np.random.beta(args.mixup, args.mixup))
                perm = torch.randperm(x.size(0), device=device)
                x_in = lam * x + (1.0 - lam) * x[perm]
                y_b = y[perm]
            else:
                x_in = x

            if use_amp and scaler is not None:
                with torch.amp.autocast("cuda"):
                    out = model(x_in)
                    loss = (lam * criterion(out, y) + (1.0 - lam) * criterion(out, y_b)) if use_mixup else criterion(out, y)
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
            else:
                out = model(x_in)
                loss = (lam * criterion(out, y) + (1.0 - lam) * criterion(out, y_b)) if use_mixup else criterion(out, y)
                loss.backward()
                optimizer.step()

            tr_loss += loss.item() * x.size(0)
            tr_correct += (torch.argmax(out, dim=1) == y).sum().item()
            tr_total += y.size(0)

        epoch_tr_loss = tr_loss / max(tr_total, 1)
        epoch_tr_acc = tr_correct / max(tr_total, 1)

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

        epoch_va_loss = va_loss / max(len(va_targets), 1)
        va_acc = accuracy_score(va_targets, va_preds)
        va_f1 = f1_score(va_targets, va_preds, zero_division=0)
        cur_lr = float(optimizer.param_groups[0]["lr"])

        if isinstance(scheduler, optim.lr_scheduler.ReduceLROnPlateau):
            scheduler.step(va_f1)
        elif scheduler is not None:
            scheduler.step()

        history["train_loss"].append(epoch_tr_loss)
        history["train_acc"].append(epoch_tr_acc)
        history["val_loss"].append(epoch_va_loss)
        history["val_acc"].append(va_acc)
        history["val_f1"].append(va_f1)
        history["lr"].append(cur_lr)

        if writer is not None:
            writer.add_scalar("Loss/train", epoch_tr_loss, epoch + 1)
            writer.add_scalar("Loss/val", epoch_va_loss, epoch + 1)
            writer.add_scalar("Acc/train", epoch_tr_acc, epoch + 1)
            writer.add_scalar("Acc/val", va_acc, epoch + 1)
            writer.add_scalar("F1/val", va_f1, epoch + 1)
            writer.add_scalar("LR", cur_lr, epoch + 1)

        mark = ""
        is_better = (va_f1 > best_val_f1 + 1e-6) or (
            abs(va_f1 - best_val_f1) <= 1e-6 and epoch_va_loss < best_val_loss
        )
        if is_better:
            best_val_f1 = va_f1
            best_val_loss = epoch_va_loss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            best_epoch = epoch + 1
            mark = " [BEST]"

        print(
            f"  Epoch [{epoch + 1:2d}/{args.epochs:2d}] LR={cur_lr:.2e} "
            f"TrLoss: {epoch_tr_loss:.4f} TrAcc: {epoch_tr_acc*100:.2f}% | "
            f"VaLoss: {epoch_va_loss:.4f} VaAcc: {va_acc*100:.2f}% VaF1: {va_f1:.4f}{mark}"
        )

    train_time = time.time() - t0
    if writer is not None:
        writer.close()

    if best_state is not None:
        model.load_state_dict(best_state)

    model.eval()
    va_preds, va_targets = [], []
    with torch.no_grad():
        for x, y in val_loader:
            out = model(x.to(device, non_blocking=True))
            va_preds.extend(torch.argmax(out, dim=1).cpu().numpy())
            va_targets.extend(y.numpy())

    val_acc = float(accuracy_score(va_targets, va_preds))
    val_f1 = float(f1_score(va_targets, va_preds, zero_division=0))

    # Při následném načítání checkpointu nechceme znovu stahovat ImageNet váhy
    save_arch_kwargs = dict(arch_kwargs)
    save_arch_kwargs["pretrained"] = False

    pt_filename = f"{run_id}.pt"
    pt_path = os.path.join(args.models_dir, pt_filename)
    pkg = UnifiedTorchPackage(
        name=f"CNN {run_id} ({args.img_size}x{args.img_size})",
        model=model,
        du="DU03",
        model_type="cnn",
        arch=args.arch,
        arch_module="DU03.models",
        arch_kwargs=save_arch_kwargs,
        img_size=img_size,
        color_mode=color_mode,
        params={
            "epochs": args.epochs,
            "best_epoch": best_epoch,
            "lr": args.lr,
            "augment": args.augment,
            "loss": args.loss,
            "norm": args.norm,
            "dropout": args.dropout,
            "train_time_sec": round(train_time, 2),
        },
        device=device,
    )
    pkg.save(pt_path)
    print(f"\nSaved checkpoint -> '{pt_path}' (Val Acc={val_acc*100:.2f}%, F1={val_f1:.4f}, time={train_time:.1f}s)")

    if args.export_onnx:
        onnx_path = os.path.join(args.models_dir, f"{run_id}.onnx")
        pkg.export_onnx(onnx_path)
        print(f"Exported ONNX -> '{onnx_path}' (open in Netron or parking_explorer.py)")

    plot_training_curves(
        {run_id: history},
        os.path.join(args.results_dir, f"curves_{run_id}.png"),
        title=f"DU03 {run_id}",
    )

    test_res = None
    if args.eval_test:
        frames, coords = load_test_frames()
        labeled = [f for f in frames if f["gt_labels"] is not None]
        adapter = PyTorchPatchAdapter(pt_path, device=args.device)
        test_res = evaluate_adapter(adapter, labeled, coords)
        print(
            f"Test Benchmark (1,344 slots): Acc={test_res['accuracy']*100:.2f}% | "
            f"F1={test_res['f1']:.4f} | AUC={test_res['auc']:.4f} | "
            f"Errors={test_res['errors']} | {test_res['frame_latency_ms']:.1f} ms/frame"
        )

    n_params = int(sum(p.numel() for p in model.parameters()))
    runs_json_dir = os.path.join(args.results_dir, "runs")
    os.makedirs(runs_json_dir, exist_ok=True)
    run_summary = {
        "run_id": run_id,
        "model_file": pt_filename,
        "arch": args.arch,
        "params": n_params,
        "config": {
            "img_size": args.img_size,
            "color_mode": color_mode,
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "lr": args.lr,
            "weight_decay": args.weight_decay,
            "optimizer": args.optimizer,
            "scheduler": args.scheduler,
            "loss": args.loss,
            "dropout": args.dropout,
            "norm": args.norm,
            "augment": args.augment,
            "mixup": args.mixup,
            "pretrained": args.pretrained,
            "freeze_backbone": args.freeze_backbone,
            "seed": args.seed,
        },
        "best_epoch": best_epoch,
        "train_time_sec": round(train_time, 2),
        "final_train_acc": round(float(history["train_acc"][best_epoch - 1]), 4) if best_epoch > 0 else 0.0,
        "final_train_loss": round(float(history["train_loss"][best_epoch - 1]), 4) if best_epoch > 0 else 0.0,
        "val_acc": round(val_acc, 4),
        "val_f1": round(val_f1, 4),
        "val_loss": round(float(history["val_loss"][best_epoch - 1]), 4) if best_epoch > 0 else 0.0,
        "history": {k: [round(float(v), 5) for v in vals] for k, vals in history.items()},
        "test": {
            "accuracy": round(float(test_res["accuracy"]), 4),
            "precision": round(float(test_res["precision"]), 4),
            "recall": round(float(test_res["recall"]), 4),
            "f1": round(float(test_res["f1"]), 4),
            "auc": round(float(test_res["auc"]), 4),
            "tp": int(test_res["tp"]),
            "fp": int(test_res["fp"]),
            "tn": int(test_res["tn"]),
            "fn": int(test_res["fn"]),
            "errors": int(test_res["errors"]),
            "frame_latency_ms": round(float(test_res["frame_latency_ms"]), 2),
            "fps": round(float(test_res["fps"]), 1),
        } if test_res else None,
    }
    with open(os.path.join(runs_json_dir, f"{run_id}.json"), "w") as f:
        json.dump(run_summary, f, indent=2)

    log_experiment({
        "du": "DU03",
        "model_file": pt_filename,
        "arch": args.arch,
        "tag": args.tag or f"{args.augment}_{args.loss}_{args.norm}",
        "val_acc": round(val_acc, 4),
        "val_f1": round(val_f1, 4),
        "test_acc": round(test_res["accuracy"], 4) if test_res else "",
        "test_f1": round(test_res["f1"], 4) if test_res else "",
        "test_auc": round(test_res["auc"], 4) if test_res else "",
        "frame_ms": round(test_res["frame_latency_ms"], 2) if test_res else "",
        "notes": f"lr={args.lr},ep={args.epochs},sz={args.img_size},aug={args.augment},norm={args.norm},loss={args.loss}",
    })


if __name__ == "__main__":
    main()
