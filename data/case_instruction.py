from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}
INSTRUCTION_DOCX_NAME = "Инструкция.docx"


@dataclass(frozen=True)
class InstructionParagraph:
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    font_size: int = 11
    font_name: str = "Courier New"


@dataclass(frozen=True)
class CaseInstruction:
    paragraphs: tuple[InstructionParagraph, ...]
    image_bytes: bytes = b""
    image_name: str = ""


def default_instruction_path() -> Path:
    return Path(__file__).resolve().parent.parent / INSTRUCTION_DOCX_NAME


def _enabled(element: ET.Element | None) -> bool:
    if element is None:
        return False
    value = element.get(f"{{{W_NS}}}val", "1").lower()
    return value not in {"0", "false", "off", "none"}


def _run_text(run: ET.Element) -> str:
    parts: list[str] = []
    for node in run.iter():
        if node.tag == f"{{{W_NS}}}t":
            parts.append(node.text or "")
        elif node.tag == f"{{{W_NS}}}tab":
            parts.append("\t")
        elif node.tag == f"{{{W_NS}}}br":
            parts.append("\n")
    return "".join(parts)


def _paragraph(paragraph: ET.Element) -> InstructionParagraph:
    runs = paragraph.findall("w:r", NS)
    text = "".join(_run_text(run) for run in runs)
    first_with_text = next((run for run in runs if _run_text(run)), None)
    source = first_with_text if first_with_text is not None else (
        paragraph.find("w:pPr/w:rPr", NS) if paragraph.find("w:pPr/w:rPr", NS) is not None else None
    )
    rpr = source.find("w:rPr", NS) if source is not None else None
    if rpr is None:
        rpr = paragraph.find("w:pPr/w:rPr", NS)
    size = 11
    font_name = "Courier New"
    if rpr is not None:
        sz = rpr.find("w:sz", NS)
        if sz is not None:
            try:
                size = max(10, min(18, round(int(sz.get(f"{{{W_NS}}}val", "22")) / 2)))
            except ValueError:
                pass
        fonts = rpr.find("w:rFonts", NS)
        if fonts is not None:
            font_name = fonts.get(f"{{{W_NS}}}ascii") or fonts.get(f"{{{W_NS}}}hAnsi") or font_name
    return InstructionParagraph(
        text=text,
        bold=_enabled(rpr.find("w:b", NS) if rpr is not None else None),
        italic=_enabled(rpr.find("w:i", NS) if rpr is not None else None),
        underline=_enabled(rpr.find("w:u", NS) if rpr is not None else None),
        font_size=size,
        font_name=font_name,
    )


def load_case_instruction(path: str | Path | None = None) -> CaseInstruction:
    """Read the styled case instruction without external DOCX dependencies."""
    source = Path(path) if path is not None else default_instruction_path()
    with ZipFile(source) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
        paragraphs = tuple(
            _paragraph(paragraph) for paragraph in root.findall(".//w:body/w:p", NS)
        )
        image_name = next(
            (name for name in archive.namelist() if name.startswith("word/media/") and not name.endswith("/")),
            "",
        )
        image_bytes = archive.read(image_name) if image_name else b""
    return CaseInstruction(paragraphs=paragraphs, image_bytes=image_bytes, image_name=image_name)


__all__ = [
    "CaseInstruction",
    "InstructionParagraph",
    "default_instruction_path",
    "load_case_instruction",
]
