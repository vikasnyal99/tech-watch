const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function setup({ mode = 'cards', section = 'trending', modal = false } = {}) {
  const code = fs.readFileSync('web/app.js', 'utf8');
  const swipe = code.slice(code.indexOf('let cardMotionBusy=false'), code.indexOf('let lastWheel=0;'));
  const listeners = {};
  const state = {page: 'briefs', mode, tab: section, filterOpen: modal, detailsOpen: false,
    positions: {feed: 0, stack: 0, trending: 0, ai: 0}, items: [{}, {}], prefs: {reduced_motion: true}};
  const app = {addEventListener: (name, handler) => { listeners[name] = handler; }};
  const context = {app, state, names: {trending:'Trending', stack:'Feed', ai:'AI'},
    window: {innerWidth: 390}, performance: {now: () => 100}, matchMedia: () => ({matches: true}),
    switchSection: (tab) => {state.tab = tab;}, render: () => {}, document: {querySelector: () => null},
  };
  vm.runInNewContext(swipe, context);
  function gesture(dx, dy, { startX = 195, surface = mode === 'cards' ? 'card' : 'list', control = false, content = null } = {}) {
    const target = {closest(selector) {
      if(selector === '.card-stage,.list,.empty') return {};
      if(selector === '.card-stage') return surface === 'card' ? {} : null;
      if(selector === '.card-stage .card-content') return content;
      if(selector === 'button,a,input,select,textarea') return control ? {classList: {contains: () => false}} : null;
      return null;
    }};
    const at = (x,y) => ({target, touches: [{}], changedTouches: [{clientX:x, clientY:y}]});
    listeners.touchstart(at(startX, 400));
    listeners.touchmove(at(startX + dx, 400 + dy));
    listeners.touchend(at(startX + dx, 400 + dy));
  }
  return {state, gesture};
}

test('horizontal swipes follow section order and stop at both ends', () => {
  const {state, gesture} = setup();
  for (const expected of ['stack', 'ai', 'ai']) { gesture(-120, 4); assert.equal(state.tab, expected); }
  for (const expected of ['stack', 'trending', 'trending']) { gesture(120, 4); assert.equal(state.tab, expected); }
});

test('vertical, diagonal, short, edge, control and modal gestures do not change sections', () => {
  const {state, gesture} = setup();
  gesture(-10,-130); gesture(-80,-80); gesture(-20,0); gesture(-120,0,{startX:10}); gesture(-120,0,{control:true});
  assert.equal(state.tab, 'trending');
  const blocked = setup({modal:true}); blocked.gesture(-120,0); assert.equal(blocked.state.tab, 'trending');
});

test('horizontal swipes work in list mode', () => {
  const {state, gesture} = setup({mode:'list'});
  gesture(-120,0); assert.equal(state.tab,'stack');
});


test('overflowing story scrolls vertically and still permits section swipes', () => {
  const {state, gesture} = setup();
  const content = {scrollHeight: 300, clientHeight: 100, scrollTop: 0};
  gesture(0, -100, {content});
  assert.equal(content.scrollTop, 100);
  assert.equal(state.tab, 'trending');
  gesture(-120, 0, {content});
  assert.equal(state.tab, 'stack');
});
