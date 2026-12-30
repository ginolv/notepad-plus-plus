"""Background worker for LLM requests (UI layer).

T9: the chat call is a blocking network request, so it runs on a
:class:`QThread` and reports back through signals.  The actual work is a
caller-supplied callable, which keeps this worker trivially testable.
"""
from __future__ import annotations

from npp.qt import QThread, pyqtSignal

from ..core.llm_client import LLMError


class LLMWorker(QThread):
    """Runs ``job`` off the GUI thread.

    ``job`` must be a zero-argument callable returning a string.
    """

    succeeded = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, job, parent=None) -> None:
        super().__init__(parent)
        self._job = job

    def run(self) -> None:  # noqa: D102 - QThread API
        try:
            result = self._job()
        except LLMError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result if isinstance(result, str) else "")
