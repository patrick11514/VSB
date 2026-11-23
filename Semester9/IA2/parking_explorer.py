#!/usr/bin/env python3
"""
parking_explorer.py - Globální vizuální prohlížeč modelů parkoviště napříč DU01-DU07.

Podporuje prohlížení a porovnávání libovolného formátu modelu:
  - .joblib (DU01 klasické CV: Canny, Haar, HOG, LBP, Ensemble)
  - .pt/.pth (DU02 MLP, DU03 CNN, DU05 YOLO, DU06 ViT, DU07 GAN-Augmentované)
  - .onnx   (Exportované ONNX modely z DU03/DU06)
  - .json   (DU04/DU05 specifikace detektorů, segmentací a hybridní fúze)

Příklady:
  # Automatické vyhledání všech modelů napříč DU01-DU07
  python parking_explorer.py

  # Předání konkrétních souborů i celých složek (opakovatelný --model)
  python parking_explorer.py --model DU01/models/ --model DU03/models/my_resnet.onnx --model DU05/models/custom_yolo.pt

  # Přímé A/B porovnání dvou modelů vedle sebe
  python parking_explorer.py --compare DU01/models/rf_lbp_n100.joblib DU03/models/my_resnet.pt

  # Headless dávkový export všech testovacích snímků
  python parking_explorer.py --model DU01/models/rf_lbp_n100.joblib --save-all --output-dir results/vis
"""

import argparse
import os
import sys
import time

# Nastavení Qt/X11 před importem cv2 pro stabilní okno pod Waylandem/Hyprlandem
if "--save-all" not in sys.argv:
    os.environ.setdefault("QT_LOGGING_RULES", "*=false")
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    os.environ.setdefault("GDK_BACKEND", "x11")

import cv2

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from common.dataset import load_test_frames
from common.overlay import draw_hud, render_ab_comparison, render_annotated_frame
from common.registry import ModelRegistry


def parse_key(k: int):
    """Převede kód stisknuté klávesy z OpenCV na sjednocenou akci prohlížeče."""
    if k == -1:
        return None
    if k == 27:
        k2 = cv2.waitKey(20)
        if k2 in (91, 79):
            k3 = cv2.waitKey(20)
            if k3 in (67, ord("C")):
                return "next"
            if k3 in (68, ord("D")):
                return "prev"
            if k3 in (65, ord("A")):
                return "prev"
            if k3 in (66, ord("B")):
                return "next"
            return None
        if k2 == -1:
            return "quit"
        return None

    if k in (65361, 16777234, 81):
        return "prev"
    if k in (65363, 16777236, 83):
        return "next"

    low = k & 0xFF
    raw_char = chr(low) if 32 <= low < 127 else ""
    char = raw_char.lower()

    if char in ("d", "n"):
        return "next"
    if char in ("a", "p"):
        return "prev"
    if raw_char == "M" or char == ",":
        return "prev_model"
    if char == "m" or char == ".":
        return "next_model"
    if char == "f":
        return "cycle_du"
    if char == "e":
        return "next_error"
    if char == "b":
        return "toggle_boxes"
    if char == "k":
        return "toggle_mask"
    if char == "v":
        return "toggle_probs"
    if char == "c":
        return "toggle_compare"
    if char == " ":
        return "toggle_auto"
    if char == "s":
        return "screenshot"
    if char == "q":
        return "quit"
    if "1" <= char <= "9":
        return f"model_{int(char) - 1}"
    return None


def export_all_frames(
    frames,
    coords,
    registry: ModelRegistry,
    entry_a,
    output_dir: str,
    device: str = "auto",
    entry_b=None,
    show_boxes: bool = True,
    show_mask: bool = True,
    show_probs: bool = False,
):
    """Dávkově vyexportuje všechny anotované testovací snímky (nebo A/B srovnání) na disk."""
    os.makedirs(output_dir, exist_ok=True)
    adapter_a = registry.load(entry_a, device=device)
    adapter_b = registry.load(entry_b, device=device) if entry_b is not None else None

    mode_desc = f"{adapter_a.id} vs {adapter_b.id}" if adapter_b else adapter_a.id
    print(f"\nExporting {len(frames)} frames ({mode_desc}) -> '{output_dir}/'...")
    t0 = time.time()

    for idx, item in enumerate(frames):
        frame = item["frame"]
        fname = item["image_name"]
        gt = item["gt_labels"]
        pred_a = adapter_a.predict_frame(frame, coords)

        if adapter_b is not None:
            pred_b = adapter_b.predict_frame(frame, coords)
            canvas = render_ab_comparison(
                frame=frame,
                coords=coords,
                gt_labels=gt,
                pred_a=pred_a,
                pred_b=pred_b,
                name_a=adapter_a.id,
                name_b=adapter_b.id,
                frame_name=fname,
                frame_idx=idx,
                total_frames=len(frames),
                show_boxes=show_boxes,
                show_mask=show_mask,
                show_probs=show_probs,
            )
        else:
            canvas, stats = render_annotated_frame(
                frame=frame,
                coords=coords,
                prediction=pred_a,
                gt_labels=gt,
                show_boxes=show_boxes,
                show_mask=show_mask,
                show_probs=show_probs,
            )
            draw_hud(
                canvas=canvas,
                model_name=f"{adapter_a.id} [{adapter_a.model_type}]",
                frame_name=fname,
                frame_idx=idx,
                total_frames=len(frames),
                free_count=stats["free_count"],
                full_count=stats["full_count"],
                error_count=stats["errors"],
                frame_acc=stats["frame_acc"],
                latency_ms=stats["latency_ms"],
            )

        out_path = os.path.join(output_dir, f"annotated_{fname}")
        cv2.imwrite(out_path, canvas)

    print(f"Export complete in {time.time() - t0:.2f}s -> '{output_dir}'.")


