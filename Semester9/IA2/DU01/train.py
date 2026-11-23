#!/usr/bin/env python3
"""
DU01/train.py - Trénovací pipeline klasického počítačového vidění (Canny, Haar, HOG, Spatial LBP, Ensemble).

Použití:
  python DU01/train.py
  python DU01/train.py --only lbp
  python DU01/train.py --only hog --train-dir data/train_images
"""

import argparse
import os
import sys
import time
import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC, SVC

DU01_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DU01_DIR)
for p in (PROJECT_ROOT, DU01_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from common.dataset import load_train_data
from common.features import EdgeExtractor, HaarExtractor, HOGExtractor, LBPExtractor
from common.metrics import log_experiment, write_leaderboard


class ModelPackage:
    """Obalová třída držící natrénovaný klasický model, extraktor příznaků a volitelný scaler."""

    def __init__(self, name, model_type, model, extractor, scaler=None, params=None):
        self.name = name
        self.model_type = model_type
        self.model = model
        self.extractor = extractor
        self.scaler = scaler
        self.params = params or {}

    def extract(self, images):
        if self.model_type == "edge":
            return images
        features = self.extractor.transform(images)
        if self.scaler is not None:
            features = self.scaler.transform(features)
        return features

    def predict(self, images):
        if self.model_type == "edge":
            return self.extractor.predict(images)
        return self.model.predict(self.extract(images))

    def predict_proba(self, images):
        if self.model_type == "edge":
            return self.extractor.predict_proba(images)
        X = self.extract(images)
        if hasattr(self.model, "predict_proba"):
            return self.model.predict_proba(X)
        if hasattr(self.model, "decision_function"):
            df = self.model.decision_function(X)
            probs_1 = 1.0 / (1.0 + np.exp(-df))
            return np.stack([1.0 - probs_1, probs_1], axis=1)
        preds = self.model.predict(X)
        return np.stack([1.0 - preds, preds], axis=1)


class EnsemblePackage:
    """Měkké hlasování (soft voting) kombinující pravděpodobnosti více instancí ModelPackage."""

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
            weighted_probs += w * m.predict_proba(images)
        return weighted_probs

    def predict(self, images):
        return np.argmax(self.predict_proba(images), axis=1)


def evaluate_predictions(y_true, y_pred):
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
    }


