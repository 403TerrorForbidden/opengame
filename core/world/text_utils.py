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
    lines: list[str] = []
    for paragraph in block.split("\n"):
        wrapped = wrap_fn(paragraph)
        if isinstance(wrapped, str):
            wrapped = [wrapped]
        lines.extend(str(line) for line in wrapped)
    return lines or [""]


def _sentence_blocks(text: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    blank_paragraph = False
    for paragraph in text.split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            if blocks:
                blank_paragraph = True
            continue
        sentences = _split_sentences(stripped)
        if not blocks:
            separator = ""
        elif blank_paragraph:
            separator = "\n\n"
        else:
            separator = "\n"
        for index, sentence in enumerate(sentences):
            blocks.append((sentence, separator if index == 0 else " "))
        blank_paragraph = False
    return blocks


def paginate_text(
    text: str,
    max_chars_per_line: int = 72,
    max_lines_per_page: int = 3,
    *,
    wrap_fn: Callable[[str], list[str]] | None = None,
) -> list[str]:
    """Переносит текст по словам, а на новую страницу — целые предложения."""
    clean = (text or "").strip()
    if not clean:
        return [""]
    max_lines = max(1, int(max_lines_per_page))
    wrap = wrap_fn or (lambda block: wrap_line(block, max_chars=max_chars_per_line))
    blocks = _sentence_blocks(clean)
    if not blocks:
        return [""]

    pages: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            page = "\n".join(_wrap_block(current.strip(), wrap)).strip()
            if page:
                pages.append(page)
        current = ""

    for sentence, separator in blocks:
        candidate = current + separator + sentence if current else sentence
        if len(_wrap_block(candidate, wrap)) <= max_lines:
            current = candidate
            continue

        sentence_lines = _wrap_block(sentence, wrap)
        if current:
            flush()
        if len(sentence_lines) <= max_lines:
            current = sentence
            continue
        for start in range(0, len(sentence_lines), max_lines):
            page = "\n".join(sentence_lines[start : start + max_lines]).strip()
            if page:
                pages.append(page)

    flush()
    return pages or [""]
