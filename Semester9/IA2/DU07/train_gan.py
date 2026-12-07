#!/usr/bin/env python3
"""
DU07/train_gan.py - Trénink DCGAN na výřezech parkovacích míst (AMD ROCm GPU).

Příklady:
  # Trénink oddělených generátorů pro třídy free a full
  python DU07/train_gan.py --target-class both --epochs 60

  # Trénink podmíněného cDCGAN pro obě třídy najednou
  python DU07/train_gan.py --conditional --epochs 60
"""

import argparse
import glob
import json
import os
import sys
import time
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader
import torchvision.transforms as transforms
import torchvision.utils as vutils

DU07_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU07_DIR)
for p in (PROJECT_ROOT, DU07_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.dataset import ParkingSlotDataset, load_train_data
from common.device import get_device, get_dataloader_kwargs, print_device_info, seed_everything
from common.paths import resolve_gan_dir
from DU07.dcgan import (
    ConditionalDCGANDiscriminator,
    ConditionalDCGANGenerator,
    DCGANDiscriminator,
    DCGANGenerator,
    dcgan_weights_init,
)


def save_sample_grid(images_tensor, out_path):
    """Uloží mřížku 32 vygenerovaných obrázků pro vizuální kontrolu kvality."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    # Přeškálování z [-1, 1] zpět do [0, 1]
    grid = vutils.make_grid((images_tensor.detach().cpu() + 1.0) * 0.5, nrow=8, padding=2, normalize=False)
    vutils.save_image(grid, out_path)


def train_single_class_dcgan(
    class_name: str,
    images: list,
    args,
    device: torch.device,
):
    """Natrénuje samostatný DCGAN pro jednu třídu ('free' nebo 'full')."""
    tx = transforms.Compose([
        transforms.Resize((64, 64), antialias=True),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.ToTensor(),
        transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ])
    ds = ParkingSlotDataset(images, np.zeros(len(images), dtype=np.int64), img_size=(64, 64), color_mode="rgb", transform=tx)
    dl_kwargs = get_dataloader_kwargs(device, num_workers=2)
    loader = DataLoader(ds, batch_size=args.batch_size, shuffle=True, drop_last=len(ds) >= args.batch_size, **dl_kwargs)

    netG = DCGANGenerator(nz=args.nz, ngf=args.ngf, nc=3).to(device)
    netD = DCGANDiscriminator(ndf=args.ndf, nc=3).to(device)
    netG.apply(dcgan_weights_init)
    netD.apply(dcgan_weights_init)

    criterion = nn.BCEWithLogitsLoss()
    # Nižší beta1=0.5 stabilizuje střídavou optimalizaci generátoru a diskriminátoru
    optD = optim.Adam(netD.parameters(), lr=args.lr, betas=(0.5, 0.999))
    optG = optim.Adam(netG.parameters(), lr=args.lr, betas=(0.5, 0.999))

    fixed_noise = torch.randn(32, args.nz, 1, 1, device=device)

    print(f"\n--- Training DCGAN for class '{class_name}' ({len(ds)} patches, {args.epochs} epochs) ---")
    t0 = time.time()
    hist_d, hist_g = [], []
    for epoch in range(1, args.epochs + 1):
        d_losses, g_losses = [], []
        for real_imgs, _ in loader:
            real_imgs = real_imgs.to(device, non_blocking=True)
            bsz = real_imgs.size(0)
            # One-sided label smoothing (0.9 místo 1.0) brání přeučení diskriminátoru
            real_lbl = torch.full((bsz,), 0.9, device=device)
            fake_lbl = torch.zeros(bsz, device=device)

            # 1. Aktualizace Diskriminátoru (rozpoznat reálné od vygenerovaných)
            netD.zero_grad()
            out_real = netD(real_imgs)
            loss_d_real = criterion(out_real, real_lbl)

            noise = torch.randn(bsz, args.nz, 1, 1, device=device)
            fake_imgs = netG(noise)
            out_fake = netD(fake_imgs.detach())
            loss_d_fake = criterion(out_fake, fake_lbl)
            loss_d = loss_d_real + loss_d_fake
            loss_d.backward()
            optD.step()

            # 2. Aktualizace Generátoru (přimět Diskriminátor hodnotit fake obrázky jako 1)
            netG.zero_grad()
            out_gen = netD(fake_imgs)
            loss_g = criterion(out_gen, torch.ones(bsz, device=device))
            loss_g.backward()
            optG.step()

            d_losses.append(loss_d.item())
            g_losses.append(loss_g.item())

        mean_d = float(np.mean(d_losses))
        mean_g = float(np.mean(g_losses))
        hist_d.append(mean_d)
        hist_g.append(mean_g)

        if epoch == 1 or epoch % args.save_every == 0 or epoch == args.epochs:
            print(f"  Epoch [{epoch:3d}/{args.epochs:3d}] D_loss={mean_d:.4f} | G_loss={mean_g:.4f}")
            with torch.no_grad():
                netG.eval()
                samples = netG(fixed_noise)
                netG.train()
            save_sample_grid(samples, os.path.join(args.results_dir, f"samples_{class_name}_ep{epoch:03d}.png"))

    train_sec = round(time.time() - t0, 2)
    # Vykreslení a uložení křivek učení G a D
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ep_arr = np.arange(1, len(hist_d) + 1)
    ax.plot(ep_arr, hist_d, label="Discriminator Loss (D)", linewidth=2)
    ax.plot(ep_arr, hist_g, label="Generator Loss (G)", linewidth=2)
    ax.set_title(f"DU07 DCGAN Training Losses ({class_name}, {len(ds)} images)")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("BCEWithLogitsLoss")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(args.results_dir, f"dcgan_losses_{class_name}.png"), dpi=200)
    plt.close()

    with open(os.path.join(args.results_dir, f"dcgan_log_{class_name}.json"), "w") as f:
        json.dump(
            {
                "class_name": class_name,
                "num_images": len(ds),
                "epochs": args.epochs,
                "lr": args.lr,
                "nz": args.nz,
                "ngf": args.ngf,
                "ndf": args.ndf,
                "train_time_sec": train_sec,
                "d_loss": [round(x, 4) for x in hist_d],
                "g_loss": [round(x, 4) for x in hist_g],
            },
            f,
            indent=2,
        )

    ckpt_path = os.path.join(args.models_dir, f"dcgan_{class_name}.pt")
    torch.save(
        {
            "type": "dcgan_single",
            "class_name": class_name,
            "nz": args.nz,
            "ngf": args.ngf,
            "ndf": args.ndf,
            "generator_state": {k: v.detach().cpu() for k, v in netG.state_dict().items()},
            "discriminator_state": {k: v.detach().cpu() for k, v in netD.state_dict().items()},
        },
        ckpt_path,
    )
    print(f"Saved DCGAN checkpoint -> '{ckpt_path}' ({train_sec:.1f}s)")


def train_conditional_dcgan(images: list, labels: np.ndarray, args, device: torch.device):
    """Natrénuje jeden podmíněný cDCGAN řízený štítkem třídy (0=free, 1=full)."""
    tx = transforms.Compose([
        transforms.Resize((64, 64), antialias=True),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.ToTensor(),
        transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ])
    ds = ParkingSlotDataset(images, labels, img_size=(64, 64), color_mode="rgb", transform=tx)
    dl_kwargs = get_dataloader_kwargs(device, num_workers=2)
    loader = DataLoader(ds, batch_size=args.batch_size, shuffle=True, drop_last=len(ds) >= args.batch_size, **dl_kwargs)

    netG = ConditionalDCGANGenerator(nz=args.nz, ngf=args.ngf, nc=3, num_classes=2).to(device)
    netD = ConditionalDCGANDiscriminator(ndf=args.ndf, nc=3, num_classes=2).to(device)
    netG.apply(dcgan_weights_init)
    netD.apply(dcgan_weights_init)

    criterion = nn.BCEWithLogitsLoss()
    optD = optim.Adam(netD.parameters(), lr=args.lr, betas=(0.5, 0.999))
    optG = optim.Adam(netG.parameters(), lr=args.lr, betas=(0.5, 0.999))

    fixed_noise = torch.randn(32, args.nz, device=device)
    fixed_labels = torch.tensor([0] * 16 + [1] * 16, dtype=torch.long, device=device)

    print(f"\n--- Training Conditional DCGAN ({len(ds)} patches, {args.epochs} epochs) ---")
    t0 = time.time()
    for epoch in range(1, args.epochs + 1):
        d_losses, g_losses = [], []
        for real_imgs, lbls in loader:
            real_imgs = real_imgs.to(device, non_blocking=True)
            lbls = lbls.to(device, non_blocking=True)
            bsz = real_imgs.size(0)

            netD.zero_grad()
            loss_d_real = criterion(netD(real_imgs, lbls), torch.full((bsz,), 0.9, device=device))
            noise = torch.randn(bsz, args.nz, device=device)
            fake_lbls = torch.randint(0, 2, (bsz,), device=device)
            fake_imgs = netG(noise, fake_lbls)
            loss_d_fake = criterion(netD(fake_imgs.detach(), fake_lbls), torch.zeros(bsz, device=device))
            loss_d = loss_d_real + loss_d_fake
            loss_d.backward()
            optD.step()

            netG.zero_grad()
            loss_g = criterion(netD(fake_imgs, fake_lbls), torch.ones(bsz, device=device))
            loss_g.backward()
            optG.step()

            d_losses.append(loss_d.item())
            g_losses.append(loss_g.item())

        if epoch == 1 or epoch % args.save_every == 0 or epoch == args.epochs:
            print(f"  Epoch [{epoch:3d}/{args.epochs:3d}] D_loss={np.mean(d_losses):.4f} | G_loss={np.mean(g_losses):.4f}")
            with torch.no_grad():
                netG.eval()
                samples = netG(fixed_noise, fixed_labels)
                netG.train()
            save_sample_grid(samples, os.path.join(args.results_dir, f"samples_cond_ep{epoch:03d}.png"))

    ckpt_path = os.path.join(args.models_dir, "dcgan_conditional.pt")
    torch.save(
        {
            "type": "dcgan_conditional",
            "nz": args.nz,
            "ngf": args.ngf,
            "ndf": args.ndf,
            "generator_state": {k: v.detach().cpu() for k, v in netG.state_dict().items()},
            "discriminator_state": {k: v.detach().cpu() for k, v in netD.state_dict().items()},
        },
        ckpt_path,
    )
    print(f"Saved Conditional DCGAN checkpoint -> '{ckpt_path}' ({time.time() - t0:.1f}s)")


def main():
    parser = argparse.ArgumentParser(description="DU07 - Trénink DCGAN (AMD ROCm).")
    parser.add_argument("--data-dir", default=None, help="Složka s obrázky (výchozí gan_train_data nebo train_images).")
    parser.add_argument("--target-class", default="both", choices=["free", "full", "both"])
    parser.add_argument("--conditional", action="store_true", help="Natrénovat jediný třídně podmíněný cDCGAN.")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--nz", type=int, default=100)
    parser.add_argument("--ngf", type=int, default=64)
    parser.add_argument("--ndf", type=int, default=64)
    parser.add_argument("--save-every", type=int, default=10)
    parser.add_argument("--models-dir", default=os.path.join(DU07_DIR, "models"))
    parser.add_argument("--results-dir", default=os.path.join(DU07_DIR, "results"))
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seed_everything(args.seed)
    device = get_device(args.device)
    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    data_dir = resolve_gan_dir(args.data_dir)
    print("=" * 75)
    print(f"DU07 - DCGAN Training (data={data_dir})")
    print_device_info(device)
    print("=" * 75)

    has_subdirs = os.path.isdir(os.path.join(data_dir, "free")) and os.path.isdir(os.path.join(data_dir, "full"))
    if has_subdirs:
        images, labels, _ = load_train_data(data_dir, target_size=(64, 64))
    else:
        # Oficiální GAN-TRAIN-DATA-PARKING.zip obsahuje plochou složku výřezů obsazených aut (třída full = 1)
        flat_files = []
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.bmp"):
            flat_files.extend(glob.glob(os.path.join(data_dir, ext)))
        flat_files = sorted(flat_files)
        if not flat_files:
            raise FileNotFoundError(f"No images found in '{data_dir}'.")
        images = []
        for p in flat_files:
            im = cv2.imread(p)
            if im is not None:
                images.append(cv2.resize(im, (64, 64), interpolation=cv2.INTER_AREA))
        labels = np.ones(len(images), dtype=np.int64)
        print(f"Loaded {len(images)} flat car patches from '{data_dir}' (class='full').")

    if args.conditional:
        if not has_subdirs:
            raise ValueError("--conditional requires both 'free/' and 'full/' subdirectories.")
        train_conditional_dcgan(images, labels, args, device)
    else:
        if args.target_class in ("free", "both") and np.any(labels == 0):
            free_imgs = [img for img, lbl in zip(images, labels) if lbl == 0]
            train_single_class_dcgan("free", free_imgs, args, device)
        if args.target_class in ("full", "both") and np.any(labels == 1):
            full_imgs = [img for img, lbl in zip(images, labels) if lbl == 1]
            train_single_class_dcgan("full", full_imgs, args, device)


if __name__ == "__main__":
    main()
