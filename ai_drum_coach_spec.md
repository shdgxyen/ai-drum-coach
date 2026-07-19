# AI 鼓姿挑战器：多模态鼓击训练游戏项目规格文档

> 面向 Codex 的开发说明：请优先搭建一个可运行的 Python MVP。第一版不要依赖真实硬件，先用键盘模拟敲击、模拟 IMU、模拟力度，把游戏流程、评分逻辑、数据结构和接口跑通。后续再接入 ESP32 串口、压电片、MPU6050、RGB 灯带和摄像头。

---

## 1. 项目定位

本项目是一个面向青少年科创展示的 **AI 鼓姿挑战器**，形式上类似“太鼓达人”或音乐节奏挑战游戏，但它不只判断是否敲中节奏，还要判断敲鼓动作是否规范。

核心概念：

> 音符来了 → 学生敲鼓 → 系统判断节奏、力度、姿势、轨迹 → 正确亮绿灯，错误给颜色提示和分数反馈。

项目口号：

> 打对节奏不够，还要打得标准。

正式项目名称可用：

**基于多模态感知与游戏化反馈的青少年架子鼓动作训练系统**

展示名称可用：

**AI Drum Coach / AI 鼓姿挑战器 / 智能鼓姿挑战器**

---

## 2. 项目目标

系统需要识别和反馈以下内容：

1. **节奏是否正确**  
   判断学生是否在音符到达判定线附近敲击。

2. **力度是否合适**  
   通过压电片峰值估算相对力度，判断太轻、正常、太重、波动过大。

3. **动作是否规范**  
   重点识别是否翻腕，也可扩展抬手过高、轨迹偏外、回弹不足等问题。

4. **轨迹是否接近标准**  
   通过摄像头追踪手腕关键点或鼓槌彩色标记，绘制轨迹并计算相似度。

5. **游戏化即时反馈**  
   通过屏幕、RGB 灯、蜂鸣器等方式给出 Perfect / Good / Miss / 翻腕 / 力度异常等反馈。

---

## 3. 推荐整体方案

建议使用“视觉 + 传感器 + 游戏反馈”的多模态架构。

### 3.1 硬件输入

| 模块 | 作用 |
|---|---|
| USB 摄像头 | 识别手腕轨迹、鼓槌轨迹、姿态关键点 |
| 鼓槌彩色标记 | 用 OpenCV 追踪鼓槌头或鼓槌末端轨迹 |
| 压电陶瓷片 | 检测敲击时间点和相对力度 |
| MPU6050 / BNO055 / ICM-20948 | 检测手腕旋转、角速度、翻腕 |
| ESP32 | 采集压电片和 IMU 数据，通过串口或蓝牙发送给电脑 |

### 3.2 软件输出

| 输出 | 说明 |
|---|---|
| Pygame 游戏界面 | 下落音符、判定线、分数、Combo、错误提示 |
| RGB 灯带 / 灯环 | 正确亮绿，错拍亮红，翻腕亮紫，力度异常亮蓝/橙 |
| 数据日志 | 保存每次敲击的时间、力度、姿势、评分、错误原因 |
| 训练报告 | 一轮结束后显示得分、Miss 次数、翻腕次数、力度问题等 |

---

## 4. MVP 第一版范围

Codex 第一版请只实现 **PC 端可运行 MVP**，不要等硬件完成。

### 4.1 第一版必须实现

1. Pygame 界面显示下落音符。
2. 空格键模拟敲击。
3. 按键模拟力度：弱 / 正常 / 强。
4. 按键模拟是否翻腕。
5. 根据节奏窗口判断 Perfect / Good / OK / Miss。
6. 结合力度和姿势输出灯光颜色逻辑。
7. 显示分数、Combo、当前反馈。
8. 每次敲击保存到 CSV 或 JSONL 日志。
9. 预留串口输入接口，后续接 ESP32。
10. 预留摄像头轨迹接口，后续接 OpenCV / MediaPipe。

### 4.2 第一版暂不强制实现

1. 不强制接真实摄像头。
2. 不强制接真实 ESP32。
3. 不强制训练机器学习模型。
4. 不强制实现完整曲库。
5. 不强制实现复杂姿态识别。

第一版重点是：**游戏主循环 + 判定逻辑 + 模块化接口 + 日志系统**。

---

