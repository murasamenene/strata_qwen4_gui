# Strata 启动器

面向 Windows 的 **Strata / Qwen4-35B-A3B（q4-lite）** 桌面启动器。tkinter 原生界面，零第三方依赖，用来管理模型路径、启动引擎、查看日志、测速和保存预设。

## 功能

- 模型与配套文件选择、参数校验、启动参数预览
- 启动 / 停止引擎（清理整个进程树）、实时日志、显存信息
- MTP、DFlash2、Vision 图片阅读
- 思考预算、采样默认值、空闲卸载、并行与 Loop
- 预设、测速、原生高 DPI、`F11` 全屏 / `Esc` 退出

## 环境要求

- Windows 10 / 11
- Python 3.10+（带 tkinter，测试于 3.14），不需要 `pip install`
- 已安装 Strata 与 Qwen4-35B-A3B 的 q4-lite 引擎和模型文件；按 **Strata 0.1.79** 编写

## 快速开始

1. 双击 `start.bat`，或在本目录运行 `pythonw strata_launcher.pyw`。
2. 在“模型”页选择主模型 `.strata`、PLE `.gguf`、分词器目录；MTP、Vision、Loop 文件按需选择。
3. 调整参数后点“启动”。停止会结束整个进程树。

程序不带任何模型路径。第一次运行时模型字段为空；可以设置 `STRATA_MODEL_DIR` 指向按 `<root>\models\qwen4-35b-a3b\`、`<root>\packs\qwen4-35b-a3b-compact\tokenizer\`、`<root>\dflash2\` 组织的目录来自动预填。

Strata 不在默认位置时设置 `STRATA_HOME`（默认 `%LOCALAPPDATA%\Strata`）。`start.bat` 找不到 `pythonw` 时可设置 `STRATA_PYTHONW`，或直接用带 tkinter 的 Python 运行。

## DFlash2

在“MTP 与投机”页把草稿器设为 `dflash2`。草稿包需从官方单独下载，界面会显示检测状态和可复制的下载命令；下载后点“重新检测”再启动。草稿包缺失或 `parallel > 1` 时回退 MTP / 普通解码；Loop 开启时草稿器会被关闭。使用非标准模型目录时，把 `STRATA_MODEL_DIR` 指向 Strata 实际数据目录，确保草稿包下载位置与检测位置一致。

## Vision

在“模型”页启用“图片阅读”并选择 Vision 文件，阅读设备可选 `cpu` / `gpu` / `auto`。

> Strata 0.1.79 的 `/health` 和 `/v1/models` 会把 q4-lite 的图片能力误报为 `false`；实际 `/v1/chat/completions` 图片请求可用。只按元数据判断的客户端可能不显示图片入口。

## 其他

- 设置、预设、日志、运行配置都在 GUI 旁的 `config/`（已 gitignore）；启动器只访问本机 `127.0.0.1`，不含遥测。
- 测试：`python -m unittest discover -s tests -v`（43 项，不需要真实模型或引擎）。
- 不包含 Strata、模型权重或 DFlash2 草稿包；仅面向 Windows 和当前 Qwen4 / Strata 0.1.79 组合。
- 许可证：[MIT](LICENSE)。
