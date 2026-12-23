import re
from collections.abc import Callable


_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"'»”)\]]*(?=\s|$)")
_ABBREVIATION_WORDS = {
    "г",
    "д",
    "им",
    "об",
    "р",
    "с",
    "стр",
    "т",
    "тов",
    "ул",
}


def wrap_line(text: str, max_chars: int = 72) -> list[str]:
    """Разбивает один абзац на строки длиной не более max_chars с переносом по словам."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _is_abbreviation(prefix: str) -> bool:
    match = re.search(r"([A-Za-zА-Яа-яЁё]+)\.$", prefix)
    if not match:
        return False
    word = match.group(1).lower()
    return len(word) == 1 or word in _ABBREVIATION_WORDS


def _split_sentences(paragraph: str) -> list[str]:
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_END_RE.finditer(paragraph):
        end = match.end()
        if _is_abbreviation(paragraph[:end]):
            continue
        sentence = paragraph[start:end].strip()
        if sentence:
            sentences.append(sentence)
        start = end
    tail = paragraph[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences or [paragraph]


def _wrap_block(block: str, wrap_fn: Callable[[str], list[str]]) -> list[str]:
    if not block:
        return [""]
    lines = wrap_fn(block)
    if isinstance(lines, str):
        lines = [lines]
    return [str(line) for line in lines] or [""]


def _paginate_filled(
    clean: str, max_lines: int, wrap: Callable[[str], list[str]]
) -> list[str]:
    lines: list[str] = []
    for paragraph in clean.split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        lines.extend(_wrap_block(stripped, wrap))
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    if not lines:
        return [""]

    page_count = max(1, (len(lines) + max_lines - 1) // max_lines)
    base_size, extra = divmod(len(lines), page_count)
    pages: list[str] = []
    cursor = 0
    for page_idx in range(page_count):
        size = base_size + (1 if page_idx < extra else 0)
        chunk = lines[cursor : cursor + size]
        cursor += size
        while chunk and chunk[0] == "":
            chunk.pop(0)
        while chunk and chunk[-1] == "":
            chunk.pop()
        if chunk:
            pages.append("\n".join(chunk).strip())
    return pages or [""]


def paginate_text(
    text: str,
    max_chars_per_line: int = 72,
    max_lines_per_page: int = 3,
    *,
    wrap_fn: Callable[[str], list[str]] | None = None,
    preserve_sentences: bool = True,
) -> list[str]:
    """Разбивает текст без потери слов.

    При preserve_sentences=False страницы заполняются равномерно.
    """
    clean = (text or "").strip()
    if not clean:
        return [""]
    max_lines = max(1, int(max_lines_per_page))
    wrap = wrap_fn or (lambda block: wrap_line(block, max_chars=max_chars_per_line))
    if not preserve_sentences:
        return _paginate_filled(clean, max_lines, wrap)

    blocks: list[str] = []
    for paragraph in clean.split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            if blocks and blocks[-1] != "":
                blocks.append("")
            continue
        blocks.extend(_split_sentences(stripped))
    while blocks and blocks[0] == "":
        blocks.pop(0)
    while blocks and blocks[-1] == "":
        blocks.pop()
    if not blocks:
        return [""]

    pages: list[str] = []
    current: list[str] = []
    pending = list(blocks)

    def flush() -> None:
        nonlocal current
        while current and current[0] == "":
            current.pop(0)
        while current and current[-1] == "":
            current.pop()
        if current:
            page = "\n".join(current).strip()
            if page:
                pages.append(page)
        current = []

    while pending:
        block = pending.pop(0)
        lines = _wrap_block(block, wrap)
        if len(lines) > max_lines:
            flush()
            for start in range(0, len(lines), max_lines):
                page = "\n".join(lines[start : start + max_lines]).strip()
                if page:
                    pages.append(page)
            continue
        if len(current) + len(lines) > max_lines:
            flush()
        current.extend(lines)

    flush()
    return pages or [""]