## 5. 技术栈建议

第一版建议使用 Python。

```txt
Python 3.10+
pygame
opencv-python
numpy
pandas
pyserial
pyyaml
pytest
```

可选：

```txt
mediapipe
scikit-learn
matplotlib
```

其中：

| 技术 | 用途 |
|---|---|
| pygame | 做音乐游戏界面、下落音符、分数显示 |
| pyserial | 读取 ESP32 串口数据 |
| opencv-python | 摄像头读取、颜色追踪、轨迹绘制 |
| mediapipe | 后续做人体姿态关键点和手部关键点 |
| numpy / pandas | 数据处理、日志分析 |
| scikit-learn | 后续训练动作分类模型 |
| pytest | 测试节奏判定、评分逻辑、串口解析 |

---

## 6. 推荐目录结构

Codex 请按下面结构搭建项目：

```txt
ai-drum-coach/
  README.md
  requirements.txt
  pyproject.toml                 # 可选
  config/
    settings.yaml
    demo_chart.yaml
  data/
    logs/
    samples/
  drumcoach/
    __init__.py
    __main__.py
    app.py
    config.py
    game/
      __init__.py
      chart.py
      judgement.py
      scoring.py
      session.py
    sensors/
      __init__.py
      base.py
      keyboard_source.py
      serial_source.py
      simulator.py
    vision/
      __init__.py
      camera.py
      color_tracker.py
      pose_tracker.py
    analysis/
      __init__.py
      force.py
      posture.py
      trajectory.py
      fusion.py
    feedback/
      __init__.py
      led.py
      serial_led.py
      colors.py
    ui/
      __init__.py
      pygame_app.py
      widgets.py
    dataio/
      __init__.py
      logger.py
      schema.py
  tests/
    test_judgement.py
    test_scoring.py
    test_serial_parse.py
```

---

## 7. 运行方式设计

第一版需要支持以下命令：

```bash
pip install -r requirements.txt
python -m drumcoach --mode keyboard --bpm 100
python -m drumcoach --mode keyboard --chart config/demo_chart.yaml
python -m drumcoach --mode serial --port COM3
python -m drumcoach --mode serial --port /dev/ttyUSB0
```

建议参数：

```txt
--mode keyboard|serial|simulator
--bpm 100
--chart config/demo_chart.yaml
--port COM3
--camera 0
--log-dir data/logs
--debug
```

---

## 8. 游戏逻辑

### 8.1 基本流程

```txt
启动程序
  ↓
加载配置和曲谱
  ↓
初始化输入源：键盘 / 串口 / 模拟器
  ↓
初始化 UI：下落音符、判定线、分数面板
  ↓
游戏时间轴开始
  ↓
音符按时间下落
  ↓
检测到敲击事件
  ↓
找到最近未判定音符
  ↓
计算节奏误差 dt_ms
  ↓
判断力度是否合适
  ↓
判断姿势是否正确，尤其是否翻腕
  ↓
融合结果：Perfect / Good / OK / Miss / Flip / Weak / Strong
  ↓
屏幕显示结果，RGB 灯给出颜色反馈
  ↓
保存日志
  ↓
一轮结束后生成训练报告
```

### 8.2 节奏判定窗口

初始判定标准建议如下：

| 时间误差 | 评价 | 基础分 |
|---:|---|---:|
| 0–50 ms | Perfect | 100 |
| 50–100 ms | Good | 80 |
| 100–150 ms | OK | 60 |
| >150 ms | Miss | 0 |

注意：

- `dt_ms = actual_hit_time_ms - note_time_ms`
- `dt_ms < 0` 表示敲早了。
- `dt_ms > 0` 表示敲晚了。
- 超过最大窗口还没有敲击，则该音符判定为 Miss。

### 8.3 灯光反馈规则

| 情况 | 颜色 | 屏幕提示 |
|---|---|---|
| 节奏准 + 姿势正确 + 力度合适 | 绿色 | Perfect / Good |
| 节奏基本准，但动作有小问题 | 黄色 | OK / 注意动作 |
| 错拍 / 漏拍 | 红色 | Miss / Too Early / Too Late |
| 节奏对但翻腕 | 紫色 | 节奏正确，但检测到翻腕 |
| 力度太轻 | 蓝色 | Too Weak |
| 力度太重 | 橙色 | Too Strong |
| 连续正确 | 彩虹 | Combo xN |

