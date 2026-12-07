# DU02 PyTorch MLP Training Leaderboard

| model_file | architecture | color_mode | augment | val_accuracy | val_precision | val_recall | val_f1 | best_epoch | train_time_sec |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mlp_deep_rgb.pt | mlp_deep | rgb | none | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 3 | 10.5700 |
| mlp_medium_rgb_aug.pt | mlp_medium | rgb | basic | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 14 | 14.2000 |
| c03_model0_lbp.pt | model_0 | gray | none | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 2 | 1.3000 |
| mlp_lbp_bn.pt | model_0_bn | gray | none | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 2 | 1.4700 |
| mlp_hog.pt | model_0_bn | gray | none | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1 | 1.5300 |
| mlp_lbp_hog_edge.pt | model_0_bn | gray | none | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1 | 1.5100 |
| mlp_medium_rgb.pt | mlp_medium | rgb | none | 0.9988 | 1.0000 | 0.9960 | 0.9980 | 14 | 10.4400 |
| mlp_haar.pt | model_0_bn | gray | none | 0.9988 | 1.0000 | 0.9960 | 0.9980 | 4 | 1.4800 |
| mlp_medium_gray.pt | mlp_medium | gray | none | 0.9976 | 0.9960 | 0.9960 | 0.9960 | 12 | 8.8800 |
| c03_model1_small.pt | model_1 | rgb | none | 0.9964 | 1.0000 | 0.9879 | 0.9939 | 9 | 11.4500 |
| linear_baseline.pt | linear | rgb | none | 0.9941 | 1.0000 | 0.9798 | 0.9898 | 11 | 15.8600 |
