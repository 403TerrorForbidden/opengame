from core.entities import Clue, GameState
from core.event_bus import EventBus
from core.rules import (
    check_facts_contradiction,
    get_dominant_faction,
    is_faction_hostile,
    shift_faction_relation,
)
from core.rules.key_access import grant_key_if_trusted
from data.db_manager import DatabaseManager
from data.dialogue_db import HAYLOFT_ATMOSPHERE, HAYLOFT_SCENES


class DeskAndEveningController:
    """Управляет столом дежурного, сверкой блокнота, сеновалом, анонимкой и Психом."""

    def __init__(self, bus: EventBus, state: GameState, db: DatabaseManager):
        self.bus = bus
        self.state = state
        self.db = db

    def on_desk_prop_clicked(self, prop_name: str) -> None:
        key = prop_name.lower()
        if "map" in key:
            self.bus.publish("OPEN_OVERLAY", overlay="map")
        elif "book" in key or "notebook" in key:
            self.bus.publish("OPEN_OVERLAY", overlay="notebook")
        elif "note" in key:
            self.bus.publish("OPEN_OVERLAY", overlay="note")
        elif "phone" in key:
            self.bus.publish("OPEN_OVERLAY", overlay="phone")
        elif "bullet" in key or "ammo" in key:
            self.bus.publish(
                "SYSTEM_MSG",
                text=(
                    f"Боекомплект нагана: осталось {self.state.bullets} патр. "
                    "(пополнить можно вечером в сельпо за 2 бутылки водки)."
                ),
            )
        elif "gun" in key or "revolver" in key:
            self.state.revolver_drawn = not self.state.revolver_drawn
            self.bus.publish("TOGGLE_REVOLVER", drawn=self.state.revolver_drawn)

    def compare_notebook_facts(self, fact_id_1: str, fact_id_2: str) -> bool:
        f1 = next((f for f in self.state.facts if f.fact_id == fact_id_1), None)
        f2 = next((f for f in self.state.facts if f.fact_id == fact_id_2), None)
        if not f1 or not f2 or f1.fact_id == f2.fact_id:
            return False

        if check_facts_contradiction(f1, f2):
            subj = self.state.characters.get(f1.subject_id)
            if not subj:
                return False
            self.state.contradiction_targets.add(subj.char_id)
            clue_id = f"contradiction_{subj.char_id}_d{self.state.day}_h{f1.half}"
            if clue_id not in self.state.clues:
                # НЕ спойлерим фракцию/культ в категории улики! Выдаём нейтральный рапорт противоречия.
                self.state.clues[clue_id] = Clue(
                    clue_id=clue_id,
                    target_id=subj.char_id,
                    category="contradiction",
                    title=f"Противоречие в показаниях: {subj.name}",
                    description=f"Нестыковка: «{f1.summary}» против «{f2.summary}».",
                    inspect_detail="Предъявите рапорт на допросе или шантажируйте жителя, чтобы узнать, что он скрывает.",
                    discovered_by_player=True,
                )
            self.bus.publish("CONTRADICTION_FOUND", subject_id=subj.char_id, clue_id=clue_id)
            return True

        self.bus.publish("SYSTEM_MSG", text="Эти две записи не противоречат друг другу.")
        return False

    def set_player_tag(self, char_id: str, tag: str) -> bool:
        ch = self.state.characters.get(char_id)
        if not ch:
            return False
        if tag not in ("", "suspect", "cleared", "cult"):
            return False
        ch.player_tag = tag
        self.bus.publish("CASE_TAG_UPDATED", char_id=char_id, tag=tag)
        return True

    def set_detective_order(
        self, agent_id: str, half: int, action: str, target_id: str, lethal: bool = False
    ) -> bool:
        agent = self.state.detectives.get(agent_id)
        if not agent or not agent.alive or half not in (1, 2):
            return False
        agent.orders.clear()
        agent.orders[half] = {"action": action, "target_id": target_id, "lethal": lethal}
        self.bus.publish(
            "DETECTIVE_ORDER_SET", agent_id=agent_id, half=half, action=action, target_id=target_id
        )
        return True

    def buy_in_shop(self, item_name: str) -> bool:
        ok, _ = self.buy_in_shop_detailed(item_name)
        return ok

    def get_ammo_cost(self) -> int:
        from data.config_loader import get_game_config

        bal = get_game_config().get("balance", {})
        base_cost = int(bal.get("ammo_cost_base", 2))
        hostile_cost = int(bal.get("ammo_cost_hostile", 3))
        dom = get_dominant_faction(self.state)
        if dom == "moonshiners" and is_faction_hostile(self.state, "moonshiners"):
            return hostile_cost
        return base_cost

    def buy_in_shop_detailed(self, item_name: str) -> tuple[bool, str]:
        if item_name == "Патроны":
            if self.state.ammo_bought_tonight:
                return False, "За вечер по блату можно достать только 1 патрон!"
            cost = self.get_ammo_cost()
            from data.config_loader import get_game_config

            base_cost = int(get_game_config().get("balance", {}).get("ammo_cost_base", 2))
            if self.state.vodka < cost:
                extra_msg = " (самогонщики взвинтили цену)" if cost > base_cost else ""
                return False, f"Для обмена на 1 патрон требуется {cost} бутылки водки{extra_msg}!"
            self.state.vodka -= cost
            self.state.bullets += 1
            self.state.ammo_bought_tonight = True
            self.bus.publish("SHOP_PURCHASED", item=item_name, vodka_left=self.state.vodka)
            return True, f"Раздобыт +1 патрон к нагану (всего: {self.state.bullets})."

        if self.state.vodka <= 0:
            return False, "Нет водки для обмена в сельпо!"
        self.state.vodka -= 1
        self.state.gifts.append(item_name)
        self.bus.publish("SHOP_PURCHASED", item=item_name, vodka_left=self.state.vodka)
        return True, f"Приобретено в сельпо: {item_name}."

    def go_to_hayloft(self, target_id: str) -> str | None:
        if self.state.hayloft_visited_tonight:
            return None
        target = self.state.characters.get(target_id)
        if not target or not target.alive or target.exiled or target.in_kpz or target.gender != "F":
            return None
        if target.flirt_count >= 3 and target.player_relation >= 60:
            self.state.hayloft_visited_tonight = True
            if not hasattr(target, "memory_flags") or target.memory_flags is None:
                target.memory_flags = []
            first_visit = "hayloft_visited" not in target.memory_flags
            if first_visit:
                target.memory_flags.append("hayloft_visited")
                target.player_relation = 100
                grant_key_if_trusted(target)
            self.state.achievements_unlocked.add("hayloft_romance")
            self.db.unlock_achievement(
                "hayloft_romance",
                "Свидание на сеновале",
                f"Завоевал сердце жительницы: {target.name}.",
            )
            scene_intro = HAYLOFT_SCENES.get(
                target.char_id, "Тёплая ночь на сеновале под звёздным небом совхоза..."
            )

            cultist = next(
                (
                    c
                    for c in self.state.characters.values()
                    if c.alive
                    and not c.exiled
                    and c.layer2_faction == "cult"
                    and c.char_id != target.char_id
                ),
                None,
            )
            if target.layer2_faction == "cult" and first_visit:
                secret_tip = (
                    "«Не думай дурного, милый... Сейчас в посёлке все сами не свои, держись поближе ко мне и не лезь ночью в лес».\n"
                    "(Она тихо сунула тебе в карман запасной ключ от своей избы, переводя разговор в сторону от просеки.)"
                )
            elif cultist and first_visit:
                secret_tip = (
                    f"«Берегись, милый... Мне показалось, что {cultist.name} в последнее время "
                    f"по ночам пробирается к лесной просеке. Проверь, ради меня...»\n"
                    f"(Она также сунула тебе в карман запасной ключ от своей избы.)"
                )
            else:
                secret_tip = HAYLOFT_ATMOSPHERE[self.state.day % len(HAYLOFT_ATMOSPHERE)]

            full_scene = f"{scene_intro}\n\n{secret_tip}"
            self.bus.publish("HAYLOFT_ACHIEVEMENT", char_id=target.char_id)
            return full_scene
        return None

    def hire_psycho_killer(self, target_id: str) -> tuple[bool, str]:
        if not self.state.psycho_contact_unlocked:
            return False, "Вы ещё не нашли в посёлке человека, готового пойти на тайное убийство."
        if self.state.vodka <= 0:
            return False, "Нужна 1 бутылка водки, чтобы закрепить уговор."
        target = self.state.characters.get(target_id)
        if not target or not target.alive or target.exiled:
            return False, "Цель недоступна."
        killer = next(
            (
                c
                for c in self.state.characters.values()
                if c.can_be_hired_as_killer() and c.char_id != target_id
            ),
            None,
        )
        if not killer:
            return False, "Ваш контакт сейчас недоступен (погиб, в КПЗ или отвернулся от вас)."

        if not hasattr(killer, "memory_flags") or killer.memory_flags is None:
            killer.memory_flags = []
        used_kills = [f for f in killer.memory_flags if f.startswith("psycho_kill:")]
        if len(used_kills) >= 2:
            return (
                False,
                "Контакт отказывается брать новый заказ — в посёлке уже слишком неспокойно после прежних расправ.",
            )

        killer.memory_flags.append(f"psycho_kill:{target_id}")
        self.state.psycho_blackmail_stage = (
            int(getattr(self.state, "psycho_blackmail_stage", 0)) + 1
        )
        self.state.vodka -= 1
        target.alive = False
        if target.layer2_faction != "cult":
            self.state.village_anger = min(100, self.state.village_anger + 15)
            self.state.unjustified_victims.append(target.name)
            self.state.night_log.insert(
                0,
                f"ТРЕВОГА: В сумерках в проулке найдено тело {target.name}. По деревне поползли страшные слухи.",
            )
        else:
            self.state.village_anger = min(100, self.state.village_anger + 6)
            self.state.night_log.insert(
                0,
                f"Ночной инцидент: {target.name} найден(а) мёртвым(ой) у лесной тропы. Посёлок притих в тревоге.",
            )

        if len(used_kills) + 1 >= 2:
            self.state.gromov_notes.append(
                f"[Тайная сделка] После второго устранения ({target.name}) ваш контакт начал открыто намекать, что держит вас на крючке."
            )

        self.bus.publish("PSYCHO_ASSASSINATION", killer_name=killer.name, target_name=target.name)
        self.bus.publish(
            "CULTIST_ELIMINATED", char_id=target.char_id, was_cult=(target.layer2_faction == "cult")
        )
        return True, f"Тайный союзник устранил {target.name} в сумерках."

    def check_anonymous_note_completion(self) -> str | None:
        note = self.state.active_note
        if not note or note.completed:
            return None

        target = self.state.characters.get(note.target_id)
        if not target:
            return None

        done = False
        if (
            note.action_type == "arrest_kpz"
            and target.in_kpz
            or note.action_type == "search_home"
            and any(c.discovered_by_player for c in target.home_clues)
        ):
            done = True

        if done:
            note.completed = True
            shift_faction_relation(self.state, note.sender_faction, +18)
            if note.sender_faction in ("moonshiners", "intelligentsia"):
                cur_inf = self.state.faction_influence.get(note.sender_faction, 0)
                self.state.faction_influence[note.sender_faction] = min(100, cur_inf + 15)
            self.state.vodka += 1
            faction_names = {
                "moonshiners": "Самогонщики",
                "intelligentsia": "Кружок интеллигенции",
                "cult": "Тайные доброжелатели",
            }
            fname = faction_names.get(note.sender_faction, "Доброжелатели")
            if note.sender_faction in ("moonshiners", "intelligentsia"):
                lev = f"{fname} усилились в Совете после вашего содействия по {target.name}."
                if lev not in self.state.council_leverage_notes:
                    self.state.council_leverage_notes.append(lev)
            reward_msg = (
                f"ОТВЕТ НА ЗАПИСКУ ({fname}): «Слово держишь, начальник! "
                f"Оставили у порога бутылку первача и замолвим за тебя словечко на Совете»."
            )
            self.state.night_log.insert(0, reward_msg)
            self.state.last_note_reply = reward_msg
            self.state.last_note_reply_day = self.state.day
            self.bus.publish("NOTE_COMPLETED", faction=note.sender_faction)
            return reward_msg
        return None
