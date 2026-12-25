import math
from types import SimpleNamespace

from tests.test_stability_regressions import _headless_ui


def test_reveal_text_update_reveals_each_character():
    with _headless_ui():
        from ui.crisp_text.reveal import RevealText

        text = "Одно слово"
        reveal = RevealText.__new__(RevealText)
        reveal._full_display = text
        reveal._display_text = ""
        reveal._reveal_n = 0
        reveal._progress = 0.0
        reveal._chars_per_sec = 10.0

        reveal.update(0.15)
        assert math.isclose(reveal._progress, 1.5)
        assert reveal._reveal_n == 1
        assert reveal._display_text == "О"

        reveal.update(0.05)
        assert math.isclose(reveal._progress, 2.0)
        assert reveal._reveal_n == 2
        assert reveal._display_text == "Од"


def test_dialogue_update_preserves_fractional_typewriter_progress():
    with _headless_ui():
        from ui.widgets.dialogue_box import TypewriterDialogueBox

        text = "Одно слово два"
        box = TypewriterDialogueBox.__new__(TypewriterDialogueBox)
        box.pages = [text]
        box.page_idx = 0
        box.full_text = text
        box._wrapped_full_text = text
        box.shown_chars = 0.0
        box._last_shown_int = -1
        box.speed = 10.0
        box._next_warm_pending = False
        box.body_text = SimpleNamespace(calls=[], reveal=lambda n: box.body_text.calls.append(n))

        box.update(0.15)
        assert math.isclose(box.shown_chars, 1.5)
        assert box.body_text.calls == [1]

        box.update(0.05)
        assert math.isclose(box.shown_chars, 2.0)
        assert box.body_text.calls == [1, 2]

        box.update(0.3)
        assert math.isclose(box.shown_chars, 5.0)
        assert box.body_text.calls == [1, 2, 5]

        for _ in range(20):
            box.update(0.1)
        assert box.shown_chars == len(text)
        assert box.body_text.calls[-1] == len(text)


def test_next_report_page_starts_typing_instead_of_revealing_all():
    with _headless_ui():
        from ui.views.morning_report_view import MorningReportView

        view = MorningReportView.__new__(MorningReportView)
        view.pages = ["Первый лист.", "Второй лист."]
        view.page_idx = 0
        view.full_report = view.pages[0]
        view.audio = SimpleNamespace(play_sfx=lambda *_args, **_kwargs: None)
        started = []
        view._start_report_page = started.append
        view._sync_page_label = lambda: None
        view._reveal_all = lambda: (_ for _ in ()).throw(
            AssertionError("page was revealed instantly")
        )

        view._next_report_page()

        assert view.page_idx == 1
        assert started == ["Второй лист."]


def test_report_update_reveals_each_character():
    with _headless_ui():
        from ui.views.morning_report_view import MorningReportView

        text = "Одно слово"
        view = MorningReportView.__new__(MorningReportView)
        view.loader = None
        view._texts_warm = True
        view._page_display_len = len(text)
        view.full_report = text
        view.shown_chars = 0.0
        view.type_speed = 10.0
        view._last_shown_int = -1
        revealed = []
        view._apply_reveal = revealed.append
        view.click_sound_acc = 0.0
        view.audio = SimpleNamespace(play_sfx=lambda *_args, **_kwargs: None)

        view.on_update(0.15)
        assert math.isclose(view.shown_chars, 1.5)
        assert revealed == [1]

        view.on_update(0.05)
        assert math.isclose(view.shown_chars, 2.0)
        assert revealed == [1, 2]


def test_start_menu_text_blocks_have_readable_gaps():
    with _headless_ui():
        from ui.views.start_menu_view import StartMenuView

        view = StartMenuView(None, None, None)

        def vertical_bounds(text):
            width = text.measure_rendered_width_exact()
            height = text.measure_rendered_height_exact()
            _left, bottom = text._anchor_left_bottom(width, height)
            return bottom, bottom + height

        banner_title = vertical_bounds(view.banner_title)
        banner_sub = vertical_bounds(view.banner_sub)
        assert banner_sub[1] <= banner_title[0] - 4

        title = vertical_bounds(view.title)
        title_line = vertical_bounds(view.title_line)
        assert view.title.text == "ПЕРВЫЙ ХЛЕБ"
        assert title_line[1] <= title[0] - 8

        grif = [vertical_bounds(line) for line in view.grif_lines]
        for upper, lower in zip(grif, grif[1:]):
            assert lower[1] <= upper[0] - 4


def test_report_sections_use_their_own_text_width():
    with _headless_ui():
        from core.entities import GameState
        from ui.views.morning_report_view import MorningReportView

        audio = SimpleNamespace(play_music=lambda *_args, **_kwargs: None)
        view = MorningReportView(GameState(), audio, lambda: None, None)

        assert view.findings_txt.width == view.findings_box[2] - 48
        assert view.note_txt.width == view.note_box[2] - 48


