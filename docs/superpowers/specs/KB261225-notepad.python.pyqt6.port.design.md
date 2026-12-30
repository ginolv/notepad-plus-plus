# Notepad++ Python 移植（PyQt6 + QScintilla）设计文档

> 文档编号：KB261225-notepad.python.pyqt6.port.design
> 日期：2026-12-25
> 状态：**已批准**（2026-12-25；阶段顺序 M0→M9 经用户确认）
> 已确认：Qt 绑定 = **PyQt6**；Python 基准 = **3.14**；首期范围 = **M0–M5**
> 来源工程：`/workspace/npp/notepad-plus-plus-linux`（C++/Qt，Linux 原生 Notepad++ 复刻，v1.2.x）
> 目标工程：`/workspace/npp/notepad-plus-plus-python`（Python + Qt6）

---

## 1. 意图与原因

**意图**：用 Python + Qt6 重写一套与 C++ 版 `notepad-plus-plus-linux` **功能对等**的跨平台 Notepad++ 替代品。

**为什么做**：
- C++ 版是 Linux 原生复刻（GPLv3），但仍是 C++/Qt 技术栈，二次开发、扩展编写、调试门槛高。
- Python 版以更低的学习/扩展成本获得同等编辑能力，且天然跨平台（Windows / macOS / Linux）。
- 用户明确要求「复刻一套和 C++ 对等的完整功能」，而非缩小版。

**对等的定义**：以 C++ 版 `ui/qt/MainWindow`（11,744 行）与 `platform` 层 9 个服务接口所覆盖的**功能清单**为基线，Python 版逐项实现；每一项以「可运行、可验收」为完成标准（见 §7 阶段表与 §8 验收）。

---

## 2. 目标 / 非目标 / 反目标

### 目标
1. 跨平台运行（Windows、macOS、Linux），同一套代码。
2. 与 C++ 版功能对等（标签/编码/EOL/搜索/格式化/语言智能/折叠/片段/LSP/调试/Git/文件浏览器/皮肤/会话/崩溃恢复/扩展等）。
3. 编辑器核心复用 **Scintilla**（通过 QScintilla），保证编辑行为一致。
4. 分阶段交付，每阶段可运行、可验收（对齐 C++ 版 Stream A/B/C/D）。
5. 配置、会话、皮肤格式与 C++ 版兼容，支持从 C++ 版迁移设置（对应 `EditorSettingsMigration`）。

### 非目标
- 不移植 `PowerEditor/src`（与 Win32 消息循环/控件 API 强耦合的旧引擎，仅保留为参考）。
- 不做移动端 / 平板适配。
- 不追求与 Windows 原生 Notepad++ 的像素级视觉一致。

### 反目标（即使技术上可行，做出来也算失败）
- ❌ 引入 Win32 专有依赖，破坏跨平台。
- ❌ 以「能跑」替代「对等」——功能缺失即未完成该阶段。
- ❌ 编辑器核心退化为自研 `QPlainTextEdit`（丢 Scintilla 能力，违背对等目标）。
- ❌ 在用户批准本设计前开始编码（硬闸门）。

---

## 3. 约束

| 约束 | 说明 |
|---|---|
| **语言/运行时** | **Python 3.14 为基准**（用户选定；已验证 PyQt6 6.12.2 / PySide6 6.12.1 的 abi3 wheel 在 3.14 可下载可用）；代码按 3.11+ 语法书写以便后续放宽 |
| **Qt 绑定** | **PyQt6 6.12.x**（与 QScintilla 绑定配套；PySide6 无 QScintilla wheel，见 §5 决策 D1） |
| **编辑器内核** | **QScintilla**（`PyQt6-QScintilla` 2.14.1，Riverbank，abi3，跨平台 wheel 现成） |
| **许可证** | GPLv3（QScintilla 为 GPLv3/商业双许可；项目整体必须 GPL 兼容 → GPLv3） |
| **平台服务** | 镜像 C++ 版 9 个接口：Path / FileSystem / Process / Clipboard / Diagnostics / Scaling / Theme / LSP / Extension |
| **配置路径** | Linux: XDG（`~/.config`/`~/.local/share`/`~/.cache`）；macOS: `~/Library/Application Support`；Windows: `%APPDATA%` |
| **配置格式** | JSON，与 C++ 版 `editor.settings` / `theme.json` / `shortcuts.json` / `session.json` schema 兼容 |
| **外部工具** | LSP 服务（stdio JSON-RPC）、Git CLI、调试器（Linux: GDB/MI；macOS: lldb；Windows: 后续）、格式化器（外部进程） |
| **打包** | 发布用 PyInstaller；后续产出 `.deb`/`.rpm`/`.pkg.tar.zst`/`.AppImage`/`.dmg`/`.msi` |

