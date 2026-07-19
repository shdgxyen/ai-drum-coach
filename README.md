# AI Drum Coach / AI 鼓姿挑战器

这是一个可直接演示的 Python MVP：音符在 Pygame 窗口中下落，系统同时判断击打节奏、力度和翻腕姿势，并保存每次训练日志。无摄像头、无 ESP32 时也能使用键盘完成整轮练习。

当前 MVP 包含：

- 32 拍自动曲谱或 YAML 曲谱；
- `PERFECT / GOOD / OK / MISS` 节奏判定；
- `WEAK / NORMAL / STRONG` 力度模拟和 `FLIP` 翻腕模拟；
- 分数、Combo、最近 5 次结果和训练结算页；
- 键盘、自动模拟器、ESP32 JSON Lines 串口三种输入模式；
- 每轮 JSONL 事件日志和 JSON 汇总报告；
- 串口 IMU 窗口分析的真实翻腕判定、复用同一串口的 RGB 灯反馈，以及 MediaPipe 摄像头关键点与 HSV 鼓槌轨迹。

## 快速开始

建议在虚拟环境内安装：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m drumcoach --mode keyboard --bpm 100
```

macOS 上如果使用 Python 3.14，项目依赖的是 `pygame-ce`，它保持标准的 `import pygame` API，同时提供 Python 3.14 预编译 wheel。不要把它换成缺少对应 wheel 的 `pygame==2.6.1`，否则可能会遇到 `SDL.h not found`。

### Windows 学生快速启动

推荐从 [Python 官网](https://www.python.org/downloads/) 安装 **Python 3.11 x64**，安装时勾选 `Add Python to PATH`。在 PowerShell 中进入项目目录后执行：

```powershell
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m drumcoach --mode keyboard --bpm 100
```

如果学校电脑不允许修改 PowerShell 策略，可在 `cmd.exe` 中改用：

```bat
.venv\Scripts\activate.bat
python -m drumcoach --mode keyboard --bpm 100
```

## 键盘操作

| 按键 | 作用 |
|---|---|
| `Space` | 模拟一次击打 |
| `1` | 下一次力度为弱 `WEAK` |
| `2` | 下一次力度为正常 `NORMAL` |
| `3` | 下一次力度为强 `STRONG` |
| `F` | 切换模拟翻腕 `FLIP / OK` |
| `R` | 结算当前回合并重新开始 |
| `Esc` | 保存当前汇总并退出 |

灯光/界面颜色优先级为 `MISS > FLIP > 力度异常 > 节奏等级`：红色为错拍，紫色为翻腕，蓝色为太轻，橙色为太重，绿色为正确。

## 运行模式

```bash
# 键盘模拟，指定 BPM
python -m drumcoach --mode keyboard --bpm 100

# 读取 YAML 曲谱（曲谱内含 BPM）
python -m drumcoach --mode keyboard --chart config/demo_chart.yaml

# 自动在每个节拍击打，用于无人演示
python -m drumcoach --mode simulator --bpm 100

# Windows ESP32
python -m drumcoach --mode serial --port COM3

# Linux ESP32
python -m drumcoach --mode serial --port /dev/ttyUSB0

# macOS ESP32（端口名以实际设备为准）
python -m drumcoach --mode serial --port /dev/cu.usbmodem101
```

完整参数：

```bash
python -m drumcoach --help
```

- `--log-dir DIR` 修改日志目录，默认为 `data/logs`。
- `--debug` 显示运行细节，并在异常时保留完整堆栈。
- `--camera 0` 在主游戏中启用 MediaPipe Pose 关键点；击打日志会附带左右手腕坐标与可见度。先安装 `requirements-vision.txt` 并运行 `python scripts/download_models.py`。
- `--pose-model models/pose_landmarker_lite.task` 可指定 Pose Landmarker 模型；通常使用默认路径即可。
- 使用 `--chart` 时由曲谱决定时间轴，因此不能同时传入 `--bpm`。

## 曲谱格式

```yaml
name: basic_4_4
bpm: 100
beats_per_bar: 4
note_unit: quarter
notes:
  - time_ms: 0
    lane: center
    accent: true
  - time_ms: 600
    lane: center
    accent: false
