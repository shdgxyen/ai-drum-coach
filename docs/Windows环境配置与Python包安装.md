# AI 鼓姿挑战器：Windows 环境配置与 Python 包安装

> 适用系统：Windows 10 / Windows 11 64 位  
> 推荐解释器：CPython 3.11 x64  
> 适用对象：第一次配置 Python 项目的学生

这份文档完成三件事：

1. 在 Windows 上建立与项目隔离的 Python 环境。
2. 安装游戏、测试、摄像头关键点识别和串口 IMU 所需的包。
3. 分别验证 Pygame、摄像头、MediaPipe、COM 串口和项目 Demo。

摄像头关键点识别和 IMU 鼓棒姿态检测都是本项目的正式组成部分，不是可以删掉的“演示附加项”。建议先分别跑通，再接入同一个游戏流程。

---

## 1. 安装前准备

需要准备：

- Windows 10 或 Windows 11 64 位电脑。
- 能正常使用的 USB 摄像头或笔记本内置摄像头。
- 如果接硬件：ESP32、数据 USB 线和已固定在鼓棒/手腕上的 IMU。
- 稳定网络，用于第一次安装 Python 包和下载 MediaPipe 模型。
- 解压后的项目文件夹。

建议把项目放在短路径，例如：

```text
C:\ai-drum-coach
```

先不要放到压缩包内部运行，也尽量避开 OneDrive 同步目录、超长路径和权限受限目录。

---

## 2. 安装 CPython 3.11 x64

推荐使用 Python.org 的 CPython 3.11 64 位安装程序。Python 3.11.9 是 Python 3.11 系列最后一个提供常规 Windows 二进制安装程序的版本：

