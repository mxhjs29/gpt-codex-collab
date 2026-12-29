# GPT Codex Collab

[中文部署指南](README.md) · [Security](SECURITY.md) · [MIT](LICENSE)

Plan in ChatGPT, run code with Codex CLI on your own Linux host, then check the actual output and keep iterating in the same thread. The Mac runs an outbound Secure MCP Tunnel and a stdio MCP server. It relays tool calls to Linux over SSH. No inbound public MCP endpoint is needed.

This independent, self-hosted project includes no shared accounts, credentials or compute. Use a dedicated, unprivileged server account and a private workspace. Read [the security notes](SECURITY.md) before connecting. Tools and workflow instructions are in Chinese. You can request responses in English.

## 1. Check access and run the local tests

Make sure you can add a custom MCP server in [ChatGPT Plugins](https://chatgpt.com/plugins) and link your workspace in [Platform Tunnels](https://platform.openai.com/settings/organization/tunnels). These features depend on account and workspace policy.

On your Mac, use a path without spaces. If you downloaded a ZIP, extract it and run the last line from the project directory.

```sh
brew install uv
git clone https://github.com/mxhjs29/gpt-codex-collab.git
cd gpt-codex-collab
uv run --python 3.12 --with mcp==1.30.0 python -B -m unittest -v
```

The tests use an actual MCP client with a local SSH substitute and a fake model process. No server access or inference is needed.

## 2. Configure SSH and Codex

Set up SSH public key access to a non-root Linux account. Add this alias to `~/.ssh/config` on the Mac, replacing the three example values.

```sshconfig
Host collab-host
    HostName compute.example.org
    User research
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ForwardAgent no
```

Run `ssh collab-host` and verify the host fingerprint through a trusted channel. Linux needs `/usr/bin/python3` 3.8+ with SQLite, tar, and a recent [Codex CLI](https://developers.openai.com/codex/cli/) with access to your model provider. With Node.js and npm installed, run the following on Linux. Skip the installation or login step if already configured.

```sh
npm install -g @openai/codex
codex --version
codex login --device-auth
codex login status
exit
```

See [authentication](https://developers.openai.com/codex/auth/) if device login is unavailable. The worker prefers `~/.local/bin/codex` and then the non-interactive SSH PATH. The CLI must support `app-server`, `exec --json`, permission profiles, `--ignore-user-config` and `exec resume`.

## 3. Install from the Mac

Review [setup.sh](setup.sh). Run these commands from the checkout.

```sh
ssh -o BatchMode=yes collab-host 'echo SSH_OK'
sh setup.sh
```

The script warms up uv, copies only `worker.py` and `cuda_runner.py` to `~/.local/share/gpt-codex-collab/` on Linux, creates `~/collab-projects/example/`, and checks model discovery and folder access. Expect `OK: example/ accessible`. No model request is submitted. Existing files with different content are preserved. To upgrade, wait for jobs to finish, stop the tunnel and back up the old programs before moving them aside and reinstalling.

Use real subdirectories under `~/collab-projects/` for projects. Only place files there that you are willing to share with ChatGPT. File reads span the whole root. Task paths are relative, for example `example`. The service stores prompts and results in `~/.local/state/gpt-codex-collab/`.

## 4. Connect a private tunnel

Create a tunnel in [Platform](https://platform.openai.com/settings/organization/tunnels) and associate only your own ChatGPT workspace. This requires Tunnels Read and Manage. Download the full [tunnel-client](https://github.com/openai/tunnel-client/releases) binary for your Mac and put it on PATH. Check `tunnel-client runtimes connect --help`. These commands target version `0.0.23`.

Create a [restricted runtime key](https://platform.openai.com/settings/organization/api-keys) with Tunnels Read and Use. The plugin operator needs those permissions too. See the [official tunnel guide](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels). Never supply an admin key. In macOS zsh, run this block alone, then paste the key at the hidden prompt. It refuses to overwrite an existing file.

```sh
mkdir -p "$HOME/.config/gpt-codex-collab"
chmod 700 "$HOME/.config/gpt-codex-collab"
KEY_FILE="$HOME/.config/gpt-codex-collab/runtime.key"
(umask 077; set -C; printf 'Runtime key > '; read -rs key && printf '%s\n' "$key" > "$KEY_FILE")
```

Replace `YOUR_TUNNEL_ID`, then run this in the checkout on the Mac. Keep the checkout in place and the Mac online.

```sh
TUNNEL_ID='YOUR_TUNNEL_ID'
KEY_FILE="$HOME/.config/gpt-codex-collab/runtime.key"
tunnel-client runtimes connect \
  --alias gpt-codex-collab --profile gpt-codex-collab \
  --tunnel-id "$TUNNEL_ID" --runtime-api-key "file:$KEY_FILE" \
  --mcp-command "$(command -v uv) run --offline --python 3.12 --script $PWD/bridge.py"
tunnel-client runtimes status gpt-codex-collab
```

If the runtime cannot connect, check `tunnel-client doctor --profile gpt-codex-collab --explain` and the workspace association. Keep diagnostic output private.

## 5. Create the personal plugin

In [Plugins](https://chatgpt.com/plugins), choose **+ → Add custom MCP server**. Name it **GPT Codex Collab**, select **Tunnel** and choose your tunnel. This personal stdio bridge relies on private tunnel access. It has no separate OAuth layer. Select **No authentication** only inside this private setup, review the risk warning and choose **Create as a plugin**. Keep write approvals enabled. [Connection guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

Check that the plugin lists six tools. The read tools are `server_list`, `server_read`, `codex_options` and `codex_status`. The write tools are `codex_start` and `codex_continue`. Both can modify files and use Codex quota.

If [skills](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) are available, add the included [workflow](skills/gpt-codex-workflow/SKILL.md). Alternatively, use the following English instructions in your project or chat.

> With GPT Codex Collab, plan the work, define acceptance checks, then delegate implementation and experiments to server Codex. Keep the task ID. Poll for progress, inspect the files and independently check the results. If a check fails, resume the same task with evidence and a concrete fix. Respect read-only requests, permissions, time and spending limits. If blocked, report the last confirmed state and how to resume. Reply in English.

## Try it

1. Select the plugin. Ask “List the project directories and Codex models without starting a task.” Look for `example/` and your server’s model list.
2. Ask “In example, use CPU to write and run Python for the population standard deviation of [1, 3, 5]. Save result.json and verify it independently. Limit this to two turns.” The expected value is about **1.632993**.
3. Ask “Continue the same task and save the sample standard deviation as sample.json. Keep the old result.” Check that the task ID remains the same, the turn increases and the output is **2.0**.

Use `codex_options` for valid `model` and `reasoning_effort` values. Omitted values inherit the previous turn or the server defaults. `gpu` resets each turn. Use `-1` for CPU, a physical index for a particular GPU or omit it for automatic selection.

**Optional NVIDIA support.** On Linux, verify `/usr/bin/nvidia-smi`, `/usr/bin/bwrap`, unprivileged user namespaces and uv. Then run the following commands. Install your experiment dependencies separately in the project's `.venv`. Without it the runner uses system Python. Local idle checks and locks cannot reserve resources against other schedulers.

```sh
cd "$HOME/.local/share/gpt-codex-collab"
uv venv --python 3.12 cuda-env
uv pip install --python cuda-env/bin/python 'mcp==1.30.0'
nvidia-smi
bwrap --unshare-all --ro-bind / / -- /usr/bin/true
```

A completed turn still requires checking the actual outputs. If a connection drops, query the original task ID before retrying. ChatGPT can stop polling when a conversation ends. `tunnel-client runtimes stop gpt-codex-collab` stops the Mac entry point. A running server job can continue. For permanent removal, disconnect the plugin and revoke its runtime key and tunnel.