融合优先级建议：

```txt
Miss > Flip > Force Error > OK > Good > Perfect
```

也就是说：

```txt
如果节奏 Miss：红灯
否则如果翻腕：紫灯
否则如果力度太轻：蓝灯
否则如果力度太重：橙灯
否则如果节奏 Perfect 或 Good：绿灯
否则：黄灯
```

---

## 9. 曲谱格式

第一版可以用 YAML 或 JSON 定义练习谱。

### 9.1 YAML 示例

```yaml
name: basic_4_4
bpm: 100
beats_per_bar: 4
note_unit: quarter
notes:
  - time_ms: 0
    lane: center
    accent: false
  - time_ms: 600
    lane: center
    accent: false
  - time_ms: 1200
    lane: center
    accent: true
  - time_ms: 1800
    lane: center
    accent: false
  - time_ms: 2400
    lane: center
    accent: false
```

### 9.2 自动生成简单节奏

如果没有曲谱文件，可以根据 BPM 自动生成。

```python
interval_ms = 60000 / bpm
note_times = [i * interval_ms for i in range(note_count)]
```

第一版可以先生成 32 个四分音符。

---

## 10. 数据事件设计

### 10.1 HitEvent

每次敲击生成一个事件。

```python
@dataclass
class HitEvent:
    ts_ms: int
    source: str                  # keyboard / serial / simulator
    pad: str = "center"
    peak: float | None = None     # 压电片峰值或模拟力度
    force_level: str | None = None # weak / normal / strong
    raw: dict | None = None
```

### 10.2 ImuEvent

IMU 事件用于识别翻腕和手腕角速度。

```python
@dataclass
class ImuEvent:
    ts_ms: int
    roll: float | None = None
    pitch: float | None = None
    yaw: float | None = None
    gx: float | None = None
    gy: float | None = None
    gz: float | None = None
    ax: float | None = None
    ay: float | None = None
    az: float | None = None
    raw: dict | None = None
```

### 10.3 JudgementResult

```python
@dataclass
class JudgementResult:
    note_id: int | None
    hit_ts_ms: int
    note_ts_ms: int | None
    dt_ms: float | None
    rhythm_grade: str            # PERFECT / GOOD / OK / MISS / EXTRA
    rhythm_score: int
    force_grade: str             # WEAK / NORMAL / STRONG / UNKNOWN
    posture_grade: str           # OK / FLIP / UNKNOWN
    final_grade: str             # PERFECT / GOOD / OK / MISS / FLIP / WEAK / STRONG
    color: str                   # green / yellow / red / purple / blue / orange
    combo: int
    score_delta: int
    message: str
```

---

## 11. 串口协议设计

ESP32 后续通过串口向 PC 发送 JSON Lines，每行一个 JSON。

### 11.1 ESP32 → PC：敲击事件

```json
{"type":"hit","ts_ms":123456,"pad":"center","peak":1820}
```

字段说明：

| 字段 | 说明 |
|---|---|
| type | 固定为 `hit` |
| ts_ms | ESP32 本地毫秒时间 |
| pad | 鼓垫编号，第一版可固定为 center |
| peak | 压电片峰值，用于估计相对力度 |

### 11.2 ESP32 → PC：IMU 事件

```json
{"type":"imu","ts_ms":123460,"roll":12.3,"pitch":-4.1,"yaw":81.2,"gx":10.5,"gy":-2.1,"gz":120.4,"ax":0.01,"ay":0.02,"az":0.98}
```

### 11.3 ESP32 → PC：状态事件

```json
{"type":"status","ts_ms":123500,"message":"ready"}
```

### 11.4 PC → ESP32：灯光反馈

```json
{"cmd":"led","color":"green","effect":"flash","duration_ms":120}
```

```json
{"cmd":"led","color":"purple","effect":"pulse","duration_ms":300,"reason":"flip"}
```

### 11.5 PC → ESP32：节拍器或模式控制

```json
{"cmd":"metronome","bpm":100,"enabled":true}
```

```json
{"cmd":"mode","name":"challenge"}
```

---

## 12. 力度判断逻辑

第一版用模拟值或压电片峰值判断。

### 12.1 标定思路

先记录老师或用户的轻、中、重三档峰值：

```txt
轻：peak_low
中：peak_mid
重：peak_high
```

