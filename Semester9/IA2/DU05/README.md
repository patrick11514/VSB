# DU05 — Custom YOLO Training / Vlastní trénink modelu YOLO (5p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> **Status:** Complete pipeline, dataset download (`data/yolo_dataset/raw/01.jpg`–`10.jpg`), validation, pseudo-label helper, training, and benchmarking scripts are prepared and ready for manual annotation and training.

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
While DU04 evaluates **off-the-shelf COCO-pretrained detectors**, general street-level COCO weights struggle with oblique elevated security camera angles, severe perspective shrinkage in the furthest parking row (`~25×25 px` cars), and partial occlusions behind trees.

In DU05, you **annotate your own parking lot images** (`data/yolo_dataset/raw/01.jpg`–`10.jpg`) and **fine-tune a custom single-class (`0: vehicle`) YOLO detector** on AMD ROCm GPU, then tune training hyperparameters (`--imgsz`, `--base-model`, `--epochs`, `--lr0`, `--mosaic`, `--freeze`) and slot-mapping geometry (`ios`, `iou`, `bottom_center`) to beat DU04 pretrained YOLO on the **1,344 test slots**.

### 2. Prepared Pipeline & Files

| Script | Purpose |
| :--- | :--- |
| `data/download_data.py --only yolo` | Downloads `train-parking-for-yolo.zip` → `data/yolo_dataset/raw/` (10 raw surveillance images: `01.jpg`–`10.jpg`, already downloaded). |
| `DU05/prepare_yolo_dataset.py` | Validates YOLO `.txt` annotations (`class cx cy w h` in `[0..1]`), creates train/val split (`images/{train,val}`, `labels/{train,val}`), generates `data/yolo_dataset/dataset.yaml`. Optional `--pseudo-label` drafts initial `.txt` boxes via `yolo11n.pt` to speed up manual refinement! |
| `DU05/train.py` | Runs Ultralytics YOLO fine-tuning on AMD ROCm GPU (`device=0`), copies `best.pt` → `DU05/models/<tag>.pt`, creates `DU05/models/<tag>.json` slot-mapper spec, optionally evaluates immediately on the 1,344 test slots (`--eval-test`), and logs to `experiments/history.csv`. |
| `DU05/test.py` | Benchmarks all trained `DU05/models/*.json` models on the 1,344 test slots, computes `+fixed / -regressed` slots against a DU04 baseline (`--baseline`), and generates ROC, confusion matrix, and latency plots in `DU05/results/`. |

### 3. Step-by-Step Workflow (Manual Annotation → Training → Evaluation)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Step 1: Images are already downloaded in data/yolo_dataset/raw/ (01.jpg - 10.jpg)
ls data/yolo_dataset/raw/

# Step 2 (Option A - Manual from scratch):
#   Upload data/yolo_dataset/raw/*.jpg to https://www.makesense.ai/
#   Create 1 label: "vehicle", draw boxes around ALL cars (including tiny back-row cars!),
#   Export in YOLO format (.txt) and place 01.txt .. 10.txt inside data/yolo_dataset/raw/.
#
# Step 2 (Option B - Speed up with draft pseudo-labels, then manually fix):
python DU05/prepare_yolo_dataset.py --pseudo-label
#   Then upload both .jpg and draft .txt files to makesense.ai to correct missed/wrong boxes!

# Step 3: Validate annotations & build train/val split + dataset.yaml
python DU05/prepare_yolo_dataset.py

# Step 4: Train Experiment 1 — Baseline YOLO11n at 640px
python DU05/train.py \
  --base-model yolo11n.pt --epochs 50 --imgsz 640 --batch 4 \
  --mapping-mode ios --overlap-thresh 0.22 --tag y11n_640 --eval-test

# Step 5: Train Experiment 2 — High-Res 1280px (crucial for tiny back-row cars!)
python DU05/train.py \
  --base-model yolo11n.pt --epochs 60 --imgsz 1280 --batch 4 --lr0 0.005 \
  --mapping-mode bottom_center --overlap-thresh 0.12 --tag y11n_1280 --eval-test

