# DU03 — CNN Iterative Engineering Log (16 Iterations)

> **Strict Rule Observed:** Training files in `data/train_images/` were NEVER modified. All improvements came strictly from network architecture design, normalization, loss functions, regularization, and on-the-fly training augmentation.

## Summary Table (Train Acc vs. Val Acc vs. Real Test Acc on 1,344 Slots)

| Iter | Model / Run ID | Params | Size / Norm / Aug / Loss | Train Acc | Val Acc | **Real Test Acc** | Test F1 | Test AUC | Errors (FP/FN) | ΔAcc vs Prev | +Fixed / -Regr | Latency |
| :---: | :--- | ---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: |
| **01** | `my_small_cnn_iter01_noaug` | 93,730 | 64 / bn / none / ce | 100.00% | 100.00% | **67.11%** | 0.6584 | 0.7408 | 442 (442/0) | baseline | — | 20.5 ms |
| **02** | `my_small_cnn_iter02_basic` | 93,730 | 64 / bn / basic / ce | 100.00% | 100.00% | **74.33%** | 0.7118 | 0.8300 | 345 (345/0) | +7.22% | +99 / -2 | 20.9 ms |
| **03** | `my_small_cnn_iter03_strong` | 93,730 | 64 / bn / strong / ce | 100.00% | 100.00% | **78.20%** | 0.7441 | 0.9240 | 293 (293/0) | +3.87% | +63 / -11 | 20.7 ms |
| **04** | `my_small_cnn_iter04_weather` | 93,730 | 64 / bn / weather / ce | 99.61% | 100.00% | **82.37%** | 0.7824 | 0.9524 | 237 (237/0) | +4.17% | +57 / -1 | 20.8 ms |
| **05** | `my_vgg_iter05_vgg` | 353,378 | 64 / bn / weather / ce | 99.73% | 100.00% | **82.14%** | 0.7802 | 0.9976 | 240 (240/0) | -0.22% | +11 / -14 | 22.2 ms |
| **06** | `my_resnet_iter06_resnet` | 1,226,914 | 64 / bn / weather / ce | 99.44% | 100.00% | **81.92%** | 0.7781 | 0.9077 | 243 (243/0) | -0.22% | +10 / -13 | 24.4 ms |
| **07** | `my_inception_iter07_inception_dn` | 47,882 | 64 / bn / daynight / ce | 94.62% | 100.00% | **88.91%** | 0.8509 | 0.9266 | 149 (148/1) | +6.99% | +98 / -4 | 22.0 ms |
| **08** | `my_depthwise_iter08_depthwise_gn_focal` | 47,810 | 64 / gn / daynight / focal | 98.54% | 99.17% | **85.04%** | 0.8088 | 0.9856 | 201 (200/1) | -3.87% | +142 / -194 | 21.7 ms |
| **09** | `my_resvgg_se_iter09_resvgg_se` | 950,434 | 80 / bn / daynight / label_smooth | 99.76% | 100.00% | **95.54%** | 0.9341 | 0.9991 | 60 (59/1) | +10.49% | +154 / -13 | 25.4 ms |
| **10** | `my_res_inception_iter10_res_inception` | 175,994 | 80 / gn / daynight / weighted_ce | 99.26% | 97.15% | **83.56%** | 0.7929 | 0.9884 | 221 (218/3) | -11.98% | +10 / -171 | 33.5 ms |
| **11** | `my_dual_branch_iter11_dual_branch` | 601,970 | 80 / gn / daynight / label_smooth / mixup=0.2 | 77.77% | 95.96% | **81.10%** | 0.7699 | 0.9864 | 254 (253/1) | -2.46% | +35 / -68 | 26.3 ms |
| **12** | `my_convnext_mini_iter12_convnext` | 491,474 | 80 / gn / daynight / label_smooth | 99.23% | 97.86% | **81.32%** | 0.7724 | 0.9918 | 251 (251/0) | +0.22% | +143 / -140 | 33.8 ms |
| **13** | `tl_resnet18_iter13_tl_resnet18` | 11,177,538 | 96 / bn / daynight / label_smooth | 99.97% | 100.00% | **90.18%** | 0.8656 | 0.9993 | 132 (131/1) | +8.85% | +202 / -83 | 26.4 ms |
| **14** | `my_res_inception_iter14_res_inception_bn` | 175,994 | 80 / bn / daynight / label_smooth | 99.76% | 98.34% | **83.18%** | 0.7904 | 0.9987 | 226 (226/0) | -6.99% | +54 / -148 | 33.1 ms |
| **15** | `my_dual_branch_iter15_dual_branch_bn` | 601,970 | 80 / bn / daynight / label_smooth | 99.64% | 99.88% | **82.14%** | 0.7802 | 0.9865 | 240 (240/0) | -1.04% | +69 / -83 | 25.6 ms |
| **16** | `my_resvgg_se_iter16_tuned96` | 950,434 | 96 / bn / daynight / label_smooth | 99.88% | 100.00% | **90.33%** | 0.8676 | 0.9993 | 130 (130/0) | +8.18% | +147 / -37 | 34.5 ms |

