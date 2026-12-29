# IMX6 综合实验交接与报告依据

本仓库即原课程目录下的 `my_test`。以下路径均相对仓库根目录。换电脑写报告时，直接使用本文件、源码和已归档的结果即可。虚拟机、实验箱、课程课件、原聊天记录和主机绝对路径均无需访问。

## 项目与署名

建议题目《基于 ncnn 与 Qt 的 IMX6 实时人脸检测终端》。任务是定位人脸并统计数量。姓名学号是固定的项目成员信息，程序没有进行身份比对。两位成员按 `src/qt_camera_keys.cpp` 的界面顺序署名。

| 姓名 | 学号 |
| --- | --- |
| 崔晓耕 | 2024211918 |
| 邱玉玺 | 2024211664 |

`config/identity.json` 仅列第一位成员。报告使用上表。个人分工尚无记录。`综合实验执行方案.md` 记录早期设计，其中交叉编译进度、档位和测试计划以本次交付记录及对应源码为准。

## 交付基线

- 代码提交 `0e6fce1`。Windows 已覆盖旧包，交付文件为 `artifacts/imx6-face.tar.gz`，大小 24,089,860 字节。已完成 ARM 交叉编译及包内容、架构和执行权限检查。新版待上板验证。
- SHA256 为 `63e2775d6c5465187dcb9d872f8f7c7114ae1e02a118a599eecec3c9dad51b93`。可在 PowerShell 运行 `Get-FileHash artifacts/imx6-face.tar.gz` 和 `tar tzf artifacts/imx6-face.tar.gz` 核对。
- 包内有实时程序 `face_qt_camera`、静态测试程序 `face_model_smoke-arm`、中文字体 `SimHei.ttf`、`models/sample.jpg` 和 `models/` 下两套 ncnn 的 param、bin 文件。新版静态程序以压缩包内版本为准。样图和字体可从包内提取。
- Windows 负责源码编辑和 Python 验证。课程 VMware Ubuntu 18.04.6 虚拟机使用 i.MX6 Cortex-A9 硬浮点 NEON SDK、GCC 7.3、Qt 5.9.4 和 ARM ncnn 静态库交叉编译。构建依据见 `CMakeLists.txt`、`scripts/build_arm_smoke.sh` 和 `IMX6下位机最简运行指南.md`。

## 实现与源码索引

1. `src/camera.h` 通过 Linux V4L2 和 MMAP 采集 USB 摄像头画面，默认设备为 `/dev/video2`，请求 640×480，优先 YUYV，备选 MJPEG。实际协商格式待现场核对。
2. `src/detector.h` 实现等比例缩放、填充、ncnn 本地推理、步长 8、16、32 的多尺度输出解码、坐标还原和非极大值抑制。模型来源见 `models/README.md`。使用已有权重，报告可描述部署及推理流程。
3. `src/qt_camera_keys.cpp` 使用 Qt Widgets 全屏显示。默认 SCRFD 320，循环顺序为 SCRFD 320 → SCRFD 160 → YuNet 640 → SCRFD 640 → SCRFD 320。三个 SCRFD 档共用 SCRFD-500M 权重，数字表示正方形网络输入边长。YuNet 使用 2023mar 版本。
4. 实时版两个网络均设为单线程。界面用 `std::async` 异步提交推理，同时最多一个任务在途。预览复用最近一次有效结果，绘制绿色框并显示人数。切换档位或暂停时清空结果和统计，丢弃先前状态的迟到结果。检测框可能滞后于画面。
5. 程序读取 Linux input 的 `gpio-keys` 事件，默认按键码升序取前四个，依次控制暂停或恢复检测、拍照、切换模型、显示或隐藏统计。暂停时继续预览。界面提示绑定键码并反馈按键，另有退出按钮。可用 `FACE_KEYS` 指定四个键码。实际映射待实测。报告将硬件交互描述为用户态调用已有驱动接口。
6. 旧版 Stat 控制性能统计显示，Capture 将当前已绘制检测框的画面保存为时间戳命名的 PNG，保存目录为启动时的工作目录。`src/arm_model_smoke.cpp` 是静态图片测试入口，可输出框坐标、宽高和置信度。

## 可引用的实验数据

### 旧版 IMX6 实验箱实测

以下为用户提供的旧版运行日志摘录，按原顺序节选。旧版 true 表示检测已开启。preview 表示每秒预览帧数，detect 表示每秒完成的有效检测次数，faces 表示最近结果中的人脸数。新版源码按至少 2 秒的窗口统计。连续多行人数相同可能复用了旧结果。

