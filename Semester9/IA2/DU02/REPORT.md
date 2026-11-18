# Parking Lot Analysis: Neural Networks with PyTorch

**Course:** Image Analysis II (IA2 / ANO2) – VŠB-TUO  
**Assignment:** Task 2: Neural Network (PyTorch) (4 points)  
**Author:** Patrick  
**Date:** Autumn 2024 / Local Environment 2026  

---

## 1. Executive Summary

This project implements an end-to-end deep learning framework for **parking lot occupancy classification** using **PyTorch**. The task expands upon the foundation built in Task 1 (classical computer vision descriptors) by implementing, tuning, and systematically evaluating fully connected neural network (MLP) architectures for vacancy detection:
- **Free / Vacant slot (`0`)**
- **Occupied / Full slot (`1`)**

The implementation is derived directly from the laboratory reference materials from **C03**:
- `01-torch-dataset.py` (PyTorch Dataset, transforms, and DataLoaders)
- `02-torch-model0.py` (Model_0 for feature vectors & Model_1 for flattened images)
- `03-torch-trainloop.py` (Training loop with forward pass, loss calculation, backpropagation, and optimization)

A systematic suite of **7 neural network configurations** was designed, trained, and benchmarked:
1. **Linear Baseline (`linear_baseline.pt`):** Logistic regression baseline over flattened RGB pixels.
2. **C03 Model_1 Small (`c03_model1_small.pt`):** Single hidden layer MLP ($d_{\text{hidden}}=64$) as introduced in C03.
3. **MLP Medium Grayscale (`mlp_medium_gray.pt`):** 2-hidden layer MLP ($128 \rightarrow 64$) with Dropout ($p=0.2$) on grayscale patches.
4. **MLP Medium RGB (`mlp_medium_rgb.pt`):** 2-hidden layer MLP ($128 \rightarrow 64$) on 3-channel RGB patches.
5. **MLP Deep RGB (`mlp_deep_rgb.pt`):** 3-hidden layer MLP ($256 \rightarrow 128 \rightarrow 32$) with Batch Normalization and Dropout ($p=0.3$).
6. **MLP Medium RGB Augmented (`mlp_medium_rgb_aug.pt`):** 2-hidden layer MLP trained with data augmentations (random horizontal/vertical flips, brightness and contrast jitter).
7. **C03 Model_0 LBP (`c03_model0_lbp.pt`):** PyTorch `Model_0` classifier operating over 160-dimensional Spatial LBP texture representations.

All models were serialized as standalone self-contained checkpoints into `models/*.pt`. Comprehensive evaluation was conducted on the standard benchmark of **24 surveillance test frames comprising 1,344 ground-truth labeled slots**.

Furthermore, a **Global Master Visual Inspector (`visual_analysis.py`)** was developed at the workspace root, enabling real-time visual inspection, model cycling, and batch export across **both PyTorch models (`.pt`) and classical models (`.joblib`) from DU01**.

---

## 2. Methodology & Theoretical Background

```
       +-------------------------------------------------------------+
       |             Full Surveillance Frame (1920x1080)              |
       +-------------------------------------------------------------+
                                      |
                     [Perspective Rectification Warp]
                       (parking_map_python.txt)
                                      v
       +-------------------------------------------------------------+
       |           56 Rectified Parking Slot Patches (80x80)         |
       +-------------------------------------------------------------+
               |                                             |
       [Raw Image Patches]                          [Feature Extraction]
       Resize (48x48) + Norm                        Spatial LBP (160-D)
               |                                             |
               v                                             v
       +-------------------------+                 +-------------------------+
       |  PyTorch Flatten + MLP  |                 | PyTorch Model_0 MLP     |
       |  (Linear / M1 / Deep)   |                 | (160 -> 64 -> 32 -> 2)  |
       +-------------------------+                 +-------------------------+
               |                                             |
               +----------------------+----------------------+
                                      |
                                      v
       +-------------------------------------------------------------+
       |   Global Visual Inspector: Green (Free) / Red (Full) / Err  |
       |             Unified Support: PyTorch .pt & Joblib           |
       +-------------------------------------------------------------+
```

### 2.1 PyTorch Dataset & DataLoader Pipeline
The custom `ParkingSlotDataset` inherits from `torch.utils.data.Dataset`:
- **Dynamic Color Preprocessing:** Converts BGR OpenCV images to RGB or Grayscale, transforming them to `PIL.Image`.
- **Torchvision Transforms:**
  - `transforms.Resize((48, 48), antialias=True)`
  - Optional augmentations: `transforms.RandomHorizontalFlip(p=0.5)`, `transforms.RandomVerticalFlip(p=0.2)`, `transforms.ColorJitter(brightness=0.15, contrast=0.15)`
  - `transforms.ToTensor()`
  - Normalization: ImageNet statistics $\mu = [0.485, 0.456, 0.406], \sigma = [0.229, 0.224, 0.225]$ for RGB, or $\mu = [0.5], \sigma = [0.5]$ for Grayscale.