def main():
    parser = argparse.ArgumentParser(description="DU01 - Klasická trénovací pipeline počítačového vidění.")
    parser.add_argument("--train-dir", default=None, help="Cesta k train_images (jinak automaticky).")
    parser.add_argument("--models-dir", default=os.path.join(DU01_DIR, "models"), help="Výstupní složka modelů.")
    parser.add_argument("--results-dir", default=os.path.join(DU01_DIR, "results"), help="Výstupní složka výsledků.")
    parser.add_argument(
        "--only",
        choices=["all", "edge", "haar", "hog", "lbp"],
        default="all",
        help="Natrénovat pouze vybranou rodinu příznaků.",
    )
    args = parser.parse_args()

    os.makedirs(args.models_dir, exist_ok=True)
    os.makedirs(args.results_dir, exist_ok=True)

    print("=" * 70)
    print("DU01 - Classical Parking Lot Training Pipeline")
    print("=" * 70)

    t0 = time.time()
    images, labels, _ = load_train_data(args.train_dir, target_size=(80, 80))
    print(f"Loaded {len(images)} patches in {time.time() - t0:.2f}s (Free={np.sum(labels==0)}, Full={np.sum(labels==1)})")

    # Stratifikované rozdělení na trénovací (80 %) a validační (20 %) část
    train_idx, val_idx = train_test_split(np.arange(len(images)), test_size=0.20, random_state=42, stratify=labels)
    X_train_imgs = [images[i] for i in train_idx]
    y_train = labels[train_idx]
    X_val_imgs = [images[i] for i in val_idx]
    y_val = labels[val_idx]

    leaderboard = []
    saved_packages = {}

    def record_model(model_filename, feature_label, classifier_label, params_str, pkg, metrics, train_time):
        joblib.dump(pkg, os.path.join(args.models_dir, model_filename))
        leaderboard.append({
            "model_file": model_filename,
            "feature": feature_label,
            "classifier": classifier_label,
            "parameters": params_str,
            "val_accuracy": round(metrics["accuracy"], 4),
            "val_precision": round(metrics["precision"], 4),
            "val_recall": round(metrics["recall"], 4),
            "val_f1": round(metrics["f1"], 4),
            "train_time_sec": round(train_time, 3),
        })
        log_experiment({
            "du": "DU01",
            "model_file": model_filename,
            "arch": f"{feature_label}+{classifier_label}",
            "tag": params_str,
            "val_acc": round(metrics["accuracy"], 4),
            "val_f1": round(metrics["f1"], 4),
        })

    # 1. Canny detekce hran (ladění prahu počtu hranových pixelů)
    if args.only in ("all", "edge"):
        print("\n[Canny Edge] Sweeping thresholds...")
        for th in [300, 400, 500, 600, 700]:
            edge_ext = EdgeExtractor(low_thresh=80, high_thresh=140, decision_thresh=th)
            preds = edge_ext.predict(X_val_imgs)
            metrics = evaluate_predictions(y_val, preds)
            pkg = ModelPackage(
                name=f"Canny Edge (thresh={th})",
                model_type="edge",
                model=edge_ext,
                extractor=edge_ext,
                params={"decision_thresh": th},
            )
            record_model(f"edge_canny_th{th}.joblib", "Canny Edge", "Thresholding", f"threshold={th}", pkg, metrics, 0.0)
            print(f"  thresh={th:3d} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

    # 2. Haar-like příznaky + Random Forest
    if args.only in ("all", "haar"):
        print("\n[Haar] Extracting integral image features...")
        haar_ext = HaarExtractor(target_size=(16, 16), feature_types=("type-2-x", "type-2-y"), n_features=150)
        haar_ext.fit(X_train_imgs, y_train, max_samples_for_selection=500)
        X_haar_train = haar_ext.transform(X_train_imgs)
        X_haar_val = haar_ext.transform(X_val_imgs)

        best_f1 = -1.0
        for n_trees in [25, 50, 100, 200, 300]:
            t_tr = time.time()
            rf = RandomForestClassifier(n_estimators=n_trees, random_state=42, n_jobs=-1)
            rf.fit(X_haar_train, y_train)
            train_time = time.time() - t_tr
            metrics = evaluate_predictions(y_val, rf.predict(X_haar_val))
            pkg = ModelPackage(f"Haar + RF ({n_trees} trees)", "haar", rf, haar_ext, params={"n_estimators": n_trees})
            record_model(f"rf_haar_n{n_trees}.joblib", "Haar (150)", "Random Forest", f"n_estimators={n_trees}", pkg, metrics, train_time)
            if metrics["f1"] > best_f1:
                best_f1 = metrics["f1"]
                saved_packages["haar_best"] = pkg
            print(f"  RF n={n_trees:3d} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

    # 3. HOG příznaky + Lineární SVM (s kalibrací pravděpodobností) a Random Forest
    if args.only in ("all", "hog"):
        print("\n[HOG] Extracting orientation histograms...")
        hog_ext = HOGExtractor(target_size=(64, 64), orientations=9, pixels_per_cell=(8, 8), cells_per_block=(2, 2))
        X_hog_train = hog_ext.transform(X_train_imgs)
        X_hog_val = hog_ext.transform(X_val_imgs)
        scaler_hog = StandardScaler()
        X_hog_train_s = scaler_hog.fit_transform(X_hog_train)
        X_hog_val_s = scaler_hog.transform(X_hog_val)

        best_f1 = -1.0
        for c_val in [0.01, 0.1, 1.0, 10.0]:
            t_tr = time.time()
            svm_cal = CalibratedClassifierCV(LinearSVC(C=c_val, random_state=42, max_iter=2000), cv=3)
            svm_cal.fit(X_hog_train_s, y_train)
            train_time = time.time() - t_tr
            metrics = evaluate_predictions(y_val, svm_cal.predict(X_hog_val_s))
            pkg = ModelPackage(f"HOG + LinearSVM (C={c_val})", "hog", svm_cal, hog_ext, scaler=scaler_hog, params={"C": c_val})
            record_model(f"svm_hog_c{c_val}.joblib", "HOG", "Linear SVM", f"C={c_val}", pkg, metrics, train_time)
            if metrics["f1"] > best_f1:
                best_f1 = metrics["f1"]
                saved_packages["hog_best"] = pkg
            print(f"  LinearSVM C={c_val:5.2f} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

        for n_trees in [50, 100]:
            t_tr = time.time()
            rf_hog = RandomForestClassifier(n_estimators=n_trees, random_state=42, n_jobs=-1)
            rf_hog.fit(X_hog_train, y_train)
            train_time = time.time() - t_tr
            metrics = evaluate_predictions(y_val, rf_hog.predict(X_hog_val))
            pkg = ModelPackage(f"HOG + RF ({n_trees} trees)", "hog", rf_hog, hog_ext, params={"n_estimators": n_trees})
            record_model(f"rf_hog_n{n_trees}.joblib", "HOG", "Random Forest", f"n_estimators={n_trees}", pkg, metrics, train_time)
            print(f"  RF n={n_trees:3d} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

    # 4. Spatial LBP + RBF SVM a Random Forest
    if args.only in ("all", "lbp"):
        print("\n[Spatial LBP] Extracting micro-texture histograms...")
        lbp_ext = LBPExtractor(target_size=(64, 64), P=8, R=1, grid_shape=(4, 4), method="uniform")
        X_lbp_train = lbp_ext.transform(X_train_imgs)
        X_lbp_val = lbp_ext.transform(X_val_imgs)
        scaler_lbp = StandardScaler()
        X_lbp_train_s = scaler_lbp.fit_transform(X_lbp_train)
        X_lbp_val_s = scaler_lbp.transform(X_lbp_val)

        best_f1 = -1.0
        for c_val in [0.1, 1.0, 10.0]:
            t_tr = time.time()
            svm_lbp = SVC(C=c_val, kernel="rbf", probability=True, random_state=42)
            svm_lbp.fit(X_lbp_train_s, y_train)
            train_time = time.time() - t_tr
            metrics = evaluate_predictions(y_val, svm_lbp.predict(X_lbp_val_s))
            pkg = ModelPackage(f"LBP + RBF SVM (C={c_val})", "lbp", svm_lbp, lbp_ext, scaler=scaler_lbp, params={"C": c_val})
            record_model(f"svm_lbp_c{c_val}.joblib", "Spatial LBP", "RBF SVM", f"C={c_val}", pkg, metrics, train_time)
            if metrics["f1"] > best_f1:
                best_f1 = metrics["f1"]
                saved_packages["lbp_best"] = pkg
            print(f"  RBF SVM C={c_val:5.2f} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

        for n_trees in [50, 100]:
            t_tr = time.time()
            rf_lbp = RandomForestClassifier(n_estimators=n_trees, random_state=42, n_jobs=-1)
            rf_lbp.fit(X_lbp_train, y_train)
            train_time = time.time() - t_tr
            metrics = evaluate_predictions(y_val, rf_lbp.predict(X_lbp_val))
            pkg = ModelPackage(f"LBP + RF ({n_trees} trees)", "lbp", rf_lbp, lbp_ext, params={"n_estimators": n_trees})
            record_model(f"rf_lbp_n{n_trees}.joblib", "Spatial LBP", "Random Forest", f"n_estimators={n_trees}", pkg, metrics, train_time)
            print(f"  RF n={n_trees:3d} -> Val Acc={metrics['accuracy']:.4f}, F1={metrics['f1']:.4f}")

    # 5. Soft-voting Ensemble z nejlepších zástupců Haar, HOG a LBP
    if args.only == "all" and all(k in saved_packages for k in ("haar_best", "hog_best", "lbp_best")):
        print("\n[Ensemble] Building Haar RF + HOG SVM + LBP SVM ensemble...")
        ens = EnsemblePackage(
            name="Ensemble (Haar RF + HOG SVM + LBP SVM)",
            models=[saved_packages["haar_best"], saved_packages["hog_best"], saved_packages["lbp_best"]],
            weights=[0.3, 0.45, 0.25],
        )
        ens_metrics = evaluate_predictions(y_val, ens.predict(X_val_imgs))
        record_model("ensemble_best.joblib", "Haar+HOG+LBP", "Soft Ensemble", "weights=[0.3,0.45,0.25]", ens, ens_metrics, 0.0)
        print(f"  Ensemble -> Val Acc={ens_metrics['accuracy']:.4f}, F1={ens_metrics['f1']:.4f}")

    leaderboard = sorted(leaderboard, key=lambda x: x["val_f1"], reverse=True)
    write_leaderboard(
        leaderboard,
        csv_path=os.path.join(args.results_dir, "leaderboard.csv"),
        md_path=os.path.join(args.results_dir, "leaderboard.md"),
        title="DU01 Training Validation Leaderboard",
    )
    print(f"\nDone! Saved {len(leaderboard)} model(s) to '{args.models_dir}'.")


if __name__ == "__main__":
    main()
