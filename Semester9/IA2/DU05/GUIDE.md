# DU05 — Vlastní trénink modelu YOLO (5b)

## 1. Cíl úkolu
Natrénovat **vlastní detektor vozidel YOLO** přímo na parkovištních snímcích (`train-parking-for-yolo.zip`) pomocí AMD ROCm GPU, doladit jeho parametry a porovnat, o kolik se zlepší oproti obecnému předtrénovanému COCO YOLO z `DU04` i oproti klasifikátorům z `DU01`–`DU03`.

---

## 2. Vysvětlení principu a klíčových parametrů

### Proč nestačí obecné předtrénované COCO YOLO z DU04?
- COCO dataset obsahuje běžné pohledy z ulice/autokamer. Bezpečnostní kamera na parkovišti ale snímá shora ze šikma, auta jsou často částečně zakrytá stromy nebo jinými auty a v zadní řadě mají jen ~`25×25` px.
- **Fine-tuningem (dotrénováním)** na vlastních snímcích z parkoviště se váhy detekční hlavy i krku přizpůsobí přesně perspektivě parkoviště a jediné třídě (`0: vehicle`).

### Formát anotací YOLO a struktura datasetu
- Ke každému obrázku `obr.jpg` patří textový soubor `obr.txt`, kde každý řádek představuje jedno auto v normalizovaných souřadnicích `[0..1]`:
  `class_id  center_x  center_y  width  height`
- Skript `DU05/prepare_yolo_dataset.py` umí dataset zkontrolovat, rozdělit na `train`/`val` a vytvořit `dataset.yaml` — a pokud snímky ještě štítky nemají, umí pomocí `--pseudo-label` předvyplnit návrhy boxů z `yolo11n.pt`, které pak jen rychle opravíš v [makesense.ai](https://www.makesense.ai/).

### Nejdůležitější parametry při ladění (`DU05/train.py`)
- **`--base-model`:** `yolo11n.pt` (nejrychlejší), `yolo11s.pt` / `yolo11m.pt` (přesnější na drobná vzdálená auta), případně `yolo26n.pt` (pokud je dostupné).
- **`--imgsz` (`640` vs. `960` vs. `1280`):** Pro parkoviště `1920×1080` je to **nejdůležitější parametr**. Při `640` se zadní auta smrsknou natolik, že je detektor přehlédne; `960` nebo `1280` dramaticky zlepší detekci zadní řady.
- **`--mosaic` (`1.0` vs `0.0`):** Mozaiková augmentace skládá 4 snímky do jednoho — učí síť detekovat menší auta a brání přeučení pozadí.
- **`--freeze`:** Zamrazí prvních `N` vrstev páteře (např. `--freeze 10`), což pomáhá při malém počtu oštítkovaných snímků.
- **`--mapping-mode` & `--overlap-thresh`:** Parametry převodu boxů na 56 parkovacích míst uložené do `DU05/models/<tag>.json`. Můžeš je měnit i bez přetrénování!

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. Stažení trénovacích snímků pro YOLO do data/yolo_dataset/raw/
python data/download_data.py --only yolo

# 2a. Pokud už máš .txt anotace (např. z makesense.ai), ověř je a rozděl train/val:
python DU05/prepare_yolo_dataset.py

# 2b. Pokud .txt anotace chybí, vygeneruj předběžné návrhy pro rychlou úpravu:
python DU05/prepare_yolo_dataset.py --pseudo-label

# 3. Základní trénink YOLO11n na AMD GPU (40 epoch, 640px) + okamžitý test na 1 344 místech
python DU05/train.py --base-model yolo11n.pt --epochs 40 --imgsz 640 --tag y11n_640 --eval-test

# 4. Vylepšená iterace: větší rozlišení 1280px + silnější model yolo11s + nižší batch kvůli VRAM
python DU05/train.py --base-model yolo11s.pt --epochs 50 --imgsz 1280 --batch 4 --lr0 0.005 --tag y11s_1280 --eval-test

# 5. Porovnání napříč úkoly: DU01 vs DU04 (předtrénované YOLO) vs DU05 (vlastní YOLO) vs DU03 (CNN)
python compare_models.py \
  --model DU01/models/rf_lbp_n100.joblib \
  --model DU04/models/det_yolo11n_ios.json \
  --model DU05/models/y11n_640.json \
  --model DU05/models/y11s_1280.json

# 6. Živá vizuální kontrola v prohlížeči
python parking_explorer.py --model DU01/models/rf_lbp_n100.joblib --model DU05/models/y11s_1280.json
```

---

## 4. Tipy pro vylepšení a obhajobu
- Při vytváření vlastních anotací pečlivě označ i malá auta v horní řadě a částečně zakrytá auta za stromy — právě tam vlastní YOLO nejvíce překoná obecné modely z DU04.
- Porovnej `--mapping-mode ios` vs `bottom_center` a zkus natrénované YOLO zkombinovat s nejlepší CNN z DU03 přes `DU04/build_hybrid.py --detector DU05/models/y11s_1280.json --classifier DU03/models/<nejlepsi>.pt --eval`.
