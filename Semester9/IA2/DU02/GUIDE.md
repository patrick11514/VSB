# DU02 — Neuronové sítě v PyTorch (MLP) (4b)

## 1. Cíl úkolu
Navázat na klasické metody z `DU01` a natrénovat plně propojené neuronové sítě (**MLP — Multi-Layer Perceptron**) v PyTorch podle cvičení `C03` (`01-torch-dataset.py`, `02-torch-model0.py`, `03-torch-trainloop.py`) s akcelerací na AMD ROCm GPU.

---

## 2. Vysvětlení vrstev, architektur a tréninkové smyčky

### Vstupní pipeline (`common/dataset.py`)
- `Resize((48, 48))`: Sjednotí velikost výřezu parkovacího místa.
- `ToTensor()`: Převede `uint8` obrázek `[0..255]` tvaru `(H, W, C)` na `float32` tenzor `[0.0..1.0]` tvaru `(C, H, W)`.
- `Normalize(mean, std)`: Vycentruje hodnoty kolem nuly (standardizace pro rychlejší a stabilnější konvergenci gradientního sestupu).

### Vrstvy použité v `DU02/src/models.py`
- **`nn.Flatten()`:** Rozvine 2D/3D obrázek `(C, H, W)` (např. `3×48×48 = 6 912`) do jednoho 1D vektoru. **Důsledek:** ztrácí se 2D prostorová struktura a sousední pixely se od sebe nijak neodlišují!
- **`nn.Linear(in_features, out_features)`:** Plně propojená vrstva ($y = W x + b$). Každý vstupní pixel má vlastní samostatnou váhu ke každému neuronu.
- **`nn.ReLU()`:** Nelineární aktivační funkce $\max(0, x)$. Bez ní by libovolný počet lineárních vrstev zkolaboval do jediné lineární transformace.
- **`nn.BatchNorm1d(dim)`:** Normalizuje aktivace v každé mini-dávce (*mini-batch*) na nulový průměr a jednotkový rozptyl — zrychluje učení hlubších MLP a stabilizuje gradienty.
- **`nn.Dropout(p)`:** Během tréninku náhodně vynuluje část neuronů s pravděpodobností `p` (např. `0.2`), čímž nutí síť nespoléhat se na jednotlivé pixely (regularizace proti přeučení).

### Modely v `DU02/train.py`
1. **`LinearClassifier`:** Pouze `Flatten -> Linear(6912, 2)` (lineární / logistická regrese).
2. **`Model_1` (`c03_model1_small`):** 1 skrytá vrstva (`64` neuronů) nad pixely.
3. **`MLP_Medium`:** 2 skryté vrstvy (`128 -> 64`) s Dropoutem (varianta RGB, Grayscale i s augmentací).
4. **`MLP_Deep`:** 3 skryté vrstvy (`256 -> 128 -> 32`) s `BatchNorm1d` a `Dropout(0.3)`.
5. **`Model_0` (`c03_model0_lbp`):** MLP (`160 -> 64 -> 32 -> 2`) trénované **ne nad pixely**, ale nad **160-rozměrným Spatial LBP vektorem**.

### Ztrátová funkce a optimalizace
- **`nn.CrossEntropyLoss()`:** Spojuje `LogSoftmax` a `NLLLoss` nad surovými výstupy (*logits*).
- **`SGD(momentum=0.9)` / `Adam` / `AdamW`:** Optimalizátory upravující váhy podle gradientu; `AdamW` odděluje *weight decay* (L2 regularizaci) od adaptivního kroku.
- **`ReduceLROnPlateau`:** Automaticky sníží *learning rate* na polovinu, pokud se validační F1-skóre 2 epochy nezlepší.

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. Natrénování všech 7 variant DU02 na AMD GPU
python DU02/train.py

# 2. Rychlý experiment jen s jedním modelem (např. silnější augmentace a vyšší dropout)
python DU02/train.py --only-model mlp_medium_rgb_aug --augment strong --dropout 0.35 --epochs 20 --tag strong

# 3. Vyhodnocení na 1 344 testovacích místech
python DU02/test.py

# 4. Porovnání DU02 proti DU01
python compare_models.py --du DU01 --du DU02 --baseline DU01/models/rf_lbp_n100.joblib

# 5. Prohlédnutí predikcí v prohlížeči
python parking_explorer.py --model DU02/models/
```

---

## 4. Klíčové zjištění pro obhajobu (most k DU03)
- **Proč MLP na syrových pixelech dosáhnou ~99.5 % na validaci, ale jen ~63–69 % na testu?**
  1. **Absence translační invariantnosti:** Každý pixel `(x, y)` má pevně přiřazenou váhu. Posune-li se auto o pár pixelů nebo se změní úhel pohledu, aktivují se úplně jiné váhy.
  2. **Doménový posun:** Trénovací sada pochází z podobných světelných podmínek, kdežto 24 testovacích snímků obsahuje déšť, odlesky na mokrém asfaltu a západ slunce. Plně propojená síť si zapamatovala konkrétní hodnoty jasu pixelů.
- **Proč `c03_model0_lbp` vystřelí na ~98 %?** Protože ruční příznak LBP odstranil citlivost na absolutní jas i drobné posuny. V **`DU03` (CNN)** tento ruční extraktor nahradíme naučitelnými konvolučními filtry!
