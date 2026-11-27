from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List
from core.entities import Clue
from data.config_defaults import (
    DEFAULT_COURT_RESIDENTS,
    DEFAULT_DESK_LAYOUT,
    DEFAULT_DRAWER_LAYOUT,
    DEFAULT_ENDINGS_CONFIG,
    DEFAULT_GAME_CONFIG,
    DEFAULT_UI_LAYOUT,
    DEFAULT_VILLAGE_MAP,
    DEFAULT_VILLAGE_OBJECTS,
    DEFAULT_WINDOW_LAYOUT,
)
from data.config_loader import (
    get_asset_dir,
    load_json_with_defaults,
    save_json_atomic,
)


class SceneRepository:
    """Единый слой доступа к JSON-конфигурациям и путям ассетов."""

    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir)
        self.asset_dir = self._find_asset_dir()

    def _find_asset_dir(self) -> Path:
        return get_asset_dir(self.root_dir)

    def _read_json(self, filename: str, default: Any = None) -> Any:
        return load_json_with_defaults(
            filename,
            {} if default is None else default,
            asset_dir=self.asset_dir,
        )

    def write_json(self, filename: str, data: Any) -> Path:
        return save_json_atomic(filename, data, asset_dir=self.asset_dir)

    def get_font_dir(self) -> Path:
        return self.asset_dir / "fonts"

    def get_game_config(self) -> Dict[str, Any]:
        return self._read_json("game_config.json", DEFAULT_GAME_CONFIG)

    def save_game_config(self, data: Dict[str, Any]) -> Path:
        return self.write_json("game_config.json", data)

    def get_ui_layout(self) -> Dict[str, Any]:
        return self._read_json("ui_layout.json", DEFAULT_UI_LAYOUT)

    def get_ui_section(self, section: str) -> Dict[str, Any]:
        sec = self.get_ui_layout().get(section)
        if isinstance(sec, dict):
            return sec
        return deepcopy(DEFAULT_UI_LAYOUT.get(section, {}))

    def save_ui_layout(self, data: Dict[str, Any]) -> Path:
        return self.write_json("ui_layout.json", data)

    def get_desk_layout(self) -> Dict[str, Any]:
        return self._read_json("desk_layout.json", DEFAULT_DESK_LAYOUT)

    def save_desk_layout(self, data: Dict[str, Any]) -> Path:
        return self.write_json("desk_layout.json", data)

    def get_window_layout(self) -> Dict[str, Any]:
        return self._read_json("window_layout.json", DEFAULT_WINDOW_LAYOUT)

    def save_window_layout(self, data: Dict[str, Any]) -> Path:
        return self.write_json("window_layout.json", data)

    def get_court_layout(self) -> Dict[str, Any]:
        return self._read_json("court_layout.json", DEFAULT_COURT_RESIDENTS)

    def save_court_layout(self, data: Dict[str, Any]) -> Path:
        return self.write_json("court_layout.json", data)

    def get_village_map(self) -> Dict[str, Any]:
        data = self._read_json("village_map.json", DEFAULT_VILLAGE_MAP)
        if not data or not data.get("objects"):
            merged = deepcopy(DEFAULT_VILLAGE_MAP)
            if isinstance(data, dict):
                merged.update({k: v for k, v in data.items() if k != "objects"})
            return merged
        return data

    def save_village_map(self, data: Dict[str, Any]) -> Path:
        return self.write_json("village_map.json", data)

    def get_map_objects(self) -> List[dict]:
        return self.get_village_map().get("objects", deepcopy(DEFAULT_VILLAGE_OBJECTS))

    def get_drawer_layout(self) -> Dict[str, Any]:
        return self._read_json("drawer_layout.json", DEFAULT_DRAWER_LAYOUT)

    def save_drawer_layout(self, data: Dict[str, Any]) -> Path:
        return self.write_json("drawer_layout.json", data)

    def get_endings_config(self) -> Dict[str, Any]:
        return self._read_json("endings_config.json", DEFAULT_ENDINGS_CONFIG)

    def save_endings_config(self, data: Dict[str, Any]) -> Path:
        return self.write_json("endings_config.json", data)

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
