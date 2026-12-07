# DU02 — Neural Networks (PyTorch MLP) / Neuronové sítě (PyTorch MLP) (4p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> See also the [Master Theory & Architecture Guide](../README.md) for deep explanations of `Linear`, `BatchNorm1d`, `ReLU`, `Dropout`, `Adam`, `AdamW`, `SGD`, `CrossEntropyLoss`, and `ReduceLROnPlateau`.

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
This homework explores **standard feedforward neural networks (Multi-Layer Perceptrons — MLPs, NO CNNs)** in PyTorch for parking lot occupancy classification, comparing **two fundamentally different paradigms**:
1. **Feature-based MLPs (taking engineered descriptors from DU01 as input):** Spatial LBP (`160-D`), Haar-like (`150-D`), HOG (`1,764-D`), and Combined LBP+HOG+Canny (`1,926-D`), standardized with `StandardScaler`.
2. **Raw-pixel MLPs (flattening `48×48` RGB/Grayscale images directly into a 1D vector):** Linear baseline, `C03 Model_1`, `MLP_Medium` (Gray/RGB/Aug), and `MLP_Deep` (with `BatchNorm1d` + `Dropout`).

### 2. Architectures (`DU02/src/models.py`)

| Architecture | Input Representation | Hidden Layers | Regularization / Norm | Optimizer |
| :--- | :--- | :--- | :--- | :--- |
| `LinearClassifier` | Raw `48×48×3` (`6,912-D`) | None (Logistic Regression) | Weight decay `1e-4` | SGD (mom=0.9) |
| `Model_1` (from C03) | Raw `48×48×3` (`6,912-D`) | `Linear(64) → ReLU` | Weight decay `1e-4` | Adam |
| `MLP_Medium` | Raw `48×48` Gray/RGB | `128 → 64` (`ReLU`) | `Dropout(0.2 / 0.1)` | Adam |
| `MLP_Deep` | Raw `48×48×3` (`6,912-D`) | `256 → 128 → 32` (`ReLU`) | `BatchNorm1d`, `Dropout(0.3)` | AdamW |
| `Model_0` (from C03) | Spatial LBP (`160-D`) | `64 → 32` (`ReLU`) | `Dropout(0.2 / 0.1)` | Adam |
| **`Model_0_BN`** | **LBP / HOG / Haar / Combined** | `128 → 64` or `64 → 32` (`ReLU`) | **`BatchNorm1d`, `Dropout(0.25–0.35)`** | **AdamW** |

All models are trained for **15 epochs** on AMD ROCm GPU with `CrossEntropyLoss`, `ReduceLROnPlateau(mode="max", factor=0.5, patience=2)` monitoring validation F1, and best-checkpoint restoration.

### 3. Benchmark Results (Validation vs. 1,344 Real Test Slots)

| Rank | Model File | Input Features (No CNN) | Val Acc | Test Acc | Precision | Recall | Test F1 | ROC-AUC | Latency/Frame |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`mlp_lbp_bn.pt`** | **Spatial LBP (160-D) + BN + AdamW** | 100.00% | **98.51%** | **98.56%** | 96.71% | **0.9763** | 0.9966 | 81.5 ms (12.3 FPS) |
| **2** | `c03_model0_lbp.pt` | Spatial LBP (160-D) `Model_0` | 100.00% | 97.17% | **99.24%** | 91.78% | 0.9537 | 0.9908 | 81.3 ms (12.3 FPS) |
| **3** | `mlp_haar.pt` | Haar-like (150-D) + BN + AdamW | 99.88% | 96.21% | 91.76% | 96.71% | 0.9417 | 0.9930 | **16.7 ms (59.9 FPS)** |
| **4** | `mlp_lbp_hog_edge.pt` | Combined LBP+HOG+Canny (1926-D) | 100.00% | 90.25% | 76.58% | **99.77%** | 0.8665 | **0.9985** | 127.4 ms (7.8 FPS) |
| **5** | `mlp_hog.pt` | HOG (1764-D) + BN + AdamW | 100.00% | 77.08% | 58.04% | **100.00%** | 0.7345 | 0.9612 | 48.5 ms (20.6 FPS) |
| 6 | `mlp_deep_rgb.pt` | Raw RGB `48×48` Deep MLP | 100.00% | 66.59% | 48.67% | 98.83% | 0.6522 | 0.7972 | 18.8 ms (53.3 FPS) |
| 7 | `linear_baseline.pt` | Raw RGB `48×48` Linear | 99.41% | 69.79% | 51.42% | 84.98% | 0.6407 | 0.8651 | 18.7 ms (53.6 FPS) |
| 8 | `mlp_medium_rgb.pt` | Raw RGB `48×48` MLP (128→64) | 99.88% | 64.43% | 47.09% | 98.59% | 0.6373 | 0.7362 | 18.8 ms (53.3 FPS) |
| 9 | `mlp_medium_rgb_aug.pt` | Raw RGB `48×48` MLP + Basic Aug | 100.00% | 63.32% | 46.31% | 98.83% | 0.6307 | 0.7540 | 18.8 ms (53.3 FPS) |
| 10 | `c03_model1_small.pt` | Raw RGB `48×48` `Model_1` (64) | 99.64% | 64.88% | 47.29% | 94.37% | 0.6301 | 0.7369 | 18.7 ms (53.6 FPS) |
| 11 | `mlp_medium_gray.pt` | Raw Gray `48×48` MLP (128→64) | 99.76% | 60.86% | 44.68% | 98.59% | 0.6149 | 0.7091 | **16.3 ms (61.2 FPS)** |

