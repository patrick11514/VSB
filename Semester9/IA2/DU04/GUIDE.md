# DU04 — Detekce objektů a segmentace (R-CNN / SSD / YOLO / DeepLab) + Hybridní fúze (5b)

## 1. Cíl úkolu
Namísto nezávislé klasifikace 56 samostatně vyříznutých míst použít **předtrénované detektory objektů a modely sémantické/instanční segmentace** na celý `1920×1080` kamerový snímek, převést jejich výstupy na obsazenost 56 parkovacích polygonů a **zkombinovat je s klasifikátory z DU01–DU03** (Hybridní fúze).

---

## 2. Vysvětlení metod, vrstev a geometrického mapování

### A) Dvoufázové vs. jednofázové detektory (`DU04/run_detectors.py`)
1. **Faster R-CNN (`fasterrcnn_mobilenet_v3_large_fpn`, `fasterrcnn_resnet50_fpn_v2`):**
   - *Fáze 1 — Backbone + FPN + RPN:* Konvoluční páteř (ResNet/MobileNet) s **FPN (Feature Pyramid Network)** spojuje příznakové mapy z více rozlišení (aby se našla velká auta vepředu i malá vzadu). **RPN (Region Proposal Network)** navrhuje kandidátní oblasti (*anchors*).
   - *Fáze 2 — RoI Align + Klasifikační/Regresní hlava:* Z každého návrhu vyřízne pevné příznaky a zpřesní třídu + souřadnice rámečku, následně vyčistí překrývající se boxy pomocí **NMS (Non-Maximum Suppression)**. Bývá přesnější na menší objekty, ale pomalejší.
2. **SSD (`ssdlite320_mobilenet_v3_large`):**
   - Jednofázový detektor bez RPN — předpovídá třídy i posuny rámečků přímo z několika rozlišení páteřní sítě najednou. Je rychlý, ale na malém rozlišení (`320×320`) hůře vidí vzdálenou řadu aut.
3. **YOLO (`yolo11n.pt`, `yolo11m.pt`, `yolo26m.pt`):**
   - Moderní jednofázový detektor s páteří (CSPDarknet/C3k2) + krkem (PAN-FPN) + oddělenou (*decoupled*) detekční hlavou. Velmi rychlý na AMD ROCm GPU; z COCO tříd filtrujeme vozidla (`car`, `motorcycle`, `bus`, `truck`).

### B) Sémantická a instanční segmentace
- **DeepLabV3 (`deeplabv3_resnet50`) & LRASPP (`lraspp_mobilenet_v3_large`):**
  - Predikuje třídu pro **každý jednotlivý pixel** obrazu. DeepLabV3 využívá **atrous (dilated) konvoluce** a modul **ASPP (Atrous Spatial Pyramid Pooling)** pro zachycení širokého kontextu bez ztráty rozlišení.
- **YOLO-seg (`yolo11n-seg.pt`):**
  - Instanční segmentace: ke každému detekovanému autu vrací kromě obdélníku i přesnou binární masku obrysu vozidla.

### C) Mapování boxů a masek na 56 parkovacích polygonů (`common/geometry.py`)
- **`ios` (Intersection over Slot):** Podíl plochy parkovacího polygonu, který je zakryt boxem auta ($\frac{\text{plocha}(box \cap slot)}{\text{plocha}(slot)}$). Lepší než IoU, protože velký box auta může přesahovat ven z úzkého šikmého slotu.
- **`iou` (Intersection over Union):** Klasický průnik dělený sjednocením.
- **`bottom_center`:** Testuje, zda **spodní střed** detekovaného auta (`y_ratio = 0.72` výšky boxu — přibližně podvozek/kola) leží uvnitř polygonu parkovacího místa. **Proč je to důležité:** u šikmého pohledu může vysoké SUV v přední řadě horní částí boxu zasahovat do prázdného místa v řadě za ním — `bottom_center` tento falešný poplach odfiltruje!
- **Segmentační maska (`segmask_to_slot_scores`):** Počítá procento pixelů vozidla uvnitř každého parkovacího polygonu (výchozí práh `fill_thresh = 0.20`).

### D) Hybridní fúze (`DU04/build_hybrid.py`)
Spojí pravděpodobnosti z celosnímkového detektoru ($p_{\text{det}}$) a patch klasifikátoru z DU01–DU03 ($p_{\text{cls}}$):
- **`weighted`:** $\alpha \cdot p_{\text{det}} + (1-\alpha) \cdot p_{\text{cls}}$
- **`gated`:** Pokud si je patch klasifikátor jistý ($p_{\text{cls}} < 0.25$ nebo $> 0.75$), použije se jeho výrok; v nejisté zóně rozhodne vážený průměr s detektorem.
- **`max`:** Konzervativní $\max(p_{\text{det}}, p_{\text{cls}})$ — maximalizuje *recall* (nechce přehlédnout žádné auto).

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. Předtrénované YOLO11 s mapováním IoS (stáhne váhy při prvním spuštění)
python DU04/run_detectors.py --backend yolo --weights yolo11n.pt --mapping-mode ios --overlap-thresh 0.22 --eval

# 2. Experiment: přepnutí na bottom_center + vyšší rozlišení imgsz=1280 pro zadní řadu
python DU04/run_detectors.py --backend yolo --weights yolo11n.pt --imgsz 1280 --conf 0.18 --mapping-mode bottom_center --overlap-thresh 0.12 --tag bc1280 --eval

# 3. Faster R-CNN, SSD a Sémantická segmentace DeepLabV3 / YOLO-seg
python DU04/run_detectors.py --backend fasterrcnn --weights fasterrcnn_mobilenet_v3_large_fpn --eval
python DU04/run_detectors.py --backend ssd --weights ssdlite320_mobilenet_v3_large --eval
python DU04/run_detectors.py --backend deeplab --weights deeplabv3_resnet50 --fill-thresh 0.20 --eval
python DU04/run_detectors.py --backend yolo_seg --weights yolo11n-seg.pt --fill-thresh 0.20 --eval

# 4. Hybridní fúze: spojení nejlepšího detektoru s klasifikátorem z DU01 nebo DU03
python DU04/build_hybrid.py \
  --detector DU04/models/det_yolo11n_bottom_center_bc1280.json \
  --classifier DU03/models/my_small_cnn_baseline.pt \
  --strategy weighted --alpha 0.5 --eval

# 5. Vizuální kontrola v prohlížeči ([B] přepíná boxy, [K] přepíná segmentační masku!)
python parking_explorer.py --model DU04/models/
```

---

## 4. Tipy pro ladění a obhajobu
- V `parking_explorer.py` si zapni **`[B]`** (žluté detekční boxy) a **`[V]`** (pravděpodobnosti): okamžitě uvidíš, zda problém způsobil detektor (auto vůbec nenašel → sniž `--conf` nebo zvyš `--imgsz`), nebo mapování na slot (box zasahuje do vedlejšího místa → použij `bottom_center`).
- Ukážkou v `build_hybrid.py` můžeš přímo na obhajobě doložit, kolik chyb detektoru opravil klasifikátor výřezů (`+fixed / -regressed slots`).