```

没有传入 `--chart` 时，程序按 `60000 / BPM` 的间隔生成 32 个四分音符。时间统一使用回合相对毫秒，不使用系统墙上时间。

## ESP32 串口协议

串口默认为 `115200` baud、UTF-8 JSON Lines，每行一条消息：

```json
{"type":"hit","ts_ms":123456,"pad":"center","peak":1820}
{"type":"imu","ts_ms":123460,"roll":12.3,"pitch":-4.1,"gx":10.5,"gz":120.4}
{"type":"status","ts_ms":123500,"message":"ready"}
```

串口中的无效 JSON、不完整字段或短暂断开不会让游戏主循环崩溃；界面底部会显示当前输入错误。

串口模式会把 ESP32 uptime 时间映射到当前游戏时间轴。收到 hit 后，界面等待配置的击打后 IMU 窗口（默认 100 ms），再联合击打前 300 ms 样本计算 roll 角变化；默认超过 25° 判为 `FLIP`、超过 35° 标为严重翻腕，`gx/gz` 峰值超过 250°/s 也会触发翻腕。倒计时期间的 IMU 预动作样本会保留在 ESP32 原始时间轴上，所以第 0 拍也有完整的击打前窗口。没有足够 IMU 样本时返回 `UNKNOWN`，不会伪造翻腕结论。日志另外保存 roll 变化、角速度峰值、样本数和严重程度。

每个判定完成后，PC 会通过同一个串口连接向 ESP32 发送 LED JSONL，无需二次打开 COM/TTY 端口：

```json
{"cmd":"led","color":"green","effect":"flash","duration_ms":120,"reason":"perfect"}
```

`FLIP` 使用紫色 pulse，连击达到 10 且当次为 `PERFECT/GOOD` 时使用 rainbow，其余结果按判定颜色 flash。LED 写入失败只在界面提示，不会中断游戏或日志。

## 训练日志

每轮会生成两个文件：

```text
data/logs/session_YYYYMMDD_HHMMSS_events.jsonl
data/logs/session_YYYYMMDD_HHMMSS_summary.json
```

JSONL 逐次保存音符、击打时间、节奏误差、力度、姿势、颜色、Combo 和得分增量；summary 包含总分、最高 Combo、各类次数、平均节奏误差和改进建议。日志实时 flush，汇总文件采用原子替换写入。

## 开发验证

`requirements.txt` 只安装主游戏所需的基础依赖。开发测试或完整视觉功能可按需求安装额外组：

```bash
python -m pip install -e ".[dev]"
python -m pip install -e ".[vision]"
```

`vision` 组统一使用 `opencv-contrib-python`，请勿再同时安装 `opencv-python`，两种 `cv2` 发行版同时存在会产生文件冲突。

```bash
python -m pip install -r requirements-vision.txt
python scripts/download_models.py
python examples/pose_keypoints_demo.py --camera 0
python -m drumcoach --mode keyboard --camera 0
```

独立示例适合学生观察骨架画面；主游戏会在后台持续识别关键点，并把手腕数据写入每次击打日志。

```bash
python -m compileall drumcoach
pytest
```

核心判定、计分和会话都是纯 Python 逻辑，可以在无图形界面、无串口、无摄像头的环境中测试。Pygame 层另外提供可注入时钟与最大帧数，用于可重复的无头验证。

## 代码结构

```text
drumcoach/game/       曲谱、节奏判定、计分、回合状态
drumcoach/sensors/    键盘、模拟器、串口输入
drumcoach/analysis/   力度、姿态、轨迹和融合规则
drumcoach/feedback/   颜色与 RGB 灯接口
drumcoach/vision/     摄像头、MediaPipe 关键点和鼓槌颜色轨迹
drumcoach/ui/         Pygame 下落音符界面
drumcoach/dataio/     稳定数据结构与日志
config/               参数和演示曲谱
```

详细产品、算法、硬件和里程碑设计见 [ai_drum_coach_spec.md](ai_drum_coach_spec.md)。
