import json
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from core.entities import (
    AnonymousNote,
    Character,
    Clue,
    DetectiveAgent,
    GameState,
    Sighting,
    StatementFact,
)
from contextlib import closing


class DatabaseManager:
    """Управление SQLite базой данных (сохранения, достижения, статистика)"""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()

    def _connect(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return closing(conn)


    def _init_tables(self) -> None:
        with self._connect() as conn:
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

    def save_game(self, state: GameState, slot_id: int = 1) -> None:
        raw = asdict(state)
        raw["proven_cult_ids"] = list(state.proven_cult_ids)
        raw["achievements_unlocked"] = list(state.achievements_unlocked)
        payload = json.dumps(raw, ensure_ascii=False)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self._connect() as conn:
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
    def load_game(self, slot_id: int = 1) -> Optional[GameState]:
        with self._connect() as conn:
            row = conn.execute("SELECT state_json FROM saves WHERE slot_id = ?", (slot_id,)).fetchone()
        if not row:
            return None

        data = json.loads(row["state_json"])
        state = GameState(
            day=data["day"],
            max_days=data["max_days"],
            phase=data["phase"],
            calls_left_today=data["calls_left_today"],
            vodka=data["vodka"],
            bullets=data["bullets"],
            gifts=data.get("gifts", []),
            ritual_progress=data["ritual_progress"],
            ritual_max=data["ritual_max"],
            village_anger=data["village_anger"],
            council_exile_used=data["council_exile_used"],
            revolver_drawn=data.get("revolver_drawn", False),
            proven_cult_ids=set(data.get("proven_cult_ids", [])),
            ending_code=data.get("ending_code"),
            achievements_unlocked=set(data.get("achievements_unlocked", [])),
            night_log=data.get("night_log", []),
        )

        if data.get("active_note"):
            state.active_note = AnonymousNote(**data["active_note"])

        for cid, cl_dict in data.get("clues", {}).items():
            state.clues[cid] = Clue(**cl_dict)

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
            state.characters[ch_id] = Character(**ch_dict)

        return state

    def unlock_achievement(self, code: str, title: str, description: str) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO achievements (code, title, description, unlocked_at) VALUES (?, ?, ?, ?)",
                (code, title, description, now),
            )

    def get_achievements(self) -> List[Dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM achievements ORDER BY unlocked_at DESC").fetchall()
        return [dict(r) for r in rows]

    def record_match(self, state: GameState) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        eliminated = sum(
            1 for c in state.characters.values()
            if c.layer2_faction == "cult" and (not c.alive or c.exiled)
        )
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO match_history (finished_at, days_survived, ending_code, cultists_eliminated) VALUES (?, ?, ?, ?)",
                (now, state.day, state.ending_code or "unknown", eliminated),
            )
