"""
DU03/models.py - Vlastní CNN architektury (MySmallCNN, MyVGG, MyResNet, MyInception, MyDepthwiseCNN)
a předtrénované sítě pro Transfer Learning (tl_resnet18, tl_mobilenet_v3_small, tl_vgg11_bn).
"""

import torch
import torch.nn as nn
import torchvision.models as tv_models


def _norm2d(norm: str, num_channels: int) -> nn.Module:
    """Vybere 2D normalizační vrstvu (BatchNorm, GroupNorm nebo identitu)."""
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
    return nn.Identity()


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
