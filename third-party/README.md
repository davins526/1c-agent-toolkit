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
