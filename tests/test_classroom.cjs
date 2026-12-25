// Exercise the offline lesson with local DOM stubs; compare all eight rows to the actual sample.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const read = name => readFileSync(join(__dirname, '..', name), 'utf8');
test('prediction, replay, fault toggle and export', async () => {
  const html = read('tools/classroom.html');
  const rows = read('examples/traces/oe-handoff.csv').split(/\r?\n/);
  const fields = Object.fromEntries(Array.from(html.matchAll(/ id="(\w+)"/g),
    m => [m[1], {value: ''}]));
  let saved;
  const document = {
    getElementById: id => fields[id],
    createElement: () => ({click() {}})
  };
  vm.runInNewContext(html.split('<script>')[1].split('</script>')[0], {
    document, Blob: require('node:buffer').Blob,
    URL: {createObjectURL(blob) {saved = blob;}}, setTimeout() {}
  });
  fields.start.onclick();
  assert.ok(fields.note.textContent);
  fields.guess.value = '预测';
  fields.reason.value = '理由';
  fields.start.onclick();
  assert.ok(fields.reason.disabled && fields.guess.disabled);
  for (const n of [20, 32, 36, 37, 42, 43, 44, 46, 47]) {
    assert.equal(fields.raw.textContent.split('\n')[1], rows[n - 1]);
    assert.equal(fields.end.hidden, n !== 47);
    if (n !== 47) fields.next.onclick();
  }
  fields.fault.onclick();
  assert.ok(fields.prev.disabled && fields.next.disabled && fields.end.hidden);
  fields.fault.onclick();
  assert.ok(!fields.end.hidden);
  fields.gap.onclick();
  assert.ok(fields.end.hidden && fields.next.disabled && fields.prev.disabled);
  assert.match(fields.explain.textContent, /拒绝/);
  fields.gap.onclick();
  assert.equal(fields.raw.textContent.split('\n')[1], rows[46]);
  assert.ok(!fields.end.hidden);
  fields.save.onclick();
  assert.equal(saved, undefined);
  fields.evidence.value = '证据';
  fields.why.value = '回答';
  fields.save.onclick();
  const data = JSON.parse(await saved.text());
  assert.equal(data.evidence, '证据');
  assert.equal(data.reason, '理由');
  assert.equal(data.transfer, '回答');
  assert.equal(data.checkedGap, true);
  assert.equal(data.exampleViewed, true);
});
