# DU01 — Analýza parkoviště: Klasické příznaky (6b)

## 1. Cíl úkolu
Klasifikovat každé z 56 parkovacích míst na kamerovém snímku jako **volné (`0`)** nebo **obsazené (`1`)** pomocí klasických metod počítačového vidění a statistického strojového učení (bez neuronových sítí).

---

## 2. Vysvětlení použitých metod, operací a parametrů

### A) Perspektivní rektifikace (`extract_rectangle` v `common/dataset.py`)
- Kamera snímá parkoviště šikmo — přední místa jsou velká a zadní malá/zkosená.
- Pro každé místo ze souboru `parking_map_python.txt` se vezmou 4 rohové body, seřadí se (`top-left`, `top-right`, `bottom-right`, `bottom-left`) a pomocí `cv2.getPerspectiveTransform` + `cv2.warpPerspective` se výřez narovná do pohledu shora („bird's-eye view“) o pevném rozměru `80×80` px.

### B) Klasická detekce hran — Canny (`EdgeExtractor`)
- **Princip:** Prázdný asfalt má málo ostrých hran, zaparkované auto má hrany oken, kapoty, masky a kol.
- **Kroky:** Převod do šedotónu → `GaussianBlur(5×5)` (potlačení zrnitého šumu asfaltu) → `cv2.Canny(low=80, high=140)` (hysterezní detekce hran) → spočítání bílých hranových pixelů (`countNonZero`).
- **Rozhodování:** Pokud je počet hranových pixelů > práh `decision_thresh` (ladí se `300`–`700`), je místo obsazené.
- **Výhoda / slabina:** Extrémně rychlé (~0.3 ms/místo), nepotřebuje trénink, ale ostré stíny větví na prázdném asfaltu mohou vyvolat falešné poplachy.

### C) Haar-like příznaky a integrální obraz (`HaarExtractor`)
- **Princip:** Rozdíly součtů jasu v sousedních obdélnících (`type-2-x` horizontální, `type-2-y` vertikální kontrast).
- **Integrální obraz (`integral_image`):** Předpočítá kumulativní součty pixelů, takže součet libovolně velkého obdélníku se spočítá v čase $O(1)$.
- **Výběr příznaků:** Na mřížce `16×16` existují tisíce kandidátních obdélníků; `ExtraTreesClassifier` vybere 150 nejdůležitějších (s nejvyšší Gini důležitostí) a nad nimi se trénuje **Random Forest**.

### D) HOG — Histogram orientovaných gradientů (`HOGExtractor`)
- **Princip:** Měří směry a sílu hran v lokálních buňkách `8×8` px (9 směrových košů $0^\circ–180^\circ$), normalizovaných po blocích `2×2` buněk (`L2-Hys`). Vznikne vektor délky **1 764**.
- **Klasifikátor:** `LinearSVC` (lineární SVM hledající oddělující nadrovinu s regularizací `C`) kalibrované přes `CalibratedClassifierCV` (aby umělo vracet pravděpodobnosti pro ROC-AUC), případně `RandomForestClassifier`.

### E) Spatial LBP — Lokální binární vzory (`LBPExtractor`)
- **Princip:** Pro každý pixel porovná jeho jas s $P=8$ sousedy na kružnici o poloměru $R=1$ a zapíše 8-bitový kód mikro-textury. Používají se tzv. **uniformní vzory** (max. 2 přechody `0↔1`, tedy 10 košů).
- **Prostorová mřížka (`4×4`):** Místo se rozdělí na 16 podoblastí a pro každou se spočítá normalizovaný histogram (celkem $16 \times 10 = 160$ čísel).
- **Proč vyhrává:** LBP porovnává jen *relativní* jas sousedů, takže je vysoce odolné vůči globálním změnám osvětlení (slunce vs. zataženo) a dokáže rozlišit jemnou strukturu asfaltu od textury auta.

### F) Ensemble (`EnsemblePackage`)
- Měkké hlasování (*soft voting*): vážený průměr pravděpodobností z nejlepších modelů (`Haar RF + HOG SVM + LBP SVM`). V praxi mívá nejvyšší ROC-AUC a téměř 100% recall (téměř žádné přehlédnuté auto).

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. Natrénování všech klasických modelů a uložení do DU01/models/*.joblib
python DU01/train.py
# (Nebo jen konkrétní rodinu příznaků: --only edge | haar | hog | lbp)
python DU01/train.py --only lbp

# 2. Vyhodnocení na 1 344 testovacích místech (generuje CSV, Markdown a grafy do DU01/results/)
python DU01/test.py

# 3. Porovnání modelů uvnitř DU01 vůči Canny baseline (uvidíš přesné ΔAcc a opravená místa)
python compare_models.py --du DU01 --baseline DU01/models/edge_canny_th500.joblib

# 4. Vizuální kontrola v Globálním prohlížeči
python parking_explorer.py --model DU01/models/
```

---

## 4. Co můžeš ladit a vylepšovat
1. **Parametry LBP:** V `DU01/train.py` zkus změnit `grid_shape=(6, 6)` nebo `(P=16, R=2)` pro jemnější zachycení detailů zadní řady.
2. **Kombinace s barvou:** Přidej v `common/features.py` jednoduché statistiky HSV kanálů (průměr a rozptyl sytosti) k LBP vektoru — bílá a černá auta na slunci pak méně splývají s asfaltem.
3. **Váhy ensemblu:** Otestuj větší váhu pro `lbp_best` (např. `[0.2, 0.2, 0.6]`) a ověř výsledek v `compare_models.py`.
4. **Tip k obhajobě:** Vysvětli rozdíl mezi *absolutním gradientem* (Canny/HOG citlivé na ostré stíny) a *relativní mikro-texturou* (LBP invariantní k jasu), a proč je `rf_haar` / `ensemble` bezpečný díky vysokému recallu.
