r"""
抖店工作台及通用 Electron/Windows 应用多开隔离核心引擎
支持：
- 自动探测本机抖店工作台安装目录（兼容分发到其他设备）
- 自动解析 launcher_config.json 获取当前最新版本（如 1.3.2）下的 doudian.exe
- 四重数据隔离：--user-data-dir、USERPROFILE、APPDATA/LOCALAPPDATA、TEMP/TMP
- 错峰启动与按进程树精准关闭
- 绿色便携模式：打包为 exe 后，配置与隔离数据始终保存在 exe 同级目录
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional


APP_VERSION = "1.1.2"
DEFAULT_APP_DIR = r"D:\抖店工作台"
CONFIG_FILENAME = "instances.json"


def get_app_work_dir() -> Path:
    """获取软件运行工作目录：打包为 exe 时使用 exe 所在目录，脚本运行时使用源码目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_path(relative_path: str) -> Path:
    """获取打包后的内置资源路径（如 icon）。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative_path


def auto_detect_doudian_dir() -> str:
    """在其他设备上自动探测抖店工作台常见安装路径。"""
    candidates = [
        Path(r"D:\抖店工作台"),
        Path(r"C:\抖店工作台"),
        Path(r"E:\抖店工作台"),
        Path(r"C:\Program Files\抖店工作台"),
        Path(r"C:\Program Files (x86)\抖店工作台"),
    ]
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidates.append(Path(local_app) / "抖店工作台")
        candidates.append(Path(local_app) / "Programs" / "抖店工作台")

    for path in candidates:
        if path.is_dir() and resolve_target_exe(str(path)).is_file():
            return str(path)
    return DEFAULT_APP_DIR


@dataclass
class InstanceConfig:
    id: str
    name: str
    app_dir: str = DEFAULT_APP_DIR
    exe_override: str = ""
    data_root: str = ""
    extra_args: str = ""

    def resolved_data_root(self, base_data_dir: Path) -> Path:
        if self.data_root.strip():
            return Path(self.data_root.strip())
        return base_data_dir / self.id


def resolve_target_exe(app_dir: str, exe_override: str = "") -> Path:
    """
    自动解析目标程序可执行文件路径。
    - 如果指定了 exe_override，直接使用；
    - 如果 app_dir 下存在 launcher_config.json（抖店工作台标准结构），读取 cur_path 并定位 doudian.exe；
    - 否则尝试在 app_dir 下寻找 doudian.exe 或版本号子目录中的 doudian.exe。
    """
    if exe_override.strip():
        return Path(exe_override.strip())

    root = Path(app_dir)
    if root.is_file() and root.suffix.lower() == ".exe":
        return root

    launcher_cfg = root / "launcher_config.json"
    if launcher_cfg.is_file():
        try:
            data = json.loads(launcher_cfg.read_text(encoding="utf-8"))
            cur_path = data.get("cur_path", "").strip()
            if cur_path:
                candidate = root / cur_path / "doudian.exe"
                if candidate.is_file():
                    return candidate
        except Exception:
            pass

    direct = root / "doudian.exe"
    if direct.is_file():
        return direct

    if root.is_dir():
        for sub in sorted(root.iterdir(), reverse=True):
            if sub.is_dir():
                candidate = sub / "doudian.exe"
                if candidate.is_file():
                    return candidate

    return root / "抖店工作台.exe"


class MultiInstanceManager:
    def __init__(self, work_dir: Path):
        self.work_dir = work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.data_base_dir = self.work_dir / "IsolatedData"
        self.data_base_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.work_dir / CONFIG_FILENAME
        self.default_app_dir: str = auto_detect_doudian_dir()
        self.instances: List[InstanceConfig] = []
        self.running_procs: Dict[str, subprocess.Popen] = {}
        self.load_config()

    def load_config(self) -> None:
        if self.config_path.is_file():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                saved_default = raw.get("default_app_dir", "").strip()
                if saved_default:
                    self.default_app_dir = saved_default
                self.instances = [InstanceConfig(**item) for item in raw.get("instances", [])]
                if self.instances:
                    return
            except Exception:
                pass

        self.instances = [
            InstanceConfig(id="doudian_1", name="抖店工作台 · 分身 1（店铺A）", app_dir=self.default_app_dir),
            InstanceConfig(id="doudian_2", name="抖店工作台 · 分身 2（店铺B）", app_dir=self.default_app_dir),
        ]
        self.save_config()

    def save_config(self) -> None:
        payload = {
            "default_app_dir": self.default_app_dir,
            "instances": [asdict(inst) for inst in self.instances],
        }
        self.config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_default_app_dir(self, new_dir: str, update_existing: bool = True) -> None:
        self.default_app_dir = new_dir.strip()
        if update_existing:
            for inst in self.instances:
                if not inst.exe_override.strip():
                    inst.app_dir = self.default_app_dir
        self.save_config()

    def get_instance(self, inst_id: str) -> Optional[InstanceConfig]:
        for inst in self.instances:
            if inst.id == inst_id:
                return inst
        return None

    def add_instance(self, name: str, app_dir: str = "", exe_override: str = "") -> InstanceConfig:
        idx = 1
        existing_ids = {i.id for i in self.instances}
        while f"doudian_{idx}" in existing_ids:
            idx += 1
        inst = InstanceConfig(
            id=f"doudian_{idx}",
            name=name.strip() or f"抖店工作台 · 分身 {idx}",
            app_dir=app_dir.strip() or self.default_app_dir,
            exe_override=exe_override.strip(),
        )
        self.instances.append(inst)
        self.save_config()
        return inst

    def remove_instance(self, inst_id: str, delete_data: bool = False) -> None:
        self.stop_instance(inst_id)
        inst = self.get_instance(inst_id)
        if inst and delete_data:
            data_root = inst.resolved_data_root(self.data_base_dir)
            if data_root.exists():
                self._unlink_user_shell_folders(data_root)
                shutil.rmtree(data_root, ignore_errors=True)
        self.instances = [i for i in self.instances if i.id != inst_id]
        self.save_config()

    def is_running(self, inst_id: str) -> bool:
        proc = self.running_procs.get(inst_id)
        if proc is None:
            return False
        if proc.poll() is None:
            return True
        self.running_procs.pop(inst_id, None)
        return False

    def get_pid(self, inst_id: str) -> Optional[int]:
        if self.is_running(inst_id):
            return self.running_procs[inst_id].pid
        return None

    def running_count(self) -> int:
        return sum(1 for inst in self.instances if self.is_running(inst.id))

    USER_SHELL_FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "Links")

    def _create_junction(self, link_path: Path, target: Path) -> None:
        if not target.is_dir():
            return
        if link_path.exists() or link_path.is_symlink():
            return
        link_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def _link_user_shell_folders(self, root: Path) -> None:
        """
        将分身 USERPROFILE 下的常见用户文件夹（桌面/文档/下载/图片/快速访问等）以及
        AppData\\Roaming\\Microsoft\\Windows\\Network Shortcuts（网络位置，如共享文件夹）
        通过目录联接(Junction)映射到真实用户目录，同时保持抖店自身数据完全隔离。
        """
        if os.name != "nt":
            return
        real_profile = Path(os.environ.get("USERPROFILE", "")).resolve()
        if real_profile.is_dir():
            for folder in self.USER_SHELL_FOLDERS:
                self._create_junction(root / folder, real_profile / folder)

        real_appdata = Path(os.environ.get("APPDATA", "")).resolve()
        if real_appdata.is_dir():
            real_net_shortcuts = real_appdata / "Microsoft" / "Windows" / "Network Shortcuts"
            iso_net_shortcuts = root / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Network Shortcuts"
            self._create_junction(iso_net_shortcuts, real_net_shortcuts)

    def _unlink_user_shell_folders(self, root: Path) -> None:
        """清理分身目录前，先显式移除所有目录联接点本身，确保绝对不会触碰用户真实目录中的文件。"""
        if os.name != "nt":
            return
        links = [root / folder for folder in self.USER_SHELL_FOLDERS]
        links.append(root / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Network Shortcuts")
        for link_path in links:
            if link_path.exists() or link_path.is_symlink():
                try:
                    os.rmdir(link_path)
                except OSError:
                    pass

    def prepare_isolated_dirs(self, inst: InstanceConfig) -> Dict[str, Path]:
        root = inst.resolved_data_root(self.data_base_dir)
        paths = {
            "root": root,
            "user_data": root / "UserData",
            "roaming": root / "AppData" / "Roaming",
            "local": root / "AppData" / "Local",
            "temp": root / "Temp",
        }
        for p in paths.values():
            p.mkdir(parents=True, exist_ok=True)
        self._link_user_shell_folders(root)
        return paths

    def launch_instance(self, inst_id: str) -> int:
        inst = self.get_instance(inst_id)
        if not inst:
            raise ValueError(f"未找到分身配置: {inst_id}")

        if self.is_running(inst_id):
            return self.running_procs[inst_id].pid

        exe_path = resolve_target_exe(inst.app_dir, inst.exe_override)
        if not exe_path.is_file():
            raise FileNotFoundError(
                f"找不到目标程序：\n{exe_path}\n\n请点击顶部“更改抖店目录”选择本机抖店工作台的安装文件夹。"
            )

        dirs = self.prepare_isolated_dirs(inst)

        env = os.environ.copy()
        env["USERPROFILE"] = str(dirs["root"])
        env["APPDATA"] = str(dirs["roaming"])
        env["LOCALAPPDATA"] = str(dirs["local"])
        env["TEMP"] = str(dirs["temp"])
        env["TMP"] = str(dirs["temp"])

        cmd = [str(exe_path), f"--user-data-dir={dirs['user_data']}"]
        if inst.extra_args.strip():
            cmd.extend(inst.extra_args.strip().split())

        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

        proc = subprocess.Popen(
            cmd,
            env=env,
            cwd=str(exe_path.parent),
            creationflags=creationflags,
        )
        self.running_procs[inst_id] = proc
        return proc.pid

    def stop_instance(self, inst_id: str) -> bool:
        proc = self.running_procs.get(inst_id)
        if not proc:
            return False
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                proc.terminate()
        self.running_procs.pop(inst_id, None)
        return True

    def launch_all(self, delay_seconds: float = 2.5) -> Dict[str, int]:
        results: Dict[str, int] = {}
        for idx, inst in enumerate(self.instances):
            if not self.is_running(inst.id):
                pid = self.launch_instance(inst.id)
                results[inst.id] = pid
                if idx < len(self.instances) - 1:
                    time.sleep(delay_seconds)
        return results

    def stop_all(self) -> None:
        for inst_id in list(self.running_procs.keys()):
            self.stop_instance(inst_id)

    def clear_instance_data(self, inst_id: str) -> None:
        if self.is_running(inst_id):
            raise RuntimeError("请先关闭该分身再清理数据！")
        inst = self.get_instance(inst_id)
        if not inst:
            return
        data_root = inst.resolved_data_root(self.data_base_dir)
        if data_root.exists():
            self._unlink_user_shell_folders(data_root)
            shutil.rmtree(data_root, ignore_errors=True)
        self.prepare_isolated_dirs(inst)
