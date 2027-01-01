const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const unique = list => [...new Set(list)];
let data, itemsByKey, advisor, progress, live = { status: 'closed' }, analysis, tab, lastProgress = '', lastLive = '';

const item = (kind, id) => itemsByKey.get(`${kind}-${id}`);
const count = i => (live.counts || progress)[i.kind][i.id] || 0;
const enemyCount = e => progress.enemies[`${e.level}:${e.id}`] || 0;
const character = id => data.characters.find(c => c.id === id).name;
const hasCharacter = id => progress.characters.includes(id);
const parts = (i, recipe) => recipe.map(id => item(i.kind, id));

// Each result is a list of reasons why the item cannot be made yet. An empty list means it can.
function blockers(i) {
  if (i.recipes.length) {
    const options = i.recipes.map(r => unique(parts(i, r).flatMap(blockers)));
    return options.sort((a, b) => a.length - b.length)[0];
  }
  if (i.characters && !i.characters.some(hasCharacter)) return [`unlock ${i.characters.map(character).join(' or ')}`];
  if (i.unlockLevel !== undefined && !count(i) && !progress.levels.includes(i.unlockLevel)) return [`beat ${data.levels[i.unlockLevel].name}`];
  return [];
}

// Each element is a group of characters. The run needs one character from every group.
function characterGroups(i) {
  const groups = i.characters ? [i.characters] : i.recipes.length === 1 ? parts(i, i.recipes[0]).flatMap(characterGroups) : [];
  return unique(groups.map(g => g.join())).map(g => g.split(',').map(Number));
}

const icon = (name, small = false) => data.hasIcons ? `<img class="icon ${small ? 'small' : ''} ${name.startsWith('enemy') ? '' : 'pixel'}" src="/icons/${name}.png" alt="">` : '';
const itemIcon = (i, small) => icon(`${i.kind}-${i.id}`, small);
const withIcons = list => list.map(i => `<span style="white-space:nowrap">${itemIcon(i, true)}${esc(i.name)}</span>`);

const groupText = i => characterGroups(i).map(g => g.map(character).join(' or ')).join(' and ');
function openerText(i, limit = 9) {
  const names = advisor.openers(i).map(o => o.name);
  return esc(names.slice(0, limit).join(' or ')) + (names.length > limit ? ` or ${names.length - limit} more` : '');
}
// The basic parts of an item that the game offers only while you hold a certain other item.
const closedParts = i => i.recipes.length ? i.recipes.length === 1 ? unique(parts(i, i.recipes[0]).flatMap(closedParts)) : [] : i.offeredWith ? [i] : [];
const recipeText = i => i.recipes.map(r => withIcons(parts(i, r)).join(' + ')).join('<span class="or">or</span>');

function state(i) {
  if (count(i)) return `<span class="done">Done (${count(i)}×)</span>`;
  const why = blockers(i);
  return why.length ? `<span class="locked">First ${esc(why.join(', '))}</span>` : '<span class="ready">Available now</span>';
}

function row(i) {
  const needs = groupText(i);
  const source = i.recipes.length ? recipeText(i) : i.unlockLevel !== undefined ? `Beat ${esc(data.levels[i.unlockLevel].name)}` : 'Level-up choice';
  return `<div class="row"><div class="name">${itemIcon(i)}${esc(i.name)}</div><div>${source}${needs ? `<div class="dim">Play ${esc(needs)}</div>` : ''}${closedParts(i).map(p => `<div class="dim">${p === i ? 'It' : esc(p.name)} shows only while you hold ${openerText(p)}${advisor.openers(p).length < p.offeredWith.ids.length ? ', or an evolution with the same effect' : ''}</div>`).join('')}</div><div class="state">${state(i)}</div></div>`;
}

function visible(entry, done, text, dlc) {
  const set = $('set').value, query = $('search').value.trim().toLowerCase();
  return (!$('missing').checked || !done) && (set === 'all' || (set === 'dlc') === dlc) && (!query || text.toLowerCase().includes(query));
}

function itemList(kind) {
  const shown = data.items.filter(i => i.kind === kind && visible(i, count(i), [i.name, groupText(i), ...i.recipes.flatMap(r => parts(i, r).map(p => p.name))].join(' '), i.dlc));
  const rank = i => count(i) ? 2 : blockers(i).length ? 1 : 0;
  return shown.sort((a, b) => rank(a) - rank(b)).map(row).join('');
}

