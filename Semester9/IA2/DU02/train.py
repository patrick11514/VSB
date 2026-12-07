#!/usr/bin/env python3
"""
DU02/train.py - Trénovací pipeline PyTorch neuronových sítí (MLP) na AMD ROCm GPU.

Použití:
  python DU02/train.py
  python DU02/train.py --only-model c03_model0_lbp --epochs 15
  python DU02/train.py --only-model mlp_medium_rgb_aug --augment strong --dropout 0.3 --tag strongaug
"""

import argparse
import os
import sys
import time
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

DU02_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU02_DIR)
for p in (PROJECT_ROOT, DU02_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.dataset import get_dataloaders, load_train_data
from common.device import get_device, print_device_info, seed_everything
from common.features import CombinedFeatureExtractor, EdgeExtractor, HaarExtractor, HOGExtractor, LBPExtractor
from common.metrics import log_experiment, plot_training_curves, write_leaderboard
from common.models_base import UnifiedTorchPackage
from DU02.src.models import build_model


def train_single_model(config, train_loader, val_loader, device, epochs=12, learning_rate=0.001):
    """Spustí trénovací smyčku jedné MLP konfigurace a vrátí model s nejlepší validační F1."""
    name = config["name"]
    arch = config["arch"]
    in_features = config["in_features"]
    model_kwargs = config.get("model_kwargs", {})
    opt_type = config.get("optimizer", "adam").lower()

    model = build_model(arch=arch, in_features=in_features, num_classes=2, **model_kwargs).to(device)
    criterion = nn.CrossEntropyLoss()

    if opt_type == "sgd":
        optimizer = optim.SGD(model.parameters(), lr=learning_rate, momentum=0.9, weight_decay=1e-4)
    elif opt_type == "adamw":
        optimizer = optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)
    else:
        optimizer = optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-4)

    # Snížení učícího kroku na polovinu, pokud se validační F1 nezlepší 2 epochy po sobě
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=2)

    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": [], "val_f1": []}
    best_val_f1 = -1.0
    best_state_dict = None
    best_epoch = 0

    print(f"\n--- Training {name} ({arch}) on {device} ---")
    t0 = time.time()

    for epoch in range(epochs):
        model.train()
        running_loss = 0.0
        train_correct = 0
        train_total = 0
        for inputs, labels in train_loader:
            inputs = inputs.to(device, non_blocking=True)
            labels = labels.to(device, non_blocking=True)
            optimizer.zero_grad()
            outputs = model(inputs)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item() * inputs.size(0)
            train_correct += (torch.argmax(outputs, dim=1) == labels).sum().item()
            train_total += labels.size(0)

        epoch_train_loss = running_loss / max(train_total, 1)
        epoch_train_acc = train_correct / max(train_total, 1)

        model.eval()
        val_loss = 0.0
        val_preds, val_targets = [], []
        with torch.no_grad():
            for inputs, labels in val_loader:
                inputs = inputs.to(device, non_blocking=True)
                labels = labels.to(device, non_blocking=True)
                outputs = model(inputs)
                loss = criterion(outputs, labels)
                val_loss += loss.item() * inputs.size(0)
                val_preds.extend(torch.argmax(outputs, dim=1).cpu().numpy())
                val_targets.extend(labels.cpu().numpy())

        epoch_val_loss = val_loss / max(len(val_targets), 1)
        val_acc = accuracy_score(val_targets, val_preds)
        val_f1 = f1_score(val_targets, val_preds, zero_division=0)
        scheduler.step(val_f1)

        history["train_loss"].append(epoch_train_loss)
        history["train_acc"].append(epoch_train_acc)
        history["val_loss"].append(epoch_val_loss)
        history["val_acc"].append(val_acc)
        history["val_f1"].append(val_f1)

        mark = ""
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_state_dict = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            best_epoch = epoch + 1
            mark = " [BEST]"

        print(
            f"  Epoch [{epoch + 1:2d}/{epochs:2d}] "
            f"Train Loss: {epoch_train_loss:.4f} Acc: {epoch_train_acc*100:.2f}% | "
            f"Val Loss: {epoch_val_loss:.4f} Acc: {val_acc*100:.2f}% F1: {val_f1:.4f}{mark}"
        )

    total_time = time.time() - t0
    if best_state_dict is not None:
        model.load_state_dict(best_state_dict)

    model.eval()
    val_preds, val_targets = [], []
    with torch.no_grad():
        for inputs, labels in val_loader:
            outputs = model(inputs.to(device, non_blocking=True))
            val_preds.extend(torch.argmax(outputs, dim=1).cpu().numpy())
            val_targets.extend(labels.numpy())

    final_metrics = {
        "val_accuracy": float(accuracy_score(val_targets, val_preds)),
        "val_precision": float(precision_score(val_targets, val_preds, zero_division=0)),
        "val_recall": float(recall_score(val_targets, val_preds, zero_division=0)),
        "val_f1": float(f1_score(val_targets, val_preds, zero_division=0)),
        "best_epoch": best_epoch,
        "train_time_sec": round(total_time, 2),
    }
    return model, history, final_metrics


