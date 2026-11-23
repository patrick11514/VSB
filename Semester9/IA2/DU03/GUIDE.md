# DU03 — Konvoluční neuronové sítě (CNN) v PyTorch (10b + Report max. 5 stran)

## 1. Cíl úkolu
Navrhnout, natrénovat a systematicky otestovat různé **konvoluční neuronové sítě (CNN)** na AMD ROCm GPU tak, aby se přímo z obrazových pixelů naučily prostorově invariantní příznaky a překonaly propad testovací přesnosti z `DU02`. Součástí úkolu je **report (max. 5 stran)** — použij šablonu [REPORT_TEMPLATE.md](REPORT_TEMPLATE.md).

---

## 2. Vysvětlení jednotlivých vrstev a architektur (`DU03/models.py`)

### Základní stavební vrstvy CNN
- **`nn.Conv2d(in_channels, out_channels, kernel_size=3, stride=1, padding=1, bias=False)`:**
  Klouzavé okno (filtr `3×3`), které sdílí stejné váhy po celém obrázku. Díky tomu detekuje hrany, rohy nebo tvary auta **nezávisle na tom, kde přesně v parkovacím místě se nachází** (*translační ekvivariance*). `padding=1` u `3×3` zachovává šířku a výšku mapy. `bias=False` se dává tehdy, když hned následuje BatchNorm (který už má vlastní posun `beta`).
- **`nn.BatchNorm2d(channels)` vs. `nn.GroupNorm(groups, channels)`:**
  Normalizuje příznakové mapy napříč dávkou (`BN`) nebo skupinami kanálů v jednom obrázku (`GN`), čímž zabraňuje explodujícím/mizícím gradientům a umožňuje vyšší učící krok.
- **`nn.ReLU(inplace=True)`:**
  Aktivace $\max(0, x)$ vnášející nelinearitu (`inplace=True` šetří VRAM).
- **`nn.MaxPool2d(2)`:**
  Zmenší prostorové rozlišení na polovinu výběrem maxima v oknech `2×2` — zvyšuje receptivní pole dalších vrstev a přidává lokální odolnost vůči drobnému posunu.
- **`nn.AdaptiveAvgPool2d((1, 1))` (Global Average Pooling — GAP):**
  Z každé příznakové mapy `(C, H, W)` udělá průměrem jedno číslo `(C, 1, 1)`. Nahrazuje obří `Flatten + Linear` vrstvy, dramaticky snižuje počet parametrů (prevence přeučení) a umožňuje síti přijímat různá vstupní rozlišení (`64×64`, `96×96`…).
- **`nn.Dropout(p)`:**
  Během tréninku náhodně vypíná část neuronů v klasifikační hlavě pro lepší generalizaci.

### Architektury v `DU03/models.py`
1. **`my_small_cnn` (`MySmallCNN`):** Přehledná 3-bloková baseline (`32 → 64 → 128` kanálů) s `BatchNorm`, `MaxPool` a `GAP`.
2. **`my_vgg` (`MyVGG`):** Styl VGG — dva `3×3` konvoluční kroky za sebou před každým poolingem (dva `3×3` filtry mají stejné receptivní pole jako `5×5`, ale s méně parametry a dvěma nelinearitami ReLU).
3. **`my_resnet` (`MyResNet`):** Vlastní reziduální síť se **skip-connections** (`out = ReLU(F(x) + shortcut(x))`). Zkratka nechává gradient volně protékat zpět i hlubokými vrstvami a řeší degradaci hlubokých sítí.
4. **`my_inception` (`MyInception`):** Mini GoogLeNet — v jednom bloku běží paralelně `1×1`, `3×3`, `5×5` konvoluce a `MaxPool` (s `1×1` bottleneck redukcí kanálů) a výsledky se spojí podél kanálů (`torch.cat`). Síť si tak sama vybírá malé i větší detaily.
5. **`my_depthwise` (`MyDepthwiseCNN`):** Styl MobileNet — rozkládá běžnou konvoluci na **Depthwise** (`groups=cin`, prostorově filtruje každý kanál zvlášť) + **Pointwise `1×1`** (kombinuje kanály). Stejná vyjadřovací síla za zlomek výpočtů a parametrů.
6. **Transfer Learning (`tl_resnet18`, `tl_mobilenet_v3_small`, `tl_vgg11_bn`):**
   Využívá předtrénované váhy z ImageNetu (`--pretrained`). Přepínač `--freeze-backbone` zmrazí extraktor a učí jen poslední klasifikační vrstvu; bez něj se jemně doladí (*fine-tuning*) celá síť.

