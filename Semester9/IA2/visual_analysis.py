#!/usr/bin/env python3
"""
visual_analysis.py - Global Master Visual Inspector & Analysis Tool.

Unified visual inspection tool for both:
- Classical Computer Vision models from DU01 (.joblib: Canny, Haar, HOG, LBP, RF, SVM, Ensemble)
- PyTorch Deep Learning models from DU02 (.pt / .pth: Linear, MLP, Deep MLP)

Can be executed globally from any directory:
  python3 visual_analysis.py --model DU02/models/mlp_medium_rgb.pt
  python3 visual_analysis.py --model DU01/models/rf_lbp_n100.joblib
  python3 visual_analysis.py  (auto-discovers all DU01 and DU02 models)
  python3 visual_analysis.py --save-all  (headless batch export of all 24 frames)

Interactive Controls:
  - [Left / Right Arrow] or [A / D] or [P / N] : Browse Frames
  - [M]                                        : Cycle through loaded models
  - [1] - [9]                                  : Jump directly to model 1-9
  - [Space]                                    : Toggle Auto-Play slideshow
  - [S]                                        : Save screenshot of current frame
  - [E]                                        : Batch-export all 24 frames
  - [Q] / [ESC]                                : Quit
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

# Ensure root, DU01, and DU02 directories are in sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
for path_cand in [
    SCRIPT_DIR,
    os.path.join(SCRIPT_DIR, "DU01"),
    os.path.join(SCRIPT_DIR, "DU02"),
]:
    if path_cand not in sys.path:
        sys.path.insert(0, path_cand)

# Import dataset warping and overlay functions
try:
    from DU02.src.dataset import load_coordinates, extract_rectangle, resolve_path
    from DU02.src.overlay import draw_slot_polygon, draw_hud
    from DU02.src.models import PyTorchPackage
except ImportError:
    try:
        from src.dataset import load_coordinates, extract_rectangle, resolve_path
        from src.overlay import draw_slot_polygon, draw_hud
        from src.models import PyTorchPackage
    except ImportError:
        # Fallback to DU01 dataset/overlay
        from DU01.src.dataset import load_coordinates, extract_rectangle
        from DU01.src.overlay import draw_slot_polygon, draw_hud
        from DU02.src.models import PyTorchPackage


# Register DU01 ModelPackage and EnsemblePackage into __main__ for joblib unpickling
try:
    import DU01.train as du01_train
    import __main__
    if not hasattr(__main__, "ModelPackage") and hasattr(du01_train, "ModelPackage"):
        __main__.ModelPackage = du01_train.ModelPackage
    if not hasattr(__main__, "EnsemblePackage") and hasattr(du01_train, "EnsemblePackage"):
        __main__.EnsemblePackage = du01_train.EnsemblePackage
except Exception:
    pass


def find_existing_file(candidates):
    """Returns the first candidate path that exists on disk."""
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def resolve_coords_file(specified_path=None):
    """Finds parking coordinates file across project folders."""
    candidates = [
        specified_path,
        os.path.join(SCRIPT_DIR, "parking_template", "parking_map_python.txt"),
        os.path.join(SCRIPT_DIR, "DU01", "parking_template", "parking_map_python.txt"),
        os.path.join(SCRIPT_DIR, "DU02", "parking_template", "parking_map_python.txt"),
        "parking_template/parking_map_python.txt",
        "DU01/parking_template/parking_map_python.txt",
        "DU02/parking_template/parking_map_python.txt",
        "../DU01/parking_template/parking_map_python.txt",
    ]
    found = find_existing_file(candidates)
    if not found:
        raise FileNotFoundError(
            f"Could not locate 'parking_map_python.txt'. Searched: {candidates}"
        )
    return found


def resolve_test_dir(specified_path=None):
    """Finds test images directory across project folders."""
    candidates = [
        specified_path,
        os.path.join(SCRIPT_DIR, "parking_template", "test_images"),
        os.path.join(SCRIPT_DIR, "DU01", "parking_template", "test_images"),
        os.path.join(SCRIPT_DIR, "DU02", "parking_template", "test_images"),
        "parking_template/test_images",
        "DU01/parking_template/test_images",
        "DU02/parking_template/test_images",
        "../DU01/parking_template/test_images",
    ]
    found = find_existing_file(candidates)
    if not found:
        raise FileNotFoundError(
            f"Could not locate 'test_images' directory. Searched: {candidates}"
        )
    return found


def load_single_model(model_path):
    """
    Loads any model file:
    - .pt / .pth -> PyTorchPackage
    - .joblib   -> Classical ModelPackage / EnsemblePackage
    """
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model file not found: {model_path}")

    ext = os.path.splitext(model_path)[1].lower()

    if ext in (".pt", ".pth"):
        pkg = PyTorchPackage.load(model_path)
        return pkg
    elif ext == ".joblib":
        # Ensure __main__ has classes registered
        try:
            import DU01.train as du01_train
            import __main__
            __main__.ModelPackage = du01_train.ModelPackage
            __main__.EnsemblePackage = du01_train.EnsemblePackage
        except Exception:
            pass
        pkg = joblib.load(model_path)
        return pkg
    else:
        raise ValueError(f"Unsupported model extension '{ext}' for file '{model_path}'. Expected .pt or .joblib")


def discover_all_models(models_dir=None, single_model_path=None):
    """
    Discovers all available models from DU02/models and DU01/models.
    If a single model path is provided, it is prioritized first.
    """
    models_dict = {}

    # If user gave a specific single model file
    if single_model_path:
        filename = os.path.basename(single_model_path)
        try:
            pkg = load_single_model(single_model_path)
            models_dict[filename] = pkg
            print(f"Loaded primary model: '{filename}' ({getattr(pkg, 'name', 'Model')})")
        except Exception as e:
            print(f"ERROR loading specified model '{single_model_path}': {e}")
            sys.exit(1)

    # Directories to scan
    search_dirs = []
    if models_dir:
        search_dirs.append(models_dir)
    else:
        search_dirs.extend([
            os.path.join(SCRIPT_DIR, "DU02", "models"),
            os.path.join(SCRIPT_DIR, "DU01", "models"),
            "DU02/models",
            "DU01/models",
            "models",
        ])

    for s_dir in search_dirs:
        if not os.path.isdir(s_dir):
            continue

        # Look for .pt and .joblib files
        files = sorted(glob.glob(os.path.join(s_dir, "*.pt")) + glob.glob(os.path.join(s_dir, "*.joblib")))
        for f in files:
            fname = os.path.basename(f)
            if fname in models_dict:
                continue
            try:
                pkg = load_single_model(f)
                models_dict[fname] = pkg
            except Exception as e:
                # Silently skip incompatible files
                continue

    if not models_dict:
        print("ERROR: No valid models (.pt or .joblib) found! Please run train.py first.")
        sys.exit(1)

    return models_dict


def process_frame(frame, coords, model_pkg, gt_labels=None, target_size=(80, 80)):
    """
    Slices slots from frame, runs model prediction, and draws annotations.
    Returns:
        annotated_frame: np.ndarray BGR image with overlays
        stats: dict with latency, counts, and frame accuracy
    """
    t0 = time.time()

    # 1. Slice all 56 slots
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
    Batch-exports all test images with visual overlays to disk.
    """
    os.makedirs(output_dir, exist_ok=True)
    raw_name = getattr(model_pkg, "name", "Model")
    model_tag = getattr(model_pkg, "model_type", "").upper()
    display_name = f"[{model_tag}] {raw_name}" if model_tag else raw_name

    print(f"\nBatch-exporting {len(test_images)} annotated frames using '{display_name}' to '{output_dir}/'...")
    t_start = time.time()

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
            model_name=display_name,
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

    print(f"Export complete in {time.time() - t_start:.2f}s! All images saved to '{output_dir}'.")


