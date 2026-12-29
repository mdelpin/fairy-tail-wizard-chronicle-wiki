# Capacities export → wiki data

Scripts that turn a Capacities export into the data the wiki is built from.

## Running it

```sh
# unzip the newest export from wizardchronicles/capacities-exports somewhere outside this repo, then:
python3 tools/converter/convert.py "<unzipped>/FT Wizard Chronicle Wiki" /tmp/wiki-out site/src/data/slugs.json site/public
cp /tmp/wiki-out/{units,effects,lacrimas,banners,companions,enemies,events,families,slugs}.json site/src/data/
cp /tmp/wiki-out/validation-report.md tools/converter/last-validation-report.md
```

The raw export holds personal data (stars, owned units, team notes). **Never copy it into this repo.**
Only the JSON the converter writes is committed.
The unfinished Banner named `Untitled` is ignored, including in validation.

## What it publishes

- **Allowlist of object types** (`common.GAME_FOLDERS`): Characters, Skills, Effects, EffectFamilies, Parameters,
  Lacrimas, Banners, BannerArts, SkillIcons, Companions, CompanionSkills, Enemies, EnemySkills, Events, Trials,
  Issues, NeutralEffectApplications, ScalingRules, Requirements. Any other type in the space (Team Builder data,
  queries, new private types) is never read.
- **Skill layout**: every wizard skill, lacrima, companion skill and enemy skill has a `layout` with up to three
  groups (Skill, Follow-Up, Chance) of Neutral Effect Applications, their Scaling Rules and Requirements, and a
  duration resolved per effect (`skill_layout.py` has the rules). Lacrimas and companion skills are one group.
  Enemy skills may have Chance effects on the skill's own trigger without a Follow-Up. A Neutral Effect
  Application's one-way owner lists (Character, Lacrimas, Companions, Enemies) are checked against the records
  that link it. (The old per-owner Effect Applications and `applications.json` were removed on 2026-12-28.)
- **Allowlist of fields**: only the properties `convert.py` copies by name reach the output. A property
  added in Capacities stays private until it is added here on purpose.
- **Page text**: only Skill pages (the Lv.1–3 text) are published. An Event's leading paragraph
  starting `Dates from the in-game ` is read for date validation only; an unresolved discrepancy
  sets `dateSource: Conflicting`. Source prose, links, notice screenshots and every Enemy page
  body (including unverified stat tables) are dropped. Character page text is always private.
- **Wizards entered ahead of release**: a Character tagged `Unreleased` in Capacities (any case; the export writes
  `tags: [Unreleased]`) is held back even with its Attribute and skills filled in; remove the tag at release. Tags
  are never published. As a safety net, a Character with no Attribute (or no skills) is held back too, and one with
  neither Rarity nor Attribute is skipped as a template. Either way its signature lacrima is held back too; neither
  gets an address in `slugs.json` yet. Held records are listed under "Not published yet" in the report.
  A tagged wizard's Skills are held back with him, and so is a Neutral Effect Application whose owner lists
  (Character, Lacrimas, Companions, Enemies) name only unreleased records, so the committed report counts them but
  never names them. A released record that still links such an application is reported under "Skill layout"
  (by its own name only): add it to the application's owner list.
- **Signature lacrimas** list every linked signature wizard in `signatureFor`. Each one brings a copy, so the
  team builder lets a team equip the lacrima that many times (Meredy's: Meredy and Larcade).
- **Enemies**: named skills have no levels and support Normal, Special, Ultimate and Additional.
  Their effects do not enter wizard Effect Finder counts. `Constant` lasting effects display as permanent.
  A blank Skill Trigger (an interval nobody has timed) is listed in the report. Enemy/Event dates are JST calendar dates, like Banners;
  hours and source evidence stay in the Event's leading date/source paragraph in Capacities.
- **Companions** (Dragons, Exceeds, Celestial Spirits, Unison Raids): a Companion links to one Companion Skill
  (which links back); the skill's `**Lv.1**`... paragraphs are the published level text (text on the same line or
  the next), and its Skill Trigger, Skill Duration and Skill Effects are the layout. The bonus stat comes from the `bonusStat` Parameter link (shown as ATK,
  HP, DEF). Owned Effect is `ownedStart + ownedStep × stars`; an unowned card may have no step (published as null).
  Unlock stars are one constant for every companion: Lv.2 at star 1, Lv.3 at red star 2 (star 7).
  `identity` is published as written; companion identities are only compared within one companion type, and never
  with wizards. An optional `stepConfirmed` checkbox (false = inferred, not seen) is published as is and is never
  derived from `owned`. Live Issues linked through `affectedCompanionSkill` publish their Public Note on the
  companion (`issues`). A Companion Skill's `notes` stay private. A banner's `companions` links are separate from
  its wizard links.
