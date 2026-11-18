# Parking Lot Analysis: Classical Edge Detection, Haar, HOG, and LBP

**Course:** Image Analysis II (IA2 / ANO2) – VŠB-TUO  
**Assignment:** Task 1: Parking Lot Analysis (6 points)  
**Author:** Patrick  
**Date:** Autumn 2024 / Local Environment 2026  

---

## 1. Executive Summary

This project implements an end-to-end framework and comparative study for **occupancy detection in outdoor parking lots**. The objective is to determine whether each parking slot in surveillance footage is **Vacant (`free` / 0)** or **Occupied (`full` / 1)** using classical computer vision descriptors and statistical machine learning models.

Four primary families of classical descriptors were implemented, tuned, and systematically evaluated:
1. **Classical Edge Detection (Canny)** with Gaussian filtering and decision threshold sweeping.
2. **Haar-like Features** extracted from integral images with Random Forest feature importance selection.
3. **Histogram of Oriented Gradients (HOG)** capturing gradient orientation distributions across cells.
4. **Spatial Local Binary Patterns (Spatial LBP)** capturing localized micro-texture histograms.
5. **Multi-Feature Soft-Voting Ensemble** combining predictions of complementary representations.

A hyperparameter sweep was executed across all classifiers (e.g., number of trees `[25, 50, 100, 200, 300]`, SVM regularization parameter `C`, edge count thresholds), exporting each trained model variant to disk (`models/*.joblib`). Finally, all models were evaluated on the benchmark test set of **24 full surveillance images comprising 1,344 labeled parking slots**.

An interactive **Master UI (`visual_test.py`)** was developed to slice slots from full frames, run real-time inference with any trained model, and visualize occupancy with color-coded overlays directly onto the parking lot frames.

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
               |                    |                 |
               v                    v                 v
       +---------------+    +---------------+   +---------------+
       | Canny Edges   |    | Haar-like     |   | Spatial LBP   |
       | Thresholding  |    | + Rand Forest |   | + Rand Forest |
       +---------------+    +---------------+   +---------------+
               |                    |                 |
               +--------------------+-----------------+
                                    |
                                    v
       +-------------------------------------------------------------+
       |   Master UI Overlay: Green (Free) / Red (Full) / Yellow (Err)|
       +-------------------------------------------------------------+
