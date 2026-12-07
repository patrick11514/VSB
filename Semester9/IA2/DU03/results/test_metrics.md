# DU03 CNN Test Benchmark (1,344 Slots)

| model_file | model_name | test_accuracy | test_precision | test_recall | test_f1 | test_auc | errors | frame_latency_ms | fps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| my_resvgg_se_iter09_resvgg_se.onnx | CNN my_resvgg_se_iter09_resvgg_se (80x80) | 0.9554 | 0.8781 | 0.9977 | 0.9341 | 0.9991 | 60 | 96.5100 | 10.4000 |
| my_resvgg_se_iter09_resvgg_se.pt | CNN my_resvgg_se_iter09_resvgg_se (80x80) | 0.9554 | 0.8781 | 0.9977 | 0.9341 | 0.9991 | 60 | 25.5100 | 39.2000 |
| my_resvgg_se_iter16_tuned96.onnx | CNN my_resvgg_se_iter16_tuned96 (96x96) | 0.9048 | 0.7690 | 1.0000 | 0.8694 | 0.9993 | 128 | 148.1500 | 6.7000 |
| my_resvgg_se_iter16_tuned96.pt | CNN my_resvgg_se_iter16_tuned96 (96x96) | 0.9033 | 0.7662 | 1.0000 | 0.8676 | 0.9993 | 130 | 33.7300 | 29.6000 |
| tl_resnet18_iter13_tl_resnet18.onnx | CNN tl_resnet18_iter13_tl_resnet18 (96x96) | 0.9033 | 0.7671 | 0.9977 | 0.8673 | 0.9992 | 130 | 89.9800 | 11.1000 |
| tl_resnet18_iter13_tl_resnet18.pt | CNN tl_resnet18_iter13_tl_resnet18 (96x96) | 0.9018 | 0.7644 | 0.9977 | 0.8656 | 0.9993 | 132 | 26.0300 | 38.4000 |
| my_inception_iter07_inception_dn.pt | CNN my_inception_iter07_inception_dn (64x64) | 0.8891 | 0.7417 | 0.9977 | 0.8509 | 0.9266 | 149 | 21.4300 | 46.7000 |
| my_depthwise_iter08_depthwise_gn_focal.pt | CNN my_depthwise_iter08_depthwise_gn_focal (64x64) | 0.8504 | 0.6800 | 0.9977 | 0.8088 | 0.9856 | 201 | 22.1400 | 45.2000 |
| my_res_inception_iter10_res_inception.pt | CNN my_res_inception_iter10_res_inception (80x80) | 0.8356 | 0.6599 | 0.9930 | 0.7929 | 0.9884 | 221 | 34.5400 | 29.0000 |
| my_res_inception_iter14_res_inception_bn.onnx | CNN my_res_inception_iter14_res_inception_bn (80x80) | 0.8318 | 0.6534 | 1.0000 | 0.7904 | 0.9987 | 226 | 46.8600 | 21.3000 |
| my_res_inception_iter14_res_inception_bn.pt | CNN my_res_inception_iter14_res_inception_bn (80x80) | 0.8318 | 0.6534 | 1.0000 | 0.7904 | 0.9987 | 226 | 34.3200 | 29.1000 |
| my_small_cnn_iter04_weather.pt | CNN my_small_cnn_iter04_weather (64x64) | 0.8237 | 0.6425 | 1.0000 | 0.7824 | 0.9524 | 237 | 20.3800 | 49.1000 |
| my_dual_branch_iter15_dual_branch_bn.onnx | CNN my_dual_branch_iter15_dual_branch_bn (80x80) | 0.8214 | 0.6396 | 1.0000 | 0.7802 | 0.9865 | 240 | 47.2200 | 21.2000 |
| my_dual_branch_iter15_dual_branch_bn.pt | CNN my_dual_branch_iter15_dual_branch_bn (80x80) | 0.8214 | 0.6396 | 1.0000 | 0.7802 | 0.9865 | 240 | 25.0600 | 39.9000 |
| my_vgg_iter05_vgg.pt | CNN my_vgg_iter05_vgg (64x64) | 0.8214 | 0.6396 | 1.0000 | 0.7802 | 0.9976 | 240 | 21.6500 | 46.2000 |
| my_resnet_iter06_resnet.pt | CNN my_resnet_iter06_resnet (64x64) | 0.8192 | 0.6368 | 1.0000 | 0.7781 | 0.9077 | 243 | 25.1800 | 39.7000 |
| my_convnext_mini_iter12_convnext.pt | CNN my_convnext_mini_iter12_convnext (80x80) | 0.8132 | 0.6292 | 1.0000 | 0.7724 | 0.9918 | 251 | 34.8900 | 28.7000 |
| my_dual_branch_iter11_dual_branch.onnx | CNN my_dual_branch_iter11_dual_branch (80x80) | 0.8110 | 0.6268 | 0.9977 | 0.7699 | 0.9864 | 254 | 116.9600 | 8.5000 |
| my_dual_branch_iter11_dual_branch.pt | CNN my_dual_branch_iter11_dual_branch (80x80) | 0.8110 | 0.6268 | 0.9977 | 0.7699 | 0.9864 | 254 | 25.5200 | 39.2000 |
| my_small_cnn_iter03_strong.pt | CNN my_small_cnn_iter03_strong (64x64) | 0.7820 | 0.5925 | 1.0000 | 0.7441 | 0.9240 | 293 | 20.4300 | 48.9000 |
| my_small_cnn_iter02_basic.pt | CNN my_small_cnn_iter02_basic (64x64) | 0.7433 | 0.5525 | 1.0000 | 0.7118 | 0.8300 | 345 | 20.4600 | 48.9000 |
| my_small_cnn_baseline.onnx | CNN my_small_cnn_baseline (64x64) | 0.7009 | 0.5145 | 1.0000 | 0.6794 | 0.7499 | 402 | 22.2200 | 45.0000 |
| my_small_cnn_baseline.pt | CNN my_small_cnn_baseline (64x64) | 0.7009 | 0.5145 | 1.0000 | 0.6794 | 0.7441 | 402 | 20.6800 | 48.3000 |
| my_small_cnn_iter01_noaug.pt | CNN my_small_cnn_iter01_noaug (64x64) | 0.6711 | 0.4908 | 1.0000 | 0.6584 | 0.7408 | 442 | 20.5200 | 48.7000 |
