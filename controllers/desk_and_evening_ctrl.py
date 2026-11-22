from typing import Optional
from core.entities import GameState
from core.event_bus import EventBus
from core.rules import check_facts_contradiction, clamp, shift_faction_relation
from data.db_manager import DatabaseManager
from data.dialogue_db import HAYLOFT_ATMOSPHERE, HAYLOFT_SCENES


class DeskAndEveningController:
    """Управляет столом дежурного, сверкой блокнота, сеновалом, наградой за записку и киллером"""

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
        elif "phone" in key:
            self.bus.publish("OPEN_OVERLAY", overlay="phone")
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
            clue_id = f"contradiction_{subj.char_id}_d{self.state.day}"
            if clue_id not in self.state.clues:
                from core.entities import Clue
                cat = "explicit_cult" if subj.layer2_faction == "cult" else "clan_secret"
                self.state.clues[clue_id] = Clue(
                    clue_id=clue_id,
                    target_id=subj.char_id,
                    category=cat,
                    title=f"Ложное алиби: {subj.name}",
                    description=f"Пойман на лжи: «{f1.summary}» против «{f2.summary}».",
                    discovered_by_player=True,
                )
            self.bus.publish("CONTRADICTION_FOUND", subject_id=subj.char_id, clue_id=clue_id)
            return True

        self.bus.publish("SYSTEM_MSG", text="Эти две записи не противоречат друг другу.")
        return False

    def set_detective_order(
        self, agent_id: str, half: int, action: str, target_id: str, lethal: bool = False
    ) -> bool:
        agent = self.state.detectives.get(agent_id)
        if not agent or not agent.alive or half not in (1, 2):
            return False
        agent.orders[half] = {"action": action, "target_id": target_id, "lethal": lethal}
        self.bus.publish("DETECTIVE_ORDER_SET", agent_id=agent_id, half=half, action=action, target_id=target_id)
        return True

    def buy_in_shop(self, item_name: str) -> bool:
        if self.state.vodka <= 0:
            return False
        self.state.vodka -= 1
        if item_name == "Патроны":
            self.state.bullets += 2
        else:
            self.state.gifts.append(item_name)
        self.bus.publish("SHOP_PURCHASED", item=item_name, vodka_left=self.state.vodka)
        return True

    def go_to_hayloft(self, target_id: str) -> Optional[str]:
        """Возвращает текст атмосферной сцены на сеновале + раскрытый секрет, или None если недоступно"""
        target = self.state.characters.get(target_id)
        if not target or not target.alive or target.gender != "F":
            return None
        if target.flirt_count >= 3 and target.player_relation >= 70:
            target.player_relation = 100
            self.state.achievements_unlocked.add("hayloft_romance")
            self.db.unlock_achievement(
                "hayloft_romance",
                "Свидание на сеновале",
                f"Завоевал сердце жительницы: {target.name}.",
            )
            scene_intro = HAYLOFT_SCENES.get(
                target.char_id, "Тёплая ночь на сеновале под звёздным небом совхоза..."
            )

            # Избранница либо намекает на культиста, либо — атмосферная реплика.
            # Никаких «своих тривиальных секретов» (про собак, молоко и т.п.).
            cultist = next(
                (c for c in self.state.characters.values() if c.alive and c.layer2_faction == "cult"),
                None,
            )
            if cultist:
                secret_tip = (
                    f"«Берегись, милый... Я видела, как {cultist.name} ночью "
                    f"прятал ритуальную утварь в лесу!»"
                )
            else:
                secret_tip = HAYLOFT_ATMOSPHERE[self.state.day % len(HAYLOFT_ATMOSPHERE)]

            full_scene = f"{scene_intro}\n\n{secret_tip}"
            self.bus.publish("HAYLOFT_ACHIEVEMENT", char_id=target.char_id)
            return full_scene
        return None

    def hire_psycho_killer(self, target_id: str) -> bool:
        target = self.state.characters.get(target_id)
        if not target or not target.alive or target.exiled:
            return False
        killer = next(
            (c for c in self.state.characters.values() if c.can_be_hired_as_killer() and c.char_id != target_id),
            None,
        )
        if not killer:
            return False
        target.alive = False
        self.bus.publish("PSYCHO_ASSASSINATION", killer_name=killer.name, target_name=target.name)
        return True

    def check_anonymous_note_completion(self) -> Optional[str]:
        """Проверяет выполнение анонимной записки, начисляет награду и возвращает текст благодарности"""
        note = self.state.active_note
        if not note or note.completed:
            return None

        target = self.state.characters.get(note.target_id)
        if not target:
            return None

        done = False
        if note.action_type == "arrest_kpz" and target.in_kpz:
            done = True
        elif note.action_type == "search_home" and any(c.discovered_by_player for c in target.home_clues):
            done = True

        if done:
            note.completed = True
            shift_faction_relation(self.state, note.sender_faction, +18)
            self.state.vodka += 1
            faction_names = {
                "moonshiners": "Самогонщики",
                "intelligentsia": "Кружок интеллигенции",
                "cult": "Тайные доброжелатели",
            }
            fname = faction_names.get(note.sender_faction, "Доброжелатели")
            reward_msg = (
                f"ОТВЕТ НА ЗАПИСКУ ({fname}): «Слово держишь, начальник! "
                f"Оставили у порога бутылку первача и замолвим за тебя словечко на Совете»."
            )
            self.state.night_log.insert(0, reward_msg)
            self.bus.publish("NOTE_COMPLETED", faction=note.sender_faction)
            return reward_msg
        return None