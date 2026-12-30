# Автономная работа с 1С · 0.8.0-alpha.1

Объединены изменения этапов 0.6–0.8. Рабочая ветка, [независимая приёмка открыта](readiness.md). Для примеров нужны Python 3.11+ и зависимости из requirements-dev.txt и requirements-upstream.txt. Выполняйте из корня проекта. Для внешнего проекта замените scripts/toolkit.py на абсолютный путь к доверенной копии. Включите [инструкции проекта](start.md).

## Восстановление и контроль ТЗ

Начните с [task init](context.md) и критериев именно вашей задачи. В примере demo подставьте свой ID. Во всех вызовах сохраняйте исходные --agent, --profile и --context. Профиль, ИБ, платформа, исходники, условия и артефакт входят в привязку.

~~~sh
python scripts/toolkit.py task brief demo --budget 1000
python scripts/toolkit.py task checkpoint demo --next "Повторить расчёт на новой сборке"
python scripts/toolkit.py task excerpt demo --file ДемоФорма/Ext/ObjectModule.bsl --line 1 --lines 15
python scripts/toolkit.py task check demo
~~~

brief показывает критерии со статусами, пропуски этапов, последнюю операцию, повторные ошибки, доступные неиспользованные инструменты и следующий шаг. При STALE выполните task resume, затем повторите затронутые проверки. recover восстанавливает повреждённые представления из проверенной истории. Состояние хранится в проекте. Не передавайте секреты или данные пользователей. excerpt выдаёт только локальный диапазон BSL/XML и подавляет повтор идентичного чтения. После сжатия используйте --repeat. Оценка бюджета основана на байтах UTF-8, фактическую тарификацию модели не измеряет.

В хосте с поддержкой SessionStart можно подключить task session к запуску, возобновлению и сжатию. Пример для доверенного локального проекта Claude Code после init с --agent claude-code. Замените пути и ID. Не включайте команды из чужих репозиториев автоматически.

~~~json
{"hooks":{"SessionStart":[{"matcher":"startup|resume|compact","hooks":[{"type":"command","command":"python /opt/1c-agent-toolkit/scripts/toolkit.py task session demo --agent claude-code"}]}]}}
~~~

Обработчик читает JSON события из stdin, сверяет cwd и выводит сводку в hookSpecificOutput.additionalContext. Нужен доверенный рабочий каталог. В других хостах действуют инструкции AGENTS.md и task brief. Автозапуска после завершения процесса без поддержки хоста нет. Пользовательские настройки установщик не перезаписывает.

Перед потенциальной записью зафиксируйте действие и ключ. При потере ответа сохраните uncertain. До повтора сверьте объект, движения и журнал независимым чтением. При обычном подтверждённом ответе вместо uncertain укажите succeeded с доказательством.

~~~sh
python scripts/toolkit.py task evidence demo --tool posting --signal started --reason synthetic-D1
python scripts/toolkit.py task evidence demo --tool posting --signal uncertain --reason timeout
python scripts/toolkit.py task brief demo
python scripts/toolkit.py task evidence demo --tool posting --signal reconciled --reason artifacts/movements-D1.json
~~~

Последнюю команду выполняйте только после сверки. reconciled снимает неопределённость, не засчитывает приёмку. Нерешённая операция блокирует переход вперёд, выбор следующего маршрута и сдачу даже после смены исходников. Для повторных сбоев используйте failed --code, затем diagnosed --reason с новой гипотезой. Журнал учитывает вызовы, которые агент зарегистрировал через task evidence. Он не перехватывает сторонние процессы.

## Выбор инструментов

~~~sh
python scripts/toolkit.py preflight --observations observed.json
python scripts/toolkit.py task route demo --context context.json --observations observed.json --allow build,database,web-testing
~~~

Контекст должен быть привязан при init. [Пример наблюдений](../examples/autonomy/observed.json) синтетический. Подставляйте только фактически проверенные каналы, удаляйте отсутствующие из required. Для MCP используйте только tools/list из policy-gateway и флаги из разрешённого профиля. routes ранжирует применимые каналы слева направо. Для настольного клиента нужен computer_use, для web нужен web-test. COM здесь предлагается только для чтения. Наблюдения не выдают разрешений и не заменяют [изоляцию MCP](readiness.md). Нельзя переключаться на COM из-за отказа политики MCP. В offline остаются исходники и отмеченный локальный BSL LS.