```text
"SCRFD 320" true "preview 8.6 fps   detect 1.4/s" faces 0
"SCRFD 320" true "preview 15.5 fps   detect 1.5/s" faces 1
"SCRFD 320" true "preview 10.2 fps   detect 1.0/s" faces 2
"Saved 20251104-181138-782.png"
"SCRFD 320" true "preview 4.1 fps   detect 0.7/s" faces 2
"SCRFD 320" true "preview 12.1 fps   detect 0.5/s" faces 2
"YuNet 640" true "preview 7.4 fps   detect 0.0/s" faces 0
"YuNet 640" true "preview 11.3 fps   detect 0.5/s" faces 2
"YuNet 640" true "preview 14.7 fps   detect 0.5/s" faces 1
"SCRFD 320" true "preview 10.6 fps   detect 0.0/s" faces 0
"SCRFD 640" true "preview 13.3 fps   detect 0.0/s" faces 0
"SCRFD 640" true "preview 16.8 fps   detect 0.0/s" faces 0
```

下表按原始日志各阶段汇总，范围为观测最小值至最大值。

| 阶段 | 日志条数 | 预览（帧/秒） | 检测（次/秒） |
| --- | ---: | ---: | ---: |
| SCRFD 320 首段，拍照前 | 22 | 7.7–16.3 | 1.0–1.5 |
| SCRFD 320 拍照后 | 2 | 4.1–12.1 | 0.5–0.7 |
| YuNet 640 刚切换 | 2 | 7.4–9.2 | 0.0 |
| YuNet 640 后续 | 10 | 9.3–14.7 | 0.5 |
| 切回 SCRFD 320 | 1 | 10.6 | 0.0 |
| SCRFD 640 刚切换 | 2 | 13.3–16.8 | 0.0 |

旧版有预览、人数变化（0、1、2）、模型切换和一次保存成功的日志。拍照后出现短时降速，原因尚未定位。SCRFD 640 观察时间不足，稳定速度未知。缺少逐帧真值，无法据此计算准确率、召回率或误检率。抓拍文件名来自设备时钟，仓库中没有该现场照片。

### Windows 单张无标注样图测试

- `results/model_smoke_2026-12-20.json` 记录 640×416 样图的历史测试。平均耗时分别为 SCRFD 320 14.69 ms、SCRFD 640 50.47 ms、YuNet ncnn 36.90 ms、YuNet OpenCV 参考实现 17.64 ms。验证脚本见 `scripts/validate_models.py`。原始绝对路径对应包内 `models/sample.jpg`。
- 新增 160 档后另一次 Windows 测试中，SCRFD 160 检出 8 张脸，平均 1.44 ms，320 检出 11 张，平均 3.96 ms。此组来自开发时记录，历史 JSON 未收录。仅在同轮内比较。单图结果提示缩小输入可能减少耗时并影响检出数量，板端收益待测。

## 验收与报告边界

根据开发时查阅的课程《综合实验》课件前两页，验收关注硬件驱动交互、USB 摄像头采集、结果可视化和姓名学号展示，全汉化为加分项。课件未规定具体帧率。项目自定目标为预览 ≥15 帧/秒、检测 ≥10 次/秒。旧版预览偶尔达到目标，检测频率低于目标。现有证据支持旧版基本功能演示，新版整体验收待现场确认。

写报告时将新版中文显示、双人署名、四键映射及各档稳定性能（尤其 SCRFD 160 和 640）列为待核验项。需要现场截图时标注待补，注明应拍摄的画面。可按源码绘制流程图，并标明图的依据。样图、示意图和实机截图各自注明来源。

## 原设备复现步骤

仅在具备原设备时使用。原 Windows 主机用 Xshell 已配置会话 `C:\Users\cuixi\AppData\Roaming\NetSarang\Xshell\Sessions\ssh.xsh` 连接实验箱。退出旧程序，将交付包上传至 `/home/uptech/` 后执行以下命令。关闭实时界面后再执行最后一行静态测试。

```sh
cd /home/uptech
tar xzf imx6-face.tar.gz
chmod +x face_qt_camera face_model_smoke-arm
./face_qt_camera
./face_model_smoke-arm scrfd models/sample.jpg models 160
```

## 仓库协作

综合实验项目代码放在本仓库。Windows Python 环境优先使用 uv。主机每轮开发结束自动提交本轮代码，纯报告、方案等文字修改可免提交。
