"""
adapters.py - Jednotné adaptéry predikce napříč DU01-DU07 (.joblib, .pt/.pth, .onnx, .json).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
import os
import sys
import time
import cv2
import joblib
import numpy as np
import torch

from common.dataset import extract_all_slots, get_norm_stats
from common.device import get_device, ultralytics_device
from common.geometry import detections_to_slot_scores, segmask_to_slot_scores
from common.models_base import UnifiedTorchPackage
from common.paths import PROJECT_ROOT, ensure_project_on_syspath

COCO_VEHICLE_IDS = [2, 3, 5, 7]         # car, motorcycle, bus, truck v COCO (0-indexované pro YOLO)
TORCHVISION_VEHICLE_IDS = [3, 4, 6, 8]  # COCO 1-indexované v detektorech torchvision
VOC_VEHICLE_IDS = [6, 7, 14]            # bus, car, motorbike v DeepLabV3/LRASPP VOC21


@dataclass
class FramePrediction:
    preds: np.ndarray                 # (N_slots,) int64 {0, 1}
    probs: np.ndarray                 # (N_slots,) float32 [0, 1] P(obsazeno)
    latency_ms: float                 # Doba inference celého snímku v ms
    detections: list = None           # Volitelně [{"box": [x1,y1,x2,y2], "score": float, "label": str}]
    seg_mask: np.ndarray = None       # Volitelně (H, W) float32/uint8 maska vozidel


class BaseParkingAdapter(ABC):
    id: str
    du: str
    name: str
    model_type: str
    filepath: str

    @abstractmethod
    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        ...

    def release(self):
        """Volitelné uvolnění VRAM GPU při přepnutí modelu."""
        pass


def _infer_du_from_path(filepath: str, default: str = "CUSTOM") -> str:
    norm = os.path.abspath(filepath).replace("\\", "/")
    for part in norm.split("/"):
        if part.startswith("DU") and len(part) == 4 and part[2:].isdigit():
            return part
    return default


class ClassicalJoblibAdapter(BaseParkingAdapter):
    """Adaptér pro klasické .joblib modely z DU01 (ModelPackage / EnsemblePackage)."""

    def __init__(self, filepath: str):
        ensure_project_on_syspath()
        du01_dir = os.path.join(PROJECT_ROOT, "DU01")
        if du01_dir not in sys.path:
            sys.path.insert(0, du01_dir)

        import __main__
        try:
            import DU01.train as du01_train
            if hasattr(du01_train, "ModelPackage"):
                __main__.ModelPackage = du01_train.ModelPackage
            if hasattr(du01_train, "EnsemblePackage"):
                __main__.EnsemblePackage = du01_train.EnsemblePackage
        except Exception:
            pass

        self.filepath = os.path.abspath(filepath)
        self.pkg = joblib.load(self.filepath)
        self.du = _infer_du_from_path(self.filepath, "DU01")
        self.name = getattr(self.pkg, "name", os.path.basename(self.filepath))
        mtype = getattr(self.pkg, "model_type", "classical")
        self.model_type = f"classical/{mtype}" if mtype else "classical"
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        patches = extract_all_slots(frame, coords, target_size=(80, 80))
        try:
            probs_2d = self.pkg.predict_proba(patches)
            probs = np.asarray(probs_2d[:, 1], dtype=np.float32)
            raw_preds = np.asarray(self.pkg.predict(patches), dtype=np.int64)
            preds = raw_preds
        except Exception:
            preds = np.asarray(self.pkg.predict(patches), dtype=np.int64)
            probs = preds.astype(np.float32)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(preds=preds, probs=probs, latency_ms=latency_ms)


class PyTorchPatchAdapter(BaseParkingAdapter):
    """Adaptér pro PyTorch modely DU02 / DU03 / DU06 / DU07 uložené v UnifiedTorchPackage (.pt / .pth)."""

    def __init__(self, filepath: str, device: str = "auto"):
        self.filepath = os.path.abspath(filepath)
        self.pkg = UnifiedTorchPackage.load(self.filepath, device=device)
        self.du = getattr(self.pkg, "du", None) or _infer_du_from_path(self.filepath, "DU02")
        self.name = getattr(self.pkg, "name", os.path.basename(self.filepath))
        self.model_type = getattr(self.pkg, "model_type", "pytorch")
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        patches = extract_all_slots(frame, coords, target_size=(80, 80))
        probs_2d = self.pkg.predict_proba(patches, batch_size=len(patches))
        probs = np.asarray(probs_2d[:, 1], dtype=np.float32)
        preds = np.argmax(probs_2d, axis=1).astype(np.int64)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(preds=preds, probs=probs, latency_ms=latency_ms)

    def release(self):
        if hasattr(self.pkg, "model"):
            self.pkg.model.to("cpu")
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class OnnxPatchAdapter(BaseParkingAdapter):
    """Adaptér pro exportované .onnx modely klasifikace výřezů (DU03, DU06 apod.)."""

    def __init__(self, filepath: str, device: str = "auto"):
        import onnxruntime as ort

        self.filepath = os.path.abspath(filepath)
        self.du = _infer_du_from_path(self.filepath, "ONNX")
        meta_path = self.filepath + ".meta.json"
        meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, "r") as f:
                meta = json.load(f)

        avail_providers = ort.get_available_providers()
        providers = []
        if device != "cpu":
            for p in ("ROCMExecutionProvider", "MIGraphXExecutionProvider", "CUDAExecutionProvider"):
                if p in avail_providers:
                    providers.append(p)
        providers.append("CPUExecutionProvider")

        self.session = ort.InferenceSession(self.filepath, providers=providers)
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        shape = inp.shape  # např. ['batch', 3, 64, 64]

        img_size = meta.get("img_size")
        if img_size is None:
            if len(shape) == 4 and isinstance(shape[2], int) and isinstance(shape[3], int):
                img_size = (int(shape[2]), int(shape[3]))
            else:
                img_size = (64, 64)
        self.img_size = tuple(img_size)

        color_mode = meta.get("color_mode")
        if color_mode is None:
            if len(shape) == 4 and shape[1] == 1:
                color_mode = "gray"
            else:
                color_mode = "rgb"
        self.color_mode = color_mode.lower()
        mean, std = get_norm_stats(self.color_mode, meta.get("mean"), meta.get("std"))
        self.mean = np.array(mean, dtype=np.float32).reshape(1, -1, 1, 1)
        self.std = np.array(std, dtype=np.float32).reshape(1, -1, 1, 1)

        self.du = meta.get("du", self.du)
        self.name = meta.get("name", os.path.splitext(os.path.basename(self.filepath))[0])
        self.model_type = meta.get("model_type", "onnx")
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"

    def _preprocess(self, patches):
        arrs = []
        w, h = self.img_size[1], self.img_size[0]
        for img in patches:
            resized = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
            if self.color_mode == "rgb":
                rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                chw = np.transpose(rgb, (2, 0, 1))
            else:
                gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
                chw = gray[None, :, :]
            arrs.append(chw)
        batch = np.stack(arrs, axis=0)
        batch = (batch - self.mean) / self.std
        return batch.astype(np.float32)

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        patches = extract_all_slots(frame, coords, target_size=(80, 80))
        batch = self._preprocess(patches)
        logits = self.session.run(None, {self.input_name: batch})[0]
        logits = logits - np.max(logits, axis=1, keepdims=True)
        exp = np.exp(logits)
        probs_2d = exp / np.sum(exp, axis=1, keepdims=True)
        probs = probs_2d[:, 1].astype(np.float32)
        preds = np.argmax(probs_2d, axis=1).astype(np.int64)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(preds=preds, probs=probs, latency_ms=latency_ms)


def _resolve_weights_path(weights: str, spec_dir: str) -> str:
    if not weights:
        return weights
    if os.path.exists(weights):
        return weights
    cand = os.path.join(spec_dir, weights)
    if os.path.exists(cand):
        return cand
    cand_root = os.path.join(PROJECT_ROOT, weights)
    if os.path.exists(cand_root):
        return cand_root
    return weights


class DetectorAdapter(BaseParkingAdapter):
    """
    Adaptér pro celosnímkové detektory objektů (DU04 & DU05):
    - Ultralytics YOLO (.pt nebo .json specifikace)
    - Torchvision Faster R-CNN / SSD (.json specifikace)
    """

    def __init__(self, spec_or_weights: str, spec: dict = None, device: str = "auto"):
        self.filepath = os.path.abspath(spec_or_weights)
        spec_dir = os.path.dirname(self.filepath)
        if spec is None:
            if self.filepath.endswith(".json"):
                with open(self.filepath, "r") as f:
                    spec = json.load(f)
            else:
                spec = {"adapter": "detector", "backend": "ultralytics", "weights": self.filepath}

        self.spec = spec
        self.backend = spec.get("backend", "ultralytics").lower()
        self.du = spec.get("du") or _infer_du_from_path(self.filepath, "DU04")
        self.name = spec.get("name") or os.path.splitext(os.path.basename(self.filepath))[0]
        self.model_type = f"detector/{self.backend}"
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"

        self.conf_thresh = float(spec.get("conf_thresh", 0.25))
        self.iou_nms = float(spec.get("iou_nms", 0.45))
        self.mapping_mode = spec.get("mapping_mode", "ios")
        self.overlap_thresh = float(spec.get("overlap_thresh", 0.22))
        self.y_ratio = float(spec.get("y_ratio", 0.72))
        self.imgsz = int(spec.get("imgsz", 640))
        self.vehicle_classes = spec.get("vehicle_classes")

        self.device = get_device(device)
        self.model = None
        self._load_backend(spec_dir)

    def _load_backend(self, spec_dir: str):
        weights = self.spec.get("weights", "yolo11n.pt")
        if self.backend == "ultralytics":
            from ultralytics import YOLO

            w_path = _resolve_weights_path(weights, spec_dir)
            self.model = YOLO(w_path)
            if self.vehicle_classes is None:
                # U 80 tříd COCO filtrujeme jen vozidla; u vlastních modelů (nc <= 10) bereme všechny třídy
                nc = len(getattr(self.model, "names", {}) or {})
                self.vehicle_classes = COCO_VEHICLE_IDS if nc >= 20 else None
        elif self.backend in ("fasterrcnn", "ssd"):
            import torchvision
            import torchvision.transforms.functional as TF

            self._tf_to_tensor = TF.to_tensor
            w_name = str(weights).lower()
            if w_name == "fasterrcnn_resnet50_fpn_v2":
                self.model = torchvision.models.detection.fasterrcnn_resnet50_fpn_v2(weights="DEFAULT")
            elif w_name == "fasterrcnn_resnet50_fpn":
                self.model = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights="DEFAULT")
            elif w_name == "fasterrcnn_mobilenet_v3_large_320_fpn":
                self.model = torchvision.models.detection.fasterrcnn_mobilenet_v3_large_320_fpn(weights="DEFAULT")
            elif w_name == "ssdlite320_mobilenet_v3_large":
                self.model = torchvision.models.detection.ssdlite320_mobilenet_v3_large(weights="DEFAULT")
            elif w_name == "ssd300_vgg16":
                self.model = torchvision.models.detection.ssd300_vgg16(weights="DEFAULT")
            else:
                self.model = torchvision.models.detection.fasterrcnn_mobilenet_v3_large_fpn(weights="DEFAULT")

            self.model.eval().to(self.device)
            if self.vehicle_classes is None:
                self.vehicle_classes = TORCHVISION_VEHICLE_IDS
        else:
            raise ValueError(f"Unsupported detector backend: {self.backend}")

    def _run_detector(self, frame: np.ndarray) -> list:
        detections = []
        if self.backend == "ultralytics":
            results = self.model.predict(
                frame,
                conf=self.conf_thresh,
                iou=self.iou_nms,
                imgsz=self.imgsz,
                device=ultralytics_device(self.device),
                verbose=False,
            )
            boxes = results[0].boxes
            names = results[0].names or {}
            if boxes is not None and len(boxes) > 0:
                xyxy = boxes.xyxy.detach().cpu().numpy()
                confs = boxes.conf.detach().cpu().numpy()
                clss = boxes.cls.detach().cpu().numpy().astype(int)
                for box, score, cls_id in zip(xyxy, confs, clss):
                    if self.vehicle_classes is not None and cls_id not in self.vehicle_classes:
                        continue
                    detections.append({
                        "box": [float(box[0]), float(box[1]), float(box[2]), float(box[3])],
                        "score": float(score),
                        "cls_id": int(cls_id),
                        "label": str(names.get(int(cls_id), cls_id)),
                    })
        else:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            tensor = self._tf_to_tensor(rgb).unsqueeze(0).to(self.device)
            with torch.no_grad():
                out = self.model(tensor)[0]
            boxes = out["boxes"].detach().cpu().numpy()
            scores = out["scores"].detach().cpu().numpy()
            labels = out["labels"].detach().cpu().numpy().astype(int)
            for box, score, cls_id in zip(boxes, scores, labels):
                if float(score) < self.conf_thresh:
                    continue
                if self.vehicle_classes is not None and cls_id not in self.vehicle_classes:
                    continue
                detections.append({
                    "box": [float(box[0]), float(box[1]), float(box[2]), float(box[3])],
                    "score": float(score),
                    "cls_id": int(cls_id),
                    "label": f"cls_{cls_id}",
                })
        return detections

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        detections = self._run_detector(frame)
        probs, preds = detections_to_slot_scores(
            detections=detections,
            coords=coords,
            mode=self.mapping_mode,
            overlap_thresh=self.overlap_thresh,
            conf_thresh=self.conf_thresh,
            y_ratio=self.y_ratio,
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(preds=preds, probs=probs, latency_ms=latency_ms, detections=detections)

    def release(self):
        if isinstance(self.model, torch.nn.Module):
            self.model.to("cpu")
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class SegmentationAdapter(BaseParkingAdapter):
    """Adaptér pro sémantickou a instanční segmentaci (DeepLabV3, LRASPP, YOLO-seg)."""

    def __init__(self, spec_path: str, spec: dict = None, device: str = "auto"):
        self.filepath = os.path.abspath(spec_path)
        spec_dir = os.path.dirname(self.filepath)
        if spec is None:
            with open(self.filepath, "r") as f:
                spec = json.load(f)

        self.spec = spec
        self.backend = spec.get("backend", "deeplabv3_resnet50").lower()
        self.du = spec.get("du") or _infer_du_from_path(self.filepath, "DU04")
        self.name = spec.get("name") or os.path.splitext(os.path.basename(self.filepath))[0]
        self.model_type = f"seg/{self.backend}"
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"
        self.fill_thresh = float(spec.get("fill_thresh", 0.20))
        self.conf_thresh = float(spec.get("conf_thresh", 0.25))
        self.vehicle_classes = spec.get("vehicle_classes")
        self.device = get_device(device)
        self.model = None
        self._load_backend(spec_dir)

    def _load_backend(self, spec_dir: str):
        if self.backend == "yolo_seg":
            from ultralytics import YOLO

            weights = _resolve_weights_path(self.spec.get("weights", "yolo11n-seg.pt"), spec_dir)
            self.model = YOLO(weights)
            if self.vehicle_classes is None:
                nc = len(getattr(self.model, "names", {}) or {})
                self.vehicle_classes = COCO_VEHICLE_IDS if nc >= 20 else None
        else:
            import torchvision
            from torchvision import transforms

            if self.backend == "lraspp_mobilenet_v3_large":
                weights_enum = torchvision.models.segmentation.LRASPP_MobileNet_V3_Large_Weights.DEFAULT
                self.model = torchvision.models.segmentation.lraspp_mobilenet_v3_large(weights=weights_enum)
            elif self.backend == "fcn_resnet50":
                weights_enum = torchvision.models.segmentation.FCN_ResNet50_Weights.DEFAULT
                self.model = torchvision.models.segmentation.fcn_resnet50(weights=weights_enum)
            else:
                weights_enum = torchvision.models.segmentation.DeepLabV3_ResNet50_Weights.DEFAULT
                self.model = torchvision.models.segmentation.deeplabv3_resnet50(weights=weights_enum)

            self.model.eval().to(self.device)
            self._tx = transforms.Compose([
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ])
            if self.vehicle_classes is None:
                self.vehicle_classes = VOC_VEHICLE_IDS

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        h, w = frame.shape[:2]
        detections = None

        if self.backend == "yolo_seg":
            results = self.model.predict(
                frame,
                conf=self.conf_thresh,
                device=ultralytics_device(self.device),
                verbose=False,
            )
            seg_mask = np.zeros((h, w), dtype=np.float32)
            r0 = results[0]
            detections = []
            if r0.masks is not None and r0.boxes is not None:
                masks_np = r0.masks.data.detach().cpu().numpy()
                clss = r0.boxes.cls.detach().cpu().numpy().astype(int)
                confs = r0.boxes.conf.detach().cpu().numpy()
                boxes = r0.boxes.xyxy.detach().cpu().numpy()
                names = r0.names or {}
                for m, cls_id, score, box in zip(masks_np, clss, confs, boxes):
                    if self.vehicle_classes is not None and cls_id not in self.vehicle_classes:
                        continue
                    m_resized = cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST)
                    seg_mask = np.maximum(seg_mask, (m_resized > 0.5).astype(np.float32))
                    detections.append({
                        "box": [float(box[0]), float(box[1]), float(box[2]), float(box[3])],
                        "score": float(score),
                        "cls_id": int(cls_id),
                        "label": str(names.get(int(cls_id), cls_id)),
                    })
        else:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            max_side = int(self.spec.get("max_side", 960))
            if max(h, w) > max_side:
                scale = max_side / float(max(h, w))
                rgb_in = cv2.resize(rgb, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA)
            else:
                rgb_in = rgb
            inp = self._tx(rgb_in).unsqueeze(0).to(self.device)
            with torch.no_grad():
                logits = self.model(inp)["out"][0]
                probs_map = torch.softmax(logits, dim=0)
                sh, sw = probs_map.shape[1], probs_map.shape[2]
                veh_prob = torch.zeros((sh, sw), device=self.device, dtype=torch.float32)
                for cid in self.vehicle_classes:
                    if cid < probs_map.shape[0]:
                        veh_prob = torch.maximum(veh_prob, probs_map[cid])
                veh_np = veh_prob.detach().cpu().numpy()
                if (sh, sw) != (h, w):
                    veh_np = cv2.resize(veh_np, (w, h), interpolation=cv2.INTER_LINEAR)
                seg_mask = (veh_np >= 0.40).astype(np.float32)

        probs, preds = segmask_to_slot_scores(seg_mask, coords, fill_thresh=self.fill_thresh)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(
            preds=preds,
            probs=probs,
            latency_ms=latency_ms,
            detections=detections,
            seg_mask=seg_mask,
        )

    def release(self):
        if isinstance(self.model, torch.nn.Module):
            self.model.to("cpu")
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class HybridFusionAdapter(BaseParkingAdapter):
    """
    Kombinuje celosnímkový detektor/segmentaci s klasifikátorem výřezů (.joblib/.pt/.onnx).
    Podporuje strategie fúze: 'weighted', 'gated', 'max'.
    """

    def __init__(self, spec_path: str, spec: dict = None, device: str = "auto"):
        self.filepath = os.path.abspath(spec_path)
        spec_dir = os.path.dirname(self.filepath)
        if spec is None:
            with open(self.filepath, "r") as f:
                spec = json.load(f)

        self.spec = spec
        self.du = spec.get("du") or _infer_du_from_path(self.filepath, "DU04")
        self.name = spec.get("name") or os.path.splitext(os.path.basename(self.filepath))[0]
        self.strategy = spec.get("strategy", "weighted").lower()
        self.alpha = float(spec.get("alpha", 0.5))
        self.gate_low = float(spec.get("gate_low", 0.25))
        self.gate_high = float(spec.get("gate_high", 0.75))
        self.model_type = f"hybrid/{self.strategy}"
        self.id = f"{self.du}/{os.path.basename(self.filepath)}"

        det_path = _resolve_weights_path(spec["detector"], spec_dir)
        cls_path = _resolve_weights_path(spec["classifier"], spec_dir)
        self.det_adapter = load_adapter(det_path, device=device)
        self.cls_adapter = load_adapter(cls_path, device=device)

    def predict_frame(self, frame: np.ndarray, coords: list) -> FramePrediction:
        t0 = time.perf_counter()
        det_res = self.det_adapter.predict_frame(frame, coords)
        cls_res = self.cls_adapter.predict_frame(frame, coords)

        p_det = det_res.probs
        p_cls = cls_res.probs

        if self.strategy == "max":
            probs = np.maximum(p_det, p_cls)
        elif self.strategy == "gated":
            uncertain = (p_cls >= self.gate_low) & (p_cls <= self.gate_high)
            probs = np.where(uncertain, self.alpha * p_det + (1.0 - self.alpha) * p_cls, p_cls)
        else:  # weighted
            probs = self.alpha * p_det + (1.0 - self.alpha) * p_cls

        preds = (probs >= 0.5).astype(np.int64)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return FramePrediction(
            preds=preds,
            probs=probs.astype(np.float32),
            latency_ms=latency_ms,
            detections=det_res.detections,
            seg_mask=det_res.seg_mask,
        )

    def release(self):
        self.det_adapter.release()
        self.cls_adapter.release()


def _is_unified_torch_checkpoint(filepath: str) -> bool:
    ckpt = torch.load(filepath, map_location="cpu", weights_only=False)
    if isinstance(ckpt, dict):
        if ckpt.get("format") == "ia2_unified_v1":
            return True
        if "state_dict" in ckpt and ("arch" in ckpt or "in_features" in ckpt):
            return True
        # Ultralytics YOLO checkpointy obsahují klíče 'model' a 'train_args' nebo 'ema'
        if "model" in ckpt and ("train_args" in ckpt or "epoch" in ckpt):
            return False
    return True


def load_adapter(filepath: str, device: str = "auto") -> BaseParkingAdapter:
    """Automaticky rozpozná a načte libovolný podporovaný formát modelu (.joblib, .pt/.pth, .onnx, .json)."""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Model file not found: {filepath}")

    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".joblib":
        return ClassicalJoblibAdapter(filepath)
    if ext == ".onnx":
        return OnnxPatchAdapter(filepath, device=device)
    if ext == ".json":
        with open(filepath, "r") as f:
            spec = json.load(f)
        kind = spec.get("adapter", "detector").lower()
        if kind == "hybrid":
            return HybridFusionAdapter(filepath, spec=spec, device=device)
        if kind == "segmentation":
            return SegmentationAdapter(filepath, spec=spec, device=device)
        return DetectorAdapter(filepath, spec=spec, device=device)
    if ext in (".pt", ".pth"):
        if _is_unified_torch_checkpoint(filepath):
            return PyTorchPatchAdapter(filepath, device=device)
        return DetectorAdapter(filepath, device=device)

    raise ValueError(f"Unsupported model format '{ext}' for '{filepath}'.")
