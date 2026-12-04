# 虚拟实验操作台

这个独立入口复用八号机虚拟测控台的 LeeQ 模型、脉冲编译器和蓝图端口。操作台把一次采集中的入射微波、返回信号和最终记录放在同一条时间线或频率轴上。

## 启动

在本仓库根目录运行。首次安装需要 Python 3.12、Git 和 Node.js 24。

```bash
python3.12 -m venv .venv-leeq
.venv-leeq/bin/python -m pip install -r requirements-leeq.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv-leeq/bin/python -m backend.server --console-only --port 8768
```

Windows 使用 `py -3.12 -m venv .venv-leeq` 创建环境，将命令中的 `.venv-leeq/bin/python` 换成 `.venv-leeq\Scripts\python.exe`。在已经构建好的工作区，平时只需最后一条启动命令。浏览器打开[本机操作台](http://127.0.0.1:8768/)。按 Ctrl+C 可结束独立服务。

在完整平台运行时，进入单比特蓝图，点击「虚拟实验操作台」也可打开同一应用。独立服务仅加载虚拟实验接口，实验数据保存在本机。

## 第一次实验

1. 点击「新建实验」。选网分传输谱、芯片和比特，设置扫频带宽、中心频偏、点数与入射幅相，点击「运行实验」。
2. 在「解释性操作台」点选网分、低温芯片、微波源 / AWG 或接收 / ADC。点击「信号线路」查看当前方法使用的连接。设备说明显示相应参考面或槽位。展开「蓝图辅助设备」可查看偏置、耦合与泵浦支路。
3. 点击响应曲线或拖动扫描点，依次看「入射微波」「返回信号」「采集记录」。播放键顺序读取已保存的点。切换到「纯数据视图」可在响应曲线和 I/Q 复平面上选点。
4. 使用「坐标设置」切换 GHz / MHz、手动设置 X / Y 上下限或恢复自动范围。网分纵轴可读 dB、线性模长或相位。顶栏的三种风格使用同一组数据，风格偏好保存在当前浏览器。
5. 「实验记录」可重开以往运行。当前地址带有运行、扫描点、视图和信号阶段。刷新后回到同一位置。再次点「新建实验」会以当前记录的配方作为起点。

## 参数和读数

| 实验 | 可以改变的输入 | 实际保存的返回与读数 |
| --- | --- | --- |
| 网分传输谱 | 相对目标基态腔频的中心频偏、扫宽（1–120 MHz）、9–401 点、连续波复幅的模和相位 | 每一频点在归一化参考面上的入射相量 a₁、透射相量 b₂、复数 S₂₁、dB 和度 |
| 脉冲腔谱 | 读出包络、幅相、脉宽、频偏、积分起点和窗宽，可自定义起止频偏与点数，也可叠加 XY 驱动 | XY、Read in 和 Read out 的复基带样本，积分 I/Q、模型布居和密度矩阵 |
| 幅度 Rabi | 自定义驱动幅度扫描轴与点数，XY 比例、形状、脉宽、相位与失谐，以及独立读出和采集设置 | 每个幅度点的实际驱动、返回包络、按窗积分的 I/Q 和模型布居 P₁ |

**网分**采用处于基态的芯片和理想线性双端口。令 h₀ 为现有 LeeQ 虚拟 transmon 的基态腔极点响应，透射为 b₂ = a₁ × (1 − 0.72 h₀)。0.72 来自机台的归一化缺口深度。显示的 S₂₁ = b₂/a₁，幅值为 20 log₁₀|S₂₁|，相位为 arg S₂₁。可固定频率，仅改变入射幅相做对照，此时 b₂ 按比例变化，线性 S₂₁ 保持一致。该模型的功率刻度采用归一化幅度。

**脉冲**沿用 LeeQ 的 1 ns 采样网格。XY 和 Read in 的样本在左边界开始保持，Read out 样本位于每个采样间隔的右边界。「积分起点」相对于 Read in 开始。图中显示的是整条序列的绝对时间。若归档给出门限 [lo, hi) 和读出起点 t₀，I/Q 分别等于 Read out 对应分量在索引 [lo − t₀, hi − t₀) 的算术平均。P₁ 取自模型密度矩阵。模拟载频、基带包络及接收单位分别保存。

**实测参考**来自机台原有的公开数据。芯片 A / Q0 的默认幅度 Rabi 可对照接收 I（mV），芯片 B / Q0 的默认脉冲腔谱可对照接收 I/Q（a.u.）。匹配基准条件时，可在曲线上显隐实测点，在「采集记录 → 查看冻结配方与数据来源」查看参考记录和留出点数。自定义扫描使用新坐标，返回本轮模拟值。

## 归档与复核

- 完整配方、引擎版本、测量单位、曲线和每点的完整输入/返回写入 `data/experiment-console.sqlite`。摘要与所有点在一次 SQLite 事务中提交。相同网络操作重试读取同一次运行，人工再次执行相同配方会生成新运行号。
- 「曲线 CSV」给出整条扫描的数值与单位，脉冲方法同时导出名义扫描坐标和施加的频率或幅度。「导出当前点 JSON」保留完整配方、模型标识、当前采样、参考信息和未抽稀的信号。要迁移全部历史，在服务停止后复制上述数据库。
- 运行编号识别一次实际执行。模型标识用于辨别计算条件。回放接口只读取归档，打开历史时无需重新运行物理模型。

安装前端依赖并构建后，可在本机用以下命令复验。浏览器脚本会启动临时端口并创建独立数据库，结束前重启服务再读同一采样点。设置 `QCAL_CHROME` 指向本机 Chrome 可执行文件，可用 `QCAL_PYTHON` 指定安装了 LeeQ 的 Python。

```bash
.venv-leeq/bin/python -m unittest tests.test_console_runs tests.test_leeq_station tests.test_server_exclusive_bind tests.test_http
npm --prefix frontend test
QCAL_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node frontend/scripts/check-experiment-console.cjs
```

浏览器验收覆盖三种实验、三种风格与两种模式、手动坐标轴、单位换算、独立复算复数传输比和积分均值、导出、历史重开，以及 320 px 和 390 px 窄屏布局。截图和机器可读结果默认位于 `frontend/qa-artifacts/experiment-console/`。

## 设备场景素材

场景底图由内置 ImageGen 生成，保存在 [experiment-bench.webp](../frontend/src/assets/station/experiment-bench.webp)。网分屏幕曲线、设备热点和信号线路均由应用单独绘制。展开可查看生成提示词。

<details><summary>场景生成提示词</summary>

Use case: stylized-concept. Asset: a wide cinematic still from a precision scientific simulation game, used as an interactive equipment scene. High-end photoreal industrial 3D studio render of a superconducting-qubit laboratory workbench as viewed by a scientist. One continuous, coherent orthographic three-quarter front scene in a dark blue-charcoal room, all equipment arranged side by side. On the LEFT quarter a single off-white bench vector network analyzer, its dark small screen showing a simple amber notch trace, physical knobs and coax ports. At CENTER slightly right (53%) a prominent tall open dilution refrigerator, suspended brass/gold stacked circular cold plates and fine copper wiring, metal silver frame, tiny chip holder at its foot. At RIGHT (79%) a compact dark graphite modular microwave generator / AWG / digitizer instrument rack with two stacked electronic modules, fine vents and sparse cyan status lights. A few physically plausible thin dark coax cables across the bottom bench connect the instruments. Grounded three-quarter product photography, textured brushed metal, soft shadows, honey gold highlights and restrained cool blue fill; sophisticated, readable silhouettes, not cartoon, no sci-fi holograms. Frame the entire wide station, leave narrow empty bands along top and bottom for independent interactive labels. Aspect ratio about 2.3:1, good contrast in the instruments with dark slate background. No people, letters, words, labels, numbers, graphical overlays, decorative waveforms in air, logos or watermark.

</details>
