"""
overlay.py - Visual overlays, HUD dashboard, and slot polygon annotations.
"""

import cv2
import numpy as np


def draw_slot_polygon(
    canvas,
    coords,
    pred_label,
    gt_label=None,
    alpha=0.28,
    thickness=2,
    draw_index=True,
    index=0,
):
    """
    Draw a single parking slot quadrilateral onto canvas.
    Color logic:
      - GREEN:  Free / Empty slot (pred=0, matching gt=0 or unverified)
      - RED:    Full / Occupied slot (pred=1, matching gt=1 or unverified)
      - ORANGE: Misclassification / Error (pred != gt_label)
    """
    pts = np.array(
        [
            [int(coords[0]), int(coords[1])],
            [int(coords[2]), int(coords[3])],
            [int(coords[4]), int(coords[5])],
            [int(coords[6]), int(coords[7])],
        ],
        dtype=np.int32,
    )

    is_error = (gt_label is not None) and (pred_label != gt_label)

    # Determine colors: BGR format
    if is_error:
        # High-visibility vibrant Orange/Yellow for prediction errors
        color = (0, 165, 255)
        border_thickness = thickness + 2
    else:
        if pred_label == 1:
            color = (30, 30, 230)  # Red: Full / Occupied
        else:
            color = (40, 215, 40)  # Green: Free / Empty
        border_thickness = thickness

    # Semi-transparent overlay fill
    if alpha > 0:
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [pts], color)
        cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0, canvas)

    # Crisp boundary polygon
    cv2.polylines(canvas, [pts], isClosed=True, color=color, thickness=border_thickness, lineType=cv2.LINE_AA)

    # Draw diagonal crossing line if full or error
    if pred_label == 1 or is_error:
        p1 = (pts[0][0], pts[0][1])
        p2 = (pts[2][0], pts[2][1])
        cv2.line(canvas, p1, p2, color, thickness=1, lineType=cv2.LINE_AA)

    # Slot index label at centroid
    if draw_index:
        centroid_x = int(np.mean(pts[:, 0]))
        centroid_y = int(np.mean(pts[:, 1]))
        text = str(index + 1)
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.40
        thickness_text = 1
        (tw, th), _ = cv2.getTextSize(text, font, font_scale, thickness_text)
        cv2.putText(
            canvas,
            text,
            (centroid_x - tw // 2, centroid_y + th // 2),
            font,
            font_scale,
            (255, 255, 255),
            thickness_text + 2,
            lineType=cv2.LINE_AA,
        )
        cv2.putText(
            canvas,
            text,
            (centroid_x - tw // 2, centroid_y + th // 2),
            font,
            font_scale,
            (0, 0, 0),
            thickness_text,
            lineType=cv2.LINE_AA,
        )


def draw_hud(
    canvas,
    model_name,
    frame_name,
    frame_idx,
    total_frames,
    free_count,
    full_count,
    frame_acc=None,
    latency_ms=None,
):
    """
    Renders top dashboard HUD bar and bottom shortcut hints + color legend.
    """
    h, w = canvas.shape[:2]

    # Top HUD background
    hud_h = 48
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (w, hud_h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.80, canvas, 0.20, 0, canvas)
    cv2.line(canvas, (0, hud_h), (w, hud_h), (60, 60, 60), 1)

    font = cv2.FONT_HERSHEY_SIMPLEX

    # Left: Frame info and model name
    frame_info = f"[{frame_idx + 1}/{total_frames}] {frame_name}"
    cv2.putText(canvas, frame_info, (15, 30), font, 0.65, (255, 255, 255), 2, lineType=cv2.LINE_AA)

    model_info = f"Model: {model_name}"
    cv2.putText(canvas, model_info, (240, 30), font, 0.60, (100, 220, 255), 2, lineType=cv2.LINE_AA)

    # Middle: Occupancy counts
    occ_info = f"Free: {free_count}  |  Full: {full_count}"
    cv2.putText(canvas, occ_info, (w - 490, 30), font, 0.60, (200, 255, 200), 2, lineType=cv2.LINE_AA)

    # Right: Accuracy & Latency
    right_parts = []
    if frame_acc is not None:
        right_parts.append(f"Acc: {frame_acc * 100:.1f}%")
    if latency_ms is not None:
        fps = 1000.0 / max(latency_ms, 0.001)
        right_parts.append(f"{latency_ms:.1f}ms ({fps:.0f} FPS)")
    right_text = " | ".join(right_parts)
    if right_text:
        (tw, _), _ = cv2.getTextSize(right_text, font, 0.55, 2)
        cv2.putText(canvas, right_text, (w - tw - 20, 30), font, 0.55, (255, 220, 100), 2, lineType=cv2.LINE_AA)

    # Bottom bar (height 48) with color legend and keyboard shortcuts
    bar_h = 48
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, h - bar_h), (w, h), (15, 15, 15), -1)
    cv2.addWeighted(overlay, 0.85, canvas, 0.15, 0, canvas)
    cv2.line(canvas, (0, h - bar_h), (w, h - bar_h), (50, 50, 50), 1)

    # Line 1: Color Legend
    leg_y = h - 26
    cv2.putText(canvas, "COLOR LEGEND:", (15, leg_y), font, 0.45, (200, 200, 200), 1, lineType=cv2.LINE_AA)

    # Green swatch
    cv2.rectangle(canvas, (130, leg_y - 10), (145, leg_y + 2), (40, 215, 40), -1)
    cv2.putText(canvas, "Green = Empty (Free)", (152, leg_y), font, 0.45, (40, 215, 40), 1, lineType=cv2.LINE_AA)

    # Red swatch
    cv2.rectangle(canvas, (320, leg_y - 10), (335, leg_y + 2), (30, 30, 230), -1)
    cv2.putText(canvas, "Red = Occupied (Full)", (342, leg_y), font, 0.45, (100, 100, 255), 1, lineType=cv2.LINE_AA)

    # Orange swatch
    cv2.rectangle(canvas, (520, leg_y - 10), (535, leg_y + 2), (0, 165, 255), -1)
    cv2.putText(canvas, "Orange = Misclassification (Pred != Ground Truth)", (542, leg_y), font, 0.45, (0, 180, 255), 1, lineType=cv2.LINE_AA)

    # Line 2: Keyboard shortcuts
    ctrl_y = h - 8
    shortcuts = "CONTROLS: [Arrows] / [A/D] / [N/P]: Frames | [M]: Cycle Model | [1-9]: Select Model | [Space]: Auto-Play | [S]: Save | [Q]: Quit"
    cv2.putText(canvas, shortcuts, (15, ctrl_y), font, 0.42, (180, 180, 180), 1, lineType=cv2.LINE_AA)
