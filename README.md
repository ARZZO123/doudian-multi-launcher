# 抖店工作台 · 独立多开管理器

专为 Windows 桌面端 `D:\抖店工作台`（以及通用 Electron / Chromium 桌面应用）打造的轻量化多开工具，实现**同一应用双开/多开、数据物理隔离、进程独立互不干扰**。

## 实现原理

1. **自动版本适配**：读取 `D:\抖店工作台\launcher_config.json` 中的 `cur_path`（如 `1.3.2`），自动定位到实际主程序 `doudian.exe`，后续抖店工作台自动更新版本后依然可用。
2. **四重数据隔离**：为每个分身在 `IsolatedData/<分身ID>/` 下创建完全独立的环境：
   - `--user-data-dir`：隔离 Chromium/Electron 的 Cookie、LocalStorage、IndexedDB、登录态与缓存。
   - `USERPROFILE`：隔离用户主目录配置。
   - `APPDATA` / `LOCALAPPDATA`：隔离 Windows 应用数据与本地缓存。
   - `TEMP` / `TMP`：隔离临时文件，防止读写冲突。
3. **错峰拉起与独立进程树管理**：一键多开时自动间隔 2.5 秒错峰启动，避免并发初始化锁冲突；关闭单个分身时仅终止该分身的进程树（`taskkill /F /T /PID`），完全不影响其他正在运行的分身。

## 使用方法

- 直接双击运行 `启动抖店多开器.bat`（无黑框启动图形界面），或在终端运行：
  ```powershell
  python app.py
  ```
- 程序默认已预置 **分身 1（店铺A）** 和 **分身 2（店铺B）**，点击 **“▶ 一键启动全部（双开/多开）”** 即可同时打开两个完全独立的抖店工作台。
- 支持随时新增第 3、第 4 个分身，或手动选择电脑上的其他 `.exe` 程序进行多开隔离。

## 可选：打包为独立 `.exe`

如果需要发给没有安装 Python 的电脑使用，可执行：
```powershell
pip install pyinstaller
pyinstaller --noconsole --onefile --name "抖店多开管理器" app.py
```
生成的独立可执行文件位于 `dist\抖店多开管理器.exe`。
