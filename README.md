# IMX6 实时人脸检测开发验证端

当前目录提供一个 Windows 开发验证端。它用于提前验证中文界面、人脸框显示、图像源切换、检测启停、抓拍和实时性能统计。此验证端使用 PySide6 与 OpenCV YuNet。最终 IMX6 成品仍按执行方案使用 C++、Qt 5、ncnn 和 SCRFD，待交叉编译链及实验箱实测。

## 环境准备

在 Windows PowerShell 中进入本目录，然后执行：

```powershell
uv sync --cache-dir .uv-cache
```

## 获取模型

项目默认模型位于 `models/face_detection_yunet_2023mar.onnx`。如需重新获取并校验 OpenCV Zoo 官方文件，执行：

```powershell
uv run --cache-dir .uv-cache python scripts/download_yunet.py
```

启动时会加载 Windows 的微软雅黑字体，若系统字体路径不同，PySide6 会使用系统默认字体。

## 启动

```powershell
uv run --cache-dir .uv-cache python main.py
```

选择图片、视频或本机摄像头后，开发端显示画面、人脸框、人数、预览帧率和检测频率。快捷键 `Space` 暂停或恢复检测，`S` 抓拍，`Ctrl+Q` 退出。抓拍保存到 `outputs/`。

## 姓名和学号

界面已保留完成人姓名和学号区域。正式填入信息前请编辑 `config/identity.json`，随后重启程序。

## IMX6 适配

本机界面和模型验证不需要实验箱。V4L2 摄像头与 `/dev/input/event*` 按键驱动、ARM 交叉编译和板端性能验证目前尚未实现，具体接口和验收条件见《综合实验执行方案.md》。
