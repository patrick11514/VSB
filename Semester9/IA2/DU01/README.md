# DU01 — Parking Lot Analysis: Classical Computer Vision / Analýza parkoviště: Klasické metody (6p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> See also the [Master Theory & Architecture Guide](../README.md) for deep explanations of every feature extractor, classifier, and metric.

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
This homework classifies each of the **56 parking slots** in outdoor surveillance footage (`1920×1080`) as **Vacant (`0` / `free`)** or **Occupied (`1` / `full`)** using **purely classical computer vision features and traditional machine learning classifiers** (no neural networks).

- **Training dataset (`data/train_images/`):** 4,207 rectified patches (`2,968 free`, `1,239 full`), split 80/20 stratified (3,365 train / 842 val).
- **Test benchmark (`data/test_images/`):** 24 full surveillance frames (`1,344` labeled slots: `918 free`, `426 full`) spanning sunny, rainy/wet asphalt, overcast, shadows, and dusk conditions.

### 2. Implemented Methods & How They Work

1. **Perspective Rectification (`common/dataset.py:extract_rectangle`):**
   - Each slot is defined by 4 corner coordinates in `parking_map_python.txt`.
   - Corner points are ordered `[top-left, top-right, bottom-right, bottom-left]` and warped via `cv2.getPerspectiveTransform` + `cv2.warpPerspective` into a top-down `80×80` bird's-eye patch so near and distant slots share a uniform geometry.
2. **Canny Edge Detection + Thresholding (`EdgeExtractor`):**
   - Pipeline: Grayscale → `GaussianBlur(5×5)` (suppresses asphalt grain noise) → `cv2.Canny(low=80, high=140)` (gradient magnitude + non-maximum suppression + hysteresis) → count edge pixels $N_{\text{edges}}$.
   - Decision rule: Occupied if $N_{\text{edges}} > \theta$, swept over $\theta \in \{300, 400, 500, 600, 700\}$.
   - *Pros/Cons:* Ultra-fast (`~22 ms/frame`, zero training), but sharp tree shadows on empty asphalt can trigger false positives.
3. **Haar-like Features + Random Forest (`HaarExtractor`):**
   - Computes adjacent rectangle intensity differences (`type-2-x` horizontal and `type-2-y` vertical) in $\mathcal{O}(1)$ using an **Integral Image** on a `16×16` grid.
   - `ExtraTreesClassifier` selects the top **150 most discriminative features** (by Gini impurity reduction) out of 17,408 candidates, followed by a **Random Forest** swept over `n_estimators ∈ {25, 50, 100, 200, 300}`.
4. **Histogram of Oriented Gradients — HOG (`HOGExtractor`):**
   - Computes local gradient orientation histograms on `64×64` grayscale patches (`8×8` px cells, 9 orientation bins $0^\circ\text{–}180^\circ$, `2×2` cell blocks with `L2-Hys` normalization → **1,764-D vector**).
   - Trained with **Linear SVM** (`LinearSVC` + Platt/sigmoid probability calibration via `CalibratedClassifierCV`, $C \in \{0.01, 0.1, 1.0, 10.0\}$) and **Random Forest** (`n ∈ {50, 100}`).
5. **Spatial Local Binary Patterns — Spatial LBP (`LBPExtractor`):**
   - Compares each pixel with $P=8$ circular neighbors at radius $R=1$ to form an 8-bit micro-texture code; retains **uniform patterns** ($\le 2$ bitwise transitions → 10 bins).
   - Computed over a `4×4` spatial grid (`16 × 10 = 160-D` normalized histogram vector).
   - **Why it wins:** LBP depends only on *relative* intensity ordering between neighbors, making it invariant to monotonic illumination shifts (bright sun vs. overcast/dusk) while cleanly separating fine asphalt texture from vehicle surfaces.
   - Trained with **Random Forest** (`n ∈ {50, 100}`) and **RBF SVM** ($C \in \{0.1, 1.0, 10.0\}$).
6. **Multi-Feature Soft-Voting Ensemble (`EnsemblePackage`):**
   - Weighted probability average across best Haar RF, HOG SVM, and LBP SVM (`weights=[0.30, 0.45, 0.25]`), achieving the highest ROC-AUC (`0.9997`) and near-perfect recall (`99.77%`).

### 3. Benchmark Results (1,344 Test Slots)

