"""Обработка личных арок персонажей и моральной дилеммы следователя."""

from collections.abc import Callable

from core.gender import gender_form
from core.models.entities import Character, DialogueChoice, DialogueTurn, GameState
from core.night.story_director import discover_lead
from core.rules import clamp, shift_composure
from core.rules.key_access import grant_key_if_trusted
from core.content.dialogues import PERSONAL_ARCS, PERSONAL_STORIES


def can_advance_arc(state: GameState, v: Character) -> tuple[bool, str]:
    """Проверяет, не заблокирована ли личная арка низким доверием или обидой за близких."""
    close_ids = set(v.friend_ids) | ({v.love_id} if v.love_id else set())
    harmed_close = any(
        state.characters[cid].name in state.unjustified_victims
        for cid in close_ids
        if cid in state.characters
    )
    if harmed_close or (v.intimidated_day > 0 and v.intimidated_day >= state.day - 1):
        return (
            False,
            "После вашего нажима и расправ у меня душа к таким беседам не лежит. Спрашивайте по протоколу.",
        )
    stage = int(getattr(v, "arc_stage", 0))
    if stage == 1 and v.player_relation < 15:
        return (
            False,
            "Рано мне с тобой душу выворачивать, товарищ уполномоченный. Покажи делом, что справедлив — тогда расскажу больше.",
        )
    if stage >= 2 and v.player_relation < 28:
        return (
            False,
            "Не знаю, можно ли доверить тебе свою тайну целиком. Нужно сперва понять, что ты за человек.",
        )
    return True, ""


def handle_arc_topic(
    state: GameState,
    v: Character,
    *,
    claim_reward_fn: Callable[[Character, str], bool],
    active_branches: dict[str, dict],
) -> DialogueTurn:
    ok_arc, block_reason = can_advance_arc(state, v)
    if not ok_arc:
        is_angry = "расправ" in block_reason
        return DialogueTurn(
            speaker_name=v.name,
            text=block_reason,
            emotion="angry" if is_angry else "neutral",
            speaker_id=v.char_id,
        )

    arc = PERSONAL_ARCS.get(v.char_id)
    story = PERSONAL_STORIES.get(v.char_id)
    if not arc or not story:
        return DialogueTurn(
            speaker_name=v.name, text="Не о чем нам сейчас по душам говорить.", emotion="neutral"
        )

    stage = int(getattr(v, "arc_stage", 0))
    if stage == 0:
        v.arc_stage = 1
        v.unlocked_bg_stage = max(v.unlocked_bg_stage, 2)
        if claim_reward_fn(v, f"dlg_reward:arc:{v.char_id}:s0"):
            v.player_relation = clamp(v.player_relation + 8)
            shift_composure(v, +6)
        txt = arc["stages"][1]
        tip = story.get("gromov_tip", "")
        if txt not in v.background_notes:
            v.background_notes.append(txt)
        if tip:
            note = f"[{v.name}] {tip}"
            if note not in state.gromov_notes:
                state.gromov_notes.append(note)
            txt = f"{txt}\n\n{tip}"
        return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy", speaker_id=v.char_id)
    
    if stage == 1:
        v.arc_stage = 2
        if claim_reward_fn(v, f"dlg_reward:arc:{v.char_id}:s1"):
            v.player_relation = clamp(v.player_relation + 7)
        txt = arc["stages"][2]
        if txt not in v.background_notes:
            v.background_notes.append(txt)
        lead = discover_lead(state, arc["lead_id"])
        if lead:
            txt = f"{txt}\n\n[Открыта зацепка: {lead.title}]"
        if v.layer2_faction == "psycho" and not v.psycho_revealed and v.player_relation >= 45:
            v.psycho_revealed = True
            state.psycho_contact_unlocked = True
            psy_txt = (
                "Говорит совсем тихо, наклонившись к решётке: «Я ведь никому в этой деревне не верю. "
                "У меня припрятан обрез — если по закону не получится, скажи мне вечером, уберу тварь до рассвета»."
            )
            if psy_txt not in v.background_notes:
                v.background_notes.append(psy_txt)
            txt = f"{txt}\n\n{psy_txt}"
        return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy", speaker_id=v.char_id)

    # stage >= 3: арка уже завершена — повторно диллемму НЕ предлагаем,
    # иначе игрок мог бы переиграть выбор (помощь <-> протокол) задним числом.
    if stage >= 3:
        if v.arc_outcome == "helped":
            return DialogueTurn(
                speaker_name=v.name,
                text=(
                    f"Мы с тобой в расчёте, товарищ уполномоченный. Всё, что я "
                    f"{gender_form(v, 'обещал', 'обещала')}, — "
                    f"{gender_form(v, 'обещал', 'обещала')} всерьёз. "
                    "Больше о том разговоре при чужих — ни слова."
                ),
                emotion="happy",
                speaker_id=v.char_id,
            )
        if v.arc_outcome == "exposed":
            return DialogueTurn(
                speaker_name=v.name,
                text=(
                    "Ты свою выгоду из меня выжал. Что ещё осталось — смотрите в протоколе. "
                    "По душам мы больше не поговорим."
                ),
                emotion="angry",
                speaker_id=v.char_id,
            )
        return DialogueTurn(
            speaker_name=v.name,
            text="Об этом разговоре мы уже всё сказали друг другу.",
            emotion="neutral",
            speaker_id=v.char_id,
        )

    # stage >= 2 -> Развязка личной арки с моральным/служебным выбором!
    dilemma = arc["dilemma"]
    txt = arc["stages"][3]
    if txt not in v.background_notes:
        v.background_notes.append(txt)
    discover_lead(state, arc["lead_id"])
    if v.layer2_faction == "psycho" and not v.psycho_revealed and v.player_relation >= 45:
        v.psycho_revealed = True
        state.psycho_contact_unlocked = True
        txt = (
            f"{txt}\n\n(Понизив голос, признаётся про припрятанный обрез — "
            "при необходимости этого человека можно подключить вечером.)"
        )

    active_branches[v.char_id] = {"kind": "arc_dilemma", "arc": arc}
    choices = [
        DialogueChoice(
            choice_id="arc_help",
            label=dilemma["help_label"],
            tone="deal",
            cost=0,
        ),
        DialogueChoice(
            choice_id="arc_expose",
            label=dilemma["expose_label"],
            tone="press",
            cost=0,
        ),
    ]
    return DialogueTurn(
        speaker_name=v.name, text=txt, emotion="afraid", choices=choices, speaker_id=v.char_id
    )


