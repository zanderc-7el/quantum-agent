# 超导量子自进化测控平台 · Windows 本地版

双击根目录 **`start-platform.cmd`** 打开独立桌面软件。入口读取 [desktop/release.json](desktop/release.json)，校验项目内的 EXE 路径与 SHA256，然后启动已验证的 **0.1.2** 版本：`desktop/dist/win-unpacked/QuantumControl.exe`。保留整个 `win-unpacked` 目录，不能只复制 EXE。

前端沿用提供的 v1.3.1 外观，后台由 Python 控制器管理真实实验状态，Ziyor 会员模型提出受约束的实验方案。当前默认执行器是 **ArcLight Q11**，F8 适配器保留为可选实现。软件启动本身不下发测量。

## 总 Agent 与多比特配置

总 Agent 可读取当前配置、任务、报告和允许范围内的源码，使用已登录的 Ziyor 会员模型。可以直接要求开始 Q11、暂停或终止选中任务，也可以保存芯片/接线草稿、明确发布配置和导出国基量子 PPT。已有 Q11 配置不要求重新导入文档；新增比特可手动填写或导入资料，发布后才能绑定新任务。

操作由 Python 控制器校验并执行，真实回执再交给模型继续分析；单条请求最多三轮、十项动作，重复提案不重复执行。保存草稿不自动确认物理身份、发布或启动。一个比特缺少配置时记录待处理原因，其他可用比特可继续排队。同一设备由控制器串行占用。多比特任务位于“实验任务”页面。

聊天输入框固定底部，默认查看最新消息，阅读历史时保持位置。蓝图主流程为蓝色、跨步依赖为紫色、回退为橙色。人工处理事项在中央显示；自动复测只更新节点。聊天中的导出状态可刷新恢复，只有生成完成的报告可下载。

软件测试、真实模型联调与真机测量分别记录。2026-11-20 的软件审查保持正式 Q11 任务暂停；新增配置通过软件测试不代表新增比特已经实测。

## 2026-11-18 实际试用记录

2026-11-18 的 Q11 任务 `wf-21886b19c3684a459a8b4bf553da452c` 已通过桌面 Computer Use 创建并执行真机测量。记录时 **1/13 项独立复测通过**：读出腔定频已验证，S21 功率扫描正在第 4 次增采。后续 Rabi、T1、T2 和 RB 尚未在本轮完成，最新进度以蓝图为准。

用户已完成 Ziyor 会员登录。会员模型的证据读取、提案校验和据此启动下一轮采集已实际运行。桌面刷新、暂停并保留部分数据、恢复使用新的操作编号、关闭再打开桌面后继续同一任务，以及报告子窗口关闭后保留主窗口均已试用。

记录见 [桌面真机试用记录](reports/Q11_ArcLight_桌面真机试用记录_20261118.json)。历史回放中的 Q11/Q18 图和指标仍标为历史数据，不计作本轮校准。

## 使用方式

1. 在工作看板打开或创建任务。真机任务需要完成任务级设备交接，外部测控程序占用设备时先释放连接。
2. 蓝图节点展示采集点数、原始曲线、参数、质量依据、尝试记录和回退规则。模型调整参数后，控制器校验并执行；读出变化会使相关下游结果需要复测。
3. 蓝图右下角的量子球打开当前实验讨论，沿用已登录的 Ziyor 模型，并带入当前任务及所选节点。浮窗提供最小化、新对话和发送；新对话保留旧记录，讨论不会下发测量。刷新后可继续同一对话。
4. “图文报告”先展示结论、指标和原图；历次尝试及 JSON 技术记录默认折叠。“导出国基量子 PPT”保存当前任务快照，生成完成后点击“下载 PPT”。
5. 暂停、终止实验使用任务按钮。关闭桌面窗口后，后台任务继续运行。

会员入口在左下角。退出会员后，任务等待模型连接，不自动改用其他账户。账户中的“验证连接”会发出一次真实模型请求并可能使用会员额度。模型服务端口由 [config/runtime.local.json](config/runtime.local.json) 控制，本机配置为 **8767**；实验 API 为 **8765**，均监听本机 loopback。

`stop-platform.cmd` 只向实验 API 请求检查点关闭。采集、决策或回执核查尚未结束时拒绝关闭；该入口不终止模型服务或仪器进程。

## 预算与验收

源码中的新任务默认值与本次任务的调整值分别如下：