function enemyList() {
  return data.levels.map(level => {
    const shown = data.enemies.filter(e => e.level === level.id && visible(e, enemyCount(e), `${e.name} ${level.name}`, level.dlc));
    return shown.length ? `<h2>${esc(level.name)}</h2>` + shown.map(e => `<div class="row"><div class="name">${icon(`enemy-${e.level}-${e.id}`)}${esc(e.name)}</div><div></div><div class="state">${enemyCount(e) ? `<span class="done">${enemyCount(e)} defeated</span>` : '<span class="ready">Not defeated</span>'}</div></div>`).join('') : '';
  }).join('');
}

function runList() {
  const missing = data.items.filter(i => !count(i) && visible(i, 0, [i.name, groupText(i)].join(' '), i.dlc));
  const byCharacter = data.characters.map(c => ({ c, open: hasCharacter(c.id), items: missing.filter(i => characterGroups(i).flat().includes(c.id)) })).filter(x => x.items.length);
  byCharacter.sort((a, b) => b.open - a.open || b.items.length - a.items.length);
  const balls = missing.filter(i => i.kind === 'ball' && !blockers(i).length);
  return (balls.length ? `<h2>Balls you can make now</h2>${balls.map(row).join('')}` : '')
    + byCharacter.map(x => `<h2>${icon(`character-${x.c.id}`)}${esc(x.c.name)}${x.open ? '' : ' <span class="dim">(not unlocked)</span>'}</h2>${x.items.map(row).join('')}`).join('');
}

// The game counts the wins of each playthrough separately, so this uses the playthrough with the most wins.
function levelWins(level) {
  const wins = progress.wins.map(playthrough => playthrough[level]);
  const best = wins.reduce((a, b) => b.length > a.length ? b : a);
  return { characters: best, playthrough: wins.indexOf(best) };
}

const characterNames = list => list.map(c => `<span style="white-space:nowrap">${icon(`character-${c.id}`, true)}${esc(c.name)}</span>`).join(', ');

// The False Messiah. The achievements need 30 of the 31 characters, so the list never asks for this one.
const SKIPPED_CHARACTER = 22;

// Returns how far the save is, and what is still missing. Some achievements have no value in the save.
function achievementProgress(a) {
  if (a.level !== undefined) {
    const { characters, playthrough } = levelWins(a.level), left = a.goal - characters.length;
    const missing = data.characters.filter(c => c.id !== SKIPPED_CHARACTER && !characters.includes(c.id));
    const text = a.goal > 1 && left > 0 ? `${missing.length > left ? `Win with ${left} of these` : 'Still to win with'}${playthrough ? ` in New Game+ ${playthrough}` : ''}: ${characterNames(missing)}` : '';
    return { n: characters.length, goal: a.goal, text };
  }
  if (a.character !== undefined) {
    const levels = data.levels.filter(l => !l.dlc), missing = levels.filter(l => !progress.wins.some(p => p[l.id].includes(a.character)));
    return { n: levels.length - missing.length, goal: levels.length, text: missing.length ? `Still to win: ${esc(missing.map(l => l.name).join(', '))}` : '' };
  }
  if (a.value) return { n: progress.totals[a.value], goal: a.goal, text: '' };
  if (a.id === 'complete_dlc_encyclopedia') {
    const items = data.items.filter(i => i.dlc), enemies = data.enemies.filter(e => data.levels[e.level].dlc);
    const missingItems = items.filter(i => !count(i)), missingEnemies = enemies.filter(e => !progress.firstEnemies.includes(`${e.level}:${e.id}`));
    const names = [...withIcons(missingItems), ...missingEnemies.map(e => esc(e.name))], goal = items.length + enemies.length;
    return { n: goal - names.length, goal, text: names.length ? `Missing: ${names.slice(0, 10).join(', ')}${names.length > 10 ? ` and ${names.length - 10} more` : ''}` : '' };
  }
  return null;
}

function achievementIcon(a) {
  return a.character !== undefined ? icon(`character-${a.character}`) : a.item ? icon(a.item) : '';
}

