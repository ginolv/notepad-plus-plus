"""Language auto-detection (core, platform-agnostic).

Port of the C++ `LanguageDetection`: detect the lexer language from a file path
(extension) first, then from content heuristics (shebang, markers, syntax
signals), producing a confidence score and a human-readable reason.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .jsonformat import is_valid_json

# extension -> language id (aligns with ui.editor.LexerRegistry names)
_EXTENSION_MAP: dict[str, str] = {
    ".py": "python", ".pyw": "python",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp", ".cxx": "cpp",
    ".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".vue": "vue",
    ".json": "json", ".html": "html", ".htm": "html", ".xml": "xml",
    ".css": "css", ".sh": "bash", ".bash": "bash", ".zsh": "bash",
    ".sql": "sql", ".java": "java", ".md": "markdown", ".markdown": "markdown",
    ".yaml": "yaml", ".yml": "yaml", ".cmake": "cmake",
    ".lua": "lua", ".rb": "ruby", ".pl": "perl", ".pm": "perl",
    ".tex": "latex", ".diff": "diff", ".patch": "diff",
    ".ini": "ini", ".conf": "ini", ".vhd": "vhdl", ".v": "verilog",
    ".pas": "pascal", ".f": "fortran", ".f90": "fortran",
    ".m": "matlab", ".bat": "batch", ".cmd": "batch", ".tcl": "tcl",
    ".make": "makefile", ".mk": "makefile", ".dockerfile": "dockerfile",
    # P2-5: previously-plain-text languages now highlighted.
    ".asm": "asm", ".nasm": "nasm",
    ".avs": "avs", ".avsi": "avs",
    ".cs": "cs", ".coffee": "coffeescript", ".litcoffee": "coffeescript",
    ".d": "d", ".f77": "fortran77",
    ".hex": "ihex", ".tek": "tehex",
    ".ps": "postscript", ".srec": "srec", ".mot": "srec", ".scp": "spice",
    ".idl": "idl", ".po": "gettext", ".pot": "gettext", ".pov": "pov",
    ".go": "go", ".rs": "rust",
    # P2-5 second slice: 12 no-stock-lexer languages (UDL self-implemented).
    ".as": "actionscript", ".mx": "actionscript",
    ".asp": "asp", ".aspx": "asp",
    ".erl": "erlang", ".hrl": "erlang",
    ".json5": "json5", ".jsonc": "json5",
    ".jsp": "jsp",
    ".lsp": "lisp", ".lisp": "lisp",
    ".php": "php", ".php3": "php", ".php4": "php", ".php5": "php",
    ".phps": "php", ".phpt": "php", ".phtml": "php",
    ".ps1": "powershell", ".psm1": "powershell", ".psd1": "powershell",
    ".reg": "registry",
    ".scm": "scheme", ".smd": "scheme", ".ss": "scheme",
    ".toml": "toml",
    ".vb": "vb", ".vba": "vb", ".vbs": "vb",
    ".log": "logfile", ".logfile": "logfile",
}

#: user-configured extension -> language overrides (no leading dot, lower).
#: Populated from the settings' extension-language compatibility list.  When
#: non-empty it is *authoritative* (the user's list replaces the built-ins);
#: when empty the built-in :data:`_EXTENSION_MAP` applies.  A user deletion
#: therefore really takes effect (an extension absent from the user list is
#: not silently re-mapped by a built-in).
_USER_EXTENSIONS: dict[str, str] = {}


def set_extension_overrides(mapping: dict[str, str] | None) -> None:
    """Replace the user extension->language overrides (from settings).

    Keys are stored without a leading dot and lowercased; empty/blank entries
    are dropped.  Passing ``None`` or ``{}`` clears the overrides, which makes
    the built-in :data:`_EXTENSION_MAP` authoritative again.
    """
    _USER_EXTENSIONS.clear()
    for ext, lang in (mapping or {}).items():
        if not isinstance(ext, str) or not isinstance(lang, str):
            continue
        clean = ext.strip().lower().lstrip(".").strip(".")
        name = lang.strip().lower()
        if clean and name:
            _USER_EXTENSIONS[clean] = name


def system_extension_map() -> dict[str, str]:
    """Snapshot of the built-in extension -> language map (no dot, lower).

    Used as the *default* for the user's compatibility list, so a fresh
    install shows yaml/yml/etc. pre-filled and an empty user list recovers
    the built-ins.
    """
    return {ext.lstrip(".").lower(): lang for ext, lang in _EXTENSION_MAP.items()}


@dataclass(frozen=True)
class DetectionResult:
    language: str
    confidence: float  # 0..1
    reason: str


def detect_by_extension(path: str) -> DetectionResult | None:
    ext = os.path.splitext(path)[1].lower()
    base = os.path.basename(path).lower()
    if base == "dockerfile" or base == "makefile":
        lang = "dockerfile" if base == "dockerfile" else "makefile"
        return DetectionResult(lang, 0.95, f"filename '{base}'")
    if _USER_EXTENSIONS:
        # The user's compatibility list is authoritative once configured.
        lang = _USER_EXTENSIONS.get(ext.lstrip("."))
        if lang:
            return DetectionResult(lang, 0.92, f"user extension '{ext}'")
        return None
    lang = _EXTENSION_MAP.get(ext)
    if lang:
        return DetectionResult(lang, 0.9, f"extension '{ext}'")
    return None


def detect_by_content(text: str, path: str | None = None) -> DetectionResult | None:
    """Content-based detection with confidence weighting."""
    head = text[:4096]
    stripped = head.lstrip()

    # Shebang (highest confidence).
    if stripped.startswith("#!"):
        shebang = stripped.splitlines()[0][2:].strip()
        mapping = {
            "python": "python", "python3": "python", "python2": "python",
            "bash": "bash", "sh": "bash", "zsh": "bash", "dash": "bash",
            "perl": "perl", "ruby": "ruby", "lua": "lua", "node": "javascript",
            "env": None,
        }
        prog = os.path.basename(shebang.split()[0])
        if prog == "env":
            target = shebang.split()[1] if len(shebang.split()) > 1 else ""
            for name, lang in mapping.items():
                if target.startswith(name) and lang:
                    return DetectionResult(lang, 0.98, f"shebang 'env {target}'")
        else:
            for name, lang in mapping.items():
                if name == "env":
                    continue
                if prog.startswith(name) and lang:
                    return DetectionResult(lang, 0.98, f"shebang '{prog}'")
        return None

    # Markup.
    low = head.lower()
    if low.lstrip().startswith("<?xml") or low.lstrip().startswith("<!doctype html"):
        lang = "xml" if low.lstrip().startswith("<?xml") else "html"
        return DetectionResult(lang, 0.95, "document marker")
    if low.startswith("<html") or "<!doctype html" in low[:200]:
        return DetectionResult("html", 0.9, "html tag")

    # JSON.
    head_stripped = head.strip()
    if head_stripped[:1] in ("{", "[") and is_valid_json(head_stripped):
        return DetectionResult("json", 0.97, "valid JSON document")

    # YAML front-matter.
    if head.startswith("---") or head.startswith("%YAML"):
        return DetectionResult("yaml", 0.85, "yaml marker")

    # Markdown.
    if head.startswith("# ") or head.startswith("```") or re.match(r"^#{1,6}\s", head, re.M):
        return DetectionResult("markdown", 0.8, "markdown heading")

    # Language signals (lower confidence, order matters).
    signals = [
        (r"^\s*(import|from)\s+\w+\s+import\b", "python", 0.75),
        (r"^\s*def\s+\w+\s*\(.*\)\s*:", "python", 0.7),
        (r"^\s*class\s+\w+\s*[\(:]", "python", 0.7),
        (r"#include\s*[<\"\w/]", "cpp", 0.8),
        (r"^\s*int\s+main\s*\(", "c", 0.8),
        (r"^\s*(const|let|var)\s+\w+\s*=", "javascript", 0.7),
        (r"^\s*(function|export)\s+\w*\s*\(", "javascript", 0.7),
        (r"^\s*SELECT\b.*\bFROM\b", "sql", 0.7),
        (r"^\s*CREATE\s+(TABLE|DATABASE)\b", "sql", 0.7),
        (r"@media|^\w[\w-]*\s*\{", "css", 0.65),
        (r"^\s*use\s+\w+::", "perl", 0.7),
        (r"^\s*require\s+'", "ruby", 0.7),
    ]
    for pattern, lang, conf in signals:
        if re.search(pattern, head, re.M):
            return DetectionResult(lang, conf, f"language signal '{lang}'")

    return None


def detect(path: str | None, text: str) -> DetectionResult:
    """Combined detection: extension first, then content."""
    if path:
        by_ext = detect_by_extension(path)
        if by_ext:
            return by_ext
    by_content = detect_by_content(text, path)
    if by_content:
        return by_content
    return DetectionResult("plain text", 0.3, "no signal detected")
