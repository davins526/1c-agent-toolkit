# Исследование экосистемы 1С и AI-агентов

Дата проверки: 11 декабря 2026 года. Машиночитаемые результаты: [sources.json](../catalog/sources.json).

## Границы проверки

Проверены публичные первичные README, файлы лицензий и официальная документация.
Для каждого GitHub-компонента зафиксирован commit SHA репозитория: это не SHA файла и не обещание стабильного релиза.
Все внешние инструменты в этом исследовании имеют статус **documentation-reviewed-runtime-not-tested**.
Они не устанавливались, не запускались против ИБ и не проходили интеграционные испытания.
Наличие документации, звёзд или CI upstream не доказывает совместимость с конкретным окружением.

Исходники сторонних компонентов в ходе исследования не копировались.
Фактический состав включённых skills, атрибуция и результаты их проверок описываются в каталоге поставки и implementation-report.
Сначала использовать готовое решение; собственный код добавлять для установки, адаптации, проверок и документированных пробелов.
Не создавать новый MCP/BSL-анализатор, когда задача покрывается существующим проектом.

## Решения по компонентам

| Компонент и автор | Назначение | Лицензия | Решение |
|---|---|---|---|
| [ai_rules_1c](https://github.com/comol/ai_rules_1c/blob/8058b6086896e09b5e13c0412b6f5c124070a85b/README.md), comol and contributors | Правила, skills и роли для разработки 1С | [LicenseRef-Informal-Permission](https://github.com/comol/ai_rules_1c/blob/8058b6086896e09b5e13c0412b6f5c124070a85b/README.md) | link-only |
| [1c-mcp](https://github.com/Untru/1c-mcp/blob/e81686cff3be6e187b957bc56b207d1c416fc154/README.md), Untru and contributors | Каталог MCP-серверов и skills для экосистемы 1С | [CC0-1.0](https://github.com/Untru/1c-mcp/blob/e81686cff3be6e187b957bc56b207d1c416fc154/README.md) | discovery |
| [bsl-language-server](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/README.md), 1c-syntax contributors | LSP, статический анализ и экспериментальный MCP для BSL/OneScript | [LGPL-3.0-or-later](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/COPYING.md) | optional-tool |
| [vanessa-automation](https://github.com/Pr-Mex/vanessa-automation/blob/b4f81897367c032efc46649818ab2eb8ac3aeb86/README.md), Leonid Pautov and contributors | Функциональные BDD/UI тесты 1С | [BSD-3-Clause](https://github.com/Pr-Mex/vanessa-automation/blob/b4f81897367c032efc46649818ab2eb8ac3aeb86/LICENSE) | optional-tool |
| [OneScript](https://github.com/EvilBeaver/OneScript/blob/9d0e4598f2e6a8e6b4858674aa6c9f5152a6b2a1/README.md), EvilBeaver and contributors | Самостоятельная среда исполнения скриптов на языке, близком к BSL | [MPL-2.0](https://github.com/EvilBeaver/OneScript/blob/9d0e4598f2e6a8e6b4858674aa6c9f5152a6b2a1/LICENSE) | optional-tool |
| [yaxunit](https://github.com/bia-technologies/yaxunit/blob/8b225d1bd5ff8682a7a393cf967946316b566f38/README.md), BIA Technologies and contributors | Расширение для модульных/интеграционных тестов 1С | [Apache-2.0](https://github.com/bia-technologies/yaxunit/blob/8b225d1bd5ff8682a7a393cf967946316b566f38/LICENSE) | optional-tool |
| [mcp-bsl-platform-context](https://github.com/alkoleft/mcp-bsl-platform-context/blob/4ffa5550da78160d490b8d38d80fd6da4c4b1663/README.md), Koryakin Aleksey and contributors | MCP поиск по синтакс-помощнику и объектной модели платформы | [MIT](https://github.com/alkoleft/mcp-bsl-platform-context/blob/4ffa5550da78160d490b8d38d80fd6da4c4b1663/LICENSE) | optional-mcp |
| [mcp-onec-test-runner](https://github.com/alkoleft/mcp-onec-test-runner/blob/1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b/README.md), alkoleft and contributors | MCP сборка и запуск YaXUnit в тестовых проектах 1С | [GPL-3.0-or-later](https://github.com/alkoleft/mcp-onec-test-runner/blob/1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b/COPYING) | optional-mcp |
| [cc-1c-skills](https://github.com/Nikolay-Shirokov/cc-1c-skills/blob/6083b0202bdebf5ffb88725451aedf83244c415f/README.md), Nick Shirokov and contributors | Готовые skills полного цикла разработки 1С и работы с XML/CLI | [MIT](https://github.com/Nikolay-Shirokov/cc-1c-skills/blob/6083b0202bdebf5ffb88725451aedf83244c415f/LICENSE) | reuse-candidate |
| [v8unpack](https://github.com/e8tools/v8unpack/blob/84c2ab5ea0717d505b35745038e625f4917352f1/README.md), Denis Demidov; e8tools contributors | Распаковка/упаковка контейнеров CF, EPF, ERF | [MPL-2.0](https://github.com/e8tools/v8unpack/blob/84c2ab5ea0717d505b35745038e625f4917352f1/LICENSE) | optional-tool |
| [add](https://github.com/vanessa-opensource/add/blob/88204e19742a0078dcd52b8afbd4f90b0b3e0432/README.md), vanessa-opensource contributors | Vanessa Automation Driven Development | [MPL-2.0 AND LicenseRef-Mixed](https://github.com/vanessa-opensource/add/blob/88204e19742a0078dcd52b8afbd4f90b0b3e0432/README.md) | link-only |
| [vanessa-runner](https://github.com/vanessa-opensource/vanessa-runner/blob/643ac63ec338ddda1343182c6da4a4518e16a145/README.md), vanessa-opensource contributors | CLI сборки, обновления ИБ, тестирования и MCP | [MPL-2.0](https://github.com/vanessa-opensource/vanessa-runner/blob/643ac63ec338ddda1343182c6da4a4518e16a145/LICENSE) | optional-tool |
| [hermes-agent](https://github.com/NousResearch/hermes-agent/blob/4ec59a0c741a7ed6ad0369f5e898fd7a719c2c69/README.md), Nous Research and contributors | AI host, потребляющий Agent Skills и MCP | [MIT](https://github.com/NousResearch/hermes-agent/blob/4ec59a0c741a7ed6ad0369f5e898fd7a719c2c69/LICENSE) | target-agent |

## Проверенные карточки

### ai_rules_1c

Существующие правила разработки и аналитики; альтернатива собственной разработке аналогичных skills.

- Источник: [README на закреплённой ревизии](https://github.com/comol/ai_rules_1c/blob/8058b6086896e09b5e13c0412b6f5c124070a85b/README.md).
- Ревизия: `8058b6086896e09b5e13c0412b6f5c124070a85b`.
- Платформы: portable-text.
- Зависимости: Соответствующий AI host; MCP по выбранному сценарию.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: cc-1c-skills.
- Лицензия: README содержит неформальное разрешение; стандартная лицензия не найдена. Не переопределять как MIT.
- Распространение: link-only; no vendoring.
- Риск: Инструкции требуют аудита на prompt injection, зависимости и изменение настроек.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### 1c-mcp

Использовать для поиска кандидатов; это каталог, а не запускаемый MCP-сервер.

- Источник: [README на закреплённой ревизии](https://github.com/Untru/1c-mcp/blob/e81686cff3be6e187b957bc56b207d1c416fc154/README.md).
- Ревизия: `e81686cff3be6e187b957bc56b207d1c416fc154`.
- Платформы: portable-text.
- Зависимости: не требуются для чтения каталога.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: GitHub topics 1c-enterprise/mcp.
- Лицензия: Лицензия CC0 указана в конце README.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Каждую карточку перепроверять по проекту автора; статус каталога не доказывает безопасность.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### bsl-language-server

Диагностики, символы, ссылки и контекст типов. Анализ исходников доступен без запуска 1С.

- Источник: [README на закреплённой ревизии](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/README.md).
- Ревизия: `5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11`.
- Платформы: Windows/Linux/macOS.
- Зависимости: Java 17+ по системным требованиям; сверять выбранный бинарник; Выгрузка исходников; MCP-клиент для режима mcp.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: bsl-analyzer; platform syntax checker.
- Лицензия: COPYING.md содержит LGPL v3; [license/HEADER.txt](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/license/HEADER.txt) задаёт LGPL-3.0-or-later. Проверять дополнительные file-level notices при включении кода.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: MCP получает доступ к объявленным roots; не индексировать секреты и клиентские исходники без разрешения.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### vanessa-automation

Приёмка пользовательского поведения и UI регресс; выбирать существующие шаги библиотеки.

- Источник: [README на закреплённой ревизии](https://github.com/Pr-Mex/vanessa-automation/blob/b4f81897367c032efc46649818ab2eb8ac3aeb86/README.md).
- Ревизия: `b4f81897367c032efc46649818ab2eb8ac3aeb86`.
- Платформы: 1C-supported OS; UI driver compatibility must be checked.
- Зависимости: 1С:Предприятие; Тестовая ИБ; Тест-клиент/менеджер тестирования согласно версии.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: Vanessa-ADD; YAxUnit для другого уровня тестов.
- Лицензия: LICENSE BSD 3-Clause, copyright 2018 Pautov Leonid.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Тесты меняют данные и могут открывать внешние компоненты. Только изолированная ИБ.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### OneScript

Автоматизация сборок и локальные библиотеки oscript-library. Не заменяет рантайм платформы 1С.

- Источник: [README на закреплённой ревизии](https://github.com/EvilBeaver/OneScript/blob/9d0e4598f2e6a8e6b4858674aa6c9f5152a6b2a1/README.md).
- Ревизия: `9d0e4598f2e6a8e6b4858674aa6c9f5152a6b2a1`.
- Платформы: Windows/Linux/macOS.
- Зависимости: Для 2.x FDD .NET 8 Runtime; SCD включает runtime; Для 1.x Mono на Linux.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: Python/PowerShell automation.
- Лицензия: LICENSE содержит MPL 2.0.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Пакеты opm исполняют код с правами пользователя; pin и аудит зависимостей.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### yaxunit

Утверждения, fixtures и отчёты тестов; оптимально проверять бизнес-логику отдельно от UI.

- Источник: [README на закреплённой ревизии](https://github.com/bia-technologies/yaxunit/blob/8b225d1bd5ff8682a7a393cf967946316b566f38/README.md).
- Ревизия: `8b225d1bd5ff8682a7a393cf967946316b566f38`.
- Платформы: 1C-supported OS; target platform constraints apply.
- Зависимости: 1С:Предприятие; Тестовая ИБ; Совместимое расширение YAxUnit.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: xUnitFor1C; Vanessa-ADD.
- Лицензия: LICENSE Apache 2.0; дополнительные notices для используемых ресурсов.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Загрузка расширения и тестовые fixtures изменяют ИБ; не запускать на продуктиве.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### mcp-bsl-platform-context

Проверка сигнатур методов и доступных свойств без выдумывания API.

- Источник: [README на закреплённой ревизии](https://github.com/alkoleft/mcp-bsl-platform-context/blob/4ffa5550da78160d490b8d38d80fd6da4c4b1663/README.md).
- Ревизия: `4ffa5550da78160d490b8d38d80fd6da4c4b1663`.
- Платформы: Windows/Linux/macOS.
- Зависимости: Java 17+; Локальная установка платформы для чтения справки.
- Совместимость: MCP clients; client-specific config required.
- Альтернативы: BSL LS type_info; local syntax assistant.
- Лицензия: LICENSE MIT, copyright 2025 Koryakin Aleksey.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Использовать stdio; HTTP/SSE не публиковать в сеть без явной защиты. Справка 1С не становится MIT.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### mcp-onec-test-runner

Замыкает цикл редактирование → сборка → тесты; поддерживает проектные настройки.

- Источник: [README на закреплённой ревизии](https://github.com/alkoleft/mcp-onec-test-runner/blob/1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b/README.md).
- Ревизия: `1cca6d040b1ed8a2d70c465ed3b09bacfd0fdb2b`.
- Платформы: Windows/Linux (verify actual build environment).
- Зависимости: JDK 17+; 1С 8.3.10+ согласно README; YaXUnit; Настроенный application.yml.
- Совместимость: MCP clients; client-specific config required.
- Альтернативы: vanessa-runner.
- Лицензия: COPYING содержит GPL v3; COPYRIGHT_HEADER.txt задаёт версию 3 или более позднюю.
- Распространение: GPL permits redistribution under its conditions; external optional tool, not vendored.
- Риск: Сборка обновляет конфигурацию ИБ; ограничить соединение тестовой базой, не раздавать административные учётные данные.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### cc-1c-skills

Основной кандидат для повторного использования с атрибуцией; задачи XML, форм, расширений и приёмки.

- Источник: [README на закреплённой ревизии](https://github.com/Nikolay-Shirokov/cc-1c-skills/blob/6083b0202bdebf5ffb88725451aedf83244c415f/README.md).
- Ревизия: `6083b0202bdebf5ffb88725451aedf83244c415f`.
- Платформы: Windows PowerShell; Python ports in separate branches.
- Зависимости: Совместимый AI host; PowerShell для основной ветки; 1С для сборки/запуска; Python зависимости для Py-port.
- Совместимость: Upstream documents Claude Code/Cursor/Codex variants; runtime not tested here.
- Альтернативы: ai_rules_1c.
- Лицензия: LICENSE MIT, copyright 2025-2026 Nick Shirokov.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Skills могут собирать, загружать ИБ и публиковать веб-клиент. Проверять скрипты, fixtures и полномочия.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### v8unpack

Низкоуровневый анализ контейнеров, когда штатная XML выгрузка недоступна.

- Источник: [README на закреплённой ревизии](https://github.com/e8tools/v8unpack/blob/84c2ab5ea0717d505b35745038e625f4917352f1/README.md).
- Ревизия: `84c2ab5ea0717d505b35745038e625f4917352f1`.
- Платформы: Windows/POSIX.
- Зависимости: C++/CMake/Boost для сборки; Проверенный бинарник при использовании готовой сборки.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: Штатная XML выгрузка 1С; v8unpack Python variants.
- Лицензия: LICENSE MPL 2.0.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: README содержит старые репозитории пакетов и HTTP ссылки. Не воспроизводить их автоматически; обрабатывать недоверенные файлы в изоляции.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### add

Альтернативный стек BDD и модульных тестов; не устанавливать дублирующий стек без причины.

- Источник: [README на закреплённой ревизии](https://github.com/vanessa-opensource/add/blob/88204e19742a0078dcd52b8afbd4f90b0b3e0432/README.md).
- Ревизия: `88204e19742a0078dcd52b8afbd4f90b0b3e0432`.
- Платформы: 1C-supported OS; exact UI stack must be verified.
- Зависимости: 1С:Предприятие; Тестовая ИБ; Выбранные внешние компоненты.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: Vanessa Automation; YAxUnit.
- Лицензия: Основной код MPL 2.0; сторонний код имеет разные лицензии; документация CC-BY-SA-4.0.
- Распространение: link-only until package-level license audit.
- Риск: Смешанные лицензии: не считать весь пакет MIT/MPL. Тесты могут изменять данные.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### vanessa-runner

Готовая автоматизация вместо нового runner; 3.0 несовместима с 2.x.

- Источник: [README на закреплённой ревизии](https://github.com/vanessa-opensource/vanessa-runner/blob/643ac63ec338ddda1343182c6da4a4518e16a145/README.md).
- Ревизия: `643ac63ec338ddda1343182c6da4a4518e16a145`.
- Платформы: Windows/Linux; 1C and component availability apply.
- Зависимости: OneScript 2.2.1+ для 3.0; Локальная платформа 1С для операций с ИБ.
- Совместимость: Through local CLI/files; no universal agent runtime claim.
- Альтернативы: METR; штатный CLI 1С.
- Лицензия: LICENSE MPL 2.0.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Команды сборки/обновления/кластера изменяют состояние. Проверять target и не хранить секреты в settings.
- Проверка: `documentation-reviewed-runtime-not-tested`.

### hermes-agent

Приоритетный хост; формат и размещение skills проверяются отдельным адаптером.

- Источник: [README на закреплённой ревизии](https://github.com/NousResearch/hermes-agent/blob/4ec59a0c741a7ed6ad0369f5e898fd7a719c2c69/README.md).
- Ревизия: `4ec59a0c741a7ed6ad0369f5e898fd7a719c2c69`.
- Платформы: Upstream-supported OS/WSL; host version must be checked.
- Зависимости: Python/зависимости выбранного релиза; Настроенный провайдер модели.
- Совместимость: host; adapter status tracked separately.
- Альтернативы: Claude Code; Codex; OpenCode; Cursor.
- Лицензия: LICENSE начинается с MIT и содержит дополнительные notices; не копировать секреты провайдеров.
- Распространение: License permits reuse subject to notices and applicable conditions; not vendored by research.
- Риск: Скиллы и MCP могут запускать локальные команды. Права хоста не должны превышать задачу.
- Проверка: `documentation-reviewed-runtime-not-tested`.

## Выводы, влияющие на реализацию

### Готовые skills и правила

`Nikolay-Shirokov/cc-1c-skills` — основной кандидат на повторное использование.
MIT разрешает адаптацию при сохранении текста лицензии и уведомления автора.
Основная ветка использует PowerShell; Python-варианты размещены в отдельных ветках.
Выбор скриптов должен учитывать реальную ОС, а проверка формата skills не заменяет запуск сборки и тестов в 1С.
Не считать все варианты одной и той же проверенной поставкой.

`comol/ai_rules_1c` полезен для исследования правил, аналитики и организации работы агента.
README содержит неформальное разрешение автора, стандартный LICENSE не найден.
В поставку этого проекта включать только ссылку, пока условия повторного распространения не уточнены.
Это осторожное решение сопровождающего проекта, а не утверждение о запрете использования.

### MCP и анализ кода

`Untru/1c-mcp` является каталогом; его нельзя запускать как сервер.
Лицензия каталога не распространяется на перечисленные в нём проекты.
Для каждого найденного сервера повторно проверять README, лицензию, транспорт, команды и список инструментов.

В BSL Language Server появился собственный **экспериментальный** MCP.
Документирован запуск `java -jar bsl-language-server.jar mcp` по stdio.
Источник выбранной ревизии: [McpMode.md](https://github.com/1c-syntax/bsl-language-server/blob/5d91f8bd5e6d4b198a8cc2cb358d3545e6e78e11/docs/features/McpMode.md).
Опубликованный [сайт](https://1c-syntax.github.io/bsl-language-server/features/McpMode/) и pinned-исходник отличаются способом задания рабочих каталогов:
сайт описывает MCP roots, закреплённый файл — инструменты регистрации папок.
Поэтому сначала получать фактический `tools/list`, сверять схему и объявлять только разрешённый каталог.
Не утверждать, что режим MCP присутствует во всех выпущенных JAR.
Если проверенный бинарник не поддерживает команду `mcp`, использовать CLI анализатора/LSP, а не вымышленные MCP инструменты.

Для справки платформы готов `mcp-bsl-platform-context`.
Его [установка](https://github.com/alkoleft/mcp-bsl-platform-context/blob/4ffa5550da78160d490b8d38d80fd6da4c4b1663/documentation/02_SETUP.md)
документирует Java 17+, локальную платформу, stdio и HTTP/SSE.
Команда исходника: `java -jar build/libs/mcp-bsl-context.jar --platform-path /path/to/1c/platform`.
Этот пример требует предварительно собранного JAR и своего пути; в этой работе он не запускался.
Не включать извлечённые закрытые справочные материалы в публичный репозиторий.

METR предназначен для сборки и запуска YaXUnit, поэтому может обновлять ИБ.
Он не относится к инструментам только чтения.
Подключение без готового тестового окружения не включать по умолчанию.
GPL лицензия внешнего проекта сохраняется; ссылка на него не превращает его код в MIT.

### Версионные ловушки

В [vanessa-runner 3.0](https://github.com/vanessa-opensource/vanessa-runner/blob/643ac63ec338ddda1343182c6da4a4518e16a145/README.md)
изменён CLI: `vrunner test vanessa`, `vrunner infobase update`, `vrunner validate syntax-check`.
Требуется OneScript 2.2.1+.
Настройки `env.json` заменены `autumn-properties.json`, префикс переменных `RUNNER_*` — `VRUNNER_*`.
Старые команды допустимы только с явно закреплённой веткой 2.x.
Установщик toolkit не должен молча устанавливать глобальные зависимости или мигрировать настройки пользователя.

OneScript 2.x FDD использует .NET 8, SCD поставляется с runtime; ветка 1.x использует другой стек.
Скрипт OneScript не подтверждает работоспособность одноимённого API платформы 1С.
README v8unpack содержит устаревшие пакетные репозитории и HTTP ссылки;
автоматически воспроизводить эти инструкции нельзя.

## Официальные источники и каталоги

| Источник | Использование | Ограничение |
|---|---|---|
| [Agent Skills](https://agentskills.io/specification) | SKILL.md с YAML frontmatter; имя каталога совпадает с name | Дополнительные поля совместимости хранить в каталоге toolkit; проверять требования хоста |
| [Платформа 1С](https://v8.1c.ru/platforma/) | Механизмы, требования, интеграции, EDT | Публичная страница не даёт права распространять платформу или документацию |
| [1С:ИТС](https://its.1c.ru/) | Сверка методов и особенностей конкретной версии при законном доступе | Просмотрена публичная входная страница; закрытые статьи не выгружались |
| [1c-syntax](https://github.com/1c-syntax) | Поиск первичных синтаксических инструментов | Проверять лицензию каждого репозитория |
| [vanessa-opensource](https://github.com/vanessa-opensource) | Альтернативы тестирования и runner | У кода и документации могут отличаться лицензии |
| [Инфостарт](https://infostart.ru/) | Обнаружение статей и решений | Условия каждого материала отдельные; доступность исходников не равна open source |

## Общие инженерные workflows

Systematic Debugging, ревью, TDD, исследование кода, разрешение конфликтов,
проверка API, PowerShell и GitHub полезны как шаги полного цикла задачи 1С.
Сначала проверить встроенные возможности агента и установленный набор skills.
Не устанавливать второй одинаковый стек тестирования и не вводить обязательный TDD для документационных изменений.
Computer Use применять для наблюдения фактического интерфейса и приёмки, когда доступна тестовая среда;
наличие Markdown-инструкции не создаёт доступ к компьютеру.
Параллельную работу разделять на исполнение и независимую проверку; выводы сверять с исходными артефактами.

## Рекомендованная минимальная связка

1. Формат Agent Skills и адаптер конкретного хоста.
2. Выбранные проверенные skills сообщества с сохранением лицензии.
3. Локальная выгрузка XML/BSL и подтверждённая версия платформы.
4. BSL Language Server для статической проверки.
5. Опционально MCP справки, затем YAxUnit/Vanessa в тестовой ИБ.
6. Проверка соответствия ТЗ по фактическим данным и интерфейсу.

Без установленной 1С подтверждается целостность пакета, каталога и установки файлов.
Синтаксис платформы, работа метаданных, UI, SOAP/HTTP и права доступа требуют отдельных runtime испытаний.
Сравнительные показатели качества агентов в этом исследовании не измерялись.
