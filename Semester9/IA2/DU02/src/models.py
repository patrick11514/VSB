"""
models.py - PyTorch Neural Network Architectures and Unified Packaging.

Implements:
- Linear Baseline (Logistic Regression on flattened pixels)
- Model_0 (C03 02-torch-model0.py: Multi-layer perceptron for extracted feature vectors)
- Model_1 (C03 02-torch-model0.py & 01-torch-dataset.py: Single hidden layer MLP on flattened images)
- MLP_Medium (2 hidden layers with Dropout and ReLU)
- MLP_Deep (3 hidden layers with Batch Normalization and Dropout)
- PyTorchPackage: Unified model wrapper exposing .predict() and .predict_proba()
  matching DU01's ModelPackage API for seamless drop-in visual inspection and global testing.
"""

import os
import cv2
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision.transforms as transforms


class LinearClassifier(nn.Module):
    """Simple linear baseline (logistic regression over flattened pixels)."""

    def __init__(self, in_features, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class Model_0(nn.Module):
    """
    Model_0 from C03 (02-torch-model0.py).
    Architecture for structured feature vectors (e.g., LBP, HOG):
    Linear(in_features, hidden1) -> ReLU -> Dropout -> Linear(hidden1, hidden2) -> ReLU -> Linear(hidden2, num_classes)
    """

    def __init__(self, in_features, hidden1=64, hidden2=32, dropout=0.2, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(in_features, hidden1),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.Dropout(dropout / 2),
            nn.Linear(hidden2, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class Model_1(nn.Module):
    """
    Model_1 from C03 (02-torch-model0.py & 01-torch-dataset.py).
    Flatten -> Linear(in_features, hidden_dim) -> ReLU -> Linear(hidden_dim, num_classes)
    """

    def __init__(self, in_features, hidden_dim=64, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class MLP_Medium(nn.Module):
    """
    2-hidden-layer MLP with Dropout and ReLU activations.
    """

    def __init__(self, in_features, hidden1=128, hidden2=64, dropout=0.2, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, hidden1),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.Dropout(dropout / 2),
            nn.Linear(hidden2, num_classes),
        )

    def forward(self, x):
        return self.layers(x)


class MLP_Deep(nn.Module):
    """
    3-hidden-layer MLP with Batch Normalization and Dropout for robust generalization.
    """

    def __init__(self, in_features, hidden1=256, hidden2=128, hidden3=32, dropout=0.3, num_classes=2):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Flatten(),
            nn.Linear(in_features, hidden1),
            nn.BatchNorm1d(hidden1),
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


ARCH_REGISTRY = {
    "linear": LinearClassifier,
    "model_0": Model_0,
    "mlp_feature": Model_0,
    "model_1": Model_1,
    "mlp_small": Model_1,
    "mlp_medium": MLP_Medium,
    "mlp_deep": MLP_Deep,
}


def build_model(arch="mlp_medium", in_features=48 * 48 * 3, num_classes=2, **kwargs):
    """
    Instantiates a PyTorch model from registry.
    """
    arch_key = arch.lower()
    if arch_key not in ARCH_REGISTRY:
        raise ValueError(f"Unknown architecture '{arch}'. Available: {list(ARCH_REGISTRY.keys())}")

    model_cls = ARCH_REGISTRY[arch_key]
    return model_cls(in_features=in_features, num_classes=num_classes, **kwargs)


class PyTorchPackage:
    """
    Unified container for PyTorch models providing a clean, standalone inference API.
    Compatible with DU01's ModelPackage interface (.predict, .predict_proba, .name).
    Supports both raw image inputs and feature-extracted inputs (e.g., LBP/HOG).
    """

    def __init__(
        self,
        name,
        model,
        img_size=(48, 48),
        color_mode="rgb",
        arch="mlp_medium",
        params=None,
        extractor=None,
        scaler=None,
        device="cpu",
    ):
        self.name = name
        self.model_type = "pytorch"
        self.model = model
        self.img_size = tuple(img_size) if img_size is not None else None
        self.color_mode = color_mode.lower() if color_mode is not None else "rgb"
        self.arch = arch
        self.params = params or {}
        self.extractor = extractor
        self.scaler = scaler
        self.device = torch.device(device if torch.cuda.is_available() and device != "cpu" else "cpu")
        self.model.to(self.device)
        self.model.eval()

        # Build raw inference transform pipeline if not using custom feature extractor
        if self.img_size is not None:
            tx = [transforms.Resize(self.img_size, antialias=True), transforms.ToTensor()]
            if self.color_mode == "rgb":
                tx.append(transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]))
            else:
                tx.append(transforms.Normalize(mean=[0.5], std=[0.5]))
            self.transform = transforms.Compose(tx)
        else:
            self.transform = None

    def preprocess_images(self, images):
        """
        Converts a list of BGR numpy patches (or single image) into a batched PyTorch tensor.
        """
        if not isinstance(images, (list, tuple)):
            images = [images]

        if self.extractor is not None:
            feats = self.extractor.transform(images)
            if self.scaler is not None:
                feats = self.scaler.transform(feats)
            tensor = torch.tensor(feats, dtype=torch.float32).to(self.device)
            return tensor

        tensors = []
        for img in images:
            if isinstance(img, torch.Tensor):
                tensors.append(img)
                continue

            if self.color_mode == "rgb":
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(rgb)
            else:
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                pil_img = Image.fromarray(gray)

            t = self.transform(pil_img)
            tensors.append(t)

        batch = torch.stack(tensors, dim=0).to(self.device)
        return batch

    def predict_proba(self, images):
        """
        Computes class probabilities (N, 2) for input images.
        """
        self.model.eval()
        with torch.no_grad():
            batch = self.preprocess_images(images)
            logits = self.model(batch)
            probs = F.softmax(logits, dim=1).cpu().numpy()
        return probs

    def predict(self, images):
        """
        Predicts binary labels (0 = free, 1 = full) for input images.
        """
        probs = self.predict_proba(images)
        return np.argmax(probs, axis=1)

    def save(self, filepath):
        """
        Serializes model checkpoint with all architecture metadata and weights.
        """
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        if self.img_size is not None:
            in_channels = 3 if self.color_mode == "rgb" else 1
            in_features = self.img_size[0] * self.img_size[1] * in_channels
        else:
            in_features = getattr(self.extractor, "n_features", 160)

        checkpoint = {
            "name": self.name,
            "arch": self.arch,
            "img_size": self.img_size,
            "color_mode": self.color_mode,
            "in_features": in_features,
            "params": self.params,
            "extractor": self.extractor,
            "scaler": self.scaler,
            "state_dict": self.model.state_dict(),
        }
        torch.save(checkpoint, filepath)

    @classmethod
    def load(cls, filepath, device="cpu"):
        """
        Loads checkpoint from disk and instantiates a fully functional PyTorchPackage.
        """
        checkpoint = torch.load(filepath, map_location="cpu", weights_only=False)

        if isinstance(checkpoint, dict) and "state_dict" in checkpoint:
            name = checkpoint.get("name", os.path.splitext(os.path.basename(filepath))[0])
            arch = checkpoint.get("arch", "mlp_medium")
            img_size = checkpoint.get("img_size", (48, 48))
            color_mode = checkpoint.get("color_mode", "rgb")
            in_features = checkpoint.get("in_features")
            params = checkpoint.get("params", {})
            extractor = checkpoint.get("extractor", None)
            scaler = checkpoint.get("scaler", None)

            if in_features is None:
                if img_size is not None:
                    in_channels = 3 if color_mode == "rgb" else 1
                    in_features = img_size[0] * img_size[1] * in_channels
                else:
                    in_features = 160

            model_kwargs = {
                k: v for k, v in params.items()
                if k in ("hidden_dim", "hidden1", "hidden2", "hidden3", "dropout")
            }
            model = build_model(arch=arch, in_features=in_features, num_classes=2, **model_kwargs)
            model.load_state_dict(checkpoint["state_dict"])

            return cls(
                name=name,
                model=model,
                img_size=img_size,
                color_mode=color_mode,
                arch=arch,
                params=params,
                extractor=extractor,
                scaler=scaler,
                device=device,
            )

        elif isinstance(checkpoint, nn.Module):
            model = checkpoint
            name = os.path.splitext(os.path.basename(filepath))[0]
            return cls(name=name, model=model, device=device)
        else:
            raise ValueError(f"Unrecognized PyTorch checkpoint format in '{filepath}'.")
