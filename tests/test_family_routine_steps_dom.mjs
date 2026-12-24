import assert from 'node:assert/strict';
// Une routine du matin lue étape par étape sur la tablette : étapes faites par
// tous repliées, une tête par enfant sur chaque étape, éclair quand une autre
// personne a fait la tâche (Premier arrivé).
// L'heure est figée à midi : sans cela, « dans 60 minutes » passe minuit le soir et la tâche sort d'aujourd'hui.
const RealDate = Date;
const NOW = new RealDate('2026-10-21T12:00:00+02:00').getTime();
globalThis.Date = class extends RealDate {
  constructor(...args) { args.length ? super(...args) : super(NOW); }
  static now() { return NOW; }
};
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
const {routineScene, routineStepRows} = await import('../custom_components/hopla/frontend/hopla-family-card.js');

const soon = minutes => new Date(Date.now() + minutes * 60000).toISOString();
const task = (id, name, users, extra = {}) => ({state: name, attributes: {task_id: id, is_active: true, assignee_ids: users,
  assigned_to_user_id: users[0], points: 2, next_due_date: soon(30), today_state: 'in_routine', ...extra}});
const step = (id, position, name, chore, status, extra = {}) => ({step_id: id, position, name, chore_id: chore, status, missed: false, slot_id: '', ...extra});
const routines = [{id: 1, name: 'Matin', task_ids: [11, 12, 13, 14, 21, 22, 24], chore_ids: [11, 12, 13, 14], window: 'open', closes_at: soon(60),
  members: [
    {user_id: 2, current: 14, available: [14], step: 4, done: 3, total: 4, finished: false, ends_at: soon(60), steps: [
      step(1, 0, "S'habiller", 11, 'completed'), step(2, 1, 'Petit déjeuner', 12, 'completed'),
      step(3, 2, 'Mettre la table', 13, 'completed'), step(4, 3, 'Dents', 14, 'pending')]},
    {user_id: 3, current: 24, available: [24], step: 4, done: 3, total: 4, finished: false, ends_at: soon(60), steps: [
      step(1, 0, "S'habiller", 21, 'completed'), step(2, 1, 'Petit déjeuner', 22, 'completed'),
      step(3, 2, 'Mettre la table', 13, 'not_applicable', {done_by: 2}), step(4, 3, 'Dents', 24, 'pending')]}]}];
const states = {
  'sensor.hopla_points_elena': {state: '0', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member'}},
  'sensor.hopla_points_anna': {state: '0', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member'}},
  'sensor.dents_elena': task(14, 'Dents', [2]),
  'sensor.dents_anna': task(24, 'Dents', [3]),
  'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines}},
};
const hass = {user: {id: 'tablet'}, locale: {language: 'fr'}, states, callService: async () => ({response: {}})};
const card = document.createElement('hopla-family-card');
card.setConfig({show_points: false});
card.hass = hass;
document.body.append(card);
await new Promise(resolve => setTimeout(resolve, 50));
const block = card.shadowRoot.querySelector('.routine-block');
assert.ok(block, 'le bloc de la routine');
assert.match(block.querySelector('.rb-folded').textContent, /2 étapes faites par tous/);
assert.match(block.querySelector('.rb-folded').textContent, /S'habiller · Petit déjeuner/);
assert.match(block.querySelector('.rb-overall .rb-count').textContent, /6\/8/);
const lines = [...block.querySelectorAll('.rb-stepline')];
assert.deepEqual(lines.map(line => line.querySelector('.rb-step').textContent), ['Mettre la table', 'Dents']);
assert.match(lines[0].textContent, /Faite par Elena/, 'la tâche Premier arrivé dit qui l’a faite');
assert.equal(lines[0].querySelectorAll('.slot.taken').length, 1, 'tête grisée avec éclair pour Anna');
assert.equal(lines[0].querySelectorAll('.badge.done').length, 1, 'coche pour Elena');
assert.deepEqual([...lines[1].querySelectorAll('button.slot.tap')].map(el => [el.dataset.task, el.dataset.member]),
  [['14', '2'], ['24', '3']], 'chaque tête coche sa propre étape');
assert.equal(block.querySelectorAll('.rb-trail').length, 2, 'un lapin par enfant');
assert.match(block.querySelector('.rb-trail').getAttribute('aria-label'), /Le lapin de Elena attend : Dents/);
assert.equal(block.querySelector('.rb-trail').querySelectorAll('.rt-block.done').length, 3);
assert.equal(block.querySelector('.rb-trail').querySelectorAll('.rb-rabbit').length, 1);
card.remove();

// Le lapin attend à l'étape sautée et arrive à la porte quand tout est fait.
const st = (position, status, extra = {}) => ({position, name: `E${position}`, status, ...extra});
const skipped = routineScene({steps: [st(0, 'completed'), st(1, 'pending'), st(2, 'completed')]});
assert.equal(skipped.at, 1);
assert.equal(skipped.waitingFor, 'E1');
const arrived = routineScene({steps: [st(0, 'completed'), st(1, 'skipped'), st(2, 'not_applicable')]});
assert.equal(arrived.arrived, true);
assert.equal(arrived.steps.length, 2);

// Sans le détail des étapes (Hopla plus ancien), on garde la lecture enfant par enfant.
assert.equal(routineStepRows({children: [{member: {id: 2}, progress: {}}]}), null);
console.log('routine steps dom ok');
