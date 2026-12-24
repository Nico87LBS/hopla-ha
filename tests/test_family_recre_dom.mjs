import assert from 'node:assert/strict';
// The family card shows the free play time left of each member (a reward,
// tasks done), and nothing for a member who has none.
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
await import('../custom_components/hopla/frontend/hopla-family-card.js');

const settle = () => new Promise(resolve => setTimeout(resolve, 20));
const cards = [];
const make = async (elena, anna, language = 'fr') => {
  const states = {
    'sensor.hopla_points_elena': {state: '4', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 4, recre: elena}},
    'sensor.hopla_points_anna': {state: '2', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member', total_points: 2, recre: anna}},
    'sensor.hopla_games_today': {state: 'x', attributes: {hopla_games: true, household: 'family', family_currency: 'hops', ranks: []}},
  };
  const card = document.createElement('hopla-family-card');
  card.setConfig({show_goals: true});
  card.hass = {user: {id: 'tablet'}, locale: {language}, states, callService: async () => ({})};
  document.body.append(card);
  cards.push(card);
  await settle();
  return card.shadowRoot;
};

let root = await make({bank: 750, on: true, task_minutes: 1, task_cap: 15}, {bank: 0, on: true, task_minutes: 1, task_cap: 15});
const rows = [...root.querySelectorAll('.recre-pin')];
assert.equal(rows.length, 1, 'only the member with time left is shown, on their face');
assert.match(rows[0].getAttribute('title'), /Récré : 12 min/);
assert.match(rows[0].textContent, /12 min/);

root = await make({bank: 30, on: true}, {bank: 0}, 'en');
assert.match(root.querySelector('.recre-pin').getAttribute('title'), /Playtime: under a minute/);

// Le jardin du lapin de la semaine, commun à la famille.
{
  const garden = {plants: [{kind: 'carrot', grown: true}, {kind: 'tulip', grown: false}, {kind: 'tree', grown: false}], tasks: 3, games: 1, grown: 1, kinds: ['carrot']};
  const states = {
    'sensor.hopla_points_elena': {state: '4', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 4}},
    'sensor.hopla_games_today': {state: 'x', attributes: {hopla_games: true, household: 'family', family_currency: 'hops', ranks: [], garden}},
  };
  const card = document.createElement('hopla-family-card');
  card.setConfig({show_goals: true});
  card.hass = {user: {id: 'tablet'}, locale: {language: 'fr'}, states, callService: async () => ({})};
  document.body.append(card);
  cards.push(card);
  await settle();
  const section = card.shadowRoot.querySelector('.garden');
  assert.ok(section, 'la carte du jardin');
  assert.equal(section.querySelectorAll('.garden-bed svg').length, 3);
  assert.match(section.querySelector('.garden-bed').getAttribute('aria-label'), /1 plantes poussées et 2 graines/);
  assert.match(section.querySelector('.garden-count').textContent, /1 \/ 3 poussées/);
  assert.match(section.querySelector('.garden-chips').textContent, /3 tâches faites.*1 partie d’Apprendre/);
  assert.ok(section.querySelector('.garden-rabbit'), 'le lapin garde le jardin');
}

// Les défis croisés : à relever par la personne, à valider pour un parent.
{
  const states = {
    'sensor.hopla_points_anna': {state: '2', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member', total_points: 2, word_challenges: 2}},
    'sensor.hopla_games_today': {state: 'x', attributes: {hopla_games: true, household: 'family', family_currency: 'hops', ranks: [], pending_word_challenges: 1}},
  };
  const card = document.createElement('hopla-family-card');
  card.setConfig({show_goals: true});
  card.hass = {user: {id: 'tablet'}, locale: {language: 'fr'}, states, callService: async () => ({})};
  document.body.append(card);
  cards.push(card);
  await settle();
  const texts = [...card.shadowRoot.querySelectorAll('.shelf-row .badge-count')].map(el => el.textContent);
  assert.ok(texts.some(text => /2 défis à relever/.test(text)), texts.join('|'));
}

for (const card of cards) card.remove();
