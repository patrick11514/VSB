# DU02 PyTorch MLP Test Benchmark (1,344 Slots)

| model_file | model_name | test_accuracy | test_precision | test_recall | test_f1 | test_auc | frame_latency_ms | fps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mlp_lbp_bn.pt | Feature MLP + BatchNorm over Spatial LBP (160-D) | 0.9851 | 0.9856 | 0.9671 | 0.9763 | 0.9966 | 81.4500 | 12.3000 |
| c03_model0_lbp.pt | Model_0 from C03 (MLP over Spatial LBP 160-D) | 0.9717 | 0.9924 | 0.9178 | 0.9537 | 0.9908 | 81.3000 | 12.3000 |
| mlp_haar.pt | Feature MLP + BatchNorm over Haar-like (150-D) | 0.9621 | 0.9176 | 0.9671 | 0.9417 | 0.9930 | 16.7000 | 59.9000 |
| mlp_lbp_hog_edge.pt | Feature MLP + BatchNorm over Combined LBP+HOG+Canny (1926-D) | 0.9025 | 0.7658 | 0.9977 | 0.8665 | 0.9985 | 127.4200 | 7.8000 |
| mlp_hog.pt | Feature MLP + BatchNorm over HOG (1764-D) | 0.7708 | 0.5804 | 1.0000 | 0.7345 | 0.9612 | 48.4500 | 20.6000 |
| mlp_deep_rgb.pt | RGB 48x48 Deep MLP (256 -> 128 -> 32 with BatchNorm & Dropout) | 0.6659 | 0.4867 | 0.9883 | 0.6522 | 0.7972 | 18.7700 | 53.3000 |
| linear_baseline.pt | Linear classifier (logistic regression baseline) | 0.6979 | 0.5142 | 0.8498 | 0.6407 | 0.8651 | 18.6700 | 53.6000 |
| mlp_medium_rgb.pt | RGB 48x48 MLP (128 -> 64 with Dropout) | 0.6443 | 0.4709 | 0.9859 | 0.6373 | 0.7362 | 18.7700 | 53.3000 |
| mlp_medium_rgb_aug.pt | RGB 48x48 MLP + Data Augmentation | 0.6332 | 0.4631 | 0.9883 | 0.6307 | 0.7540 | 18.7700 | 53.3000 |
| c03_model1_small.pt | Model_1 from C03 (Flatten + Linear(64) + ReLU + Linear(2)) | 0.6488 | 0.4729 | 0.9437 | 0.6301 | 0.7369 | 18.6600 | 53.6000 |
| mlp_medium_gray.pt | Grayscale 48x48 MLP (128 -> 64 with Dropout) | 0.6086 | 0.4468 | 0.9859 | 0.6149 | 0.7091 | 16.3400 | 61.2000 |
