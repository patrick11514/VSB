"""
DU03/models.py - Vlastní CNN architektury (MySmallCNN, MyVGG, MyResNet, MyInception, MyDepthwiseCNN)
a předtrénované sítě pro Transfer Learning (tl_resnet18, tl_mobilenet_v3_small, tl_vgg11_bn).
"""

import torch
import torch.nn as nn
import torchvision.models as tv_models


def _norm2d(norm: str, num_channels: int) -> nn.Module:
    """Vybere 2D normalizační vrstvu (BatchNorm, GroupNorm, InstanceNorm nebo identitu)."""
    n = (norm or "bn").lower()
    if n == "bn":
        # BatchNorm2d normalizuje každý kanál napříč celou mini-dávkou (B, H, W)
        return nn.BatchNorm2d(num_channels)
    if n == "gn":
        # GroupNorm normalizuje skupiny kanálů v rámci jednoho obrázku (nezávisí na velikosti dávky)
        groups = min(8, num_channels)
        while num_channels % groups != 0 and groups > 1:
            groups -= 1
        return nn.GroupNorm(groups, num_channels)
    if n == "in":
        # InstanceNorm2d normalizuje každý kanál a každý obrázek samostatně (odolnost proti změnám jasu/kontrastu)
        return nn.InstanceNorm2d(num_channels, affine=True)
    return nn.Identity()


class GlobalMaxPool2d(nn.Module):
    """ONNX-kompatibilní Global Max Pooling přes prostorové osy (H, W) -> (B, C, 1, 1)."""

    def forward(self, x):
        return x.amax(dim=(2, 3), keepdim=True)


class MeanCenterLayer(nn.Module):
    """
    Vrstva invariantní vůči globálnímu jasu (den vs. noc):
    Od každého vstupního výřezu a kanálu odečte jeho prostorový průměr (x - mean(x)),
    čímž odstraní DC složku osvětlení (světlý denní vs. tmavý noční asfalt), ale zachová
    lokální kontrast a texturu (asfalt má malý rozptyl ~6, auto má vysoký rozptyl ~40).
    """

    def forward(self, x):
        return x - x.mean(dim=(2, 3), keepdim=True)


class SEBlock(nn.Module):
    """Squeeze-and-Excitation (SE) kanálová pozornost: dynamicky převažuje důležitost příznakových kanálů."""

    def __init__(self, channels: int, reduction: int = 8):
        super().__init__()
        mid = max(channels // reduction, 8)
        self.squeeze = nn.AdaptiveAvgPool2d(1)
        self.excite = nn.Sequential(
            nn.Linear(channels, mid, bias=False),
            nn.ReLU(inplace=True),
            nn.Linear(mid, channels, bias=False),
            nn.Sigmoid(),
        )

    def forward(self, x):
        b, c, _, _ = x.shape
        w = self.squeeze(x).view(b, c)
        w = self.excite(w).view(b, c, 1, 1)
        return x * w


class MySmallCNN(nn.Module):
    """
    Lehká 3-bloková konvoluční síť (baseline).
    Používá AdaptiveAvgPool2d((1, 1)), takže funguje pro libovolné vstupní rozlišení.
    """

    def __init__(self, in_channels=3, num_classes=2, dropout=0.25, norm="bn", base_ch=32):
        super().__init__()
        self.features = nn.Sequential(
            # Blok 1: nízkúrovňové hrany a textury; bias=False, protože následuje normalizace
            nn.Conv2d(in_channels, base_ch, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, base_ch),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),  # Zmenší H, W na polovinu

            # Blok 2: složitější lokální tvary (okna, nárazníky, spáry asfaltu)
            nn.Conv2d(base_ch, base_ch * 2, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, base_ch * 2),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),

            # Blok 3: vyšší sémantické příznaky celého objektu
            nn.Conv2d(base_ch * 2, base_ch * 4, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, base_ch * 4),
            nn.ReLU(inplace=True),
            # Global Average Pooling (GAP): z každé mapy udělá průměr -> (B, C, 1, 1)
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),          # (B, 128, 1, 1) -> (B, 128)
            nn.Dropout(dropout),   # Regularizace proti přeučení
            nn.Linear(base_ch * 4, num_classes),
        )

    def forward(self, x):
        return self.classifier(self.features(x))


