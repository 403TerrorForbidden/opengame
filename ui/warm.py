"""Единый координатор прогрева игры.

Две очереди, один владелец:

- **Фоновые задачи** (CPU: синтез звука, PIL-рендеры, декод) уходят в пул
  AsyncAssetLoader. Пул принимает только позиционные аргументы — это часть
  контракта, чтобы никто не «повесил» прогрев на kwargs (регрессия
  `submit() got an unexpected keyword argument 'only'`, из-за которой звук
  вообще перестал греться и синтезировался на главном потоке при первом
  play_sfx — отсюда фризы звука).
- **Главнопоточные задачи** (GL/виджеты/шрифты — их нельзя выполнять вне
  главного потока) встают в очередь с тегом и выполняются из tick() в рамках
  кадрого бюджета (по умолчанию 5 мс). Тяжёлая сборка экрана (например
  CourtView) разбивается на мелкие шаги — по одному виджету, и ни один кадр
  не превышает бюджет.

flush_main() синхронно довыполняет очередь — например, прямо перед показом
экрана, который ещё не достроен (худший случай = старое поведение, но только
если прогрев не успел).
"""

from __future__ import annotations

import time
from collections import deque
from concurrent.futures import Future
from typing import Any, Callable


class WarmCoordinator:
    """Координирует фоновые и главнопоточные задачи прогрева в одном месте."""

    def __init__(self, pool: Any, frame_budget_ms: float = 5.0) -> None:
        self._pool = pool
        self._budget = max(0.001, frame_budget_ms / 1000.0)
        self._main_queue: deque[tuple[str, Callable, tuple]] = deque()
        self._queued_tags: set[str] = set()
        # Статистика для логов/диагностики.
        self.bg_submitted = 0
        self.bg_failed = 0
        self.main_executed = 0
        self.main_failed = 0

    # ------------------------------------------------------------- фоновые
    def submit_bg(self, fn: Callable, *args) -> Future | None:
        """Ставит CPU-задачу в пул. АРГУМЕНТЫ ТОЛЬКО ПОЗИЦИОННЫЕ (контракт пула)."""
        try:
            fut = self._pool.submit(fn, *args)
            self.bg_submitted += 1
            return fut
        except Exception:
            self.bg_failed += 1
            return None

    # -------------------------------------------------------- главнопоточные
    def submit_main(self, tag: str, fn: Callable, *args) -> bool:
        """Ставит главнопоточную задачу. Дедуп по тегу: повторный submit — no-op."""
        if tag in self._queued_tags:
            return False
        self._queued_tags.add(tag)
        self._main_queue.append((tag, fn, args))
        return True

    def cancel_prefix(self, prefix: str) -> int:
        """Снимает с очереди все главнопоточные задачи с тегом-префиксом.

        Нужен, когда предсобираемый экран достроен досрочно (flush) или устарел
        (новая сессия) — чтобы задачи старого view не выполнялись впустую.
        Возвращает число снятых задач.
        """
        removed = 0
        remaining: deque[tuple[str, Callable, tuple]] = deque()
        for item in self._main_queue:
            tag, fn, args = item
            if tag.startswith(prefix):
                self._queued_tags.discard(tag)
                removed += 1
            else:
                remaining.append(item)
        if removed:
            self._main_queue = remaining
        return removed

    def pending_main(self) -> int:
        return len(self._main_queue)

    def tick(self) -> int:
        """Выполняет главнопоточные задачи в рамках бюджета. Возвращает число выполненных."""
        deadline = time.monotonic() + self._budget
        executed = 0
        while self._main_queue:
            tag, fn, args = self._main_queue.popleft()
            self._queued_tags.discard(tag)
            try:
                fn(*args)
                executed += 1
                self.main_executed += 1
            except Exception:
                self.main_failed += 1
            if time.monotonic() >= deadline:
                break
        return executed

    def flush_main(self) -> int:
        """Синхронно довыполняет ВСЮ главнопоточную очередь (худший случай = старое поведение)."""
        executed = 0
        while self._main_queue:
            tag, fn, args = self._main_queue.popleft()
            self._queued_tags.discard(tag)
            try:
                fn(*args)
                executed += 1
                self.main_executed += 1
            except Exception:
                self.main_failed += 1
        return executed