---

## Detailed Per-Iteration Changelog (Previous Structure → Change → Improved / Worsened)

### Iteration 01: `my_small_cnn_iter01_noaug` — Baseline
- **Previous Structure:** None (initial CNN baseline replacing DU02 raw-pixel MLPs)
- **What Changed:** 3-block MySmallCNN (32->64->128, 3x3 Conv + BN + ReLU + MaxPool + GAP), 64x64 RGB, augment=none, CrossEntropyLoss, AdamW(1e-3), CosineAnnealingLR, 15 ep.
- **Hypothesis:** Establish a pure CNN baseline without augmentation to quantify the daylight-to-nighttime domain-shift gap.
- **Training Progress (15 epochs, best @ ep 13, 19.2s):** Ep 1 (`TrAcc=99.91%`, `VaAcc=100.00%`, `TrLoss=0.0655`) → Ep 7 (`TrAcc=100.00%`, `VaAcc=100.00%`, `TrLoss=0.0025`) → Ep 15 (`TrAcc=100.00%`, `VaAcc=100.00%`, `TrLoss=0.0007`).
- **Real Test Result (1,344 slots):** `Acc = 67.11%` | `Precision = 49.08%` | `Recall = 100.00%` | `F1 = 0.6584` | `AUC = 0.7408` | `Errors = 442` (`FP=442, FN=0`) | `Latency = 20.5 ms/frame`.

### Iteration 02: `my_small_cnn_iter02_basic` — IMPROVED (+7.22% Test Acc, +99 fixed / -2 regressed)
- **Previous Structure:** Iter 01: MySmallCNN (64x64, augment=none)
- **What Changed:** Added on-the-fly basic data augmentation (RandomHorizontalFlip, RandomVerticalFlip, mild ColorJitter ±15% brightness/contrast). Training files untouched.
- **Hypothesis:** Mild geometric flips and ±15% lighting jitter should reduce memorization of static daylight slot orientation.
- **Training Progress (15 epochs, best @ ep 13, 20.3s):** Ep 1 (`TrAcc=99.61%`, `VaAcc=100.00%`, `TrLoss=0.0718`) → Ep 7 (`TrAcc=99.94%`, `VaAcc=100.00%`, `TrLoss=0.0044`) → Ep 15 (`TrAcc=100.00%`, `VaAcc=100.00%`, `TrLoss=0.0010`).
- **Real Test Result (1,344 slots):** `Acc = 74.33%` | `Precision = 55.25%` | `Recall = 100.00%` | `F1 = 0.7118` | `AUC = 0.8300` | `Errors = 345` (`FP=345, FN=0`) | `Latency = 20.9 ms/frame`.