class MyVGG(nn.Module):
    """Vlastní architektura ve stylu VGG se skládanými 3x3 konvolucemi."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.35, norm="bn"):
        super().__init__()

        def block(cin, cout, n_convs=2):
            # Dvě 3x3 konvoluce za sebou mají stejné receptivní pole jako 5x5, ale méně parametrů a dvě ReLU
            layers = []
            for i in range(n_convs):
                layers.extend([
                    nn.Conv2d(cin if i == 0 else cout, cout, kernel_size=3, padding=1, bias=False),
                    _norm2d(norm, cout),
                    nn.ReLU(inplace=True),
                ])
            layers.append(nn.MaxPool2d(2))
            return nn.Sequential(*layers)

        self.features = nn.Sequential(
            block(in_channels, 32, n_convs=2),
            block(32, 64, n_convs=2),
            block(64, 128, n_convs=2),
            nn.AdaptiveAvgPool2d((2, 2)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(128 * 2 * 2, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(128, num_classes),
        )

    def forward(self, x):
        return self.classifier(self.features(x))


class ResidualBlock(nn.Module):
    """Základní reziduální blok se skip-spojením (F(x) + x) proti mizení gradientu."""

    def __init__(self, cin, cout, stride=1, norm="bn"):
        super().__init__()
        self.conv1 = nn.Conv2d(cin, cout, kernel_size=3, stride=stride, padding=1, bias=False)
        self.bn1 = _norm2d(norm, cout)
        self.relu = nn.ReLU(inplace=True)
        self.conv2 = nn.Conv2d(cout, cout, kernel_size=3, stride=1, padding=1, bias=False)
        self.bn2 = _norm2d(norm, cout)
        # Pokud se mění rozměr (stride=2) nebo počet kanálů, upraví se i zkratka 1x1 konvolucí
        if stride != 1 or cin != cout:
            self.shortcut = nn.Sequential(
                nn.Conv2d(cin, cout, kernel_size=1, stride=stride, bias=False),
                _norm2d(norm, cout),
            )
        else:
            self.shortcut = nn.Identity()

    def forward(self, x):
        out = self.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        out = self.relu(out + self.shortcut(x))  # Přičtení identity / projekce vstupu
        return out


class MyResNet(nn.Module):
    """Vlastní ResNet se 4 reziduálními fázemi a Global Average Poolingem."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.2, norm="bn"):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(in_channels, 32, kernel_size=3, stride=1, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
        )
        self.layer1 = ResidualBlock(32, 32, stride=1, norm=norm)
        self.layer2 = ResidualBlock(32, 64, stride=2, norm=norm)
        self.layer3 = ResidualBlock(64, 128, stride=2, norm=norm)
        self.layer4 = ResidualBlock(128, 256, stride=2, norm=norm)
        self.pool = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(256, num_classes),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.layer1(x)
        x = self.layer2(x)
        x = self.layer3(x)
        x = self.layer4(x)
        return self.head(self.pool(x))


