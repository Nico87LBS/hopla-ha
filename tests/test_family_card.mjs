import assert from 'node:assert/strict';
globalThis.HTMLElement = class {};
globalThis.customElements = {define() {}, get() {}, whenDefined() { return Promise.resolve(); }};
globalThis.window = {};
const {adjustEffect, boardData, earnedChange, historyDays, historyKind, labelNames, liveSlot, parentAccess, podium, podiumPlace, rewardState, rowChrono, rowDeadline, taskRows} = await import('../custom_components/hopla/frontend/hopla-family-card.js');
const {deadlineLabel, translator} = await import('../custom_components/hopla/frontend/hopla-i18n.js');

assert.deepEqual(labelNames([{name: 'Enfants '}, 'Maison', {name: ''}, null]), ['enfants', 'maison']);
assert.deepEqual(labelNames('a, b'), ['a', 'b']);

const member = (id, name, points, role = 'member') => ({state: String(points), attributes: {hopla_member_id: id, display_name: name, role, entity_picture: `/p/${id}.jpg`}});
const task = (id, name, extra = {}) => ({state: name, attributes: {task_id: id, friendly_name: name, is_active: true, assignee_ids: [2, 3], labels: [{name: 'enfants'}], ...extra}});
const hass = {
  entities: {'sensor.other_task': {platform: 'other'}},
  states: {
    'sensor.hopla_points_nico': member(1, 'Nico', 0, 'admin'),
    'sensor.hopla_points_elena': member(2, 'Elena', 5),
    'sensor.hopla_points_anna': member(3, 'Anna', 2),
    'sensor.chambre': task(10, 'Chambre', {next_due_date: '2026-10-20T08:00:00Z', points: 3, pending_approval: true}),
    'sensor.table': task(11, 'Table', {next_due_date: '2026-10-20T17:00:00Z', assignee_ids: [3]}),
    'sensor.dents': task(12, 'Dents'),
    'sensor.plantes': task(13, 'Plantes', {next_due_date: '2026-10-25T09:00:00Z'}),
    'sensor.poubelles': task(14, 'Poubelles', {labels: [], assignee_ids: [1]}),
    'sensor.archived': task(15, 'Archived', {is_active: false}),
    'sensor.other_task': task(16, 'Other integration'),
    'sensor.hopla_rewards': {state: '1', attributes: {rewards: [{id: 1, name: 'Lecture', points_cost: 3}]}},
  },
};
const now = new Date('2026-10-20T12:00:00');

let data = boardData(hass, {due: 'today', labels: ['Enfants'], members: [2, 3]}, now);
assert.deepEqual(data.members.map(m => m.name), ['Elena', 'Anna']);
assert.deepEqual(data.tasks.map(t => t.name), ['Chambre', 'Table', 'Dents'], 'today and undated tasks, other integrations excluded');
assert.equal(data.tasks[0].pending, true);
assert.deepEqual(data.tasks[1].members.map(m => m.name), ['Anna'], 'only assignees get a photo');
assert.deepEqual(data.rewards.map(r => r.name), ['Lecture']);

// The labels filter names the tasks of today it keeps off the card, and never
// hides the surprise task of the day, nor any child's copy of it.
assert.deepEqual(boardData(hass, {due: 'today', members: [1, 2, 3]}, now).hiddenByLabels, [], 'nothing hidden without a filter');
data = boardData(hass, {due: 'today', labels: ['enfants'], members: [1, 2, 3]}, now);
assert.deepEqual(data.hiddenByLabels, ['Poubelles'], 'the task the filter hides is named, not those of other days');
const withSurprise = {...hass, states: {...hass.states,
  'sensor.hopla_games': {state: '', attributes: {hopla_games: true, surprise: {task_id: 14, task_ids: [14, 17], task_name: 'Poubelles', points: 3, day: '2026-10-20'}}},
  'sensor.poubelles_anna': task(17, 'Poubelles', {labels: [], assignee_ids: [3]})}};
data = boardData(withSurprise, {due: 'today', labels: ['enfants'], members: [1, 2, 3]}, now);
assert.ok(data.tasks.some(t => t.id === 14) && data.tasks.some(t => t.id === 17), 'the surprise task and its copies pass the filter');
assert.deepEqual(data.hiddenByLabels, [], 'the surprise task is not reported as hidden');
assert.equal(data.tasks.find(t => t.id === 14).surprise, 3);

data = boardData(hass, {due: 'all'}, now);
assert.deepEqual(data.tasks.map(t => t.name), ['Chambre', 'Table', 'Plantes', 'Dents', 'Poubelles']);
assert.deepEqual(data.tasks.at(-1).members.map(m => m.name), ['Nico']);

// A task assigned only to members outside the board is hidden.
// The parents stay off the podium unless the family puts them on it.
assert.deepEqual(boardData(hass, {due: 'all'}, now).podium.map(m => m.id), [2, 3]);
const podiumGames = on => ({...hass, states: {...hass.states, 'sensor.hopla_games': {state: '', attributes: {hopla_games: true, parents_on_podium: on}}}});
assert.deepEqual(boardData(podiumGames(true), {due: 'all'}, now).podium.map(m => m.id), [1, 2, 3]);
assert.deepEqual(boardData(podiumGames(false), {due: 'all', members: [1]}, now).podium.map(m => m.id), [1], 'without children, the parents stand on it');
data = boardData(hass, {due: 'all', members: [2, 3]}, now);
assert.equal(data.tasks.some(t => t.name === 'Poubelles'), false);
// The bare task name is the state; friendly_name may carry the device name.
data = boardData({states: {'sensor.e': member(2, 'Elena', 1), 'sensor.x': {state: 'Ranger', attributes: {task_id: 1, friendly_name: 'Hopla Chores Ranger', is_active: true}}}}, {due: 'all'}, now);
assert.equal(data.tasks[0].name, 'Ranger');

