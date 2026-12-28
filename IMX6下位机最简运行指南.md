# IMX6 下位机最简运行指南

## 快速启动（已完成 ARM 交叉编译，待上板验证）

用 Xshell 的 `ssh.xsh` 连接实验箱，将 Windows 的 `my_test/artifacts/imx6-face.tar.gz` 上传到 `/home/uptech/`。包内有两个新版程序、四个模型文件、中文字体 SimHei.ttf 和样图。解压会更新同名文件。

```sh
cd /home/uptech
tar xzf imx6-face.tar.gz
chmod +x face_qt_camera face_model_smoke-arm
./face_qt_camera
```

直接看第 3 节的演示检查。静态测试可直接运行第 4 节命令。下文的分文件传输与重新编译仅供需要时使用。
## 1. 连接实验箱，上传模型

在 Windows 用 Xshell 打开已配置的 `C:\Users\cuixi\AppData\Roaming\NetSarang\Xshell\Sessions\ssh.xsh`。以 uptech 登录实验箱后执行：

```sh
mkdir -p /home/uptech/models
cd /home/uptech
pwd
```

用配套文件传输工具将以下 4 个文件从 Windows 的 `my_test/models/` 上传到实验箱的 `/home/uptech/models/`。保留文件名，实时程序启动时会加载两套模型。

```text
scrfd_500m.ncnn.param
scrfd_500m.ncnn.bin
yunet_2023mar.ncnn.param
yunet_2023mar.ncnn.bin
```

## 2. 仅在 VMware 的 Ubuntu 虚拟机上编译（已有新版 ARM 程序可跳过）

若提示符是 `uptech@IMX6II`，请切换到 VMware 中的 Ubuntu 终端。两台机器的 `/home/uptech` 各自独立。若出现 `SDK environment not found`，先核对机器和 SDK 路径。

将 Windows 的 `my_test/CMakeLists.txt`、`src/` 和 `scripts/build_arm_smoke.sh` 按原目录结构同步到课程 Ubuntu 虚拟机的 `/home/uptech/faceproj/qt-release/`。在虚拟机中执行：

```sh
# VMware Ubuntu 终端，预期架构为 x86_64
hostname
uname -m
if [ "$(uname -m)" = x86_64 ]; then
    cd /home/uptech/faceproj/qt-release &&
    FACE_PROJECT_DIR="$PWD" bash scripts/build_arm_smoke.sh &&
    file build-arm/face_qt_camera
else
    echo '请切换到 VMware 的 Ubuntu 虚拟机终端'
fi
```

构建成功且输出显示 ARM ELF 后，将虚拟机中的 `/home/uptech/faceproj/qt-release/build-arm/face_qt_camera` 经主机中转上传至实验箱 `/home/uptech/face_qt_camera`。请同时把课程目录 `实验代码/第三章/实验四 决策树/SimHei.ttf` 上传到程序同目录，并完成第 1 节的模型上传。

## 3. 在实验箱启动实时检测

接入 USB 摄像头，在 Xshell 实验箱会话中执行：

```sh
# 实验箱 uptech@IMX6II
cd /home/uptech
chmod +x face_qt_camera
ldd ./face_qt_camera | grep 'not found'
grep -H . /sys/class/video4linux/video*/name
grep -H gpio-keys /sys/class/input/event*/device/name
./face_qt_camera
```

默认打开 `/dev/video2`，对应课程 `usbcamera.cpp` 中的 `cvCaptureFromCAM(2)`。程序通过 V4L2 请求 640×480，优先 YUYV，备选 MJPEG。按键自动查找 `gpio-keys`。旧版程序也可用 `./face_qt_camera /dev/video2` 指定摄像头。若确认按键为 event4，可同时指定两个设备：

```sh
./face_qt_camera /dev/video2 /dev/input/event4
```

若 `ldd` 显示 `not found`，先补齐对应 ARM 运行库。若 Qt 提示无法连接显示器，在实验箱图形桌面的终端中进入 `/home/uptech` 运行同一启动命令。

### 演示检查

核对顶部显示崔晓耕 2024211918 和邱玉玺 2024211664。默认启用 SCRFD 320，观察人脸框和人数变化。按钮下方显示实际绑定的 Linux 键码，默认按码值升序取前四个。按下实体键时查看屏幕反馈，未绑定的键也会显示键码。

| 映射顺序 | 操作 |
| --- | --- |
| 1 | 暂停或恢复检测，预览继续 |
| 2 | 抓拍，在 `/home/uptech/` 保存时间戳命名的 PNG |
| 3 | 循环切换 SCRFD 320 → SCRFD 160 → YuNet 640 → SCRFD 640 |
| 4 | 显示或隐藏性能数据 |

如需调整顺序，将实测的四个十进制键码按上述功能顺序填入 `FACE_KEYS`，例如 `FACE_KEYS=30,31,32,33 ./face_qt_camera`。点击界面 **退出** 退出。

开启检测后观察 “预览”和“检测”，目标分别为 ≥15 帧/秒和 ≥10 次/秒。逐档记录实测值。

## 4. 可选：用静态图片测试模型

在第 1 节基础上，额外上传两个文件，保留原名：

| Windows 文件（相对课程根目录） | 实验箱目标 |
| --- | --- |
| `my_test/artifacts/imx6-face.tar.gz 解压后的 face_model_smoke-arm` | `/home/uptech/face_model_smoke-arm` |
| `实验代码/第四章/实验四 人脸检测/MTCNN/sample.jpg` | `/home/uptech/models/sample.jpg` |

在 Xshell 实验箱会话中执行：

```sh
cd /home/uptech
chmod +x face_model_smoke-arm
./face_model_smoke-arm scrfd models/sample.jpg models 160
./face_model_smoke-arm scrfd models/sample.jpg models 320
./face_model_smoke-arm yunet models/sample.jpg models
```

查看输出中的 `model`、`input`、`faces` 及检测框 `x,y,width,height,score`。如需测试最新源码，完成第 2 节后将虚拟机的 `build-arm/face_model_smoke` 上传为 `/home/uptech/face_model_smoke-arm`，再执行上述命令。