function achievementList() {
  const unlocked = progress.unlocked;
  const entries = data.achievements.map(a => {
    const p = achievementProgress(a), reached = Boolean(p) && p.n >= p.goal;
    return { a, p, reached, done: unlocked ? a.id in unlocked : reached };
  });
  const row = ({ a, p, reached, done }) => {
    const state = done ? `<span class="done">${unlocked ? `Done ${new Date(unlocked[a.id] * 1000).toLocaleDateString()}` : 'Reached in the save'}</span>`
      : reached ? '<span class="ready">Reached in the save, not yet in Steam</span>'
      : p ? `<span class="ready">${p.n.toLocaleString()} / ${p.goal.toLocaleString()}</span>` : '<span class="dim">Not done</span>';
    return `<div class="row"><div class="name">${achievementIcon(a)}${esc(a.name)}</div><div>${esc(a.desc)}${!done && p?.text ? `<div class="dim">${p.text}</div>` : ''}</div><div class="state">${state}</div></div>`;
  };
  const share = ({ p }) => p ? p.n / p.goal : 0;
  const shown = entries.filter(e => visible(e.a, e.done, `${e.a.name} ${e.a.desc}`, e.a.dlc)).sort((x, y) => x.done - y.done || (x.done ? 0 : share(y) - share(x)));
  const bars = [false, true].map(dlc => bar(dlc ? 'DLC achievements' : 'Base achievements', entries.filter(e => e.a.dlc === dlc), e => e.done)).join('');
  return `<div class="pair">${bars}</div>`
    + (unlocked ? '' : '<p class="dim">The Steam achievement files were not found. The list shows only what the save contains.</p>')
    + (shown.some(e => e.a.goal >= 10 && e.a.level !== undefined && !e.done) ? '<p class="dim">A win with two characters counts for both of them.</p>' : '')
    + (shown.map(row).join('') || '<p class="dim">Nothing to show. Change the filters to see more.</p>');
}

const nameList = list => withIcons(list).join(', ');
const cell = (item, side, text, best = false) => `<div class="cell ${best ? 'best' : ''}">${item ? itemIcon(item) : ''}<div><div class="top"><b>${item ? esc(item.name) : 'Other upgrade'}</b>${text ? `<span class="sub">${text}</span>` : ''}<span class="side">${side}</span></div></div></div>`;
const tile = (item, side, text) => `<div class="cell">${itemIcon(item)}<div><div class="top"><b>${esc(item.name)}</b><span class="side">${side}</span></div>${text ? `<div class="sub">${text}</div>` : ''}</div></div>`;
const shortList = (list, limit) => nameList(list.slice(0, limit)) + (list.length > limit ? ` and ${list.length - limit} more` : '');
const more = (list, limit) => list.length > limit ? `<p class="dim">And ${list.length - limit} more</p>` : '';

function optionList(options, fuser) {
  if (!options.length) return `<p class="dim">${fuser ? 'No evolution is available.' : 'The game shows no choices.'}</p>`;
  const help = options.some(o => o.best) ? '' : '<p class="dim">None of these help the encyclopedia. Pick what makes the run stronger.</p>';
  return `${help}<div>${options.map(o => cell(o.item, o.best ? '<span class="ready">Best</span>' : '', esc(o.reasons.join('. ')) || '<span class="dim">No effect on the encyclopedia</span>', o.best)).join('')}</div>`;
}

function heldList(kind, held) {
  const limit = live.slots[kind], list = held.filter(h => h.kind === kind);
  if (!limit) return '';
  const tiles = list.map(h => tile(h.item, `<span class="dim">Lvl ${h.level + 1}</span>`, h.fused ? '<span class="dim">Fused, not an ingredient</span>' : h.keepFor.length ? `<span class="ready">Keep for</span> ${shortList(h.keepFor, 2)}` : '')).join('');
  return `<h2>${kind === 'ball' ? 'Balls' : 'Passives'} <span class="${limit - list.length > 1 ? 'dim' : 'ready'}">${list.length} / ${limit}</span></h2><div class="tiles">${tiles}</div>`;
}

function targetCell(t) {
  const kind = t.item.kind === 'ball' ? 'balls' : 'passives', count = t.peak === 1 ? '1 slot' : `${t.peak} slots`;
  const text = !t.item.recipes.length ? 'Level-up choice' : t.needs.length ? `Needs ${nameList(t.needs)}${t.closed.map(n => `, and first ${openerText(n, 2)}`).join('')}` : recipeText(t.item);
  const side = {
    ok: t.ready ? '<span class="ready">Ready to evolve</span>' : t.needs.length ? '' : '<span class="done">Level up the ingredients</span>',
    tight: `<span class="ready">Keep ${count} free</span>`,
    blocked: `<span class="ready">${t.canFree ? `First ${t.item.kind === 'ball' ? 'fuse or evolve' : 'evolve'} other ${kind}` : `Needs ${count}`}</span>`,
    missed: '<span class="missed">Missed in this run</span>',
  }[t.slots];
  return cell(t.item, side, text);
}

const targetList = (title, list) => list.length ? `<div><h2>${title}</h2>${list.slice(0, 8).map(targetCell).join('')}${more(list, 8)}</div>` : '';

