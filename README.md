# 1C Agent Toolkit

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/davins526/1c-agent-toolkit?include_prereleases)](https://github.com/davins526/1c-agent-toolkit/releases)
[![CI](https://github.com/davins526/1c-agent-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/davins526/1c-agent-toolkit/actions)
[![Agents: documented adapters](https://img.shields.io/badge/Agents-documented%20adapters-yellow.svg)](docs/compatibility.md)
[![Agent Skills](https://img.shields.io/badge/Format-Agent%20Skills-blue.svg)](https://agentskills.io/)

Дистрибутив существующих открытых скиллов для разработки на 1С:Предприятии.
Выберите агента и профиль: Toolkit загрузит закреплённую ревизию источника,
проверит файлы и разместит выбранные компоненты с учётом формата агента.
Дополнительно доступны инструкции ролей, рабочие сценарии и настройка MCP.

**Текущая версия — `0.4.0-beta.2` (этап 2, ожидает независимой приёмки).** Это предварительная версия дистрибутива.
[Профиль Hermes, проектные инструкции и preflight](docs/install.md#at-001) · [BSL LS](mcp/README.md#bsl-probe) · [Приёмка](docs/acceptance.md)

Проверка файлов и установки не доказывает обнаружение скиллов живым агентом,
корректность их выполнения или работу примеров в 1С. Статусы и ограничения
смотрите в [совместимости](docs/compatibility.md), [отчёте этапа 2](docs/stage2-report.md),
[модели приёмки](docs/acceptance.md) и [инструкции QA](docs/qa-handoff-stage2.md).

## Что входит

- Полный [каталог](docs/catalog.md) из 81 закреплённого скилла upstream и профили для разных задач разработчика.
- Загрузка закреплённых upstream-компонентов с проверкой файлов, сохранением лицензии и происхождения.
- Установка, обновление, удаление, проверка целостности, `diagnose`, `install-deps` и режим `dry-run`.
- Явный opt-in для `build`, `database`, `web-testing` и `admin` (`--allow ...`) и выбор runtime `python`/`powershell`.
- Личная (`--scope user`) и проектная (`--scope project --project-dir`) установка для 15 агентных платформ.
- Обнаружение доступных агентов и отдельные адаптеры размещения; универсальный формат Agent Skills не считается отдельной платформой.
- Опциональная упаковка upstream hooks и `.v8-project.json`/справочников в project scope; переключение runtime встроено в `update --runtime`.
- Опциональные [роли](agents/developer/AGENT.md), [сценарии](workflows/README.md)
  и [проверочные задания](benchmarks/README.md).
- Опциональная настройка MCP из локального проверенного JAR; сервер не скачивается автоматически.

Набор полезен разработчикам, аналитикам, тестировщикам и сопровождающим решения 1С.
Это слой отбора, воспроизводимой доставки и адаптации. Существующие скиллы
не переименовываются в собственные разработки Toolkit.

## Источники и авторство

Основной источник — [cc-1c-skills](https://github.com/Nikolay-Shirokov/cc-1c-skills),
автор **Nick Shirokov**, лицензия MIT. Закреплена ревизия
`052f5bb18f7120f033f2f302fd4ddb5945db3edb`: все 81 скилл, Python- и PowerShell-реализации,
ресурсы Playwright/web-test. Опциональный компонент `cc-1c-skills-tooling` использует ту же
MIT-лицензию на ревизии `84ea5e14e9dcd17ef433973321d1521d8ce525a9` (hooks,
`.v8-project.example.json`, руководства, `tests/common/fsutil.mjs`). Установленные компоненты получают
`UPSTREAM-LICENSE` и `TOOLKIT-PROVENANCE.json`, где зафиксированы источник,
ревизия и изменения адаптации. Лицензии зависимостей и ресурсов — в [NOTICE](NOTICE) и
[third-party/README.md](third-party/README.md).

Собственные компоненты Toolkit — установщик, адаптеры, каталог, проверки и документация.
Обзор других инструментов и лицензий — в [исследовании](docs/research.md).
[comol/ai_rules_1c](https://github.com/comol/ai_rules_1c) указан как внешний источник;
его материалы не копируются в эту поставку из-за неоднозначного лицензирования.
Закрытые материалы ИТС и коммерческие конфигурации не распространяются.

## Поддерживаемые агенты

Идентификаторы CLI (15): `hermes`, `claude-code`, `codex`, `opencode`, `cursor`,
`github-copilot`, `gemini-cli`, `deepseek-harness`, `augment`, `cline`, `kilo-code`,
`kiro`, `roo-code`, `windsurf`, `yandex-code-assistant`.

Адаптеры опираются на документированные пути и форматы. Их наличие не означает
проверку всех версий живых агентов: статусы `DOCUMENTED`/`FALLBACK`/`VERIFIED` и точные
источники находятся в [таблице совместимости](docs/compatibility.md). Приоритет
проверки — Hermes, Codex, Claude Code; остальные платформы не объявляются проверенными
без запуска. Общий формат скиллов — Agent Skills (`.agents/skills/`), это формат, а не
самостоятельная агентная платформа.

## Быстрый старт

Требуются Git и **Python 3.11+**. Сам установщик использует стандартную библиотеку
Python. Скриптам upstream могут понадобиться дополнительные зависимости (`lxml`,
`Pillow`, `psutil`, для web-test — Node.js 18+ и Playwright); обычная установка их не
ставит, для точечной установки выбранного профиля используйте `install-deps`.

```bash
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
python -m pip install --require-hashes -r requirements-runtime.lock
python scripts/toolkit.py diagnose --profile developer --strict
python scripts/toolkit.py detect
python scripts/toolkit.py install --agent hermes --profile developer --dry-run
python scripts/toolkit.py install --agent hermes --profile developer
python scripts/toolkit.py verify --agent hermes
# Полный набор 81 скилла: гейтированные возможности требуют явного --allow
python scripts/toolkit.py install --agent hermes --profile full --allow build,database,web-testing,admin --dry-run
```

На Linux используйте `python3`, если команда `python` отсутствует.
`dry-run` показывает выбор и назначения без загрузки и записи. Он не подменяет
проверку содержимого upstream и конфликтов отдельных файлов во время установки.
Не используйте `--replace-local`, пока не изучены обнаруженные конфликты.

### Windows

```powershell
.\scripts\install.ps1 -Agent hermes -Profile developer -DryRun
.\scripts\install.ps1 -Agent hermes -Profile developer
python scripts/toolkit.py verify --agent hermes
```

Если выполнение локального PowerShell-скрипта ограничено политикой, используйте
Python-команду из быстрого старта. Менять политику безопасности не требуется.

### Linux

```bash
bash scripts/install.sh --agent hermes --profile developer --dry-run
bash scripts/install.sh --agent hermes --profile developer
python3 scripts/toolkit.py verify --agent hermes
```

Для других агентов замените `hermes` нужным идентификатором. Подробности,
изолированная пробная установка и зависимости — в [руководстве](docs/install.md).

## Профили и каталог

| Профиль | Назначение |
|---|---|
| `minimal` | Базовые компоненты для начала работы |
| `developer` | Разработка XML-исходников объектов, форм и отчётов |
| `analyst` | Исследование XML метаданных, форм и СКД |
| `architect` | Анализ метаданных, расширений и подсистем |
| `tester` | Валидаторы XML-исходников |
| `integration` | Создание и анализ пакетов XDTO |
| `devops` | Анализ и проверка исходников конфигурации и расширений |
| `housing` | Общие инструменты исследования исходников проекта ЖКХ |
| `full` | Все 81 скилл закреплённого набора; `build`/`database`/`web-testing`/`admin` требуют `--allow` |
| `build` | Сборка/выгрузка EPF/ERF; требуется `--allow build` и платформа 1С |
| `database` | Операции с ИБ (создание, загрузка, выгрузка, обновление); требуется `--allow database` |
| `web` | Публикация и web-тесты; требуются `--allow web-testing,admin`, Node.js и Playwright |
| `admin` | Административные source/support/repository/publication операции; требуется `--allow admin` |

Профиль выбирает доступные компоненты, а не гарантирует полное покрытие предметной
области. В частности, `housing` не содержит коммерческую конфигурацию ЖКХ
и не предполагает её метаданные. Точный состав — в [каталоге](docs/catalog.md).
Прежние восемь профилей не расширены новыми опасными возможностями; `full` теперь
предоставляет все 81 скилл, но гейтированные возможности по умолчанию не активируются.
Для `--runtime powershell` нужен доступный `powershell`/`pwsh`; доступность
зависимостей и рантаймов проверяет `python scripts/toolkit.py diagnose`.

```bash
python scripts/toolkit.py list --agent hermes
python scripts/toolkit.py list --tag metadata
python scripts/toolkit.py list --category development
```

Для отдельных компонентов повторяйте `--skill` с существующими ID из каталога.
Необходимые зависимости выбираются по декларациям поставки. Экспериментальные
компоненты не должны включаться в обычную установку без явного выбора.

## Роли и команда

```bash
python scripts/toolkit.py install --agent hermes --profile developer --team --dry-run
python scripts/toolkit.py install --agent hermes --profile developer --team
```

`--team` добавляет подготовленный для агента способ использования ролей. Шаблоны ролей для
claude-code, codex, opencode и cursor содержат [AGENTS.md](AGENTS.md), включая обязательное
правило проверки результата с позиции пользователя. Hermes читает `AGENTS.md` из рабочего
каталога проекта (официальный механизм контекста), поэтому правило действует при работе
в checkout Toolkit; для остальных адаптеров — в пределах поддерживаемых форматов.
Для Claude Code, Codex, OpenCode и Cursor предусмотрены файловые адаптеры ролей.
Для Hermes инструкции ролей остаются в checkout `agents/` для передачи контекста;
флаг сообщает об использовании штатного runtime-делегирования. Создание и вызов
подагентов выполняются механизмом самого агента. Общего API запуска команды нет.
Установщик не запускает автономных исполнителей и не даёт им доступ к базам.
Порядок работы и последовательный режим — в [сценариях](workflows/README.md).

## MCP

MCP необязателен. [Руководство MCP](mcp/README.md) описывает источники, разрешения
и ограничения. Настройка выполняется через `scripts/mcp.py`; без `--apply`
команды изменения показывают предварительный план.

Передайте путь к полученному из проверенного источника JAR и ожидаемую SHA-256.
Toolkit не скачивает и не запускает произвольный сервер при установке скиллов.
Команда `check` отдельно запускает настроенный сервер и проверяет `initialize`
и `tools/list`; это не проверка выполнения инструментов и не испытание 1С.
Существующий YAML может потребовать `PyYAML`. Для DeepSeek Harness настройка MCP
выполняется вручную по документации адаптера.

## Обновление и удаление

```bash
git pull --ff-only
python scripts/toolkit.py update --agent hermes --profile developer --dry-run
python scripts/toolkit.py update --agent hermes --profile developer
python scripts/toolkit.py uninstall --agent hermes --dry-run
python scripts/toolkit.py uninstall --agent hermes
```

Обновление использует ревизию, закреплённую в текущем checkout Toolkit.
Для конкретной версии клонируйте/переключите соответствующий опубликованный тег
и изучите план перед установкой. Локально изменённые управляемые файлы вызывают
конфликт; явная замена сохраняет резервную копию. Удаление затрагивает только
учтённые установщиком файлы и проверяет их состояние.

## Передать ссылку агенту

> Изучи репозиторий https://github.com/davins526/1c-agent-toolkit.
> Определи мою агентную систему, проверь совместимость и зависимости.
> Покажи dry-run установки профиля developer и объясни состав.
> Установи подходящие компоненты, сохрани лицензии и проверь размещение.
> Не перезаписывай существующие настройки без разрешения. Отдельно проверь,
> обнаруживает ли их агент, и не называй эту проверку выполненной без запуска.

Пример рабочей задачи после установки: «Исследуй метаданные доступного тестового
проекта, найди причину ошибки из стека, подготовь минимальный патч и проверь его
по критериям». Применение к рабочей базе требует установленных пользователем
границ и полномочий; ссылка на репозиторий их не заменяет.

## Безопасность и ограничения

Проверяйте источник, ревизию, лицензии и действия устанавливаемых инструкций.
Не храните в репозитории пароли, рабочие выгрузки и персональные данные.
Риски prompt injection, внешних инструментов и правила сообщения об уязвимостях
описаны в [SECURITY.md](SECURITY.md). Общие рабочие правила — в [AGENTS.md](AGENTS.md).

Предварительная версия не закрывает весь целевой перечень возможностей ТЗ.
Работа с платформой 1С, интеграции с реальными серверами и обнаружение скиллов
живыми агентами требуют отдельных испытаний. Сравнительные показатели
«качества ИИ» без экспериментов не публикуются.

## Развитие и участие

[Roadmap](docs/roadmap.md) · [Вклад в проект](CONTRIBUTING.md) ·
[Changelog](CHANGELOG.md) · [Issues](https://github.com/davins526/1c-agent-toolkit/issues)

Сначала предлагайте проверенный существующий компонент с подходящей лицензией.
Новый скилл оправдан, если нужная возможность отсутствует и даёт самостоятельную
пользу. Собственный код Toolkit распространяется по [MIT](LICENSE);
сторонние компоненты сохраняют свои лицензии и авторство — см. [NOTICE](NOTICE).


## 0.3.0-beta.2 (этап 1)

Полный набор 81/81 из `cc-1c-skills`, 15 агентных адаптеров, user/project scope,
runtime `python`/`powershell`, явный opt-in `build`/`database`/`web-testing`/`admin`,
`diagnose`, `install-deps`, изолированные manifest Hermes-профилей и опциональная
упаковка upstream hooks/справочников, runtime guard CLI и [политика безопасности](docs/cli-policy.md).
Отчёт beta.2: [docs/stage1-beta2-report.md](docs/stage1-beta2-report.md), инструкция QA:
[docs/qa-handoff-beta2.md](docs/qa-handoff-beta2.md). Статус beta до независимой приёмки;
этап 2 не начат.

## 0.2.0-beta.2

**MCP migration required:** [isolated SSH setup and token rotation](docs/onec-runtime.md) · [Benchmark](benchmark/README.md)

Сохранены 50 XML-скиллов и CLI. Исправления применяются из версионированных
patches после проверки исходных хешей; кеш оригинала не изменяется.
Интеграция ROCTUP (GPL-3.0, отдельный внешний компонент):
[настройка](docs/onec-runtime.md), [правила доступа](rules/onec-runtime.md),
[отчёт для тестировщика](docs/qa-handoff-0.2.md). Статус beta до независимой приёмки.

```bash
python scripts/toolkit.py update --agent hermes --dry-run
python scripts/toolkit.py update --agent hermes
python scripts/toolkit.py runtime --help
```
