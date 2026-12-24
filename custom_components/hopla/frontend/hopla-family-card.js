// A family chore board: a podium of members' points, today's tasks with a
// photo button per member to mark who did it, what is already done, and the
// rewards each member can take.
// HA starts extra modules alongside its app bundle, which replaces both the
// custom-element registry and HTMLElement with its scoped-registry polyfill.
// Wait before defining classes so they use the final registry and base class.
await customElements.whenDefined('home-assistant');

const {translator, browserLanguage, reloadIfOutdated, deviceZone, setFamilyZone, familyZoneOf, setFamilyCurrency, familyCurrencyOf, wallClock, fromWallClock, deadlineLabel} = await import(new URL(`./hopla-i18n.js${new URL(import.meta.url).search}`, import.meta.url));
const KEYS = {allDone: 'all_done', noTasks: 'no_tasks', noMembers: 'no_members'};

const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function labelNames(value) {
  const labels = Array.isArray(value) ? value : typeof value === 'string' ? value.split(',') : [];
  return labels.map(label => typeof label === 'string' ? label : label?.name)
    .filter(name => typeof name === 'string' && name.trim()).map(name => name.trim().toLowerCase());
}

function isHopla(hass, id) {
  const platform = hass.entities?.[id]?.platform;
  return platform === undefined || platform === 'hopla';
}

// Days are the family's: on a device in another zone, its own midnight is not theirs.
const sameDay = (x, y) => {
  const a = wallClock(x), b = wallClock(y);
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
};

// Only the drawn badges the integration ships, from hopla-1 to hopla-7.
const rankImage = image => /^hopla-[1-7]$/.test(image || '') ? image : null;
// The icons of the Hopla catalogue the integration ships, by id.
const iconUrl = id => /^[a-z0-9_]+$/.test(id || '') ? new URL(`./icons/${id}.svg${new URL(import.meta.url).search}`, import.meta.url) : null;
const badgeUrl = image => new URL(`./ranks/${image}.svg${new URL(import.meta.url).search}`, import.meta.url);

// The podium ranks the points earned since the start: spending on a reward
// does not make a child drop. The balance left to spend is the fallback.
const podiumScore = member => member.earned ?? member.points;

// Members on the podium: one step per member up to three, ties share a step
// and leave the lower steps empty.
export function podium(members) {
  const scores = [...new Set(members.map(podiumScore))].sort((a, b) => b - a);
  return [0, 1, 2].slice(0, Math.min(3, members.length))
    .map(rank => scores[rank] === undefined ? [] : members.filter(m => podiumScore(m) === scores[rank]));
}

// What the copies of a task share (one per child): their group, else the task itself.
export const copyKey = (group, id) => (group ? `g:${group}` : `c:${id}`);
const taskKey = task => copyKey(task.copyGroup, task.id);
const doneKey = item => item.key ?? copyKey(item.copy_group, item.task_id);

// A task done several times a day has slots. Between two refreshes, the state
// that only depends on the time moves on: upcoming, open now, then missed once
// closed. Done and waiting slots keep theirs.
export function liveSlot(slot, now = new Date()) {
  if (!['upcoming', 'open', 'missed'].includes(slot.state)) return slot;
  const state = now < new Date(slot.opens_at) ? 'upcoming' : now < new Date(slot.closes_at) ? 'open' : 'missed';
  return {...slot, state};
}

// Today's slots of a task, as of now; another day's (a board left open
// overnight) wait for the next refresh.
export function todaySlots(slots, now = new Date()) {
  return (Array.isArray(slots) ? slots : []).filter(slot => slot.at && sameDay(new Date(slot.at), now)).map(slot => liveSlot(slot, now));
}

const slotNow = (slot, now = new Date()) => new Date(slot.opens_at) <= now && now < new Date(slot.closes_at);

// A task where the first one to do it does it for all has one set of slots for
// every child: a slot another child ticked is theirs, not this child's.
export function memberSlots(task, member) {
  if (!task.together) return task.slots;
  return task.slots.map(slot => ['done', 'pending'].includes(slot.state) && slot.completed_by != null && slot.completed_by !== member.id
    ? {...slot, state: 'taken'} : slot);
}

// One row per group of copies, so a task created once per child reads as one task:
// each child's photo completes their own copy, and a child who already did it
// today gets a check instead.
export function taskRows(tasks, done, members) {
  const rows = [];
  for (const task of tasks) {
    let row = rows.find(r => r.key === taskKey(task));
    if (!row) rows.push(row = {key: taskKey(task), name: task.name, points: task.points, due: task.due, tasks: [], slots: []});
    row.tasks.push(task);
    if (task.due && (!row.due || task.due < row.due)) row.due = task.due;
    if (task.slots?.length) {
      // Several times a day: each child's copy shows its slots on a ring.
      row.slotted = true;
      row.columns ??= task.slots;
      for (const member of task.members) {
        if (!row.slots.some(slot => slot.member.id === member.id)) row.slots.push({member, task, state: 'slots', slots: memberSlots(task, member)});
      }
      continue;
    }
    if (task.pending) {
      if (task.completedBy) row.slots.push({member: task.completedBy, task, state: 'pending'});
      else row.unknownPending = task;
    } else {
      for (const member of task.members) {
        if (!row.slots.some(slot => slot.member.id === member.id)) row.slots.push({member, task, state: 'tap'});
      }
    }
  }
  for (const row of rows) {
    for (const item of done) {
      if (row.slotted) break;
      if (doneKey(item) === row.key && !row.slots.some(slot => slot.member.id === item.member.id)) {
        row.slots.push({member: item.member, state: 'done'});
      }
    }
    const order = member => { const i = members.findIndex(m => m.id === member.id); return i < 0 ? Infinity : i; };
    row.slots.sort((a, b) => order(a.member) - order(b.member));
    row.pending = row.tasks.some(task => task.pending);
  }
  return rows.sort((a, b) => (a.due ?? Infinity) - (b.due ?? Infinity) || a.name.localeCompare(b.name));
}

// Tasks done today, one row per group of copies like the tasks to do: a task done by
// each child shows once, with every child who did it.
export function doneRows(done) {
  const rows = [];
  for (const item of done) {
    let row = rows.find(r => r.key === doneKey(item));
    if (!row) rows.push(row = {key: doneKey(item), name: String(item.name).trim(), points: item.points, items: []});
    if (!row.items.some(other => other.member.id === item.member.id)) row.items.push(item);
    row.points = Math.max(Number(row.points) || 0, Number(item.points) || 0);
  }
  return rows;
}

// Whether a task is today's surprise: its own id, or any child's copy of it
// (the server lists them in task_ids). Used for the tasks done too, which keep
// their bonus mark.
export function isSurpriseTask(surprise, task) {
  return Boolean(surprise) && (surprise.task_id === task.id || (surprise.task_ids || []).includes(task.id));
}

// How a task shared by several people works: a copy each (same group, one per
// child), the first one to do it does it for all, or one person at a time.
export function taskMode(tasks, key) {
  const same = tasks.filter(task => taskKey(task) === key);
  if (same.length > 1) return 'each';
  if (same[0]?.together) return 'first';
  return same[0]?.assignees.length > 1 ? 'one' : '';
}

// A points history row: which filter it falls under, and how it moved the
// points earned (the podium and the rank). Spending on a reward only moves
// the balance left to spend.
const HISTORY_KIND = {task: 'task', missed: 'task', undo: 'task', game: 'game', bonus: 'bonus', penalty: 'bonus', redeem: 'reward', reset: 'reset'};
export const historyKind = entry => HISTORY_KIND[entry.action] || 'reset';
export function earnedChange(entry) {
  const points = Math.abs(Number(entry.points) || 0);
  return {task: points, game: points, bonus: points, undo: -points, penalty: -points}[entry.action] || 0;
}

// History rows grouped by day, newest first, with what each day earned.
export function historyDays(entries) {
  const days = [];
  for (const entry of entries) {
    const at = new Date(entry.created_at);
    let day = days.find(d => sameDay(d.day, at));
    if (!day) days.push(day = {day: at, entries: [], earned: 0});
    day.entries.push(entry);
    day.earned += earnedChange(entry);
  }
  return days;
}

// What a bonus or a penalty would do: a penalty never takes the balance below
// zero, so it takes at most the balance from the points earned too.
export function adjustEffect(member, sign, amount) {
  const applied = sign < 0 ? Math.min(amount, member.points) : amount;
  return {earnedFrom: podiumScore(member), earnedTo: podiumScore(member) + sign * applied,
    pointsFrom: member.points, pointsTo: member.points + sign * applied};
}

// A member's place on the podium (1 to 3, or null) and who shares it.
export function podiumPlace(members, member) {
  const steps = podium(members);
  const index = steps.findIndex(group => group.some(m => m.id === member.id));
  return index < 0 ? {place: null, tied: []} : {place: index + 1, tied: steps[index].filter(m => m.id !== member.id)};
}

// What a member sees on a reward: available, missing points, or out of quota until a date.
export function rewardState(reward, member, now = new Date()) {
  const resetsAt = reward.quota_resets_at ? new Date(reward.quota_resets_at) : null;
  const used = resetsAt && resetsAt > now ? Number(reward.quota_used?.[member.id] ?? reward.quota_used?.[String(member.id)] ?? 0) : 0;
  if (reward.quota_count > 0 && used >= reward.quota_count) return {kind: 'quota', resetsAt};
  const missing = reward.points_cost - member.points;
  if (missing > 0) return {kind: 'points', missing};
  return {kind: 'available'};
}

// The speed bonus still to win on a row: extra points until it ends, on one
// of its copies not yet done or waiting for a parent.
export function rowChrono(row, now = new Date()) {
  return row.tasks.filter(task => !task.pending).map(task => task.chrono).find(chrono => chrono && chrono.endsAt > now) || null;
}

// The deadline still ahead on a row: of its first copy not yet done or
// waiting for a parent, with that copy's due date.
export function rowDeadline(row, now = new Date()) {
  const task = row.tasks.find(task => !task.pending && task.deadline && task.deadline > now);
  return task ? {at: task.deadline, due: task.due} : null;
}

// A routine chains tasks in order; each child sees the step to do now. The
// routine and the child's progress when a task is that step for one of its
// children, else null.
export function routineStep(routines, task) {
  const holders = holdersOf(task);
  // A task can be a step of several routines: the one it is the step to do now of.
  for (const routine of (routines || []).filter(r => (r.task_ids || []).includes(task.id))) {
    const progress = (routine.members || []).find(p => (p.current === task.id || (p.available || []).includes(task.id))
      && holders.includes(p.user_id));
    if (progress) return {routine, progress};
  }
  return null;
}

// Who has a task now: its assignee, or all of them for a task for everyone.
const holdersOf = task => (!task.together && task.assignedTo != null ? [task.assignedTo] : task.assignees || []);

// A routine is under way for a child while a step is there to do now, or a
// step missed is still there for a parent to catch up, until midnight. A
// routine whose required steps are done (finished) stays while optional
// steps are still there to do.
const underWay = p => (p.current != null || (p.available || []).length > 0 || (p.missed || []).length > 0);
// A routine with hours shows, in the hour before it opens, as coming.
const coming = (routine, p) => routine.window === 'upcoming' && p.total > 0;

// The step of a child's run for one of their tasks: the moment of the task it
// is about, and whether it was missed.
export const routineItem = (progress, taskId) => (progress?.steps || []).find(step => step.chore_id === taskId) || null;

// The moment of a task a step is about today, and how it stands: 'late' once
// its time is past, 'missed' once it closed, 'neutral' before. A step that is
// the whole task stands for the moment open now. Null without moments.
export function stepMoment(item, slots, now = new Date()) {
  if (!slots?.length) return null;
  const slot = item?.slot_id ? slots.find(entry => entry.slot_id === item.slot_id)
    : slots.find(entry => entry.state === 'open') || slots.find(entry => entry.state === 'upcoming');
  if (!slot) return null;
  const tone = item?.missed || slot.state === 'missed' ? 'missed'
    : slot.state === 'open' && slot.at && new Date(slot.at) <= now ? 'late' : 'neutral';
  return {slot, tone};
}

// The routine read step by step, in order, each step with the face of every
// child it is for. A face is 'done', 'taken' (a « first come » task another
// did), 'missed', 'open' (to do now), or 'later'. A step set aside for a child
// without anyone having done it has no face. Null when the server sent no
// detail of the steps (an older Hopla): the block then reads child by child.
export function routineStepRows(block) {
  if (!block.children.some(({progress}) => (progress.steps || []).length)) return null;
  const rows = new Map();
  for (const {member, progress} of block.children) {
    const open = new Set(block.stepsFor(member.id).map(task => task.id));
    for (const step of progress.steps || []) {
      let state = null;
      if (step.status === 'not_applicable') state = step.done_by ? 'taken' : null;
      else if (step.status === 'completed' || step.status === 'skipped') state = 'done';
      else if (step.missed) state = 'missed';
      else state = open.has(step.chore_id) ? 'open' : 'later';
      if (!state) continue;
      const key = step.step_id ?? step.position;
      const row = rows.get(key) || {key, position: step.position, name: step.name, faces: []};
      row.faces.push({member, step, state, doneBy: step.done_by || null});
      rows.set(key, row);
    }
  }
  return [...rows.values()].sort((a, b) => a.position - b.position).map(row => ({...row,
    doneBy: row.faces.find(face => face.doneBy)?.doneBy ?? null,
    // Une tâche « Premier arrivé » garde sa ligne : elle dit qui l'a faite.
    folded: !row.faces.some(face => face.doneBy) && row.faces.every(face => ['done', 'taken'].includes(face.state))}));
}

// The rabbit of a child on their routine (the web's trail): their steps, in
// order, each 'done', 'missed' or 'todo'. The rabbit stands after the steps done
// one after another; a step left aside makes it wait there, with no mistake. It
// reaches the door when all are done.
export function routineScene(progress) {
  const steps = (progress?.steps || []).filter(step => step.status !== 'not_applicable')
    .sort((a, b) => a.position - b.position)
    .map(step => ({name: step.name, state: ['completed', 'skipped'].includes(step.status) ? 'done' : step.missed ? 'missed' : 'todo'}));
  const at = steps.findIndex(step => step.state !== 'done');
  return {steps, at: at === -1 ? steps.length : at, arrived: steps.length > 0 && at === -1, waitingFor: at === -1 ? '' : steps[at].name};
}

// The plants of the rabbit's garden: a seed, or the grown plant of its kind.
const STEM = '#2E7D32';
const PLANTS = {
  seed: `<path d="M18 33V24" stroke="#5CB85C" stroke-width="3" stroke-linecap="round"/><path d="M18 25c-6 0-9-4-9-8 6 0 9 3 9 8zm0 0c6 0 9-4 9-8-6 0-9 3-9 8z" fill="#6FCF62" stroke="#3E9B3E" stroke-width="1.2" stroke-linejoin="round"/>`,
  carrot: `<path d="M18 33l-6-14h12z" fill="#e07a2e"/><path d="M18 19c-5-1-6-6-5-9 3 1 5 4 5 9zm0 0c5-1 6-6 5-9-3 1-5 4-5 9z" fill="${STEM}"/>`,
  sunflower: `<path d="M18 33V18" stroke="${STEM}" stroke-width="3" stroke-linecap="round"/>${[0, 60, 120, 180, 240, 300].map(angle => `<ellipse cx="18" cy="9" rx="3" ry="6" fill="#F5B400" transform="rotate(${angle} 18 15)"/>`).join('')}<circle cx="18" cy="15" r="4" fill="#6B3E1D"/>`,
  tulip: `<path d="M18 33V18" stroke="${STEM}" stroke-width="3" stroke-linecap="round"/><path d="M10 8c0 8 4 12 8 12s8-4 8-12l-4 3-4-5-4 5z" fill="#E5547A"/>`,
  tree: `<rect x="15.5" y="20" width="5" height="14" rx="2" fill="#8A5A3B"/><circle cx="18" cy="13" r="10" fill="${STEM}"/><circle cx="14" cy="11" r="2" fill="#e07a2e"/><circle cx="22" cy="15" r="2" fill="#e07a2e"/>`,
};
const GARDEN_RABBIT = '<svg class="garden-rabbit" viewBox="-3 -3 66 66" aria-hidden="true"><circle cx="47" cy="46" r="5" fill="#fff" stroke="#bfb0e0" stroke-width="2"/><ellipse cx="30" cy="45" rx="17" ry="12" fill="#fff" stroke="#bfb0e0" stroke-width="2"/><ellipse cx="22" cy="13" rx="5.5" ry="13" fill="#fff" stroke="#bfb0e0" stroke-width="2"/><ellipse cx="22" cy="14" rx="2.4" ry="9" fill="#f6b8cb"/><ellipse cx="38" cy="13" rx="5.5" ry="13" fill="#fff" stroke="#bfb0e0" stroke-width="2"/><ellipse cx="38" cy="14" rx="2.4" ry="9" fill="#f6b8cb"/><circle cx="30" cy="31" r="12" fill="#fff" stroke="#bfb0e0" stroke-width="2"/><circle cx="25.500" cy="30" r="2" fill="#2b2340"/><circle cx="34.500" cy="30" r="2" fill="#2b2340"/><circle cx="24" cy="35" r="2.600" fill="#f9d3df"/><circle cx="36" cy="35" r="2.600" fill="#f9d3df"/><ellipse cx="30" cy="34" rx="2.200" ry="1.500" fill="#e58aa3"/></svg>';
export const gardenPlant = plant => `<svg width="36" height="40" viewBox="0 0 36 40" aria-hidden="true"><ellipse cx="18" cy="36" rx="14" ry="4.5" fill="#7a4a2b"/><ellipse cx="18" cy="35.2" rx="12" ry="3" fill="#9a6a45"/>${plant.grown ? (PLANTS[plant.kind] || PLANTS.carrot) : PLANTS.seed}</svg>`;

const RABBIT = '<svg class="rb-rabbit" width="26" height="28" viewBox="0 0 26 28" aria-hidden="true"><ellipse cx="8" cy="7" rx="3" ry="7" fill="#fff" stroke="#2b2118"/><ellipse cx="18" cy="7" rx="3" ry="7" fill="#fff" stroke="#2b2118"/><circle cx="13" cy="18" r="8" fill="#fff" stroke="#2b2118"/><circle cx="10" cy="17" r="1.3" fill="#2b2118"/><circle cx="16" cy="17" r="1.3" fill="#2b2118"/><ellipse cx="13" cy="21" rx="1.6" ry="1.1" fill="#e07a2e"/></svg>';

// The projects under way that have a task for the children shown, each with
// its tasks to do now: not done and no longer waiting for another.
export function projectBlocks(projects, members) {
  const ids = new Set((members || []).map(m => m.id));
  return (projects || []).map(project => ({project,
    open: (project.tasks || []).filter(task => !task.done && !task.locked)
      .map(task => ({...task, members: (members || []).filter(m => (task.assignee_ids || []).includes(m.id))}))}))
    .filter(({project}) => (project.tasks || []).some(task => !task.done
      && (!(task.assignee_ids || []).length || task.assignee_ids.some(id => ids.has(id)))));
}

// The routines under way for the children shown, each with where every child
// stands and what comes next, as the web shows them above the list. A child
// who already finished stays while the others go on.
export function activeRoutines(routines, members, tasks) {
  const nameOf = id => tasks.find(task => task.id === id)?.name;
  const keyOf = id => { const task = tasks.find(other => other.id === id); return task ? taskKey(task) : null; };
  const nextOf = (routine, p) => {
    if (p.next) return p.next;
    if (p.ends_at) return '';
    const ids = routine.chore_ids || [];
    const index = ids.findIndex(id => keyOf(id) === keyOf(p.current));
    return index < 0 ? '' : nameOf(ids[index + 1]) || '';
  };
  return (routines || []).map(routine => ({routine,
    children: (routine.members || []).map(p => ({member: members.find(m => m.id === p.user_id && !m.away), progress: p}))
      .filter(child => child.member)
      .map(child => ({...child, next: routine.window === 'upcoming' ? nameOf((routine.chore_ids || [])[0]) || '' : nextOf(routine, child.progress)})),
    window: routine.window || '',
    opensAt: routine.opens_at ? new Date(routine.opens_at) : null,
    endsAt: routine.closes_at ? new Date(routine.closes_at) : (routine.members || []).map(p => p.ends_at).filter(Boolean).map(at => new Date(at))
      .reduce((last, at) => (!last || at > last ? at : last), null)}))
    .filter(block => block.children.some(child => underWay(child.progress) || coming(block.routine, child.progress)));
}

// A routine with nothing left for a child to tick: each child is finished, or
// has only steps waiting for a parent's approval, or missed ones to catch up.
// It then shows as one line, green (all done), orange (steps to approve) or
// red (steps missed); null while a child still has something to do or wait
// for. `children` is [{finished, missed, states}], `states` the face of each
// open step ('pending' when it waits for approval).
// A project with nothing left to tick: every open task waits for a parent's
// approval (null while one is still to do, or while the project waits on a
// task that is not open yet).
export function settledProject(states) {
  if (!states?.length || states.some(state => state !== 'pending')) return null;
  return {tone: 'orange', pending: states.length};
}

export function settledRoutine(children) {
  if (!children?.length) return null;
  let pending = 0;
  let missed = 0;
  for (const child of children) {
    const states = child.states || [];
    const waiting = !child.finished && !states.length && !child.missed;
    if (waiting || states.some(state => state !== 'pending')) return null;
    pending += states.length;
    missed += child.missed || 0;
  }
  return {tone: missed ? 'red' : pending ? 'orange' : 'green', pending, missed};
}

// A step of a routine due today that is nobody's step to do now waits,
// hidden, for the steps before it. The server decides it once for every copy
// of a task (its `today`): the card only reads it.
export function waitsInRoutine(task) {
  return task.today === 'held';
}

// Who may approve and spend points here. Without parents chosen in the
// integration options, everyone may; otherwise a parent's own account may,
// and anyone else only while parent mode is open.
export function parentAccess(hass, now = new Date()) {
  const entry = Object.entries(hass.states).find(([id, state]) => id.startsWith('binary_sensor.')
    && isHopla(hass, id) && state.attributes.hopla_parent_mode);
  if (!entry || !entry[1].attributes.enabled) return {guarded: false, parent: true};
  const [entity, state] = entry;
  const a = state.attributes;
  const until = a.unlocked_until ? new Date(a.unlocked_until) : null;
  const unlocked = state.state === 'on' && until !== null && until > now;
  const account = (a.parent_users || []).includes(hass.user?.id);
  return {guarded: true, entity, entryId: a.config_entry_id, hasPin: a.has_pin === true,
    account, unlocked, until: unlocked ? until : null, parent: account || unlocked};
}