class InceptionBlock(nn.Module):
    """Víceškálový Inception modul (paralelní větve 1x1, 3x3, 5x5 a MaxPool)."""

    def __init__(self, cin, ch1, ch3_red, ch3, ch5_red, ch5, pool_proj, norm="bn"):
        super().__init__()
        # Větev 1: čistá 1x1 konvoluce (kombinace kanálů na úrovni pixelu)
        self.b1 = nn.Sequential(
            nn.Conv2d(cin, ch1, kernel_size=1, bias=False),
            _norm2d(norm, ch1),
            nn.ReLU(inplace=True),
        )
        # Větev 2: 1x1 bottleneck redukce kanálů -> 3x3 konvoluce
        self.b2 = nn.Sequential(
            nn.Conv2d(cin, ch3_red, kernel_size=1, bias=False),
            _norm2d(norm, ch3_red),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch3_red, ch3, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, ch3),
            nn.ReLU(inplace=True),
        )
        # Větev 3: 1x1 bottleneck redukce kanálů -> 5x5 konvoluce pro širší kontext
        self.b3 = nn.Sequential(
            nn.Conv2d(cin, ch5_red, kernel_size=1, bias=False),
            _norm2d(norm, ch5_red),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch5_red, ch5, kernel_size=5, padding=2, bias=False),
            _norm2d(norm, ch5),
            nn.ReLU(inplace=True),
        )
        # Větev 4: lokální MaxPool -> 1x1 projekce
        self.b4 = nn.Sequential(
            nn.MaxPool2d(kernel_size=3, stride=1, padding=1),
            nn.Conv2d(cin, pool_proj, kernel_size=1, bias=False),
            _norm2d(norm, pool_proj),
            nn.ReLU(inplace=True),
        )

    def forward(self, x):
        # Spojení výstupů všech čtyř větví podél kanálové osy (dim=1)
        return torch.cat([self.b1(x), self.b2(x), self.b3(x), self.b4(x)], dim=1)


class MyInception(nn.Module):
    """Vlastní GoogLeNet-inspirovaná vícevětvová CNN."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.25, norm="bn"):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(in_channels, 32, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
        )
        # Výstupní počet kanálů: 24 + 48 + 16 + 16 = 104
        self.inc1 = InceptionBlock(32, 24, 16, 48, 8, 16, 16, norm=norm)
        self.pool1 = nn.MaxPool2d(2)
        # Výstupní počet kanálů: 32 + 64 + 32 + 32 = 160
        self.inc2 = InceptionBlock(104, 32, 24, 64, 12, 32, 32, norm=norm)
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(160, num_classes),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.pool1(self.inc1(x))
        x = self.inc2(x)
        return self.head(self.gap(x))


class DepthwiseSeparableConv(nn.Module):
    """Separabilní konvoluce ve stylu MobileNetu (Depthwise + Pointwise 1x1)."""

    def __init__(self, cin, cout, stride=1, norm="bn"):
        super().__init__()
        # Depthwise: groups=cin znamená samostatný 3x3 filtr pro každý vstupní kanál
        self.dw = nn.Conv2d(cin, cin, kernel_size=3, stride=stride, padding=1, groups=cin, bias=False)
        self.bn1 = _norm2d(norm, cin)
        # Pointwise: 1x1 konvoluce promíchá kanály mezi sebou do cout výstupních kanálů
        self.pw = nn.Conv2d(cin, cout, kernel_size=1, bias=False)
        self.bn2 = _norm2d(norm, cout)
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x):
        x = self.relu(self.bn1(self.dw(x)))
        x = self.relu(self.bn2(self.pw(x)))
        return x


class MyDepthwiseCNN(nn.Module):
    """Kompaktní CNN využívající Depthwise + Pointwise separabilní konvoluce."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.2, norm="bn"):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(in_channels, 32, kernel_size=3, stride=1, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
            DepthwiseSeparableConv(32, 64, stride=2, norm=norm),
            DepthwiseSeparableConv(64, 128, stride=2, norm=norm),
            DepthwiseSeparableConv(128, 256, stride=2, norm=norm),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(256, num_classes),
        )

    def forward(self, x):
        return self.head(self.features(x))