把峰值归一化：

```python
peak_norm = (peak - peak_min) / (peak_max - peak_min)
```

### 12.2 初始规则

```txt
peak_norm < 0.30：力度太轻
0.30 <= peak_norm <= 0.85：力度正常
peak_norm > 0.85：力度太重
```

配置写入 `settings.yaml`：

```yaml
force:
  peak_min: 100
  peak_max: 3000
  weak_threshold: 0.30
  strong_threshold: 0.85
```

---

## 13. 翻腕判断逻辑

翻腕是本项目重点。第一版用模拟按键，第二版接 IMU。

### 13.1 第一版模拟

键盘按 `F` 切换“本次敲击是否翻腕”。

```txt
F = toggle simulated wrist flip
1 = weak force
2 = normal force
3 = strong force
Space = hit
```

### 13.2 后续 IMU 规则

在每次敲击发生时，截取敲击前后窗口：

```txt
hit_ts_ms - 300ms 到 hit_ts_ms + 100ms
```

计算窗口内 roll 角变化：

```python
roll_delta = max(roll_values) - min(roll_values)
```

初始规则：

```txt
roll_delta > 25°：疑似翻腕
roll_delta > 35°：明显翻腕
```

也可以结合角速度：

```txt
abs(gx) 或 abs(gz) 在击打瞬间出现异常峰值，也可作为翻腕特征
```

配置写入 `settings.yaml`：

```yaml
posture:
  imu_window_before_ms: 300
  imu_window_after_ms: 100
  wrist_flip_roll_delta_deg: 25
  wrist_flip_strong_delta_deg: 35
```

---

## 14. 轨迹识别设计

轨迹识别不是 MVP 第一版必须完成，但需要预留接口。

### 14.1 鼓槌轨迹

推荐在鼓槌末端贴红色、绿色或荧光橙色标记，用 OpenCV 做颜色追踪。

基本流程：

```txt
摄像头读取画面
  ↓
转换 HSV 色彩空间
  ↓
阈值分割彩色标记
  ↓
找到最大轮廓
  ↓
得到标记中心点 x, y
  ↓
保存连续帧轨迹
  ↓
绘制轨迹线
```

接口建议：

```python
class TrajectoryTracker:
    def update_frame(self, frame) -> dict:
        """返回当前轨迹点、速度、是否检测到标记。"""
```

### 14.2 手腕轨迹

后续可以使用 MediaPipe Pose / Hands 获取手腕、肘部、手掌关键点。

可提取特征：

```txt
手腕最高点
手腕最低点
下落速度
回弹速度
肘关节角度
手腕相对前臂角度
击打瞬间手腕角度
轨迹是否偏外
```

### 14.3 轨迹相似度

后续可以用老师示范轨迹作为模板，学生轨迹和模板做相似度比较。

可选方法：

```txt
DTW 动态时间规整
归一化欧氏距离
轨迹包络范围判断
```

第一版可以只保留接口，不实现复杂算法。

---

## 15. 评分系统

建议总分由四部分组成：

```txt
节奏分：40%
动作分：30%
力度分：20%
连击奖励：10%
```

单次敲击评分可简化为：

```python
score_delta = rhythm_score

if posture_grade == "FLIP":
    score_delta *= 0.5

if force_grade in ["WEAK", "STRONG"]:
    score_delta *= 0.8

combo_bonus = min(combo, 20)
score_delta += combo_bonus
```

一轮结束后输出报告：

```txt
本轮得分：83
最高 Combo：18
Perfect：20 次
Good：6 次
OK：3 次
Miss：4 次
翻腕：5 次
力度太轻：3 次
力度太重：2 次
平均节奏误差：42ms
建议：第 8、12、16 拍出现翻腕；后半段节奏有提前趋势。
```

---

## 16. UI 设计

Pygame 第一版界面建议包含：

```txt
顶部：分数、Combo、BPM、模式
中间：下落音符轨道
底部：判定线
右侧：最近一次结果，如 Perfect / Miss / Flip
左下：力度状态
右下：姿势状态
底部小字：按键说明
```

### 16.1 键盘控制

```txt
Space：模拟敲击
1：设置下一次力度为 weak
2：设置下一次力度为 normal
3：设置下一次力度为 strong
F：切换下一次是否模拟翻腕
R：重新开始
Esc：退出
```

