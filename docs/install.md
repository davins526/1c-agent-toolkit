# Установка и обслуживание

Перед выполнением прочитайте [совместимость](compatibility.md), [каталог](catalog.md)
и ограничения выбранного upstream. Команды ниже запускаются из корня checkout
Toolkit. Python должен быть версии 3.11 или новее; для Linux заменяйте `python`
на `python3`, если так называется ваш интерпретатор.

## Предпосылки

Git нужен для клонирования и выбора опубликованной версии Toolkit. Установщик
использует только стандартную библиотеку Python; сторонние скиллы могут иметь
собственные зависимости. В частности, отдельным скриптам Python-порта
`cc-1c-skills` нужен `lxml`. Проверяйте зависимости выбранного компонента отдельно;
Toolkit не запускает `pip` и не выполняет upstream-скрипты при обычной установке скиллов;
`install-deps` с `--apply` — отдельная явная команда.

В выбранной Python-среде установите закреплённые зависимости runtime-скриптов:
`python -m pip install -r requirements-upstream.txt` или для воспроизводимого набора
`python -m pip install --require-hashes -r requirements-runtime.lock`.
Установщик проверяет наличие объявленных Python-пакетов только для выбранного профиля.
Точечная установка зависимостей профиля: `python scripts/toolkit.py install-deps --agent hermes --profile web --allow web-testing,admin`
(по умолчанию печатает план; `--apply` выполняет `pip`, `npm ci` и `playwright install chromium` только для
выбранных компонентов). Тяжёлые компоненты (Playwright/Chromium) не ставятся при обычной установке скиллов.
Локальная версия проверяется отдельно от синтаксиса и от работоспособности конкретного upstream-скрипта.

```bash
git clone https://github.com/davins526/1c-agent-toolkit.git
cd 1c-agent-toolkit
python --version
python scripts/toolkit.py diagnose
python scripts/toolkit.py detect
python scripts/toolkit.py list --agent hermes
```

`diagnose` сообщает состояние Python, PowerShell, Node.js, npm, git, установок 1С,
Playwright, пакетов `lxml`/`Pillow`/`psutil`, а с `--profile`/`--skill` — чего не хватает
выбранному набору. `--strict` возвращает код 1 при нехватке зависимостей. Диагностика
ничего не устанавливает и не запускает 1С.

Обнаружение основано на доступных файлах/командах. Оно не проверяет сессию модели,
лицензию 1С, подключение к базе или фактическое обнаружение скилла агентом.
Явный `--agent` делает назначение установки воспроизводимым.

## Выбор и предварительный план

```bash
python scripts/toolkit.py install --agent hermes --profile developer --dry-run
```

План содержит выбранные скиллы, закреплённый commit, каталог назначения и известные
конфликты чужих каталогов. `dry-run` не создаёт файлы и не загружает источник.
Проверка хешей исходников и конфликтов отдельных файлов происходит при настоящей
установке. План не означает, что все зависимости уже установлены.

Для выбора по каталогу:

```bash
python scripts/toolkit.py list --tag metadata
python scripts/toolkit.py list --category development
```

Передайте реальный ID из вывода через `--skill`; параметр можно повторять.
Профили: `minimal`, `developer`, `analyst`, `architect`, `tester`, `integration`,
`devops`, `housing`, `full`, а также opt-in профили `build`, `database`, `web`, `admin`.
Их фактический состав декларативен и указан в каталоге. Прежние восемь профилей
сохраняют состав из 50 скиллов; `full` содержит все 81 скилл закреплённого набора,
но возможности `build`, `database`, `web-testing`, `admin` требуют явного `--allow`.

```bash
# Гейтированные возможности: без --allow установка завершается ошибкой до записи
python scripts/toolkit.py install --agent hermes --profile database --dry-run
python scripts/toolkit.py install --agent hermes --profile database --allow database
python scripts/toolkit.py install --agent hermes --profile full --allow build,database,web-testing,admin
```

`--allow` можно повторять или передавать списком через запятую. Это не просто флаг
инструкции: без него гейтированные скиллы не выбираются. Перед использованием
database/web-testing/admin убедитесь, что среда явно разрешена и изолирована.
Для экспериментального компонента требуется явный выбор и предусмотренный CLI
флаг `--experimental`; не считайте его проверенным из-за возможности установки.

### Интерактивный и неинтерактивный выбор

```bash
python scripts/toolkit.py install --interactive
# Неинтерактивно:
python scripts/toolkit.py install --agent hermes --profile developer --runtime python --scope user
python scripts/toolkit.py install --agent codex --profile minimal --scope project --project-dir .
```

