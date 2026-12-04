# 表面码计算模块

交付项目 `surface-code-lab` 提供了电路布局、时序、噪声模型、故障回放和采样算法。此处收录这些入口、其导入的 `vendor/qec_demo` 源文件（0.4.0）及两份运行配置。平台通过 `worker.py` 调用原有 Stim 和 PyMatching 计算。模型中的硬件参数用于仿真。

## 重建计算环境

在本目录使用 Python 3.12 创建独立环境。Windows PowerShell 操作如下。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "import numpy, pandas, stim, pymatching"
```

每次计算使用本目录下的环境及源代码。科学工作台加载默认配置后，在点击运行时发起采样。计算进程只通过标准输入输出与平台传递参数和结果。

## 操作台数据接口

从「实验分析 → 科学工作台 → 表面码」进入。页面中的码面位置（如 q0、q10）是仿真电路编号。导入一条标有实验比特的 H 门数据，会将其用于整套电路的 H 门基础噪声模型；局部位置的覆盖仍按当前电路设置生效。

- 「硬件与噪声设置 → H 单比特门」支持下载 JSON 格式示例、选择文件、预览和确认应用。接口标识为 `qcal.surface-code.single-gate/v1`。填写 `qubit`、`source` 和 `sourceKind`（`measurement` 或 `example`），`gate` 为 `H`，`metric` 为 `average_gate_fidelity`，`unit` 可用 `fraction` 或 `percent`。在单比特对称退极化模型下，H 门后总错误概率为 1.5 × (1 − 平均门保真度)。运行结果一并记录该输入的来源。
- 已有工作流导出的 `qcal-reader-report/1` 格式 `reader.json` 可显示已验收的 X/2 首测和独立复测值。该记录用于只读对照。
- 本地 HTTP 路由的前缀为 `/api/surface-code/`。`GET baseline` 读取配置。`POST layout` 与 `circuit` 生成码面和电路，`simulate` 返回采样结果，`replay` 返回故障轨迹。`sites`、`noise-positions`、`local-study` 与 `round-scan` 用于分析。写请求使用操作台会话令牌。这些接口在本机运行仿真，独立于机箱任务队列。