// Members come from the points sensors, tasks from the task sensors.
export function boardData(hass, config, now = new Date()) {
  const members = [];
  const tasks = [];
  const completers = new Map();
  let rewards = null;
  let requests = [];
  let presets = [];
  let presetsEntry = null;
  let ledger = [];
  let adjustable = false;
  let surprise = null;
  let tribe = null;
  let garden = null;
  let pendingWordChallenges = 0;
  let household = 'family';
  let period = null;
  let challenges = [];
  let rated = [];
  let ladder = [];
  let parentsOnPodium = false;
  let routines = [];
  let projects = [];
  for (const [id, state] of Object.entries(hass.states)) {
    if (!id.startsWith('sensor.') || !isHopla(hass, id)) continue;
    const a = state.attributes;
    if (a.hopla_member_id !== undefined) {
      members.push({id: a.hopla_member_id, name: a.display_name || a.friendly_name, role: a.role, away: a.away === true,
        picture: a.entity_picture || null, points: Number(state.state) || 0, recent: a.recent_completions || [],
        held: Number(a.hops_pending) || 0, streak: Number(a.streak) || 0, streakToday: a.streak_done_today === true, jokers: Number(a.streak_jokers) || 0,
        routineStreaks: Array.isArray(a.routine_streaks) ? a.routine_streaks.filter(r => Number(r.current) > 0) : [],
        rank: a.rank ? {name: a.rank, image: rankImage(a.rank_image), level: Number(a.rank_level) || 1, from: Number(a.rank_points) || 0,
          perk: a.rank_perk || '',
          next: a.next_rank ? {name: a.next_rank, image: rankImage(a.next_rank_image), points: Number(a.next_rank_points) || 0, perk: a.next_rank_perk || ''} : null,
          stars: Number(a.rank_stars) || 0, points: Number(a.rank_round_points ?? a.total_points) || 0,
          starAt: Number(a.next_star_points) || 0} : null,
        earned: Number(a.total_points) || 0, quests: Array.isArray(a.quests) ? a.quests : [],
        badges: a.badges && typeof a.badges === 'object' ? a.badges : null,
        recre: a.recre && typeof a.recre === 'object' ? a.recre : null,
        wordChallenges: Number(a.word_challenges) || 0});
    } else if (a.task_id !== undefined && a.is_active !== false) {
      // The state is the bare task name; friendly_name may carry the device name.
      tasks.push({id: a.task_id, entity: id, name: state.state || a.friendly_name, points: a.points,
        due: a.next_due_date ? new Date(a.next_due_date) : null, labels: labelNames(a.labels),
        assignees: a.assignee_ids || [], assignedTo: a.assigned_to_user_id ?? null,
        copyGroup: a.copy_group || '', today: a.today_state || '', together: a.assign_strategy === 'together', pending: a.pending_approval === true, slots: a.slots_today || [],
        frequencyType: a.frequency_type,
        icon: a.icon || null, pointsPending: a.points_pending === true,
        chrono: a.chrono?.ends_at ? {points: Number(a.chrono.points) || 0, endsAt: new Date(a.chrono.ends_at), live: a.chrono.live_id ?? null} : null,
        deadline: a.deadline ? new Date(a.deadline) : null});
    } else if (a.hopla_games) {
      surprise = a.surprise || null;
      period = a.bonus_period || null;
      challenges = Array.isArray(a.challenges) ? a.challenges : [];
      rated = Array.isArray(a.rated_challenges) ? a.rated_challenges : [];
      parentsOnPodium = a.parents_on_podium === true;
      pendingWordChallenges = Number(a.pending_word_challenges) || 0;
      garden = a.garden && Array.isArray(a.garden.plants) && a.garden.plants.length ? a.garden : null;
      tribe = a.tribe && Array.isArray(a.tribe.tiers) && a.tribe.tiers.length ? a.tribe : null;
      household = a.household === 'adults' ? 'adults' : 'family';
      routines = Array.isArray(a.routines) ? a.routines : [];
      projects = Array.isArray(a.projects) ? a.projects : [];
      ladder = Array.isArray(a.ranks) ? a.ranks.map(r => ({name: r.name || '', image: rankImage(r.image), points: Number(r.min_points) || 0, perk: r.perk || ''})) : [];
    } else if (Array.isArray(a.points_presets)) {
      presets = a.points_presets;
      presetsEntry = a.config_entry_id || null;
      ledger = Array.isArray(a.recent) ? a.recent : [];
      adjustable = true;
    } else if (Array.isArray(a.rewards) && rewards === null) {
      rewards = a.rewards;
      requests = Array.isArray(a.requests) ? a.requests : [];
    } else if (Array.isArray(a.tasks) && a.tasks.every(t => 'completed_by' in t)) {
      for (const t of a.tasks) completers.set(t.task_id, t.completed_by);
    }
  }
  const chosen = config.members?.length ? config.members.map(Number) : null;
  const shown = chosen ? chosen.map(id => members.find(m => m.id === id)).filter(Boolean) : members;
  // The podium is the children's; the parents stand on it when the family
  // puts them there, or when it has no children, as on the web.
  const isChild = m => m.role && m.role !== 'admin' && m.role !== 'manager';
  const onPodium = parentsOnPodium || !shown.some(isChild) ? shown : shown.filter(isChild);
  const wanted = (config.labels || []).map(label => label.trim().toLowerCase()).filter(Boolean);
  const labelled = labels => !wanted.length || labelNames(labels).some(label => wanted.includes(label));
  // The surprise task of the day is never hidden by the labels filter: its bonus
  // is for everyone, and so is each child's copy of it.
  const isBonus = task => isSurpriseTask(surprise, task);
  const wall = wallClock(now);
  const endOfDay = fromWallClock(new Date(wall.getFullYear(), wall.getMonth(), wall.getDate(), 23, 59, 59, 999));
  // Once its last slot of the day is ticked, a task is due tomorrow, but it
  // stays on today's board while one of its slots, or one of another child's
  // copy, is still to come, waits for a parent or was missed: a parent can
  // catch a missed slot up until midnight.
  const busy = new Set(tasks.filter(task => todaySlots(task.slots, now).some(slot => ['upcoming', 'open', 'pending', 'missed'].includes(slot.state)))
    .map(task => taskKey(task)));
  const slottedToday = task => todaySlots(task.slots, now).length > 0 && busy.has(taskKey(task));
  // A task started from outside (Home Assistant) waits, hidden, until it is
  // given a date; other tasks without a date can be done any day.
  const shownToday = task => !(task.frequencyType === 'trigger' && !task.due)
    && (config.due !== 'today' || !task.due || task.due <= endOfDay || slottedToday(task))
    && !waitsInRoutine(task);
  // The tasks of today the labels filter keeps off the card, one per task
  // (the copies of a task count once), so that a missing task is explained.
  const hiddenByLabels = [];
  for (const task of tasks) {
    if (labelled(task.labels) || isBonus(task) || !shownToday(task) || hiddenByLabels.some(other => taskKey(other) === taskKey(task))) continue;
    hiddenByLabels.push(task);
  }
  const visible = tasks.filter(task => (labelled(task.labels) || isBonus(task)) && shownToday(task))
    .map(task => {
      // The heads of who has the task now: its assignee, or all of them for a
      // task for everyone together (or anyone's, with nobody chosen).
      const holders = !task.together && task.assignedTo != null ? [task.assignedTo] : task.assignees;
      // A child who is away does not have it: her tasks wait for her return.
      const candidates = (holders.length ? shown.filter(m => holders.includes(m.id)) : shown).filter(m => !m.away);
      // Every child's copy of the surprise task is worth the bonus.
      const isSurprise = surprise && (surprise.task_id === task.id || (surprise.task_ids || []).includes(task.id));
      // Every moment of today done, for each child's copy: the task is due
      // again on a later day and its ring waits, grey, for that next time.
      const later = task.due && task.due > endOfDay && !busy.has(taskKey(task));
      const slots = todaySlots(task.slots, now).map(slot => (later ? {...slot, state: 'upcoming'} : slot));
      return {...task, slots, members: candidates, surprise: isSurprise ? surprise.points : 0, routine: routineStep(routines, task),
        completedBy: task.pending && !slots.length ? shown.find(m => m.id === completers.get(task.id)) || null : null};
    })
    .filter(task => task.members.length || task.pending)
    .sort((a, b) => (a.due ?? Infinity) - (b.due ?? Infinity) || a.name.localeCompare(b.name));
  const withMode = rows => rows.map(row => ({...row, mode: taskMode(tasks, row.key)}));
  // The steps to do now of a routine under way leave the list for its block.
  const blocks = activeRoutines(routines, shown, tasks);
  const inBlock = task => task.routine && blocks.some(block => block.routine === task.routine.routine);
  // The tasks to do now of a project under way leave the list too: they are
  // ticked in the project's block, as the routine steps.
  const projectList = projectBlocks(projects, shown);
  const projectIds = new Set(projectList.flatMap(block => block.open.map(task => task.chore_id)));
  const inProject = task => projectIds.has(task.id) && !task.slots.length && !inBlock(task);
  const listed = visible.filter(task => !inBlock(task) && !inProject(task));
  const routineBlocks = blocks.map(block => {
    const steps = visible.filter(task => inBlock(task) && task.routine.routine === block.routine);
    // The steps missed, for a parent to catch up: the child's task, with its
    // moments of today.
    const missed = block.children.flatMap(({member, progress}) => (progress.steps || []).filter(step => step.missed)
      .map(step => ({member, step, task: tasks.find(task => task.id === step.chore_id)}))
      .filter(entry => entry.task)
      .map(entry => ({...entry, task: {...entry.task, slots: todaySlots(entry.task.slots, now)}})));
    // Les étapes d'un enfant : une tâche « Premier arrivé » n'a qu'une copie, rattachée à un seul enfant
    // par `task.routine` ; chaque personne concernée la voit pourtant dans son propre parcours.
    const stepsFor = userId => visible.filter(task => inBlock(task)
      && (block.routine.task_ids || []).includes(task.id)
      && holdersOf(task).includes(userId)
      && (block.routine.members || []).some(p => p.user_id === userId && (p.current === task.id || (p.available || []).includes(task.id))));
    return {...block, steps, stepsFor, missed, rows: withMode(taskRows(steps, [], shown))};
  }).filter(block => block.rows.length || block.missed.length || block.window === 'upcoming');
  const done = shown.flatMap(member => member.recent
    .filter(item => item.completed_at && sameDay(new Date(item.completed_at), now) && labelled(item.labels))
    .map(item => ({...item, member})))
    .sort((a, b) => new Date(b.completed_at) - new Date(a.completed_at));
  return {members: shown, podium: onPodium, tasks: visible, hiddenByLabels: hiddenByLabels.map(task => task.name), rows: withMode(taskRows(listed, done, shown)), routineBlocks, projectBlocks: projectList.map(block => ({...block, tasks: visible.filter(task => inProject(task)
    && block.open.some(open => open.chore_id === task.id))})), done, doneRows: withMode(doneRows(done)), rewards: rewards || [], requests,
    presets, presetsEntry, surprise, period, ladder, adjustable, tribe, garden, pendingWordChallenges, household,
    // The newest points changes of the members shown, newest first.
    ledger: ledger.filter(entry => shown.some(m => m.id === entry.user_id)),
    // Running challenges, and finished ones until their end date, for the members shown.
    challenges: challenges.filter(c => new Date(c.ends_at) > now && c.members.some(id => shown.some(m => m.id === id))),
    // Rated challenges under way: a level of a scale or a number, given by the child, validated by a parent.
    rated: rated.filter(c => (!c.ends_at || new Date(c.ends_at) > now) && c.members.some(p => shown.some(m => m.id === p.id)))};
}

// The sections that `show_goals` used to switch all together.
const GOAL_SECTIONS = ['badges', 'recre', 'tribe', 'garden', 'challenges', 'quests'];

const icon = {
  sprout: '<path d="M12 21V11M12 11c-5 0-7-3-7-6 5 0 7 2 7 6zm0 0c4 0 6-2 6-5-4 0-6 2-6 5z" fill="currentColor" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
  gamepad: '<path d="M6 8h12a4 4 0 0 1 4 4v1a3 3 0 0 1-5.5 1.7L15.5 14h-7l-1 .7A3 3 0 0 1 2 13v-1a4 4 0 0 1 4-4z" fill="currentColor"/>',
  star: '<path d="M12 2l3 6.5 7 .8-5.2 4.8 1.4 7-6.2-3.6-6.2 3.6 1.4-7L2 9.3l7-.8z" fill="currentColor"/>',
  crown: '<path d="M3 19h18l1.5-11-5.5 4.5L12 5l-5 7.5L1.5 8z" fill="#f5b400" stroke="#d99a00" stroke-width="1.2" stroke-linejoin="round"/>',
  todo: '<path d="M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  door: '<path d="M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17M4 21h16M14 12h.01" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  check: '<path d="M20 6L9 17l-5-5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>',
  gift: '<path d="M4 11h16v10H4zM3 7h18v4H3zM12 7v14M12 7c-1-3-5-4-5-1.5S10 7 12 7zm0 0c1-3 5-4 5-1.5S14 7 12 7z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2" fill="currentColor"/><path d="M8 11V8a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="2.6"/>',
  clock: '<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2.6"/><path d="M12 7.5V12l3 2" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/>',
  plusminus: '<path d="M7 3.5v7M3.5 7h7M13.5 17h7M16.5 5.5l-9 13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
  cap: '<path d="M2.5 9.5L12 5l9.5 4.5L12 14z" fill="currentColor"/><path d="M6.5 11.5v4c0 1.7 2.5 3 5.5 3s5.5-1.3 5.5-3v-4M21.5 9.5V15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
  plus: '<path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>',
  minus: '<path d="M5 12h14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  chevron: '<path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>',
  left: '<path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>',
  shield: '<path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.600-1.600 8-6 8-11V5z" fill="currentColor"/>',
  flame: '<path d="M12 2c1 4 6 6 6 12a6 6 0 0 1-12 0c0-3 2-5 3-6 0 2 1 3 2 3 0-4-1-6 1-9z" fill="currentColor"/>',
  sparkle: '<path d="M12 2l2.2 6.3L20.5 10l-6.3 2.2L12 18.5l-2.2-6.3L3.5 10l6.3-1.7zM19 15l.9 2.6 2.6.9-2.6.9L19 22l-.9-2.6-2.6-.9 2.6-.9z" fill="currentColor"/>',
  steps: '<path d="M10 6h11M10 12h11M10 18h11" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><path d="M4 5l1.5-1v5M3.5 14.5a1.5 1.5 0 0 1 3 0c0 1.5-3 2.5-3 4h3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  bolt: '<path d="M13 2L4 14h7l-1 8 9-12h-7z" fill="currentColor"/>',
  carrot: '<path d="M13 8l3 3c-1.5 5-6 9.5-12 10 .5-6 5-10.5 9-13z" fill="currentColor"/><path d="M14 7c0-2.5 1-4 3-5M15 8c1.5-1.5 3.5-2 6-1.5M13.5 6.5C12 5 11.500 3.5 12 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  book: '<path d="M2.5 5.5c3.200-1.200 6.500-1 9.500 1v13c-3-2-6.300-2.200-9.500-1zM21.500 5.500c-3.200-1.200-6.500-1-9.500 1v13c3-2 6.300-2.200 9.500-1z" fill="currentColor"/>',
  sun: '<circle cx="12" cy="12" r="5" fill="currentColor"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>',
  heart: '<path d="M12 21S3 14 3 8.5A4.5 4.5 0 0 1 12 6a4.5 4.5 0 0 1 9 2.5C21 14 12 21 12 21z" fill="currentColor"/>',
  gamepad: '<path d="M7 7h10a5 5 0 0 1 4.9 6l-.7 3.6a2.6 2.6 0 0 1-4.6 1.1L14.8 15H9.2l-1.8 2.7a2.6 2.6 0 0 1-4.6-1.1L2.1 13A5 5 0 0 1 7 7z" fill="currentColor"/><path d="M8 9.5v3M6.5 11h3" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/><circle cx="15.5" cy="10.3" r="1.1" fill="#fff"/><circle cx="17.3" cy="12.2" r="1.1" fill="#fff"/>',
  timer: '<path d="M9.5 2.5h5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="13.5" r="8" fill="currentColor"/><path d="M12 9.5v4.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>',
  people: '<path d="M16 17v2H2v-2s0-4 7-4 7 4 7 4m-3.5-9.5A3.5 3.5 0 1 0 9 11a3.5 3.5 0 0 0 3.5-3.5m3.44 5.5A5.3 5.3 0 0 1 18 17v2h4v-2s0-3.63-6.06-4M15 4a3.4 3.4 0 0 0-1.93.59 5 5 0 0 1 0 5.82A3.4 3.4 0 0 0 15 11a3.5 3.5 0 0 0 0-7z" fill="currentColor"/>',
  person: '<path d="M12 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8m0 10c4.42 0 8 1.79 8 4v2H4v-2c0-2.21 3.58-4 8-4z" fill="currentColor"/>',
  trophy: '<path d="M7 3h10v5a5 5 0 0 1-10 0zM7 5H3v2a4 4 0 0 0 4 4M17 5h4v2a4 4 0 0 1-4 4M12 13v4M8 21h8M9 17h6v4H9z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
  flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>',
  hourglass: '<path d="M6 2h12M6 22h12M7 2v3.5a3 3 0 0 0 .9 2.1L12 12l4.1-4.4A3 3 0 0 0 17 5.5V2M7 22v-3.5a3 3 0 0 1 .9-2.1L12 12l4.1 4.4a3 3 0 0 1 .9 2.1V22" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
  replay: '<path d="M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>',
  suitcase: '<path d="M9 6V4.5A1.5 1.5 0 0 1 10.5 3h3A1.5 1.5 0 0 1 15 4.5V6M5 6h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zM8 6v14M16 6v14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/>',
  cross: '<path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>',
  unlock: '<rect x="5" y="11" width="14" height="10" rx="2" fill="currentColor"/><path d="M8 11V8a4 4 0 0 1 7.5-2" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/>',
  back: '<path d="M21 6H8l-6 6 6 6h13zM12 9l6 6M18 9l-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
};
// "Europe/Lisbon" → "Lisbon": the city is how the family names a zone.
export const zoneCity = zone => String(zone || '').split('/').pop().replace(/_/g, ' ');

// The tablet follows the local time where the family is: when it is not the
// family's, offer to move the family to it, never by itself.
export function zoneProposal(hass, device = deviceZone()) {
  const family = familyZoneOf(hass);
  if (!family || !device || family.zone === device) return null;
  return {device, family: family.zone, ignored: zoneIgnoreKey(device, family.zone)};
}
const zoneIgnoreKey = (device, family) => `hoplaZoneIgnored:${device}:${family}`;
const zoneIgnored = key => { try { return globalThis.localStorage?.getItem(key) === '1'; } catch { return false; } };

// Days during which a parent can still validate a missed task (as Hopla).
const LATE_DAYS = 7;
const RESPONDING = ['complete_task', 'redeem_reward', 'unlock_parent_mode', 'adjust_points', 'get_points_history', 'start_chrono', 'open_games'];
const CHRONO_POINTS = [2, 5, 10, 20];
const CHRONO_MINUTES = [5, 10, 15, 30];
// The sections a viewer can fold, and whether each starts open.
const FOLDS = {todo: true, done: false, history: false, rewards: true};
const svg = (name, size, label) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" ${label ? `role="img" aria-label="${escape(label)}"` : 'aria-hidden="true"'}>${icon[name]}</svg>`;

// A member's learning games, full screen over the dashboard. They live in the
// page, not in the card, so a redraw of the card never reloads a game.
const GAMES_ID = 'hopla-games';
const closeGames = () => document.getElementById(GAMES_ID)?.remove();
const openGames = (url, labels) => {
  closeGames();
  const host = document.createElement('div');
  host.id = GAMES_ID;
  const root = host.attachShadow({mode: 'open'});
  root.innerHTML = `<style>
      .games { position: fixed; inset: 0; z-index: 9999; background: var(--card-background-color, #fff); }
      iframe { width: 100%; height: 100%; border: 0; display: block; }
      button { position: absolute; top: max(10px, env(safe-area-inset-top)); right: 12px; width: 44px; height: 44px; border-radius: 50%; border: 0;
        display: grid; place-items: center; background: rgba(20,18,30,.55); color: #fff; cursor: pointer; }
    </style><div class="games" role="dialog" aria-label="${escape(labels.title)}">
      <iframe src="${escape(url)}" title="${escape(labels.title)}" allow="autoplay; fullscreen"></iframe>
      <button aria-label="${escape(labels.close)}">${svg('cross', 18)}</button></div>`;
  root.querySelector('button').addEventListener('click', closeGames);
  document.body.append(host);
  return host;
};

