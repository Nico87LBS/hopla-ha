import assert from 'node:assert/strict';
// A task missed in the last days shows a « Valider » button in the child's
// history, for a parent only: it counts the task done (hops, routine, streak).
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
await import('../custom_components/hopla/frontend/hopla-family-card.js');

const now = Date.now();
const day = 86400000;
const row = (id, ago, extra = {}) => ({id, user_id: 2, user_name: 'Elena', action: 'missed', points: 0, delta: 0, reason: null,
  task_id: 5, name: 'Dents', created_by: 2, created_at: new Date(now - ago).toISOString(), ...extra});
const page = {entries: [row(11, day), row(12, 10 * day), row(13, day, {action: 'task', points: 2, delta: 2})], more: false};
const calls = [];
const states = {
  'sensor.hopla_points_elena': {state: '4', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 4}},
};
const make = async parent => {
  const hass = {user: {id: 'u'}, locale: {language: 'fr'},
    states: parent ? states : {...states, 'binary_sensor.hopla_parent_mode': {state: 'off', attributes: {hopla_parent_mode: true,
      config_entry_id: 'entry', enabled: true, has_pin: true, parent_users: ['nico'], unlocked_until: null}}},
    callService: async (...args) => { calls.push(args); return {response: args[1] === 'get_points_history' ? page : {}}; }};
  const card = document.createElement('hopla-family-card');
  card.setConfig({});
  card.hass = hass;
  document.body.append(card);
  card.shadowRoot.querySelector('[data-action="sheet-history"][data-member="2"]')
    .dispatchEvent(new window.MouseEvent('click', {bubbles: true, composed: true}));
  await new Promise(resolve => setTimeout(resolve, 0));
  return card;
};

let card = await make(false);
assert.equal(card.shadowRoot.querySelectorAll('[data-action="validate-missed"]').length, 0, 'the tablet cannot validate');
card.remove();

card = await make(true);
const buttons = [...card.shadowRoot.querySelectorAll('[data-action="validate-missed"]')];
assert.equal(buttons.length, 1, 'only the recent missed task, not the old one nor a task done');
assert.deepEqual([buttons[0].dataset.task, buttons[0].dataset.entry, buttons[0].dataset.member], ['5', '11', '2']);
buttons[0].dispatchEvent(new window.MouseEvent('click', {bubbles: true, composed: true}));
await new Promise(resolve => setTimeout(resolve, 0));
assert.deepEqual(calls.find(call => call[1] === 'validate_missed').slice(1, 3), ['validate_missed', {task_id: 5, history_id: 11}]);
assert.ok(calls.filter(call => call[1] === 'get_points_history').length >= 2, 'the history is read again');
card.remove();
console.log('family card late validation tests passed');
