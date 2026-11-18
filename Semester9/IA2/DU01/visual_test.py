#!/usr/bin/env python3
"""
visual_test.py - Master UI & Visual Testing Tool.

Loads full-frame surveillance images of the parking lot, slices all 56 slots
using perspective warping based on coordinates in parking_map_python.txt,
runs inference using the selected model, and visualizes slot occupancy:
  - Green:  Free / Empty
  - Red:    Occupied / Full
  - Orange: Misclassification (predicted != ground truth)

Interactive Controls:
  - [Left / Right Arrow] or [A / D] or [P / N] : Browse Frames
  - [M]                                        : Cycle through models
  - [1] - [9]                                  : Select model by number
  - [Space]                                    : Toggle Auto-Play (slideshow)
  - [S]                                        : Save current annotated screenshot
  - [E]                                        : Export all 24 test frames to output directory
  - [Q]                                        : Quit UI

CLI Flags:
  --save-all: Batch-export all frames headlessly without opening an interactive GUI window.
  --model: Specify model filename to use.
  --coords: Path to coordinates file.
"""

import os
import sys

# Ensure stable GUI backend under Wayland/Hyprland and suppress verbose Qt font logs
os.environ["QT_LOGGING_RULES"] = "*=false"
os.environ["QT_QPA_PLATFORM"] = "xcb"
os.environ["GDK_BACKEND"] = "x11"

import time
import glob
import argparse
import joblib
import cv2
import numpy as np

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.dataset import load_coordinates, extract_rectangle
from src.overlay import draw_slot_polygon, draw_hud
from train import ModelPackage, EnsemblePackage  # needed for unpickling


def load_all_models(models_dir="models"):
    """
    Discovers and loads all trained .joblib models from models/.
    """
    model_paths = sorted(glob.glob(os.path.join(models_dir, "*.joblib")))
    if not model_paths:
        print(f"ERROR: No model files found in '{models_dir}'. Run 'python train.py' first.")
        sys.exit(1)

    models_dict = {}
    for p in model_paths:
        filename = os.path.basename(p)
        try:
            pkg = joblib.load(p)
            models_dict[filename] = pkg
        except Exception as e:
            print(f"Warning: could not load '{filename}': {e}")

    return models_dict


def process_frame(frame, coords, model_pkg, gt_labels=None, target_size=(80, 80)):
    """
    Slices slots from frame, runs model prediction, and draws annotations.
    Returns:
        annotated_frame: np.ndarray BGR image with overlays
        stats: dict with latency, counts, and frame accuracy
    """
    t0 = time.time()

    # 1. Slice all slots
    patches = []
    for coord in coords:
        patch = extract_rectangle(frame, coord, target_size=target_size)
        patches.append(patch)

    # 2. Run model inference
    preds = model_pkg.predict(patches)
    latency_ms = (time.time() - t0) * 1000.0

    # 3. Draw annotations onto canvas
    canvas = frame.copy()
    free_count = 0
    full_count = 0
    correct_count = 0

    for idx, (coord, pred) in enumerate(zip(coords, preds)):
        gt = gt_labels[idx] if (gt_labels is not None and idx < len(gt_labels)) else None
        if pred == 1:
            full_count += 1
        else:
            free_count += 1

        if gt is not None and pred == gt:
            correct_count += 1

        draw_slot_polygon(
            canvas=canvas,
            coords=coord,
            pred_label=pred,
            gt_label=gt,
            alpha=0.28,
            thickness=2,
            draw_index=True,
            index=idx,
        )

    frame_acc = (correct_count / len(coords)) if gt_labels is not None else None

    stats = {
        "latency_ms": latency_ms,
        "free_count": free_count,
        "full_count": full_count,
        "frame_acc": frame_acc,
        "preds": preds,
    }
    return canvas, stats


