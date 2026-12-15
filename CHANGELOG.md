# Changelog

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
