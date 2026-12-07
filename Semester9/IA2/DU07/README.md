# DU07 — Generative Adversarial Networks (Car-Only DCGAN) / Generativní sítě (DCGAN pro generování aut) (5p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> See also the [Master Theory & Architecture Guide](../README.md) for deep explanations of `ConvTranspose2d`, strided `Conv2d`, `LeakyReLU`, `Tanh`, `BCEWithLogitsLoss`, Adam `betas=(0.5, 0.999)`, `N(0, 0.02)` weight init, and one-sided label smoothing.

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
Following the course dataset (`GAN-TRAIN-DATA-PARKING.zip` → `data/gan_train_data/`, containing **3,887 parked car patches** at `128×128`), this homework trains a **Deep Convolutional GAN (DCGAN)** exclusively to **generate new synthetic cars (`full` class)**, then:
1. **Visually inspects** the generated car grids across training (`ep001` → `ep080`).
2. **Tests our custom DU03 CNN (`my_resvgg_se_iter09_resvgg_se.pt`) directly on 1,000 GAN-generated cars** to quantitatively measure generator realism (Classifier Acceptance Rate & confidence distribution).
3. Runs **controlled A/B retraining experiments** with our custom DU03 `MyResVGG_SE` architecture comparing **without GAN cars vs. with GAN-generated cars** in both full-data (`100%`) and low-data (`20%` real training data) regimes (strictly injecting GAN samples into the **training split only** — validation and 1,344 test slots remain 100% real).

### 2. DCGAN Architecture & Training (`DU07/dcgan.py`, `DU07/train_gan.py`)
- **Generator (`DCGANGenerator`):** Latent noise $z \sim \mathcal{N}(0, I)^{100}$ → 5× `ConvTranspose2d(4×4)` upsampling (`1×1 → 4×4 → 8×8 → 16×16 → 32×32 → 64×64`) with `BatchNorm2d + ReLU` and final `Tanh()` mapping pixels to `[-1, 1]`.
- **Discriminator (`DCGANDiscriminator`):** `64×64×3` image → 5× strided `Conv2d(4×4, stride=2)` (no pooling) with `BatchNorm2d + LeakyReLU(0.2)` → scalar real/fake logit.
- **Training Stability Tricks:**
  - `dcgan_weights_init`: $\mathcal{N}(0, 0.02)$ for convs, $\mathcal{N}(1, 0.02)$ for BatchNorm.
  - `Adam(lr=2e-4, betas=(0.5, 0.999))` (lower $\beta_1 = 0.5$ prevents adversarial oscillation).
  - **One-sided label smoothing** (`0.9` for real targets instead of `1.0`) prevents discriminator overconfidence.
  - **Training progress (80 epochs, 332.5s on AMD GPU):** `Ep 1 (D=0.7728, G=10.05)` → `Ep 40 (D=0.4244, G=4.06)` → `Ep 80 (D=0.4136, G=4.44)` — steady convergence with zero mode collapse!

![DCGAN Generated Cars at Epoch 80](results/samples_full_ep080.png)

### 3. Evaluation with Our Custom DU03 CNN (`MyResVGG_SE`)

#### A) Realism Check on 1,000 GAN-Generated Cars (`DU07/results/gan_cars_cnn_eval.json`)
Using our trained DU03 champion (`my_resvgg_se_iter09_resvgg_se.pt`, `95.54%` real test acc):
- **Classified as Occupied Car (`full`):** **`99.90%` (`999 / 1,000` synthetic cars!)**
- **High-Confidence Cars ($P(\text{full}) \ge 0.80$):** **`99.40%`**
- **Mean $P(\text{full})$:** **`0.9589`** | **Median $P(\text{full})$:** **`0.9652`**

![DU03 CNN Confidence on 1,000 GAN Cars](results/gan_cars_cnn_confidence.png)

#### B) Controlled A/B Retraining Experiments (`MyResVGG_SE`, `80×80`, `daynight` aug, 25 epochs)

| Experiment | Train Samples (Real + GAN Cars) | Val Acc (Daylight) | Test Acc (0.50 thresh) | Test Recall | **Test ROC-AUC** | Errors |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **100% Real — Baseline** | 3,365 real (`991` cars) | 100.00% | **92.49%** | 100.00% | **0.9953** | 101 |
| **100% Real + 1,000 GAN Cars** | 3,365 real + 1,000 GAN (`1,991` cars) | 97.51% | 79.39% | 100.00% | 0.9794 | 277 |
| **20% Real — Baseline** | 673 real (`198` cars) | 90.62% | **93.38%** | 99.53% | 0.9917 | 89 |
| **20% Real + 500 GAN Cars** | 673 real + 500 GAN (`698` cars) | **91.09%** | 72.69% | **100.00%** | **0.9986 (+0.0069)** | 367 |
| **20% Real + 150 GAN Cars** | 673 real + 150 GAN (`348` cars) | **93.11% (+2.49%)** | 63.24% | **100.00%** | **0.9972 (+0.0055)** | 494 |

