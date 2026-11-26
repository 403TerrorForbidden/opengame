import json
from pathlib import Path
from typing import Any, Dict, List
from core.entities import Clue


DEFAULT_VILLAGE_OBJECTS: List[dict] = [
    # Луч 1 (Запад — просека, теплица, амбар, кордон)
    {"type": "house", "ray": 1, "label": "Изба №1 (Кордон)", "x": 350.0, "y": 405.0},
    {"type": "house", "ray": 1, "label": "Изба №2 (У амбара)", "x": 270.0, "y": 295.0},
    {"type": "house", "ray": 1, "label": "Изба №3 (Флигель)", "x": 430.0, "y": 265.0},
    {"type": "house", "ray": 1, "label": "Изба №4 (У гати)", "x": 305.0, "y": 175.0},
    # Луч 2 (Север — центр, контора, медпункт, ферма, МТС)
    {"type": "house", "ray": 2, "label": "Изба №5 (Сторожка)", "x": 570.0, "y": 445.0},
    {"type": "house", "ray": 2, "label": "Изба №6 (Медпункт)", "x": 710.0, "y": 445.0},
    {"type": "house", "ray": 2, "label": "Изба №7 (При ферме)", "x": 640.0, "y": 530.0},
    # Луч 3 (Восток — читальня, почта, сельпо, болото)
    {"type": "house", "ray": 3, "label": "Изба №8 (Сельпо)", "x": 850.0, "y": 395.0},
    {"type": "house", "ray": 3, "label": "Изба №9 (Читальня)", "x": 965.0, "y": 355.0},
    {"type": "house", "ray": 3, "label": "Изба №10 (Почта)", "x": 875.0, "y": 240.0},
    {"type": "house", "ray": 3, "label": "Изба №11 (У болота)", "x": 985.0, "y": 175.0},
    # Оперативные точки фракций и культа (видны на топографической карте)
    {"type": "intel", "loc_key": "lab", "ray": 1, "label": "Теплица-лаборатория", "x": 415.0, "y": 495.0},
    {"type": "intel", "loc_key": "clinic", "ray": 2, "label": "Фельдшерский медпункт", "x": 735.0, "y": 515.0},
    {"type": "intel", "loc_key": "archive", "ray": 3, "label": "Читальный зал и архив", "x": 970.0, "y": 445.0},
    {"type": "moonshine", "loc_key": "barn", "ray": 1, "label": "Старый амбар", "x": 195.0, "y": 215.0},
    {"type": "moonshine", "loc_key": "cellar", "ray": 2, "label": "Погреб у фермы", "x": 545.0, "y": 555.0},
    {"type": "moonshine", "loc_key": "shed", "ray": 3, "label": "Заброшенный сарай", "x": 890.0, "y": 140.0},
    {"type": "cult", "loc_key": "shrine", "ray": 1, "label": "Капище в чаще", "x": 175.0, "y": 475.0},
    {"type": "cult", "loc_key": "bakery", "ray": 2, "label": "Потайная печь на просеке", "x": 640.0, "y": 605.0},
    {"type": "cult", "loc_key": "glade", "ray": 3, "label": "Сгоревшая мельница 1934 г.", "x": 1075.0, "y": 295.0},
]


class SceneRepository:
    """Единый слой доступа к JSON-конфигурациям и путям ассетов."""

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

    def get_font_dir(self) -> Path:
        return self.asset_dir / "fonts"

    def get_desk_layout(self) -> Dict[str, dict]:
        return self._read_json("desk_layout.json", {})

    def get_window_layout(self) -> Dict[str, Any]:
        return self._read_json(
            "window_layout.json",
            {
                "window": {"x": 640, "y": 340, "zoom": 1.05, "stretch_x": 0.76},
                "character": {"x": 640, "target_y": 418, "hidden_y": -250, "scale": 0.68},
                "dialogue_box": {"x": 235, "y": 10, "w": 810, "h": 110},
            },
        )

    def get_court_layout(self) -> Dict[str, dict]:
        return self._read_json("court_layout.json", {})

    def get_village_map(self) -> Dict[str, Any]:
        data = self._read_json("village_map.json", {"objects": DEFAULT_VILLAGE_OBJECTS})
        if not data or not data.get("objects"):
            return {"objects": list(DEFAULT_VILLAGE_OBJECTS)}
        return data

    def get_map_objects(self) -> List[dict]:
        return self.get_village_map().get("objects", list(DEFAULT_VILLAGE_OBJECTS))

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
        """Возвращает картинку вещдока без выдачи факта подброса."""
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