// A pending task knows who completed it, from the pending approvals sensor.
const withPending = {states: {...hass.states, 'sensor.hopla_pending_approvals': {state: '1', attributes: {tasks: [{task_id: 10, completed_by: 2}]}}}};
data = boardData(withPending, {due: 'today', members: [2, 3]}, now);
assert.equal(data.tasks.find(t => t.id === 10).completedBy.name, 'Elena');

// Tasks done today come from each member's recent completions, newest first.
const recent = (id, name, points, items) => ({...member(id, name, points), attributes: {...member(id, name, points).attributes, recent_completions: items}});
const withDone = {states: {...hass.states,
  'sensor.hopla_points_elena': recent(2, 'Elena', 5, [{task_id: 20, name: 'Lit', points: 1, completed_at: '2026-10-20T07:00:00Z', labels: []}, {task_id: 21, name: 'Hier', completed_at: '2026-10-19T07:00:00Z'}]),
  'sensor.hopla_points_anna': recent(3, 'Anna', 2, [{task_id: 22, name: 'Chat', points: 2, completed_at: '2026-10-20T09:00:00Z', labels: []}])}};
data = boardData(withDone, {due: 'today', members: [2, 3]}, now);
assert.deepEqual(data.done.map(d => `${d.name}:${d.member.name}`), ['Chat:Anna', 'Lit:Elena']);
assert.deepEqual(boardData(withDone, {due: 'today', members: [2, 3], labels: ['enfants']}, now).done, [], 'label filter applies to done tasks');
// A task done by each child shows once, with both faces.
const twice = {states: {...hass.states,
  'sensor.hopla_points_elena': recent(2, 'Elena', 5, [{task_id: 30, copy_group: 'lit', name: 'Lit', points: 8, completed_at: '2026-10-20T07:00:00Z', labels: []}]),
  'sensor.hopla_points_anna': recent(3, 'Anna', 2, [{task_id: 31, copy_group: 'lit', name: 'lit ', points: 3, completed_at: '2026-10-20T09:00:00Z', labels: []},
    {task_id: 22, name: 'Chat', points: 2, completed_at: '2026-10-20T08:00:00Z', labels: []}])}};
data = boardData(twice, {due: 'today', members: [2, 3]}, now);
assert.deepEqual(data.doneRows.map(r => `${r.name}:${r.items.map(i => i.member.name).join('+')}:${r.points}`), ['lit:Anna+Elena:8', 'Chat:Anna:2']);

// Podium: one step per member up to three, ties share a step.
const m = (id, points) => ({id, points});
assert.deepEqual(podium([m(1, 5)]).map(step => step.map(x => x.id)), [[1]]);
assert.deepEqual(podium([m(1, 5), m(2, 3)]).map(step => step.map(x => x.id)), [[1], [2]]);
assert.deepEqual(podium([m(1, 4), m(2, 4)]).map(step => step.map(x => x.id)), [[1, 2], []]);
assert.deepEqual(podium([m(1, 4), m(2, 4), m(3, 1)]).map(step => step.map(x => x.id)), [[1, 2], [3], []]);
assert.deepEqual(podium([m(1, 9), m(2, 7), m(3, 5), m(4, 1)]).map(step => step.map(x => x.id)), [[1], [2], [3]]);
// Points earned since the start rank the podium, not the balance left after rewards.
assert.deepEqual(podium([{id: 1, points: 2, earned: 90}, {id: 2, points: 30, earned: 40}]).map(step => step.map(x => x.id)), [[1], [2]]);

// Rewards: available, missing points, or out of quota until the reset.
const elena = {id: 2, points: 5};
assert.deepEqual(rewardState({points_cost: 3}, elena, now), {kind: 'available'});
assert.deepEqual(rewardState({points_cost: 9}, elena, now), {kind: 'points', missing: 4});
const daily = {points_cost: 3, quota_count: 1, quota_used: {'2': 1}, quota_resets_at: '2026-10-20T22:00:00Z'};
assert.equal(rewardState(daily, elena, now).kind, 'quota');
assert.equal(rewardState(daily, {id: 3, points: 3}, now).kind, 'available', 'quota is per member');
assert.equal(rewardState(daily, elena, new Date('2026-10-21T08:00:00')).kind, 'available', 'usage expires with the period');
// A task created once per child is one row: each photo completes that child's
// copy, a pending copy shows who did it, and a copy done today shows a check.
const E = {id: 2, name: 'Elena'}, A = {id: 3, name: 'Anna'};
const copy = (id, name, members, extra = {}) => ({id, name, points: 1, due: null, members, pending: false, completedBy: null, ...extra});
let rows = taskRows([copy(30, 'Faire son lit', [A], {copyGroup: 'lit'}), copy(31, 'Faire son lit', [E], {copyGroup: 'lit'})], [], [E, A]);
assert.equal(rows.length, 1);
assert.deepEqual(rows[0].slots.map(s => `${s.member.name}:${s.state}:${s.task.id}`), ['Elena:tap:31', 'Anna:tap:30']);
rows = taskRows([copy(30, 'Faire son lit', [A], {copyGroup: 'lit'})], [{task_id: 29, copy_group: 'lit', name: 'Faire son lit', member: E}, {task_id: 28, name: 'Chat', member: A}], [E, A]);
assert.deepEqual(rows[0].slots.map(s => `${s.member.name}:${s.state}`), ['Elena:done', 'Anna:tap']);
rows = taskRows([copy(30, 'Lit', [A], {copyGroup: 'g'}), copy(31, 'Lit', [E], {pending: true, completedBy: E, copyGroup: 'g'})], [], [E, A]);
assert.deepEqual(rows[0].slots.map(s => `${s.member.name}:${s.state}`), ['Elena:pending', 'Anna:tap']);
assert.equal(rows[0].pending, true);
rows = taskRows([copy(32, 'Dents', [E, A])], [{name: 'Dents', member: E}], [E, A]);
assert.deepEqual(rows[0].slots.map(s => s.state), ['tap', 'tap'], 'a member who can still do the task keeps a photo');
// Parent access: everyone without parents set, a parent's own account, or the tablet while parent mode is open.
const parentMode = (attributes, state = 'off') => ({state, attributes: {hopla_parent_mode: true, config_entry_id: 'entry', enabled: true,
  parent_users: ['nico-ha'], has_pin: true, unlocked_until: null, ...attributes}});