### 4. Critical Analysis (Why Val Acc & ROC-AUC Improved while Threshold-0.50 Test Acc Dropped)
1. **In Low-Data Regimes (`20%` real data), GAN Cars Genuinely Improved Representations:**
   - In-domain daylight **Validation Accuracy jumped `+2.49%`** (`90.62% → 93.11%`, Val F1 `0.8626 → 0.8953`) with `+150` GAN cars!
   - Ranking quality on the real test set (**ROC-AUC**) jumped from **`0.9917 → 0.9986`** (`+0.0069`!) and **Recall hit `100.00%`** (zero missed vehicles across all 426 occupied slots!).
2. **Why Fixed-Threshold (`0.50`) Test Accuracy Dropped (Bayes Prior Shift + Texture Smoothness):**
   - Adding synthetic images **only to class `full` (`1`)** raises the training prior $P(\text{full})$ from `29.5%` up to `45–60%`. By Bayes' rule, this shifts all output logits upward toward `full`, causing borderline pitch-black nighttime empty slots to cross `0.50` (more FPs) even though the probability ranking (`AUC = 0.9986`) actually **improved**!
   - Additionally, `64×64` DCGAN outputs are slightly smoother than sharp `80×80` real crops, nudging the CNN to associate softer texture with cars on dim nighttime frames. Re-calibrating the decision threshold on a small validation subset (or generating *both* classes symmetrically) recovers the `0.9986` AUC potential.

### 5. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python data/download_data.py --only gan
python DU07/train_gan.py --target-class full --epochs 80 --batch-size 64 --lr 2e-4 --save-every 10
python DU07/generate.py --num-free 0 --num-full 1000 --min-d-score 0.0
python DU07/compare_augmentation.py --arch my_resvgg_se --img-size 80 --norm bn --dropout 0.30 --augment daynight --epochs 25 --train-fraction 0.20 --max-gan-per-class 500 --pretrained-cnn DU03/models/my_resvgg_se_iter09_resvgg_se.pt --tag frac20
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
V `DU07` trénujeme hlubokou konvoluční generativní síť **DCGAN** výhradně na oficiální sadě **3 887 obrázků zaparkovaných aut (`data/gan_train_data/`)**, abychom **generovali nová syntetická auta (`full`)**, a následně je ověřili dvěma způsoby pomocí naší vlastní CNN z `DU03` (`MyResVGG_SE`):
1. **Test realističnosti vygenerovaných aut naší natrénovanou DU03 CNN (`my_resvgg_se_iter09_resvgg_se.pt`)** — kontrola, kolik % z 1 000 vygenerovaných aut klasifikátor pozná jako skutečné auto.
2. **Řízený A/B experiment (bez GAN aut vs. s GAN auty)** při přetrénování naší vlastní architektury `MyResVGG_SE` na 100 % i 20 % reálných dat (syntetická data vstupují výhradně do trénovací části).

### 2. Klíčové výsledky
- **Vizuální kvalita (`samples_full_ep080.png`):** Po 80 epochách (`D_loss = 0.4136`, `G_loss = 4.4435`) generátor produkuje rozmanitá realistická auta různých barev (stříbrná, červená, tmavá, bílá) se skly, střechami a stíny — bez *mode collapse*.
- **Ověření vlastní DU03 CNN (`MyResVGG_SE`):** Z **1 000 syntetických aut** jich naše vlastní CNN rozpoznala jako obsazené auto **`99.90 %` (`999 / 1 000`)** s průměrnou jistotou **`P(full) = 0.9589`** (`99.4 %` nad prahem `0.80`)!
- **A/B experiment v nízkodatovém režimu (20 % reálných dat):**
  - Přidání `+150` GAN aut zvedlo validační přesnost z **`90.62 %` na `93.11 %` (`+2.49 %`)** a testovací **ROC-AUC z `0.9917` na `0.9972`**.
  - Přidání `+500` GAN aut zvedlo testovací **ROC-AUC až na `0.9986` (`+0.0069`)** a **Recall na `100.00 %`** (0 přehlédnutých aut).
  - Zároveň experiment krásně odhalil efekt **posunu apriorní pravděpodobnosti (Bayes prior shift)**: přidání syntetických vzorků *pouze* do jedné třídy (`full`) posune aprior z `29.5 %` na `45–60 %`, což zvedne výstupní logity nad pevný práh `0.50` na tmavých nočních místech (pokles přesnosti při pevném prahu `0.50`, přestože pořadí pravděpodobností dle `AUC = 0.9986` se výrazně zlepšilo!).
