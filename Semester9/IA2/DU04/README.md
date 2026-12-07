# DU04 — Object Detection, Segmentation & Hybrid Fusion / Detekce objektů, segmentace a hybridní fúze (5p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> See also the [Master Theory & Architecture Guide](../README.md) for deep explanations of Faster R-CNN (FPN + RPN + RoI Align), SSD, YOLO11, DeepLabV3 (Atrous / ASPP), LRASPP, NMS, and Geometric Slot Mapping (`IoS`, `IoU`, `bottom_center`).

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
Instead of classifying 56 cropped patches independently, DU04 runs **pretrained full-frame object detectors and semantic/instance segmentation models** on the entire `1920×1080` surveillance frame, maps detected vehicles onto the 56 parking slot polygons (`common/geometry.py`), and **combines them with patch classifiers from DU01–DU03** (`DU04/build_hybrid.py`) to achieve the highest accuracy of the entire project!

### 2. Evaluated Model Families (`DU04/run_detectors.py` & `DU04/build_hybrid.py`)
1. **Single-Stage Detectors — YOLO11 (`yolo11n`, `yolo11s`):** Tested at `640px` vs. `1280px` and `ios` (Intersection over Slot) vs. `bottom_center` (`y_ratio=0.72` chassis point inside polygon to avoid front-row SUV roofs triggering false positives on back-row empty slots!).
2. **Two-Stage Detectors — Faster R-CNN:** `fasterrcnn_mobilenet_v3_large_fpn` (lightweight) and `fasterrcnn_resnet50_fpn_v2` (high-accuracy ResNet50 + FPN + RPN + RoI Align).
3. **Lightweight Single-Stage — SSD (`ssdlite320_mobilenet_v3_large`):** Fixed `320×320` input resolution — demonstrates why small-resolution detectors fail on distant small vehicles in `1920×1080` surveillance views.
4. **Semantic & Instance Segmentation:** `DeepLabV3-ResNet50` (Atrous Spatial Pyramid Pooling), `LRASPP-MobileNetV3` (real-time `15 ms/frame` semantic segmentation!), and `YOLO11n-seg` (instance masks).
5. **Hybrid Fusion (Detector/Segmentation + DU01/DU02/DU03 Classifier):**
   - **`weighted`:** $p = \alpha \cdot p_{\text{det}} + (1 - \alpha) \cdot p_{\text{cls}}$
   - **`gated`:** Uses the patch classifier when confident ($p_{\text{cls}} < 0.25$ or $> 0.75$), and fuses with the detector in the uncertain zone ($[0.25, 0.75]$).

### 3. Benchmark Results (1,344 Test Slots)

| Rank | Model / Fusion | Type | Test Acc | Precision | Recall | Test F1 | ROC-AUC | Errors | Latency / Frame |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **Hybrid: `YOLO11s (1280, bc)` + DU03 `MyResVGG_SE` (gated)** | `hybrid/gated` | **98.81%** | 96.80% | **99.53%** | **0.9815** | 0.9990 | **16** | **48.0 ms (20.8 FPS)** |
| **2** | **Hybrid: `DeepLabV3-R50` + DU03 `MyResVGG_SE` (weighted)** | `hybrid/weighted` | **98.66%** | 96.58% | 99.30% | **0.9792** | 0.9990 | **18** | 3,141 ms |
| **3** | **Hybrid: `FasterRCNN-R50v2` + DU03 `MyResVGG_SE` (weighted)** | `hybrid/weighted` | **98.51%** | 97.88% | 97.42% | **0.9765** | **0.9995** | **20** | 120.9 ms (8.3 FPS) |
| **4** | Hybrid: `YOLO11s (1280, bc)` + DU02 `mlp_lbp_bn` (weighted) | `hybrid/weighted` | 98.29% | 99.75% | 94.84% | 0.9723 | 0.9977 | 23 | 111.3 ms (9.0 FPS) |
| **5** | Hybrid: `YOLO11s (1280, bc)` + DU03 `MyResVGG_SE` (weighted) | `hybrid/weighted` | 98.07% | **100.00%** | 93.90% | 0.9685 | **0.9997** | 26 | 51.1 ms (19.6 FPS) |
| 6 | **`det_yolo11s_bottom_center_bc1280.json`** (standalone) | `detector/yolo` | **97.77%** | 99.75% | 93.19% | **0.9636** | 0.9700 | 30 | **24.0 ms (41.6 FPS)** |
| 7 | `det_yolo11n_bottom_center_bc1280.json` (standalone) | `detector/yolo` | 97.40% | 99.75% | 92.02% | 0.9573 | 0.9649 | 35 | **19.4 ms (51.7 FPS)** |
| 8 | `det_fasterrcnn_resnet50_fpn_v2_ios_r50v2.json` | `detector/frcnn` | 96.28% | 92.15% | 96.48% | 0.9427 | 0.9842 | 50 | 92.5 ms (10.8 FPS) |
| 9 | `det_yolo11s_ios_ios1280.json` (`ios` instead of `bc`) | `detector/yolo` | 95.61% | 93.79% | 92.25% | 0.9302 | 0.9639 | 59 | 22.0 ms (45.4 FPS) |
| 10 | `seg_deeplabv3_resnet50.json` | `seg/deeplab` | 95.16% | 95.01% | 89.44% | 0.9214 | 0.9601 | 65 | 3,108 ms |
| 11 | `seg_lraspp_mobilenet_v3_large.json` | `seg/lraspp` | 94.20% | 98.33% | 83.10% | 0.9008 | 0.9618 | 78 | **15.2 ms (65.9 FPS)** |
| 12 | `det_fasterrcnn_mobilenet_v3_large_fpn_ios.json` | `detector/frcnn` | 87.20% | 88.96% | 68.08% | 0.7713 | 0.8392 | 172 | 37.9 ms (26.4 FPS) |
| 13 | `det_yolo11n_ios_ios640.json` (`640px` baseline) | `detector/yolo` | 84.15% | 90.49% | 55.87% | 0.6909 | 0.8122 | 213 | **11.8 ms (84.7 FPS)** |
| 14 | `seg_yolo11n-seg.json` (`640px`) | `seg/yolo_seg` | 81.03% | 94.76% | 42.49% | 0.5867 | 0.7450 | 255 | 24.0 ms |
| 15 | `det_ssdlite320_mobilenet_v3_large_ios.json` (`320px`) | `detector/ssd` | 60.42% | 3.51% | 0.94% | 0.0148 | 0.4442 | 532 | 43.0 ms |

