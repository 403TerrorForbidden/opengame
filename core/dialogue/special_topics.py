"""Специализированные обработчики диалоговых тем: запугивание, специалисты, Громов, зацепки и слухи."""

from collections.abc import Callable

from core.dialogue.memory import (
    ensure_memory_flags,
    extract_sighting_fact,
    find_close_in_trouble,
)
from core.models.entities import Character, DialogueChoice, DialogueTurn, GameState, StatementFact
from core.rules import (
    can_overcome_intimidation,
    clamp,
    get_dominant_faction,
    is_faction_hostile,
    shift_composure,
)
from core.content.dialogues import CULT_TRAIT_CATALOG, format_line, get_contextual_quip


def handle_reassure_topic(
    state: GameState,
    visitor: Character,
    topic_id: str,
    *,
    claim_reward_fn: Callable[[Character, str], bool],
) -> DialogueTurn:
    ok_reassure, reason_or_msg = can_overcome_intimidation(state, visitor)
    flags = ensure_memory_flags(visitor)
    pledge_key = f"reassure_pledge:{visitor.char_id}"
    if pledge_key not in flags:
        flags.append(pledge_key)
        if claim_reward_fn(visitor, f"dlg_reward:reassure_pledge:{visitor.char_id}"):
            visitor.player_relation = clamp(visitor.player_relation + 5)
            shift_composure(visitor, +5)

    if ok_reassure:
        visitor.intimidated_by_cult = False
        if claim_reward_fn(visitor, f"dlg_reward:reassure:{visitor.char_id}"):
            visitor.player_relation = clamp(visitor.player_relation + 8)
            shift_composure(visitor, +12)
        insight = extract_sighting_fact(state, visitor, tag="Запуганный свидетель")
        if insight:
            txt = f"Раз ты на деле показал(а), что не отступишь... Слушай: {insight}"
        else:
            txt = "Вижу, за тобой сила и дело, товарищ следователь. Выдохнул(а) — не стану больше молчать!"
        return DialogueTurn(
            speaker_name=visitor.name,
            text=txt,
            emotion="happy",
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )
    return DialogueTurn(
        speaker_name=visitor.name,
        text=reason_or_msg,
        emotion="afraid",
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )


def handle_specialist_topic(
    state: GameState,
    visitor: Character,
    topic_id: str,
) -> DialogueTurn | None:
    spec_traits = [
        k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == visitor.char_id
    ]
    if not (spec_traits and visitor.player_relation >= 15):
        return None
    t_code = spec_traits[0]
    info = CULT_TRAIT_CATALOG[t_code]
    ray_map = {1: "в западной стороне", 2: "в северной стороне", 3: "на восточной окраине"}
    cult_bearer = next(
        (
            c
            for c in state.characters.values()
            if c.alive
            and not c.exiled
            and c.cult_trait == t_code
            and c.char_id != visitor.char_id
            and f"spec:{t_code}:{c.char_id}" not in state.specialist_hints_found
        ),
        None,
    )
    decoy_bearer = next(
        (
            c
            for c in state.characters.values()
            if c.alive
            and not c.exiled
            and c.false_lead_trait == t_code
            and c.char_id != visitor.char_id
            and f"spec:{t_code}:{c.char_id}" not in state.specialist_hints_found
        ),
        None,
    )
    chosen = cult_bearer or decoy_bearer
    if not chosen:
        return None

    is_real = chosen is cult_bearer
    tpl = info["cult_hint"] if is_real else info["decoy_hint"]
    text = format_line(tpl, target=chosen.name, ray_loc=ray_map.get(chosen.house_ray, "рядом"))
    state.specialist_hints_found.append(f"spec:{t_code}:{chosen.char_id}")
    note = f"[Наблюдение — {visitor.name}] {text}"
    if note not in state.gromov_notes:
        state.gromov_notes.append(note)
    fact_id = f"spec_{visitor.char_id}_{chosen.char_id}_d{state.day}"
    if not any(f.fact_id == fact_id for f in state.facts):
        state.facts.append(
            StatementFact(
                fact_id=fact_id,
                speaker_id=visitor.char_id,
                subject_id=chosen.char_id,
                day=max(0, state.day - 1),
                half=2,
                ray=chosen.house_ray,
                location_type="specialist",
                summary=f"[{visitor.profession}: {visitor.name}] {info['label']} — касается {chosen.name}",
            )
        )
    return DialogueTurn(
        speaker_name=visitor.name,
        text=text,
        emotion="happy" if is_real else "neutral",
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )


