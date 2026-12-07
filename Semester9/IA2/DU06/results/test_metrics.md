# DU06 Vision Transformer (ViT) Test Benchmark (1,344 Slots)

| model_file | model_name | test_accuracy | test_precision | test_recall | test_f1 | test_auc | errors | frame_latency_ms | fps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| my_vit_p4_scratch.pt | ViT my_vit_p4_scratch (64x64) | 0.9487 | 0.8621 | 0.9977 | 0.9249 | 0.9930 | 69 | 31.7900 | 31.5000 |
| timm_deit_tiny_pretrained.pt | ViT timm_deit_tiny_pretrained (224x224) | 0.8943 | 0.7500 | 1.0000 | 0.8571 | 0.9878 | 142 | 88.4400 | 11.3000 |
| my_vit_p8_scratch.pt | ViT my_vit_p8_scratch (64x64) | 0.8616 | 0.6967 | 0.9977 | 0.8205 | 0.9939 | 186 | 25.0800 | 39.9000 |
| timm_vit_tiny_pretrained.pt | ViT timm_vit_tiny_pretrained (224x224) | 0.7865 | 0.5975 | 1.0000 | 0.7480 | 0.9953 | 287 | 88.4600 | 11.3000 |
| my_conv_vit_convstem.pt | ViT my_conv_vit_convstem (64x64) | 0.7552 | 0.5642 | 1.0000 | 0.7214 | 0.9577 | 329 | 22.0700 | 45.3000 |
