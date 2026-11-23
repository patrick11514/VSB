# Sdílené datasety (`data/`)

Všechny úkoly (`DU01`–`DU07`) i globální nástroje (`parking_explorer.py`, `compare_models.py`) automaticky hledají datasety nejprve v této složce (s fallbackem na `DU01/parking_template/`).

## Očekávaná struktura

```text
data/
├── parking_map_python.txt     # Souřadnice 56 parkovacích míst (4 rohy na řádek)
├── download_data.py           # Stahovač oficiálních datasetů z PDF předmětu
├── test_images/               # Z parking_template.zip (24 snímků .jpg + 24 štítků .txt)
├── train_images/              # Z train_images.zip (4 207 oříznutých výřezů)
│   ├── free/                  # Volná místa (.png)
│   └── full/                  # Obsazená místa (.png)
├── yolo_dataset/              # Z train-parking-for-yolo.zip (DU05)
│   └── raw/
└── gan_train_data/            # Z GAN-TRAIN-DATA-PARKING.zip (DU07, volitelné)
```

## Příkazy pro stažení

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# Základní datasety (train_images + 24 testovacích snímků pro DU01–DU04, DU06–DU07)
python data/download_data.py --only core

# Dataset pro vlastní trénink YOLO (DU05)
python data/download_data.py --only yolo

# Volitelný dataset pro DCGAN (DU07; bez něj DU07 automaticky použije data/train_images)
python data/download_data.py --only gan

# Stažení všeho najednou
python data/download_data.py --only all
```
