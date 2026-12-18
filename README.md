# 量子测控智能体平台 · Windows 桌面源码

这是 2026-11-28 的完整平台源码快照，包含 React 前端、Electron 桌面端、Python 实验控制器、Ziyor 模型服务、ArcLight/F8 适配器及 15 步经验方法库。两个仓库同步相同源码；`SOURCE_EXPORT.json` 记录文件校验值和导出范围。

Python 控制器是唯一实验状态源。会员模型提出受约束的方案，控制器检查前置条件、参数、预算、资源占用和质量规则后执行。已接入单比特读出、定频、幅度/时间 Rabi、IQ、读出优化、T1、AllXY、Ramsey、Echo、CPMG 和 RB。实时实验状态与现场验收以运行任务的本地数据库及独立复测记录为准。

源码不含本机 EXE、登录态、原始采集、数据库、日志或阶段 PPT。启动软件不会自动下发测量。

## 实验任务与新建实验

在侧栏打开 [实验任务](http://127.0.0.1:8765/#dashboard)，点「新建实验」。在同一页切换手动实验和智能实验，芯片版本、已发布接线和兼容的对象只选一次。任务列表可打开已有实验或查看对应蓝图，任务组仍在「多比特任务」。侧栏的 [蓝图版工作流](http://127.0.0.1:8765/#blueprint) 可直接打开蓝图进行演示。旧的 `#manual` 和蓝图链接仍可用。

- **手动实验**　选对象、选实验、配置参数。适合单独调试一种测量方法。
- **智能实验**　选校准目标和运行方式，核对对象后确认整套计划。可选智能运行、异常时决策或按蓝图人工逐步。历史回放只使用归档资源。只有满足八号机固定 Q11 智能启动条件且明确确认接线时，创建和开始测量才会一起发生。普通创建只保存工作流草稿。
- **直接描述目标**　可在智能实验页转到总 Agent，无需选择拓扑。按原有会话流程发送目标，模型与执行条件由当前环境决定。

### 手动实验

新会话默认显示 36 比特、60 个耦合器的示例版图。「显示接入状态」只叠加手册中的历史接入链。用「芯片版本」可切换到 13 比特共用读出线示例。示例只能保存本地模板草稿。实测请在同一个下拉框里选择当前执行器或已发布芯片。

1. **选择对象**　点选拓扑上的比特、连线或耦合器，或从当前执行器选择比特。核对下方的已选对象，点「下一步 · 选择实验」。手填模板、已存草稿和已有实测来源可勾选「稍后指定对象」。
2. **选择实验**　在当前页搜索平台方法、四类专用配置和 53 个启用模板。点实验卡片进入参数页。例如选中 Q2—C23—Q3 后，常规 Rabi 和 T₁ 分别使用 Q2、Q3，耦合器偏置扫描模板使用 C23，CZ 模板使用整组。
3. **配置参数**　点「更换实验」可切换方法，分别保留手填参数。平台方法点「创建草稿」后进入任务，仍需逐项提交测量。参考模板可保存本地草稿。

选择「已有任务」可直接进入该任务的原配置，点「继续下一项」可复用常驻对象。同一项目和标签页内保留选择，更换芯片前会提示清空对象和接线。

专用配置包括形状 / DRAG / SHELVE、独立 IRB、五脉冲标定和偏置扫描。它们一次只接受一个比特，多选时须指定本次比特。手填参数按配置和方法保留，前置来源需重新核对。工作点复测沿用原记录。纯 AI 自动工作流仍可从目标直接发起，独立于手动选择。

选择器中的「本地模板」可编辑和保存浏览器草稿。「已存草稿」可恢复原有模板草稿。JPA 名称需手填。连线没有物理耦合器编号时，可保存总体参数或手填草稿对象。手填信息不授予设备执行权限。[配置说明与回归检查](docs/manual-experiment-targets.md)

- **历史样例**提供两份保存实例。实验 31488 可逐点查看 Q11 的 51 个幅值、相位及 I/Q 读数，原分析记录的腔频率为 7.1898 GHz。实验 31489 保留 Q00、Q18 的配置，快照进度为 0%，没有测量结果。两份样例均可查看当时的执行参数。

目录、参数树及样例取自 2026-12-01 的《手动实验产品文档与复现数据包》。例如，ReadoutFreqDip 模板的左右扫描宽度各为 2.5 MHz，而实例 31488 执行时各为 5 MHz。可用 `python scripts/import_manual_reference_catalog.py <数据包路径>` 重新生成目录。在 `frontend/` 运行 `node --experimental-strip-types --test qa/manual-*.test.ts` 验证目录覆盖、模板草稿、样例数据和平台任务创建。

### 真机执行进度与后续开发

- **本地模板 · 待开发。** 53 个参考模板中，标为「本地模板」的条目目前可配置和保存草稿。要开放真机提交，需为对应方法接入测量程序，将目标器件和参数映射到仪器调用，并把采集数据和执行回执写回任务。网分和双比特真机流程也待接入。
- **已接入的 Q11 方法 · 待现场验收。** Rabi、T1 等已有 ArcLight 执行器。部署到 Windows 测控机后，先检查测量 Python 环境与 VISA 驱动，登记 Q11 对应的仪器和通道，核对接线并完成设备交接。首次联调可从 Q11 读出扫频开始，以新采集的曲线、任务回执及独立复测记录完成人工验收。

## 科学工作台的信号原理图

在「实验分析 → 科学工作台」选择第四个标签「信号原理图」。1× 总览从网分找腔开始，2× 检查端口接线与归档波形，4× 查看芯片等效电路与布洛赫态。下方的八步回放逐步显示 Reading、提取的参数以及后续实验如何使用它们。[打开主线原理图](http://127.0.0.1:8765/?scienceTab=schematic#science)

「制冷机温度」之后的「实测对照分析」保留了实测曲线叠加、模型残差和历史报告。已有报告地址继续定位原记录。[操作及验证方法](docs/experiment-console.md#科学工作台入口)

## 虚拟实验操作台

可从单比特或双比特蓝图的当前节点打开「虚拟实验操作台」，也可独立启动八号机数字孪生。目录包含蓝图的 15 个步骤、44 个归属方法，以及 13 个扩展和独立网分。脉冲实验可逐样本比较 Read in 与 Read out，复算积分窗内的 Reading。操作台与纯数据视图共享实验记录，可选深色仪器、浅色科研或高对比风格。 从[单比特蓝图回放](http://127.0.0.1:8768/?flow=single)可沿用网分记录，依次查看八步虚拟实验的发射设备、返回波形和传给后续配方的读数。

独立的信号原理图版从四台核心设备起步。放大到 2× 可对照端口、归档 XY、Read in / Read out 和积分窗，4× 可查看低温芯片等效电路和布洛赫态。[打开信号原理图](http://127.0.0.1:8768/signal-schematic.html)

已有 LeeQ 环境和前端构建时，在本仓库运行 `.venv-leeq/bin/python -m backend.server --console-only --port 8768`，浏览器打开 [本机虚拟实验操作台](http://127.0.0.1:8768/)。安装、参数含义和验收方法见[操作台手册](docs/experiment-console.md)。

## 本次源码更新

- 增加可随项目迁移的 F8 原生库副本、默认关闭的 F8 执行器及 Python 3.12 依赖清单；预检只校验本地环境和来源哈希，不自动连接设备。
- 增加异址 ArcLight 站点配置示例、历史证据的项目内重定位校验，以及分块采集回执的重算核验。
- 增加布洛赫球实验视图、蓝图实时进度呈现和历史归档导出辅助工具。真实历史采集仍只保留在本机归档。

- 增加 16 块 Rabi 采集和智能任务的分层采样、质量停止、暂停与恢复。
- 增加稳定性测量、科学实验工作台、Flux 和交错 RB 等原生方法，以及科学记录对比。
- 增加脉冲预览、布洛赫球回放及报告历史页。具体真机可用性仍以任务配置和采集回执为准。

- 新增多比特工作区、实验会话、芯片与设备部署版本、人工测量工作台和任务级操作。
- 新增文档表格与 OCR 导入、显式 ArcLight 资源绑定，以及报告结果页和停止回执的展示改进。
- 可用 `requirements-documents*.txt` 安装文档处理依赖。少部分只针对现场交接或历史采集记录的测试，在缺少对应本地夹具时会明确跳过。

- 蓝图提供当前实验浮动聊天，带入任务及所选节点；支持最小化、新对话和刷新后恢复。
- 本地归档按任务保留采集、尝试和报告记录，通过登记编号及 SHA256 关联文件；备份时需同时保留数据库与相关数据目录。
- 桌面可从当前任务快照导出 PPT，重复请求沿用同一导出任务，完成后下载并登记到本地归档。导出使用下述本地运行库配置。
- 增加受条件约束的 RB 诊断入口，以及候选采集和独立复测的联合 shots 预算预检；保留原生分析、冻结门槛和独立验证流程。

## 环境与启动

需要 Windows、Node.js 24+、npm 和 Python 3.11+。API 使用标准库及随仓库提供的经验 Runtime；真机测量另外需要与设备匹配的 NumPy/SciPy/matplotlib、VISA、驱动和测量 Python 环境。

在仓库根目录执行：

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix desktop ci
$env:QCAL_PYTHON = (Get-Command python).Source
npm --prefix desktop start
```

首次 Electron 安装有下载问题时，可执行 `npm --prefix desktop run setup:electron`。桌面通过本机服务显示界面，默认 API 为 8765、模型服务为 8766，均监听 loopback。

也可在两个终端分别运行 `node agent/src/server.mjs` 和 `python -m backend.server --agent-port 8766`，前端仍需先构建。`scripts/start.ps1` 保留实验电脑的 Python 路径，移机请核对或使用上述显式命令。

## 配置与会员

将 `config/runtime.example.json` 复制为 `config/runtime.local.json` 后按现场修改。核对适配器配置中的 Python、VISA、仪器地址、通道映射和原生来源清单。适配器默认全局关闭；实际任务还需设备交接确认。示例不能证明另一台设备已就绪。

使用异址 ArcLight 时，将 `config/arclight-site.example.json` 复制为 `config/arclight-site.local.json`，填写本机测量解释器和两把共享锁，再显式确认锁归属。使用可选 F8 时，将 `adapters/f8_bundled_profile.json` 复制为 `config/f8.local.json`，按现场修改解释器和接线；依赖见 `requirements-measurement-f8-py312.txt`。这些本机配置均不会进入源码快照。

在桌面会员入口自行登录 Ziyor；登录文件使用 Windows DPAPI 保存到本机运行目录，不在仓库中。独立模型连接参考 `agent/local.env.example`，实际 `agent/local.env` 和密钥不得提交。会员模型请求可能消耗账户额度。

`adapters/arclight_runtime/` 和 `adapters/f8_runtime/` 是隔离的原生副本。原生代码与其 SHA 清单需成套管理，不应在冻结任务中静默改动代码或门槛。移机需重新核对并独立复测；当前平台尚未接入 qoskit、网分和双比特真机流程。

模型输入过大时，仅在模型视图中对逐点摘要抽样并标明数量/索引，原始数据和验收不变。供应商可能返回超时、空正文或输出上限错误，这些状态不能当作执行了下一步实验。

## 打包桌面

```powershell
npm --prefix desktop run pack
.\start-platform.cmd
```

`pack` 生成 `desktop/dist/win-unpacked/`，需保留完整目录。构建会生成 `desktop/resources/` 内 Node 运行时和本机项目/Python 配置；移机后应重新配置/构建。

源码不带实验电脑的 `desktop/release.json`；缺省启动器使用 `desktop/dist/win-unpacked/QuantumControl.exe`。需要固定已验证包时，生成 schema 1 的 release 文件，填写相对 EXE 路径、版本和 SHA256。`scripts/start-desktop.ps1 -CheckOnly` 只检查入口，不启动设备。

## 离线检查

```powershell
npm --prefix frontend test
npm --prefix agent test
npm --prefix desktop test
node --test tests/report_pptx_model.test.mjs
python -m unittest discover -s tests -p "test_*.py"
```

完整 Python 测试中有依赖现场数学环境、历史文件或驱动的项目；缺少环境时按实际结果记录，不得将软件测试视为真机验收。

## 数据和报告

运行状态与采集结果写入本地 `data/`。刷新或重新打开界面仍使用同一任务。暂停/终止通过任务控制执行，关闭窗口不会结束后台实验；`stop-platform.cmd` 只请求 API 在无活动采集/决策/待核查回执时关闭。

桌面 PPT 导出使用 `backend/report_exports.py`、`scripts/export_reader_pptx.mjs` 和 `scripts/validate_reader_pptx.py`；红色模板已包含。将 `config/reporting.example.json` 复制为 `config/reporting.local.json`，按本机安装位置填写 `runtimeNodeModules` 和 `nodeExecutable`。其中模块目录必须包含 `@oai/artifact-tool/dist/artifact_tool.mjs`；也可用 `RUNTIME_NODE_MODULES` 提供模块目录。Artifact Tool 外部运行库未随源码打包，需先在本机安装可用版本。生成依赖现有任务快照与已登记图像，导出记录保存在 `data/report_exports/`。

旧离线 PPT 工具仍位于 `scripts/export_report_snapshot.py`、`scripts/export_report_pptx.mjs` 和 `scripts/finalize_report_pptx.mjs`，用法见 `scripts/report_assets/EXPORT_USAGE.txt`。界面同时提供 HTML/JSON 报告。

## 目录与来源

| 目录 | 内容 |
| --- | --- |
| frontend、desktop | 界面与 Windows 桌面壳 |
| backend | 实验控制、参数/证据状态、事件和接口 |
| agent | 模型循环、Ziyor 会员服务与受限工具 |
| adapters | ArcLight/F8 执行与原生分析副本 |
| knowledge、vendor/experience | 15 步方法、依赖和现场案例 |
| vendor/ziyor | 上游协议与工具校验源码 |
| tests、scripts | 离线测试、构建与报告工具 |

来源见 `THIRD_PARTY.md`、`source_manifest.json` 及各副本 provenance/manifest。本仓库不为所有来源材料重新授予统一许可证。项目不访问 `D:\qoskit-workspace`，原 F8/ArcLight 工作区不作为修改目标。