# Step 6: Train Experiment 3 — Stronger backbone (yolo11s) + backbone freezing for small dataset
python DU05/train.py \
  --base-model yolo11s.pt --epochs 60 --imgsz 1280 --batch 4 --lr0 0.003 --freeze 10 \
  --mapping-mode bottom_center --overlap-thresh 0.12 --tag y11s_1280_frz10 --eval-test

# Step 7: Benchmark against DU04 pretrained YOLO and visually inspect
python DU05/test.py --baseline DU04/models/det_yolo11n_bottom_center_bc1280.json
python parking_explorer.py --compare DU04/models/det_yolo11n_bottom_center_bc1280.json DU05/models/y11s_1280_frz10.json
```

### 4. Key Hyperparameters & What They Do
- **`--imgsz` (`640` vs. `1280`):** Most impactful parameter for `1920×1080` surveillance lots — doubling input resolution preserves small distant cars in the top row.
- **`--mosaic` (`1.0` vs. `0.0`):** Stitches 4 training images together into one composite frame, creating multi-scale cars and preventing overfitting to the static camera background.
- **`--freeze` (`0` vs. `10`):** Freezes early backbone layers (pretrained COCO edges/textures) so only the detection neck/head adapts — prevents overfitting when only 10 annotated frames exist.
- **`--lr0`:** Initial learning rate (`0.01` default SGD; lower to `0.003–0.005` for gentle fine-tuning).
- **`--mapping-mode` (`ios` vs. `bottom_center`):** Can be edited inside `DU05/models/<tag>.json` without retraining!

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
Zatímco v `DU04` používáme obecné modely předtrénované na COCO (pohled z úrovně ulice), v `DU05` si **vlastnoručně oanotuješ parkovištní snímky** (`data/yolo_dataset/raw/01.jpg`–`10.jpg`) a **dotrénuješ vlastní YOLO detektor** pro jedinou třídu (`0: vehicle`) přesně pro perspektivu této bezpečnostní kamery (včetně malých aut v zadní řadě a částečných zákrytů za stromy).

### 2. Připravené skripty a stav
Všechny skripty i stažená surová data (`01.jpg`–`10.jpg`) jsou připravené k ručnímu oštítkování a tréninku:
- **`data/yolo_dataset/raw/`** — obsahuje 10 stažených trénovacích snímků (`01.jpg` až `10.jpg`).
- **`DU05/prepare_yolo_dataset.py`** — zkontroluje platnost YOLO `.txt` anotací (`class cx cy w h`), rozdělí snímky na `train`/`val` a vygeneruje `dataset.yaml`. Volitelně umí přes `--pseudo-label` předvyplnit návrhy boxů pomocí `yolo11n.pt` pro rychlejší ruční doladění v [makesense.ai](https://www.makesense.ai/).
- **`DU05/train.py`** — spustí trénink Ultralytics YOLO na AMD ROCm GPU, uloží `DU05/models/<tag>.pt` + konfigurační soubor mapování `DU05/models/<tag>.json`, a s `--eval-test` ihned změří přesnost na 1 344 testovacích místech.
- **`DU05/test.py`** — porovná všechny natrénované modely v `DU05/models/*.json` oproti předtrénovanému YOLO z `DU04` (včetně přesného počtu `+fixed / -regressed` míst) a vygeneruje grafy do `DU05/results/`.

### 3. Doporučený postup pro ruční anotaci a trénink
1. Otevři [makesense.ai](https://www.makesense.ai/), nahraj obrázky z `data/yolo_dataset/raw/` (případně nejprve předvyplň návrhy příkazem `python DU05/prepare_yolo_dataset.py --pseudo-label`).
2. Označ všechna zaparkovaná vozidla jednou třídou (`vehicle`) — obzvlášť pečlivě malá auta v nejvzdálenější řadě a auta částečně zakrytá stromy.
3. Exportuj anotace ve formátu **YOLO (`.txt`)** zpět do `data/yolo_dataset/raw/`.
4. Spusť `python DU05/prepare_yolo_dataset.py` a následně 2–3 experimenty přes `DU05/train.py` (viz příkazy výše: `imgsz=640` vs `1280`, `yolo11n` vs `yolo11s`, `--freeze 10`).
5. Vyhodnoť přes `python DU05/test.py` a zkus vytvořit hybrid s nejlepší CNN z DU03 pomocí `DU04/build_hybrid.py`.
