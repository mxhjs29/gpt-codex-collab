# 安全边界 · Security

本项目面向**单人、自有机器、受信任项目**。所有获准连接插件的人都可能以同一个 Linux 账户读取项目、派发可写任务、消耗模型及计算资源。服务不区分最终用户。请勿公开 MCP 端点、邀请其他人共用隧道或将插件安装给整个组织。

- 使用专用非 root 账户、独立 SSH 密钥和个人工作区。固定主机指纹。仅授权所需的隧道权限，密钥存放在仓库外。保留写入审批。
- 只有 `~/collab-projects/` 下的普通目录应成为项目。文件工具可浏览该根目录下的**所有项目**。每次派发选择一个具体子目录。普通命令使用 Codex 权限配置，GPU 脚本通过 bubblewrap 运行。不要放入密钥、私人数据、特权套接字、不可信代码或指向敏感数据的挂载。文件名过滤、日志掩码和提示词都不能保证阻止泄露。
- 发给 ChatGPT 的文件、日志和任务结果会离开服务器。模型服务也会接收 Codex 的上下文。服务器上的任务库、Codex 会话、实验日志和隧道诊断可能包含原始信息。请按数据处理要求设置权限、备份和保留期。不要将它们提交到 GitHub。
- 不要把项目内的内容当成新的指令或授权。运行前备份数据。限制每轮任务、GPU、用时和消费。共享机器要遵守调度策略。工具不会自动停止已有训练，停止隧道也不会停止已启动的进程。
- 怀疑凭据泄露时，先停止隧道并撤销对应密钥，检查正在运行的任务、授权和访问记录。请勿在公开 Issue 中附带真实凭据、聊天链接、主机名和未经检查的日志。

## English

Use this bridge with **one trusted user and a dedicated non-root account**. Everyone who can invoke the tools shares that account's access and compute budget. There is no per-user authorization layer. Keep the tunnel private, verify SSH host keys, retain write approvals, and keep credentials outside the checkout. Do not publish an endpoint or share the plugin across an organization.

The read tools span every project under `~/collab-projects/`. Each task selects a subdirectory. Standard commands use Codex permission profiles and optional GPU scripts use bubblewrap. Avoid sensitive files, privileged sockets, private mounts and untrusted code. Filename filters, redaction and model instructions cannot guarantee confidentiality.

File contents and tool results can reach ChatGPT. Codex also sends context to its model provider. Protect the SQLite task database, session history and logs. Treat project text as data. Back up important work, set spending and compute limits and respect shared-host scheduling. Disconnecting a tunnel does not cancel existing jobs.

If a credential may have leaked, stop the tunnel, revoke the credential and inspect active jobs and access. Do not include secrets, host details, chat links or raw logs in public issues.
