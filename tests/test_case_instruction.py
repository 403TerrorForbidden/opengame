from data.case_instruction import load_case_instruction
from tests.test_stability_regressions import _headless_ui


def test_docx_instruction_preserves_text_formatting_and_stamp():
    document = load_case_instruction()

    assert len(document.paragraphs) == 24
    assert document.paragraphs[0].text == "СЛУЖЕБНЫЙ ИНСТРУКТАЖ"
    assert document.paragraphs[0].bold is True
    assert document.paragraphs[0].underline is True
    assert document.image_bytes.startswith(b"\x89PNG")
    assert "word/media/" in document.image_name


def test_instruction_overlay_is_paginated_and_drawable_headless():
    with _headless_ui():
        from ui.views.case_instruction_view import CaseInstructionOverlay

        overlay = CaseInstructionOverlay()
        assert len(overlay.pages) >= 2
        overlay.open_view()
        assert overlay.open is True
        assert overlay.page_lbl.text.startswith("Лист 1 из")
        page_left = overlay.page_lbl.x - overlay.page_lbl.measure_pixel_width() / 2
        assert page_left >= overlay.next_btn.x + overlay.next_btn.w + 24
        assert overlay.page_lbl.align == "center"
        overlay.next_page()
        assert overlay.page == 1
        overlay.draw()
        overlay.close()
        assert overlay.open is False
