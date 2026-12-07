# DU01 Classical CV Test Benchmark (1,344 Slots)

| model_file | model_name | type | test_accuracy | test_precision | test_recall | test_f1 | test_auc | frame_latency_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rf_lbp_n100.joblib | LBP + RF (100 trees) | classical/lbp | 0.9799 | 0.9807 | 0.9554 | 0.9679 | 0.9956 | 192.1400 |
| rf_lbp_n50.joblib | LBP + RF (50 trees) | classical/lbp | 0.9740 | 0.9711 | 0.9460 | 0.9584 | 0.9952 | 182.2700 |
| edge_canny_th400.joblib | Canny Edge (thresh=400) | classical/edge | 0.9695 | 0.9487 | 0.9554 | 0.9520 | 0.9931 | 22.2300 |
| edge_canny_th500.joblib | Canny Edge (thresh=500) | classical/edge | 0.9658 | 0.9726 | 0.9178 | 0.9444 | 0.9931 | 22.0300 |
| edge_canny_th600.joblib | Canny Edge (thresh=600) | classical/edge | 0.9628 | 0.9821 | 0.8991 | 0.9387 | 0.9931 | 21.5100 |
| edge_canny_th300.joblib | Canny Edge (thresh=300) | classical/edge | 0.9524 | 0.8901 | 0.9695 | 0.9281 | 0.9931 | 22.1900 |
| ensemble_best.joblib | Ensemble (Haar RF + HOG SVM + LBP SVM) | classical/ensemble | 0.9509 | 0.8673 | 0.9977 | 0.9279 | 0.9997 | 284.4900 |
| edge_canny_th700.joblib | Canny Edge (thresh=700) | classical/edge | 0.9516 | 0.9892 | 0.8568 | 0.9182 | 0.9931 | 22.1000 |
| rf_haar_n50.joblib | Haar + RF (50 trees) | classical/haar | 0.9315 | 0.8236 | 0.9977 | 0.9023 | 0.9883 | 49.7600 |
| rf_haar_n25.joblib | Haar + RF (25 trees) | classical/haar | 0.9263 | 0.8126 | 0.9977 | 0.8957 | 0.9828 | 49.4900 |
| rf_haar_n100.joblib | Haar + RF (100 trees) | classical/haar | 0.9234 | 0.8053 | 1.0000 | 0.8921 | 0.9885 | 61.3100 |
| rf_haar_n300.joblib | Haar + RF (300 trees) | classical/haar | 0.9234 | 0.8065 | 0.9977 | 0.8919 | 0.9896 | 95.4300 |
| rf_haar_n200.joblib | Haar + RF (200 trees) | classical/haar | 0.9211 | 0.8030 | 0.9953 | 0.8889 | 0.9894 | 78.0400 |
| svm_lbp_c10.0.joblib | LBP + RBF SVM (C=10.0) | classical/lbp | 0.9152 | 0.9937 | 0.7371 | 0.8464 | 0.9910 | 157.4900 |
| svm_lbp_c1.0.joblib | LBP + RBF SVM (C=1.0) | classical/lbp | 0.9137 | 0.9936 | 0.7324 | 0.8432 | 0.9912 | 159.3200 |
| svm_lbp_c0.1.joblib | LBP + RBF SVM (C=0.1) | classical/lbp | 0.9115 | 0.9936 | 0.7254 | 0.8385 | 0.9916 | 161.8900 |
| rf_hog_n50.joblib | HOG + RF (50 trees) | classical/hog | 0.8266 | 0.6464 | 1.0000 | 0.7853 | 0.9868 | 114.1800 |
| svm_hog_c10.0.joblib | HOG + LinearSVM (C=10.0) | classical/hog | 0.8110 | 0.6268 | 0.9977 | 0.7699 | 0.9553 | 94.0600 |
| svm_hog_c1.0.joblib | HOG + LinearSVM (C=1.0) | classical/hog | 0.8103 | 0.6259 | 0.9977 | 0.7692 | 0.9554 | 91.3800 |
| svm_hog_c0.1.joblib | HOG + LinearSVM (C=0.1) | classical/hog | 0.8088 | 0.6241 | 0.9977 | 0.7678 | 0.9562 | 92.3800 |
| svm_hog_c0.01.joblib | HOG + LinearSVM (C=0.01) | classical/hog | 0.8080 | 0.6228 | 1.0000 | 0.7676 | 0.9601 | 91.3300 |
| rf_hog_n100.joblib | HOG + RF (100 trees) | classical/hog | 0.8036 | 0.6174 | 1.0000 | 0.7634 | 0.9892 | 118.7100 |
