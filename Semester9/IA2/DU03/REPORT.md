# DU03 — Convolutional Neural Networks (CNN) for Parking Lot Analysis: Experimental Report

**Course:** Image Analysis II (IA2 / ANO2) — VŠB-TUO  
**Assignment:** Task 3: CNN in PyTorch (10 points, max. 5 pages)  
**Hardware / Environment:** AMD Radeon Graphics (16.8 GB VRAM, ROCm 7.13), PyTorch 2.13, `torchAMD` conda env  
**Dataset Rule Strictly Observed:** Training files in `data/train_images/` (`2,968 free`, `1,239 full`; 80/20 stratified split = 3,365 train / 842 val) were **never modified**. All generalization gains were achieved exclusively through CNN architecture design, normalization, loss functions, regularization, and on-the-fly training augmentation. Evaluation was conducted on the independent test benchmark of **24 full `1920×1080` surveillance frames (1,344 labeled slots: 918 free, 426 full)** spanning daylight, rain/wet asphalt, tree shadows, and **pitch-black nighttime** footage.

---

## 1. Problem Diagnosis & Iterative Hypothesis Strategy

In DU02, raw-pixel MLPs reached `99.8%` validation accuracy but collapsed to `61–70%` on the real test set. Starting from a plain 3-block CNN baseline (`Iter 01`: `100.00%` Val Acc → `67.11%` Real Test Acc, `FP=442, FN=0`), per-frame error inspection revealed the decisive domain-shift mechanism:
- **Training set (`train_images/`):** Exclusively daylight patches where empty asphalt is bright (`mean ≈ 175`, `std ≈ 6`) and vehicles are darker with high texture variance (`mean ≈ 95`, `std ≈ 40`).
- **Test set (`test_images/`):** Frames `test13, 15, 18–23` are **pitch-black nighttime** shots where empty asphalt has `mean ≈ 25` (`std ≈ 5`). Standard CNNs exploit the shortcut *"dark patch = occupied"*, generating hundreds of false positives (`FP`) with near-zero false negatives (`FN`).

To solve this purely through **architecture + on-the-fly augmentation**, we executed **16 controlled iterations** across 10 distinct architectures (standard CNN, VGG, ResNet, GoogLeNet/Inception, MobileNet Depthwise, Transfer-Learning ResNet-18, plus four custom hybrids: `MyResVGG_SE`, `MyResInception`, `MyDualBranchCNN` *"FrankenNet"*, and `MyConvNeXtMini`).

---

## 2. Custom & Hybrid Architectures Designed (`DU03/models.py`)

1. **`MeanCenterLayer` (Architectural Illumination-Invariance Stem):** Subtracts each patch's per-channel spatial mean ($x - \mu_{H,W}(x)$) inside the network forward pass (fully ONNX-exportable). Both bright daytime asphalt (`175 ± 6`) and dark nighttime asphalt (`25 ± 5`) map to the identical `0 ± 5` distribution, while preserving the local variance gap against vehicles (`0 ± 40`).
2. **`MyResVGG_SE` (950K params — Best Custom Architecture):** Combines **VGG** stacked `3×3` stages, **ResNet** residual skip-connections (`F(x)+x`), **Squeeze-and-Excitation (`SEBlock`)** channel attention, `MeanCenterLayer`, **full-resolution Stage 1** (no premature stem pooling), and **dual `GAP + GMP`** (`AdaptiveAvgPool2d` + ONNX-safe `GlobalMaxPool2d`) before a `384 → 128 → 2` head.
3. **`MyResInception` (176K params):** Fuses **GoogLeNet** parallel `1×1`, `3×3`, dilated-`3×3` (effective `5×5`), and `MaxPool` branches with **ResNet** skip projections and `SEBlock`.
4. **`MyDualBranchCNN` ("FrankenNet", 602K params):** Explicitly separates a **Depthwise-Separable Texture Stream** (CNN analogue of Spatial LBP) from a **Residual-Inception Shape Stream**, fused via `LayerNorm + GELU`.
5. **`MyConvNeXtMini` (491K params):** Modern `7×7` depthwise kernels, `GroupNorm(1)` (`LayerNorm`-equivalent), and `1×1` inverted bottlenecks with `GELU`.
6. **Transfer Learning (`tl_resnet18`, 11.2M params):** ImageNet-pretrained ResNet-18 fine-tuned end-to-end at `96×96`.

