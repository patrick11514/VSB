#!/usr/bin/env python3
"""
train.py - PyTorch Neural Network Training Pipeline with Architecture Sweeps.

Experiments with:
1. Linear Baseline (Logistic Regression on flattened pixels)
2. Model_1 (Single hidden layer MLP from C03: 02-torch-model0.py & 01-torch-dataset.py)
3. MLP_Medium (Grayscale 48x48, 2 hidden layers with Dropout)
4. MLP_Medium (RGB 48x48, 2 hidden layers with Dropout)
5. MLP_Deep (RGB 48x48, 3 hidden layers with BatchNorm & Dropout)
6. MLP_Medium (RGB 48x48 with Data Augmentation)
7. Model_0 (C03 02-torch-model0.py: Multi-Layer Perceptron on Spatial LBP texture features)

Based on the training loop from C03 (03-torch-trainloop.py):
- CrossEntropyLoss
- Optimizers: SGD / Adam / AdamW with LR scheduling
- Validation tracking: Accuracy, Precision, Recall, F1
- Saves best models to models/*.pt as standalone PyTorchPackage checkpoints
- Generates results/train_leaderboard.csv, results/train_leaderboard.md,
  and results/training_curves.png.
"""

import os
import sys
import time
import csv
import argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import TensorDataset, DataLoader
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.dataset import get_dataloaders, load_train_data
from src.models import build_model, PyTorchPackage
from src.features import LBPExtractor


def train_single_model(
    config,
    train_loader,
    val_loader,
    device,
    epochs=12,
    learning_rate=0.001,
):
    """
    Executes training loop based on C03 03-torch-trainloop.py with validation evaluation.
    """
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

    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=2)

    history = {
        "train_loss": [],
        "train_acc": [],
        "val_loss": [],
        "val_acc": [],
        "val_f1": [],
    }

    best_val_f1 = -1.0
    best_state_dict = None
    best_epoch = 0

    print(f"\n--- Training {name} ({arch.upper()}) on {device} ---")
    start_time = time.time()

    for epoch in range(epochs):
        # 1. Training Phase
        model.train()
        running_loss = 0.0
        train_correct = 0
        train_total = 0

        for i, (inputs, labels) in enumerate(train_loader):
            inputs, labels = inputs.to(device), labels.to(device)

            optimizer.zero_grad()
            outputs = model(inputs)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item() * inputs.size(0)
            preds = torch.argmax(outputs, dim=1)
            train_correct += (preds == labels).sum().item()
            train_total += labels.size(0)

        epoch_train_loss = running_loss / train_total
        epoch_train_acc = train_correct / train_total

        # 2. Validation Phase
        model.eval()
        val_loss = 0.0
        val_preds = []
        val_targets = []

        with torch.no_grad():
            for inputs, labels in val_loader:
                inputs, labels = inputs.to(device), labels.to(device)
                outputs = model(inputs)
                loss = criterion(outputs, labels)

                val_loss += loss.item() * inputs.size(0)
                preds = torch.argmax(outputs, dim=1)

                val_preds.extend(preds.cpu().numpy())
                val_targets.extend(labels.cpu().numpy())

        epoch_val_loss = val_loss / len(val_targets)
        val_acc = accuracy_score(val_targets, val_preds)
        val_f1 = f1_score(val_targets, val_preds, zero_division=0)
        val_prec = precision_score(val_targets, val_preds, zero_division=0)
        val_rec = recall_score(val_targets, val_preds, zero_division=0)

        scheduler.step(val_f1)

        history["train_loss"].append(epoch_train_loss)
        history["train_acc"].append(epoch_train_acc)
        history["val_loss"].append(epoch_val_loss)
        history["val_acc"].append(val_acc)
        history["val_f1"].append(val_f1)

        improved = ""
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_state_dict = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            best_epoch = epoch + 1
            improved = " [BEST]"

        print(
            f"  Epoch [{epoch + 1:2d}/{epochs:2d}] "
            f"Train Loss: {epoch_train_loss:.4f} | Train Acc: {epoch_train_acc * 100:.2f}% | "
            f"Val Loss: {epoch_val_loss:.4f} | Val Acc: {val_acc * 100:.2f}% | "
            f"Val F1: {val_f1:.4f}{improved}"
        )

    total_time = time.time() - start_time
    print(f"Finished {name} in {total_time:.2f}s (Best Val F1: {best_val_f1:.4f} at epoch {best_epoch})")

    # Load best weights before returning
    if best_state_dict is not None:
        model.load_state_dict(best_state_dict)

    # Final evaluation on validation set with best weights
    model.eval()
    val_preds = []
    val_targets = []
    with torch.no_grad():
        for inputs, labels in val_loader:
            inputs, labels = inputs.to(device), labels.to(device)
            outputs = model(inputs)
            val_preds.extend(torch.argmax(outputs, dim=1).cpu().numpy())
            val_targets.extend(labels.cpu().numpy())

    final_metrics = {
        "val_accuracy": accuracy_score(val_targets, val_preds),
        "val_precision": precision_score(val_targets, val_preds, zero_division=0),
        "val_recall": recall_score(val_targets, val_preds, zero_division=0),
        "val_f1": f1_score(val_targets, val_preds, zero_division=0),
        "best_epoch": best_epoch,
        "train_time_sec": round(total_time, 2),
    }

    return model, history, final_metrics


