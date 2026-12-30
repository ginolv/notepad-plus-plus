# notepad-plus-plus

Windows 版 Notepad++ 的 **Python 跨平台实现**，用 **Python + Qt6（PyQt6 + QScintilla）** 编写。
产品名：`notepad-plus-plus`（显示文本 `Notepad++`），可执行程序：`npp`。

> 目标：与 C++ 版 [`notepad-plus-plus-linux`](../notepad-plus-plus-linux) 功能对等。
> 设计文档：`docs/superpowers/specs/KB261225-notepad.python.pyqt6.port.design.md`

## 技术栈

- **Python 3.14**（基准；代码按 3.11+ 语法书写）
- **PyQt6 6.12.x**（Qt 绑定，锁定 PyQt6 因为 QScintilla 只提供 PyQt6 wheel）
- **QScintilla 2.14.1**（Scintilla 编辑器内核，与 C++ 版同引擎）

## 架构

```
npp/
├── app.py        # 应用入口（--version / --check-update / 打开文件）
├── qt.py         # Qt 兼容层（所有 import 收口，未来可低成本切 PySide6）
├── core/         # 平台无关：编码/EOL/搜索/片段/会话/崩溃日志/更新器
├── platform/     # OS 服务：interfaces.py（9 接口）+ posix/darwin/win32
├── services/     # 领域服务：LSP/诊断/Git/扩展/格式化/调试
└── ui/           # 前端：main_window / editor(QScintilla) / tabs / dialogs / panels
```

三层边界（对应 C++ 版设计）：`core`（平台无关）/ `platform`（OS 服务）/ `ui`（前端）。

## 运行

### 用 uv（推荐）