### 16.2 颜色约定

```txt
green  = 正确
red    = Miss / 错拍 / 漏拍
purple = 翻腕
blue   = 力度太轻
orange = 力度太重
yellow = 一般 / 小问题
rainbow = 连击奖励
```

---

## 17. 数据日志格式

建议每轮保存两个文件：

```txt
data/logs/session_YYYYMMDD_HHMMSS_events.jsonl
data/logs/session_YYYYMMDD_HHMMSS_summary.json
```

### 17.1 单次敲击日志 JSONL

```json
{"session_id":"20260716_203000","note_id":3,"note_ts_ms":1800,"hit_ts_ms":1838,"dt_ms":38,"rhythm_grade":"PERFECT","peak":1820,"force_grade":"NORMAL","posture_grade":"OK","final_grade":"PERFECT","color":"green","combo":4,"score_delta":104,"message":"Perfect"}
```

### 17.2 总结日志 JSON

```json
{
  "session_id": "20260716_203000",
  "score": 2380,
  "max_combo": 18,
  "counts": {
    "PERFECT": 20,
    "GOOD": 6,
    "OK": 3,
    "MISS": 4,
    "FLIP": 5,
    "WEAK": 3,
    "STRONG": 2
  },
  "avg_abs_dt_ms": 42.5,
  "suggestions": [
    "第 8、12、16 拍出现翻腕",
    "后半段节奏有提前趋势",
    "第二组练习中力度偏弱"
  ]
}
```

---

## 18. 硬件采购清单

### 18.1 核心硬件

| 类别 | 买什么 | 推荐规格 | 数量 | 用途 |
|---|---|---:|---:|---|
| 摄像头 | USB 摄像头 | 1080P，优先 60fps，UVC 免驱 | 1–2 | 拍手腕、鼓槌轨迹 |
| 支架 | 摄像头三脚架 | 可调高度、角度 | 1–2 | 固定拍摄角度 |
| 补光 | LED 补光灯 | 亮度可调 | 1–2 | 减少拖影 |
| 鼓垫 | 架子鼓练习垫 | 8 寸或 12 寸 | 1 | 敲击载体 |
| 鼓棒 | 5A 鼓棒 | 普通木质即可 | 1–2 副 | 测试动作 |
| 标记 | 荧光贴 / 彩色胶带 | 高饱和颜色 | 1 包 | 追踪鼓槌轨迹 |
| 主控 | ESP32 开发板 | Type-C 优先 | 2 | 采集传感器、控制灯光 |
| 压电片 | 压电陶瓷片 | 27mm 或 35mm，带线款 | 5–10 | 敲击时间、相对力度 |
| IMU | MPU6050 GY-521 | 六轴模块 | 2–3 | 翻腕、角速度 |
| 电阻 | 1MΩ | 1/4W | 20 | 压电片泄放 |
| 电阻 | 10kΩ | 1/4W | 20 | 输入保护 / 分压 |
| 保护 | 3.3V 稳压二极管 | 给 ESP32 用 | 10 | 防止压电尖峰 |
| 线材 | 杜邦线 | 公对公、公对母、母对母 | 各 1 包 | 调试接线 |
| 调试 | 面包板 | 中号 | 1–2 | 免焊调试 |
| 固定 | 魔术贴绑带 | 手腕固定 | 1 包 | 固定 IMU |
| 固定 | 热熔胶 / 泡棉胶 | 普通即可 | 1 套 | 固定压电片和线材 |
| 工具 | 万用表 | 入门款 | 1 | 排错 |

### 18.2 游戏反馈新增件

| 硬件 | 推荐数量 | 用途 |
|---|---:|---|
| WS2812B RGB 灯带 | 1 条 | 鼓垫周围灯光反馈 |
| 或 WS2812B RGB 灯环 | 1–2 个 | 更整洁，适合装在鼓垫上 |
| 5V 外接电源 | 1 个 | 给灯带供电 |
| 330Ω 电阻 | 10 个 | 串在灯带数据线上 |
| 1000μF 电容 | 2–5 个 | 并在灯带电源两端，减少电压波动 |
| 有源蜂鸣器 | 1–2 个 | 节拍器提示音 |
| 大号按钮 | 3–5 个 | 开始、暂停、切歌、难度选择 |
| OLED 小屏 | 1 个 | 显示分数、Combo、模式 |