def get_default_configs(dropout_override=None, augment_override=None):
    """Definice 7 systematických konfigurací MLP (od lineární regrese po LBP-MLP)."""
    configs = [
        {
            "name": "linear_baseline",
            "filename": "linear_baseline.pt",
            "arch": "linear",
            "img_size": (48, 48),
            "color_mode": "rgb",
            "in_features": 48 * 48 * 3,
            "optimizer": "sgd",
            "lr": 0.01,
            "augment": "none",
            "is_feature": False,
            "description": "Linear classifier (logistic regression baseline)",
        },
        {
            "name": "c03_model1_small",
            "filename": "c03_model1_small.pt",
            "arch": "model_1",
            "img_size": (48, 48),
            "color_mode": "rgb",
            "in_features": 48 * 48 * 3,
            "model_kwargs": {"hidden_dim": 64},
            "optimizer": "adam",
            "lr": 0.001,
            "augment": "none",
            "is_feature": False,
            "description": "Model_1 from C03 (Flatten + Linear(64) + ReLU + Linear(2))",
        },
        {
            "name": "mlp_medium_gray",
            "filename": "mlp_medium_gray.pt",
            "arch": "mlp_medium",
            "img_size": (48, 48),
            "color_mode": "gray",
            "in_features": 48 * 48 * 1,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.2},
            "optimizer": "adam",
            "lr": 0.001,
            "augment": "none",
            "is_feature": False,
            "description": "Grayscale 48x48 MLP (128 -> 64 with Dropout)",
        },
        {
            "name": "mlp_medium_rgb",
            "filename": "mlp_medium_rgb.pt",
            "arch": "mlp_medium",
            "img_size": (48, 48),
            "color_mode": "rgb",
            "in_features": 48 * 48 * 3,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.2},
            "optimizer": "adam",
            "lr": 0.001,
            "augment": "none",
            "is_feature": False,
            "description": "RGB 48x48 MLP (128 -> 64 with Dropout)",
        },
        {
            "name": "mlp_deep_rgb",
            "filename": "mlp_deep_rgb.pt",
            "arch": "mlp_deep",
            "img_size": (48, 48),
            "color_mode": "rgb",
            "in_features": 48 * 48 * 3,
            "model_kwargs": {"hidden1": 256, "hidden2": 128, "hidden3": 32, "dropout": 0.3},
            "optimizer": "adamw",
            "lr": 0.001,
            "augment": "none",
            "is_feature": False,
            "description": "RGB 48x48 Deep MLP (256 -> 128 -> 32 with BatchNorm & Dropout)",
        },
        {
            "name": "mlp_medium_rgb_aug",
            "filename": "mlp_medium_rgb_aug.pt",
            "arch": "mlp_medium",
            "img_size": (48, 48),
            "color_mode": "rgb",
            "in_features": 48 * 48 * 3,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.2},
            "optimizer": "adam",
            "lr": 0.001,
            "augment": "basic",
            "is_feature": False,
            "description": "RGB 48x48 MLP + Data Augmentation",
        },
        {
            "name": "c03_model0_lbp",
            "filename": "c03_model0_lbp.pt",
            "arch": "model_0",
            "img_size": None,
            "color_mode": "gray",
            "in_features": 160,
            "model_kwargs": {"hidden1": 64, "hidden2": 32, "dropout": 0.2},
            "optimizer": "adam",
            "lr": 0.001,
            "augment": "none",
            "is_feature": True,
            "feature_type": "lbp",
            "description": "Model_0 from C03 (MLP over Spatial LBP 160-D)",
        },
        {
            "name": "mlp_lbp_bn",
            "filename": "mlp_lbp_bn.pt",
            "arch": "model_0_bn",
            "img_size": None,
            "color_mode": "gray",
            "in_features": 160,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.3},
            "optimizer": "adamw",
            "lr": 0.001,
            "augment": "none",
            "is_feature": True,
            "feature_type": "lbp",
            "description": "Feature MLP + BatchNorm over Spatial LBP (160-D)",
        },
        {
            "name": "mlp_hog",
            "filename": "mlp_hog.pt",
            "arch": "model_0_bn",
            "img_size": None,
            "color_mode": "gray",
            "in_features": 1764,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.35},
            "optimizer": "adamw",
            "lr": 0.001,
            "augment": "none",
            "is_feature": True,
            "feature_type": "hog",
            "description": "Feature MLP + BatchNorm over HOG (1764-D)",
        },
        {
            "name": "mlp_haar",
            "filename": "mlp_haar.pt",
            "arch": "model_0_bn",
            "img_size": None,
            "color_mode": "gray",
            "in_features": 150,
            "model_kwargs": {"hidden1": 64, "hidden2": 32, "dropout": 0.25},
            "optimizer": "adamw",
            "lr": 0.001,
            "augment": "none",
            "is_feature": True,
            "feature_type": "haar",
            "description": "Feature MLP + BatchNorm over Haar-like (150-D)",
        },
        {
            "name": "mlp_lbp_hog_edge",
            "filename": "mlp_lbp_hog_edge.pt",
            "arch": "model_0_bn",
            "img_size": None,
            "color_mode": "gray",
            "in_features": 1926,
            "model_kwargs": {"hidden1": 128, "hidden2": 64, "dropout": 0.35},
            "optimizer": "adamw",
            "lr": 0.001,
            "augment": "none",
            "is_feature": True,
            "feature_type": "lbp_hog_edge",
            "description": "Feature MLP + BatchNorm over Combined LBP+HOG+Canny (1926-D)",
        },
    ]

    for c in configs:
        if dropout_override is not None and "dropout" in c.get("model_kwargs", {}):
            c["model_kwargs"]["dropout"] = dropout_override
        if augment_override is not None and not c.get("is_feature", False):
            c["augment"] = augment_override
    return configs