def handle_gromov_yeast_topic(state: GameState, visitor: Character, topic_id: str) -> DialogueTurn:
    if visitor.layer2_faction == "cult":
        nerve = shift_composure(visitor, -16)
        note = f"[Реакция на закваску — {visitor.name}] Потупил взгляд и резко одёрнул рукав при упоминании живой опары."
        if note not in visitor.background_notes:
            visitor.background_notes.append(note)
        txt = (
            "Не повторяй эти слова в конторе! Люди болтают сдуру про старые голодные рецепты, "
            "а вы всякую ересь в протокол тащите!"
        )
        return DialogueTurn(
            speaker_name=visitor.name,
            text=txt,
            emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )
    if visitor.char_id in ("paramedic", "geneticist", "librarian") or visitor.player_relation >= 15:
        note = f"[Свидетельство о закваске — {visitor.name}] Сладковатый солод и прогорклое тепло в чуланах начались перед пропажей Громова."
        if note not in state.gromov_notes:
            state.gromov_notes.append(note)
        txt = (
            "Старики шептались, что в тридцать четвёртом хлеб ставили не на хмелю, а на сладком сусле из опарного подклета. "
            "Когда с просеки тянет тёплой сладостью — значит, чан уже растапливают."
        )
        return DialogueTurn(
            speaker_name=visitor.name,
            text=txt,
            emotion="afraid",
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )
    return DialogueTurn(
        speaker_name=visitor.name,
        text="Закваска... Я про такое только шёпот у колодца слышал(а), но вслух у нас это имя не поминают.",
        emotion="afraid",
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )


def handle_gromov_oven_topic(state: GameState, visitor: Character, topic_id: str) -> DialogueTurn:
    if visitor.layer2_faction == "cult":
        nerve = shift_composure(visitor, -18)
        note = f"[Реакция на печь 1934 г. — {visitor.name}] Побледнел и сжал кулаки при вопросе о старой мельнице."
        if note not in visitor.background_notes:
            visitor.background_notes.append(note)
        return DialogueTurn(
            speaker_name=visitor.name,
            text="Старая мельница давно обвалилась, там и досок целых нет! Нечего оперативникам по гнилым балкам лазить!",
            emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )
    ray_hint = (state.cult_site_index % 3) + 1
    dir_w = {1: "западной просеке", 2: "северной балке за фермой", 3: "восточному оврагу у болота"}[
        ray_hint
    ]
    note = f"[Наводка на печь 1934 г. — {visitor.name}] Дым с печным жаром замечали по {dir_w} (луч {ray_hint})."
    if note not in state.gromov_notes:
        state.gromov_notes.append(note)
    return DialogueTurn(
        speaker_name=visitor.name,
        text=(
            f"Если и осталась целая топка со старых времён — то по {dir_w} (луч {ray_hint}). "
            "По ночам там иногда тянет сухим печным паром без всякого ветра."
        ),
        emotion="afraid",
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )


def handle_mood_topic(
    state: GameState,
    visitor: Character,
    topic_id: str,
    first_time_this_visit: bool,
    *,
    has_rewarded_fn: Callable[[Character, str], bool],
    claim_reward_fn: Callable[[Character, str, bool], bool],
) -> DialogueTurn:
    reward_key = f"dlg_reward:mood:{visitor.char_id}:d{state.day}"
    if not first_time_this_visit or has_rewarded_fn(visitor, reward_key):
        if visitor.player_relation <= -20:
            repeat_txt = (
                "Я уже сказал(а), что думаю о ваших порядках. Не тяни резину, уполномоченный."
            )
            repeat_emo = "angry"
        elif visitor.nerve_state in ("shaken", "cracked"):
            repeat_txt = (
                "Всё в ушах гудит от этих разговоров... Задавай конкретный вопрос, не мучай душу."
            )
            repeat_emo = "afraid"
        else:
            repeat_txt = "Да мы только что перебрали все деревенские новости, начальник — за десять минут новых слухов не прибавилось."
            repeat_emo = "neutral"
        return DialogueTurn(
            speaker_name=visitor.name,
            text=repeat_txt,
            emotion=repeat_emo,
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )

    claim_reward_fn(visitor, reward_key, True)
    if visitor.last_quip_day != state.day:
        visitor.last_quip_day = state.day
        if visitor.player_relation >= -20:
            visitor.player_relation = clamp(visitor.player_relation + 4)
    dom_f = get_dominant_faction(state)
    dom_hostile = bool(dom_f and is_faction_hostile(state, dom_f))
    flags = ensure_memory_flags(visitor)
    used_quips = {f[5:] for f in flags if f.startswith("quip:")}
    q_text, q_emo = get_contextual_quip(
        visitor.char_id,
        visitor.player_relation,
        visitor.layer1_faction,
        dom_f,
        dom_hostile,
        state.day,
        len(visitor.background_notes),
        act=getattr(state, "act", 1),
        ritual_progress=state.ritual_progress,
        used_quips=used_quips,
    )
    q_marker = f"quip:{q_text}"
    if q_marker not in flags:
        flags.append(q_marker)
    return DialogueTurn(
        speaker_name=visitor.name,
        text=q_text,
        emotion=q_emo,
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )


def handle_followup_topic(
    state: GameState,
    v: Character,
    topic_id: str,
    first_this_visit: bool,
    *,
    has_rewarded_fn: Callable[[Character, str], bool],
    active_branches: dict[str, dict],
) -> DialogueTurn:
    """Живой контекстный разговор, реагирующий на нервы, близких в беде и события акта."""
    reward_key = f"dlg_reward:followup:{v.char_id}:d{state.day}"
    if has_rewarded_fn(v, reward_key) or not first_this_visit:
        return DialogueTurn(
            speaker_name=v.name,
            text="На сегодня мы с вами уже все новости перебрали. Есть конкретная улика или вопрос по ночной смене?",
            emotion="neutral" if v.player_relation >= -10 else "angry",
            speaker_id=v.char_id,
            topic_id=topic_id,
            completed=True,
        )

    trouble_peer = find_close_in_trouble(state, v)
    if trouble_peer:
        status_word = (
            "под замком в КПЗ"
            if trouble_peer.in_kpz
            else ("изгнан(а) из посёлка" if trouble_peer.exiled else "погиб(ла)")
        )
        active_branches[v.char_id] = {
            "kind": "followup_peer",
            "peer": trouble_peer,
            "reward_key": reward_key,
        }
        choices = [
            DialogueChoice(
                "fu_peer_soft",
                f"Объяснить: «Без проверки {trouble_peer.name.split()[0]} нельзя»",
                tone="empathy",
                cost=0,
            ),
            DialogueChoice(
                "fu_peer_hard", "Отрезать: «Перед законом все равны»", tone="press", cost=0
            ),
        ]
        return DialogueTurn(
            speaker_name=v.name,
            text=f"Слушай, начальник... {trouble_peer.name} сейчас {status_word}. По посёлку уже шепчутся — ты правда думаешь, что бьёшь по тем людям?",
            emotion="angry" if v.player_relation < 15 else "afraid",
            choices=choices,
            speaker_id=v.char_id,
            topic_id=topic_id,
        )

    if v.nerve_state in ("shaken", "cracked"):
        active_branches[v.char_id] = {"kind": "followup_nerve", "reward_key": reward_key}
        choices = [
            DialogueChoice("fu_calm", "Налить воды: «Выдохни, я не палач»", tone="empathy", cost=0),
            DialogueChoice(
                "fu_push", "Надавить: «Дрожишь? Значит, есть что скрывать»", tone="press", cost=0
            ),
        ]
        return DialogueTurn(
            speaker_name=v.name,
            text="Да чего ты смотришь так пристально?! У меня и так от этих ночных теней руки не слушаются...",
            emotion="afraid",
            choices=choices,
            speaker_id=v.char_id,
            topic_id=topic_id,
        )

    active_branches[v.char_id] = {"kind": "followup_act", "reward_key": reward_key}
    choices = [
        DialogueChoice(
            "fu_act_ally",
            "«Нужны глаза и уши тех, кто хочет дожить до весны»",
            tone="empathy",
            cost=0,
        ),
        DialogueChoice(
            "fu_act_order", "«Хватит слухов — называй имена и время»", tone="probe", cost=0
        ),
    ]
    if state.act >= 3:
        prompt = (
            "В воздухе над посёлком второй день стоит приторный дух палёного сахара и сырой муки, "
            "а у колодца по утрам люди стоят молча, глядя на просеку. Все понимают, что развязка у мельницы близко."
        )
    elif state.act == 2:
        prompt = (
            "После слухов о сладковатом привкусе во рту, пропавшей муке со дна ларей и заученных улыбках "
            "в «Заре-12» никто никому больше на слово не верит."
        )
    else:
        prompt = (
            "Пока дорога на район размыта, посёлок живёт шёпотом. Люди порой повторяют чужие слова слово в слово, "
            "будто их кто-то накрутил с вечера."
        )
    return DialogueTurn(
        speaker_name=v.name,
        text=prompt,
        emotion="afraid" if state.act >= 2 else "neutral",
        choices=choices,
        speaker_id=v.char_id,
        topic_id=topic_id,
    )