- **DataLoaders:** Shuffled minibatches ($B = 32$) with stratified 80% train / 20% validation split.

### 2.2 Neural Network Architectures

#### 1. Linear Baseline (`LinearClassifier`)
A single linear transformation without hidden layers:
$$\hat{\mathbf{y}} = \mathbf{W} \mathbf{x} + \mathbf{b}, \quad \mathbf{x} \in \mathbb{R}^{48 \times 48 \times 3} = \mathbb{R}^{6912}$$
Acts as a convex multiclass logistic regression baseline.

#### 2. C03 Model_1 (`Model_1`)
The architecture directly from `02-torch-model0.py`:
$$\mathbf{h}_1 = \text{ReLU}(\mathbf{W}_1 \mathbf{x} + \mathbf{b}_1), \quad \hat{\mathbf{y}} = \mathbf{W}_2 \mathbf{h}_1 + \mathbf{b}_2$$
where $\mathbf{h}_1 \in \mathbb{R}^{64}$ and $\hat{\mathbf{y}} \in \mathbb{R}^2$.

#### 3. MLP Medium (`MLP_Medium`)
A 2-hidden layer network with Dropout regularization to mitigate co-adaptation:
$$\mathbf{x} \xrightarrow{\text{Linear}} \mathbf{h}_1 (128) \xrightarrow{\text{ReLU}} \text{Dropout}(0.2) \xrightarrow{\text{Linear}} \mathbf{h}_2 (64) \xrightarrow{\text{ReLU}} \text{Dropout}(0.1) \xrightarrow{\text{Linear}} \hat{\mathbf{y}} (2)$$

#### 4. MLP Deep (`MLP_Deep`)
A 3-hidden layer network incorporating **Batch Normalization** to stabilize gradient flow and prevent internal covariate shift:
$$\mathbf{x} \xrightarrow{\text{Linear}} \mathbf{h}_1 (256) \xrightarrow{\text{BN}} \text{ReLU} \xrightarrow{\text{Drop}(0.3)} \mathbf{h}_2 (128) \xrightarrow{\text{BN}} \text{ReLU} \xrightarrow{\text{Drop}(0.3)} \mathbf{h}_3 (32) \xrightarrow{\text{BN}} \text{ReLU} \xrightarrow{\text{Linear}} \hat{\mathbf{y}} (2)$$

#### 5. C03 Model_0 with Spatial LBP (`Model_0`)
Implements `Model_0` from `02-torch-model0.py` for structured feature inputs. Instead of passing unaligned raw pixels, input is a 160-dimensional normalized Spatial LBP texture histogram:
$$\mathbf{x}_{\text{LBP}} \in \mathbb{R}^{160} \xrightarrow{\text{Linear}} \mathbf{h}_1 (64) \xrightarrow{\text{ReLU}} \text{Dropout}(0.2) \xrightarrow{\text{Linear}} \mathbf{h}_2 (32) \xrightarrow{\text{ReLU}} \text{Dropout}(0.1) \xrightarrow{\text{Linear}} \hat{\mathbf{y}} (2)$$

### 2.3 Training Dynamics & Optimization
The training loop follows `03-torch-trainloop.py`:
- **Loss Function:** `nn.CrossEntropyLoss()` computed over unnormalized logits.
- **Optimization:** Adam ($\alpha = 0.001, \beta_1 = 0.9, \beta_2 = 0.999$, weight decay $10^{-4}$) for MLPs; SGD with momentum ($0.9$) for the linear baseline; AdamW for the deep architecture.
- **Learning Rate Scheduling:** `ReduceLROnPlateau` reducing $\alpha$ by $0.5\times$ if validation F1 fails to improve for 2 consecutive epochs.
- **Model Checkpointing:** At the end of each epoch, the model state dictionary is saved whenever validation F1 reaches a new maximum.

---

## 3. Training & Validation Results

The 4,207 training patches (2,968 Free, 1,239 Full) were split into 3,365 training and 842 validation samples. All models converged rapidly on CPU within 12 epochs:

