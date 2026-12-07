# DU01 Training Validation Leaderboard

| model_file | feature | classifier | parameters | val_accuracy | val_precision | val_recall | val_f1 | train_time_sec |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svm_hog_c0.01.joblib | HOG | Linear SVM | C=0.01 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6690 |
| svm_hog_c0.1.joblib | HOG | Linear SVM | C=0.1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6610 |
| svm_hog_c1.0.joblib | HOG | Linear SVM | C=1.0 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5370 |
| svm_hog_c10.0.joblib | HOG | Linear SVM | C=10.0 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5490 |
| rf_hog_n50.joblib | HOG | Random Forest | n_estimators=50 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.3240 |
| rf_hog_n100.joblib | HOG | Random Forest | n_estimators=100 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5050 |
| svm_lbp_c0.1.joblib | Spatial LBP | RBF SVM | C=0.1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.7020 |
| svm_lbp_c1.0.joblib | Spatial LBP | RBF SVM | C=1.0 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.3400 |
| svm_lbp_c10.0.joblib | Spatial LBP | RBF SVM | C=10.0 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.3340 |
| ensemble_best.joblib | Haar+HOG+LBP | Soft Ensemble | weights=[0.3,0.45,0.25] | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| rf_lbp_n50.joblib | Spatial LBP | Random Forest | n_estimators=50 | 0.9988 | 0.9960 | 1.0000 | 0.9980 | 0.0760 |
| rf_lbp_n100.joblib | Spatial LBP | Random Forest | n_estimators=100 | 0.9976 | 0.9960 | 0.9960 | 0.9960 | 0.1300 |
| rf_haar_n50.joblib | Haar (150) | Random Forest | n_estimators=50 | 0.9952 | 0.9841 | 1.0000 | 0.9920 | 0.0750 |
| rf_haar_n100.joblib | Haar (150) | Random Forest | n_estimators=100 | 0.9952 | 0.9841 | 1.0000 | 0.9920 | 0.1340 |
| rf_haar_n200.joblib | Haar (150) | Random Forest | n_estimators=200 | 0.9952 | 0.9841 | 1.0000 | 0.9920 | 0.2420 |
| rf_haar_n300.joblib | Haar (150) | Random Forest | n_estimators=300 | 0.9952 | 0.9841 | 1.0000 | 0.9920 | 0.3590 |
| edge_canny_th500.joblib | Canny Edge | Thresholding | threshold=500 | 0.9952 | 0.9959 | 0.9879 | 0.9919 | 0.0000 |
| edge_canny_th400.joblib | Canny Edge | Thresholding | threshold=400 | 0.9941 | 0.9841 | 0.9960 | 0.9900 | 0.0000 |
| rf_haar_n25.joblib | Haar (150) | Random Forest | n_estimators=25 | 0.9941 | 0.9802 | 1.0000 | 0.9900 | 0.0470 |
| edge_canny_th600.joblib | Canny Edge | Thresholding | threshold=600 | 0.9941 | 0.9959 | 0.9839 | 0.9899 | 0.0000 |
| edge_canny_th700.joblib | Canny Edge | Thresholding | threshold=700 | 0.9857 | 1.0000 | 0.9516 | 0.9752 | 0.0000 |
| edge_canny_th300.joblib | Canny Edge | Thresholding | threshold=300 | 0.9810 | 0.9394 | 1.0000 | 0.9688 | 0.0000 |
