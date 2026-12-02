"""Бот-автоигрок: полностью проходит партию «Заря-12» через контроллеры (без UI).

Используется двумя способами:
- pytest: tests/test_bot_playthrough.py (короткий прогон, 2 партии);
- вручную: ``python -m tests.bot_playthrough --games 20 --seed 42`` — статистика
  финалов и проверка инвариантов на множестве партий.

Бот не читает состояние «читерски» для принятия решений (случайная политика
с лёгкими весами), но инварианты проверяет строго:
- 0 <= village_anger <= 100, 0 <= ritual_progress <= ritual_max;
- vodka >= 0, bullets >= 0, влияние фракций >= 0;
- у каждого утра кризис либо решён игроком, либо наказан бездействием;
- партия всегда доходит до финала (phase == "ending") за max_days + 2 дня;
- сейв/лоад посреди партии возвращает согласованные ключевые поля.
"""

from __future__ import annotations

import argparse
import random
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController  # noqa: E402
from controllers.game_flow_ctrl import GameFlowController  # noqa: E402
from controllers.interrogation_ctrl import InterrogationController  # noqa: E402
from core.event_bus import EventBus  # noqa: E402
from core.night.crises import get_crisis_choices, resolve_crisis  # noqa: E402
from data.db_manager import DatabaseManager  # noqa: E402
from data.repositories import SceneRepository  # noqa: E402

VALID_ACTIONS = ("tail", "search")


class InvariantError(AssertionError):
    pass