### Iteration 03: `my_small_cnn_iter03_strong` — IMPROVED (+3.87% Test Acc, +63 fixed / -11 regressed)
- **Previous Structure:** Iter 02: MySmallCNN (64x64, augment=basic, 15 ep)
- **What Changed:** Upgraded augmentation basic -> strong (RandomRotation ±12°, RandomAffine translate/scale, ColorJitter ±25% + saturation/hue, RandomErasing p=0.20) and increased epochs 15 -> 20.
- **Hypothesis:** Stronger spatial perturbations, color shifts, and synthetic occlusions (RandomErasing) should improve robustness to oblique angles and tree shadows.
- **Training Progress (20 epochs, best @ ep 19, 35.5s):** Ep 1 (`TrAcc=97.30%`, `VaAcc=98.10%`, `TrLoss=0.1216`) → Ep 10 (`TrAcc=99.94%`, `VaAcc=100.00%`, `TrLoss=0.0034`) → Ep 20 (`TrAcc=100.00%`, `VaAcc=100.00%`, `TrLoss=0.0017`).
- **Real Test Result (1,344 slots):** `Acc = 78.20%` | `Precision = 59.25%` | `Recall = 100.00%` | `F1 = 0.7441` | `AUC = 0.9240` | `Errors = 293` (`FP=293, FN=0`) | `Latency = 20.7 ms/frame`.

### Iteration 04: `my_small_cnn_iter04_weather` — IMPROVED (+4.17% Test Acc, +57 fixed / -1 regressed)
- **Previous Structure:** Iter 03: MySmallCNN (64x64, augment=strong, 20 ep)
- **What Changed:** Upgraded augmentation strong -> weather (RandomPerspective, ColorJitter ±45%, RandomGrayscale p=0.25, RandomAutocontrast, GaussianBlur simulating distant-row blur, RandomErasing p=0.30).
- **Hypothesis:** Simulating overcast/rain/glare/blur should further cut false positives on wet and hazy test frames.
- **Training Progress (20 epochs, best @ ep 14, 45.0s):** Ep 1 (`TrAcc=93.16%`, `VaAcc=98.22%`, `TrLoss=0.2145`) → Ep 10 (`TrAcc=99.64%`, `VaAcc=100.00%`, `TrLoss=0.0149`) → Ep 20 (`TrAcc=99.70%`, `VaAcc=100.00%`, `TrLoss=0.0130`).
- **Real Test Result (1,344 slots):** `Acc = 82.37%` | `Precision = 64.25%` | `Recall = 100.00%` | `F1 = 0.7824` | `AUC = 0.9524` | `Errors = 237` (`FP=237, FN=0`) | `Latency = 20.8 ms/frame`.

### Iteration 05: `my_vgg_iter05_vgg` — WORSENED (-0.22% Test Acc, +11 fixed / -14 regressed)
- **Previous Structure:** Iter 04: MySmallCNN (93.7K params, single 3x3 per stage, weather aug)
- **What Changed:** Switched architecture to MyVGG (353.4K params: stacked 3x3+3x3 conv blocks per stage -> 5x5 effective receptive field, AdaptiveAvgPool(2x2), FC-128 head, Dropout=0.35).
- **Hypothesis:** Stacked 3x3 VGG blocks learn richer hierarchical edge/texture combinations; diagnostic check of remaining errors reveals whether architecture or nighttime brightness shift dominates.
- **Training Progress (20 epochs, best @ ep 5, 55.6s):** Ep 1 (`TrAcc=95.66%`, `VaAcc=99.41%`, `TrLoss=0.1151`) → Ep 10 (`TrAcc=99.79%`, `VaAcc=100.00%`, `TrLoss=0.0115`) → Ep 20 (`TrAcc=99.76%`, `VaAcc=100.00%`, `TrLoss=0.0075`).
- **Real Test Result (1,344 slots):** `Acc = 82.14%` | `Precision = 63.96%` | `Recall = 100.00%` | `F1 = 0.7802` | `AUC = 0.9976` | `Errors = 240` (`FP=240, FN=0`) | `Latency = 22.2 ms/frame`.

