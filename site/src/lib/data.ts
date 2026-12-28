// Typed access to the JSON the converter writes (tools/converter/convert.py).
import unitsJson from '../data/units.json';
import appsJson from '../data/applications.json';
import effectsJson from '../data/effects.json';
import familiesJson from '../data/families.json';
import lacrimasJson from '../data/lacrimas.json';
import bannersJson from '../data/banners.json';
import companionsJson from '../data/companions.json';
import enemiesJson from '../data/enemies.json';
import eventsJson from '../data/events.json';

export interface Effect {
  id: string; name: string; family: string | null; direction: string | null; tier: string | null;
  polarity: string | null; mechanic: string | null;
  value: { amount: number; unit: string } | null;
  secondary: { stat: string; direction: string; amount: number; unit: string } | null;
  gameText: string | null;
}
/** What never varies between the tiers of an effect. Mechanic, Definition and Affected Stats are read from the Effect Family object in Capacities. */
export interface EffectFamily {
  id: string; name: string; definition: string | null; mechanic: string | null;
  /** Display names of the Parameters (stats) the family changes, e.g. ['HP', 'ATK']. */
  affectedStats: string[];
  /** Families this one counters / is countered by, as entered in Capacities (the two sides stay in sync there). */
  counters: string[]; counteredBy: string[];
  /** Softer relations: a Shield absorbs part of the damage (mitigates); a Heal restores the HP lost (offsets). */
  mitigates: string[]; mitigatedBy: string[]; offsets: string[]; offsetBy: string[];
  /** 'Debuffs' or 'Buffs' for the Remove All families; null otherwise. */
  removes: string | null;
}
export interface ApplicationScaling {
  scalingAttribute?: string | null;
  scalingBasis?: string | null;
  increasePerUnit?: number | null;
  increaseValueUnit?: string | null;
  maximumNumberOfIncreases?: number | null;
  maximumResult?: number | null;
}
export interface Application {
  id: string; source: 'unit' | 'lacrima' | 'enemy'; effect: string | null; type: string | null; target: string | null;
  trigger: { events: string[]; everySeconds: number | null; raw: string } | null;
  chance: number | null; durationSeconds: number | null;
  valueOverride: { amount: number; unit: string } | null;
  condition: string | null;
  requires: { families: string[]; match: string | null; subject?: string | null } | null;
  /** How the base value or duration changes with a count, such as qualifying allies. */
  scaling?: ApplicationScaling | null;
  gameText: string | null;
}
export interface CompanionApplication extends Pick<Application, 'id' | 'effect' | 'type' | 'target' | 'trigger' | 'chance' | 'durationSeconds' | 'valueOverride' | 'condition' | 'gameText' | 'scaling'> {
  source: 'companion';
}
export interface Companion {
  id: string; name: string; type: string | null; rarity: string | null; image: string | null;
  /** Same word on the cards of one character; compared only within one companion type, never with wizards. */
  identity: string | null;
  introducedOn: string | null; introducedVia: string | null; introducedBanner: string | null;
  skillName: string | null; skillLevelFromStars: number[] | null;
  ownedStat: string | null; ownedStart: number | null; ownedStep: number | null;
  /** false = the step per star is inferred, not seen in game; null = nothing recorded. */
  stepConfirmed: boolean | null;
  levelTextSource: string | null;
  /** Lv1..Lv3 text as recorded; a card may have only Lv1. */
  gameText: Record<string, string>;
  issues: KnownIssue[];
  applications: string[];
  /** The skill in the layout's shape (one group, 2026-12-28); null in an older export. */
  layout?: SkillLayout | null;
  /** File name in public/companion-cards/: the release card linked as Debut Card (usually square), if recorded. */
  card?: string | null;
  /** Saved size of the card in pixels; null when the converter ran without a public folder. */
  cardWidth?: number | null; cardHeight?: number | null;
}
export const UNISON_RAID = 'Unison Raid';
export const COMPANION_TYPES = ['Celestial Spirit', 'Exceed', 'Dragon', UNISON_RAID] as const;
export const MAX_COMPANION_STARS = 11;
/** A live, reported fault in the game's own data; `note` is the editor's public wording. */
export interface KnownIssue { problemType: string | null; note: string }
export interface Skill {
  kind: 'Normal' | 'Special' | 'Ultimate'; name: string | null; attackRange: string | null;
  gameText: Record<string, string>; applications: string[];
  /** Editor's note (not game text). */
  notes?: string | null;
  /** Live reported faults in the game's text or numbers for this skill. */
  issues?: KnownIssue[];
  /** Game icon number (public/icons/skill/NN.webp), when recorded. */
  icon?: number | null;
  /** Where the skill text came from. */
  levelTextSource?: string | null;
  /** The skill split into its Skill, Follow-Up and Chance groups (tools/converter/skill_layout.py). */
  layout?: SkillLayout | null;
}
export interface LayoutEffect {
  effect: string; type: string | null; target: string | null;
  value: { amount: number; unit: string } | null;
  /** Seconds after the Effect Family Mechanic rule; null for instant effects or when nothing is stated. */
  durationSeconds: number | null;
  /** A lasting effect under While on the Field / Constant: no seconds are shown. */
  persistent: boolean;
}
export interface LayoutRequirement {
  families: string[]; match: string | null; subject: string | null; timing: string | null; state: string | null;
}
export interface LayoutGroup {
  trigger: { events: string[]; everySeconds: number | null; raw: string } | null;
  durationSeconds: number | null; scaling: ApplicationScaling[]; requirement: LayoutRequirement | null;
  effects: LayoutEffect[];
}
export interface SkillLayout {
  skill: LayoutGroup & { chance: number | null };
  followUp: LayoutGroup | null;
  chance: { chance: number; durationSeconds: number | null; effects: LayoutEffect[] } | null;
  selfDurationOverride: number | null;
  otherCondition: string | null;
}
/** Level Text Source value that gets the "Corrected from Japanese text" badge. */
export const CORRECTED = 'Corrected from Japanese text';
const REPORTED_BATTLE_DATA = 'Based on reported battle data';