```

### 2.1 Perspective Slicing & Warping
Parking lots captured from oblique surveillance angles suffer from severe perspective distortion: distant parking slots appear small and trapezoidal, whereas nearby slots appear elongated. 
Using quadrilateral coordinates from `parking_map_python.txt`, each slot is defined by 4 corner points:
$$P = \{(x_1, y_1), (x_2, y_2), (x_3, y_3), (x_4, y_4)\}$$
Points are sorted into consistent order (top-left, top-right, bottom-right, bottom-left) via sum and difference of coordinates. A perspective transformation matrix $M$ is computed using `cv2.getPerspectiveTransform` mapping the quadrilateral to a rectified birds-eye-view patch of fixed dimensions ($80 \times 80$ pixels).

### 2.2 Classical Edge Detection Baseline (Canny)
An empty asphalt parking slot has relatively uniform texture with few gradient edges (mostly faint asphalt cracks or lane markings). In contrast, a parked vehicle introduces strong geometric edges from windshields, body contours, grilles, and tires.
- **Pipeline:** Patch $\rightarrow$ Grayscale $\rightarrow$ Gaussian Blur ($5 \times 5, \sigma=0$) $\rightarrow$ Canny Edge Detector ($T_{\text{low}}=80, T_{\text{high}}=140$) $\rightarrow$ Edge Pixel Count $N_{\text{edges}}$.
- **Decision Rule:**
  $$\hat{y} = \begin{cases} 1 \text{ (Occupied)}, & \text{if } N_{\text{edges}} > \theta \\ 0 \text{ (Vacant)}, & \text{otherwise} \end{cases}$$
- We explored decision threshold values $\theta \in [300, 400, 500, 600, 700]$.

### 2.3 Haar-like Features & Integral Images
Haar-like features compute differences of pixel sums in adjacent rectangular regions:
- Feature types: two-rectangle horizontal (`type-2-x`) and vertical (`type-2-y`) contrast detectors.
- Efficient evaluation: Image $I$ is transformed into an integral image $II(x, y) = \sum_{x' \le x, y' \le y} I(x', y')$, allowing any rectangular sum to be computed in $\mathcal{O}(1)$ time.
- **Dimensionality reduction:** On a $16 \times 16$ grid, 17,408 candidate Haar features exist. Using an `ExtraTreesClassifier` on a representative training sample, the top 150 most discriminative features were selected based on Gini importance.
- Classifier: **Random Forest** swept over `n_estimators` $\in [25, 50, 100, 200, 300]$.

### 2.4 Histogram of Oriented Gradients (HOG)
HOG characterizes local object appearance and shape by the distribution of local intensity gradients:
- Gradients computed with 1D Sobel masks.
- 9 orientation bins ($0^\circ - 180^\circ$).
- Cell size: $8 \times 8$ pixels; Block size: $2 \times 2$ cells with L2-Hysteresis block normalization.
- Feature vector length: 1,764 dimensions.
- Classifiers: Linear Support Vector Machine (`LinearSVC` with calibrated probabilities, swept across $C \in [0.01, 0.1, 1.0, 10.0]$) and Random Forest ($n \in [50, 100]$).

### 2.5 Spatial Local Binary Patterns (Spatial LBP)
LBP is a micro-texture descriptor invariant to monotonic gray-level changes:
- Circular neighborhood: $P = 8$ sampling points at radius $R = 1$.
- Uniform patterns: Only patterns with at most 2 bitwise transitions ($0 \rightarrow 1$ or $1 \rightarrow 0$) are retained, yielding $P + 2 = 10$ distinct bins.
- **Spatial Grid:** To retain spatial layout, the patch is partitioned into a $4 \times 4$ grid of 16 sub-regions. Normalized histograms are computed per cell and concatenated into a compact $16 \times 10 = 160$-dimensional feature vector.
- Classifiers: Non-linear Support Vector Machine (`SVC` with RBF kernel, $C \in [0.1, 1.0, 10.0]$) and Random Forest ($n \in [50, 100]$).

---

## 3. Dataset Overview

| Dataset Partition | Details | Free Slots | Full Slots | Total |
| :--- | :--- | :---: | :---: | :---: |
| **Training Patches (`train_images/`)** | Individual cropped $80 \times 80$ slot patches | 2,968 | 1,239 | **4,207** |
| **Test Dataset (`parking_template/`)** | 24 full surveillance frames ($1920 \times 1080$), 56 slots each | 918 | 426 | **1,344** |

---

## 4. Hyperparameter Sweeps & Training Validation

During training (`train.py`), the 4,207 training images were stratified into an 80% train set (3,365 patches) and a 20% validation set (842 patches). Every parameter configuration was saved into `models/`.

### Validation Results Summary:
- **Canny Edge Detection Sweep:** Threshold $\theta = 500$ reached **99.52% accuracy** ($F_1 = 0.9919$) on validation patches.
- **Haar Random Forest Sweep:** Increasing trees from 25 to 50 increased validation accuracy from **99.41% to 99.52%**, saturating beyond 50 trees.
- **HOG Classifiers:** Reached **100.00% validation accuracy** across all $C \ge 0.01$.
- **Spatial LBP Classifiers:** Reached **100.00% validation accuracy** with RBF SVM and **99.88%** with Random Forest.

---

## 5. Test Benchmark Results (1,344 Test Slots)

The exported models were evaluated on the **independent test set of 24 full parking lot frames (1,344 test slots)** with ground-truth labels.

### Comprehensive Benchmark Table:

| Model File | Approach | Accuracy | Precision | Recall | F1-Score | ROC-AUC | Slot Latency | Frame Latency |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rf_lbp_n100.joblib`** | **Spatial LBP + RF (100 trees)** | **97.99%** | **98.07%** | **95.54%** | **96.79%** | **0.9956** | 3.60 ms | 201.6 ms |
| `rf_lbp_n50.joblib` | Spatial LBP + RF (50 trees) | 97.40% | 97.11% | 94.60% | 95.84% | 0.9952 | 3.68 ms | 206.3 ms |
| `edge_canny_th400.joblib`| Canny Edge ($\theta=400$) | 96.95% | 94.87% | 95.54% | 95.20% | 0.9931 | **0.28 ms** | **15.9 ms** |
| `edge_canny_th500.joblib`| Canny Edge ($\theta=500$) | 96.58% | 97.26% | 91.78% | 94.44% | 0.9931 | **0.28 ms** | **15.6 ms** |
| `edge_canny_th600.joblib`| Canny Edge ($\theta=600$) | 96.28% | 98.21% | 89.91% | 93.87% | 0.9931 | 0.30 ms | 16.8 ms |
| `ensemble_best.joblib` | Ensemble (Haar+HOG+LBP) | 95.09% | 86.73% | **99.77%** | 92.79% | **0.9997** | 3.64 ms | 203.9 ms |
| `rf_haar_n50.joblib` | Haar + RF (50 trees) | 93.15% | 82.36% | **99.77%** | 90.23% | 0.9883 | **0.19 ms** | **10.6 ms** |
| `rf_haar_n25.joblib` | Haar + RF (25 trees) | 92.63% | 81.26% | **99.77%** | 89.57% | 0.9828 | **0.18 ms** | **10.3 ms** |
| `rf_haar_n100.joblib`| Haar + RF (100 trees) | 92.34% | 80.53% | **100.00%** | 89.21% | 0.9885 | 0.41 ms | 22.8 ms |
| `svm_lbp_c10.0.joblib` | Spatial LBP + RBF SVM | 91.52% | 99.37% | 73.71% | 84.64% | 0.9910 | 3.79 ms | 211.9 ms |
| `rf_hog_n50.joblib` | HOG + RF (50 trees) | 82.66% | 64.64% | **100.00%** | 78.53% | 0.9868 | 1.95 ms | 109.0 ms |
| `svm_hog_c1.0.joblib` | HOG + Linear SVM | 81.03% | 62.59% | **99.77%** | 76.92% | 0.9554 | 1.94 ms | 108.6 ms |

