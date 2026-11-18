import os
import glob
import cv2
import numpy as np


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
    coordinates = []
    with open(coords_path, "r") as f:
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
    free_pattern = os.path.join(train_dir, "free", "*.png")
    full_pattern = os.path.join(train_dir, "full", "*.png")

    free_files = sorted(glob.glob(free_pattern))
    full_files = sorted(glob.glob(full_pattern))

    if not free_files or not full_files:
        raise FileNotFoundError(
            f"Training images not found in '{train_dir}'. "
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

    return images, np.array(labels, dtype=np.int32), filenames


def load_test_data(
    test_dir="parking_template/test_images",
    coords_path="parking_template/parking_map_python.txt",
    target_size=(80, 80),
):
    """
    Loads all test frames and their 56 sliced slots with ground truth.
    Returns a list of dicts:
    [
        {
            "image_path": path,
            "image_name": "test1.jpg",
            "frame": bgr_image,
            "slots": [
                {
                    "slot_idx": 0,
                    "coords": [x1, y1, x2, y2, x3, y3, x4, y4],
                    "gt_label": 0 or 1,
                    "patch": 80x80 bgr_patch
                }, ...
            ]
        }, ...
    ]
    """
    coords = load_coordinates(coords_path)
    img_files = sorted(glob.glob(os.path.join(test_dir, "*.jpg")))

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
