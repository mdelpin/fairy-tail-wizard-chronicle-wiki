// Turns a skill's layout (Skill / Follow-Up / Chance groups) into the "one box = one roll" card.
// Rules: ~/Projects/wizardchronicles/notes/skill-effect-layout.md, "Card design".
import {
  effects, baseName, valueText, familyKey, url,
  type ApplicationScaling, type LayoutEffect, type LayoutGroup, type LayoutRequirement, type SkillLayout,
} from './data';

export interface EffectLine {
  kind: 'effect'; tier: string | null; name: string; href: string | null; value: string | null;
  /** Damage values are shown in bold, as in "Damage 850% ATK". */
  strong: boolean; mechanic: string | null;
  /** The effect's definition (e.g. "HP -50% ATK per sec + DEF -20%"), opened by clicking the name. */
  note: string | null; fullName: string;
}
export interface ScalingLine { kind: 'scaling'; text: string }
export type Line = EffectLine | ScalingLine;
/** Effects sharing one target and duration, under a line such as "Self · 7s" (no line when label is null). */
export interface Block { label: string | null; lines: Line[] }
export interface Part { blocks: Block[]; foot: string[] }
export interface Box { header: string; part: Part }
export interface Section {
  label: string; target: string | null; requirement: string | null;
  guaranteed: Part; showGuaranteed: boolean; box: Box | null; foot: string[];
}
export interface Card { trigger: string; sections: Section[]; wholeBox: string | null }

const TRIGGER: Record<string, string> = {
  'Normal Attack': 'Normal attack', 'Normal Skill Hit': 'On a Normal Skill hit', 'Critical Hit': 'On a critical hit',
  'While on the Field': 'While on the field', 'Start of Battle': 'At the start of battle', 'Constant': 'Always active',
  'HP Reaches Threshold': 'When HP reaches a threshold', 'When Attacked': 'When attacked', 'On Enemy Defeated': 'When an enemy is defeated',
};
const FOLLOW_UP: Record<string, string> = {
  'After Skill Hit': 'After hit', 'Critical Hit': 'On critical hit', 'After Heal': 'After healing', 'On Transformation': 'On transformation',
};
// Words that keep their capital in a target such as "Lowest HP Ally" or "Mind Allies".
const KEEP = new Set(['HP', 'ATK', 'Ultimate', 'Special', 'Skill', 'Normal', 'Mind', 'Technique', 'Heart', 'Brave']);
export const targetText = (t: string | null) =>
  !t ? '—' : t.split(' ').map((w, i) => (i === 0 || KEEP.has(w) ? w : w.toLowerCase())).join(' ');

const pct = (c: number) => `${Math.round(c * 100)}% chance`;
/** "one roll per ally" / "one roll per target" when every effect in the roll is per ally or per target hit. */
function perRoll(list: LayoutEffect[]): string {
  const ts = new Set(list.map((e) => e.target));
  if (ts.size === 1 && ts.has('Each Ally')) return 'one roll per ally';
  if (ts.size === 1 && ts.has('Each Target Hit')) return 'one roll per target';
  return 'one roll';
}

const mechanic = (id: string) => effects.get(id)?.mechanic ?? null;
const isDamage = (e: LayoutEffect) => mechanic(e.effect) === 'Instant Damage';

function effectLine(le: LayoutEffect): EffectLine {
  const e = effects.get(le.effect);
  const fk = e ? familyKey(e) : null;
  // Only a value the skill itself states stays on the line; the tier's standard value is in the note.
  const v = le.value ? valueText({ valueOverride: le.value }, e) : null;
  return {
    kind: 'effect', tier: e?.tier ?? null, name: e ? baseName(e) : le.effect,
    href: fk ? url(`effects/${fk.key}/`) : null, value: v && v !== '—' ? v : null, strong: isDamage(le),
    mechanic: mechanic(le.effect), note: e?.gameText ?? null, fullName: e?.name ?? le.effect,
  };
}

function scalingText(r: ApplicationScaling): string {
  const basis = r.scalingBasis?.trim();
  const step = r.increasePerUnit, cap = r.maximumResult;
  if (!basis || step == null || !r.increaseValueUnit) return 'Scales: see the skill text';
  const per = basis === 'Enemy Debuff or Status Ailment'
    ? 'enemy debuff or status ailment across all enemies'
    : basis.replace(/ Ally$/, ' ally');
  const u = r.increaseValueUnit === 'Seconds' ? 's' : r.increaseValueUnit === 'Percent' ? '%' : ` ${r.increaseValueUnit}`;
  const b = (n: number) => `${n >= 0 ? '+' : ''}${n}${u}`;
  const lead = r.scalingAttribute === 'Duration' ? 'Duration ' : '';
  return `${lead}${b(step)} per ${per}${cap != null ? ` (max ${b(cap)})` : ''}`;
}