assert.equal(parentAccess({states: {}}).parent, true, 'no parent mode sensor keeps full access');
assert.equal(parentAccess({states: {'binary_sensor.mode_parent': parentMode({enabled: false})}}).guarded, false);
let access = parentAccess({user: {id: 'tablette'}, states: {'binary_sensor.mode_parent': parentMode({})}}, now);
assert.deepEqual([access.guarded, access.parent, access.entryId], [true, false, 'entry']);
assert.equal(parentAccess({user: {id: 'nico-ha'}, states: {'binary_sensor.mode_parent': parentMode({})}}, now).parent, true);
const open = parentMode({unlocked_until: '2026-10-20T12:01:30'}, 'on');
access = parentAccess({user: {id: 'tablette'}, states: {'binary_sensor.mode_parent': open}}, now);
assert.deepEqual([access.parent, access.unlocked], [true, true]);
assert.equal(parentAccess({user: {id: 'tablette'}, states: {'binary_sensor.mode_parent': open}}, new Date('2026-10-20T12:02:00')).parent, false,
  'an expired parent mode counts as closed even before the sensor updates');

// Reward requests come with the rewards sensor.
const withRequests = {states: {...hass.states, 'sensor.hopla_rewards': {state: '1', attributes: {rewards: [{id: 1, name: 'Lecture', points_cost: 3}],
  requests: [{redemption_id: 9, reward_id: 1, user_id: 2, reward_name: 'Lecture'}]}}}};
assert.deepEqual(boardData(withRequests, {}, now).requests.map(r => r.redemption_id), [9]);
assert.deepEqual(boardData(hass, {}, now).requests, []);
console.log('family card tests passed');

// Bonus and penalty presets come with their own sensor.
const withPresets = {...hass, states: {...hass.states, 'sensor.hopla_bonus': {state: '2', attributes: {
  points_presets: [{id: 1, name: 'Chambre rangée', points: 5}, {id: 2, name: 'Dispute', points: -3}], config_entry_id: 'abc'}}}};
const presetData = boardData(withPresets, {}, now);
assert.deepEqual(presetData.presets.map(p => p.points), [5, -3]);
assert.equal(presetData.presetsEntry, 'abc');
assert.equal(presetData.rewards.length, 1, 'the presets sensor is not taken for the rewards one');
assert.deepEqual(boardData(hass, {}, now).presets, []);