class MyResVGG_SE(nn.Module):
    """
    Hybridní architektura: VGG dvojice 3x3 konvolucí + ResNet skip-spojení + SE kanálová pozornost.
    Spojuje jemné lokální textury (VGG), snadný tok gradientu (ResNet) a vážení kanálů (SENet).
    """

    def __init__(self, in_channels=3, num_classes=2, dropout=0.30, norm="bn"):
        super().__init__()
        self.stem = nn.Sequential(
            MeanCenterLayer(),
            nn.Conv2d(in_channels, 32, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
        )
        self.stage1 = nn.Sequential(ResidualBlock(32, 32, stride=1, norm=norm), SEBlock(32), nn.MaxPool2d(2))
        self.stage2 = nn.Sequential(ResidualBlock(32, 64, stride=1, norm=norm), SEBlock(64), nn.MaxPool2d(2))
        self.stage3 = nn.Sequential(ResidualBlock(64, 128, stride=1, norm=norm), SEBlock(128), nn.MaxPool2d(2))
        self.stage4 = nn.Sequential(ResidualBlock(128, 192, stride=1, norm=norm), SEBlock(192))
        # Kombinace Global Average + Global Max Pooling zachytí průměr i nejsilnější lokální odezvu (auto/hranu)
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.gmp = GlobalMaxPool2d()
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Linear(192 * 2, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(128, num_classes),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.stage1(x)
        x = self.stage2(x)
        x = self.stage3(x)
        x = self.stage4(x)
        pooled = torch.cat([self.gap(x), self.gmp(x)], dim=1)
        return self.head(pooled)


class ResidualInceptionBlock(nn.Module):
    """Kombinace GoogLeNet Inception bloku (1x1, 3x3, dilated-3x3, MaxPool) + ResNet skip-spojení + SE."""

    def __init__(self, cin, ch1, ch3_red, ch3, ch5_red, ch5, pool_proj, norm="bn"):
        super().__init__()
        cout = ch1 + ch3 + ch5 + pool_proj
        self.b1 = nn.Sequential(
            nn.Conv2d(cin, ch1, kernel_size=1, bias=False),
            _norm2d(norm, ch1),
            nn.ReLU(inplace=True),
        )
        self.b2 = nn.Sequential(
            nn.Conv2d(cin, ch3_red, kernel_size=1, bias=False),
            _norm2d(norm, ch3_red),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch3_red, ch3, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, ch3),
            nn.ReLU(inplace=True),
        )
        # Dilated 3x3 (dilation=2) má efektivní receptivní pole 5x5 s 9 váhami místo 25
        self.b3 = nn.Sequential(
            nn.Conv2d(cin, ch5_red, kernel_size=1, bias=False),
            _norm2d(norm, ch5_red),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch5_red, ch5, kernel_size=3, padding=2, dilation=2, bias=False),
            _norm2d(norm, ch5),
            nn.ReLU(inplace=True),
        )
        self.b4 = nn.Sequential(
            nn.MaxPool2d(kernel_size=3, stride=1, padding=1),
            nn.Conv2d(cin, pool_proj, kernel_size=1, bias=False),
            _norm2d(norm, pool_proj),
            nn.ReLU(inplace=True),
        )
        self.se = SEBlock(cout)
        self.shortcut = (
            nn.Sequential(nn.Conv2d(cin, cout, kernel_size=1, bias=False), _norm2d(norm, cout))
            if cin != cout
            else nn.Identity()
        )
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x):
        out = torch.cat([self.b1(x), self.b2(x), self.b3(x), self.b4(x)], dim=1)
        out = self.se(out)
        return self.relu(out + self.shortcut(x))