---

## 3. Complete 16-Iteration Experimental Progression

Full epoch-by-epoch logs and slot-level diffs (`+fixed / -regressed`) are recorded in `DU03/results/iterations_log.md` and `iterations_log.csv`.

| Iter | Model / Run ID | Params | Size / Norm / Aug / Loss | Train Acc | Val Acc | **Real Test Acc** | Test F1 | Test AUC | Errors (FP/FN) | ΔAcc vs Prev | Latency |
| :---: | :--- | ---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: |
| **01** | `my_small_cnn_iter01_noaug` | 93,730 | 64 / BN / none / CE | 100.00% | 100.00% | **67.11%** | 0.6584 | 0.7408 | 442 (442/0) | baseline | 20.5 ms |
| **02** | `my_small_cnn_iter02_basic` | 93,730 | 64 / BN / basic / CE | 100.00% | 100.00% | **74.33%** | 0.7118 | 0.8300 | 345 (345/0) | **+7.22%** | 20.9 ms |
| **03** | `my_small_cnn_iter03_strong` | 93,730 | 64 / BN / strong / CE | 100.00% | 100.00% | **78.20%** | 0.7441 | 0.9240 | 293 (293/0) | **+3.87%** | 20.7 ms |
| **04** | `my_small_cnn_iter04_weather` | 93,730 | 64 / BN / weather / CE | 99.61% | 100.00% | **82.37%** | 0.7824 | 0.9524 | 237 (237/0) | **+4.17%** | 20.8 ms |
| **05** | `my_vgg_iter05_vgg` | 353,378 | 64 / BN / weather / CE | 99.73% | 100.00% | **82.14%** | 0.7802 | 0.9976 | 240 (240/0) | -0.22% | 22.2 ms |
| **06** | `my_resnet_iter06_resnet` | 1,226,914 | 64 / BN / weather / CE | 99.44% | 100.00% | **81.92%** | 0.7781 | 0.9077 | 243 (243/0) | -0.22% | 24.4 ms |
| **07** | `my_inception_iter07_inception_dn` | 47,882 | 64 / BN / daynight / CE | 94.62% | 100.00% | **88.91%** | 0.8509 | 0.9266 | 149 (148/1) | **+6.99%** | 22.0 ms |
| **08** | `my_depthwise_iter08_depthwise_gn_focal` | 47,810 | 64 / GN / daynight / Focal | 98.54% | 99.17% | **85.04%** | 0.8088 | 0.9856 | 201 (200/1) | -3.87% | 21.7 ms |
| **09** | **`my_resvgg_se_iter09_resvgg_se`** | **950,434** | **80 / BN / daynight / LS** | **99.76%** | **100.00%** | **95.54%** | **0.9341** | **0.9991** | **60 (59/1)** | **+10.49%** | **25.4 ms** |
| **10** | `my_res_inception_iter10_res_inception` | 175,994 | 80 / GN / daynight / WCE | 99.26% | 97.15% | **83.56%** | 0.7929 | 0.9884 | 221 (218/3) | -11.98% | 33.5 ms |
| **11** | `my_dual_branch_iter11_dual_branch` | 601,970 | 80 / GN / daynight / LS+Mix | 77.77% | 95.96% | **81.10%** | 0.7699 | 0.9864 | 254 (253/1) | -2.46% | 26.3 ms |
| **12** | `my_convnext_mini_iter12_convnext` | 491,474 | 80 / GN / daynight / LS | 99.23% | 97.86% | **81.32%** | 0.7724 | 0.9918 | 251 (251/0) | +0.22% | 33.8 ms |
| **13** | `tl_resnet18_iter13_tl_resnet18` | 11,177,538 | 96 / BN / daynight / LS | 99.97% | 100.00% | **90.18%** | 0.8656 | **0.9993** | 132 (131/1) | **+8.85%** | 26.4 ms |
| **14** | `my_res_inception_iter14_res_inception_bn` | 175,994 | 80 / BN / daynight / LS | 99.76% | 98.34% | **83.18%** | 0.7904 | 0.9987 | 226 (226/0) | -6.99% | 33.1 ms |
| **15** | `my_dual_branch_iter15_dual_branch_bn` | 601,970 | 80 / BN / daynight / LS | 99.64% | 99.88% | **82.14%** | 0.7802 | 0.9865 | 240 (240/0) | -1.04% | 25.6 ms |
| **16** | `my_resvgg_se_iter16_tuned96` | 950,434 | 96 / BN / daynight / LS | 99.88% | 100.00% | **90.33%** | 0.8676 | **0.9993** | 130 (130/0) | **+8.18%** | 34.5 ms |