class HoplaFamilyCard extends HTMLElement {
  static getConfigElement() { return document.createElement('hopla-family-card-editor'); }
  static getStubConfig(hass) {
    const {members} = boardData(hass, {});
    const children = members.filter(m => m.role && m.role !== 'admin');
    return {due: 'today', members: (children.length ? children : members).map(m => m.id)};
  }
  constructor() {
    super();
    this.attachShadow({mode: 'open'});
    this._busy = new Map();   // task id or reward key -> member id being sent
    this._flash = new Map();  // task id -> message shown briefly after a tap
    this._armed = null;       // reward key waiting for a confirming second tap
    this._pin = null;         // digits typed on the parent code pad while it is open
    this._sheet = null;       // the member window open over the card: history, rewards or a bonus/penalty
    this._chrono = null;      // the speed bonus window open over the card: {task, name, points, minutes}
    this._afterPin = null;    // the window to open once the parent code is typed
    this._history = new Map(); // member id -> the points history loaded for the window
    this._open = {};          // section -> folded open or not, once touched
    this._routineOpen = new Set(); // routines settled, opened by a touch
    this._projectOpen = new Map(); // project -> opened or folded by hand, once touched
    this.shadowRoot.addEventListener('click', event => this.onClick(event));
    this.shadowRoot.addEventListener('input', event => {
      if (event.target.dataset?.field === 'reason' && this._sheet) this._sheet.reason = event.target.value;
      if (event.target.dataset?.field === 'result-value' && this._result) {
        this._result.value = event.target.value;
        const send = this.shadowRoot.querySelector('[data-action="result-send"]');
        const number = event.target.value.replace(',', '.');
        if (send) send.disabled = number === '' || !Number.isFinite(Number(number));
      }
    });
  }
  connectedCallback() {
    // Quota countdowns move on even when no sensor changes.
    this._timer = setInterval(() => this.render(), 60000);
  }
  disconnectedCallback() { clearInterval(this._timer); clearTimeout(this._lockTimer); closeGames(); }
  setConfig(config) {
    if (config.due && !['today', 'all'].includes(config.due)) throw new Error(this.t('errors.due'));
    if (config.members !== undefined && !Array.isArray(config.members)) throw new Error(this.t('errors.members'));
    if (config.labels !== undefined && !Array.isArray(config.labels)) throw new Error(this.t('errors.labels'));
    this._config = {due: 'today', show_points: true, show_todo: true, show_done: true, show_history: false, show_rewards: true, show_approval: false, allow_redeem: false, show_bonus: true, show_goals: true,
      ...Object.fromEntries(Object.entries(FOLDS).map(([section, open]) => [`${section}_open`, open])), ...config};
    this._open = {};
    this.render();
  }
  set hass(hass) {
    if (reloadIfOutdated(hass)) return;
    const previous = this._hass;
    this._hass = hass;
    setFamilyZone(familyZoneOf(hass)?.zone);
    setFamilyCurrency(familyCurrencyOf(hass));
    const relevant = id => (id.startsWith('sensor.') || id.startsWith('binary_sensor.')) && isHopla(hass, id);
    if (previous && Object.keys(hass.states).every(id => !relevant(id) || previous.states[id] === hass.states[id])
      && Object.keys(previous.states).every(id => !relevant(id) || hass.states[id])
      && previous.locale?.language === hass.locale?.language) return;
    this.render();
  }
  isOpen(section) { return this._open[section] ?? this._config[`${section}_open`] !== false; }
  getCardSize() { return 4 + (this._data?.rows.length || 0) + (this._data?.doneRows.length || 0) + (this._data?.rewards.length || 0); }
  getGridOptions() { return {columns: 12, min_columns: 6}; }
  t(key, values = {}) {
    const language = this._hass?.locale?.language || this._hass?.language || browserLanguage();
    if (this._language !== language) { this._language = language; this._t = translator(language, () => this.render()); }
    return this._t(key.includes('.') ? key : `family.${KEYS[key] || key}`, values);
  }
  duration(until) {
    const minutes = Math.max(1, Math.ceil((until - new Date()) / 60000));
    if (minutes < 60) return this.t('minutes', {n: minutes});
    if (minutes < 48 * 60) return this.t('hours', {n: Math.ceil(minutes / 60)});
    return this.t('days', {n: Math.ceil(minutes / 1440)});
  }
  async call(service, data, key, memberId) {
    this._busy.set(key, memberId); this._error = ''; this.render();
    try {
      const result = await this._hass.callService('hopla', service, data, undefined, false, RESPONDING.includes(service));
      return result?.response ?? {};
    } catch (err) {
      this._error = err?.message || String(err);
      return null;
    } finally {
      this._busy.delete(key); this.render();
    }
  }
  async onClick(event) {
    if (event.target.classList?.contains('rank-scrim')) { this._rankFor = null; this.render(); return; }
    if (event.target.classList?.contains('sheet-scrim')) { this._sheet = null; this._chrono = null; this._result = null; this.render(); return; }
    const button = event.target.closest('button[data-action]');
    if (!button || button.disabled) return;
    const {action, task, member, reward, request, digit, preset, slot, tasks} = button.dataset;
    if (action.startsWith('result-')) { await this.onResult(action, button.dataset); return; }
    if (action.startsWith('chrono-')) { await this.onChrono(action, button.dataset); return; }
    if (action === 'routine-fold') { const id = Number(button.dataset.routine); if (this._routineOpen.has(id)) this._routineOpen.delete(id); else this._routineOpen.add(id); this.render(); return; }
    if (action === 'project-fold') { const id = Number(button.dataset.project); this._projectOpen.set(id, button.getAttribute('aria-expanded') !== 'true'); this.render(); return; }
    if (action === 'fold') { const {section} = button.dataset; this._open[section] = !this.isOpen(section); this.render(); return; }
    if (action === 'games-open') { await this.onGames(Number(member)); return; }
    if (action === 'adjust-open') { await this.openAdjust(Number(member), button.dataset.tab || 'bonus'); return; }
    if (['sheet-history', 'sheet-rewards', 'sheet-member', 'sheet-close', 'sheet-filter', 'history-more'].includes(action)
      || action.startsWith('adjust-')) { await this.onSheet(action, button.dataset); return; }
    if (action === 'zone-move' || action === 'zone-ignore') {
      if (!parentAccess(this._hass).parent) { this._afterPin = {kind: 'zone', action}; this._pin = ''; this._pinError = ''; this.render(); return; }
      await this.onZone(action);
      return;
    }
    if (action === 'parent') {
      const access = parentAccess(this._hass);
      if (access.unlocked) await this.call('lock_parent_mode', {config_entry_id: access.entryId}, 'parent', null);
      else { this._pin = ''; this._pinError = ''; this.render(); }
      return;
    }
    // The rank details only show things: no parent code needed.
    if (action === 'rank') { this._rankFor = Number(member); this.render(); return; }
    if (action === 'badge') { const key = button.dataset.badge; this._badgeOpen = this._badgeOpen === key ? null : key; this.render(); return; }
    if (action === 'rank-close') { this._rankFor = null; this.render(); return; }
    if (action === 'pin-cancel') { this._pin = null; this._afterPin = null; this.render(); return; }
    if (action === 'pin-back') { this._pin = this._pin.slice(0, -1); this.render(); return; }
    if (action === 'pin-digit') {
      if (this._pin === null || this._pin.length >= 4) return;
      this._pin += digit; this._pinError = ''; this.render();
      if (this._pin.length < 4) return;
      const pin = this._pin;
      this._error = '';
      const response = await this.call('unlock_parent_mode', {pin, config_entry_id: parentAccess(this._hass).entryId}, 'parent', null);
      if (response) {
        this._pin = null;
        // Back to the window that asked for the code.
        const after = this._afterPin;
        this._afterPin = null;
        if (after?.kind === 'zone') await this.onZone(after.action);
        else if (after?.kind === 'chrono') this._chrono = after;
        else if (after) this._sheet = after;
      } else { this._pin = ''; this._pinError = this._error; this._error = ''; }
      this.render();
      return;
    }
    if (action === 'approve-request' || action === 'reject-request') {
      const key = `request-${request}`;
      await this.call(action === 'approve-request' ? 'approve_reward' : 'reject_reward', {redemption_id: Number(request)}, key, null);
      return;
    }
    if (action === 'complete') {
      const taskId = Number(task);
      if (this._busy.has(taskId)) return;
      const response = await this.call('complete_task', {task_id: taskId, completed_by: Number(member)}, taskId, Number(member));
      if (response) this.flash(taskId, response.pending_approval ? this.t('submitted') : this.t('bravo'));
    } else if (action === 'approve' || action === 'reject') {
      await this.call(`${action}_task`, {task_id: Number(task)}, Number(task), null);
    } else if (action === 'slot-approve' || action === 'slot-reject') {
      await this.call(action === 'slot-approve' ? 'approve_task' : 'reject_task', {task_id: Number(task), slot: Number(slot)}, Number(task), null);
    } else if (action === 'slot-catchup') {
      await this.call('catch_up_slot', {task_id: Number(task), slot: Number(slot), completed_by: Number(member)}, Number(task), Number(member));
    } else if (action === 'validate-missed') {
      // A task missed in the last days, counted done by a parent: hops, routine and streak follow.
      const entry = Number(button.dataset.entry);
      const memberId = Number(member);
      const response = await this.call('validate_missed', {task_id: Number(task), history_id: entry}, `late-${entry}`, memberId);
      if (response) {
        if (this._sheet) this._sheet = {...this._sheet, notice: this.t('validated_late')};
        this.render();
        await this.loadHistory(memberId);
      }
    } else if (action === 'approve-all') {
      // Each child's copy: approving the task approves its waiting slots.
      for (const id of tasks.split(',').map(Number)) {
        if (await this.call('approve_task', {task_id: id}, id, null) === null) break;
      }
    } else if (action === 'redeem') {
      const key = `reward-${reward}-${member}`;
      if (this._armed !== key) { this._armed = key; this.render(); setTimeout(() => { if (this._armed === key) { this._armed = null; this.render(); } }, 4000); return; }
      this._armed = null;
      const response = await this.call('redeem_reward', {reward_id: Number(reward), user_id: Number(member)}, key, Number(member));
      if (response) this.flash(key, response.pending ? this.t('requested') : this.t('bravo'));
    }
  }
  // The learning games of a member, opened on this screen: no parent code.
  async onGames(memberId) {
    const member = this._data?.members.find(m => m.id === memberId);
    const response = await this.call('open_games', {user_id: memberId}, `games-${memberId}`, memberId);
    if (!response?.url) return;
    this._sheet = null; this.render();
    openGames(response.url, {title: this.t('games_of', {name: member?.name || ''}), close: this.t('games_close')});
  }
  // The member window: who it is for and what it shows.
  async onSheet(action, data) {
    const sheet = this._sheet;
    const member = Number(data.member);
    if (action === 'sheet-close') { this._sheet = null; this.render(); return; }
    if (action === 'sheet-history' || action === 'sheet-rewards') {
      this._sheet = {kind: action === 'sheet-history' ? 'history' : 'rewards', member, filter: 'all'};
      this._armed = null;
      this.render();
      if (this._sheet.kind === 'history') await this.loadHistory(member);
      return;
    }
    if (!sheet) return;
    if (action === 'sheet-member') {
      this._sheet = {...sheet, member, preset: null, amount: 0, reason: ''};
      this._armed = null;
      this.render();
      if (sheet.kind === 'history') await this.loadHistory(member);
      return;
    }
    if (action === 'sheet-filter') { sheet.filter = data.filter; this.render(); return; }
    if (action === 'history-more') { await this.loadHistory(sheet.member, true); return; }
    if (sheet.kind !== 'adjust') return;
    if (action === 'adjust-back') { this._sheet = {kind: 'history', member: sheet.member, filter: 'all'}; this.render(); await this.loadHistory(sheet.member); return; }
    if (action === 'adjust-tab') { this._sheet = {...sheet, tab: data.tab, preset: null, amount: 0}; this.render(); return; }
    if (action === 'adjust-preset') { sheet.preset = Number(data.preset); sheet.amount = 0; this.render(); return; }
    if (action === 'adjust-step') { sheet.amount = Math.max(0, Math.min(1000, sheet.amount + Number(data.step))); sheet.preset = null; this.render(); return; }
    if (action === 'adjust-go') {
      const sign = sheet.tab === 'penalty' ? -1 : 1;
      const reason = (sheet.reason || '').trim();
      const payload = {user_id: sheet.member, ...(sheet.preset ? {preset_id: sheet.preset} : {points: sign * sheet.amount}),
        ...(reason ? {reason} : {}), ...(this._data.presetsEntry ? {config_entry_id: this._data.presetsEntry} : {})};
      const response = await this.call('adjust_points', payload, `adjust-${sheet.member}`, sheet.member);
      if (!response) return;
      const name = this._data.members.find(m => m.id === sheet.member)?.name || '';
      this._sheet = {kind: 'history', member: sheet.member, filter: 'all',
        notice: this.t(response.action === 'penalty' ? 'penalty_done' : 'bonus_done', {count: response.points, name})};
      this.render();
      await this.loadHistory(sheet.member);
    }
  }
  // The speed bonus window: a parent starts one on a task, or stops it.
  async onChrono(action, data) {
    if (action === 'chrono-open') {
      const chrono = {kind: 'chrono', task: Number(data.task), points: 5, minutes: 15};
      // Speed bonuses are for parents: the code first on the tablet.
      if (!parentAccess(this._hass).parent) { this._afterPin = chrono; this._pin = ''; this._pinError = ''; this.render(); return; }
      this._chrono = chrono; this._error = ''; this.render();
      return;
    }
    const chrono = this._chrono;
    if (!chrono) return;
    if (action === 'chrono-close') { this._chrono = null; this.render(); return; }
    if (action === 'chrono-points') { chrono.points = Number(data.value); this.render(); return; }
    if (action === 'chrono-minutes') { chrono.minutes = Number(data.value); this.render(); return; }
    const service = action === 'chrono-stop' ? 'stop_chrono' : 'start_chrono';
    const payload = {task_id: chrono.task, ...(service === 'start_chrono' ? {points: chrono.points, minutes: chrono.minutes} : {})};
    if (await this.call(service, payload, `chrono-${chrono.task}`, null) === null) return;
    this._chrono = null;
    this.flash(chrono.task, this.t(service === 'start_chrono' ? 'chrono_started' : 'chrono_stopped'));
  }
  async onZone(action) {
    const proposal = zoneProposal(this._hass);
    if (!proposal) { this.render(); return; }
    if (action === 'zone-ignore') {
      try { globalThis.localStorage?.setItem(proposal.ignored, '1'); } catch { /* not remembered */ }
      this.render();
      return;
    }
    const entryId = Object.values(this._hass.states).find(state => state.attributes?.family_timezone)?.attributes.config_entry_id;
    await this.call('set_family_timezone', {timezone: proposal.device, ...(entryId ? {config_entry_id: entryId} : {})}, 'zone', null);
  }
  renderZoneBanner() {
    const proposal = zoneProposal(this._hass);
    if (!proposal || zoneIgnored(proposal.ignored)) return '';
    const busy = this._busy.has('zone') ? 'disabled' : '';
    return `<div class="zone-banner" role="status">${svg('clock', 18)}<span>${escape(this.t('zone_differs', {device: zoneCity(proposal.device), family: zoneCity(proposal.family)}))}</span>
      <span class="zone-actions"><button class="zone-move" data-action="zone-move" ${busy}>${escape(this.t('zone_move', {device: zoneCity(proposal.device)}))}</button>
      <button class="zone-ignore" data-action="zone-ignore" ${busy}>${escape(this.t('zone_ignore'))}</button></span></div>`;
  }
  async openAdjust(member, tab, from) {
    const sheet = {kind: 'adjust', member, tab, preset: null, amount: 0, reason: '', from};
    // Bonuses and penalties are for parents: the code first on the tablet.
    if (!parentAccess(this._hass).parent) { this._sheet = null; this._afterPin = sheet; this._pin = ''; this._pinError = ''; this.render(); return; }
    this._sheet = sheet;
    this.render();
  }
  async loadHistory(memberId, older = false) {
    const loaded = this._history.get(memberId) || {entries: [], more: false};
    if (loaded.loading) return;
    const member = this._data?.members.find(m => m.id === memberId);
    const before = older ? loaded.next : undefined;
    this._history.set(memberId, {...loaded, loading: true, error: '', seen: member ? `${member.earned}/${member.points}` : loaded.seen});
    this.render();
    let next;
    try {
      const result = await this._hass.callService('hopla', 'get_points_history', {user_id: memberId, limit: 20,
        ...(before ? {before} : {}), ...(this._data?.presetsEntry ? {config_entry_id: this._data.presetsEntry} : {})}, undefined, false, true);
      const page = result?.response ?? {};
      next = {entries: [...(older ? loaded.entries : []), ...(page.entries || [])], more: page.more === true, next: page.next || null, loaded: true};
    } catch (err) {
      next = {...loaded, error: err?.message || String(err)};
    }
    this._history.set(memberId, {...next, loading: false, seen: this._history.get(memberId).seen});
    this.render();
  }
  flash(key, message) {
    this._flash.set(key, message); this.render();
    setTimeout(() => { this._flash.delete(key); this.render(); }, 2500);
  }
  // An icon of the catalogue on its pale tile, as in Hopla.
  icon(id, size = 36) {
    const url = iconUrl(id);
    return url ? `<span class="ico" style="--s:${size}px"><img src="${url}" alt="" draggable="false"></span>` : '';
  }
  face(member, size, extra = '') {
    const initial = escape((member.name || '?').charAt(0).toUpperCase());
    return member.picture
      ? `<img class="face${extra}" style="width:${size}px;height:${size}px" src="${escape(member.picture)}" alt="">`
      : `<span class="face initial${extra}" style="width:${size}px;height:${size}px;font-size:${Math.round(size / 2.4)}px">${initial}</span>`;
  }
  // A section of the card: its own switch, else the old `show_goals` for the
  // goals, else shown.
  shows(key) {
    const own = this._config[`show_${key}`];
    if (own !== undefined) return own !== false;
    return GOAL_SECTIONS.includes(key) ? this._config.show_goals !== false : true;
  }
  badge(kind, iconName, text = '') {
    return `<span class="badge ${kind}${text ? ' wide' : ''}">${svg(iconName, 11)}${escape(text)}</span>`;
  }
  // The hops of a task chosen by a child wait for a parent: a small tag says so.
  pointsWait(row) {
    return row.tasks.some(task => task.pointsPending) ? `<span class="pts-wait" title="${escape(this.t('points_pending_title'))}">${svg('hourglass', 12)}${escape(this.t('points_pending'))}</span>` : '';
  }
  points(value, muted = false, cost = false) {
    // Un nombre, jamais du texte : la valeur vient d'un attribut d'entité.
    const amount = Number(value) || 0;
    return amount ? `<span class="pts${muted ? ' muted' : ''}${cost ? ' cost' : ''}">${svg('star', 14)}${cost ? '' : '+'}${amount}</span>` : '';
  }
  // A section title; a section that folds gets a chevron and opens on a touch.
  header(iconName, kind, title, count, section) {
    const inner = `<span class="head-icon ${kind}">${svg(iconName, 18)}</span><h2>${escape(title)}</h2><span class="count ${kind}">${count}</span>`;
    if (!section) return `<div class="head ${kind}">${inner}</div>`;
    const open = this.isOpen(section);
    return `<button class="head ${kind} fold${open ? ' open' : ''}" data-action="fold" data-section="${section}" aria-expanded="${open}">${inner}<span class="chev">${svg('chevron', 18)}</span></button>`;
  }
  section(section, header, body) {
    return `<section>${header}${this.isOpen(section) ? body : ''}</section>`;
  }
  renderPodium(members) {
    // Les marches vides (ex æquo, ou tout le monde à zéro au départ) ne sont
    // pas dessinées : un podium d'ex æquo n'a qu'une marche, pas un trou.
    const steps = podium(members).filter(group => group.length);
    const step = (group, rank) => {
      const size = rank === 0 ? 76 : 60;
      const faces = group.length
        ? group.map(m => `<div class="podium-member">${rank === 0 && podiumScore(m) > 0 ? `<span class="crown">${svg('crown', 30)}</span>` : ''}<button class="podium-face" data-action="sheet-rewards" data-member="${m.id}" aria-label="${escape(this.t('common.on_task', {action: this.t('rewards'), task: m.name}))}">${this.face(m, size, `${rank === 0 && podiumScore(m) > 0 ? ' leader' : ''}${m.away ? ' away' : ''}`)}${this.coin(m)}${this.recrePin(m)}${this.held(m)}${this.away(m)}</button><div class="podium-name">${escape(m.name)}${this.shows('streak') ? this.streak(m) : ''}</div>${this.rank(m)}${this.podiumBadges(m)}</div>`).join('')
        : `<div class="podium-member"><span class="face empty" style="width:${size}px;height:${size}px"></span><div class="podium-name">&nbsp;</div></div>`;
      const score = group.length ? `<span class="score">${podiumScore(group[0])}</span><span class="unit">${escape(this.t('earned', {count: podiumScore(group[0])}))}</span>` : '';
      // The step opens its first member's history; with a tie, the window's menu switches to the others.
      const stepEl = group.length
        ? `<button class="step" data-action="sheet-history" data-member="${group[0].id}" aria-label="${escape(this.t('common.on_task', {action: this.t('history_title'), task: group.map(m => m.name).join(', ')}))}">${score}<span class="step-icon">${svg('history', 16)}</span></button>`
        : '<div class="step"></div>';
      return `<div class="podium-col rank${rank + 1}"><div class="podium-faces">${faces}</div>${stepEl}</div>`;
    };
    const order = [[0], [1, 0], [1, 0, 2]][steps.length - 1];
    return `<div class="podium steps${steps.length}">${order.map(rank => step(steps[rank], rank)).join('')}</div>`;
  }
  // The points left to spend, as a pastille on the face.
  coin(member) {
    const label = this.t('to_spend', {count: member.points});
    return `<span class="coin" title="${escape(label)}" aria-label="${escape(label)}">${svg('star', 12)}${member.points}</span>`;
  }
  // The hops a parent has yet to approve: an amber hourglass pastille on the face.
  held(member) {
    if (!member.held) return '';
    const label = this.t(this._access.parent ? 'held_parent' : 'held_child', {count: member.held});
    return `<span class="hold" title="${escape(label)}" aria-label="${escape(label)}">${svg('hourglass', 11)}${member.held}</span>`;
  }
  // Away, such as at the other parent's home: a grey suitcase on the face.
  away(member) {
    if (!member.away) return '';
    const label = this.t('away', {name: member.name});
    return `<span class="away-pin" title="${escape(label)}" aria-label="${escape(label)}">${svg('suitcase', 14)}</span>`;
  }
  streak(member) {
    if (!member.streak) return '';
    const label = this.t('streak', {count: member.streak});
    return `<span class="streak${member.streakToday ? '' : ' at-risk'}" title="${escape(member.streakToday ? label : `${label} · ${this.t('streak_at_risk')}`)}">${svg('flame', 14)}${member.streak}${member.jokers ? `<span class="jokers" title="${escape(this.t('jokers', {count: member.jokers}))}">${svg('shield', 11)}${member.jokers}</span>` : ''}</span>`;
  }
  // The drawn badge of a rank.
  rankBadge(rank, size, extra = '') {
    return rank.image ? `<img class="rank-img${extra}" style="width:${size}px;height:${size}px" src="${badgeUrl(rank.image)}" alt="">` : '';
  }
  rankProgress(rank) {
    // Past the last rank, the bar leads to the next prestige star.
    const target = rank.next ? rank.next.points : rank.starAt;
    const pct = target ? Math.min(100, Math.round(100 * (rank.points - rank.from) / Math.max(1, target - rank.from))) : 100;
    return {target, pct, left: target ? Math.max(0, target - rank.points) : 0};
  }
  rankStars(rank) {
    return !rank.stars ? '' : rank.stars <= 3 ? '⭐'.repeat(rank.stars) : `⭐×${rank.stars}`;
  }
  rank(member) {
    if (!member.rank) return '';
    const {rank} = member;
    const {pct, left} = this.rankProgress(rank);
    const title = rank.next ? this.t('rank_next', {count: left, name: rank.next.name})
      : rank.starAt ? this.t('rank_star', {count: left}) : this.t('rank_top');
    const next = rank.next ? this.rankBadge(rank.next, 22, ' next') : rank.starAt ? '<span class="rank-img next star">⭐</span>' : '';
    const label = `${this.rankStars(rank)} ${rank.name}`.trim();
    return `<button class="rank" data-action="rank" data-member="${member.id}" title="${escape(title)}" aria-label="${escape(`${this.t('rank_open', {name: member.name})} · ${title}`)}">
      <span class="rank-chip">${this.rankBadge(rank, 30)}<span>${escape(label)}</span></span>
      <span class="rank-prog"><span class="bar"><i style="width:${pct}%"></i></span>${next}</span></button>`;
  }
  // The rank details, over the card: where the member stands and every rank.
  renderRankDetails(members, ladder) {
    const member = this._rankFor === null || this._rankFor === undefined ? null : members.find(m => m.id === this._rankFor && m.rank);
    if (!member) return '';
    const {rank} = member;
    const {target, pct, left} = this.rankProgress(rank);
    const token = '\u0001';
    const bold = (text, name) => escape(text).replace(token, `<b>${escape(name)}</b>`);
    const goal = rank.next ? `<div class="rank-goal">${this.rankBadge(rank.next, 40, ' next')}<span>${bold(this.t('rank_goal', {count: left, name: token}), rank.next.name)}</span></div>`
      : rank.starAt ? `<div class="rank-goal"><span class="rank-img next star" style="width:40px;height:40px;font-size:28px">⭐</span><span>${escape(this.t('rank_star', {count: left}))}</span></div>`
      : `<div class="rank-goal"><span>${escape(this.t('rank_top'))}</span></div>`;
    const steps = ladder.map((item, i) => {
      const level = i + 1;
      const state = level < rank.level ? 'got' : level === rank.level ? 'here' : 'later';
      const mark = state === 'got' ? `${svg('check', 12)}${escape(this.t('rank_got'))}` : state === 'here' ? escape(this.t('rank_here')) : escape(this.t('common.pts', {count: item.points}));
      return `<li class="${state}">${this.rankBadge(item, 34, state === 'later' ? ' next' : '')}<span>${escape(item.name)}${item.perk ? `<small class="perk">${escape(item.perk)}</small>` : ''}</span><span class="mark">${mark}</span></li>`;
    }).join('');
    return `<div class="rank-scrim"><div class="rank-dialog" role="dialog" aria-label="${escape(this.t('rank_open', {name: member.name}))}">
      <div class="rank-head">${this.face(member, 28)}<span>${escape(member.name)}</span>
        <button class="close" data-action="rank-close" aria-label="${escape(this.t('close'))}">${svg('cross', 16)}</button></div>
      <div class="rank-hero">${this.rankBadge(rank, 84)}<div>
        <div class="rank-level">${escape(ladder.length ? this.t('rank_level', {level: rank.level, total: ladder.length}) : this.t('rank_level_alone', {level: rank.level}))}</div>
        <div class="rank-name">${escape(rank.name)}</div>
        <div class="rank-sub">${escape([rank.stars ? `${this.rankStars(rank)} ${this.t('rank_stars', {count: rank.stars})}` : '', this.t('rank_earned', {count: member.earned})].filter(Boolean).join(' · '))}</div></div></div>
      <div class="rank-big"><span class="bar"><i style="width:${pct}%"></i></span>
        <div class="rank-nums"><span>${rank.from}</span><span>${target ? `<b>${rank.points}</b> / ${escape(this.t('common.pts', {count: target}))}` : `<b>${escape(this.t('common.pts', {count: rank.points}))}</b>`}</span></div></div>
      ${member.routineStreaks.length ? `<ul class="routine-streaks">${member.routineStreaks.map(r => `<li class="${r.done_today ? 'today' : ''}">${svg('flame', 13)}<span>${escape(r.name || '')}</span><b>${escape(this.t('streak', {count: Number(r.current)}))}</b></li>`).join('')}</ul>` : ''}
      ${rank.perk ? `<div class="rank-perk">${escape(this.t('rank_perk', {perk: rank.perk}))}</div>` : ''}
      ${rank.next?.perk ? `<div class="rank-perk later">${escape(this.t('rank_next_perk', {perk: rank.next.perk}))}</div>` : ''}
      ${goal}
      ${steps ? `<ul class="rank-ladder">${steps}</ul>` : ''}
      <div class="rank-foot">${escape(this.t('rank_explain'))}</div>
    </div></div>`;
  }
  gauge(value, target, done) {
    const pct = done ? 100 : Math.min(100, Math.round(100 * value / Math.max(1, target)));
    return `<span class="gauge${done ? ' full' : ''}"><i style="width:${pct}%"></i></span><span class="gauge-n">${Math.min(value, target)}/${target}</span>`;
  }
  renderChallenges(challenges, members, rated = []) {
    const byId = new Map(members.map(m => [m.id, m]));
    return this.renderRated(rated, members) + challenges.map(c => {
      const reward = c.reward_text ? `<div class="goal-reward">${svg('gift', 14)}${escape(this.t(c.done ? 'goal_won' : 'goal_to_win', {reward: c.reward_text}))}</div>` : '';
      const end = c.done ? '' : `<span class="period-end">${escape(this.t('period_left', {time: this.duration(new Date(c.ends_at))}))}</span>`;
      const lines = c.shared
        ? `<div class="goal-line">${this.gauge(c.total, c.target, c.done)}<span class="goal-faces">${c.members.map(id => byId.get(id)).filter(Boolean).map(m => this.face(m, 32)).join('')}</span></div>`
        : c.members.map(id => byId.get(id)).filter(Boolean).map(m => `<div class="goal-line">${this.gauge(c.progress[m.id] || 0, c.targets?.[m.id] ?? c.target, c.winners.includes(m.id))}${this.awayDays(c.days_away?.[m.id])}${this.face(m, 32)}</div>`).join('');
      return `<div class="goal${c.done ? ' done' : ''}"><div class="goal-head">${this.icon(c.icon, 30) || svg('trophy', 18)}<b>${escape(c.name)}</b>${c.shared ? `<span class="goal-tag">${escape(this.t('goal_family'))}</span>` : ''}${end}</div>${lines}${reward}</div>`;
    }).join('');
  }
  // A rated challenge: the scale with the level reached (or the number), and
  // the face on the right. A touch on the face gives the result; once it is
  // given the face waits for a parent, who touches it to validate.
  renderRated(rated, members) {
    const byId = new Map(members.map(m => [m.id, m]));
    return rated.map(c => {
      const end = c.ends_at ? `<span class="period-end">${escape(this.t('period_left', {time: this.duration(new Date(c.ends_at))}))}</span>` : '';
      const lines = c.members.map(p => ({p, m: byId.get(p.id)})).filter(({m}) => m).map(({p, m}) => {
        const reached = c.kind === 'levels'
          ? `<span class="scale" aria-hidden="true">${c.levels.map(l => `<i class="${l.position === p.best ? 'now' : ''}" style="--c:${escape(l.color || '#9aa0a6')};${l.position > p.best ? 'opacity:.3' : ''}"></i>`).join('')}</span>`
          : `<span class="scale-n">${escape(p.best === null || p.best === undefined ? '—' : [p.best, c.unit].filter(Boolean).join(' '))}</span>`;
        return `<div class="goal-line">${reached}${this.ratedFace(c, p, m)}</div>`;
      }).join('');
      return `<div class="goal"><div class="goal-head">${this.icon(c.icon, 30) || svg('trophy', 18)}<b>${escape(c.name)}</b>${end}</div>${lines}</div>`;
    }).join('');
  }
  ratedFace(challenge, progress, member) {
    const data = `data-action="result-open" data-challenge="${challenge.id}" data-member="${member.id}"`;
    if (progress.state === 'done') return `<span class="slot" title="${escape(member.name)}">${this.face(member, 40)}${this.badge('done', 'check')}</span>`;
    if (progress.state === 'pending') {
      const label = this.t('result_check', {name: member.name});
      return this._access.parent
        ? `<button class="slot tap waiting" ${data} aria-label="${escape(label)}" title="${escape(label)}">${this.face(member, 40)}${this.badge('wait', 'clock')}</button>`
        : `<span class="slot waiting" title="${escape(member.name)}">${this.face(member, 40)}${this.badge('wait', 'clock')}</span>`;
    }
    const label = this.t('result_give', {name: member.name});
    return `<button class="slot tap" ${data} aria-label="${escape(label)}" title="${escape(label)}">${this.face(member, 40)}</button>`;
  }
  // The small dialog opened by a face: the levels of the scale, a number, or
  // for a parent the result to validate.
  renderResultSheet(data) {
    const open = this._result;
    const challenge = open && data.rated.find(c => c.id === open.challenge);
    const progress = challenge?.members.find(p => p.id === open.member);
    const member = data.members.find(m => m.id === open?.member);
    if (!challenge || !progress || !member) return '';
    const busy = this._busy.has(`result-${challenge.id}-${member.id}`) ? 'disabled' : '';
    let body;
    if (progress.state === 'pending') {
      body = `<h4>${escape(progress.result_text || '')}</h4>
        <div class="result-pair"><button class="go ok" data-action="result-approve" data-result="${progress.result_id}" ${busy}>${svg('check', 18)}${escape(this.t('approve'))}</button>
        <button class="go no" data-action="result-reject" data-result="${progress.result_id}" ${busy}>${svg('cross', 16)}${escape(this.t('reject'))}</button></div>`;
    } else if (challenge.kind === 'levels') {
      body = `<h4>${escape(this.t('result_how'))}</h4>${challenge.levels.map(l =>
        `<button class="level-btn" data-action="result-level" data-key="${escape(l.key)}" style="background:${escape(l.color || '#6b6880')}" ${busy}>${escape(l.name)}</button>`).join('')}`;
    } else {
      const number = String(open.value ?? '').replace(',', '.');
      body = `<h4>${escape(this.t('result_how'))}</h4>
        <label class="field">${escape(challenge.unit || this.t('result_number'))}<input type="text" inputmode="decimal" data-field="result-value" value="${escape(open.value || '')}"></label>
        <button class="go chrono-go" data-action="result-send" ${busy || (number !== '' && Number.isFinite(Number(number)) ? '' : 'disabled')}>${escape(this.t('result_send'))}</button>`;
    }
    return `<div class="sheet-scrim"><div class="sheet" role="dialog" aria-label="${escape(challenge.name)}">
      <div class="sheet-head">${this.face(member, 36)}<span class="sheet-for">${escape(challenge.name)}</span>
        <button class="round" data-action="result-close" aria-label="${escape(this.t('close'))}">${svg('cross', 16)}</button></div>
      ${body}${this._error ? `<div class="error">${escape(this._error)}</div>` : ''}</div></div>`;
  }
  async onResult(action, data) {
    if (action === 'result-open') {
      this._result = {challenge: Number(data.challenge), member: Number(data.member), value: ''};
      this._error = ''; this.render();
      return;
    }
    const open = this._result;
    if (!open) return;
    if (action === 'result-close') { this._result = null; this.render(); return; }
    let service, payload;
    if (action === 'result-level') {
      service = 'submit_challenge_result';
      payload = {challenge_id: open.challenge, user_id: open.member, level_key: data.key};
    } else if (action === 'result-send') {
      const value = Number(String(open.value ?? '').replace(',', '.'));
      if (open.value === '' || !Number.isFinite(value)) return;
      service = 'submit_challenge_result';
      payload = {challenge_id: open.challenge, user_id: open.member, value};
    } else {
      service = action === 'result-approve' ? 'approve_challenge_result' : 'reject_challenge_result';
      payload = {result_id: Number(data.result)};
    }
    if (await this.call(service, payload, `result-${open.challenge}-${open.member}`, open.member) === null) return;
    this._result = null; this.render();
  }
  // The days a member was away during a challenge, which lowered their target.
  awayDays(days) {
    if (!days) return '';
    const label = this.t('challenge_away', {count: days});
    return `<span class="away-days" title="${escape(label)}" aria-label="${escape(label)}">${svg('suitcase', 11)}${days}</span>`;
  }
  renderQuests(members) {
    const rows = members.flatMap(m => m.quests.map(q => ({...q, member: m})));
    if (!rows.length) return '';
    return `<section>${this.header('flag', 'quest', this.t('quests'), rows.filter(q => !q.done).length)}${rows.map(q =>
      `<div class="row quest${q.done ? ' is-done' : ''}">${this.face(q.member, 32)}<span class="name">${escape(q.name)}</span>${this.gauge(q.progress, q.target, q.done)}${q.reward ? `<span class="pts bonus">+${q.reward}</span>` : ''}</div>`).join('')}</section>`;
  }
  // The goal everyone fills together over the week or the month: a gauge,
  // what comes next and the tiers already won.
  // The rabbit's garden of the week, shared by the family: a bed of grown and
  // young plants under the sky, the rabbit looking after it.
  renderGarden(garden) {
    if (!garden) return '';
    const seeds = garden.plants.length - garden.grown;
    const label = this.t('garden_label', {grown: garden.grown, seeds});
    return `<section class="garden" title="${escape(this.t('garden_help'))}">
      <div class="garden-head"><h2>${svg('sprout', 20)}<span>${escape(this.t('garden_title'))}</span></h2><span class="garden-side">${GARDEN_RABBIT}<span class="garden-count">${escape(this.t('garden_progress', {grown: garden.grown, total: garden.plants.length}))}</span></span></div>
      <div class="garden-bed" role="img" aria-label="${escape(label)}">${garden.plants.map(gardenPlant).join('')}</div>
      <div class="garden-foot"><div class="garden-chips"><span>${escape(this.t('garden_tasks', {count: garden.tasks}))}</span><span>${escape(this.t('garden_games', {count: garden.games}))}</span></div></div></section>`;
  }
  renderTribe(tribe, household) {
    if (!tribe) return '';
    const top = tribe.tiers[tribe.tiers.length - 1].target;
    const next = tribe.tiers.find(tier => !tier.reached);
    const unit = tribe.kind === 'tasks' ? 'tribe_value_tasks' : 'tribe_value_points';
    const status = next ? this.t('tribe_next', {count: next.target - tribe.value, reward: next.reward || this.t('tribe_tier')})
      : this.t('tribe_done');
    return `<section class="tribe"><h2 class="tribe-title">${svg('people', 18)}<span>${escape(this.t(`tribe_${household === 'adults' ? 'adults' : 'family'}_${tribe.period === 'month' ? 'month' : 'week'}`))}</span>
      <span class="period-end">${escape(this.t('period_left', {time: this.duration(new Date(tribe.ends_at))}))}</span></h2>
      <div class="tribe-gauge"><span class="gauge${next ? '' : ' full'}"><i style="width:${Math.min(100, Math.round(100 * tribe.value / Math.max(1, top)))}%"></i></span></div>
      <div class="tribe-value">${escape(this.t(unit, {count: tribe.value}))}</div>
      <div class="tribe-next">${escape(status)}</div>
      <ul class="tribe-tiers">${tribe.tiers.map(tier => `<li class="${tier.reached ? 'reached' : ''}"><span class="tier-mark">${tier.reached ? svg('check', 12) : ''}</span><span class="tier-reward">${escape(tier.reward || this.t('tribe_tier'))}</span><span class="tier-target">${tier.target}</span></li>`).join('')}</ul></section>`;
  }
  // What a badge says: a badge made by a parent has its own name, those of
  // Hopla are named from what they count and where they stop.
  badgeName(badge) {
    return badge.name || this.t(`badge_${badge.metric}`, {count: badge.threshold});
  }
  // The free play time of a member, on their face.
  recrePin(member) {
    if (!this.shows('recre') || !member.recre || !(member.recre.bank > 0)) return '';
    const label = this.t('recre_bank', {time: this.recreTime(member.recre.bank)});
    return `<span class="recre-pin" title="${escape(label)}" aria-label="${escape(label)}">${svg('gamepad', 14)}${escape(this.recreTime(member.recre.bank))}</span>`;
  }
  // The best medal of each series under the rank: a flame, a carrot, a book,
  // each with its step in a pill; a touch names it.
  podiumBadges(member) {
    const badges = member.badges;
    if (!this.shows('badges') || !badges || !(badges.obtained > 0)) return '';
    const list = badges.best && badges.best.length ? badges.best : badges.recent || [];
    const medals = list.map(b => {
      const key = `${member.id}:${b.code}`;
      return `<button class="medal ${escape(b.color || 'violet')}${b.is_new ? ' is-new' : ''}${this._badgeOpen === key ? ' open' : ''}" data-action="badge" data-badge="${escape(key)}" title="${escape(this.badgeName(b))}" aria-label="${escape(this.badgeName(b))}">${svg(icon[b.icon] ? b.icon : 'star', 20)}${b.threshold ? `<i class="mstep">${b.threshold}</i>` : ''}</button>`;
    }).join('');
    const open = list.find(b => this._badgeOpen === `${member.id}:${b.code}`);
    return `<div class="podium-medals">${medals}</div>${open ? `<div class="shelf-name">${escape(this.badgeName(open))}</div>` : ''}`;
  }
  // The word challenges waiting for each member (the minutes of Récré are on
  // their face, in the podium).
  renderRecre(members, pendingWords = 0) {
    const rows = members.filter(m => m.wordChallenges > 0);
    const toCheck = this._access.parent && pendingWords > 0
      ? `<div class="shelf-row"><span class="badge-count">${escape(this.t('word_challenges_to_check', {count: pendingWords}))}</span></div>` : '';
    if (!rows.length && !toCheck) return '';
    return `<section class="shelf">${rows.map(m => `<div class="shelf-row">${this.face(m, 36)}${m.wordChallenges > 0 ? `<span class="badge-count">${escape(this.t('word_challenges_to_take', {count: m.wordChallenges}))}</span>` : ''}</div>`).join('')}${toCheck}</section>`;
  }
  recreTime(seconds) {
    const minutes = Math.floor(seconds / 60);
    return minutes < 1 ? this.t('recre_under_minute') : this.t('recre_minutes', {count: minutes});
  }
  renderPeriod(period) {
    if (!period) return '';
    const end = new Date(period.ends_at);
    return `<div class="period">${svg('bolt', 18)}<span><b>${escape(this.t('period', {multiplier: period.multiplier}))}</b> · ${escape(period.name)}</span>
      <span class="period-end">${escape(this.t('period_left', {time: this.duration(end)}))}</span></div>`;
  }
  // 7h30 in French, 7:30 otherwise.
  slotTime(time) {
    const [hour, minute] = String(time || '').split(':');
    if (!minute) return time || '';
    return this.t('slot_time', {h: Number(hour), hh: hour, m: minute});
  }
  slotLabel(slot) {
    return [slot.name, this.slotTime(slot.time)].filter(Boolean).join(' ');
  }
  // The ring round a child's face: one arc per slot, coloured by its state.
  ring(slots) {
    const colors = {done: '#0EA5E9', pending: '#F59E0B', missed: '#E07A2E', open: '#BAE6FD', upcoming: '#D9D9D9', taken: '#EEEEEE'};
    const circle = 2 * Math.PI * 29;
    const part = circle / slots.length;
    const gap = slots.length > 1 ? 8.7 : 0;
    const arcs = slots.map((slot, i) => `<circle cx="32" cy="32" r="29" stroke="${colors[slot.state] || colors.upcoming}"
      stroke-dasharray="${(part - gap).toFixed(1)} ${(circle - part + gap).toFixed(1)}" stroke-dashoffset="${(-(i * part + gap / 2)).toFixed(1)}"/>`).join('');
    return `<svg class="ring" width="64" height="64" viewBox="0 0 64 64" aria-hidden="true"><g transform="rotate(-90 32 32)" fill="none" stroke-width="5" stroke-linecap="${gap ? 'round' : 'butt'}">${arcs}</g></svg>`;
  }
  // A task done several times a day: a ring per child to tick the slot open
  // now, or, for a parent with slots to approve or catch up, a grid of
  // children by slots.
  renderSlotted(row) {
    const now = new Date();
    const busy = row.tasks.find(task => this._busy.has(task.id));
    const all = row.slots.flatMap(entry => entry.slots);
    const pendingCount = all.filter(slot => slot.state === 'pending').length;
    const missedCount = all.filter(slot => slot.state === 'missed').length;
    const surprise = row.tasks.find(task => task.surprise);
    const sparkle = surprise ? `<span class="surprise" title="${escape(this.t('surprise', {n: surprise.surprise}))}">${svg('sparkle', 14)}+${surprise.surprise}</span>` : '';
    const parent = this._config.show_approval && this._access.parent;
    // The grid is for a parent with slots to approve; a slot missed alone is
    // caught up with a touch on the child's face.
    if (parent && pendingCount) {
      const head = row.columns.map(c => `<span class="gh${slotNow(c, now) ? ' now' : ''}">${escape(c.name || this.slotTime(c.time))}${c.name ? `<small>${escape(this.slotTime(c.time))}</small>` : ''}</span>`).join('');
      const lines = row.slots.map(({member: m, task, slots}) => {
        const cells = row.columns.map(column => {
          const slot = slots.find(s => s.index === column.index);
          if (!slot) return '<span></span>';
          const label = `${m.name} · ${this.slotLabel(slot)}`;
          const data = `data-task="${task.id}" data-slot="${slot.index}" data-member="${m.id}" ${busy ? 'disabled' : ''}`;
          if (slot.state === 'pending') return `<span class="capsule">
            <button class="cap ok" data-action="slot-approve" ${data} aria-label="${escape(this.t('common.on_task', {action: this.t('approve'), task: label}))}">${svg('check', 20)}</button>
            <button class="cap no" data-action="slot-reject" ${data} aria-label="${escape(this.t('common.on_task', {action: this.t('reject'), task: label}))}">${svg('cross', 18)}</button></span>`;
          if (slot.state === 'missed') return `<button class="catchup" data-action="slot-catchup" ${data} aria-label="${escape(this.t('common.on_task', {action: this.t('catch_up'), task: label}))}">${svg('replay', 15)}${escape(this.t('catch_up'))}</button>`;
          if (slot.state === 'taken') return `<span class="gdot taken" role="img" aria-label="${escape(this.t('common.on_task', {action: label, task: this.t('slot_state.taken')}))}"></span>`;
          if (slot.state === 'done') return `<span class="gdot done" role="img" aria-label="${escape(this.t('common.on_task', {action: label, task: this.t('slot_state.done')}))}">${svg('check', 16)}</span>`;
          if (slot.state === 'open') return `<button class="gdot open" data-action="slot-catchup" ${data} aria-label="${escape(this.t('common.on_task', {action: this.t('slot_tick'), task: label}))}">${svg('check', 16)}</button>`;
          return `<span class="gdot later" role="img" aria-label="${escape(this.t('common.on_task', {action: label, task: this.t('slot_state.upcoming')}))}"></span>`;
        }).join('');
        return `<span class="gname">${this.face(m, 30)}<span>${escape(m.name)}</span></span>${cells}`;
      }).join('');
      const summary = [pendingCount ? this.t('to_approve', {count: pendingCount}) : '', missedCount ? this.t('missed_slots', {count: missedCount}) : ''].filter(Boolean).join(' · ');
      const waiting = [...new Set(row.slots.filter(entry => entry.slots.some(slot => slot.state === 'pending')).map(entry => entry.task.id))];
      const approveAll = pendingCount > 1 ? `<button class="approve-all" data-action="approve-all" data-tasks="${waiting.join(',')}" ${busy ? 'disabled' : ''}>${svg('check', 16)}${escape(this.t('approve_all', {count: pendingCount}))}</button>` : '';
      return `<div class="row slotted open-grid"><div class="grid-top">${this.icon(row.tasks[0]?.icon)}<span class="name"><span>${escape(row.name)}</span><span class="badges">${this.mode(row)}${this.points(row.points)}${this.pointsWait(row)}${this.chrono(row)}${sparkle}</span>${this.routine(row)}</span></div>
        <div class="grid" style="grid-template-columns: minmax(80px, 110px) repeat(${row.columns.length}, minmax(0, 1fr))"><span></span>${head}${lines}</div>
        <div class="gfoot"><span>${escape(summary)}</span>${approveAll}</div></div>`;
    }
    const flash = row.tasks.map(task => this._flash.get(task.id)).find(Boolean);
    const pills = row.columns.map(c => `<span class="slot-pill${slotNow(c, now) ? ' now' : ''}">${escape(this.slotLabel(c))}</span>`).join('');
    const right = flash ? `<span class="flash">${escape(flash)}</span>` : row.slots.map(({member: m, task, slots}) => {
      const open = slots.find(slot => slot.state === 'open');
      const waiting = slots.some(slot => slot.state === 'pending');
      // Nothing to do now or to approve but a slot missed: a parent catches it
      // up with a touch, and the face says so with a turning arrow.
      const missed = !open && !waiting ? slots.find(slot => slot.state === 'missed') : null;
      const catchUp = missed && parent;
      const states = slots.map(slot => `${this.slotLabel(slot)} ${this.t(`slot_state.${slot.state}`)}`).join(', ');
      const label = open ? `${this.t('common.on_task', {action: m.name, task: this.t('slot_tick_named', {slot: open.name || this.slotTime(open.time)})})} · ${states}`
        : catchUp ? this.t('common.on_task', {action: this.t('catch_up'), task: `${m.name} · ${this.slotLabel(missed)}`}) : `${m.name} · ${states}`;
      const action = catchUp ? `data-action="slot-catchup" data-slot="${missed.index}"` : 'data-action="complete"';
      return `<button class="ringbtn${busy && this._busy.get(busy.id) === m.id ? ' busy' : ''}" ${action} data-task="${task.id}" data-member="${m.id}"
        ${(open || catchUp) && !busy ? '' : 'disabled'} aria-label="${escape(label)}" title="${escape(label)}">${this.ring(slots)}<span class="ring-face">${this.face(m, 48)}</span>${waiting ? this.badge('amber', 'hourglass') : missed ? this.badge('orange', 'replay') : ''}</button>`;
    }).join('');
    return `<div class="row slotted${surprise ? ' is-surprise' : ''}">${this.icon(row.tasks[0]?.icon)}<span class="name"><span>${escape(row.name)}</span><span class="badges">${this.mode(row)}${this.points(row.points)}${this.pointsWait(row)}${this.chrono(row)}${sparkle}</span>${this.routine(row)}<span class="slot-pills">${pills}</span></span><span class="faces">${right}</span></div>`;
  }
  // The deadline of a row: when it is, then the time left once late.
  deadline(row) {
    const now = new Date();
    const deadline = rowDeadline(row, now);
    const label = deadline && deadlineLabel(deadline.at, deadline.due, now, (key, values) => this.t(key, values), this._language || browserLanguage());
    if (!label) return '';
    return `<span class="deadline${label.late ? ' late' : ''}" title="${escape(label.title)}">${svg('hourglass', 14)}${escape(label.text)}</span>`;
  }
  // The speed bonus open on a row, and for a parent the way to start one.
  chrono(row) {
    const now = new Date();
    const chrono = rowChrono(row, now);
    const task = row.tasks.find(t => !t.pending);
    const open = this._access.parent && task;
    if (!chrono) return open ? `<button class="chrono-add" data-action="chrono-open" data-task="${task.id}" aria-label="${escape(this.t('common.on_task', {action: this.t('chrono_launch'), task: row.name}))}" title="${escape(this.t('chrono_launch'))}">${svg('timer', 14)}<b>+</b></button>` : '';
    const left = Math.max(1, Math.ceil((chrono.endsAt - now) / 60000));
    const text = left <= 60 ? this.t('chrono_left', {points: chrono.points, n: left}) : this.t('chrono_until', {points: chrono.points, time: this.clock(chrono.endsAt)});
    const title = this.t('chrono_title', {n: chrono.points, time: this.clock(chrono.endsAt)});
    const inner = `${svg('timer', 14)}${escape(text)}`;
    return open ? `<button class="chrono" data-action="chrono-open" data-task="${task.id}" title="${escape(title)}" aria-label="${escape(`${title} · ${this.t('chrono_launch')}`)}">${inner}</button>`
      : `<span class="chrono" title="${escape(title)}">${inner}</span>`;
  }
  renderChronoSheet(data) {
    const chrono = this._chrono;
    const task = chrono && data.tasks.find(t => t.id === chrono.task);
    if (!task) return '';
    const row = [...data.rows, ...data.routineBlocks.flatMap(block => block.rows)].find(r => r.tasks.some(t => t.id === task.id));
    const running = row && rowChrono(row);
    const live = running?.live ? running : null;
    const busy = this._busy.has(`chrono-${task.id}`) ? 'disabled' : '';
    const choices = (values, current, action, label) => `<div class="chrono-choices">${values.map(value =>
      `<button class="${value === current ? 'on' : ''}" data-action="${action}" data-value="${value}" aria-pressed="${value === current}">${escape(label(value))}</button>`).join('')}</div>`;
    return `<div class="sheet-scrim"><div class="sheet" role="dialog" aria-label="${escape(this.t('chrono_launch'))}">
      <div class="sheet-head"><span class="chrono-icon">${svg('timer', 22)}</span><span class="sheet-for">${escape(this.t('chrono_launch'))}</span>
        <button class="round" data-action="chrono-close" aria-label="${escape(this.t('close'))}">${svg('cross', 16)}</button></div>
      <p class="chrono-help">${escape(this.t('chrono_help', {name: task.name}))}</p>
      ${live ? `<div class="notice chrono-live">${svg('timer', 16)}${escape(this.t('chrono_running', {points: live.points, n: Math.max(1, Math.ceil((live.endsAt - new Date()) / 60000))}))}</div>` : ''}
      <h4>${escape(this.t('chrono_points'))}</h4>${choices(CHRONO_POINTS, chrono.points, 'chrono-points', value => `+${value}`)}
      <h4>${escape(this.t('chrono_minutes'))}</h4>${choices(CHRONO_MINUTES, chrono.minutes, 'chrono-minutes', value => this.t('minutes', {n: value}))}
      <button class="go chrono-go" data-action="chrono-start" ${busy}>${svg('timer', 18)}${escape(this.t('chrono_start', {n: chrono.points, minutes: chrono.minutes}))}</button>
      ${live ? `<button class="more" data-action="chrono-stop" ${busy}>${escape(this.t('chrono_stop'))}</button>` : ''}
      ${this._error ? `<div class="error">${escape(this._error)}</div>` : ''}</div></div>`;
  }
  // The mode of a task shared by several people, under its name.
  // The routine of a step to do now: its name, and how far the child is when
  // the row is one child's.
  routine(row) {
    const step = row.tasks.map(task => task.routine).find(Boolean);
    if (!step) return '';
    const count = row.tasks.length === 1 ? `<span>${escape(this.t('routine_step', {step: step.progress.step, total: step.progress.total}))}</span>` : '';
    return `<span class="routine" title="${escape(this.t('routine_title', {name: step.routine.name, step: step.progress.step, total: step.progress.total}))}">${svg('steps', 14)}<span class="routine-name">${escape(step.routine.name)}</span>${count}</span>`;
  }
  // A routine under way, above the list: each child's progress, then the
  // steps to do now, the same rows as the list.
  renderRoutineBlock(block) {
    const now = new Date();
    const comingNow = block.window === 'upcoming';
    const over = block.window === 'over' && block.children.some(({progress}) => !progress.finished);
    const right = comingNow ? (block.opensAt ? this.t('routine_starts_at', {time: this.clock(block.opensAt)}) : '')
      : !block.endsAt ? '' : this.t(over ? 'routine_ended_at' : 'routine_until', {time: this.clock(block.endsAt)});
    const until = right ? `<span class="rb-until">${escape(right)}</span>` : '';
    const canApprove = this._config.show_approval && this._access.parent;
    // The moment a step is about, only that one: orange once its time is past.
    const pill = (task, item, missed) => {
      const moment = stepMoment(item, task.slots, now);
      if (!moment && !missed) return '';
      const tone = missed ? 'missed' : moment.tone;
      const name = moment ? moment.slot.name || this.slotTime(moment.slot.time) : '';
      const text = tone === 'missed' ? (name ? this.t('routine_moment_missed', {name}) : this.t('routine_missed'))
        : tone === 'late' ? this.t('routine_moment_late', {name}) : name;
      return `<span class="rb-moment ${tone}">${escape(text)}</span>`;
    };
    // A step's face, on the right, to touch: the same ring as on the tasks.
    // A task of several moments says it in its moments: the one open now is
    // ticked, one waiting for a parent shows the clock and is approved by a
    // parent, a later one is pale.
    const stepFace = (task, member, item) => {
      const busy = this._busy.has(task.id);
      const slots = task.slots.length ? memberSlots(task, member).filter(slot => !item?.slot_id || slot.slot_id === item.slot_id) : [];
      if (slots.length && !slots.some(slot => slot.state === 'open')) {
        const waiting = slots.find(slot => slot.state === 'pending');
        if (waiting) {
          const data = `data-task="${task.id}" data-slot="${waiting.index}" data-member="${member.id}" ${busy ? 'disabled' : ''}`;
          const approval = canApprove ? `<button class="icon-btn ok" data-action="slot-approve" ${data} aria-label="${escape(this.t('approve'))}">${svg('check', 18)}</button>
            <button class="icon-btn no" data-action="slot-reject" ${data} aria-label="${escape(this.t('reject'))}">${svg('cross', 16)}</button>` : '';
          return `<span class="slot waiting" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('wait', 'clock')}</span>${approval}`;
        }
        if (slots.some(slot => slot.state === 'upcoming')) return `<span class="slot" style="opacity:.4" title="${escape(member.name)}">${this.face(member, 48)}</span>`;
        if (slots.every(slot => ['done', 'taken'].includes(slot.state))) return `<span class="slot" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('done', 'check')}</span>`;
      }
      if (task.pending) {
        const approval = canApprove ? `<button class="icon-btn ok" data-action="approve" data-task="${task.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('approve'))}">${svg('check', 18)}</button>
          <button class="icon-btn no" data-action="reject" data-task="${task.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('reject'))}">${svg('cross', 16)}</button>` : '';
        return `<span class="slot waiting" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('wait', 'clock')}</span>${approval}`;
      }
      return `<button class="slot tap${busy && this._busy.get(task.id) === member.id ? ' busy' : ''}" data-action="complete" data-task="${task.id}" data-member="${member.id}"
        ${busy ? 'disabled' : ''} aria-label="${escape(this.t('common.on_task', {action: member.name, task: task.name}))}">${this.face(member, 48)}</button>`;
    };
    // A missed step: greyed, a turning arrow on the face that only a parent
    // can touch, until midnight: its moment, or the whole task.
    const missedFace = (task, item, member) => {
      const busy = this._busy.has(task.id);
      const moment = stepMoment(item, task.slots, now);
      const action = moment ? `data-action="slot-catchup" data-slot="${moment.slot.index}"` : 'data-action="complete"';
      const label = this.t('common.on_task', {action: this.t('catch_up'), task: `${member.name} · ${task.name}`});
      return `<button class="slot tap missed" ${action} data-task="${task.id}" data-member="${member.id}" ${canApprove && !busy ? '' : 'disabled'}
        aria-label="${escape(label)}" title="${escape(label)}">${this.face(member, 48)}${this.badge('orange', 'replay')}</button>`;
    };
    // The routine read step by step (the web's block): the steps everyone is
    // done with in one line, then each step with the face of each child.
    const stepRows = comingNow ? null : routineStepRows(block);
    const stepBlock = rows => {
      const folded = rows.some(row => !row.folded) ? rows.filter(row => row.folded) : [];
      const shown = rows.filter(row => !folded.includes(row));
      const faces = rows.flatMap(row => row.faces);
      const done = faces.filter(face => ['done', 'taken'].includes(face.state)).length;
      const missedCount = faces.filter(face => face.state === 'missed').length;
      const taskOf = (member, id) => block.stepsFor(member.id).find(task => task.id === id);
      const faceOf = ({member, step, state}) => {
        if (state === 'open') {
          const task = taskOf(member, step.chore_id);
          return task ? stepFace(task, member, step) : '';
        }
        if (state === 'missed') {
          const entry = block.missed.find(other => other.member.id === member.id && other.step.chore_id === step.chore_id);
          return entry ? missedFace(entry.task, step, member) : '';
        }
        if (state === 'done') return `<span class="slot" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('done', 'check')}</span>`;
        if (state === 'taken') return `<span class="slot taken" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('orange', 'bolt')}</span>`;
        return `<span class="slot later" title="${escape(member.name)}">${this.face(member, 48)}</span>`;
      };
      const line = row => {
        const lead = row.faces.find(face => ['open', 'missed'].includes(face.state));
        const task = lead && (lead.state === 'open' ? taskOf(lead.member, lead.step.chore_id)
          : block.missed.find(other => other.member.id === lead.member.id && other.step.chore_id === lead.step.chore_id)?.task);
        const moment = lead && task ? pill(task, lead.step, lead.state === 'missed') : '';
        const by = block.children.find(({member}) => member.id === row.doneBy)?.member;
        const tags = `${moment}${by ? `<span class="rb-tag late">${svg('bolt', 11)}${escape(this.t('routine_done_by', {name: by.name}))}</span>` : ''}`
          + `${row.faces.every(face => face.state === 'later') ? `<span class="rb-tag">${escape(this.t('routine_later'))}</span>` : ''}`;
        return `<div class="rb-stepline${row.faces.every(face => face.state === 'later') ? ' later' : ''}${lead?.state === 'missed' ? ' missed' : ''}"><span class="rb-stepname"><span class="rb-step">${escape(row.name)}</span>${tags}</span>
          <span class="faces">${row.faces.map(faceOf).join('')}</span></div>`;
      };
      const foldedLine = folded.length ? `<div class="rb-folded"><span class="rb-check">${svg('check', 14)}</span><b>${escape(this.t('routine_folded', {count: folded.length}))}</b>
        <span class="rb-next">${escape(folded.map(row => row.name).join(' · '))}</span></div>` : '';
      const trails = block.children.map(({member, progress}) => {
        const scene = routineScene(progress);
        if (scene.steps.length < 2) return '';
        const cells = [...scene.steps.map((step, i) => `<span class="rt-cell"><span class="rt-rabbit">${i === scene.at ? RABBIT : ''}</span><span class="rt-block ${step.state}">${step.state === 'done' ? svg('check', 14) : i + 1}</span></span>`),
          `<span class="rt-cell"><span class="rt-rabbit">${scene.arrived ? RABBIT : ''}</span><span class="rt-block door${scene.arrived ? ' done' : ''}">${svg('door', 16)}</span></span>`];
        const text = this.t(scene.arrived ? 'routine_trail_arrived' : 'routine_trail_at', {name: member.name, step: scene.waitingFor});
        return `<div class="rb-trail" role="img" aria-label="${escape(text)}"><div class="rt-row">${cells.join('')}</div><div class="rb-next">${escape(text)}</div></div>`;
      }).join('');
      return `<div class="rb-overall"><div class="rb-bar"><i style="width:${faces.length ? Math.round(done * 100 / faces.length) : 0}%"></i></div>
        <span class="rb-count${missedCount ? ' over' : ''}">${escape([this.t('routine_progress', {done, total: faces.length}),
          missedCount && this.t('routine_missed_count', {count: missedCount})].filter(Boolean).join(' · '))}</span></div>${trails}${foldedLine}${shown.map(line).join('')}`;
    };
    const child = ({member, progress, next}) => {
      if (comingNow) {
        if (!progress.total) return '';
        return `<div class="rb-child"><div class="rb-main"><div class="rb-line"><span class="rb-name">${escape(member.name)}</span>
          <span class="rb-count">${escape(this.t('routine_steps', {count: progress.total}))}</span></div>
          ${next ? `<div class="rb-next">${escape(this.t('routine_first', {name: next}))}</div>` : ''}</div></div>`;
      }
      const missed = block.missed.filter(entry => entry.member.id === member.id);
      const behind = Math.max(progress.done, (progress.step || 1) - 1);
      const share = progress.finished ? 100 : progress.total ? Math.round((over ? progress.done : behind) * 100 / progress.total) : 0;
      const status = progress.finished
        ? `<span class="rb-finished">${svg('check', 14)}${escape(this.t('routine_finished'))}</span>`
        : over ? `<span class="rb-count over">${escape(this.t('routine_missed_count', {count: missed.length}))}</span>`
          : `<span class="rb-count">${escape(this.t('routine_at', {step: progress.step || progress.done + 1, total: progress.total}))}</span>`;
      const head = `<div class="rb-line"><span class="rb-name">${escape(member.name)}</span>${status}</div>`;
      const bar = `<div class="rb-bar"><i style="width:${share}%"></i></div>`;
      const steps = block.stepsFor(member.id);
      const item = task => routineItem(progress, task.id);
      const missedLines = missed.map(({task, step}) => `<div class="rb-stepline missed"><span class="rb-stepname"><span class="rb-step">${escape(task.name)}</span>${pill(task, step, true)}</span><span class="faces">${missedFace(task, step, member)}</span></div>`).join('');
      if (steps.length === 1 && !missed.length) {
        const only = steps[0];
        return `<div class="rb-child${progress.finished ? ' finished' : ''}"><div class="rb-main">${head}
          <div class="rb-stepname"><span class="rb-step">${escape(only.name)}</span>${pill(only, item(only), false)}</div>${bar}
          ${!progress.finished && next ? `<div class="rb-next">${escape(this.t('routine_next', {name: next}))}</div>` : ''}</div>
          <span class="faces">${stepFace(only, member, item(only))}</span></div>`;
      }
      if (!steps.length && !missed.length) {
        return `<div class="rb-child${progress.finished ? ' finished' : ''}"><div class="rb-main">${head}
          ${progress.finished ? '' : `<div class="rb-next">${escape(this.t(`routine_waiting_${['approval', 'moment', 'away', 'not_due'].includes(progress.waiting) ? progress.waiting : 'previous'}`))}</div>`}${bar}</div>
          <span class="rb-spacer"></span></div>`;
      }
      return `<div class="rb-child several"><div class="rb-main">${head}${bar}
        ${steps.map(task => `<div class="rb-stepline"><span class="rb-stepname"><span class="rb-step">${escape(task.name)}</span>${pill(task, item(task), false)}</span><span class="faces">${stepFace(task, member, item(task))}</span></div>`).join('')}${missedLines}</div></div>`;
    };
    // Nothing left to tick: one line, its colour saying how it stands. A touch
    // opens it, to approve or catch steps up.
    const stateOf = (task, member, item) => {
      const slots = task.slots.length ? memberSlots(task, member).filter(slot => !item?.slot_id || slot.slot_id === item.slot_id) : [];
      if (slots.length) return !slots.some(slot => slot.state === 'open') && slots.some(slot => slot.state === 'pending') ? 'pending' : 'todo';
      return task.pending ? 'pending' : 'todo';
    };
    const settled = comingNow ? null : settledRoutine(block.children.map(({member, progress}) => ({
      finished: progress.finished,
      missed: block.missed.filter(entry => entry.member.id === member.id).length,
      states: block.stepsFor(member.id).map(task => stateOf(task, member, routineItem(progress, task.id)))})));
    const opened = this._routineOpen.has(block.routine.id);
    const name = escape(block.routine.name);
    if (settled && !opened) {
      const summary = [settled.missed && this.t('routine_missed_count', {count: settled.missed}),
        settled.pending && this.t('routine_to_approve', {count: settled.pending})].filter(Boolean).join(' · ') || this.t('routine_finished');
      return `<button class="routine-block settled ${settled.tone}" data-action="routine-fold" data-routine="${block.routine.id}" aria-expanded="false"
        aria-label="${escape(this.t('routine_label_settled', {name: block.routine.name}))}">${this.icon(block.routine.icon, 30) || svg('steps', 20)}<span class="rb-title">${name}</span>
        <span class="rb-until">${escape(summary)}</span>${svg('chevron', 18)}</button>`;
    }
    const fold = settled ? `<button class="rb-fold" data-action="routine-fold" data-routine="${block.routine.id}" aria-expanded="true"
      aria-label="${escape(this.t('routine_collapse', {name: block.routine.name}))}">${svg('chevron', 18)}</button>` : '';
    const kind = comingNow ? ' coming' : settled ? ` ${settled.tone}` : over ? ' over' : '';
    return `<div class="routine-block${kind}" role="group" aria-label="${escape(this.t(comingNow ? 'routine_label_coming' : 'routine_label', {name: block.routine.name}))}">
      <div class="rb-head">${this.icon(block.routine.icon, 30) || svg('steps', 20)}<span class="rb-title">${name}</span>${until}${fold}</div>
      ${stepRows ? stepBlock(stepRows) : block.children.map(child).join('')}</div>`;
  }
  // A project under way: how far it got, its deadline, and the tasks to do
  // now with the faces of who they are for, to touch to tick them.
  renderProjectBlock({project, open, tasks}) {
    const share = project.total ? Math.round(project.done * 100 / project.total) : 0;
    const date = project.due_on ? new Date(`${project.due_on}T12:00:00`).toLocaleDateString(this._language || browserLanguage(), {weekday: 'long', day: 'numeric', month: 'long'}) : '';
    const due = date ? `<div class="rb-next">${escape(this.t(project.late ? 'project_late' : 'project_due', {date}))}</div>` : '';
    const bonus = project.bonus > 0 ? `<span class="rb-until">+${project.bonus}</span>` : '';
    const canApprove = this._config.show_approval && this._access.parent;
    // A task of the list, on the right the faces to touch, as a routine step:
    // one waiting for a parent shows the clock. A task filtered out of the
    // list keeps its line, with its faces to look at only.
    const faces = (row, task) => {
      if (!row) return task.members.map(m => this.face(m, 32)).join('');
      const busy = this._busy.has(row.id);
      if (row.pending) {
        const member = row.completedBy || row.members[0];
        const approval = canApprove ? `<button class="icon-btn ok" data-action="approve" data-task="${row.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('approve'))}">${svg('check', 18)}</button>
          <button class="icon-btn no" data-action="reject" data-task="${row.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('reject'))}">${svg('cross', 16)}</button>` : '';
        return member ? `<span class="slot waiting" title="${escape(member.name)}">${this.face(member, 48)}${this.badge('wait', 'clock')}</span>${approval}` : approval;
      }
      return row.members.map(member => `<button class="slot tap${busy && this._busy.get(row.id) === member.id ? ' busy' : ''}" data-action="complete" data-task="${row.id}" data-member="${member.id}"
        ${busy ? 'disabled' : ''} aria-label="${escape(this.t('common.on_task', {action: member.name, task: row.name}))}">${this.face(member, 48)}</button>`).join('');
    };
    const lines = open.length ? open.map(task => `<div class="rb-stepline"><span class="rb-step">${escape(task.name)}</span>
      <span class="faces">${faces(tasks.find(row => row.id === task.chore_id), task)}</span></div>`).join('')
      : `<div class="rb-next">${escape(this.t('project_waiting'))}</div>`;
    // As a routine: folded on its own once nothing is left to tick, and the
    // chevron folds or opens it by hand at any time.
    const settled = settledProject(open.map(task => tasks.find(row => row.id === task.chore_id)?.pending ? 'pending' : 'todo'));
    const folded = this._projectOpen.has(project.id) ? !this._projectOpen.get(project.id) : Boolean(settled);
    if (folded) {
      const summary = settled?.pending ? this.t('routine_to_approve', {count: settled.pending}) : this.t('project_progress', {done: project.done, total: project.total});
      return `<button class="routine-block settled project ${settled ? settled.tone : (project.late ? 'orange' : 'green')}" data-action="project-fold" data-project="${project.id}" aria-expanded="false"
        aria-label="${escape(this.t('project_label_folded', {name: project.name}))}">${this.icon(project.icon, 30) || svg('steps', 20)}<span class="rb-title">${escape(project.name)}</span>
        <span class="rb-until">${escape(summary)}</span>${svg('chevron', 18)}</button>`;
    }
    const fold = `<button class="rb-fold" data-action="project-fold" data-project="${project.id}" aria-expanded="true"
      aria-label="${escape(this.t('project_collapse', {name: project.name}))}">${svg('chevron', 18)}</button>`;
    return `<div class="routine-block project${project.late ? ' over' : ''}" role="group" aria-label="${escape(this.t('project_label', {name: project.name}))}">
      <div class="rb-head">${this.icon(project.icon, 30) || svg('steps', 20)}<span class="rb-title">${escape(project.name)}</span>${bonus}
      <span class="rb-count">${escape(this.t('project_progress', {done: project.done, total: project.total}))}</span>${fold}</div>
      <div class="rb-bar"><i style="width:${share}%"></i></div>${due}<div class="rb-main">${lines}</div></div>`;
  }
  mode(row) {
    if (!row.mode) return '';
    const symbol = {each: 'people', first: 'bolt', one: 'person'}[row.mode];
    // Le symbole seul ; le nom du mode reste en info-bulle et pour les lecteurs d'écran.
    const label = escape(this.t(`common.mode_${row.mode}`));
    return `<span class="mode ${row.mode}" role="img" title="${label}" aria-label="${label}">${svg(symbol, 18)}</span>`;
  }
  renderTask(row) {
    if (row.slotted) return this.renderSlotted(row);
    const busy = row.tasks.find(task => this._busy.has(task.id));
    const flash = row.tasks.map(task => this._flash.get(task.id)).find(Boolean);
    let right;
    if (flash) right = `<span class="flash">${escape(flash)}</span>`;
    else {
      const approval = task => this._config.show_approval && this._access.parent ? `
        <button class="icon-btn ok" data-action="approve" data-task="${task.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('approve'))}">${svg('check', 18)}</button>
        <button class="icon-btn no" data-action="reject" data-task="${task.id}" ${busy ? 'disabled' : ''} aria-label="${escape(this.t('reject'))}">${svg('cross', 16)}</button>` : '';
      right = row.slots.map(({member: m, task, state}) => {
        if (state === 'pending') return `<span class="slot waiting" title="${escape(m.name)}">${this.face(m, 48)}${this.badge('wait', 'clock')}</span>${approval(task)}`;
        if (state === 'done') return `<span class="slot" title="${escape(m.name)}">${this.face(m, 48)}${this.badge('done', 'check')}</span>`;
        return `<button class="slot tap${busy && this._busy.get(busy.id) === m.id ? ' busy' : ''}" data-action="complete" data-task="${task.id}" data-member="${m.id}"
          ${busy ? 'disabled' : ''} aria-label="${escape(this.t('common.on_task', {action: m.name, task: row.name}))}">${this.face(m, 48)}</button>`;
      }).join('') + (row.unknownPending ? approval(row.unknownPending) : '');
    }
    const waiting = row.pending ? `<span class="hourglass">${svg('hourglass', 18, this.t('pending'))}</span>` : '';
    const surprise = row.tasks.find(task => task.surprise);
    const sparkle = surprise ? `<span class="surprise" title="${escape(this.t('surprise', {n: surprise.surprise}))}">${svg('sparkle', 14)}+${surprise.surprise}</span>` : '';
    return `<div class="row${row.pending ? ' is-pending' : ''}${surprise ? ' is-surprise' : ''}">${this.icon(row.tasks[0]?.icon)}<span class="name"><span>${escape(row.name)}</span><span class="badges">${this.mode(row)}${this.points(row.points)}${this.pointsWait(row)}${this.chrono(row)}${sparkle}</span>${this.routine(row)}${this.deadline(row)}</span>${waiting}<span class="faces">${right}</span></div>`;
  }
  renderDone(row) {
    const faces = row.items.map(item => `<span class="slot" title="${escape(item.member.name)}">${this.face(item.member, 40)}${this.badge('done', 'check')}</span>`).join('');
    const surprise = this._data?.surprise;
    const bonus = row.items.some(item => isSurpriseTask(surprise, {id: item.task_id})) ? surprise.points : 0;
    const sparkle = bonus ? `<span class="surprise" title="${escape(this.t('surprise', {n: bonus}))}">${svg('sparkle', 14)}+${bonus}</span>` : '';
    return `<div class="row small${bonus ? ' is-surprise' : ''}"><span class="name muted"><span>${escape(row.name)}</span>${this.mode(row)}</span>${this.points(row.points, true)}${sparkle}<span class="faces">${faces}</span></div>`;
  }
  renderReward(reward, members, requests) {
    const period = reward.quota_count > 0 && reward.quota_period ? `<span class="sub">${escape(this.t(reward.quota_period, {n: reward.quota_count}))}</span>` : '';
    const slots = members.map(m => {
      const request = requests.find(item => item.reward_id === reward.id && item.user_id === m.id);
      if (request) {
        const busy = this._busy.has(`request-${request.redemption_id}`) ? 'disabled' : '';
        const buttons = this._access.parent ? `
          <button class="icon-btn ok" data-action="approve-request" data-request="${request.redemption_id}" ${busy} aria-label="${escape(this.t('common.on_task', {action: this.t('approve'), task: `${m.name} · ${reward.name}`}))}">${svg('check', 18)}</button>
          <button class="icon-btn no" data-action="reject-request" data-request="${request.redemption_id}" ${busy} aria-label="${escape(this.t('common.on_task', {action: this.t('reject'), task: `${m.name} · ${reward.name}`}))}">${svg('cross', 16)}</button>` : '';
        return `<span class="slot waiting" title="${escape(this.t('common.on_task', {action: m.name, task: this.t('request_pending')}))}">${this.face(m, 44)}${this.badge('wait', 'hourglass')}</span>${buttons}`;
      }
      const state = rewardState(reward, m);
      const key = `reward-${reward.id}-${m.id}`;
      if (state.kind === 'quota') {
        const time = state.resetsAt ? this.duration(state.resetsAt) : '';
        return `<span class="slot off" title="${escape(this.t('common.on_task', {action: m.name, task: this.t('quota', {time})}))}">${this.face(m, 44, ' grey')}${this.badge('gray', 'clock', time)}</span>`;
      }
      if (state.kind === 'points') {
        return `<span class="slot off" title="${escape(this.t('common.on_task', {action: m.name, task: this.t('missing', {n: state.missing})}))}">${this.face(m, 44, ' grey')}${this.badge('gray', 'lock', `−${state.missing}`)}</span>`;
      }
      const content = `${this.face(m, 44)}${this.badge('gift', 'gift')}`;
      return this._config.allow_redeem
        ? `<button class="slot tap${this._armed === key ? ' armed' : ''}" data-action="redeem" data-reward="${reward.id}" data-member="${m.id}" ${this._busy.has(key) ? 'disabled' : ''}
            aria-label="${escape(this.t('common.on_task', {action: m.name, task: `${this._armed === key ? this.t('confirm') : this.t('available')} ${reward.name}`}))}">${content}</button>`
        : `<span class="slot" title="${escape(m.name)}">${content}</span>`;
    }).join('');
    const flash = members.map(m => this._flash.get(`reward-${reward.id}-${m.id}`)).find(Boolean);
    const armed = flash ? `<span class="sub armed-text">${escape(flash)}</span>`
      : members.some(m => this._armed === `reward-${reward.id}-${m.id}`) ? `<span class="sub armed-text">${escape(this.t('confirm'))}</span>` : period;
    return `<div class="row">${this.icon(reward.icon)}<span class="name"><span>${escape(reward.name)}</span>${armed}</span>${this.points(reward.points_cost, false, true)}<span class="faces">${slots}</span></div>`;
  }
  // Today's bonuses and penalties of a member, from the newest points changes.
  todayAdjustments(ledger, member, now = new Date()) {
    const today = ledger.filter(entry => entry.user_id === member.id && sameDay(new Date(entry.created_at), now));
    const sum = action => today.filter(entry => entry.action === action).reduce((total, entry) => total + Math.abs(Number(entry.points) || 0), 0);
    return {bonus: sum('bonus'), penalty: sum('penalty')};
  }
  renderBonusTiles(members, ledger) {
    return `<div class="kids">${members.map(m => {
      const {bonus, penalty} = this.todayAdjustments(ledger, m);
      const today = [bonus ? `<span class="mini plus">${escape(this.t('today_bonus', {n: bonus}))}</span>` : '',
        penalty ? `<span class="mini minus">${escape(this.t('today_penalty', {n: penalty}))}</span>` : ''].join('');
      return `<div class="kid"><div class="kid-top">${this.face(m, 52)}<div><b>${escape(m.name)}</b>${today ? `<div class="kid-today">${today}</div>` : ''}</div></div>
        <div class="kid-acts">
          <button class="act plus" data-action="adjust-open" data-member="${m.id}" data-tab="bonus" aria-label="${escape(this.t('common.on_task', {action: this.t('bonus'), task: m.name}))}">${svg('plus', 16)}${escape(this.t('bonus'))}</button>
          <button class="act minus" data-action="adjust-open" data-member="${m.id}" data-tab="penalty" aria-label="${escape(this.t('common.on_task', {action: this.t('penalty'), task: m.name}))}">${svg('minus', 16)}${escape(this.t('penalty'))}</button>
        </div></div>`;
    }).join('')}</div>`;
  }
  // The icon, colour and amount of a points history row.
  historyLook(entry) {
    const points = Math.abs(Number(entry.points) || 0);
    return {
      task: {icon: 'check', cls: 'task', text: `+${points}`},
      undo: {icon: 'replay', cls: 'undo', text: `−${points}`},
      game: {icon: 'cap', cls: 'game', text: `+${points}`},
      bonus: {icon: 'plus', cls: 'plus', text: `+${points}`},
      penalty: {icon: 'minus', cls: 'minus', text: `−${points}`},
      redeem: {icon: 'gift', cls: 'gift', text: `−${points}`},
      missed: {icon: 'cross', cls: 'missed', text: ''},
    }[entry.action] || {icon: 'replay', cls: 'undo', text: `−${points}`};
  }
  historyName(entry) {
    return entry.name || entry.reason || this.t(`family.history_kind.${entry.action}`);
  }
  historySub(entry, withName) {
    const by = entry.created_by_name && entry.created_by !== entry.user_id && entry.action !== 'task' ? this.t('history_by', {name: entry.created_by_name}) : '';
    return [withName ? entry.user_name : '', this.t(`family.history_kind.${entry.action}`), by].filter(Boolean).join(' · ');
  }
  clock(date) {
    return wallClock(date).toLocaleTimeString(this._language || browserLanguage(), {hour: 'numeric', minute: '2-digit'});
  }
  // The card's own short history: the newest changes, each opening its member's window.
  renderLedger(ledger, members) {
    if (!ledger.length) return `<div class="empty-text">${escape(this.t('history_empty'))}</div>`;
    return `<div class="ledger">${ledger.slice(0, 5).map(entry => {
      const member = members.find(m => m.id === entry.user_id);
      const look = this.historyLook(entry);
      return `<button class="lrow" data-action="sheet-history" data-member="${entry.user_id}">
        <span class="slot">${member ? this.face(member, 38) : ''}<span class="badge kind ${look.cls}">${svg(look.icon, 10)}</span></span>
        <span class="lname"><span>${escape(this.historyName(entry))}</span><small>${escape(this.historySub(entry, true))}</small></span>
        <span class="amount ${look.cls}">${escape(look.text)}</span><span class="when">${escape(this.clock(new Date(entry.created_at)))}</span></button>`;
    }).join('')}</div>`;
  }
  // The member window, over the card like the rank details.
  renderSheet(data) {
    const sheet = this._sheet;
    const member = sheet && data.members.find(m => m.id === sheet.member);
    if (!member) return '';
    const adjust = sheet.kind === 'adjust';
    const menu = adjust
      ? `<button class="round" data-action="adjust-back" aria-label="${escape(this.t('back'))}">${svg('left', 18)}</button>${this.face(member, 34)}<span class="sheet-for">${escape(this.t('adjust_for', {name: member.name}))}</span>`
      : `<div class="menu" role="group">${data.members.map(m => `<button class="who${m.id === member.id ? ' on' : ''}" data-action="sheet-member" data-member="${m.id}" aria-pressed="${m.id === member.id}">${this.face(m, 34)}<span>${escape(m.name)}</span></button>`).join('')}</div><span class="grow"></span>`;
    // Always offered in the history: the same server gives the history and the bonuses.
    const games = `<button class="round games" data-action="games-open" data-member="${member.id}" aria-label="${escape(this.t('games_of', {name: member.name}))}"${this._busy.has(`games-${member.id}`) ? ' disabled' : ''}>${svg('gamepad', 24)}</button>`;
    const tools = adjust ? '' : games;
    const adjustTool = sheet.kind === 'history'
      ? `<button class="round adj" data-action="adjust-open" data-member="${member.id}" data-tab="bonus" aria-label="${escape(this.t('adjust_open', {name: member.name}))}">${svg('plusminus', 22)}</button>` : '';
    const body = sheet.kind === 'history' ? this.renderHistorySheet(data, member)
      : sheet.kind === 'rewards' ? this.renderRewardsSheet(data, member) : this.renderAdjustSheet(data, member);
    return `<div class="sheet-scrim"><div class="sheet" role="dialog" aria-label="${escape(member.name)}">
      <div class="sheet-head">${menu}${tools}${adjustTool}<button class="round" data-action="sheet-close" aria-label="${escape(this.t('close'))}">${svg('cross', 16)}</button></div>
      ${body}${this._error ? `<div class="error">${escape(this._error)}</div>` : ''}</div></div>`;
  }
  // The button that counts a task missed in the last days as done: for a parent only.
  lateButton(entry, member, now) {
    if (entry.action !== 'missed' || !entry.task_id || !parentAccess(this._hass).parent) return '';
    if (now - new Date(entry.created_at) >= LATE_DAYS * 86400000) return '';
    const busy = this._busy.has(`late-${entry.id}`) ? 'disabled' : '';
    const label = this.t('common.on_task', {action: this.t('validate_late'), task: this.historyName(entry)});
    return `<button class="catchup" data-action="validate-missed" data-task="${entry.task_id}" data-entry="${entry.id}" data-member="${member.id}" ${busy} aria-label="${escape(label)}">${svg('check', 15)}${escape(this.t('validate_late'))}</button>`;
  }
  renderHistorySheet(data, member) {
    const sheet = this._sheet;
    const loaded = this._history.get(member.id);
    // A points change while the window is open (a task ticked elsewhere): load again.
    if (loaded && !loaded.loading && loaded.seen !== `${member.earned}/${member.points}`) queueMicrotask(() => this.loadHistory(member.id));
    const {place, tied} = this._config.show_points ? podiumPlace(data.podium, member) : {place: null, tied: []};
    const tie = place && tied.length ? `<span class="tie">${svg('crown', 16)}${escape(this.t(`tie_${place}`, {names: tied.map(m => m.name).join(', ')}))}</span>` : '';
    const filters = ['all', 'task', 'game', 'bonus', 'reward'].map(f => `<button class="filter${sheet.filter === f ? ' on' : ''}" data-action="sheet-filter" data-filter="${f}" aria-pressed="${sheet.filter === f}">${escape(this.t(`filter_${f}`))}</button>`).join('');
    const entries = (loaded?.entries || []).filter(entry => sheet.filter === 'all' || historyKind(entry) === sheet.filter);
    const now = new Date();
    const wall = wallClock(now);
    const yesterday = fromWallClock(new Date(wall.getFullYear(), wall.getMonth(), wall.getDate() - 1, 12));
    const dayName = day => sameDay(day, now) ? this.t('day_today') : sameDay(day, yesterday) ? this.t('day_yesterday')
      : wallClock(day).toLocaleDateString(this._language || browserLanguage(), {weekday: 'long', day: 'numeric', month: 'long'});
    const days = historyDays(entries).map(day => `<div class="day"><span>${escape(dayName(day.day))}</span>${day.earned ? `<span class="${day.earned < 0 ? 'down' : ''}">${escape(this.t('day_earned', {count: Math.abs(day.earned), sign: day.earned < 0 ? '−' : '+'}))}</span>` : ''}</div>
      ${day.entries.map(entry => {
        const look = this.historyLook(entry);
        return `<div class="hrow"><span class="hic ${look.cls}">${svg(look.icon, 18)}</span><span class="lname"><span>${escape(this.historyName(entry))}</span><small>${escape([this.historySub(entry, false), this.clock(new Date(entry.created_at))].join(' · '))}</small></span>
          ${this.lateButton(entry, member, now)}
          <span class="amount ${look.cls}">${escape(look.text)}${entry.action === 'redeem' ? `<small>${escape(this.t('on_balance'))}</small>` : ''}</span></div>`;
      }).join('')}`).join('');
    const status = !loaded || (loaded.loading && !loaded.entries.length) ? this.t('history_loading')
      : loaded.error && !loaded.entries.length ? loaded.error : !entries.length ? this.t('history_empty') : '';
    return `${sheet.notice ? `<div class="notice">${svg('check', 16)}${escape(sheet.notice)}</div>` : ''}${tie}
      <h3>${escape(this.t('history_title'))}</h3>
      <div class="tiles"><div class="tile earned"><b>${podiumScore(member)}</b><small>${escape(this.t('history_earned'))}</small></div>
        <div class="tile spend"><b>${svg('star', 18)}${member.points}</b><small>${escape(this.t('history_spend'))}</small></div></div>
      <div class="filters">${filters}</div>
      ${days}${status ? `<div class="empty-text">${escape(status)}</div>` : ''}
      ${loaded?.more ? `<button class="more" data-action="history-more" ${loaded.loading ? 'disabled' : ''}>${escape(this.t('history_more'))}</button>` : ''}`;
  }
  renderRewardsSheet(data, member) {
    const rows = data.rewards.map(reward => {
      const request = data.requests.find(item => item.reward_id === reward.id && item.user_id === member.id);
      const state = rewardState(reward, member);
      const key = `reward-${reward.id}-${member.id}`;
      const cost = this.points(reward.points_cost, false, true);
      const flash = this._flash.get(key);
      if (request) {
        const busy = this._busy.has(`request-${request.redemption_id}`) ? 'disabled' : '';
        const buttons = this._access.parent ? `
          <button class="icon-btn ok" data-action="approve-request" data-request="${request.redemption_id}" ${busy} aria-label="${escape(this.t('approve'))}">${svg('check', 18)}</button>
          <button class="icon-btn no" data-action="reject-request" data-request="${request.redemption_id}" ${busy} aria-label="${escape(this.t('reject'))}">${svg('cross', 16)}</button>` : `<span class="wait">${svg('hourglass', 13)}${escape(this.t('request_pending'))}</span>`;
        return {now: true, html: `<div class="rw"><span class="ric req">${this.icon(reward.icon, 30) || svg('gift', 20)}</span><span class="lname"><span>${escape(reward.name)}</span>${this._access.parent ? `<small>${escape(this.t('request_pending'))}</small>` : ''}</span>${cost}${buttons}</div>`};
      }
      if (state.kind === 'available') {
        const armed = this._armed === key;
        const action = this._config.allow_redeem
          ? `<button class="go-btn${armed ? ' armed' : ''}" data-action="redeem" data-reward="${reward.id}" data-member="${member.id}" ${this._busy.has(key) ? 'disabled' : ''}>${escape(armed ? this.t('sure') : this.t('available'))}</button>`
          : `<span class="ready">${escape(this.t('reward_ready'))}</span>`;
        const sub = flash || (armed ? this.t('confirm') : '');
        return {now: true, html: `<div class="rw${armed ? ' armed' : ''}"><span class="ric">${this.icon(reward.icon, 30) || svg('gift', 20)}</span><span class="lname"><span>${escape(reward.name)}</span>${sub ? `<small class="armed-text">${escape(sub)}</small>` : ''}</span>${cost}${action}</div>`};
      }
      if (state.kind === 'points') {
        const pct = Math.max(0, Math.min(100, Math.round(100 * member.points / Math.max(1, reward.points_cost))));
        return {now: false, html: `<div class="rw"><span class="ric off">${svg('lock', 18)}</span><span class="lname"><span>${escape(reward.name)}</span><small>${escape(this.t('missing_short', {count: state.missing}))}</small><span class="mini-gauge"><i style="width:${pct}%"></i></span></span>${cost}</div>`};
      }
      return {now: false, html: `<div class="rw"><span class="ric off">${svg('clock', 18)}</span><span class="lname"><span>${escape(reward.name)}</span><small>${escape(this.t('quota_back', {time: state.resetsAt ? this.duration(state.resetsAt) : ''}))}</small></span>${cost}</div>`};
    });
    const group = (title, icon, kind, items) => items.length ? `<div class="day ${kind}"><span>${svg(icon, 13)}${escape(title)}</span></div>${items.map(item => item.html).join('')}` : '';
    return `<div class="hero">${svg('star', 24)}<b>${member.points}</b><span>${escape(this.t('to_spend_big'))}</span></div>
      ${rows.length ? group(this.t('rewards_now'), 'check', 'now', rows.filter(r => r.now)) + group(this.t('rewards_later'), 'lock', 'later', rows.filter(r => !r.now)) : `<div class="empty-text">${escape(this.t('rewards_none'))}</div>`}`;
  }
  renderAdjustSheet(data, member) {
    const sheet = this._sheet;
    const sign = sheet.tab === 'penalty' ? -1 : 1;
    const presets = data.presets.filter(p => Math.sign(p.points) === sign);
    const chosen = presets.find(p => p.id === sheet.preset);
    const amount = chosen ? Math.abs(chosen.points) : sheet.amount;
    const tabs = ['bonus', 'penalty'].map(tab => `<button class="${sheet.tab === tab ? 'on ' : ''}${tab}" data-action="adjust-tab" data-tab="${tab}" aria-pressed="${sheet.tab === tab}">${svg(tab === 'bonus' ? 'plus' : 'minus', 16)}${escape(this.t(tab))}</button>`).join('');
    const tiles = presets.map(p => `<button class="ptile${p.id === sheet.preset ? ' on' : ''}" data-action="adjust-preset" data-preset="${p.id}" aria-pressed="${p.id === sheet.preset}">
      ${p.id === sheet.preset ? `<span class="tick">${svg('check', 12)}</span>` : ''}<b>${p.points > 0 ? '+' : '−'}${Math.abs(p.points)}</b><span>${escape(p.name)}</span></button>`).join('');
    const effect = amount ? adjustEffect(member, sign, amount) : null;
    const busy = this._busy.has(`adjust-${member.id}`);
    const go = amount ? this.t(sign > 0 ? 'give' : 'take', {count: amount, name: member.name}) : this.t(sign > 0 ? 'choose_bonus' : 'choose_penalty');
    return `<div class="seg ${sheet.tab}">${tabs}</div>
      ${tiles ? `<div class="ptiles">${tiles}</div>` : ''}
      <div class="other"><div class="other-top"><span>${escape(this.t('other_amount'))}</span>
        <span class="stepper"><button data-action="adjust-step" data-step="-1" ${sheet.amount ? '' : 'disabled'} aria-label="${escape(this.t('less'))}">${svg('minus', 16)}</button><span class="${!chosen && sheet.amount ? 'set' : ''}">${chosen ? 0 : sheet.amount}</span><button data-action="adjust-step" data-step="1" aria-label="${escape(this.t('more'))}">${svg('plus', 16)}</button></span></div>
        <label class="field">${escape(this.t('reason'))}<input type="text" data-field="reason" maxlength="200" value="${escape(sheet.reason || '')}"></label></div>
      ${effect ? `<div class="effect"><div>${escape(this.t('effect_earned', {from: effect.earnedFrom, to: effect.earnedTo}))}</div><div>${escape(this.t('effect_spend', {from: effect.pointsFrom, to: effect.pointsTo}))}</div></div>` : ''}
      <button class="go ${sheet.tab}" data-action="adjust-go" ${amount && !busy ? '' : 'disabled'}>${svg(sign > 0 ? 'plus' : 'minus', 18)}${escape(go)}</button>
      ${sign < 0 ? `<p class="foot">${escape(this.t('floor_note'))}</p>` : ''}`;
  }
  // The tasks the labels filter keeps off the card, named, so that a task seen
  // on the web and missing here is explained.
  renderHiddenByLabels(names) {
    if (!names?.length) return '';
    const list = [...new Set(names)];
    return `<div class="hidden-labels" title="${escape(list.join(', '))}">${escape(this.t('hidden_by_labels', {count: list.length, names: list.join(', ')}))}</div>`;
  }

