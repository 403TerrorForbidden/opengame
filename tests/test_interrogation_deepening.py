"""
Углубление допроса: экспертиза по доменам, ярусы оправданий, легенды гениев,
саботаж (выжигание записей), донос под давлением.

Проверяет 7-пунктовый запрос: сверка вручную (compromised исключены),
умные легенды, донос вместо биографии, экспертиза только спецами
(без списания действия при отказе).
"""

import random
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controllers.clue_interrogation_service import ClueInterrogationService
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import Clue
from core.event_bus import EventBus
from core.generator import create_new_game
from core.models.entities import StatementFact
from core.rules.contradictions import find_contradiction_pairs_for_char
from core.rules.sabotage import (
    bed_partner_night_effects,
    burn_random_facts,
    last_cultist_sabotage,
)
from core.rules.verification import clue_domain, verification_refusal


def _make_fact(state, fid, subject, day, half, ltype, ray=0, speaker=None, is_lie=False):
    f = StatementFact(
        fact_id=fid,
        speaker_id=speaker or subject,
        subject_id=subject,
        day=day,
        half=half,
        ray=ray,
        location_type=ltype,
        summary=f"запись {fid}",
        is_lie=is_lie,
    )
    state.facts.append(f)
    return f


class TestVerificationDomains(unittest.TestCase):
    def setUp(self):
        random.seed(1986)
        self.state = create_new_game()
        self.bus = EventBus()

    def _clue(self, target_id, category="ambiguous_book", planted=False):
        return Clue(
            clue_id="cl_test",
            target_id=target_id,
            category=category,
            title="Тестовая улика",
            description="тест",
            discovered_by_player=True,
            is_planted=planted,
        )

    def test_domain_map(self):
        self.assertEqual(clue_domain(self._clue("x", "ambiguous_flour")), "nature")
        self.assertEqual(clue_domain(self._clue("x", "ambiguous_book")), "documents")
        self.assertEqual(clue_domain(self._clue("x", "explicit_cult")), "body")

    def test_no_verification_on_self_even_by_specialist(self):
        gen = self.state.characters["geneticist"]
        clue = self._clue(target_id=gen.char_id, category="ambiguous_flour")
        self.assertIsNotNone(verification_refusal(self.state, gen, clue))

    def test_non_specialist_refuses(self):
        chair = self.state.characters["chairman"]
        clue = self._clue("librarian", "ambiguous_flour")
        refusal = verification_refusal(self.state, chair, clue)
        self.assertIsNotNone(refusal)
        self.assertIn("не силён", refusal)

    def test_specialist_refuses_foreign_domain_with_hint(self):
        gen = self.state.characters["geneticist"]
        clue = self._clue("seller", "ambiguous_book")  # documents
        refusal = verification_refusal(self.state, gen, clue)
        self.assertIsNotNone(refusal)
        self.assertIn("библиотекар", refusal)

    def test_refusal_does_not_spend_action(self):
        inter = InterrogationController(self.bus, self.state)
        gen = self.state.characters["geneticist"]
        clue = self._clue("seller", "ambiguous_book")  # генетик: не его домен
        self.state.clues[clue.clue_id] = clue
        inter.set_daily_call_queue([gen.char_id])
        inter.call_next_in_queue()
        actions_before = self.state.visitor_actions_left
        inter.show_or_give_clue(clue.clue_id, transfer=False)
        self.assertEqual(self.state.visitor_actions_left, actions_before)

    def test_cult_specialist_lies_about_brother(self):
        # любой культист, назначенный спецом, топит подлинную улику против брата
        chars = list(self.state.characters.values())
        cult = [c for c in chars if c.layer2_faction == "cult" and c.alive]
        if len(cult) < 2:
            self.skipTest("в сгенерированной партии меньше двух культистов")
        spec, brother = cult[0], cult[1]
        spec.can_verify_clues = True
        spec.verify_domain = "documents"
        clue = self._clue(brother.char_id, "ambiguous_book", planted=False)
        svc = ClueInterrogationService(self.bus, self.state)
        svc._run_expertise(spec, clue)
        self.assertTrue(clue.examined)
        self.assertFalse(clue.verified_by_archivist)  # подлинную назвал подделкой

    def test_honest_specialist_confirms_authentic(self):
        gen = self.state.characters["geneticist"]
        target = next(
            c
            for c in self.state.characters.values()
            if c.char_id not in (gen.char_id, gen.love_id)
            and c.char_id not in gen.friend_ids
            and c.char_id not in gen.enemy_ids
            and c.layer2_faction != "cult"
        )
        clue = self._clue(target.char_id, "ambiguous_flour", planted=False)
        svc = ClueInterrogationService(self.bus, self.state)
        svc._run_expertise(gen, clue)
        self.assertTrue(clue.verified_by_archivist)


