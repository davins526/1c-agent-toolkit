# Context Engine · локальное состояние задачи

[Поиск по XML и BSL, разбор стека и команды task learn / recall](knowledge.md)

Используйте для длинных задач. Для чтения одного XML достаточно профильного скилла. Установка в ядро агента, фоновый процесс и вызовы модели не нужны. Запускайте CLI из корня проекта. Для другого проекта укажите абсолютный путь к scripts/toolkit.py. Python 3.12 и зависимости из requirements-dev.txt нужны только для проверок и этого режима.

## Проба на копии репозитория

```sh
python -m pip install -r requirements-dev.txt
python scripts/toolkit.py task init demo --spec benchmark/end-to-end/B-ui-defects/task.md --criteria examples/acceptance/criteria.json --source benchmark/end-to-end/B-ui-defects/broken
python scripts/toolkit.py task route demo --workflow managed-form --query form-info
python scripts/toolkit.py task checkpoint demo --stage IMPLEMENTATION --reason inspected --next inspect-handlers
python scripts/toolkit.py task resume demo
python scripts/toolkit.py task summary demo --budget 1200
python scripts/toolkit.py task check demo
```

Это демонстрация незавершённой задачи с примером структуры критериев. Последняя команда должна вернуть **1**, без клиента подтвердить результат нельзя. Для реальной задачи согласуйте собственные критерии до начала работ. Создайте новый ID. Для смены требований используйте `task revise ID` с аргументами init, новой revision, `--previous` из поля requirements и `--reason` с подтверждённым основанием. История сохраняется.

## Работа агента

1. До подключения проверьте `preflight` по [инструкции](install.md#at-001). Во всех командах указывайте одинаковые `--agent hermes --profile NAME --context env.json`. Здесь profile обозначает экземпляр агента. Обезличенный JSON содержит только `{"test_base":"lab","identity":"lab-id","configuration":"rev42","platform":"8.3.27.1688","client":"thin"}`. Значения получают на разрешённом стенде. Декларация в файле не даёт доступа. Для другой конфигурации, профиля, клиента или ИБ заводите новую задачу.
2. Для маршрутизации задайте `--selection developer`, нужный workflow, при наличии `--skills-dir DIR` и только разрешённые `--allow`. Выдаётся до пяти кандидатов из каталога. Наличие SKILL.md проверяется отдельно от обнаружения агентом. Сверьте зависимости, preflight и схемы tools/list. Читайте только выбранный SKILL.md. Роли и делегирование описаны в [workflows](../workflows/README.md).
3. Этапы идут от ANALYSIS через IMPLEMENTATION, BUILD и TEST к ACCEPTANCE. Перейти помогает `task checkpoint ID --stage BUILD --reason edited --next compile`. Для пропуска нужен `--skip` с обоснованием. Пропуск не отменяет критерии. Возврат после дефекта сбрасывает результат. При изменении файлов выполните resume. Смена хеша инвалидирует факты и результаты, требует повторной проверки. Сборку храните отдельно от дерева исходников. Привяжите её через `task checkpoint ID --artifact out/test.epf --reason built`.
4. Для подтверждённых метаданных используйте `--metadata NAME --reason PROOF` с checkpoint. Не кешируйте остатки и другие изменяемые значения. Записывайте, например, `task evidence ID --tool form-info --signal failed --code XML01`. Сигналы discovered, read, called, succeeded, failed, diagnosed и blocked являются ручными. После трёх повторов требуется diagnosed с причиной и новым подходом либо blocked. Успех со ссылкой на проверку снимает блокировку. Записи captured фиксируют только наблюдения самого CLI.
5. Перед запуском сохраните binding из `task status ID` в одноимённом поле [результатов](../schemas/acceptance-results.schema.json). Не обновляйте привязку задним числом. Для каждого PASS укажите фактические шаги, tool, относительный путь evidence.artifact внутри artifacts/, его sha256 и отдельный artifact_sha256 сборки. Для VERIFY и L4 обязательны независимые reference, measured и verification (independent либо mcp-query). При writes требуется mcp-query. Для интерфейса нужны L3 и L4 на требуемом клиенте и целевая роль. Схема и проверка хешей не подтверждают истинность наблюдений.
6. Импортируйте `task evidence ID --results results.json` и проверьте `task report ID`. После устранения всех замечаний выполните `task checkpoint ID --stage ACCEPTANCE --reason reviewed` и `task check ID`. Код 0 у check означает прохождение локальных критериев, 1 означает незавершённость, 2 означает ошибку входных данных или состояния. Проверяйте заново перед сдачей. [Правила приёмки](acceptance.md).

## Сохранение и восстановление

Перед сжатием или остановкой выполните checkpoint с --next. В новой сессии выполните resume, summary, затем прочитайте TASK.md и открытые критерии. Бюджет сводки оценочный. При overflow прочитайте оригинал полностью. Это файловый режим, автоматическое чтение моделью и принудительная остановка агента не гарантируются. Команда context добавляет только управляемый блок инструкций по отдельному плану. Удаление через context --remove с новым планом. Пользовательские hooks не меняются.

В `.1c-toolkit/tasks/ID` база history.sqlite хранит ревизии. Запись сериализована транзакцией. TASK.md, STATE.json и EVIDENCE.jsonl восстанавливаются из последней подтверждённой ревизии через `task recover ID`. Сначала сохраните копию при расхождении. Повреждённую БД восстанавливайте из доверенной резервной копии. Каталог локальный и изменяемый, это не защищённый аудит. Закройте доступ другим пользователям, исключите из Git и резервных копий общего доступа. Не помещайте туда данные клиентов, секреты, скрытые рассуждения и полные логи. Для удаления остановите работу с задачей, сохраните разрешённые результаты и удалите только её каталог.
