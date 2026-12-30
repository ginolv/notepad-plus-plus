# notepad-plus-plus 常用开发任务入口(默认目标:help)
# 优先使用仓库 .venv，可用 `make test PYTHON=python3` 覆盖。
PYTHON ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
APP_NAME = notepad-plus-plus
EXE_NAME = npp
SPEC = build_tools/$(EXE_NAME).spec
DIST_DIR = dist/$(APP_NAME)
UV = uv

.PHONY: help setup test run release release-deb icons desktop-install desktop-uninstall check-update install uninstall clean

help:
	@echo "用法: make <target>"
	@echo "  setup      用 uv 初始化环境(uv sync --all-extras，推荐)"
	@echo "  test       运行全部测试(GUI 走 offscreen，无需显示器)"
	@echo "  run        直接从本地 Python 代码启动 GUI 窗口"
	@echo "  release    用 PyInstaller 构建 onedir 包 → $(DIST_DIR)/"
	@echo "  release-deb 打包 .deb(Linux)"
	@echo "  release-rpm 打包 .rpm(Fedora/RHEL)"
	@echo "  release-appimage 打包 .AppImage(Linux)"
	@echo "  release-dmg 打包 .dmg(macOS)"
	@echo "  release-msi 打包 .msi(Windows)"
	@echo "  icons      从 SVG 重新生成应用图标(build_tools/icon/)"
	@echo "  desktop-install    为当前用户安装桌面入口/图标(Linux)"
	@echo "  desktop-uninstall 移除上面安装的桌面入口"
	@echo "  check-update   无窗口运行更新检查(--check-update)"
	@echo "  install    安装为命令(editable 装入 .venv)"
	@echo "  uninstall  卸载已安装的命令"
	@echo "  clean      清理构建产物与缓存(build/ dist/ *.spec __pycache__ …)"
	@echo "  help       显示本帮助"
	@echo "PYTHON=$(PYTHON)"

setup:
	$(UV) sync --all-extras

test:
	QT_QPA_PLATFORM=offscreen $(PYTHON) -m pytest

run:
	$(PYTHON) run.py

release:
	$(PYTHON) build_tools/tools/run_pyinstaller.py --noconfirm --clean $(SPEC)

# Packaging targets consume dist/$(APP_NAME)/ produced by `release` (they
# fail fast if it is missing); CI runs `make release` once, then any subset.
release-deb:
	bash build_tools/linux/build-deb.sh

release-rpm:
	bash build_tools/linux/build-rpm.sh

release-appimage:
	bash build_tools/linux/build-appimage.sh

release-dmg:
	@if [ "$$(uname -s)" != "Darwin" ]; then \
		echo "release-dmg is macOS-only (run on a macOS runner)"; exit 1; fi
	bash build_tools/darwin/build-dmg.sh

release-msi:
	@case "$$(uname -s)" in MINGW*|MSYS*|CYGWIN*) ;; *) \
		echo "release-msi is Windows-only (run on a Windows runner)"; exit 1;; esac
	powershell -ExecutionPolicy Bypass -File build_tools/windows/build-msi.ps1

icons:
	QT_QPA_PLATFORM=offscreen $(PYTHON) build_tools/tools/make_icons.py

desktop-install:
	bash build_tools/linux/install-desktop.sh

desktop-uninstall:
	bash build_tools/linux/uninstall-desktop.sh

check-update:
	$(PYTHON) -m npp --check-update

install:
	$(PYTHON) -m pip install -e .

uninstall:
	$(PYTHON) -m pip uninstall -y $(APP_NAME)

clean:
	rm -rf build dist .pytest_cache .ruff_cache .coverage *.egg-info *.spec
	find npp tests build_tools -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
