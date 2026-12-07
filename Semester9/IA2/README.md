# IA2 — Image Analysis II: Master Guide, Benchmarks & Deep Learning Encyclopedia
# IA2 — Analýza obrazu II: Hlavní průvodce, výsledky a encyklopedie vrstev a tréninku

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> Complete experimental framework for all seven assignments (**DU01 – DU07**) of *Image Analysis II (ANO2 / IA2)* at VŠB-TUO, accelerated on **AMD ROCm GPU** (`torchAMD` conda environment).

---

<a name="english"></a>
## 🇬🇧 English

### 1. Environment & Quick Start

```bash
# Activate AMD ROCm PyTorch environment
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Download official datasets (core = 4,207 train patches + 24 test frames; yolo = 10 raw frames; gan = 3,887 car patches)
python data/download_data.py --only all

# Global benchmark across all trained models (DU01-DU07) -> results/comparison/
python compare_models.py --all

# Interactive visual inspector (supports .joblib, .pt, .onnx, .json & side-by-side A/B comparison)
python parking_explorer.py
python parking_explorer.py --compare DU03/models/my_resvgg_se_iter09_resvgg_se.pt DU04/models/hybrid_det_yolo11s_bottom_center_bc1280_my_resvgg_se_iter09_resvgg_se_gated_y11s_bc_resvgg_gated.json
```

---

### 2. Assignment Overview & Cross-DU Progression (1,344 Real Test Slots)

Every model across all assignments is evaluated on the exact same **24 full `1920×1080` surveillance frames (`1,344` ground-truth slots: `918 free`, `426 full`)** covering sunny daylight, rain/wet reflections, shadows, and **pitch-black nighttime** scenes:

| Assignment | Topic (Points) | Best Model / Approach | Real Test Acc | Test F1 | ROC-AUC | Errors (/1344) | Latency / Frame | Detailed README (EN + CZ) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **DU01** | Classical CV: Canny, Haar, HOG, LBP, Ensemble (6p) | `rf_lbp_n100.joblib` (Spatial LBP + RF 100) | **97.99%** | **0.9679** | 0.9956 | 27 | 192.1 ms | [DU01/README.md](DU01/README.md) · [REPORT](DU01/REPORT.md) |
| **DU02** | Standard Neural Nets (PyTorch MLP, No CNN) (4p) | `mlp_lbp_bn.pt` (Spatial LBP 160-D + BN MLP) | **98.51%** | **0.9763** | 0.9966 | 20 | 81.5 ms | [DU02/README.md](DU02/README.md) · [REPORT](DU02/REPORT.md) |
| **DU03** | Real CNNs — 16 Logged Iterations + Report (10p) | `my_resvgg_se_iter09_resvgg_se.pt` (Custom ResVGG+SE+MeanCenter) | **95.54%** | **0.9341** | **0.9991** | 60 | **25.4 ms** | [DU03/README.md](DU03/README.md) · [REPORT](DU03/REPORT.md) · [16-Iter Log](DU03/results/iterations_log.md) |
| **DU04** | Pretrained Detectors/Seg + Hybrid Fusion (5p) | **Gated Hybrid (`YOLO11s 1280 bc` + DU03 `MyResVGG_SE`)** | **98.81%** | **0.9815** | 0.9990 | **16** | **48.0 ms** | [DU04/README.md](DU04/README.md) |
| **DU05** | Custom YOLO Training Pipeline (5p) | Prepared code + 10 raw frames (`01.jpg`–`10.jpg`) ready for manual annotation & training | *ready* | — | — | — | — | [DU05/README.md](DU05/README.md) |
| **DU06** | Vision Transformer (ViT) in PyTorch (5p) | `my_vit_p4_scratch.pt` (Custom `MyViT`, `4×4` patches) | **94.87%** | **0.9249** | 0.9930 | 69 | **31.8 ms** | [DU06/README.md](DU06/README.md) |
| **DU07** | Car-Only DCGAN + DU03 CNN Testing (5p) | `dcgan_full.pt` (**99.9% accepted by DU03 CNN**, low-data A/B AUC `0.9917 → 0.9986`) | **99.9% realism** | — | **0.9986** | — | — | [DU07/README.md](DU07/README.md) |

---

### 3. Complete Layer Encyclopedia (How Every Layer Works & What It Does)