class TestConfrontationTiers(unittest.TestCase):
    def setUp(self):
        random.seed(7)
        self.state = create_new_game()
        self.bus = EventBus()
        self.svc = ClueInterrogationService(self.bus, self.state)

    def _victim(self, intel):
        v = next(
            c
            for c in self.state.characters.values()
            if c.alive and c.layer2_faction != "cult" and c.layer2_role != "Глава Культа"
        )
        v.intelligence = intel
        v.nerve_state = "calm"
        return v

    def _pair(self, subject):
        night_day = max(0, self.state.day - 1)
        f1 = _make_fact(self.state, f"p1_{subject}", subject, night_day, 1, "home", 3)
        f2 = _make_fact(self.state, f"p2_{subject}", subject, night_day, 1, "shed", 5)
        return f1, f2

    def test_weak_confesses_and_clears(self):
        v = self._victim(2)
        f1, f2 = self._pair(v.char_id)
        v.last_night_schedule = {1: (5, "shed", "у дальнего сарая")}
        reply, emo, cleared = self.svc._peaceful_confrontation_reaction(v, f1, f2)
        self.assertTrue(cleared)
        self.assertIn("рех", reply.lower())  # «Грех за мной простой: {secret}»
        self.assertTrue(
            any(f.fact_id.startswith("confess_") for f in self.state.facts),
            "слабый должен оставить проверяемое признание в протоколе",
        )

    def test_genius_gives_legend_lie(self):
        v = self._victim(8)
        peer = next(
            c
            for c in self.state.characters.values()
            if c.char_id != v.char_id and c.alive
        )
        v.friend_ids = [peer.char_id]
        v.last_night_schedule = {1: (2, "still", "у самогонного аппарата")}
        random.seed(3)  # < 0.7 → ветка легенды
        f1, f2 = self._pair(v.char_id)
        reply, emo, cleared = self.svc._peaceful_confrontation_reaction(v, f1, f2)
        self.assertFalse(cleared, "гений не раскалывается — алиби не подтверждено")
        claim = [f for f in self.state.facts if f.fact_id.startswith("claim_")]
        self.assertEqual(len(claim), 1)
        self.assertTrue(claim[0].is_lie, "легенда гения должна быть зафиксирована как ложь")

    def test_middle_gives_verifiable_excuse(self):
        v = self._victim(5)
        v.last_night_schedule = {1: (4, "barn", "в овине")}
        f1, f2 = self._pair(v.char_id)
        reply, emo, cleared = self.svc._peaceful_confrontation_reaction(v, f1, f2)
        self.assertTrue(cleared)
        claim = [f for f in self.state.facts if f.fact_id.startswith("claim_")]
        self.assertEqual(len(claim), 1)
        self.assertFalse(claim[0].is_lie, "средний оправдывается реальным местом")

    def test_cult_genius_legend_and_exposed_immunity(self):
        genius = next(
            c
            for c in self.state.characters.values()
            if c.layer2_faction == "cult" and c.layer2_role == "Глава Культа" and c.alive
        )
        peer = next(
            c
            for c in self.state.characters.values()
            if c.layer2_faction == "cult" and c.char_id != genius.char_id and c.alive
        )
        if peer is None:
            self.skipTest("нет второго культиста")
        genius.intelligence = 8
        genius.nerve_state = "calm"
        legend = self.svc._cult_genius_legend(genius)
        self.assertIsNotNone(legend, "гений культа должен выдавать легенду на очной ставке")
        claim = [f for f in self.state.facts if f.fact_id.startswith("claim_")]
        self.assertEqual(len(claim), 1)
        self.assertTrue(claim[0].is_lie)

        # после разоблачения (doubt == 2 в его лжи) легенды больше нет
        self.state.facts.append(
            StatementFact(
                fact_id="gen_lie_exposed",
                speaker_id=genius.char_id,
                subject_id="librarian",
                day=1,
                half=1,
                ray=0,
                location_type="home",
                summary="ложь гения",
                is_lie=True,
                doubt=2,
            )
        )
        self.assertIsNone(self.svc._cult_genius_legend(genius))


