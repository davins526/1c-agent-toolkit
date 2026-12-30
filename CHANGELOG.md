# Changelog

## 0.9.0-alpha.1 · независимая проверка

- [Пакет исполнителя](docs/independent.md) с фиксированной ревизией и хешами входов, отдельные шаблоны проверяющего, сравнение трёх пар A/B.
- Контроль повторного использования доказательств, дубликатов полей и назначения базы. Загрузка результатов и смена артефакта блокируются до сверки прерванной операции. Для L3 сверяется заявленная роль.
- Статус независимых испытаний прежний. Результатов живого benchmark нет.

## 0.8.0-alpha.1 · в разработке

- Этапы 0.6–0.8 объединены в [рабочей ветке](docs/autonomy.md). Добавлены восстановление, маршрутизация, защита от повтора неподтверждённых записей и изолированная проверка правок.
- Добавлены выбор режима по ресурсам, выборочное чтение, анализ циклов, экспортных методов и регрессий. При первом обновлении выполните knowledge build для индекса версии 4.
- Два шаблона web-test и семь синтетических сценариев. Независимая приёмка предыдущих этапов остаётся открытой.

## 0.5.0-alpha.1 · в разработке

- Локальный индекс XML/BSL и команды build, find, impact, trace и locate.
- Маршрутизация по исходникам и подсказки из принятых задач с повторной проверкой актуальности.
- [Примеры и ограничения](docs/knowledge.md). Исходные 81 скилл и 15 адаптеров сохранены.

## v0.4.0-beta.2 — подготовка к независимой проверке

- Добавлены локальная история задачи, маршрутизация скиллов и проверка привязки доказательств. Исправлены два случая ложной готовности.
- Уточнены ограничения для Apache, web-test, MCP и параметров CLI. Исправлена проверка регистра путей Windows и сохранение опций обновления.
- CI проверяет ветку на Windows и Linux без публикации. Архив собирается из Git-объектов.
- Hermes: подключение коротких проектных инструкций по плану с откатом, preflight и выбор профиля для BSL MCP.
- BSL LS: проверка roots и диагностики двух модулей, резервный CLI.
- Приёмка L1–L4: команда ready со сверкой SHA-256, среды, COMPILE, RUN и VERIFY. Уточнены настольные сценарии.
- Исправлены хеши двух LF-патчей web-publish в чистом клоне.

## v0.4.0-beta.1 — этап 2: сквозной цикл, web-test и пользовательская приёмка

- Модель приёмки L1–L4 ([docs/acceptance.md](docs/acceptance.md)): матрица элементов,
  цепочка «элемент → команда → обработчик → контекст → бизнес-логика → результат»,
  реальный сценарий под целевой ролью, статусы `PASS`/`FAIL`/`BLOCKED`/`NOT_APPLICABLE`.
- Машиночитаемые критерии и результаты: `schemas/acceptance-criteria.schema.json`,
  `schemas/acceptance-results.schema.json`, `scripts/acceptance.py check|table`,
  синтетический пример `examples/acceptance/`.
- Workflows: новый [web-testing](workflows/web-testing.md) и обновлённые
  new-feature/managed-form/external-processing/configuration-extension/data-exchange/
  regression-testing — обязательная пользовательская приёмка для изменений UI.
- Безопасность web-test (4 версионированных overlay-патча): `openFile` не подтверждает
  диалог безопасности 1С без `{ confirmSecurity: true, approvedSha256 }`, совпадающего
  с SHA-256 артефакта; неоднозначное совпадение элемента (`ambiguous`) останавливает
  клик со списком кандидатов вместо выбора случайной кнопки.
- Benchmark этапа 2: `benchmark/end-to-end/` — A (обработка с формой), B (дефекты UI,
  отдельно дефекты сборки в `broken/`), C (изменение решения, сверка через MCP, повтор,
  роль) с эталоном только у проверяющего и порядком сброса данных.
- Тесты `tests/test_stage2.py`: модель приёмки, схемы, патчи web-test (включая установку),
  workflows и валидация XML исходников benchmark. Версия 0.4.0-beta.1.

## v0.3.0-beta.2 — исправления по независимой приёмке этапа 1

- D-9a: runtime CLI policy guard (Python/PowerShell/web-test) — deny-by-default,
  проверка `.v8-project.json` на каждую операцию (production, confirmed_test_copy,
  read_only, allow_code, capabilities/operations, secureCommandLine), запрет
  альтернативных путей/параметров запуска/паролей в argv; `diagnose --strict`
  диагностирует неизолированное окружение. SSH-архитектура MCP не изменена.
- D-4a: неработоспособный дубликат upstream `switch.py` больше не упаковывается;
  переключение runtime интегрировано в `update --runtime`; в tooling-lock добавлен
  `tests/common/fsutil.mjs` (hook-тесты: 64 passed, всего 428 файлов).
- D-erf: объявлены зависимости `erf-build → epf-build`, `erf-dump → epf-dump`;
  проверена установка отдельных скиллов и отсутствие других незадекларированных ссылок.