---

## 4. 实现方案（对比与选定）

### 对比过的三条路线

**方案 A：QScintilla 内核 + PyQt6 绑定**（**用户已选定**）
- 复用 Scintilla 引擎（与 C++ 版同源），行为对等度最高、编辑器底层代码最少；跨平台 wheel 现成，Python 3.14 可用。
- 取舍：绑定为 PyQt6（非 PySide6）；GPLv3。

**方案 B：纯 PySide6 + 自研 QPlainTextEdit 内核**
- 100% PySide6 官方栈，零绑定烦恼；但需自写行号/折叠/括号匹配/搜索高亮/样式/标记边距/缩进向导（约 3-5k 行），大文件性能弱，对等性需逐项自证。
- 取舍：字面贴合「PySide6」，但重写代价大、对等难。

**方案 C：PySide6 + QScintilla 源码编译**
- 保留 PySide6 且复用 Scintilla；但需每平台编译 Scintilla C++ + Shiboken 生成绑定，构建链重、CI/发布维护成本高。
- 取舍：两全但最费工，且为持续维护负担。

### 选定
**方案 A**。理由：目标是对等复刻；A 用同一引擎、最少代码、跨平台最快达成。PyQt6/PySide6 差异通过 `qt.py` 兼容层收口，未来可低成本切到 PySide6（见决策 D1）。

---

## 5. 已定的实现决策

| # | 决策 | 说明 |
|---|---|---|
| D1 | **Qt 绑定为 PyQt6**，用 `qt.py` 兼容层收口 | PySide6 无 QScintilla wheel（已核实）；PyQt6/PySide6 API 约 99% 兼容，import/枚举/信号差异集中在 `qt.py`，后续切 PySide6 只改该文件 |
| D2 | **三层架构镜像**：`core`（平台无关）/ `platform`（OS 服务）/ `ui`（前端） | 对应 C++ 版 `docs/architecture.md` 的模块边界 |
| D3 | **平台服务接口**移植为 Python `Protocol`/ABC | 9 个接口（Path/FileSystem/Process/Clipboard/Diagnostics/Scaling/Theme/LSP/Extension）+ `posix`/`darwin`/`win32` 实现 |
| D4 | **编辑器组件**封装为 `npp.ui.editor.Editor`（QScintilla 子类） | 统一封装样式、折叠、标记边距、搜索高亮、令牌高亮、片段 tab-stop |
| D5 | **配置 JSON schema 与 C++ 版兼容**，支持一键迁移 | 读取 C++ 版 settings/theme/shortcuts/session；迁移逻辑对应 `EditorSettingsMigration` |
| D6 | **语言检测与 lexer 样式**移植自 C++ 版数据 | 移植 `LanguageDetection` + `LexerStyleConfig`（含 38+ 语言扩展、keyword/style 表），作为内置数据资源 |
| D7 | **皮肤/主题**复用 skin-v1 JSON + 11 个 VSCode 主题 | 含确定性可访问性校验（WCAG 文本对比度），对应 C++ 版皮肤回归测试 |
| D8 | **扩展系统用 Python 插件机制**（优于 C++ 动态库） | 插件 = Python 包 + manifest；市场索引 JSON 兼容；安全模式/护栏/预算沿用 C++ 版语义 |
| D9 | **测试用 pytest**，测试分类与夹具对齐 C++ 版 | `unit/smoke/platform/regression/perf` + 复用 C++ 版 fixtures（config-migration / encoding-large-file / language-detection / vscode-language-assets） |
| D10 | **打包**用 PyInstaller，发布产物按平台 | 后续按 C++ 版 Stream C 提供 `.deb`/`.rpm`/`.pkg.tar.zst`/`.AppImage`；macOS `.dmg`；Windows `.msi` |
| D11 | **调试器**：Linux GDB/MI、macOS lldb、Windows 占位 | 对应 C++ 版 `EnsureDebugProcessStarted`/`SendDebugMiCommand` 语义 |
| D12 | **LSP 客户端**用 stdio JSON-RPC（线程 + 队列） | 对应 `LinuxLspClientService`；补全片段、诊断、代码操作语义对齐 |
| D13 | **Git 集成**用 subprocess 调用 Git CLI | status/diff/stage/unstage/blame/discard-hunk 语义对齐 |
| D14 | **格式化器**为外部进程 + 超时/重试策略 + 按语言状态 | 对应 `LanguageAwareFormatter`；`Format on Save` 开关与语言白名单 |
| D15 | **项目根识别 / 项目级设置** | 对应 `ResolveProjectRootForPath` / 项目语言覆盖 / 项目格式化配置文件 |

