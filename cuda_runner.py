"""Private stdio tool for server Codex. Only the selected project is writable."""
import fcntl
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from worker import ROOT, STATE, allowed, clean, opened

server = FastMCP("web_cuda")


def reserve(stack, pinned, count):
    info = ET.fromstring(subprocess.check_output(["/usr/bin/nvidia-smi", "-q", "-x"], timeout=6))
    selected = []
    for index, card in enumerate(info.findall("gpu")):
        if pinned != "auto" and str(index) != pinned:
            continue
        if any("C" in (p.findtext("type") or "") for p in card.findall("processes/process_info")):
            continue
        if card.findtext("utilization/gpu_util", "").strip() != "0 %":
            continue
        uuid = card.findtext("uuid")
        lock = stack.enter_context((STATE / (uuid + ".lock")).open("a"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            continue
        selected.append((index, int(card.findtext("minor_number")), uuid))
        if len(selected) == count:
            return selected
    raise ValueError("没有足够的空闲 GPU。请稍后重试或在任务允许时用 CPU。")


def sandbox(root, cards):
    args = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/dev/shm"]
    for path in ("/usr", "/sys", "/etc/ld.so.cache", "/etc/passwd", "/etc/group",
                 str(Path.home() / ".local/share/uv/python")):
        if os.path.exists(path):
            args += ["--ro-bind", path, path]
    for link in ("/bin", "/sbin", "/lib", "/lib64"):
        if os.path.islink(link):
            args += ["--symlink", os.readlink(link), link]
        elif os.path.isdir(link):
            args += ["--ro-bind", link, link]
    nodes = ["nvidiactl", "nvidia-uvm", "nvidia-uvm-tools"] + ["nvidia%d" % c[1] for c in cards]
    for node in nodes:
        device = "/dev/" + node
        if os.path.exists(device):
            args += ["--dev-bind", device, device]
    args += ["--bind", str(root), str(root), "--chdir", str(root)]
    # Hide private files and project control directories, even under nested projects.
    for base, dirs, files in os.walk(root):
        for name in dirs.copy():
            path = Path(base, name)
            if path.is_symlink():
                dirs.remove(name)
            elif name == ".venv":
                args += ["--ro-bind", str(path), str(path)]
                dirs.remove(name)
            elif not allowed(name):
                args += ["--tmpfs", str(path)]
                dirs.remove(name)
        for name in files:
            path = Path(base, name)
            if not allowed(name) and not path.is_symlink():
                args += ["--ro-bind", "/dev/null", str(path)]
    return args


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False))
def run_gpu(script: str, args: list[str], gpu_count: int = 1) -> dict:
    """Run a project Python script on idle NVIDIA GPU(s) with CUDA and no network.
    Supply a workspace-relative .py path and an argument list, not shell commands.
    Uses project .venv or system python3. Devices are numbered from cuda:0 inside the job.
    Returns physical GPU indices, log path, exit code and tail. No GPU is reserved until called.
    """
    root, pinned = sys.argv[1:]
    if not 1 <= gpu_count <= 100 or (pinned != "auto" and gpu_count != 1):
        raise ValueError("请核对 GPU 数量和指定卡号。")
    with opened(root) as (_, project), ExitStack() as stack:
        if project == ROOT or not script.endswith(".py"):
            raise ValueError("请指定项目内的 Python 脚本。")
        target = project / script
        target.relative_to(project)
        with opened(target, file=True):
            pass
        python = project / ".venv/bin/python"
        if not python.is_file():
            python = Path("/usr/bin/python3")
        cards = reserve(stack, pinned, gpu_count)
        env = dict(HOME="/tmp", PATH=f"{python.parent}:/usr/local/cuda/bin:/usr/bin:/bin",
                   LANG="C.UTF-8", CUDA_DEVICE_ORDER="PCI_BUS_ID",
                   CUDA_VISIBLE_DEVICES=",".join(c[2] for c in cards))
        cmd = sandbox(project, cards) + ["--", str(python), "-u", str(target), *args]
        with tempfile.NamedTemporaryFile(dir=project, prefix="gpu-", suffix=".log", delete=False) as log:
            result = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT)
            log.seek(max(0, log.tell() - 3500))
            return dict(physical_gpus=[c[0] for c in cards], exit_code=result.returncode,
                        log=str(Path(log.name).relative_to(ROOT)), tail=clean(log.read().decode(errors="replace")))


if __name__ == "__main__":
    server.run()