def main():
    parser = argparse.ArgumentParser(
        description="Globální vizuální prohlížeč modelů parkoviště (DU01-DU07: joblib, pt, onnx, json).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        help="Opakovatelná cesta k souboru modelu (.joblib/.pt/.onnx/.json) nebo celé složce modelů.",
    )
    parser.add_argument(
        "--du",
        action="append",
        default=[],
        help="Volitelný filtr úkolu při automatickém vyhledávání (např. --du DU01 --du DU05).",
    )
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("MODEL_A", "MODEL_B"),
        default=None,
        help="Spustit přímo v režimu A/B srovnání dvou zadaných modelů vedle sebe.",
    )
    parser.add_argument("--test-dir", default=None, help="Cesta ke složce test_images.")
    parser.add_argument("--coords", default=None, help="Cesta k parking_map_python.txt.")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"], help="Výpočetní zařízení.")
    parser.add_argument("--save-all", action="store_true", help="Headless export všech snímků a ukončení.")
    parser.add_argument("--output-dir", default="results/visualizations", help="Výstupní složka pro exporty/snímky.")
    args = parser.parse_args()

    frames, coords = load_test_frames(test_dir=args.test_dir, coords_path=args.coords)
    if not frames:
        print("ERROR: No test frames found.")
        sys.exit(1)
    print(f"Loaded {len(frames)} test frames ({len(coords)} slots each).")

    registry = ModelRegistry(max_cached=8)
    inputs = list(args.model)
    if args.compare:
        inputs = list(args.compare) + [m for m in inputs if m not in args.compare]

    entries = registry.discover(inputs=inputs if inputs else None, dus=args.du if args.du else None)
    if not entries:
        print("ERROR: No models found. Train or download a model first, or pass --model <path>.")
        sys.exit(1)

    print(f"\nDiscovered {len(entries)} model(s):")
    for i, e in enumerate(entries, 1):
        print(f"  [{i:2d}] {e.id:36s} ({e.ext})")

    if args.save_all:
        entry_a = entries[0]
        entry_b = entries[1] if (args.compare and len(entries) > 1) else None
        export_all_frames(
            frames=frames,
            coords=coords,
            registry=registry,
            entry_a=entry_a,
            entry_b=entry_b,
            output_dir=args.output_dir,
            device=args.device,
        )
        return

    # Stav interaktivního prohlížeče
    available_dus = ["ALL"] + sorted(set(e.du for e in entries))
    du_filter_idx = 0
    filtered_entries = list(entries)

    frame_idx = 0
    model_idx = 0
    compare_mode = bool(args.compare and len(entries) >= 2)
    anchor_a_entry = entries[0]
    if compare_mode:
        model_idx = 1 if len(filtered_entries) > 1 else 0

    show_boxes = True
    show_mask = True
    show_probs = False
    auto_play = False
    last_auto_time = time.time()
    need_redraw = True
    canvas = None

    window_name = "IA2 Global Parking Lot Explorer"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1400, 820)

    print("\nOvládání:")
    print("  [Šipky vlevo/vpravo] nebo [A/D] : Přepínání snímků")
    print("  [M / .] a [Shift+M / ,]         : Další / předchozí model")
    print("  [1-9]                           : Rychlý výběr modelu 1..9")
    print("  [F]                             : Filtrovat podle DU (ALL / DU01 / ...)")
    print("  [E]                             : Skok na další snímek s chybou")
    print("  [B] / [K] / [V]                 : Zapnout/vypnout boxy / masku / pravděpodobnosti")
    print("  [C]                             : Přepnout A/B porovnání vedle sebe")
    print("  [Mezerník]                      : Auto-Play | [S]: Uložit snímek | [Q/ESC]: Konec")

    while True:
        if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
            break

        active_entry = filtered_entries[model_idx]
        item = frames[frame_idx]
        frame = item["frame"]
        fname = item["image_name"]
        gt = item["gt_labels"]

        if need_redraw or canvas is None:
            active_adapter = registry.load(active_entry, device=args.device)
            if compare_mode and len(entries) >= 2:
                adapter_a = registry.load(anchor_a_entry, device=args.device)
                pred_a = adapter_a.predict_frame(frame, coords)
                pred_b = active_adapter.predict_frame(frame, coords)
                canvas = render_ab_comparison(
                    frame=frame,
                    coords=coords,
                    gt_labels=gt,
                    pred_a=pred_a,
                    pred_b=pred_b,
                    name_a=adapter_a.id,
                    name_b=active_adapter.id,
                    frame_name=fname,
                    frame_idx=frame_idx,
                    total_frames=len(frames),
                    show_boxes=show_boxes,
                    show_mask=show_mask,
                    show_probs=show_probs,
                )
            else:
                pred = active_adapter.predict_frame(frame, coords)
                canvas, stats = render_annotated_frame(
                    frame=frame,
                    coords=coords,
                    prediction=pred,
                    gt_labels=gt,
                    show_boxes=show_boxes,
                    show_mask=show_mask,
                    show_probs=show_probs,
                )
                flags = []
                if auto_play:
                    flags.append("AUTO")
                if not show_boxes:
                    flags.append("NoBox")
                if show_probs:
                    flags.append("Probs")
                draw_hud(
                    canvas=canvas,
                    model_name=f"[{model_idx + 1}/{len(filtered_entries)}] {active_adapter.id} ({active_adapter.model_type})",
                    frame_name=fname,
                    frame_idx=frame_idx,
                    total_frames=len(frames),
                    free_count=stats["free_count"],
                    full_count=stats["full_count"],
                    error_count=stats["errors"],
                    frame_acc=stats["frame_acc"],
                    latency_ms=stats["latency_ms"],
                    du_filter=available_dus[du_filter_idx],
                    flags_text=" ".join(flags),
                )
            cv2.imshow(window_name, canvas)
            need_redraw = False

        k = cv2.waitKey(30)
        if auto_play and (time.time() - last_auto_time > 1.5):
            frame_idx = (frame_idx + 1) % len(frames)
            last_auto_time = time.time()
            need_redraw = True

        action = parse_key(k)
        if action is None:
            continue

        if action == "quit":
            break
        elif action == "next":
            frame_idx = (frame_idx + 1) % len(frames)
            need_redraw = True
        elif action == "prev":
            frame_idx = (frame_idx - 1) % len(frames)
            need_redraw = True
        elif action == "next_model":
            model_idx = (model_idx + 1) % len(filtered_entries)
            need_redraw = True
        elif action == "prev_model":
            model_idx = (model_idx - 1) % len(filtered_entries)
            need_redraw = True
        elif action.startswith("model_"):
            idx = int(action.split("_")[1])
            if idx < len(filtered_entries):
                model_idx = idx
                need_redraw = True
        elif action == "cycle_du":
            du_filter_idx = (du_filter_idx + 1) % len(available_dus)
            target_du = available_dus[du_filter_idx]
            filtered_entries = list(entries) if target_du == "ALL" else [e for e in entries if e.du == target_du]
            model_idx = 0
            need_redraw = True
        elif action == "next_error":
            active_adapter = registry.load(active_entry, device=args.device)
            for offset in range(1, len(frames) + 1):
                cand_idx = (frame_idx + offset) % len(frames)
                cand = frames[cand_idx]
                if cand["gt_labels"] is None:
                    continue
                res = active_adapter.predict_frame(cand["frame"], coords)
                if any(int(p) != int(g) for p, g in zip(res.preds, cand["gt_labels"])):
                    frame_idx = cand_idx
                    need_redraw = True
                    break
        elif action == "toggle_boxes":
            show_boxes = not show_boxes
            need_redraw = True
        elif action == "toggle_mask":
            show_mask = not show_mask
            need_redraw = True
        elif action == "toggle_probs":
            show_probs = not show_probs
            need_redraw = True
        elif action == "toggle_compare":
            if len(entries) >= 2:
                if not compare_mode:
                    anchor_a_entry = active_entry
                    compare_mode = True
                    if len(filtered_entries) > 1:
                        model_idx = (model_idx + 1) % len(filtered_entries)
                else:
                    compare_mode = False
                need_redraw = True
        elif action == "toggle_auto":
            auto_play = not auto_play
            last_auto_time = time.time()
            need_redraw = True
        elif action == "screenshot":
            os.makedirs(args.output_dir, exist_ok=True)
            tag = active_entry.filename.rsplit(".", 1)[0]
            out_file = os.path.join(args.output_dir, f"shot_{fname.rsplit('.', 1)[0]}_{tag}.jpg")
            cv2.imwrite(out_file, canvas)
            print(f"Saved screenshot -> '{out_file}'")

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