def test_revolver_has_subtle_idle_tremor():
    with _headless_ui():
        from ui.effects import FirstPersonRevolverEffect

        effect = FirstPersonRevolverEffect.__new__(FirstPersonRevolverEffect)
        effect.time_acc = 0.0
        effect.recoil_offset = 0.0
        effect.shake_timer = 0.0
        effect.flash_timer = 0.0
        effect.after_smoke_timer = 0.0
        effect.smoke_acc = 0.0
        effect.base_x = 100.0
        effect.base_y = 200.0
        effect.sprite = SimpleNamespace(center_x=0.0, center_y=0.0, angle=0.0)
        effect._plumes = []
        effect._sparks = []
        effect.shells = []

        effect.update(0.016)

        assert effect.sprite.center_x != effect.base_x
        assert effect.sprite.center_y != effect.base_y
        assert effect.sprite.angle == -12.0


def test_hayloft_bed_moan_types_moves_and_draws():
    with _headless_ui():
        from ui.views.hayloft_view import HayloftView

        view = HayloftView.__new__(HayloftView)
        view.phase = "bed"
        view.screen_w = 1280
        view.screen_h = 720
        view._bed_sprite = SimpleNamespace(center_x=640.0, center_y=370.0)
        view._bed_base_y = 370.0
        view._bed_amp = 9.0
        view._bed_period = 0.8
        view._bed_wave = "sine"
        view._bed_t = 0.0
        view._bed_side = 1
        view._bed_side_t = 0.0
        view._bed_side_period = 1.2
        view._bed_shown = 0.0
        view._bed_moan_last_int = -1
        view._bed_moan_full = "ах ах..."
        drawn = []
        view.bed_moan = SimpleNamespace(
            x=0.0,
            y=0.0,
            text="",
            draw=lambda: drawn.append("moan"),
        )
        view.bed_hint_txt = SimpleNamespace(draw=lambda: None)
        view._bed_list = SimpleNamespace(draw=lambda: None)
        view.bg_list = SimpleNamespace(draw=lambda: None)

        view.on_update(0.5)
        assert view.bed_moan.text
        assert view.bed_moan.text != view._bed_moan_full
        assert view.bed_moan.x == 790.0

        view.on_update(0.71)
        assert view._bed_side == -1
        assert view.bed_moan.x == 490.0

        view.on_draw()
        assert drawn == ["moan"]


def test_revolver_slot_hides_sprite_and_restores_on_put_away():
    with _headless_ui():
        from ui.duty_desk_scene import DutyDeskScene, _REVOLVER_SLOT_OUTLINE_COLOR

        class Loader:
            def __init__(self):
                self.colors = []

            def request_contour_highlight_texture(self, _tex, _key, color, width):
                self.colors.append(color)
                return True

            def get_cached_contour(self, _key, color, width):
                return object()

        scene = DutyDeskScene.__new__(DutyDeskScene)
        gun = SimpleNamespace(
            visible=True,
            texture=object(),
            center_x=100.0,
            center_y=200.0,
            scale_x=1.0,
            scale_y=1.0,
            angle=0.0,
        )
        outline = SimpleNamespace(
            visible=False,
            texture=None,
            center_x=0.0,
            center_y=0.0,
            scale_x=1.0,
            scale_y=1.0,
            angle=0.0,
        )
        scene._revolver_sprites = [gun]
        scene._revolver_slot_outlines = [outline]
        scene._revolver_drawn = False
        scene.loader = Loader()
        scene.hovered_prop = "gun"
        scene.hovered_sprite = gun

        scene.set_revolver_drawn(True)

        assert gun.visible is False
        assert outline.visible is True
        assert scene.loader.colors == [_REVOLVER_SLOT_OUTLINE_COLOR]
        assert scene.hovered_prop is None

        scene.set_revolver_drawn(False)

        assert gun.visible is True
        assert outline.visible is False


def test_put_away_revolver_clears_hand_message():
    with _headless_ui():
        from ui.views.duty_view import DutyView

        events = []
        view = DutyView.__new__(DutyView)
        view.hud = SimpleNamespace(
            shoot_btn=SimpleNamespace(visible=True),
            clear_toast=lambda: events.append("clear"),
            set_hovered_desk_label=lambda text: events.append(text),
            show_toast=lambda text: events.append(text),
        )
        view.scene = SimpleNamespace(set_revolver_drawn=lambda drawn: events.append(drawn))
        view.audio = SimpleNamespace(play_sfx=lambda *_args, **_kwargs: None)
        view._set_camera_to_desk = lambda value: events.append(value)

        view._on_toggle_revolver(SimpleNamespace(payload={"drawn": False}))

        assert events == [False, "clear", ""]
        assert view.hud.shoot_btn.visible is False


