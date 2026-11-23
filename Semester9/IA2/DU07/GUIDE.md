# DU07 — GAN (DCGAN) pro augmentaci trénovací sady (5b)

## 1. Cíl úkolu
Natrénovat generativní síť **DCGAN (Deep Convolutional GAN)** na parkovištních výřezech, vygenerovat syntetická data tříd `free` a `full` a v **řízeném A/B experimentu** objektivně ověřit, jak se změní testovací výkon klasifikátoru **bez GAN dat** oproti tréninku **s GAN daty**.

---

## 2. Vysvětlení vrstev a fungování DCGAN (`DU07/dcgan.py`)

DCGAN tvoří dvě soupeřící konvoluční sítě (**hra dvou hráčů**):

### A) Generátor (`DCGANGenerator`) — z náhodného šumu tvoří obrázek
- **Vstup:** Náhodný latentní vektor `z` délky `nz=100` (normální rozdělení).
- **`nn.ConvTranspose2d` (transponovaná konvoluce / „dekonvoluce“):** Postupně zvětšuje prostorové rozlišení: `1×1 → 4×4 → 8×8 → 16×16 → 32×32 → 64×64`.
- **`nn.BatchNorm2d` + `nn.ReLU`:** Stabilizuje tok gradientů uvnitř generátoru a zabraňuje kolapsu vah.
- **`nn.Tanh()` na výstupu:** Mapuje výsledné RGB pixely do intervalu `[-1, 1]` (stejně jako normalizované reálné trénovací obrázky).

### B) Diskriminátor (`DCGANDiscriminator`) — rozlišuje reálné vs. vygenerované obrázky
- **`nn.Conv2d` se `stride=2`:** Postupně zmenšuje `64×64 → 32×32 → 16×16 → 8×8 → 4×4 → 1×1` bez použití `MaxPool2d` (síť se sama naučí, jak snižovat rozlišení).
- **`nn.LeakyReLU(0.2)`:** Místo klasického `ReLU` propouští i malý záporný sklon (`0.2*x`), aby diskriminátor neměl „mrtvé“ neurony a vždy předával užitečný gradient zpět generátoru.
- **Výstup:** Skalární logit (`BCEWithLogitsLoss`).

### Stabilizační triky v `DU07/train_gan.py`
- **Oddělený trénink pro `free` a `full` (`--target-class both`):** Nejstabilnější varianta, protože každý generátor řeší jen jednu třídu (alternativou je podmíněný `--conditional` cDCGAN s `nn.Embedding`).
- **Inicializace `N(0, 0.02)` (`dcgan_weights_init`)** a **Adam `betas=(0.5, 0.999)`** (nižší momentum `beta1=0.5` brání rozkmitání hry G vs. D).
- **One-sided label smoothing (`0.9` místo `1.0` pro reálné obrázky):** Brání tomu, aby byl diskriminátor příliš sebejistý a přestal generátoru dávat užitečnou zpětnou vazbu.
- **Korektnost A/B experimentu (`DU07/compare_augmentation.py`):** Syntetická GAN data se přidávají **výhradně do trénovací množiny** — validační split i testovací sada (1 344 míst) zůstávají 100% reálné a identické!

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. (Volitelně) Stažení dedikovaného GAN datasetu (jinak se použije data/train_images)
python data/download_data.py --only gan

# 2. Natrénování DCGAN pro obě třídy na AMD GPU (průběžně ukládá mřížky do DU07/results/)
python DU07/train_gan.py --target-class both --epochs 60

# Vizuálně zkontroluj vygenerované vzorky: DU07/results/samples_free_ep060.png a samples_full_ep060.png!

# 3. Vygenerování syntetických obrázků (volitelně filtr kvality --min-d-score 0.40)
python DU07/generate.py --num-free 500 --num-full 500

# 4. Řízený A/B experiment na plných reálných datech (Bez GAN vs. S GAN)
python DU07/compare_augmentation.py --arch my_small_cnn --epochs 15 --tag full_data

# 5. Řízený A/B experiment v režimu málo reálných dat (20 % trénovacích dat -> zde GAN pomáhá nejvíc!)
python DU07/compare_augmentation.py --arch my_small_cnn --epochs 20 --train-fraction 0.20 --tag frac20

# 6. Porovnání obou modelů vizuálně v prohlížeči
python parking_explorer.py --compare DU07/models/baseline_my_small_cnn_frac20.pt DU07/models/gan_aug_my_small_cnn_frac20.pt
```

---

## 4. Tipy pro analýzu výsledků a obhajobu
- **Plný dataset vs. omezený dataset:** Když máš k dispozici všech 3 365 reálných trénovacích míst, syntetické obrázky nemusí přinést velké zlepšení (nebo mohou mírně zašumět). Když ale nasimuluješ nedostatek dat (`--train-fraction 0.15` nebo `0.20`), rozmanitost z DCGANu často zlepší generalizaci zřetelněji.
- **Jak poznat *mode collapse*:** Otevři obrázky `DU07/results/samples_*.png` — pokud všech 32 vygenerovaných výřezů vypadá téměř identicky nebo rozmazaně, uprav počet epoch, sniž `lr` nebo zapni `--min-d-score 0.45` při generování.