- [Python 3.11.9 官方下载页](https://www.python.org/downloads/release/python-3119/)
- [Python 3.11 在 Windows 上的官方使用说明](https://docs.python.org/3.11/using/windows.html)

在下载页选择 **Windows installer (64-bit)**。安装时建议：

1. 勾选 **Install launcher for all users (recommended)**。
2. 可以勾选 **Add python.exe to PATH**。
3. 保留 `pip` 和 `py launcher`。
4. 选择 64 位版本，不要安装 32 位版本。

项目命令优先使用 `py -3.11` 指定解释器，所以即使 `python` 没有加入 PATH，也仍可正常创建环境。

安装后重新打开 PowerShell，执行：

```powershell
py --list
py -3.11 --version
py -3.11 -c "import platform, sys; print(sys.version); print(platform.architecture()); print(sys.executable)"
py -3.11 -m pip --version
```

应看到：

- Python 版本以 `3.11` 开头。
- 架构为 `64bit`。
- `pip` 路径属于 Python 3.11。

---

## 3. 打开项目目录

在文件资源管理器中进入项目目录，在地址栏输入 `powershell` 后回车；也可以手动执行：

```powershell
cd C:\ai-drum-coach
```

检查当前位置：

```powershell
Get-Location
Get-ChildItem
```

目录中应该能看到 `pyproject.toml`、`requirements.txt`、`drumcoach`、`examples` 和 `config`。

---

## 4. 创建并激活虚拟环境

虚拟环境会把这个项目的包和电脑上其他 Python 项目隔离开。官方说明见 [Python venv 文档](https://docs.python.org/3.11/library/venv.html)。

创建环境：

```powershell
py -3.11 -m venv .venv
```

### 4.1 PowerShell 激活

```powershell
.\.venv\Scripts\Activate.ps1
```

激活后，命令提示符开头通常会显示 `(.venv)`。

### 4.2 CMD 激活

如果使用“命令提示符”而不是 PowerShell：

```bat
cd /d C:\ai-drum-coach
.venv\Scripts\activate.bat
```

CMD 的 `cd /d` 会同时切换盘符和目录；例如项目在 D 盘时改成 `cd /d D:\ai-drum-coach`。激活后的安装、测试和运行命令与 PowerShell 相同。

### 4.3 PowerShell 禁止脚本时

如果出现“无法加载 Activate.ps1，因为在此系统上禁止运行脚本”，可只为当前 PowerShell 窗口临时放行：

```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
.\.venv\Scripts\Activate.ps1
```

关闭该 PowerShell 窗口后设置自动失效，不会长期修改电脑策略。

如果学校电脑不允许修改执行策略，可以不激活，所有命令改用：

```powershell
.\.venv\Scripts\python.exe -m pip --version
.\.venv\Scripts\python.exe -m drumcoach --help
```

### 4.4 确认当前解释器

```powershell
python -c "import sys; print(sys.executable); print(sys.version)"
where.exe python
```

第一条路径应指向项目中的 `.venv\Scripts\python.exe`。

---

## 5. 安装 Python 包

先升级安装工具：

```powershell
python -m pip install --upgrade pip setuptools wheel
```

始终写 `python -m pip`，这样包一定会进入当前虚拟环境。

### 5.1 基础游戏组

```powershell
python -m pip install -r requirements.txt
```

基础组包含：

- `pygame-ce==2.5.7`：游戏窗口、按键、绘图。安装名是 `pygame-ce`，代码仍然写 `import pygame`。
- `PyYAML`：读取曲谱和设置。
- `pyserial`：读取 ESP32 的 JSON Lines 串口数据。

### 5.2 摄像头与关键点识别组

```powershell
python -m pip install -r requirements-vision.txt
```

视觉组固定为：

- `NumPy>=2,<3`：图像数组和数值运算。
- `mediapipe==0.10.35`：使用当前 MediaPipe Tasks API。
- `opencv-contrib-python==4.13.0.92`：提供 `cv2`、摄像头和绘图能力。

OpenCV 4.13 在 Python 3.9 及以上要求 NumPy 2，因此不要把 NumPy 降回 1.x。这里固定 OpenCV 4.13，也是为了避免 pip 自动选择新的 OpenCV 5 而产生兼容冲突。

非常重要：`opencv-python`、`opencv-contrib-python`、`opencv-python-headless` 和 `opencv-contrib-python-headless` 都会提供同名的 `cv2`。一个虚拟环境中只能保留一种。本项目保留 `opencv-contrib-python`，不要再安装其他三种。

OpenCV 官方 wheel 说明也明确要求同一环境只选择一个包，见 [opencv-contrib-python 的 PyPI 说明](https://pypi.org/project/opencv-contrib-python/)。

### 5.3 测试开发组

```powershell
python -m pip install -r requirements-dev.txt
```

该组安装 `pytest`，供学生验证节奏、评分、串口解析和姿态算法。

### 5.4 检查依赖

```powershell
python -m pip check
python -m pip list
python -m pip list | findstr /I "opencv"
```

最后一条正常情况下只应看到：

```text
opencv-contrib-python  4.13.0.92
```

---

## 6. 验证每个关键包

### 6.1 Python、Pygame 和串口

```powershell
python -c "import sys, pygame, serial; print('Python:', sys.version); print('pygame-ce:', pygame.version.ver); print('pyserial:', serial.VERSION)"
```

### 6.2 OpenCV 与 MediaPipe

```powershell
python -c "import cv2, mediapipe as mp, numpy as np; print('OpenCV:', cv2.__version__); print('MediaPipe:', mp.__version__); print('NumPy:', np.__version__); print('Tasks API:', hasattr(mp, 'tasks'))"
```

期望版本：

```text
OpenCV: 4.13.0
MediaPipe: 0.10.35
NumPy: 2.x
Tasks API: True
```

MediaPipe 官方资料：

- [MediaPipe Python 环境配置](https://ai.google.dev/edge/mediapipe/solutions/setup_python)
- [Pose Landmarker Python 指南](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/python)

本项目使用 `mp.tasks.vision.PoseLandmarker` 和 `RunningMode.VIDEO`，不是旧版 `mp.solutions.pose`。

---

## 7. 下载姿态模型

MediaPipe Tasks 需要一个 `.task` 模型文件。项目脚本会从 Google 官方模型地址下载 Pose Landmarker Lite，先写临时文件，完整下载后再原子替换目标文件：

```powershell
python scripts\download_models.py
```

默认输出：

```text
models\pose_landmarker_lite.task
```

检查：

```powershell
Get-Item .\models\pose_landmarker_lite.task
```

如果网络中断，脚本不会把半截文件当成模型。网络恢复后重新运行即可。确实要覆盖已有模型时：

```powershell
python scripts\download_models.py --force
```

---

## 8. 检查摄像头与关键点识别

先关闭微信、腾讯会议、浏览器网页等可能占用摄像头的程序。

探测摄像头编号：

```powershell
python examples\pose_keypoints_demo.py --list-cameras
```

运行 0 号摄像头：

```powershell
python examples\pose_keypoints_demo.py --camera 0
```

如果内置摄像头是 0、USB 摄像头是 1：

```powershell
python examples\pose_keypoints_demo.py --camera 1
```

Windows 上打开失败或画面黑屏时可试 DirectShow：

```powershell
python examples\pose_keypoints_demo.py --camera 0 --backend dshow
```

画面中应出现身体骨架和左右手腕坐标。按 `Q` 或 `Esc` 退出。

`--backend` 是独立摄像头 Demo 的参数；当前主程序只接收 `--camera INDEX` 和 `--pose-model TASK`，不要把 `--backend` 传给 `python -m drumcoach`。

独立示例通过后，可让主游戏同时识别关键点：

```powershell
python -m drumcoach --mode keyboard --camera 0
```

主游戏底部会显示 `CAM: POSE / NO POSE`，每次击打日志会记录左右手腕坐标、可见度和视觉时间戳。需要指定其他模型时使用 `--pose-model 路径.task`。

---

## 9. 检查 IMU 鼓棒姿态算法

### 9.1 不接硬件：读取离线 JSONL

```powershell
python examples\imu_posture_demo.py
```

示例文件包含一次正常动作和一次明显翻腕，预期依次输出：

```text
grade=OK
grade=FLIP, severity=STRONG
```

查看每一条 IMU 数据：

```powershell
python examples\imu_posture_demo.py --verbose
```

改变阈值做实验：

```powershell
python examples\imu_posture_demo.py --flip-threshold 30 --strong-threshold 40
```

### 9.2 接 ESP32：查找 COM 口

pySerial 官方工具文档见 [pySerial 端口与 miniterm 工具](https://pyserial.readthedocs.io/en/latest/tools.html)，串口 API 见 [pySerial 文档](https://pyserial.readthedocs.io/en/latest/pyserial.html)。

列出端口：

```powershell
python -m serial.tools.list_ports -v
```

插拔 ESP32 前后各执行一次，新增的 `COMx` 通常就是设备端口。

直接观察原始数据：

```powershell
python -m serial.tools.miniterm COM3 115200
```

按 `Ctrl+]` 退出 miniterm。正常数据每行是一个完整 JSON，例如：

```json
{"type":"imu","ts_ms":123460,"roll":12.3,"pitch":-4.1,"yaw":81.2,"gx":10.5,"gy":-2.1,"gz":120.4,"ax":0.01,"ay":0.02,"az":0.98}
{"type":"hit","ts_ms":123500,"pad":"center","peak":1820}
```

关闭 miniterm 后再运行姿态 Demo，同一个 COM 口不能同时被两个程序占用：

```powershell
python examples\imu_posture_demo.py --port COM3
```

---

## 10. 运行游戏和测试

键盘模式：

```powershell
python -m drumcoach --mode keyboard --bpm 100
```

模拟器模式：

```powershell
python -m drumcoach --mode simulator --bpm 100
```

读取曲谱：

```powershell
python -m drumcoach --mode keyboard --chart config\demo_chart.yaml
```

串口模式：

```powershell
python -m drumcoach --mode serial --port COM3
```

串口、IMU 与摄像头同时启用：

```powershell
python -m drumcoach --mode serial --port COM3 --camera 0
```

串口回合的倒计时不是空等：程序会保留倒计时末尾的 IMU 样本，使第 0 拍也能使用配置的击打前 300 ms 姿态窗口。这要求 ESP32 在倒计时期间就持续发送 `imu` JSONL，而不是等到第一次击打才开始发送。

这条命令由同一个主程序同时占用摄像头和 `COM3`：串口负责 hit/IMU，摄像头负责 Pose 关键点。运行前必须关闭 miniterm、Arduino 串口监视器和 `imu_posture_demo.py --port COM3`，否则它们会抢占同一个 COM 口。主程序使用默认模型 `models\pose_landmarker_lite.task`；自定义模型可追加 `--pose-model "D:\模型\pose_landmarker.task"`。

键盘主要操作：

- `Space`：敲击。
- `1 / 2 / 3`：弱、正常、强力度。
- `F`：切换模拟翻腕。
- `R`：重新开始。
- `Esc`：退出。

运行测试：

```powershell
python -m pytest
```

建议按以下顺序验收：

1. `python -m pytest` 全部通过。
2. 键盘游戏能显示音符并评分。
3. 摄像头 Demo 能显示身体关键点与手腕。
4. 离线 IMU Demo 能区分 `OK` 和 `FLIP`。
5. 串口能持续收到合法 JSONL。
6. 最后再同时接摄像头、IMU 和游戏。

---

## 11. 常见问题

### 11.1 找不到 `py` 或 `python`

先关闭终端再重新打开：

```powershell
where.exe py
where.exe python
py --list
```

如果 `py` 不存在，重新运行 Python.org 安装程序并安装 Python Launcher。若 `python` 打开 Microsoft Store，到“设置 → 应用 → 高级应用设置 → 应用执行别名”，关闭会劫持命令的 `python.exe` / `python3.exe` 别名，然后使用 `py -3.11`。

### 11.2 pip 装到了错误的 Python

不要直接输入 `pip install`。先激活 `.venv`，并始终使用：

```powershell
python -m pip --version
python -c "import sys; print(sys.executable)"
```

两条路径都应位于项目的 `.venv` 中。

### 11.3 `No matching distribution found for mediapipe`

最常见原因是 Python 版本或架构错误。检查：

```powershell
python --version
python -c "import platform; print(platform.architecture())"
python -m pip install --upgrade pip
```

本项目统一使用 CPython 3.11 x64。

### 11.4 OpenCV 包冲突

检查：

```powershell
python -m pip list | findstr /I "opencv"
```

如果出现两种或更多 OpenCV wheel，清理后只重装项目视觉组：

```powershell
python -m pip uninstall -y opencv-python opencv-python-headless opencv-contrib-python opencv-contrib-python-headless
python -m pip install -r requirements-vision.txt
python -m pip check
```

不要尝试同时安装 `opencv-python` 和 `opencv-contrib-python`。

### 11.5 `ImportError: DLL load failed`

先安装或修复 Microsoft Visual C++ 2015–2022 x64 运行库：

- [Microsoft 最新 Visual C++ Redistributable 说明](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)

重启电脑后再验证 `import cv2`。不要从不明 DLL 下载网站单独复制 DLL。

### 11.6 Windows N 版本无法打开摄像头或导入视频组件

Windows N 缺少部分媒体组件。到“设置 → 应用 → 可选功能”安装 Media Feature Pack，然后重启：

- [Microsoft：Windows N 的 Media Feature Pack](https://support.microsoft.com/en-us/windows/media-feature-pack-for-windows-n-8622b390-4ce6-43c9-9b42-549e5328e407)

### 11.7 摄像头打不开、画面黑或编号错误

依次检查：

1. “设置 → 隐私和安全性 → 摄像头”允许桌面应用访问。
2. 关闭微信、会议软件、相机应用和占用摄像头的浏览器页面。
3. 执行 `--list-cameras`。
4. 尝试 `--camera 1`、`--camera 2`。
5. 尝试 `--backend dshow`。
6. USB 摄像头换一个 USB 口。

### 11.8 找不到 `.task` 模型

从项目根目录执行：

```powershell
python scripts\download_models.py
python examples\pose_keypoints_demo.py --camera 0
```

不要把模型改名成 `.txt`，也不要把网页错误内容保存为 `.task`。

### 11.9 `COM3: Access is denied`

关闭所有占用该端口的软件，尤其是 Arduino 串口监视器、PlatformIO、miniterm 和另一个游戏进程。拔插设备后重新执行：

```powershell
python -m serial.tools.list_ports -v
```

如果端口完全不出现，先确认 USB 线支持数据，再从开发板/USB 转串口芯片厂商的官方网站安装对应驱动。

### 11.10 串口有乱码或 JSON 被拆行

- PC 和 ESP32 两端都使用 `115200` 波特率。
- 每条消息必须是一行完整 UTF-8 JSON，并以换行符结束。
- 不要把调试文字混进 JSON 行。
- `ts_ms` 必须是单调递增的非负毫秒值。

---

## 12. 一次性最短命令清单

在全新 PowerShell 中：

```powershell
cd C:\ai-drum-coach
py -3.11 -m venv .venv
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python -m pip install -r requirements-vision.txt
python -m pip install -r requirements-dev.txt
python -m pip check
python scripts\download_models.py
python -m pytest
python examples\imu_posture_demo.py
python examples\pose_keypoints_demo.py --list-cameras
python examples\pose_keypoints_demo.py --camera 0
python -m drumcoach --mode keyboard --bpm 100
```

有 ESP32 后再执行联合验收：

```powershell
python -m serial.tools.list_ports -v
python -m drumcoach --mode serial --port COM3 --camera 0
```

如果这些步骤全部通过，Windows 学生电脑的基础游戏、摄像头关键点识别、IMU 姿态算法和开发测试环境就已经配置完成。`COM3` 和摄像头编号 `0` 都要按学生电脑的实际探测结果替换。