// Today's games: the surprise task, the bonus period and the streaks.
const withGames = {...hass, states: {...hass.states,
  'sensor.hopla_points_elena': {state: '5', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', streak: 4, streak_done_today: true}},
  'sensor.hopla_jeux_du_jour': {state: 'Dents', attributes: {hopla_games: true, surprise: {task_id: 12, task_ids: [12, 99], task_name: 'Dents', points: 5},
    bonus_period: {id: 1, name: 'Week-end double', multiplier: 2, ends_at: '2026-10-21T20:00:00Z'}}}}};
const games = boardData(withGames, {}, now);
assert.equal(games.period.multiplier, 2);
assert.equal(games.tasks.find(t => t.id === 12).surprise, 5);
assert.equal(games.tasks.find(t => t.id === 11).surprise, 0);
// Each child's copy of the surprise task (the server lists them) keeps the bonus.
const dents = Object.values(withGames.states).find(s => s.attributes.task_id === 12);
const withCopy = {...withGames, states: {...withGames.states, 'sensor.dents_anna': {...dents, attributes: {...dents.attributes, task_id: 99}}}};
assert.equal(boardData(withCopy, {}, now).tasks.find(t => t.id === 99).surprise, 5);
assert.equal(games.members.find(m => m.id === 2).streak, 4);
assert.equal(games.rewards.length, 1, 'the games sensor is not taken for another one');
assert.equal(boardData(hass, {}, now).period, null);

// Ranks, quests and challenges.
const quest = {id: 7, name: 'Mettre la table', target: 5, progress: 3, reward: 8, done: false};
const withProgress = {...hass, states: {...hass.states,
  'sensor.hopla_points_elena': {state: '5', attributes: {hopla_member_id: 2, display_name: 'Elena', role: 'member', total_points: 140,
    rank: 'Hop Hop', rank_level: 2, rank_points: 100, next_rank: 'Super Hop', next_rank_points: 300,
    quests: [quest]}},
  'sensor.hopla_jeux_du_jour': {state: 'unknown', attributes: {hopla_games: true,
    ranks: [{name: 'Lapineau', image: 'hopla-1', min_points: 0}, {name: 'Bizarre', image: '../evil', min_points: 100}],
    challenges: [
    {id: 1, name: 'Piscine', shared: true, members: [2, 3], progress: {2: 15, 3: 5}, total: 20, target: 200, done: false, winners: [], ends_at: '2026-10-25T00:00:00Z'},
    {id: 2, name: 'Fini', shared: false, members: [2], progress: {2: 3}, total: 3, target: 3, done: true, winners: [2], ends_at: '2026-10-19T00:00:00Z'},
    {id: 3, name: 'Nico seul', shared: false, members: [1], progress: {}, total: 0, target: 3, done: false, winners: [], ends_at: '2026-10-25T00:00:00Z'},
  ]}}}};
const progress = boardData(withProgress, {members: [2, 3]}, now);
const elenaProgress = progress.members.find(m => m.id === 2);
assert.deepEqual(elenaProgress.rank, {name: 'Hop Hop', image: null, level: 2, from: 100, perk: '', next: {name: 'Super Hop', image: null, points: 300, perk: ''},
  stars: 0, points: 140, starAt: 0});
assert.equal(elenaProgress.earned, 140);
// Every rank of the family, for the rank details.
assert.deepEqual(progress.ladder, [{name: 'Lapineau', image: 'hopla-1', points: 0, perk: ''}, {name: 'Bizarre', image: null, points: 100, perk: ''}]);
assert.deepEqual(boardData(hass, {}, now).ladder, []);
// A drawn badge is kept only when the integration ships it.
const withBadge = image => boardData({...withProgress, states: {...withProgress.states, 'sensor.hopla_points_elena': {
  ...withProgress.states['sensor.hopla_points_elena'], attributes: {...withProgress.states['sensor.hopla_points_elena'].attributes, rank_image: image}}}},
  {members: [2, 3]}, now).members.find(m => m.id === 2).rank.image;
assert.equal(withBadge('hopla-2'), 'hopla-2');
assert.equal(withBadge('../evil'), null);
assert.deepEqual(elenaProgress.quests, [quest]);
assert.equal(progress.members.find(m => m.id === 3).rank, null);
assert.deepEqual(progress.challenges.map(c => c.id), [1], 'ended challenges and other members’ ones are left out');

// Tasks done several times a day: each child's copy brings today's slots.
const slot = (index, name, opens, closes, state, extra = {}) => ({index, name, time: `${String(opens + 1).padStart(2, '0')}:00`,
  at: `2026-10-20T${String(opens + 1).padStart(2, '0')}:00:00+02:00`, opens_at: `2026-10-20T${String(opens).padStart(2, '0')}:00:00+02:00`,
  closes_at: `2026-10-20T${String(closes).padStart(2, '0')}:00:00+02:00`, state, ...extra});
assert.equal(liveSlot(slot(0, 'Matin', 6, 10, 'open'), now).state, 'missed', 'closed since the last refresh');
assert.equal(liveSlot(slot(1, 'Midi', 11, 18, 'upcoming'), now).state, 'open', 'opened since the last refresh');
assert.equal(liveSlot(slot(1, 'Midi', 11, 18, 'pending'), now).state, 'pending');
const slotted = (id, member, slots) => task(id, 'Dents', {copy_group: 'dents', assignee_ids: [member], points: 2, slots_today: slots,
  pending_approval: slots.some(s => s.state === 'pending')});
const withSlots = {states: {...hass.states,
  'sensor.dents': slotted(12, 2, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 2}), slot(1, 'Midi', 11, 18, 'pending', {completed_by: 2}), slot(2, 'Soir', 18, 23, 'upcoming')]),
  'sensor.dents_anna': slotted(17, 3, [slot(0, 'Matin', 6, 10, 'open'), slot(1, 'Midi', 11, 18, 'open'), slot(2, 'Soir', 18, 23, 'upcoming')]),
  'sensor.dents_hier': slotted(18, 2, [{...slot(0, 'Matin', 6, 10, 'done'), at: '2026-10-19T07:00:00+02:00'}])}};
data = boardData(withSlots, {due: 'all', members: [2, 3]}, now);
const dentsRow = data.rows.find(r => r.key === 'g:dents');
assert.equal(dentsRow.slotted, true);
assert.deepEqual(dentsRow.columns.map(c => c.name), ['Matin', 'Midi', 'Soir']);
assert.deepEqual(dentsRow.slots.map(e => `${e.member.name}:${e.slots.map(s => s.state).join(',')}`),
  ['Elena:done,pending,upcoming', 'Anna:missed,open,upcoming'], 'one ring per child, states as of now');
assert.equal(dentsRow.pending, true);
assert.deepEqual(data.tasks.find(t => t.id === 18).slots, [], "another day's slots wait for the next refresh");
assert.equal(data.tasks.find(t => t.id === 12).completedBy, null, 'slots carry their own completer');

