import assert from 'node:assert/strict';
// A morning routine on the family tablet: each child sees only the step to do now.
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
const {routineStep, waitsInRoutine} = await import('../custom_components/hopla/frontend/hopla-family-card.js');

const soon = minutes => new Date(Date.now() + minutes * 60000).toISOString();
const task = (id, name, user, due = soon(30)) => ({state: name, attributes: {task_id: id, is_active: true, assignee_ids: [user],
  assigned_to_user_id: user, points: 2, next_due_date: due}});
const routines = [{id: 1, name: 'Matin', bonus: 5, task_ids: [1, 2, 3, 4, 5, 6], chore_ids: [2, 3, 5],
  members: [{user_id: 2, current: 3, step: 2, done: 1, total: 3, finished: false},
    {user_id: 3, current: 2, step: 1, done: 0, total: 3, finished: false}]}];
const states = {
  'sensor.hopla_points_elena': {state: '0', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member'}},
  'sensor.hopla_points_anna': {state: '0', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member'}},
  'sensor.habiller_anna': task(2, "S'habiller", 3),
  'sensor.dents_elena': task(3, 'Dents', 2),
  'sensor.dents_anna': task(4, 'Dents', 3),
  'sensor.cartable_elena': task(5, 'Cartable', 2),
  'sensor.cartable_anna': task(6, 'Cartable', 3),
  'sensor.chambre': task(7, 'Chambre', 2),
  'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines}},
};
// The server decides which steps wait their turn: the card only reads it.
for (const id of ['sensor.dents_anna', 'sensor.cartable_elena', 'sensor.cartable_anna']) states[id].attributes.today_state = 'held';
const hass = {user: {id: 'tablet'}, locale: {language: 'fr'}, states, callService: async () => ({response: {}})};
const card = document.createElement('hopla-family-card');
card.setConfig({show_points: false});
card.hass = hass;
document.body.append(card);
const root = card.shadowRoot;
// The steps to do now, in the block, and the other tasks in the list: nothing twice, and steps waiting their turn stay hidden.
const shown = [...root.querySelectorAll('.rb-step, .row .name > span:first-child')].map(el => el.textContent);
assert.deepEqual(shown.sort(), ['Chambre', 'Dents', "S'habiller"], 'only the steps to do now, and other tasks');
// The routine under way stands out in its own block, above the list: one line
// per child with the step to do now, their face on the right to tick it, and
// the steps leave the list.
const blocks = root.querySelectorAll('.routine-block');
assert.equal(blocks.length, 1, 'one block for the morning routine');
assert.match(blocks[0].querySelector('.rb-title').textContent, /Matin/);
assert.deepEqual([...blocks[0].querySelectorAll('.rb-name')].map(el => el.textContent), ['Elena', 'Anna']);
assert.deepEqual([...blocks[0].querySelectorAll('.rb-count')].map(el => el.textContent.replace(/^\D+/, '')), ['2/3', '1/3'],
  'the step each child is at');
assert.deepEqual([...blocks[0].querySelectorAll('.rb-step')].map(el => el.textContent), ['Dents', "S'habiller"], 'the step to do now, one line per child');
assert.deepEqual([...blocks[0].querySelectorAll('.rb-next')].map(el => el.textContent.replace(/^(Ensuite : |Next: )/, '')),
  ['Cartable', 'Dents'], 'the next step by name, from the order of the routine');
const ticks = [...blocks[0].querySelectorAll('button.slot.tap')];
assert.deepEqual(ticks.map(el => [el.dataset.task, el.dataset.member]), [['3', '2'], ['2', '3']], 'each child’s face ticks their step');
const listed = [...root.querySelectorAll('.row')].filter(row => !row.closest('.routine-block'))
  .map(row => row.querySelector('.name > span:first-child').textContent);
assert.deepEqual(listed, ['Chambre'], 'the steps show once, in the block');
card.remove();

// Steps that can be done in any order: one line per open step under the child,
// and the end of the run shows in the block.
const anyOrder = [{id: 1, name: 'Soir', task_ids: [2, 4, 6], chore_ids: [2, 4, 6],
  members: [{user_id: 3, current: 2, available: [2, 4], step: 1, done: 0, total: 3, finished: false,
    ends_at: soon(90), next: 'Cartable'}]}];
const card2 = document.createElement('hopla-family-card');
card2.setConfig({show_points: false});
// In this run Anna's Dents is a step to do now too: the server says so.
const openDents = {...states['sensor.dents_anna'], attributes: {...states['sensor.dents_anna'].attributes, today_state: 'in_routine'}};
card2.hass = {...hass, states: {...states, 'sensor.dents_anna': openDents, 'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines: anyOrder}}}};
document.body.append(card2);
const block = card2.shadowRoot.querySelector('.routine-block');
assert.deepEqual([...block.querySelectorAll('.rb-step')].map(el => el.textContent).sort(), ['Dents', "S'habiller"]);
assert.equal(block.querySelectorAll('button.slot.tap').length, 2, 'a face per open step');
assert.equal(block.querySelectorAll('.rb-name').length, 1, 'the child is named once');
assert.match(block.querySelector('.rb-until').textContent, /^(jusqu’à|until) /);
card2.remove();

// Once every child finished, the block goes.
const finished = [{...routines[0], members: routines[0].members.map(p => ({...p, current: null, finished: true}))}];
const card3 = document.createElement('hopla-family-card');
card3.setConfig({show_points: false});
card3.hass = {...hass, states: {...states, 'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines: finished}}}};
document.body.append(card3);
assert.equal(card3.shadowRoot.querySelectorAll('.routine-block').length, 0);
card3.remove();

// Les étapes obligatoires sont faites mais il reste une étape facultative : le bloc reste affiché.
const optionalLeft = [{...routines[0], members: routines[0].members.map(p => ({...p, current: 3, available: [3], finished: true}))}];
const card3b = document.createElement('hopla-family-card');
card3b.setConfig({show_points: false});
card3b.hass = {...hass, states: {...states, 'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines: optionalLeft}}}};
document.body.append(card3b);
assert.equal(card3b.shadowRoot.querySelectorAll('.routine-block').length, 1, 'le bloc reste pour les étapes facultatives');
card3b.remove();

// A child with nothing open says why: here a step waits for a parent's approval.
const waitingChild = [{...routines[0], members: routines[0].members.map((p, index) => (index === 0 ? p : {...p, current: null, available: [], steps: [], waiting: 'approval'}))}];
const card4 = document.createElement('hopla-family-card');
card4.setConfig({show_points: false});
card4.hass = {...hass, states: {...states, 'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines: waitingChild}}}};
document.body.append(card4);
assert.match(card4.shadowRoot.querySelector('.routine-block').textContent, /validation d’un parent|approval/);
card4.remove();

// The server decides, once, which steps wait their turn: the card only reads it.
const later = {id: 5, due: new Date(Date.now() + 2 * 86400000), assignees: [2], assignedTo: 2};
assert.equal(waitsInRoutine({...later, today: 'visible'}), false);
assert.equal(waitsInRoutine({...later, today: 'held'}), true);
assert.equal(waitsInRoutine({...later, today: 'in_routine'}), false, 'the step to do now');
assert.equal(waitsInRoutine(later), false, 'without a decision, it shows');
assert.equal(routineStep(routines, {id: 3, assignees: [2], assignedTo: 2}).progress.step, 2);
assert.equal(routineStep(routines, {id: 7, assignees: [2], assignedTo: 2}), null);
// Two routines share a task: it waits only while it waits in each routine open.
const second = {id: 99, name: 'Hors école', task_ids: [5], members: [{user_id: 2, current: 5, available: [5], step: 1, total: 1, done: 0}]};
assert.equal(routineStep([...routines, second], {...later, due: new Date()}).routine.id, 99);
console.log('routine dom ok');
