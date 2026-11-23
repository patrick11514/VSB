# DU03 Experimentální report: Konvoluční neuronové sítě pro analýzu parkoviště
*(Výsledný exportovaný dokument musí mít maximálně 5 stran)*

**Autor:** Patrick  
**Předmět:** Analýza obrazu II (IA2 / ANO2) — VŠB-TUO  
**Hardware:** AMD Radeon RX 9060 XT (ROCm PyTorch)

---

## 1. Cíl práce a datová sada
- **Trénovací sada:** 4 207 perspektivně narovnaných výřezů parkovacích míst (`2 968` volných, `1 239` obsazených), stratifikované rozdělení 80 % trénink / 20 % validace.
- **Testovací benchmark:** 24 celých kamerových snímků (`1 344` oštítkovaných míst: `918` volných, `426` obsazených) za různých světelných a povětrnostních podmínek (slunce, mokrý asfalt po dešti, soumrak).
- **Motivace po DU01 a DU02:** MLP sítě nad syrovými pixely dosáhly ~99.5 % na validaci, ale jen 63–69 % na testovací sadě kvůli absenci translační invariantnosti a silnému přeučení na jas pixelů. Konvoluční sítě se učí sdílené lokální filtry přímo z obrazu.

## 2. Navržené a testované architektury
*(Stručně popiš navržené sítě `MySmallCNN`, `MyVGG`, `MyResNet`, `MyInception`, `MyDepthwiseCNN` a transfer learning `tl_resnet18` — můžeš vložit obrázek grafu exportovaného z `.onnx` v nástroji Netron.)*

## 3. Přehled provedených experimentů a ablací
*(Doplň hodnoty naměřené pomocí `python compare_models.py --du DU03` a `DU03/results/test_metrics.md`)*

| Experiment | Architektura | Augmentace | Norm / Dropout | Loss / LR | Val Acc | Test Acc | Test F1 | ROC-AUC | ms / snímek |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline (bez aug.) | `my_small_cnn` | none | BN / 0.25 | CE / 1e-3 | | | | | |
| + Základní aug. | `my_small_cnn` | basic | BN / 0.25 | CE / 1e-3 | | | | | |
| + Silná aug. | `my_small_cnn` | strong | BN / 0.25 | CE / 1e-3 | | | | | |
| Vlastní VGG | `my_vgg` | strong | BN / 0.35 | CE / 1e-3 | | | | | |
| Vlastní ResNet | `my_resnet` | strong | BN / 0.25 | CE / 1e-3 | | | | | |
| Vlastní Inception | `my_inception` | strong | BN / 0.25 | CE / 1e-3 | | | | | |
| Depthwise CNN | `my_depthwise` | strong | BN / 0.20 | CE / 1e-3 | | | | | |
| Ladění (96px + Focal) | `my_resnet` | strong | GN / 0.35 | Focal / 1e-3 | | | | | |
| Transfer Learning | `tl_resnet18` | strong | Pretrained | CE / 3e-4 | | | | | |

## 4. Křivky učení a vizuální analýza chyb
- Vlož vygenerované grafy z `DU03/results/`: `roc_curves.png`, `confusion_matrices.png` a průběhy tréninku `curves_<nejlepsi>.png`.
- Vlož 1–2 snímky z `parking_explorer.py` (např. A/B srovnání baseline vs. nejlepší CNN na snímcích s mokrým asfaltem nebo vzdálenou zadní řadou).

## 5. Závěr
- Kvantifikuj posun od DU02 pixelového MLP → DU01 Spatial LBP → nejlepší CNN v DU03.
- Zhodnoť, která úprava (augmentace, normalizace, reziduální spojení, rozlišení nebo transfer learning) přinesla největší nárůst testovací generalizace a jaký je kompromis mezi přesností a latencí.
