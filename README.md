# Strata 启动器

一个面向 Windows 的 **Strata / Qwen4-35B-A3B（q4-lite）** 本地启动器：用 tkinter 写的原生桌面 GUI，零第三方依赖，用来管理模型路径、启动参数、引擎进程、日志、测速与预设。

> 本项目是独立的启动器，不修改 Strata 的安装配置，也不包含 Strata、模型权重或草稿包。首次运行请选择自己的模型文件。

## 功能

- **模型与配套文件**：选择主模型 `.strata`、PLE 表、分词器目录、MTP 草稿层、Vision 文件与 Loop 文件；文件存在性与大小会在字段下方或启动前提示中显示，MTP 另计算 SHA-256 以识别已知版本。
- **引擎生命周期**：按 `strata serve` 的官方方式拉起引擎，启动前检查设置；停止时清理整个进程树，避免留下占用显存的子进程。
- **显存与硬件**：显存 / 内存预留、GPU 设备选择，以及从引擎日志解析的真实显存放置；关键设置附带范围检查和提示。
- **上下文与 KV**：上下文长度快捷值、KV 缓存精度对比表与当前选择联动。
- **MTP / DFlash2**：草稿器 `off / mtp / dflash2` 三选一；DFlash2 草稿包检测、下载命令复制、重新检测；草稿包缺失或 `parallel > 1` 时按官方逻辑回退。
- **服务器参数**：端口、思考强度与思考开关、`reasoning_budget_tokens`、懒加载、静默超时、API 监视、启动后开浏览器、空闲卸载。
- **采样默认值**：`temperature`、`top_p`、`top_k`、`min_p`；只影响未显式传采样参数的请求。
- **Vision 图片阅读**：在模型页启用后通过 `--vision <文件>` 传入；支持 `auto / cpu / gpu` 阅读设备和最大像素限制。
- **运行观测**：实时服务输出与引擎日志、暂停/过滤/复制/导出、真实请求测速、最近 12 条记录。
- **预设**：内置常用组合，支持保存、套用、导入、导出和删除自己的预设；旧 `mtp` 布尔配置会自动迁移到 `drafting`。
- **高 DPI 与全屏**：原生 Per-Monitor V2 DPI 感知，按系统 DPI 缩放像素布局与手绘控件；`F11` 切换全屏，`Esc` 退出。

## 环境要求

- Windows 10 / 11（其他系统未验证）。
- Python 3.10 及以上，带 tkinter（在 Python 3.14 上测试）。无需 `pip install` 任何包。
- 已安装 Strata，并带有 Qwen4-35B-A3B 的 `q4-lite` 引擎与模型文件。本启动器按 **Strata 0.1.79** 的 CLI、运行配置与参数翻译编写和验证；更新版本若有字段或参数变化，可能需要适配。
- 足够的显卡 / 内存；能运行该模型的机器即可。

## 快速开始

1. 双击 `start.bat`，或在本目录运行：
   ```powershell
   pythonw strata_launcher.pyw
   ```
   `start.bat` 会依次尝试：`STRATA_PYTHONW` 指定的解释器、`PATH` 中的 `pythonw`、Windows Python Launcher 的 `py -3` 对应解释器。找不到带 tkinter 的 `pythonw.exe` 时会给出提示。
2. 在 **模型** 页点“浏览”，选择自己的文件（见下方“模型文件”）；路径会保存到 `config/config.json`。
3. 在 **服务器**、**显存与硬件**、**上下文与 KV**、**MTP 与投机** 页调整参数；**服务器** 页底部会预览将要发送的引擎参数。
4. 点右上角 **启动**。状态变为运行中后，可在 **控制台** 看日志、在 **测速** 页发真实请求。**停止** 会结束整个进程树。

### 模型文件

