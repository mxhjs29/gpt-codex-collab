# GPT Codex Collab

**在 ChatGPT 网页提出需求，让服务器上的 Codex 写代码、跑实验，再由 ChatGPT 读回文件、核对结果、继续修改。**

Self-hosted MCP server for ChatGPT and Codex CLI. Plan in chat, run coding tasks on a remote Linux machine over SSH, review the output and resume the same session. CPU and optional NVIDIA GPU support.

[English setup](README.en.md) · [快速部署](#快速部署) · [试跑一个任务](#试跑一个任务) · [安全边界](SECURITY.md) · [MIT](LICENSE)

```mermaid
flowchart LR
    A["ChatGPT 网页<br/>规划与验收"] <-->|Secure MCP Tunnel| B["你的 Mac<br/>stdio MCP"]
    B <-->|SSH| C["你的 Linux 服务器<br/>Codex CLI"]
    C --> D["项目代码、测试与实验日志"]
    D -->|按需读回| A
```

> 这是原「4090 协作」的自部署版，普通 CPU 服务器也能使用。每个人都要连接自己的账号、隧道和机器。本项目不提供服务器、模型额度或共享密钥。独立社区项目，与 OpenAI 无官方隶属关系。

## 先看一次协作

在对话中选择 **GPT Codex Collab**，告诉它你希望得到什么。

> 在 example 目录写一个 Python 脚本，计算 [1, 3, 5] 的总体标准差。用 CPU 运行，保留脚本与 result.json。请你读回结果，独立复算，误差超过 0.000001 就在原任务修复复测。最多两轮。

ChatGPT 先确定验收条件并记录任务号，服务器 Codex 负责实现和运行。ChatGPT 随后读回脚本和结果，比较预期值 **1.632993**。继续说「把它改成样本标准差，另存为 sample.json」，应沿用原任务号，预期值为 **2.0**。这是可复现的示例，具体输出以你的运行记录为准。

## 快速部署

先确认 [ChatGPT 插件页](https://chatgpt.com/plugins) 有添加自定义 MCP 的权限，并且你的 [Platform 组织](https://platform.openai.com/settings/organization/tunnels) 可以关联目标 ChatGPT 工作区。功能受账号、工作区及管理员策略影响。没有相应权限时，仍可运行第 1 步的本地测试。

| 位置 | 需要准备 |
| --- | --- |
| Mac | Git、OpenSSH、[uv](https://docs.astral.sh/uv/getting-started/installation/)、[OpenAI tunnel-client](https://github.com/openai/tunnel-client/releases)，部署后需保持在线 |
| Linux | 独立的非 root 用户，SSH 密钥登录，`/usr/bin/python3` 至少 3.8 且带 SQLite，tar，已登录的 [Codex CLI](https://developers.openai.com/codex/cli/)，能联网访问所用模型 |
| OpenAI | 创建隧道需要 Tunnels Read 和 Manage。运行密钥及连接者需要 Read 和 Use。参见[官方权限说明](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) |

### 1. 在 Mac 获取代码并自检

建议使用不含空格的路径。已有 uv 可跳过第一行。下载 ZIP 的用户直接进入解压后的目录，从最后一行开始。

```sh
brew install uv
git clone https://github.com/mxhjs29/gpt-codex-collab.git
cd gpt-codex-collab
uv run --python 3.12 --with mcp==1.30.0 python -B -m unittest -v
```

首次运行会下载依赖。看到 `OK` 即通过本地测试。客户端使用真实 MCP stdio 协议，SSH 和模型执行在临时目录内模拟，不接触你的服务器，不扣模型额度。

### 2. 连接自己的 Linux 服务器

在 Mac 的 `~/.ssh/config` 为目标服务器添加下列配置，替换地址、用户名和密钥路径。别名保留 `collab-host`。使用已配置好公钥认证的专用账户，切勿把私钥复制到项目中。

```sshconfig
Host collab-host
    HostName compute.example.org
    User research
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ForwardAgent no
```

在 Mac 执行 `ssh collab-host`，首次连接先通过可信渠道核对主机指纹。进入 Linux 后执行以下命令。若已安装并登录，可直接检查状态。

```sh
# 仅在已安装 Node.js 和 npm 且尚无 Codex CLI 时执行
npm install -g @openai/codex
codex --version
codex login --device-auth
codex login status
exit
```

如果设备登录未启用，按[官方登录指南](https://developers.openai.com/codex/auth/)完成登录。服务器程序优先查找 `~/.local/bin/codex`，其次使用非交互 SSH 的 PATH。Codex 需要支持 `app-server`、`exec --json`、`--ignore-user-config`、权限配置和 `exec resume`。

### 3. 在 Mac 一条命令安装服务端

先读一遍 [setup.sh](setup.sh)。回到仓库根目录，在 Mac 执行以下命令。

```sh
ssh -o BatchMode=yes collab-host 'echo SSH_OK'
sh setup.sh
```

脚本预热本地 MCP 依赖，只传 `worker.py` 和 `cuda_runner.py`，检查远程示例目录和实际模型列表。看到 `OK: example/ accessible` 即表示 SSH、文件读取和模型发现成功。这个检查不会派发编程任务。

| 服务器位置 | 用途 |
| --- | --- |
| `~/collab-projects/example/` | 第一个试验项目。其他项目也请放入 `~/collab-projects/` 下的独立子目录 |
| `~/.local/share/gpt-codex-collab/` | 服务端程序和可选 GPU 工具环境 |
| `~/.local/state/gpt-codex-collab/` | 首次查任务或派发后创建，保存任务、提示、结果及锁文件，请按私密数据保护 |

工作目录要真实存在，不可用符号链接。工具参数填写 `example` 或 `my-project/src` 这样的相对路径。读取范围覆盖整个项目根目录，只把愿意交给 ChatGPT 处理的项目放进去。开始前请看[安全边界](SECURITY.md)。

### 4. 把 Mac 接入自己的 Secure MCP Tunnel

1. 在 [Tunnels](https://platform.openai.com/settings/organization/tunnels) 创建私人隧道，关联准备使用的 ChatGPT 工作区，复制 Tunnel ID。不要关联其他人的工作区。
2. 从页面的 **Download tunnel-client** 或[官方发行页](https://github.com/openai/tunnel-client/releases)下载对应 Mac 架构的完整客户端，按官方说明放入 PATH，确认 `tunnel-client runtimes connect --help` 可用。命令示例对应 `0.0.23`。
3. 在 [Platform API keys](https://platform.openai.com/settings/organization/api-keys) 创建仅授予 Tunnels Read 和 Use 的运行密钥。不要使用管理员密钥。按下面的命令在 Mac 终端单独输入，粘贴时不会回显。文件位于仓库之外。

```sh
mkdir -p "$HOME/.config/gpt-codex-collab"
chmod 700 "$HOME/.config/gpt-codex-collab"
KEY_FILE="$HOME/.config/gpt-codex-collab/runtime.key"
(umask 077; set -C; printf 'Runtime key > '; read -rs key && printf '%s\n' "$key" > "$KEY_FILE")
```

已有密钥文件时上面的命令会拒绝覆盖。保持在同一终端的仓库根目录，将下方的 `YOUR_TUNNEL_ID` 换成自己的隧道 ID，然后连接。

```sh
TUNNEL_ID='YOUR_TUNNEL_ID'
KEY_FILE="$HOME/.config/gpt-codex-collab/runtime.key"
tunnel-client runtimes connect \
  --alias gpt-codex-collab --profile gpt-codex-collab \
  --tunnel-id "$TUNNEL_ID" --runtime-api-key "file:$KEY_FILE" \
  --mcp-command "$(command -v uv) run --offline --python 3.12 --script $PWD/bridge.py"
tunnel-client runtimes status gpt-codex-collab
```

确认运行正常后继续。保留本地仓库路径，移动仓库后需重新配置启动命令。本项目通过出站隧道连接，无需把 SSH 或 MCP 端口开放给公网。

### 5. 在 ChatGPT 创建个人插件

1. 打开 [Plugins](https://chatgpt.com/plugins)，点 **＋ → Add custom MCP server**，名称填写 `GPT Codex Collab`。
2. Connection 选择 **Tunnel**，选自己的隧道。此 stdio 服务依靠私人隧道及工作区权限控制访问，服务本身没有额外 OAuth 登录，认证项选 **None / No authentication**。只供本人使用，不要分享给其他账号。
3. 阅读风险提示，选择 **Create as a plugin**。核对下表的六个工具，保留写入审批，先只安装给自己。[官方接入说明](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
4. 如果有技能编辑入口，把 [SKILL.md](skills/gpt-codex-workflow/SKILL.md) 加入插件或个人技能，启用后网页端会按文件中的流程规划、派发、检查和复测。没有技能入口时，把文件正文或下方简版指令放进当前对话或项目指令。[技能说明](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)

> 使用 GPT Codex Collab 时，先确认目标目录，给出计划和可验证的通过条件。在我授权的范围内派发给服务器 Codex，记录任务号，主动查进度，读回产物独立验收。未通过就在同一任务内说明差异并复测。遵守我给的预算、轮数和只读限制。遇到审批、阻塞或证据不足，说明续接点，不要宣称完成。

## 试跑一个任务

在新对话里选中插件，按顺序发送这三条消息。

| 步骤 | 发给 ChatGPT 的话 | 如何判断成功 |
| --- | --- | --- |
| 只读 | 只列出项目根目录和可用模型，不要启动任务。 | 看到 `example/` 和服务器模型列表 |
| 执行 | 在 example 中用 CPU 写 Python 计算 [1,3,5] 的总体标准差并生成 result.json。请复算验收，最多两轮。 | 有任务号，读回数值约 1.632993，保留脚本 |
| 续接 | 在同一任务改算样本标准差，结果放在 sample.json，保留旧结果。 | 同一任务号，轮次增加，两个文件都在，新值为 2.0 |

写入与追问会修改服务器文件并使用 Codex 额度。`completed` 只说明本轮 Codex 结束，实验仍需看日志和产物。网页停止运行后不会自动无限轮询。服务器进程可能继续执行，恢复对话后先查原任务号。

## 六个 MCP 工具

| 工具 | 作用 |
| --- | --- |
| `server_list` | 浏览目录，每次最多 80 项，可用 `next_offset` 翻页 |
| `server_read` | 读取 UTF-8 文本，每次最多 16 KiB，偏移量按字节计算 |
| `codex_options` | 查询服务器默认模型、可选模型和各自的推理强度 |
| `codex_start` | 提交新任务，需要 `task_id`、`directory` 和 `prompt` |
| `codex_status` | 查询进度或最近任务，`wait_seconds` 最长 10 秒 |
| `codex_continue` | 传原任务号、最近结束的 `after_turn` 与新 `prompt`，恢复原 Codex 会话 |

任务号为 6–64 位字母、数字、连字符或下划线，以字母或数字开头。连接超时先查状态，重试时保持任务号、轮次和参数一致。同一目录或其父子目录内不能同时启动另一项本项目管理的任务。

模型参数为 `model` 和 `reasoning_effort`。新任务省略时使用服务器默认值，追问时沿用上一轮，换模型时默认使用该模型的推荐强度。`gpu` 每轮独立，省略时按任务选设备，`-1` 指定 CPU，非负整数指定物理 GPU。实际使用情况以运行证据为准。

## 可选 NVIDIA GPU

先跑通 CPU 示例。需要 NVIDIA GPU 时，请在服务器上确认有 `/usr/bin/nvidia-smi`、`/usr/bin/bwrap`、可用的非特权用户命名空间和 uv，再执行下列命令。

```sh
cd "$HOME/.local/share/gpt-codex-collab"
uv venv --python 3.12 cuda-env
uv pip install --python cuda-env/bin/python 'mcp==1.30.0'
nvidia-smi
bwrap --unshare-all --ro-bind / / -- /usr/bin/true
```

`cuda-env` 仅供工具使用。实验脚本使用项目里的 `.venv/bin/python` 或系统 Python，需预先装好训练依赖。GPU 工具只接受项目内 Python 脚本，返回物理卡号、退出码和日志。它检查正在计算的进程与利用率，在同一部署内加锁，无法替代共享集群的作业调度器。未启用 GPU 时默认走 CPU。若服务器限制命名空间，请联系管理员，不要关闭安全限制。

## 排障和维护

| 现象 | 先检查 |
| --- | --- |
| SSH 失败 | 运行 `ssh -o BatchMode=yes collab-host 'echo SSH_OK'`，检查指纹、密钥代理和网络。勿关闭主机校验 |
| shell 里有 Codex，安装时找不到 | `ssh collab-host 'command -v codex; ls -l ~/.local/bin/codex'`。确认非交互环境也能找到 CLI 及其运行时 |
| 模型查询成功但任务失败 | 在 Linux 检查 `codex login status`、额度、模型访问和沙箱。查询模型不等于推理成功 |
| ChatGPT 看不到隧道 | 核对工作区关联、Tunnels Read 和 Use，执行 `tunnel-client doctor --profile gpt-codex-collab --explain` |
| Mac 休眠或中途断线 | 恢复 Mac 网络，先查 `tunnel-client runtimes status gpt-codex-collab`，再查原任务号 |
| 已有不同版本的服务端文件 | 脚本会停止。先等任务结束，停隧道，备份并核对远端两个程序文件，移走旧文件后重新安装。保留项目目录、状态库和 Codex 会话 |

停止本地入口用 `tunnel-client runtimes stop gpt-codex-collab`。这不会取消服务器已启动的任务。永久停用时，在 ChatGPT 移除插件并撤销对应的运行密钥和私人隧道。

## 项目来源

灵感来自 [ssh-remote-control](https://github.com/ezBuilder/ssh-remote-control) 和 [codex-from-chatgpt](https://github.com/joseanu/codex-from-chatgpt)。运行机制参考 [Codex 非交互执行](https://developers.openai.com/codex/noninteractive/) 与 [Codex 权限](https://developers.openai.com/codex/permissions/)。代码采用 [MIT 许可证](LICENSE)。