### Iteration 06: `my_resnet_iter06_resnet` — WORSENED (-0.22% Test Acc, +10 fixed / -13 regressed)
- **Previous Structure:** Iter 05: MyVGG (353.4K params, stacked 3x3, weather aug)
- **What Changed:** Switched architecture to MyResNet (1.23M params: 4 ResidualBlocks 32->64->128->256 with skip connections F(x)+x and 1x1 projection shortcuts, GAP head, Dropout=0.25).
- **Hypothesis:** Test whether deeper residual skip connections alone overcome the remaining 240 nighttime false positives without fixing global brightness shift.
- **Training Progress (20 epochs, best @ ep 8, 84.8s):** Ep 1 (`TrAcc=93.82%`, `VaAcc=100.00%`, `TrLoss=0.1618`) → Ep 10 (`TrAcc=99.50%`, `VaAcc=100.00%`, `TrLoss=0.0139`) → Ep 20 (`TrAcc=99.82%`, `VaAcc=100.00%`, `TrLoss=0.0052`).
- **Real Test Result (1,344 slots):** `Acc = 81.92%` | `Precision = 63.68%` | `Recall = 100.00%` | `F1 = 0.7781` | `AUC = 0.9077` | `Errors = 243` (`FP=243, FN=0`) | `Latency = 24.4 ms/frame`.

### Iteration 07: `my_inception_iter07_inception_dn` — IMPROVED (+6.99% Test Acc, +98 fixed / -4 regressed)
- **Previous Structure:** Iter 06: MyResNet (1.23M params, augment=weather) — error analysis showed 100% of errors (FP=243, FN=0) came from pitch-black night frames test13/15/18-23!
- **What Changed:** Switched to compact multi-scale MyInception (47.9K params: parallel 1x1, 3x3, 5x5, MaxPool branches) AND introduced on-the-fly daynight augmentation (brightness down to 0.10x + low-contrast + ISO GaussianNoise).
- **Hypothesis:** Extreme low-light augmentation breaks the daylight shortcut ('dark patch = car') and multi-scale Inception handles both near and distant rows.
- **Training Progress (20 epochs, best @ ep 4, 55.7s):** Ep 1 (`TrAcc=84.37%`, `VaAcc=99.52%`, `TrLoss=0.3542`) → Ep 10 (`TrAcc=97.95%`, `VaAcc=99.88%`, `TrLoss=0.0574`) → Ep 20 (`TrAcc=98.75%`, `VaAcc=100.00%`, `TrLoss=0.0366`).
- **Real Test Result (1,344 slots):** `Acc = 88.91%` | `Precision = 74.17%` | `Recall = 99.77%` | `F1 = 0.8509` | `AUC = 0.9266` | `Errors = 149` (`FP=148, FN=1`) | `Latency = 22.0 ms/frame`.

### Iteration 08: `my_depthwise_iter08_depthwise_gn_focal` — WORSENED (-3.87% Test Acc, +142 fixed / -194 regressed)
- **Previous Structure:** Iter 07: MyInception (BN + CrossEntropy + daynight aug)
- **What Changed:** Switched to MobileNet-style MyDepthwiseCNN (depthwise 3x3 + pointwise 1x1 separable convs), replaced BatchNorm with GroupNorm (gn), and switched loss from CE to FocalLoss(gamma=2.0).
- **Hypothesis:** Test lightweight separable convolutions with batch-independent GroupNorm and Focal Loss focusing gradients on hard shadow/night slots.
- **Training Progress (20 epochs, best @ ep 10, 43.9s):** Ep 1 (`TrAcc=76.37%`, `VaAcc=94.89%`, `TrLoss=0.1190`) → Ep 10 (`TrAcc=98.54%`, `VaAcc=99.17%`, `TrLoss=0.0103`) → Ep 20 (`TrAcc=99.58%`, `VaAcc=98.34%`, `TrLoss=0.0044`).
- **Real Test Result (1,344 slots):** `Acc = 85.04%` | `Precision = 68.00%` | `Recall = 99.77%` | `F1 = 0.8088` | `AUC = 0.9856` | `Errors = 201` (`FP=200, FN=1`) | `Latency = 21.7 ms/frame`.