---

## 6. Key Insights & Discussion

### 6.1 Why Spatial LBP + Random Forest Won (97.99% Accuracy)
Spatial LBP achieved the highest accuracy on the test set. Because LBP captures relative micro-contrast between neighboring pixels rather than absolute gradient magnitudes, it exhibits exceptional robustness against:
- Global illumination changes (bright daylight vs overcast conditions).
- Asphalt grain and cracks (which have high gradient magnitude but uniform LBP distributions).
- Vehicle textures (metal specular highlights, rubber, glass), yielding distinct localized histograms.

### 6.2 The Power of Classical Edge Detection (Canny)
The simple Canny edge thresholding baseline performed remarkably well:
- **Accuracy: 96.95%** at threshold $\theta=400$, and **96.58%** at $\theta=500$.
- **Speed: 0.28 ms per slot**, or **15.6 ms per full 56-slot frame** (over **64 FPS**).
- It requires no training, no integral image pre-computation, and minimal memory footprint.

### 6.3 The High-Recall Characteristic of Haar and Ensemble
- `rf_haar_n100`: **100.00% Recall** (0 missed vehicles across all 426 occupied slots in 24 images).
- `ensemble_best`: **99.77% Recall** (only 1 missed vehicle across the entire test set) with an **AUC of 0.9997**.
- In practical smart parking guidance systems, avoiding false negatives (telling a driver a spot is free when a car is already there) is critical. High-recall models are ideal for safety and user experience.

### 6.4 Failure Mode Analysis
1. **Harsh Tree Shadows:** In frames with low-angle sunlight, long diagonal tree branch shadows cut across empty spots, occasionally producing edge counts $> 400$, triggering a false positive.
2. **Monochrome White/Black Cars in High Glare:** A white car parked in midday sun reflects uniform light, occasionally reducing interior contrast and causing a false negative in pure gradient methods. Spatial LBP handles this significantly better because the tire and windshield contours remain detectable.
3. **Severe Perspective Warping in Furthest Row:** Spots 1-15 (closest to the camera) have high pixel resolution ($> 200 \times 150$), whereas spots in the distant top row are heavily compressed ($< 50 \times 70$), reducing the number of extractable high-frequency features.

---

## 7. Master UI Tool (`visual_test.py`)

The visual testing tool allows interactive real-time evaluation on full surveillance frames:

```bash
# Launch interactive Master UI
/home/patrick115/ENVS/ImageAnalysis/bin/python visual_test.py
```

### Visual Features:
- **Green Quad:** Vacant slot (Correctly predicted free).
- **Red Quad:** Occupied slot (Correctly predicted full).
- **Yellow / Orange Quad:** Misclassification (Prediction differs from ground-truth).
- **Top HUD Bar:** Displays active model name, current frame index, counts of free vs occupied spots, current frame accuracy, and inference latency in milliseconds (FPS).

### Keyboard Controls:
| Key | Action |
| :--- | :--- |
| **`[N]` / `[Right Arrow]`** | Advance to next test frame |
| **`[P]` / `[Left Arrow]`** | Return to previous test frame |
| **`[M]`** | Cycle through all 22 trained models in real time |
| **`[1]` to `[9]`** | Directly jump to model index |
| **`[S]`** | Save screenshot of the current annotated frame |
| **`[A]`** | Batch-export all 24 annotated images to `results/visualizations/` |
| **`[Q]` / `[ESC]`** | Exit UI |

---

## 8. How to Reproduce

All commands use the project virtual environment:
```bash
# 1. Train all models & parameter sweeps (exports to models/)
/home/patrick115/ENVS/ImageAnalysis/bin/python train.py

# 2. Run test benchmark on 1,344 slots and generate plots
/home/patrick115/ENVS/ImageAnalysis/bin/python test.py

# 3. Batch export all 24 annotated images headlessly
/home/patrick115/ENVS/ImageAnalysis/bin/python visual_test.py --model rf_lbp_n100.joblib --save-all
```

All generated artifacts, tables, and plots are stored in `results/`.
