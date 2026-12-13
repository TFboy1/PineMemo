import io
import json
import re
from datetime import datetime
from threading import Event

import paramiko

import memory

HOSTS = memory.ROOT / ".pineacam_hosts"
APP_DIR = "/maixapp/apps/pinememo"
QUEUE = "/root/.pinememo"
state = {"connected": False, "info": "未启用设备同步", "waiting": 0}


def connect(address, password):
    client = paramiko.SSHClient()
    client.load_host_keys(str(HOSTS))
    client.connect(address, username="root", password=password, timeout=6, banner_timeout=8,
                   auth_timeout=8, allow_agent=False, look_for_keys=False)
    client.get_transport().set_keepalive(10)
    return client


def install(address, password):
    with connect(address, password) as client, client.open_sftp() as remote:
        if "pinememo" not in remote.listdir("/maixapp/apps"):
            remote.mkdir(APP_DIR)
        elif "app.yaml" in remote.listdir(APP_DIR):
            with remote.open(f"{APP_DIR}/app.yaml", "rb") as manifest:
                if b"name: PineMemo" not in manifest.read(4096):
                    raise RuntimeError("目标目录已有其他应用，拒绝覆盖")
        if ".pinememo" not in remote.listdir("/root"):
            remote.mkdir(QUEUE, mode=0o700)
        for name in ["auto_shot.py", "main.py", "icon.png", "app.yaml"]:
            local = memory.ROOT / "board" / name
            dest = f"{APP_DIR}/{name}"
            remote.put(str(local), dest + ".new")
            with remote.open(dest + ".new", "rb") as uploaded:
                if uploaded.read() != local.read_bytes():
                    raise RuntimeError("文件传输不完整")
            remote.posix_rename(dest + ".new", dest)
        command = (f"python3 -m py_compile {APP_DIR}/main.py {APP_DIR}/auto_shot.py && "
                   "python3 /maixapp/apps/gen_app_info.py && "
                   "grep -F '[pinememo]' /maixapp/apps/app.info")
        _, stdout, stderr = client.exec_command(command, timeout=30)
        result = stdout.read().decode("utf-8")
        if stdout.channel.recv_exit_status() != 0 or "[pinememo]" not in result:
            raise RuntimeError(stderr.read().decode("utf-8"))
    print("松忆已安装，请在板子桌面打开 PineMemo / 松忆。")


def download(remote, path, limit):
    if not 0 < remote.stat(path).st_size <= limit:
        raise ValueError("设备文件大小异常")
    output = io.BytesIO()
    remote.getfo(path, output, max_concurrent_prefetch_requests=8)
    return output.getvalue()


def receive(remote, filename):
    if not re.fullmatch(r"[0-9a-f]{32}\.json", filename):
        raise ValueError("文件名无效")
    key = filename[:-5]
    stem = f"{QUEUE}/{key}"
    if not memory.received(key):
        item = json.loads(download(remote, stem + ".json", 8192))
        sizes = item["sizes"]
        files = {}
        for ext, limit in ((".jpg", 10485760), (".pcm", 610 * 32000)):
            if ext in sizes:
                files[ext] = download(remote, stem + ext, limit)
                if len(files[ext]) != sizes[ext]:
                    raise ValueError("传输未完成")
        marks = [int(mark) for mark in item.get("marks", []) if 0 <= mark <= 600]
        memory.insert(key, memory.Card(kind=item["kind"]),
                      datetime.fromtimestamp(item["time"], memory.ZONE), "PineaCAM",
                      files.get(".jpg"), files.get(".pcm"), marks)
    for ext in [".pcm", ".jpg", ".json"]:
        try:
            remote.remove(stem + ext)
        except FileNotFoundError:
            pass


def sync(address, password, stop: Event):
    state.update(info="正在连接")
    while not stop.is_set():
        try:
            with connect(address, password) as client, client.open_sftp() as remote:
                remote.get_channel().settimeout(25)
                while not stop.is_set():
                    names = [name for name in remote.listdir(QUEUE) if name.endswith(".json")]
                    state.update(connected=True, info="设备已连接", waiting=len(names))
                    for name in names:
                        if stop.is_set():
                            return
                        try:
                            receive(remote, name)
                            state["waiting"] -= 1
                        except (ValueError, KeyError, TypeError, OSError, OverflowError) as error:
                            state.update(info="有未完成记录，稍后重试")
                            print("同步异常:", type(error).__name__, flush=True)
                    stop.wait(4)
        except paramiko.AuthenticationException:
            state.update(connected=False, info="SSH 登录失败，请检查设备密码")
            return
        except paramiko.BadHostKeyException:
            state.update(connected=False, info="设备指纹变化，已停止连接")
            return
        except (OSError, EOFError, paramiko.SSHException):
            state.update(connected=False, info="设备离线，等待重连")
            stop.wait(10)
