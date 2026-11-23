# Průvodce iterativním vylepšováním modelů a přípravou na obhajobu

Tento dokument popisuje **systematický postup**, jak procházet od klasických příznaků (`DU01`) přes jednoduché neuronové sítě (`DU02`), konvoluční sítě (`DU03`), detektory a segmentaci (`DU04`–`DU05`), Vision Transformery (`DU06`) až po GAN augmentaci (`DU07`) — a u každé úpravy přesně ověřit, zda model zlepšila, nebo zhoršila.

---

## 1. Základní 4-kroková smyčka experimentování

U každého vylepšení postupuj vždy po **jedné změně najednou**, aby bylo jasné, co přineslo zlepšení:

### Krok 1: Vytvoř si baseline (výchozí bod) a spusť jednu hypotézu
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Příklad v DU03: baseline bez augmentace vs. silná augmentace
python DU03/train.py --arch my_small_cnn --augment none --epochs 15 --tag base --eval-test
python DU03/train.py --arch my_small_cnn --augment strong --epochs 15 --tag aug --eval-test
```

### Krok 2: Kvantifikuj rozdíl v `compare_models.py`
```bash
python compare_models.py \
  --model DU03/models/my_small_cnn_base.pt \
  --model DU03/models/my_small_cnn_aug.pt
```
Sleduj hlavně tyto 4 hodnoty:
1. **`Acc` a `F1` (`dAcc`, `dF1`)** — zda se zvýšila celková úspěšnost na 1 344 testovacích místech (nejen na validačních výřezech!).
2. **`AUC` (ROC-AUC)** — jak dobře model seřazuje pravděpodobnosti obsazení (nezávisle na pevném prahu `0.5`).
3. **`+fixed / -regressed slots`** — kolik konkrétních chyb předchozího modelu nová verze **opravila** a kolik dříve správných míst **pokazila**.
4. **`frame_ms`** — jak dlouho trvá zpracování celého snímku (56 míst) na AMD GPU.

### Krok 3: Prozkoumej zbývající chyby vizuálně v `parking_explorer.py`
```bash
python parking_explorer.py --compare DU03/models/my_small_cnn_base.pt DU03/models/my_small_cnn_aug.pt
```
- Stiskni **`[E]`** pro skok přímo na snímky s chybami.
- Na základě toho, *proč* konkrétní místa selhávají, zvol další experiment:
  - **Odlesky na mokrém asfaltu / dlouhé stíny stromů** → silnější `ColorJitter` a `RandomErasing` (`--augment strong`), nebo přejít na detekci objektů v `DU04` (`--backend yolo`).
  - **Malá auta v nejvzdálenější zadní řadě** → zvětšit vstupní rozlišení (`--img-size 96` v DU03 nebo `--imgsz 1280` v DU05).
  - **Vysoké auto v přední řadě překrývá prázdné místo za sebou** → v DU04/DU05 přepnout mapování z `ios` na `bottom_center`.
  - **Validace ~100 %, ale test ~65–75 %** → model se přeučuje pozice pixelů (řeší konvoluce, `BatchNorm`, `Dropout` nebo transfer learning).

### Krok 4: Sleduj celkovou historii a progresi
```bash
# Výpis všech zapsaných experimentů v experiments/history.csv
python compare_models.py --history

# Souhrnný benchmark napříč všemi DU + vygenerování grafu results/comparison/du_progression.png
python compare_models.py --all
```

---

## 2. Sdílené pomocné moduly v `common/`

Aby se kód neduplikoval mezi `DU01`–`DU07`, jsou společné funkce v kořenové složce `common/`:
- `common/paths.py` — automatické hledání datasetů (`data/` s fallbackem na `DU01/parking_template/`).
- `common/device.py` — výběr AMD ROCm GPU (`get_device("auto")`), fixace seedů a parametry `DataLoader`u.
- `common/dataset.py` — perspektivní narovnání 4-úhelníků (`extract_rectangle`), augmentační profily (`none` / `basic` / `strong`), `ParkingSlotDataset`, podpora pro injektáž GAN dat jen do trénovací části.
- `common/features.py` — klasické extraktory příznaků (`EdgeExtractor`, `HaarExtractor`, `HOGExtractor`, `LBPExtractor`).
- `common/geometry.py` — mapování detekčních boxů (`ios`, `iou`, `bottom_center`) a segmentačních masek (`segmask_to_slot_scores`) na 56 parkovacích polygonů.
- `common/models_base.py` — `UnifiedTorchPackage` pro jednotné ukládání `.pt` a export do `.onnx` (+ `.meta.json`).
- `common/adapters.py` & `common/registry.py` — jednotné rozhraní `predict_frame(frame, coords)` pro `.joblib`, `.pt`/`.pth`, `.onnx` i `.json`.
- `common/metrics.py` & `common/overlay.py` — metriky, slot-level diff, vykreslování grafů a překryvů pro `parking_explorer.py`.

---

## 3. Tahák k osobní prezentaci (`1.12.2026` / `8.12.2026`)

1. **Ukaž celkový příběh (`results/comparison/du_progression.png`):**
   - **DU01:** Proč Spatial LBP + Random Forest (~98 %) poráží Canny hrany a HOG při změnách osvětlení.
   - **DU02:** Proč MLP na syrových pixelech zkolabuje při doménovém posunu (99.5 % val → ~65 % test), zatímco `Model_0` nad LBP příznaky generalizuje (~98 %).
   - **DU03:** Proč konvoluční vrstvy samy nahrazují ruční příznaky díky sdílení vah a lokálním filtrům + ablační tabulka + graf z Netronu (`.onnx`).
   - **DU04 & DU05:** Rozdíl mezi klasifikací výřezu a detekcí celého obrazu, řešení zákrytů (`ios` vs `bottom_center`), přínos vlastního tréninku YOLO (`imgsz=1280`) a hybridní fúze.
   - **DU06:** Vlastní `MyViT` vs. CNN (proč Transformer nemá lokální induktivní bias) a přínos předtrénovaného `timm_vit_tiny`.
   - **DU07:** Ukázky vygenerovaných parkovacích míst z DCGANu a kontrolovaný A/B test vlivu syntetických dat (plný dataset vs. omezená data `--train-fraction 0.20`).
2. **Živá ukázka:** Spusť `python parking_explorer.py --model DU01/models/rf_lbp_n100.joblib --model DU03/models/<nejlepsi>.pt --model DU05/models/<nejlepsi>.json`, klávesou `[C]` ukaž živé A/B porovnání, `[B]` boxy z detektoru a `[E]` obtížné snímky.