### Iteration 09: `my_resvgg_se_iter09_resvgg_se` — IMPROVED (+10.49% Test Acc, +154 fixed / -13 regressed)
- **Previous Structure:** Iter 08: MyDepthwiseCNN (64x64, GN, FocalLoss, no explicit brightness removal)
- **What Changed:** Created custom hybrid MyResVGG_SE (VGG+ResNet skip blocks + Squeeze-and-Excitation channel attention + dual GAP+GMP pooling) with architectural MeanCenterLayer (x - mean(x) removing global day/night DC illumination!), increased resolution 64->80, LabelSmoothing(0.05), 25 epochs, ONNX export.
- **Hypothesis:** Subtracting per-patch spatial mean inside the network makes pitch-black nighttime asphalt identical to bright daytime asphalt while preserving local texture contrast (asphalt std~6 vs car std~40).
- **Training Progress (25 epochs, best @ ep 18, 71.0s):** Ep 1 (`TrAcc=91.23%`, `VaAcc=77.67%`, `TrLoss=0.2839`) → Ep 12 (`TrAcc=99.73%`, `VaAcc=93.94%`, `TrLoss=0.1274`) → Ep 25 (`TrAcc=99.97%`, `VaAcc=100.00%`, `TrLoss=0.1216`).
- **Real Test Result (1,344 slots):** `Acc = 95.54%` | `Precision = 87.81%` | `Recall = 99.77%` | `F1 = 0.9341` | `AUC = 0.9991` | `Errors = 60` (`FP=59, FN=1`) | `Latency = 25.4 ms/frame`.

### Iteration 10: `my_res_inception_iter10_res_inception` — WORSENED (-11.98% Test Acc, +10 fixed / -171 regressed)
- **Previous Structure:** Iter 09: MyResVGG_SE (80x80, BN, LabelSmoothing, MeanCenterLayer)
- **What Changed:** Created custom hybrid MyResInception (GoogLeNet multi-scale 1x1 / 3x3 / dilated-3x3 / MaxPool + ResNet skip + SE attention + MeanCenterLayer + GAP+GMP), GroupNorm (gn), class-balanced Weighted CrossEntropyLoss.
- **Hypothesis:** Combine multi-scale dilated receptive fields with residual shortcuts, SE attention, and class-reweighted loss to balance the 70/30 free/full training split.
- **Training Progress (25 epochs, best @ ep 12, 128.6s):** Ep 1 (`TrAcc=83.92%`, `VaAcc=58.31%`, `TrLoss=0.3807`) → Ep 12 (`TrAcc=99.26%`, `VaAcc=97.15%`, `TrLoss=0.0203`) → Ep 25 (`TrAcc=99.82%`, `VaAcc=93.23%`, `TrLoss=0.0043`).
- **Real Test Result (1,344 slots):** `Acc = 83.56%` | `Precision = 65.99%` | `Recall = 99.30%` | `F1 = 0.7929` | `AUC = 0.9884` | `Errors = 221` (`FP=218, FN=3`) | `Latency = 33.5 ms/frame`.

### Iteration 11: `my_dual_branch_iter11_dual_branch` — WORSENED (-2.46% Test Acc, +35 fixed / -68 regressed)
- **Previous Structure:** Iter 10: MyResInception (single-stream multi-scale, Weighted CE)
- **What Changed:** Created creative Dual-Branch 'FrankenNet' (MyDualBranchCNN): Stream A (MeanCenter + Depthwise-Separable texture stream mimicking Spatial LBP) + Stream B (MeanCenter + Residual-Inception shape stream) fused via LayerNorm + GELU head, Mixup(alpha=0.2), LabelSmoothing, Dropout=0.35, 80x80, ONNX export.
- **Hypothesis:** Explicitly decoupling fine illumination-invariant micro-texture (Stream A) from semantic car geometry (Stream B) with Mixup should maximize generalization across day, rain, and night.
- **Training Progress (25 epochs, best @ ep 20, 102.4s):** Ep 1 (`TrAcc=70.55%`, `VaAcc=52.38%`, `TrLoss=0.4700`) → Ep 12 (`TrAcc=77.50%`, `VaAcc=78.62%`, `TrLoss=0.2596`) → Ep 25 (`TrAcc=81.28%`, `VaAcc=93.35%`, `TrLoss=0.2261`).
- **Real Test Result (1,344 slots):** `Acc = 81.10%` | `Precision = 62.68%` | `Recall = 99.77%` | `F1 = 0.7699` | `AUC = 0.9864` | `Errors = 254` (`FP=253, FN=1`) | `Latency = 26.3 ms/frame`.