def export_all_frames(test_images, coords, model_pkg, output_dir="results/visualizations"):
    """
    Exports all test images with visual annotations to disk.
    """
    os.makedirs(output_dir, exist_ok=True)
    model_name = getattr(model_pkg, "name", "Model")
    print(f"\nExporting {len(test_images)} annotated frames using '{model_name}' to '{output_dir}/'...")

    for idx, img_path in enumerate(test_images):
        frame_name = os.path.basename(img_path)
        frame = cv2.imread(img_path)
        if frame is None:
            continue

        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        gt_labels = None
        if os.path.exists(txt_path):
            with open(txt_path) as f:
                gt_labels = [int(line.strip()) for line in f if line.strip()]

        annotated, stats = process_frame(frame, coords, model_pkg, gt_labels)
        draw_hud(
            canvas=annotated,
            model_name=model_name,
            frame_name=frame_name,
            frame_idx=idx,
            total_frames=len(test_images),
            free_count=stats["free_count"],
            full_count=stats["full_count"],
            frame_acc=stats["frame_acc"],
            latency_ms=stats["latency_ms"],
        )

        out_path = os.path.join(output_dir, f"annotated_{frame_name}")
        cv2.imwrite(out_path, annotated)

    print(f"Export complete! All images saved to '{output_dir}'.")


def parse_key(k):
    """
    Parses key code from cv2.waitKey, properly resolving arrow keys,
    escape sequences, and character codes in Linux/XWayland.
    """
    if k == -1:
        return None

    # Handle Escape sequence for Arrow Keys: \x1b[C (right), \x1b[D (left), etc.
    if k == 27:
        k2 = cv2.waitKey(20)
        if k2 in (91, 79):  # '[' or 'O'
            k3 = cv2.waitKey(20)
            if k3 in (67, ord("C")):  # Right Arrow
                return "next"
            elif k3 in (68, ord("D")):  # Left Arrow
                return "prev"
            elif k3 in (65, ord("A")):  # Up Arrow
                return "prev"
            elif k3 in (66, ord("B")):  # Down Arrow
                return "next"
            return None
        elif k2 == -1:
            # Standalone ESC key pressed
            return "quit"
        return None

    # Direct X11 / Qt arrow keycodes
    # Left arrow: 65361 (X11), 16777234 (Qt), 81
    if k in (65361, 16777234, 81):
        return "prev"

    # Right arrow: 65363 (X11), 16777236 (Qt), 83
    if k in (65363, 16777236, 83):
        return "next"

    low = k & 0xFF
    char = chr(low).lower() if 32 <= low < 127 else ""

    # Navigation: D/N -> Next, A/P -> Prev
    if char in ("d", "n"):
        return "next"
    if char in ("a", "p"):
        return "prev"

    # Model cycling: M
    if char == "m":
        return "cycle_model"

    # Auto-play: Space
    if char == " ":
        return "toggle_auto"

    # Actions
    if char == "s":
        return "screenshot"
    if char == "e":
        return "export_all"
    if char == "q":
        return "quit"

    # Number keys 1-9 for direct model selection
    if "1" <= char <= "9":
        return f"model_{int(char) - 1}"

    return None


