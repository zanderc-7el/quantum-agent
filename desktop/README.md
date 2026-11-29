# Windows 本地桌面

日常双击项目根目录的 **`start-platform.cmd`**。它通过 `scripts/start-desktop.ps1` 读取 [release.json](release.json)，校验 EXE 在项目目录内及 SHA256，启动已经实际试用的 **0.1.2**：

`dist/win-unpacked/QuantumControl.exe`

当前版本包含报告子窗口关闭后保留主窗口的修复。当前发布使用 `dist/win-unpacked` 目录，入口和 SHA256 由 release.json 指定。删除 release.json 后启动器使用默认路径；内容无效或哈希不符时启动器报错，不回退到其他包。完整 `win-unpacked` 目录必须保留。

## 启动与运行

桌面打开独立 Windows 窗口，前端由本机 Python 服务提供。客户端检查并启动或复用本项目的实验 API 与模型服务；启动应用不会自动下发仪器测量。

实验 API 使用 `127.0.0.1:8765`。模型端口读取项目 `config/runtime.local.json` 的 `agentPort`，允许 8766 或 8767；本机当前为 **8767**，无此配置时兼容默认 8766。API 的实际模型端口和项目路径必须与桌面配置一致。

关闭主窗口只退出桌面，后台实验与模型服务继续运行。暂停、终止测量使用任务操作。`stop-platform.cmd` 只请求实验 API 在无活动任务或待核查回执的检查点关闭；执行中拒绝，不停止模型服务或仪器进程。

用户已在本机完成 Ziyor 会员登录，真实会员模型的对话、证据工具和实验提案已在 Q11 任务中运行。此前 fakeHTTP 截图仍是软件测试夹具。当前登录状态与本轮进度查看应用，不使用旧测试截图判断。

## 项目与依赖

桌面包包含 Electron、Node 24，读取现有平台工程及 Python 3.11+。项目数据库、模型配置和测控数据留在项目/现场目录。ArcLight 或 F8 的测量 Python、驱动和仪器配置由对应适配器负责。

随项目移动整个目录即可。桌面从 EXE 所在位置逐级查找包含 `backend/server.py`、`agent/src/server.mjs` 和 `frontend/dist/index.html` 的工程，在该工程内读取服务和资源。单独放置 EXE 时可通过 `QCAL_PROJECT_ROOT` 或 EXE 旁的 `desktop.config.json` 的 `projectRoot` 指定工程绝对路径，`QCAL_PYTHON` 和 `QCAL_NODE` 可指定系统解释器。随包 Node 首次使用时按 SHA256 保存到 `desktop/runtime/node/<hash>/node.exe`。

在任务报告中可查看图文报告，或导出国基量子红色模板的 PowerPoint。报告使用导出时的测量记录和原始图，文件下载打开本机保存对话框。生成 PPT 需要 Node.js 和项目文档依赖中的 python-pptx，预览图由本机 Office、兼容的 WPS 或 LibreOffice 渲染。多任务离线对比另有[导出命令](../scripts/report_assets/EXPORT_USAGE.txt)。

## 检查与构建

在项目根目录只检查发布入口，不启动窗口或服务：

```powershell
powershell.exe -NoProfile -File .\scripts\start-desktop.ps1 -CheckOnly
```

输出包括实际 EXE、版本、SHA256 和 `Started=False`。CheckOnly 出错时直接抛错，不弹出错误对话框。

桌面源码开发命令：`npm ci`、`npm run setup:electron`、`npm test`、`npm start`。构建命令：`npm run pack`、`npm run dist`、`npm run dist:installer`。源码 package.json 与已验证发布包版本可能不同；构建新包不会自动替换 release.json 指向的版本。发布新包应使用新的输出目录，验收后更新相对路径、版本和 SHA256。

构建打包桌面源码与运行时。首次安装 Electron 会按固定版本 SHA256 校验下载包。桌面和前端浏览器验收共用 `frontend/package-lock.json` 固定的 Playwright，首次验收先在 `frontend` 运行 `npm ci`。

日志：`desktop/runtime/logs/`。服务启动记录：`desktop/runtime/service-launches.jsonl`。Chromium 数据：`desktop/runtime/electron-profile/`。工程后端与模型服务分别管理自己的数据库。

已有 `npm run smoke:electron` 是开发期只读夹具，使用其脚本指定的包，不代表当前发布入口的真人/真机验收。日常入口以 release.json 和本次桌面试用记录为准。
