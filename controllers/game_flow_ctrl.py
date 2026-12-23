from core.entities import GameState
from core.event_bus import EventBus
from core.gender import gender_form
from core.generator import create_new_game
from core.night.crises import ignore_pending_crisis
from core.night_sim import resolve_night_phase
from core.rules import (
    check_council_standing,
    clamp,
    compute_village_epilogue,
    get_living_residents,
    mark_faction_quarrel,
    shift_faction_relation,
)
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository


class GameFlowController:
    """Смены фаз без искусственного 5-дневного лимита: intro → morning_report → morning_council → day_duty → evening → ending."""

    def __init__(self, bus: EventBus, repo: SceneRepository, db: DatabaseManager):
        self.bus = bus
        self.repo = repo
        self.db = db
        self.state: GameState | None = None
        self.bus.subscribe("CULTIST_ELIMINATED", self._on_cultist_eliminated)

    def _on_cultist_eliminated(self, ev) -> None:
        if ev.payload.get("was_cult"):
            self._check_win_loss_conditions()

    @staticmethod
    def _clear_dialogue_state(state: GameState) -> None:
        state.current_visitor_id = ""
        state.current_dialogue = None
        state.dialogue_engine_state = {}

    def start_new_game(
        self, skip_intro: bool = False, *, publish_phase: bool = True
    ) -> GameState:
        map_objs = self.repo.get_map_objects()
        self.state = create_new_game(map_objects=map_objs)
        self.state.phase = "morning_report" if skip_intro else "intro"
        self.db.save_game(self.state)
        if publish_phase:
            self.bus.publish("PHASE_CHANGED", phase=self.state.phase, day=self.state.day)
        return self.state

    def finish_intro(self) -> None:
        if not self.state:
            return
        self.state.phase = "morning_report"
        self.db.save_game(self.state)
        self.bus.publish("PHASE_CHANGED", phase=self.state.phase, day=self.state.day)

    def finish_morning_report(self) -> None:
        if not self.state:
            return
        self.state.phase = "morning_council"
        self.bus.publish("PHASE_CHANGED", phase=self.state.phase, day=self.state.day)

    def load_saved_game(
        self, slot_id: int = 1, *, publish_phase: bool = True
    ) -> GameState | None:
        loaded = self.db.load_game(slot_id=slot_id)
        if loaded:
            self.state = loaded
            if publish_phase:
                self.bus.publish("PHASE_CHANGED", phase=self.state.phase, day=self.state.day)
        return loaded

    def proceed_to_day_duty(self) -> None:
        if not self.state:
            return
        standing = check_council_standing(self.state)
        if standing["game_over_shame"]:
            ousted = standing.get("ousted_by_faction")
            if ousted == "moonshiners":
                msg = (
                    "Вы сами возвысили самогонщиков в Совете, а затем пошли против них. "
                    "Захваченный ими Совет 2/3 голосов потребовал вашего немедленного отстранения!"
                )
            elif ousted == "intelligentsia":
                msg = (
                    "Интеллигенция захватила большинство в Совете вашими руками и, после конфликта с вами, "
                    "2/3 голосов добилась вашего немедленного отстранения!"
                )
            else:
                msg = "Совет деревни 2/3 голосов потребовал вашего немедленного отстранения."
            self._finish_game("defeat_council_shame", msg)
            return
        self._clear_dialogue_state(self.state)
        self.state.phase = "day_duty"
        self.bus.publish("PHASE_CHANGED", phase="day_duty", day=self.state.day)

    def council_exile_resident(self, target_id: str) -> bool:
        if not self.state:
            return False
        standing = check_council_standing(self.state)
        target = self.state.characters.get(target_id)
        if not standing["can_exile"] or not target or not target.alive or target.exiled:
            return False

        target.exiled = True
        self.state.council_exile_used = True
        if target.layer2_faction != "cult":
            self.state.village_anger = min(100, self.state.village_anger + 25)
            self.state.unjustified_victims.append(target.name)
            shift_faction_relation(self.state, target.layer1_faction, -15)
            mark_faction_quarrel(self.state, target, severity=2)
            self.state.council_feedback = (
                f"Решением Совета "
                f"{gender_form(target, 'изгнан', 'изгнана')} {target.name}. "
                "В деревне шепчутся, что ошибка дорого обойдётся."
            )
        else:
            self.state.council_feedback = (
                f"Решением Совета сектант {target.name} "
                f"{gender_form(target, 'выдворен', 'выдворена')} за околицу под конвоем."
            )

        if not self._check_win_loss_conditions():
            self.bus.publish("RESIDENT_EXILED", target_id=target_id)
        return True

    def present_cult_clue_to_council(self, clue_id: str) -> bool:
        """Предъявление улики Совету. Публикует COUNCIL_CLUE_REJECTED при подделке / COUNCIL_CLUE_PRESENTED при успехе."""
        if not self.state:
            return False
        clue = self.state.clues.get(clue_id)
        if not clue or not clue.discovered_by_player or clue.category != "explicit_cult":
            return False

        if not hasattr(self.state, "presented_council_clues"):
            self.state.presented_council_clues = set()
        if clue_id in self.state.presented_council_clues:
            msg = "Эта улика уже приобщена к протоколу Совета — повторно расклад она не изменит."
            self.state.council_feedback = msg
            return False

        target = self.state.characters.get(clue.target_id)
        if not target:
            return False

        is_fake = clue.is_planted or (clue.verified_by_archivist is False)
        if is_fake:
            self.state.presented_council_clues.add(clue_id)
            self.state.village_anger = min(100, self.state.village_anger + 15)
            for c in get_living_residents(self.state):
                c.player_relation = clamp(c.player_relation - 10)
            msg = f"ФАЛЬШИВКА! Совет распознал подделку против {target.name} — доверие к следствию резко упало."
            self.state.council_feedback = msg
            self.bus.publish(
                "COUNCIL_CLUE_REJECTED",
                target_id=target.char_id,
                clue_id=clue_id,
                target_name=target.name,
                message=msg,
            )
            self._check_win_loss_conditions()
            return False

        self.state.presented_council_clues.add(clue_id)
        self.state.proven_cult_ids.add(target.char_id)
        target.player_relation = clamp(target.player_relation - 60)
        for c in get_living_residents(self.state):
            if c.char_id != target.char_id and c.layer2_faction != "cult":
                c.player_relation = clamp(c.player_relation + 12)

        msg = (
            f"УЛИКА ПРИНЯТА СОВЕТОМ! {target.name} "
            f"{gender_form(target, 'лишён', 'лишена')} доверия односельчан."
        )
        self.state.council_feedback = msg
        self.bus.publish(
            "COUNCIL_CLUE_PRESENTED",
            target_id=target.char_id,
            clue_id=clue_id,
            target_name=target.name,
            message=msg,
        )
        return True

    def proceed_to_evening(self) -> None:
        if not self.state:
            return
        if self._check_win_loss_conditions():
            return
        self._clear_dialogue_state(self.state)
        self.state.phase = "evening"
        self.db.save_game(self.state)
        self.bus.publish("PHASE_CHANGED", phase="evening", day=self.state.day)

    def run_night_and_next_morning(self) -> list[str]:
        if not self.state:
            return []
        crisis_result = ignore_pending_crisis(self.state)
        logs = resolve_night_phase(self.state)
        if crisis_result:
            line = f"КРИЗИС ПРОИГНОРИРОВАН: {crisis_result}"
            logs.insert(0, line)
            if self.state.night_log is not logs:
                self.state.night_log.insert(0, line)
        if self._check_win_loss_conditions():
            return logs

        # Сброс дневных лимитов вызовов на новый день
        self.state.calls_used_today = 0
        self.state.calls_left_today = 6
        self.state.call_queue.clear()
        self._clear_dialogue_state(self.state)

        self.db.save_game(self.state)
        self.bus.publish("PHASE_CHANGED", phase="morning_report", day=self.state.day)
        return logs

    def _check_win_loss_conditions(self) -> bool:
        if not self.state or self.state.phase == "ending":
            return False
        living = get_living_residents(self.state)
        cult_alive = [c for c in living if c.layer2_faction == "cult"]

        if len(cult_alive) == 0:
            if len(self.state.unjustified_victims) >= 2:
                self._finish_game(
                    "victory_bloody_purge",
                    "Ячейка Культа уничтожена, тайна печи и живой закваски вскрыта, но ценой бессудных расправ. "
                    "Районная комиссия возбудила дело о превышении полномочий.",
                )
            elif self.state.ritual_progress < 75 and len(self.state.unjustified_victims) == 0:
                self._finish_game(
                    "victory_cult_destroyed_gromov_saved",
                    "Все трое фанатиков обезврежены! В погребе при мельнице открылась жуткая правда: Громова "
                    "опаивали сладкой болтушкой со спорыньёй, готовя из него живую закваску для Первого Хлеба. "
                    "Вы успели погасить печь и вытащить лейтенанта живым.",
                )
            else:
                self._finish_game(
                    "victory_cult_destroyed",
                    "Все трое фанатиков Культа Колобка обезврежены! Вы вовремя потушили печь, не дав сектантам "
                    "пустить истощённого Громова на живую закваску для обряда. Посёлок спасён.",
                )
            return True

        if self.state.ritual_progress >= self.state.ritual_max:
            self._finish_game(
                "defeat_ritual_complete",
                "Культ Колобка завершил обряд Первого Хлеба до заморозков, обратив Громова в живую закваску "
                "в потайном чане под сводом мельницы. Посёлок «Заря-12» погрузился во тьму.",
            )
            return True

        if self.state.village_anger >= 100:
            self._finish_game(
                "defeat_village_revolt",
                "Разъярённая толпа взяла дежурную часть штурмом после ваших расправ.",
            )
            return True

        return False

    def _finish_game(self, ending_code: str, summary: str) -> None:
        if not self.state:
            return
        from core.rules import compute_character_epilogues

        self.state.phase = "ending"
        self.state.ending_code = ending_code
        self.state.ending_summary = summary
        if ending_code.startswith("victory"):
            ep_title, ep_body = compute_village_epilogue(self.state)
            char_eps = compute_character_epilogues(self.state)
            highlights = "\n".join(char_eps[:4])
            self.state.village_epilogue = f"{ep_title}\n{ep_body}\n{highlights}"
        else:
            self.state.village_epilogue = ""
        self.db.record_match(self.state)
        if ending_code.startswith("victory"):
            self.db.unlock_achievement(
                "cult_breaker",
                "Дело № 14/86 закрыто",
                "Разоблачил всех трёх участников Культа Колобка в совхозе «Заря-12».",
            )
            if ending_code == "victory_cult_destroyed_gromov_saved":
                self.db.unlock_achievement(
                    "gromov_rescued",
                    "Своих не бросаем",
                    "Спас лейтенанта Петра Громова без единой бессудной жертвы.",
                )
        self.db.save_game(self.state)
        self.bus.publish("GAME_ENDED", ending_code=ending_code, summary=summary)

    def start_interactive_raid(self) -> None:
        if not self.state:
            return
        self.state.raid_phase = 1
        self.state.raid_log = []
        self.state.raid_stealth = True
        self.state.raid_shots = 0
        self.state.raid_gromov_rescued = False

    def advance_raid_stage(self, action: str) -> dict:
        """Пошагово проводит 3-этапный ночной рейд и завершает игру на 3-м этапе."""
        if not self.state:
            return {"done": True, "ok": False, "summary": "Нет активного дела."}

        from core.night_sim import CULT_LOCATIONS
        from core.rules import step_raid_stage
        from core.rules.endings import evaluate_raid_outcome

        if getattr(self.state, "raid_phase", 0) <= 0:
            self.start_interactive_raid()

        site_name = CULT_LOCATIONS[max(0, min(2, self.state.cult_site_index))][2]
        res = step_raid_stage(self.state, action, site_name)
        if not res.get("done"):
            return res

        self.state.raid_completed = True
        cult_alive = [c for c in get_living_residents(self.state) if c.layer2_faction == "cult"]
        ok, code, summary = evaluate_raid_outcome(
            self.state,
            res["cult_alive_count"],
            res["stealth_approach"],
            res["used_bullets"],
            res["allies_count"],
            site_name,
        )
        if ok:
            for c in cult_alive:
                c.alive = False
        self._finish_game(code, summary)
        res["ok"] = ok
        res["code"] = code
        res["summary"] = summary
        return res

    def resolve_night_raid(self, stealth_approach: bool, shots_fired: int) -> tuple[bool, str]:
        """Разрешает финальный ночной рейд на просеку/мельницу (совместимый прямой вызов)."""
        if not self.state:
            return False, "Нет активного дела."

        from core.night_sim import CULT_LOCATIONS
        from core.rules import get_raid_allies
        from core.rules.endings import evaluate_raid_outcome

        cult_alive = [c for c in get_living_residents(self.state) if c.layer2_faction == "cult"]
        allies = get_raid_allies(self.state)

        used_bullets = max(0, min(self.state.bullets, shots_fired))
        self.state.bullets -= used_bullets
        self.state.raid_completed = True
        site_name = CULT_LOCATIONS[max(0, min(2, self.state.cult_site_index))][2]

        ok, code, summary = evaluate_raid_outcome(
            self.state, len(cult_alive), stealth_approach, used_bullets, len(allies), site_name
        )
        if ok:
            for c in cult_alive:
                c.alive = False
        self._finish_game(code, summary)
        return ok, summary
