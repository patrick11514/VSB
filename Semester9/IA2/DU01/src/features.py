import cv2
import numpy as np
import skimage as ski
from sklearn.ensemble import ExtraTreesClassifier


class EdgeExtractor:
    """
    Classical Edge Detection extractor (Canny).
    Can extract edge count / edge density and directly classify using a decision threshold.
    """

    def __init__(
        self,
        blur_ksize=(5, 5),
        low_thresh=80,
        high_thresh=140,
        decision_thresh=500,
        target_size=(200, 200),
    ):
        self.blur_ksize = blur_ksize
        self.low_thresh = low_thresh
        self.high_thresh = high_thresh
        self.decision_thresh = decision_thresh
        self.target_size = target_size

    def compute_edge_map(self, img):
        if self.target_size is not None and (img.shape[1], img.shape[0]) != self.target_size:
            resized = cv2.resize(img, self.target_size, interpolation=cv2.INTER_AREA)
        else:
            resized = img

        if len(resized.shape) == 3:
            gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        else:
            gray = resized

        blurred = cv2.GaussianBlur(gray, self.blur_ksize, 0)
        edges = cv2.Canny(blurred, self.low_thresh, self.high_thresh)
        return edges

    def extract_single(self, img):
        edges = self.compute_edge_map(img)
        count = float(cv2.countNonZero(edges))
        density = count / float(edges.shape[0] * edges.shape[1])
        return np.array([count, density], dtype=np.float32)

    def transform(self, images):
        features = [self.extract_single(img) for img in images]
        return np.array(features, dtype=np.float32)

    def predict(self, images):
        features = self.transform(images)
        # Decision based on edge pixel count
        return (features[:, 0] > self.decision_thresh).astype(np.int32)

    def predict_proba(self, images):
        features = self.transform(images)
        counts = features[:, 0]
        # Sigmoid-like probability centered around decision_thresh
        # Scaling width by 150
        scale = 150.0
        z = (counts - self.decision_thresh) / scale
        probs_1 = 1.0 / (1.0 + np.exp(-np.clip(z, -15, 15)))
        probs_0 = 1.0 - probs_1
        return np.stack([probs_0, probs_1], axis=1)


class HaarExtractor:
    """
    Haar-like feature extractor using integral images and scikit-image.
    Uses feature selection on an initial sample to select the top-K most discriminative features.
    """

    def __init__(
        self,
        target_size=(16, 16),
        feature_types=("type-2-x", "type-2-y"),
        n_features=150,
    ):
        self.target_size = target_size
        self.feature_types = list(feature_types)
        self.n_features = n_features
        self.selected_coords = None
        self.selected_types = None

    def fit(self, images, labels, max_samples_for_selection=500):
        """
        Extract candidate features on a subset and select the top n_features by tree importance.
        """
        all_coords, all_types = ski.feature.haar_like_feature_coord(
            width=self.target_size[0],
            height=self.target_size[1],
            feature_type=self.feature_types,
        )

        n_samples = min(len(images), max_samples_for_selection)
        indices = np.random.RandomState(42).choice(len(images), n_samples, replace=False)

        sub_imgs = [images[i] for i in indices]
        sub_labels = labels[indices]

        # Compute full candidate features for subset
        X_sub = []
        for img in sub_imgs:
            if len(img.shape) == 3:
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            else:
                gray = img
            gray = cv2.resize(gray, self.target_size, interpolation=cv2.INTER_AREA)
            ii = ski.transform.integral_image(gray)
            feat = ski.feature.haar_like_feature(
                ii, 0, 0, ii.shape[0], ii.shape[1],
                feature_type=self.feature_types,
            )
            X_sub.append(feat)

        X_sub = np.array(X_sub, dtype=np.float32)

        # Quick tree classifier to assess feature importance
        selector = ExtraTreesClassifier(n_estimators=100, random_state=42, n_jobs=-1)
        selector.fit(X_sub, sub_labels)

        importances = selector.feature_importances_
        sorted_idx = np.argsort(importances)[::-1]
        top_k = sorted_idx[: self.n_features]

        self.selected_coords = all_coords[top_k]
        self.selected_types = all_types[top_k]
        return self

    def extract_single(self, img):
        if self.selected_coords is None:
            raise ValueError("HaarExtractor must be fitted with .fit() before transform!")

        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img
        gray = cv2.resize(gray, self.target_size, interpolation=cv2.INTER_AREA)
        ii = ski.transform.integral_image(gray)

        feat = ski.feature.haar_like_feature(
            ii,
            0,
            0,
            ii.shape[0],
            ii.shape[1],
            feature_type=self.selected_types,
            feature_coord=self.selected_coords,
        )
        return feat.astype(np.float32)

    def transform(self, images):
        feats = [self.extract_single(img) for img in images]
        return np.array(feats, dtype=np.float32)