def plot_training_curves(all_histories, output_path):
    """
    Plots training loss and validation accuracy curves for all configurations.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#17becf"]

    for idx, (name, h) in enumerate(all_histories.items()):
        c = colors[idx % len(colors)]
        epochs_arr = np.arange(1, len(h["train_loss"]) + 1)
        ax1.plot(epochs_arr, h["train_loss"], label=f"{name} (Train)", color=c, linestyle="--", alpha=0.7)
        ax1.plot(epochs_arr, h["val_loss"], label=f"{name} (Val)", color=c, linewidth=2)

        ax2.plot(epochs_arr, [x * 100 for x in h["val_acc"]], label=name, color=c, linewidth=2)

    ax1.set_title("Cross-Entropy Loss vs. Epochs", fontsize=13, fontweight="bold")
    ax1.set_xlabel("Epoch", fontsize=11)
    ax1.set_ylabel("Loss", fontsize=11)
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(fontsize=8, loc="upper right")

    ax2.set_title("Validation Accuracy vs. Epochs", fontsize=13, fontweight="bold")
    ax2.set_xlabel("Epoch", fontsize=11)
    ax2.set_ylabel("Accuracy (%)", fontsize=11)
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.legend(fontsize=8, loc="lower right")

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Training curves saved to '{output_path}'.")


def main():
    parser = argparse.ArgumentParser(description="PyTorch Neural Network Training Pipeline.")
    parser.add_argument("--epochs", type=int, default=12, help="Number of training epochs per model.")
    parser.add_argument("--batch-size", type=int, default=32, help="DataLoader batch size.")
    parser.add_argument("--lr", type=float, default=0.001, help="Base learning rate.")
    parser.add_argument("--train-dir", default="train_images", help="Path to train_images folder.")
    parser.add_argument("--models-dir", default="models", help="Directory to save .pt models.")
    parser.add_argument("--results-dir", default="results", help="Directory to save CSV/plots.")
    parser.add_argument("--only-model", default=None, help="Train only specified model config name.")
    args = parser.parse_args()

    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("=" * 70)
    print("DU02 - Neural Network (PyTorch) Training Pipeline")
    print(f"Using Compute Device: {device}")
    print("=" * 70)

    # 1. Define systematic model configurations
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
            "augment": False,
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
            "augment": False,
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
            "augment": False,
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
            "augment": False,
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
            "augment": False,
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
            "augment": True,
            "is_feature": False,
            "description": "RGB 48x48 MLP + Data Augmentation (Flips & Jitter)",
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
            "augment": False,
            "is_feature": True,
            "description": "Model_0 from C03 (MLP over Spatial LBP features, 160 -> 64 -> 32 -> 2)",
        },
    ]

    if args.only_model:
        configs = [c for c in configs if c["name"] == args.only_model or c["filename"] == args.only_model]
        if not configs:
            print(f"ERROR: Model '{args.only_model}' not found in configuration list.")
            sys.exit(1)

    leaderboard = []
    histories = {}
    loader_cache = {}

    for idx, cfg in enumerate(configs):
        is_feature = cfg.get("is_feature", False)
        extractor = None
        scaler = None

        if is_feature:
            print(f"\nPreparing Spatial LBP Features for {cfg['name']}...")
            raw_images, raw_labels, _ = load_train_data(args.train_dir, target_size=(64, 64))
            from sklearn.model_selection import train_test_split
            train_idx, val_idx = train_test_split(
                np.arange(len(raw_images)),
                test_size=0.20,
                random_state=42,
                stratify=raw_labels,
            )
            extractor = LBPExtractor(target_size=(64, 64), P=8, R=1, grid_shape=(4, 4))
            train_imgs_sub = [raw_images[i] for i in train_idx]
            val_imgs_sub = [raw_images[i] for i in val_idx]

            t_feat = time.time()
            X_train_f = extractor.transform(train_imgs_sub)
            X_val_f = extractor.transform(val_imgs_sub)
            print(f"Extracted {X_train_f.shape[1]}-dim features in {time.time() - t_feat:.2f}s.")

            scaler = StandardScaler()
            X_train_scaled = scaler.fit_transform(X_train_f)
            X_val_scaled = scaler.transform(X_val_f)

            train_ds = TensorDataset(torch.tensor(X_train_scaled, dtype=torch.float32), torch.tensor(raw_labels[train_idx], dtype=torch.long))
            val_ds = TensorDataset(torch.tensor(X_val_scaled, dtype=torch.float32), torch.tensor(raw_labels[val_idx], dtype=torch.long))

            train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True)
            val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False)

        else:
            cache_key = (cfg["img_size"], cfg["color_mode"], cfg["augment"], args.batch_size)
            if cache_key not in loader_cache:
                print(f"\nPreparing DataLoaders for {cfg['color_mode'].upper()} {cfg['img_size']} (augment={cfg['augment']})...")
                train_loader, val_loader, _, _ = get_dataloaders(
                    train_dir=args.train_dir,
                    img_size=cfg["img_size"],
                    color_mode=cfg["color_mode"],
                    batch_size=args.batch_size,
                    val_split=0.20,
                    augment=cfg["augment"],
                    random_seed=42,
                )
                loader_cache[cache_key] = (train_loader, val_loader)
            else:
                train_loader, val_loader = loader_cache[cache_key]

        lr = cfg.get("lr", args.lr)
        trained_model, history, metrics = train_single_model(
            config=cfg,
            train_loader=train_loader,
            val_loader=val_loader,
            device=device,
            epochs=args.epochs,
            learning_rate=lr,
        )

        histories[cfg["name"]] = history

        # Package into PyTorchPackage and save to models/
        pkg = PyTorchPackage(
            name=cfg["description"],
            model=trained_model,
            img_size=cfg["img_size"],
            color_mode=cfg["color_mode"],
            arch=cfg["arch"],
            params={**cfg.get("model_kwargs", {}), "best_epoch": metrics["best_epoch"]},
            extractor=extractor,
            scaler=scaler,
            device="cpu",
        )
        save_path = os.path.join(args.models_dir, cfg["filename"])
        pkg.save(save_path)
        print(f"Saved standalone PyTorchPackage to '{save_path}'.")

        leaderboard.append({
            "model_file": cfg["filename"],
            "model_name": cfg["name"],
            "architecture": cfg["arch"],
            "color_mode": cfg["color_mode"],
            "augment": "Yes" if cfg["augment"] else "No",
            "val_accuracy": round(metrics["val_accuracy"], 4),
            "val_precision": round(metrics["val_precision"], 4),
            "val_recall": round(metrics["val_recall"], 4),
            "val_f1": round(metrics["val_f1"], 4),
            "best_epoch": metrics["best_epoch"],
            "train_time_sec": metrics["train_time_sec"],
        })

    # Sort leaderboard by Validation F1
    leaderboard = sorted(leaderboard, key=lambda x: x["val_f1"], reverse=True)

    # 3. Export Leaderboard to CSV
    csv_path = os.path.join(args.results_dir, "train_leaderboard.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(leaderboard[0].keys()))
        writer.writeheader()
        writer.writerows(leaderboard)
    print(f"\nLeaderboard exported to '{csv_path}'.")

    # 4. Export Leaderboard to Markdown
    md_path = os.path.join(args.results_dir, "train_leaderboard.md")
    with open(md_path, "w") as f:
        f.write("# PyTorch Neural Network Training Leaderboard\n\n")
        f.write("| Rank | Model File | Architecture | Color | Augment | Val Acc | Val Prec | Val Recall | Val F1 | Best Epoch | Train Time |\n")
        f.write("| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")
        for rank, r in enumerate(leaderboard, 1):
            f.write(
                f"| **{rank}** | `{r['model_file']}` | {r['architecture']} | {r['color_mode'].upper()} | "
                f"{r['augment']} | {r['val_accuracy']*100:.2f}% | {r['val_precision']*100:.2f}% | "
                f"{r['val_recall']*100:.2f}% | **{r['val_f1']:.4f}** | {r['best_epoch']} | {r['train_time_sec']}s |\n"
            )
    print(f"Leaderboard markdown saved to '{md_path}'.")

    # 5. Plot training curves
    curves_path = os.path.join(args.results_dir, "training_curves.png")
    plot_training_curves(histories, curves_path)

    # Print summary table to stdout
    print("\n" + "=" * 95)
    print(f"{'Rank':4s} | {'Model File':24s} | {'Arch':12s} | {'Color':5s} | {'Val Acc':8s} | {'Val F1':8s} | {'Train Time':10s}")
    print("-" * 95)
    for rank, r in enumerate(leaderboard, 1):
        print(
            f"{rank:4d} | {r['model_file']:24s} | {r['architecture']:12s} | {r['color_mode']:5s} | "
            f"{r['val_accuracy']*100:6.2f}% | {r['val_f1']:7.4f} | {r['train_time_sec']:7.2f}s"
        )
    print("=" * 95)


if __name__ == "__main__":
    main()
