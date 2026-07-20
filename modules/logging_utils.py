# -*- coding: utf-8 -*-
"""Loguru configuration helpers for FRHEED."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import os
import sys
import threading
import traceback

from loguru import logger

_DEFAULT_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
    "<level>{message}</level>"
)


@dataclass(frozen=True, slots=True)
class LogEntry:
    """Serializable log record used by the live viewer and GUI alerts."""

    sequence: int
    timestamp: str
    level_name: str
    level_no: int
    source: str
    message: str
    exception_text: str = ""

    def plain_text(self) -> str:
        line = (
            f"{self.timestamp} | {self.level_name:<8} | "
            f"{self.source} - {self.message}"
        )
        if self.exception_text:
            return f"{line}\n{self.exception_text.rstrip()}"
        return line


class LogEventHub:
    """Thread-safe bounded history with lightweight event listeners."""

    def __init__(self, capacity: int = 2500):
        self._entries: deque[LogEntry] = deque(maxlen=max(100, int(capacity)))
        self._listeners: list[Callable[[LogEntry], None]] = []
        self._lock = threading.RLock()
        self._sequence = 0

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._sequence = 0

    def entries(self) -> tuple[LogEntry, ...]:
        with self._lock:
            return tuple(self._entries)

    def subscribe(
        self,
        listener: Callable[[LogEntry], None],
        *,
        replay: bool = False,
    ) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)
            entries = tuple(self._entries) if replay else ()
        for entry in entries:
            listener(entry)

    def unsubscribe(self, listener: Callable[[LogEntry], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def publish(self, entry: LogEntry) -> None:
        with self._lock:
            self._entries.append(entry)
            listeners = tuple(self._listeners)
        for listener in listeners:
            try:
                listener(entry)
            except Exception:
                # Logging listeners must never recursively log their own failure.
                continue

    def loguru_sink(self, message) -> None:
        record = message.record
        exception = record.get("exception")
        exception_text = ""
        if exception is not None:
            try:
                exception_text = "".join(
                    traceback.format_exception(
                        exception.type,
                        exception.value,
                        exception.traceback,
                    )
                )
            except Exception:
                exception_text = str(exception)

        with self._lock:
            self._sequence += 1
            sequence = self._sequence
        entry = LogEntry(
            sequence=sequence,
            timestamp=record["time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            level_name=record["level"].name,
            level_no=int(record["level"].no),
            source=f'{record["name"]}:{record["function"]}:{record["line"]}',
            message=str(record["message"]),
            exception_text=exception_text,
        )
        self.publish(entry)


LOG_EVENTS = LogEventHub()


def setup_logging(log_dir: str | None = None, level: str | None = None) -> None:
    """Configure loguru sinks for console (and optional file output)."""
    log_level = level or os.environ.get("FRHEED_LOG_LEVEL", "INFO")

    logger.remove()
    LOG_EVENTS.clear()
    logger.add(
        LOG_EVENTS.loguru_sink,
        level=log_level,
        enqueue=False,
        backtrace=True,
        diagnose=False,
        catch=True,
        format="{message}",
    )
    logger.add(
        sys.stdout,
        level=log_level,
        colorize=True,
        enqueue=True,
        backtrace=True,
        diagnose=False,
        format=_DEFAULT_FORMAT,
    )

    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
        logger.add(
            os.path.join(log_dir, "frheed_{time:YYYYMMDD_HHmmss}.log"),
            level=log_level,
            rotation="10 MB",
            retention="10 days",
            enqueue=True,
            backtrace=True,
            diagnose=False,
            format=_DEFAULT_FORMAT,
        )


def log_exception(message: str, level: str = "ERROR") -> None:
    """Log an exception with traceback at the requested level."""
    logger.opt(exception=True).log(level, message)


__all__ = [
    "LOG_EVENTS",
    "LogEntry",
    "LogEventHub",
    "log_exception",
    "setup_logging",
]