// The last slot ticked moves the task to tomorrow: the child stays on today's
// board while it waits for a parent, or while the other child's copy is to do.
const tomorrow = '2026-10-21T07:00:00+02:00';
const dueOn = (state, date) => ({...state, attributes: {...state.attributes, next_due_date: date}});
const lastSlot = {states: {...hass.states,
  'sensor.dents': dueOn(slotted(12, 2, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 2}), slot(1, 'Soir', 11, 23, 'pending', {completed_by: 2})]), tomorrow),
  'sensor.dents_anna': dueOn(slotted(17, 3, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 3}), slot(1, 'Soir', 11, 23, 'open')]), '2026-10-20T12:00:00+02:00')}};
data = boardData(lastSlot, {due: 'today', members: [2, 3]}, now);
assert.deepEqual(data.rows.find(r => r.key === 'g:dents').slots.map(e => `${e.member.name}:${e.slots.map(s => s.state).join(',')}`),
  ['Elena:done,pending', 'Anna:done,open'], 'a child waiting on the last slot stays');
const lastDone = {states: {...lastSlot.states,
  'sensor.dents': dueOn(slotted(12, 2, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 2}), slot(1, 'Soir', 11, 23, 'done', {completed_by: 2})]), tomorrow)}};
assert.equal(boardData(lastDone, {due: 'today', members: [2, 3]}, now).rows.find(r => r.key === 'g:dents').slots.length, 2,
  'a child done for today stays while the other is not');
const allDone = {states: {...hass.states,
  'sensor.dents': dueOn(slotted(12, 2, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 2})]), tomorrow),
  'sensor.dents_anna': dueOn(slotted(17, 3, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 3})]), tomorrow)}};
assert.equal(boardData(allDone, {due: 'today', members: [2, 3]}, now).rows.some(r => r.key === 'g:dents'), false, 'done by all for today: gone');
assert.deepEqual(boardData(allDone, {due: 'all', members: [2, 3]}, now).rows.find(r => r.key === 'g:dents').slots
  .map(e => `${e.member.name}:${e.slots.map(s => s.state).join(',')}`), ['Elena:upcoming', 'Anna:upcoming'],
'done by all for today, shown with every task: the rings wait for tomorrow, not done');

// The first one to do it does it for all: one set of slots for both children,
// and a slot ticked by one is not the other's.
const firstSlots = [slot(0, 'Matin', 6, 10, 'missed'), slot(1, 'Soir', 11, 23, 'pending', {completed_by: 3})];
const first = {states: {...hass.states,
  'sensor.dents': dueOn({...slotted(12, 2, firstSlots), attributes: {...slotted(12, 2, firstSlots).attributes, assignee_ids: [2, 3], assign_strategy: 'together'}}, tomorrow)}};
data = boardData(first, {due: 'today', members: [2, 3]}, now);
assert.deepEqual(data.rows.find(r => r.key === 'g:dents').slots.map(e => `${e.member.name}:${e.slots.map(s => s.state).join(',')}`),
  ['Elena:missed,taken', 'Anna:missed,pending'], 'only the child who ticked the slot waits');
const firstDone = {states: {...hass.states,
  'sensor.dents': dueOn({...first.states['sensor.dents'], attributes: {...first.states['sensor.dents'].attributes,
    slots_today: [slot(0, 'Matin', 6, 10, 'missed'), slot(1, 'Soir', 11, 23, 'done', {completed_by: 3})]}}, tomorrow)}};
assert.equal(boardData(firstDone, {due: 'today', members: [2, 3]}, now).rows.some(r => r.key === 'g:dents'), true,
  'last slot done, the one before missed: stays until midnight, a parent can catch it up');
const onlyMissed = {states: {...hass.states,
  'sensor.dents': dueOn(slotted(12, 2, [slot(0, 'Matin', 6, 10, 'missed')]), tomorrow),
  'sensor.dents_anna': dueOn(slotted(17, 3, [slot(0, 'Matin', 6, 10, 'done', {completed_by: 3})]), tomorrow)}};
assert.equal(boardData(onlyMissed, {due: 'today', members: [2, 3]}, now).rows.some(r => r.key === 'g:dents'), true,
  'the only slot of the day missed: stays among today’s until midnight');
console.log('family card slot tests passed');

// A task started from outside waits, hidden, until it is given a date; a
// task without a date otherwise stays on today's board.
const waitingStates = {states: {...hass.states,
  'sensor.arroser': task(30, 'Arroser', {frequency_type: 'trigger'}),
  'sensor.arroser_date': task(31, 'Arroser daté', {frequency_type: 'trigger', next_due_date: '2026-10-20T09:00:00Z'})}};
const ids = boardData(waitingStates, {due: 'today', members: [2, 3]}, now).tasks.map(t => t.id);
assert.equal(ids.includes(30), false);
assert.equal(ids.includes(31), true);
assert.equal(ids.includes(12), true, 'undated task stays');
assert.equal(boardData(waitingStates, {due: 'all', members: [2, 3]}, now).tasks.some(t => t.id === 30), false);
console.log('family card waiting tasks passed');


// Only who has the task now shows; everyone, for a task for all together.
const headsStates = {states: {
  'sensor.hopla_points_elena': member(2, 'Elena', 5),
  'sensor.hopla_points_anna': member(3, 'Anna', 2),
  'sensor.turn': task(40, 'Vaisselle', {assigned_to_user_id: 3}),
  'sensor.together': task(41, 'Ranger', {assigned_to_user_id: null, assign_strategy: 'together'}),
}};
const heads = Object.fromEntries(boardData(headsStates, {due: 'all'}, now).tasks.map(t => [t.id, t.members.map(m => m.id)]));
assert.deepEqual(heads[40], [3]);
assert.deepEqual(heads[41], [2, 3]);
console.log('family card shows who has the task now');

