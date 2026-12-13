# <img src="board/icon.png" width="44" alt=""> 松忆 PineMemo

面向黑客松和展会的个人活动手记。用 **PineaCAM** 记下遇见的人、看过的展品和当时的灵感，回到电脑上按时间回顾、查找原话、跟进约定。

[![点击观看松忆 PineMemo 逛展演示，时长 33.6 秒](docs/demo/PineMemo-cover.png)](https://raw.githubusercontent.com/TFboy1/PineMemo/main/docs/demo/PineMemo.mp4)

**[观看产品演示](https://raw.githubusercontent.com/TFboy1/PineMemo/main/docs/demo/PineMemo.mp4)** · [下载 MP4](https://github.com/TFboy1/PineMemo/raw/refs/heads/main/docs/demo/PineMemo.mp4?download=1) · 33.6 秒 · 1080p

跟着一台巡检车，从点选「展品」、自动抓拍和筛选录音重点，一路看到每日复盘与 Markdown 导出。片中设备为三维模型，展品和录音时长为演示数据。

<details>
<summary>配乐署名</summary>

使用 Kevin MacLeod 的 [《Funkorama》](https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100474)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授权。片中对音乐做了节选、变速和淡出处理。

</details>

**没有板子也能试用。** 先用电脑记一笔，不需要模型文件或 MAP 密钥。要在现场使用，再下载本地语音模型并配对松果。

[快速开始](#快速开始) · [启用本地语音](#启用本地语音) · [连接松果](#连接松果) · [现场操作](#现场操作) · [常见问题](#常见问题)

## 快速开始

以下步骤适用于 Windows x64。先安装 [Node.js](https://nodejs.org/zh-cn/download)（建议 22.12+ 的 22.x 或 24.x）和 [uv](https://docs.astral.sh/uv/getting-started/installation/)，然后重新打开 PowerShell。启动脚本会通过 uv 准备 Python 3.12 环境。

### 1. 启动电脑端

[下载源码 ZIP](https://github.com/TFboy1/PineMemo/archive/refs/heads/main.zip)，解压到可写目录，双击 **`start.cmd`**。如果已安装 Git，也可以在 PowerShell 运行：

```powershell
git clone https://github.com/TFboy1/PineMemo.git
cd PineMemo
.\start.cmd
```

首次运行会联网安装依赖并构建网页。看到 `Uvicorn running on http://127.0.0.1:8765` 后，打开 [本机记忆库](http://127.0.0.1:8765)。使用期间保持窗口开启，按 `Ctrl+C` 停止服务。

### 2. 记下第一位朋友

1. 点击「记一笔 → 人物」，姓名填「小林」，关键内容填「小林做机器人导航。明天把项目链接发给他。」
2. 点「保存记忆」。时间线应该出现小林的卡片，「待跟进」中应该出现发链接的事项。
3. 按 `Ctrl+K` 搜「机器人」，点结果回到原记录。在「每日复盘」中选择日期，点「导出 Markdown」即可保存当天的文字手记。

> [!TIP]
> 以下所有命令都在包含 `main.py` 的项目根目录运行。需要继续使用网页时，另开一个 PowerShell 窗口。

## 启用本地语音

只做文字和照片记录可以跳过这一步。完整语音功能需要一次性下载约 **731 MB** 的模型与词表，下载后可离线使用。下列命令支持断点续传。

```powershell
New-Item -ItemType Directory -Force models | Out-Null
$asr = 'https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main'
$qwen = 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main'
curl.exe -fL --retry 3 -C - "$asr/model.int8.onnx" -o models/model.int8.onnx
curl.exe -fL --retry 3 -C - "$asr/tokens.txt" -o models/tokens.txt
curl.exe -fL --retry 3 -C - "$qwen/qwen2.5-0.5b-instruct-q4_k_m.gguf" -o models/qwen.gguf
```

打开「设备与设置」，确认语音模型已就绪且没有筛选模型缺失提示。首次处理时会校验 SHA-256。可点「记一笔 → 展品 → 录语音」，说一个产品的功能和价格，停止并保存，等时间线处理完成后点开回听。

## 连接松果

使用 PineaCAM 原厂系统（实测 MaixCAM2、MaixPy 4.12.6），电脑需要 Windows OpenSSH 客户端。板子先按 [官方上手指南](https://github.com/TheNight-Watch/pineacam-docs/blob/main/docs/01-上手.md) 联网。**MAP 账号绑定与电脑 SSH 配对是两件事**，本地记录不需要个人 API Key。

1. 电脑与板子连接同一可信 Wi-Fi 或手机热点。到板子「设置 → 设备信息」查看 IP。退出其他占用摄像头、麦克风或 NPU 的应用。
2. 如果电脑端服务已开启，在原窗口按 `Ctrl+C` 停止。运行下面的命令，按提示输入 IP。首次连接请核对设备指纹，确认是自己的板子再接受。密码是板子的 SSH 密码，不是 Wi-Fi 或 MAP 密码，输入时不会显示字符。

```powershell
$board = Read-Host '请输入松果的局域网 IP'
ssh -o UserKnownHostsFile=./.pineacam_hosts "root@$board" hostname
```

3. 看到设备主机名后，在**同一个窗口**安装板端应用，再启动同步服务：

```powershell
uv run --frozen --python 3.12 python main.py --board $board --install
uv run --frozen --python 3.12 python main.py --board $board
```

4. 打开 [本机记忆库](http://127.0.0.1:8765)，确认设备显示「设备已连接」。在松果桌面向后翻页，找绿色松果图标，英文系统叫 **PineMemo**，中文系统叫 **松忆**。

安装只更新 `/maixapp/apps/pinememo/` 并刷新桌面应用索引。以后设备 IP 不变、配对文件只有一个地址时，双击 `start.cmd` 即可同步，无需重复安装。IP 改变时重新执行配对和启动命令，跳过带 `--install` 的那行。

## 现场操作

> [!IMPORTANT]
> 先征得对方同意再点模式。点选后立即开始记录，红点与计时表示正在录音。无需另按快门。

| 模式 | 怎么用 | 最终保留 |
| --- | --- | --- |
| 人物 | 每次记录一位朋友，让对方单独清晰入镜几秒 | 一张优选人像，以及身份、项目、合作意向和约定等重点原声与文字 |
| 展品 | 对准展品或海报，稳住镜头并讲述亮点 | 一张清晰画面，以及名称、功能、参数、价格等重点原声与文字 |
| 灵感 | 口述自己的想法 | 完整录音和转写，不开摄像头 |

- **标记重点**：听到关键内容时点一下。优先保留标记前 5 秒、后 3 秒及相交的整句话。模型可能漏选，重要约定建议手动标记。
- **结束保存**：停止录音并选片，看到保存提示后再关机。板端单段满 10 分钟自动结束，电脑端单段最长 5 分钟。
- **离线逛展**：不带电脑也能采集。回到同一网络后，保持板子与电脑服务开启。电脑每 4 秒检查一次队列，成功入库后清理板端临时文件。「待同步」归零表示传输完成，不代表转写已完成。
- **回听与复盘**：记忆详情显示保留时长和原始时间区间。可以校正姓名、摘要和待办，或只删录音保留文字。时间线按北京时间归档，人物册、待跟进与搜索可跨日期查看。

## 数据与模型

- **照片**：板载 YOLO11 检测人脸，不识别身份。人物模式最多保留两张候选在内存中，由 SmolVLM 选一张。仅有一张时直接采用，模型不可用时按画质选择；没有合格人像则只记声音。展品按画质选片。
- **录音**：板端先暂存完整录音，同步后电脑用 [SenseVoice](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) 转写，再由 [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) 筛选。人物和展品处理成功后不留完整原音备份；没有重点且没有标记时不留音频。转写或筛选失败时保留原音供重试。升级前的历史记录不会自动裁剪。
- **存储**：电脑端只监听 `127.0.0.1`，数据在 `data/memories.db`，未额外加密。备份时先停止服务再复制数据库。删除记忆不影响已导出的文件和备份。
- **可选 MAP**：在「设备与设置」输入 [个人 API Key](https://platform.modelbest.cn/)，仅保存在当前页面内存中；也可在启动前设置 `MAP_API_KEY`。经确认后，「MAP 整理」「问 MAP」「MAP 复盘」会发送相关文字，仅勾选原照片时发送照片，不发送录音。使用 MiniCPM5-2B 或 MiniCPM-V-4.7-35B-A3B，可能消耗额度。[设备凭据不能替代个人密钥](https://github.com/TheNight-Watch/pineacam-docs/blob/main/docs/02-模型API.md)。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 电脑网页打不开 | 确认启动窗口未关闭，访问的是运行服务的电脑上的 `127.0.0.1:8765`。端口占用时不要重复启动。 |
| 桌面没出现松忆 | 先进入其他应用再返回桌面；仍未刷新时正常重启板子，再翻页查找 PineMemo。 |
| SSH 连接超时或设备离线 | 重新检查 IP 和网络隔离，必要时改用手机热点。指纹变化时先核实设备，不要跳过校验。 |
| 录音没有自动整理 | 检查 `models/` 下三个文件是否完整。下载中断可重跑对应命令；校验失败则重新下载损坏的文件。在记忆详情点「重新处理」。 |
| 只想用电脑，不想连接板子 | 已构建前端后运行 `uv run --frozen --python 3.12 python main.py`，不带 `--board` 或 `--paired`。 |

## 开发与检查

网页使用 Vue 3 + TypeScript，FastAPI 同时提供 API 与 `dist/` 中的静态文件。修改网页后需重新构建。板端代码位于 [board/](board/)，同步逻辑见 [bridge.py](bridge.py)，音频筛选见 [highlights.py](highlights.py)。

```powershell
uv sync --frozen --python 3.12
npm.cmd ci
npm.cmd run build
uv run --frozen python -m unittest -v
```

后端检查使用临时数据库和模拟 MAP 响应，不消耗云端额度。未安装 Qwen 或未提供真机参数时，对应检查会跳过。真机检查需先配对、安装应用并退出到板子桌面，另外下载 [公开的中文语音测试样本](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/test_wavs/zh.wav) 到 `models/zh.wav`，仅在当前进程提供 `PINEA_TEST_IP` 与 `PINEA_PASSWORD`。测试使用板载演示图和合成音频，不开启真实摄像头或麦克风。