#### A. Classical Image Processing & Handcrafted Feature Extractors (`DU01`, `DU02`)
- **Perspective Rectification (`cv2.getPerspectiveTransform` + `cv2.warpPerspective`):** Computes a $3\times 3$ homography matrix mapping each skewed 4-corner parking polygon into a normalized top-down rectangular patch (`80×80`), compensating for oblique camera perspective.
- **Gaussian Blur + Canny Edge Detector (`EdgeExtractor`):** Smooths pixel noise with a Gaussian kernel, computes Sobel gradients, suppresses non-maximal ridge pixels, and applies dual-threshold hysteresis (`80 / 140`) to count vehicle structural edges.
- **Integral Image & Haar-like Features (`HaarExtractor`):** Precomputes prefix sums $II(x, y) = \sum_{x'\le x, y'\le y} I(x', y')$ so brightness differences between adjacent rectangular regions evaluate in $\mathcal{O}(1)$ time.
- **HOG — Histogram of Oriented Gradients (`HOGExtractor`):** Bins local gradient orientations (9 bins, $0^\circ\text{–}180^\circ$) inside `8×8` cells and applies `L2-Hys` block normalization over `2×2` cells to encode object silhouette shape.
- **Spatial LBP — Local Binary Patterns (`LBPExtractor`):** Thresholds $P=8$ circular neighbors against the center pixel ($R=1$), keeping only uniform micro-texture codes (10 bins) over a `4×4` grid (`160-D`). **Why it excels day & night:** it depends only on *relative* neighbor brightness, making it invariant to global illumination shifts.

