#!/usr/bin/env python3
"""
train.py - Training pipeline with hyperparameter sweeps and model serialization.

Iterates over hyperparameters for:
- Random Forest (varying n_estimators: 25, 50, 100, 200, 300)
- Support Vector Machines (LinearSVC / SVC with varying C and kernels)
- Edge detection threshold tuning
- Multi-feature Ensemble

Exports every trained model variant into `models/*.joblib`.
Generates results/leaderboard.csv and results/leaderboard.md.
"""

import os
import sys
import time
import csv
import joblib
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import LinearSVC, SVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.dataset import load_train_data
from src.features import EdgeExtractor, HaarExtractor, HOGExtractor, LBPExtractor


class ModelPackage:
    """Wrapper that holds a trained model, feature extractor, and optional scaler."""

    def __init__(self, name, model_type, model, extractor, scaler=None, params=None):
        self.name = name
        self.model_type = model_type  # 'edge', 'haar', 'hog', 'lbp', 'ensemble'
        self.model = model
        self.extractor = extractor
        self.scaler = scaler
        self.params = params or {}

    def extract(self, images):
        if self.model_type == "edge":
            return images  # Edge extractor processes raw images directly
        features = self.extractor.transform(images)
        if self.scaler is not None:
            features = self.scaler.transform(features)
        return features

    def predict(self, images):
        if self.model_type == "edge":
            return self.extractor.predict(images)
        X = self.extract(images)
        return self.model.predict(X)

    def predict_proba(self, images):
        if self.model_type == "edge":
            return self.extractor.predict_proba(images)
        X = self.extract(images)
        if hasattr(self.model, "predict_proba"):
            return self.model.predict_proba(X)
        elif hasattr(self.model, "decision_function"):
            df = self.model.decision_function(X)
            probs_1 = 1.0 / (1.0 + np.exp(-df))
            return np.stack([1.0 - probs_1, probs_1], axis=1)
        else:
            preds = self.model.predict(X)
            return np.stack([1.0 - preds, preds], axis=1)


class EnsemblePackage:
    """Soft voting ensemble combining probabilities of multiple ModelPackage instances."""

    def __init__(self, name, models, weights=None):
        self.name = name
        self.model_type = "ensemble"
        self.models = models
        self.weights = weights if weights is not None else [1.0] * len(models)
        self.weights = np.array(self.weights, dtype=np.float32) / np.sum(self.weights)
        self.params = {"n_models": len(models)}

    def predict_proba(self, images):
        weighted_probs = np.zeros((len(images), 2), dtype=np.float32)
        for m, w in zip(self.models, self.weights):
            probs = m.predict_proba(images)
            weighted_probs += w * probs
        return weighted_probs

    def predict(self, images):
        probs = self.predict_proba(images)
        return np.argmax(probs, axis=1)


def evaluate_predictions(y_true, y_pred):
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
    }