### 4. Key Insights
- **Feature-based MLPs crush raw-pixel MLPs:** `mlp_lbp_bn.pt` hits **98.51% test accuracy (`F1 = 0.9763`, `AUC = 0.9966`)** — even surpassing the best DU01 Random Forest (`97.99%`)! Similarly, `mlp_haar.pt` reaches **96.21%** at nearly **60 FPS** (outperforming DU01 Haar RF at `93.15%`).
- **Why HOG MLP & Combined MLP have high AUC (`0.961–0.999`) but lower default-threshold accuracy (`77–90%`):** Under wet asphalt & shadow domain shift, HOG feature norms shift upward so probabilities skew toward `occupied` (100% recall, lower precision). Their ranking ability (`AUC = 0.9985` for Combined!) is still extraordinarily strong.
- **Why raw-pixel MLPs collapse (`99.8%` Val → `61–70%` Test):** Flattening an image binds a separate weight to every `(x, y)` coordinate — zero translation invariance and total sensitivity to global lighting/rain shifts. This directly motivates **Convolutional Neural Networks in DU03**.

### 5. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU02/train.py --epochs 15          # Train all 11 MLPs (feature-based + raw pixel)
python DU02/test.py                       # Evaluate on 1,344 test slots -> DU02/results/
python parking_explorer.py --model DU02/models/
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
Tento úkol se zaměřuje na **klasické dopředné neuronové sítě (MLP — vícevrstvé perceptrony, BEZ konvolučních vrstev)** v PyTorch a porovnává dva zásadně odlišné přístupy:
1. **Příznakové MLP (vstupem jsou extrahované příznaky z DU01):** Spatial LBP (`160-D`), Haar-like (`150-D`), HOG (`1 764-D`) a kombinace LBP+HOG+Canny (`1 926-D`) standardizované přes `StandardScaler`.
2. **MLP nad syrovými pixely (`Flatten` z `48×48` RGB/šedotónu):** `LinearClassifier`, `Model_1` z C03, `MLP_Medium` (Gray/RGB/Aug) a `MLP_Deep` (`BatchNorm1d` + `Dropout`).

### 2. Použité vrstvy a trénovací mechanismy
- **`nn.Linear(in, out)`:** Plně propojená afinní transformace $\mathbf{y} = \mathbf{W}\mathbf{x} + \mathbf{b}$.
- **`nn.BatchNorm1d`:** Normalizuje aktivace v dávce (průměr 0, rozptyl 1) a stabilizuje gradienty — u `mlp_lbp_bn.pt` zvýšil testovací přesnost z `97.17 %` na **`98.51 %`** (`+1.34 %`).
- **`nn.ReLU`:** Nelinearita $\max(0, x)$ zabraňující saturaci kladných gradientů.
- **`nn.Dropout(p)`:** Náhodné vypínání části neuronů během tréninku proti přeučení (ko-adaptaci vah).
- **Optimalizátory (`SGD`, `Adam`, `AdamW`) + `ReduceLROnPlateau`:** Při stagnaci validační F1 po 2 epochy automaticky zmenší učící krok na polovinu (`factor=0.5`).

### 3. Hlavní zjištění z testovacího benchmarku (1 344 míst)
- **Vítěz DU02 (`mlp_lbp_bn.pt`):** **98.51 % Test Acc, F1 = 0.9763, AUC = 0.9966** — překonává všechny klasické modely z DU01 (včetně `rf_lbp_n100.joblib` s `97.99 %`).
- **Nejrychlejší přesný model (`mlp_haar.pt`):** **96.21 % Test Acc** při latenci pouhých **16.7 ms/snímek (59.9 FPS)** — o `+3.06 %` lepší než Haar Random Forest z DU01.
- **HOG MLP (`77.08 %`, AUC `0.9612`) a Kombinovaný LBP+HOG+Canny MLP (`90.25 %`, AUC `0.9985`):** Dosahují téměř 100% recallu (nepřehlédnou žádné auto), ale vlivem doménového posunu gradientů na mokrém asfaltu produkují falešné poplachy při pevném prahu `0.5`.
- **Propad MLP na syrových pixelech (`99.8 %` Val → `61–70 %` Test):** Plně propojená síť si zapamatuje konkrétní pozice pixelů a osvětlení trénovací sady; neumí sdílet filtry napříč prostorem. To je přímá motivace pro **konvoluční sítě (CNN) v DU03**.

### 4. Spuštění
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU02/train.py --epochs 15
python DU02/test.py
python parking_explorer.py --model DU02/models/
```