### Ztrátové funkce, plánovače a augmentace (`DU03/train.py`)
- **`--loss ce | weighted_ce | focal | label_smooth`:**
  - `weighted_ce`: vyváží nepoměr tříd (`free` ~70 % vs. `full` ~30 %).
  - `focal`: násobí ztrátu faktorem $(1 - p_t)^\gamma$, takže síť se soustředí hlavně na těžké příklady (stíny, bílá auta) místo snadného asfaltu.
  - `label_smooth`: změkčí cíle (`0.05`) proti přílišné jistotě a přeučení.
- **`--augment none | basic | strong`:** `strong` přidává rotace, translaci/škálování, výraznější `ColorJitter` (simulace změn počasí/osvětlení) a `RandomErasing` (simulace částečného zákrytu).
- **`--export-onnx` & `--tensorboard`:** Exportuje `.onnx` graf (lze otevřít v aplikaci **Netron** i přímo načíst v `parking_explorer.py`) a ukládá křivky pro TensorBoard.

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Krok 1: Rychlá baseline (už máš vyzkoušeno s basic augmentací, zkus i bez ní pro srovnání)
python DU03/train.py --arch my_small_cnn --augment none --epochs 15 --tag noaug --eval-test
python DU03/train.py --arch my_small_cnn --augment strong --epochs 20 --tag strong --eval-test

# Krok 2: Srovnání vlastních architektur (VGG, ResNet, Inception, Depthwise) se silnou augmentací
python DU03/train.py --arch my_vgg --augment strong --epochs 20 --tag strong --eval-test
python DU03/train.py --arch my_resnet --augment strong --epochs 20 --tag strong --eval-test
python DU03/train.py --arch my_inception --augment strong --epochs 20 --tag strong --eval-test
python DU03/train.py --arch my_depthwise --augment strong --epochs 20 --tag strong --eval-test

# Krok 3: Ladění hyperparametrů (rozlišení 96x96, GroupNorm, Focal Loss, vyšší dropout)
python DU03/train.py --arch my_resnet --img-size 96 --norm gn --loss focal --dropout 0.35 --augment strong --epochs 20 --tag gn_focal96 --eval-test

# Krok 4: Transfer learning + export ONNX (pro Netron a prohlížeč) + TensorBoard
python DU03/train.py --arch tl_resnet18 --pretrained --img-size 96 --lr 3e-4 --augment strong --epochs 12 --tag tl --export-onnx --tensorboard --eval-test

# Krok 5: Souhrnný benchmark DU03 a vygenerování grafů pro report (DU03/results/)
python DU03/test.py
python compare_models.py --du DU03 --baseline DU03/models/my_small_cnn_baseline.pt

# Krok 6: Vizuální diagnostika chyb v prohlížeči
python parking_explorer.py --model DU03/models/ --model DU01/models/rf_lbp_n100.joblib
```

---

## 4. Tipy k obhajobě a psaní reportu
- Vždy porovnávej **Val Acc vs. Test Acc**: pokud je `Val Acc = 100%` a `Test Acc = 70%`, jde o **přeučení na světelné podmínky trénovací sady** (řeší se `--augment strong`, menším modelem, vyšším dropoutem nebo předtrénovanou sítí `tl_resnet18`).
- Zkus spustit `tensorboard --logdir runs/DU03` pro porovnání průběhů učení a otevři `.onnx` soubor v **Netronu** pro export schématu vlastní architektury do reportu.
- Tabulky a grafy pro 5-stránkový report vlož do šablony [REPORT_TEMPLATE.md](REPORT_TEMPLATE.md).
