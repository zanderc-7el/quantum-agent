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

在完整平台中选中蓝图节点，点击「虚拟实验操作台」可打开该方法的虚拟配方。旧版「虚拟测控台」的 Read out 图下也可以将已计算配方归档，按原扫描点进入同步示波。独立服务仅加载虚拟实验接口，实验数据保存在本机。

## 第一次实验

1. 点击「新建实验」。选网分传输谱、芯片和比特，设置扫频带宽、中心频偏、点数与入射幅相，点击「运行实验」。
2. 在「解释性操作台」点选网分、低温芯片、微波源 / AWG 或接收 / ADC。点击「信号线路」查看当前方法使用的连接。设备说明显示相应参考面或槽位。展开「蓝图辅助设备」可查看偏置、耦合与泵浦支路。
3. 点击响应曲线或拖动扫描点，依次看「入射微波」「返回信号」「采集记录」。播放键顺序读取已保存的点。切换到「纯数据视图」可在响应曲线和 I/Q 复平面上选点。
4. 使用「坐标设置」切换 GHz / MHz、手动设置 X / Y 上下限或恢复自动范围。网分纵轴可读 dB、线性模长或相位。顶栏的三种风格使用同一组数据，风格偏好保存在当前浏览器。
5. 「实验记录」可重开以往运行。当前地址带有运行、扫描点、视图和信号阶段。刷新后回到同一位置。再次点「新建实验」会以当前记录的配方作为起点。

## 科学工作台入口

