# MCP: подключение существующих инструментов

Основные скиллы работают без MCP. Каталог серверов — [servers.json](servers.json).
Это опциональные внешние программы со своими лицензиями; их бинарники и справка
платформы не включены в Toolkit. Исследованные версии закреплены в
[каталоге источников](../catalog/sources.json).

## BSL Language Server

Проект: [1c-syntax/bsl-language-server](https://github.com/1c-syntax/bsl-language-server).
Автор: сообщество 1c-syntax. Лицензия: LGPL-3.0-or-later. Windows/Linux/macOS,
Java согласно системным требованиям выбранной сборки (в исследованных документах 17+).

В исследованном develop-коммите `5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11`
есть экспериментальный native MCP. Используйте [документацию именно этой ревизии](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/docs/features/McpMode.md).
Нельзя предполагать наличие команды в любой старой стабильной сборке.

Документированная команда: `java -jar bsl-language-server.jar mcp`, транспорт stdio.
При запуске клиент получает инструменты анализа файлов, символов, ссылок и типов.
Точные имена и схемы запросов берите из фактического `tools/list`: опубликованный
сайт и закреплённая develop-версия различаются настройкой рабочих каталогов.

Получите JAR из проверенного источника либо соберите выбранный commit по инструкции
автора. Сверьте происхождение и контрольную сумму. Toolkit не выбирает произвольный
бинарник и не скачивает его автоматически. Ожидаемая SHA-256 должна относиться
к проверенному артефакту; простое вычисление суммы неизвестного файла не доказывает
его безопасность.

```bash
python scripts/mcp.py configure --agent hermes --jar /absolute/path/bsl-language-server.jar --sha256 VERIFIED_SHA256
```

Замените путь и `VERIFIED_SHA256` реальными значениями. Команда сначала проверяет
наличие Java и JAR и показывает план; без `--apply` ничего не записывает.
Повторите с `--apply`, чтобы сохранить настройку с резервной копией.
Можно задать путь через `BSL_LS_JAR`, но ожидаемая сумма всё равно обязательна.

Для Hermes создаётся запись `mcp_servers.1c-toolkit-bsl` в его `config.yaml`.
JSON является подмножеством YAML: результат сохраняется в этом формате. При
чтении существующего обычного YAML требуется PyYAML из `requirements-dev.txt`.
Содержимое конфигурации сохраняется, комментарии могут потеряться; исходные байты
остаются в резервной копии. Для Codex используется TOML, для Claude Code, Cursor,
Gemini CLI и Copilot CLI — JSON. OpenCode V2 использует `mcp.servers` и массив
`command`. JSONC с комментариями не переписывается автоматически. DeepSeek Harness
требует настройки MCP в его активной композиции по официальной документации.

```bash
python scripts/mcp.py check --agent hermes
python scripts/mcp.py remove --agent hermes
python scripts/mcp.py remove --agent hermes --apply
```

`check` явно запускает Java, повторно проверяет хеш JAR, выполняет `initialize`
и `tools/list`, затем завершает процесс. Это проверка транспорта и обнаружения
инструментов. Вызов инструмента и анализ BSL этим не подтверждаются. После
handshake задайте разрешённый тестовый каталог и вызовите один доступный инструмент
по его фактической JSON Schema. Сохраните запрос, ответ и версию сервера без секретов.

Разрешения: чтение только выбранных исходников; не предоставляйте серверу лишние
рабочие каталоги. stdio не открывает сетевой порт. Логи могут содержать имена
файлов и фрагменты исходников. Live-проверка этого сервера в данном релизе не проведена;
автотест транспорта использует отдельный синтетический процесс.

## Справка платформы: mcp-bsl-platform-context

Проект [alkoleft/mcp-bsl-platform-context](https://github.com/alkoleft/mcp-bsl-platform-context),
автор Koryakin Aleksey, MIT. Проверенная ревизия:
`4ffa5550da78160d490b8d38d80fd6da4c4b1663`. Нужны Java 17+, локальная
установка платформы и её справка. Лицензия сервера не разрешает распространение
закрытой справки 1С.

В [README этой ревизии](https://github.com/alkoleft/mcp-bsl-platform-context/blob/4ffa5550da78160d490b8d38d80fd6da4c4b1663/README.md)
подтверждены stdio по умолчанию и аргумент `--platform-path`:

```bash
java -jar mcp-bsl-context.jar --mode stdio --platform-path /absolute/path/to/platform
```

Имя JAR замените именем полученного артефакта. Документированы `search`, `info`,
`getMember`, `getMembers`, `getConstructors`; схемы всё равно получайте через MCP.
Доступ нужен к локальным файлам справки. Используйте stdio; сетевой SSE-режим
требует отдельного решения об авторизации и доступе. Toolkit предоставляет
документированную карточку; автоматическая установка, конфигурационный адаптер
и live-проверка этого сервера пока не реализованы.

## Запуск тестов: METR

[alkoleft/mcp-onec-test-runner](https://github.com/alkoleft/mcp-onec-test-runner),
GPL-3.0-or-later, ревизия `1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b`.
Требуются JDK, лицензированная 1С, YaXUnit и настроенный тестовый проект согласно
[исходной инструкции](https://github.com/alkoleft/mcp-onec-test-runner/blob/1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b/README.md).
Это отдельный инструмент, способный собирать и менять конфигурацию тестовой ИБ.
Его подключение и тесты нужно выполнять на специально разрешённом стенде.
Автоматическое подключение и live-тестирование в Toolkit beta не заявлены.

## Другие инструменты

[Untru/1c-mcp](https://github.com/Untru/1c-mcp) — каталог для поиска кандидатов,
а не запускаемый сервер. BSL LS, Vanessa Automation, OneScript и YAxUnit сохраняют
самостоятельную ценность; не объявляйте каждую CLI-программу MCP-сервером.

## Живая 1С: ROCTUP (0.2 beta)

Добавлен отдельный закреплённый [ROCTUP runtime](../docs/onec-runtime.md) для
execute_query/execute_code внутри 1С. Это внешний GPL-компонент с оригинальной
EPF, двумя готовыми скиллами и отдельным SDK gateway. Старый BSL LS адаптер
сохранён. Не направляйте legacy JAR-команду на ROCTUP: используйте
`python scripts/toolkit.py runtime --help` и приватный реестр alias.
[Задание независимому тестировщику](../docs/qa-handoff-0.2.md).

Beta.2 requires an isolated SSH forced command. See [runtime setup](../docs/onec-runtime.md).

## BSL probe

Для именованного профиля добавляйте `--hermes-profile NAME` ко всем командам
configure/check/remove. Укажите абсолютный путь доверенного JAR. После проверки
SHA-256 и настройки записи доступны независимые синтетические проверки:

```bash
python scripts/mcp.py check --agent hermes --hermes-profile NAME --probe mcp
python scripts/mcp.py check --agent hermes --hermes-profile NAME --probe cli
```

Обычный check сохраняет прежний объём. Режим auto сохраняет первую ошибку MCP
и запускает CLI при отказе. В BSL LS 1.0.7 сервер запрашивает roots/list у клиента,
объявившего roots. Корень передаётся как file URI, analyze_file получает абсолютный
файловый путь в поле file. Toolkit использует временный корень и два тестовых модуля.
Это отдельный MCP-клиент. В Hermes проверьте tools/list, inputSchema и вызов на
разрешённом файле. Пустой resources допустим. При roots=null или ошибке регистрации
сохраните сообщение, не повторяйте вызов без изменений. Для рабочих исходников
проверьте analyze --help и выполните штатный анализ в новом каталоге отчётов:

```bash
java -jar BSL.jar analyze --help
java -jar BSL.jar analyze -s SOURCE -w WORKSPACE -r json -o REPORTS
```

Сверьте fileinfos и diagnostics в bsl-json.json, включая ожидаемый ParseError
на намеренно повреждённой фикстуре. Код выхода сам по себе недостаточен.
XML, сборку и компиляцию в 1С проверяйте отдельно.
