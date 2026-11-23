"""
overlay.py - Vykreslování parkovacích polygonů, detekčních boxů, segmentačních masek, HUD a A/B diffu.
"""

import cv2
import numpy as np

from common.geometry import coords_to_polygon


def draw_slot_polygon(
    canvas,
    coords,
    pred_label,
    gt_label=None,
    prob=None,
    alpha=0.26,
    thickness=2,
    draw_index=True,
    draw_prob=False,
    index=0,
    override_color=None,
):
    """
    Vykreslí polygon jednoho parkovacího místa do obrazu.
    Barevná logika (BGR):
      - ZELENÁ:   Volné místo (pred=0)
      - ČERVENÁ:  Obsazené místo (pred=1)
      - ORANŽOVÁ: Chyba modelu (pred != gt_label)
    """
    pts = coords_to_polygon(coords)
    is_error = (gt_label is not None) and (int(pred_label) != int(gt_label))

    if override_color is not None:
        color = override_color
        border_thickness = thickness + 2
    elif is_error:
        color = (0, 165, 255)  # Oranžová
        border_thickness = thickness + 2
    elif int(pred_label) == 1:
        color = (30, 30, 230)  # Červená
        border_thickness = thickness
    else:
        color = (40, 215, 40)  # Zelená
        border_thickness = thickness

    if alpha > 0:
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [pts], color)
        cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0, canvas)

    cv2.polylines(canvas, [pts], isClosed=True, color=color, thickness=border_thickness, lineType=cv2.LINE_AA)

    if int(pred_label) == 1 or is_error:
        cv2.line(canvas, tuple(pts[0]), tuple(pts[2]), color, thickness=1, lineType=cv2.LINE_AA)

    if draw_index or (draw_prob and prob is not None):
        cx = int(np.mean(pts[:, 0]))
        cy = int(np.mean(pts[:, 1]))
        if draw_prob and prob is not None:
            text = f"{index + 1}:{prob:.2f}"
            font_scale = 0.34
        else:
            text = str(index + 1)
            font_scale = 0.40

        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(text, font, font_scale, 1)
        pos = (cx - tw // 2, cy + th // 2)
        cv2.putText(canvas, text, pos, font, font_scale, (255, 255, 255), 3, lineType=cv2.LINE_AA)
        cv2.putText(canvas, text, pos, font, font_scale, (0, 0, 0), 1, lineType=cv2.LINE_AA)


def draw_detections(canvas, detections):
    """Vykreslí ohraničující boxy vozidel z detektorů YOLO / Faster R-CNN / SSD."""
    if not detections:
        return
    font = cv2.FONT_HERSHEY_SIMPLEX
    for det in detections:
        x1, y1, x2, y2 = [int(round(v)) for v in det["box"]]
        score = float(det.get("score", 0.0))
        label = det.get("label", "veh")
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (255, 220, 0), 2, lineType=cv2.LINE_AA)
        txt = f"{label}:{score:.2f}"
        (tw, th), _ = cv2.getTextSize(txt, font, 0.45, 1)
        cv2.rectangle(canvas, (x1, max(0, y1 - th - 6)), (x1 + tw + 4, y1), (255, 220, 0), -1)
        cv2.putText(canvas, txt, (x1 + 2, max(12, y1 - 3)), font, 0.45, (0, 0, 0), 1, lineType=cv2.LINE_AA)


def draw_seg_mask(canvas, seg_mask, color=(255, 180, 0), alpha=0.25):
    """Překryje obraz poloprůhlednou segmentační maskou vozidel."""
    if seg_mask is None:
        return
    mask_bool = seg_mask > 0.5
    if not np.any(mask_bool):
        return
    overlay = canvas.copy()
    overlay[mask_bool] = color
    cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0, canvas)