- D-8a: `install-deps --apply` использует node + npm-cli.js, безопасно декодирует
  вывод Windows, сохраняет диагностику и тайм-ауты; `diagnose` корректно определяет npm.
- D-8b: Chromium recovery — очистка partial/`__dirlock`, stdlib-распаковка с маркером
  `INSTALLATION_COMPLETE`; `web-publish` патчит SRVROOT для любого каталога Apache и
  диагностирует отсутствие `wsap24.dll` (2 новых overlay-патча).
- L-3/L-10: uninstall удаляет пустые каталоги Toolkit, offline-подсказка `fetch`,
  актуализированный NOTICE; версия 0.3.0-beta.2.

## v0.3.0-beta.1 — этап 1 (ожидает независимой приёмки)

- Полный закреплённый набор `cc-1c-skills` 81/81: добавлены 31 скилл и оба runtime-порта
  (Python/PowerShell), lock фиксирует все 402 файла исходников и отдельный tooling-компонент
  `cc-1c-skills-tooling` (hooks, `switch.py`, `.v8-project.example.json`, руководства, MIT,
  ревизия `84ea5e14e9dcd17ef433973321d1521d8ce525a9`).
- 15 агентных адаптеров (добавлены Augment, Cline, Kilo Code, Kiro, Roo Code, Windsurf,
  Yandex Code Assistant), user/project scope, универсальный формат Agent Skills описан
  отдельно и не считается платформой.
- Установщик: `--scope`, `--project-dir`, `--runtime`, `--allow` (явный opt-in для
  `build`, `database`, `web-testing`, `admin`), `--interactive`, `--hermes-profile`,
  изолированные manifest для профилей Hermes и нестандартных каталогов,
  `--with-hooks`, `--with-upstream-tools`, команды `diagnose` и `install-deps`.
- Прежние 8 профилей, 50 ID, 8 corrective patches, CLI и защищённый MCP сохранены;
  `full` расширен до 81 скилла с обязательным явным согласием на гейтированные возможности.
- Зависимости закреплены (`requirements-upstream.txt`, hash-lock `requirements-runtime.lock`);
  матрица QA и отчёт этапа 1 добавлены; этап 2 не начат.

## v0.2.0-beta.2

- D-02. Mandatory migration to isolated OpenSSH forced command, ROCTUP loopback bind and Bearer rejection probes. Rotate old tokens. [Setup](https://github.com/davins526/1c-agent-toolkit/blob/v0.2.0-beta.2/docs/onec-runtime.md).
- D-01. Checkout-local LF and strict SHA-256 verification of canonical Git bytes.
- D-03. Validate parameters against advertised tool schemas before forwarding.
- [Synthetic benchmark](https://github.com/davins526/1c-agent-toolkit/tree/v0.2.0-beta.2/benchmark) prepared, not executed. 50 skills, 8 patches. Independent 1C and SSH acceptance pending.


Изменения версионируются по Semantic Versioning. Предварительные версии
не означают прохождение всех критериев окончательного релиза.

## 0.2.0-beta.1 — 2026-12-11

- Восемь воспроизводимых исправлений по девяти исходным FAIL-сценариям;
  независимая повторная приёмка ожидается, результаты не переписаны.
- ROCTUP/1c-mcp-toolkit закреплён как отдельный GPL-компонент; два готовых скилла
  доступны как optional reference pack без замены прежних 50 ID.
- MCP SDK gateway: фиксированная база, allowlist, запрет production query/BSL,
  отдельные endpoints/токены. Реальные серверные права проверяет оператор.
- Производные скрипты патчатся при установке после проверки SHA-256;
  оригинальный кеш не меняется, provenance содержит ID исправлений.
- [Передача тестировщику](docs/qa-handoff-0.2.md).

## 0.1.0-beta.1 — 2026-12-11

Первая предварительная версия дистрибутива существующих компонентов.

- Выбран MIT-источник `Nikolay-Shirokov/cc-1c-skills`, Python-порт,
  commit `052f5bb18f7120f033f2f302fd4ddb5945db3edb`, автор Nick Shirokov.
- Добавлены каталог, профили, закрепление исходников и сохранение происхождения.
- Реализованы команды установки, обновления, удаления, проверки и dry-run.
- Добавлены документированные адаптеры агентов и опциональный контекст ролей.
- Добавлена отдельная настройка MCP из локального проверенного JAR.
- Подготовлены русская/английская документация, рабочие сценарии и определения benchmark.

Ограничения: обнаружение скиллов живыми агентами, выполнение задач в платформе 1С
и реальное окружение MCP требуют отдельных испытаний. Определения benchmark
не являются результатами сравнительных экспериментов. Фактические результаты
проверок и их среда фиксируются в [отчёте](docs/implementation-report.md).

## Unreleased

Следующие изменения и критерии готовности — в [roadmap](docs/roadmap.md).