function wantedCell({ item, goals, openers, opens }) {
  const self = goals.some(g => g.item === item), others = goals.filter(g => g.item !== item);
  const last = others.some(g => g.needs.length === 1);
  const text = others.length ? `For ${shortList(others.map(g => g.item), 4)}` : '';
  if (openers) return cell(item, `<span class="ready">First get ${openerText(item, 2)}</span>`, text || 'Level-up choice');
  if (opens && !goals.length) return cell(item, '<span class="ready">Get this first</span>', `For ${shortList(opens, 2)}`);
  return cell(item, self ? '<span class="ready">New entry</span>' : last ? '<span class="ready">Last ingredient</span>' : '', text || 'Level-up choice');
}

function liveView() {
  if (live.error) return `<p class="dim">Cannot read the game at the moment: ${esc(live.error)}. The page tries again automatically.</p>`;
  if (live.status === 'closed') return '<p class="dim">The game is not running. Start BALL x PIT to see suggestions here.</p>';
  if (live.status !== 'run') return '<p class="dim">The game is open, but no run is active. Start a run to see suggestions here.</p>';
  const { held, targets, options, wanted } = analysis;
  const fuser = live.screen === 'fuser';
  const near = targets.filter(t => t.slots === 'tight' || (t.slots === 'ok' && t.needs.length < 2));
  const blocked = targets.filter(t => t.slots === 'blocked' || t.slots === 'missed');
  return `<p class="dim">${esc(data.levels[live.level].name)}, ${live.characters.map(id => icon(`character-${id}`, true) + esc(character(id))).join(' and ')}</p>`
    + (live.screen ? `<h2>${fuser ? 'Evolutions on screen' : 'Choices on screen'}</h2>${optionList(options, fuser)}` : '')
    + `<h2>Items to look for</h2>${wanted.length ? `<div class="cells">${wanted.slice(0, 8).map(wantedCell).join('')}</div>` : '<p class="dim">No new entry is possible with these characters, your free slots, and what you unlocked.</p>'}`
    + `<div class="pair">${targetList('Missing entries in reach', near)}${targetList('Blocked by full slots', blocked)}</div>`
    + heldList('ball', held) + heldList('passive', held);
}

function bar(label, entries, done) {
  if (!entries.length) return '';
  const n = entries.filter(done).length;
  return `<div class="bar ${n === entries.length ? 'full' : ''}">${label}<span>${n} / ${entries.length}</span><div><i style="width:${100 * n / entries.length}%"></i></div></div>`;
}

function render() {
  if (!data || !progress) return;
  analysis = live.status === 'run' ? advisor.analyse(live) : null;
  tab ??= live.status === 'run' ? 'live' : planTab();
  $('filters').hidden = tab === 'live';
  $('list').className = tab === 'live' ? 'live' : '';
  const isDlc = e => e.dlc ?? data.levels[e.level].dlc;
  $('bars').innerHTML = [true, false].map(dlc => {
    const name = dlc ? 'DLC' : 'Base', pick = list => list.filter(e => isDlc(e) === dlc);
    return bar(`${name} balls`, pick(data.items.filter(i => i.kind === 'ball')), count)
      + bar(`${name} passives`, pick(data.items.filter(i => i.kind === 'passive')), count)
      + bar(`${name} enemies`, pick(data.enemies), enemyCount);
  }).join('');
  document.querySelectorAll('[data-tab]').forEach(b => b.setAttribute('aria-pressed', b.dataset.tab === tab));
  $('list').innerHTML = (tab === 'live' ? liveView() : tab === 'runs' ? runList() : tab === 'enemies' ? enemyList() : tab === 'achievements' ? achievementList() : itemList(tab)) || '<p class="dim">Nothing to show. Change the filters to see more.</p>';
}

async function refresh() {
  try {
    if (!data) {
      data = await (await fetch('/data')).json();
      itemsByKey = new Map(data.items.map(i => [`${i.kind}-${i.id}`, i]));
      document.documentElement.classList.toggle('skin', data.hasSkin);
      advisor = createAdvisor(data.items, i => !count(i), i => !blockers(i).length);
    }
    const response = await fetch('/progress'), text = await response.text(), value = JSON.parse(text);
    if (!response.ok) throw new Error(value.error);
    $('error').textContent = '';
    $('status').textContent = `${value.file}, saved ${new Date(value.savedAt * 1000).toLocaleString()}`;
    if (text !== lastProgress) { lastProgress = text; progress = value; render(); }
  } catch (error) {
    $('error').textContent = `Cannot read the progress: ${error.message}. The page tries again every 5 seconds.`;
  }
}

