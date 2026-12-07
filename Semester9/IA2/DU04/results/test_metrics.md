# DU04 Object Detection, Segmentation & Hybrid Benchmark (1,344 Slots)

| model_file | model_name | type | test_accuracy | test_precision | test_recall | test_f1 | test_auc | errors | frame_latency_ms | fps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hybrid_det_yolo11s_bottom_center_bc1280_my_resvgg_se_iter09_resvgg_se_gated_y11s_bc_resvgg_gated.json | Hybrid (det_yolo11s_bottom_center_bc1280 + my_resvgg_se_iter09_resvgg_se, gated a=0.5) | hybrid/gated | 0.9881 | 0.9680 | 0.9953 | 0.9815 | 0.9990 | 16 | 48.0200 | 20.8000 |
| hybrid_seg_deeplabv3_resnet50_my_resvgg_se_iter09_resvgg_se_weighted_deeplab_resvgg_w40.json | Hybrid (seg_deeplabv3_resnet50 + my_resvgg_se_iter09_resvgg_se, weighted a=0.4) | hybrid/weighted | 0.9866 | 0.9658 | 0.9930 | 0.9792 | 0.9990 | 18 | 3141.2200 | 0.3000 |
| hybrid_det_fasterrcnn_resnet50_fpn_v2_ios_r50v2_my_resvgg_se_iter09_resvgg_se_weighted_frcnn_resvgg_w50.json | Hybrid (det_fasterrcnn_resnet50_fpn_v2_ios_r50v2 + my_resvgg_se_iter09_resvgg_se, weighted a=0.5) | hybrid/weighted | 0.9851 | 0.9788 | 0.9742 | 0.9765 | 0.9995 | 20 | 120.9400 | 8.3000 |
| hybrid_det_yolo11s_bottom_center_bc1280_mlp_lbp_bn_weighted_y11s_bc_mlp_lbp_w45.json | Hybrid (det_yolo11s_bottom_center_bc1280 + mlp_lbp_bn, weighted a=0.45) | hybrid/weighted | 0.9829 | 0.9975 | 0.9484 | 0.9723 | 0.9977 | 23 | 111.3100 | 9.0000 |
| hybrid_det_yolo11s_bottom_center_bc1280_my_resvgg_se_iter09_resvgg_se_weighted_y11s_bc_resvgg_w50.json | Hybrid (det_yolo11s_bottom_center_bc1280 + my_resvgg_se_iter09_resvgg_se, weighted a=0.5) | hybrid/weighted | 0.9807 | 1.0000 | 0.9390 | 0.9685 | 0.9997 | 26 | 51.1100 | 19.6000 |
| det_yolo11s_bottom_center_bc1280.json | yolo11s (bottom_center>=0.12) | detector/ultralytics | 0.9777 | 0.9975 | 0.9319 | 0.9636 | 0.9700 | 30 | 24.0300 | 41.6000 |
| det_yolo11n_bottom_center_bc1280.json | yolo11n (bottom_center>=0.12) | detector/ultralytics | 0.9740 | 0.9975 | 0.9202 | 0.9573 | 0.9649 | 35 | 19.3500 | 51.7000 |
| hybrid_det_yolo11s_bottom_center_bc1280_rf_lbp_n100_weighted_y11s_bc_rflbp_w45.json | Hybrid (det_yolo11s_bottom_center_bc1280 + rf_lbp_n100, weighted a=0.45) | hybrid/weighted | 0.9740 | 1.0000 | 0.9178 | 0.9572 | 0.9977 | 35 | 242.1800 | 4.1000 |
| det_fasterrcnn_resnet50_fpn_v2_ios_r50v2.json | fasterrcnn_resnet50_fpn_v2 (ios>=0.22) | detector/fasterrcnn | 0.9628 | 0.9215 | 0.9648 | 0.9427 | 0.9842 | 50 | 92.4700 | 10.8000 |
| det_yolo11s_ios_ios1280.json | yolo11s (ios>=0.22) | detector/ultralytics | 0.9561 | 0.9379 | 0.9225 | 0.9302 | 0.9639 | 59 | 22.0200 | 45.4000 |
| seg_deeplabv3_resnet50.json | deeplabv3_resnet50 (fill>=0.2) | seg/deeplabv3_resnet50 | 0.9516 | 0.9501 | 0.8944 | 0.9214 | 0.9601 | 65 | 3108.2400 | 0.3000 |
| seg_lraspp_mobilenet_v3_large.json | lraspp_mobilenet_v3_large (fill>=0.2) | seg/lraspp_mobilenet_v3_large | 0.9420 | 0.9833 | 0.8310 | 0.9008 | 0.9618 | 78 | 15.1800 | 65.9000 |
| det_fasterrcnn_mobilenet_v3_large_fpn_ios.json | fasterrcnn_mobilenet_v3_large_fpn (ios>=0.22) | detector/fasterrcnn | 0.8720 | 0.8896 | 0.6808 | 0.7713 | 0.8392 | 172 | 37.8900 | 26.4000 |
| det_yolo11n_ios_ios640.json | yolo11n (ios>=0.22) | detector/ultralytics | 0.8415 | 0.9049 | 0.5587 | 0.6909 | 0.8122 | 213 | 11.8000 | 84.7000 |
| seg_yolo11n-seg.json | yolo_seg (fill>=0.2) | seg/yolo_seg | 0.8103 | 0.9476 | 0.4249 | 0.5867 | 0.7450 | 255 | 24.0300 | 41.6000 |
| det_ssdlite320_mobilenet_v3_large_ios.json | ssdlite320_mobilenet_v3_large (ios>=0.22) | detector/ssd | 0.6042 | 0.0351 | 0.0094 | 0.0148 | 0.4442 | 532 | 42.9700 | 23.3000 |