### 用户已确认的决策

| # | 决策 | 说明 |
|---|---|---|
| D16 | **Qt 绑定锁定 PyQt6**（用户确认） | 明确接受 PyQt6；D1 的 `qt.py` 兼容层仍保留，未来可低成本切 PySide6 |
| D17 | **Python 基准版本 3.14**（用户选定） | 直接使用工作区现有 3.14 venv；接受个别包可能滞后的风险，遇阻时再评估 |
| D18 | **首期范围 M0–M5**（用户选定） | 一次推进到「平台与扩展」完成，即覆盖核心编辑器、搜索格式化、语言智能、LSP、文件浏览器/Git/扩展/命令面板/多光标 |
| D19 | **项目名 `notepad-plus-plus-python`，许可证 GPLv3**（我的决定） | 项目名沿用工作区目录名；GPLv3 由 QScintilla 的双许可约束强制（GPL 兼容），与 C++ 版 GPLv3 一致 |

---

## 6. 目录结构（目标形态）

```
notepad-plus-plus-python/
├── README.md
├── pyproject.toml
├── requirements.txt
├── run.py                      # 入口
├── npp/
│   ├── __init__.py
│   ├── qt.py                   # Qt 兼容层（PyQt6 收口，未来可切 PySide6）
│   ├── core/                   # 平台无关：文档模型/编码/EOL/搜索/片段/会话
│   │   ├── document.py
│   │   ├── encoding.py
│   │   ├── search.py
│   │   ├── snippet.py
│   │   └── session.py
│   ├── platform/               # OS 服务（接口 + 分平台实现）
│   │   ├── interfaces.py       # 9 个 Protocol
│   │   ├── posix.py
│   │   ├── darwin.py
│   │   └── win32.py
│   ├── services/               # 领域服务
│   │   ├── lsp_client.py
│   │   ├── diagnostics.py
│   │   ├── git_service.py
│   │   ├── extension_host.py
│   │   ├── formatter.py
│   │   ├── debugger.py
│   │   └── theme_service.py
│   ├── ui/                     # 前端
│   │   ├── main_window.py
│   │   ├── editor.py           # QScintilla 封装
│   │   ├── tabs.py
│   │   ├── menus.py
│   │   ├── statusbar.py
│   │   ├── file_browser.py
│   │   ├── dialogs/            # 查找/替换/首选项/关于/片段/命令面板
│   │   └── panels/             # 调试/输出/诊断面板
│   └── data/                   # 内置资源
│       ├── lexers/
│       ├── skins/
│       ├── languages/
│       └── snippets/
└── tests/
    ├── unit/
    ├── smoke/
    ├── platform/
    ├── regression/
    └── perf/
```

---

## 7. 阶段交付表（对齐 C++ 版 Stream）

> 每阶段结束产出可运行版本 + 该阶段测试全绿，才进入下一阶段。
> **首期范围 = M0–M5**（用户已确认）；M6–M9 为首期完成后的后续里程碑。

