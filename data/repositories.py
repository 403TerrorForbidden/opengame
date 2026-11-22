import json
from pathlib import Path
from typing import Any, Dict, List
from core.entities import Clue


class SceneRepository:
    """Единый слой доступа к JSON-конфигурациям и путям ассетов"""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir
        self.asset_dir = self._find_asset_dir()

    def _find_asset_dir(self) -> Path:
        for name in ("assets", "asset"):
            p = self.root_dir / name
            if p.exists():
                return p
        return self.root_dir / "assets"

    def _read_json(self, filename: str, default: Any = None) -> Any:
        path = self.asset_dir / filename
        if not path.exists():
            return {} if default is None else default
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def write_json(self, filename: str, data: Any) -> None:
        path = self.asset_dir / filename
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_desk_layout(self) -> Dict[str, dict]:
        return self._read_json("desk_layout.json", {})

    def get_window_layout(self) -> Dict[str, Any]:
        return self._read_json(
            "window_layout.json",
            {
                "window": {"x": 640, "y": 340, "zoom": 1.05, "stretch_x": 0.76},
                "character": {"x": 640, "target_y": 330, "hidden_y": -250, "scale": 0.68},
                "dialogue_box": {"x": 235, "y": 10, "w": 810, "h": 110},
            },
        )

    def get_court_layout(self) -> Dict[str, dict]:
        return self._read_json("court_layout.json", {})

    def get_village_map(self) -> Dict[str, Any]:
        return self._read_json("village_map.json", {"objects": []})

    def get_map_objects(self) -> List[dict]:
        return self.get_village_map().get("objects", [])

    def get_drawer_layout(self) -> Dict[str, Any]:
        return self._read_json(
            "drawer_layout.json",
            {
                "closed_x": 1340.0,
                "open_x": 1040.0,
                "y": 340.0,
                "scale": 0.65,
                "clue_scale": 0.34,
                "clue_offsets": [
                    [-55.0, 80.0],
                    [55.0, 80.0],
                    [-55.0, 0.0],
                    [55.0, 0.0],
                    [-55.0, -80.0],
                    [55.0, -80.0],
                ],
            },
        )

    def get_clue_texture_rel_path(self, clue: Clue) -> str:
        """Возвращает картинку вещдока без выдачи факта подброса"""
        cid = clue.clue_id.lower()
        if "tail_" in cid or "contradiction_" in cid:
            return "desk_ready/clue_report.png"
        if clue.category == "explicit_cult":
            return "desk_ready/clue_cult_direct.png"
        if clue.category == "ambiguous_flour":
            return "desk_ready/clue_ambiguous_flour.png"
        if clue.category == "ambiguous_book":
            return "desk_ready/clue_ambiguous_book.png"
        if "moon" in cid:
            return "desk_ready/clue_moonshine.png"
        if "intel" in cid:
            return "desk_ready/clue_intel.png"
        return "desk_ready/clue_ambiguous_book.png"