#### B. Core Neural Network & Convolutional Layers (`DU02`, `DU03`, `DU06`, `DU07`)
- **`nn.Flatten()`:** Collapses spatial dimensions `(B, C, H, W)` into a 1D vector `(B, C·H·W)` for linear layers. On raw images (DU02), flattening destroys 2D spatial neighborhood structure and translation equivariance.
- **`nn.Linear(in_features, out_features)`:** Fully connected affine map $\mathbf{y} = \mathbf{W}\mathbf{x} + \mathbf{b}$. Combines extracted features into hidden representations or final class logits (`2` classes: Free / Full).
- **`nn.Conv2d(C_in, C_out, kernel_size, stride, padding, dilation, groups)`:**
  - Slides learned $k\times k$ filter banks across the 2D image with **weight sharing** — detecting edges, headlights, or windshields regardless of where they appear inside the slot (*translation equivariance*).
  - **`padding=1` with `3×3`:** Preserves spatial size `H×W`.
  - **`stride=2`:** Halves spatial resolution while learning how to downsample (used in ResNet, DepthwiseCNN, and DCGAN Discriminator).
  - **`dilation=2` (Atrous / Dilated Conv):** Inserts spaces between kernel weights so a `3×3` kernel covers a `5×5` receptive field with only 9 parameters (used in `MyResInception` and `DeepLabV3`'s ASPP!).
- **Depthwise-Separable Convolution (`DepthwiseSeparableConv` — MobileNet / `MyDepthwiseCNN` / `MyDualBranchCNN`):**
  - Splits a standard `3×3` conv into **(1) Depthwise Conv** (`groups=C_in`: one `3×3` spatial filter per channel) + **(2) Pointwise `1×1` Conv** (mixes information across channels). Reduces parameters and FLOPs by ~8–9×.
- **`nn.ConvTranspose2d` (Transposed Convolution — `DU07` DCGAN Generator):**
  - Learnable spatial upsampling that reverses strided convolution: expands a `1×1` latent vector step-by-step (`1×1 → 4×4 → 8×8 → 16×16 → 32×32 → 64×64`) to synthesize full RGB car images.
- **`nn.MaxPool2d(2)`:** Keeps the maximum activation in each `2×2` window — halves spatial dimensions, enlarges downstream receptive fields, and grants small-shift invariance.
- **Global Average Pooling (`nn.AdaptiveAvgPool2d((1,1))` — GAP) & Global Max Pooling (`GlobalMaxPool2d` — GMP):**
  - **GAP** averages each feature map `(C, H, W) → (C, 1, 1)`, dramatically cutting parameters vs. huge `Flatten + Linear` heads and allowing variable input sizes.
  - **GMP** extracts the *strongest* local activation per channel (e.g., a crisp headlight or edge anywhere in the slot). Concatenating `[GAP, GMP]` in `MyResVGG_SE` captures both overall texture density and peak object cues.
- **`MeanCenterLayer` (Custom Architectural Layer in `DU03`):**
  - Computes $x_{\text{out}} = x - \frac{1}{HW}\sum_{h,w} x_{h,w}$ per patch and channel. Eliminates the global day-vs-night brightness offset (day asphalt `175 ± 6` and pitch-black night asphalt `25 ± 5` both become `0 ± 5`) while preserving the texture contrast difference against vehicles (`0 ± 40`).

#### C. Normalization Layers (`BatchNorm`, `GroupNorm`, `InstanceNorm`, `LayerNorm`)
- **`nn.BatchNorm1d / BatchNorm2d`:** Normalizes each channel using the **mini-batch mean & variance** (during inference, uses exponential moving averages learned during training), followed by learnable scale $\gamma$ and shift $\beta$. Accelerates convergence and stabilizes gradients. *Key finding in DU03:* Paired with `MeanCenterLayer`, `BatchNorm` preserves the global contrast gap between smooth asphalt (`std ≈ 5`) and textured cars (`std ≈ 40`), enabling `MyResVGG_SE` to hit **95.54%**.
- **`nn.GroupNorm(G, C)`:** Normalizes groups of channels **within each single image** (batch-size independent). Great for small-batch detection/segmentation, *but* on day/night parking slots dividing each individual patch by its own `std` amplified dark empty asphalt noise by ~5×!
- **`nn.InstanceNorm2d`:** Special case of GroupNorm with $G=C$ (normalizes every channel of every single image independently); common in style transfer and domain adaptation.
- **`nn.LayerNorm`:** Normalizes across the feature dimension of **each token** independently (`DU06` Vision Transformer & `MyDualBranchCNN` head); standard in Transformers where sequence lengths and batch sizes vary.

#### D. Activation Functions
- **`ReLU` ($\max(0, x)$):** Fast, non-saturating for $x>0$, mitigates vanishing gradients in deep CNNs/MLPs.
- **`LeakyReLU(0.2)` ($\max(0.2x, x)$):** Keeps a small non-zero slope for negative inputs so the **DCGAN Discriminator** never suffers from dead neurons and always passes informative gradients back to the Generator.
- **`GELU` ($x \cdot \Phi(x)$):** Smooth probabilistic gating activation used in **Vision Transformers (`DU06`)** and **ConvNeXt (`DU03`)**.
- **`Sigmoid` ($\frac{1}{1+e^{-x}} \in (0, 1)$):** Produces channel attention gates in **`SEBlock`** and binary probabilities.
- **`Tanh` ($\in (-1, 1)$):** Final output activation of the **DCGAN Generator** matching `[-1, 1]` normalized training images.
- **`Softmax` ($\frac{e^{z_i}}{\sum_j e^{z_j}}$):** Converts raw 2-class logits into calibrated probabilities summing to 1.

#### E. Modern Architectural Blocks (`DU03`, `DU04`, `DU06`)
- **Residual Skip Connection (`ResidualBlock`: $\text{ReLU}(F(x) + \text{shortcut}(x))$):** Allows gradients to flow unimpeded through deep networks via an identity highway (with `1×1` conv projection when channels/stride change), eliminating deep-network degradation.
- **Inception Multi-Branch Block (`InceptionBlock` / `ResidualInceptionBlock`):** Processes features simultaneously through `1×1`, `3×3`, `5×5` (or dilated `3×3`), and `MaxPool` branches with `1×1` channel bottlenecks and concatenates outputs (`torch.cat`), capturing both distant small cars and close large cars.
- **Squeeze-and-Excitation Channel Attention (`SEBlock`):** Squeezes spatial maps via GAP, computes per-channel importance weights via `Linear → ReLU → Linear → Sigmoid`, and rescales channels (`x * w`) so informative car-feature channels are amplified and shadow/noise channels suppressed.
- **Vision Transformer Components (`DU06`):**
  - **`PatchEmbedding` (`Conv2d(k=P, s=P)`):** Chops an image into $N = (H/P)^2$ non-overlapping patch tokens.
  - **`[CLS]` Token & `pos_embed`:** Learnable global summary token + learnable 2D position encodings (since attention itself is permutation-equivariant).
  - **Multi-Head Self-Attention (`MultiheadAttention`):** Projects tokens into Queries ($Q$), Keys ($K$), and Values ($V$), computes $\text{Attention}(Q, K, V) = \text{softmax}\!\left(\frac{QK^\top}{\sqrt{d_k}}\right)V$ across parallel heads. Models global long-range relationships across the entire slot in one step, at $O(N^2)$ compute cost.
- **Detection & Segmentation Building Blocks (`DU04`, `DU05`):**
  - **FPN (Feature Pyramid Network):** Fuses high-resolution shallow maps with semantically rich deep maps to detect both tiny distant cars and close foreground cars.
  - **RPN + RoI Align (Faster R-CNN):** Proposes candidate anchor boxes and extracts aligned fixed-size feature crops per proposal for 2nd-stage classification & box regression.
  - **ASPP (DeepLabV3):** Parallel atrous convolutions at multiple dilation rates capturing multi-scale scene context for pixel-level segmentation.
  - **NMS (Non-Maximum Suppression):** Removes duplicate overlapping boxes keeping the highest-confidence detection.
  - **Geometric Slot Mapping (`common/geometry.py`):** Converts detections/masks into 56 slot probabilities via **IoS** (Intersection over Slot), **IoU**, or **`bottom_center`** (testing if the car's chassis at `y_ratio=0.72` lies inside the slot polygon to stop tall front-row cars from triggering back-row empty slots).

---

### 4. Training Mechanisms Encyclopedia (How Optimization, Regularization & Scheduling Work)

#### A. Optimizers (How Weights Are Updated)
- **SGD + Momentum (`momentum=0.9`):** Moves weights opposite the gradient while accumulating an exponential velocity buffer $v_t = \mu v_{t-1} + \nabla L$ to dampen oscillations and accelerate through flat valleys.
- **Adam (`betas=(0.9, 0.999)`):** Maintains per-parameter running estimates of both the 1st moment (mean gradient $m_t$) and 2nd moment (uncentered variance $v_t$), automatically adapting the step size for every weight.
- **AdamW (Decoupled Weight Decay — primary optimizer in DU02, DU03, DU06):** Standard Adam couples L2 penalty inside adaptive gradient scaling, weakening regularization on large-gradient weights. **AdamW** decouples weight decay directly as $\theta_t \leftarrow (1 - \eta \lambda)\theta_t - \eta \frac{\hat{m}_t}{\sqrt{\hat{v}_t}+\epsilon}$, yielding substantially better generalization in CNNs and Transformers.
- **DCGAN Adam (`lr=2e-4, betas=(0.5, 0.999)`):** Lowering $\beta_1$ from `0.9` to `0.5` reduces momentum memory in the non-stationary two-player minimax game between Generator and Discriminator, preventing training divergence.

#### B. Learning Rate Schedulers (Lowering Learning Rate Over Time)
- **`CosineAnnealingLR` (`DU03`, `DU07`):** Smoothly anneals the learning rate from $\eta_{\max}$ down toward $0$ following a half-cosine curve $\eta_t = \frac{1}{2}\eta_{\max}(1 + \cos(\frac{t}{T}\pi))$. Fast exploration early, ultra-fine convergence into wide, flat minima at the end.
- **Linear Warmup + Cosine Decay (`DU06` ViT):** Transformers have unstable early gradients when initialized randomly. Starting from a tiny LR and ramping linearly over the first `warmup_epochs=3` prevents early attention collapse before cosine decay takes over.
- **`ReduceLROnPlateau` (`DU02`):** Reactive scheduler that monitors validation F1 and halves the learning rate (`factor=0.5`) whenever validation fails to improve for `patience=2` consecutive epochs.

#### C. Loss Functions
- **`CrossEntropyLoss`:** Combines `LogSoftmax` + Negative Log-Likelihood $-\log p(y_{\text{true}})$; standard objective for classification.
- **Class-Weighted CrossEntropy (`weighted_ce`):** Multiplies each class loss inversely by class frequency (`free` 70% vs `full` 30%) so the minority class carries equal gradient weight.
- **Focal Loss ($\gamma = 2.0$):** Modulates cross-entropy by $(1 - p_t)^\gamma$, down-weighting already-easy daylight slots ($p_t \approx 0.99$) so gradients focus on hard ambiguous slots (shadows, glare, night).
- **Label Smoothing ($\epsilon = 0.05$):** Replaces hard one-hot targets `[0, 1]` with soft targets `[0.025, 0.975]`, preventing overconfident logits and improving calibration & generalization.
- **`BCEWithLogitsLoss` (`DU07` DCGAN):** Numerically stable binary cross-entropy combining `Sigmoid` + BCE for real vs. fake adversarial training.

#### D. Regularization, Stability & Generalization Techniques
- **Dropout (`nn.Dropout(p)`):** Randomly zeroes activations with probability $p$ during training (and scales remaining activations by $\frac{1}{1-p}$), preventing neuron co-adaptation like an implicit ensemble.
- **Weight Decay ($\lambda$):** Penalizes large weight magnitudes, favoring simpler, smoother decision boundaries.
- **On-the-Fly Data Augmentation (`none → basic → strong → weather → daynight`):** Transforms training images in memory on every epoch (flips, rotations, affine/perspective warps, extreme low-light `ColorJitter(0.10, 1.35)`, `RandomGrayscale`, `GaussianBlur`, ISO `AddGaussianNoise`, `RandomErasing` occlusions) **without ever altering training files on disk**.
- **Mixup (`Beta(α, α)`):** Blends random image pairs $\tilde{x} = \lambda x_i + (1-\lambda) x_j$ and their labels to enforce linear behavior between classes.
- **Gradient Norm Clipping (`clip_grad_norm_(params, 1.0)` — `DU06`):** Rescales gradients whenever their global L2 norm exceeds `1.0`, stopping exploding gradient spikes in Vision Transformers.
- **Transfer Learning (`--pretrained`, `--freeze-backbone`):** Reuses general visual filters learned on 1.2M ImageNet images (edges, textures, parts) and fine-tunes them at a lower LR (`2e-4 – 3e-4`) on parking data.
- **Best-Checkpoint Selection with `val_loss` Tie-Breaking:** Restores the epoch weights achieving highest validation F1 — and when validation F1 saturates at `1.0000`, breaks ties using lowest validation loss for maximum decision margin.
- **ONNX Export & Netron:** Exports PyTorch computation graphs to standard `.onnx` format for cross-runtime inference (`onnxruntime`) and interactive architecture inspection in Netron.

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Prostředí a rychlé spuštění
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python data/download_data.py --only all       # Stažení všech datasetů (core, yolo, gan)
python compare_models.py --all                # Globální benchmark všech modelů DU01-DU07
python parking_explorer.py                    # Interaktivní prohlížeč predikcí a A/B srovnání
```

### 2. Souhrn výsledků napříč všemi úkoly (DU01 – DU07, 1 344 testovacích míst)
- **DU01 (Klasické metody, 6b):** Vítěz `rf_lbp_n100.joblib` (**97.99 %**, `F1 = 0.9679`), `edge_canny_th400` (**96.95 %** za `22 ms`), `ensemble_best` (`AUC = 0.9997`, `Recall = 99.77 %`). → [DU01/README.md](DU01/README.md)
- **DU02 (Klasická NN / MLP bez CNN, 4b):** Příznakový MLP `mlp_lbp_bn.pt` (Spatial LBP + BatchNorm + AdamW) dosáhl **98.51 %** (`F1 = 0.9763`), `mlp_haar.pt` **96.21 %** při `60 FPS`, zatímco MLP nad syrovými pixely spadly z `99.8 %` val na `61–70 %` test. → [DU02/README.md](DU02/README.md)
- **DU03 (Skutečné CNN — 16 iterací + Report, 10b):** Od základní CNN bez augmentace (`67.11 %`, 442 chyb na nočních snímcích) přes `daynight` augmentaci až k vlastní hybridní síti **`MyResVGG_SE`** (`MeanCenterLayer` + VGG + ResNet + SE pozornost + duální GAP/GMP): **95.54 % Test Acc, F1 = 0.9341, AUC = 0.9991, jen 60 chyb (25.4 ms/snímek)** — porazila i předtrénovaný ImageNet `ResNet-18` (`90.18 %`) s **12× méně parametry**! → [DU03/README.md](DU03/README.md) · [REPORT](DU03/REPORT.md) · [Log 16 iterací](DU03/results/iterations_log.md)
- **DU04 (Detektory, segmentace a hybridní fúze, 5b):** Samostatný `YOLO11s (1280px, bottom_center)` **97.77 %** (30 chyb), `Faster R-CNN R50v2` **96.28 %**, `DeepLabV3` **95.16 %**; **Gated Hybrid (`YOLO11s + DU03 MyResVGG_SE`) dosáhl nejlepšího výsledku celého projektu: 98.81 % Test Acc (`F1 = 0.9815`, pouze 16 chyb z 1 344 míst, 20.8 FPS)!** → [DU04/README.md](DU04/README.md)
- **DU05 (Vlastní trénink YOLO, 5b):** Kompletně připravený pipeline (`prepare_yolo_dataset.py`, `train.py`, `test.py`) + stažených 10 surových snímků (`data/yolo_dataset/raw/01.jpg`–`10.jpg`) připravených k ručnímu oštítkování a tréninku. → [DU05/README.md](DU05/README.md)
- **DU06 (Vision Transformer, 5b):** Vlastní `MyViT` od nuly s `4×4` záplatami (256 tokenů) dosáhl **94.87 % Test Acc (`F1 = 0.9249`, `AUC = 0.9930`, 69 chyb, 31.5 FPS)** a porazil předtrénovaný `timm_deit_tiny` (`89.43 %`) i `timm_vit_tiny` (`78.65 %`). → [DU06/README.md](DU06/README.md)
- **DU07 (DCGAN — generování nových aut + test na DU03 CNN, 5b):** DCGAN natrénovaný na 3 887 reálných autech generuje realistická auta (**99.90 % z 1 000 aut rozpoznala naše DU03 `MyResVGG_SE` jako obsazená**, průměrné `P(full) = 0.9589`). V nízkodatovém A/B testu (20 % reálných dat) zvedla syntetická auta validační přesnost o `+2.49 %` a testovací **ROC-AUC z `0.9917` na `0.9986`** (100 % recall), přičemž analýza vysvětluje i vliv posunu apriorní pravděpodobnosti na pevný práh `0.50`. → [DU07/README.md](DU07/README.md)

### 3. Encyklopedie vrstev (Jak funguje každá vrstva)
- **Klasické extraktory (`DU01`, `DU02`):** *Perspektivní rektifikace* narovná zkosené 4-úhelníky na pohled shora; *Canny* počítá hustotu hran po Gaussově rozmazání; *Haar* využívá integrální obraz pro $\mathcal{O}(1)$ rozdíly jasu obdélníků; *HOG* popisuje orientace gradientů v buňkách `8×8`; *Spatial LBP* kóduje relativní mikro-texturu `4×4` podoblastí (přirozeně invariantní vůči globální změně jasu den/noc).
- **`nn.Linear` & `nn.Flatten`:** Lineární vrstva počítá $\mathbf{W}\mathbf{x}+\mathbf{b}$. Samotné zploštění syrového obrázku ztrácí prostorovou strukturu (proto v DU02 fungují příznakové MLP, nikoli MLP na pixelech).
- **`nn.Conv2d` (konvoluce):** Sdílené posuvné filtry `3×3` extrahují hrany, textury a tvary nezávisle na poloze v parkovacím místě (*translační ekvivariance*). **`dilation=2`** (atrous/roztažená konvoluce v `MyResInception` a `DeepLabV3`) zvětšuje receptivní pole bez nárůstu počtu vah.
- **Depthwise + Pointwise separabilní konvoluce:** Oddělí prostorové filtrování každého kanálu (`groups=C_in`) od promíchání kanálů (`1×1`), čímž zmenší počet parametrů ~8×.
- **`nn.ConvTranspose2d` (DCGAN Generátor):** Naučitelné zvětšování rozlišení z náhodného šumu `1×1` až na syntetický obrázek auta `64×64`.
- **`MaxPool2d`, `GAP (AdaptiveAvgPool2d)` a `GMP (GlobalMaxPool2d)`:** `MaxPool2d` zmenšuje rozlišení a zvětšuje receptivní pole; `GAP` zprůměruje každou mapu na 1 číslo (prevence přeučení); `GMP` vytáhne nejsilnější lokální odezvu (např. ostrou hranu karoserie).
- **`MeanCenterLayer` (vlastní vrstva v `DU03`):** Odečte prostorový průměr jasu každého výřezu ($x - \bar{x}$), čímž srovná světlý denní a černočerný noční asfalt na stejnou nulovou střední hodnotu, ale zachová rozdíl v kontrastu textury oproti autům.
- **Normalizační vrstvy:**
  - **`BatchNorm1d/2d`:** Normalizuje kanály napříč mini-dávkou (při inferenci používá naučené globální statistiky) — v `DU03` zachovala rozdíl kontrastu prázdný asfalt vs. auto a přinesla **95.54 %**.
  - **`GroupNorm` / `InstanceNorm2d`:** Normalizuje skupiny kanálů uvnitř jediného obrázku (nezávislé na velikosti dávky, ale na nočním prázdném asfaltu zesílila slabý šum ~5×).
  - **`LayerNorm`:** Normalizuje každý token zvlášť podél dimenze příznaků (standard ve Vision Transformerech `DU06`).
- **Aktivace:** `ReLU` ($\max(0,x)$), `LeakyReLU(0.2)` (zabraňuje mrtvým neuronům v DCGAN Diskriminátoru), `GELU` (hladká aktivace v ViT a ConvNeXt), `Sigmoid` (brány pozornosti v `SEBlock`), `Tanh` (výstup generátoru do `[-1, 1]`), `Softmax` (převod logitů na pravděpodobnosti).
- **Pokročilé bloky:** **Reziduální zkratka (`F(x)+x`)** chrání před mizením gradientu; **Inception** paralelně kombinuje více měřítek (`1×1/3×3/5×5/MaxPool`); **SEBlock** dynamicky převažuje důležitost kanálů; **Vision Transformer (`DU06`)** rozseká obraz na `PatchEmbedding` záplaty, přidá `[CLS]` token + poziční `pos_embed` a propojí všechny záplaty globálně pomocí **Multi-Head Self-Attention** ($Q, K, V$, složitost $O(N^2)$).
- **Detekce & segmentace (`DU04`, `DU05`):** **FPN** (víceškálová pyramida pro blízká i malá zadní auta), **RPN + RoI Align** (dvoufázový Faster R-CNN), **ASPP** (víceškálové dilatované konvoluce v DeepLabV3), **NMS** (odstranění překrývajících se boxů) a **geometrické mapování `bottom_center`** (kontroluje spodní podvozek auta v polygonu, aby střecha SUV v přední řadě nevyvolala falešný poplach na prázdném místě vzadu).

### 4. Encyklopedie trénovacích mechanismů (Optimalizátory, plánovače, ztráty, regularizace)
- **Optimalizátory:**
  - **`SGD + Momentum (0.9)`:** Klasický sestup po gradientu se setrvačností tlumící oscilace.
  - **`Adam`:** Adaptivní krok pro každý parametr podle 1. a 2. momentu gradientu (v DCGANu s nižším `beta1=0.5` pro stabilitu střídavé hry G vs. D).
  - **`AdamW` (oddělený Weight Decay):** Aplikuje penalizaci vah přímo mimo adaptivní dělení gradientu — výrazně lepší generalizace u CNN (`DU03`) i ViT (`DU06`).
- **Plánovače učícího kroku (LR Schedulers):**
  - **`CosineAnnealingLR`:** Hladce snižuje učící krok podle kosinové křivky od $\eta_{\max}$ k nule — rychlé učení na začátku, přesné dotažení do širokého minima na konci.
  - **Lineární Warmup + Cosine (`DU06` ViT):** První 3 epochy plynule zvedá LR od nuly, aby náhodná pozornost na začátku nerozbila gradienty.
  - **`ReduceLROnPlateau` (`DU02`):** Automaticky zmenší LR na polovinu (`factor=0.5`), když validační F1 nestoupne 2 epochy po sobě.
- **Ztrátové funkce:** `CrossEntropyLoss` (standardní klasifikace), **Vážená CE** (vyvažuje nepoměr 70/30 tříd `free`/`full`), **Focal Loss** ($\gamma=2$, tlumí snadné vzorky a soustředí gradient na těžké stíny/noční místa), **Label Smoothing** ($\epsilon=0.05$, brání přehnané jistotě logitů) a **`BCEWithLogitsLoss`** (minimax hra v DCGANu s one-sided label smoothingem `0.9`).
- **Regularizace a stabilita:** `Dropout`, **Weight Decay**, **on-the-fly datová augmentace (`none → basic → strong → weather → daynight`)** bez jakékoli úpravy trénovacích souborů na disku, **Mixup**, **Gradient Clipping (`max_norm=1.0` u ViT)**, **Transfer Learning** (předtrénované ImageNet váhy s nízkým `lr=2e-4–3e-4`), **ukládání nejlepšího checkpointu s rozstřelem podle nejnižší `val_loss`** a **ONNX export** pro vizualizaci v **Netronu**.