class TestSabotage(unittest.TestCase):
    def setUp(self):
        random.seed(0)
        self.state = create_new_game()
        self.bus = EventBus()

    def _fill_facts(self, n=6, subject="seller"):
        return [
            _make_fact(self.state, f"fact_{i}", subject, 3, 1 + (i % 2), "home" if i % 2 else "shed")
            for i in range(n)
        ]

    def test_burn_marks_compromised(self):
        facts = self._fill_facts()
        lines = burn_random_facts(self.state, 2)
        self.assertEqual(len(lines), 2)
        burned = [f for f in facts if f.compromised]
        self.assertEqual(len(burned), 2)

    def test_burn_excludes_subject(self):
        facts = self._fill_facts()
        burn_random_facts(self.state, 3, exclude_subject="seller")
        self.assertFalse(any(f.compromised for f in facts))

    def test_hayloft_with_cultist_burns_notes(self):
        facts = self._fill_facts()
        cult = next(c for c in self.state.characters.values() if c.layer2_faction == "cult")
        self.state.last_hayloft_partner_id = cult.char_id
        self.assertNotIn(cult.char_id, self.state.proven_cult_ids)
        lines = bed_partner_night_effects(self.state)
        self.assertTrue(lines, "ночь с культисткой должна выжигать записи")
        self.assertTrue(any(f.compromised for f in facts))
        # записи про саму культистку не горят
        self.assertFalse(any(f.compromised and f.subject_id == cult.char_id for f in facts))

    def test_hayloft_with_peaceful_is_safe(self):
        facts = self._fill_facts()
        peaceful = next(
            c for c in self.state.characters.values() if c.layer2_faction == "peaceful"
        )
        self.state.last_hayloft_partner_id = peaceful.char_id
        self.assertEqual(bed_partner_night_effects(self.state), [])
        self.assertFalse(any(f.compromised for f in facts))

    def test_last_cultist_sabotage_with_genius(self):
        chars = list(self.state.characters.values())
        cult_all = [c for c in chars if c.layer2_faction == "cult"]
        genius = next(
            (c for c in cult_all if c.layer2_role == "Глава Культа"), cult_all[0]
        )
        genius.intelligence = 8
        genius.alive = True
        genius.exiled = False
        for c in cult_all:
            if c.char_id != genius.char_id:
                c.alive = False  # остался один
        facts = self._fill_facts()
        self.state.day = 6
        self.state.ritual_progress = 60
        random.seed(1)  # random() < 0.65 → саботаж
        lines = last_cultist_sabotage(self.state)
        self.assertTrue(lines, "гений-одиночка под конец игры должен саботировать")
        self.assertTrue(any(f.compromised for f in facts))

    def test_last_cultist_no_sabotage_early(self):
        self.state.day = 2
        self.state.ritual_progress = 10
        self.assertEqual(last_cultist_sabotage(self.state), [])

    def test_burned_excluded_from_contradiction_pairs(self):
        night_day = max(0, self.state.day - 1)
        f1 = _make_fact(self.state, "c1", "seller", night_day, 1, "home", 3)
        _make_fact(self.state, "c2", "seller", night_day, 1, "shed", 5)
        self.assertEqual(len(find_contradiction_pairs_for_char(self.state.facts, "seller")), 1)
        f1.compromised = True
        self.assertEqual(
            len(find_contradiction_pairs_for_char(self.state.facts, "seller")),
            0,
            "выжженная запись не должна рождать пары противоречий",
        )


