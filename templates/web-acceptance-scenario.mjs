// Шаблон пользовательского сценария приёмки для web-test (upstream cc-1c-skills).
// Запуск: node <web-test>/scripts/run.mjs run <url> <этот файл> --timeout-min=10
// Правьте только шаги; API берётся из upstream (getFormState, fillFields, clickElement, ...).
const EPF = 'C:/scratch/build/МояОбработка.epf';       // собранная ревизия
const EPF_SHA256 = '<sha256 из отчёта сборки>';        // сверка перед открытием

// 1. Открыть именно проверенный артефакт. Без совпадающего хеша платформа НЕ подтверждается.
const opened = await openFile(EPF, { confirmSecurity: true, approvedSha256: EPF_SHA256 });
if (opened.securityConfirmation) {
  throw new Error('Открытие остановлено: диалог безопасности не подтверждён (непроверенный артефакт)');
}
if (!opened.form) throw new Error('Форма обработки не открылась');
console.log('opened form:', opened.title);

// 2. Заполнить реквизиты и выполнить действие пользователя.
await fillFields({ 'Сумма': '120' });
const clicked = await clickElement('Рассчитать');
if (clicked.errors) throw new Error('Ошибка после нажатия: ' + JSON.stringify(clicked.errors));

// 3. Дождаться наблюдаемого результата, а не считать клик успехом.
const state = await getFormState();
const result = (state.fields || []).find(f => /Результат/.test(f.name + ' ' + (f.label || '')));
console.log(JSON.stringify({ result: result ? result.value : null, title: state.title }));
if (!result || String(result.value).replace(/\s/g, '') !== '20,00') {
  throw new Error('Ожидалось 20,00, получено: ' + (result ? result.value : 'нет поля'));
}

// 4. Доказательство: скриншот рядом с результатом (сам файл — в артефакты приёмки).
writeFileSync('acceptance-shot.png', await screenshot());
await closeForm({ save: false });
console.log('PASS: сценарий выполнен');
