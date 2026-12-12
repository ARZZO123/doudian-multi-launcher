"""
抖店工作台 · 独立多开管理器 (正式版 GUI)
基于 Python 标准库 tkinter 深度定制现代桌面界面，零第三方运行时依赖，适合打包为单文件 exe 分发。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from core import (
    APP_VERSION,
    MultiInstanceManager,
    get_app_work_dir,
    get_resource_path,
    resolve_target_exe,
)

# 启用 Windows 高 DPI 清晰渲染
if os.name == "nt":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


# 现代商务蓝灰配色方案
COLORS = {
    "nav_bg": "#0F172A",        # 深蓝黑顶栏
    "nav_fg": "#F8FAFC",        # 顶栏主文字
    "nav_sub": "#94A3B8",       # 顶栏副文字
    "page_bg": "#F1F5F9",       # 页面浅灰底色
    "card_bg": "#FFFFFF",       # 卡片纯白底色
    "card_border": "#E2E8F0",   # 卡片边框
    "text_main": "#0F172A",     # 主文字
    "text_sub": "#64748B",      # 次要文字
    "primary": "#2563EB",       # 科技蓝
    "primary_hover": "#1D4ED8",
    "danger": "#EF4444",        # 柔和红
    "danger_hover": "#DC2626",
    "success": "#10B981",       # 翠绿
    "success_bg": "#ECFDF5",
    "success_fg": "#047857",
    "muted_bg": "#F1F5F9",
    "muted_fg": "#475569",
    "btn_sec_bg": "#FFFFFF",
    "btn_sec_hover": "#F8FAFC",
    "btn_sec_border": "#CBD5E1",
}

FONT_FAMILY = "Microsoft YaHei UI"


class FlatButton(tk.Label):
    """自定义现代扁平按钮，支持悬停态与禁用态。"""

    def __init__(
        self,
        master,
        text: str,
        command=None,
        bg: str = COLORS["btn_sec_bg"],
        hover_bg: str = COLORS["btn_sec_hover"],
        fg: str = COLORS["text_main"],
        border_color: str | None = COLORS["btn_sec_border"],
        padx: int = 14,
        pady: int = 6,
        font_size: int = 9,
        bold: bool = False,
    ):
        weight = "bold" if bold else "normal"
        super().__init__(
            master,
            text=text,
            bg=bg,
            fg=fg,
            padx=padx,
            pady=pady,
            font=(FONT_FAMILY, font_size, weight),
            cursor="hand2",
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg,
            highlightcolor=border_color or bg,
        )
        self._command = command
        self._bg = bg
        self._hover_bg = hover_bg
        self._fg = fg
        self._enabled = True

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _on_enter(self, _e) -> None:
        if self._enabled:
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _e) -> None:
        if self._enabled:
            self.configure(bg=self._bg)

    def _on_click(self, _e) -> None:
        if self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if enabled:
            self.configure(bg=self._bg, fg=self._fg, cursor="hand2")
        else:
            self.configure(bg="#CBD5E1", fg="#64748B", cursor="arrow")

    def set_style(self, text: str, bg: str, hover_bg: str, fg: str, border_color: str | None = None) -> None:
        self._bg = bg
        self._hover_bg = hover_bg
        self._fg = fg
        self.configure(
            text=text,
            bg=bg,
            fg=fg,
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg,
        )


class MultiLauncherApp(tk.Tk):
    def __init__(self, work_dir: Path):
        super().__init__()
        self.title(f"抖店工作台 · 独立多开管理器 v{APP_VERSION}")
        self.geometry("900x640")
        self.minsize(800, 540)
        self.configure(bg=COLORS["page_bg"])

        # 加载自定义窗口图标
        ico_path = get_resource_path(os.path.join("assets", "app_icon.ico"))
        if ico_path.is_file():
            try:
                self.iconbitmap(default=str(ico_path))
            except Exception:
                pass

        self.manager = MultiInstanceManager(work_dir)
        self._card_widgets: dict = {}

        self._build_ui()
        self.refresh_list()
        self._schedule_status_poll()

    def _build_ui(self) -> None:
        # 1. 顶部深色品牌导航栏
        header = tk.Frame(self, bg=COLORS["nav_bg"], padx=24, pady=16)
        header.pack(fill="x")

        title_row = tk.Frame(header, bg=COLORS["nav_bg"])
        title_row.pack(fill="x")

        tk.Label(
            title_row,
            text="抖店工作台 · 独立多开管理器",
            bg=COLORS["nav_bg"],
            fg=COLORS["nav_fg"],
            font=(FONT_FAMILY, 15, "bold"),
        ).pack(side="left")

        tk.Label(
            title_row,
            text=f"v{APP_VERSION} 便携版",
            bg="#1E293B",
            fg="#38BDF8",
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=3,
        ).pack(side="left", padx=(10, 0), pady=(3, 0))

        FlatButton(
            title_row,
            text="⚙ 更改抖店目录",
            command=self.on_change_default_dir,
            bg="#1E293B",
            hover_bg="#334155",
            fg="#E2E8F0",
            border_color="#334155",
            padx=12,
            pady=5,
            font_size=9,
        ).pack(side="right")

        self.target_lbl = tk.Label(
            header,
            text="",
            bg=COLORS["nav_bg"],
            fg=COLORS["nav_sub"],
            font=(FONT_FAMILY, 9),
            anchor="w",
        )
        self.target_lbl.pack(fill="x", pady=(6, 0))
        self._refresh_target_label()

        # 2. 概览统计 + 主操作工具栏
        bar = tk.Frame(self, bg=COLORS["page_bg"], padx=24, pady=14)
        bar.pack(fill="x")

        # 左侧主操作按钮
        btn_group = tk.Frame(bar, bg=COLORS["page_bg"])
        btn_group.pack(side="left")

        self.btn_launch_all = FlatButton(
            btn_group,
            text="▶  一键启动全部（双开/多开）",
            command=self.on_launch_all,
            bg=COLORS["primary"],
            hover_bg=COLORS["primary_hover"],
            fg="#FFFFFF",
            border_color=None,
            padx=16,
            pady=8,
            font_size=9,
            bold=True,
        )
        self.btn_launch_all.pack(side="left", padx=(0, 10))

        self.btn_stop_all = FlatButton(
            btn_group,
            text="■  全部关闭",
            command=self.on_stop_all,
            bg=COLORS["btn_sec_bg"],
            hover_bg="#FEE2E2",
            fg=COLORS["danger"],
            border_color="#FECACA",
            padx=14,
            pady=8,
            font_size=9,
            bold=True,
        )
        self.btn_stop_all.pack(side="left", padx=(0, 10))

        FlatButton(
            btn_group,
            text="＋  新增分身",
            command=self.on_add_instance,
            padx=14,
            pady=8,
        ).pack(side="left", padx=(0, 10))

        FlatButton(
            btn_group,
            text="📂  数据总目录",
            command=self.on_open_base_dir,
            padx=12,
            pady=8,
        ).pack(side="left")

        # 右侧运行统计徽章
        self.stats_lbl = tk.Label(
            bar,
            text="",
            bg="#E2E8F0",
            fg="#334155",
            font=(FONT_FAMILY, 9, "bold"),
            padx=12,
            pady=6,
        )
        self.stats_lbl.pack(side="right")

        # 3. 可滚动分身卡片区
        body = tk.Frame(self, bg=COLORS["page_bg"], padx=24)
        body.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(body, bg=COLORS["page_bg"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.cards_frame = tk.Frame(self.canvas, bg=COLORS["page_bg"])

        self.cards_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 4. 底部状态栏
        footer = tk.Frame(self, bg="#FFFFFF", padx=24, pady=10, highlightthickness=1, highlightbackground=COLORS["card_border"])
        footer.pack(fill="x", side="bottom")

        self.status_var = tk.StringVar(value="就绪 · 每个分身拥有完全独立的 UserData、AppData 与 Temp 目录，进程与数据互不干扰。")
        tk.Label(
            footer,
            textvariable=self.status_var,
            bg="#FFFFFF",
            fg=COLORS["text_sub"],
            font=(FONT_FAMILY, 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        tk.Label(
            footer,
            text="数据隔离引擎：Native Isolation",
            bg="#FFFFFF",
            fg="#94A3B8",
            font=(FONT_FAMILY, 8),
        ).pack(side="right")

    def _on_mousewheel(self, event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _refresh_target_label(self) -> None:
        detected = resolve_target_exe(self.manager.default_app_dir)
        if detected.is_file():
            self.target_lbl.configure(
                text=f"✓ 已自动识别主程序：{detected}",
                fg="#34D399",
            )
        else:
            self.target_lbl.configure(
                text=f"⚠ 未在默认路径找到程序：{self.manager.default_app_dir}（请点击右上角“更改抖店目录”选择安装位置）",
                fg="#FBBF24",
            )

    def _refresh_stats(self) -> None:
        total = len(self.manager.instances)
        running = self.manager.running_count()
        self.stats_lbl.configure(text=f"运行中 {running} / 共 {total} 个分身")

    def refresh_list(self) -> None:
        for child in self.cards_frame.winfo_children():
            child.destroy()

        self._card_widgets.clear()

        for inst in self.manager.instances:
            running = self.manager.is_running(inst.id)
            pid = self.manager.get_pid(inst.id)
            accent_color = COLORS["success"] if running else "#CBD5E1"

            # 外层卡片容器（带细边框）
            card_outer = tk.Frame(
                self.cards_frame,
                bg=COLORS["card_bg"],
                highlightthickness=1,
                highlightbackground=COLORS["card_border"],
            )
            card_outer.pack(fill="x", pady=(0, 12))

            # 左侧状态色条
            accent_bar = tk.Frame(card_outer, bg=accent_color, width=5)
            accent_bar.pack(side="left", fill="y")

            # 右侧卡片主体
            card = tk.Frame(card_outer, bg=COLORS["card_bg"], padx=18, pady=14)
            card.pack(side="left", fill="both", expand=True)

            # 第一行：分身标题 + 状态徽章
            row1 = tk.Frame(card, bg=COLORS["card_bg"])
            row1.pack(fill="x")

            tk.Label(
                row1,
                text=inst.name,
                bg=COLORS["card_bg"],
                fg=COLORS["text_main"],
                font=(FONT_FAMILY, 11, "bold"),
            ).pack(side="left")

            badge = tk.Label(
                row1,
                text=f"● 运行中  PID: {pid}" if running else "○ 未运行",
                bg=COLORS["success_bg"] if running else COLORS["muted_bg"],
                fg=COLORS["success_fg"] if running else COLORS["muted_fg"],
                font=(FONT_FAMILY, 9, "bold" if running else "normal"),
                padx=10,
                pady=3,
            )
            badge.pack(side="right")

            # 第二行：程序路径与隔离目录
            exe_path = resolve_target_exe(inst.app_dir, inst.exe_override)
            data_root = inst.resolved_data_root(self.manager.data_base_dir)

            tk.Label(
                card,
                text=f"目标程序：{exe_path}",
                bg=COLORS["card_bg"],
                fg=COLORS["text_sub"],
                font=(FONT_FAMILY, 8),
                anchor="w",
            ).pack(fill="x", pady=(6, 0))

            tk.Label(
                card,
                text=f"隔离数据：{data_root}",
                bg=COLORS["card_bg"],
                fg=COLORS["text_sub"],
                font=(FONT_FAMILY, 8),
                anchor="w",
            ).pack(fill="x", pady=(2, 10))

            # 第三行：操作按钮组
            row3 = tk.Frame(card, bg=COLORS["card_bg"])
            row3.pack(fill="x")

            btn_toggle = FlatButton(
                row3,
                text="■ 关闭此分身" if running else "▶ 启动此分身",
                command=lambda iid=inst.id: self.on_toggle_instance(iid),
                bg=COLORS["danger"] if running else COLORS["primary"],
                hover_bg=COLORS["danger_hover"] if running else COLORS["primary_hover"],
                fg="#FFFFFF",
                border_color=None,
                padx=14,
                pady=5,
                font_size=9,
                bold=True,
            )
            btn_toggle.pack(side="left", padx=(0, 8))

            FlatButton(
                row3,
                text="📂 打开数据目录",
                command=lambda p=data_root: self._open_folder(p),
                padx=10,
                pady=5,
                font_size=8,
            ).pack(side="left", padx=(0, 8))

            FlatButton(
                row3,
                text="✏ 重命名",
                command=lambda iid=inst.id: self.on_rename_instance(iid),
                padx=10,
                pady=5,
                font_size=8,
            ).pack(side="left", padx=(0, 8))

            FlatButton(
                row3,
                text="🧹 清空数据",
                command=lambda iid=inst.id: self.on_clear_data(iid),
                padx=10,
                pady=5,
                font_size=8,
            ).pack(side="left", padx=(0, 8))

            if len(self.manager.instances) > 1:
                FlatButton(
                    row3,
                    text="🗑 删除",
                    command=lambda iid=inst.id: self.on_delete_instance(iid),
                    bg="#FFFFFF",
                    hover_bg="#FEE2E2",
                    fg=COLORS["danger"],
                    border_color="#FECACA",
                    padx=10,
                    pady=5,
                    font_size=8,
                ).pack(side="right")

            self._card_widgets[inst.id] = {
                "accent": accent_bar,
                "badge": badge,
                "toggle": btn_toggle,
            }

        self._refresh_stats()

    def _update_status_ui(self) -> None:
        for inst in self.manager.instances:
            widgets = self._card_widgets.get(inst.id)
            if not widgets:
                continue
            running = self.manager.is_running(inst.id)
            pid = self.manager.get_pid(inst.id)

            widgets["accent"].configure(bg=COLORS["success"] if running else "#CBD5E1")
            widgets["badge"].configure(
                text=f"● 运行中  PID: {pid}" if running else "○ 未运行",
                bg=COLORS["success_bg"] if running else COLORS["muted_bg"],
                fg=COLORS["success_fg"] if running else COLORS["muted_fg"],
                font=(FONT_FAMILY, 9, "bold" if running else "normal"),
            )
            if running:
                widgets["toggle"].set_style("■ 关闭此分身", COLORS["danger"], COLORS["danger_hover"], "#FFFFFF")
            else:
                widgets["toggle"].set_style("▶ 启动此分身", COLORS["primary"], COLORS["primary_hover"], "#FFFFFF")

        self._refresh_stats()

    def _schedule_status_poll(self) -> None:
        self._update_status_ui()
        self.after(1500, self._schedule_status_poll)

    def on_change_default_dir(self) -> None:
        selected = filedialog.askdirectory(
            title="选择抖店工作台安装文件夹（例如 D:\\抖店工作台）",
            initialdir=self.manager.default_app_dir if Path(self.manager.default_app_dir).exists() else "C:\\",
        )
        if not selected:
            return
        self.manager.set_default_app_dir(selected, update_existing=True)
        self._refresh_target_label()
        self.refresh_list()
        self.status_var.set(f"已更新默认抖店安装目录为：{selected}")

    def on_toggle_instance(self, inst_id: str) -> None:
        if self.manager.is_running(inst_id):
            self.manager.stop_instance(inst_id)
            self.status_var.set(f"已关闭分身 {inst_id}")
            self._update_status_ui()
        else:
            try:
                pid = self.manager.launch_instance(inst_id)
                self.status_var.set(f"已启动分身 {inst_id} (PID: {pid})")
                self._update_status_ui()
            except Exception as exc:
                messagebox.showerror("启动失败", str(exc))

    def on_launch_all(self) -> None:
        self.btn_launch_all.set_enabled(False)
        self.status_var.set("正在错峰启动所有分身（间隔 2.5 秒以确保数据与进程完全隔离）...")

        def worker() -> None:
            try:
                self.manager.launch_all(delay_seconds=2.5)
                self.after(0, lambda: self.status_var.set("所有分身已启动完成！"))
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("启动失败", str(exc)))
            finally:
                self.after(0, lambda: self.btn_launch_all.set_enabled(True))
                self.after(0, self._update_status_ui)

        threading.Thread(target=worker, daemon=True).start()

    def on_stop_all(self) -> None:
        self.manager.stop_all()
        self.status_var.set("已关闭所有由本管理器启动的分身。")
        self._update_status_ui()

    def on_add_instance(self) -> None:
        name = simpledialog.askstring("新增分身", "请输入新分身名称（如：抖店工作台 · 分身 3）：", parent=self)
        if not name:
            return

        use_default = messagebox.askyesno(
            "选择目标程序",
            f"是否使用当前默认的抖店工作台目录？\n{self.manager.default_app_dir}\n\n选择“否”可手动选择电脑上的其他 .exe 程序。",
            parent=self,
        )
        exe_override = ""
        if not use_default:
            exe_override = filedialog.askopenfilename(
                title="选择要多开的应用程序 (.exe)",
                filetypes=[("可执行文件", "*.exe"), ("所有文件", "*.*")],
            )
            if not exe_override:
                return

        self.manager.add_instance(name=name, app_dir=self.manager.default_app_dir, exe_override=exe_override)
        self.refresh_list()
        self.status_var.set(f"已新增分身：{name}")

    def on_rename_instance(self, inst_id: str) -> None:
        inst = self.manager.get_instance(inst_id)
        if not inst:
            return
        new_name = simpledialog.askstring("重命名分身", "请输入新的分身名称：", initialvalue=inst.name, parent=self)
        if new_name and new_name.strip():
            inst.name = new_name.strip()
            self.manager.save_config()
            self.refresh_list()

    def on_clear_data(self, inst_id: str) -> None:
        if self.manager.is_running(inst_id):
            messagebox.showwarning("提示", "该分身正在运行中，请先关闭后再清空数据。")
            return
        if not messagebox.askyesno(
            "确认清空数据",
            "确定要清空该分身的登录态、Cookie 和本地缓存吗？\n此操作不可恢复，且不会影响其他分身。",
        ):
            return
        try:
            self.manager.clear_instance_data(inst_id)
            self.status_var.set(f"已清空分身 {inst_id} 的独立数据目录。")
            messagebox.showinfo("完成", "该分身的数据已清空。")
        except Exception as exc:
            messagebox.showerror("操作失败", str(exc))

    def on_delete_instance(self, inst_id: str) -> None:
        inst = self.manager.get_instance(inst_id)
        if not inst:
            return
        confirm = messagebox.askyesnocancel(
            "删除分身",
            f"确定要删除“{inst.name}”吗？\n\n选择“是”：删除配置并同时清理其独立数据目录\n选择“否”：仅从列表移除，保留硬盘上的数据目录",
            parent=self,
        )
        if confirm is None:
            return
        self.manager.remove_instance(inst_id, delete_data=confirm)
        self.refresh_list()
        self.status_var.set(f"已删除分身：{inst.name}")

    def on_open_base_dir(self) -> None:
        self._open_folder(self.manager.data_base_dir)

    @staticmethod
    def _open_folder(path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(path))
        else:
            subprocess.Popen(["xdg-open", str(path)])


def main() -> None:
    work_dir = get_app_work_dir()
    app = MultiLauncherApp(work_dir)
    app.mainloop()


if __name__ == "__main__":
    main()