class TestInformOnOther(unittest.TestCase):
    def setUp(self):
        random.seed(11)
        self.state = create_new_game()
        self.bus = EventBus()
        self.svc = ClueInterrogationService(self.bus, self.state)

    def test_inform_writes_fact_about_other(self):
        from controllers.social_tactic_service import SocialTacticService

        v = next(c for c in self.state.characters.values() if c.layer2_faction != "cult")
        other = next(
            c for c in self.state.characters.values() if c.char_id != v.char_id and c.alive
        )
        other.last_night_schedule = {1: (2, "still", "у самогонного аппарата")}
        social = SocialTacticService(self.bus, self.state, self.svc)
        text = social._inform_on_other(v)
        self.assertIsNotNone(text)
        inform_facts = [f for f in self.state.facts if f.fact_id.startswith("inform_")]
        self.assertEqual(len(inform_facts), 1)
        self.assertEqual(inform_facts[0].subject_id, other.char_id)
        self.assertIn(other.name.split()[-1], text)

    def test_press_tactic_prefers_inform_over_bio(self):
        """Под давлением житель палит инфу на другого, а не рассказывает свою биографию."""
        from controllers.social_tactic_service import SocialTacticService

        v = next(c for c in self.state.characters.values() if c.layer2_faction != "cult")
        v.shared_sin = False
        v.bravery = 0
        v.resilience = 0
        v.nerve_state = "shaken"  # force гарантированно проходит
        self.state.revolver_drawn = True
        v.known_sightings = []  # отключаем старый «инсайт», смотрим новые ветки
        v.last_night_schedule = {}  # свой outing не светится — палит другого
        other = next(
            c for c in self.state.characters.values() if c.char_id != v.char_id and c.alive
        )
        other.last_night_schedule = {2: (6, "well", "у колодца")}
        social = SocialTacticService(self.bus, self.state, self.svc)
        texts = []
        self.bus.subscribe("SHOW_DIALOGUE", lambda ev: texts.append(ev))
        self.state.day = 4
        social.apply_tactic(v, "force", "")
        # под давлением игрок получает инфу на ДРУГОГО (донос inform_ или outing-трещина
        # bm_crack_), а не бесполезную историю о себе; грех не вскрывается бесплатно
        facts_on_other = [
            f
            for f in self.state.facts
            if f.subject_id == other.char_id and f.speaker_id == v.char_id
        ]
        self.assertTrue(
            facts_on_other, "житель под давлением должен палить инфу на другого"
        )
        self.assertFalse(v.shared_sin)


class TestManualCompare(unittest.TestCase):
    def setUp(self):
        random.seed(5)
        self.state = create_new_game()
        self.bus = EventBus()
        self.ctrl = DeskAndEveningController(self.bus, self.state, db=MagicMock())

    def test_compare_rejects_compromised(self):
        f1 = _make_fact(self.state, "m1", "seller", 2, 1, "home", 3)
        f2 = _make_fact(self.state, "m2", "seller", 2, 1, "shed", 5)
        f1.compromised = True
        self.assertFalse(self.ctrl.compare_notebook_facts(f1.fact_id, f2.fact_id))
        f1.compromised = False
        f2.compromised = True
        self.assertFalse(self.ctrl.compare_notebook_facts(f1.fact_id, f2.fact_id))
        f2.compromised = False
        self.assertTrue(self.ctrl.compare_notebook_facts(f1.fact_id, f2.fact_id))


if __name__ == "__main__":
    unittest.main()
