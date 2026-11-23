"""
models_base.py - Jednotný kontejner PyTorch checkpointů a ONNX exportér (DU02, DU03, DU06, DU07).
"""

import importlib
import json
import os
import cv2
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision.transforms as transforms

from common.device import get_device
from common.dataset import get_norm_stats
from common.paths import ensure_project_on_syspath


class UnifiedTorchPackage:
    """
    Samostatný přenositelný obal pro PyTorch klasifikátory výřezů napříč DU02, DU03, DU06, DU07.
    Podporuje jak dávkovou inferenci obrázků na AMD ROCm GPU, tak vstupní příznaky (např. LBP).
    """

    def __init__(
        self,
        name,
        model,
        du="DU02",
        model_type="pytorch",
        arch="mlp_medium",
        arch_module="DU02.src.models",
        arch_kwargs=None,
        img_size=(64, 64),
        color_mode="rgb",
        mean=None,
        std=None,
        params=None,
        extractor=None,
        scaler=None,
        device="auto",
    ):
        self.name = name
        self.du = du
        self.model_type = model_type
        self.model = model
        self.arch = arch
        self.arch_module = arch_module
        self.arch_kwargs = dict(arch_kwargs or {})
        self.img_size = tuple(img_size) if img_size is not None else None
        self.color_mode = (color_mode or "rgb").lower()
        self.mean, self.std = get_norm_stats(self.color_mode, mean=mean, std=std)
        self.params = dict(params or {})
        self.extractor = extractor
        self.scaler = scaler

        self.device = device if isinstance(device, torch.device) else get_device(device)
        self.model.to(self.device)
        self.model.eval()

        if self.img_size is not None:
            self.transform = transforms.Compose([
                transforms.Resize(self.img_size, antialias=True),
                transforms.ToTensor(),
                transforms.Normalize(mean=self.mean, std=self.std),
            ])
        else:
            self.transform = None

    def to(self, device):
        self.device = device if isinstance(device, torch.device) else get_device(device)
        self.model.to(self.device)
        self.model.eval()
        return self

    def preprocess_images(self, images):
        if not isinstance(images, (list, tuple)):
            images = [images]

        if self.extractor is not None:
            feats = self.extractor.transform(images)
            if self.scaler is not None:
                feats = self.scaler.transform(feats)
            return torch.tensor(feats, dtype=torch.float32)

        tensors = []
        for img in images:
            if isinstance(img, torch.Tensor):
                tensors.append(img)
                continue
            if self.color_mode == "rgb":
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB) if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                pil_img = Image.fromarray(rgb)
            else:
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
                pil_img = Image.fromarray(gray)
            tensors.append(self.transform(pil_img))

        return torch.stack(tensors, dim=0)

    def predict_proba(self, images, batch_size=64):
        if not isinstance(images, (list, tuple)):
            images = [images]
        if len(images) == 0:
            return np.zeros((0, 2), dtype=np.float32)

        self.model.eval()
        all_probs = []
        with torch.no_grad():
            for start in range(0, len(images), batch_size):
                chunk = images[start : start + batch_size]
                batch = self.preprocess_images(chunk).to(self.device, non_blocking=True)
                logits = self.model(batch)
                probs = F.softmax(logits, dim=1).detach().cpu().numpy()
                all_probs.append(probs)
        return np.concatenate(all_probs, axis=0)

    def predict(self, images, batch_size=64):
        probs = self.predict_proba(images, batch_size=batch_size)
        return np.argmax(probs, axis=1)

    def save(self, filepath):
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        in_features = self.arch_kwargs.get("in_features")
        if in_features is None:
            if self.img_size is not None:
                in_channels = 3 if self.color_mode == "rgb" else 1
                in_features = int(self.img_size[0] * self.img_size[1] * in_channels)
            else:
                in_features = int(getattr(self.extractor, "n_features", 160))

        cpu_state = {k: v.detach().cpu() for k, v in self.model.state_dict().items()}
        checkpoint = {
            "format": "ia2_unified_v1",
            "du": self.du,
            "name": self.name,
            "model_type": self.model_type,
            "arch": self.arch,
            "arch_module": self.arch_module,
            "arch_kwargs": self.arch_kwargs,
            "img_size": self.img_size,
            "color_mode": self.color_mode,
            "mean": self.mean,
            "std": self.std,
            "in_features": in_features,
            "params": self.params,
            "extractor": self.extractor,
            "scaler": self.scaler,
            "state_dict": cpu_state,
        }
        torch.save(checkpoint, filepath)

    def export_onnx(self, onnx_path, opset=18):
        """Exportuje model do .onnx a uloží doprovodný .meta.json pro Netron a OnnxPatchAdapter."""
        if self.extractor is not None:
            in_features = self.arch_kwargs.get("in_features", getattr(self.extractor, "n_features", 160))
            dummy = torch.randn(1, int(in_features), dtype=torch.float32)
            input_shape = [1, int(in_features)]
        else:
            c = 3 if self.color_mode == "rgb" else 1
            h, w = self.img_size if self.img_size is not None else (64, 64)
            dummy = torch.randn(1, c, h, w, dtype=torch.float32)
            input_shape = [1, c, h, w]

        os.makedirs(os.path.dirname(os.path.abspath(onnx_path)), exist_ok=True)
        orig_device = self.device
        model_cpu = self.model.to("cpu").eval()

        torch.onnx.export(
            model_cpu,
            dummy,
            onnx_path,
            input_names=["input"],
            output_names=["logits"],
            dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
            opset_version=opset,
        )
        self.model.to(orig_device).eval()

        meta_path = onnx_path + ".meta.json"
        meta = {
            "du": self.du,
            "name": self.name,
            "model_type": f"{self.model_type}_onnx",
            "arch": self.arch,
            "img_size": list(self.img_size) if self.img_size is not None else None,
            "color_mode": self.color_mode,
            "mean": self.mean,
            "std": self.std,
            "input_shape": input_shape,
            "uses_extractor": self.extractor is not None,
        }
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)
        return onnx_path

    @classmethod
    def load(cls, filepath, device="auto"):
        ensure_project_on_syspath()
        checkpoint = torch.load(filepath, map_location="cpu", weights_only=False)

        if isinstance(checkpoint, dict) and "state_dict" in checkpoint:
            du = checkpoint.get("du", "DU02")
            name = checkpoint.get("name", os.path.splitext(os.path.basename(filepath))[0])
            model_type = checkpoint.get("model_type", "pytorch")
            arch = checkpoint.get("arch", "mlp_medium")
            arch_module = checkpoint.get("arch_module", "DU02.src.models")
            arch_kwargs = dict(checkpoint.get("arch_kwargs", {}))
            img_size = checkpoint.get("img_size", (48, 48))
            color_mode = checkpoint.get("color_mode", "rgb")
            mean = checkpoint.get("mean")
            std = checkpoint.get("std")
            params = checkpoint.get("params", {})
            extractor = checkpoint.get("extractor", None)
            scaler = checkpoint.get("scaler", None)

            # Zpětná kompatibilita pro starší DU02 checkpointy bez arch_kwargs
            if not arch_kwargs:
                in_features = checkpoint.get("in_features")
                if in_features is None:
                    if img_size is not None:
                        in_channels = 3 if color_mode == "rgb" else 1
                        in_features = img_size[0] * img_size[1] * in_channels
                    else:
                        in_features = 160
                arch_kwargs = {
                    k: v for k, v in params.items()
                    if k in ("hidden_dim", "hidden1", "hidden2", "hidden3", "dropout")
                }
                arch_kwargs["in_features"] = in_features

            mod = importlib.import_module(arch_module)
            model = mod.build_model(arch=arch, **arch_kwargs)
            model.load_state_dict(checkpoint["state_dict"])

            return cls(
                name=name,
                model=model,
                du=du,
                model_type=model_type,
                arch=arch,
                arch_module=arch_module,
                arch_kwargs=arch_kwargs,
                img_size=img_size,
                color_mode=color_mode,
                mean=mean,
                std=std,
                params=params,
                extractor=extractor,
                scaler=scaler,
                device=device,
            )

        elif isinstance(checkpoint, nn.Module):
            name = os.path.splitext(os.path.basename(filepath))[0]
            return cls(name=name, model=checkpoint, device=device)
        else:
            raise ValueError(f"Unrecognized PyTorch checkpoint format in '{filepath}'.")