const planTab = () => runList() ? 'runs' : 'achievements';

// Opens "Live run" when a run starts, and the page for the next plan when it ends on the live page.
let wasRun = false;
function followRun() {
  if (live.status === 'busy') return;
  const isRun = live.status === 'run';
  if (isRun && !wasRun) { tab = 'live'; scrollTo(0, 0); }
  if (wasRun && !isRun && tab === 'live') { tab = planTab(); scrollTo(0, 0); }
  wasRun = isRun;
}

async function refreshLive() {
  try {
    const text = await (await fetch('/live')).text();
    if (text === lastLive) return;
    lastLive = text;
    live = { counts: live.counts, ...JSON.parse(text) };
    followRun();
    render();
  } catch {
    // refresh() shows the message when the tracker does not answer.
  }
}

document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { tab = b.dataset.tab; render(); });
$('search').oninput = $('set').onchange = $('missing').onchange = render;

const audio = new AudioContext();
let lastAlert = '';

const CHOICE_SOUND = { type: 'sine', notes: [660, 880, 1320], step: 0.14, length: 0.5 };
const NEED_SOUND = { type: 'sine', notes: [587, 784], step: 0.16, length: 0.35 };
const PATH_SOUND = { type: 'triangle', notes: [392, 523, 392, 784], step: 0.2, length: 0.7 };
let soundEnd = 0;

// A sound waits for the end of the previous one, so that two sounds do not mix.
function play({ type, notes, step, length }) {
  const start = Math.max(audio.currentTime, soundEnd);
  notes.forEach((frequency, n) => {
    const at = start + n * step, tone = audio.createOscillator(), volume = audio.createGain();
    tone.type = type;
    tone.frequency.value = frequency;
    volume.gain.setValueAtTime(0.3, at);
    volume.gain.exponentialRampToValueAtTime(0.001, at + length);
    tone.connect(volume).connect(audio.destination);
    tone.start(at);
    tone.stop(at + length);
  });
  soundEnd = start + (notes.length - 1) * step + length;
}

const canPlay = () => $('sound').checked && audio.state === 'running';

// Plays when a missing evolution comes within one item for the first time in a run.
let knownPaths = null;
function alertPath() {
  if (live.status === 'busy') return;
  if (!analysis) { knownPaths = null; return; }
  const open = analysis.targets.filter(t => t.item.recipes.length && t.needs.length < 2 && !t.closed.length && (t.slots === 'ok' || t.slots === 'tight')).map(t => t.item);
  const isNew = knownPaths && open.some(i => !knownPaths.has(i));
  knownPaths = new Set([...(knownPaths || []), ...open]);
  if (isNew && canPlay()) play(PATH_SOUND);
}

// Plays one time for each set of choices that contains something important.
function alertChoice() {
  if (!live.screen) lastAlert = '';
  if (!live.screen || !analysis || !canPlay()) return;
  const { options } = analysis;
  const key = live.screen + options.map(o => o.item && `${o.item.kind}-${o.item.id}`).sort();
  if (key === lastAlert) return;
  lastAlert = key;
  const needed = new Set(analysis.wanted.map(w => w.item));
  if (options.some(o => o.important)) play(CHOICE_SOUND);
  else if (options.some(o => needed.has(o.item))) play(NEED_SOUND);
}

// Browsers block sound until the player clicks or types on the page.
const showSoundHelp = () => { $('sound-help').hidden = !$('sound').checked || audio.state === 'running'; };
audio.onstatechange = showSoundHelp;
document.addEventListener('pointerdown', () => audio.resume());
document.addEventListener('keydown', () => audio.resume());
$('sound').checked = localStorage.getItem('sound') !== 'off';
$('sound').onchange = async () => {
  localStorage.setItem('sound', $('sound').checked ? 'on' : 'off');
  showSoundHelp();
  if ($('sound').checked) { await audio.resume(); play(CHOICE_SOUND); play(NEED_SOUND); play(PATH_SOUND); }
};
showSoundHelp();

// Browsers slow down the timers of a hidden page, but not the timers of a worker.
const timer = new Worker(URL.createObjectURL(new Blob(['setInterval(() => postMessage(0), 200)'])));

async function start() {
  await refreshLive();
  await refresh();
  let ticks = 0, busy = false;
  timer.onmessage = async () => {
    if (++ticks % 25 === 0) refresh();
    if (busy) return;
    busy = true;
    await refreshLive();
    busy = false;
    alertChoice();
    alertPath();
  };
}
start();
