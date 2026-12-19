// Ranks the choices of a run by their value for the encyclopedia.
// An item counts as "missing" when the player never had it.

const MAX_LEVEL = 2; // the game stores levels 1 to 3 as 0 to 2
const IMPORTANT = 100; // only a new entry or the last ingredient of one gets this score
const NO_PASSIVES = 'The Ballbearer'; // this character has no passive slots

function createAdvisor(items, characters, isMissing, isUnlocked) {
  const byKey = new Map(items.map(i => [`${i.kind}:${i.id}`, i]));
  const get = (kind, id) => byKey.get(`${kind}:${id}`);

  // Returns the basic items that are still necessary to make `item` from the pool.
  // It removes the parts that it uses from the pool.
  function shortfall(item, pool) {
    const at = pool.indexOf(item);
    if (at >= 0) { pool.splice(at, 1); return []; }
    if (!item.recipes.length) return [item];
    let best;
    for (const recipe of item.recipes) {
      const rest = [...pool];
      const needs = recipe.flatMap(id => shortfall(get(item.kind, id), rest));
      if (!best || needs.length < best.needs.length) best = { needs, rest };
    }
    pool.splice(0, pool.length, ...best.rest);
    return best.needs;
  }
  // The item itself must not satisfy its own recipe, so start from its recipes.
  const needsFor = (item, pool) => shortfall(item, pool.filter(p => p !== item));

  function analyse(live) {
    const ids = live.characters;
    const passives = !ids.some(id => characters.find(c => c.id === id)?.name === NO_PASSIVES);
    const obtainable = i => isUnlocked(i) && (!i.characters || i.characters.some(id => ids.includes(id)));
    const held = [...live.balls.map(b => ({ ...b, kind: 'ball' })), ...live.passives.map(p => ({ ...p, kind: 'passive' }))]
      .map(h => ({ ...h, item: get(h.kind, h.id) })).filter(h => h.item);
    const pool = held.filter(h => !h.fused).map(h => h.item);
    const targets = items.filter(i => i.recipes.length && isMissing(i) && (passives || i.kind === 'ball'))
      .map(item => ({ item, needs: needsFor(item, pool) }))
      .filter(t => t.needs.length < leaves(t.item) && t.needs.every(obtainable))
      .sort((a, b) => a.needs.length - b.needs.length);

    const uses = (target, part) => needsFor(target.item, without(pool, part)).length > target.needs.length;
    const isReady = t => t.item.recipes.some(recipe => {
      const rest = held.filter(h => !h.fused && h.level >= MAX_LEVEL);
      return recipe.every(id => {
        const at = rest.findIndex(h => h.kind === t.item.kind && h.id === id);
        return at >= 0 && rest.splice(at, 1);
      });
    });

    return {
      held: held.map(h => ({ ...h, keepFor: h.fused ? [] : targets.filter(t => uses(t, h.item)).map(t => t.item) })),
      targets: targets.map(t => ({ ...t, ready: isReady(t) })),
      options: rank((live.options || []).map(o => live.screen === 'fuser' ? evolution(o) : choice(o))),
    };

    function choice(option) {
      const item = get(option.kind, option.id);
      if (!item) return { item: null, score: 0, reasons: [] };
      const reasons = [];
      let score = 0;
      if (isMissing(item)) { score += 1000; reasons.push('New encyclopedia entry'); }
      if (option.isNew) {
        const goals = targetsWith([...pool, item]);
        if (goals.length) {
          const { target, needs } = goals[0];
          score += 100 - 20 * needs.length + Math.min(goals.length, 9);
          reasons.push(needs.length ? `Step toward ${target.name}, still needs ${names(needs)}` : `Last ingredient for ${names(goals.filter(g => !g.needs.length).map(g => g.target))}`);
        }
      } else {
        const goals = targets.filter(t => uses(t, item));
        if (goals.length) {
          score += 95 - 20 * goals[0].needs.length;
          reasons.push(`Levels up an ingredient for ${names(goals.filter(g => g.needs.length === goals[0].needs.length).map(g => g.item))}`);
        }
      }
      return { item, score, reasons };
    }

    // Missing items that get closer when the pool changes from the current one to `next`.
    function targetsWith(next) {
      return items.filter(i => i.recipes.length && isMissing(i) && (passives || i.kind === 'ball'))
        .map(target => ({ target, needs: needsFor(target, next), before: needsFor(target, pool).length }))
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
      let score = 0;
      if (isMissing(item)) { score += 1000; reasons.push('New encyclopedia entry'); }
      const onward = targets.filter(t => t.item !== item && contains(t.item, item) && needsFor(t.item, next).length <= t.needs.length);
      if (onward.length) {
        score += 100 - 20 * onward[0].needs.length;
        reasons.push(`Needed for ${names(onward.map(t => t.item))}`);
      }
      const harmed = targets.filter(t => t.item !== item && needsFor(t.item, next).length > t.needs.length);
      if (harmed.length) {
        score -= 10 * Math.min(harmed.length, 9);
        reasons.push(`Uses an ingredient of ${names(harmed.map(t => t.item))}`);
      }
      return { item, score, reasons };
    }
  }

  const leaves = item => item.recipes.length ? Math.min(...item.recipes.map(r => r.reduce((n, id) => n + leaves(get(item.kind, id)), 0))) : 1;
  const contains = (item, part) => item.recipes.some(r => r.some(id => get(item.kind, id) === part || contains(get(item.kind, id), part)));
  const names = list => [...new Set(list.map(i => i.name))].join(', ');
  const without = (list, entry) => { const at = list.indexOf(entry); return at < 0 ? list : list.filter((_, i) => i !== at); };

  function rank(options) {
    const unique = options.filter((o, i) => !o.item || options.findIndex(p => p.item === o.item) === i);
    const top = Math.max(0, ...unique.map(o => o.score));
    return unique.map(o => ({ ...o, best: top > 0 && o.score === top, important: o.score >= IMPORTANT })).sort((a, b) => b.score - a.score);
  }

  return { analyse };
}

if (typeof module !== 'undefined') module.exports = { createAdvisor };
