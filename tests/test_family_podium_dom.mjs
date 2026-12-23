import assert from 'node:assert/strict';
// Le podium n'affiche pas de marche vide : deux enfants à égalité (ou à zéro
// au départ) partagent une seule marche.
const {Window} = await import(process.env.DOM_TEST_MODULE || 'happy-dom');
const window = new Window();
Object.assign(globalThis, {window, document: window.document, HTMLElement: window.HTMLElement,
  customElements: window.customElements, CustomEvent: window.CustomEvent, localStorage: window.localStorage});
customElements.define('home-assistant', class extends HTMLElement {});
await import('../custom_components/hopla/frontend/hopla-family-card.js');

const states = {
  'sensor.hopla_points_elena': {state: '0', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 0}},
  'sensor.hopla_points_anna': {state: '0', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member', total_points: 0}},
};
const build = states => {
  const card = document.createElement('hopla-family-card');
  card.setConfig({});
  card.hass = {user: {id: 'tablet'}, language: 'fr', locale: {language: 'fr'}, states, callService: async () => ({response: {}})};
  document.body.append(card);
  return card;
};
let podium = build(states).shadowRoot.querySelector('.podium');
assert.ok(podium.classList.contains('steps1'), 'à égalité, une seule marche');
assert.equal(podium.querySelectorAll('.podium-col').length, 1);
assert.equal(podium.querySelectorAll('.podium-member').length, 2, 'les deux enfants sont sur la marche');
assert.equal(podium.querySelectorAll('.face.empty').length, 0, 'aucun rond vide');
// Un écart de points rend les deux marches.
const apart = {...states, 'sensor.hopla_points_anna': {state: '5', attributes: {hopla_member_id: 3, display_name: 'Anna', role: 'member', total_points: 5}}};
podium = build(apart).shadowRoot.querySelector('.podium');
assert.ok(podium.classList.contains('steps2'));
assert.equal(podium.querySelectorAll('.podium-col').length, 2);
console.log('ok');
process.exit(0);
