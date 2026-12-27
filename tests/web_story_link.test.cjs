const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function setup(url, {onboarded = false, found = true} = {}) {
  const calls = [];
  const code = fs.readFileSync('web/brief.js', 'utf8');
  const app = fs.readFileSync('web/app.js', 'utf8');
  const context = {URLSearchParams, encodeURIComponent, location: new URL(url), state: {prefs: {onboarded}},
    history: {replaceState: (_a, _b, path) => calls.push(['url', path])},
    openStories: (items, id, label) => calls.push(['story', id, label]),
    api: async path => { if (!found) throw Error('404'); return {id: path.split('/').pop()}; }};
  vm.runInNewContext(code.slice(code.indexOf('async function openLink'), code.indexOf('// An app left open')) +
    'async function openBriefPage(){opened()}' + app.slice(app.indexOf('function storyDate'), app.indexOf('function current()')),
    Object.assign(context, {opened: () => calls.push(['brief'])}));
  return {context, calls};
}

test('a shared story opens for a first-time visitor', async () => {
  const {context, calls} = setup('https://t.test/story/abc');
  assert.equal(await context.openLink(), 'opened');
  assert.deepEqual(calls, [['url', '/'], ['story', 'abc', 'Shared story']]);
});

test('notification links, removed stories and ordinary visits', async () => {
  assert.equal(await setup('https://t.test/').context.openLink(), 'none');
  assert.equal(await setup('https://t.test/?brief=1').context.openLink(), 'none');
  assert.equal(await setup('https://t.test/story/gone', {found: false}).context.openLink(), 'missing');
  const {context, calls} = setup('https://t.test/?brief=1', {onboarded: true});
  assert.equal(await context.openLink(), 'opened');
  assert.deepEqual(calls, [['url', '/'], ['brief']]);
});

test('card dates keep the publisher day and tolerate missing dates', () => {
  const {context} = setup('https://t.test/');
  assert.match(context.storyDate({published_at: '2026-12-27T23:30:00Z'}), /27/);
  assert.equal(context.storyDate({}), '');
});

test('cards draw before any Morning Brief has loaded', () => {
  const code = fs.readFileSync('web/brief.js', 'utf8');
  const context = {localStorage: {}, state: {brief: null}};
  vm.runInNewContext(code.slice(code.indexOf('function readStore'), code.indexOf('function briefDate')), context);
  assert.equal(context.briefLeft(), 0);
  context.state.brief = {date: '2026-12-28', items: [{release_id: 'a'}, {release_id: 'b'}]};
  assert.equal(context.briefLeft(), 2);
  context.localStorage.tw_brief = JSON.stringify({date: '2026-12-28', read: ['a']});
  assert.equal(context.briefLeft(), 1);
});
