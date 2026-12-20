# IMX6 下位机最简运行指南

## 1. 需要传输的文件

在下位机建立目录：

```sh
mkdir -p /root/face_model_smoke/models
```

传输以下文件：

```
my_test/artifacts/face_model_smoke-arm
my_test/models/scrfd_500m.ncnn.param
my_test/models/scrfd_500m.ncnn.bin
my_test/models/yunet_2023mar.ncnn.param
my_test/models/yunet_2023mar.ncnn.bin
my_test/models/sample.jpg
```

下位机目录应为：

```
/root/face_model_smoke/
├── face_model_smoke
└── models/
    ├── sample.jpg
    ├── scrfd_500m.ncnn.param
    ├── scrfd_500m.ncnn.bin
    ├── yunet_2023mar.ncnn.param
    └── yunet_2023mar.ncnn.bin
```

如果使用 SSH 从主机传输，可执行：

```powershell
scp .\my_test\artifacts\face_model_smoke-arm root@<下位机IP>:/root/face_model_smoke/face_model_smoke
scp .\my_test\models\*.param root@<下位机IP>:/root/face_model_smoke/models/
scp .\my_test\models\*.bin root@<下位机IP>:/root/face_model_smoke/models/
scp .\my_test\models\sample.jpg root@<下位机IP>:/root/face_model_smoke/models/
```

## 2. 设置权限

在下位机执行：

```sh
cd /root/face_model_smoke
chmod +x face_model_smoke
```

## 3. 运行 SCRFD

SCRFD 使用 320 输入尺寸时速度较快：

```sh
cd /root/face_model_smoke
./face_model_smoke scrfd models/sample.jpg models 320
```

也可以使用 640 输入尺寸：

```sh
./face_model_smoke scrfd models/sample.jpg models 640
```

## 4. 运行 YuNet

```sh
cd /root/face_model_smoke
./face_model_smoke yunet models/sample.jpg models
```

## 5. 结果判断

正常运行时会输出类似内容：

```
model=scrfd input=320 faces=...
model=yunet input=640 faces=...
```

后续每一行是一个检测框：

```
x,y,width,height,score
```

如果提示找不到动态库，先执行：

```sh
export LD_LIBRARY_PATH=/usr/lib:/usr/local/lib:$LD_LIBRARY_PATH
```

然后重新运行命令。若实验箱已有课程示范程序使用的 ncnn 库，也可将该库所在目录加入 `LD_LIBRARY_PATH`。

## 6. 当前限制

该程序是静态图片冒烟程序，只用于确认 ARM 交叉编译、ncnn 模型加载和推理链路。它还没有接入 USB 摄像头、Qt 界面和按键驱动。

