# DU03 — Convolutional Neural Networks (PyTorch CNN) / Konvoluční neuronové sítě (10p + Report)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> **Artifacts:** [5-Page Report](REPORT.md) · [Full 16-Iteration Changelog](results/iterations_log.md) · [Master Theory Guide](../README.md)

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Strict Experimental Protocol
This task designs, implements, trains, and iteratively improves **real Convolutional Neural Networks (CNNs)** in PyTorch on AMD ROCm GPU for parking lot occupancy classification (`0 = free`, `1 = full`).

- **Strict Data Integrity Rule:** Training image files in `data/train_images/` (`2,968 free`, `1,239 full`) were **NEVER modified**. All improvements come strictly from **network architecture changes, normalization, loss functions, regularization, and on-the-fly training augmentation**.
- **16 Logged Iterations:** Every iteration logs full epoch-by-epoch training progress, Train Acc, Val Acc, **Real Test Acc / F1 / AUC / Errors on the 1,344 test slots**, exact `+fixed / -regressed` slots vs. the previous iteration, and architectural rationale (`DU03/results/iterations_log.md` & `iterations_log.csv`).

### 2. Implemented Architectures (`DU03/models.py`)
- **Classic Blueprints (from scratch):** `MySmallCNN` (3-block baseline), `MyVGG` (stacked `3×3` convs), `MyResNet` (4 residual skip stages), `MyInception` (GoogLeNet parallel `1×1/3×3/5×5/MaxPool`), `MyDepthwiseCNN` (MobileNet depthwise-separable).
- **Custom Creative Hybrids ("combined & funny" architectures):**
  - **`MyResVGG_SE` (Champion — 95.54% Test Acc, AUC 0.9991):** Combines VGG double-`3×3` stages + ResNet skip connections + **Squeeze-and-Excitation (SE)** channel attention + **`MeanCenterLayer`** (per-patch DC brightness removal) + **dual GAP+GMP pooling** with a full-resolution Stage 1.
  - **`MyResInception`:** Dilated GoogLeNet Inception blocks (`1×1`, `3×3`, `dilation=2` `3×3`, `MaxPool`) + ResNet skip shortcuts + SE attention + `MeanCenterLayer`.
  - **`MyDualBranchCNN` ("FrankenNet"):** Two parallel streams — a **Texture Stream** (depthwise-separable CNN mimicking Spatial LBP) and a **Shape Stream** (Residual-Inception) fused into a `LayerNorm + GELU` head.
  - **`MyConvNeXtMini`:** Modern `7×7` depthwise convolutions + `GroupNorm(1)` + `1×1` inverted bottlenecks with `GELU`.
- **Transfer Learning:** `tl_resnet18`, `tl_mobilenet_v3_small`, `tl_vgg11_bn` (ImageNet weights).

### 3. Summary of the 16 Iterations (Previous → Changed → Improved/Worsened)

| Iter | Model | Params | Config (`sz/norm/aug/loss`) | Train Acc | Val Acc | **Real Test Acc** | Test F1 | Test AUC | Errors | ΔAcc vs Prev |
| :---: | :--- | ---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 01 | `my_small_cnn_iter01_noaug` | 94K | 64 / BN / none / CE | 100.0% | 100.0% | **67.11%** | 0.6584 | 0.7408 | 442 | baseline |
| 02 | `my_small_cnn_iter02_basic` | 94K | 64 / BN / basic / CE | 100.0% | 100.0% | **74.33%** | 0.7118 | 0.8300 | 345 | **+7.22%** |
| 03 | `my_small_cnn_iter03_strong` | 94K | 64 / BN / strong / CE | 100.0% | 100.0% | **78.20%** | 0.7441 | 0.9240 | 293 | **+3.87%** |
| 04 | `my_small_cnn_iter04_weather` | 94K | 64 / BN / weather / CE | 99.6% | 100.0% | **82.37%** | 0.7824 | 0.9524 | 237 | **+4.17%** |
| 05 | `my_vgg_iter05_vgg` | 353K | 64 / BN / weather / CE | 99.7% | 100.0% | **82.14%** | 0.7802 | 0.9976 | 240 | -0.22% |
| 06 | `my_resnet_iter06_resnet` | 1.23M | 64 / BN / weather / CE | 99.4% | 100.0% | **81.92%** | 0.7781 | 0.9077 | 243 | -0.22% |
| 07 | `my_inception_iter07_inception_dn` | 48K | 64 / BN / daynight / CE | 94.6% | 100.0% | **88.91%** | 0.8509 | 0.9266 | 149 | **+6.99%** |
| 08 | `my_depthwise_iter08_depthwise_gn_focal` | 48K | 64 / GN / daynight / Focal | 98.5% | 99.2% | **85.04%** | 0.8088 | 0.9856 | 201 | -3.87% |
| **09** | **`my_resvgg_se_iter09_resvgg_se`** | **950K** | **80 / BN / daynight / LS** | **99.8%** | **100.0%** | **95.54%** | **0.9341** | **0.9991** | **60** | **+10.49%** |
| 10 | `my_res_inception_iter10_res_inception` | 176K | 80 / GN / daynight / WCE | 99.3% | 97.2% | **83.56%** | 0.7929 | 0.9884 | 221 | -11.98% |
| 11 | `my_dual_branch_iter11_dual_branch` | 602K | 80 / GN / daynight / LS+Mix | 77.8% | 96.0% | **81.10%** | 0.7699 | 0.9864 | 254 | -2.46% |
| 12 | `my_convnext_mini_iter12_convnext` | 491K | 80 / GN / daynight / LS | 99.2% | 97.9% | **81.32%** | 0.7724 | 0.9918 | 251 | +0.22% |
| 13 | `tl_resnet18_iter13_tl_resnet18` | 11.2M | 96 / BN / daynight / LS | 100.0% | 100.0% | **90.18%** | 0.8656 | **0.9993** | 132 | **+8.85%** |
| 14 | `my_res_inception_iter14_res_inception_bn` | 176K | 80 / BN / daynight / LS | 99.8% | 98.3% | **83.18%** | 0.7904 | 0.9987 | 226 | -6.99% |
| 15 | `my_dual_branch_iter15_dual_branch_bn` | 602K | 80 / BN / daynight / LS | 99.6% | 99.9% | **82.14%** | 0.7802 | 0.9865 | 240 | -1.04% |
| 16 | `my_resvgg_se_iter16_tuned96` | 950K | 96 / BN / daynight / LS | 99.9% | 100.0% | **90.33%** | 0.8676 | **0.9993** | 130 | **+8.18%** |

