from unittest.mock import patch

from core.content.dialogues.arcs import PERSONAL_ARCS
from core.gender import gender_form, is_female
from core.models.entities import Character, GameState
from core.night.sightings import simulate_night_sightings
from core.rules.endings import compute_character_epilogues
from core.world.text_utils import paginate_text, wrap_line
from ui.crisp_text.measure import measure_text_width, wrap_text_by_pixel_width
from ui.presenters.dossier_vm import format_player_tag_label, format_resident_status


def _character(char_id: str, name: str, gender: str) -> Character:
    return Character(
        char_id=char_id,
        name=name,
        gender=gender,
        profession="Житель",
        layer1_faction="civilian",
        layer1_role="Житель",
        bio="",
        secret="",
    )


def test_pagination_preserves_sentences_and_words():
    text = "Первая завершённая фраза. Вторая завершённая фраза. Третья завершённая фраза."
    pages = paginate_text(
        text,
        max_lines_per_page=2,
        wrap_fn=lambda block: wrap_line(block, max_chars=18),
    )

    assert len(pages) >= 2
    assert all(page.rstrip().endswith((".", "!", "?", "…")) for page in pages[:-1])
    assert " ".join(" ".join(pages).split()) == " ".join(text.split())
    assert all(len(page.splitlines()) <= 2 for page in pages)


def test_long_sentence_does_not_break_into_dangling_clauses():
    text = (
        "Ночью под дверь дежурной части подсунули безымянный конверт: внутри — "
        "обрывок старой схемы мельничного двора 1934 года и пометка карандашом: "
        "«Ищи тех, у кого руки в золе, а глаза наполнены мукой»."
    )
    pages = paginate_text(text, max_chars_per_line=60, max_lines_per_page=3)

    assert len(pages) == 2
    assert all(len(page.splitlines()) <= 3 for page in pages)
    assert not pages[0].rstrip().endswith((":", "—", ","))
    assert " ".join(" ".join(pages).split()) == " ".join(text.split())


def test_pixel_wrap_splits_overlong_words_without_losing_text():
    word = "Сверхдлинноесловобезпробелов"
    lines = wrap_text_by_pixel_width(word, max_width=42, font_size=14)

    assert len(lines) > 1
    assert "".join(lines) == word
    assert all(line for line in lines)
    assert all(measure_text_width(line, font_size=14) <= 42 for line in lines)


def test_pixel_wrap_rebalances_single_word_orphan():
    text = "Первая завершённая фраза. Вторая завершённая фраза. Третья завершённая фраза."

    lines = wrap_text_by_pixel_width(text, max_width=664, font_size=14)

    assert len(lines) == 2
    assert len(lines[-1].split()) >= 2
    assert " ".join(lines) == text


def test_pagination_moves_whole_sentence_to_next_page():
    sentences = [
        "Первая завершённая фраза.",
        "Вторая завершённая фраза.",
        "Третья завершённая фраза.",
    ]
    text = " ".join(sentences)

    pages = paginate_text(
        text,
        max_lines_per_page=2,
        wrap_fn=lambda block: wrap_line(block, max_chars=18),
    )
    normalized_pages = [" ".join(page.split()) for page in pages]

    assert len(pages) >= 2
    for sentence in sentences:
        assert sum(sentence in page for page in normalized_pages) == 1
    assert all(page.endswith((".", "!", "?", "…")) for page in normalized_pages[:-1])


def test_short_sentence_flows_after_previous_sentence_when_it_fits():
    text = PERSONAL_ARCS["postman"]["stages"][1]
    pages = paginate_text(
        f"«{text}»",
        max_lines_per_page=3,
        wrap_fn=lambda block: wrap_text_by_pixel_width(
            block, max_width=664, font_size=14
        ),
    )

    assert len(pages) == 2
    assert "пар. Ошиблись." in pages[0]
    assert "\nОшиблись." not in pages[0]
    assert pages[1].startswith("Я про каждого")
    assert all(len(page.splitlines()) <= 3 for page in pages)
    assert " ".join(" ".join(pages).split()) == " ".join(f"«{text}»".split())


def test_gender_form_uses_character_gender():
    male = _character("male", "Мужчина", "M")
    female = _character("female", "Женщина", "F")

    assert not is_female(male)
    assert is_female(female)
    assert gender_form(male, "сказал", "сказала") == "сказал"
    assert gender_form(female, "сказал", "сказала") == "сказала"


def test_epilogues_use_character_gender():
    male = _character("male", "Мужчина", "M")
    female = _character("female", "Женщина", "F")
    male.alive = False
    female.alive = False
    state = GameState(characters={"male": male, "female": female})

    lines = compute_character_epilogues(state)

    assert any("Мужчина: погиб " in line for line in lines)
    assert any("Женщина: погибла " in line for line in lines)
    assert not any("(ла)" in line for line in lines)


def test_dossier_status_uses_character_gender():
    female = _character("female", "Женщина", "F")
    female.alive = False
    assert format_resident_status(female) == "погибла"

    female.alive = True
    female.exiled = True
    assert format_resident_status(female) == "изгнана"

    female.exiled = False
    assert format_player_tag_label(female, {"female"})[0] == "Уличена"


def test_night_sighting_uses_walker_gender():
    walker = _character("walker", "Женщина", "F")
    observer = _character("observer", "Наблюдатель", "M")
    walker.house_x = 100.0
    walker.house_y = 100.0
    observer.house_x = 110.0
    observer.house_y = 110.0
    schedules = {
        walker.char_id: {1: (1, "visit", "в гостях")},
        observer.char_id: {1: (1, "home", "дома")},
    }

    with patch("core.night.sightings.random.random", return_value=0.0):
        sightings = simulate_night_sightings(
            GameState(), schedules, [walker, observer], desperation_mode=False
        )

    assert len(sightings) == 1
    assert sightings[0].location_label.startswith("шла ")
    assert "(шла)" not in sightings[0].location_label
