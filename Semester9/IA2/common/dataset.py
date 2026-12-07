"""
dataset.py - Načítání souřadnic parkoviště, perspektivní narovnání výřezů a PyTorch DataLoadery.
"""

import glob
import os
import cv2
import numpy as np
from PIL import Image
import torch
from torch.utils.data import Dataset, DataLoader
import torchvision.transforms as transforms
from sklearn.model_selection import train_test_split

from common.paths import resolve_coords_path, resolve_train_dir, resolve_test_dir
from common.device import get_dataloader_kwargs


def order_points(pts):
    """
    Seřadí 4 rohové body čtyřúhelníku do konzistentního pořadí:
    [horní-levý, horní-pravý, dolní-pravý, dolní-levý].
    """
    rect = np.zeros((4, 2), dtype="float32")
    pts = np.array(pts, dtype="float32")

    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # Nejmenší součet x+y = horní-levý
    rect[2] = pts[np.argmax(s)]  # Největší součet x+y = dolní-pravý

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # Nejmenší rozdíl y-x = horní-pravý
    rect[3] = pts[np.argmax(diff)]  # Největší rozdíl y-x = dolní-levý

    return rect


def extract_rectangle(image, one_c, target_size=(80, 80)):
    """
    Vyřízne a perspektivně narovná čtyřúhelník ze snímku do pohledu shora.
    one_c: 8 souřadnic [x1, y1, x2, y2, x3, y3, x4, y4].
    target_size: cílové rozměry (šířka, výška) nebo None pro původní narovnanou velikost.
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


def extract_all_slots(frame, coords, target_size=(80, 80)):
    """Vyřízne všech 56 parkovacích míst z jednoho celého kamerového snímku."""
    return [extract_rectangle(frame, coord, target_size=target_size) for coord in coords]


def load_coordinates(coords_path=None):
    """Načte souřadnice 56 parkovacích míst ze souboru parking_map_python.txt."""
    resolved = resolve_coords_path(coords_path)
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


def _gather_class_images(folder):
    files = []
    for ext in ("*.png", "*.jpg", "*.jpeg", "*.bmp"):
        files.extend(glob.glob(os.path.join(folder, ext)))
    return sorted(files)


def load_train_data(train_dir=None, target_size=(80, 80)):
    """
    Načte trénovací výřezy ze složek free/ (třída 0) a full/ (třída 1).
    Vrací (images_bgr, labels_int64, filenames).
    """
    resolved_dir = resolve_train_dir(train_dir)
    free_files = _gather_class_images(os.path.join(resolved_dir, "free"))
    full_files = _gather_class_images(os.path.join(resolved_dir, "full"))

    if not free_files or not full_files:
        raise FileNotFoundError(
            f"Training images not found in '{resolved_dir}'. Expected non-empty 'free/' and 'full/' subdirs."
        )

    images = []
    labels = []
    filenames = []

    for label, files in ((0, free_files), (1, full_files)):
        for path in files:
            img = cv2.imread(path)
            if img is None:
                continue
            if target_size is not None and (img.shape[1], img.shape[0]) != tuple(target_size):
                img = cv2.resize(img, tuple(target_size), interpolation=cv2.INTER_AREA)
            images.append(img)
            labels.append(label)
            filenames.append(path)

    return images, np.array(labels, dtype=np.int64), filenames


def load_test_frames(test_dir=None, coords_path=None):
    """
    Načte celé testovací snímky a jejich ground-truth štítky bez předčasného vyřezávání slotů.
    Vrací seznam slovníků: {image_path, image_name, frame, gt_labels, coords}.
    """
    resolved_coords = resolve_coords_path(coords_path)
    resolved_test_dir = resolve_test_dir(test_dir)
    coords = load_coordinates(resolved_coords)

    img_files = sorted(
        glob.glob(os.path.join(resolved_test_dir, "*.jpg"))
        + glob.glob(os.path.join(resolved_test_dir, "*.png"))
    )

    frames = []
    for img_path in img_files:
        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        gt_labels = None
        if os.path.exists(txt_path):
            with open(txt_path, "r") as f:
                gt_labels = [int(line.strip()) for line in f if line.strip()]
        frame = cv2.imread(img_path)
        if frame is None:
            continue
        frames.append({
            "image_path": img_path,
            "image_name": os.path.basename(img_path),
            "frame": frame,
            "gt_labels": gt_labels,
            "coords": coords,
        })
    return frames, coords


def load_test_data(test_dir=None, coords_path=None, target_size=(80, 80)):
    """
    Načte všechny oštítkované testovací snímky a jejich 56 vyříznutých slotů.
    Zachovává původní návratový formát z DU01/DU02.
    """
    frames, coords = load_test_frames(test_dir=test_dir, coords_path=coords_path)
    frames_data = []
    for item in frames:
        if item["gt_labels"] is None:
            continue
        slots = []
        for idx, (coord, gt) in enumerate(zip(coords, item["gt_labels"])):
            patch = extract_rectangle(item["frame"], coord, target_size=target_size)
            slots.append({
                "slot_idx": idx,
                "coords": coord,
                "gt_label": gt,
                "patch": patch,
            })
        frames_data.append({
            "image_path": item["image_path"],
            "image_name": item["image_name"],
            "frame": item["frame"],
            "slots": slots,
        })
    return frames_data


class AddGaussianNoise:
    """Přidá jemný Gaussův šum (simulace nočního ISO šumu bezpečnostní kamery)."""

    def __init__(self, std_range=(0.01, 0.08), p=0.4):
        self.std_range = std_range
        self.p = p

    def __call__(self, tensor):
        if torch.rand(1).item() < self.p:
            std = float(torch.empty(1).uniform_(self.std_range[0], self.std_range[1]).item())
            return tensor + torch.randn_like(tensor) * std
        return tensor


def get_norm_stats(color_mode="rgb", mean=None, std=None):
    """Vrátí statistiky pro normalizaci (ImageNet pro RGB nebo 0.5/0.5 pro šedotón)."""
    if mean is not None and std is not None:
        return list(mean), list(std)
    if color_mode == "rgb":
        return [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
    return [0.5], [0.5]


def get_transforms(
    img_size=(64, 64),
    color_mode="rgb",
    is_train=True,
    augment="basic",
    mean=None,
    std=None,
):
    """
    Sestaví torchvision pipeline transformací a datových augmentací.
    augment: False/'none' | True/'basic' | 'strong'
    """
    if isinstance(augment, bool):
        aug_level = "basic" if augment else "none"
    else:
        aug_level = (augment or "none").lower()

    tx = [transforms.Resize(tuple(img_size), antialias=True)]

    if is_train and aug_level == "basic":
        tx.append(transforms.RandomHorizontalFlip(p=0.5))
        tx.append(transforms.RandomVerticalFlip(p=0.2))
        if color_mode == "rgb":
            tx.append(transforms.ColorJitter(brightness=0.15, contrast=0.15))
    elif is_train and aug_level == "strong":
        tx.append(transforms.RandomHorizontalFlip(p=0.5))
        tx.append(transforms.RandomVerticalFlip(p=0.2))
        tx.append(transforms.RandomRotation(degrees=12))
        tx.append(transforms.RandomAffine(degrees=0, translate=(0.08, 0.08), scale=(0.90, 1.10)))
        if color_mode == "rgb":
            tx.append(transforms.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.20, hue=0.05))
    elif is_train and aug_level == "weather":
        # Doménová augmentace simulující déšť, stíny, šero, odlesky asfaltu a rozmazání zadní řady
        tx.append(transforms.RandomHorizontalFlip(p=0.5))
        tx.append(transforms.RandomVerticalFlip(p=0.5))
        tx.append(transforms.RandomRotation(degrees=18))
        tx.append(transforms.RandomAffine(degrees=0, translate=(0.10, 0.10), scale=(0.85, 1.15), shear=8))
        tx.append(transforms.RandomPerspective(distortion_scale=0.18, p=0.35))
        if color_mode == "rgb":
            tx.append(transforms.ColorJitter(brightness=0.45, contrast=0.45, saturation=0.35, hue=0.08))
            tx.append(transforms.RandomGrayscale(p=0.25))
            tx.append(transforms.RandomAutocontrast(p=0.25))
        else:
            tx.append(transforms.ColorJitter(brightness=0.45, contrast=0.45))
        tx.append(transforms.RandomApply([transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.5))], p=0.30))
    elif is_train and aug_level == "daynight":
        # Plná den/noc augmentace: extrémní ztmavení pro noční snímky (0.10x - 1.35x jas), kontrast, stíny a ISO šum
        tx.append(transforms.RandomHorizontalFlip(p=0.5))
        tx.append(transforms.RandomVerticalFlip(p=0.5))
        tx.append(transforms.RandomRotation(degrees=15))
        tx.append(transforms.RandomAffine(degrees=0, translate=(0.08, 0.08), scale=(0.88, 1.12), shear=6))
        if color_mode == "rgb":
            tx.append(
                transforms.ColorJitter(
                    brightness=(0.10, 1.35),
                    contrast=(0.25, 1.50),
                    saturation=(0.15, 1.40),
                    hue=0.08,
                )
            )
            tx.append(transforms.RandomGrayscale(p=0.25))
        else:
            tx.append(transforms.ColorJitter(brightness=(0.10, 1.35), contrast=(0.25, 1.50)))
        tx.append(transforms.RandomApply([transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.2))], p=0.25))

    tx.append(transforms.ToTensor())
    if is_train and aug_level == "daynight":
        tx.append(AddGaussianNoise(std_range=(0.005, 0.05), p=0.40))
    m, s = get_norm_stats(color_mode, mean=mean, std=std)
    tx.append(transforms.Normalize(mean=m, std=s))

    if is_train and aug_level in ("strong", "weather", "daynight"):
        # RandomErasing simuluje částečný zákryt (stín větve nebo sloupek)
        p_erase = 0.25 if aug_level in ("weather", "daynight") else 0.20
        tx.append(transforms.RandomErasing(p=p_erase, scale=(0.02, 0.18)))

    return transforms.Compose(tx)


class ParkingSlotDataset(Dataset):
    """PyTorch Dataset pro výřezy parkovacích míst (akceptuje BGR pole nebo cesty k souborům)."""

    def __init__(self, images, labels, img_size=(64, 64), color_mode="rgb", transform=None):
        self.images = images
        self.labels = np.asarray(labels, dtype=np.int64)
        self.img_size = tuple(img_size)
        self.color_mode = color_mode.lower()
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
            if bgr.ndim == 2:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_GRAY2RGB)
            else:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
        else:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
            pil_img = Image.fromarray(gray)

        if self.transform is not None:
            tensor = self.transform(pil_img)
        else:
            tensor = transforms.ToTensor()(pil_img)

        label = torch.tensor(int(self.labels[idx]), dtype=torch.long)
        return tensor, label


def get_dataloaders(
    train_dir=None,
    img_size=(64, 64),
    color_mode="rgb",
    batch_size=64,
    val_split=0.20,
    augment="basic",
    random_seed=42,
    num_workers=2,
    device=None,
    extra_train_images=None,
    extra_train_labels=None,
    train_fraction=1.0,
    mean=None,
    std=None,
):
    """
    Načte trénovací výřezy, provede stratifikovaný split (train/val),
    volitelně zmenší reálnou trénovací část (train_fraction < 1.0) a připojí
    syntetická GAN data výhradně do trénovací sady (nikdy do validace).
    """
    images, labels, _ = load_train_data(train_dir, target_size=None)

    train_idx, val_idx = train_test_split(
        np.arange(len(images)),
        test_size=val_split,
        random_state=random_seed,
        stratify=labels,
    )

    if 0.0 < train_fraction < 1.0:
        keep_n = max(10, int(round(len(train_idx) * train_fraction)))
        sub_idx, _ = train_test_split(
            train_idx,
            train_size=keep_n,
            random_state=random_seed,
            stratify=labels[train_idx],
        )
        train_idx = sub_idx

    train_imgs = [images[i] for i in train_idx]
    train_lbls = labels[train_idx]
    val_imgs = [images[i] for i in val_idx]
    val_lbls = labels[val_idx]

    if extra_train_images is not None and extra_train_labels is not None and len(extra_train_images) > 0:
        train_imgs = train_imgs + list(extra_train_images)
        train_lbls = np.concatenate([train_lbls, np.asarray(extra_train_labels, dtype=np.int64)])

    train_tx = get_transforms(
        img_size=img_size, color_mode=color_mode, is_train=True, augment=augment, mean=mean, std=std
    )
    val_tx = get_transforms(
        img_size=img_size, color_mode=color_mode, is_train=False, augment="none", mean=mean, std=std
    )

    train_ds = ParkingSlotDataset(train_imgs, train_lbls, img_size=img_size, color_mode=color_mode, transform=train_tx)
    val_ds = ParkingSlotDataset(val_imgs, val_lbls, img_size=img_size, color_mode=color_mode, transform=val_tx)

    dl_kwargs = get_dataloader_kwargs(device, num_workers=num_workers) if device is not None else {
        "num_workers": 0, "pin_memory": False
    }

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, **dl_kwargs)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, **dl_kwargs)
    return train_loader, val_loader, train_ds, val_ds
