// Шаблон пользовательского сценария приёмки для web-test (upstream cc-1c-skills).
// Запуск: node <web-test>/scripts/run.mjs run <url> <этот файл> --timeout-min=10
// Правьте только шаги; API берётся из upstream (getFormState, fillFields, clickElement, ...).
const EPF = 'C:/scratch/build/МояОбработка.epf';       // собранная ревизия
const EPF_SHA256 = '<sha256 из отчёта сборки>';        // сверка перед открытием

// 1. В изолированном тестовом сеансе после preflight. Проверить даже при отсутствии диалога.
const { createHash } = await import('node:crypto');
if (!/^[a-f0-9]{64}$/.test(EPF_SHA256) ||
    createHash('sha256').update(readFileSync(EPF)).digest('hex') !== EPF_SHA256) {
  throw new Error('Сверьте SHA-256 тестовой сборки до открытия');
}
const opened = await openFile(EPF, { confirmSecurity: true, approvedSha256: EPF_SHA256 });
if (opened.securityConfirmation) {
  throw new Error('Открытие остановлено: диалог безопасности не подтверждён (непроверенный артефакт)');
}
if (!opened.form) throw new Error('Форма обработки не открылась');
function value(state, name) {
  const fields = (state.fields || []).filter(f => f.name === name);
  if (fields.length !== 1) throw new Error('Нет однозначного поля ' + name);
  return String(fields[0].value ?? '').trim();
}
function number(state, name) {
  const raw = value(state, name).replace(/\s/g, '').replace(',', '.');
  if (!/^-?\d+(\.\d+)?$/.test(raw)) throw new Error('Ожидалось число в поле ' + name);
  return Number(raw);
}
async function press(name) {
  const response = await clickElement(name);
  if (response.errors) throw new Error('Ошибка команды ' + name);
  return getFormState();
}

// 2. Заполнить реквизиты и выполнить действие пользователя.
if (number(await getFormState(), 'Ставка') !== 20) throw new Error('Начальная ставка');
await fillFields({ 'Сумма': '120', 'Ставка': '20' });

// 3. Дождаться наблюдаемого результата, а не считать клик успехом.
const state = await press('Рассчитать');
if (number(state,'Результат') !== 20 || value(state,'Сообщение') !== 'Рассчитано') {
  throw new Error('Неверный результат или сообщение');
}

// 4. Доказательство: скриншот рядом с результатом (сам файл — в артефакты приёмки).
writeFileSync('acceptance-shot.png', await screenshot());
for (const fields of [{Сумма:'-1',Ставка:'20'}, {Сумма:'120',Ставка:'0'}]) {
  await fillFields(fields);
  const bad = await press('Рассчитать');
  if (number(bad,'Результат') !== 20 || !/ошиб|должн|недопустим/i.test(value(bad,'Сообщение'))) {
    throw new Error('Проверка ввода или сохранность результата');
  }
}
const reset = await press('Очистить');
if (number(reset,'Результат') !== 0 || number(reset,'Сумма') !== 0 ||
    number(reset,'Ставка') !== 20 || value(reset,'Сообщение') !== '') throw new Error('Сброс');
writeFileSync('acceptance-reset.png', await screenshot());
await closeForm({ save: false });
console.log('UI calculation and reset checked. Role and persistence checks are separate.');