---

## 19. ESP32 固件后续目标

Codex 第一版不需要写 ESP32 固件，但可以预留协议。后续固件目标如下。

### 19.1 压电片敲击检测

逻辑：

```txt
循环读取 ADC
如果 ADC 值超过阈值，则认为有敲击
在短窗口内寻找峰值
加入 debounce，避免一次敲击触发多次
发送 hit JSON 到 PC
```

建议参数：

```txt
adc_threshold: 200
peak_window_ms: 20
debounce_ms: 80
```

### 19.2 IMU 数据发送

逻辑：

```txt
读取 MPU6050
计算或读取 roll / pitch / yaw
每 10ms 或 20ms 发送一次 imu JSON
```

采样率建议：

```txt
50Hz 至 100Hz
```

### 19.3 RGB 灯控制

逻辑：

```txt
PC 发来 led 命令
ESP32 解析 color / effect / duration_ms
控制 WS2812B 灯带显示对应颜色或动画
```

---

## 20. 后续机器学习升级路线

第一版先用规则判断，后续再训练模型。

### 20.1 数据采集

每次敲击保存特征：

```txt
节奏误差 dt_ms
压电峰值 peak
归一化力度 peak_norm
IMU roll_delta
IMU gyro_peak
手腕轨迹特征
鼓槌轨迹特征
老师标签：正确 / 翻腕 / 力度异常 / 轨迹错误
```

### 20.2 标签设计

建议用多标签，而不是单一类别。

```txt
is_correct: true / false
has_wrist_flip: true / false
force_level: weak / normal / strong
rhythm_level: early / on_time / late / miss
trajectory_level: normal / too_wide / too_low / off_axis
```

### 20.3 模型路线

| 阶段 | 方法 | 说明 |
|---|---|---|
| 第一阶段 | 规则阈值 | 易解释、容易展示 |
| 第二阶段 | DTW 模板匹配 | 比较老师轨迹和学生轨迹 |
| 第三阶段 | Random Forest / SVM | 用少量特征训练动作分类器 |
| 第四阶段 | LSTM / TCN | 用时间序列识别连续动作 |

---

## 21. 开发里程碑

### Milestone 1：纯软件游戏 Demo

目标：无硬件也能演示。

任务：

- [ ] 建立项目结构。
- [ ] 实现 Pygame 下落音符。
- [ ] 空格键模拟敲击。
- [ ] 实现 Perfect / Good / OK / Miss。
- [ ] 实现分数和 Combo。
- [ ] 实现模拟翻腕、模拟力度。
- [ ] 实现屏幕颜色反馈。
- [ ] 保存 JSONL 日志。

验收：

```bash
python -m drumcoach --mode keyboard --bpm 100
```

能看到音符下落，按空格能判定，按 F 可模拟翻腕，按 1/2/3 可模拟力度。

### Milestone 2：串口接入

目标：可以读取 ESP32 的压电片敲击数据。

任务：

- [ ] 实现 SerialHitSource。
- [ ] 解析 hit JSON。
- [ ] 解析 imu JSON。
- [ ] 串口异常时不崩溃。
- [ ] 支持命令行指定端口。

验收：

```bash
python -m drumcoach --mode serial --port COM3
```

ESP32 发送 hit JSON 后，游戏界面能收到敲击事件。

### Milestone 3：RGB 灯反馈

目标：PC 判定结果后，ESP32 灯带显示颜色。

任务：

- [ ] 实现 LED 命令发送。
- [ ] 根据 final_grade 映射颜色。
- [ ] 支持 flash / pulse / rainbow 三种效果。

验收：

```txt
Perfect → 绿灯
Miss → 红灯
Flip → 紫灯
Weak → 蓝灯
Strong → 橙灯
Combo → 彩虹灯效
```

### Milestone 4：摄像头轨迹

目标：可以追踪鼓槌彩色标记。

任务：

- [ ] OpenCV 打开摄像头。
- [ ] HSV 阈值追踪彩色标记。
- [ ] 绘制轨迹线。
- [ ] 保存每次敲击窗口内的轨迹点。

验收：

摄像头画面中能看到鼓槌标记轨迹。

### Milestone 5：IMU 翻腕识别

目标：用真实 IMU 数据判断翻腕。

任务：

