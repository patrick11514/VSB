"""
DU02/src/models.py - Architektury PyTorch MLP (Linear, Model_0, Model_1, MLP_Medium, MLP_Deep).
Využívá common.models_base.UnifiedTorchPackage pro inferenci na AMD ROCm GPU a export do ONNX.
"""

import torch.nn as nn
from common.models_base import UnifiedTorchPackage

PyTorchPackage = UnifiedTorchPackage


class LinearClassifier(nn.Module):
    """Lineární baseline (logistická regrese nad zploštěnými pixely)."""

    def __init__(self, in_features, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            # Zploštění obrázku (B, C, H, W) -> 1D vektor (B, C*H*W)
            nn.Flatten(),
            # Přímé lineární mapování na 2 výstupní logity (Free / Full)
            nn.Linear(in_features, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class Model_0(nn.Module):
    """
    Model_0 ze cvičení C03 (02-torch-model0.py) pro extrahované příznakové vektory (např. 160-D Spatial LBP).
    Nepoužívá Flatten, protože vstupem už je 1D vektor příznaků.
    """

    def __init__(self, in_features, hidden1=64, hidden2=32, dropout=0.2, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(in_features, hidden1),   # Projekce příznaků do 1. skryté vrstvy
            nn.ReLU(),                         # Nelinearita max(0, x)
            nn.Dropout(dropout),               # Náhodné nulování neuronů proti přeučení
            nn.Linear(hidden1, hidden2),       # Komprese do 2. skryté vrstvy
            nn.ReLU(),
            nn.Dropout(dropout / 2.0),
            nn.Linear(hidden2, num_classes),   # Výstupní vrstva (2 třídy)
        )

    def forward(self, x):
        return self.layers(x)


class Model_1(nn.Module):
    """Model_1 z C03 (02-torch-model0.py): jedna skrytá vrstva MLP nad zploštěným obrázkem."""

    def __init__(self, in_features, hidden_dim=64, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),                      # (B, C, H, W) -> (B, C*H*W)
            nn.Linear(in_features, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class MLP_Medium(nn.Module):
    """Dvouvrstvé MLP se skrytými vrstvami a Dropout regularizací."""

    def __init__(self, in_features, hidden1=128, hidden2=64, dropout=0.2, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, hidden1),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.Dropout(dropout / 2.0),
            nn.Linear(hidden2, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class MLP_Deep(nn.Module):
    """Třívrstvé hlubší MLP s 1D Batch normalizací a Dropoutem."""

    def __init__(self, in_features, hidden1=256, hidden2=128, hidden3=32, dropout=0.3, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, hidden1),
            nn.BatchNorm1d(hidden1),           # Normalizace aktivací v dávce pro stabilnější gradient
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.BatchNorm1d(hidden2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden2, hidden3),
            nn.BatchNorm1d(hidden3),
            nn.ReLU(),
            nn.Linear(hidden3, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class Model_0_BN(nn.Module):
    """Feature-based MLP s BatchNorm1d + Dropout pro extrahované příznaky (LBP, HOG, Haar, kombinace)."""

    def __init__(self, in_features, hidden1=128, hidden2=64, dropout=0.3, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(in_features, hidden1),
            nn.BatchNorm1d(hidden1),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.BatchNorm1d(hidden2),
            nn.ReLU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(hidden2, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


ARCH_REGISTRY = {
    "linear": LinearClassifier,
    "model_0": Model_0,
    "model_0_bn": Model_0_BN,
    "mlp_feature": Model_0,
    "model_1": Model_1,
    "mlp_small": Model_1,
    "mlp_medium": MLP_Medium,
    "mlp_deep": MLP_Deep,
}


def build_model(arch="mlp_medium", in_features=48 * 48 * 3, num_classes=2, **kwargs):
    arch_key = arch.lower()
    if arch_key not in ARCH_REGISTRY:
        raise ValueError(f"Neznámá architektura '{arch}'. Dostupné: {list(ARCH_REGISTRY.keys())}")
    return ARCH_REGISTRY[arch_key](in_features=in_features, num_classes=num_classes, **kwargs)