def handle_arc_dilemma_choice(
    state: GameState,
    visitor: Character,
    choice_id: str,
    arc: dict,
    *,
    claim_reward_fn: Callable[[Character, str], bool],
) -> DialogueTurn:
    dilemma = arc["dilemma"]
    v = visitor
    v.arc_stage = 3
    v.unlocked_bg_stage = 3
    v.shared_sin = True
    state.revealed_sins.add(v.char_id)
    lead_id = arc.get("lead_id")
    if choice_id == "arc_help":
        v.arc_outcome = "helped"
        if claim_reward_fn(v, f"dlg_reward:arc_end:{v.char_id}"):
            v.player_relation = clamp(v.player_relation + 20)
            shift_composure(v, +15)
        grant_key_if_trusted(v)
        if lead_id and lead_id in state.leads:
            state.leads[lead_id].verified = True
        reply_txt = dilemma["help_reply"]
        if v.layer2_faction == "psycho" and not v.psycho_revealed:
            v.psycho_revealed = True
            state.psycho_contact_unlocked = True
            reply_txt = (
                f"{reply_txt}\n\n«И запомни: у меня под лавкой обрез наготове. "
                "Позовёшь вечером — уберу любую тварь без шума»."
            )
        sin_entry = f"[Арка завершена — ПОМОЩЬ] {v.name}: {v.secret}"
        if sin_entry not in v.background_notes:
            v.background_notes.append(sin_entry)
        return DialogueTurn(speaker_name=v.name, text=reply_txt, emotion="happy")

    v.arc_outcome = "exposed"
    if claim_reward_fn(v, f"dlg_reward:arc_end:{v.char_id}"):
        v.player_relation = clamp(v.player_relation - 24)
        shift_composure(v, -18)
        state.village_anger = min(100, state.village_anger + 4)
    if lead_id and lead_id in state.leads:
        state.leads[lead_id].verified = True
    sin_entry = f"[Арка завершена — ПРОТОКОЛ] {v.name}: {v.secret}"
    if sin_entry not in v.background_notes:
        v.background_notes.append(sin_entry)
    return DialogueTurn(speaker_name=v.name, text=dilemma["expose_reply"], emotion="angry")