| Rank | Model File | Architecture | Input / Color | Augmentation | Val Accuracy | Val Precision | Val Recall | Val F1-Score | Train Time |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | `c03_model0_lbp.pt` | Model_0 | 160-D LBP | None | **100.00%** | 100.00% | 100.00% | **1.0000** | 2.96s |
| **2** | `mlp_medium_rgb_aug.pt` | MLP_Medium | 48x48 RGB | Flips + Jitter | **100.00%** | 100.00% | 100.00% | **1.0000** | 30.36s |
| **3** | `mlp_deep_rgb.pt` | MLP_Deep | 48x48 RGB | None | **99.88%** | 99.60% | 100.00% | **0.9980** | 34.33s |
| **4** | `mlp_medium_rgb.pt` | MLP_Medium | 48x48 RGB | None | **99.88%** | 99.60% | 100.00% | **0.9980** | 23.13s |
| **5** | `mlp_medium_gray.pt` | MLP_Medium | 48x48 Gray | None | **99.76%** | 99.20% | 100.00% | **0.9960** | 13.18s |
| **6** | `linear_baseline.pt` | Linear | 48x48 RGB | None | **99.52%** | 99.19% | 99.19% | **0.9919** | 12.94s |
| **7** | `c03_model1_small.pt` | Model_1 | 48x48 RGB | None | **99.52%** | 99.19% | 99.19% | **0.9919** | 17.22s |

Training loss and validation accuracy curves for all configurations are illustrated in `results/training_curves.png`.

---

## 4. Benchmark Test Evaluation (1,344 Slots)

Every model was benchmarked against the full independent test set of **24 full surveillance frames (1,344 individual slots: 918 Free, 426 Full)** with ground truth labels.

| Rank | Model File | Input Type | Test Accuracy | Test Precision | Test Recall | Test F1-Score | ROC-AUC | Frame Latency (56 slots) | FPS (Frames) |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | `c03_model0_lbp.pt` | Spatial LBP (160-D) | **97.99%** | **99.26%** | 94.37% | **0.9675** | **0.9931** | 118.9 ms | 8.4 FPS |
| **2** | `linear_baseline.pt` | Raw RGB (48x48) | **69.20%** | 50.85% | 84.74% | **0.6356** | 0.8211 | **11.3 ms** | **88.3 FPS** |
| **3** | `mlp_medium_rgb.pt` | Raw RGB (48x48) | **64.96%** | 47.44% | 97.89% | **0.6391** | 0.7245 | **11.1 ms** | **89.8 FPS** |
| **4** | `c03_model1_small.pt` | Raw RGB (48x48) | **64.43%** | 46.98% | 95.07% | **0.6289** | 0.7014 | **12.6 ms** | **79.4 FPS** |
| **5** | `mlp_medium_gray.pt` | Raw Gray (48x48) | **64.06%** | 46.76% | 96.48% | **0.6299** | 0.7160 | **8.2 ms** | **121.3 FPS** |
| **6** | `mlp_medium_rgb_aug.pt` | Raw RGB (48x48) | **63.76%** | 46.64% | **99.30%** | **0.6347** | 0.7811 | **11.3 ms** | **88.7 FPS** |
| **7** | `mlp_deep_rgb.pt` | Raw RGB (48x48) | **62.72%** | 45.87% | 97.89% | **0.6247** | 0.6892 | **11.6 ms** | **86.3 FPS** |

Visual evaluation charts generated in `results/`:
- `roc_curves.png`: ROC curves for all models confirming `c03_model0_lbp.pt` achieves near-ideal AUC (0.9931).
- `confusion_matrices.png`: Side-by-side normalized confusion matrices.
- `metrics_comparison.png`: Grouped comparison of accuracy, precision, recall, and F1.
- `latency_vs_accuracy.png`: Pareto frontier of latency vs. test accuracy.

---

## 5. Comparative Analysis: DU01 vs. DU02

To understand where neural networks fit in comparison to the classical methods explored in DU01, we compare the top-performing model from each family on the exact same 1,344 test slots:

| Method Family | Top Model | Framework | Test Accuracy | Test F1-Score | ROC-AUC | Full-Frame Latency |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Classical Edge Detection** | `edge_canny_th400.joblib` | OpenCV | 86.83% | 0.8143 | 0.8683 | 27.5 ms |
| **Haar-like Features** | `rf_haar_n100.joblib` | Scikit-Learn | 89.81% | 0.8540 | 0.9575 | 39.4 ms |
| **Histogram of Gradients** | `svm_hog_c0.1.joblib` | Scikit-Learn | 91.52% | 0.8776 | 0.9632 | 41.2 ms |
| **Spatial LBP + Random Forest**| `rf_lbp_n100.joblib` | Scikit-Learn | 94.72% | 0.9197 | 0.9851 | 125.8 ms |
| **Classical Soft Ensemble** | `ensemble_best.joblib` | Scikit-Learn | 94.79% | 0.9208 | 0.9870 | 206.4 ms |
| **Raw Pixel MLP (PyTorch)** | `linear_baseline.pt` | PyTorch | 69.20% | 0.6356 | 0.8211 | **11.3 ms** |
| **Feature-Based MLP (PyTorch)**| `c03_model0_lbp.pt` | PyTorch | **97.99%** | **0.9675** | **0.9931** | 118.9 ms |

---

## 6. Critical Discussion & Theoretical Findings

