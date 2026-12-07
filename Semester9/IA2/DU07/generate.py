#!/usr/bin/env python3
"""
DU07/generate.py - Vygenerování syntetických výřezů parkovacích míst z natrénovaných DCGAN checkpointů.

Příklady:
  python DU07/generate.py --num-free 500 --num-full 500
  python DU07/generate.py --num-free 500 --num-full 500 --min-d-score 0.4
"""

import argparse
import os
import sys
import cv2
import numpy as np
import torch

DU07_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU07_DIR)
for p in (PROJECT_ROOT, DU07_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.device import get_device, seed_everything
from DU07.dcgan import (
    ConditionalDCGANDiscriminator,
    ConditionalDCGANGenerator,
    DCGANDiscriminator,
    DCGANGenerator,
)


def generate_from_checkpoint(
    ckpt_path: str,
    count: int,
    out_dir: str,
    class_idx: int = 0,
    min_d_score: float = 0.0,
    batch_size: int = 64,
    device: torch.device = None,
) -> list:
    """Vygeneruje zadaný počet syntetických PNG výřezů s volitelnou filtrací podle skóre Diskriminátoru."""
    if device is None:
        device = get_device("auto")
    os.makedirs(out_dir, exist_ok=True)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    nz = int(ckpt.get("nz", 100))
    ngf = int(ckpt.get("ngf", 64))
    ndf = int(ckpt.get("ndf", 64))
    is_cond = ckpt.get("type") == "dcgan_conditional"

    if is_cond:
        netG = ConditionalDCGANGenerator(nz=nz, ngf=ngf, nc=3, num_classes=2).to(device)
        netD = ConditionalDCGANDiscriminator(ndf=ndf, nc=3, num_classes=2).to(device)
    else:
        netG = DCGANGenerator(nz=nz, ngf=ngf, nc=3).to(device)
        netD = DCGANDiscriminator(ndf=ndf, nc=3).to(device)

    netG.load_state_dict(ckpt["generator_state"])
    netD.load_state_dict(ckpt["discriminator_state"])
    netG.eval()
    netD.eval()

    saved_paths = []
    attempts = 0
    max_attempts = max(count * 8, 500)

    with torch.no_grad():
        while len(saved_paths) < count and attempts < max_attempts:
            cur_bs = min(batch_size, (count - len(saved_paths)) * 2 if min_d_score > 0 else count - len(saved_paths))
            attempts += cur_bs
            if is_cond:
                z = torch.randn(cur_bs, nz, device=device)
                lbls = torch.full((cur_bs,), class_idx, dtype=torch.long, device=device)
                imgs = netG(z, lbls)
                scores = torch.sigmoid(netD(imgs, lbls)).cpu().numpy()
            else:
                z = torch.randn(cur_bs, nz, 1, 1, device=device)
                imgs = netG(z)
                scores = torch.sigmoid(netD(imgs)).cpu().numpy()

            # Převod z [-1, 1] na uint8 RGB a uložení přes OpenCV v BGR
            imgs_np = ((imgs.detach().cpu().numpy() + 1.0) * 127.5).clip(0, 255).astype(np.uint8)
            for i in range(cur_bs):
                if len(saved_paths) >= count:
                    break
                if min_d_score > 0.0 and float(scores[i]) < min_d_score:
                    continue
                rgb = np.transpose(imgs_np[i], (1, 2, 0))
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                out_file = os.path.join(out_dir, f"gan_{len(saved_paths):05d}.png")
                cv2.imwrite(out_file, bgr)
                saved_paths.append(out_file)

    return saved_paths


def main():
    parser = argparse.ArgumentParser(description="DU07 - Generátor syntetických výřezů z natrénovaného DCGAN.")
    parser.add_argument("--models-dir", default=os.path.join(DU07_DIR, "models"))
    parser.add_argument("--output-dir", default=os.path.join(DU07_DIR, "generated_data"))
    parser.add_argument("--num-free", type=int, default=500)
    parser.add_argument("--num-full", type=int, default=500)
    parser.add_argument("--min-d-score", type=float, default=0.0, help="Volitelný filtr kvality diskriminátorem [0..1].")
    parser.add_argument("--conditional", action="store_true", help="Použít dcgan_conditional.pt místo oddělených modelů.")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    seed_everything(args.seed)
    device = get_device(args.device)

    free_paths, full_paths = [], []
    if args.conditional:
        ckpt = os.path.join(args.models_dir, "dcgan_conditional.pt")
        if args.num_free > 0:
            free_paths = generate_from_checkpoint(ckpt, args.num_free, os.path.join(args.output_dir, "free"), 0, args.min_d_score, device=device)
        if args.num_full > 0:
            full_paths = generate_from_checkpoint(ckpt, args.num_full, os.path.join(args.output_dir, "full"), 1, args.min_d_score, device=device)
    else:
        if args.num_free > 0:
            free_ckpt = os.path.join(args.models_dir, "dcgan_free.pt")
            free_paths = generate_from_checkpoint(free_ckpt, args.num_free, os.path.join(args.output_dir, "free"), 0, args.min_d_score, device=device)
        if args.num_full > 0:
            full_ckpt = os.path.join(args.models_dir, "dcgan_full.pt")
            full_paths = generate_from_checkpoint(full_ckpt, args.num_full, os.path.join(args.output_dir, "full"), 1, args.min_d_score, device=device)

    print(f"Generated {len(free_paths)} free + {len(full_paths)} full synthetic patches -> '{args.output_dir}/'")


if __name__ == "__main__":
    main()
