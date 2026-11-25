КАРТИНКИ ДЛЯ КОНЦОВОК («Свидетели Колобка — Совхоз „Заря-12“»)
====================================================================

Игра автоматически ищет иллюстрацию для финального экрана в папке:
  kolobok_src/assets/endings/
(поддерживаются форматы .png и .jpg).

Положите файл с одним из указанных ниже имён, и он появится в архивной рамке
на экране концовки (сначала ищется точная картинка финала, затем общая заглушка):

Победные концовки:
  - victory_cult_destroyed_gromov_saved.png  (или victory_gromov_saved.png)
  - victory_cult_destroyed.png
  - victory_bloody_purge.png
  - victory_default.png                      (общая картинка победы, если нет точной)

Поражения: 
  - defeat_ritual_complete.png
  - defeat_council_shame.png
  - defeat_shame_exile.png
  - defeat_village_revolt.png
  - defeat_raid_failed.png
  - defeat_default.png                       (общая картинка поражения, если нет точной)

Рекомендуемое соотношение сторон: 4:3 или 16:10 (например 800x600 или 760x560 пикселей).
Реестр концовок и путей настраивается в файле: kolobok_src/core/endings.py.
