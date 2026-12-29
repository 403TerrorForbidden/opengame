import json
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from core.entities import (
    AnonymousNote,
    Character,
    Clue,
    DetectiveAgent,
    DialogueChoice,
    DialogueTurn,
    GameState,
    Lead,
    Sighting,
    StatementFact,
    WindowIncident,
)


def migrate_legacy_database(source_path: Path, destination_path: Path) -> bool:
    """Copy a prior install's SQLite database into the per-user data directory."""
    source = Path(source_path)
    destination = Path(destination_path)
    if destination.exists() or not source.is_file():
        return False

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
        delete=False,
    ) as temp_file:
        temp_path = Path(temp_file.name)

    try:
        with (
            closing(sqlite3.connect(str(source))) as source_conn,
            closing(sqlite3.connect(str(temp_path))) as destination_conn,
        ):
            source_conn.backup(destination_conn)
        if destination.exists():
            temp_path.unlink(missing_ok=True)
            return False
        os.replace(temp_path, destination)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    return True


class DatabaseManager:
    """Управление SQLite базой данных (сохранения с гарантированным commit, достижения, статистика)."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS saves (
                        slot_id INTEGER PRIMARY KEY,
                        updated_at TEXT NOT NULL,
                        day INTEGER NOT NULL,
                        phase TEXT NOT NULL,
                        state_json TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS achievements (
                        code TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        unlocked_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS match_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        finished_at TEXT NOT NULL,
                        days_survived INTEGER NOT NULL,
                        ending_code TEXT NOT NULL,
                        cultists_eliminated INTEGER NOT NULL
                    );
                """)
        finally:
            conn.close()

    def save_game(self, state: GameState, slot_id: int = 1) -> None:
        raw = asdict(state)
        raw["proven_cult_ids"] = list(state.proven_cult_ids)
        raw["presented_council_clues"] = list(getattr(state, "presented_council_clues", set()))
        raw["contradiction_targets"] = list(state.contradiction_targets)
        raw["revealed_sins"] = list(state.revealed_sins)
        raw["coerced_ids"] = list(state.coerced_ids)
        raw["achievements_unlocked"] = list(state.achievements_unlocked)
        raw["sector_sightings"] = {str(k): v for k, v in state.sector_sightings.items()}
        payload = json.dumps(raw, ensure_ascii=False)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO saves (slot_id, updated_at, day, phase, state_json)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id) DO UPDATE SET
                        updated_at=excluded.updated_at,
                        day=excluded.day,
                        phase=excluded.phase,
                        state_json=excluded.state_json
                    """,
                    (slot_id, now, state.day, state.phase, payload),
                )
        finally:
            conn.close()

    def load_game(self, slot_id: int = 1) -> GameState | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT state_json FROM saves WHERE slot_id = ?", (slot_id,)
            ).fetchone()
        finally:
            conn.close()

        if not row:
            return None

        data = json.loads(row["state_json"])
        raw_sec = data.get("sector_sightings", {})
        sector_sightings = (
            {int(k): int(v) for k, v in raw_sec.items()} if isinstance(raw_sec, dict) else {}
        )

        state = GameState(
            day=data["day"],
            act=data.get("act", 1),
            max_days=data.get("max_days", 10),
            phase=data["phase"],
            calls_left_today=data.get("calls_left_today", 6),
            calls_used_today=data.get("calls_used_today", 0),
            call_queue=data.get("call_queue", []),
            visitor_actions_left=data.get("visitor_actions_left", 3),
            vodka=data["vodka"],
            bullets=data["bullets"],
            gifts=data.get("gifts", []),
            ritual_progress=data["ritual_progress"],
            ritual_max=data.get("ritual_max", 100),
            village_anger=data["village_anger"],
            council_exile_used=data["council_exile_used"],
            revolver_drawn=data.get("revolver_drawn", False),
            hayloft_visited_tonight=data.get("hayloft_visited_tonight", False),
            ammo_bought_tonight=data.get("ammo_bought_tonight", False),
            psycho_contact_unlocked=data.get("psycho_contact_unlocked", False),
            proven_cult_ids=set(data.get("proven_cult_ids", [])),
            presented_council_clues=set(data.get("presented_council_clues", [])),
            contradiction_targets=set(data.get("contradiction_targets", [])),
            revealed_sins=set(data.get("revealed_sins", [])),
            unjustified_victims=data.get("unjustified_victims", []),
            gromov_chapter=data.get("gromov_chapter", 1),
            gromov_notes=data.get("gromov_notes", []),
            act_events_triggered=data.get("act_events_triggered", []),
            pending_crisis_text=data.get("pending_crisis_text", ""),
            pending_crisis_id=data.get("pending_crisis_id", ""),
            cult_site_index=data.get("cult_site_index", 1),
            known_cult_site_ray=data.get("known_cult_site_ray", 0),
            sector_sightings=sector_sightings,
            specialist_hints_found=data.get("specialist_hints_found", []),
            raid_completed=data.get("raid_completed", False),
            raid_phase=data.get("raid_phase", 0),
            raid_log=data.get("raid_log", []),
            raid_stealth=data.get("raid_stealth", True),
            raid_shots=data.get("raid_shots", 0),
            raid_gromov_rescued=data.get("raid_gromov_rescued", False),
            council_feedback=data.get("council_feedback", ""),
            faction_influence=data.get(
                "faction_influence", {"moonshiners": 0, "intelligentsia": 0}
            ),
            faction_betrayed=data.get(
                "faction_betrayed", {"moonshiners": False, "intelligentsia": False}
            ),
            coerced_ids=set(data.get("coerced_ids", [])),
            council_leverage_notes=data.get("council_leverage_notes", []),
            ending_code=data.get("ending_code"),
            ending_summary=data.get("ending_summary", ""),
            village_epilogue=data.get("village_epilogue", ""),
            achievements_unlocked=set(data.get("achievements_unlocked", [])),
            night_log=data.get("night_log", []),
            last_night_findings=data.get("last_night_findings", []),
            patrol_boost_ray=data.get("patrol_boost_ray", 0),
            pending_theft_check=data.get("pending_theft_check", ""),
            psycho_blackmail_stage=data.get("psycho_blackmail_stage", 0),
            unseen_gromov=data.get("unseen_gromov", False),
            unseen_clues_count=data.get("unseen_clues_count", 0),
            manual_map_links=[
                [str(p[0]), str(p[1])]
                for p in data.get("manual_map_links", [])
                if isinstance(p, (list, tuple)) and len(p) == 2
            ],
            save_version=data.get("save_version", 2),
            last_note_key=data.get("last_note_key", ""),
            note_reply=data.get("note_reply", ""),
            last_hayloft_partner_id=data.get("last_hayloft_partner_id", ""),
        )

        state.current_visitor_id = str(data.get("current_visitor_id", "") or "")
        state.dialogue_engine_state = data.get("dialogue_engine_state", {}) or {}
        raw_dialogue = data.get("current_dialogue")
        if isinstance(raw_dialogue, dict):
            dialogue_data = dict(raw_dialogue)
            dialogue_data["choices"] = [
                DialogueChoice(**choice) if isinstance(choice, dict) else choice
                for choice in dialogue_data.get("choices", [])
            ]
            state.current_dialogue = DialogueTurn(**dialogue_data)

        for inc_dict in data.get("daily_incidents", []):
            state.daily_incidents.append(WindowIncident(**inc_dict))

        if data.get("active_note"):
            state.active_note = AnonymousNote(**data["active_note"])

        for cid, cl_dict in data.get("clues", {}).items():
            state.clues[cid] = Clue(**cl_dict)

        for lid, ld_dict in data.get("leads", {}).items():
            state.leads[lid] = Lead(**ld_dict)

        for aid, ag_dict in data.get("detectives", {}).items():
            orders = {int(k): v for k, v in ag_dict.get("orders", {}).items()}
            ag_dict["orders"] = orders
            state.detectives[aid] = DetectiveAgent(**ag_dict)

        for f_dict in data.get("facts", []):
            state.facts.append(StatementFact(**f_dict))

        for ch_id, ch_dict in data.get("characters", {}).items():
            ch_dict["bravery_range"] = tuple(ch_dict["bravery_range"])
            ch_dict["resilience_range"] = tuple(ch_dict["resilience_range"])
            ch_dict["intel_range"] = tuple(ch_dict["intel_range"])
            ch_dict["greed_range"] = tuple(ch_dict["greed_range"])
            ch_dict["flirt_range"] = tuple(ch_dict["flirt_range"])
            ch_dict["strength_range"] = tuple(ch_dict["strength_range"])
            ch_dict["home_clues"] = [Clue(**c) for c in ch_dict.get("home_clues", [])]
            ch_dict["known_sightings"] = [Sighting(**s) for s in ch_dict.get("known_sightings", [])]
            ch_dict.setdefault("composure", 100)
            ch_dict.setdefault("nerve_state", "calm")
            ch_dict.setdefault("arc_stage", 0)
            ch_dict.setdefault("arc_outcome", "")
            ch_dict.setdefault("unlocked_topics", [])
            ch_dict.setdefault("asked_topics", [])
            ch_dict.setdefault("memory_flags", [])
            if "last_night_schedule" in ch_dict and isinstance(
                ch_dict["last_night_schedule"], dict
            ):
                ch_dict["last_night_schedule"] = {
                    int(k): tuple(v) for k, v in ch_dict["last_night_schedule"].items()
                }
            state.characters[ch_id] = Character(**ch_dict)

        return state

    def unlock_achievement(self, code: str, title: str, description: str) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT OR IGNORE INTO achievements (code, title, description, unlocked_at) VALUES (?, ?, ?, ?)",
                    (code, title, description, now),
                )
        finally:
            conn.close()

    def get_achievements(self) -> list[dict[str, str]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM achievements ORDER BY unlocked_at DESC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def record_match(self, state: GameState) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        eliminated = sum(
            1
            for c in state.characters.values()
            if c.layer2_faction == "cult" and (not c.alive or c.exiled)
        )
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO match_history (finished_at, days_survived, ending_code, cultists_eliminated) VALUES (?, ?, ?, ?)",
                    (now, state.day, state.ending_code or "unknown", eliminated),
                )
        finally:
            conn.close()

    def record_ending(self, ending_code: str, day: int, summary: str) -> None:
        """Совместимый хелпер записи финала в match_history."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO match_history (finished_at, days_survived, ending_code, cultists_eliminated) VALUES (?, ?, ?, ?)",
                    (now, day, ending_code, 0),
                )
        finally:
            conn.close()