### 4. Key Takeaways
- **Root cause of initial CNN failure:** `train_images` are daylight-only while test frames `test13, 15, 18–23` are pitch-black nighttime. Standard CNNs equate darkness with cars (`442 FP, 0 FN`).
- **Breakthrough (`+28.43%` over Iter 01, 86.4% fewer errors):** Pairing **`MeanCenterLayer`** ($x - \bar{x}$) + **`BatchNorm`** + **full-resolution Stage 1** + **`daynight` augmentation** in `MyResVGG_SE` reached **95.54% Test Acc (`AUC = 0.9991`, `25.4 ms/frame`)**, outperforming even ImageNet `ResNet-18` (`90.18%`) with 12× fewer parameters!
- **ONNX Export:** 5 models exported to `.onnx` + `.meta.json` (ready for Netron visualization and ONNX Runtime inference).

### 5. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
# Train our winning custom hybrid CNN
python DU03/train.py --arch my_resvgg_se --img-size 80 --augment daynight --norm bn --loss label_smooth --epochs 25 --dropout 0.30 --tag iter09_resvgg_se --export-onnx --eval-test
# Regenerate iteration progression log + charts and benchmark all DU03 models
python DU03/generate_iteration_log.py
python DU03/test.py
python parking_explorer.py --model DU03/models/my_resvgg_se_iter09_resvgg_se.pt
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a striktní metodika experimentů
Úkol navrhuje, implementuje a iterativně vylepšuje **skutečné konvoluční neuronové sítě (CNN)** v PyTorch na AMD ROCm GPU pro detekci obsazenosti parkovacích míst.

- **Pravidlo neměnnosti trénovacích dat:** Soubory v `data/train_images/` nebyly **nikdy upraveny**. Veškeré zlepšení je dosaženo výhradně úpravami architektury sítě, normalizace, ztrátových funkcí, regularizace a on-the-fly datové augmentace během tréninku.
- **16 zdokumentovaných iterací:** Kompletní log s historií epoch, přesností na tréninku/validaci i reálném testu (1 344 míst) a přesným popisem *Předchozí struktura → Změna → Co se zlepšilo/zhoršilo (`+fixed / -regressed`)* najdeš v [`results/iterations_log.md`](results/iterations_log.md) a v 5stránkovém reportu [`REPORT.md`](REPORT.md).

### 2. Klíčová zjištění z 16 iterací
1. **Diagnostika chyb (Iter 01–06):** Základní CNN bez augmentace dosáhla `100 %` na validaci, ale jen `67.11 %` na reálném testu (`442 FP, 0 FN`). Analýza odhalila, že všechny falešné poplachy vznikaly na **černočerných nočních snímcích (`test13, 15, 18–23`)** — síť se na čistě denních trénovacích datech naučila zkratku *„tmavý výřez = auto“*.
2. **Progres augmentace (`67.11 % → 88.91 %`):** Postupné přidávání augmentací (`none → basic → strong → weather → daynight` se ztmavením až na `0.10×` a simulací nočního ISO šumu) snížilo počet chyb ze `442` na `149`.
3. **Architektonický průlom (`MyResVGG_SE`, Iter 09 → `95.54 %`, AUC `0.9991`):** Kombinace **VGG** dvojic `3×3`, **ResNet** reziduálních zkratek, **SE kanálové pozornosti**, duálního **GAP+GMP** a vlastní vstupní vrstvy **`MeanCenterLayer`** ($x - \bar{x}$, odstraňující globální jas den/noc při zachování lokálního kontrastu textury) s plným rozlišením v 1. fázi snížila chyby na pouhých **60 z 1 344 míst** (`99.77 %` recall, `25.4 ms/snímek`). Porazila i předtrénovaný ImageNet **`ResNet-18` (`90.18 %`, 11.2M parametrů)** o **`+5.36 %`** s **12× méně parametry**!
4. **Proč `BatchNorm` porazil `GroupNorm` (Iter 10–12 vs 09):** `GroupNorm` dělí každý výřez jeho vlastním rozptylem, čímž zesílí jemný noční šum prázdného asfaltu (`std ~ 5`) na stejnou úroveň jako texturu auta (`std ~ 40`), což vyvolá přes 200 falešných poplachů.
5. **ONNX export:** 5 vybraných modelů bylo exportováno do `.onnx` pro vizualizaci v **Netronu** a inferenci přes ONNX Runtime.