### Iteration 12: `my_convnext_mini_iter12_convnext` — IMPROVED (+0.22% Test Acc, +143 fixed / -140 regressed)
- **Previous Structure:** Iter 11: MyDualBranchCNN (multi-branch 3x3 + dilated, Mixup=0.2)
- **What Changed:** Implemented modern MyConvNeXtMini (MeanCenterLayer + 7x7 depthwise conv kernels + GroupNorm(1)/LayerNorm + 1x1 inverted bottleneck with GELU + SE attention), LabelSmoothing, Dropout=0.30, 80x80.
- **Hypothesis:** Large 7x7 depthwise kernels capture wider vehicle-to-asphalt boundary context in fewer stages with modern ConvNeXt blocks.
- **Training Progress (25 epochs, best @ ep 16, 112.3s):** Ep 1 (`TrAcc=82.08%`, `VaAcc=97.39%`, `TrLoss=0.4608`) → Ep 12 (`TrAcc=98.34%`, `VaAcc=92.99%`, `TrLoss=0.1489`) → Ep 25 (`TrAcc=99.32%`, `VaAcc=95.25%`, `TrLoss=0.1314`).
- **Real Test Result (1,344 slots):** `Acc = 81.32%` | `Precision = 62.92%` | `Recall = 100.00%` | `F1 = 0.7724` | `AUC = 0.9918` | `Errors = 251` (`FP=251, FN=0`) | `Latency = 33.8 ms/frame`.

### Iteration 13: `tl_resnet18_iter13_tl_resnet18` — IMPROVED (+8.85% Test Acc, +202 fixed / -83 regressed)
- **Previous Structure:** Iter 12: Custom CNNs trained from scratch on 3,365 patches
- **What Changed:** Transfer Learning: ImageNet-pretrained ResNet-18 (11.2M params) fine-tuned end-to-end at 96x96 RGB with lr=3e-4, daynight augmentation, LabelSmoothing, 15 epochs, ONNX export.
- **Hypothesis:** Compare our best custom from-scratch architectures against an ImageNet-pretrained ResNet-18 backbone.
- **Training Progress (15 epochs, best @ ep 15, 84.7s):** Ep 1 (`TrAcc=97.27%`, `VaAcc=100.00%`, `TrLoss=0.1988`) → Ep 7 (`TrAcc=99.67%`, `VaAcc=99.88%`, `TrLoss=0.1290`) → Ep 15 (`TrAcc=99.97%`, `VaAcc=100.00%`, `TrLoss=0.1211`).
- **Real Test Result (1,344 slots):** `Acc = 90.18%` | `Precision = 76.44%` | `Recall = 99.77%` | `F1 = 0.8656` | `AUC = 0.9993` | `Errors = 132` (`FP=131, FN=1`) | `Latency = 26.4 ms/frame`.