## Диагностика и пересборка

~~~sh
python scripts/toolkit.py debug benchmark/end-to-end/B-ui-defects/sources Очистить
python scripts/toolkit.py knowledge regress benchmark/end-to-end/B-ui-defects/sources РассчитатьНДС --depth 6
python scripts/toolkit.py knowledge analyze benchmark/end-to-end/B-ui-defects/sources
python scripts/toolkit.py knowledge bsp benchmark/end-to-end/B-ui-defects/sources Печать
~~~

Для пустого обработчика ожидается код 1. Для ошибки из журнала используйте [knowledge locate](knowledge.md). Агент сопоставляет стек, привязку формы, исходное ТЗ и наблюдаемую ошибку. Он подготавливает локальный JSON с точными заменами. Ключи command и source_sha256 берутся из диагностики. Пример структуры для своего экспорта src, где исходная строка встречается ровно один раз.

~~~json
{"command":"Очистить","source_sha256":"<hash>","edits":[{"file":"МояФорма/Forms/Форма/Ext/Form/Module.bsl","old":"// TODO reset","new":"Сумма = 0;"}]}
~~~

~~~sh
python scripts/toolkit.py debug src Очистить --patch fix.json --candidate review1
python scripts/toolkit.py debug src Очистить --patch fix.json --candidate review2 --allow-build --agent hermes --home C:/Lab --v8 C:/Lab/bin/ibcmd.exe --test-base ib --entry МояФорма.xml
~~~

Нужна чистая отдельная выгрузка без скрытых файлов. Для сборки задайте реальный абсолютный путь к доверенному 1cv8 или ibcmd, установите epf-build с --allow build и укажите в локальном .v8-project.json единственную соответствующую файловую ИБ с environment=test и confirmed_test_copy=true. Применяйте только к разрешённой синтетической базе. Исходники не перезаписываются. Команда сверяет SHA, создаёт отдельный вариант, повторяет статическую проверку и по запросу вызывает установленный epf-build. Повторное использование имени запрещено. При UNKNOWN проверьте остаточный процесс и выходной файл. Контроль --timeout ограничивает ожидание, не гарантирует остановку дочернего процесса 1С.

Даже при выборе ibcmd установленный epf-build использует Конфигуратор для проверки модулей и обработчиков. Для этого он создаёт временную служебную базу в .1c-toolkit/build. Нужны лицензия и доступ клиента к штатному каталогу профиля. При тайм-ауте сохраните временный каталог до сверки процессов. Если создание временной базы запрещено, ограничьтесь статической проверкой без --allow-build.

После сборки агент проверяет хеш и повторяет исходное действие через разрешённый клиент. Используйте [сценарий расчёта](../templates/web-acceptance-scenario.mjs) и [чтение карточек](../templates/web-record-check.mjs) с установленным web-test, только на синтетических записях. Сохраните обезличенные доказательства, сверьте данные независимо, запустите task check. Для [прикладных кейсов](../benchmark/applied/README.md) нужны подготовленные конфигурации и роли. Пустая ИБ не заменяет их.

## Границы анализа

- Light при ≤8 ГиБ, менее 3 ГиБ свободной памяти или неизвестных ресурсах. Один поток, кэш SQLite 1 МиБ. Normal использует 4 МиБ. Performance при ≥15 ГиБ, ≥7 ГиБ свободно и ≥4 логических процессорах проверяет хеши в 2–4 потока. Записи в базу последовательно. Уровень нагрузки не отменяет проверок.
- SHA-256 пересчитывается при запросе для защиты от устаревания. Повторно разбираются только изменённые XML/BSL. Для больших проектов выберите целевую выгрузку и учитывайте её границы.
- analyze ищет по синтаксическим признакам, без профилирования. bsp находит экспортные методы общих модулей, включая доработки. Сверьте происхождение, сигнатуру, контекст и версию БСП. regress обходит индекс с пределом глубины и числа совпадений. Динамические вызовы, неоднозначные имена и невыгруженные зависимости требуют проверки вручную.
