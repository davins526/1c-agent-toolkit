// Installed web-test only. Copy and configure for synthetic data after task brief and preflight.
// Supply exact 1C navigation links from the approved session, not external URLs or credentials.
const fixture = {
  testSessionReviewed: false,
  catalog: { link: '', title: '', fields: { Код: 'M-01' } },
  document: { link: '', title: '', fields: { Номер: 'TEST-01' } }
};
if (!fixture.testSessionReviewed) throw new Error('Verify the isolated test session and target role');
for (const [kind, prefix] of [['catalog','Catalog'], ['document','Document']]) {
  const record = fixture[kind];
  const pattern = new RegExp('^e1cib/data/' + prefix + '\\.[\\p{L}_][\\p{L}\\d_]*\\?ref=[\\da-f]{32}$','iu');
  if (!pattern.test(record.link) || !record.title || !Object.keys(record.fields).length) {
    throw new Error('Configure one synthetic ' + kind);
  }
  for (const pass of [1,2]) {
    await navigateLink(record.link);
    const state = await getFormState();
    if (!state.form || state.title !== record.title || state.errors) throw new Error('Check '+kind+' form');
    for (const [name,expected] of Object.entries(record.fields)) {
      const matches = (state.fields || []).filter(x => x.name === name);
      if (matches.length !== 1 || String(matches[0].value).trim() !== expected) {
        throw new Error(kind+' mismatch at '+name);
      }
    }
    writeFileSync(kind+'-'+pass+'.png', await screenshot());
    await closeForm({save:false});
    const closed = await getFormState();
    if (closed.form && closed.title === record.title) throw new Error('Form still open');
  }
}
console.log('Synthetic records reopened. Verify posting and register movements independently.');
