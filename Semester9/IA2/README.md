# IA2 — Analýza obrazu II: Jednotný framework pro analýzu parkoviště

Postupný experimentální framework pro všechny úkoly (**DU01 – DU07**) ze předmětu Analýza obrazu II ([Analýza obrazu II__br_ (Image Analysis II) _ MRL.pdf](Analýza%20obrazu%20II__br_%20(Image%20Analysis%20II)%20_%20MRL.pdf)), připravený pro akceleraci na **AMD ROCm GPU** v conda prostředí `torchAMD`.

---

## 1. Prostředí a stažení datasetů

```bash
# Aktivace conda prostředí s podporou AMD ROCm (PyTorch)
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Stažení základních datasetů (24 testovacích snímků + 4 207 trénovacích výřezů)
python data/download_data.py --only core

# Volitelně: stažení datasetu pro vlastní trénink YOLO (DU05) a GAN (DU07)
python data/download_data.py --only yolo
python data/download_data.py --only gan
```

---

## 2. Globální nástroje (společné pro všechna DU)

### Globální prohlížeč modelů (`parking_explorer.py` / `visual_analysis.py`)
Umožňuje prohlížet predikce **jakéhokoliv modelu** pro všech 56 parkovacích míst na snímku, rychle mezi modely přepínat a sledovat, kde model chybuje nebo co oproti jinému opravil:

```bash
# Automatické vyhledání všech modelů napříč DU01–DU07
python parking_explorer.py

# Předání konkrétních modelů (.joblib, .pt, .onnx, .json) i celých složek (opakovatelný --model)
python parking_explorer.py \
  --model DU01/models/ \
  --model DU03/models/my_small_cnn_baseline.onnx \
  --model DU05/models/custom_yolo11n.json

# Přímé srovnání dvou modelů vedle sebe (A/B režim: Azurová = model B opravil chybu A, Fialová = regrese)
python parking_explorer.py --compare DU01/models/rf_lbp_n100.joblib DU03/models/my_small_cnn_baseline.pt

# Export všech 24 testovacích snímků bez GUI (headless)
python parking_explorer.py --model DU01/models/rf_lbp_n100.joblib --save-all --output-dir results/vis
```

**Ovládání v prohlížeči:**
- `[A/D]` nebo `Šipky` — předchozí / další snímek
- `[M / .]` a `[Shift+M / ,]` nebo `[1–9]` — přepínání mezi načtenými modely
- `[F]` — filtrování modelů podle úkolu (`ALL` / `DU01` / `DU02` / …)
- `[E]` — skok na další snímek, kde má aktuální model alespoň jednu chybu
- `[B]` / `[K]` / `[V]` — zapnutí/vypnutí detekčních boxů / segmentační masky / pravděpodobností
- `[C]` — přepnutí A/B porovnání dvou modelů vedle sebe
- `[Mezerník]` — automatické přehrávání | `[S]` — uložení snímku | `[Q]` / `[ESC]` — konec

### Globální benchmark a sledování iterací (`compare_models.py`)

```bash
# Vyhodnocení všech modelů napříč DU01–DU07 + graf progrese (results/comparison/du_progression.png)
python compare_models.py --all

# Srovnání všech experimentů uvnitř jednoho úkolu (např. DU03)
python compare_models.py --du DU03

# Porovnání konkrétních modelů (vypíše přesné delty ΔAcc, ΔF1 a počet +opravených/-zhoršených míst)
python compare_models.py \
  --model DU01/models/rf_lbp_n100.joblib \
  --model DU03/models/my_small_cnn_baseline.pt

# Výpis historie všech zaznamenaných běhů z experiments/history.csv
python compare_models.py --history
```

---

## 3. Přehled domácích úkolů (`DU01` – `DU07`)

Každá složka obsahuje vlastní podrobný návod `GUIDE.md` se sekcemi **Co udělat**, **Jak to udělat** a **Vysvětlení vrstev a principů**:

| Složka | Téma úkolu (body) | Návod a hlavní skripty |
| :--- | :--- | :--- |
| **`DU01/`** | Klasické příznaky: Canny, Haar, HOG, Spatial LBP, Ensemble (6b) | [DU01/GUIDE.md](DU01/GUIDE.md) · `DU01/train.py`, `DU01/test.py` |
| **`DU02/`** | Neuronové sítě (PyTorch MLP): Linear, Model_0 (LBP), Model_1, Deep MLP (4b) | [DU02/GUIDE.md](DU02/GUIDE.md) · `DU02/train.py`, `DU02/test.py` |
| **`DU03/`** | Konvoluční sítě (CNN): MySmallCNN, MyVGG, MyResNet, MyInception, MyDepthwise, Transfer Learning (10b + Report) | [DU03/GUIDE.md](DU03/GUIDE.md) · `DU03/train.py`, `DU03/test.py`, [REPORT_TEMPLATE.md](DU03/REPORT_TEMPLATE.md) |
| **`DU04/`** | Předtrénované detektory/segmentace (YOLO, Faster R-CNN, SSD, DeepLab) + Hybridní fúze (5b) | [DU04/GUIDE.md](DU04/GUIDE.md) · `DU04/run_detectors.py`, `DU04/build_hybrid.py` |
| **`DU05/`** | Vlastní trénink YOLO a geometrické mapování na parkovací místa (5b) | [DU05/GUIDE.md](DU05/GUIDE.md) · `DU05/prepare_yolo_dataset.py`, `DU05/train.py` |
| **`DU06/`** | Vision Transformer (`MyViT` od nuly i předtrénovaný `timm` ViT) (5b) | [DU06/GUIDE.md](DU06/GUIDE.md) · `DU06/train.py` |
| **`DU07/`** | Generativní sítě (DCGAN) pro augmentaci datasetu a řízený A/B experiment (5b) | [DU07/GUIDE.md](DU07/GUIDE.md) · `DU07/train_gan.py`, `DU07/generate.py`, `DU07/compare_augmentation.py` |

Podrobný postup iterativního zlepšování modelů a přípravu k osobní prezentaci najdeš v [WORKFLOW_GUIDE.md](WORKFLOW_GUIDE.md).