class HOGExtractor:
    """
    Histogram of Oriented Gradients (HOG) extractor.
    """

    def __init__(
        self,
        target_size=(64, 64),
        orientations=9,
        pixels_per_cell=(8, 8),
        cells_per_block=(2, 2),
        block_norm="L2-Hys",
    ):
        self.target_size = target_size
        self.orientations = orientations
        self.pixels_per_cell = pixels_per_cell
        self.cells_per_block = cells_per_block
        self.block_norm = block_norm

    def extract_single(self, img):
        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img

        if self.target_size is not None and (gray.shape[1], gray.shape[0]) != self.target_size:
            gray = cv2.resize(gray, self.target_size, interpolation=cv2.INTER_AREA)

        feat = ski.feature.hog(
            gray,
            orientations=self.orientations,
            pixels_per_cell=self.pixels_per_cell,
            cells_per_block=self.cells_per_block,
            block_norm=self.block_norm,
        )
        return feat.astype(np.float32)

    def transform(self, images):
        feats = [self.extract_single(img) for img in images]
        return np.array(feats, dtype=np.float32)

    def compute_energy(self, img):
        """Scalar sum of HOG features for thresholding benchmark."""
        feat = self.extract_single(img)
        return float(np.sum(feat))


class LBPExtractor:
    """
    Spatial Local Binary Patterns (Spatial LBP).
    Divides the patch into grid cells, computes normalized uniform LBP histograms,
    and concatenates them into a spatial texture vector.
    """

    def __init__(
        self,
        target_size=(64, 64),
        P=8,
        R=1,
        grid_shape=(4, 4),
        method="uniform",
    ):
        self.target_size = target_size
        self.P = P
        self.R = R
        self.grid_shape = grid_shape
        self.method = method

    def extract_single(self, img):
        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img

        if self.target_size is not None and (gray.shape[1], gray.shape[0]) != self.target_size:
            gray = cv2.resize(gray, self.target_size, interpolation=cv2.INTER_AREA)

        lbp = ski.feature.local_binary_pattern(gray, self.P, self.R, method=self.method)
        n_bins = self.P + 2 if self.method == "uniform" else 2 ** self.P

        h, w = gray.shape
        gy, gx = self.grid_shape
        bh, bw = h // gy, w // gx

        histograms = []
        for r in range(gy):
            for c in range(gx):
                cell_lbp = lbp[r * bh : (r + 1) * bh, c * bw : (c + 1) * bw]
                hist, _ = np.histogram(
                    cell_lbp.ravel(),
                    bins=n_bins,
                    range=(0, n_bins),
                    density=True,
                )
                histograms.append(hist)

        return np.concatenate(histograms).astype(np.float32)

    def transform(self, images):
        feats = [self.extract_single(img) for img in images]
        return np.array(feats, dtype=np.float32)

    def compute_variance(self, img):
        """Scalar texture variance for thresholding benchmark."""
        feat = self.extract_single(img)
        return float(np.var(feat))
