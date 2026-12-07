# DU06 — Vision Transformer (ViT) in PyTorch / Vision Transformer (ViT) v PyTorch (5p)

> **Language / Jazyk:** [English](#english) · [Česky](#cesky)
>
> See also the [Master Theory & Architecture Guide](../README.md) for deep explanations of `PatchEmbedding`, `[CLS]` token, `Positional Embedding`, `LayerNorm`, `Multi-Head Self-Attention (Q/K/V)`, `GELU`, `Warmup + Cosine LR`, and `Gradient Clipping`.

---

<a name="english"></a>
## 🇬🇧 English

### 1. Overview & Objective
This homework designs, implements from scratch, trains, and benchmarks **Vision Transformer (ViT)** architectures in PyTorch on AMD ROCm GPU for parking lot occupancy classification, comparing:
1. **Pure from-scratch `MyViT` (`DU06/models.py`):**
   - `my_vit_p8_scratch.pt`: `64×64`, `patch_size=8` (`8×8 = 64` patch tokens + 1 `[CLS]` = 65 tokens), `embed_dim=128`, `depth=4`, `num_heads=4` (`563K` params) + ONNX export.
   - `my_vit_p4_scratch.pt`: `64×64`, finer `patch_size=4` (`16×16 = 256` patch tokens + 1 `[CLS]` = 257 tokens), `embed_dim=128`, `depth=4`, `num_heads=4` (`563K` params).
2. **Hybrid Conv-Stem ViT (`MyConvStemViT`):**
   - `my_conv_vit_convstem.pt`: Replaces linear patch slicing with 2 `3×3` conv layers (`GroupNorm` + `GELU`) before the Transformer encoder + ONNX export.
3. **Pretrained `timm` Vision Transformers (Transfer Learning at `224×224`):**
   - `timm_vit_tiny_pretrained.pt` (`vit_tiny_patch16_224`, `5.5M` params).
   - `timm_deit_tiny_pretrained.pt` (`deit_tiny_patch16_224` — Data-Efficient Image Transformer, `5.5M` params).

All models are trained with `augment=daynight`, `AdamW (weight_decay=0.05)`, **linear warmup (3 epochs) + cosine LR decay**, `CrossEntropyLoss(label_smoothing=0.05)`, and **gradient norm clipping (`max_norm=1.0`)**.

### 2. Benchmark Results (1,344 Real Test Slots)

| Rank | Model File | Architecture & Tokens | Params | Test Acc | Precision | Recall | Test F1 | ROC-AUC | Errors | Latency / Frame |
| :---: | :--- | :--- | ---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`my_vit_p4_scratch.pt`** | **Custom `MyViT` (`4×4` patches, 256 tokens)** | **564K** | **94.87%** | **86.21%** | 99.77% | **0.9249** | 0.9930 | **69** | 31.8 ms (31.5 FPS) |
| **2** | `timm_deit_tiny_pretrained.pt` | Pretrained DeiT-Tiny (`224×224`, 196 tokens) | 5.52M | **89.43%** | 75.00% | **100.00%** | **0.8571** | 0.9878 | 142 | 88.4 ms (11.3 FPS) |
| **3** | `my_vit_p8_scratch.pt` | Custom `MyViT` (`8×8` patches, 64 tokens) | 564K | **86.16%** | 69.67% | 99.77% | **0.8205** | 0.9939 | 186 | **25.1 ms (39.9 FPS)** |
| 4 | `timm_vit_tiny_pretrained.pt` | Pretrained ViT-Tiny (`224×224`, 196 tokens) | 5.52M | 78.65% | 59.75% | **100.00%** | 0.7480 | **0.9953** | 287 | 88.5 ms (11.3 FPS) |
| 5 | `my_conv_vit_convstem.pt` | Hybrid `MyConvStemViT` (`GroupNorm` stem) | 605K | 75.52% | 56.42% | **100.00%** | 0.7214 | 0.9577 | 329 | **22.1 ms (45.3 FPS)** |

### 3. Key Insights & Comparison vs. DU03 CNNs
- **Patch size matters hugely (`patch 8 → patch 4`: `+8.71%` accuracy!):** Halving patch size from `8×8` (64 tokens) to `4×4` (256 tokens) preserves fine vehicle edges and asphalt grain, jumping our from-scratch **`MyViT`** from **`86.16%` → `94.87%`** (`186 → 69` errors) — almost matching our best custom CNN `MyResVGG_SE` (`95.54%`) while using pure Self-Attention!
- **Quadratic Self-Attention Cost ($O(N^2)$):** Going from `N=64` to `N=256` tokens (4× more tokens → 16× larger attention matrix) increased latency from `25.1 ms` to `31.8 ms/frame` (still real-time at `31.5 FPS` on AMD GPU), whereas `224×224` pretrained ViT/DeiT runs at `88.4 ms/frame` (`11.3 FPS`).
- **DeiT-Tiny (`89.43%`) beats ViT-Tiny (`78.65%`) by `+10.78%`:** DeiT's data-efficient ImageNet pretraining generalizes far better under extreme day-to-night domain shift than vanilla ViT-Tiny, though both over-predict on pitch-black night frames compared to native-resolution `MyViT (p4)` (`94.87%`).
- **Consistency with DU03 GroupNorm Finding:** `MyConvStemViT` used `GroupNorm` in its early conv stem, which amplified low-variance nighttime asphalt noise (`75.52%`), confirming the exact same phenomenon discovered in DU03 Iterations 10–12!

### 4. How to Run
```bash
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate torchAMD
python DU06/train.py --arch my_vit --img-size 64 --patch-size 4 --embed-dim 128 --depth 4 --num-heads 4 --epochs 25 --lr 5e-4 --augment daynight --tag p4_scratch --eval-test
python DU06/train.py --arch timm_deit_tiny --pretrained --img-size 224 --epochs 10 --batch-size 32 --lr 2e-4 --augment daynight --tag pretrained --eval-test
python DU06/test.py
python parking_explorer.py --model DU06/models/
```

---

<a name="cesky"></a>
## 🇨🇿 Česky

### 1. Přehled a cíl úkolu
Tento úkol implementuje architekturu **Vision Transformer (`MyViT`) od nuly v PyTorch** a srovnává ji s hybridním konvolučním stemem (`MyConvStemViT`) a předtrénovanými modely z knihovny `timm` (`timm_vit_tiny`, `timm_deit_tiny`) na 1 344 testovacích parkovacích místech.

### 2. Klíčové komponenty (`DU06/models.py`)
- **`PatchEmbedding` (`Conv2d(k=P, s=P)`):** Rozřeže obrázek `64×64` na nepřekrývající se čtverce (`8×8` → 64 tokenů nebo `4×4` → 256 tokenů) a promítne každý do prostoru `embed_dim=128`.
- **`[CLS]` token + `pos_embed`:** Globální klasifikační token sbírající informaci o celém snímku + naučitelné poziční kódování.
- **`TransformerBlock` (Pre-Norm):** `LayerNorm → Multi-Head Self-Attention (4 hlavy) + skip → LayerNorm → GELU MLP + skip`.
- **Trénink (`DU06/train.py`):** `AdamW` (`weight_decay=0.05`), lineární **warmup** (3 epochy) + **kosinový pokles LR**, `LabelSmoothing (0.05)`, **oříznutí gradientů (`clip_grad_norm_=1.0`)** a `daynight` augmentace.

### 3. Hlavní výsledky
- **Vítěz DU06 — vlastní `MyViT` od nuly s jemnými záplatami `4×4` (`my_vit_p4_scratch.pt`):** **94.87 % Test Acc, F1 = 0.9249, AUC = 0.9930, 69 chyb při 31.8 ms/snímek (31.5 FPS)**!
- **Zmenšení záplat `8×8 → 4×4`** zvedlo přesnost o **`+8.71 %`** (`86.16 % → 94.87 %`) za cenu mírného nárůstu latence (`25.1 → 31.8 ms`) díky kvadratické složitosti pozornosti $O(N^2)$.
- **`timm_deit_tiny` (`89.43 %`)** výrazně překonal standardní `timm_vit_tiny` (`78.65 %`), ale oba 224×224 předtrénované modely byly pomalejší (`88.4 ms/snímek`) a citlivější na noční snímky než náš kompaktní `my_vit_p4_scratch.pt`.