def main():
    parser = argparse.ArgumentParser(description="Master UI & Visual Testing for Parking Lot Analysis.")
    parser.add_argument("--test-dir", default="parking_template/test_images", help="Path to test images dir.")
    parser.add_argument("--coords", default="parking_template/parking_map_python.txt", help="Path to parking map.")
    parser.add_argument("--models-dir", default="models", help="Directory containing .joblib models.")
    parser.add_argument("--model", default=None, help="Name of model file to load by default.")
    parser.add_argument("--save-all", action="store_true", help="Batch export all test frames and exit.")
    parser.add_argument("--output-dir", default="results/visualizations", help="Output directory for exports.")
    args = parser.parse_args()

    # 1. Load coordinates
    if not os.path.exists(args.coords):
        print(f"ERROR: Coordinates file not found at '{args.coords}'.")
        sys.exit(1)
    coords = load_coordinates(args.coords)
    print(f"Loaded {len(coords)} parking slot coordinates from '{args.coords}'.")

    # 2. Discover test images
    test_images = sorted(glob.glob(os.path.join(args.test_dir, "*.jpg")))
    if not test_images:
        print(f"ERROR: No .jpg images found in '{args.test_dir}'.")
        sys.exit(1)
    print(f"Discovered {len(test_images)} test images in '{args.test_dir}'.")

    # 3. Load trained models
    models_dict = load_all_models(args.models_dir)
    model_keys = list(models_dict.keys())
    print(f"Loaded {len(model_keys)} models: {', '.join(model_keys)}")

    # Default model selection: prefer top-performing models
    selected_key = model_keys[0]
    if args.model and args.model in models_dict:
        selected_key = args.model
    elif "rf_lbp_n100.joblib" in models_dict:
        selected_key = "rf_lbp_n100.joblib"
    elif "edge_canny_th400.joblib" in models_dict:
        selected_key = "edge_canny_th400.joblib"
    elif "ensemble_best.joblib" in models_dict:
        selected_key = "ensemble_best.joblib"

    # Headless batch export mode
    if args.save_all:
        export_all_frames(test_images, coords, models_dict[selected_key], args.output_dir)
        return

    # Interactive GUI mode
    print("\n" + "=" * 70)
    print("STARTING INTERACTIVE MASTER UI")
    print("=" * 70)
    print("Controls:")
    print("  [Left/Right Arrow] or [A/D] or [P/N] : Browse test frames")
    print("  [M]                                  : Cycle through trained models")
    print("  [1] - [9]                            : Select model by number")
    print("  [Space]                              : Toggle Auto-Play slideshow")
    print("  [S]                                  : Save current frame screenshot")
    print("  [E]                                  : Export all 24 frames to disk")
    print("  [Q]                                  : Quit UI")
    print("=" * 70)

    window_name = "Parking Lot Analysis - Master UI"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1280, 800)

    current_frame_idx = 0
    current_model_idx = model_keys.index(selected_key)
    auto_play = False
    last_auto_time = time.time()

    # Preload frames in memory for smooth instantaneous navigation
    print("Caching test frames for instant switching...")
    cached_frames = []
    cached_gt = []
    for img_path in test_images:
        f = cv2.imread(img_path)
        cached_frames.append(f)
        txt_path = img_path.rsplit(".", 1)[0] + ".txt"
        gt = None
        if os.path.exists(txt_path):
            with open(txt_path) as fp:
                gt = [int(line.strip()) for line in fp if line.strip()]
        cached_gt.append(gt)

    need_redraw = True
    annotated = None
    stats = None

    while True:
        # Check if window was closed via WM (X button / killactive)
        if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
            break

        frame = cached_frames[current_frame_idx]
        frame_name = os.path.basename(test_images[current_frame_idx])
        gt_labels = cached_gt[current_frame_idx]

        current_model_key = model_keys[current_model_idx]
        active_model = models_dict[current_model_key]
        model_name = getattr(active_model, "name", current_model_key)

        if need_redraw or annotated is None:
            annotated, stats = process_frame(frame, coords, active_model, gt_labels)
            play_tag = " [AUTO-PLAY]" if auto_play else ""
            draw_hud(
                canvas=annotated,
                model_name=f"[{current_model_idx + 1}/{len(model_keys)}] {model_name}{play_tag}",
                frame_name=frame_name,
                frame_idx=current_frame_idx,
                total_frames=len(test_images),
                free_count=stats["free_count"],
                full_count=stats["full_count"],
                frame_acc=stats["frame_acc"],
                latency_ms=stats["latency_ms"],
            )
            cv2.imshow(window_name, annotated)
            need_redraw = False

        # Non-blocking waitKey to pump Qt/X11 events continuously
        k = cv2.waitKey(30)

        # Handle Auto-Play timer (advance frame every 1.5s)
        if auto_play and (time.time() - last_auto_time > 1.5):
            current_frame_idx = (current_frame_idx + 1) % len(test_images)
            last_auto_time = time.time()
            need_redraw = True

        action = parse_key(k)
        if action is None:
            continue

        if action == "quit":
            break
        elif action == "next":
            current_frame_idx = (current_frame_idx + 1) % len(test_images)
            need_redraw = True
        elif action == "prev":
            current_frame_idx = (current_frame_idx - 1) % len(test_images)
            need_redraw = True
        elif action == "cycle_model":
            current_model_idx = (current_model_idx + 1) % len(model_keys)
            need_redraw = True
        elif action == "toggle_auto":
            auto_play = not auto_play
            last_auto_time = time.time()
            need_redraw = True
        elif action.startswith("model_"):
            idx = int(action.split("_")[1])
            if idx < len(model_keys):
                current_model_idx = idx
                need_redraw = True
        elif action == "screenshot":
            os.makedirs(args.output_dir, exist_ok=True)
            shot_name = f"screenshot_{frame_name.rsplit('.', 1)[0]}_{current_model_key}.jpg"
            out_file = os.path.join(args.output_dir, shot_name)
            cv2.imwrite(out_file, annotated)
            print(f"Screenshot saved to '{out_file}'")
        elif action == "export_all":
            export_all_frames(test_images, coords, active_model, args.output_dir)
            need_redraw = True

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