def main():
    print("=" * 70)
    print("Parking Lot Analysis - Training & Hyperparameter Sweeps")
    print("=" * 70)

    os.makedirs("models", exist_ok=True)
    os.makedirs("results", exist_ok=True)

    # 1. Load training data
    print("\n[1/5] Loading training patches from 'train_images/'...")
    t0 = time.time()
    images, labels, _ = load_train_data("train_images", target_size=(80, 80))
    print(f"Loaded {len(images)} images in {time.time() - t0:.2f}s "
          f"(Free: {np.sum(labels == 0)}, Full: {np.sum(labels == 1)})")

    # Split into train (80%) and validation (20%)
    train_idx, val_idx = train_test_split(
        np.arange(len(images)),
        test_size=0.20,
        random_state=42,
        stratify=labels,
    )

    X_train_imgs = [images[i] for i in train_idx]
    y_train = labels[train_idx]
    X_val_imgs = [images[i] for i in val_idx]
    y_val = labels[val_idx]

    print(f"Split: {len(X_train_imgs)} train samples, {len(X_val_imgs)} validation samples.")

    leaderboard = []
    saved_packages = {}

    # =========================================================================
    # 2. Classical Edge Detection (Canny thresholding baseline)
    # =========================================================================
    print("\n[2/5] Evaluating Classical Edge Detection Baseline (Canny)...")
    edge_thresholds = [300, 400, 500, 600, 700]
    best_edge_thresh = 500
    best_edge_f1 = -1

    for th in edge_thresholds:
        edge_ext = EdgeExtractor(low_thresh=80, high_thresh=140, decision_thresh=th)
        t_start = time.time()
        preds = edge_ext.predict(X_val_imgs)
        eval_time = time.time() - t_start

        metrics = evaluate_predictions(y_val, preds)
        name = f"Canny Edge (thresh={th})"
        model_filename = f"edge_canny_th{th}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="edge",
            model=edge_ext,
            extractor=edge_ext,
            params={"decision_thresh": th, "low_thresh": 80, "high_thresh": 140},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        if metrics["f1"] > best_edge_f1:
            best_edge_f1 = metrics["f1"]
            best_edge_thresh = th
            saved_packages["edge_best"] = pkg

        leaderboard.append({
            "model_file": model_filename,
            "feature": "Canny Edge",
            "classifier": "Thresholding",
            "parameters": f"threshold={th}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": 0.0,
        })
        print(f"  - Thresh={th:3d} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f}")

    # =========================================================================
    # 3. Haar-like Features + Random Forest (Sweep n_estimators)
    # =========================================================================
    print("\n[3/5] Extracting Haar-like features and running Random Forest sweep...")
    t_haar_fit = time.time()
    haar_ext = HaarExtractor(target_size=(16, 16), feature_types=("type-2-x", "type-2-y"), n_features=150)
    haar_ext.fit(X_train_imgs, y_train, max_samples_for_selection=500)
    print(f"  Selected top {haar_ext.n_features} Haar features in {time.time() - t_haar_fit:.2f}s.")

    t_feat = time.time()
    X_haar_train = haar_ext.transform(X_train_imgs)
    X_haar_val = haar_ext.transform(X_val_imgs)
    print(f"  Extracted Haar features shape: {X_haar_train.shape} in {time.time() - t_feat:.2f}s.")

    tree_counts = [25, 50, 100, 200, 300]
    best_haar_f1 = -1

    for n_trees in tree_counts:
        t_tr = time.time()
        rf = RandomForestClassifier(n_estimators=n_trees, max_depth=None, random_state=42, n_jobs=-1)
        rf.fit(X_haar_train, y_train)
        train_time = time.time() - t_tr

        preds = rf.predict(X_haar_val)
        metrics = evaluate_predictions(y_val, preds)

        name = f"Haar + Random Forest ({n_trees} trees)"
        model_filename = f"rf_haar_n{n_trees}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="haar",
            model=rf,
            extractor=haar_ext,
            params={"n_estimators": n_trees},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        if metrics["f1"] > best_haar_f1:
            best_haar_f1 = metrics["f1"]
            saved_packages["haar_best"] = pkg

        leaderboard.append({
            "model_file": model_filename,
            "feature": "Haar (150 feats)",
            "classifier": "Random Forest",
            "parameters": f"n_estimators={n_trees}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": round(train_time, 3),
        })
        print(f"  - RF n_trees={n_trees:3d} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f} (Train: {train_time:.2f}s)")

    # =========================================================================
    # 4. HOG Features + SVM & Random Forest Sweeps
    # =========================================================================
    print("\n[4/5] Extracting HOG features and running SVM / RF sweeps...")
    hog_ext = HOGExtractor(target_size=(64, 64), orientations=9, pixels_per_cell=(8, 8), cells_per_block=(2, 2))
    t_feat = time.time()
    X_hog_train = hog_ext.transform(X_train_imgs)
    X_hog_val = hog_ext.transform(X_val_imgs)
    print(f"  Extracted HOG features shape: {X_hog_train.shape} in {time.time() - t_feat:.2f}s.")

    scaler_hog = StandardScaler()
    X_hog_train_scaled = scaler_hog.fit_transform(X_hog_train)
    X_hog_val_scaled = scaler_hog.transform(X_hog_val)

    best_hog_f1 = -1

    # LinearSVC sweep over C
    c_values = [0.01, 0.1, 1.0, 10.0]
    for c_val in c_values:
        t_tr = time.time()
        base_svm = LinearSVC(C=c_val, random_state=42, max_iter=2000)
        svm_calibrated = CalibratedClassifierCV(base_svm, cv=3)
        svm_calibrated.fit(X_hog_train_scaled, y_train)
        train_time = time.time() - t_tr

        preds = svm_calibrated.predict(X_hog_val_scaled)
        metrics = evaluate_predictions(y_val, preds)

        name = f"HOG + LinearSVM (C={c_val})"
        model_filename = f"svm_hog_c{c_val}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="hog",
            model=svm_calibrated,
            extractor=hog_ext,
            scaler=scaler_hog,
            params={"C": c_val, "classifier": "LinearSVC"},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        if metrics["f1"] > best_hog_f1:
            best_hog_f1 = metrics["f1"]
            saved_packages["hog_best"] = pkg

        leaderboard.append({
            "model_file": model_filename,
            "feature": "HOG (8x8 cells)",
            "classifier": "Linear SVM",
            "parameters": f"C={c_val}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": round(train_time, 3),
        })
        print(f"  - Linear SVM C={c_val:5.2f} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f} (Train: {train_time:.2f}s)")

    # HOG + Random Forest
    for n_trees in [50, 100]:
        t_tr = time.time()
        rf_hog = RandomForestClassifier(n_estimators=n_trees, random_state=42, n_jobs=-1)
        rf_hog.fit(X_hog_train, y_train)
        train_time = time.time() - t_tr

        preds = rf_hog.predict(X_hog_val)
        metrics = evaluate_predictions(y_val, preds)

        name = f"HOG + Random Forest ({n_trees} trees)"
        model_filename = f"rf_hog_n{n_trees}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="hog",
            model=rf_hog,
            extractor=hog_ext,
            params={"n_estimators": n_trees},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        leaderboard.append({
            "model_file": model_filename,
            "feature": "HOG (8x8 cells)",
            "classifier": "Random Forest",
            "parameters": f"n_estimators={n_trees}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": round(train_time, 3),
        })
        print(f"  - HOG RF n_trees={n_trees:3d} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f} (Train: {train_time:.2f}s)")

    # =========================================================================
    # 5. LBP Features + SVM & Random Forest Sweeps
    # =========================================================================
    print("\n[5/5] Extracting Spatial LBP features and running SVM / RF sweeps...")
    lbp_ext = LBPExtractor(target_size=(64, 64), P=8, R=1, grid_shape=(4, 4), method="uniform")
    t_feat = time.time()
    X_lbp_train = lbp_ext.transform(X_train_imgs)
    X_lbp_val = lbp_ext.transform(X_val_imgs)
    print(f"  Extracted Spatial LBP features shape: {X_lbp_train.shape} in {time.time() - t_feat:.2f}s.")

    scaler_lbp = StandardScaler()
    X_lbp_train_scaled = scaler_lbp.fit_transform(X_lbp_train)
    X_lbp_val_scaled = scaler_lbp.transform(X_lbp_val)

    best_lbp_f1 = -1

    # RBF SVM sweep
    for c_val in [0.1, 1.0, 10.0]:
        t_tr = time.time()
        svm_lbp = SVC(C=c_val, kernel="rbf", probability=True, random_state=42)
        svm_lbp.fit(X_lbp_train_scaled, y_train)
        train_time = time.time() - t_tr

        preds = svm_lbp.predict(X_lbp_val_scaled)
        metrics = evaluate_predictions(y_val, preds)

        name = f"LBP + RBF SVM (C={c_val})"
        model_filename = f"svm_lbp_c{c_val}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="lbp",
            model=svm_lbp,
            extractor=lbp_ext,
            scaler=scaler_lbp,
            params={"C": c_val, "kernel": "rbf"},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        if metrics["f1"] > best_lbp_f1:
            best_lbp_f1 = metrics["f1"]
            saved_packages["lbp_best"] = pkg

        leaderboard.append({
            "model_file": model_filename,
            "feature": "Spatial LBP (4x4)",
            "classifier": "RBF SVM",
            "parameters": f"C={c_val}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": round(train_time, 3),
        })
        print(f"  - LBP RBF SVM C={c_val:5.2f} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f} (Train: {train_time:.2f}s)")

    # LBP + Random Forest
    for n_trees in [50, 100]:
        t_tr = time.time()
        rf_lbp = RandomForestClassifier(n_estimators=n_trees, random_state=42, n_jobs=-1)
        rf_lbp.fit(X_lbp_train, y_train)
        train_time = time.time() - t_tr

        preds = rf_lbp.predict(X_lbp_val)
        metrics = evaluate_predictions(y_val, preds)

        name = f"LBP + Random Forest ({n_trees} trees)"
        model_filename = f"rf_lbp_n{n_trees}.joblib"

        pkg = ModelPackage(
            name=name,
            model_type="lbp",
            model=rf_lbp,
            extractor=lbp_ext,
            params={"n_estimators": n_trees},
        )
        joblib.dump(pkg, os.path.join("models", model_filename))

        leaderboard.append({
            "model_file": model_filename,
            "feature": "Spatial LBP (4x4)",
            "classifier": "Random Forest",
            "parameters": f"n_estimators={n_trees}",
            "val_accuracy": metrics["accuracy"],
            "val_precision": metrics["precision"],
            "val_recall": metrics["recall"],
            "val_f1": metrics["f1"],
            "train_time_sec": round(train_time, 3),
        })
        print(f"  - LBP RF n_trees={n_trees:3d} -> Val Acc: {metrics['accuracy']:.4f}, F1: {metrics['f1']:.4f} (Train: {train_time:.2f}s)")

    # =========================================================================
    # 6. Ensemble Model (Soft voting of best Haar, HOG, LBP)
    # =========================================================================
    print("\nCreating Multi-Feature Ensemble (Haar RF + HOG SVM + LBP SVM)...")
    ensemble_models = [
        saved_packages["haar_best"],
        saved_packages["hog_best"],
        saved_packages["lbp_best"],
    ]
    ensemble_pkg = EnsemblePackage(
        name="Ensemble (Haar RF + HOG SVM + LBP SVM)",
        models=ensemble_models,
        weights=[0.3, 0.45, 0.25],
    )
    joblib.dump(ensemble_pkg, os.path.join("models", "ensemble_best.joblib"))

    ens_preds = ensemble_pkg.predict(X_val_imgs)
    ens_metrics = evaluate_predictions(y_val, ens_preds)

    leaderboard.append({
        "model_file": "ensemble_best.joblib",
        "feature": "Haar + HOG + LBP",
        "classifier": "Soft Voting Ensemble",
        "parameters": "weights=[0.3, 0.45, 0.25]",
        "val_accuracy": ens_metrics["accuracy"],
        "val_precision": ens_metrics["precision"],
        "val_recall": ens_metrics["recall"],
        "val_f1": ens_metrics["f1"],
        "train_time_sec": 0.0,
    })
    print(f"  - Ensemble -> Val Acc: {ens_metrics['accuracy']:.4f}, F1: {ens_metrics['f1']:.4f}")

    # =========================================================================
    # 7. Save Leaderboard
    # =========================================================================
    leaderboard = sorted(leaderboard, key=lambda x: x["val_f1"], reverse=True)

    csv_path = os.path.join("results", "leaderboard.csv")
    md_path = os.path.join("results", "leaderboard.md")

    fieldnames = [
        "model_file", "feature", "classifier", "parameters",
        "val_accuracy", "val_precision", "val_recall", "val_f1", "train_time_sec"
    ]

    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(leaderboard)

    # Format Markdown Table
    headers = ["Model File", "Feature", "Classifier", "Parameters", "Val Acc", "Val Prec", "Val Rec", "Val F1", "Train Time (s)"]
    col_widths = [max(len(h), max(len(str(r.get(k, ""))) for r in leaderboard)) for h, k in zip(headers, fieldnames)]

    def make_row(items):
        return "| " + " | ".join(str(item).ljust(w) for item, w in zip(items, col_widths)) + " |"

    md_lines = [
        "# Training Validation Leaderboard\n",
        make_row(headers),
        "| " + " | ".join("-" * w for w in col_widths) + " |",
    ]
    for r in leaderboard:
        row_vals = [
            r["model_file"],
            r["feature"],
            r["classifier"],
            r["parameters"],
            f"{r['val_accuracy']:.4f}",
            f"{r['val_precision']:.4f}",
            f"{r['val_recall']:.4f}",
            f"{r['val_f1']:.4f}",
            f"{r['train_time_sec']:.3f}",
        ]
        md_lines.append(make_row(row_vals))

    with open(md_path, "w") as f:
        f.write("\n".join(md_lines) + "\n")

    print("\n" + "=" * 70)
    print("TRAINING COMPLETE! Top 10 Models on Validation Set:")
    print("=" * 70)
    print(f"{'Model File':24s} | {'Feature':16s} | {'Classifier':18s} | {'Val Acc':7s} | {'Val F1':7s}")
    print("-" * 82)
    for r in leaderboard[:10]:
        print(f"{r['model_file']:24s} | {r['feature']:16s} | {r['classifier']:18s} | {r['val_accuracy']*100:6.2f}% | {r['val_f1']*100:6.2f}%")

    print(f"\nAll models saved in 'models/' ({len(leaderboard)} total model files exported).")
    print(f"Leaderboard saved to '{csv_path}' and '{md_path}'.")


if __name__ == "__main__":
    main()
