#!/usr/bin/env python3
"""
tests/smoke_test.py - Komplexní end-to-end smoke test na AMD ROCm GPU.

Ověřuje všechny moduly (common/, DU01-DU07, compare_models.py, parking_explorer.py)
v dočasné pískovišťové složce, aniž by měnil ostré složky modelů.
"""

import json
import os
import subprocess
import sys
import tempfile
import cv2
import numpy as np
import torch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from common.adapters import load_adapter
from common.dataset import load_coordinates, load_test_frames
from common.device import get_device, print_device_info, seed_everything
from common.features import EdgeExtractor, HOGExtractor, LBPExtractor
from common.geometry import detections_to_slot_scores, segmask_to_slot_scores
from common.registry import ModelRegistry


def create_synthetic_dataset(root_dir):
    """Vytvoří malou dočasnou syntetickou sadu výřezů a celých snímků pro rychlý test."""
    train_dir = os.path.join(root_dir, "train_images")
    os.makedirs(os.path.join(train_dir, "free"), exist_ok=True)
    os.makedirs(os.path.join(train_dir, "full"), exist_ok=True)
    rng = np.random.RandomState(42)
    for i in range(24):
        free_img = rng.randint(60, 100, (80, 80, 3), dtype=np.uint8)
        full_img = rng.randint(140, 220, (80, 80, 3), dtype=np.uint8)
        cv2.rectangle(full_img, (15, 15), (65, 65), (20, 20, 220), 2)
        cv2.imwrite(os.path.join(train_dir, "free", f"f_{i:03d}.png"), free_img)
        cv2.imwrite(os.path.join(train_dir, "full", f"c_{i:03d}.png"), full_img)

    test_dir = os.path.join(root_dir, "test_images")
    os.makedirs(test_dir, exist_ok=True)
    coords = load_coordinates()
    for fidx in range(2):
        frame = rng.randint(70, 110, (1080, 1920, 3), dtype=np.uint8)
        labels = [1 if (i + fidx) % 3 == 0 else 0 for i in range(len(coords))]
        cv2.imwrite(os.path.join(test_dir, f"test_{fidx}.jpg"), frame)
        with open(os.path.join(test_dir, f"test_{fidx}.txt"), "w") as f:
            f.write("\n".join(str(x) for x in labels) + "\n")
    return train_dir, test_dir, coords