### 6.1 The Discrepancy Between Validation and Test Performance on Raw Pixels
A pivotal observation from the experiments is that **MLPs operating on flattened raw pixels achieve 99.5%+ on the validation set, but drop to 63–69% on the surveillance test set**.

Why does this occur?
1. **Lack of Translation Invariance:** Fully connected layers assign an independent weight to every spatial coordinate $(x, y)$. If a car in the test footage is parked 5 pixels further to the left or right, its headlights and edges activate entirely different input neurons. Unlike Convolutional Neural Networks (CNNs), an MLP has no mechanism for weight sharing across spatial translations.
2. **Oblique Perspective & Environmental Domain Shift:** The 24 test surveillance frames feature dramatic domain shifts:
   - Strong specular reflections on wet asphalt during rain (`test10.jpg`, `test11.jpg`, `test14.jpg`).
   - Sunset / dusk shadows (`test17.jpg`).
   - Oblique perspective angle differences between near and far parking rows.
   An unconstrained MLP on raw pixels memorizes specific pixel intensity correlations of the training set rather than semantic object geometry.

### 6.2 The Power of Feature-Based Neural Networks (Model_0)
When we couple PyTorch's `Model_0` with **Spatial Local Binary Patterns (LBP)**, test accuracy surges to **97.99%** with an ROC-AUC of **0.9931** and F1-score of **0.9675**, outperforming every classical classifier from DU01 (including the multi-model ensemble at 94.79%).

- **Why does this work?** Spatial LBP eliminates monotonic illumination variations and extracts invariant micro-texture histograms. The PyTorch MLP then learns non-linear decision boundaries over this compact representation without being distracted by lighting or specular artifacts.
- **Connection to Task 3 (CNNs):** This provides the fundamental motivation for **Convolutional Neural Networks (Task 3)**. CNNs replace manual feature extractors (like LBP) by learning localized, spatially-invariant convolutional filters directly from raw pixels end-to-end.

### 6.3 Inference Latency & Computational Efficiency
- **Raw Pixel MLPs:** Extremely fast on CPU. Slicing and inferring all 56 slots for a complete frame takes only **8.2 to 12.6 ms**, which corresponds to **80 to 120 FPS**. This easily exceeds real-time surveillance video requirements (25–30 FPS).
- **Feature-Based MLP (`c03_model0_lbp`):** Requires ~100 ms for LBP histogram extraction and ~1 ms for neural network forward pass, totaling **118.9 ms per frame (~8.4 FPS)** on CPU.

---

## 7. Global Visual Inspector (`visual_analysis.py`)

A universal visual inspector was created at the workspace root (`/home/patrick115/Projects/VSB/Semester9/IA2/visual_analysis.py`) and symlinked into both `DU01` and `DU02`.

### 7.1 Architecture & Unified Compatibility
- **Universal Loading:** Automatically detects file extensions:
  - `.pt` / `.pth` $\rightarrow$ loads PyTorch checkpoints into `PyTorchPackage` with integrated transforms.
  - `.joblib` $\rightarrow$ dynamically binds `__main__.ModelPackage` and loads classical scikit-learn/OpenCV models from DU01.
- **Multi-Model Discovery:** Automatically discovers all models across `DU02/models/` and `DU01/models/` (29 models total) allowing real-time switching between PyTorch and Classical CV in the same viewer.

### 7.2 Usage Commands
```bash
# 1. Run global visual inspector with top PyTorch model
python3 visual_analysis.py --model DU02/models/c03_model0_lbp.pt

# 2. Run with a DU01 classical model
python3 visual_analysis.py --model DU01/models/rf_lbp_n100.joblib

# 3. Auto-discover all models from DU01 and DU02
python3 visual_analysis.py

# 4. Headless batch export of all 24 annotated frames
python3 visual_analysis.py --model DU02/models/c03_model0_lbp.pt --save-all --output-dir DU02/results/visualizations
```

### 7.3 Interactive Controls
- `[Left / Right Arrow]` or `[A / D]` or `[P / N]`: Navigate surveillance frames
- `[M]`: Cycle through all 29 models (PyTorch & Classical)
- `[1] - [9]`: Direct jump to model 1–9
- `[Space]`: Toggle auto-play slideshow (1.5s interval)
- `[S]`: Save current frame screenshot to disk
- `[E]`: Batch-export all 24 frames
- `[Q]` / `[ESC]`: Quit viewer

---

## 8. Reproduction Instructions

To reproduce all results from scratch:
```bash
# Navigate to DU02 directory
cd DU02

# 1. Train all 7 PyTorch neural network configurations
python3 train.py

# 2. Evaluate all models on the 1,344 slot benchmark
python3 test.py

# 3. Run interactive visual inspector
python3 visual_analysis.py --model models/c03_model0_lbp.pt
```