`--interactive` (`-i`) спрашивает агента, профиль, рантайм (`python`/`powershell`/`auto`),
область (`user`/`project`), явный каталог скиллов (необязательно), имя профиля Hermes
и отдельное подтверждение каждой гейтированной возможности (по умолчанию — нет).
`--runtime python` — значение по умолчанию для обратной совместимости. `--runtime powershell`
требует доступный `powershell`/`pwsh`, исключает `.py` при наличии одноимённого `.ps1` и
переписывает команды в Markdown на `powershell.exe -NoProfile -File`. Скиллы без
PowerShell-реализации (например, `img-grid`, `db-list`, `web-test`) сохраняют свои файлы;
их доступность отражает `diagnose`, а не обещание одинаковых возможностей на всех ОС.

`--scope project --project-dir <dir>` размещает проектные копии (`project_skills_dir`
из [реестра адаптеров](../adapters/registry.json)) и хранит manifest владения в
`<project>/.1c-agent-toolkit/<agent>/manifest.json`. `--scope user` использует личный
каталог агента и прежнее расположение manifest; при нестандартном `--skills-dir`,
`--hermes-profile` или `HERMES_HOME` manifest изолируется в
`~/.local/share/1c-agent-toolkit/<agent>/instances/<hash>/manifest.json`.

## Изолированная пробная установка

Не подменяйте переменную `HOME`. Для проверки размещения задайте отдельный `--home`:

```bash
python scripts/toolkit.py install --agent hermes --profile minimal --home .toolkit/trial-home --dry-run
python scripts/toolkit.py install --agent hermes --profile minimal --home .toolkit/trial-home
python scripts/toolkit.py verify --agent hermes --home .toolkit/trial-home
python scripts/toolkit.py uninstall --agent hermes --home .toolkit/trial-home --dry-run
python scripts/toolkit.py uninstall --agent hermes --home .toolkit/trial-home
```

Это проверка доставки файлов в отдельный корень. Живой агент не начнёт читать
этот каталог автоматически. Для собственного реального каталога используйте
свой home без `--home` либо документированный override адаптера. `--skills-dir`
позволяет явно задать каталог скиллов внутри выбранного `--home`.
Символические ссылки/перенаправления путей отклоняются для защиты границ записи.

## Установка в реальный профиль агента

```bash
python scripts/toolkit.py install --agent hermes --profile developer
python scripts/toolkit.py verify --agent hermes
# Hermes: HERMES_HOME уже учитывается; для именованного профиля:
python scripts/toolkit.py install --agent hermes --hermes-profile 1-u421-tech-lead --profile developer --dry-run
```

Вместо `hermes` поддерживаются 15 адаптеров: `claude-code`, `codex`, `opencode`,
`cursor`, `github-copilot`, `gemini-cli`, `deepseek-harness`, `augment`, `cline`,
`kilo-code`, `kiro`, `roo-code`, `windsurf`, `yandex-code-assistant`.
Проверяйте таблицу совместимости для выбранной версии агента и нестандартного home.
Универсальный формат Agent Skills не является отдельной платформой (см. `formats` в реестре).

Hermes: `HERMES_HOME` учитывается, когда `--home` совпадает с домашним каталогом
пользователя; для изолированных прогонов используйте `--hermes-profile <name>` с общим
`--home` или явный `--skills-dir`. Установщик не изменяет `config.yaml` Hermes и не
перезаписывает чужие скиллы. `verify` проверяет только файлы; обнаружение скилла живым
Hermes проверяется командой `hermes skills list`.

### Опциональные upstream hooks и инструменты (только project scope)

```bash
python scripts/toolkit.py install --agent claude-code --scope project --project-dir . \
  --skill cf-info --with-hooks --with-upstream-tools
```

`--with-hooks` упаковывает штатные hooks upstream в `.claude/hooks` (Claude Code) или
`.opencode/plugins/cc-1c-skills-hooks` (OpenCode); `--with-upstream-tools` кладёт пример
`.v8-project.json`, `requirements.txt` и справочники в `.1c-agent-toolkit/upstream`.
Upstream `switch.py`/`switch-to-*.py` из ревизии 84ea5e несовместимы с закреплённой
раскладкой 052f5bb и намеренно не упаковываются; переключение runtime выполняется
встроенно: `python scripts/toolkit.py update --agent <agent> --runtime powershell|python`
(с теми же `--allow`, `--scope`/`--project-dir`, что и установка). Эти файлы учитываются в manifest и удаляются при
`uninstall`. Настройка `settings.json`/включение в цикл разработки не выполняется
автоматически — это этап 2. Команды `update` и `uninstall` в project scope требуют
повторять `--scope project --project-dir <dir>`.

