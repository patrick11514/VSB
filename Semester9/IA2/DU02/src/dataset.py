"""
dataset.py - Dataset loading, perspective rectification, and PyTorch DataLoaders.

Provides:
- Coordinate loading and perspective warping for 56 parking slots
- Classical patch loading (train & test)
- PyTorch Dataset and DataLoader pipelines with configurable augmentations and color modes
"""

import os
import glob
import cv2
import numpy as np
from PIL import Image
import torch
from torch.utils.data import Dataset, DataLoader
import torchvision.transforms as transforms
from sklearn.model_selection import train_test_split


def resolve_path(path):
    """
    Resolves relative path across standard directory layouts
    (root, DU01, DU02, parent directory).
    """
    if os.path.exists(path):
        return path

    candidates = [
        os.path.join("DU01", path),
        os.path.join("DU02", path),
        os.path.join("..", path),
        os.path.join("..", "DU01", path),
        os.path.join("..", "DU02", path),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), path),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return path


def order_points(pts):
    """
    Order quadrilateral points consistently:
    [top-left, top-right, bottom-right, bottom-left]
    """
    rect = np.zeros((4, 2), dtype="float32")
    pts = np.array(pts, dtype="float32")

    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # top-left has smallest sum
    rect[2] = pts[np.argmax(s)]  # bottom-right has largest sum

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # top-right has smallest diff
    rect[3] = pts[np.argmax(diff)]  # bottom-left has largest diff

    return rect


def extract_rectangle(image, one_c, target_size=(80, 80)):
    """
    Extracts and perspective-warps a 4-point quadrilateral from image.
    one_c: list or array of 8 coordinates [x1, y1, x2, y2, x3, y3, x4, y4]
    target_size: tuple (width, height) to resize output, or None for native warped dimensions.
    """
    pts = [
        (float(one_c[0]), float(one_c[1])),
        (float(one_c[2]), float(one_c[3])),
        (float(one_c[4]), float(one_c[5])),
        (float(one_c[6]), float(one_c[7])),
    ]

    rect = order_points(pts)
    (tl, tr, br, bl) = rect

    widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
    widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
    maxWidth = max(int(widthA), int(widthB), 1)

    heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
    heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
    maxHeight = max(int(heightA), int(heightB), 1)

    dst = np.array(
        [
            [0, 0],
            [maxWidth - 1, 0],
            [maxWidth - 1, maxHeight - 1],
            [0, maxHeight - 1],
        ],
        dtype="float32",
    )

    M = cv2.getPerspectiveTransform(rect, dst)
    warped = cv2.warpPerspective(image, M, (maxWidth, maxHeight))

    if target_size is not None:
        warped = cv2.resize(warped, target_size, interpolation=cv2.INTER_AREA)

    return warped


def load_coordinates(coords_path):
    """
    Load quadrilateral coordinates from parking map file.
    Returns a list of 56 coordinate lists (each with 8 numbers).
    """
    resolved = resolve_path(coords_path)
    if not os.path.exists(resolved):
        raise FileNotFoundError(f"Coordinates file not found at '{coords_path}' (resolved: '{resolved}')")

    coordinates = []
    with open(resolved, "r") as f:
        for line in f:
            st = line.strip()
            if not st:
                continue
            coords = [float(x) for x in st.split()]
            if len(coords) == 8:
                coordinates.append(coords)
    return coordinates


def load_train_data(train_dir="train_images", target_size=(80, 80)):
    """
    Loads all training patches from train_images/free and train_images/full.
    Returns:
        images: list of BGR images
        labels: np.ndarray of binary labels (0 = free, 1 = full)
        filenames: list of relative file paths
    """
    resolved_dir = resolve_path(train_dir)
    free_pattern = os.path.join(resolved_dir, "free", "*.png")
    full_pattern = os.path.join(resolved_dir, "full", "*.png")

    free_files = sorted(glob.glob(free_pattern))
    full_files = sorted(glob.glob(full_pattern))

    if not free_files or not full_files:
        raise FileNotFoundError(
            f"Training images not found in '{train_dir}' (resolved: '{resolved_dir}'). "
            f"Expected 'free/' and 'full/' subdirectories."
        )

    images = []
    labels = []
    filenames = []

    for path in free_files:
        img = cv2.imread(path)
        if img is not None:
            if target_size is not None and (img.shape[1], img.shape[0]) != target_size:
                img = cv2.resize(img, target_size, interpolation=cv2.INTER_AREA)
            images.append(img)
            labels.append(0)
            filenames.append(path)

    for path in full_files:
        img = cv2.imread(path)
        if img is not None:
            if target_size is not None and (img.shape[1], img.shape[0]) != target_size:
                img = cv2.resize(img, target_size, interpolation=cv2.INTER_AREA)
            images.append(img)
            labels.append(1)
            filenames.append(path)

    return images, np.array(labels, dtype=np.int64), filenames