| 范围 | shots 预算 | 每节点尝试上限 | 全任务尝试上限 |
| --- | ---: | ---: | ---: |
| 真机完整单比特流程，默认 | 每资源 30,000,000 | 3 | 40 |
| 主步骤流程，默认 | 每资源 8,000,000 | 3 | 40 |
| 本轮 Q11 完整任务，已调整 | 60,000,000 | 5 | 60 |

ArcLight **单次操作**另有 12,000,000 shots、15,000 点和 7200 秒的执行上限。候选采集与独立复测分别占用任务预算，增加任务预算不改变单次操作上限，不重置已预留计数，也不自动启动测量。

默认数值规则是诊断门槛。完成采集、拟合通过、独立复测通过和完整流程通过分别记录，不能把 AllXY、读出判别或 Rabi 拟合指标作为单门保真度。本轮还显式启用了 `capture-consistency/1`，对 AllXY 和 T2 的逐次采集一致性增加检查，保留原规则与参数版本。

## 已接入的测量流程

完整单比特任务包含 13 个节点：读出腔定频、S21 功率扫描、比特定频、幅度 Rabi、时间 Rabi、读出判别、读出优化、T1、AllXY、Ramsey、Spin Echo、CPMG 和单比特 RB。它们保留原 15 步方法库的归属；时间 Rabi、Ramsey 和 Echo 是单独采集的辅助方法。

RB 使用当前工作点的读出与 Rabi 验证回执，生成 reference 与 interleaved 分支及前后读出参照。只有真实结果和独立验证满足冻结规则，控制器才提交校准参数。前置参数变化后的旧图和原始数据继续保留，并标记需要复测。

网分控制、qoskit 执行和双比特硬件方法尚未接入当前平台。原经验 Runtime、Ziyor 来源代码及私有测量副本均保留来源记录。

## PPT 报告

桌面按钮已接入本地 PowerPoint 导出服务，读取一次冻结的数据库快照及已注册图片，采用红色国基量子模板。主结果页每页最多六图；按钮默认全部图附录每页 16 图，导出接口也支持 64 图。部分数据、失败采集、独立复测及正在运行的尝试分别呈现。结果汇总表可在 PowerPoint 中编辑。

每次导出具有独立操作编号，重复请求不会重复生成；生成中刷新页面继续查询同一任务。后台中断的导出明确标为中断，需要用户重新生成。文件、快照和文字审校记录位于 `data/report_exports/`，成功报告自动加入本地归档。实验状态变化后重新生成可获得新报告。

文字与 PPT 应用 [defensive-language-audit](knowledge/report-writing/defensive-language-audit/SKILL.md)：保留关键事实、证据范围和未通过原因，将技术细节移入可展开记录。模型对话完成两轮审校后才返回正文；审校不改变实验验收，也不代替人工审核。

PPT 生成使用 Node.js 和可重建的 Python 包 `python-pptx`，模板、页面布局和文字审校规则随项目保存。桌面和命令行共用项目内的导出代码。预览可使用 WPS、PowerPoint 或 LibreOffice。见 [PPT 导出说明](scripts/report_assets/EXPORT_USAGE.txt)。

## 本地实验数据库

实验状态、采集回执、历次尝试及报告元数据保存在 `data/platform.sqlite`。本平台的采集文件在 `data/runs/`，历史回放使用 `data/imports/artifacts/` 中按 SHA256 命名的副本。原机路径保存在来源字段中，下载和分析读取本项目内的文件。报告和测量记录都保留各自的内容版本。

蓝图顶部“本地实验数据库”可查看记录数量、归档内容和当前节点状态。归档中的“当次质量通过”属于该次记录，不等于现在仍然有效。真机采集、独立复测和历史回放分别标注。

当前只保存到本机，云端尚未配置，也没有发送数据。同步待办已持久保存；以后接入云端存储时可按归档编号和内容摘要同步。备份时应同时保留 SQLite 数据库、`data/runs/`、`data/report_exports/` 和登记的其他原始数据文件。

## 换电脑或更换项目目录

先在旧机等采集结束，关闭桌面并通过 `stop-platform.cmd` 等待实验 API 在检查点退出。复制整个 `quantum-control-platform` 文件夹，包括 `data/`、`knowledge/`、`vendor/`、`adapters/`、`config/` 和 `desktop/dist/win-unpacked/`。保留已停写数据库的主库及其同名日志文件。总 Agent 仍在运行时，迁移 `agent/runtime/agent.sqlite` 对话库应使用 SQLite 在线备份，或等 Agent 退出后复制。

虚拟环境、`node_modules`、`.document_deps*` 和缓存可在新电脑重建。移机时可排除 `agent/runtime/account.sealed`、`agent/runtime/private-config-backups/` 和 `agent/local.env`。会员凭据绑定原 Windows 用户，到新电脑重新登录。