Windows:

```powershell
.\scripts\install.ps1 -Agent hermes -Profile developer -DryRun
.\scripts\install.ps1 -Agent hermes -Profile developer
```

Параметры PowerShell: `-HomeDirectory`, `-Cache`, `-Skill`, `-Offline`, `-Team`,
`-ReplaceLocal`. `PYTHON` может задавать путь к выбранному интерпретатору.
Если политика запуска блокирует `.ps1`, используйте `python scripts/toolkit.py`;
не меняйте политику и не требуйте прав администратора.

Linux:

```bash
bash scripts/install.sh --agent hermes --profile developer --dry-run
bash scripts/install.sh --agent hermes --profile developer
```

Обёртка не требует изменения исполняемого бита. Требования к Python и права на
папку назначения остаются теми же. Автоматизированные файловые тесты и реальный
запуск обёртки на каждой ОС должны отмечаться раздельно в отчёте.

## Источник, кэш и offline

```bash
python scripts/toolkit.py fetch
python scripts/toolkit.py install --agent hermes --profile developer --offline
```

`fetch` загружает закреплённые в lock-файле исходники и проверяет их по записям
поставки. Основной компонент — `Nikolay-Shirokov/cc-1c-skills`, ревизия
`052f5bb18f7120f033f2f302fd4ddb5945db3edb`, MIT, Nick Shirokov (все 81 скилл, Python и PowerShell).
Отдельный опциональный компонент `cc-1c-skills-tooling` — та же MIT-лицензия, ревизия
`84ea5e14e9dcd17ef433973321d1521d8ce525a9`: hooks, `.v8-project.example.json`, руководства,
`requirements.txt` и `tests/common/fsutil.mjs` для hook-тестов; upstream `switch.py` не
упаковывается (runtime-переключение интегрировано в `update --runtime`). По умолчанию
компонент не устанавливается.
Кэш по умолчанию — `.toolkit/sources`; `--cache` выбирает другой корень.
`--offline` требует полного подходящего кэша и не подменяет отсутствие файлов
непроверенной версией из сети. Передавайте одинаковый `--cache` при подготовке
и последующей offline-установке.

В каждом установленном скилле сохраняются `UPSTREAM-LICENSE` и
`TOOLKIT-PROVENANCE.json`. Адаптация переносит поддерживаемые метаданные и пути;
проверяйте, какие изменения перечислены в provenance.

## Конфликты и собственные настройки

Обычная установка не должна молча заменять чужие файлы. Изменение ранее
управляемого файла обнаруживается по сохранённой контрольной сумме.
Изучите конфликт и сохраните нужные пользовательские правки. Только затем,
если замена действительно нужна, используйте `--replace-local`; сохраняется
резервная копия заменяемого содержимого. Резервная копия не сливает изменения
автоматически: перенесите необходимые правки осознанно.

`verify` сравнивает учтённые файлы с состоянием установки. Оно не выполняет скиллы,
не обнаруживает их в работающем агенте и не проверяет платформу 1С.
После установки попросите агента перечислить/открыть установленный компонент
по штатному механизму, затем выполните маленькую задачу на тестовом проекте.
Сохраните версию агента и фактический результат отдельно.

## Роли

```bash
python scripts/toolkit.py install --agent hermes --profile developer --team --dry-run
python scripts/toolkit.py install --agent hermes --profile developer --team
```

Для Claude Code, Codex, OpenCode и Cursor используются соответствующие файловые
адаптеры ролей. Для Hermes инструкции остаются в checkout `agents/`; флаг сообщает
об использовании штатного делегирования в runtime и не регистрирует постоянных
подагентов. Поддержка ролей и лимиты зависят
от версии самого агента; Toolkit не запускает команду и не обходит его ограничения.

Передавайте исполнителю цель и принадлежащие ему файлы, проверяющему — требование
и итоговый diff, тестировщику — сценарии и разрешённый стенд. При отсутствии
делегирования применяйте роли последовательно. См. [сценарии](../workflows/README.md).

