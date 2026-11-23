# DU06 — Vision Transformer (ViT) v PyTorch (5b)

## 1. Cíl úkolu
Navrhnout a implementovat architekturu **Vision Transformer (`MyViT`)** od nuly v PyTorch, otestovat ji na klasifikaci parkovacích míst a porovnat její chování jak s konvolučními sítěmi (`DU03`), tak s předtrénovaným ViT z knihovny `timm` (`timm_vit_tiny`, `timm_deit_tiny`).

---

## 2. Vysvětlení jednotlivých vrstev Vision Transformeru (`DU06/models.py`)

Vision Transformer nepoužívá konvoluční pyramidy ani pooling, ale zpracovává obrázek jako **sekvenci tokenů** (stejně jako Transformer v jazykových modelech):

1. **`PatchEmbedding` (`nn.Conv2d(3, embed_dim, kernel_size=P, stride=P)`):**
   - Rozdělí obrázek `64×64` na nepřekrývající se čtverce (např. `8×8` px → vznikne $8 \times 8 = 64$ záplat) a každou promítne lineárně do vektoru délky `embed_dim` (např. `128`).
2. **`cls_token` (naučitelný klasifikační token):**
   - Speciální prázdný token přidaný na začátek sekvence (`64 + 1 = 65` tokenů). Během průchodu vrstvami do sebe přes self-attention nasbírá globální informaci o celém parkovacím místě a z jeho výstupu pak lineární hlava rozhodne `Free`/`Full`.
3. **`pos_embed` (poziční embedding):**
   - Samotná attention operace je permutačně symetrická (neví, jestli je záplata nahoře nebo dole). Přičtení naučitelného vektoru `pos_embed` dodá každé záplatě informaci o její poloze.
4. **`TransformerBlock` (Pre-Norm Encoder Block):**
   - **`nn.LayerNorm`:** Normalizuje každý token samostatně (nezávisle na velikosti dávky, na rozdíl od BatchNormu).
   - **`nn.MultiheadAttention` (`embed_dim`, `num_heads`):** Každý token se zeptá všech ostatních tokenů (pomocí matic Query, Key, Value), jak spolu souvisejí. Více hlav (`num_heads=4`) sleduje současně různé vztahy (např. střecha–okno vs. asfalt–čára).
   - **Reziduální spojení (`x = x + ...`):** Udržuje čistý tok gradientu.
   - **GELU MLP (`Linear -> GELU -> Dropout -> Linear`):** Nelineární transformace každého tokenu zvlášť s hladkou aktivací `GELU`.
5. **Klasifikační hlava (`self.norm -> self.head(x[:, 0])`):**
   - Vezme pouze výstupní vektor `[CLS]` tokenu a převede ho na 2 logity tříd.

### Proč potřebuje ViT jiný trénink než CNN?
- CNN mají zabudovaný **induktivní bias** (lokální souvislosti a translační ekvivarianci). ViT se musí naučit i to, co je vedle sebe, čistě z dat.
- Na menším datasetu (~3 365 trénovacích obrázků) proto `DU06/train.py` používá: **silnou augmentaci**, optimalizátor **AdamW** s vyšším `weight_decay=0.05`, **lineární warmup** na začátku + **cosine decay**, **label smoothing (`0.05`)** a **gradient clipping**.

---

## 3. Co udělat a jak postupovat (krok za krokem)

```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD

# 1. Vlastní MyViT od nuly (64x64, záplaty 8x8 -> 64 tokenů, silná augmentace)
python DU06/train.py --arch my_vit --img-size 64 --patch-size 8 --embed-dim 128 --depth 4 --num-heads 4 --epochs 25 --augment strong --eval-test

# 2. Experiment: menší záplaty (4x4 -> 256 tokenů) pro jemnější detaily aut
python DU06/train.py --arch my_vit --img-size 64 --patch-size 4 --epochs 25 --tag p4 --eval-test

# 3. Předtrénovaný ViT (timm_vit_tiny / timm_deit_tiny) na 224x224 - výrazně překoná verzi od nuly!
python DU06/train.py --arch timm_vit_tiny --pretrained --img-size 224 --lr 3e-4 --epochs 10 --tag pretrained --eval-test

# 4. Srovnání ViT (DU06) proti CNN (DU03) a klasice (DU01)
python compare_models.py --du DU01 --du DU03 --du DU06
python parking_explorer.py --model DU03/models/ --model DU06/models/
```

---

## 4. Tipy pro obhajobu
- Ukaž srovnání **`my_vit` od nuly vs. `timm_vit_tiny` (--pretrained) vs. `my_resnet` (DU03)**: skvěle demonstruje teoretické chování Transformerů na malých datech (slabší indukční bias → vyšší nároky na počet trénovacích vzorků nebo předtrénování).
- Sleduj také latenci v `compare_models.py`: pozornost má kvadratickou složitost vůči počtu záplat ($O(N^2)$), takže `patch-size 4` (`N=256`) bude pomalejší než `patch-size 8` (`N=64`).