def present_lead_to_visitor(state: GameState, visitor: Character, lead_id: str) -> DialogueTurn:
    """Предъявление предметной зацепки посетителю для уточнения деталей и проверки алиби/культа."""
    lead = state.leads.get(lead_id)
    if not lead or not lead.discovered:
        return DialogueTurn(
            speaker_name=visitor.name, text="(Такой зацепки в деле пока нет.)", emotion="neutral"
        )

    if visitor.can_verify_clues or lead.owner_id == visitor.char_id:
        was_verified = lead.verified
        lead.verified = True
        if lead.lead_id == "lead_film_paramedic" and state.known_cult_site_ray == 0:
            ray = (state.cult_site_index % 3) + 1
            if not was_verified:
                state.sector_sightings[ray] = state.sector_sightings.get(ray, 0) + 1
            note = f"[Разбор плёнки «Свема-64»] На снимке виден проём с датой 1934 и направление тропы (сектор ~луч {ray})."
            if note not in state.gromov_notes:
                state.gromov_notes.append(note)
            if state.sector_sightings.get(ray, 0) >= 2:
                state.known_cult_site_ray = ray
            return DialogueTurn(
                speaker_name=visitor.name,
                text=(
                    "Погляди на край негатива: дата «1934» на кирпичном своде и тропа уходит к низине! "
                    "Теперь ясно, куда именно ушёл Громов перед исчезновением."
                ),
                emotion="happy",
            )
        if lead.lead_id == "lead_notebooks_1934":
            note = (
                "[Тетради 1934] Под сгоревшей мельницей есть дымоходный лаз в обход засова погреба."
            )
            if note not in state.gromov_notes:
                state.gromov_notes.append(note)
            return DialogueTurn(
                speaker_name=visitor.name,
                text="По старому плану дымоход идёт вдоль оврага — через него можно зайти в погреб незаметно!",
                emotion="happy",
            )
        return DialogueTurn(
            speaker_name=visitor.name,
            text=f"Подтверждаю по деталям «{lead.title}»: {lead.description}",
            emotion="happy",
        )

    if visitor.layer2_faction == "cult":
        flags = ensure_memory_flags(visitor)
        lead_flag = f"lead_shown:{lead_id}"
        if lead_flag not in flags:
            flags.append(lead_flag)
            nerve = shift_composure(visitor, -16)
            visitor.player_relation = clamp(visitor.player_relation - 8)
            extra = (
                " (Заметно побледнел и сжал пальцы на краю окна.)"
                if nerve in ("shaken", "cracked")
                else ""
            )
            return DialogueTurn(
                speaker_name=visitor.name,
                text=f"Откуда у вас эта бумага?.. Я к этому отношения не имею и ничего о том вечере не знаю!{extra}",
                emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
            )
        return DialogueTurn(
            speaker_name=visitor.name,
            text="Вы мне уже показывали эту бумажку! Сказал же — ничего о том вечере не знаю!",
            emotion="angry",
        )

    return DialogueTurn(
        speaker_name=visitor.name,
        text=f"Слышал краем уха про «{lead.title}», но подробности лучше уточнить у того, кто с этим связан.",
        emotion="neutral",
    )


