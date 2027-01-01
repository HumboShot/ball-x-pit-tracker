// Ranks the choices of a run by their value for the encyclopedia.
// An item counts as "missing" when the player never had it.

const MAX_LEVEL = 2; // the game stores levels 1 to 3 as 0 to 2

function createAdvisor(items, isMissing, isUnlocked) {
  const byKey = new Map(items.map(i => [`${i.kind}:${i.id}`, i]));
  const get = (kind, id) => byKey.get(`${kind}:${id}`);

  // Returns how to make `item` from the pool:
  //   needs: the basic items that are still necessary
  //   peak: the free slots that this needs at its worst moment
  //   net: the change in used slots when it is done (each evolution frees slots)
  //   rest: the pool without the parts that it uses
  function plan(item, pool) {
    const at = pool.indexOf(item);
    if (at >= 0) return { needs: [], peak: 0, net: 0, rest: pool.filter((_, i) => i !== at) };
    if (!item.recipes.length) return { needs: [item], peak: 1, net: 1, rest: pool };
    let best;
    for (const recipe of item.recipes) {
      let rest = pool;
      const parts = recipe.map(id => { const part = plan(get(item.kind, id), rest); rest = part.rest; return part; });
      // Make the parts that free slots first, then the parts that need the most temporary space.
      parts.sort((a, b) => (b.net <= 0) - (a.net <= 0) || (a.net <= 0 ? a.peak - b.peak : (b.peak - b.net) - (a.peak - a.net)));
      let used = 0, peak = 0;
      for (const part of parts) { peak = Math.max(peak, used + part.peak); used += part.net; }
      const needs = parts.flatMap(part => part.needs);
      const option = { needs, peak, net: used - recipe.length + 1, rest, locked: needs.filter(n => !isUnlocked(n)).length };
      if (!best || (option.locked - best.locked || needs.length - best.needs.length || peak - best.peak) < 0) best = option;
    }
    return best;
  }
  // The item itself must not satisfy its own recipe, so start from its recipes.
  const planFor = (item, pool) => plan(item, pool.filter(p => p !== item));
  const needsFor = (item, pool) => planFor(item, pool).needs;

  function analyse(live) {
    const ids = live.characters;
    const passives = live.slots.passive > 0;
    const free = { ball: live.slots.ball - live.balls.length, passive: live.slots.passive - live.passives.length };
    const obtainable = i => isUnlocked(i) && (!i.characters || i.characters.some(id => ids.includes(id)));
    const held = [...live.balls.map(b => ({ ...b, kind: 'ball' })), ...live.passives.map(p => ({ ...p, kind: 'passive' }))]
      .map(h => ({ ...h, item: get(h.kind, h.id) })).filter(h => h.item);
    const pool = held.filter(h => !h.fused).map(h => h.item);
    // The game offers some passives only while you hold one of certain items. A fused ball counts as each of its parts.
    const holds = (kind, id) => held.some(h => h.kind === kind && (h.id === id || (h.fusedWith || []).includes(id)));
    const isOffered = i => !i.offeredWith || i.offeredWith.ids.some(id => holds(i.offeredWith.kind, id));
    const goals = items.filter(i => isMissing(i) && (passives || i.kind === 'ball'))
      .map(item => ({ item, ...planFor(item, pool) }))
      .filter(t => t.needs.every(obtainable))
      .map(t => ({ ...t, ...slotState(t), closed: t.needs.filter(n => !isOffered(n)) }))
      .sort((a, b) => a.needs.length - b.needs.length || !a.item.recipes.length - !b.item.recipes.length);
    const targets = goals.filter(t => t.needs.length < leaves(t.item) || !t.item.recipes.length);

    const uses = (target, part) => needsFor(target.item, without(pool, part)).length > target.needs.length;
    const needed = wanted();
    const isReady = t => t.item.recipes.some(recipe => {
      const rest = held.filter(h => !h.fused && h.level >= MAX_LEVEL);
      return recipe.every(id => {
        const at = rest.findIndex(h => h.kind === t.item.kind && h.id === id);
        return at >= 0 && rest.splice(at, 1);
      });
    });

    return {
      held: held.map(h => ({ ...h, keepFor: h.fused ? [] : targets.filter(t => t.slots !== 'missed' && uses(t, h.item)).map(t => t.item) })),
      wanted: needed,
      targets: targets.map(t => ({ ...t, ready: isReady(t) })),
      options: rank((live.options || []).map(o => live.screen === 'fuser' ? evolution(o) : choice(o))),
    };

    // The basic items to look for. An item is worth more when it helps more entries, and when those entries need less.
    function wanted() {
      const found = new Map();
      for (const goal of goals.filter(g => g.slots === 'ok' || g.slots === 'tight')) {
        for (const item of new Set(goal.needs)) {
          if (!found.has(item)) found.set(item, { item, score: 0, goals: [] });
          const entry = found.get(item);
          entry.score += 1 / goal.needs.length;
          entry.goals.push(goal);
          if (!isOffered(item)) entry.openers = openers(item);
        }
      }
      for (const { item, score, openers: first = [] } of [...found.values()]) {
        const usable = first.filter(i => !i.recipes.length && obtainable(i) && isOffered(i) && free[i.kind] > 0);
        for (const opener of usable) {
          if (!found.has(opener)) found.set(opener, { item: opener, score: 0, goals: [] });
          const entry = found.get(opener);
          entry.score += score / usable.length + 0.01; // a single opener must come before its item
          entry.opens = [...(entry.opens || []), item];
        }
      }
      return [...found.values()].sort((a, b) => b.score - a.score);
    }

    // ok: enough slots. tight: one more unrelated item blocks it.
    // blocked: too few slots. missed: too few slots, and nothing that you hold can free one.
    function slotState({ item, peak, rest }) {
      if (peak < free[item.kind]) return { slots: 'ok' };
      if (peak <= free[item.kind]) return { slots: peak ? 'tight' : 'ok' };
      const spare = rest.filter(p => p.kind === item.kind);
      const canFree = item.kind === 'ball' ? spare.length > 1 // any two balls can fuse
        : items.some(i => i.kind === item.kind && i.recipes.some(r => {
          const left = [...spare];
          return r.every(id => { const at = left.indexOf(get(i.kind, id)); return at >= 0 && left.splice(at, 1); });
        }));
      return { slots: canFree || free[item.kind] > 0 ? 'blocked' : 'missed', canFree };
    }

    function choice(option) {
      const item = get(option.kind, option.id);
      if (!item) return { item: null, score: 0, reasons: [] };
      const reasons = [];
      let score = 0, important = false;
      if (isMissing(item)) { score += 1000; important = true; reasons.push('New encyclopedia entry'); }
      if (option.isNew) {
        const goals = targetsWith([...pool, item]).filter(g => g.peak < free[item.kind]);
        if (goals.length) {
          const { target, needs } = goals[0];
          important ||= !needs.length;
          score += 100 - 20 * needs.length + Math.min(goals.length, 9);
          reasons.push(needs.length ? `Step toward ${target.name}, still needs ${names(needs)}` : `Last ingredient for ${names(goals.filter(g => !g.needs.length).map(g => g.target))}`);
        }
        const opens = needed.find(w => w.item === item)?.opens;
        if (opens) {
          score += 50;
          reasons.push(`The game then offers ${names(opens)}`);
        }
        const lost = targets.filter(t => t.item !== item && t.item.kind === item.kind && t.peak <= free[item.kind] && planFor(t.item, [...pool, item]).peak >= free[item.kind] && t.peak);
        if (lost.length) {
          score -= 10 * Math.min(lost.length, 9);
          reasons.push(`Leaves too few slots for ${few(lost.map(t => t.item))}`);
        }
      } else {
        const goals = targets.filter(t => t.slots !== 'missed' && uses(t, item));
        if (goals.length) {
          score += 95 - 20 * goals[0].needs.length;
          reasons.push(`Levels up an ingredient for ${names(goals.filter(g => g.needs.length === goals[0].needs.length).map(g => g.item))}`);
        }
      }
      return { item, score, reasons, important };
    }

    // Missing items that get closer when the pool changes from the current one to `next`.
    function targetsWith(next) {
      return items.filter(i => i.recipes.length && isMissing(i) && (passives || i.kind === 'ball'))
        .map(target => ({ target, ...planFor(target, next), before: needsFor(target, pool).length }))
        .filter(g => g.needs.length < g.before && g.needs.every(obtainable))
        .sort((a, b) => a.needs.length - b.needs.length);
    }

    function evolution(option) {
      const item = get(option.kind, option.id);
      if (!item) return { item: null, score: 0, reasons: [] };
      const recipe = item.recipes.find(r => {
        const rest = [...pool];
        return r.every(id => { const at = rest.indexOf(get(item.kind, id)); return at >= 0 && rest.splice(at, 1); });
      });
      const next = (recipe || []).reduce((rest, id) => without(rest, get(item.kind, id)), pool).concat(item);
      const reasons = [];
      let score = 0, important = false;
      if (isMissing(item)) { score += 1000; important = true; reasons.push('New encyclopedia entry'); }
      const onward = targets.filter(t => t.item !== item && contains(t.item, item) && needsFor(t.item, next).length <= t.needs.length);
      if (onward.length) {
        score += 100 - 20 * onward[0].needs.length;
        important ||= !onward[0].needs.length;
        reasons.push(`Needed for ${names(onward.map(t => t.item))}`);
      }
      const room = free[item.kind] + (recipe ? recipe.length - 1 : 0);
      const opened = targets.filter(t => t.item !== item && t.item.kind === item.kind && t.peak > free[item.kind] && planFor(t.item, next).peak <= room);
      if (opened.length) {
        score += 40;
        reasons.push(`Makes room for ${few(opened.map(t => t.item))}`);
      }
      const harmed = targets.filter(t => t.item !== item && needsFor(t.item, next).length > t.needs.length);
      if (harmed.length) {
        score -= 10 * Math.min(harmed.length, 9);
        reasons.push(`Uses an ingredient of ${names(harmed.map(t => t.item))}`);
      }
      return { item, score, reasons, important };
    }
  }

  // The items that make the game offer `item`: the basic ones if there are any, because they are the easiest to get.
  function openers(item) {
    if (!item.offeredWith) return [];
    const all = item.offeredWith.ids.map(id => get(item.offeredWith.kind, id)), basic = all.filter(i => !i.recipes.length);
    return basic.length ? basic : all;
  }

  const leaves = item => item.recipes.length ? Math.min(...item.recipes.map(r => r.reduce((n, id) => n + leaves(get(item.kind, id)), 0))) : 1;
  const contains = (item, part) => item.recipes.some(r => r.some(id => get(item.kind, id) === part || contains(get(item.kind, id), part)));
  const names = list => [...new Set(list.map(i => i.name))].join(', ');
  const few = list => names(list.slice(0, 3)) + (list.length > 3 ? ` and ${list.length - 3} more` : '');
  const without = (list, entry) => { const at = list.indexOf(entry); return at < 0 ? list : list.filter((_, i) => i !== at); };

  function rank(options) {
    const unique = options.filter((o, i) => !o.item || options.findIndex(p => p.item === o.item) === i);
    const top = Math.max(0, ...unique.map(o => o.score));
    return unique.map(o => ({ ...o, best: top > 0 && o.score === top })).sort((a, b) => b.score - a.score);
  }

  return { analyse, openers };
}

if (typeof module !== 'undefined') module.exports = { createAdvisor };