const modeStates = {states: {...headsStates.states,
  'sensor.bed_elena': task(42, 'Faire son lit', {copy_group: 'lit', assigned_to_user_id: 2, assignee_ids: [2]}),
  'sensor.bed_anna': task(43, 'Faire son lit', {copy_group: 'lit', assigned_to_user_id: 3, assignee_ids: [3]}),
  'sensor.read': task(44, 'Lire', {assigned_to_user_id: 3, assignee_ids: [3]}),
}};
const modes = Object.fromEntries(boardData(modeStates, {due: 'all'}, now).rows.map(row => [row.name, row.mode]));
assert.deepEqual(modes, {Vaisselle: 'one', Ranger: 'first', 'Faire son lit': 'each', Lire: ''});
console.log('family card shows how a task shared by several people works');

// A child away (at the other parent's home): her tasks wait, her face stays, greyed.
const away = {...hass, states: {...hass.states,
  'sensor.hopla_points_elena': {...hass.states['sensor.hopla_points_elena'],
    attributes: {...hass.states['sensor.hopla_points_elena'].attributes, away: true}},
  'sensor.lit_elena': task(20, 'Lit', {assigned_to_user_id: 2, assignee_ids: [2]}),
}};
data = boardData(away, {due: 'all', members: [2, 3]}, now);
assert.equal(data.members.find(m => m.id === 2).away, true);
assert.equal(data.tasks.some(t => t.name === 'Lit'), false, 'her own task waits for her');
assert.deepEqual(data.tasks.find(t => t.name === 'Dents').members.map(m => m.name), ['Anna'], 'a shared task stays for her sister');
assert.equal(data.tasks.some(t => t.name === 'Chambre'), true, 'what waits for a parent stays');
console.log('family card hides the tasks of a child who is away');

// The points history: what each row did to the points earned, by day.
{
  const entry = (id, action, points, at) => ({id, action, points, created_at: at, user_id: 2});
  const rows = [entry(5, 'bonus', 15, '2026-10-20T09:10:00'), entry(4, 'redeem', 30, '2026-10-20T08:00:00'),
    entry(3, 'penalty', 3, '2026-10-19T17:45:00'), entry(2, 'undo', 5, '2026-10-19T12:50:00'), entry(1, 'task', 5, '2026-10-19T12:30:00')];
  assert.deepEqual(rows.map(earnedChange), [15, 0, -3, -5, 5], 'a reward spends the balance, not the points earned');
  assert.deepEqual(rows.map(historyKind), ['bonus', 'reward', 'bonus', 'task', 'task']);
  assert.deepEqual(historyDays(rows).map(d => [d.day.getDate(), d.entries.length, d.earned]), [[20, 2, 15], [19, 3, -3]]);
  assert.equal(historyKind({action: 'reset'}), 'reset');
  assert.equal(historyKind({action: 'game'}), 'game', 'a game or a mission goes under Jeux');
  assert.equal(earnedChange({action: 'game', points: 4}), 4, 'the hops of a game count as earned');

  const anna = {id: 3, points: 2, earned: 40};
  assert.deepEqual(adjustEffect(anna, 1, 15), {earnedFrom: 40, earnedTo: 55, pointsFrom: 2, pointsTo: 17});
  assert.deepEqual(adjustEffect(anna, -1, 5), {earnedFrom: 40, earnedTo: 38, pointsFrom: 2, pointsTo: 0}, 'a penalty stops at a zero balance');

  const tied = [{id: 2, earned: 210, points: 1}, {id: 3, earned: 210, points: 1}, {id: 4, earned: 50, points: 1}];
  assert.deepEqual(podiumPlace(tied, tied[1]).place, 1);
  assert.deepEqual(podiumPlace(tied, tied[1]).tied.map(m => m.id), [2]);
  assert.deepEqual(podiumPlace(tied, tied[2]), {place: 2, tied: []});

  const withLedger = {...hass, states: {...hass.states, 'sensor.hopla_bonus': {state: '0', attributes: {points_presets: [],
    recent: [{id: 9, user_id: 3, action: 'bonus', points: 5}, {id: 8, user_id: 1, action: 'task', points: 2}]}}}};
  const ledgerData = boardData(withLedger, {members: [2, 3]}, now);
  assert.equal(ledgerData.adjustable, true, 'bonuses work even without presets');
  assert.deepEqual(ledgerData.ledger.map(e => e.id), [9], 'only the members shown');
  assert.equal(boardData(hass, {}, now).adjustable, false);
  console.log('family card points history');
}

{
  // A speed bonus shows on its row until it ends, but not on a copy waiting for a parent.
  const chrono = (id, name, endsAt, extra = {}) => task(id, name, {next_due_date: '2026-10-20T11:50:00Z', assignee_ids: [2], ...extra,
    chrono: {points: 5, ends_at: endsAt, live_id: 4}});
  const withChrono = {...hass, states: {
    'sensor.hopla_points_elena': member(2, 'Elena', 5),
    'sensor.lit': chrono(20, 'Lit', '2026-10-20T12:10:00'),
    'sensor.bain': chrono(21, 'Bain', '2026-10-20T11:55:00'),
    'sensor.linge': chrono(22, 'Linge', '2026-10-20T12:30:00', {pending_approval: true}),
  }};
  const rows = boardData(withChrono, {due: 'all', members: [2]}, now).rows;
  const of = name => rowChrono(rows.find(r => r.name === name), now);
  assert.deepEqual(of('Lit'), {points: 5, endsAt: new Date('2026-10-20T12:10:00'), live: 4});
  assert.equal(of('Bain'), null, 'over');
  assert.equal(of('Linge'), null, 'done, waiting for a parent');
  console.log('family card speed bonus');
}