def draw_hud(
    canvas,
    model_name,
    frame_name,
    frame_idx,
    total_frames,
    free_count,
    full_count,
    error_count=None,
    frame_acc=None,
    latency_ms=None,
    du_filter="ALL",
    flags_text="",
    controls_text=None,
):
    """Vykreslí horní informační lištu (HUD) a spodní legendu s klávesovými zkratkami."""
    h, w = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX

    # Horní lišta
    hud_h = 52
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (w, hud_h), (18, 18, 18), -1)
    cv2.addWeighted(overlay, 0.82, canvas, 0.18, 0, canvas)
    cv2.line(canvas, (0, hud_h), (w, hud_h), (70, 70, 70), 1)

    left_txt = f"[{frame_idx + 1}/{total_frames}] {frame_name}  |  {model_name}"
    cv2.putText(canvas, left_txt, (14, 32), font, 0.58, (255, 255, 255), 2, lineType=cv2.LINE_AA)

    parts = [f"Free:{free_count}", f"Full:{full_count}"]
    if error_count is not None:
        parts.append(f"Err:{error_count}")
    if frame_acc is not None:
        parts.append(f"Acc:{frame_acc * 100:.1f}%")
    if latency_ms is not None:
        fps = 1000.0 / max(latency_ms, 0.01)
        parts.append(f"{latency_ms:.1f}ms ({fps:.0f}FPS)")
    if du_filter and du_filter != "ALL":
        parts.append(f"Filter:{du_filter}")
    if flags_text:
        parts.append(flags_text)

    right_txt = " | ".join(parts)
    (tw, _), _ = cv2.getTextSize(right_txt, font, 0.52, 2)
    cv2.putText(canvas, right_txt, (max(14, w - tw - 14), 32), font, 0.52, (120, 235, 255), 2, lineType=cv2.LINE_AA)

    # Spodní lišta s legendou
    bar_h = 48
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, h - bar_h), (w, h), (15, 15, 15), -1)
    cv2.addWeighted(overlay, 0.85, canvas, 0.15, 0, canvas)
    cv2.line(canvas, (0, h - bar_h), (w, h - bar_h), (60, 60, 60), 1)

    leg_y = h - 26
    cv2.rectangle(canvas, (15, leg_y - 10), (30, leg_y + 2), (40, 215, 40), -1)
    cv2.putText(canvas, "Free", (36, leg_y), font, 0.45, (40, 215, 40), 1, lineType=cv2.LINE_AA)

    cv2.rectangle(canvas, (90, leg_y - 10), (105, leg_y + 2), (30, 30, 230), -1)
    cv2.putText(canvas, "Full", (111, leg_y), font, 0.45, (100, 100, 255), 1, lineType=cv2.LINE_AA)

    cv2.rectangle(canvas, (165, leg_y - 10), (180, leg_y + 2), (0, 165, 255), -1)
    cv2.putText(canvas, "Error (Pred != GT)", (186, leg_y), font, 0.45, (0, 180, 255), 1, lineType=cv2.LINE_AA)

    cv2.rectangle(canvas, (355, leg_y - 10), (370, leg_y + 2), (255, 220, 0), -1)
    cv2.putText(canvas, "Detector BBox", (376, leg_y), font, 0.45, (255, 220, 0), 1, lineType=cv2.LINE_AA)

    if controls_text is None:
        controls_text = (
            "[A/D / Arrows]: Frame | [M / , / .]: Model | [1-9]: Jump | [F]: DU Filter | "
            "[E]: Next Err | [B]: BBox | [K]: Mask | [V]: Probs | [C]: Compare A/B | [S]: Save | [Q]: Quit"
        )
    cv2.putText(canvas, controls_text, (15, h - 7), font, 0.40, (190, 190, 190), 1, lineType=cv2.LINE_AA)


def render_annotated_frame(
    frame,
    coords,
    prediction,
    gt_labels=None,
    show_boxes=True,
    show_mask=True,
    show_probs=False,
):
    """Vykreslí parkovací polygony + volitelnou segmentační masku + boxy detektoru na kopii snímku."""
    canvas = frame.copy()
    if show_mask and prediction.seg_mask is not None:
        draw_seg_mask(canvas, prediction.seg_mask)

    free_count = 0
    full_count = 0
    correct = 0
    errors = 0

    for idx, coord in enumerate(coords):
        pred = int(prediction.preds[idx])
        prob = float(prediction.probs[idx]) if idx < len(prediction.probs) else None
        gt = gt_labels[idx] if (gt_labels is not None and idx < len(gt_labels)) else None
        if pred == 1:
            full_count += 1
        else:
            free_count += 1
        if gt is not None:
            if pred == gt:
                correct += 1
            else:
                errors += 1

        draw_slot_polygon(
            canvas=canvas,
            coords=coord,
            pred_label=pred,
            gt_label=gt,
            prob=prob,
            draw_index=True,
            draw_prob=show_probs,
            index=idx,
        )

    if show_boxes and prediction.detections:
        draw_detections(canvas, prediction.detections)

    frame_acc = (correct / len(coords)) if gt_labels is not None and len(coords) > 0 else None
    return canvas, {
        "free_count": free_count,
        "full_count": full_count,
        "errors": errors if gt_labels is not None else None,
        "frame_acc": frame_acc,
        "latency_ms": prediction.latency_ms,
    }