  renderParentButton() {
    const access = this._access;
    if (!access.guarded || access.account) return '';
    const label = access.unlocked ? this.t('parent_close', {time: this.duration(access.until)}) : this.t('parent_open');
    return `<button class="parent-btn${access.unlocked ? ' open' : ''}" data-action="parent" ${this._busy.has('parent') ? 'disabled' : ''}
      aria-label="${escape(label)}" title="${escape(label)}">${svg(access.unlocked ? 'unlock' : 'lock', 18)}${access.unlocked ? `<span>${escape(this.duration(access.until))}</span>` : ''}</button>`;
  }
  renderPinPad() {
    if (this._pin === null) return '';
    const busy = this._busy.has('parent') ? 'disabled' : '';
    const dots = [0, 1, 2, 3].map(i => `<span class="dot${i < this._pin.length ? ' full' : ''}"></span>`).join('');
    const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9'].map(d => `<button class="key" data-action="pin-digit" data-digit="${d}" ${busy}>${d}</button>`).join('');
    const message = this._pinError || (this._access.hasPin ? this.t('pin_prompt') : this.t('pin_missing'));
    return `<div class="pin-pad" role="dialog" aria-label="${escape(this.t('parent_open'))}">
      <div class="pin-title">${svg('lock', 18)}${escape(this.t('parent_mode'))}</div>
      <div class="dots" aria-hidden="true">${dots}</div>
      <div class="pin-message${this._pinError ? ' error-text' : ''}" role="status">${escape(message)}</div>
      <div class="keys">${keys}
        <button class="key small" data-action="pin-cancel">${escape(this.t('cancel'))}</button>
        <button class="key" data-action="pin-digit" data-digit="0" ${busy}>0</button>
        <button class="key small" data-action="pin-back" aria-label="${escape(this.t('erase'))}" ${this._pin ? '' : 'disabled'}>${svg('back', 22)}</button>
      </div></div>`;
  }
  render() {
    if (!this._config || !this._hass) return;
    const data = this._data = boardData(this._hass, this._config);
    this._access = parentAccess(this._hass);
    // Parent mode closes by itself; show the board locked again on time.
    clearTimeout(this._lockTimer);
    if (this._access.until) this._lockTimer = setTimeout(() => this.render(), Math.max(0, this._access.until - new Date()) + 500);
    const title = this._config.title ?? (this._config.due === 'today' ? this.t('today') : this.t('all'));
    const empty = data.members.length ? (this._config.due === 'today' ? this.t('allDone') : this.t('noTasks')) : this.t('noMembers');
    const rewards = this._config.show_rewards && data.members.length ? data.rewards : [];
    const done = this._config.show_done ? data.doneRows : [];
    // Bonuses and penalties are for parents: on the tablet, only in parent mode.
    const bonus = this._config.show_bonus && this._access.parent && data.adjustable && data.members.length;
    const now = new Date();
    // Keep what is being typed (the reason of a bonus) across a redraw.
    const active = this.shadowRoot.activeElement;
    const typing = active?.dataset?.field ? {field: active.dataset.field, start: active.selectionStart, end: active.selectionEnd} : null;
    this.shadowRoot.innerHTML = `<style>
      :host { --hp-violet: #5B4FE0; --hp-green: #23934F; --hp-green-text: #1D6B3B; --hp-red: #B42318; --hp-carrot: #E8590C; --hp-carrot-text: #B4470F; --hp-gold: #F5B400; --hp-gold-text: #7A5200;
        --dt-ring: var(--hp-violet); --dt-gold: var(--hp-gold); --dt-blue: #3b6fd8; --dt-green: var(--hp-green); --dt-line: var(--divider-color, rgba(127,127,127,.2)); }
      ha-card { padding: 20px 20px 12px; }
      .face { border-radius: 50%; object-fit: cover; display: block; flex: none; }
      .initial { display: grid; place-items: center; background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 700; }
      .face.grey { filter: grayscale(1); opacity: .35; }
      .face.away { filter: grayscale(1); opacity: .45; }
      .away-pin { position: absolute; left: -6px; top: -4px; width: 24px; height: 24px; box-sizing: border-box; border-radius: 50%;
        background: #8e8a99; color: #fff; border: 2px solid var(--card-background-color, #fff); display: flex; align-items: center; justify-content: center; }
      .face.empty { border: 2px dashed var(--dt-line); box-sizing: border-box; }
      .face.leader { box-shadow: 0 0 0 3px var(--card-background-color, #fff), 0 0 0 5px var(--dt-gold); }
      .podium { display: flex; justify-content: center; align-items: flex-end; gap: 10px; margin: 4px 0 24px; }
      .podium-col { flex: 0 1 150px; display: flex; flex-direction: column; align-items: center; min-width: 0; }
      .podium-col.rank1 { flex-basis: 170px; }
      .steps1 .podium-col.rank1 { flex-basis: 220px; }
      .steps2 .podium-col { flex-basis: 170px; }
      .podium-faces { display: flex; gap: 10px; justify-content: center; }
      .podium-member { display: flex; flex-direction: column; align-items: center; }
      .crown { line-height: 0; margin-bottom: 2px; }
      .podium-face { position: relative; line-height: 0; }
      .coin { position: absolute; right: -10px; bottom: -4px; display: inline-flex; align-items: center; gap: 2px; padding: 2px 7px 2px 5px; border-radius: 999px;
        background: #fff4cc; color: var(--hp-gold-text); font-size: 13px; font-weight: 800; line-height: 1.2; border: 2px solid var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0,0,0,.15); }
      .coin svg { color: var(--dt-gold); }
      .hold { position: absolute; right: -6px; top: -4px; display: inline-flex; align-items: center; gap: 2px; height: 22px; min-width: 22px; box-sizing: border-box; padding: 0 6px 0 4px;
        border-radius: 11px; background: #F59E0B; color: #fff; font-size: 12px; font-weight: 700; line-height: 1; border: 2px solid var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0,0,0,.15); }
      .podium-name { margin-top: 6px; font-weight: 700; font-size: 16px; display: flex; align-items: center; gap: 6px; }
      .step { width: 100%; margin-top: 10px; border-radius: 14px 14px 0 0; display: flex; flex-direction: column; align-items: center; justify-content: center; font-weight: 800; }
      .step .score { font-size: 24px; line-height: 1; }
      .step .unit { font-size: 11px; font-weight: 700; opacity: .75; }
      .rank1 .step { height: 92px; background: rgba(245,180,0,.16); color: var(--hp-gold-text); } .rank1 .step .score { font-size: 26px; }
      .rank2 .step { height: 64px; background: rgba(59,111,216,.12); color: var(--dt-blue); }
      .rank3 .step { height: 48px; background: rgba(160,110,70,.14); color: #8a6f57; } .rank3 .step .score { font-size: 18px; }
      section { margin-bottom: 20px; }
      .head { display: flex; align-items: center; gap: 10px; padding-bottom: 10px; border-bottom: 2px solid var(--dt-line); }
      .head.todo { border-color: var(--dt-blue); } .head.done { border-color: var(--dt-green); } .head.gift { border-color: var(--hp-gold-text); }
      .head h2 { margin: 0; font-size: 17px; font-weight: 700; }
      .head-icon { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; flex: none; }
      .head-icon.todo { background: rgba(59,111,216,.12); color: var(--dt-blue); }
      .head-icon.done { background: rgba(30,142,62,.12); color: var(--dt-green); }
      .head-icon.gift { background: rgba(245,180,0,.16); color: var(--hp-gold-text); }
      .count { margin-left: auto; font-size: 13px; font-weight: 700; }
      .count.todo { color: var(--dt-blue); } .count.done { color: var(--dt-green); } .count.gift { color: var(--hp-gold-text); }
      .row { display: flex; align-items: center; gap: 10px; min-height: 64px; box-sizing: border-box; margin-top: 8px; padding: 0 10px 0 16px;
        border: 1px solid var(--dt-line); border-radius: 16px; box-shadow: 0 1px 2px rgba(0,0,0,.05); }
      .row.small { min-height: 56px; }
      .ico { --c: var(--hp-violet); flex: none; width: var(--s); height: var(--s); box-sizing: border-box; display: grid; place-items: center;
        border-radius: calc(var(--s) * .3); border: 2px solid color-mix(in srgb, var(--c) 40%, #fff); background: color-mix(in srgb, var(--c) 10%, #fff); }
      .ico img { width: 68%; height: 68%; display: block; }
      .routine-block .ico, .goal-head .ico { margin-right: 2px; }
      .name { flex: 1 1 auto; min-width: 0; font-size: 17px; font-weight: 400; display: flex; flex-direction: column; }
      .name.muted { font-size: 16px; font-weight: 400; color: var(--secondary-text-color); }
      .mode { display: inline-flex; align-items: center; gap: 4px; margin-top: 2px; font-size: 13px; font-weight: 600; line-height: 1.3; }
      .mode svg { flex: none; }
      .mode.each { color: var(--dt-blue); } .mode.first { color: var(--hp-carrot-text); } .mode.one { color: var(--secondary-text-color); }
      .sub { font-size: 12px; font-weight: 400; color: var(--secondary-text-color); margin-top: 2px; }
      .armed-text { color: var(--dt-green); font-weight: 600; }
      .pts { display: inline-flex; align-items: center; gap: 3px; padding: 4px 10px 4px 8px; border-radius: 999px; font-size: 14px; font-weight: 800;
        background: rgba(79,70,229,.12); color: var(--hp-violet); white-space: nowrap; }
      .pts svg { color: var(--dt-gold); }
      .pts-wait { display: inline-flex; align-items: center; gap: 3px; padding: 3px 8px; border-radius: 999px; font-size: 12px; font-weight: 700; background: #F59E0B; color: #fff; white-space: nowrap; }
      .pts.muted { background: rgba(127,127,127,.12); color: var(--secondary-text-color); font-weight: 700; } .pts.muted svg { color: rgba(127,127,127,.5); }
      .pts.cost { background: rgba(245,180,0,.16); color: var(--hp-gold-text); }
      .pts.bonus { background: rgba(30,142,62,.14); color: var(--dt-green); }
      .pts.penalty { background: rgba(217,48,37,.12); color: var(--error-color, var(--hp-red)); }
      .head.bonus { border-color: #7c4dff; } .head-icon.bonus { background: rgba(124,77,255,.12); color: #7c4dff; } .count.bonus { color: #7c4dff; }
      .hourglass { color: #8a6f57; line-height: 0; }
      .streak { display: inline-flex; align-items: center; gap: 1px; font-size: 13px; font-weight: 800; color: var(--hp-carrot-text); }
      .streak .jokers { display: inline-flex; align-items: center; margin-left: 3px; font-size: 11px; color: #4b86c6; }
      .routine-streaks { list-style: none; margin: 6px 0; padding: 0; display: grid; gap: 4px; }
      .routine-streaks li { display: flex; align-items: center; gap: 6px; font-size: 13px; color: #b0a59a; }
      .routine-streaks li.today { color: var(--hp-carrot-text); }
      .routine-streaks li span { flex: 1; min-width: 0; }
      .rank-perk { margin: 6px 0; padding: 6px 10px; border-radius: 10px; background: #e8f6ee; color: #1f7a4a; font-size: 13px; font-weight: 700; }
      .rank-perk.later { background: #f3efea; color: #7a6f64; }
      .perk { display: block; font-size: 12px; color: #7a6f64; font-weight: 400; }
      .streak.at-risk { color: #b0a59a; }
      .surprise { display: inline-flex; align-items: center; gap: 3px; padding: 4px 9px 4px 7px; border-radius: 999px; font-size: 13px; font-weight: 800;
        background: linear-gradient(90deg, rgba(236,72,153,.16), rgba(124,77,255,.16)); color: #a21caf; white-space: nowrap; }
      .chrono { display: inline-flex; align-self: flex-start; align-items: center; gap: 3px; margin-top: 4px; padding: 3px 9px 3px 7px; border-radius: 999px; font-size: 13px; font-weight: 800;
        background: rgba(91,79,224,.13); color: var(--hp-violet); white-space: nowrap; }
      button.chrono { touch-action: manipulation; }
      .deadline { display: inline-flex; align-self: flex-start; align-items: center; gap: 3px; margin-top: 4px; padding: 3px 9px 3px 7px; border-radius: 999px; font-size: 13px; font-weight: 800;
        background: rgba(127,127,127,.12); color: var(--secondary-text-color); white-space: nowrap; }
      .deadline.late { background: rgba(255,122,47,.16); color: var(--hp-carrot-text); }
      .routine { display: inline-flex; align-self: flex-start; align-items: center; gap: 4px; max-width: 100%; margin-top: 4px; padding: 3px 9px 3px 7px; border-radius: 999px;
        font-size: 13px; font-weight: 800; line-height: 1.2; color: var(--hp-green-text); background: rgba(35,147,79,.14); white-space: nowrap; }
      .routine-name { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
      .routine-block { display: flex; flex-direction: column; gap: 10px; margin: 6px 0 14px; padding: 12px 12px 4px; border: 2px solid var(--hp-green); border-radius: 18px;
        background: linear-gradient(rgba(35,147,79,.14), transparent 140px); }
      .rb-head { display: flex; align-items: center; gap: 6px; color: var(--hp-green-text); }
      .rb-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 18px; font-weight: 800; }
      .rb-until { font-size: 13px; font-weight: 700; white-space: nowrap; }
      .rb-child { display: flex; align-items: center; gap: 10px; }
      .rb-child.several { display: block; }
      .rb-child.finished .rb-name { opacity: .6; }
      .rb-step { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 16px; font-weight: 600; }
      .rb-stepline { display: flex; align-items: center; gap: 10px; margin-top: 6px; }
      .rb-spacer { flex: none; width: 52px; }
      .rb-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
      .rb-line { display: flex; align-items: baseline; gap: 8px; }
      .rb-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 700; }
      .rb-count { font-size: 13px; font-weight: 700; color: var(--secondary-text-color); }
      .rb-finished { display: inline-flex; align-items: center; gap: 3px; font-size: 13px; font-weight: 800; color: var(--hp-green-text); }
      .rb-trail { display: grid; gap: 2px; }
      .rt-row { display: flex; gap: 4px; align-items: flex-end; }
      .rt-cell { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; }
      .rt-rabbit { height: 28px; display: flex; align-items: flex-end; }
      .rt-block { width: 100%; height: 24px; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 800; background: rgba(127,127,127,.18); }
      .rt-block.done { background: var(--hp-green); color: #fff; }
      .rt-block.missed { background: var(--hp-red); color: #fff; }
      .rb-bar { height: 8px; border-radius: 8px; background: rgba(127,127,127,.15); overflow: hidden; }
      .rb-bar i { display: block; height: 100%; border-radius: 8px; background: var(--hp-green); }
      .rb-next { font-size: 12px; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .rb-steps { margin-top: 2px; } .rb-steps .row { background: transparent; }
      .routine-block.coming { border-style: dashed; border-color: rgba(127,127,127,.45); background: rgba(127,127,127,.05); }
      .routine-block.coming .rb-head { color: var(--secondary-text-color); }
      .routine-block.settled { display: flex; flex-direction: row; align-items: center; gap: 6px; width: 100%; box-sizing: border-box; padding: 8px 12px; margin: 6px 0 14px; font: inherit; text-align: left; cursor: pointer; }
      .routine-block.settled .rb-title { color: inherit; }
      .routine-block.settled svg:last-child { transform: rotate(90deg); }
      .rb-fold { background: none; border: 0; color: inherit; cursor: pointer; padding: 0; display: flex; }
      .rb-fold svg { transform: rotate(-90deg); }
      .routine-block.green { border-color: var(--hp-green); color: var(--hp-green-text); background: #e3f6ea; }
      .routine-block.orange { border-color: var(--hp-carrot); color: var(--hp-carrot-text); background: #fff1e6; }
      .routine-block.red { border-color: var(--hp-red); color: var(--hp-red); background: #fdecec; }
      .routine-block.settled.green .rb-until, .routine-block.settled.orange .rb-until, .routine-block.settled.red .rb-until { color: inherit; }
      .routine-block.over { border-color: var(--hp-carrot); background: linear-gradient(rgba(224,122,46,.12), transparent 140px); }
      .routine-block.over .rb-head, .rb-count.over { color: var(--hp-carrot-text); }
      .routine-block.over .rb-bar i { background: var(--hp-carrot); }
      .rb-stepname { display: flex; align-items: center; gap: 6px; min-width: 0; }
      .rb-stepname .rb-step { flex: 0 1 auto; }
      .rb-moment, .rb-tag { flex: none; font-size: 12px; font-weight: 700; border-radius: 999px; padding: 1px 8px; background: rgba(127,127,127,.12); color: var(--secondary-text-color); white-space: nowrap; }
      .rb-moment.late, .rb-tag.late { display: inline-flex; align-items: center; gap: 3px; }
      .rb-moment.late, .rb-tag.late { background: #fff1e6; color: var(--hp-carrot-text); }
      .rb-moment.missed { background: #fdecec; color: var(--hp-red); }
      .rb-overall { display: flex; align-items: center; gap: 10px; } .rb-overall .rb-bar { flex: 1; }
      .rb-folded { display: flex; align-items: center; gap: 8px; min-width: 0; color: var(--hp-green-text); font-size: 14px; }
      .rb-folded b { flex: none; font-weight: 800; } .rb-folded .rb-next { min-width: 0; }
      .rb-check { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; border-radius: 50%; background: var(--hp-green); color: #fff; }
      .rb-stepline.later .rb-step { color: var(--secondary-text-color); }
      .slot.taken .face { opacity: .45; box-shadow: none; } .slot.later .face { opacity: .45; box-shadow: none; }
      .rb-stepline.missed .rb-step { color: var(--secondary-text-color); }
      .rb-stepline .rb-stepname { flex: 1; }
      .slot.tap.missed .face { box-shadow: none; opacity: .5; filter: grayscale(.7); }
      .chrono-add { display: inline-flex; align-items: center; gap: 2px; padding: 4px 8px; border-radius: 999px; color: rgba(91,79,224,.75); background: rgba(91,79,224,.10); font-size: 13px; font-weight: 800; touch-action: manipulation; }
      .badges > .chrono { margin-top: 0; align-self: center; }
      .chrono-icon { width: 40px; height: 40px; flex: none; border-radius: 12px; display: grid; place-items: center; background: rgba(91,79,224,.13); color: var(--hp-violet); }
      .chrono-help { margin: 12px 2px 0; font-size: 14px; color: var(--secondary-text-color); }
      .notice.chrono-live { background: rgba(91,79,224,.12); color: var(--hp-violet); }
      .sheet h4 { margin: 14px 2px 8px; font-size: 14px; font-weight: 700; }
      .chrono-choices { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
      .chrono-choices button { height: 44px; border-radius: 12px; border: 2px solid var(--dt-line); font-size: 15px; font-weight: 700; color: var(--secondary-text-color); touch-action: manipulation; }
      .chrono-choices button.on { border-color: var(--hp-violet); background: rgba(91,79,224,.12); color: var(--hp-violet); }
      .go.chrono-go { background: var(--hp-violet); }
      .period { display: flex; align-items: center; gap: 8px; margin: 0 0 18px; padding: 10px 14px; border-radius: 14px;
        background: rgba(245,180,0,.16); color: var(--hp-gold-text); font-size: 15px; }
      .period-end { margin-left: auto; font-size: 13px; white-space: nowrap; }
      .garden { margin: 0 0 18px; padding: 10px 12px 10px; border-radius: 16px; background: linear-gradient(#dff2fb 0, #dff2fb 34px, #b9e0a6 34px, #8fcf7a 100%); }
      .garden-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
      .garden-head h2 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 16px; color: #25502f; white-space: nowrap; min-width: 0; }
      .garden-head h2 svg { flex: none; }
      .garden-side { display: flex; align-items: flex-end; gap: 6px; }
      .garden-count { padding: 2px 10px; border-radius: 99px; background: rgba(255,255,255,.9); font-size: 13px; font-weight: 800; color: #25502f; white-space: nowrap; }
      .garden-bed { display: grid; grid-template-columns: repeat(12, minmax(0, 44px)); justify-content: center; gap: 0; }
      .garden-bed svg { width: 100%; height: auto; display: block; }
      .garden-foot { margin-top: 4px; }
      .garden-chips { display: flex; flex-wrap: wrap; gap: 6px; }
      .garden-chips span { padding: 1px 9px; border-radius: 99px; background: rgba(255,255,255,.9); font-size: 12px; font-weight: 700; color: #25502f; }
      .garden-rabbit { width: 34px; height: 34px; flex: none; margin: -8px 0 -2px; }
      .recre-pin { position: absolute; left: -36px; top: -2px; display: inline-flex; align-items: center; gap: 3px; padding: 1px 7px 1px 5px; border-radius: 999px; background: #e9f1ff; color: #1d5db0; font-size: 11px; font-weight: 800; line-height: 1.2; border: 2px solid var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0,0,0,.15); white-space: nowrap; }
      .podium-medals { display: flex; justify-content: center; gap: 4%; margin: 10px 0 0; width: 100%; max-width: 150px; }
      .podium-medals .medal { flex: none; width: clamp(26px, 28%, 38px); height: auto; aspect-ratio: 1; }
      .podium-medals { padding-bottom: 12px; }
      .podium-medals .medal .mstep { left: 50%; right: auto; transform: translateX(-50%); bottom: -12px; font-size: 10px; line-height: 13px; min-width: 16px; padding: 0 3px; }
      .podium-col .rank { max-width: 100%; }
      .podium-col .rank-chip { min-width: 0; justify-content: center; text-align: center; }
      .tribe { margin: 0 0 18px; padding: 12px 14px; border-radius: 14px; background: rgba(34,160,90,.1); }
      .tribe-title { display: flex; align-items: center; gap: 8px; margin: 0 0 8px; font-size: 16px; font-weight: 700; }
      .tribe-gauge .gauge { display: block; height: 14px; border-radius: 7px; }
      .tribe-gauge .gauge i { background: #22a05a; }
      .tribe-value { margin-top: 6px; font-size: 14px; font-weight: 700; }
      .tribe-next { font-size: 13px; color: var(--secondary-text-color); }
      .tribe-tiers { list-style: none; margin: 8px 0 0; padding: 0; }
      .tribe-tiers li { display: flex; align-items: center; gap: 8px; padding: 3px 0; font-size: 14px; color: var(--secondary-text-color); }
      .tribe-tiers li.reached { color: var(--primary-text-color); font-weight: 600; }
      .tier-mark { display: grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; border: 2px solid var(--dt-line); color: #fff; }
      .reached .tier-mark { background: #22a05a; border-color: #22a05a; }
      .tier-reward { flex: 1; }
      .tier-target { font-size: 12px; }
      .shelf { display: grid; gap: 8px; margin: 10px 12px; padding: 10px 12px; border-radius: 16px; background: var(--secondary-background-color, #f5f1ec); }
      .shelf-row { display: flex; align-items: center; gap: 12px; }
      .medals { display: flex; gap: 14px; flex: 1; flex-wrap: wrap; }
      .medal { position: relative; display: grid; place-items: center; width: 44px; height: 44px; padding: 0; border: 0; border-radius: 50%; cursor: pointer; color: #fff; background: #6D4BD8; box-shadow: inset 0 -4px 0 rgba(0,0,0,.2); }
      .medal { flex: none; }
      .medal .mstep { position: absolute; right: -6px; bottom: -4px; min-width: 20px; padding: 1px 5px; border-radius: 99px; background: #fff; color: #3b2a66; font-size: 12px; line-height: 16px; font-weight: 800; font-style: normal; text-align: center; box-shadow: 0 0 0 2px rgba(0,0,0,.12); }
      .medal.open { box-shadow: 0 0 0 3px #6D4BD8, inset 0 -4px 0 rgba(0,0,0,.2); }
      .podium-member .shelf-name { margin: 4px 0 0; text-align: center; }
      .shelf-name { margin: -2px 0 2px 48px; font-size: 13px; font-weight: 700; }
      .medal.orange { background: #F08A24; } .medal.green { background: #3A9D5D; } .medal.blue { background: #2F7FD8; } .medal.pink { background: #D8509A; }
      .medal.is-new { outline: 2px solid #22a05a; outline-offset: 2px; }
      .badge-count { font-size: 13px; color: var(--secondary-text-color); }
      .badge-new { padding: 2px 8px; border-radius: 99px; background: #22a05a; color: #fff; font-size: 12px; font-weight: 700; }
      .rank { display: flex; flex-direction: column; align-items: center; gap: 3px; margin-top: 4px; padding: 3px 6px; border-radius: 12px; touch-action: manipulation; }
      .rank:active { background: rgba(99,102,241,.1); }
      .rank-chip { display: flex; align-items: center; gap: 4px; font-size: 13px; font-weight: 700; color: var(--dt-ring); }
      .rank-img { display: grid; place-items: center; flex: none; line-height: 1; object-fit: contain; }
      .rank-img.next { opacity: .4; filter: grayscale(.6); }
      .rank-prog { display: flex; align-items: center; gap: 5px; }
      .bar { display: block; height: 8px; border-radius: 4px; background: var(--dt-line); overflow: hidden; }
      .rank-prog .bar { width: clamp(44px, 20vw, 92px); }
      .bar i, .gauge i { display: block; height: 100%; background: var(--dt-ring); border-radius: inherit; }
      /* Fixed like HA's own dialogs: the card may be shorter than the details. */
      .rank-scrim { position: fixed; inset: 0; z-index: 10; background: rgba(20,18,30,.45); display: flex; align-items: center; justify-content: center; padding: 12px; box-sizing: border-box; }
      .rank-dialog { width: 100%; max-width: 440px; max-height: 100%; overflow-y: auto; box-sizing: border-box; background: var(--card-background-color, #fff); border-radius: 20px; box-shadow: 0 10px 30px rgba(0,0,0,.25); padding: 16px 16px 14px; }
      .rank-head { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 15px; }
      .rank-head .close { margin-left: auto; width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.12); color: var(--secondary-text-color); }
      .rank-hero { display: flex; align-items: center; gap: 12px; margin: 12px 0 8px; }
      .rank-level { font-size: 12px; font-weight: 700; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: .05em; }
      .rank-name { font-size: 20px; font-weight: 800; line-height: 1.15; color: var(--dt-ring); }
      .rank-sub { font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; }
      .rank-big .bar { height: 12px; border-radius: 6px; }
      .rank-nums { display: flex; justify-content: space-between; font-size: 13px; color: var(--secondary-text-color); margin-top: 4px; }
      .rank-nums b { color: var(--primary-text-color); }
      .rank-goal { display: flex; align-items: center; gap: 8px; margin: 10px 0 12px; padding: 8px 10px; border-radius: 12px; background: rgba(99,102,241,.08); font-size: 14px; }
      .rank-goal b { color: var(--dt-ring); }
      .rank-ladder { list-style: none; margin: 0; padding: 0; }
      .rank-ladder li { display: flex; align-items: center; gap: 10px; padding: 5px 6px; border-radius: 10px; font-size: 14px; }
      .rank-ladder li > span:nth-child(2) { flex: 1; min-width: 0; }
      .rank-ladder .mark { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; font-weight: 700; color: var(--secondary-text-color); white-space: nowrap; }
      .rank-ladder .got .mark { color: var(--dt-green); }
      .rank-ladder .here { background: rgba(245,180,0,.16); font-weight: 800; } .rank-ladder .here .mark { color: var(--hp-gold-text); }
      .rank-ladder .later { color: var(--secondary-text-color); }
      .rank-foot { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--dt-line); font-size: 12px; line-height: 1.4; color: var(--secondary-text-color); }
      .gauge { flex: 1; min-width: 60px; height: 8px; border-radius: 4px; background: var(--dt-line); overflow: hidden; }
      .gauge.full i { background: var(--dt-green); }
      .gauge-n { font-size: 13px; font-weight: 700; color: var(--secondary-text-color); white-space: nowrap; }
      .goal { margin: 0 0 18px; padding: 12px 14px; border-radius: 14px; background: rgba(245,180,0,.1); border: 1px solid rgba(245,180,0,.35); }
      .goal.done { background: rgba(30,142,62,.1); border-color: rgba(30,142,62,.35); }
      .goal-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; color: var(--hp-gold-text); }
      .goal.done .goal-head { color: var(--dt-green); }
      .goal-head b { color: var(--primary-text-color); }
      .goal-tag { font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: rgba(245,180,0,.2); }
      .goal-line { display: flex; align-items: center; gap: 10px; margin-top: 8px; }
      .scale { display: flex; flex: 1; align-items: center; gap: 8px; }
      .scale i { width: 16px; height: 16px; border-radius: 50%; background: var(--c); }
      .scale i.now { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--c); }
      .scale-n { flex: 1; font-size: 14px; font-weight: 700; }
      .level-btn { display: block; width: 100%; margin-top: 8px; height: 48px; border-radius: 14px; color: #fff; font-size: 16px; font-weight: 800; touch-action: manipulation; }
      .result-pair { display: flex; gap: 10px; } .result-pair .go { flex: 1; margin-top: 4px; }
      .go.ok { background: var(--dt-green); } .go.no { background: #80868b; }
      .away-days { display: inline-flex; align-items: center; gap: 2px; flex-shrink: 0; padding: 0 6px; border-radius: 999px; background: rgba(127,127,127,.14); color: var(--secondary-text-color); font-size: 11px; font-weight: 600; line-height: 16px; }
      .goal-faces { display: flex; } .goal-faces .face + .face { margin-left: -8px; }
      .goal-reward { display: flex; align-items: center; gap: 6px; margin-top: 8px; font-size: 14px; font-weight: 600; }
      .row.quest .name { flex: 1 1 40%; } .row.quest .gauge { flex: 1 1 30%; }
      .row.quest.is-done { opacity: .7; }
      .head.quest { border-color: var(--hp-carrot); } .head-icon.quest { background: rgba(232,89,12,.12); color: var(--hp-carrot-text); } .count.quest { color: var(--hp-carrot-text); }
      /* Une ligne de symboles sous le nom : mode, hops, chrono, surprise. */
      .badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 3px; }
      .badges .mode { margin-top: 0; }
      .faces { display: flex; gap: 8px; margin-left: 6px; justify-content: flex-end; align-items: center; padding: 6px 0; }
      .slot { position: relative; display: block; line-height: 0; margin: 0 2px; }
      button { font: inherit; color: inherit; cursor: pointer; border: none; background: none; padding: 0; }
      button:disabled { cursor: default; opacity: .5; }
      .tap { border-radius: 50%; touch-action: manipulation; }
      .tap .face { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--dt-ring); }
      .tap:not(:disabled):active { transform: scale(.92); }
      .tap.busy { opacity: 1; } .tap.busy .face { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--primary-color); }
      .tap.armed .face { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--dt-green); }
      .waiting .face { opacity: .55; box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px #c9b8a8; }
      .badge { position: absolute; right: -3px; bottom: -3px; min-width: 20px; height: 20px; box-sizing: border-box; border-radius: 10px;
        border: 2px solid var(--card-background-color, #fff); display: flex; align-items: center; justify-content: center; gap: 2px;
        color: #fff; font-size: 10px; font-weight: 700; line-height: 1; white-space: nowrap; }
      .badge.wide { right: -10px; padding: 0 5px 0 3px; }
      .badge.gift, .badge.done { background: var(--dt-green); } .badge.wait { background: #8a6f57; } .badge.gray { background: #80868b; }
      .slot-pills { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
      .slot-pill { padding: 2px 8px; border-radius: 999px; background: rgba(127,127,127,.12); color: var(--secondary-text-color); font-size: 13px; font-weight: 500; line-height: 18px; white-space: nowrap; }
      .slot-pill.now { background: rgba(59,111,216,.14); color: #1d4ed8; font-weight: 600; }
      .ringbtn { position: relative; width: 64px; height: 64px; flex: none; border-radius: 50%; touch-action: manipulation; }
      .ringbtn:disabled { opacity: 1; }
      .ringbtn:not(:disabled):active { transform: scale(.92); }
      .ringbtn.busy .ring { opacity: .5; }
      .ring { position: absolute; inset: 0; }
      .ring-face { position: absolute; inset: 8px; line-height: 0; }
      .ringbtn .badge { right: 0; bottom: 0; width: 22px; height: 22px; }
      .badge.amber { background: #F59E0B; } .badge.orange { background: var(--hp-carrot); }
      .row.open-grid { display: block; padding: 12px 12px 10px 16px; border-color: #a5b4fc; box-shadow: 0 0 0 3px rgba(99,102,241,.12); }
      .grid-top { display: flex; align-items: center; gap: 10px; }
      .grid { display: grid; gap: 8px 10px; align-items: center; margin-top: 12px; }
      .gh { text-align: center; font-size: 13px; font-weight: 600; line-height: 16px; color: var(--secondary-text-color); display: flex; flex-direction: column; }
      .gh small { font-size: 12px; font-weight: 500; }
      .gh.now { color: #1d4ed8; }
      .gname { display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; min-width: 0; }
      .gname > span:last-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .capsule { justify-self: center; display: inline-flex; gap: 4px; padding: 4px; border-radius: 999px; background: #f5f5f4; border: 1px solid #e7e5e4; }
      .cap { width: 48px; height: 44px; border-radius: 999px; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.08); display: grid; place-items: center; }
      .cap.ok { color: var(--hp-green-text); } .cap.no { color: var(--hp-red); }
      .catchup { justify-self: center; display: inline-flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 14px; border-radius: 999px; background: #ffedd5; color: #9a3412; font-size: 13px; font-weight: 600; }
      .gdot { justify-self: center; width: 34px; height: 34px; border-radius: 50%; box-sizing: border-box; display: grid; place-items: center; }
      .gdot.done { background: #0EA5E9; color: #fff; }
      .gdot.open { border: 3px solid #0EA5E9; color: transparent; min-width: 44px; min-height: 44px; }
      .gdot.open:hover { color: #0EA5E9; }
      .gdot.later { border: 2px dashed #d9d9d9; }
      .gdot.taken { background: rgba(127,127,127,.12); width: 14px; height: 14px; }
      .gfoot { display: flex; align-items: center; gap: 10px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--dt-line); font-size: 13px; color: var(--secondary-text-color); }
      .gfoot > span { flex: 1; }
      .approve-all { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 18px; border-radius: 999px; background: var(--hp-green); color: #fff; font-size: 14px; font-weight: 600; }
      .icon-btn { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; }
      .icon-btn.ok { background: rgba(30,142,62,.14); color: var(--dt-green); } .icon-btn.no { background: rgba(217,48,37,.12); color: var(--error-color, var(--hp-red)); }
      .flash { font-weight: 700; color: var(--success-color, var(--dt-green)); }
      .empty-text { font-size: 17px; padding: 14px 2px 4px; }
      .hidden-labels { font-size: 13px; padding: 10px 2px 2px; color: var(--secondary-text-color); }
      .error { color: var(--error-color); margin: 8px 0; }
      .zone-banner { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; margin: 0 0 14px; padding: 10px 12px; border-radius: 12px;
        background: rgba(59,111,216,.1); color: var(--primary-text-color); font-size: 14px; }
      .zone-banner > svg { color: var(--dt-blue); flex: none; }
      .zone-banner > span:first-of-type { flex: 1 1 200px; }
      .zone-actions { display: flex; gap: 8px; }
      .zone-actions button { border: none; border-radius: 999px; padding: 6px 12px; font: inherit; font-weight: 600; cursor: pointer; }
      .zone-move { background: var(--dt-blue); color: #fff; }
      .zone-ignore { background: none; color: var(--secondary-text-color); }
      .zone-actions button:disabled { opacity: .5; cursor: default; }
      .podium-face { display: block; border-radius: 50%; touch-action: manipulation; }
      .podium-face:active { transform: scale(.95); }
      button.step { position: relative; touch-action: manipulation; }
      button.step:active { filter: brightness(.95); }
      .step-icon { position: absolute; right: 8px; top: 6px; line-height: 0; opacity: .55; }
      button.head { width: 100%; text-align: left; touch-action: manipulation; }
      .chev { width: 32px; height: 32px; flex: none; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.1); color: var(--secondary-text-color); transition: transform .15s; }
      .head.fold .count { margin-left: auto; }
      .head.open .chev { transform: rotate(180deg); }
      .head.hist { border-color: var(--dt-ring); } .head-icon.hist { background: rgba(99,102,241,.12); color: var(--dt-ring); } .count.hist { color: var(--dt-ring); }
      .ledger { display: flex; flex-direction: column; margin-top: 4px; }
      .lrow { display: flex; align-items: center; gap: 12px; padding: 8px 6px; border-bottom: 1px solid var(--dt-line); text-align: left; }
      .lrow:last-child { border-bottom: 0; }
      .lname { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 15px; }
      .lname small { font-size: 12px; color: var(--secondary-text-color); margin-top: 1px; }
      .when { font-size: 12px; color: var(--secondary-text-color); min-width: 40px; text-align: right; }
      .badge.kind { width: 18px; min-width: 18px; height: 18px; padding: 0; }
      .badge.kind.task { background: var(--dt-blue); } .badge.kind.plus { background: var(--dt-green); } .badge.kind.minus { background: var(--hp-red); }
      .badge.kind.gift { background: var(--hp-gold); } .badge.kind.undo { background: #80868b; } .badge.kind.missed { background: var(--hp-red); }
      .amount { font-size: 15px; font-weight: 800; white-space: nowrap; text-align: right; min-width: 44px; }
      .amount small { display: block; font-size: 11px; font-weight: 500; color: var(--secondary-text-color); }
      .amount.task { color: var(--hp-violet); } .amount.plus { color: var(--hp-green-text); } .amount.minus { color: var(--hp-red); } .amount.gift { color: var(--hp-gold-text); } .amount.game { color: var(--hp-carrot-text); } .amount.undo { color: var(--secondary-text-color); }
      .kids { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; margin-top: 12px; }
      .kid { display: flex; flex-direction: column; gap: 12px; padding: 14px; border-radius: 18px; background: rgba(124,77,255,.04); border: 1px solid rgba(124,77,255,.16); }
      .kid-top { display: flex; align-items: center; gap: 12px; } .kid-top b { font-size: 17px; }
      .kid-today { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
      .mini { display: inline-flex; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 800; }
      .mini.plus { background: rgba(30,142,62,.12); color: var(--hp-green-text); } .mini.minus { background: rgba(217,48,37,.1); color: var(--hp-red); }
      .kid-acts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
      .act { display: flex; align-items: center; justify-content: center; gap: 6px; height: 46px; border-radius: 13px; font-size: 15px; font-weight: 800; touch-action: manipulation; }
      .act.plus { background: var(--hp-green); color: #fff; box-shadow: 0 1px 3px rgba(30,142,62,.35); }
      .act.minus { background: var(--card-background-color, #fff); color: var(--hp-red); border: 2px solid rgba(217,48,37,.35); }
      .act:active, .go:active, .ptile:active { transform: scale(.97); }
      .sheet-scrim { position: fixed; inset: 0; z-index: 10; background: rgba(20,18,30,.45); display: flex; align-items: center; justify-content: center; padding: 12px; box-sizing: border-box; }
      .sheet { width: 100%; max-width: 480px; max-height: 100%; overflow-y: auto; box-sizing: border-box; background: var(--card-background-color, #fff); border-radius: 20px; box-shadow: 0 10px 30px rgba(0,0,0,.25); padding: 16px; }
      .sheet-head { display: flex; align-items: center; gap: 10px; }
      .sheet-for { flex: 1; font-size: 17px; font-weight: 700; }
      .grow { flex: 1; }
      .round { width: 40px; height: 40px; flex: none; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.12); color: var(--secondary-text-color); }
      .round.adj { background: var(--dt-ring); color: #fff; box-shadow: 0 2px 6px rgba(99,102,241,.35); }
      .round.games { background: rgba(99,102,241,.14); color: var(--dt-ring); }
      .menu { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; border-radius: 24px; background: rgba(127,127,127,.1); min-width: 0; }
      .who { display: flex; align-items: center; gap: 8px; padding: 4px 14px 4px 4px; border-radius: 999px; font-size: 15px; font-weight: 700; color: var(--secondary-text-color); }
      .who:not(.on) .face { opacity: .6; }
      .who.on { background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 1px 3px rgba(0,0,0,.12); }
      .sheet h3 { margin: 12px 0 10px; font-size: 20px; font-weight: 800; }
      .tie { display: inline-flex; align-items: center; gap: 6px; margin-top: 12px; padding: 5px 10px; border-radius: 999px; background: rgba(245,180,0,.16); color: var(--hp-gold-text); font-size: 13px; font-weight: 700; }
      .notice { display: flex; align-items: center; gap: 6px; margin-top: 12px; padding: 8px 12px; border-radius: 12px; background: rgba(30,142,62,.12); color: var(--hp-green-text); font-size: 14px; font-weight: 700; }
      .tiles { display: flex; gap: 10px; }
      .tile { flex: 1; padding: 10px 12px; border-radius: 14px; }
      .tile b { display: flex; align-items: center; gap: 4px; font-size: 22px; font-weight: 800; line-height: 1.1; }
      .tile small { display: block; font-size: 12px; margin-top: 2px; }
      .tile.earned { background: rgba(99,102,241,.1); color: var(--hp-violet); } .tile.spend { background: #fff4cc; color: var(--hp-gold-text); } .tile.spend svg { color: var(--dt-gold); }
      .filters { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
      .filter { padding: 7px 12px; border-radius: 999px; font-size: 13px; font-weight: 700; background: rgba(127,127,127,.1); color: var(--secondary-text-color); }
      .filter.on { background: var(--primary-text-color); color: var(--card-background-color, #fff); }
      .day { display: flex; justify-content: space-between; align-items: baseline; margin: 14px 2px 4px; font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--secondary-text-color); }
      .day span:first-child { display: inline-flex; align-items: center; gap: 6px; } .day.now { color: var(--dt-green); }
      .day span + span { letter-spacing: 0; text-transform: none; font-size: 13px; color: var(--hp-green-text); } .day span.down { color: var(--hp-red); }
      .hrow { display: flex; align-items: center; gap: 12px; padding: 9px 2px; border-bottom: 1px solid var(--dt-line); }
      .hrow .catchup { min-height: 34px; padding: 0 12px; background: rgba(30,142,62,.14); color: var(--hp-green-text, #137333); }
      .hic { width: 36px; height: 36px; flex: none; border-radius: 11px; display: grid; place-items: center; }
      .hic.task { background: rgba(59,111,216,.12); color: var(--dt-blue); } .hic.plus { background: rgba(30,142,62,.12); color: var(--dt-green); }
      .hic.minus { background: rgba(217,48,37,.1); color: var(--hp-red); } .hic.gift { background: rgba(245,180,0,.18); color: var(--hp-gold-text); } .hic.game { background: rgba(255,122,47,.14); color: var(--hp-carrot-text); } .hic.missed { background: rgba(217,48,37,.1); color: var(--hp-red); } .hic.undo { background: rgba(127,127,127,.12); color: var(--secondary-text-color); }
      .more { width: 100%; margin-top: 12px; padding: 11px; border-radius: 12px; background: rgba(99,102,241,.08); color: var(--hp-violet); font-size: 14px; font-weight: 700; }
      .hero { display: flex; align-items: center; gap: 10px; margin-top: 14px; padding: 12px 14px; border-radius: 14px; background: var(--secondary-background-color, rgba(127,127,127,.08)); }
      .hero svg { color: var(--dt-gold); } .hero b { font-size: 26px; font-weight: 800; line-height: 1; } .hero span { font-size: 15px; font-weight: 700; }
      .rw { display: flex; align-items: center; gap: 12px; min-height: 64px; padding: 10px 12px; margin-top: 8px; border-radius: 16px; border: 1px solid var(--dt-line); box-sizing: border-box; }
      .rw.armed { border-color: var(--hp-carrot); }
      .ric { width: 40px; height: 40px; flex: none; border-radius: 12px; display: grid; place-items: center; background: rgba(30,142,62,.14); color: var(--dt-green); }
      .ric.req { background: rgba(138,111,87,.14); color: #6f5640; }
      .ric.off { background: rgba(127,127,127,.1); color: var(--secondary-text-color); }
      .go-btn { height: 42px; padding: 0 14px; border-radius: 12px; background: var(--dt-green); color: #fff; font-size: 14px; font-weight: 800; white-space: nowrap; }
      .go-btn.armed { background: var(--hp-carrot); }
      .ready { font-size: 13px; font-weight: 700; color: var(--dt-green); white-space: nowrap; }
      .wait { display: inline-flex; align-items: center; gap: 4px; padding: 6px 10px; border-radius: 999px; background: rgba(138,111,87,.14); color: #6f5640; font-size: 12px; font-weight: 700; white-space: nowrap; }
      .mini-gauge { display: block; height: 6px; margin-top: 6px; border-radius: 3px; background: var(--dt-line); overflow: hidden; }
      .mini-gauge i { display: block; height: 100%; border-radius: inherit; background: var(--dt-gold); }
      .seg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; margin-top: 14px; padding: 4px; border-radius: 14px; background: rgba(127,127,127,.1); }
      .seg button { display: flex; align-items: center; justify-content: center; gap: 6px; height: 44px; border-radius: 11px; font-size: 15px; font-weight: 700; color: var(--secondary-text-color); }
      .seg button.on { background: var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0,0,0,.12); }
      .seg button.on.bonus { color: var(--hp-green-text); } .seg button.on.penalty { color: var(--hp-red); }
      .ptiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 14px; }
      .ptile { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; min-height: 84px; padding: 12px 14px; border-radius: 16px; border: 2px solid var(--dt-line); text-align: left; font-size: 15px; touch-action: manipulation; }
      .ptile b { font-size: 22px; font-weight: 800; }
      .seg.bonus ~ .ptiles b { color: var(--hp-green-text); } .seg.penalty ~ .ptiles b { color: var(--hp-red); }
      .seg.bonus ~ .ptiles .on { border-color: var(--dt-green); background: rgba(30,142,62,.07); }
      .seg.penalty ~ .ptiles .on { border-color: var(--hp-red); background: rgba(217,48,37,.06); }
      .tick { position: absolute; top: 10px; right: 10px; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; color: #fff; background: var(--dt-green); }
      .seg.penalty ~ .ptiles .tick { background: var(--hp-red); }
      .other { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; padding: 12px 14px; border-radius: 16px; border: 2px dashed var(--dt-line); }
      .other-top { display: flex; align-items: center; justify-content: space-between; font-size: 15px; font-weight: 700; }
      .stepper { display: flex; align-items: center; gap: 10px; }
      .stepper button { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.12); }
      .stepper span { min-width: 44px; text-align: center; font-size: 22px; font-weight: 800; color: var(--secondary-text-color); }
      .stepper span.set { color: var(--primary-text-color); }
      .field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 700; color: var(--secondary-text-color); }
      .field input { height: 42px; padding: 0 12px; border: 0; border-radius: 10px; background: rgba(127,127,127,.08); font: inherit; font-size: 15px; font-weight: 400; color: var(--primary-text-color); box-sizing: border-box; }
      .effect { display: flex; flex-direction: column; gap: 6px; margin-top: 14px; padding: 12px 14px; border-radius: 14px; background: rgba(127,127,127,.06); font-size: 14px; }
      .go { width: 100%; height: 56px; margin-top: 14px; border-radius: 16px; color: #fff; font-size: 17px; font-weight: 800; display: flex; align-items: center; justify-content: center; gap: 8px; touch-action: manipulation; }
      .go.bonus { background: var(--hp-green); } .go.penalty { background: var(--hp-red); }
      .foot { margin: 10px 4px 0; font-size: 12px; line-height: 1.4; color: var(--secondary-text-color); }
      ha-card { position: relative; display: block; }
      .parent-btn { position: absolute; top: 10px; right: 10px; z-index: 1; display: flex; align-items: center; gap: 4px; height: 36px; min-width: 36px;
        padding: 0 9px; border-radius: 18px; white-space: nowrap; color: var(--secondary-text-color); background: rgba(127,127,127,.1); font-size: 13px; font-weight: 700; justify-content: center; }
      .parent-btn.open { color: var(--dt-green); background: rgba(30,142,62,.14); }
      .pin-pad { position: absolute; inset: 0; z-index: 2; border-radius: inherit; background: var(--card-background-color, #fff);
        display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; padding: 16px; }
      .pin-title { display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 700; }
      .dots { display: flex; gap: 14px; }
      .dot { width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--dt-ring); box-sizing: border-box; }
      .dot.full { background: var(--dt-ring); }
      .pin-message { min-height: 20px; font-size: 14px; color: var(--secondary-text-color); text-align: center; }
      .error-text { color: var(--error-color, var(--hp-red)); }
      .keys { display: grid; grid-template-columns: repeat(3, 72px); gap: 12px; }
      .key { height: 64px; border-radius: 32px; background: rgba(99,102,241,.1); font-size: 26px; font-weight: 600; touch-action: manipulation;
        display: grid; place-items: center; }
      .key.small { font-size: 14px; background: none; }
      .key:not(:disabled):active { transform: scale(.94); }
    </style><ha-card>
      ${this.renderParentButton()}${this.renderPinPad()}${this._config.show_points ? this.renderRankDetails(data.members, data.ladder) : ''}${this.renderSheet(data)}${this.renderChronoSheet(data)}${this.renderResultSheet(data)}
      ${this._config.show_points && data.podium.length ? this.renderPodium(data.podium) : ''}
      ${this.shows('recre') ? this.renderRecre(data.members, data.pendingWordChallenges) : ''}
      ${this.renderZoneBanner()}${this.renderPeriod(data.period)}${(this.shows('tribe') ? this.renderTribe(data.tribe, data.household) : '') + (this.shows('garden') ? this.renderGarden(data.garden) : '')}
      ${this.shows('challenges') ? this.renderChallenges(data.challenges, data.members, data.rated) : ''}
      ${this._config.show_todo ? this.section('todo', this.header('todo', 'todo', title,
        data.rows.length + data.routineBlocks.reduce((count, block) => count + block.rows.length, 0)
          + data.projectBlocks.reduce((count, block) => count + block.tasks.length, 0), 'todo'),
        data.routineBlocks.map(block => this.renderRoutineBlock(block)).join('')
        + data.projectBlocks.map(block => this.renderProjectBlock(block)).join('')
        + (data.rows.length ? data.rows.map(row => this.renderTask(row)).join('')
          : data.routineBlocks.length || data.projectBlocks.length ? '' : `<div class="empty-text">${escape(empty)}</div>`)
        + this.renderHiddenByLabels(data.hiddenByLabels)) : ''}
      ${this.shows('quests') ? this.renderQuests(data.members) : ''}
      ${done.length ? this.section('done', this.header('check', 'done', this.t('done'), done.length, 'done'), done.map(item => this.renderDone(item)).join('')) : ''}
      ${this._config.show_history && data.adjustable && data.members.length ? this.section('history', this.header('history', 'hist', this.t('history_title'),
        this.t('history_today', {count: data.ledger.filter(entry => sameDay(new Date(entry.created_at), now)).length}), 'history'), this.renderLedger(data.ledger, data.members)) : ''}
      ${rewards.length ? this.section('rewards', this.header('gift', 'gift', this.t('rewards'), rewards.length, 'rewards'), rewards.map(r => this.renderReward(r, data.members, data.requests)).join('')) : ''}
      ${bonus ? `<section>${this.header('plusminus', 'bonus', this.t('bonus_title'), '')}${this.renderBonusTiles(data.members, data.ledger)}</section>` : ''}
      ${this._error && !this._sheet && !this._result ? `<div class="error">${escape(this._error)}</div>` : ''}
    </ha-card>`;
    if (typing) {
      const field = this.shadowRoot.querySelector(`[data-field="${typing.field}"]`);
      if (field) { field.focus(); try { field.setSelectionRange(typing.start, typing.end); } catch (err) { /* not a text field */ } }
    }
  }
}