def main():
    parser = argparse.ArgumentParser(description="DU02 - PyTorch MLP trénovací pipeline.")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=None, help="Přepsat učící krok.")
    parser.add_argument("--dropout", type=float, default=None, help="Přepsat hodnotu dropoutu.")
    parser.add_argument("--augment", choices=["none", "basic", "strong"], default=None, help="Přepsat augmentaci.")
    parser.add_argument("--only-model", default=None, help="Natrénovat jen vybraný název modelu.")
    parser.add_argument("--tag", default="", help="Volitelná přípona názvu souboru.")
    parser.add_argument("--train-dir", default=None, help="Cesta k train_images.")
    parser.add_argument("--models-dir", default=os.path.join(DU02_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU02_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seed_everything(args.seed)
    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    print("=" * 70)
    print("DU02 - Neural Network (PyTorch) Training Pipeline")
    print_device_info(device)
    print("=" * 70)

    configs = get_default_configs(dropout_override=args.dropout, augment_override=args.augment)
    if args.only_model:
        configs = [c for c in configs if c["name"] == args.only_model or c["filename"] == args.only_model]
        if not configs:
            print(f"ERROR: Model '{args.only_model}' not found.")
            sys.exit(1)

    leaderboard = []
    histories = {}
    loader_cache = {}

    for cfg in configs:
        is_feature = cfg.get("is_feature", False)
        extractor = None
        scaler = None

        if is_feature:
            # Varianta nad extrahovanými klasickými příznaky (LBP / HOG / Haar / kombinace - bez CNN)
            raw_images, raw_labels, _ = load_train_data(args.train_dir, target_size=(80, 80))
            train_idx, val_idx = train_test_split(
                np.arange(len(raw_images)), test_size=0.20, random_state=args.seed, stratify=raw_labels
            )
            train_imgs_raw = [raw_images[i] for i in train_idx]
            val_imgs_raw = [raw_images[i] for i in val_idx]
            ftype = cfg.get("feature_type", "lbp").lower()

            if ftype == "hog":
                extractor = HOGExtractor(target_size=(64, 64))
            elif ftype == "haar":
                extractor = HaarExtractor(target_size=(16, 16), n_features=150)
                extractor.fit(train_imgs_raw, raw_labels[train_idx], max_samples_for_selection=600)
            elif ftype == "lbp_hog_edge":
                extractor = CombinedFeatureExtractor([
                    LBPExtractor(target_size=(64, 64), P=8, R=1, grid_shape=(4, 4)),
                    HOGExtractor(target_size=(64, 64)),
                    EdgeExtractor(decision_thresh=400, target_size=(200, 200)),
                ])
            else:
                extractor = LBPExtractor(target_size=(64, 64), P=8, R=1, grid_shape=(4, 4))

            X_train_f = extractor.transform(train_imgs_raw)
            X_val_f = extractor.transform(val_imgs_raw)
            cfg["in_features"] = int(X_train_f.shape[1])

            scaler = StandardScaler()
            X_train_s = scaler.fit_transform(X_train_f)
            X_val_s = scaler.transform(X_val_f)

            train_ds = TensorDataset(torch.tensor(X_train_s, dtype=torch.float32), torch.tensor(raw_labels[train_idx], dtype=torch.long))
            val_ds = TensorDataset(torch.tensor(X_val_s, dtype=torch.float32), torch.tensor(raw_labels[val_idx], dtype=torch.long))
            train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True)
            val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False)
        else:
            cache_key = (cfg["img_size"], cfg["color_mode"], cfg["augment"], args.batch_size)
            if cache_key not in loader_cache:
                train_loader, val_loader, _, _ = get_dataloaders(
                    train_dir=args.train_dir,
                    img_size=cfg["img_size"],
                    color_mode=cfg["color_mode"],
                    batch_size=args.batch_size,
                    val_split=0.20,
                    augment=cfg["augment"],
                    random_seed=args.seed,
                    device=device,
                )
                loader_cache[cache_key] = (train_loader, val_loader)
            else:
                train_loader, val_loader = loader_cache[cache_key]

        lr = args.lr if args.lr is not None else cfg.get("lr", 0.001)
        trained_model, history, metrics = train_single_model(
            config=cfg,
            train_loader=train_loader,
            val_loader=val_loader,
            device=device,
            epochs=args.epochs,
            learning_rate=lr,
        )
        histories[cfg["name"]] = history

        out_filename = cfg["filename"]
        if args.tag:
            stem, ext = os.path.splitext(out_filename)
            out_filename = f"{stem}_{args.tag}{ext}"

        arch_kwargs = {"in_features": cfg["in_features"], "num_classes": 2, **cfg.get("model_kwargs", {})}
        pkg = UnifiedTorchPackage(
            name=cfg["description"],
            model=trained_model,
            du="DU02",
            model_type="mlp",
            arch=cfg["arch"],
            arch_module="DU02.src.models",
            arch_kwargs=arch_kwargs,
            img_size=cfg["img_size"],
            color_mode=cfg["color_mode"],
            params={**cfg.get("model_kwargs", {}), "best_epoch": metrics["best_epoch"], "lr": lr},
            extractor=extractor,
            scaler=scaler,
            device=device,
        )
        save_path = os.path.join(args.models_dir, out_filename)
        pkg.save(save_path)
        print(f"Saved -> '{save_path}'")

        leaderboard.append({
            "model_file": out_filename,
            "architecture": cfg["arch"],
            "color_mode": cfg["color_mode"],
            "augment": cfg["augment"],
            "val_accuracy": round(metrics["val_accuracy"], 4),
            "val_precision": round(metrics["val_precision"], 4),
            "val_recall": round(metrics["val_recall"], 4),
            "val_f1": round(metrics["val_f1"], 4),
            "best_epoch": metrics["best_epoch"],
            "train_time_sec": metrics["train_time_sec"],
        })
        log_experiment({
            "du": "DU02",
            "model_file": out_filename,
            "arch": cfg["arch"],
            "tag": args.tag or cfg["augment"],
            "val_acc": round(metrics["val_accuracy"], 4),
            "val_f1": round(metrics["val_f1"], 4),
        })

    leaderboard = sorted(leaderboard, key=lambda x: x["val_f1"], reverse=True)
    write_leaderboard(
        leaderboard,
        csv_path=os.path.join(args.results_dir, "train_leaderboard.csv"),
        md_path=os.path.join(args.results_dir, "train_leaderboard.md"),
        title="DU02 PyTorch MLP Training Leaderboard",
    )
    plot_training_curves(histories, os.path.join(args.results_dir, "training_curves.png"), title="DU02 Training Curves")


if __name__ == "__main__":
    main()