export function skillTextSourceBadge(source?: string | null): string | null {
  return source === CORRECTED || source === REPORTED_BATTLE_DATA ? source : null;
}
export const WIKI_CREDIT = { name: 'madochro.wiki.gg', href: 'https://madochro.wiki.gg/', license: 'CC BY-SA 4.0', licenseHref: 'https://creativecommons.org/licenses/by-sa/4.0/' };
export interface Unit {
  id: string; name: string; identity: string | null; collection: string | null; rarity: string | null;
  attribute: Attribute; role: string | null; portrait: string | null; signatureLacrima: string | null;
 /** Stat the wizard's Collection screen bonus raises. The % per Level/Awaken step follows rarity (see COLLECTION_BONUS_PCT). */
  collectionBonusStat: 'ATK' | 'HP' | 'DEF' | null;
  /** Collection name starts with "New Form" (the game spreads them over several). */
  newForm: boolean;
  /** The banner the unit first became obtainable on, if recorded. */
  debutBanner: string | null;
  /** JST day (YYYY-MM-DD) the unit first became obtainable; later than the banner's start for a themed week's second wizard. */
  availableFrom: string | null;
  /** File name in public/banner-art/, if the unit's gacha art is recorded. */
  bannerArt: string | null;
  /** File name in public/cards/: the full release card (art, sprite, name plate), if recorded. */
  card?: string | null;
  skills: Skill[];
}
export interface Banner {
  id: string; name: string; type: string | null;
  /** Official JST days, YYYY-MM-DD. */
  start: string | null; end: string | null;
  /** 'Confirmed' (game or official post) or 'Calculated' (two-week rhythm); null when no date is known. */
  dateSource: string | null;
  units: string[];
  companions?: string[];
  /** File name in public/event-banners/: the event banner (cover image), if recorded. */
  cover?: string | null;
}
export interface Lacrima {
  /** signatureFor: the wizards this lacrima is a signature for. Each brings its own copy, so a team can
   *  equip it once per entry (Meredy's lacrima: Meredy and Larcade). Empty for stat lacrimas. */
  id: string; name: string; kind: 'signature' | 'generic'; signatureFor: string[];
  gameText: string | null; applications: string[];
  /** The new layout (2026-12-28): one group, in the skill layout's shape. Null in exports from before it. */
  layout?: SkillLayout | null;
  /** Where gameText came from: 'In game' or 'Corrected from Japanese text'. */
  levelTextSource?: string | null;
  /** Editor's note (not game text), e.g. behaviour tested in play. */
  notes?: string | null;
  /** Live reported faults in this lacrima's text or effect. */
  issues?: KnownIssue[];
}
export interface EnemySkill {
  kind: 'Normal' | 'Special' | 'Ultimate' | 'Additional'; name: string | null;
  icon: number | null; gameText: string | null; applications: string[];
  /** The skill in the layout's shape (Skill, Follow-Up and Chance groups; 2026-12-28); null in an older export. */
  layout?: SkillLayout | null;
  levelTextSource?: string | null;
  notes?: string;
  issues?: KnownIssue[];
}
export interface Enemy {
  id: string; name: string; type: string | null; role: string | null; image: string | null;
  /** Points a minion gives toward the Defeat Points gauge that summons the boss; null for a boss. */
  defeatPoints: number | null;
  /** What the golden version of a minion gives, and its picture; null until one has been seen. */
  goldenDefeatPoints: number | null; goldenImage: string | null;
  immuneTo: string[]; events: string[]; trials?: string[];
  /** Banners whose event challenge this boss is (Grand Battle, Event Hard Challenge). */
  banners?: string[];
  skills: EnemySkill[];
}
export interface GameEvent {
  id: string; name: string; type: string | null; start: string | null; end: string | null;
  /** Exact UTC moments, 'YYYY-MM-DDTHH:MMZ'; null when Capacities holds only a day. */
  startAt: string | null; endAt: string | null; rankingStartAt: string | null; rankingEndAt: string | null;
  image: string | null; dateSource: string | null; dateNote: string | null; enemies: string[];
}
export type Attribute = 'Brave' | 'Mind' | 'Technique' | 'Heart';