- [ ] 缓存最近 1 秒 IMU 数据。
- [ ] 每次 hit 时截取前后窗口。
- [ ] 计算 roll_delta 和 gyro_peak。
- [ ] 判断 OK / FLIP。
- [ ] 在 UI 和灯光中提示翻腕。

验收：

故意翻腕时，系统输出紫灯和“检测到翻腕”。

---

## 22. settings.yaml 初始配置

```yaml
app:
  title: "AI Drum Coach"
  width: 1000
  height: 700
  fps: 60

game:
  bpm: 100
  note_count: 32
  max_hit_window_ms: 180
  perfect_ms: 50
  good_ms: 100
  ok_ms: 150
  scroll_time_ms: 2000

force:
  peak_min: 100
  peak_max: 3000
  weak_threshold: 0.30
  strong_threshold: 0.85

posture:
  imu_window_before_ms: 300
  imu_window_after_ms: 100
  wrist_flip_roll_delta_deg: 25
  wrist_flip_strong_delta_deg: 35

serial:
  baudrate: 115200
  timeout_s: 0.01

feedback:
  colors:
    perfect: green
    good: green
    ok: yellow
    miss: red
    flip: purple
    weak: blue
    strong: orange
```

---

## 23. 给 Codex 的第一轮具体任务

请 Codex 按以下优先级开始写代码：

1. 创建上述目录结构。
2. 创建 `requirements.txt`。
3. 实现 `drumcoach/game/judgement.py`：节奏判定函数。
4. 实现 `drumcoach/game/scoring.py`：分数和 Combo。
5. 实现 `drumcoach/sensors/base.py` 和 `keyboard_source.py`。
6. 实现 `drumcoach/ui/pygame_app.py`：下落音符、判定线、分数、提示。
7. 实现 `drumcoach/dataio/logger.py`：保存 JSONL 和 summary。
8. 实现 `drumcoach/__main__.py`：命令行启动。
9. 写 `tests/test_judgement.py` 和 `tests/test_scoring.py`。
10. README 里写清运行方法和按键说明。

第一轮完成标准：

```bash
pip install -r requirements.txt
python -m drumcoach --mode keyboard --bpm 100
pytest
```

应能正常运行。

---

## 24. 第一版交互细节

键盘模拟逻辑：

```txt
Space：敲击
1：下一次敲击力度 = weak
2：下一次敲击力度 = normal
3：下一次敲击力度 = strong
F：下一次敲击姿势 = flip / normal 切换
R：重开当前练习
Esc：退出
```

每次敲击后屏幕显示：

```txt
Perfect + Green
Good + Green
OK + Yellow
Miss + Red
Flip + Purple
Too Weak + Blue
Too Strong + Orange
```

右侧显示最近 5 次结果。

---

## 25. 工程注意事项

1. 所有硬件输入都要通过抽象接口，不要把串口读取直接写死在 UI 里。
2. 时间系统统一使用毫秒 `ms`。
3. 游戏时间应使用 PC 单调时钟，例如 `time.perf_counter()`。
4. 串口数据可能丢失或格式错误，解析时必须容错。
5. 第一版即使没有摄像头、没有串口，也必须能运行。
6. 配置阈值写到 YAML，不要硬编码。
7. 日志字段要稳定，后续要用这些日志训练模型。
8. 姿势、力度、轨迹都应是可插拔模块，便于后续替换为机器学习模型。

---

## 26. 最终展示形态

理想展示装置：

```txt
一个练习鼓垫
鼓垫周围一圈 RGB 灯
鼓槌贴彩色标记
学生手腕绑 IMU
鼓垫底部贴压电片
电脑屏幕显示下落音符和评分
```

体验流程：

```txt
1. 选择难度
2. 屏幕出现节奏音符
3. 学生跟着敲
4. 敲对且姿势正确，鼓垫亮绿
5. 敲错或翻腕，鼓垫变红/紫
6. 结束后生成训练报告
```

---

## 27. 一句话总结

这个项目不是普通“太鼓达人”，而是一个结合 **节奏游戏 + 姿态识别 + 传感器融合 + 即时灯光反馈** 的智能鼓姿训练系统。第一版先把游戏和判定跑通，后续逐步接入压电片、IMU、RGB 灯和摄像头，最终形成一个可玩、可训练、可展示的科创作品。
