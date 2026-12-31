// Sorcerer Weekly: the home page notes on what is new. Wizards, companions and bosses come from the data,
// newest first by when they arrived in the game (not when they were entered), so a late catch-up entry
// sorts by its old date and never shows as new. Site features are written by hand below.
import { units, companions, enemies, events, bannerById, url, LAUNCH_DAY } from './data';

export interface BulletinItem { name: string; href: string; label: string; day: string }

/** Entries shown per note. */
export const BULLETIN_SIZE = 3;

const newest = (items: BulletinItem[]) =>
  items.sort((a, b) => b.day.localeCompare(a.day) || a.name.localeCompare(b.name)).slice(0, BULLETIN_SIZE);

/** New wizards and companions, labelled by the banner they came with. Launch-day wizards are not news. */
export function newArrivals(): BulletinItem[] {
  const items: BulletinItem[] = [];
  for (const u of units) {
    if (!u.availableFrom || u.availableFrom <= LAUNCH_DAY) continue;
    const banner = u.debutBanner ? bannerById.get(u.debutBanner) : undefined;
    items.push({ name: u.name, href: url(`characters/${u.id}/`), label: banner?.name ?? 'New wizard', day: u.availableFrom });
  }
  for (const c of companions) {
    if (!c.introducedOn || c.introducedOn <= LAUNCH_DAY) continue;
    const banner = c.introducedBanner ? bannerById.get(c.introducedBanner) : undefined;
    const kind = c.type ?? 'Companion';
    items.push({ name: c.name, href: url(`companions/${c.id}/`), label: banner ? `${banner.name} · ${kind}` : kind, day: c.introducedOn });
  }
  return newest(items);
}

/** Event and raid bosses, labelled by the banner challenge or raid they belong to. Trial bosses have
 *  neither, so they are left off. */
export function newBosses(): BulletinItem[] {
  const items: BulletinItem[] = [];
  for (const e of enemies) {
    if (e.role !== 'Boss') continue;
    const banner = (e.banners ?? []).map((id) => bannerById.get(id)).find((b) => b?.start);
    const event = e.events.map((id) => events.get(id)).find((ev) => ev?.start);
    const from = banner ? { name: banner.name, day: banner.start! } : event ? { name: event.name, day: event.start! } : null;
    if (!from) continue;
    items.push({ name: e.name, href: url(`enemies/${e.id}/`), label: e.type ? `${from.name} · ${e.type}` : from.name, day: from.day });
  }
  return newest(items);
}

/** New site features, newest first. Add one in the same pull request that ships the feature.
 *  day: the JST day it went live (YYYY-MM-DD). Keep `text` to one short sentence; no rankings or advice. */
export const FEATURES: { name: string; path: string; text: string; day: string }[] = [
  { name: 'Enemy skill cards', path: 'enemies/', text: 'Enemy skills now show their effects the way wizard skills do, with one box for each chance roll.', day: '2026-12-28' },
  { name: 'Support skill cards', path: 'companions/', text: 'Supports now show their skill effects the way wizard skills and lacrimas do, with clickable effect names.', day: '2026-12-28' },
  { name: 'Lacrima cards', path: 'lacrimas/', text: 'Lacrimas now show their effects the way skill cards do, with clickable effect names, also on each wizard\'s signature lacrima.', day: '2026-12-28' },
  { name: 'Skill cards', path: 'characters/', text: 'Wizard skills now group their effects by when they happen, with one box for each chance roll.', day: '2026-12-28' },
  { name: 'Enemy skill notes', path: 'enemies/', text: 'Enemy skill pages can now show notes about changes between raid runs.', day: '2026-12-24' },
  { name: 'Supports', path: 'companions/', text: 'The Supports directory makes room for Unison Raids alongside Celestial Spirits, Exceeds, and Dragons.', day: '2026-12-21' },
  { name: 'Secondary stat changes', path: 'team/', text: 'Team Overview now shows stat changes from effects such as Burn and Paralysis.', day: '2026-12-21' },
  { name: 'Skill source labels', path: 'characters/', text: 'Wizard skills can now show when a correction is based on reported battle data.', day: '2026-12-16' },
  { name: 'Save or share a team', path: 'team/', text: 'Bookmark a team to keep it, or send the link so others see the same team.', day: '2026-12-13' },
  { name: 'Team Overview', path: 'team/', text: 'Pick up to 7 wizards and see which effects they provide together.', day: '2026-11-11' },
  { name: 'Companions', path: 'companions/', text: 'Every Celestial Spirit, Exceed, and Dragon, with skills and star progression.', day: '2026-11-10' },
  { name: 'Events and Guild Raid', path: 'events/', text: 'Event dates and enemies, and how Guild Raid works.', day: '2026-11-05' },
];

export const newFeatures = () =>
  FEATURES.slice().sort((a, b) => b.day.localeCompare(a.day)).slice(0, BULLETIN_SIZE)
    .map((f) => ({ ...f, href: url(f.path) }));
