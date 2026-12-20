# 模型文件与来源

本项目只使用 SCRFD-500M 和 YuNet 2023mar 两个检测模型。Windows 验证端和 ARM 成品均通过 ncnn param/bin 文件执行。`face_detection_yunet_2023mar.onnx` 仅供 YuNet 转换结果交叉核对。

| 模型文件 | 来源 | SHA-256 |
| --- | --- | --- |
| `scrfd_500m.ncnn.param` | ncnn-assets `scrfd_500m-opt2.param` | `497BB740B035FD1C4FEAFB63125583531DEB97C92F5BEC8CE8BD0CBEC0CBA471` |
| `scrfd_500m.ncnn.bin` | ncnn-assets `scrfd_500m-opt2.bin` | `7400F9FCF7AA4492080A1E8403FC8F949BEFD395ABA4723E986AC3234AD1A7B9` |
| `yunet_2023mar.ncnn.param` | YuNet 2023mar ncnn conversion | `B5B3D417FEEE8493F735EB95B82CCA07A6DDF2652C7C6E9171B69506D57B1700` |
| `yunet_2023mar.ncnn.bin` | YuNet 2023mar ncnn conversion | `8FAA696D61AD6BF5C13ED5D6C8AE35E376C660968DB53D723A329020856CA5C9` |
| `face_detection_yunet_2023mar.onnx` | OpenCV Zoo reference model | `8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4` |

SCRFD model files were obtained from the ncnn model assets repository. Their underlying detector is InsightFace SCRFD-500M. InsightFace restricts distributed pretrained model weights to noncommercial research use. This course project is an educational prototype. Check the upstream terms before any other use.

YuNet source weights come from OpenCV Zoo and are licensed under MIT. The ncnn conversion repository is pinned at commit `b2d17949c8b23a443839f44dc8d57825f22b4bfe`. The upstream YuNet MIT license is included as `YUNET_LICENSE.txt`.

Sources:

- `https://github.com/nihui/ncnn-assets/tree/master/models`
- `https://github.com/deepinsight/insightface/tree/master/detection/scrfd`
- `https://github.com/deepinsight/insightface/tree/master/model_zoo`
- `https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet`
- `https://huggingface.co/lightcella/face-pipeline-ncnn/tree/b2d17949c8b23a443839f44dc8d57825f22b4bfe/detector`
