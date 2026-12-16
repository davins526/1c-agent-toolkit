# Выбор компонентов

Набор использует готовый `Nikolay-Shirokov/cc-1c-skills`, MIT,
Copyright (c) 2025-2026 Nick Shirokov. Закреплены две ревизии:

- основной набор скиллов — commit `052f5bb18f7120f033f2f302fd4ddb5945db3edb`
  (81 скилл, Python- и PowerShell-реализации, Node.js-ресурсы `web-test`). Все 81 ID
  включены в `catalog/skills.json`; соответствие ID автоматически сверяется
  `scripts/validate.py` и `tests/test_stage1.py` с `catalog/dependency-lock.json`.
- опциональный tooling-компонент `cc-1c-skills-tooling` — commit
  `84ea5e14e9dcd17ef433973321d1521d8ce525a9` под той же MIT-лицензией: hooks,
  `.v8-project.example.json`, руководства, `requirements.txt` и
  `tests/common/fsutil.mjs`. Он не устанавливается по умолчанию и упаковывается
  только в project scope через `--with-hooks` / `--with-upstream-tools`; upstream
  `switch.py`/`switch-to-*.py` не упаковываются как несовместимый дубликат.

Состав lock: 402 файла основного компонента (все каталоги `.agents/skills/<id>/` и
LICENSE) и 26 файлов tooling; всего 428 файлов, всё закреплено по Git blob hashes.
Правила runtime-переключения реализованы в установщике (`update --runtime`,
`.py`/`.ps1`-двойники, переписывание команд); upstream `switch.py` не упаковывается,
чтобы не распространять неработоспособный дубликат для раскладки 052f5bb. Hooks
ревизии 84ea5e проверены тестом upstream (`64 passed`) с добавленной зависимостью
`tests/common/fsutil.mjs`. Адаптация ограничена переносимыми
`name`/`description`, абсолютными путями скриптов, выбором runtime и 8
версионированными исправлениями. Авторство и MIT-лицензия сохраняются в каждом
установленном скилле (`UPSTREAM-LICENSE`, `TOOLKIT-PROVENANCE.json`).

Новые live-возможности (сборка/выгрузка EPF/ERF, операции с ИБ, публикация/web-test,
административные операции) выделены в явный opt-in через
`--allow build,database,web-testing,admin`; прежние восемь профилей не расширены
этими возможностями, а `full` требует явного согласия. Справочник XSD
`v8-xsd-fetch` и утилита `img-grid` не гейтированы, но имеют собственные риски
(`network`, `read-only`) и отражены в каталоге. PowerShell-реализации сохраняются
в lock и доступны через `--runtime powershell` там, где рантайм реально есть.

Собственные скиллы с аналогичной функциональностью не добавлены. Собственная
разработка ограничена доставкой, адаптацией, проверками, тонкими инструкциями
ролей и документацией. `comol/ai_rules_1c` сохранён как ссылка до прояснения
лицензирования; BSL LS, Vanessa Automation, OneScript, YAxUnit и другие проекты
описаны в исследовании как внешние инструменты и не включены под MIT-лицензией.
Этап 1 не реализует Context Engine и сквозную веб-оркестрацию — это следующие этапы.
