from typing import List


def wrap_line(text: str, max_chars: int = 72) -> List[str]:
    """Разбивает один абзац на строки длиной не более max_chars с переносом по словам."""
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def paginate_text(text: str, max_chars_per_line: int = 72, max_lines_per_page: int = 3) -> List[str]:
    """Разбивает произвольный текст на страницы, гарантированно помещающиеся в окно диалога."""
    clean = (text or "").strip()
    if not clean:
        return [""]

    all_lines: List[str] = []
    paragraphs = clean.split("\n")
    for p_idx, para in enumerate(paragraphs):
        p_stripped = para.strip()
        if not p_stripped:
            if all_lines and all_lines[-1] != "":
                all_lines.append("")
            continue
        all_lines.extend(wrap_line(p_stripped, max_chars=max_chars_per_line))
        if p_idx < len(paragraphs) - 1 and len(all_lines) % max_lines_per_page != 0:
            # Не добавляем пустую строку, если абзац только что закончился на границе страницы
            pass

    if not all_lines:
        return [""]

    pages: List[str] = []
    for i in range(0, len(all_lines), max_lines_per_page):
        chunk = all_lines[i : i + max_lines_per_page]
        pages.append("\n".join(chunk).strip())
    return [p for p in pages if p] or [""]
