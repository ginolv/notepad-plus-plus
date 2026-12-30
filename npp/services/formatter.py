"""Language-aware document formatting service.

Port of the C++ `LanguageAwareFormatter`: an external formatter process per
language, with a timeout/retry policy and per-language status feedback.
JSON is formatted with the built-in engine (no external tool needed).
"""
from __future__ import annotations

from dataclasses import dataclass

from ..core.jsonformat import pretty_print_json
from ..platform.interfaces import IProcessService


@dataclass(frozen=True)
class FormatterProfile:
    """How to invoke an external formatter."""

    name: str
    command: str
    args: tuple[str, ...] = ()
    timeout_ms: int = 15000
    stdin_filename: str = "document"

    def command_args_for(self, filename: str | None = None) -> tuple[str, ...]:
        """Resolve the `--stdin-filepath`-style argument from the file name."""
        base = filename or self.stdin_filename
        if base.endswith(".json"):
            args = list(self.args)
            for i, a in enumerate(args):
                if a == "<filename>":
                    args[i] = base
            return tuple(args)
        return tuple(self.args)


@dataclass(frozen=True)
class FormatResult:
    ok: bool
    text: str
    message: str
    profile: str = ""


# language id -> formatter profile (mirrors the C++ "formatter profile by language")
_BUILTIN_PROFILES: dict[str, FormatterProfile] = {
    "python": FormatterProfile("black", "black", ("--quiet", "--stdin-filename", "<filename>")),
    "cpp": FormatterProfile("clang-format", "clang-format", ("--assume-filename=<filename>",)),
    "c": FormatterProfile("clang-format", "clang-format", ("--assume-filename=<filename>",)),
    "javascript": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
    "typescript": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
    "css": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
    "html": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
    "markdown": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
    "yaml": FormatterProfile("prettier", "prettier", ("--stdin-filepath", "<filename>")),
}


@dataclass(frozen=True)
class FormatterStatus:
    """Per-language status shown in the status bar (mirrors C++ semantics)."""

    language: str
    profile: str
    state: str  # ok | error | unavailable | builtin


class LanguageAwareFormatter:
    """Formats text using the resolved formatter for a language."""

    def __init__(
        self,
        process: IProcessService,
        profiles: dict[str, FormatterProfile] | None = None,
        retry_count: int = 1,
    ) -> None:
        self._process = process
        self._profiles = dict(_BUILTIN_PROFILES) if profiles is None else profiles
        self._retry = max(0, retry_count)

    # ------------------------------------------------------------- profiles
    def profile_for(self, language: str) -> FormatterProfile | None:
        return self._profiles.get(language.lower())

    def available_languages(self) -> list[str]:
        return sorted(set(self._profiles) | {"json"})

    # --------------------------------------------------------------- format
    def format_document(
        self,
        text: str,
        language: str,
        filename: str | None = None,
        show_user_messages: bool = True,
    ) -> FormatResult:
        """Format ``text`` for ``language``; JSON is handled by the built-in engine."""
        lang = language.lower()
        if lang == "json":
            return self._format_json(text)

        profile = self._profiles.get(lang)
        if profile is None:
            return FormatResult(False, text, f"no formatter for '{language}'", "")

        if not self._process.is_available(profile.command):
            return FormatResult(
                False,
                text,
                f"formatter not available: {profile.command}",
                profile.name,
            )

        last_message = ""
        attempts = self._retry + 1
        for attempt in range(attempts):
            args = self._resolve_args(profile, filename)
            proc = self._process.run(
                profile.command, args, stdin=text, timeout_ms=profile.timeout_ms
            )
            if proc.exit_code == 0:
                out = proc.stdout if proc.stdout is not None else ""
                if out.strip() == text.strip() and not out.strip():
                    last_message = "formatter produced empty output"
                    continue
                return FormatResult(True, out, "formatted", profile.name)
            last_message = proc.stderr.strip() or f"exit code {proc.exit_code}"
        return FormatResult(False, text, f"format failed: {last_message}", profile.name)

    def _format_json(self, text: str) -> FormatResult:
        result, ok = pretty_print_json(text)
        message = "formatted" if ok else "invalid JSON; whitespace normalized"
        return FormatResult(True, result, message, "builtin-json")

    def status_for(self, text: str, language: str, filename: str | None = None) -> FormatterStatus:
        result = self.format_document(text, language, filename, show_user_messages=False)
        if result.ok:
            state = "builtin" if result.profile == "builtin-json" else "ok"
        else:
            state = "error" if result.profile else "unavailable"
        return FormatterStatus(language, result.profile or "-", state)

    # ------------------------------------------------------------- internals
    @staticmethod
    def _resolve_args(profile: FormatterProfile, filename: str | None) -> tuple[str, ...]:
        args = list(profile.args)
        name = filename or profile.stdin_filename
        return tuple(name if a == "<filename>" else a for a in args)
