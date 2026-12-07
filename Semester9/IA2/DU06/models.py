"""
DU06/models.py - Vlastní Vision Transformer (MyViT) od nuly a wrappery pro předtrénované ViT z knihovny timm.
"""

import torch
import torch.nn as nn


class PatchEmbedding(nn.Module):
    """Rozseká obrázek (B, C, H, W) na nepřekrývající se záplaty a promítne je do dimenze embed_dim."""

    def __init__(self, img_size=64, patch_size=8, in_channels=3, embed_dim=128):
        super().__init__()
        if img_size % patch_size != 0:
            raise ValueError(f"img_size ({img_size}) musí být dělitelné patch_size ({patch_size}).")
        self.num_patches = (img_size // patch_size) ** 2
        # Konvoluce s jádrem a krokem rovným patch_size funguje jako lineární projekce každé záplaty
        self.proj = nn.Conv2d(in_channels, embed_dim, kernel_size=patch_size, stride=patch_size)

    def forward(self, x):
        # (B, E, Gh, Gw) -> (B, E, N) -> (B, N, E)
        x = self.proj(x)
        return x.flatten(2).transpose(1, 2)


class TransformerBlock(nn.Module):
    """Pre-Norm blok Transformer Encoderu (LayerNorm -> Multi-Head Attention -> LayerNorm -> GELU MLP)."""

    def __init__(self, embed_dim=128, num_heads=4, mlp_ratio=2.0, dropout=0.2):
        super().__init__()
        self.norm1 = nn.LayerNorm(embed_dim)  # Normalizace přes dimenzi příznaků každého tokenu
        # Multi-Head Self-Attention: propojuje každou záplatu s každou jinou záplatou v obraze
        self.attn = nn.MultiheadAttention(embed_dim, num_heads, dropout=dropout, batch_first=True)
        self.drop1 = nn.Dropout(dropout)
        self.norm2 = nn.LayerNorm(embed_dim)
        hidden_dim = int(embed_dim * mlp_ratio)
        # Pozicově nezávislá MLP síť s hladkou aktivací GELU
        self.mlp = nn.Sequential(
            nn.Linear(embed_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, embed_dim),
            nn.Dropout(dropout),
        )

    def forward(self, x):
        # Pre-Norm + reziduální spojení kolem attention vrstvy
        h = self.norm1(x)
        attn_out, _ = self.attn(h, h, h, need_weights=False)
        x = x + self.drop1(attn_out)
        # Pre-Norm + reziduální spojení kolem MLP
        x = x + self.mlp(self.norm2(x))
        return x


class MyViT(nn.Module):
    """Vlastní Vision Transformer implementovaný od nuly v PyTorch."""

    def __init__(
        self,
        img_size=64,
        patch_size=8,
        in_channels=3,
        num_classes=2,
        embed_dim=128,
        depth=4,
        num_heads=4,
        mlp_ratio=2.0,
        dropout=0.2,
    ):
        super().__init__()
        self.patch_embed = PatchEmbedding(img_size, patch_size, in_channels, embed_dim)
        num_patches = self.patch_embed.num_patches

        # Naučitelný [CLS] token sbírající globální reprezentaci celého obrázku
        self.cls_token = nn.Parameter(torch.zeros(1, 1, embed_dim))
        # Naučitelné poziční embeddingy, aby Transformer věděl, kde která záplata leží
        self.pos_embed = nn.Parameter(torch.zeros(1, num_patches + 1, embed_dim))
        self.pos_drop = nn.Dropout(dropout)

        self.blocks = nn.ModuleList([
            TransformerBlock(embed_dim=embed_dim, num_heads=num_heads, mlp_ratio=mlp_ratio, dropout=dropout)
            for _ in range(depth)
        ])
        self.norm = nn.LayerNorm(embed_dim)
        self.head = nn.Linear(embed_dim, num_classes)

        nn.init.trunc_normal_(self.cls_token, std=0.02)
        nn.init.trunc_normal_(self.pos_embed, std=0.02)

    def forward(self, x):
        b = x.shape[0]
        tokens = self.patch_embed(x)
        cls_tokens = self.cls_token.expand(b, -1, -1)
        x = torch.cat([cls_tokens, tokens], dim=1)   # [CLS] + N záplat
        x = self.pos_drop(x + self.pos_embed)
        for blk in self.blocks:
            x = blk(x)
        x = self.norm(x)
        return self.head(x[:, 0])                    # Klasifikujeme pouze z výstupu [CLS] tokenu


class MyConvStemViT(nn.Module):
    """
    Hybridní Vision Transformer s konvolučním stemem (Early Convolutions Help Transformers See Better):
    Místo jediného lineárního řezu patchů použije 2 lehké 3x3 konvoluční bloky (stride=2 -> downsampling 4x),
    čímž dodá Transformeru lokální indukční bias na menším datasetu.
    """

    def __init__(
        self,
        img_size=64,
        patch_size=8,
        in_channels=3,
        num_classes=2,
        embed_dim=128,
        depth=4,
        num_heads=4,
        mlp_ratio=2.0,
        dropout=0.2,
    ):
        super().__init__()
        # 2x stride=2 -> rozměr H/4 x W/4, poté projekce do embed_dim (celkem krok patch_size)
        rem_stride = max(1, patch_size // 4)
        self.conv_stem = nn.Sequential(
            nn.Conv2d(in_channels, 32, kernel_size=3, stride=2, padding=1, bias=False),
            nn.GroupNorm(8, 32),
            nn.GELU(),
            nn.Conv2d(32, 64, kernel_size=3, stride=2, padding=1, bias=False),
            nn.GroupNorm(8, 64),
            nn.GELU(),
            nn.Conv2d(64, embed_dim, kernel_size=rem_stride, stride=rem_stride),
        )
        grid = (img_size // 4) // rem_stride
        num_patches = grid * grid

        self.cls_token = nn.Parameter(torch.zeros(1, 1, embed_dim))
        self.pos_embed = nn.Parameter(torch.zeros(1, num_patches + 1, embed_dim))
        self.pos_drop = nn.Dropout(dropout)
        self.blocks = nn.ModuleList([
            TransformerBlock(embed_dim=embed_dim, num_heads=num_heads, mlp_ratio=mlp_ratio, dropout=dropout)
            for _ in range(depth)
        ])
        self.norm = nn.LayerNorm(embed_dim)
        self.head = nn.Linear(embed_dim, num_classes)

        nn.init.trunc_normal_(self.cls_token, std=0.02)
        nn.init.trunc_normal_(self.pos_embed, std=0.02)

    def forward(self, x):
        b = x.shape[0]
        tokens = self.conv_stem(x).flatten(2).transpose(1, 2)
        cls_tokens = self.cls_token.expand(b, -1, -1)
        x = torch.cat([cls_tokens, tokens], dim=1)
        x = self.pos_drop(x + self.pos_embed)
        for blk in self.blocks:
            x = blk(x)
        x = self.norm(x)
        return self.head(x[:, 0])


def _build_timm_vit(model_name: str, num_classes=2, pretrained=True, freeze_backbone=False, drop_rate=0.2):
    """Načte předtrénovaný ViT/DeiT model z knihovny timm a upraví výstupní hlavu."""
    import timm

    model = timm.create_model(model_name, pretrained=pretrained, num_classes=num_classes, drop_rate=drop_rate)
    if freeze_backbone:
        for name, param in model.named_parameters():
            if not name.startswith("head"):
                param.requires_grad = False
    return model


ARCH_REGISTRY = {
    "my_vit": MyViT,
    "my_conv_vit": MyConvStemViT,
    "timm_vit_tiny": "vit_tiny_patch16_224",
    "timm_deit_tiny": "deit_tiny_patch16_224",
}


def build_model(arch="my_vit", num_classes=2, **kwargs):
    key = arch.lower()
    if key not in ARCH_REGISTRY:
        raise ValueError(f"Neznámá DU06 architektura '{arch}'. Dostupné: {list(ARCH_REGISTRY.keys())}")
    entry = ARCH_REGISTRY[key]
    if isinstance(entry, str):
        return _build_timm_vit(
            model_name=entry,
            num_classes=num_classes,
            pretrained=kwargs.get("pretrained", True),
            freeze_backbone=kwargs.get("freeze_backbone", False),
            drop_rate=kwargs.get("dropout", 0.2),
        )
    valid_keys = ("img_size", "patch_size", "in_channels", "embed_dim", "depth", "num_heads", "mlp_ratio", "dropout")
    filtered = {k: v for k, v in kwargs.items() if k in valid_keys}
    return entry(num_classes=num_classes, **filtered)