class MyResInception(nn.Module):
    """Hybridní síť kombinující Inception víceškálové bloky, ResNet skip-spojení a SE pozornost."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.30, norm="bn"):
        super().__init__()
        self.stem = nn.Sequential(
            MeanCenterLayer(),
            nn.Conv2d(in_channels, 32, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
        )
        # Výstup: 24 + 48 + 24 + 16 = 112 kanálů
        self.block1 = ResidualInceptionBlock(32, 24, 16, 48, 12, 24, 16, norm=norm)
        self.pool1 = nn.MaxPool2d(2)
        # Výstup: 32 + 64 + 32 + 32 = 160 kanálů
        self.block2 = ResidualInceptionBlock(112, 32, 24, 64, 16, 32, 32, norm=norm)
        self.pool2 = nn.MaxPool2d(2)
        # Výstup: 48 + 80 + 48 + 32 = 208 kanálů
        self.block3 = ResidualInceptionBlock(160, 48, 32, 80, 24, 48, 32, norm=norm)
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.gmp = GlobalMaxPool2d()
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(208 * 2, num_classes),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.pool1(self.block1(x))
        x = self.pool2(self.block2(x))
        x = self.block3(x)
        return self.head(torch.cat([self.gap(x), self.gmp(x)], dim=1))


class MyDualBranchCNN(nn.Module):
    """
    Kreativní dvou-větvová hybridní síť ("FrankenNet"):
    - Větev A (Texture/Illumination-Invariant): InstanceNorm2d + Depthwise-Separable bloky zachycují
      mikro-textury bez ohledu na globální jas a odlesky asfaltu (naučitelný ekvivalent Spatial LBP).
    - Větev B (Semantic Shape): Residual + Inception bloky zachycují globální tvar karoserie a oken.
    - Fúze obou větví přes GAP+GMP a klasifikační hlavu.
    """

    def __init__(self, in_channels=3, num_classes=2, dropout=0.35, norm="gn"):
        super().__init__()
        # Větev A: lokální mikro-textura invariantní k jasu (MeanCenter + Depthwise Separable)
        self.texture_branch = nn.Sequential(
            MeanCenterLayer(),
            nn.Conv2d(in_channels, 32, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.GELU(),
            DepthwiseSeparableConv(32, 64, stride=2, norm=norm),
            DepthwiseSeparableConv(64, 96, stride=2, norm=norm),
            SEBlock(96),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        # Větev B: víceškálová reziduální geometrie objektu (také po odstranění globálního jasu)
        self.shape_branch = nn.Sequential(
            MeanCenterLayer(),
            nn.Conv2d(in_channels, 32, kernel_size=3, padding=1, bias=False),
            _norm2d(norm, 32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            ResidualBlock(32, 64, stride=2, norm=norm),
            ResidualInceptionBlock(64, 32, 24, 48, 16, 32, 16, norm=norm),  # 128 ch
            nn.MaxPool2d(2),
            ResidualBlock(128, 160, stride=1, norm=norm),
            SEBlock(160),
        )
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.gmp = GlobalMaxPool2d()
        fused_dim = 96 + 160 * 2  # 416
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.LayerNorm(fused_dim),
            nn.Dropout(dropout),
            nn.Linear(fused_dim, 128),
            nn.GELU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(128, num_classes),
        )

    def forward(self, x):
        f_tex = self.texture_branch(x).flatten(1)
        s_map = self.shape_branch(x)
        f_shape = torch.cat([self.gap(s_map), self.gmp(s_map)], dim=1).flatten(1)
        return self.head(torch.cat([f_tex, f_shape], dim=1))


class ConvNeXtMiniBlock(nn.Module):
    """Moderní ConvNeXt blok: velká 7x7 depthwise konvoluce -> GroupNorm -> 1x1 inverted bottleneck s GELU."""

    def __init__(self, dim: int, expansion: int = 3):
        super().__init__()
        self.dwconv = nn.Conv2d(dim, dim, kernel_size=7, padding=3, groups=dim)
        self.norm = nn.GroupNorm(1, dim)  # Ekvivalent LayerNorm pro 2D mapy
        self.pwconv1 = nn.Conv2d(dim, dim * expansion, kernel_size=1)
        self.act = nn.GELU()
        self.pwconv2 = nn.Conv2d(dim * expansion, dim, kernel_size=1)

    def forward(self, x):
        return x + self.pwconv2(self.act(self.pwconv1(self.norm(self.dwconv(x)))))


class MyConvNeXtMini(nn.Module):
    """Kompaktní moderní CNN ve stylu ConvNeXt (7x7 depthwise jádra, GELU, LayerNorm-ekvivalent)."""

    def __init__(self, in_channels=3, num_classes=2, dropout=0.30, norm="gn"):
        super().__init__()
        self.stem = nn.Sequential(
            MeanCenterLayer(),
            nn.Conv2d(in_channels, 48, kernel_size=4, stride=2, padding=1),
            nn.GroupNorm(1, 48),
        )
        self.stage1 = nn.Sequential(ConvNeXtMiniBlock(48), ConvNeXtMiniBlock(48))
        self.down1 = nn.Sequential(nn.GroupNorm(1, 48), nn.Conv2d(48, 96, kernel_size=2, stride=2))
        self.stage2 = nn.Sequential(ConvNeXtMiniBlock(96), ConvNeXtMiniBlock(96))
        self.down2 = nn.Sequential(nn.GroupNorm(1, 96), nn.Conv2d(96, 192, kernel_size=2, stride=2))
        self.stage3 = nn.Sequential(ConvNeXtMiniBlock(192), SEBlock(192))
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.LayerNorm(192),
            nn.Dropout(dropout),
            nn.Linear(192, num_classes),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.stage1(x)
        x = self.down1(x)
        x = self.stage2(x)
        x = self.down2(x)
        x = self.stage3(x)
        return self.head(self.gap(x))


def _build_transfer_model(backbone: str, num_classes=2, pretrained=True, freeze_backbone=False, dropout=0.2):
    """Načte předtrénovaný backbone z torchvision a nahradí koncovou klasifikační hlavu pro 2 třídy."""
    b = backbone.lower()
    if b == "tl_resnet18":
        weights = tv_models.ResNet18_Weights.DEFAULT if pretrained else None
        model = tv_models.resnet18(weights=weights)
        if freeze_backbone:
            for p in model.parameters():
                p.requires_grad = False
        in_f = model.fc.in_features
        model.fc = nn.Sequential(nn.Dropout(dropout), nn.Linear(in_f, num_classes))
        return model

    if b == "tl_mobilenet_v3_small":
        weights = tv_models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        model = tv_models.mobilenet_v3_small(weights=weights)
        if freeze_backbone:
            for p in model.parameters():
                p.requires_grad = False
        in_f = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_f, num_classes)
        return model

    if b == "tl_vgg11_bn":
        weights = tv_models.VGG11_BN_Weights.DEFAULT if pretrained else None
        model = tv_models.vgg11_bn(weights=weights)
        if freeze_backbone:
            for p in model.features.parameters():
                p.requires_grad = False
        in_f = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_f, num_classes)
        return model

    raise ValueError(f"Neznámý transfer-learning backbone: {backbone}")


ARCH_REGISTRY = {
    "my_small_cnn": MySmallCNN,
    "my_vgg": MyVGG,
    "my_resnet": MyResNet,
    "my_inception": MyInception,
    "my_depthwise": MyDepthwiseCNN,
    "my_resvgg_se": MyResVGG_SE,
    "my_res_inception": MyResInception,
    "my_dual_branch": MyDualBranchCNN,
    "my_convnext_mini": MyConvNeXtMini,
    "tl_resnet18": "transfer",
    "tl_mobilenet_v3_small": "transfer",
    "tl_vgg11_bn": "transfer",
}


def build_model(arch="my_small_cnn", num_classes=2, **kwargs):
    key = arch.lower()
    if key not in ARCH_REGISTRY:
        raise ValueError(f"Neznámá DU03 architektura '{arch}'. Dostupné: {list(ARCH_REGISTRY.keys())}")
    entry = ARCH_REGISTRY[key]
    if entry == "transfer":
        return _build_transfer_model(
            backbone=key,
            num_classes=num_classes,
            pretrained=kwargs.get("pretrained", True),
            freeze_backbone=kwargs.get("freeze_backbone", False),
            dropout=kwargs.get("dropout", 0.2),
        )
    valid = {k: v for k, v in kwargs.items() if k in ("in_channels", "dropout", "norm", "base_ch")}
    return entry(num_classes=num_classes, **valid)