def main():
    seed_everything(42)
    device = get_device("auto")
    print_device_info(device, prefix="[1] ")
    assert device.type == "cuda", "Očekáváme dostupné AMD ROCm GPU (cuda) v torchAMD!"

    with tempfile.TemporaryDirectory() as tmp:
        train_dir, test_dir, coords = create_synthetic_dataset(tmp)
        frames, _ = load_test_frames(test_dir=test_dir)
        assert len(frames) == 2 and len(coords) == 56

        # [2] Klasické příznaky + načtení existujících DU01 .joblib modelů
        print("[2] Checking common.features & DU01 .joblib loading...")
        edge = EdgeExtractor()
        lbp = LBPExtractor()
        hog = HOGExtractor()
        dummy_patches = [np.zeros((80, 80, 3), dtype=np.uint8) for _ in range(4)]
        assert edge.transform(dummy_patches).shape == (4, 2)
        assert lbp.transform(dummy_patches).shape == (4, 160)
        assert hog.transform(dummy_patches).shape[0] == 4

        reg = ModelRegistry()
        du01_entries = reg.discover(dus=["DU01"])
        assert len(du01_entries) > 0, "V DU01/models/ nebyly nalezeny žádné .joblib modely"
        lbp_entry = [e for e in du01_entries if "rf_lbp_n100" in e.filename][0]
        du01_adapter = reg.load(lbp_entry, device="cpu")
        du01_pred = du01_adapter.predict_frame(frames[0]["frame"], coords)
        assert du01_pred.preds.shape == (56,) and du01_pred.probs.shape == (56,)

        # [3] Geometrické mapování (ios, iou, bottom_center, seg_mask)
        print("[3] Checking common.geometry...")
        c0 = coords[0]
        xs = [c0[0], c0[2], c0[4], c0[6]]
        ys = [c0[1], c0[3], c0[5], c0[7]]
        dets = [{"box": [min(xs), min(ys), max(xs), max(ys)], "score": 0.92, "label": "car"}]
        for mode in ("ios", "iou", "bottom_center"):
            p, y = detections_to_slot_scores(dets, coords, mode=mode, overlap_thresh=0.2)
            assert y[0] == 1 and p[0] >= 0.5
        seg = np.zeros((1080, 1920), dtype=np.float32)
        seg[int(min(ys)):int(max(ys)), int(min(xs)):int(max(xs))] = 1.0
        sp, sy = segmask_to_slot_scores(seg, coords, fill_thresh=0.2)
        assert sy[0] == 1 and sp[0] >= 0.5

        # [4] DU02 1-epochový trénink + uložení/načtení
        print("[4] Smoke-testing DU02 MLP on AMD ROCm GPU...")
        du02_models_dir = os.path.join(tmp, "du02_models")
        du02_res_dir = os.path.join(tmp, "du02_res")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "DU02", "train.py"),
                "--only-model", "mlp_medium_rgb",
                "--epochs", "1",
                "--batch-size", "16",
                "--train-dir", train_dir,
                "--models-dir", du02_models_dir,
                "--results-dir", du02_res_dir,
            ],
            check=True,
        )
        du02_pt = os.path.join(du02_models_dir, "mlp_medium_rgb.pt")
        du02_ad = load_adapter(du02_pt, device="auto")
        assert du02_ad.predict_frame(frames[0]["frame"], coords).preds.shape == (56,)

        # [5] DU03 všech 5 vlastních CNN + 1-epochový trénink + export ONNX & inference
        print("[5] Smoke-testing DU03 CNN architectures + ONNX export/inference on AMD ROCm GPU...")
        from DU03.models import build_model as build_du03
        x_gpu = torch.randn(4, 3, 64, 64, device=device)
        for arch in ("my_small_cnn", "my_vgg", "my_resnet", "my_inception", "my_depthwise"):
            m = build_du03(arch, in_channels=3, num_classes=2).to(device)
            out = m(x_gpu)
            assert out.shape == (4, 2), f"Chybný tvar výstupu u {arch}: {out.shape}"

        du03_models_dir = os.path.join(tmp, "du03_models")
        du03_res_dir = os.path.join(tmp, "du03_res")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "DU03", "train.py"),
                "--arch", "my_resnet",
                "--epochs", "1",
                "--batch-size", "16",
                "--export-onnx",
                "--train-dir", train_dir,
                "--models-dir", du03_models_dir,
                "--results-dir", du03_res_dir,
            ],
            check=True,
        )
        du03_onnx = os.path.join(du03_models_dir, "my_resnet.onnx")
        assert os.path.isfile(du03_onnx) and os.path.isfile(du03_onnx + ".meta.json")
        onnx_ad = load_adapter(du03_onnx, device="auto")
        assert onnx_ad.predict_frame(frames[0]["frame"], coords).preds.shape == (56,)

        # [6] DU04 Hybridní fúze .json & DU05 validátor YOLO štítku
        print("[6] Smoke-testing DU04 Hybrid Fusion spec & DU05 YOLO label validator...")
        hybrid_json = os.path.join(tmp, "hybrid_test.json")
        with open(hybrid_json, "w") as f:
            json.dump({
                "adapter": "hybrid",
                "du": "DU04",
                "name": "Smoke Hybrid",
                "detector": du03_onnx,
                "classifier": du02_pt,
                "strategy": "weighted",
                "alpha": 0.5,
            }, f)
        hyb_ad = load_adapter(hybrid_json, device="auto")
        assert hyb_ad.predict_frame(frames[0]["frame"], coords).preds.shape == (56,)

        from DU05.prepare_yolo_dataset import validate_yolo_label
        lbl_file = os.path.join(tmp, "sample_yolo.txt")
        with open(lbl_file, "w") as f:
            f.write("0 0.5 0.5 0.2 0.2\n")
        ok_lbl, n_boxes = validate_yolo_label(lbl_file)
        assert ok_lbl and n_boxes == 1

        # [7] DU06 ViT 1-epochový trénink na ROCm GPU
        print("[7] Smoke-testing DU06 ViT on AMD ROCm GPU...")
        du06_models_dir = os.path.join(tmp, "du06_models")
        du06_res_dir = os.path.join(tmp, "du06_res")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "DU06", "train.py"),
                "--arch", "my_vit",
                "--epochs", "1",
                "--batch-size", "16",
                "--train-dir", train_dir,
                "--models-dir", du06_models_dir,
                "--results-dir", du06_res_dir,
            ],
            check=True,
        )
        du06_pt = os.path.join(du06_models_dir, "my_vit.pt")
        assert load_adapter(du06_pt, device="auto").predict_frame(frames[0]["frame"], coords).preds.shape == (56,)

        # [8] DU07 DCGAN 1-epochový trénink + generování syntetických výřezů
        print("[8] Smoke-testing DU07 DCGAN & generation on AMD ROCm GPU...")
        du07_models_dir = os.path.join(tmp, "du07_models")
        du07_res_dir = os.path.join(tmp, "du07_res")
        du07_gen_dir = os.path.join(tmp, "du07_gen")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "DU07", "train_gan.py"),
                "--data-dir", train_dir,
                "--target-class", "both",
                "--epochs", "1",
                "--batch-size", "8",
                "--models-dir", du07_models_dir,
                "--results-dir", du07_res_dir,
            ],
            check=True,
        )
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "DU07", "generate.py"),
                "--models-dir", du07_models_dir,
                "--output-dir", du07_gen_dir,
                "--num-free", "8",
                "--num-full", "8",
            ],
            check=True,
        )
        assert len(os.listdir(os.path.join(du07_gen_dir, "free"))) == 8
        assert len(os.listdir(os.path.join(du07_gen_dir, "full"))) == 8

        # [9] Test compare_models.py & parking_explorer.py v headless režimu
        print("[9] Smoke-testing compare_models.py & parking_explorer.py (--model repeatable + --save-all)...")
        cmp_out = os.path.join(tmp, "cmp_out")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "compare_models.py"),
                "--model", lbp_entry.filepath,
                "--model", du03_onnx,
                "--model", du06_pt,
                "--test-dir", test_dir,
                "--output-dir", cmp_out,
            ],
            check=True,
        )
        assert os.path.isfile(os.path.join(cmp_out, "leaderboard.csv"))
        assert os.path.isfile(os.path.join(cmp_out, "du_progression.png"))

        vis_out = os.path.join(tmp, "vis_out")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "parking_explorer.py"),
                "--model", lbp_entry.filepath,
                "--model", du03_onnx,
                "--test-dir", test_dir,
                "--save-all",
                "--output-dir", vis_out,
            ],
            check=True,
        )
        assert len(os.listdir(vis_out)) == 2

        vis_cmp_out = os.path.join(tmp, "vis_cmp_out")
        subprocess.run(
            [
                sys.executable, os.path.join(PROJECT_ROOT, "parking_explorer.py"),
                "--compare", lbp_entry.filepath, du03_onnx,
                "--test-dir", test_dir,
                "--save-all",
                "--output-dir", vis_cmp_out,
            ],
            check=True,
        )
        assert len(os.listdir(vis_cmp_out)) == 2

    print("\nALL SMOKE TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