def render_ab_comparison(
    frame,
    coords,
    gt_labels,
    pred_a,
    pred_b,
    name_a,
    name_b,
    frame_name,
    frame_idx,
    total_frames,
    show_boxes=True,
    show_mask=True,
    show_probs=False,
):
    """
    Srovnávací zobrazení dvou modelů vedle sebe (Model A vlevo, Model B vpravo).
    Na pravém snímku (Model B) barevně zvýrazňuje:
      - AZUROVÁ (Cyan):    Model B opravil chybu Modelu A
      - FIALOVÁ (Magenta): Model B se zhoršil na místě, které Model A měl správně
    """
    left, stats_a = render_annotated_frame(
        frame, coords, pred_a, gt_labels=gt_labels,
        show_boxes=show_boxes, show_mask=show_mask, show_probs=show_probs,
    )

    right = frame.copy()
    if show_mask and pred_b.seg_mask is not None:
        draw_seg_mask(right, pred_b.seg_mask)

    fixed = 0
    regressed = 0
    correct_b = 0
    for idx, coord in enumerate(coords):
        pa = int(pred_a.preds[idx])
        pb = int(pred_b.preds[idx])
        prob_b = float(pred_b.probs[idx])
        gt = gt_labels[idx] if (gt_labels is not None and idx < len(gt_labels)) else None
        override = None
        if gt is not None:
            if pb == gt:
                correct_b += 1
            if pa != gt and pb == gt:
                override = (255, 255, 0)  # Azurová (BGR): OPRAVENO
                fixed += 1
            elif pa == gt and pb != gt:
                override = (255, 0, 255)  # Fialová (BGR): REGRESE
                regressed += 1

        draw_slot_polygon(
            canvas=right,
            coords=coord,
            pred_label=pb,
            gt_label=gt,
            prob=prob_b,
            draw_index=True,
            draw_prob=show_probs,
            index=idx,
            override_color=override,
        )

    if show_boxes and pred_b.detections:
        draw_detections(right, pred_b.detections)

    h, w = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    acc_a_str = f" | Acc:{stats_a['frame_acc']*100:.1f}%" if stats_a["frame_acc"] is not None else ""
    acc_b_str = f" | Acc:{(correct_b/len(coords))*100:.1f}%" if gt_labels is not None else ""

    for panel, label in (
        (left, f"A: {name_a}{acc_a_str} | {pred_a.latency_ms:.1f}ms"),
        (right, f"B: {name_b}{acc_b_str} | {pred_b.latency_ms:.1f}ms | +{fixed} fixed / -{regressed} regr"),
    ):
        ov = panel.copy()
        cv2.rectangle(ov, (0, 0), (w, 40), (18, 18, 18), -1)
        cv2.addWeighted(ov, 0.82, panel, 0.18, 0, panel)
        cv2.putText(panel, label, (12, 27), font, 0.55, (255, 255, 255), 2, lineType=cv2.LINE_AA)

    combined = np.hstack([left, right])
    # Zmenšíme výsledný dvousnímek na rozumnou šířku okna (1920 px)
    ch, cw = combined.shape[:2]
    if cw > 1920:
        scale = 1920.0 / cw
        combined = cv2.resize(combined, (1920, int(ch * scale)), interpolation=cv2.INTER_AREA)

    fh, fw = combined.shape[:2]
    cv2.rectangle(combined, (0, fh - 30), (fw, fh), (15, 15, 15), -1)
    footer = (
        f"[{frame_idx + 1}/{total_frames}] {frame_name}  |  CYAN = B Fixed A  |  MAGENTA = B Regressed  |  "
        "[C]: Exit Compare | [M]: Cycle B | [A/D]: Frame | [Q]: Quit"
    )
    cv2.putText(combined, footer, (12, fh - 9), font, 0.44, (210, 210, 210), 1, lineType=cv2.LINE_AA)
    return combined