class HoplaFamilyCardEditor extends HTMLElement {
  setConfig(config) { this._config = {...config}; this.render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this.render(); }
  t(key, values) {
    const language = this._hass?.locale?.language || this._hass?.language || browserLanguage();
    if (this._language !== language) { this._language = language; this._t = translator(language, () => this.render()); }
    return this._t(key, values);
  }
  render() {
    if (!this._hass || !this._config) return;
    const {members} = boardData(this._hass, {});
    const labels = new Set();
    for (const [id, state] of Object.entries(this._hass.states)) {
      if (id.startsWith('sensor.') && state.attributes.task_id !== undefined) labelNames(state.attributes.labels).forEach(l => labels.add(l));
    }
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.computeLabel = schema => this.t(`family.editor.${schema.name}`);
      this._form.addEventListener('value-changed', event => {
        event.stopPropagation();
        const config = {...event.detail.value};
        for (const key of Object.keys(config)) if (config[key] === '' || (Array.isArray(config[key]) && !config[key].length)) delete config[key];
        if (config.members) config.members = config.members.map(Number);
        this._config = config;
        this.dispatchEvent(new CustomEvent('config-changed', {detail: {config}, bubbles: true, composed: true}));
      });
      this.append(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = [
      {name: 'title', selector: {text: {}}},
      {name: 'members', selector: {select: {multiple: true, options: members.map(m => ({value: String(m.id), label: m.name}))}}},
      {name: 'labels', selector: {select: {multiple: true, custom_value: true, options: [...labels]}}},
      {name: 'due', selector: {select: {mode: 'dropdown', options: [{value: 'today', label: this.t('family.editor.due_today')}, {value: 'all', label: this.t('family.editor.due_all')}]}}},
      {name: 'show_points', selector: {boolean: {}}},
      // Each section that folds: shown or not, and open or folded at first.
      ...['todo', 'done', 'history', 'rewards'].map(section => ({type: 'grid', name: '', flatten: true, schema: [
        {name: `show_${section}`, selector: {boolean: {}}}, {name: `${section}_open`, selector: {boolean: {}}}]})),
      {name: 'show_approval', selector: {boolean: {}}},
      {name: 'allow_redeem', selector: {boolean: {}}},
      {name: 'show_bonus', selector: {boolean: {}}},
      // One switch per element: a card can hold only the garden, for example.
      ...['streak', 'badges', 'recre', 'tribe', 'garden', 'challenges', 'quests'].map(section => ({name: `show_${section}`, selector: {boolean: {}}})),
    ];
    const goals = this._config.show_goals !== false;
    const own = {streak: true, badges: goals, recre: goals, tribe: goals, garden: goals, challenges: goals, quests: goals};
    for (const [section, value] of Object.entries(own)) if (this._config[`show_${section}`] === undefined) this._config[`show_${section}`] = value;
    this._form.data = {due: 'today', show_points: true, show_todo: true, show_done: true, show_history: false, show_rewards: true, show_approval: false, allow_redeem: false, show_bonus: true, show_goals: true,
      todo_open: true, done_open: false, history_open: false, rewards_open: true,
      ...this._config, members: (this._config.members || []).map(String)};
  }
}

if (!customElements.get('hopla-family-card')) customElements.define('hopla-family-card', HoplaFamilyCard);
if (!customElements.get('hopla-family-card-editor')) customElements.define('hopla-family-card-editor', HoplaFamilyCardEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === 'hopla-family-card')) {
  const t = translator(browserLanguage());
  window.customCards.push({type: 'hopla-family-card', name: t('family.card_name'), description: t('family.card_description')});
}