# Досье-сцены культовиков: культ назначается генератором случайно (layer2_faction == "cult"),
# поэтому сцены привязаны к роли, а не к char_id. Роли задаёт core/world/generator.py.
CULT_DOSSIERS: dict[str, dict[str, str]] = {
    "Глава Культа": {
        "scene": (
            "«Хлеб — это не еда, товарищ уполномоченный. Хлеб — это договор. В тридцать четвёртом "
            "здесь уже пробовали жить без договора — и половина ушла за околицу в болота. Я только возвращаю "
            "долг, понимаете? Мука со дна ларей не пропадает, свечи не просто так тянут к мельнице...» "
            "(Смотрит вам прямо в глаза и не спешит; руки чистые — слишком чистые для человека, "
            "который «не причастен».)"
        ),
        "followup": (
            "«Вы всё ещё ищете вора, начальник? А я говорю вам: ищите того, кто помнит вкус того хлеба. "
            "Ваш предшественник тоже искал — до восьмого октября.»"
        ),
    },
    "Брат Колобок": {
        "scene": (
            "«Я не сектант, я при деле! Свечи — это Заказ, поняли? Мне сказали принести — я принёс. "
            "Кто сказал — не скажу, мне с семьёй тут жить. Но учтите: тот, кто мне заказал, шёпотом "
            "говорит так, что все слушаются. Его слово для меня — как приказ по совхозу.» "
            "«И вы бы, начальник, на северную просеку вечером не ходили. Там теперь хлеб пекут — и не для всех.»"
        ),
        "followup": (
            "«Больше ничего не скажу. Хоть в КПЗ — слово дороже страха. Но вы углём у мельницы поищите: "
            "там, где топчутся, хлеб не пахнет. Запомнили? Всё, я молчу.»"
        ),
    },
    "Младший брат": {
        "scene": (
            "«Я... я только свечи носил(а)! Мне обещали, что мать вылечат, болтушкой этой сладкой... "
            "Я не знал(а), что там внутри было! А когда у печи поют, у меня зубы ломит и в глазах мука. "
            "Заберите меня в КПЗ, а? Только не оставляйте одного — они за теми, кто болтал, приходят.»"
        ),
        "followup": (
            "«Глава сказал: кто проговорится, у того в пятницу имя в корке запекут. Вы меня защитите, а? "
            "Я вам дорогу к печи покажу, только... только не ночью одного отпускайте.»"
        ),
    },
}


def handle_cult_dossier_topic(
    state: GameState, visitor: Character, topic_id: str
) -> DialogueTurn | None:
    """Досье-сцена культовика: фирменная сцена по роли культа, одноразовая, далее — короткое эхо."""
    if visitor.layer2_faction != "cult":
        return None
    dossier = CULT_DOSSIERS.get(visitor.layer2_role)
    if not dossier:
        return None
    flags = ensure_memory_flags(visitor)
    seen_key = f"cult_dossier:{visitor.char_id}"
    if seen_key in flags:
        ritual = int(getattr(state, "ritual_progress", 0))
        if ritual >= 75:
            txt = dossier["followup"] + " ...Печь уже гудит, слышите? Уже почти."
            emo = "happy" if visitor.nerve_state != "cracked" else "afraid"
        else:
            txt = dossier["followup"]
            emo = "afraid" if visitor.nerve_state in ("shaken", "cracked") else "neutral"
        return DialogueTurn(
            speaker_name=visitor.name,
            text=txt,
            emotion=emo,
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )
    flags.append(seen_key)
    return DialogueTurn(
        speaker_name=visitor.name,
        text=dossier["scene"],
        emotion="afraid" if visitor.layer2_role == "Младший брат" else "neutral",
        speaker_id=visitor.char_id,
        topic_id=topic_id,
    )