def parse_key(k):
    """
    Parses key code from cv2.waitKey for Linux, X11, Wayland, and Qt backends.
    """
    if k == -1:
        return None

    # Handle Escape sequence for Arrow Keys: \x1b[C (right), \x1b[D (left)
    if k == 27:
        k2 = cv2.waitKey(20)
        if k2 in (91, 79):  # '[' or 'O'
            k3 = cv2.waitKey(20)
            if k3 in (67, ord("C")):
                return "next"
            elif k3 in (68, ord("D")):
                return "prev"
            elif k3 in (65, ord("A")):
                return "prev"
            elif k3 in (66, ord("B")):
                return "next"
            return None
        elif k2 == -1:
            return "quit"
        return None

    # Direct X11 / Qt arrow keycodes
    if k in (65361, 16777234, 81):  # Left Arrow
        return "prev"
    if k in (65363, 16777236, 83):  # Right Arrow
        return "next"

    low = k & 0xFF
    char = chr(low).lower() if 32 <= low < 127 else ""

    if char in ("d", "n"):
        return "next"
    if char in ("a", "p"):
        return "prev"
    if char == "m":
        return "cycle_model"
    if char == " ":
        return "toggle_auto"
    if char == "s":
        return "screenshot"
    if char == "e":
        return "export_all"
    if char == "q":
        return "quit"

    if "1" <= char <= "9":
        return f"model_{int(char) - 1}"

    return None


