# 科学工作台 QuTiP 仿真实测对照

在八号机[仿真实测对照](http://127.0.0.1:8765/?qutipSetup=1#science)中，默认选中 Q11 幅度 Rabi 的首测和独立复测。点击「模拟」后，本机使用归档中的控制计划进行数值计算，生成本次预测。要重看已有结果，可从历史中选取记录或打开具体报告。正式应用从 `quantum-control-platform` 启动。

## 在 Windows 启动

在项目根目录用 PowerShell 安装 QuTiP 和构建前端。正式采集需由实验人员独立执行，本模块只读已有归档。

```powershell
python -m pip install -r requirements-qutip.txt
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ..
```

在正式目录运行 `scripts/start.ps1` 启动 8765，并确认启动脚本选用的 Python 已安装 QuTiP。要在开发目录启动独立验收服务，可运行 `python -B -X utf8=0 -m backend.server --port 18766`。

QuTiP 计算记录保存在 `data/qutip.sqlite`，迁机时可随数据库保存。源目录、控制文件和原始数据必须保持对应，任务重试会核对摘要。准备跨机复现时，从工作区另行携带获准使用的归档，保持登记中的相对路径及原始字节。源代码仓库只提交读取代码和证据登记，不携带采集产物。

## A 数据和本地引擎

1. 选「幅度 Rabi」，选八号机 Q11 首测作校准、独立复测作目标。
2. 检查控制计划中的幅度轴 `0.02–0.98 a.u.`、41 点、每个 X 脉冲有效宽度 `330.5 ns`、重复 5 次。每个点有 2 次 capture，每次 8 块，每块 2,000 shots。
3. 点「模拟」，查看冻结的输入、计算进度和独立复测评分。运行中可取消。同一操作编号反复提交返回同一记录。

来源为 `豆包测控智能体_交付/经验与实测/06_平台Q11_1126/s03_rabi_amplitude` 内的 `measure` 和 `verify`。两者属于同一尝试，操作编号不同。也可把此目录原样放在 `data/qutip-archives/q11-rabi-amplitude`。软件读取冻结的配置及编译计划，采集数据按角色分时读取。

## B 独立预测和导出

1. 完成 A 的同一次运行。先查「冻结模型」中的首测来源和驱动比例，再查看复测 I/Q、预测布居与周期差。
2. 本次实档的 QuTiP 5.2.3 预测周期为 0.3462883700 a.u.，复测周期为 0.3386330726 a.u.，复测减预测为 −0.0076552974 a.u.。缺少匹配的独立读出标定，可比 I/Q 点数为 0。平均偏差和 RMSE 显示为空。
3. 点逐点表里的坐标可查 capture 和块。可填写排除原因或恢复。排除只改变呈现的评分范围，原采集留在归档。
4. 下载 HTML、CSV 或 JSON。HTML 可脱离运行进程在浏览器打开，JSON 保留模型摘要、控制计划、逐点观测与 capture，CSV 便于重算同单位指标。报告的物理验收状态有待实验负责人登记独立阈值。

预测入库后才解封目标观测。验收用副本注入 I/Q 扰动，目标周期差改变，预测摘要和预测数组一致。

实际页面脚本从仓库根目录运行，默认使用本机 Chrome。环境变量 `QCAL_BROWSER_QUTIP_URL` 可指定服务地址，第一个参数指定输出目录。

```powershell
node frontend/scripts/check-qutip-p0.cjs
```

## C 单比特与双比特

从实验列表选择方法。腔谱、比特谱、时间 Rabi、T₁、Ramsey 和 Echo 使用本地登记的 Q11 首复测，详见 `config/qutip-single-archives.json`。真实回放已经通过，下表列出各方法的主要指标。数值对应默认模型，模型参数或证据版本改变时产生新记录。

| 实验 | 预测 | 独立复测 |
| --- | ---: | ---: |
| 腔频 | 7009.426010 MHz | 7009.424817 MHz |
| 比特频率 | 4858.824043 MHz | 4858.743113 MHz |
| 时间 Rabi 周期 | 687.0774 ns | 683.4879 ns |
| T₁ | 3.435773 μs | 3.290825 μs |
| Ramsey T₂* | 1.811466 μs | 1.829807 μs |
| Echo T₂ | 2.775638 μs | 2.754150 μs |

双比特可选条件 Ramsey、交换振荡和 CZ 幅度 × 时长。输入有序比特对，前者是控制位，后者是目标位。检查模型、扫描轴和单位，点击运行。CZ 热图可点选网格并查看切片。条件 Ramsey 的 ZZ 为目标位在控制位取 1 与 0 时的频率之差。双比特使用两个三能级 transmon。

工作台显示「仅仿真」时，可在结果内查看缺少的采集、控制计划和联合读出标定。本次双比特验收使用仿真与合成验证数据，现场实测对照待数据。

### 登记双比特采集

在 `data/qutip-pair-archives/<来源编号>/` 分别为首测和复测登记以下文件。每个编号使用字母、数字、下划线和短横线。页面会从目录读取来源。

| 文件 | 记录内容 |
| --- | --- |
| `plan.json` | `schema=qcal-qutip-pair-plan/1`、`procedureId`、`orderedQubits`、`axes`、`chipId`、`chipVersionId`、`workflowId`、`attemptId`、`operationId`、带时区的 `acquiredAt`、`stage=measure/verify`、`routeId`、`controls`、`readoutContext`、`rawSha256`、`readoutSha256` |
| `raw.json` | 同一操作编号和 `points`。每点有 `coordinate` 和带唯一采集编号的 `captures`。交换使用按联合标定位序排列的 `counts`，条件 Ramsey 当前对照控制位 `1` 的分支，CZ 需要有来源的条件相位估计 |
| `joint-readout.json` | `schema=qcal-qutip-joint-readout/1`、版本和有序比特对、匹配的读出配置、独立取数证据和操作号、有效起止时间、状态排列及列归一化的混淆矩阵 |

匹配校验要求同一芯片版本、位序和实验，首测及复测的操作号必须不同。缺点按原坐标保留。高能级泄漏还需要独立的高能级读出证据。数据约定和边界示例可参考 `tests/test_qutip_pair_sources.py` 的合成夹具。

## D 回归与重开

```powershell
python -B -m unittest tests.test_qutip_jobs tests.test_qutip_models tests.test_qutip_sources tests.test_qutip_extended_sources tests.test_qutip_extended_models tests.test_qutip_pair_sources
node frontend/scripts/check-qutip-p1.cjs
Set-Location frontend
npm.cmd test
npm.cmd run build
```

固定样例的实测 `[1,3]` 减预测 `[1,1]` 得到 `[0,2]`。平均偏差为 1，RMSE 为 `√2`，分母是 2。回归覆盖改写测试副本、摘要检查失败、缺点、排除恢复、双比特位序、有限精度、取消后按原模型重试、历史恢复和三格式导出。

Windows 页面实测中，双比特条件 Ramsey 和交换各完成 41 点。CZ 取消时保留 16/315 点，按冻结输入重试后完成 315/315 点。脚本验证点击热图联动切片、读取部分进度、刷新复开及无设备写操作。

## 读取实验曲线

在实验下选择数据集或切片。Q11 归档和公开实验按测量方法排列。已有 12 篇论文提供 4,041 条数值曲线，共 394,997 个绘图点。一条曲线可以是一次重复扫描、某个功率切片或一个读出通道。出处、单位和采集条件随曲线保留。

打开 [Arnold 的 Ramsey 平均曲线](http://127.0.0.1:8765/?qutipPublications=arnold-converted-ramsey-mean#science)，先看 85 个实测点。点「模拟」，在「QuTiP 运算过程」中展开各步，查看用于校准的数据、哈密顿量、初态、观测量、求解时间和误差。QuTiP 用 64 个点校准，在 21 个留出点上评分。完成后同图显示本次预测与作者拟合。作者拟合覆盖 85 点，两项误差使用的样本范围不同。

[Singh 的 TMON6 幅度扫描](http://127.0.0.1:8765/?qutipPublications=singh-20240921-021711-742-85c5bd-y0#science)测的是论文中的耦合器。选「用八号机 Q11 模拟」会使用 Q11 的驱动幅度、脉冲时长和独立复测归档重新计算，结果归在 Q11 名下。该归档的实测量是 I/Q，模型量是激发态布居，两者共用驱动幅度横轴、分别使用左右纵轴。周期可以直接比较。

| 要核对的问题 | 打开曲线后的操作 |
|---|---|
| 冻结模型能否预测下一次采集 | 选择 Kono 的同工况 T₁、Ramsey、Echo，或 Arnold 的后续时间窗，查看冻结预测和校准来源。整条目标曲线参与评分。 |
| 论文中的模型和实验相差多少 | 在可模拟的曲线上点击「模拟」，完成后查看残差或一致性图。实验曲线上保留作者模型的出处。缺少已验证设备方法的实验可查看原始测点及数据来源。 |
| 一条扫描能否支持有效模型 | 同一扫描每四点留出一点，首尾点保留校准。T₁ 与振荡曲线用 QuTiP 有效二能级模型，RB 使用指数衰减模型。评分只使用留出点。校准信号无法约束参数时显示原因。 |
| 哪些功率出现更明显的时间振荡 | 在 Liu 数据中打开功率 × 时长热图。25 个功率、116 个时长的颜色都来自实际解调信号，点击功率可查看相应切片。 |
| 读出态的分布是否重叠 | Gunyhó 的单发读出以分箱计数绘制直方图。原始边界决定柱宽。其他记录按数据提供情况显示误差棒和误差定义。 |

残差统一计算为实测减模型，RMSE 沿用纵轴单位。「采集与数据处理」记录原文件、列或通道、单位换算与筛选方式。外部论文数据与本机 Q11 归档各自保存，论文对照不会下发仪器任务。软件内置数值数据、公开许可和来源信息，可离线读图。

从项目根目录运行以下命令，可逐条复算残差与 RMSE，并在启动的本地应用点验图表。原始数据的抽取入口随各组清单保存在 `data/published/`。

```powershell
python scripts/verify_published_curves.py --output reports/published-acceptance/all-curves.json
node frontend/qa/ui-qutip-publications.cjs reports/published-acceptance/browser
node frontend/qa/ui-qutip-process.cjs reports/qutip-process/browser
```
