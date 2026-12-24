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
  {code: 'custom.1', icon: 'heart', color: 'green', metric: null, threshold: null, name: 'A aidé', is_new: false}]};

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

const medals = [...root.querySelectorAll('.shelf-row .medal')];
assert.equal(medals.length, 2);
assert.equal(medals[0].getAttribute('title'), '7 jours de suite', 'a badge of Hopla is named from what it counts');
assert.equal(medals[1].getAttribute('title'), 'A aidé', 'a badge made by a parent has its own name');
assert.equal(medals[0].querySelector('.step').textContent, '7', 'the step is written in the medal');
assert.equal(root.querySelector('.shelf-name'), null);
medals[0].click();
await settle();
assert.equal(root.querySelector('.shelf-name').textContent, '7 jours de suite', 'a touch names the badge');
assert.match(root.querySelector('.shelf-row .badge-count').textContent, /2 \/ 15/);
assert.match(root.querySelector('.badge-new').textContent, /1 nouveau/);

root = await make('adults', 'en');
assert.match(root.querySelector('.tribe-title').textContent, /The household this week/);

root = await make('family', 'fr', false);
assert.equal(root.querySelector('.tribe'), null, 'no goal, no block');

for (const card of cards) card.remove();