从「实验分析 → 科学工作台 → 信号原理图」进入，首屏显示 1× 设备总览。该标签位于「布洛赫演化」与「表面码」之间，跟随工作台的主题。主线从本机控制器读取 `data/experiment-console.sqlite`，与同一数据目录下的 8768 独立操作台共用归档。[打开主线入口](http://127.0.0.1:8765/?scienceTab=schematic#science)

已有完整回放时，打开最近一份完整归档的第一步。依次查看网分找腔、比特定频、Rabi 定幅、IQ 分类、读出优化、T₁、CPMG T₂ 和随机基准。可手动选择步骤，也可以连续播放入射、返回和 Reading 三个阶段。每步下方列出整步结论和下游用途，后续步骤可展开查看实际采用的上游读数。首次部署在空库上时，可在本页创建虚拟回放。生成新的虚拟步骤所需的环境见本手册的安装说明。

要将实测曲线和模型叠加比较、查看残差或打开历史 QuTiP 报告，请选择「制冷机温度」之后的「实测对照分析」。原有 `?qutipJob=<作业编号>#science` 和 `?qutipPublications=<曲线编号>#science` 地址可定位对应作业或出版曲线。

浏览器验收使用完整平台、完整八步归档的副本、仓库的出版数据及独立的测试数据库。构建前端后，在 `frontend/` 下运行 `node scripts/check-science-schematic.cjs <测试服务地址> <截图目录>`，可通过 `QCAL_CHROME` 指定 Chrome 路径。脚本从侧栏核对三个缩放层级和八步回放，再打开旧论文链接、叠加两次 T₁ 实测曲线。验证残差和历史作业链接时，它会复用有可比较样点的一维报告。如果测试库没有此类报告，需在隔离环境提供一对交换实验的校准与验证归档，可使用 `tests/test_qutip_pair_sources.py` 的合成数据。脚本据此运行 QuTiP，再用旧链接重开报告，核对逐点残差。

## 缩放信号原理图

从顶栏点「信号原理图」进入独立图纸版，当前实验、扫描点和蓝图步骤会随之带入。直接打开入口时优先从最近一次单比特流程的第一个网分步骤开始；只有独立记录时，优先显示已存网分谱。空库也可检查待机设备和接线，再用「新建实验」开始采集。图纸默认浅色，可独立保存深色或高对比偏好。[打开信号原理图](http://127.0.0.1:8768/signal-schematic.html)

| 缩放 | 在图上能查到什么 |
| --- | --- |
| 1× 设备总览 | 网分、微波源 / AWG、低温芯片和接收 / ADC。网分实验从 P1 经芯片回到 P2。脉冲实验显示该点实际用到的 XY、Read in、Read out 或偏置支路，实线表示游标时刻正在传输。 |
| 2× 端口接线 | 查看槽位和通道、冷端衰减及返回链。网分以同一幅相参考和纵轴重建两个端口的载波。脉冲的两张图共用时间轴，分别标出激励与接收单位、载频和 ADC 积分窗。点击 XY 源可看归档控制段的 I/Q 包络并定位到该段。 |
| 4× 芯片局部 | 查看腔与比特的等效电路、布洛赫矢量、P(1) 及可用的轨迹。双比特记录可切换接收通道，检查各自的读出与约化态。 |

在绘图区滚轮或双指缩放，或使用右上角的加减键。绘图区获得键盘焦点后，用 `+`、`-` 改变图层，`0` 回到总览。点击总览中的仪器进入端口图，点击芯片直达局部详图。图纸坐标、元件符号和分区表达信号拓扑。端口读取机台配置，符号布局表达等效连接。

「播放扫频」逐点读取网分归档；「播放时序」在当前点内慢放，分段拉伸时间，让短控制脉冲与长等待都可见。游标数值始终是配方的纳秒时间。图纸下方保留八步回放的 Reading 与下游设置，展开「扫描响应、完整波形与导出」可进一步检查样本。地址中的 `zoom=1|2|4`、`t=<ns>` 可保存手动选定的图层与时刻。

网分探腔显示模型设定的基态。Rabi 与脉冲腔谱使用归档 XY 复包络逐采样重演制备，其他脉冲方法展示原三能级或联合模型在控制段边界的状态，进入读出阶段后保留读出前的制备末态。后端核对模型标识、冻结的控制和归档密度矩阵，无法匹配时展示带来源标记的归档末态。仅编译的 CZ 设置只显示控制。球上坐标按两能级子空间权重归一化，P(1) 使用完整态的概率，存在第三能级时同时显示计算子空间权重。点开芯片时才请求派生轨迹，原始采集和归档保持独立。

## 从网分开始连续回放单比特蓝图

点击工具栏的「单比特蓝图回放」，选择芯片、比特和随机种子。正在查看同一比特的网分记录时，勾选「以当前网分归档作为第一步」即可沿用其中的频点和复数传输谱。如果谷底落在频扫边界，需先扩大或移动扫频范围，再用覆盖谷底的记录起步。[打开回放入口](http://127.0.0.1:8768/?flow=single)

「连续回放」按照入射、返回、当前点 Reading 三个阶段播放，再进入下一步。可调每阶段停留时间，也可暂停、点选信号卡或返回已归档的步骤。网分两端的载波按归档相量重建，用相同的纵轴范围显示。脉冲卡片给出 XY 控制、Read in 的载频、包络与宽度，以及 ADC 接收信号的窗内幅相。可直接对照同一时间轴上的入射和返回包络，阴影标出积分窗，右侧复平面标出当前 Reading。点「查看完整波形」可在同一时间游标下检查两路 I/Q 及腔尾波。

| 步骤 | 从本步采集得到什么 | 后续实际使用的位置 |
| --- | --- | --- |
| 1 · 网分找腔 | 逐频点求复数 S₂₁ = b₂/a₁，取透射模长谷底的频率 | 固定第二步的读出载频 |
| 2 · 比特定频 | 比较开、关 XY 驱动时积分 I/Q 的复数差，取差模最大的频点 f₀₁ | 设置 Rabi 扫描及后续门操作的 XY 载频 |
| 3 · Rabi 定幅 | 以零驱动为基线，取复读数差模第一个峰对应的实际 π 脉冲幅度 | 设置制备、重聚焦和随机门使用的旋转幅度 |
| 4 · 二态 IQ 分类 | 分别制备 0、1，以各态前半 shots 训练中心，用后半 shots 测分配保真度 | 给读出优化提供原工作点和比较基线 |
| 5 · 读出优化 | 比较频率与幅度各组合的留出得分，只有提高才更新工作点与中心 | T₁、CPMG 和 RB 共用选出的载频、读出幅度和单次 IQ 判读中心 |
| 6 · T₁ | 用冻结中心给每个 shot 分类，对不同等待时间的 P(1) 拟合弛豫时间 | 用 2T₁ 规划 CPMG 的最长总等待时间，上限 500 μs |
| 7 · CPMG T₂ | 对重聚焦序列的分类计数拟合相干时间 | 按 0.1T₂ 的时间预算、40 ns 原语时长和平均每个 Clifford 的原语数选择 RB 扫描深度（4–32 层） |
| 8 · 随机基准 | 执行 Clifford 门串和逆门，将相同深度独立线路的返回基态概率取均值 | 归档各深度曲线及终点读数。末步摘要报告最深层的平均 P(0) |

「当前点 Reading」对应正在查看的频点或积分窗。「整步扫描的结论」说明如何从多个频点、延迟或 shots 取得校准量。「本步实际采用的上游读数」列出参数值、单位、目标设置和可点击的来源步骤。T₁ 与 T₂ 的拟合量用于安排后续扫描范围，器件自身的演化参数由虚拟芯片模型提供。

同一次回放中的每步只归档一次。已完成的步骤从本地数据库读取，刷新或复制当前地址可恢复步骤、扫描点和信号阶段。切换过程中，界面保留完整的上一帧，收到匹配的波形后再一并更新步骤、仪器和读数。

## 从蓝图选择实验

「实验蓝图」按平台的 8 个单比特步骤、7 个双比特流程步骤组织 44 个归属方法，并在所属步骤下标出 2 个完整流程补充方法和 11 个科学扩展。网分另有独立入口。可按实验名、ID 或观测量搜索。目录、步骤依赖和主方法读取项目的[工作流归属](../vendor/experience/config/workflow_ownership.json)及[方法登记表](../vendor/experience/config/procedure_catalog.json)。点击「配置虚拟采集」可修改配方。带多条分支的方法在「实验条件」中切换制备态、分析基、第二扫描轴或随机线路。每条分支单独绘图。

| 蓝图步骤 | 可查看的虚拟实验 |
| --- | --- |
| 读出腔与比特定频 | 腔频、读出功率引起的频移、偏置腔图、f01 与 f02/2 谱、f12 与正交 Ramsey 校频 |
| 单比特脉冲、读出与相干 | 幅度与时长 Rabi、f12 Rabi、重复门与 DRAG、XY–Z 时延、二态和三态 IQ、读出频率×幅度、T₁、Ramsey、Echo 与 CPMG |
| 单比特门基准 | 随机 Clifford 与逆门、交错门、单比特 XEB、AllXY |
| 双比特工作点与 CZ | 偏置能谱、关断与 iSWAP、残余及 dressed ZZ、耦合器腔谱、CZ 避交叉、回归、幅度、时延和条件相位 |
| 联合验收与优化 | 双比特 XEB、泄漏、4 输入×9 输出真值表、9 基态层析、16 输入×9 基过程层析、半交换 Bell 关联和有界参数网格筛选 |

CZ 波形与工作点合同生成 Z 与耦合器编译窗口，没有采集点或 Reading。其余方法执行虚拟实验。目录中展示的整套蓝图包含独立复测、器件参数提交等实验室步骤；操作台负责生成虚拟线路、读数和分析，硬件校准仍由原平台执行。可直接打开[实验蓝图](http://127.0.0.1:8768/?blueprint=1)。

## 对照一束微波的读入、读出和 Reading

1. 到「信号回溯」选当前扫描点。Read in 是送入读出腔的激励，XY 是比特制备或控制脉冲。Read out 是接收通道返回的复基带。双比特运行可以切换第一或第二接收通道。
2. 在「读入与读出同步示波」切换 I/Q、复幅与相位。两个图共用序列时钟，每一路标明自己的幅度单位。时间范围可选前沿、积分窗或关断与尾波。拖动样本游标，逐点比较两端的 I、Q、幅度比和相位差。读出脉冲关断后可继续观察 112 ns 的腔衰减。时间范围、分量、接收通道和样本游标会写入浏览器地址，复制链接可回到同一处。
3. 输入在每个 1 ns 区间内保持，输出取该区间右端的样本。若窗口按区间边界为 [a,b)，界面用起点在 [a,b) 内的区间对应的返回样本计算 Reading。Reading 是这些 I+iQ 的算术平均。示波表直接从归档逐样本复算，逐样本 CSV 含区间两端、两路 I/Q 及入窗标记。
4. 「查看游标附近的读出载波重建」将输入的保持包络、输出的线性插值包络与载频结合，显示局部振荡。网分连续波没有时域 ADC 记录，在同一相位参考下由两个归档相量重建三个周期，显示 a₁、b₂ 和复比 b₂/a₁。
5. 在「采集记录」看最终 I/Q、模型期望布居和虚拟 shots。蓝图采集附带稀疏控制事件，展开可查看每一段 XY 的实际编译 I/Q、Z 或耦合器的等效频移和时序。分类实验保存逐 shot I/Q 与训练、留出混淆矩阵。层析与基准实验可导出分析 JSON、完整计数或理想线路参考。

### 模型和可调条件

两个虚拟芯片分别提供 Q0、Q1。新蓝图协议用 LeeQ 编译包络及色散腔模型，局域控制使用三能级旋转波 Hamiltonian，双比特采用两个三能级 transmon 的有序张量积。脉冲段与空置区间按密度矩阵演化，耗散在各段末施加。默认非谐性 −230 MHz、T₁ = 50 μs、T₂ = 40 μs，可调耗散满足 T₂ ≤ 2T₁。Z 和耦合通道以虚拟偏置或等效 MHz 记录。偏置–频移映射、读出噪声与工作点是虚拟模型设定。每条方法记录自身模型说明和随机种子。

返回包络按状态布居加权，Reading 对应虚拟接收端的期望复均值。联合计数由同一态布居做独立有限 shots 抽样。选择不同种子会改变计数。二态和三态 IQ 分类用每个制备态前半样本训练、后半样本验算。XEB 用理想计算基概率与实得计数求 D·Σ p理想(i)·nᵢ/shots − 1，双比特保留泄漏在总分母内。过程层析保留子空间迹，线性反演的 Choi 矩阵和 Pauli 矩在分析 JSON 中。CZ 优化对实际已采的参数网格比较泄漏与条件相位的联合代价。[线性 XEB 定义](https://quantumai.google/reference/python/cirq/linear_xeb_fidelity_from_probabilities) · [随机基准测试方法](https://arxiv.org/abs/1009.3639)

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
.venv-leeq/bin/python -m unittest tests.test_console_schematic tests.test_console_journey tests.test_console_blueprint tests.test_console_runs tests.test_leeq_station tests.test_server_exclusive_bind tests.test_http
npm --prefix frontend test
QCAL_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node frontend/scripts/check-experiment-console.cjs
```

逐方法验收遍历蓝图目录、三能级与联合计数、复积分、Ramsey 相位、T₁ 衰减、逆 Clifford、XEB、层析设计与编译合同。浏览器验收覆盖蓝图选取、伙伴通道、原始 CSV、载波重建及无 ADC 的编译入口，还覆盖三种风格与三种模式、手动坐标轴、单位换算、独立复算复数传输比和积分均值、导出、历史重开，以及 320 px 和 390 px 窄屏布局。原理图验收在三档检查滚轮、按钮、键盘、双指、归档 XY、复均值和模型态，并对同一画布跨八步逐帧核对。截图和机器可读结果默认位于 `frontend/qa-artifacts/experiment-console/`。

连续回放验收从已有网分谱开始，按归档 I/Q、单次判读与拟合数据独立复算八个步骤，核对下游实际配方及重复请求。浏览器脚本给采样请求加约 100 ms 延迟，用逐帧观测检查手动切点、自动逐点播放和跨步骤播放时波形区域的连续性，以及步骤和运行编号的一致性。

## 设备场景素材

场景底图由内置 ImageGen 生成，保存在 [experiment-bench.webp](../frontend/src/assets/station/experiment-bench.webp)。网分屏幕曲线、设备热点和信号线路均由应用单独绘制。展开可查看生成提示词。

<details><summary>场景生成提示词</summary>

Use case: stylized-concept. Asset: a wide cinematic still from a precision scientific simulation game, used as an interactive equipment scene. High-end photoreal industrial 3D studio render of a superconducting-qubit laboratory workbench as viewed by a scientist. One continuous, coherent orthographic three-quarter front scene in a dark blue-charcoal room, all equipment arranged side by side. On the LEFT quarter a single off-white bench vector network analyzer, its dark small screen showing a simple amber notch trace, physical knobs and coax ports. At CENTER slightly right (53%) a prominent tall open dilution refrigerator, suspended brass/gold stacked circular cold plates and fine copper wiring, metal silver frame, tiny chip holder at its foot. At RIGHT (79%) a compact dark graphite modular microwave generator / AWG / digitizer instrument rack with two stacked electronic modules, fine vents and sparse cyan status lights. A few physically plausible thin dark coax cables across the bottom bench connect the instruments. Grounded three-quarter product photography, textured brushed metal, soft shadows, honey gold highlights and restrained cool blue fill; sophisticated, readable silhouettes, not cartoon, no sci-fi holograms. Frame the entire wide station, leave narrow empty bands along top and bottom for independent interactive labels. Aspect ratio about 2.3:1, good contrast in the instruments with dark slate background. No people, letters, words, labels, numbers, graphical overlays, decorative waveforms in air, logos or watermark.

</details>
