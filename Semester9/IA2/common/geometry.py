"""
geometry.py - Geometrické mapování detekčních boxů a segmentačních masek na 56 parkovacích polygonů.
"""

import cv2
import numpy as np


def coords_to_polygon(coord) -> np.ndarray:
    """Převede seznam 8 souřadnic na polygon tvaru (4, 2) typu int32."""
    return np.array(
        [
            [int(round(coord[0])), int(round(coord[1]))],
            [int(round(coord[2])), int(round(coord[3]))],
            [int(round(coord[4])), int(round(coord[5]))],
            [int(round(coord[6])), int(round(coord[7]))],
        ],
        dtype=np.int32,
    )


def polygon_bbox(poly: np.ndarray) -> tuple:
    """Vrátí osově zarovnaný obalový obdélník (x1, y1, x2, y2) daného polygonu."""
    x1 = float(np.min(poly[:, 0]))
    y1 = float(np.min(poly[:, 1]))
    x2 = float(np.max(poly[:, 0]))
    y2 = float(np.max(poly[:, 1]))
    return (x1, y1, x2, y2)


def bbox_polygon_overlap(box, poly: np.ndarray) -> tuple:
    """
    Spočítá přesné (ios, iou) mezi boxem [x1, y1, x2, y2] a čtyřúhelníkem poly (4, 2).
    ios = plocha průniku / plocha parkovacího polygonu
    iou = plocha průniku / plocha sjednocení
    Používá rychlou lokální rasterizaci bez externích geometrických knihoven.
    """
    bx1, by1, bx2, by2 = [int(round(v)) for v in box]
    px1, py1, px2, py2 = [int(round(v)) for v in polygon_bbox(poly)]

    # Rychlé AABB vyřazení bez průniku
    ix1, iy1 = max(bx1, px1), max(by1, py1)
    ix2, iy2 = min(bx2, px2), min(by2, py2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0, 0.0

    # Lokální výřez kolem sjednocení boxu a polygonu
    rx1, ry1 = min(bx1, px1), min(by1, py1)
    rx2, ry2 = max(bx2, px2), max(by2, py2)
    rw, rh = max(rx2 - rx1 + 1, 1), max(ry2 - ry1 + 1, 1)

    poly_mask = np.zeros((rh, rw), dtype=np.uint8)
    box_mask = np.zeros((rh, rw), dtype=np.uint8)

    shifted_poly = poly.copy()
    shifted_poly[:, 0] -= rx1
    shifted_poly[:, 1] -= ry1
    cv2.fillPoly(poly_mask, [shifted_poly], 1)

    cv2.rectangle(
        box_mask,
        (bx1 - rx1, by1 - ry1),
        (bx2 - rx1, by2 - ry1),
        1,
        thickness=-1,
    )

    inter = float(np.count_nonzero(poly_mask & box_mask))
    if inter <= 0.0:
        return 0.0, 0.0

    poly_area = float(np.count_nonzero(poly_mask))
    union_area = float(np.count_nonzero(poly_mask | box_mask))
    ios = inter / max(poly_area, 1.0)
    iou = inter / max(union_area, 1.0)
    return ios, iou


def bottom_center_in_polygon(box, poly: np.ndarray, y_ratio: float = 0.72) -> bool:
    """
    Ověří, zda spodní střed detekovaného auta (y_ratio výšky boxu ~ podvozek) leží uvnitř polygonu.
    Pomáhá na šikmých záběrech, kde střecha auta v přední řadě zasahuje nad prázdné místo vzadu.
    """
    x1, y1, x2, y2 = box
    cx = 0.5 * (float(x1) + float(x2))
    cy = float(y1) + y_ratio * (float(y2) - float(y1))
    return cv2.pointPolygonTest(poly.astype(np.float32), (cx, cy), False) >= 0


def detections_to_slot_scores(
    detections,
    coords,
    mode: str = "ios",
    overlap_thresh: float = 0.22,
    conf_thresh: float = 0.25,
    y_ratio: float = 0.72,
):
    """
    Převede seznam detekcí z celého snímku na pravděpodobnosti a binární predikce pro 56 míst.
    detections: seznam slovníků [{"box": [x1,y1,x2,y2], "score": float, ...}]
    Vrací (probs float32 [0..1], preds int64 {0, 1}).
    """
    n_slots = len(coords)
    probs = np.zeros(n_slots, dtype=np.float32)
    preds = np.zeros(n_slots, dtype=np.int64)

    valid_dets = [d for d in (detections or []) if float(d.get("score", 0.0)) >= conf_thresh]
    if not valid_dets:
        return probs, preds

    mode = (mode or "ios").lower()
    thresh = max(float(overlap_thresh), 1e-4)

    for idx, coord in enumerate(coords):
        poly = coords_to_polygon(coord)
        best_metric = 0.0
        best_score = 0.0
        hit = False

        for det in valid_dets:
            box = det["box"]
            score = float(det["score"])
            ios, iou = bbox_polygon_overlap(box, poly)

            if mode == "bottom_center":
                in_poly = bottom_center_in_polygon(box, poly, y_ratio=y_ratio)
                if in_poly and ios >= min(0.10, thresh):
                    hit = True
                    best_score = max(best_score, score)
                best_metric = max(best_metric, ios)
            elif mode == "iou":
                if iou > best_metric:
                    best_metric = iou
                    best_score = score
                if iou >= thresh:
                    hit = True
            else:  # "ios" (Intersection over Slot)
                if ios > best_metric:
                    best_metric = ios
                    best_score = score
                if ios >= thresh:
                    hit = True

        if mode == "bottom_center":
            preds[idx] = 1 if hit else 0
            probs[idx] = float(np.clip(best_score if hit else 0.25 * best_metric, 0.0, 1.0))
        else:
            preds[idx] = 1 if hit else 0
            # Kalibrace pravděpodobnosti tak, aby práh overlap_thresh odpovídal hodnotě 0.50 (pro ROC-AUC)
            raw_p = 0.5 * (best_metric / thresh)
            if hit:
                raw_p = max(0.50, 0.50 + 0.50 * min(1.0, (best_metric - thresh) / max(1.0 - thresh, 0.2)) * best_score)
            probs[idx] = float(np.clip(raw_p, 0.0, 1.0))

    return probs, preds


def segmask_to_slot_scores(mask: np.ndarray, coords, fill_thresh: float = 0.20):
    """
    Převede celosnímkovou binární/pravděpodobnostní masku vozidel (H, W)
    na pravděpodobnosti a binární predikce pro jednotlivá parkovací místa.
    """
    n_slots = len(coords)
    probs = np.zeros(n_slots, dtype=np.float32)
    preds = np.zeros(n_slots, dtype=np.int64)
    if mask is None:
        return probs, preds

    h, w = mask.shape[:2]
    thresh = max(float(fill_thresh), 1e-4)

    for idx, coord in enumerate(coords):
        poly = coords_to_polygon(coord)
        x1, y1, x2, y2 = [int(round(v)) for v in polygon_bbox(poly)]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w - 1, x2), min(h - 1, y2)
        if x2 <= x1 or y2 <= y1:
            continue

        roi_mask = mask[y1 : y2 + 1, x1 : x2 + 1]
        poly_roi = np.zeros((y2 - y1 + 1, x2 - x1 + 1), dtype=np.uint8)
        shifted = poly.copy()
        shifted[:, 0] -= x1
        shifted[:, 1] -= y1
        cv2.fillPoly(poly_roi, [shifted], 1)

        area = float(np.count_nonzero(poly_roi))
        if area <= 0:
            continue
        frac = float(np.sum(roi_mask[poly_roi > 0])) / area
        preds[idx] = 1 if frac >= thresh else 0
        probs[idx] = float(np.clip(0.5 * (frac / thresh), 0.0, 1.0))

    return probs, preds