`--team` устанавливает шаблоны ролей claude-code/codex/opencode/cursor, в которые встроен
[AGENTS.md](../AGENTS.md) с обязательным правилом проверки результата с позиции пользователя.
Для Hermes подключайте [проектный контекст](#at-001) отдельно. Обычная установка
скиллов не изменяет инструкции проекта.

## MCP

Это отдельный опциональный шаг. Сначала изучите [инструкцию MCP](../mcp/README.md).
`configure` принимает `--agent`, `--jar`, `--sha256`, `--home`, `--apply`.
Укажите существующий локальный JAR и ожидаемую SHA-256, полученную из доверенного
канала поставки. Вычисленная сумма случайного скачанного файла сама по себе
не устанавливает его происхождение.

Без `--apply` показывается план. С `--apply` изменяется конфигурация с резервной
копией. Настройка не равна запуску: `check` отдельно стартует сервер, проверяет
`initialize` и `tools/list` и завершает процесс. Инструменты сервера не вызываются;
успешный handshake не подтверждает работу анализа BSL или доступ к 1С.

```bash
python scripts/mcp.py check --agent hermes
python scripts/mcp.py remove --agent hermes
python scripts/mcp.py remove --agent hermes --apply
```

Эти команды относятся к уже настроенной и учтённой записи. `check` может запускать
локальный Java-процесс, поэтому предварительно проверьте JAR и требуемую версию Java.
Существующий YAML может потребовать `PyYAML`. Hermes YAML сохраняется с резервной
копией; JSON является допустимым подмножеством YAML, используемым для записи.
Codex использует TOML. Для DeepSeek Harness автоматическая сборка MCP-конфигурации
не заявлена: выполняйте её вручную по официальной документации.

## Обновление, конкретная версия и удаление

```bash
git pull --ff-only
python scripts/toolkit.py update --agent hermes --profile developer --dry-run
python scripts/toolkit.py update --agent hermes --profile developer
python scripts/toolkit.py verify --agent hermes
```

Для воспроизводимого состояния используйте опубликованный тег Toolkit вместо
подвижной ветки. Флаг `--version` показывает версию CLI, а не выбирает upstream.
Не переключайте checkout с несохранёнными изменениями без их сохранения.
Без `--skill` обновление восстанавливает сохранённый состав установленных скиллов,
включая компоненты ранее выбранных профилей. Для точного поднабора повторяйте
`--skill`; остальные установленные компоненты сохраняются. `--profile` выбирает
состав при install; update без --skill использует записанную установку.

```bash
python scripts/toolkit.py uninstall --agent hermes --dry-run
python scripts/toolkit.py uninstall --agent hermes
```

Также доступны `scripts/update.ps1`, `scripts/uninstall.ps1` и Bash-обёртки
`scripts/update.sh`, `scripts/uninstall.sh`. Запись удаления ограничена учтёнными
файлами; локальные изменения требуют разбора конфликта. MCP-запись обслуживается
отдельно через `scripts/mcp.py remove`.

## Если операция не завершилась

Сохраните текст ошибки без секретов, версию Toolkit и команду. Устраните причину
(права, конфликт, неполный кэш, повреждённое состояние), затем повторите dry-run.
Не редактируйте служебный manifest вслепую и не удаляйте чужие каталоги ради
«чистой установки». Для отчёта используйте [шаблон дефекта](../templates/bug-report.md).


## beta.2: политика CLI, зависимости и диагностика

- Live-скиллы (`build`/`database`/`web-testing`/`admin`) при каждом запуске проверяют
  `.v8-project.json` через runtime guard (`_toolkit_policy.py/.ps1/.mjs`): только
  зарегистрированная тестовая база с `confirmed_test_copy: true`, production закрыт,
  запись требует `read_only: false`, исполнение — `allow_code: true`, пароли — только
  через проект и `secureCommandLine: true`, параметры запуска/альтернативные пути
  запрещены. Подробно: [cli-policy.md](cli-policy.md). Guard — defense in depth, не
  граница: `diagnose --strict` возвращает `security.isolation = NOT_ISOLATED`, если
  production-база доступна учётной записи агента.
- `install-deps --apply` запускает npm через `node` + `npm-cli.js` (без Windows `.cmd`
  shim), декодирует вывод в cp866/UTF-8 без `UnicodeDecodeError`, показывает хвост
  диагностики и тайм-аут. Для Chromium при зависании штатного extractor выполняется
  безопасная очистка partial-каталогов/`__dirlock` и повторная установка stdlib-распаковкой
  с маркером `INSTALLATION_COMPLETE`. Диагностика Playwright проверяет реальный
  исполняемый файл Chromium, а не только наличие каталога.
- `web-publish` патчит `Define SRVROOT` и для заранее распакованного Apache в
  нестандартном каталоге; при отсутствии `wsap24.dll` выводит подсказку о модуле
  веб-сервера 1С/версии платформы.
- `update --runtime` переключает установленные скиллы между Python и PowerShell;
  uninstall удаляет пустые каталоги Toolkit, сохраняя пользовательские файлы;
  сообщение offline-кэша подсказывает `fetch`; `NOTICE` актуализирован.
- Ограничения среды (лицензия веб-клиента 1С, GitHub API rate limit, отсутствие CLI
  других платформ, один Hermes gateway на хост, отсутствие второго хоста SSH)
  фиксируются как BLOCKED с инструкциями, а не обходятся отключением защит.

## AT-001

В терминале активного профиля сверьте его имя и HERMES_HOME. Выполняйте из checkout,
подставив имя профиля и каталог разрешённого внешнего проекта. Для проверки до записи
добавьте `--dry-run` к install/update. Укажите только разрешённые возможности.
В PowerShell у обёрток есть `-HermesProfile`. Для нестандартного расположения указывайте
одинаковый общий `--home` при всех операциях.

```bash
python scripts/toolkit.py install --agent hermes --hermes-profile NAME --profile minimal --dry-run
python scripts/toolkit.py install --agent hermes --hermes-profile NAME --profile minimal
python scripts/toolkit.py update --agent hermes --hermes-profile NAME --profile minimal
python scripts/toolkit.py verify --agent hermes --hermes-profile NAME
python scripts/toolkit.py context --project-dir PROJECT
python scripts/toolkit.py context --project-dir PROJECT --apply-plan HASH
```

Пример minimal предназначен для чистого профиля. Обновление без --skill сохраняет
выбранные ID. Для расширения с 50 до 81 после согласования используйте install
с `--profile full --allow build,database,web-testing,admin`. План context показывает
файл, содержимое блока и HASH (поле plan). Только с согласия владельца примените план.
Повторяйте context после обновления. Для отката выполните обе команды context с
`--remove` и новым HASH. Изменённый вручную блок требует ручного согласования.
Блок относится ко всем работающим в проекте профилям. SOUL.md и роли остаются на месте.
Сохраните резервную копию перед изменением. Hermes v1.0.4 отдаёт приоритет .hermes.md
и HERMES.md, затем AGENTS.override.md и AGENTS.md. Проверьте приоритет в своей версии.

В новой сессии из PROJECT до чтения файлов попросите назвать маркер 1C-CORE и
сформулировать правило проверки сборки, не подсказывая значение. Сверьте с планом
и доступным представлением загруженного контекста, проверьте роль и фактический cwd.
Запустите оттуда `python /path/to/scripts/toolkit.py preflight --hermes-profile NAME`
и `hermes skills list`. Запишите выбранный ID и реальный вызов из журнала сессии.
Если доступен только список файлов, загрузка не подтверждена. Для offline достаточно
preflight без наблюдений. Версия в манифесте не доказывает загрузку.

Для UI сверьте данные «О программе» и успешный вход в разрешённый стенд.
В локальном JSON укажите только используемые каналы из ui, com, designer
и их фактические наблюдения. Для каждого нужны base, platform, configuration и login,
для ui также client, role и реально доступный tool. Пример без секретов:

```json
{
  "required": ["ui"],
  "target": {"purpose":"test","base":"sandbox","platform":"8.3","configuration":"demo-1","client":"thin","role":"operator"},
  "ui": {"base":"sandbox","platform":"8.3","configuration":"demo-1","client":"thin","role":"operator","login":true,"tool":"computer_use"}
}
```

`python scripts/toolkit.py preflight --observations LOCAL.json` сопоставляет записи,
самостоятельно в ИБ не входит. При расхождении остановите затронутые действия.
Проверьте выбранное окно, версию и способ входа без подбора пароля. Для модального
окна запишите причину и доступное штатное действие. Не обходите лицензирование.
При отсутствии Computer Use проверьте отложенные инструменты и штатное тестирование
нужного клиента. Отдельно фиксируйте BLOCKED и продолжайте доступные проверки.
В локальной карточке задачи укажите профиль, версию, ID скиллов, вызовы, первую
ошибку, альтернативу и итог. Не прикладывайте приватные логи или реальные пути.

Для [ROCTUP](onec-runtime.md) сопоставьте фрагмент runtime configure с config.yaml
выбранного профиля после согласования и резервирования. Через изолированный gateway
на разрешённой test-копии проверьте tools/list, get_metadata и разрешённый
параметризованный execute_query по inputSchema. Сверьте значения с контрольной выборкой.
Нет разрешённого канала — оставьте интеграцию выключенной. Не обращайтесь к HTTP напрямую.