### 4. Key Insights
- **Top 5 are ALL Hybrids — Proving Complementary Strengths:**
  - Pretrained detectors (`YOLO11s` = `97.77%`, `FasterRCNN-R50v2` = `96.28%`, `DeepLabV3` = `95.16%`) have near-100% precision (immune to empty nighttime asphalt!) but occasionally miss dark/distant back-row cars (`Recall ~89–93%`).
  - Our custom DU03 CNN (`MyResVGG_SE` = `95.54%`) has **99.77% recall** (catches almost every single car!) with a few nighttime FPs.
  - Fusing them via **Gated Hybrid (`YOLO11s + MyResVGG_SE`)** slashes errors to **only 16 out of 1,344 slots (`98.81% Acc`, `F1 = 0.9815`)** — fixing **+45 CNN errors** with only 1 regression, while running in real time at **20.8 FPS**!
- **Impact of Resolution (`640px → 1280px`) & Geometry (`ios → bottom_center`):**
  - Raising YOLO11n from `640px` to `1280px` + `bottom_center` jumped accuracy from **84.15% → 97.40% (`+13.25%`)**!
  - Switching YOLO11s (`1280px`) from `ios` (`95.61%`, 59 errors) to `bottom_center` (`97.77%`, 30 errors) cut errors nearly in HALF by eliminating perspective roof-overhang false positives!
- **Why `SSD-320` failed (`60.42%`):** Downscaling a `1920×1080` parking lot to `320×320` shrinks parked vehicles to ~5–10 pixels, below the smallest anchor scale.

### 5. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU04/run_detectors.py --backend yolo --weights yolo11s.pt --imgsz 1280 --conf 0.18 --mapping-mode bottom_center --overlap-thresh 0.12 --tag bc1280 --eval
python DU04/build_hybrid.py --detector DU04/models/det_yolo11s_bottom_center_bc1280.json --classifier DU03/models/my_resvgg_se_iter09_resvgg_se.pt --strategy gated --alpha 0.50 --eval
python DU04/test.py
python parking_explorer.py --model DU04/models/
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
V `DU04` přecházíme z klasifikace jednotlivých výřezů na **celosnímkovou detekci objektů (YOLO11, Faster R-CNN, SSD)** a **sémantickou/instanční segmentaci (DeepLabV3, LRASPP, YOLO-seg)** na celých `1920×1080` snímcích, mapujeme nalezená vozidla na 56 parkovacích polygonů (`ios`, `bottom_center`, `fill_thresh`) a **kombinujeme je s našimi klasifikátory z DU01–DU03** (Hybridní fúze).

### 2. Hlavní výsledky a závěry (1 344 testovacích míst)
- **Absolutní vítěz celého projektu — Gated Hybrid (`YOLO11s 1280px bottom_center` + vlastní DU03 `MyResVGG_SE`):** **98.81 % testovací přesnosti (`F1 = 0.9815`, `AUC = 0.9990`, pouze 16 chyb z 1 344 míst)** při reálné rychlosti **20.8 FPS**!
- **Komplementarita detektoru a CNN:** Detektory (YOLO, Faster R-CNN, DeepLabV3) mají téměř 100 % přesnost (neudělají falešný poplach na prázdném nočním asfaltu), ale občas přehlédnou tmavé vzdálené auto v zadní řadě. Naše vlastní CNN `MyResVGG_SE` má naopak **99.77 % recall** (nepřehlédne téměř žádné auto). Jejich fúze v `DU04/build_hybrid.py` obsadila **všech 5 prvních příček** (`98.07 %–98.81 %`)!
- **Vliv rozlišení a geometrie (`bottom_center` vs `ios`):**
  - Zvětšení vstupu YOLO11n ze `640 px` na `1280 px` + `bottom_center` zvýšilo přesnost z **`84.15 %` na `97.40 %` (`+13.25 %`)**.
  - Přepnutí `YOLO11s (1280px)` z `ios` (`95.61 %`, 59 chyb) na `bottom_center` (`97.77 %`, 30 chyb) snížilo chyby téměř na polovinu, protože střecha vysokého auta v přední řadě už nevyvolá falešný poplach na prázdném místě za ním.
- **Srovnání segmentačních metod:** `DeepLabV3-ResNet50` dosáhl `95.16 %` (v hybridu s DU03 CNN **`98.66 %`**!), zatímco lehký `LRASPP-MobileNetV3` dosáhl `94.20 %` při bleskových **15.2 ms/snímek (65.9 FPS)**. `SSDLite320` selhal (`60.42 %`), protože zmenšení na `320×320` smaže vzdálená auta.
