![1C Agent Toolkit](docs/assets/banner.svg)

# 1C Agent Toolkit

[Русский](README.md) · [English](README.en.md) · [Установка](docs/start.md) · [Каталог](docs/catalog.md) · [Участие](CONTRIBUTING.md)

[![Alpha](https://img.shields.io/badge/candidate-v0.9.0--alpha.1-305ba0)](https://github.com/davins526/1c-agent-toolkit/tree/feature/independent-benchmark)
[![CI](https://github.com/davins526/1c-agent-toolkit/actions/workflows/ci.yml/badge.svg?branch=feature%2Findependent-benchmark)](https://github.com/davins526/1c-agent-toolkit/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/toolkit-MIT-08796c)](LICENSE)
![Windows and Linux](https://img.shields.io/badge/Windows%20%7C%20Linux-Python%203.11%2B-334155)
[![81 skills](https://img.shields.io/badge/skills-81-08796c)](docs/catalog.md)

Набор инструментов для разработки на **1С:Предприятии** с AI-агентами. Установите нужные скиллы, чтобы агент мог изучить XML-выгрузку конфигурации, изменить форму или проверить расширение. Для запросов и выполнения BSL в тестовой базе можно подключить MCP.

- **Выборочная установка** · Один скилл, профиль по роли или весь каталог.
- **Контроль изменений** · Предпросмотр операций, проверка хешей и защита локальных правок.
- **Работа с файлами** · После загрузки зависимостей анализ XML не требует подключения к базе.

### Независимое тестирование

[Подготовка пакета](docs/independent.md) отделяет задания и синтетические входы от эталонов. Проверяющий получает шаблоны для семи кейсов и сравнения расхода токенов в трёх парах запусков. Независимые результаты пока не получены.

### Автономная работа

[Восстановление задачи, маршрутизация и отладка](docs/autonomy.md) · [Семь прикладных сценариев](benchmark/applied/README.md) · [Статус приёмки](docs/readiness.md)

Команда `task brief` показывает незакрытые требования и следующий шаг. Команда `debug` проверяет точечное исправление агента в отдельной копии. Для сборки и проверки интерфейса нужны разрешённая тестовая база и клиент 1С.

### От кнопки до кода

В [0.9.0-alpha.1](docs/release-notes.md) агент может проследить вызовы из команды «Рассчитать» до функции расчёта НДС и найти её по строке из стека. Попробуйте на примере из репозитория после установки зависимостей.

```sh
python scripts/toolkit.py knowledge build benchmark/end-to-end/B-ui-defects/sources
python scripts/toolkit.py knowledge trace benchmark/end-to-end/B-ui-defects/sources Рассчитать
```

Для «Очистить» тот же анализ обнаружит пустой обработчик. Проверка поведения кнопки требует запуска клиента. [Поиск зависимостей, разбор стека и память решений](docs/knowledge.md).

## Как это работает

Найдём скиллы для метаданных. На снимке показаны первые шесть записей из JSON-ответа CLI в PowerShell.

![PowerShell — metadata](docs/assets/metadata.png)

Скилл `form-info` прочитал [демонстрационную форму](benchmark/end-to-end/B-ui-defects/task.md) и нашёл три кнопки. Строка локального пути скрыта. Наличие кнопки в XML ещё не подтверждает выполнение команды.

![form-info · PowerShell](docs/assets/form.png)

## Быстрый старт

Нужны Git, Python 3.11+ и установленный агент. В активированном виртуальном окружении выполните команды ниже. Для другого агента замените codex его ID.

```sh
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
git switch feature/independent-benchmark
python -m pip install -r requirements-upstream.txt
python scripts/toolkit.py detect
python scripts/toolkit.py install --agent codex --profile developer --dry-run
```

Проверьте пути в плане. Если они верны, установите профиль и перезапустите агент после проверки.

```sh
python scripts/toolkit.py install --agent codex --profile developer
python scripts/toolkit.py verify --agent codex
```

[Windows и Linux с нуля · Обновление и удаление · Ошибки](docs/start.md)

## Адаптеры агентов

| Agent | CLI ID | Agent | CLI ID |
|---|---|---|---|
| Codex CLI | `codex` | Claude Code | `claude-code` |
| Hermes Agent | `hermes` | OpenCode | `opencode` |
| Cursor | `cursor` | GitHub Copilot CLI | `github-copilot` |
| Gemini CLI | `gemini-cli` | DeepSeek Harness | `deepseek-harness` |
| Augment | `augment` | Cline | `cline` |
| Kilo Code | `kilo-code` | Kiro | `kiro` |
| Roo Code | `roo-code` | Windsurf | `windsurf` |
| Yandex Code Assistant | `yandex-code-assistant` | | |


Адаптер определяет путь установки. Запуск каждого клиента и поддержка MCP проверяются отдельно. [Матрица совместимости](docs/compatibility.md)

## Каталог скиллов

| Задача | Скиллы |
|---|---|
| Изучить конфигурацию | `cf-info`, `meta-info` |
| Создать и проверить расширение | `cfe-init`, `cfe-validate` |
| Изменить форму или схему компоновки данных | `form-add`, `skd-edit` |

[Все скиллы (81)](docs/catalog.md) · [13 профилей](catalog/profiles.json) · `python scripts/toolkit.py list --tag metadata`

**Глубина проверки.** У 15 адаптеров проверена работа с файлами. В Hermes подтверждено чтение инструкций сборщиком промпта и открытие скилла. Для Windsurf используется резервный путь. Выполнение задания моделью требует отдельной проверки.

## От задачи до проверки

1. Выберите [сценарий работы](workflows/README.md). Для длинной задачи включите [Context Engine](docs/context.md) и сохраните критерии до начала правок.
2. Перед запуском проверьте окружение через `python scripts/toolkit.py preflight`. Для настольного клиента используйте Computer Use, для веб-клиента — [web-test](workflows/web-testing.md) на разрешённой копии.
3. Проверьте действие под целевой ролью и сравните результат с независимым эталоном. [Критерии приёмки](docs/acceptance.md) · [Текущее состояние](docs/readiness.md) · [Установка и откат](docs/install.md).

## MCP · ROCTUP

Эта команда загружает закреплённую версию и проверяет SHA-256. Обработка не запускается.

```sh
python scripts/toolkit.py runtime prepare --checkout .toolkit/roctup
```

Оператор настраивает отдельную ВМ на базу, Bearer и ограниченную команду SSH. В тестовой копии запросы и BSL разрешаются раздельно. В продуктивной базе шлюз разрешает только метаданные и справку BSL. [Настройка и границы защиты](docs/onec-runtime.md)

## Примеры заданий агенту

> Изучи XML-выгрузку и перечисли реквизиты документа «Заказ». Для каждого укажи файл-источник. Ничего не меняй.

> В копии расширения добавь форму списка. Проверь регистрацию формы и покажи diff. Не подключайся к базе.

## Архитектура

```mermaid
flowchart TB
  A["cc-1c-skills"] --> B["Installer · hashes + patches"]
  B --> C["Agent skills"]
  C --> D["XML / BSL"]
  D --> H["Build and client tests"]
  H --> I["Acceptance"]
  C -.-> J["Local task state"]
  J -.-> I
  C -. "Optional SSH stdio" .-> E["Policy gateway"]
  subgraph VM["Isolated VM"]
    E -->|"Loopback + Bearer"| F["ROCTUP MCP"]
    F --> G["1C:Enterprise"]
  end
  G --> I
```

## Независимое тестирование

Исходный независимый прогон до исправлений охватил 50 скиллов и 161 сценарий.

| PASS | FAIL | BLOCKED |
|---:|---:|---:|
| 150 | 9 | 2 |

Для девяти ошибок подготовлено восемь исходных патчей. Эти цифры относятся к исходному прогону. Приёмка безопасности и прикладного сценария для 1.0 ещё не подтверждена. [QA](docs/qa-handoff-0.2.md) · [Исправления](docs/defect-fixes.md) · [Benchmark](benchmark/end-to-end/README.md)

## Безопасность

Проверяйте изменения в копии проекта. Не передавайте агенту токены, прямой адрес базы или доступ к оболочке шлюза. Без сетевой изоляции оставьте MCP выключенным. [Security policy](SECURITY.md)

## FAQ

**Что проверяет verify?** Файлы установки. Для проверки поведения дайте агенту задачу на чтение копии XML.

**Как установить всё?** Сначала изучите разрешения в плане установки.

```sh
python scripts/toolkit.py install --agent codex --profile full --allow build,database,web-testing,admin --dry-run
```

## Лицензии и благодарности

- [Toolkit · MIT](LICENSE) — Daniil Goncharov.
- [cc-1c-skills](https://github.com/Nikolay-Shirokov/cc-1c-skills) — Nick Shirokov · MIT.
- [1c-mcp-toolkit](https://github.com/ROCTUP/1c-mcp-toolkit) — ROCTUP and contributors · GPL v3.

[Third-party notices](THIRD_PARTY_NOTICES.md) · [Как помочь](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