export const units = (unitsJson as Unit[]).slice().sort((a, b) => a.name.localeCompare(b.name));
const allApplications = appsJson as (Application | CompanionApplication)[];
export const applications = new Map(allApplications.filter((a) => a.source === 'unit' || a.source === 'lacrima').map((a) => [a.id, a]));
export const companionApplications = new Map(allApplications.filter((a) => a.source === 'companion').map((a) => [a.id, a]));
export const enemyApplications = new Map(allApplications.filter((a) => a.source === 'enemy').map((a) => [a.id, a]));
export const enemies = (enemiesJson as Enemy[]).slice().sort((a, b) => a.name.localeCompare(b.name));
export const events = new Map((eventsJson as GameEvent[]).map((e) => [e.id, e]));
export const companions = (companionsJson as Companion[]).slice().sort((a, b) => a.name.localeCompare(b.name));
export const companionById = new Map(companions.map((c) => [c.id, c]));
export const effects = new Map((effectsJson as Effect[]).map((e) => [e.id, e]));
export const families = new Map((familiesJson as EffectFamily[]).map((f) => [f.name, f]));
export const lacrimas = (lacrimasJson as Lacrima[]).slice().sort((a, b) => a.name.localeCompare(b.name));
export const unitById = new Map(units.map((u) => [u.id, u]));
export const lacrimaById = new Map(lacrimas.map((l) => [l.id, l]));
/** Oldest first; banners without a date at the end. */
export const banners = bannersJson as Banner[];
export const bannerById = new Map(banners.map((b) => [b.id, b]));

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** '2026-03-06' -> '6 Mar 2026' (a JST calendar day, shown as written; no time-zone shift). */
export const dayText = (d: string) => { const [y, m, dd] = d.split('-').map(Number); return `${dd} ${MONTHS[m - 1]} ${y}`; };
/** '2026-11-05T06:00Z' -> '5 Nov 2026, 06:00 UTC' (an exact moment, shown in UTC as the game's notice states it). */
export const utcText = (iso: string) => `${dayText(iso.slice(0, 10))}, ${iso.slice(11, 16)} UTC`;
/** 'Calculated' dates get an ≈ so readers can tell them from confirmed ones. */
export const bannerDates = (b: Banner) => {
  if (!b.start) return null;
  const approx = b.dateSource === 'Calculated' ? '≈ ' : '';
  return approx + dayText(b.start) + (b.end ? ` – ${dayText(b.end)}` : '');
};
/** A unit's own first-available date wins over the banner's start; the end stays the banner's. */
export const unitDates = (u: Unit, b?: Banner) => {
  if (!u.availableFrom) return b ? bannerDates(b) : null;
  // while the banner's own dates are still estimated, so is the day derived from them
  const approx = b?.dateSource === 'Calculated' ? '≈ ' : '';
  return approx + dayText(u.availableFrom) + (b?.end ? ` – ${dayText(b.end)}` : '');
};
/** JST day the game went live; wizards available from then have no debut banner. */
export const LAUNCH_DAY = '2025-12-03';
/** Wizard rarities, best first. Filters list only those present in the data. */
/** Collection bonus per Level or Awaken milestone, by rarity (N 1, R and SR 3, UR 5; confirmed in game). */
export const COLLECTION_BONUS_PCT: Record<string, number> = { N: 1, R: 3, SR: 3, UR: 5 };
/** Milestones on the Collection screen: Level 10, 20 ... 100 and Awaken 1 ... 11. */
export const COLLECTION_LEVEL_STEPS = 10;
export const COLLECTION_AWAKEN_STEPS = 11;
export const RARITIES = ['UR', 'SR', 'R', 'N'] as const;
export const raritiesIn = (list: { rarity: string | null }[]) => RARITIES.filter((r) => list.some((u) => u.rarity === r));
export const DATE_NOTE = '≈ estimated from the two-week banner cycle. Japan time; banners change at 15:00 JST.';