| Model File | Method | Test Acc | Precision | Recall | Test F1 | ROC-AUC | Latency / Frame |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rf_lbp_n100.joblib`** | **Spatial LBP + RF (100 trees)** | **97.99%** | **98.07%** | 95.54% | **0.9679** | 0.9956 | 192.1 ms |
| `rf_lbp_n50.joblib` | Spatial LBP + RF (50 trees) | 97.40% | 97.11% | 94.60% | 0.9584 | 0.9952 | 182.3 ms |
| `edge_canny_th400.joblib` | Canny Edge ($\theta=400$) | 96.95% | 94.87% | 95.54% | 0.9520 | 0.9931 | **22.2 ms** |
| `edge_canny_th500.joblib` | Canny Edge ($\theta=500$) | 96.58% | 97.26% | 91.78% | 0.9444 | 0.9931 | **22.0 ms** |
| `ensemble_best.joblib` | Soft-Voting Ensemble (Haar+HOG+LBP) | 95.09% | 86.73% | **99.77%** | 0.9279 | **0.9997** | 284.5 ms |
| `rf_haar_n50.joblib` | Haar (150) + RF (50 trees) | 93.15% | 82.36% | **99.77%** | 0.9023 | 0.9883 | 49.8 ms |
| `svm_lbp_c10.0.joblib` | Spatial LBP + RBF SVM ($C=10$) | 91.52% | **99.37%** | 73.71% | 0.8464 | 0.9910 | 157.5 ms |
| `rf_hog_n50.joblib` | HOG (1764) + RF (50 trees) | 82.66% | 64.64% | **100.00%** | 0.7853 | 0.9868 | 114.2 ms |
| `svm_hog_c10.0.joblib` | HOG (1764) + Linear SVM ($C=10$) | 81.10% | 62.68% | **99.77%** | 0.7699 | 0.9553 | 94.1 ms |

Full tables & plots: `DU01/results/test_metrics.md`, `roc_curves.png`, `confusion_matrices.png`, `metrics_comparison.png`, and `DU01/REPORT.md`.

### 4. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU01/train.py                  # Train all 22 classical models -> DU01/models/
python DU01/test.py                   # Evaluate on 1,344 test slots -> DU01/results/
python compare_models.py --du DU01    # Compare models inside DU01
python parking_explorer.py --model DU01/models/
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
Úkolem je klasifikovat všech **56 parkovacích míst** na kamerovém snímku (`1920×1080`) jako **volné (`0` / `free`)** nebo **obsazené (`1` / `full`)** čistě pomocí **klasických metod počítačového vidění a tradičního strojového učení** (bez neuronových sítí).

- **Trénovací sada (`data/train_images/`):** 4 207 narovnaných výřezů (`2 968 free`, `1 239 full`), stratifikované dělení 80/20 (3 365 train / 842 val).
- **Testovací benchmark (`data/test_images/`):** 24 celých kamerových snímků (`1 344` oštítkovaných míst: `918 free`, `426 full`) za různých podmínek (slunce, mokrý asfalt po dešti, stíny stromů, šero).

### 2. Implementované metody a princip jejich fungování

1. **Perspektivní narovnání (`common/dataset.py:extract_rectangle`):**
   - Každé parkovací místo je definováno 4 rohovými body v `parking_map_python.txt`.
   - Rohy se seřadí do konzistentního pořadí a pomocí `cv2.getPerspectiveTransform` + `cv2.warpPerspective` se výřez přetransformuje do pohledu shora (`80×80` px), čímž se odstraní perspektivní zkreslení mezi přední a zadní řadou.
2. **Canny detekce hran + prahování (`EdgeExtractor`):**
   - Postup: Šedotón → `GaussianBlur(5×5)` (potlačení zrnitého šumu asfaltu) → `cv2.Canny(80, 140)` (hysterezní prahování gradientů) → počet hranových pixelů $N_{\text{edges}}$.
   - Rozhodovací pravidlo: Obsazeno při $N_{\text{edges}} > \theta$ ($\theta \in \{300, 400, 500, 600, 700\}$).
   - *Výhody/nevýhody:* Extrémně rychlé (`~22 ms/snímek`), bez tréninku, ale ostré stíny větví na prázdném asfaltu mohou vyvolat falešné poplachy (FP).
3. **Haar-like příznaky + Random Forest (`HaarExtractor`):**
   - Počítá rozdíly součtů jasu v sousedních obdélnících (`type-2-x`, `type-2-y`) v čase $\mathcal{O}(1)$ díky **integrálnímu obrazu** na mřížce `16×16`.
   - `ExtraTreesClassifier` vybere **150 nejinformativnějších příznaků** (podle Giniho důležitosti) ze 17 408 kandidátů; následně se trénuje **Random Forest** (`n_estimators ∈ {25, 50, 100, 200, 300}`).
4. **HOG — Histogram orientovaných gradientů (`HOGExtractor`):**
   - Popisuje rozložení směrů gradientů v buňkách `8×8` px (9 směrů $0^\circ\text{–}180^\circ$, bloky `2×2` buněk s `L2-Hys` normalizací → **1 764 příznaků**).
   - Klasifikace pomocí **Linear SVM** (`LinearSVC` + kalibrace pravděpodobností přes `CalibratedClassifierCV`) a **Random Forest**.
5. **Spatial LBP — Prostorové lokální binární vzory (`LBPExtractor`):**
   - Porovnává každý pixel s $P=8$ sousedy na kružnici poloměru $R=1$ (uniformní vzory = 10 košů) v mřížce `4×4` podoblastí (`16 × 10 = 160` příznaků).
   - **Proč vítězí:** LBP kóduje pouze *relativní* uspořádání jasů sousedů, takže je vysoce odolné proti globálním změnám osvětlení (slunce vs. zataženo/déšť) a spolehlivě odlišuje mikro-texturu asfaltu od karoserie auta.
   - Trénováno s **Random Forest** (`97.99%` test Acc) a **RBF SVM**.
6. **Ensemble měkkého hlasování (`EnsemblePackage`):**
   - Vážený průměr pravděpodobností nejlepších modelů (`Haar RF + HOG SVM + LBP SVM`, váhy `[0.30, 0.45, 0.25]`), dosahující nejvyššího ROC-AUC (`0.9997`) a recallu `99.77%` (pouze 1 přehlédnuté auto ze 426).

### 3. Klíčové závěry
- **Vítěz přesnosti v DU01:** `rf_lbp_n100.joblib` dosáhl **97.99 % testovací přesnosti** (`F1 = 0.9679`, `AUC = 0.9956`).
- **Nejlepší poměr rychlost/přesnost:** `edge_canny_th400.joblib` dosáhl **96.95 %** za pouhých **22.2 ms na celý snímek (~45 FPS)** bez tréninku.
- **Citlivost HOG na doménový posun:** HOG dosahuje 100 % na validaci, ale na testu klesá na ~81–83 % (při 100 % recallu), protože odlesky mokrého asfaltu a dlouhé stíny vytvářejí silné směrové gradienty, které vypadají jako hrany karoserie.

### 4. Spuštění
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU01/train.py
python DU01/test.py
python parking_explorer.py --model DU01/models/
```