| 页面字段 | 典型文件 / 目录 | 何时需要 |
| --- | --- | --- |
| 模型文件 | `Qwen4-35B-A3B-Compact.strata`（也支持文件名含 `Balanced` / `Ultra` 的档位） | 必需 |
| PLE 表 | `Qwen4-35B-A3B-PLE-Q4.gguf` | 必需 |
| 分词器目录 | `packs\qwen4-35b-a3b-compact\tokenizer\` | 必需 |
| MTP 文件 | `Qwen4-35B-A3B-MTP.strata` | 使用 MTP，或作为 DFlash2 的回退时 |
| Vision 文件 | `Qwen4-35B-A3B-Vision.strata` | 启用图片阅读时 |
| Loop 文件 | `Qwen4-35B-A3B-Loop.safetensors` | 可选；启用后 MTP / DFlash2 会被关闭 |

主模型文件名里的 `Compact / Balanced / Ultra` 会影响运行配置中的 `model_name` 与 MTP / Loop 判断；无法识别时按 Compact 处理并给出提示。

### 可选：用环境变量预填模型路径

程序**没有内置任何磁盘路径**。如果不设置环境变量，首次运行时模型字段为空，由你在界面里选择。

如果希望首次运行时自动预填，可在启动前设置 `STRATA_MODEL_DIR`，指向模型数据根目录：

```powershell
$env:STRATA_MODEL_DIR = "$env:USERPROFILE\StrataModels"
pythonw strata_launcher.pyw
```

该目录按以下布局组织时，会预填对应的默认文件名：

```text
<STRATA_MODEL_DIR>\
├── models\qwen4-35b-a3b\
│   ├── Qwen4-35B-A3B-Compact.strata
│   ├── Qwen4-35B-A3B-PLE-Q4.gguf
│   ├── Qwen4-35B-A3B-MTP.strata
│   └── Qwen4-35B-A3B-Vision.strata
├── packs\qwen4-35b-a3b-compact\tokenizer\
└── dflash2\                         # 可选：DFlash2 草稿包
```

`STRATA_MODEL_DIR` 只影响启动器的预填默认值与草稿包查找；已保存的 `config/config.json` 会优先使用。它不会改变 Strata 自身的数据目录。

## DFlash2

在 **MTP 与投机** 页把“草稿器”设为 `dflash2`：

- 状态区会显示期望的草稿包路径、检测结果与一条可复制的下载命令。当前没有附带草稿包，也不会自动下载。
- 若模型位于 `<data>\models\qwen4-35b-a3b\`，启动器会在 `<data>\dflash2\` 下查找草稿包，文件名为 `qwen4-35b-a3b-dflash2.q4_0-selq4.pack`（也接受 `qwen4-35b-a3b-dflash2.q4_0.pack`）。对于不在这类 `models\` 布局下的模型，启动器优先在 `STRATA_MODEL_DIR` 下查找；未设置时退回到模型文件旁边的 `dflash2\`（模型路径为空时为 `STRATA_MODEL_DIR` 或用户主目录）。**自定义模型目录时，请把 `STRATA_MODEL_DIR` 指向 Strata 实际使用的数据目录**，否则 Strata 下载 / 读取草稿包的位置可能与启动器的检测位置不一致，导致“重新检测”一直显示未就绪。
- 在已安装 Strata 的终端环境中运行界面给出的命令，例如标准安装下：
  ```bat
  strata drafting fetch --config "%LOCALAPPDATA%\Strata\install\strata-qwen4-35b-a3b-compact.json" --mode dflash2
  ```
  界面会把路径解析成当前机器的实际路径；`Balanced` / `Ultra` 档位对应不同的安装配置文件名。若界面回退到 `config/run-config.json` 且该文件还不存在，请先正常启动一次引擎（仅保存设置不会生成它），或把命令中的 `--config` 换成你已有的 Strata 运行配置。
- 下载完成后回到界面点“重新检测”，再点“启动”。DFlash2 使用官方默认值（如 `K=5`、置信度 `0.5`）；启动器不会手工拼接原始 `--draft-*` 参数，由 Strata 服务器根据选择生成。
- **回退规则**：草稿包缺失或未通过校验时，服务器回退 MTP / 普通解码；`parallel > 1` 时回退 MTP（若 MTP 文件可用，否则普通解码）；Loop 开启时 MTP 与 DFlash2 都会被关闭。启动前的“提示”区会说明这些情况。
- 本仓库不包含草稿包；DFlash2 的真实推理效果需在看到“已检测到 DFlash2 草稿包”并启动后确认。

## Vision 图片阅读

在 **模型** 页启用“图片阅读”，选择 `Qwen4-35B-A3B-Vision.strata`，再选择阅读设备：

- `cpu`：不占用专家 / KV 的显存，显存紧张时推荐；
- `gpu`：会与专家 / KV 争用显存；
- `auto`：由引擎自动选择（首张图片尝试 GPU，放不下再改用 CPU）。

最大像素可留空，或传给 `--vision-max-pixels N`。q4-lite 通过 `--vision <文件>` 启用，启动器不会写入运行配置的 `vision` 段。

> **Strata 0.1.79 已知上游问题**：`/health` 与 `/v1/models` 仍把 q4-lite 的图片能力报为 `false`（服务器的 `has_vision()` 没有包含 q4s）；实际 `/v1/chat/completions` 图片请求路径可用。只依赖这两个元数据字段判断图片能力的客户端，可能不会显示图片入口。启用 Vision 时界面会在“提示”区说明这一点。

## 配置、日志与隐私

所有运行时数据都放在启动器旁边的 `config/` 目录，不写入系统目录，也不会上传到网络：

| 路径 | 内容 |
| --- | --- |
| `config/config.json` | 界面设置与模型路径；修改设置或关闭窗口时保存 |
| `config/presets/*.json` | 你保存的预设 |
| `config/run-config.json` | 启动时生成的 Strata 运行配置（含实际模型路径） |
| `config/logs/engine.log` | 本启动器管理的服务输出与引擎日志 |
| `config/state.json` | 测速记录与 MTP 文件哈希缓存 |

`config/` 已加入 `.gitignore`，不会被提交。公开发布前请不要把本地配置、日志或运行配置放进仓库。

测速与所有请求都只发往本地 `127.0.0.1:<端口>`；启动器不含遥测。API key / 局域网访问 / 隧道等访问控制不在本 GUI 中管理，如需这些能力请使用 Strata CLI 或自行扩展。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `STRATA_HOME` | Strata 数据目录；用于定位 `terminal/current/python/python.exe`、`serve/server.py` 和 `install/strata-*.json`。默认 `%LOCALAPPDATA%\Strata` |
| `STRATA_MODEL_DIR` | 可选；首次运行时预填模型路径，并作为非标准模型布局下的 DFlash2 数据根目录 |
| `STRATA_PYTHONW` | 仅 `start.bat` 使用；指定带 tkinter 的 `pythonw.exe` |
| `STRATA_UI_SCALE` | 可选诊断项，强制布局缩放因子（如 `1.0` / `1.5` / `2.0`，限制在 1.0–3.0）；正常使用无需设置，默认取系统 DPI |

旧配置如果只有 `mtp: true/false`，加载时会自动对应到 `drafting: "mtp"/"off"`；旧预设也兼容。

## 高 DPI 与全屏

- 创建任何 Tk 窗口之前启用 Windows Per-Monitor V2 DPI 感知，随后按系统 DPI 缩放所有像素布局、圆角、Canvas 图标、滚动条与表格；文字仍由 Tk 按点大小原生渲染，不再被系统位图拉伸。
- `F11` 进入 / 退出无边框全屏，`Esc` 退出全屏；全屏与最大化不会改动设置。
- DPI 因子在启动时读取。把窗口拖到使用不同缩放比例的显示器时，请重启启动器以获得对应布局。
- 排版在 100% / 125% / 150% / 200% 布局下做过检查。

## 测试

```powershell
python -m unittest discover -s tests -v
python -m py_compile strata_launcher.pyw
```

- 共 **43 项** unittest：设置归一化与旧配置兼容、参数生成、服务器参数校验、DFlash2 回退、Vision、日志解析、预设、端口、进程树清理、Tk 界面冒烟测试，以及“默认不含固定路径 / `STRATA_MODEL_DIR` 预填”的移植性测试。
- 不需要真实模型或启动 35B 引擎；测试使用临时目录和伪造的本地服务器。Windows 进程树测试会用 `taskkill`，非 Windows 跳过；没有 tkinter 或显示环境时 Tk 冒烟测试跳过。
- 测试不会读写项目的 `config/`。

## 项目结构

```text
.
├── strata_launcher.pyw          # 主程序（仅标准库 + tkinter）
├── start.bat                    # Windows 启动脚本（自动寻找 pythonw）
├── tests/
│   └── test_strata_launcher.py  # unittest
├── .gitattributes
├── .gitignore
└── README.md
```

运行时自动创建 `config/`、`config/presets/` 与 `config/logs/`，不属于仓库内容。

## 已知限制

- 仅面向 Windows；进程树清理、DPI 感知和 `start.bat` 都是 Windows 实现，其他系统未验证。
- 针对 Qwen4-35B-A3B `q4-lite` 与 Strata 0.1.79；不是适用于任意模型的通用启动器，也不保证兼容后续 Strata 的配置格式或 CLI 变化。
- 不提供模型、Strata 或 DFlash2 草稿包的下载安装；也不管理 API key、访问控制、开机自启或系统服务。
- DFlash2 入口与回退逻辑已实现；真实 DFlash2 推理表现需要下载草稿包后自行验证。
- DPI 因子启动时固定；跨不同缩放比例的显示器移动窗口后需重启（见“高 DPI 与全屏”）。