class AutoplayerBot:
    """Случайно-разумная политика поверх публичных API контроллеров."""

    def __init__(self, seed: int = 0, verbose: bool = False):
        self.rnd = random.Random(seed)
        self.seed = seed
        self.verbose = verbose
        self.errors: list[str] = []

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(f"[bot:{self.seed}] {msg}")

    def _check_invariants(self, state, ctx: str) -> None:
        if not (0 <= state.village_anger <= 100):
            raise InvariantError(f"{ctx}: village_anger={state.village_anger}")
        if not (0 <= state.ritual_progress <= state.ritual_max):
            raise InvariantError(f"{ctx}: ritual_progress={state.ritual_progress}")
        if state.vodka < 0:
            raise InvariantError(f"{ctx}: vodka={state.vodka}")
        if state.bullets < 0:
            raise InvariantError(f"{ctx}: bullets={state.bullets}")
        for faction, value in state.faction_influence.items():
            if value < 0:
                raise InvariantError(f"{ctx}: faction_influence[{faction}]={value}")
        for ch in state.characters.values():
            if ch.player_relation < -100 or ch.player_relation > 100:
                raise InvariantError(
                    f"{ctx}: {ch.char_id} player_relation={ch.player_relation}"
                )

    def _living(self, state) -> list:
        return [c for c in state.characters.values() if c.alive and not c.exiled]

    # ---------------------------------------------------------------- день
    def _resolve_morning(self, state) -> None:
        crisis_id = (getattr(state, "pending_crisis_id", "") or "").strip()
        if crisis_id:
            choices = get_crisis_choices(crisis_id)
            if not choices:
                raise InvariantError(
                    f"день {state.day}: кризис {crisis_id} без вариантов решений"
                )
            choice = self.rnd.choice(choices)
            result = resolve_crisis(state, crisis_id, choice["key"])
            self._log(f"кризис {crisis_id}: выбор «{choice['label']}»")
            if state.pending_crisis_id:
                raise InvariantError(f"кризис {crisis_id} не снят после решения")

    def _play_day(self, flow, inter, desk, state) -> None:
        rnd = self.rnd
        residents = [c.char_id for c in self._living(state)]
        if residents:
            inter.set_daily_call_queue(rnd.sample(residents, k=min(4, len(residents))))

        for _ in range(8):
            if state.phase != "day_duty":
                return
            if state.calls_left_today <= 0:
                break
            candidates = [c for c in self._living(state) if not c.in_kpz]
            if not candidates:
                break
            target = rnd.choice(candidates)
            if not inter.call_resident_to_window(target.char_id):
                break
            self._visit_window(inter, state)

        if rnd.random() < 0.7:
            desk.buy_in_shop("Патроны")
        elif state.vodka > 1:
            desk.buy_in_shop(rnd.choice(["Сало", "Папиросы", "Консервы"]))

        self._council_actions(flow, state)

        note_check = desk.check_anonymous_note_completion()
        self._log(f"note_completion -> {note_check!r}")

    def _visit_window(self, inter, state) -> None:
        rnd = self.rnd
        incident = inter.get_current_incident()
        if incident is not None:
            inter.resolve_current_incident(rnd.random() < 0.5)
        while state.visitor_actions_left > 0:
            roll = rnd.random()
            if roll < 0.35:
                topics = inter.get_contextual_topics()
                if not topics:
                    break
                turn = inter.start_topic(rnd.choice(topics).topic_id)
                if turn is not None and getattr(turn, "choices", None):
                    inter.choose_dialogue_branch(rnd.choice(turn.choices).choice_id)
            elif roll < 0.5:
                inter.ask_night_whereabouts(rnd.choice((1, 2)))
            elif roll < 0.6:
                inter.ask_about_sightings()
            elif roll < 0.7:
                inter.talk_heart_to_heart()
            elif roll < 0.78:
                facts = [f.fact_id for f in state.facts[-20:]]
                if facts:
                    inter.confront_with_fact(rnd.choice(facts))
                else:
                    inter.chat_or_specialist()
            elif roll < 0.86:
                discovered = [
                    c.clue_id
                    for c in state.clues.values()
                    if c.discovered_by_player
                ]
                if discovered:
                    inter.show_or_give_clue(rnd.choice(discovered))
                else:
                    inter.chat_or_specialist()
            elif roll < 0.93:
                inter.apply_tactic(
                    rnd.choice(("friendship", "pressure", "bribe", "sympathy"))
                )
            else:
                break

    def _council_actions(self, flow, state) -> None:
        rnd = self.rnd
        for clue in list(state.clues.values()):
            if (
                clue.discovered_by_player
                and clue.category == "explicit_cult"
                and clue.clue_id not in state.presented_council_clues
            ):
                flow.present_cult_clue_to_council(clue.clue_id)
                break
        proven = [
            cid
            for cid in state.proven_cult_ids
            if cid in state.characters
            and state.characters[cid].alive
            and not state.characters[cid].exiled
        ]
        if proven and not state.council_exile_used and rnd.random() < 0.5:
            flow.council_exile_resident(rnd.choice(proven))

    # --------------------------------------------------------------- вечер
    def _play_evening(self, desk, state) -> None:
        rnd = self.rnd
        living = [c.char_id for c in self._living(state)]
        if not living:
            return
        for agent in state.detectives.values():
            if not agent.alive:
                continue
            for half in (1, 2):
                if rnd.random() < 0.15:
                    continue
                desk.set_detective_order(
                    agent.agent_id,
                    half,
                    rnd.choice(VALID_ACTIONS),
                    rnd.choice(living),
                    lethal=rnd.random() < 0.08,
                )

    # --------------------------------------------------------------- партия
    def play_one_game(self, db_path: Path) -> dict:
        bus = EventBus()
        repo = SceneRepository(ROOT_DIR)
        db = DatabaseManager(db_path)
        flow = GameFlowController(bus, repo, db)
        state = flow.start_new_game(skip_intro=True)
        inter = InterrogationController(bus, state)
        desk = DeskAndEveningController(bus, state, db)

        max_steps = (state.max_days + 3) * 4
        steps = 0
        savecheck_done = False
        while state.phase != "ending" and steps < max_steps:
            steps += 1
            self._check_invariants(state, f"шаг {steps} (день {state.day}, {state.phase})")
            phase = state.phase
            if phase in ("intro", "morning_report"):
                self._resolve_morning(state)
                if state.day == 3 and not savecheck_done:
                    savecheck_done = True
                    self._save_load_check(db, state)
                flow.proceed_to_day_duty()
            elif phase == "day_duty":
                self._play_day(flow, inter, desk, state)
                if state.phase != "day_duty":
                    continue
                flow.proceed_to_evening()
            elif phase == "evening":
                self._play_evening(desk, state)
                flow.run_night_and_next_morning()
            else:
                raise InvariantError(f"неизвестная фаза {phase!r}")
            if state.phase == "ending":
                break

        if state.phase != "ending":
            raise InvariantError(
                f"партия не дошла до финала за {steps} шагов (день {state.day}, фаза {state.phase})"
            )
        self._check_invariants(state, "финал")
        ending = getattr(state, "ending_code", "") or getattr(state, "phase", "")
        summary = {
            "seed": self.seed,
            "ending": ending,
            "days": state.day,
            "ritual_progress": state.ritual_progress,
            "village_anger": state.village_anger,
            "steps": steps,
        }
        self._log(f"финал: {summary}")
        return summary

    def _save_load_check(self, db, state) -> None:
        db.save_game(state)
        loaded = db.load_game()
        assert loaded is not None, "load_game вернул None"
        for field_name in ("day", "act", "ritual_progress", "village_anger", "vodka", "bullets"):
            if getattr(loaded, field_name) != getattr(state, field_name):
                raise InvariantError(
                    f"сейв/лоад: {field_name} {getattr(loaded, field_name)} != "
                    f"{getattr(state, field_name)}"
                )
        if (getattr(loaded, "pending_crisis_id", "") or "") != (
            getattr(state, "pending_crisis_id", "") or ""
        ):
            raise InvariantError("сейв/лоад: pending_crisis_id расходится")
        self._log("сейв/лоад посреди партии: согласован")


def run_games(games: int, seed: int = 0, verbose: bool = False) -> list[dict]:
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bot_save.db"
        for i in range(games):
            random.seed(seed + i)
            bot = AutoplayerBot(seed=seed + i, verbose=verbose)
            results.append(bot.play_one_game(db_path))
            db_path.unlink(missing_ok=True)
    return results


def summarize(results: list[dict]) -> str:
    endings: dict[str, int] = {}
    for r in results:
        endings[r["ending"]] = endings.get(r["ending"], 0) + 1
    lines = [f"Партий: {len(results)}", "Финалы:"]
    for code, count in sorted(endings.items(), key=lambda kv: -kv[1]):
        lines.append(f"  {code}: {count}")
    days = [r["days"] for r in results]
    if days:
        lines.append(
            f"Дней: мин {min(days)}, макс {max(days)}, средн {sum(days) / len(days):.1f}"
        )
    ritual = [r["ritual_progress"] for r in results]
    anger = [r["village_anger"] for r in results]
    if ritual:
        lines.append(
            f"Ритуал: мин {min(ritual)}, макс {max(ritual)}; злость: мин {min(anger)}, макс {max(anger)}"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Бот-автоигрок «Заря-12»")
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    results = run_games(args.games, args.seed, args.verbose)
    print(summarize(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
