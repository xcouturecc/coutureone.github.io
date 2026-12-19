const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync('site/theme-init.js', 'utf8');
const date = '2026-07-31T08:13:10Z';
const cursor = Buffer.from(Buffer.from('cursor:v2:' + date + ':id').toString('base64')).toString('base64');
async function route(hash) {
  const redirected = [];
  vm.runInNewContext(script, {
    document: {documentElement: {setAttribute() {}}},
    localStorage: {getItem() {return null}},
    matchMedia() {return {matches: false}},
    location: {hash, search: '', replace(value) {redirected.push(value)}},
    addEventListener() {},
    atob: value => Buffer.from(value, 'base64').toString(),
    fetch: async () => ({json: async () => ({[date]: 1, __count: 9})}),
  });
  await new Promise(resolve => setImmediate(resolve));
  return redirected;
}
(async () => {
  assert.deepEqual(await route('#/posts/53'), ['/posts/53/']);
  assert.deepEqual(await route('#/'), ['/']);
  assert.deepEqual(await route('#/after/' + cursor), ['/page/2/']);
  assert.deepEqual(await route('#/before/' + cursor), ['/']);
  assert.deepEqual(await route('#section-heading'), []);
  console.log('PASS: old post/home/cursor links and ordinary heading anchors');
})();

const back = fs.readFileSync('site/article-back.js', 'utf8');
function backFrom(referrer, modifiers = {}, length = 3) {
  let handler, prevented = false, calls = 0;
  vm.runInNewContext(back, {
    URL, location: {origin:'https://blog.xcouture.cc'},
    document: {referrer, addEventListener(name, fn) { handler = fn; }},
    history: {length, back() { calls++; }}
  });
  handler({button:0, target:{closest: () => true}, preventDefault() {prevented = true}, ...modifiers});
  assert.equal(prevented, calls === 1);
  return calls;
}
for (const path of ['/posts/53/','/archive/','/stats/','/search/?q=Garmin','/page/2/','/tags/abcd/','/']) {
  assert.equal(backFrom('https://blog.xcouture.cc' + path), 1);
}
for (const url of ['','https://example.org/posts/53/','https://blog.xcouture.cc/posts/foo/']) {
  assert.equal(backFrom(url), 0);
}
assert.equal(backFrom('https://blog.xcouture.cc/posts/14/', {}, 1), 0);
assert.equal(backFrom('https://blog.xcouture.cc/posts/14/', {metaKey:true}), 0);
console.log('PASS: article chains, list sources, direct links and modified clicks');