def load_test_data(
    test_dir="parking_template/test_images",
    coords_path="parking_template/parking_map_python.txt",
    target_size=(80, 80),
):
    """
    Loads all test frames and their 56 sliced slots with ground truth.
    """
    resolved_coords = resolve_path(coords_path)
    resolved_test_dir = resolve_path(test_dir)

    coords = load_coordinates(resolved_coords)
    img_files = sorted(glob.glob(os.path.join(resolved_test_dir, "*.jpg")))

    frames_data = []

    for img_path in img_files:
        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        if not os.path.exists(txt_path):
            continue

        with open(txt_path, "r") as f:
            gt_labels = [int(line.strip()) for line in f if line.strip()]

        frame = cv2.imread(img_path)
        if frame is None:
            continue

        slots = []
        for idx, (coord, gt) in enumerate(zip(coords, gt_labels)):
            patch = extract_rectangle(frame, coord, target_size=target_size)
            slots.append({
                "slot_idx": idx,
                "coords": coord,
                "gt_label": gt,
                "patch": patch,
            })

        frames_data.append({
            "image_path": img_path,
            "image_name": os.path.basename(img_path),
            "frame": frame,
            "slots": slots,
        })

    return frames_data


def get_transforms(img_size=(48, 48), color_mode="rgb", is_train=True, augment=True):
    """
    Constructs a torchvision transforms pipeline.
    """
    tx = []
    tx.append(transforms.Resize(img_size, antialias=True))

    if is_train and augment:
        tx.append(transforms.RandomHorizontalFlip(p=0.5))
        tx.append(transforms.RandomVerticalFlip(p=0.2))
        if color_mode == "rgb":
            tx.append(transforms.ColorJitter(brightness=0.15, contrast=0.15))

    tx.append(transforms.ToTensor())

    if color_mode == "rgb":
        tx.append(transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]))
    else:
        tx.append(transforms.Normalize(mean=[0.5], std=[0.5]))

    return transforms.Compose(tx)


class ParkingSlotDataset(Dataset):
    """
    PyTorch Dataset for parking lot slot patches.
    Accepts list of BGR numpy arrays (or paths) and corresponding labels.
    """

    def __init__(self, images, labels, img_size=(48, 48), color_mode="rgb", transform=None):
        self.images = images
        self.labels = labels
        self.img_size = img_size
        self.color_mode = color_mode
        self.transform = transform

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        item = self.images[idx]
        if isinstance(item, str):
            bgr = cv2.imread(item)
            if bgr is None:
                raise ValueError(f"Could not read image: {item}")
        else:
            bgr = item

        if self.color_mode == "rgb":
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
        else:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            pil_img = Image.fromarray(gray)

        if self.transform is not None:
            tensor = self.transform(pil_img)
        else:
            tensor = transforms.ToTensor()(pil_img)

        label = torch.tensor(self.labels[idx], dtype=torch.long)
        return tensor, label


def get_dataloaders(
    train_dir="train_images",
    img_size=(48, 48),
    color_mode="rgb",
    batch_size=32,
    val_split=0.20,
    augment=True,
    random_seed=42,
    num_workers=0,
):
    """
    Loads all training patches, performs stratified train/validation split,
    and returns PyTorch DataLoaders.
    """
    images, labels, _ = load_train_data(train_dir, target_size=None)

    train_idx, val_idx = train_test_split(
        np.arange(len(images)),
        test_size=val_split,
        random_state=random_seed,
        stratify=labels,
    )

    train_imgs = [images[i] for i in train_idx]
    train_lbls = labels[train_idx]
    val_imgs = [images[i] for i in val_idx]
    val_lbls = labels[val_idx]

    train_tx = get_transforms(img_size=img_size, color_mode=color_mode, is_train=True, augment=augment)
    val_tx = get_transforms(img_size=img_size, color_mode=color_mode, is_train=False, augment=False)

    train_ds = ParkingSlotDataset(train_imgs, train_lbls, img_size=img_size, color_mode=color_mode, transform=train_tx)
    val_ds = ParkingSlotDataset(val_imgs, val_lbls, img_size=img_size, color_mode=color_mode, transform=val_tx)

    train_loader = DataLoader(
        train_ds,
        batch_size=batch_size,
        shuffle=True,
        num_workers=num_workers,
        pin_memory=False,
    )

    val_loader = DataLoader(
        val_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=False,
    )

    return train_loader, val_loader, train_ds, val_ds