{
  // A deadline shows on its row: when it is until the task is due, then the time left.
  const late = (id, name, due, deadline, extra = {}) => task(id, name, {next_due_date: due, deadline, assignee_ids: [2], ...extra});
  const withDeadline = {...hass, states: {
    'sensor.hopla_points_elena': member(2, 'Elena', 5),
    'sensor.chambre': late(30, 'Chambre', '2026-10-20T10:00:00Z', '2026-10-20T13:06:00Z'),
    'sensor.table': late(31, 'Table', '2026-10-20T17:00:00Z', '2026-10-20T19:00:00Z'),
    'sensor.livre': late(32, 'Livre', '2026-10-20T08:00:00Z', '2026-10-20T09:00:00Z'),
    'sensor.vaisselle': late(33, 'Vaisselle', '2026-10-20T10:00:00Z', '2026-10-20T13:00:00Z', {pending_approval: true}),
  }};
  const at = new Date('2026-10-20T12:00:00Z');
  const rows = boardData(withDeadline, {due: 'all', members: [2]}, at).rows;
  const of = name => rowDeadline(rows.find(r => r.name === name), at);
  assert.deepEqual(of('Chambre'), {at: new Date('2026-10-20T13:06:00Z'), due: new Date('2026-10-20T10:00:00Z')});
  assert.equal(of('Livre'), null, 'over');
  assert.equal(of('Vaisselle'), null, 'done, waiting for a parent');
  const t = translator('en');
  const chambre = deadlineLabel(of('Chambre').at, of('Chambre').due, at, t, 'fr');
  assert.deepEqual({late: chambre.late, text: chambre.text}, {late: true, text: '1 h 06 left'});
  const table = deadlineLabel(of('Table').at, of('Table').due, at, t, 'fr');
  assert.deepEqual({late: table.late, text: table.text}, {late: false, text: 'Before 21:00'});
  const days = deadlineLabel(new Date('2026-10-23T14:00:00Z'), new Date('2026-10-20T10:00:00Z'), at, t, 'fr');
  assert.equal(days.text, '3 d 2 h left');
  console.log('family card deadline');
}

// La tâche surprise garde sa marque une fois faite (rangée dans « Déjà fait »).
{
  const {isSurpriseTask} = await import('../custom_components/hopla/frontend/hopla-family-card.js');
  const surprise = {task_id: 7, task_ids: [7, 8], task_name: "S'habiller seule le matin", points: 3};
  assert.ok(isSurpriseTask(surprise, {id: 8, name: 'autre'}));
  assert.ok(!isSurpriseTask(surprise, {name: "S'habiller seule le matin"}), 'the name alone is not enough');
  assert.ok(!isSurpriseTask(surprise, {id: 9, name: 'Faire son lit'}));
  assert.ok(!isSurpriseTask(null, {name: 'x'}));
}

// Two tasks of the same name that are not copies stay two rows.
assert.equal(taskRows([copy(40, 'Ranger', [A]), copy(41, 'Ranger', [E])], [], [E, A]).length, 2);
console.log('Copies are told apart by their group, not by their name');

// Une tâche « Premier arrivé » (une seule copie pour tous) est une étape du parcours de chaque personne concernée.
{
  const pa = {states: {...hass.states,
    'sensor.table_pa': task(40, 'Mettre la table', {assign_strategy: 'together', assignee_ids: [1, 2, 3], next_due_date: '2026-10-20T10:00:00Z'}),
    'sensor.hopla_games': {state: '', attributes: {hopla_games: true, routines: [{id: 5, name: 'Soir', window: 'open', task_ids: [40],
      members: [1, 2, 3].map(id => ({user_id: id, current: 40, available: [40], total: 1, step: 1, done: 0, steps: [{chore_id: 40}]}))}]}}}};
  const block = boardData(pa, {due: 'all', members: [1, 2, 3]}, now).routineBlocks[0];
  for (const id of [1, 2, 3]) assert.deepEqual(block.stepsFor(id).map(t => t.name), ['Mettre la table'], `étape visible pour ${id}`);
}