[`uv`](https://docs.astral.sh/uv/) 是项目当前推荐的依赖与环境管理工具，会按 `.python-version`
（Python 3.14）创建 `.venv` 并生成/使用 `uv.lock`：

```bash
# 初始化环境（首次克隆后只需执行一次；等价于 make setup）
uv sync --all-extras

# 开发启动（等价于 make run）
uv run python run.py              # 空编辑器
uv run python run.py a.py b.py    # 打开文件

# 打印版本 / 安装为命令
uv run npp --version
uv run npp a.py b.py

# 测试（GUI 走 offscreen，无需显示器）
uv run python -m pytest tests/ -q
```

`uv run` 会在需要时自动同步依赖，无需手动激活环境。若需安装额外依赖（如 `cryptography`），
直接 `uv add cryptography` 即可，`uv.lock` 会随之更新。

### 用标准 venv / pip（备选）

```bash
cd notepad-plus-plus
.venv/bin/python run.py            # 空编辑器
.venv/bin/python run.py a.py b.py  # 打开文件
.venv/bin/python -m npp --version  # 打印版本
```

或安装为命令：

```bash
.venv/bin/pip install -e .
npp --version
npp a.py b.py
```

## 构建与分发（M9）

```bash
make setup          # uv sync --all-extras（初始化环境，推荐）
make release        # PyInstaller onedir → dist/notepad-plus-plus/
make release-deb    # 再打包成 .deb（Linux，需 dpkg-deb）
make desktop-install  # 为当前用户安装桌面入口/图标（Linux）
make desktop-uninstall
make icons            # 从 SVG 重新生成应用图标
make check-update     # 无窗口运行更新检查
```

- **冻结构建**：`make release` 产出自包含目录 `dist/notepad-plus-plus/`，
  在 Linux/macOS/Windows 间可原样搬运；`.deb` / `.dmg` / `.msi` 等安装包均基于它。
- **图标产物**：`tests/unit/test_packaging_manifest.py` 校验 `build_tools/icon/npp-256|128|64.png`
  存在、`.desktop` 含 `Icon=npp`、`.spec` 引用 `npp-256.png`。这些 PNG 由 `make icons`
  从 `npp.svg` 生成，**首次克隆后需先跑一次 `make icons`** 打包清单测试才会全绿
  （若 `.desktop`/`.spec` 与断言仍不一致，说明构建配置落后于测试，需同步引用）。
- **注意**：PyInstaller 需要**带共享库**的 Python（`--enable-shared`）。
  若默认解释器是静态构建（`sysconfig.get_config_var("Py_ENABLE_SHARED") == 0`），
  请用系统里带 `libpython3.*.so` 的解释器运行构建，并把项目 `.venv` 的
  `site-packages` 放进 `PYTHONPATH`（PyQt6/QScintilla 均为 abi3，可跨解释器导入）。
- **自动更新**：Help 菜单「Check for Updates…」读取 `<config>/update-manifest.json`
  （schemaVersion 1，按通道给出最新版/下载地址），完全离线可判；
  `make check-update` 走同一逻辑做无窗口检查。

## CI 与跨平台矩阵

| 工作流 | 触发 | 做什么 |
|---|---|---|
| `.github/workflows/ci.yml` | push / PR 到 `main` | 测试矩阵：`ubuntu-latest` × Python 3.11–3.14，另加 `windows-latest` 与 `macos-latest` 的 3.14；Qt 走 `QT_QPA_PLATFORM=offscreen` |
| `.github/workflows/release.yml` | `v*` tag 或手动 | 先在各自平台跑测试，再 `make release` 出 onedir，然后按平台打包：Linux → `.deb` + `.rpm` + `.AppImage` + `tar.gz`；macOS → `.dmg` + `tar.gz`；Windows → `.msi` + `zip`。产物上传为 Artifact，并在 tag 推送时创建 GitHub Release |

- Linux 平台装 Qt 运行库（`libgl1 libegl1 libxkbcommon0 libglib2.0-0 libdbus-1-3`），`rpm` 仅用于产出 `.rpm`；`appimagetool` 由脚本按需下载。
- Windows 上 GitHub Runner 没有 `make`，工作流直接调
  `python build_tools/tools/run_pyinstaller.py ...` 与 `build_tools/windows/build-msi.ps1`（WiX v4，按需 `dotnet tool install --global wix`）。
- 打包脚本自带守卫：`rpmbuild`/`hdiutil`/`powershell` 缺失时以明确错误退出，不会静默产出空包。

## 测试

```bash
# 用 uv（推荐，自动同步依赖）
QT_QPA_PLATFORM=offscreen uv run python -m pytest tests/ -q

# 或用仓库 .venv / make
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/ -q
make test
```

覆盖：编码/EOL 核心、平台路径服务、搜索/格式化、语言智能、LSP、扩展、
可靠性（崩溃日志/大文件护栏/诊断包）、调试（GDB-MI/断点/面板）、分发（更新器/入口）、
T1–T20 体验优化、P0 组 12 项与 P1-1…P1-4。当前 **1528 通过、5 跳过**（`make test`；
另 5 个打包清单用例依赖 `make icons` 生成 `npp-256/128/64.png`，见下）。

## 功能特性与 Windows 版对齐

**M0–M9 基础能力**：核心编辑器、搜索/替换、语言智能、LSP 语言服务、平台扩展
（文件浏览器/Git/扩展宿主/命令面板/多光标）、主题与分屏、崩溃恢复与自动保存、
GDB-MI 调试、分发打包。

**T1–T20 体验优化**：字体 / 选中高亮色 / 标签关闭 / Topmost / Markdown 高亮 /
折叠线 / token 高亮 / marker 笔 / LLM 集成 / 打开所在目录 + titlebar / 菜单图标 /
语言按首字母分组 / 行标签 / 查找匹配计数 / 文本工具集 / 多语言片段 / Vim 模式 /
显示空格与行尾符号 / 大纲视图 / 主题细粒度自定义与预览。

**Windows 版功能缺口补齐**（对照 Windows 版功能缺口分析）：

- **P0 组 12/12 完成**（测试清单）
  - P0-1 行编辑（复制行 / 上移 / 下移 / 拆分 / 合并 / 转置）；P0-2 大小写转换（含 proper/sentence force+blend）；P0-3 排序 / 去重 / 空行；P0-4 行注释切换（按语言注释符）
  - P0-5 书签（切换 / 下一个 / 上一个 / 清除，环绕）；P0-6 匹配括号跳转 / 选择；P0-7 查找上一处 / 在文件中替换 / 增量查找；P0-8 全屏 / 专注模式 / 缩放 / 缩进指南 / 隐藏行
  - P0-9 编码转换菜单（UTF-8 / UTF-8 BOM / UTF-16 LE / BE / ANSI）；P0-10 File 补齐（保存全部 / 重新载入 / 保存副本为 / 重命名 / 删除 / 最近文件 MRU）；P0-11 SHA1/SHA256/SHA512 + MD5/SHA 从文件生成；P0-12 列编辑器（文本 / 数值递增）/ 插入日期时间（短 / 长）/ 复制剪切标记行
- **P1 组 4/12 完成**（测试清单 · Excel 抽查版）
  - 已完成：P1-1 Style Configurator（按语言 / 样式覆盖前景 / 粗体 / 斜体）、P1-2 UDL 用户自定义语言（关键词 / 行注释 / 字符串 + 三色，扩展名自动识别）、P1-3 宏录制 / 回放、P1-4 变更历史（上一个 / 下一个 / 清除）
  - 待实现：P1-5 剪贴板历史 / 字符面板、P1-6 自动补全（词 / 路径）+ 调用提示、P1-7 多级样式标记（扩展 1–5）、P1-8 文档列表 / 工程面板 / 标签颜色固定、P1-9 偏好页签补齐、P1-10 插件管理 UI、P1-11 打印 / 预览、P1-12 快捷键映射器
- **仍缺失（P2）**：60+ 传统编码支集、i18n、文件关联 / 系统托盘 / 多实例、浏览器预览、96 种语言全量对齐等。

## 里程碑状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| M0 | 地基：骨架、qt.py、平台服务、最小窗口 + QScintilla | ✅ 完成 |
| M1 | 核心编辑器：打开/保存/编码/EOL/标签/状态栏/会话 | ✅ 完成 |
| M2 | 搜索与格式化 | ✅ 完成 |
| M3 | 语言智能（检测/样式/折叠/片段/令牌高亮） | ✅ 完成 |
| M4 | 语言服务（LSP） | ✅ 完成 |
| M5 | 平台与扩展（文件浏览器/Git/扩展/命令面板/多光标） | ✅ 完成 |
| M6 | 外观与体验（主题/分屏/迷你地图/预设/首启/更新通道） | ✅ 完成 |
| M7 | 可靠性（崩溃恢复/自动保存/大文件护栏/诊断包/扩展恢复） | ✅ 完成 |
| M8 | 调试（断点/运行-停止-步进/变量监视/GDB-MI） | ✅ 完成 |
| M9 | 分发（PyInstaller 打包/.deb/.desktop/自动更新） | ✅ 完成 |
| T1–T20 | 体验优化（字体 / 高亮 / 折叠 / 片段 / Vim / 主题自定义等 20 项） | ✅ 完成 |
| P0 组 | Windows 功能缺口 P0-1…P0-12（清单与用例见上） | ✅ 完成 |
| P1 组 | Windows 功能缺口 P1-1…P1-12 | 🟡 4/12（P1-1…P1-4 已完成，P1-5…P1-12 待做） |

## 相关文档

- 移植设计：`docs/superpowers/specs/KB261225-notepad.python.pyqt6.port.design.md`

## 许可证

GPLv3（QScintilla 为 GPLv3/商业双许可，强制 GPL 兼容；与 C++ 版一致）。