// Targets whose row already names the enemies a requirement checks (as the Target column does on enemy pages).
const CHECKED_BY_ROW: Record<string, Set<string>> = {
  Target: new Set(['Single Enemy', 'Enemies in Target Area', 'Enemies Around Target', 'Enemies in Range']),
  'Target Hit': new Set(['Each Target Hit']),
};
const ON_WHOM: Record<string, string> = { Target: ' on the target', 'Target Hit': ' on each enemy hit', Self: ' on yourself' };

/** "Requires Bleed or Burn after the hit". Says whose status counts only when the gated effects go to someone else. */
export function requirementText(r: LayoutRequirement, targets: (string | null)[]): string {
  const fam = r.families.join(r.match === 'All' ? ' and ' : ' or ');
  const what = r.state === 'Absent' ? `Requires no ${fam}` : `Requires ${fam}`;
  const row = CHECKED_BY_ROW[r.subject ?? ''];
  const named = !!row && targets.length > 0 && targets.every((t) => t && row.has(t));
  const whom = named ? '' : ON_WHOM[r.subject ?? ''] ?? '';
  const when = r.timing === 'At Attack Hit' ? ' when hit' : r.timing === 'After Attack Hits' ? ' after the hit' : '';
  return `${what}${whom}${when}`;
}

/** Groups effects by target and duration, in order. With headerTarget set, damage on that target gets no target line. */
function part(list: LayoutEffect[], headerTarget: string | null): Part {
  const blocks: Block[] = [];
  const keyOf = (e: LayoutEffect) => (headerTarget && isDamage(e) && e.target === headerTarget)
    ? '' : `${e.target}|${e.persistent ? '' : e.durationSeconds ?? ''}`;
  const index = new Map<string, Block>();
  for (const e of list) {
    const k = keyOf(e);
    let b = index.get(k);
    if (!b) {
      const dur = !e.persistent && e.durationSeconds != null ? `${e.durationSeconds}s` : null;
      b = { label: k === '' ? null : [targetText(e.target), dur].filter(Boolean).join(' · '), lines: [] };
      index.set(k, b);
      blocks.push(b);
    }
    b.lines.push(effectLine(e));
  }
  return { blocks, foot: [] };
}

/** Puts each scaling rule once, under the first line it changes; returns the rules that found no line.
 *  Same pairing as the converter: Healing scales Instant Heal values, Effect Value scales the other values. */
function placeScaling(rules: ApplicationScaling[], parts: Part[]): string[] {
  const left: string[] = [];
  for (const r of rules) {
    let placed = false;
    if (r.scalingAttribute !== 'Duration') {
      const wantHeal = r.scalingAttribute === 'Healing';
      for (const b of parts.flatMap((p) => p.blocks)) {
        const i = b.lines.findIndex((l) => l.kind === 'effect' && !!l.value && (l.mechanic === 'Instant Heal') === wantHeal);
        if (i >= 0) { b.lines.splice(i + 1, 0, { kind: 'scaling', text: scalingText(r) }); placed = true; break; }
      }
    }
    if (!placed) left.push(scalingText(r));
  }
  return left;
}

function damageTarget(list: LayoutEffect[]): string | null {
  const ts = new Set(list.filter(isDamage).map((e) => e.target));
  return ts.size === 1 ? [...ts][0] : null;
}

function section(label: string, g: LayoutGroup, chance: SkillLayout['chance']): Section {
  const target = damageTarget(g.effects);
  const guaranteed = part(g.effects, target);
  const box: Box | null = chance && chance.effects.length
    ? { header: `${pct(chance.chance)} · ${perRoll(chance.effects)}`, part: part(chance.effects, null) }
    : null;
  const parts = box ? [guaranteed, box.part] : [guaranteed];
  const left = placeScaling(g.scaling, parts);
  // Scaling with nothing to sit under: inside the box when the box holds all the effects, else at the foot.
  const foot: string[] = [];
  if (box && !g.effects.length) box.part.foot.push(...left); else foot.push(...left);
  return {
    label, target: target ? targetText(target) : null,
    requirement: g.requirement
      ? requirementText(g.requirement, [...g.effects, ...(box ? chance!.effects : [])].map((e) => e.target))
      : null,
    guaranteed, showGuaranteed: !!box && g.effects.length > 0, box, foot,
  };
}

export function skillCard(L: SkillLayout): Card {
  const raw = L.skill.trigger?.raw ?? '';
  const trigger = [TRIGGER[raw] ?? raw, L.otherCondition].filter(Boolean).join(' · ');
  const fu = L.followUp && (L.followUp.effects.length || L.chance?.effects.length || L.followUp.requirement) ? L.followUp : null;
  const sections: Section[] = [];
  if (L.skill.effects.length || !fu) {
    const label = L.skill.effects.some(isDamage) ? 'Attack' : 'Effect';
    sections.push(section(label, L.skill, fu ? null : L.chance));
  }
  if (fu) sections.push(section(FOLLOW_UP[fu.trigger?.raw ?? ''] ?? fu.trigger?.raw ?? 'Then', fu, L.chance));
  const wholeBox = L.skill.chance != null ? `${pct(L.skill.chance)} · ${perRoll(L.skill.effects)}` : null;
  return { trigger, sections, wholeBox };
}
