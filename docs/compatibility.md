# Совместимость агентных систем

Проверено по официальным источникам 11 декабря 2026 года. Матрица описывает локальные каталоги, а не все облачные продукты с похожими названиями. Фактический запуск агентов и выполнение задач 1С в рамках этого исследования не проводились.

| Система / ID | Личный каталог по умолчанию | Каталог проекта | Статус исследования | Официальный источник |
|---|---|---|---|---|
| Hermes / `hermes` | `~/.hermes/skills/` | `.hermes/skills/` и совместимые проектные корни по настройкам версии | `documented-only`, основной целевой агент | [Skills System](https://hermesagent.com/docs/user-guide/features/skills) |
| Claude Code / `claude-code` | `~/.claude/skills/` | `.claude/skills/` | `documented-only` | [Skills](https://code.claude.com/docs/en/skills) |
| Codex CLI / `codex` | `~/.agents/skills/` | `.agents/skills/` по пути от cwd до корня репозитория | `documented-only` | [Build skills](https://learn.chatgpt.com/docs/build-skills) |
| OpenCode / `opencode` | `~/.config/opencode/skills/` | `.opencode/skills/` | `documented-only` | [Skills](https://opencode.ai/docs/skills/) |
| Cursor / `cursor` | `~/.cursor/skills/` | `.cursor/skills/` и `.agents/skills/` | `documented-only`, см. изменение адреса документации ниже | [исходный адрес документации](https://cursor.com/docs/skills) |
| Copilot CLI / `github-copilot` | `~/.copilot/skills/` | `.github/skills/`, `.claude/skills/`, `.agents/skills/` | `documented-only` | [Add skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) |
| Gemini CLI / `gemini-cli` | `~/.gemini/skills/` | `.gemini/skills/` | `documented-only` | [Agent Skills](https://geminicli.com/docs/cli/skills/) |
| DeepSeek Harness / `deepseek-harness` | `~/.dsh/skills/` | `.dsh/skills/`, `.agents/skills/` | `documented-only`, требует подключённого провайдера | [Filesystem provider](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/skill-filesystem/README.md) |

На Windows `~` обозначает домашний каталог пользователя процесса, который запускает агента; внутри WSL это Linux-каталог пользователя WSL. Копирование в Windows-home не делает файлы доступными агенту внутри WSL автоматически. macOS использует те же home-relative пути, но проверка конкретного агента на macOS отдельно не проведена.

## Общее ядро

Используется [Agent Skills](https://agentskills.io/specification): отдельный каталог с `SKILL.md`, YAML-frontmatter `name` и `description`, затем Markdown-инструкция. Имя должно совпадать с каталогом, состоять из строчных букв, цифр и одиночных дефисов, иметь длину до 64 символов. Описание — непустое, до 1024 символов. Скрипты и справочные материалы располагаются рядом и адресуются относительными путями. Upstream-материалы не переписываются в одинаковые новые скиллы: сохраняются имя, лицензия и ссылки на исходник. Каталог Toolkit отдельно хранит версию, риск и статус проверки; дополнительные поля производителя не копируются слепо в другого агента.

Наличие стандартного формата не предоставляет агенту доступ к платформе 1С, COM, тестовой базе или MCP. Эти зависимости устанавливаются и проверяются отдельно. Установка не добавляет разрешения на чтение рабочих баз или запуск административных команд.

## Профили, переопределения и коллизии

**Hermes.** Указанный путь относится к агенту по умолчанию. `HERMES_HOME` и именованные профили могут менять корень. Внешние каталоги задаются `skills.external_dirs`, а каталог новых скиллов — `skills.create_dir`. Установщик не должен редактировать конфигурацию без решения владельца. Одинаковые имена могут скрывать друг друга по приоритету: project, local, create_dir, external_dirs. Внешний каталог не защищён от записи самим Hermes, если файловые права разрешают её. Для проверки использовать `hermes skills list`, затем явный `/1c-...` в новой тестовой сессии. Штатный Hub поддерживает `hermes skills install` и taps, однако публикация в таком формате не считается проверенной без отдельного теста каталога.

**Claude Code.** Личные, проектные и управляемые скиллы имеют разные приоритеты. Сохранить уже существующие каталоги и проверить одноимённые команды. Служебный файл проекта не должен называться `manifest.json` в корне `~/.claude/skills/`: в версиях до v2.1.280 такой файл мог приводить к перемещению перечисленных каталогов в `.trash`. Не копировать туда манифест установщика. Явный вызов: `/1c-...`.

**Codex.** Актуальный документированный пользовательский путь — `~/.agents/skills/`. Старый путь `~/.codex/skills/` не принимается здесь за актуальный только по привычке. Одноимённые скиллы из разных корней могут отображаться отдельно; они не сливаются. Проверить `/skills` и явное упоминание `$1c-...`. Адаптер относится к локальному CLI/IDE, а установка в размещаемый сервис личных скиллов ChatGPT является отдельным механизмом.

**OpenCode.** Кроме собственного каталога, читает совместимые корни `~/.claude/skills/` и `~/.agents/skills/`. В текущей документации V2 идентификатор выводится из пути; позднее зарегистрированный источник перекрывает прежний. Поэтому копирование одного набора во все корни одновременно нежелательно. Проверьте версию: поведение V1 и V2 отличается. Реестр задаёт стандартный global-path, а дополнительные `skills` entries и переменные окружения должны проверяться в реальном окружении.

**Cursor.** При проверке `https://cursor.com/docs/skills` перенаправлял на `https://docs.grok.com/build/agents-window/skills`. Страница сохраняет пути `.cursor/skills/` и `~/.cursor/skills/`, а также `.agents/skills/`; это наблюдение адреса и документации, а не утверждение о поведении любой установленной версии Cursor. Облачные агенты не получают локальные файлы только от копирования в home. Проверить список `/` именно в установленном продукте; при несовпадении повторно проверить его документацию. Команда версии в реестре отсутствует, чтобы не путать CLI редактора и CLI агента.

**Copilot.** Домашний адаптер предназначен для Copilot CLI. Для cloud agent и code review нужен поддерживаемый репозиторный каталог, например `.github/skills/`. Не считать пользовательскую установку настройкой облачного агента. Отсутствие инструмента в `allowed-tools` само по себе не гарантирует отдельного запроса разрешения: сохраняются настройки и ранее выданные права.

**Gemini CLI.** Читает также `~/.agents/skills/` и `.agents/skills/`. В одном уровне shared alias приоритетнее `.gemini/skills/`. Проверить `gemini skills list --all` или `/skills list`; после изменения использовать `/skills reload`. Управление пользовательскими и проектными скиллами различается параметром scope.

**DeepSeek Harness.** Механизм подтверждён [документацией подсистемы](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md). Нужны registry `dsh-skill`, filesystem provider `dsh-skill-filesystem` и consumer `dsh-tool-skill` в активной композиции. Пользовательский корень зависит от `DSH_HOME` (по умолчанию `~/.dsh`), shared-корень — от `DSH_AGENTS_HOME` (`~/.agents`). Поддерживаются прямые каталоги `<root>/<name>/SKILL.md`; рекурсивная загрузка по произвольным категориям не поддерживается. Именно поэтому адаптер распрямляет категории исходного репозитория в один уровень. Универсальная CLI-команда версии не зафиксирована: проверить справку установленной сборки и её композицию.

## Что проверять после установки

1. Записать версию агента и точный каталог, включая WSL, контейнер или профиль.
2. Проверить размещение полного скилла и отсутствие потери относительных ресурсов.
3. Открыть штатный список скиллов агента; найти один выбранный `1c-...`.
4. Попросить агента явно применить этот скилл к синтетическому заданию без доступа к рабочей базе.
5. Проверить, что агент запросил недостающие метаданные и версию 1С, а не придумал их, и отделил выполненные проверки от запланированных.
6. Сохранить команду, версию, результат и ограничения. Только после этого отмечать фактическую runtime-проверку данной пары «агент + версия».

Успешные изолированные тесты файлового установщика подтверждают копирование, сохранение пользовательских файлов и удаление компонентов. Они не заменяют шаги 3–6 и не подтверждают улучшение качества ответов модели.

## Команды проверки версии

В реестре команды представлены массивами аргументов, чтобы исключить shell-интерполяцию. `hermes --version`, `claude --version`, `codex --version`, `opencode --version`, `copilot --version` и `gemini --version` предназначены для best-effort диагностики доступных CLI. Наличие команды ещё не подтверждает минимальную совместимую версию; поддержка формата проверяется отдельно. Не запускать автообновление агента ради проверки версии.

Дополнительные первичные справочники: [Hermes CLI](https://hermesagent.com/docs/reference/cli-commands), [Claude Code CLI](https://code.claude.com/docs/en/cli-reference), [OpenCode CLI](https://opencode.ai/docs/cli), [Gemini CLI commands](https://geminicli.com/docs/reference/commands/).

## Специализированные субагенты

Повторно использовать проверенные upstream-инструкции ролей. При адаптации преобразовывать оболочку файла, сохранять авторство и записывать исходный commit. Навыки и роль — разные сущности: `SKILL.md` не становится субагентом после копирования в каталог `agents`.

| Система | Личный native-каталог | Формат постоянной роли | Статус адаптации по документации | Источник |
|---|---|---|---|---|
| Hermes | Отдельный каталог постоянных файлов субагентов не подтверждён | `delegate_task` получает `goal` и `context`; upstream-роль можно передать как контекст задачи | Runtime-делегирование подтверждено; файловый адаптер не заявлен | [Delegation](https://hermesagent.com/docs/user-guide/features/delegation) |
| Claude Code | `~/.claude/agents/` | `.md`, YAML `name`, `description`, далее prompt | `documented-only` | [Subagents](https://code.claude.com/docs/en/sub-agents) |
| Codex CLI | `~/.codex/agents/` | `.toml`, `name`, `description`, `developer_instructions` | `documented-only` | [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) |
| OpenCode V2 | `~/.config/opencode/agents/` | `.md`, YAML `description`, `mode: subagent`, далее prompt; ID из имени файла | `documented-only`, проверять V2 | [Agents](https://opencode.ai/docs/agents/) |
| Cursor editor | `~/.cursor/agents/` | `.md`, YAML `name`, `description`, далее prompt | `documented-only`, локальный editor; см. redirect документации | [Subagents](https://cursor.com/docs/subagents) |
| Copilot CLI | `~/.copilot/agents/` | Markdown agent profile; конкретные поля сверять с версией | `documented-only` | [Custom agents](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/invoke-custom-agents) |
| Gemini CLI | `~/.gemini/agents/` | `.md`, YAML `name`, `description`, опционально `kind: local`, далее prompt | `documented-only` | [Subagents](https://geminicli.com/docs/core/subagents/) |
| DeepSeek Harness | Путь для прямой установки роли в реестре не задаётся | Composition: сервис `dsh-subagent`, backend-провайдер и tool-consumer | Runtime-делегирование подтверждено; безопасный файловый адаптер не заявлен | [Subagent service](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent/README.md) |

Для проектного scope у Claude, Codex, OpenCode, Cursor и Gemini убрать `~/` из соответствующего пути. У Copilot проектные роли живут в `.github/agents/`. У Cursor домашний путь ролей относится к editor и self-hosted worker; legacy CLI и hosted Cloud Agents требуют проектный путь. Не создавать скрытую фиктивную папку `~/.hermes/agents/` и не выдавать её за поддерживаемый механизм.

Codex custom-agent наследует MCP и разрешения родителя; настройки `mcp_servers`, sandbox и approval в файле роли не переопределяют родителя. Claude и Gemini умеют inline-MCP у ролей, но этот вариант требует отдельной проверки доверия и не нужен для базовой переносимости. Модель и effort не фиксируются адаптером без выбора пользователя. Отсутствие `tools` обычно наследует доступ родителя, поэтому ограничения upstream-роли следует переносить только на реальные native-имена инструментов, а не на придуманные аналоги.

В Hermes профиль агента и субагент — разные механизмы. Профиль содержит собственные настройки, идентичность и данные; не создавать несколько профилей только ради формального наличия шести ролей. Для задачи делегирования передавать upstream-инструкцию роли вместе с достаточным контекстом, путями к исходникам, ограничениями и критерием готовности.

## Native-конфигурация MCP

| Система | Личный конфигурационный файл по умолчанию | Ключ серверов / отличие | Документация |
|---|---|---|---|
| Hermes | `~/.hermes/config.yaml` | YAML `mcp_servers`; stdio `command` строка, `args` массив, `env` mapping | [MCP reference](https://hermesagent.com/docs/reference/mcp-config-reference) |
| Claude Code | `~/.claude.json` | JSON `mcpServers` для user scope; project `.mcp.json`; HTTP требует `type: http` | [MCP](https://code.claude.com/docs/en/mcp) |
| Codex CLI | `~/.codex/config.toml` | TOML `[mcp_servers.<name>]`; `command`, `args`; HTTP `url` | [MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) |
| OpenCode V2 | `~/.config/opencode/opencode.json` или `.jsonc` | JSONC `mcp.servers.<name>`; local `command` массив, `environment`; `disabled`, а не `enabled` | [MCP servers](https://opencode.ai/docs/mcp-servers/) |
| Cursor | `~/.cursor/mcp.json` | JSON `mcpServers`; project `.cursor/mcp.json` | [MCP](https://cursor.com/docs/mcp) |
| Copilot CLI | `~/.copilot/mcp-config.json` | JSON `mcpServers`; `COPILOT_HOME` меняет корень; stdio в примере `type: local`, command/args | [MCP servers](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) |
| Gemini CLI | `~/.gemini/settings.json` | JSON `mcpServers`; user/project scope; stdio `command`, `args`, `env` | [MCP server](https://geminicli.com/docs/tools/mcp-server/) |
| DeepSeek Harness | Конкретный общий файл не фиксируется | Cordis composition `dsh-mcp-manager` с `config.servers` или отдельные server rows; не стандартный `mcp.json` | [MCP manager](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md) |

Это описание native-схем, а не перечень уже настроенных подключений. Нельзя использовать один JSON-блок для всех клиентов. В частности, старый OpenCode-формат `mcp.<name>` нельзя выдавать за текущий native V2, а `mcpServers` не является правильным корневым ключом TOML Codex или YAML Hermes.

При автоматизации сначала определить активный home, профиль и версию, прочитать имеющийся файл, показать точный план и сделать резервную копию. Добавлять только собственные серверные записи, сохранять остальные ключи и отказываться при конфликте имён или повреждённом конфиге. Не преобразовывать JSONC в JSON с потерей комментариев молча. Не записывать credentials в репозиторий или отчёт. Использовать предусмотренные клиентом ссылки на переменные окружения; синтаксис подстановки различается (например, у OpenCode `{env:NAME}`).

MCP проверять по уровням: существование зависимости, запуск процесса, корректный handshake, получение `tools/list`, затем безопасный вызов реального инструмента по его возвращённой схеме. Подключение сервера не доказывает правильность адреса базы или наличие необходимых прав. Пока endpoint, локальный executable или данные авторизации отсутствуют, результат должен быть `blocked` с конкретной причиной. Не выдумывать названия MCP-инструментов для отчёта об успешной установке.

## Сценарий установки по одной ссылке

Агент получает URL Toolkit и читает bootstrap-инструкцию, выбирает состав профиля, получает upstream-компоненты по зафиксированным версиям и проверяет их хеши/лицензии. Затем определяет собственную систему и active home, проверяет конфликты, выполняет dry-run, устанавливает выбранные скиллы и поддерживаемые файловые роли. MCP-конфиг формируется только для подтверждённого формата и доступного сервера. Неподдерживаемый этап остаётся явно обозначенным; отсутствие native-ролей в Hermes не скрывается созданием похожей папки.

Итоговый отчёт должен отдельно показывать: файлы размещены, агент обнаружил скиллы, роли обнаружены, MCP handshake прошёл, безопасный tool-call прошёл, тест 1С выполнен. Один зелёный статус «всё установлено» без этих наблюдений не считается доказательством полной готовности.