def main():
    parser = argparse.ArgumentParser(
        description="Global Visual Inspector & Analysis Tool (PyTorch & Classical CV).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 visual_analysis.py --model DU02/models/mlp_medium_rgb.pt
  python3 visual_analysis.py --model DU01/models/rf_lbp_n100.joblib
  python3 visual_analysis.py
  python3 visual_analysis.py --save-all --output-dir results/visualizations
        """,
    )
    parser.add_argument("--model", default=None, help="Path to single model file (.pt or .joblib).")
    parser.add_argument("--models-dir", default=None, help="Directory to scan for models.")
    parser.add_argument("--test-dir", default=None, help="Path to test images dir.")
    parser.add_argument("--coords", default=None, help="Path to parking map coordinates txt.")
    parser.add_argument("--save-all", action="store_true", help="Batch export all test frames and exit.")
    parser.add_argument("--output-dir", default="results/visualizations", help="Output directory for exports.")
    args = parser.parse_args()

    # 1. Resolve coordinates & test images
    coords_path = resolve_coords_file(args.coords)
    coords = load_coordinates(coords_path)
    print(f"Loaded {len(coords)} slot coordinates from '{coords_path}'.")

    test_dir = resolve_test_dir(args.test_dir)
    test_images = sorted(glob.glob(os.path.join(test_dir, "*.jpg")))
    if not test_images:
        print(f"ERROR: No .jpg images found in '{test_dir}'.")
        sys.exit(1)
    print(f"Discovered {len(test_images)} test surveillance frames in '{test_dir}'.")

    # 2. Discover and load models
    models_dict = discover_all_models(models_dir=args.models_dir, single_model_path=args.model)
    model_keys = list(models_dict.keys())
    print(f"\nAvailable Models ({len(model_keys)}):")
    for idx, k in enumerate(model_keys, 1):
        m_type = getattr(models_dict[k], "model_type", "unknown").upper()
        m_name = getattr(models_dict[k], "name", k)
        print(f"  [{idx}] {k:26s} | Type: {m_type:8s} | {m_name}")

    selected_key = model_keys[0]

    # 3. Headless batch-export mode
    if args.save_all:
        export_all_frames(test_images, coords, models_dict[selected_key], args.output_dir)
        return

    # 4. Interactive GUI mode
    print("\n" + "=" * 70)
    print("STARTING INTERACTIVE VISUAL INSPECTOR")
    print("=" * 70)
    print("Controls:")
    print("  [Left/Right Arrow] or [A/D] or [P/N] : Browse test frames")
    print("  [M]                                  : Cycle through models (PyTorch & Classical)")
    print("  [1] - [9]                            : Select model by number")
    print("  [Space]                              : Toggle Auto-Play slideshow")
    print("  [S]                                  : Save screenshot of current frame")
    print("  [E]                                  : Export all 24 frames to disk")
    print("  [Q] / [ESC]                          : Quit UI")
    print("=" * 70)

    window_name = "Parking Lot Analysis - Global Master Visual Inspector"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1280, 800)

    current_frame_idx = 0
    current_model_idx = 0
    auto_play = False
    last_auto_time = time.time()

    # Cache frames in memory for instantaneous navigation
    print("Caching test frames in memory for smooth real-time switching...")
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

    while True:
        if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
            break

        frame = cached_frames[current_frame_idx]
        frame_name = os.path.basename(test_images[current_frame_idx])
        gt_labels = cached_gt[current_frame_idx]

        current_model_key = model_keys[current_model_idx]
        active_model = models_dict[current_model_key]
        raw_name = getattr(active_model, "name", current_model_key)
        m_type = getattr(active_model, "model_type", "").upper()
        type_badge = f"[{m_type}] " if m_type else ""

        if need_redraw or annotated is None:
            annotated, stats = process_frame(frame, coords, active_model, gt_labels)
            play_tag = " [AUTO-PLAY]" if auto_play else ""
            hud_model_name = f"[{current_model_idx + 1}/{len(model_keys)}] {type_badge}{raw_name}{play_tag}"

            draw_hud(
                canvas=annotated,
                model_name=hud_model_name,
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

        k = cv2.waitKey(30)

        # Auto-play slideshow timer (1.5 seconds)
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
