# Сторонние компоненты

Первоначальный набор содержит собственные инструкции и ссылки на инструменты.
Ссылки не означают включение исходного кода инструмента в этот репозиторий.
Каталог проверяемых источников ведётся в [исследовании](../docs/research.md).

Для каждого последующего заимствования создай запись с полями:

| Поле | Что записать |
|---|---|
| Компонент | Название и автор/организация |
| Источник | URL исходного проекта |
| Ревизия | Тег и полный commit SHA |
| Лицензия | SPDX, файл лицензии и обязательные уведомления |
| Файлы | Все включённые пути |
| Изменения | Список изменений относительно источника |
| Совместимость | Причина допустимости распространения |

Если лицензия отсутствует, неоднозначна или несовместима, оставь ссылку на оригинал.
Не копируй закрытые материалы ИТС, коммерческие конфигурации и клиентские данные.
При добавлении файлов обнови [NOTICE](../NOTICE), аудит и автоматические проверки.

## ROCTUP optional reference pack

Pinned identity and per-file SHA256: [roctup-lock.json](../mcp/roctup-lock.json).
The original processing and server are fetched as a separate checkout; binaries
are not committed here. Optional skill resources include their complete GPL
license. Their contents are copied without modification, as references under
selected legacy skills. Source authorship is ROCTUP and contributors.

## cc-1c-skills corrective overlays

Pinned input/output and edit identities: [patch manifest](../patches/manifest.json).
The MIT upstream cache remains original. Only installation output is patched;
unknown inputs fail closed. Each installed provenance includes applied patch IDs.

## cc-1c-skills full set and tooling (stage 1)

| Поле | Значение |
|---|---|
| Компонент | `cc-1c-skills` — 81 скилл, Python/PowerShell/Node.js ресурсы |
| Источник | https://github.com/Nikolay-Shirokov/cc-1c-skills |
| Ревизия | `052f5bb18f7120f033f2f302fd4ddb5945db3edb` (закреплена в `catalog/dependency-lock.json`) |
| Лицензия | MIT, `Copyright (c) 2025-2026 Nick Shirokov`; файл LICENSE входит в lock |
| Файлы | 402 файла primary + 26 файлов tooling в lock (428 всего); все 81 каталог `.agents/skills/<id>/` + LICENSE |
| Изменения | 8 текстовых patches при установке; адаптация frontmatter/путей/runtime; lock кеша не меняется |
| Компонент | `cc-1c-skills-tooling` — hooks, `.v8-project.example.json`, руководства, `requirements.txt`, `tests/common/fsutil.mjs` (зависимость hook-тестов); upstream `switch.py` не упаковывается как несовместимый дубликат |
| Ревизия tooling | `84ea5e14e9dcd17ef433973321d1521d8ce525a9` (та же MIT-лицензия) |
| Изменения tooling | без изменений; опциональная упаковка в project scope через `--with-hooks`/`--with-upstream-tools` |

Проверка актуальности upstream (15.12.2026): HEAD `84ea5e14e9dcd17ef433973321d1521d8ce525a9`
содержит те же 81 ID, но реструктурирован (`.claude/skills`, плагины). Ревизия 052f5bb
осознанно сохранена для этапа 1: lock, пути, 8 patches и проверенные байты не смешиваются
с новым деревом. Патчи остаются обязательными; снимать их можно только после отдельного
подтверждения эквивалентного исправления в новой ревизии.

Зависимости не распространяются в репозитории: `lxml` (BSD-3-Clause), `Pillow` (MIT-CMU),
`psutil` (BSD-3-Clause), `PyYAML` (MIT), `jsonschema` (MIT), Playwright (Apache-2.0),
Node.js (MIT). Hash-pinned runtime lock — `requirements-runtime.lock`.