| 用途 | 项目内的位置 |
|---|---|
| 桌面启动和前端 | `start-platform.cmd`、`desktop/release.json`、`frontend/`。桌面从 EXE 所在目录定位项目 |
| 总 Agent 与流程经验 | `agent/`、`vendor/ziyor/`、`vendor/experience/`、`knowledge/` |
| ArcLight 执行代码与 F8 原生库 | `adapters/arclight_runtime/`、`adapters/` 下各版本执行器、`vendor/f8-native/` |
| Q11 工作点、Q11/Q18 回放 | `knowledge/working_points/`、`reports/Q11_historical_workpoint_exact_recipe_20261118.json`、`data/imports/` |
| 实测、校准与报告 | `data/runs/`、`data/calibrations/`、`data/platform.sqlite`、`data/report_exports/` |
| 模板、审校与原版前端包 | `scripts/report_assets/`、`knowledge/report-writing/`、`vendor/source-archives/` |

在新位置运行 `python -m scripts.bundle_history` 可逐文件校验历史回放。第一次打开软件会按新目录定位已登记的证据，原始文件、来源信息和哈希保留。恢复运行到一半的硬件操作前，需要在新机核查设备状态；现场接线、机箱共享锁和测量 Python 按该机台配置。

八号机当前使用 `adapters/arclight_profile_v3.json`。ArcLight 和可选 F8 的可重建 Python 依赖分别见 `requirements-measurement-arclight-py312.txt` 和 `requirements-measurement-f8-py312.txt`。现场机箱使用 Windows VISA 驱动；共享锁路径须和使用同一机箱的其他测控程序约定一致。旧任务保留原配置指纹。跨目录切换后做 RB 或科学测量时，部分冻结执行器要求在新位置重新采集前置校准。

**新电脑接回八号机 Q11** 时，可选 `arclight-native-cy8-site`。将 [站点配置示例](config/arclight-site.example.json) 另存为 `config/arclight-site.local.json`，填写机箱端点、测量解释器绝对路径和两条实际共享锁的绝对路径。与现场核对两把锁后，将 `sharedLocksConfirmed` 设为 `true`。在 `config/runtime.local.json` 设置 `adapter` 为 `arclight-native-cy8-site`，移除原先指向 v3 的 `profile` 字段，保留原有模型端口。重启并通过设备预检后，新任务即绑定新机配置。旧版 Windows 的深层编译输出会遇到路径长度限制，可将项目放在较短的位置（例如 `C:/QCal`）。

**使用可选 F8** 时，按 `requirements-measurement-f8-py312.txt` 安装测量环境，选择 `f8-native-cy8`。默认配置为 `adapters/f8_bundled_profile.json`；本机解释器路径不同时可复制为 `config/f8.local.json` 并修改 `python`，在运行设置中移除旧的 `profile` 字段。预检会列出缺少的 Python 包。

桌面服务可用 `QCAL_PYTHON` 指定 API 解释器；直接运行 `scripts/start.ps1` 时可用 `QCAL_API_PYTHON`。文档识别和报告用到的公开 Python 包见 `requirements-documents.txt` 及对应 Python 版本的锁文件。前端可用 `npm ci` 和 `npm run build` 重建。同一台机箱的各个测控客户端须使用同一组占用锁。

Python 3.13 的图片识别还需要三个公开的 OCR 权重。在新环境安装 Python 依赖后运行 `py -3.13 scripts/prepare_ocr_models.py`，工具会下载并逐个校验 SHA256。Python 3.12 对应的 OCR 安装包已含权重。

## 软件检查

仅验证桌面入口，不启动应用或服务：

```powershell
powershell.exe -NoProfile -File .\scripts\start-desktop.ps1 -CheckOnly
```

离线测试可在项目根目录运行：

```powershell
python -B -X utf8 -m unittest discover -s tests -p 'test_*.py'
node --test tests/report_pptx_model.test.mjs
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix agent test
npm --prefix desktop test
```

部分 F8 数学测试需要对应 Python 3.12 环境；跳过项会在测试结果中列出。真实模型探针会调用已登录模型，见 [agent/README.md](agent/README.md)。浏览器调试入口仍可使用 `scripts/start.ps1 -OpenBrowser`，日常使用桌面入口。

接口和版本绑定规则见 [INTEGRATION_CONTRACT.md](INTEGRATION_CONTRACT.md)。桌面实现与构建说明见 [desktop/README.md](desktop/README.md)。