| 阶段 | 交付内容 | 对齐 C++ 版 |
|---|---|---|
| **M0 地基** | 项目骨架、`qt.py`、路径/文件系统服务、最小窗口 + QScintilla 标签页 | M1/M2 |
| **M1 核心编辑器** | 打开/保存/新建/另存为/关闭、脏标记、编码检测与转换（UTF-8/UTF-8 BOM/UTF-16LE/BE/本地8bit）、EOL 模式、行号、状态栏（光标/编码/EOL/语言）、会话恢复 | M2/M3 |
| **M2 搜索与格式化** | 查找/替换（当前文件+全文件）、正则、区分大小写、保存的搜索、格式化器（外部进程+超时/重试）、JSON pretty-print | Stream A |
| **M3 语言智能** | 语言自动检测、lexer 样式（38+ 语言）、折叠（语法/缩进/手动）、片段引擎（tab-stop+变量）、令牌高亮 | Stream B |
| **M4 语言服务** | LSP 客户端：诊断、补全（含片段）、悬停、跳转定义、符号、重命名、代码操作 | Stream B |
| **M5 平台与扩展** | 文件浏览器（树/路径输入/上级/过滤器）、Git 集成、扩展系统（Python 插件+市场）、命令面板、多光标 | Stream A |
| **M6 外观与体验** | 皮肤/主题（11 个 VSCode 主题+可访问性校验）、主题标题栏、始终置顶、分屏、迷你地图、工作区预设、快捷键预设、导入设置、首启引导、更新通道 | Stream C |
| **M7 可靠性** | 崩溃恢复日志、自动保存（失焦/间隔/运行前）、大文件护栏、遥测导出包、扩展宿主恢复 | Stream D |
| **M8 调试** | 断点、运行/停止/步进、变量/监视面板、GDB-MI/lldb | Stream B |
| **M9 分发** | PyInstaller 打包 + `.deb`/`.rpm`/`.pkg.tar.zst`/`.AppImage`/`.dmg`/`.msi`、自动更新 | Stream C |

---

## 8. 验收标准（对等性核对）

1. **功能对等清单**：以 C++ 版 `MainWindow.h` 的 130+ 个方法为基线，Python 版每个对应功能点有同名/同语义入口（菜单/命令/快捷键），列入回归测试。
2. **编辑器行为**：同一文件在 C++ 版与 Python 版中渲染、折叠、搜索、高亮结果一致（抽样用例）。
3. **配置迁移**：读 C++ 版 settings/theme/shortcuts 后可无缝继续使用（迁移测试用例）。
4. **跨平台**：同一测试套件在 Windows / macOS / Linux 通过（平台差异隔离在 `platform/` 层）。
5. **性能护栏**：大文件（≥ 50MB）编辑不卡死；打开/保存有进度反馈（对齐 C++ 版 perf 测试）。
6. **测试门禁**：每阶段 `pytest` 全绿 + CI 上三平台构建通过，才可发布该阶段。

---

## 9. 建造者问题（已全部确认）

> 首次提出的 4 个问题均已由用户确认（见 D16–D18）或由我合理定夺（D19）。

1. **Qt 绑定** → 已确认锁定 **PyQt6**（D16）。
2. **Python 版本** → 已确认 **3.14 为基准**（D17）。
3. **项目名/许可证** → 已定为 `notepad-plus-plus-python` + **GPLv3**（D19，QScintilla 强制 GPL 兼容）。
4. **阶段深度** → 已确认首期 **M0–M5**（D18）。

> 若以上任何一项你想推翻，现在提出，我会更新本文档。

---

## 10. 我替你做好的决定（供核对）

- 三层架构镜像 C++ 版（D2）、9 个平台接口（D3）、QScintilla 封装（D4）、配置 JSON 兼容（D5）。
- 语言检测/lexer 样式作为内置数据资源移植（D6）、皮肤复用 skin-v1 + VSCode 主题（D7）。
- 扩展系统用 Python 插件机制（D8）、测试用 pytest 且对齐 C++ 版测试分类与夹具（D9）。
- 打包用 PyInstaller（D10）、调试器按平台选 GDB-MI/lldb（D11）、LSP 走 stdio JSON-RPC（D12）、Git 走 CLI（D13）、格式化器外部进程（D14）、项目级设置（D15）。
- 阶段划分 M0–M9 及其顺序（§7）为我的提议，可按你的优先级重排。

---

## 11. 待批准后下一步

1. 按 §9 收集你的确认，更新本设计文档。
2. 制定实施计划（M0 先行），并在 M0 结束时给出可运行 demo 供你验收。
3. 每个里程碑完成后更新 `docs/releases/` 与 `README.md`。

---

_本设计文档获批后，才允许进入编码（硬闸门）。_
