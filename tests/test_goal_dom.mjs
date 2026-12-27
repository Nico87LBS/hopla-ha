// L'objectif d'une tâche « Toujours » : sa jauge sur les deux cartes.
import assert from 'node:assert/strict';
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
customElements.define('ha-form', class extends HTMLElement {});
await import('../custom_components/hopla/frontend/hopla-family-card.js');
await import('../custom_components/hopla/frontend/hopla-user-todo-card.js');
const {goalGauge} = await import('../custom_components/hopla/frontend/hopla-i18n.js');

const later = new Date(Date.now() + 86400000).toISOString();
const before = new Date(Date.now() - 60000).toISOString();
const goal = (done, extra = {}) => ({done, target: 4, period: 'week', bonus: 0, ends_at: later, ...extra});
const key = k => k;
assert.equal(goalGauge(null, new Date(), key), null);
assert.equal(goalGauge(goal(1, {target: 0}), new Date(), key), null);
assert.equal(goalGauge(goal(6), new Date(), key).percent, 100, 'never over 100 %');
assert.equal(goalGauge(goal(4, {ends_at: before}), new Date(), key).percent, 0, 'a period that ended starts again');

const person = (id, name) => ({state: '0', attributes: {hopla_member_id: id, display_name: name, role: 'member'}});
const task = (id, name, extra) => ({state: name, attributes: {task_id: id, is_active: true, frequency_type: 'always', assignee_ids: [2], assigned_to_user_id: 2, ...extra}});
const states = {'sensor.e': person(2, 'Elena'), 'sensor.a': person(3, 'Anna'),
  'sensor.1': task(1, 'Courir', {goal: goal(2, {bonus: 5})}),
  'sensor.2': task(2, 'Dessiner', {}),
  'sensor.3': task(3, 'Lire', {copy_group: 'l', goal: goal(4)}),
  'sensor.4': task(4, 'Lire', {copy_group: 'l', goal: goal(1), assignee_ids: [3], assigned_to_user_id: 3})};
const card = document.createElement('hopla-family-card');
card.setConfig({show_goals: false});
card.hass = {user: {id: 'u'}, locale: {language: 'fr'}, states, callService: async () => ({})};
document.body.append(card);
await new Promise(resolve => setTimeout(resolve, 0));
const text = node => node.textContent.replace(/\s+/g, ' ').trim();
const row = name => [...card.shadowRoot.querySelectorAll('.row')].find(r => text(r).startsWith(name));
assert.match(text(row('Courir').querySelector('.task-goal')), /^2\/4 cette semaine ?\+5 hops à la clé$/);
assert.equal(row('Courir').querySelector('.tg-bar').getAttribute('aria-valuenow'), '50');
assert.ok(row('Courir').querySelector('[data-action="complete"]'));
assert.equal(row('Dessiner').querySelector('.task-goal'), null, 'no goal, no gauge');
const copies = [...row('Lire').querySelectorAll('.task-goal')].map(text).sort();
assert.equal(copies.length, 2);
assert.match(copies[0], /^Anna · 1\/4 cette semaine$/);
assert.match(copies[1], /^Elena · 4\/4 cette semaine ?Objectif atteint$/);
assert.ok(row('Lire').querySelector('.task-goal.reached'));
assert.equal(row('Lire').querySelectorAll('[data-action="complete"]').length, 2, 'still to do once the goal is reached');
card.remove();

const list = document.createElement('hopla-user-todo-card');
list.setConfig({entity: 'todo.all', user_id: 2});
list.hass = {locale: {language: 'en'}, callService: async () => ({}), states: {'todo.all': {state: '2', attributes: {family_members: [{user_id: 2, display_name: 'Elena'}],
  tasks: [{task_id: 1, assigned_to: 2, name: 'Run', frequency_type: 'always', goal: goal(1)}, {task_id: 2, assigned_to: 2, name: 'Draw', frequency_type: 'always', goal: null}]}}}};
document.body.append(list);
await new Promise(resolve => setTimeout(resolve, 0));
const gauges = list.shadowRoot.querySelectorAll('.task-goal');
assert.equal(gauges.length, 1);
assert.equal(text(gauges[0]), '1/4 this week');
assert.equal(gauges[0].querySelector('.goal-fill').style.width, '25%');
console.log('goal gauge on both cards');
process.exit(0);
