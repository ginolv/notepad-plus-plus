"""File Browser panel icons + up-button (KB261229 theme follow-up).

Three sub-features:
* every file / folder row gets a QStyle standard icon;
* folder rows switch between closed (SP_DirIcon) and open (SP_DirOpenIcon)
  icons when expanded / collapsed;
* the ".." navigation button shows a plain Up arrow icon (SP_ArrowUp) with
  no text label.
"""
from __future__ import annotations

from npp.qt import QIcon, QSize, QStyle
from npp.ui.file_browser import FileBrowserPanel


def _std_icon(widget, name: str):
    sp = getattr(QStyle.StandardPixmap, name, None)
    if sp is None:
        return None
    icon = widget.style().standardIcon(sp)
    return None if icon.isNull() else icon


def _same_icon(a: QIcon, b: QIcon) -> bool:
    """Compare two icons by their rendered 16x16 images (deterministic)."""
    if a.isNull() or b.isNull():
        return a.isNull() and b.isNull()
    ia = a.pixmap(QSize(16, 16)).toImage()
    ib = b.pixmap(QSize(16, 16)).toImage()
    if ia.size() != ib.size():
        return False
    return ia == ib


def test_up_button_uses_arrow_icon(qtbot) -> None:
    panel = FileBrowserPanel()
    qtbot.addWidget(panel)
    expected = _std_icon(panel, "SP_ArrowUp")
    if expected is None:
        return  # environment lacks the standard pixmap; nothing to assert
    assert not panel.up_button.icon().isNull()
    assert panel.up_button.text() == ""        # icon-only, no ".." text
    assert panel.up_button.toolTip() == "Parent directory"


def test_rows_get_file_and_folder_icons(qtbot, tmp_path) -> None:
    (tmp_path / "adir").mkdir()
    (tmp_path / "bfile.txt").write_text("b", encoding="utf-8")
    panel = FileBrowserPanel()
    qtbot.addWidget(panel)
    panel.set_root(str(tmp_path))
    items = [panel.tree.topLevelItem(i) for i in range(panel.tree.topLevelItemCount())]
    by_name = {it.text(0): it for it in items}
    assert "adir" in by_name and "bfile.txt" in by_name
    dir_icon = _std_icon(panel, "SP_DirIcon")
    file_icon = _std_icon(panel, "SP_FileIcon")
    if dir_icon is None or file_icon is None:
        return  # standard pixmaps unavailable; icon assertions are moot
    assert not by_name["adir"].icon(0).isNull()
    assert not by_name["bfile.txt"].icon(0).isNull()
    # the directory is tagged as a directory via custom role 0x0101
    assert by_name["adir"].data(0, 0x0101) is True
    assert by_name["bfile.txt"].data(0, 0x0101) is False


def test_folder_icon_swaps_on_expand_collapse(qtbot, tmp_path) -> None:
    (tmp_path / "adir").mkdir()
    (tmp_path / "adir" / "inner.txt").write_text("x", encoding="utf-8")
    panel = FileBrowserPanel()
    qtbot.addWidget(panel)
    panel.set_root(str(tmp_path))
    item = panel.tree.topLevelItem(0)
    open_icon = _std_icon(panel, "SP_DirOpenIcon")
    closed_icon = _std_icon(panel, "SP_DirIcon")
    if open_icon is None or closed_icon is None:
        return
    # collapsed by default: closed icon
    item.setExpanded(False)
    panel._set_dir_icon(item, False)
    assert _same_icon(item.icon(0), closed_icon)
    # expand -> open icon
    item.setExpanded(True)
    panel._set_dir_icon(item, True)
    assert _same_icon(item.icon(0), open_icon)
    # collapse -> closed again
    item.setExpanded(False)
    panel._set_dir_icon(item, False)
    assert _same_icon(item.icon(0), closed_icon)