export const url = (path: string) => import.meta.env.BASE_URL.replace(/\/?$/, '/') + path.replace(/^\//, '');

/** Unit ids that have a portrait in public/portraits (read at build time). */
import fs from 'node:fs';
export const portraits = new Set(
  fs.existsSync('public/portraits') ? fs.readdirSync('public/portraits').map((f) => f.replace(/\.webp$/, '')) : [],
);

const rosterThumbnails = new Set(
  fs.existsSync('public/roster-thumbnails')
    ? fs.readdirSync('public/roster-thumbnails').filter((f) => f.endsWith('.webp')).map((f) => f.slice(0, -5))
    : [],
);
export const rosterPortrait = (id: string) => rosterThumbnails.has(id)
  ? url(`roster-thumbnails/${id}.webp`)
  : portraits.has(id) ? url(`portraits/${id}.webp`) : null;

// ---------- attributes ----------
export const ATTR: Record<Attribute, { kanji: string; color: string; text: string; tint: string; alt: string }> = {
  Brave: { kanji: '勇', color: '#B83A26', text: '#9E3020', tint: '184,58,38', alt: 'also shown in game as Valor, Courage or Brv' },
  Mind: { kanji: '知', color: '#2C64A8', text: '#24558F', tint: '44,100,168', alt: 'also shown in game as Wisdom or Int' },
  Technique: { kanji: '技', color: '#2D7F4F', text: '#256B42', tint: '45,127,79', alt: 'also shown in game as Skill or Tech' },
  Heart: { kanji: '心', color: '#9A700C', text: '#7A5A0A', tint: '154,112,12', alt: '' },
};
export const ATTR_ORDER: Attribute[] = ['Brave', 'Mind', 'Technique', 'Heart'];
export const ROLES = ['Melee', 'Ranged', 'Disrupt', 'Heal', 'Defense'];
/** Role icons from the game, in public/icons/role/. */
export const roleIcon = (role: string | null) => (role && ROLES.includes(role) ? url(`icons/role/${role.toLowerCase()}.webp`) : null);
/** A skill's icon, only when it has been recorded from the game (no guessing from attribute or range). */
export const skillIcon = (_u: Unit, s: Skill) => (s.icon ? url(`icons/skill/${String(s.icon).padStart(2, '0')}.webp`) : null);
export const KIND_ORDER = ['Normal', 'Special', 'Ultimate'];

// ---------- effects ----------
// Super (超級) ranks above Top (最上級); first seen on Natsu -Fire Dragon King Mode-
export const TIER_ORDER = ['Super', 'Top', 'High', 'Mid', 'Low'];

/** "Top Burn" -> "Burn"; "High ATK Increase" -> "ATK Increase" */
export function baseName(e: Effect): string {
  return e.tier && TIER_ORDER.includes(e.tier) ? e.name.replace(new RegExp('^' + e.tier + '\\s+'), '') : e.name;
}
export function direction(e: Pick<Effect, 'direction' | 'name'>): 'Up' | 'Down' | null {
  if (e.direction === 'Up' || e.direction === 'Down') return e.direction;
  if (/Increase|Up\b/.test(e.name)) return 'Up';
  if (/Decrease|Down\b/.test(e.name)) return 'Down';
  return null;
}

const UNIT_SHORT: Record<string, string> = {
  'Percent of own ATK': '% ATK', 'Percent of Own ATK': '% ATK', 'Percent of ATK per sec': '% ATK/s',
  'Percentage of Source ATK per second': '% ATK/s', 'Percent': '%', 'Seconds': 's',
  'Percent of Max HP': '% max HP', 'Percent of HP Lost': '% HP lost', 'Flat Value': '',
  "Percent of Party's Average ATK": "% of party's average ATK", "Percent of Target's ATK": "% of target's ATK",
};
const short = (u: string) => UNIT_SHORT[u] ?? ' ' + u;

/** Value shown in effect tables: the application's own value, else the effect's default (+ secondary stat). */
export function valueText(a: Pick<Application, 'valueOverride'>, e: Effect | undefined): string {
  const parts: string[] = [];
  const sign = e && e.mechanic === 'Stat Modifier' ? (direction(e) === 'Down' ? '−' : '+') : '';
  const v = a.valueOverride ?? e?.value ?? null;
  if (v) parts.push(`${sign}${v.amount}${short(v.unit)}`);
  if (e?.secondary) {
    const s = e.secondary;
    parts.push(`${s.stat} ${s.direction === 'Down' ? '−' : '+'}${s.amount}${short(s.unit)}`);
  }
  return parts.join(' · ') || '—';
}

/** Display the recorded bonus, without computing an adjusted value or duration. */
export function scalingDisplay(app: Pick<Application, 'scaling' | 'durationSeconds' | 'valueOverride'>, effect: Effect | undefined) {
  const scaling = app.scaling;
  if (!scaling) return null;

  const isDuration = scaling.scalingAttribute === 'Duration';
  const base = isDuration
    ? (app.durationSeconds == null ? '—' : `${app.durationSeconds} sec`)
    : valueText(app, effect);
  const basis = scaling.scalingBasis?.trim();
  const { increasePerUnit: step, increaseValueUnit: unit, maximumResult: cap } = scaling;
  let rule = 'See the skill text for scaling';
  if (basis && step != null && Number.isFinite(step) && unit) {
    const per = basis === 'Enemy Debuff or Status Ailment'
      ? 'enemy debuff or status ailment across all enemies'
      : basis.replace(/ Ally$/, ' ally');
    const suffix = unit === 'Seconds' ? ' sec' : short(unit);
    const bonus = (n: number) => `${n >= 0 ? '+' : ''}${n}${suffix}`;
    rule = `${bonus(step)} per ${per}`;
    if (cap != null && Number.isFinite(cap)) rule += `, up to ${bonus(cap)}`;
  }
  return { isDuration, text: base === '—' ? rule : `${base} base · ${rule}` };
}

// ---------- effect families for the finder ----------
export interface FamilyMeta {
  key: string; label: string; family: string; dir?: 'Up' | 'Down'; group: string; color: string; icon: string;
  /** Mechanic of the family and Polarity of this page's effects; the counter rules use both. */
  mechanic: string | null; polarity: string | null;
}
const ICON: Record<string, string> = {
  flame: 'M12 3c1 3 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3.5 2-5 .5 1.5 1.3 2.5 2.2 3C11.5 9 11 6 12 3z',
  drop: 'M12 3c3 4.5 6 8 6 11a6 6 0 0 1-12 0c0-3 3-6.5 6-11z',
  bolt: 'M13 2 4 14h7l-1 8 9-12h-7z',
  mute: 'M4 9v6h4l5 4V5L8 9zM16 9l5 6M21 9l-5 6',
  chain: 'M9 15l6-6M7.5 12.5l-2 2a3 3 0 0 0 4 4l2-2M16.5 11.5l2-2a3 3 0 0 0-4-4l-2 2',
  snow: 'M12 2v20M3.3 7l17.4 10M20.7 7 3.3 17M9 4l3 2 3-2M9 20l3-2 3 2',
  blind: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM3 3l18 18',
  target: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',
  healblock: 'M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10zM4 4l16 16',
  up: 'M12 19V5M6 11l6-6 6 6',
  down: 'M12 5v14M6 13l6 6 6-6',
  heal: 'M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10zM12 9v6M9 12h6',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  sparkle: 'M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z',
  barrier: 'M4 5h16v14H4zM4 12h16M12 5v14',
  star: 'M12 2l3 7 7 .6-5.3 4.7 1.6 7.2L12 17.8 5.7 21.5l1.6-7.2L2 9.6 9 9z',
  gauge: 'M4 17a8 8 0 1 1 16 0M12 17l4-6',
  reflect: 'M4 12h12M12 6l6 6-6 6M20 4v16',
};
const AILMENTS: Record<string, [string, string]> = {
  Burn: ['#C2471F', 'flame'], Bleed: ['#8E1B2C', 'drop'], Paralysis: ['#B88A00', 'bolt'],
  Silence: ['#6B4FA0', 'mute'], 'Heal Block': ['#7A2E5A', 'healblock'], Bind: ['#4F6475', 'chain'],
  Freeze: ['#2C7FA8', 'snow'], Blind: ['#4A4A4A', 'blind'], Taunt: ['#B5651D', 'target'],
};
const SUPPORT: Record<string, string> = {
  Heal: 'heal', Shield: 'shield', 'Action Block Barrier': 'barrier',
  'Critical Shield': 'shield', Invincible: 'star', 'Damage Reflection': 'reflect',
};
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

/** The finder key an effect belongs to, or null when it isn't listed (base Damage, Transformation). */
export function familyKey(e: Pick<Effect, 'family' | 'direction' | 'name' | 'mechanic' | 'polarity'>): FamilyMeta | null {
  const f = e.family;
  if (!f || f === 'Damage' || f === 'Transformation') return null;
  const base = { family: f, mechanic: e.mechanic, polarity: e.polarity };
  if (AILMENTS[f]) return { ...base, key: slug(f), label: f, group: 'Status ailments', color: AILMENTS[f][0], icon: ICON[AILMENTS[f][1]] };
  // Stat Modifier families and Gauge Modifier families split into an Up and a Down page
  if (e.mechanic === 'Stat Modifier') {
    const d = direction(e) ?? 'Up';
    return d === 'Up'
      ? { ...base, key: slug(f) + '-up', label: f + ' ↑', dir: 'Up', group: 'Stat boosts', color: '#8A6A1E', icon: ICON.up }
      : { ...base, key: slug(f) + '-down', label: f + ' ↓', dir: 'Down', group: 'Stat cuts', color: '#9E3B2A', icon: ICON.down };
  }
  if (e.mechanic === 'Gauge Modifier') {
    const d = direction(e) ?? 'Up';
    return { ...base, key: slug(f) + (d === 'Up' ? '-up' : '-down'), label: f + (d === 'Up' ? ' ↑' : ' ↓'), dir: d, group: 'Skill gauges', color: '#2F5D8A', icon: ICON.gauge };
  }
  if (e.mechanic === 'Removal') return { ...base, key: slug(f), label: f, group: 'Dispels', color: '#5B4B8A', icon: ICON.sparkle };
  return { ...base, key: slug(f), label: f, group: 'Support', color: '#2D7F4F', icon: ICON[SUPPORT[f] ?? 'sparkle'] };
}
export const GROUPS = [
  ['Status ailments', 'Damage over time and control'],
  ['Stat boosts', 'Increases for yourself and allies'],
  ['Stat cuts', 'Decreases on enemies'],
  ['Support', 'Healing and protection'],
  ['Dispels', 'Remove all buffs or debuffs'],
  ['Skill gauges', 'Speed up allies, slow down enemies'],
] as const;

/**
 * What a family page says about the family itself: its Definition when one is entered, otherwise, for a
 * Stat Modifier family, a line built from its Affected Stats ("Modifies ATK"). Stat families have no
 * Definition on purpose, since Mechanic and Affected Stats already say it all.
 */
export function familyBlurb(name: string): string | null {
  const f = families.get(name);
  if (!f) return null;
  if (f.definition) return f.definition;
  if (f.mechanic === 'Stat Modifier' && f.affectedStats.length) return `Modifies ${f.affectedStats.join(' and ')}`;
  return null;
}

/**
 * Mechanics that last for a while, so Remove All Debuffs / Remove All Buffs can take them off. Instant
 * damage and healing, other removals and gauge changes are over as soon as they happen. Prevention,
 * Mitigation and Reactive Damage (Damage Reflection) are left out on purpose: whether the Remove All
 * effects strip barriers, shields or a reflect is not confirmed in game, so those pairs show only when
 * entered as Counters in Capacities.
 */
const LASTING = new Set(['Stat Modifier', 'Damage Over Time', 'Control', 'Heal Over Time']);

export interface CounterLink { key: string; label: string }
/**
 * Who counters whom, per finder page. Three sources, all read from the Effect Family objects:
 * Counters (the family counters these), Countered By (the family is countered by these; the two stay in
 * sync in Capacities), and Removes (Debuffs or Buffs): a family that removes Debuffs counters every page
 * of a lasting Mechanic whose effects are Harmful, and Buffs mirrors that with Beneficial.
 * A page with no entry means "not recorded", never "nothing counters it".
 */
export function buildCounterIndex() {
  const metas = new Map<string, FamilyMeta>();
  for (const e of effects.values()) { const fm = familyKey(e); if (fm) metas.set(fm.key, fm); }
  const pagesOf = new Map<string, FamilyMeta[]>();
  for (const m of metas.values()) (pagesOf.get(m.family) ?? pagesOf.set(m.family, []).get(m.family)!).push(m);
  const edges = new Set<string>();
  const add = (counter: FamilyMeta, target: FamilyMeta) => { if (counter.key !== target.key) edges.add(`${counter.key}>${target.key}`); };
  for (const f of families.values()) {
    const mine = pagesOf.get(f.name) ?? [];
    for (const name of f.counters) for (const c of mine) for (const t of pagesOf.get(name) ?? []) add(c, t);
    for (const name of f.counteredBy) for (const t of mine) for (const c of pagesOf.get(name) ?? []) add(c, t);
    if (f.removes === 'Debuffs' || f.removes === 'Buffs') {
      const wanted = f.removes === 'Debuffs' ? 'Harmful' : 'Beneficial';
      for (const c of mine) for (const t of metas.values()) if (t.polarity === wanted && t.mechanic && LASTING.has(t.mechanic)) add(c, t);
    }
  }
  const counteredBy = new Map<string, CounterLink[]>();
  const counters = new Map<string, CounterLink[]>();
  const push = (m: Map<string, CounterLink[]>, k: string, l: CounterLink) => (m.get(k) ?? m.set(k, []).get(k)!).push(l);
  for (const edge of edges) {
    const [c, t] = edge.split('>');
    const cm = metas.get(c)!, tm = metas.get(t)!;
    push(counteredBy, t, { key: cm.key, label: cm.label });
    push(counters, c, { key: tm.key, label: tm.label });
  }
  for (const m of [counteredBy, counters]) for (const l of m.values()) l.sort((a, b) => a.label.localeCompare(b.label));
  return { counteredBy, counters, mitigation: pairIndex('mitigates', 'mitigatedBy'), offset: pairIndex('offsets', 'offsetBy') };
}

/**
 * A plain two-sided family relation (Mitigates / Mitigated By, Offsets / Offset By), per finder page.
 * Read from both sides so a link entered on only one side still shows. `does`: what this page acts on;
 * `by`: what acts on this page.
 */
function pairIndex(fwd: 'mitigates' | 'offsets', back: 'mitigatedBy' | 'offsetBy') {
  const metas = new Map<string, FamilyMeta>();
  for (const e of effects.values()) { const fm = familyKey(e); if (fm) metas.set(fm.key, fm); }
  const pagesOf = new Map<string, FamilyMeta[]>();
  for (const m of metas.values()) (pagesOf.get(m.family) ?? pagesOf.set(m.family, []).get(m.family)!).push(m);
  const edges = new Set<string>();
  const add = (a: FamilyMeta, t: FamilyMeta) => { if (a.key !== t.key) edges.add(`${a.key}>${t.key}`); };
  for (const f of families.values()) {
    const mine = pagesOf.get(f.name) ?? [];
    for (const name of f[fwd] ?? []) for (const a of mine) for (const t of pagesOf.get(name) ?? []) add(a, t);
    for (const name of f[back] ?? []) for (const t of mine) for (const a of pagesOf.get(name) ?? []) add(a, t);
  }
  const does = new Map<string, CounterLink[]>();
  const by = new Map<string, CounterLink[]>();
  const push = (m: Map<string, CounterLink[]>, k: string, l: CounterLink) => (m.get(k) ?? m.set(k, []).get(k)!).push(l);
  for (const edge of edges) {
    const [a, t] = edge.split('>');
    const am = metas.get(a)!, tm = metas.get(t)!;
    push(by, t, { key: am.key, label: am.label });
    push(does, a, { key: tm.key, label: tm.label });
  }
  for (const m of [does, by]) for (const l of m.values()) l.sort((x, y) => x.label.localeCompare(y.label));
  return { does, by };
}

export interface Match { unit: Unit; skill: Skill; app: Application; effect: Effect }
export interface LacrimaMatch { lacrima: Lacrima; app: Application; effect: Effect }
export interface CompanionMatch { companion: Companion; app: CompanionApplication; effect: Effect }

/** Everything the finder knows, indexed by family key. Built once at build time. */
export function buildFinderIndex(includeCompanions = false) {
  const meta = new Map<string, FamilyMeta>();
  const applies = new Map<string, Match[]>();
  const fromLacrimas = new Map<string, LacrimaMatch[]>();
  const fromCompanions = new Map<string, CompanionMatch[]>();
  const needs = new Map<string, { unit: Unit; skill: Skill; app: Application }[]>();
  const push = <T>(m: Map<string, T[]>, k: string, v: T) => (m.get(k) ?? m.set(k, []).get(k)!).push(v);

  // Wizards, lacrimas and supports come from the layout (2026-12-28).
  for (const unit of units) for (const skill of unit.skills) for (const app of skillUses(skill, unit.id)) {
    const effect = app.effect ? effects.get(app.effect) : undefined;
    const fm = effect && familyKey(effect);
    if (effect && fm) { meta.set(fm.key, fm); push(applies, fm.key, { unit, skill, app, effect }); }
    for (const fam of app.requires?.families ?? []) {
      if (AILMENTS[fam]) push(needs, slug(fam), { unit, skill, app });
    }
  }
  for (const lacrima of lacrimas) for (const app of lacrimaUses(lacrima)) {
    const effect = app.effect ? effects.get(app.effect) : undefined;
    const fm = effect && familyKey(effect);
    if (effect && fm) { meta.set(fm.key, fm); push(fromLacrimas, fm.key, { lacrima, app, effect }); }
  }
  if (includeCompanions) {
    for (const companion of companions) for (const app of companionUses(companion)) {
      const effect = app?.effect ? effects.get(app.effect) : undefined;
      const fm = effect && familyKey(effect);
      if (app && effect && fm) { meta.set(fm.key, fm); push(fromCompanions, fm.key, { companion, app, effect }); }
    }
  }
  return { meta, applies, fromLacrimas, fromCompanions, needs };
}

/** Plain groupings of the game's trigger wording, so lacrimas can be filtered without knowing every phrase. */
export const TRIGGER_GROUPS = ['While on the Field', 'Start of Battle', 'Repeating', 'On an event', 'When Defeated'] as const;
export type TriggerGroup = (typeof TRIGGER_GROUPS)[number];
export function triggerGroup(t: Application['trigger']): TriggerGroup | null {
  if (!t) return null;
  const raw = t.raw.toLowerCase();
  // Stat lacrimas say "Constant": a plain stat boost, kept out of the trigger filters on purpose.
  if (raw === 'constant') return null;
  if (raw === 'while on the field') return 'While on the Field';
  if (raw === 'start of battle') return 'Start of Battle';
  if (raw === 'when defeated') return 'When Defeated';
  if (t.everySeconds != null || raw.startsWith('every')) return 'Repeating';
  return 'On an event';
}
/** What a lacrima does, one row per effect it applies, for the lacrima list and its filters. */
export function lacrimaRows(l: Lacrima) {
  return lacrimaUses(l).map((app) => {
    const effect = app.effect ? effects.get(app.effect) : undefined;
    const fm = effect && familyKey(effect);
    return { app, effect, label: fm ? fm.label : effect ? baseName(effect) : null, group: triggerGroup(app.trigger) };
  });
}

// ---------- one row per effect from the skill layout (effect pages, "at a glance", later the team page) ----------
/** An effect as one row, in the shape the one-row-per-effect pages already use, plus the full requirement. */
export interface SkillUse extends Application {
  requirement: LayoutRequirement | null;
  /** For Follow-Up and Chance effects: when the follow-up happens, e.g. "on transformation"; null for "after hit". */
  followUpNote: string | null;
  /** For a Chance effect inside a skill that has its own roll: the skill's roll (0.2 for "20% then 50%"). Team Overview shows both. */
  outerChance?: number | null;
}
/** Follow-up triggers worth naming on a row; After Skill Hit is left out (decided 2026-12-28). */
const FOLLOW_UP_NOTE: Record<string, string> = { 'Critical Hit': 'on critical hit', 'After Heal': 'after healing', 'On Transformation': 'on transformation' };
const INSTANT = new Set(['Instant Damage', 'Instant Heal', 'Removal', 'Gauge Modifier']);

/**
 * Flattens a skill's Skill / Follow-Up / Chance groups into rows.
 * - Trigger: the skill's trigger for every row (a follow-up happens on the same cadence).
 * - Chance: the innermost roll the effect sits in (decided 2026-12-28): Chance-group effects take the Chance
 *   roll; Skill and Follow-Up effects take the skill's own roll, if any. No chains.
 * - Requirement and scaling come from the group that owns them: Skill for Skill effects, Follow-Up for
 *   Follow-Up and Chance effects. A scaling rule applies as in the converter: Duration to lasting effects,
 *   Healing to Instant Heal values, Effect Value to other values.
 */
export function skillUses(skill: Skill, unitId: string): SkillUse[] {
  return skill.layout ? layoutUses(skill.layout, `${unitId}/${skill.kind}`, 'unit') : [];
}
/** A lacrima's effects as rows: from its layout, or from its old Effect Applications in an older export. */
export function lacrimaUses(l: Lacrima): SkillUse[] {
  if (l.layout) return layoutUses(l.layout, `lacrima/${l.id}`, 'lacrima');
  return l.applications.flatMap((id) => {
    const app = applications.get(id);
    return app ? [{ ...app, requirement: null, followUpNote: null }] : [];
  });
}
/** A companion's skill effects as rows: from its layout, or from its old Companion Effect Applications in an older export. */
export function companionUses(c: Companion): CompanionApplication[] {
  if (c.layout) return layoutUses(c.layout, `companion/${c.id}`, 'companion' as 'unit').map((u) => ({ ...u, source: 'companion' as const }));
  return c.applications.flatMap((id) => companionApplications.get(id) ?? []);
}
function layoutUses(L: SkillLayout, idPrefix: string, source: 'unit' | 'lacrima'): SkillUse[] {
  const out: SkillUse[] = [];
  const fuRaw = L.followUp?.trigger?.raw ?? null;
  const fuNote = fuRaw && fuRaw !== 'After Skill Hit' ? FOLLOW_UP_NOTE[fuRaw] ?? fuRaw.toLowerCase() : null;
  const add = (list: LayoutEffect[], owner: LayoutGroup | null, chance: number | null, tag: string) => {
    list.forEach((e, i) => {
      const mech = effects.get(e.effect)?.mechanic ?? null;
      const rule = (owner?.scaling ?? []).find((r) => r.scalingAttribute === 'Duration'
        ? !(mech && INSTANT.has(mech))
        : !!e.value && (r.scalingAttribute === 'Healing') === (mech === 'Instant Heal')) ?? null;
      const req = owner?.requirement ?? null;
      out.push({
        id: `${idPrefix}/${tag}/${i}`, source, effect: e.effect, type: e.type, target: e.target,
        trigger: L.skill.trigger, chance, durationSeconds: e.persistent ? null : e.durationSeconds,
        valueOverride: e.value, condition: L.otherCondition,
        requires: req ? { families: req.families, match: req.match, subject: req.subject } : null,
        scaling: rule, gameText: null, requirement: req,
        followUpNote: tag === 'skill' || !L.followUp ? null : fuNote,
        outerChance: tag === 'chance' ? L.skill.chance : null,
      });
    });
  };
  add(L.skill.effects, L.skill, L.skill.chance, 'skill');
  if (L.followUp) add(L.followUp.effects, L.followUp, L.skill.chance, 'followUp');
  if (L.chance) add(L.chance.effects, L.followUp ?? L.skill, L.chance.chance, 'chance');
  return out;
}

// ---------- requirements (skill cards, effect pages, team page) ----------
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

// ---------- target groups and condition notes (shared by the Effect Finder and the team page) ----------
/** Targets are grouped for filtering; each row still shows its exact wording. */
export const TARGET_GROUPS = ['Single enemy', 'Multiple enemies', 'Self', 'Allies', 'Other'];
export const targetGroup = (t: string | null) =>
  !t ? 'Other'
  : t === 'Single Enemy' ? 'Single enemy'
  : /^(Each Target Hit|All Enemies|Enemies )/.test(t) ? 'Multiple enemies'
  : t === 'Self' ? 'Self'
  : /(Allies|Ally)$/.test(t) ? 'Allies'
  : 'Other';
/** What an effect needs before it applies: a status on the enemy, else the recorded condition text; null when unconditional. */
export const needNote = (a: Pick<Application, 'requires' | 'condition' | 'target'> & { requirement?: LayoutRequirement | null }) =>
  a.requirement ? requirementText(a.requirement, [a.target])
  : a.requires?.families?.length ? `Needs ${a.requires.families.join(' or ')} ${a.requires.subject === 'Target Hit' ? 'on each enemy hit' : 'on the target'}` : a.condition ?? null;

// ---------- short codes for the team page URL ----------
/** 32-bit FNV-1a: tiny, dependency-free, and gives the same answer at build time and in the browser. */
export function fnv1a(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}
export const CODE_LENGTH = 4;
/**
 * A record's short code, derived from its kind and slug (no registry to maintain). Units and lacrimas
 * have separate code spaces, because the team page URL always knows which one it is reading.
 */
export const shortCode = (kind: 'unit' | 'lacrima', id: string) =>
  (fnv1a(`${kind}:${id}`) % 36 ** CODE_LENGTH).toString(36).padStart(CODE_LENGTH, '0');
/** code -> id for one kind. Throws, naming both records, if two share a code, so a clash fails the build instead of breaking links. */
function codeTable(kind: 'unit' | 'lacrima', ids: string[]) {
  const byCode = new Map<string, string>();
  for (const id of ids) {
    const code = shortCode(kind, id);
    const other = byCode.get(code);
    if (other) throw new Error(`Team page short-code clash: ${kind} '${other}' and '${id}' both derive the code '${code}'. Change CODE_LENGTH or the hash before publishing, since changing codes later breaks shared team links.`);
    byCode.set(code, id);
  }
  return byCode;
}
export const unitByCode = codeTable('unit', units.map((u) => u.id));
export const lacrimaByCode = codeTable('lacrima', lacrimas.map((l) => l.id));

export const tierRank = (t: string | null) => (t ? TIER_ORDER.indexOf(t) : 9);
export const initials = (name: string) =>
  name.replace(/-.*-/, '').split(' ').filter(Boolean).slice(-2).map((w) => w[0]).join('');