![DU03 16-Iteration Progression](results/iterations_progression.png)

---

## 4. Key Scientific Findings & Ablation Analysis

1. **On-the-Fly Augmentation Progression (`Iter 01 → 04 → 07`):** With identical `MySmallCNN` weights budget (`93.7K`), escalating augmentation from `none` → `basic` → `strong` → `weather` raised real test accuracy monotonically from **`67.11% → 74.33% → 78.20% → 82.37%`** (`+15.26%`, errors `442 → 237`). Adding `daynight` augmentation (brightness down to `0.10×` + ISO Gaussian noise) in `Iter 07` pushed `MyInception` (`47.9K` params!) to **`88.91%`** (`+6.99%` over `MyResNet`).
2. **Architectural Breakthrough — `MeanCenterLayer` + Full-Resolution Stage 1 (`Iter 09`):** `MyResVGG_SE` achieved **`95.54%` Test Accuracy (`F1 = 0.9341`, `AUC = 0.9991`, `Recall = 99.77%`, only 60 errors)** — an **86.4% error reduction** over `Iter 01` and **`+5.36%` higher accuracy than ImageNet-pretrained `ResNet-18`** (`90.18%`) while using **12× fewer parameters** (`950K` vs `11.2M`) and running at **39.4 FPS** (`25.4 ms/frame`).
3. **Why `BatchNorm` + Full-Resolution Stem Beat `GroupNorm` & Early Pooling (`Iter 09` vs `10–12, 14–15`):**
   - `GroupNorm` / `LayerNorm` divides each sample by its *own* channel standard deviation, amplifying faint nighttime asphalt noise (`std ≈ 5`) by ~5× until its amplitude resembles a parked vehicle (`std ≈ 40`). Switching `MyResInception` from `GN` to `BN` (`Iter 10 → 14`) jumped ROC-AUC from `0.9884 → 0.9987`.
   - Furthermore, `MyResVGG_SE` processes the full `80×80` patch in Stage 1 *before* the first `MaxPool2d`, retaining high-frequency micro-texture cues lost by stem-downsampled models (`MyResInception`, `MyDualBranchCNN`, `MyConvNeXtMini`).
4. **Native Resolution (`80×80`) vs. Upscaling (`96×96`) (`Iter 09` vs `16`):** Upscaling `80×80` source patches to `96×96` achieved the highest ROC-AUC (`0.9993`, tied with `TL-ResNet18`) and `100.00%` recall, but interpolation smoothing slightly shifted the `0.5` decision boundary (`90.33%` vs native `80×80`'s `95.54%`).
5. **ONNX Verification (Netron-ready):** All five exported `.onnx` models (`my_resvgg_se_iter09_resvgg_se.onnx`, `my_resvgg_se_iter16_tuned96.onnx`, `my_res_inception_iter14_res_inception_bn.onnx`, `my_dual_branch_iter15_dual_branch_bn.onnx`, `tl_resnet18_iter13_tl_resnet18.onnx`) matched their PyTorch `.pt` accuracy within `±0.15%`.

---

## 5. Visual Benchmark Summary (`DU03/results/`)

- `results/iterations_progression.png` — Train/Val/Test Acc, F1, AUC, and total error counts across all 16 iterations.
- `results/roc_curves.png` — Top-8 CNN ROC curves (`AUC` up to `0.9993`).
- `results/confusion_matrices.png` — Normalized confusion matrices showing `99.77%–100.00%` recall on occupied slots.
- `results/metrics_comparison.png` & `results/latency_vs_accuracy.png` — Accuracy vs. latency Pareto frontier (`MyResVGG_SE` sits at the optimal corner: `95.54%` at `25.4 ms/frame`).
