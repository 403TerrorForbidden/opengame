# Инструменты разработки и редакторы (`dev_tools`)

Все редакторы работают с единым каталогом ресурсов `kolobok_src/assets/` (разрешение путей через `dev_tools/_common.py`) и сохраняют координаты в JSON без ручного редактирования кода.

Запуск единого хаба из папки `kolobok_src`:
```bash
python3 -m dev_tools.launcher
python3 -m dev_tools.launcher --list
```

## 1. Графические Drag-and-Move редакторы

1. **`window_layout_editor.py` → `assets/window_layout.json`**
   - Визуальная настройка окошка дежурного, положения и масштаба посетителя (`character`), `dialogue_box`, папки действий (`folder_rect`), карточки происшествия (`incident_box`) и кнопок HUD.
   - Управление: `ЛКМ` перетаскивает элементы, маркер в правом нижнем углу меняет размер прямоугольников, `TAB` переключает элемент, колёсико / `+`/`-` — масштаб, `A`/`D` — ширина окна, `[`/`]` — зум окна, `R` — повтор анимации входа, `Z` — Undo, `S` — сохранить.

2. **`5_desk_layout_editor.py` → `assets/desk_layout.json`**
   - Расстановка стола, карты, блокнота, телефона, револьвера и патронов (с сохранением `_meta`: `drawer_handle_zone`, `bullet_safe_bounds`).
   - Управление: `ЛКМ` перетаскивает предмет, `ПКМ` или `I` — карточка стилизации, колёсико — размер, `Q`/`E` — поворот, `PgUp`/`PgDn` — слой (`z_index`), `M` — рамки `_meta`, `Z` — Undo, `S` — сохранить.

3. **`6_courtroom_editor.py` → `assets/court_layout.json` и `assets/ui_layout.json` (`court`)**
   - Расстановка 11 жителей в зале Совета, обрезка по трибуне (`W`/`X`), яркость (`1`/`2`), отражение (`F`), эмоции (`Q`/`E`), а также перетаскивание направляющих консоли суда (`O` включает/выключает рамки UI).
   - `Z` — Undo, `S` — сохранить оба JSON.

4. **`7_map_editor.py` → `assets/village_map.json` и `assets/desk_ready/map_final.png`**
   - Топографический редактор карты «Заря-12» (`hq_pos`, лучи улиц, дома и точки фракций). `S` — сохранить JSON и перерисовать `map_final.png`.

5. **`ui_layout_editor.py` → `assets/ui_layout.json`**
   - Универсальный редактор прямоугольников `[x, y, w, h]` и координат `[x, y]` для всех экранов и оверлеев (`start_menu`, `intro`, `morning_report`, `court`, `evening`, `raid`, `hayloft`, `ending`, `notebook_overlay`, `phone_overlay`, `radio_overlay`, `map_overlay`).
   - Управление: `TAB` / `1-9` — переключение экрана, `ЛКМ` — перетаскивание / угол resize, `G` — привязка к сетке 8px, `Z` — Undo, `Backspace` — сброс секции, `S` — сохранить.

## 2. Редактор картинок концовок и сцен

6. **`ending_image_editor.py` + `image_processor.py`**
   - Подготовка иллюстраций для всех 8 концовок (`assets/endings/*.png`) и ключевых сцен (`assets/desk_ready/*.png`).
   - Возможности: загрузка произвольного изображения или генерация макета, кадрирование (`ЛКМ`) и зум (колёсико) с фиксацией пропорций под рамку постановления (`ending_archive` 306:194), пресеты советской архивной обработки (`sepia`, `lamp`, `dossier`, `noir`, `night_hayloft`, `blood_moon`), зерно плёнки, виньетка, сканлайны, превью «До / После» и «На бланке концовки», а также редактирование `title` и `image_caption` прямо в `assets/endings_config.json`.