- **Guards** that stop the run: any personal field name in the output (including `owned` and `numberOfStars`), or any sentence from a
  Character page.
- With a `public` folder as the last argument, banner art is written to `public/banner-art/<unit id>.webp`
  (old files are removed when art is unlinked).
- Wizards without a portrait in `public/portraits/` get one made from their Cover Image (640px WebP).
  Existing portraits are never replaced, so hand-edited ones (e.g. Cyberpunk Rogue's backdrop) are safe.
  To redo a portrait from Capacities, delete its file and run the converter again.
- The Wizard Roster uses 256px WebPs from `public/roster-thumbnails/`, generated from the Capacities
  **Roster Thumbnails** Image collection. Match each image title to the exact Character title, including
  `(SR)` where applicable. The converter reads the image's media link, since Capacities can suffix a
  filename when a full portrait has the same title. Cards without a thumbnail use the full portrait.
- A Banner tagged **Unreleased** is omitted, including its cover and any Banner Art used only by held
  banners. Remove the tag at release to publish it on the next export.
- Companion cover images go to `public/companions/<id>.webp` (up to 320px, with transparency).
  The converter removes stale companion WebPs.
- Companion release cards (the image linked as **Debut Card**) go to `public/companion-cards/<id>.webp`
  (up to 960px; companion cards are square, 3:4 is accepted too). `companions.json` records `card`,
  `cardWidth` and `cardHeight`; the companion page shows the card in a lightbox. Other shapes and unreadable
  files are listed in the report. A wizard or companion with no Debut Card is normal (most never get a
  release card) and is not reported. Stale card WebPs are removed.
- Enemy and Event cover images go to `public/enemies/<id>.webp` (up to 640px) and
  `public/events/<id>.webp` (up to 800px), preserving transparency.

## Checks worth reading in the report

- **Neutral Effect Applications: … list and … disagree**: an owner list (Character, Lacrimas, Companions, Enemies)
  doesn't match the records that link the application. **Nothing links to**: an application no record uses.
- **Debut banners**: a wizard with more than one Debut Banner, or a Banner and wizard that disagree.
- **Companions**: missing skill, stat, identity or introduction data, unknown owned steps, outlier progression values, and disagreements between a Companion and Banner.
- **Addresses retired**: a record was renamed or deleted, so links to its old page stop working.
- **Enemy links**: mismatched Enemy/Skill or Enemy/Event links and unused skills. Missing effects, kinds, text and
  dates are also reported.
- **Event date sources need review**: a date/source note explicitly records an unresolved discrepancy.

## If a count looks wrong

Capacities sometimes doesn't sync an object created through the MCP to the desktop app, and the export
is built by the app. Compare with the server (the connector lists what the server has). If the object
is there, make a real edit to it through the connector (re-saving the same values doesn't count). That
pushes it to the app. Reload the app and export again.

## Other files

- `common.py`: shared export reading and link resolution.
- `skill_layout.py`: duration rules and the Character-list check shared by the layouts.
- `test_companions.py`: a synthetic export in the real Companion model tests the converter, the identity rules and
  the privacy guard.
  Run it with `python3 tools/converter/test_companions.py` (PyYAML and Pillow).
- `test_enemies.py`: checks all four skill kinds, timed/permanent effects, exported links,
  source-note privacy, images, validation and the enemy skill layout.
  Run it with `python3 tools/converter/test_enemies.py` (PyYAML and Pillow).