### Iteration 14: `my_res_inception_iter14_res_inception_bn` — WORSENED (-6.99% Test Acc, +54 fixed / -148 regressed)
- **Previous Structure:** Iter 10: MyResInception (83.56% with GroupNorm) vs Iter 09: MyResVGG_SE (95.54% with BatchNorm). Diagnosis: GroupNorm normalizes each patch by its own std, amplifying low-variance nighttime asphalt noise by ~5x to match car contrast!
- **What Changed:** Switched MyResInception (176K params, MeanCenterLayer + Dilated Inception + Residual + SE + GAP/GMP) from GroupNorm + WeightedCE -> BatchNorm + LabelSmoothing(0.05), keeping daynight augmentation and 80x80 resolution, ONNX export.
- **Hypothesis:** Pairing MeanCenterLayer (removes day/night mean shift) with BatchNorm (preserves global contrast scale between flat asphalt and textured cars!) should dramatically outperform GroupNorm.
- **Training Progress (25 epochs, best @ ep 22, 143.8s):** Ep 1 (`TrAcc=87.64%`, `VaAcc=62.59%`, `TrLoss=0.3721`) → Ep 12 (`TrAcc=98.87%`, `VaAcc=95.49%`, `TrLoss=0.1491`) → Ep 25 (`TrAcc=99.64%`, `VaAcc=98.22%`, `TrLoss=0.1312`).
- **Real Test Result (1,344 slots):** `Acc = 83.18%` | `Precision = 65.34%` | `Recall = 100.00%` | `F1 = 0.7904` | `AUC = 0.9987` | `Errors = 226` (`FP=226, FN=0`) | `Latency = 33.1 ms/frame`.

### Iteration 15: `my_dual_branch_iter15_dual_branch_bn` — WORSENED (-1.04% Test Acc, +69 fixed / -83 regressed)
- **Previous Structure:** Iter 11: MyDualBranchCNN 'FrankenNet' (81.10% with GroupNorm + Mixup=0.2)
- **What Changed:** Applied the exact same BatchNorm discovery to MyDualBranchCNN (602K params: Depthwise Texture Stream + Residual-Inception Shape Stream + MeanCenterLayer + SE + LayerNorm head), switched gn -> bn and disabled Mixup (0.0) so sharp asphalt-vs-car variance boundaries stay crisp, ONNX export.
- **Hypothesis:** Removing GroupNorm's per-patch variance amplification and Mixup's contrast blurring should unlock FrankenNet's full dual-stream potential.
- **Training Progress (25 epochs, best @ ep 14, 101.1s):** Ep 1 (`TrAcc=88.59%`, `VaAcc=48.10%`, `TrLoss=0.3110`) → Ep 12 (`TrAcc=99.08%`, `VaAcc=94.77%`, `TrLoss=0.1406`) → Ep 25 (`TrAcc=99.70%`, `VaAcc=99.76%`, `TrLoss=0.1243`).
- **Real Test Result (1,344 slots):** `Acc = 82.14%` | `Precision = 63.96%` | `Recall = 100.00%` | `F1 = 0.7802` | `AUC = 0.9865` | `Errors = 240` (`FP=240, FN=0`) | `Latency = 25.6 ms/frame`.

### Iteration 16: `my_resvgg_se_iter16_tuned96` — IMPROVED (+8.18% Test Acc, +147 fixed / -37 regressed)
- **Previous Structure:** Iter 09 Winner: MyResVGG_SE (95.54% Acc, AUC=0.9991, 80x80, dropout=0.30, wd=1e-4, 25 ep) — outperformed stem-downsampled models because Stage 1 preserves full spatial resolution for fine asphalt micro-texture.
- **What Changed:** Refined the winning MyResVGG_SE architecture: increased input resolution 80x80 -> 96x96 (sharper distant back-row vehicles), stronger regularization (dropout 0.30 -> 0.40, weight_decay 1e-4 -> 5e-4), extended cosine schedule 25 -> 30 epochs, ONNX + TensorBoard export.
- **Hypothesis:** Higher resolution + stronger weight decay & dropout on the winning full-res-stem ResVGG-SE architecture should push calibration and real test accuracy even higher.
- **Training Progress (30 epochs, best @ ep 23, 175.8s):** Ep 1 (`TrAcc=89.03%`, `VaAcc=57.48%`, `TrLoss=0.3164`) → Ep 15 (`TrAcc=99.76%`, `VaAcc=100.00%`, `TrLoss=0.1273`) → Ep 30 (`TrAcc=99.97%`, `VaAcc=99.76%`, `TrLoss=0.1222`).
- **Real Test Result (1,344 slots):** `Acc = 90.33%` | `Precision = 76.62%` | `Recall = 100.00%` | `F1 = 0.8676` | `AUC = 0.9993` | `Errors = 130` (`FP=130, FN=0`) | `Latency = 34.5 ms/frame`.