// `task_members` : seulement les tâches de ces personnes, sans toucher aux boutons photo.
{
  const base = Object.fromEntries(Object.entries(hass.states).filter(([id]) => id.startsWith('sensor.hopla_points_')));
  const own = (id, name, extra) => task(id, name, {labels: [], ...extra});
  const states = {...base,
    'sensor.t1': own(1, 'Parent', {assignee_ids: [1], assigned_to_user_id: 1}),
    'sensor.t2': own(2, 'Elena', {assignee_ids: [2], assigned_to_user_id: 2}),
    'sensor.t3': own(3, 'Copie', {assignee_ids: [1], assigned_to_user_id: 1, copy_group: 'c'}),
    'sensor.t4': own(4, 'Copie', {assignee_ids: [3], assigned_to_user_id: 3, copy_group: 'c'}),
    'sensor.t5': own(5, 'Premier', {assign_strategy: 'together', assignee_ids: [1, 2]}),
    'sensor.t6': own(6, 'Tour du parent', {assign_strategy: 'round_robin', assignee_ids: [1, 2], assigned_to_user_id: 1}),
    'sensor.t7': own(7, "Tour d'Elena", {assign_strategy: 'round_robin', assignee_ids: [1, 2], assigned_to_user_id: 2}),
    'sensor.t8': own(8, 'Tous', {assignee_ids: []}),
    'sensor.t9': own(9, 'Parent attend', {assignee_ids: [1], assigned_to_user_id: 1, pending_approval: true})};
  const config = {due: 'today', members: [2, 3, 1], task_members: [2, 3]};
  const ids = (s, c = config) => boardData({states: s}, c, now).tasks.map(t => t.id).sort((a, b) => a - b);
  const board = boardData({states}, config, now);
  assert.deepEqual(ids(states), [2, 4, 5, 7, 8]);
  assert.deepEqual(board.members.map(m => m.id), [2, 3, 1], 'the photo buttons do not change');
  assert.deepEqual(board.tasks.find(t => t.id === 5).members.map(m => m.id), [2, 1], 'the parent can still do a shared task');
  assert.deepEqual(ids(states, {...config, task_members: []}), [1, 2, 3, 4, 5, 6, 7, 8, 9], 'no one chosen: no filter');
  assert.deepEqual(ids(states, {...config, task_members: ['2']}), [2, 5, 7, 8], 'ids typed as text');

  // Both filters add up, and only the tasks the labels hide are named.
  const labelled = {...states, 'sensor.t2': own(2, 'Elena', {assignee_ids: [2], labels: ['enfants']})};
  const both = boardData({states: labelled}, {...config, labels: ['enfants']}, now);
  assert.deepEqual(both.tasks.map(t => t.id), [2]);
  assert.equal(both.hiddenByLabels.includes('Parent'), false);
  assert.ok(both.hiddenByLabels.includes('Premier'));

  // Someone away does not count, except for a task that waits for a parent.
  const gone = member(2, 'Elena', 5);
  gone.attributes.away = true;
  const away = {...states, 'sensor.hopla_points_elena': gone, 'sensor.t10': own(10, 'Faite avant', {assignee_ids: [2], pending_approval: true})};
  assert.deepEqual(ids(away), [4, 8, 10]);
  assert.deepEqual(ids({...away, 'sensor.t5': own(5, 'Premier', {assign_strategy: 'together', assignee_ids: [1, 2, 3]})}), [4, 5, 8, 10]);

  // The surprise task always passes.
  const gamesOf = extra => ({state: '', attributes: {hopla_games: true, ...extra}});
  assert.ok(ids({...states, 'sensor.g': gamesOf({surprise: {task_id: 1, task_ids: [1], points: 3}})}).includes(1));

  // Done: by them, or a task they shared with who did it.
  const at = '2026-10-20T07:00:00Z';
  const doneStates = {...states,
    'sensor.hopla_points_nico': recent(1, 'Nico', 0, [{task_id: 50, name: 'Impôts', assignees: [1], completed_at: at},
      {task_id: 51, name: 'Table', assignees: [1, 2], completed_at: at}, {task_id: 52, name: 'Libre', assignees: [], completed_at: at},
      {task_id: 53, name: 'Ancienne', completed_at: at}]),
    'sensor.hopla_points_elena': recent(2, 'Elena', 5, [{task_id: 54, name: 'Aide', assignees: [1], completed_at: at}])};
  assert.deepEqual(boardData({states: doneStates}, config, now).done.map(d => d.name).sort(), ['Aide', 'Libre', 'Table']);
  assert.equal(boardData({states: doneStates}, {...config, task_members: undefined}, now).done.length, 5);

  // Routines: the run of the people chosen; a task they share stays in their
  // routine even when it is a step of a parent's one too.
  const run = id => ({user_id: id, current: 5, available: [5], total: 1, step: 1, done: 0, steps: [{chore_id: 5}]});
  const routines = [{id: 1, name: 'Parents', window: 'open', task_ids: [5], members: [run(1)]},
    {id: 2, name: 'Soir', window: 'open', task_ids: [5], members: [run(1), run(2)]}];
  const blocks = boardData({states: {...states, 'sensor.g': gamesOf({routines})}}, config, now).routineBlocks;
  assert.deepEqual(blocks.map(b => b.routine.name), ['Soir']);
  assert.deepEqual(blocks[0].children.map(c => c.member.id), [2]);
  assert.deepEqual(blocks[0].steps.map(t => t.id), [5]);

  // Projects: their tasks only; a project without any is left out.
  const entry = (id, assignees) => ({chore_id: id, name: `T${id}`, assignee_ids: assignees});
  const projects = [{id: 1, name: 'Travaux', tasks: [entry(1, [1]), entry(6, [1, 2])]},
    {id: 2, name: 'Fête', done: 1, total: 4, tasks: [entry(1, [1]), entry(5, [1, 2]), entry(60, [3]), entry(61, [1])]}];
  const shownProjects = boardData({states: {...states, 'sensor.g': gamesOf({projects})}}, config, now).projectBlocks;
  assert.deepEqual(shownProjects.map(b => b.project.name), ['Fête']);
  assert.deepEqual(shownProjects[0].open.map(t => t.chore_id), [5, 60]);
  assert.equal(shownProjects[0].project.total, 4, 'the progress is the whole project');
  console.log('family card filter by person');
}