def test_duty_view_does_not_draw_dialogue_speaker_over_hud_name():
    with _headless_ui():
        from core.entities import Character, GameState
        from ui.hud.duty_hud import DutyHUD
        from ui.views.duty_view import DutyView

        state = GameState()
        visitor = Character(
            char_id="visitor",
            name="Иван Петров",
            gender="male",
            profession="плотник",
            layer1_faction="peaceful",
            layer1_role="житель",
            bio="bio",
            secret="secret",
        )
        state.characters[visitor.char_id] = visitor
        hud = DutyHUD(state)
        hud.set_visitor(visitor)
        view = DutyView.__new__(DutyView)
        view.hud = hud
        view._build_dialogue_box()
        view.dialogue_box.set_dialogue(visitor.name, "Тестовая реплика.", mood="neutral")

        drawn = []
        view.dialogue_box.speaker_text.draw = lambda: drawn.append("dialogue speaker")
        view.dialogue_box.body_text.draw = lambda: None
        view.dialogue_box.stamp_text.draw = lambda: None
        view.dialogue_box.page_hint_text.draw = lambda: None
        hud.visitor_name_lbl.draw = lambda: drawn.append("hud visitor name")
        hud.trust_lbl.draw = lambda: None
        hud.nerve_lbl.draw = lambda: None

        view._built = True
        view.clear = lambda: None
        view.world_camera = SimpleNamespace(use=lambda: None)
        view.ui_camera = SimpleNamespace(use=lambda: None)
        view.scene = SimpleNamespace(draw=lambda: None)
        view.looking_at_desk = False
        view.drawer = SimpleNamespace(draw=lambda: None)
        view.revolver_fx = SimpleNamespace(draw=lambda **_kwargs: None)
        view.state = SimpleNamespace(revolver_drawn=False)
        view.ink_stamp = SimpleNamespace(draw=lambda: None)
        view.active_overlay = None
        hud.draw = lambda *_args, **_kwargs: None
        hud.draw_modals = lambda: None

        view.on_draw()

        assert drawn == ["hud visitor name"]


def _assert_dossier_pages_fit(tab, state, char_id, mode):
    tab.rebuild(state, char_id, mode, 0)
    total_pages = tab.dos_total_pages
    assert total_pages > 1
    pages = []
    for page in range(total_pages):
        assert tab.rebuild(state, char_id, mode, page) == page
        text_obj = tab.dossier_body if mode == "bio" else tab.dossier_facts_body
        assert not text_obj.was_clipped
        width = text_obj.measure_rendered_width_exact()
        height = text_obj.measure_rendered_height_exact()
        _left, bottom = text_obj._anchor_left_bottom(width, height)
        navigation_top = tab.dos_next_btn.y + tab.dos_next_btn.h
        assert bottom >= navigation_top + 8
        pages.append(text_obj.full_text)
    return pages


def test_dossier_biography_pages_do_not_overlap_navigation():
    with _headless_ui():
        from core.entities import Character, GameState
        from ui.notebook.overlay import NotebookOverlay

        notes = [
            f"Биография жителя {index}: он работал плотником, знал каждого соседа и часто помогал людям."
            for index in range(5)
        ]
        state = GameState()
        character = Character(
            char_id="resident",
            name="Иван Петров",
            gender="male",
            profession="плотник",
            layer1_faction="peaceful",
            layer1_role="житель",
            bio="bio",
            secret="secret",
        )
        character.background_notes = notes
        state.characters[character.char_id] = character

        for screen_w, screen_h in ((1280, 720), (1024, 600)):
            notebook = NotebookOverlay(state, None, screen_w, screen_h)
            pages = _assert_dossier_pages_fit(
                notebook.dossier_tab, state, character.char_id, "bio"
            )
            normalized = " ".join(" ".join(pages).split())
            for note in notes:
                assert note in normalized


def test_dossier_fact_pages_do_not_overlap_navigation():
    with _headless_ui():
        from core.entities import Character, GameState, StatementFact
        from ui.notebook.overlay import NotebookOverlay

        state = GameState()
        character = Character(
            char_id="resident",
            name="Иван Петров",
            gender="male",
            profession="плотник",
            layer1_faction="peaceful",
            layer1_role="житель",
            bio="bio",
            secret="secret",
        )
        state.characters[character.char_id] = character
        state.facts = [
            StatementFact(
                fact_id=str(index),
                speaker_id=character.char_id,
                subject_id=character.char_id,
                day=1,
                half=1,
                ray=1,
                location_type="home",
                summary=f"Показание {index}: я был дома и видел соседа возле собственного сарая.",
            )
            for index in range(5)
        ]

        for screen_w, screen_h in ((1280, 720), (1024, 600)):
            notebook = NotebookOverlay(state, None, screen_w, screen_h)
            pages = _assert_dossier_pages_fit(
                notebook.dossier_tab, state, character.char_id, "facts"
            )
            normalized = " ".join(" ".join(pages).split())
            for fact in state.facts:
                assert fact.summary in normalized
