# IMX6 实时人脸检测开发验证端

当前目录提供 Windows 开发验证端和 IMX6 移植文件。项目只使用 SCRFD-500M 与 YuNet 两个模型，均通过 ncnn param/bin 执行。验证端使用 PySide6、OpenCV 和 ncnn Python 绑定，依赖由 uv 管理。最终 IMX6 成品使用 Qt 5/C++ 与 ncnn C++，由 VMware Ubuntu 课程 SDK 交叉构建。模型来源、许可证和哈希见 [models/README.md](models/README.md)。

## 环境准备

在 Windows PowerShell 中进入本目录，然后执行：

```powershell
uv sync --cache-dir .uv-cache
```

## 验证模型

当前仓库已包含 SCRFD-500M 和 YuNet ncnn 模型文件。运行固定课程样例的模型冒烟与测速：

```powershell
uv run --cache-dir .uv-cache python scripts/validate_models.py
```

报告写入 `results/model_smoke_2026-12-20.json`。该样例没有人工标注，只验证模型加载、输出解码和运行时间。

## 启动

```powershell
uv run --cache-dir .uv-cache python main.py
```

界面可选择 SCRFD-500M 或 YuNet。SCRFD 可切换 320×320 和 640×640 输入，YuNet 固定使用 640×640。选择图片、视频或本机摄像头后，界面显示画面、人脸框、人数、预览帧率和检测频率。快捷键 `Space` 暂停或恢复检测，`S` 抓拍，`Ctrl+Q` 退出。抓拍保存到 `outputs/`。

## 姓名和学号

界面已保留完成人姓名和学号区域。正式填入信息前请编辑 `config/identity.json`，随后重启程序。

## ARM 交叉构建

在 Ubuntu VMware 中先将 `my_test/` 放到 `/home/uptech/faceproj`，并确认 ARM ncnn 安装目录为 `/home/uptech/ncnn-arm-install`。然后执行：

```bash
cd /home/uptech/faceproj
bash scripts/build_arm_smoke.sh
```

该脚本调用课程 ARM Qt SDK，构建包含 SCRFD-500M、YuNet 静态图像推理路径的 C++ 冒烟程序。Ubuntu 虚拟机当前 SSH 登录认证未通过，因此本轮尚未在该虚拟机实际执行此构建。实验箱也不可用，板端模型运行、摄像头、实体按键和性能仍待实测。课程 MTCNN 示例可在实验箱运行是用户提供的 ncnn 环境证据，不代表本项目两个模型已经在板端验证。详细进度见《综合实验执行方案.md》。
