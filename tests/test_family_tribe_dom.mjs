import assert from 'node:assert/strict';
// The family card shows the goal everyone fills together and the badges of
// each member, with the words of the household and of the language.
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
await import('../custom_components/hopla/frontend/hopla-family-card.js');

const tribe = {kind: 'points', period: 'week', starts_at: '2026-12-21T00:00:00Z', ends_at: '2099-12-28T00:00:00Z', value: 120,
  next_target: 200, tiers: [{target: 100, reward: 'Dessin animé', reached: true}, {target: 200, reward: 'Gaufres', reached: false}]};
const badges = {obtained: 2, total: 15, new_count: 1, codes: ['auto.streak_7', 'custom.1'], recent: [
  {code: 'auto.streak_7', icon: 'flame', color: 'orange', metric: 'bestStreak', threshold: 7, name: null, is_new: true},
  {code: 'custom.1', icon: 'heart', color: 'green', metric: null, threshold: null, name: 'A aidé', is_new: false}],
  best: [{code: 'auto.streak_7', icon: 'flame', color: 'orange', metric: 'bestStreak', threshold: 7},
    {code: 'auto.tasks_10', icon: 'carrot', color: 'green', metric: 'tasks', threshold: 10}]};

const settle = () => new Promise(resolve => setTimeout(resolve, 20));
const cards = [];
const make = async (household, language = 'fr', withTribe = true) => {
  const states = {
    'sensor.hopla_points_elena': {state: '4', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 4, badges}},
    'sensor.hopla_games_today': {state: 'x', attributes: {hopla_games: true, tribe: withTribe ? tribe : null, household,
      family_currency: 'hops', ranks: []}},
  };
  const card = document.createElement('hopla-family-card');
  card.setConfig({});
  card.hass = {user: {id: 'tablet'}, locale: {language}, states, callService: async () => ({})};
  document.body.append(card);
  cards.push(card);
  await settle();
  return card.shadowRoot;
};

let root = await make('family');
assert.match(root.querySelector('.tribe-title').textContent, /La tribu cette semaine/);
assert.match(root.querySelector('.tribe-value').textContent, /120 hops gagnés ensemble/);
assert.match(root.querySelector('.tribe-next').textContent, /Encore 80 pour : Gaufres/);
assert.equal(root.querySelectorAll('.tribe-tiers li.reached').length, 1, 'the first tier is won');
assert.ok(root.querySelector('.tribe-gauge .gauge i').getAttribute('style').includes('60%'), 'the gauge leads to the last tier');

const medals = [...root.querySelectorAll('.podium-medals .medal')];
assert.equal(medals.length, 2, 'the best medal of each series, under the rank');
assert.equal(medals[0].getAttribute('title'), '7 jours de suite', 'a badge of Hopla is named from what it counts');
assert.equal(medals[0].querySelector('.mstep').textContent, '7', 'the step is written in the medal');
assert.equal(medals[0].querySelector('.step'), null, 'the pill must not take the podium step class');
assert.notEqual(medals[0].innerHTML.replace(/<i.*$/, ''), medals[1].innerHTML.replace(/<i.*$/, ''), 'one icon per series');
assert.equal(root.querySelector('.shelf-name'), null);
medals[0].click();
await settle();
assert.equal(root.querySelector('.shelf-name').textContent, '7 jours de suite', 'a touch names the badge');

// One switch per element: the shared goal off, or no badges. A card set with
// the removed garden keeps working.
{
  const card = document.createElement('hopla-family-card');
  card.setConfig({show_points: false, show_todo: false, show_done: false, show_rewards: false, show_bonus: false, show_tribe: false, show_badges: false, show_garden: true});
  card.hass = {user: {id: 'tablet'}, locale: {language: 'fr'}, callService: async () => ({}), states: {
    'sensor.hopla_points_elena': {state: '4', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 4, badges}},
    'sensor.hopla_games_today': {state: 'x', attributes: {hopla_games: true, tribe, household: 'family', family_currency: 'hops', ranks: [],
      garden: {plants: [{kind: 'carrot', grown: true}]}}}}};
  document.body.append(card);
  cards.push(card);
  await settle();
  assert.ok(card.shadowRoot.querySelector('ha-card'), 'a card still set with the garden, and a server that still sends it, works');
  assert.equal(card.shadowRoot.querySelector('.garden'), null, 'the garden is gone');
  assert.equal(card.shadowRoot.querySelector('.tribe-title'), null, 'the shared goal is switched off');
  assert.equal(card.shadowRoot.querySelector('.podium-medals'), null);
}

root = await make('adults', 'en');
assert.match(root.querySelector('.tribe-title').textContent, /The household this week/);

root = await make('family', 'fr', false);
assert.equal(root.querySelector('.tribe'), null, 'no goal, no block');

for (const card of cards) card.remove();
