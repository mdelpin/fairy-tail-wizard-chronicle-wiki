"""Prototype converter: Capacities export -> published JSON + validation report.

usage: python3 convert.py <export space dir> <out_dir> [slugs.json] [public_dir]

Only the object types in common.GAME_FOLDERS are read (an allowlist), and only the fields named
below are copied. Page text is published for Skills only (plus the Public Note of a live Issue). With public_dir, banner art images are
written to <public_dir>/banner-art/<unit id>.webp, and each banner's cover image (the event
banner) to <public_dir>/event-banners/<image name>.webp (banners sharing one image share one file).
"""
import collections
import difflib
import json
import math
import os
import re
import sys
import unicodedata
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import links, load, norm_title, read, resolve, title_index  # noqa: E402
import skill_layout as skill_layout_rules  # noqa: E402
from skill_layout import num  # noqa: E402

# Fields that must never appear in published output (checked at the end as a guard)
PERSONAL = {"ownedUnit", "currentStars", "owned", "numberOfStars", "lacrimasEquipped", "equippedBy",
            "primaryTeamContribution", "secondaryTeamContribution", "teamSynergy",
            # Issues: support tickets, screenshots and dates stay in Capacities
            "evidence", "reportedOn", "affectedCharacterSkill", "affectedLacrima",
            "affectedEnemySkill", "affectedCompanionSkill"}

KINDS = ["Normal", "Special", "Ultimate"]
MAX_COMPANION_STARS = 11
# Same for every Dragon, Exceed and Celestial Spirit: Lv.2 at star 1, Lv.3 at red star 2 (star 7).
COMPANION_LEVEL_STARS = [0, 1, 7]
UNISON_RAID = "Unison Raid"
COMPANION_TYPES = ["Dragon", "Exceed", "Celestial Spirit", UNISON_RAID]
# Level Text Source: common options on Skill, Companion Skill, Enemy Skill and Lacrima.
TEXT_SOURCES = ["In game", "Corrected from Japanese text"]
SKILL_TEXT_SOURCES = [*TEXT_SOURCES, "Based on reported battle data"]
HELD_BACK = "Not published yet (entry incomplete; published once filled in)"

issues = collections.defaultdict(list)  # category -> [message]


def issue(cat, msg):
    issues[cat].append(msg)


def slugify(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "x"


def clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


UNRELEASED_TAG = "unreleased"


def tag_names(value):
    """Tag names of a record, lower-cased. The export writes `tags: [Name, ...]`; links, '#Name' and a single
    string are tolerated too."""
    if not value:
        return set()
    names = set()
    for v in value if isinstance(value, list) else [value]:
        for part in str(v).split(",") if not isinstance(value, list) else [v]:
            ln = links(str(part).strip())
            name = ln[0][0] if ln else ""
            name = name.strip().strip("'\"").lstrip("#").strip()
            if name:
                names.add(name.lower())
    return names


def write_roster_thumbnails(root, public_dir, character_titles, unit_slugs):
    from PIL import Image

    images = Path(root) / "Images"
    media = (images / "Media").resolve()
    candidates = collections.defaultdict(list)
    has_collection = False
    for path in sorted(images.glob("*.md")):
        fields, body = read(path)
        collection = fields.get("collections") or []
        if isinstance(collection, str):
            collection = [name.strip() for name in collection.split(",")]
        if "Roster Thumbnails" not in collection:
            continue
        has_collection = True
        title = clean(fields.get("title")) or path.stem
        characters = character_titles.get(norm_title(title), [])
        if len(characters) != 1:
            issue("Roster thumbnails", f"Image '{title}': expected one Character with the same title")
            continue
        slug = unit_slugs.get(characters[0])
        if slug:
            candidates[slug].append((title, body))
    if not has_collection:
        return

    destination = Path(public_dir) / "roster-thumbnails"
    destination.mkdir(parents=True, exist_ok=True)
    written = set()
    for slug, records in candidates.items():
        title, body = records[0]
        if len(records) != 1:
            issue("Roster thumbnails", f"Character '{title}': more than one image in Roster Thumbnails")
            continue
        link = re.search(r"^Media: !\[.*?\]\(\./Media/(.+)\)\s*$", body, re.M)
        source = (media / urllib.parse.unquote(link.group(1))).resolve() if link else None
        if not source or source.parent != media or not source.is_file():
            issue("Roster thumbnails", f"Image '{title}': media file is missing from the export")
            continue
        target = destination / f"{slug}.webp"
        try:
            with Image.open(source) as image:
                thumbnail = image.convert("RGBA")
            thumbnail.thumbnail((256, 256), Image.LANCZOS)
            thumbnail.save(target, "WEBP", quality=82, method=6)
        except OSError:
            issue("Roster thumbnails", f"Image '{title}': media file could not be converted")
            continue
        written.add(target)
    for path in destination.glob("*.webp"):
        if path.is_file() and path not in written:
            path.unlink()


def text_source(f, where, allowed=TEXT_SOURCES):
    """Level Text Source, checked against the allowed options; reported when empty or unknown."""
    source = clean(f.get("levelTextSource"))
    if not source:
        issue("Missing required values", f"{where}: levelTextSource is empty")
    elif source not in allowed:
        issue("Values out of range", f"{where}: levelTextSource '{source}' is not one of {', '.join(allowed)}")
    return source


def attr_name(v):
    return re.sub(r"^[^\w]+", "", v).strip() if v else None


EVENTS = ["normal attack", "normal skill hit", "special skill hit", "critical hit", "after attack hits", "after heal",
          "after skill hit",
          "when attacked", "when taking damage", "when defeated", "when incapacitated", "on enemy defeated",
          "on transformation", "hp reaches threshold", "while unit is on the field", "while on the field",
          "start of battle", "constant"]


def parse_trigger(raw, where):
    if not raw:
        return None
    every = None
    events = []
    for part in [p.strip() for p in str(raw).split(",")]:
        m = re.fullmatch(r"every (\d+(?:\.\d+)?) sec", part, re.I)
        if m:
            every = float(m.group(1))
            continue
        if part.lower() in EVENTS:
            events.append(part.lower())
        else:
            issue("Unrecognized trigger values", f"{where}: '{part}'")
    if every is not None and every.is_integer():
        every = int(every)
    return {"events": events, "everySeconds": every, "raw": raw}


MECHANICS = {"Stat Modifier", "Damage Over Time", "Instant Damage", "Instant Heal", "Heal Over Time", "Removal",
             "Control", "Prevention", "Mitigation", "Reactive Damage", "Gauge Modifier"}


LEVEL_COLS = ["Level", "Trigger", "Target", "Effect", "Tier", "Chance", "Duration", "Value", "Condition", "Notes"]


def level_texts(body):
    """'**Lv.N**' paragraphs only (companion skills have no level table)."""
    # the text follows on the same line ("**Lv.1** Every 12 sec ...") or on the next one
    return {f"Lv{m.group(1)}": m.group(2).strip()
            for m in re.finditer(r"\*\*Lv\.(\d)\*\*[ \t]*\n*(.*?)(?=\n\s*\n|\Z)", body, re.S)}


def parse_levels(body, where):
    """Skill page text: '**Lv.N**' paragraphs + one table in the standard layout."""
    texts = {}
    level_blocks = re.finditer(
        r"^\*\*Lv\.(\d)\*\*[ \t]*\n(.*?)(?=^(?:\*\*Lv\.\d+\*\*|[ \t]*\||#{1,6}[ \t]|---[ \t]*$)|\Z)",
        body, re.M | re.S,
    )
    for level in level_blocks:
        texts[f"Lv{level.group(1)}"] = level.group(2).strip()
    rows, header = [], None
    for line in body.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
            if header != LEVEL_COLS:
                issue("Level tables not in the standard layout", f"Skill '{where}': columns {header}")
                return texts, []
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        row = dict(zip(header, cells))
        if not row.get("Level", "").isdigit():
            issue("Level tables not in the standard layout", f"Skill '{where}': row without a level number")
        rows.append({k[0].lower() + k[1:]: (v or None) for k, v in row.items()})
    if header is None:
        issue("Level tables not in the standard layout", f"Skill '{where}': no table")
    return texts, rows


LEGIT_VARIANTS = re.compile(r"\b(top|high|mid|low|increase|decrease|up|down|i{1,3}|\d+)\b", re.I)


def near_duplicates(values, label):
    vals = sorted({v for v in values if v})
    seen = set()
    for i, a in enumerate(vals):
        for b in vals[i + 1:]:
            if (a, b) in seen:
                continue
            al, bl = a.lower(), b.lower()
            # Remove All Buffs / Remove All Debuffs are two different effects, one letter-pair apart
            if {al, bl} == {"remove all buffs", "remove all debuffs"}:
                continue
            # 'Top X Increase' vs 'Mid X Decrease', 'Up I' vs 'Up II', 'Every 5 sec' vs 'Every 7 sec' are real variants
            if al != bl and LEGIT_VARIANTS.sub("", al) == LEGIT_VARIANTS.sub("", bl):
                continue
            if al == bl or difflib.SequenceMatcher(None, al, bl).ratio() >= 0.9:
                issue("Near-duplicate values (typo or inconsistent spelling?)", f"{label}: '{a}' vs '{b}'")
                seen.add((a, b))


def iso_day(v):
    """Capacities writes day dates as '2026-10-30T00:00:00.000Z'; the wiki stores the JST day."""
    if not v:
        return None
    return str(v)[:10]


def iso_moment(v):
    """An exact UTC moment 'YYYY-MM-DDTHH:MMZ' from a Capacities date-and-time, or None for a plain day.
    Capacities writes day dates as T00:00:00.000Z, so a time of exactly 00:00 UTC reads as a day."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?Z$", str(v or "").strip())
    if not m or (m.group(2), m.group(3)) == ("00", "00"):
        return None
    return f"{m.group(1)}T{m.group(2)}:{m.group(3)}Z"


def companion_number(fields, prop, where, required=True):
    value = fields.get(prop)
    if type(value) in (int, float) and math.isfinite(value):
        return value
    if required or value is not None:
        issue("Missing or invalid companion values", f"{where}: {prop} needs a number")
    return None


def main(root, out, slugs_path=None, public_dir=None):
    os.makedirs(out, exist_ok=True)
    source_data = load(root)
    source_data["Banners"] = {
        s: r for s, r in source_data["Banners"].items() if clean(r["fm"].get("title")) != "Untitled"
    }
    idx = {k: title_index(v) for k, v in source_data.items()}
    unreleased = {
        folder: {stem for stem, r in records.items() if UNRELEASED_TAG in tag_names(r["fm"].get("tags"))}
        for folder, records in source_data.items()
    }
    # These records can be shared across owners. Hold them back only when every
    # named owner is unreleased; published owners can still use shared records.
    for folder, prop, owners in (
        ("CompanionSkills", "companion", "Companions"),
        ("CompanionEffectApplications", "companion", "Companions"),
        ("EnemySkills", "enemies", "Enemies"),
        ("EnemyEffectApplications", "enemy", "Enemies"),
    ):
        if not unreleased[owners]:
            continue
        for stem, r in source_data[folder].items():
            linked = {resolve(link, source_data[owners], idx[owners])[0] for link in links(r["fm"].get(prop))}
            if linked and linked <= unreleased[owners]:
                unreleased[folder].add(stem)
    # Characters and banners have existing holdback logic for signature
    # lacrimas, applications, and banner art that needs to see their records.
    data = {
        folder: {stem: r for stem, r in records.items() if stem not in unreleased[folder]}
        if folder not in ("Characters", "Banners") else records
        for folder, records in source_data.items()
    }
    for folder, stems in unreleased.items():
        if stems and folder != "Banners":
            issue(HELD_BACK, f"{folder} held back by Unreleased: {len(stems)}")
    C, S, E, EA, L, LEA, B, BA, SI = (data[k] for k in ["Characters", "Skills", "Effects", "EffectApplications",
                                                         "Lacrimas", "LacrimaEffectApplications", "Banners",
                                                         "BannerArts", "SkillIcons"])
    FAM, PAR = data["EffectFamilies"], data["Parameters"]
    companions_src = data["Companions"]
    companion_skills_src = data["CompanionSkills"]
    companion_apps_src = data["CompanionEffectApplications"]
    enemies_src, enemy_skills_src, enemy_apps_src, events_src = (
        data[k] for k in ["Enemies", "EnemySkills", "EnemyEffectApplications", "Events"])

    # address table: reuse existing slugs, mint new ones, flag collisions
    slugs = {}
    if slugs_path and os.path.exists(slugs_path):
        slugs = json.load(open(slugs_path, encoding="utf-8"))
    # forget addresses of records that no longer exist (renamed or deleted), so their old
    # addresses don't force '-2' suffixes on the records that replace them
    live = {"unit": set(C), "effect": set(E), "lacrima": set(L), "banner": set(B),
            "companion": set(companions_src),
            "enemy": set(enemies_src), "event": set(events_src),
            "application": {f"unit:{s}" for s in EA} | {f"lacrima:{s}" for s in LEA}
                           | {f"companion:{s}" for s in companion_apps_src}
                           | {f"enemy:{s}" for s in enemy_apps_src}}
    for kind, keys in live.items():
        gone = [k for k in slugs.get(kind, {}) if k not in keys]
        for k in gone:
            del slugs[kind][k]
        if gone and kind != "application":
            issue("Addresses retired (record renamed or deleted; old links to these pages stop working)",
                  f"{kind}: {len(gone)}")
    used = collections.defaultdict(dict)
    for kind in slugs:
        for key, sl in slugs[kind].items():
            used[kind][sl] = key

    def slug_for(kind, key, title):
        slugs.setdefault(kind, {})
        if key in slugs[kind]:
            return slugs[kind][key]
        base = slugify(title)
        sl = base
        if sl in used[kind] and kind != "application":
            issue("Address collisions (two records want the same page address)",
                  f"{kind}: '{title}' and '{used[kind][sl]}' both map to '{base}'")
        if sl in used[kind]:
            n = 2
            while f"{base}-{n}" in used[kind]:
                n += 1
            sl = f"{base}-{n}"
        slugs[kind][key] = sl
        used[kind][sl] = key
        return sl

    owner_keys = {"title", "character", "lacrima", "enemy", "gameText", "tags"}
    for folder, recs in data.items():
        groups = collections.defaultdict(list)
        for stem, r in recs.items():
            groups[re.sub(r"[^a-z0-9]", "", str(r["fm"].get("title", stem)).lower())].append(stem)
        for stems in groups.values():
            if len(stems) < 2:
                continue
            ignored = owner_keys | {"companions"} if folder == "CompanionEffectApplications" else owner_keys
            bodies = [{k: v for k, v in recs[s]["fm"].items() if k not in ignored} for s in stems]
            titles = " / ".join(f"'{recs[s]['fm'].get('title')}'" for s in stems)
            if all(b == bodies[0] for b in bodies):
                issue("Same record entered twice (merge into one shared record)", f"{folder}: {titles}")
            else:
                issue("Duplicate titles with different data", f"{folder}: {titles}")
        nb = sum(1 for r in recs.values() if "\xa0" in str(r["fm"].get("title", "")))
        if nb:
            issue("Titles containing a non-breaking space (handled by the converter; worth cleaning eventually)",
                  f"{folder}: {nb} titles")

    def ref(prop_value, folder, where, prop, many=False, required=False):
        res = []
        for ln in links(prop_value):
            stem, prob = resolve(ln, source_data[folder], idx[folder])
            if prob:
                issue("Broken or ambiguous links", f"{where} → {prop}: {prob}")
            elif stem in data[folder]:
                res.append(stem)
        if required and not res:
            issue("Missing required values", f"{where}: {prop} is empty")
        return res if many else (res[0] if res else None)

    # ---------- parameters and effect families
    # A Parameter is a stat from the game's stat table; its Display Name is the short form the wiki shows
    # (ATK, DEF, Evasion) and falls back to the title when empty.
    par_name = {stem: clean(r["fm"].get("displayName")) or clean(r["fm"].get("title")) or stem
                for stem, r in PAR.items()}
    fam_name = {stem: clean(r["fm"].get("title")) or stem for stem, r in FAM.items()}
    families_out = []
    for stem, r in sorted(FAM.items()):
        f, name = r["fm"], fam_name[stem]
        where = f"Effect family '{name}'"
        mechanic = clean(f.get("mechanic"))
        if not mechanic:
            issue("Effect families without a Mechanic (shown without one on the site)", name)
        elif mechanic not in MECHANICS:
            issue("Unknown Mechanic (add it to MECHANICS in convert.py and to the site if it needs handling)",
                  f"{where}: '{mechanic}'")
        families_out.append({
            "id": slugify(name), "name": name, "definition": clean(f.get("definition")), "mechanic": mechanic,
            "affectedStats": [par_name[s] for s in ref(f.get("affectedStats"), "Parameters", where,
                                                       "affectedStats", many=True)],
            "counters": [fam_name[s] for s in ref(f.get("counters"), "EffectFamilies", where, "counters", many=True)],
            "counteredBy": [fam_name[s] for s in ref(f.get("counteredBy"), "EffectFamilies", where,
                                                     "counteredBy", many=True)],
            # softer than countering: a Shield absorbs some damage (mitigates), a Heal restores HP lost (offsets)
            **{p: [fam_name[s] for s in ref(f.get(p), "EffectFamilies", where, p, many=True)]
               for p in ("mitigates", "mitigatedBy", "offsets", "offsetBy")},
            "removes": clean(f.get("removes")),
        })
    fam_by_stem = {stem: next(x for x in families_out if x["name"] == fam_name[stem]) for stem in FAM}

    # ---------- effects
    effects = []
    eff_slug = {}
    for stem, r in sorted(E.items()):
        f = r["fm"]
        t = clean(f.get("title")) or stem
        sl = slug_for("effect", stem, t)
        eff_slug[stem] = sl
        if not f.get("effectFamily"):
            issue("Missing required values", f"Effect '{t}': effectFamily is empty")
        fam_stem = ref(f.get("effectFamily"), "EffectFamilies", f"Effect '{t}'", "effectFamily")
        family = fam_by_stem.get(fam_stem)
        if not clean(f.get("polarity")):
            issue("Missing required values", f"Effect '{t}': polarity is empty")
        sec = None
        if f.get("secondaryStat"):
            sec = {"stat": f.get("secondaryStat"), "direction": f.get("secondaryDirection"),
                   "amount": f.get("secondaryValue"), "unit": f.get("secondaryUnit")}
        effects.append({
            "id": sl, "name": t, "family": family["name"] if family else None, "direction": clean(f.get("direction")),
            "tier": clean(f.get("magnitudeTier")), "polarity": clean(f.get("polarity")),
            "mechanic": family["mechanic"] if family else None,
            "value": ({"amount": f.get("defaultValue"), "unit": f.get("valueUnit")}
                      if f.get("defaultValue") is not None else None),
            "secondary": sec, "gameText": clean(f.get("gameText")),
        })
    members = collections.Counter(e["family"] for e in effects if e["family"])
    for x in families_out:
        if not members[x["name"]]:
            issue("Effect families with no Effects", x["name"])

    # ---------- applications
    applications = []
    app_slug = {}

    def application(stem, f, source, where_prefix):
        t = clean(f.get("title")) or stem
        where = f"{where_prefix} '{t}'"
        sl = slug_for("application", f"{source}:{stem}", t)
        app_slug[(source, stem)] = sl
        eff = ref(f.get("effect"), "Effects", where, "effect", required=True)
        ch = companion_number(f, "chance", where, required=False) if source in ("companion", "enemy") else f.get("chance")
        if ch is not None and not (0 < float(ch) <= 1):
            issue("Values out of range", f"{where}: chance {ch} is not between 0 and 1")
        # renamed 'Other Condition' in Capacities (Nov 2026); older exports call it condition(s)
        cond = f.get("otherCondition", f.get("condition", f.get("conditions")))
        app = {
            "id": sl, "source": source, "effect": eff_slug.get(eff) if eff else None,
            "type": clean(f.get("applicationType")), "target": clean(f.get("target")),
            "trigger": parse_trigger(f.get("activationInterval"), where), "chance": ch,
        }
        req = None
        if f.get("requiredEffectFamilies"):
            req = {"families": [fam_name[s] for s in ref(f.get("requiredEffectFamilies"), "EffectFamilies", where,
                                                         "requiredEffectFamilies", many=True)],
                   "match": clean(f.get("effectFamilyMatchRule", f.get("effectFamilyMatchingRule"))),
                   "subject": clean(f.get("effectConditionSubject")),
                   "timing": clean(f.get("effectEvaluationTiming")),
                   "state": clean(f.get("requiredEffectState"))}
        scaling = None
        if f.get("scalingAttribute"):
            scaling = {k: f.get(k) for k in ["scalingAttribute", "increasePerUnit", "increaseValueUnit",
                                              "scalingBasis", "maximumNumberOfIncreases", "maximumResult"]}
        duration, value = f.get("durationSeconds"), f.get("effectValue")
        if source in ("enemy", "companion"):
            duration = companion_number(f, "durationSeconds", where, required=False)
            value = companion_number(f, "effectValue", where, required=False)
            if duration is not None and duration < 0:
                issue("Values out of range", f"{where}: durationSeconds is negative")
            for prop in ("applicationType", "target", "activationInterval"):
                # An enemy's damage hit (e.g. an ultimate) states no interval in the game, so it may be blank.
                if prop == "activationInterval" and eff == "Damage":
                    continue
                if not f.get(prop):
                    issue("Missing required values", f"{where}: {prop} is empty")
        return {
            **app, "durationSeconds": duration,
            "valueOverride": ({"amount": value, "unit": f.get("valueUnit")}
                              if value is not None else None),
            "condition": clean(cond), "requires": req, "scaling": scaling,
            "gameText": clean(f.get("gameText")),
        }

    unit_app = {}  # old EffectApplication stem -> converted record (for the skill layout comparison)
    for stem, r in sorted(EA.items()):
        applications.append(application(stem, r["fm"], "unit", "EffectApplication"))
        unit_app[stem] = applications[-1]
        if not r["fm"].get("character"):
            issue("Orphans", f"EffectApplication '{r['fm'].get('title')}' is linked to no character")
    lacrima_app = {}  # old LacrimaEffectApplication stem -> converted record (for the lacrima layout comparison)
    for stem, r in sorted(LEA.items()):
        applications.append(application(stem, r["fm"], "lacrima", "LacrimaEffectApplication"))
        lacrima_app[stem] = applications[-1]

    def skill_icon(f, prop, where):
        icons = ref(f.get(prop), "SkillIcons", where, prop, many=True)
        if len(icons) > 1:
            issue("Skill icons", f"{where} has {len(icons)} icons; the first is used")
        if icons:
            n = SI[icons[0]]["fm"].get("number")
            if type(n) in (int, float) and 1 <= n <= 44 and n == int(n):
                return int(n)
            issue("Skill icons", f"Skill Icon '{icons[0]}' has no valid Number (1–44)")
        return None

    # ---------- issues: known errors in the game's own data
    # An issue is live while Resolution is empty. Only Problem Type and Public Note can leave Capacities,
    # and only for a live issue whose Public Note is filled in. The page body (support tickets, notes to
    # self), Evidence, dates and Status are never read.
    RESOLUTIONS = {"Fixed in Game", "Won't Fix", "Not Reproducible", "Superseded"}
    PROBLEMS = {"Truncated Text", "Conflicting Sources", "Mistranslation", "Missing Data", "Value Anomaly",
                "Wrong Wording", "Other"}
    skill_issues = collections.defaultdict(list)    # skill title -> [{"problemType", "note"}]
    lacrima_issues = collections.defaultdict(list)  # lacrima file stem -> [...]
    companion_skill_issues = collections.defaultdict(list)  # companion skill file stem -> [...]
    enemy_skill_issues = collections.defaultdict(list)  # enemy skill file stem -> [...]
    live_issues = []
    for stem, r in sorted(data["Issues"].items()):
        f = r["fm"]
        where = f"Issue '{clean(f.get('title')) or stem}'"
        resolution, problem = clean(f.get("resolution")), clean(f.get("problemType"))
        if resolution and resolution not in RESOLUTIONS:
            issue("Issues with unrecognised values", f"{where}: Resolution '{resolution}'")
        if problem not in PROBLEMS:
            issue("Issues with unrecognised values", f"{where}: Problem Type '{problem}'" if problem
                  else f"{where}: Problem Type is empty")
        skills_hit = ref(f.get("affectedCharacterSkill"), "Skills", where, "affectedCharacterSkill", many=True)
        lacrimas_hit = ref(f.get("affectedLacrima"), "Lacrimas", where, "affectedLacrima", many=True)
        enemy_hit = ref(f.get("affectedEnemySkill"), "EnemySkills", where, "affectedEnemySkill", many=True)
        companion_hit = ref(f.get("affectedCompanionSkill"), "CompanionSkills", where, "affectedCompanionSkill",
                            many=True)
        kinds_hit = [name for prop, name in (("affectedCharacterSkill", "skill"), ("affectedLacrima", "lacrima"),
                                             ("affectedEnemySkill", "enemy skill"),
                                             ("affectedCompanionSkill", "companion skill"))
                     if links(f.get(prop))]
        if not kinds_hit:
            issue("Issues linked to nothing", where)
        elif len(kinds_hit) > 1:
            issue("Issues linked to more than one kind of record", f"{where}: {', '.join(kinds_hit)}")
        if resolution:
            continue
        targets = ([S[x]["fm"].get("title", x) for x in skills_hit] + [L[x]["fm"].get("title", x) for x in lacrimas_hit]
                   + [enemy_skills_src[x]["fm"].get("title", x) for x in enemy_hit]
                   + [companion_skills_src[x]["fm"].get("title", x) for x in companion_hit])
        issue("Live game issues",
              f"{where} → {', '.join(map(str, targets)) or 'unresolved link'}")
        live_issues.append(where)
        note = f.get("publicNote")
        if note and not isinstance(note, str):
            issue("Issues with unrecognised values", f"{where}: Public Note arrived as {type(note).__name__}, not text")
            note = None
        note = clean(note)
        if not note:
            issue("Live issues without a Public Note (nothing is published for them)", where)
            continue
        entry = {"problemType": problem, "note": note}
        for x in skills_hit:
            skill_issues[norm_title(S[x]["fm"].get("title", x))].append(entry)
        for x in lacrimas_hit:
            lacrima_issues[x].append(entry)
        for x in companion_hit:
            companion_skill_issues[x].append(entry)
        for x in enemy_hit:
            enemy_skill_issues[x].append(entry)

    # ---------- skill layout (Neutral Effect Applications, Scaling Rules, Requirements; see skill_layout.py)
    NEA, SR, RQ = data["NeutralEffectApplications"], data["ScalingRules"], data["Requirements"]
    eff_mechanic = {e["id"]: e["mechanic"] for e in effects}
    char_title = {stem: clean(r["fm"].get("title")) or stem for stem, r in C.items()}
    neutral = {}
    for stem, r in sorted(NEA.items()):
        f = r["fm"]
        where = f"Neutral Effect Application '{clean(f.get('title')) or stem}'"
        eff = ref(f.get("effect"), "Effects", where, "effect", required=True)
        value = num(f.get("effectValue"))
        neutral[stem] = {
            "effect": eff_slug.get(eff) if eff else None, "type": clean(f.get("applicationType")),
            "target": clean(f.get("target")),
            "value": {"amount": value, "unit": clean(f.get("valueUnit"))} if value is not None else None,
            "_characters": [norm_title(char_title[c]) for c in ref(f.get("character"), "Characters", where, "character",
                                                       many=True)],
            # two-way partner of Lacrima Effects (added 2026-12-28)
            "_lacrimas": ref(f.get("lacrimas"), "Lacrimas", where, "lacrimas", many=True),
            # one-way list of the companions whose skill links it, like Character (added 2026-12-28)
            "_companions": ref(f.get("companions"), "Companions", where, "companions", many=True),
            # one-way list of the enemies whose skills link it, like Companions (added 2026-12-28)
            "_enemies": ref(f.get("enemies"), "Enemies", where, "enemies", many=True),
        }
        for prop in ("applicationType", "target"):
            if not f.get(prop):
                issue("Missing required values", f"{where}: {prop} is empty")
    scaling_rules = {stem: {k: r["fm"].get(k) for k in ["scalingAttribute", "increasePerUnit", "increaseValueUnit",
                                                       "scalingBasis", "maximumNumberOfIncreases", "maximumResult"]}
                     for stem, r in SR.items()}
    requirements = {}
    for stem, r in RQ.items():
        f = r["fm"]
        where = f"Requirement '{clean(f.get('title')) or stem}'"
        requirements[stem] = {
            "families": [fam_name[s] for s in ref(f.get("requiredEffectFamilies"), "EffectFamilies", where,
                                                  "requiredEffectFamilies", many=True, required=True)],
            "match": clean(f.get("effectFamilyMatchRule")), "subject": clean(f.get("effectConditionSubject")),
            "timing": clean(f.get("effectEvaluationTiming")), "state": clean(f.get("requiredEffectState"))}
    neutral_users = collections.defaultdict(set)  # neutral stem -> unit titles whose skills link it

    def skill_layout(f, where, unit_title, users=None, owners=(), enemy=False):
        """users/owners: who to record as linking each Neutral app (default: the wizard in unit_title).
        enemy: Enemy Skills (2026-12-28) may have Chance Effects on the skill's own trigger, without a Follow-Up
        Trigger ("additionally has a 30% chance ..."), and a blank Skill Trigger (an interval nobody has timed)."""
        self_override = num(f.get("selfDurationOverride"))

        def effects_of(prop, seconds, permanent):
            out = []
            for s in ref(f.get(prop), "NeutralEffectApplications", where, prop, many=True):
                n = neutral[s]
                if users is None:
                    neutral_users[s].add(norm_title(unit_title or ""))
                else:
                    users[s].update(owners)
                secs, persistent = skill_layout_rules.resolve_duration(
                    eff_mechanic.get(n["effect"]), n["target"], seconds, self_override, permanent)
                out.append({k: v for k, v in n.items() if not k.startswith("_")}
                           | {"durationSeconds": secs, "persistent": persistent})
            return out

        def group(trigger_prop, chance_prop, dur_prop, effects_prop, scaling_prop, req_prop, permanent_from=None):
            trigger = parse_trigger(f.get(trigger_prop), where) if trigger_prop else None
            events = set((trigger or permanent_from or {"events": []})["events"])
            seconds = num(f.get(dur_prop))
            g = {"effects": effects_of(effects_prop, seconds, bool(events & skill_layout_rules.PERMANENT_EVENTS))}
            if trigger_prop:
                g["trigger"] = trigger
            if chance_prop:
                g["chance"] = num(f.get(chance_prop))
                if g["chance"] is not None and not 0 < g["chance"] <= 1:
                    issue("Values out of range", f"{where}: {chance_prop} {g['chance']} is not between 0 and 1")
            g["durationSeconds"] = seconds
            if scaling_prop:
                g["scaling"] = [scaling_rules[s] for s in ref(f.get(scaling_prop), "ScalingRules", where,
                                                              scaling_prop, many=True)]
            if req_prop:
                rq = ref(f.get(req_prop), "Requirements", where, req_prop)
                g["requirement"] = requirements.get(rq)
            return g

        sk = group("skillTrigger", "skillChance", "skillDuration", "skillEffects", "skillScaling", "skillRequirement")
        fu = group("followUpTrigger", None, "followUpDuration", "followUpEffects", "followUpScaling",
                   "followUpRequirement")
        bare_chance = enemy and not fu["trigger"] and not fu["effects"]
        ch = group(None, "followUpChance", "chanceDuration", "chanceEffects", None, None,
                   permanent_from=sk.get("trigger") if bare_chance else fu.get("trigger"))
        has_follow = bool(fu["effects"] or (ch["effects"] and not bare_chance))
        if has_follow and not fu["trigger"]:
            issue("Skill layout", f"{where}: Follow-Up or Chance effects but no Follow-Up Trigger")
        if not has_follow and (fu["trigger"] or fu["requirement"] or fu["scaling"]):
            issue("Skill layout", f"{where}: Follow-Up Trigger, Requirement or Scaling without Follow-Up effects")
        if ch["effects"] and ch["chance"] is None:
            issue("Skill layout", f"{where}: Chance Effects but no Follow-Up Chance")
        if sk["effects"] and not sk["trigger"]:
            if enemy:
                issue("Enemy skills without a Skill Trigger (left blank until the interval is timed)", where)
            else:
                issue("Skill layout", f"{where}: Skill Effects but no Skill Trigger")
        return {"skill": sk, "followUp": fu if (has_follow or fu["trigger"]) else None,
                "chance": ch if ch["effects"] else None, "selfDurationOverride": self_override,
                "otherCondition": clean(f.get("otherCondition"))}

    # ---------- skills
    skill_by_title = {}
    used_apps = set()
    for stem, r in sorted(S.items()):
        f, body = r["fm"], r["body"] or ""
        u = links(f.get("unit"))
        unit_title = u[0][0] if u else None
        apps = []
        for ln in links(f.get("effectApplications")):
            stem, prob = resolve(ln, EA, idx["EffectApplications"])
            if prob and prob.startswith("ambiguous"):
                # identical duplicates: pick the copy that names this unit as its character
                cands = [s for s in idx["EffectApplications"].get(norm_title(ln[0]), [])
                         if any(x[0] == unit_title for x in links(EA[s]["fm"].get("character")))]
                if len(cands) == 1:
                    stem, prob = cands[0], None
            if prob:
                issue("Broken or ambiguous links", f"Skill '{f.get('title')}' → effectApplications: {prob}")
            else:
                apps.append(stem)
                used_apps.add(stem)
        title = norm_title(f.get("title"))
        texts, table = parse_levels(body, title)
        icon = skill_icon(f, "skillIcons", f"Skill '{title}'")
        layout = skill_layout(f, f"Skill '{title}'", unit_title)
        if apps and not (layout["skill"]["effects"] or layout["followUp"] or layout["chance"]):
            issue("Skill layout: not filled in yet", title)
        elif apps:
            reasons, lines = skill_layout_rules.compare(
                unit_title, f.get("kind"),
                skill_layout_rules.old_facts([unit_app[a] for a in apps if a in unit_app], f.get("kind"),
                                             eff_mechanic),
                skill_layout_rules.new_facts(layout, eff_mechanic))
            for line in lines:
                issue("Skill layout differs from the old Effect Applications", f"{title}: {line}")
            if reasons:
                issue("Skill layout: approved corrections (expected differences)", f"{title}: {'; '.join(reasons)}")
        skill_by_title[title] = {
            "kind": f.get("kind"), "name": clean(f.get("skillName")), "unit": unit_title,
            "attackRange": clean(f.get("attackRange")),
            "gameText": texts, "levelTable": table, "_apps": apps,
            # the new layout (three groups of Neutral Effect Applications); not shown on the site yet
            "layout": layout,
            # game icon number (public/icons/skill/NN.webp), recorded from the game; no icon is shown without one
            "icon": icon,
            # where the skill text came from: 'In game' or 'Corrected from Japanese text'
            "levelTextSource": text_source(f, f"Skill '{title}'", SKILL_TEXT_SOURCES),
            # editor's note (not game text), e.g. a suspected error in the game's numbers
            "notes": clean(f.get("notes")),
        }
    for title, found in skill_issues.items():
        skill_by_title[title]["issues"] = found
    for line in skill_layout_rules.character_mismatches(
            {clean(NEA[s]["fm"].get("title")) or s: (n["_characters"], neutral_users.get(s, set()))
             for s, n in neutral.items()}):
        issue("Neutral Effect Applications: Character list and skills disagree", line)
    for stem, r in EA.items():
        if stem not in used_apps:
            issue("Effect applications no skill links to",
                  f"'{norm_title(r['fm'].get('title'))}' (characters: "
                  f"{', '.join(x[0] for x in links(r['fm'].get('character'))) or 'none'})")

    # ---------- banners (slugs first: units and banners point at each other)
    ban_slug = {}
    held_banners = set()
    for stem, r in sorted(B.items()):
        fields = r["fm"]
        title = clean(fields.get("title")) or stem
        if UNRELEASED_TAG in tag_names(fields.get("tags")):
            held_banners.add(stem)
            continue
        ban_slug[stem] = slug_for("banner", stem, title)
    if held_banners:
        issue(HELD_BACK, f"Banners tagged Unreleased: {len(held_banners)}")

    # ---------- companions (separate applications, shared effect definitions)
    companion_slug = {}
    companions = []
    companion_images = {}
    companion_apps = {}
    for stem, r in sorted(companion_apps_src.items()):
        companion_apps[stem] = application(stem, r["fm"], "companion", "CompanionEffectApplication")

    # A Companion Skill names its companion and its applications; applications also list the companions that
    # use them. The skill is the source for the page; disagreements are reported.
    skill_of, skill_apps = {}, {}  # companion stem -> skill stem; skill stem -> [application stems]
    skill_layouts = {}  # skill stem -> layout
    neutral_companions = collections.defaultdict(set)  # neutral stem -> companion stems whose skill links it

    def companion_layout(f, where, owners):
        """A companion skill is one group (checked 2026-12-28): Skill Trigger, Skill Duration, Skill Effects,
        in the skill layout's shape so the site reads it like wizard skills and lacrimas."""
        trigger = parse_trigger(f.get("skillTrigger"), where)
        seconds = num(f.get("skillDuration"))
        effects = []
        for s in ref(f.get("skillEffects"), "NeutralEffectApplications", where, "skillEffects", many=True):
            n = neutral[s]
            neutral_companions[s].update(owners)
            secs, persistent = skill_layout_rules.resolve_duration(
                eff_mechanic.get(n["effect"]), n["target"], seconds, None, False)
            effects.append({k: v for k, v in n.items() if not k.startswith("_")}
                           | {"durationSeconds": secs, "persistent": persistent})
        if effects and not trigger:
            issue("Missing required values", f"{where}: Skill Effects but no Skill Trigger")
        return {"skill": {"trigger": trigger, "chance": None, "durationSeconds": seconds, "scaling": [],
                          "requirement": None, "effects": effects},
                "followUp": None, "chance": None, "selfDurationOverride": None, "otherCondition": None}

    for stem, r in sorted(companion_skills_src.items()):
        f = r["fm"]
        where = f"CompanionSkill '{clean(f.get('title')) or stem}'"
        owners = ref(f.get("companion"), "Companions", where, "companion", many=True)
        if len(owners) != 1:
            issue("Companion skills", f"{where}: names {len(owners)} companions (needs exactly one)")
        for owner in owners:
            if owner in skill_of:
                issue("Companion skills", f"Companion '{owner}' has more than one skill")
            skill_of[owner] = stem
        skill_apps[stem] = list(dict.fromkeys(
            ref(f.get("effectApplications"), "CompanionEffectApplications", where, "effectApplications", many=True)))
        skill_layouts[stem] = companion_layout(f, where, owners)
    used_companion_apps = {a for apps in skill_apps.values() for a in apps}
    for stem, r in sorted(companion_apps_src.items()):
        if stem not in used_companion_apps:
            issue("Companion applications no skill links to", f"'{norm_title(r['fm'].get('title'))}'")
        users = set(ref(r["fm"].get("companion"), "Companions", f"CompanionEffectApplication '{stem}'", "companion",
                        many=True))
        by_skill = {c for c, sk in skill_of.items() if stem in skill_apps.get(sk, [])}
        if users != by_skill:
            for c in sorted(users ^ by_skill):
                issue("Companion applications and skills disagree",
                      f"'{norm_title(r['fm'].get('title'))}': {c} is listed on the "
                      f"{'application only' if c in users else 'skill only'}")

    for stem, r in sorted(companions_src.items()):
        f = r["fm"]
        name = clean(f.get("title")) or stem
        where = f"Companion '{name}'"
        # A companion entered ahead of release stays unpublished (and off its banner) until it has a type and rarity.
        held = [p for p in ("companionType", "rarity") if not clean(f.get(p))]
        if held:
            issue(HELD_BACK, f"{where}: no {' or '.join(held)} yet")
            continue
        slug = slug_for("companion", stem, name)
        companion_slug[stem] = slug

        skill_stem = skill_of.get(stem)
        sf = companion_skills_src[skill_stem]["fm"] if skill_stem else {}
        if not skill_stem:
            issue("Missing required values", f"{where}: no Companion Skill names this companion")
        for ln in links(f.get("companionSkill")):
            if skill_stem and norm_title(ln[0]) != norm_title(sf.get("title", "")):
                issue("Companion skills", f"{where}: its Companion Skill field and the skill's Companion field disagree")
        app_stems = skill_apps.get(skill_stem, [])
        apps = [companion_apps[a] for a in app_stems]
        text = level_texts(companion_skills_src[skill_stem]["body"] or "") if skill_stem else {}
        source = clean(sf.get("levelTextSource"))
        if skill_stem and not text:
            issue("Missing required values", f"{where}: skill has no '**Lv.1**' text")
        layout = skill_layouts.get(skill_stem)
        if layout and layout["skill"]["effects"] and apps:
            # compared after the hold-back, so the report names nothing of an unreleased companion
            reasons, lines = skill_layout_rules.compare(
                name, "Companion", skill_layout_rules.old_facts(apps, None, eff_mechanic),
                skill_layout_rules.new_facts(layout, eff_mechanic))
            old_triggers = {(a["trigger"] or {}).get("raw") for a in apps}
            if old_triggers != {(layout["skill"]["trigger"] or {}).get("raw")}:
                lines.append(f"trigger differs. Old: {sorted(map(str, old_triggers))}. "
                             f"New: {(layout['skill']['trigger'] or {}).get('raw')}")
            for line in lines + [f"approved correction: {x}" for x in reasons]:
                issue("Companion layout differs from the old Companion Effect Applications", f"{name}: {line}")
        elif apps:
            issue("Companion layout: not filled in yet", name)
        if skill_stem and not any(a["effect"] for a in apps) and not (layout and layout["skill"]["effects"]):
            # a placeholder skill (no text source, no effects) is expected while the game shows the wrong skill
            issue("Companion skills without effects (placeholder skills are expected here)", where) if not source \
                else issue("Missing required values", f"{where}: no companion effect application with a resolved effect")

        kind, rarity, identity = (clean(f.get(k)) for k in ("companionType", "rarity", "identity"))
        is_unison_raid = kind == UNISON_RAID
        skill = clean(sf.get("skillName"))
        stat_stem = ref(f.get("bonusStat"), "Parameters", where, "bonusStat")
        stat = par_name[stat_stem] if stat_stem else None  # the short form the wiki shows: ATK, HP, DEF
        for prop, value in (("companionType", kind), ("rarity", rarity), ("identity", identity),
                            ("bonusStat", stat), ("skillName (on its Companion Skill)", skill)):
            if prop == "identity" and is_unison_raid:
                continue
            if not value:
                issue("Missing required values", f"{where}: {prop} is empty")
        if kind and kind not in COMPANION_TYPES:
            issue("Values out of range", f"{where}: companionType '{kind}' is not one of {', '.join(COMPANION_TYPES)}")
        start = companion_number(f, "ownedStart", where)
        step = companion_number(f, "ownedStep", where, required=False)
        if step is None and not is_unison_raid:
            issue("Owned step unknown (the page shows the start value only)", where)
        # Unison Raid star limits and skill unlocks are not verified.
        if start is not None and step is not None and (
            start < 0 or step < 0 or (not is_unison_raid and start + step * MAX_COMPANION_STARS > 10_000)
        ):
            issue("Values out of range", f"{where}: implausible Owned Effect progression ({start}% + {step}% per star)")
        # Optional checkbox: false marks a step that is inferred rather than seen. Never derived from ownership.
        confirmed = f.get("stepConfirmed")
        if confirmed is not None and not isinstance(confirmed, bool):
            issue("Missing or invalid companion values", f"{where}: stepConfirmed must be true or false")
            confirmed = None

        via = clean(f.get("introducedVia"))
        day = iso_day(f.get("introducedOn"))
        if day:
            try:
                day = date.fromisoformat(day).isoformat()
            except ValueError:
                issue("Missing or invalid companion values", f"{where}: introducedOn needs a date")
                day = None
        elif via:
            issue("Missing required values", f"{where}: introducedVia is set but introducedOn is empty")
        if day and day > date.today().isoformat():
            issue("Introduced dates in the future (wrong year?)", f"{where}: {day}")
        banner = ref(f.get("introducedBanner"), "Banners", where, "introducedBanner")
        image = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("coverImage") or ""))
        if image:
            companion_images[slug] = urllib.parse.unquote(image.group(1))
        # the release card linked as Debut Card (companion cards are square, 960x960)
        cm = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("debutCard") or ""))
        card_src = urllib.parse.unquote(cm.group(1)) if cm else None
        companions.append({
            "id": slug, "name": name, "type": kind, "rarity": rarity, "image": None, "identity": identity,
            "introducedOn": day, "introducedVia": via, "introducedBanner": ban_slug.get(banner),
            "skillName": skill, "skillLevelFromStars": None if is_unison_raid else COMPANION_LEVEL_STARS,
            "ownedStat": stat, "ownedStart": start, "ownedStep": step, "stepConfirmed": confirmed,
            "levelTextSource": source, "gameText": text,
            "issues": companion_skill_issues.get(skill_stem, []) if skill_stem else [],
            "applications": [a["id"] for a in apps],
            # the new layout (one group of Neutral Effect Applications, in the skill layout's shape)
            "layout": layout,
            # file in public/companion-cards/, with its saved size so the page can lay out square or 3:4 cards
            "card": f"{slug}.webp" if card_src else None, "cardWidth": None, "cardHeight": None,
            "_cardSrc": card_src,
        })

    # banner art: each BannerArt names one unit (bannerUnit) and one image
    art_by_unit = collections.defaultdict(list)  # character stem -> [(art stem, image file)]
    held_art = set()
    if held_banners:
        # Keep the links for comparison without reporting private banner names.
        art_by_banner = {}
        for stem, r in B.items():
            art_by_banner[stem] = {
                art for link in links(r["fm"].get("bannerArts"))
                if (art := resolve(link, BA, idx["BannerArts"])[0])
            }
        held_art = set().union(*(art_by_banner[s] for s in held_banners))
        held_art.difference_update(*(art_by_banner[s] for s in ban_slug))
    for stem, r in sorted(BA.items()):
        if stem in held_art:
            continue
        f = r["fm"]
        where = f"BannerArt '{clean(f.get('title')) or stem}'"
        unit = ref(f.get("bannerUnit"), "Characters", where, "bannerUnit", required=True)
        img = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("bannerArt") or ""))
        if not img:
            issue("Missing required values", f"{where}: bannerArt has no image")
        if unit and img:
            art_by_unit[unit].append((stem, urllib.parse.unquote(img.group(1))))
    for unit, arts in art_by_unit.items():
        if len(arts) > 1:
            issue("Banner art", f"Character '{unit}' has {len(arts)} banner arts; the first is used")

    # ---------- units
    units = []
    unit_slug = {}
    for stem, r in sorted(C.items()):
        f = r["fm"]
        t = clean(f.get("title")) or stem
        # Maria tags a leaked wizard "Unreleased" in Capacities and removes the tag at release. It holds him back
        # even when his Attribute is filled in (her private Team Builder needs it). The tag is never published.
        if stem in unreleased["Characters"]:
            continue
        if not f.get("rarity") and not f.get("attribute"):
            issue("Skipped records", f"Character '{t}' (file '{stem}'): no rarity or attribute, treated as a template")
            continue
        where = f"Character '{t}'"
        # A wizard entered ahead of release (kit not yet confirmed in the Japanese client) stays unpublished
        # until it has an attribute and skills; it is left off its banner too and published by a later export.
        held = [p for p, v in (("attribute", f.get("attribute")), ("skills", links(f.get("skills")))) if not v]
        if held:
            issue(HELD_BACK, f"{where}: no {' or '.join(held)} yet")
            continue
        for prop in ["identity", "collection", "rarity", "attribute", "class", "coverImage"]:
            if not f.get(prop):
                issue("Missing required values", f"{where}: {prop} is empty")
        unit_slug[stem] = slug_for("unit", stem, t)
    for stem, r in sorted(C.items()):
        if stem not in unit_slug:
            continue
        f = r["fm"]
        t = clean(f.get("title")) or stem
        where = f"Character '{t}'"
        sig = ref(f.get("signatureLacrima"), "Lacrimas", where, "signatureLacrima")
        sk = []
        for skill_stem in ref(f.get("skills"), "Skills", where, "skills", many=True):
            skill_title = clean(S[skill_stem]["fm"].get("title")) or skill_stem
            s = skill_by_title.get(norm_title(skill_title))
            if s is None:
                issue("Skill links", f"{where}: skills lists '{skill_title}', which doesn't exist")
                continue
            if norm_title(s["unit"] or "") != norm_title(t):
                issue("Skill links", f"{where}: skill '{skill_title}' says its unit is '{s['unit']}'")
            s = dict(s)
            s["applications"] = [app_slug[("unit", a)] for a in s.pop("_apps")]
            s.pop("unit")
            sk.append(s)
        kinds = sorted(s["kind"] or "?" for s in sk)
        if kinds != KINDS:
            issue("Skill links", f"{where}: needs exactly one Normal, Special and Ultimate skill; has {kinds or 'none'}")
        img = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("coverImage") or ""))
        cm = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("debutCard") or ""))
        card_src = urllib.parse.unquote(cm.group(1)) if cm else None
        debut = ref(f.get("debutBanner"), "Banners", where, "debutBanner", many=True)
        if len(debut) > 1:
            issue("Debut banners", f"{where} has {len(debut)} Debut Banners (should be one): "
                  + ", ".join(debut))
        arts = art_by_unit.get(stem, [])
        collection = clean(f.get("collection"))
        # which stat this wizard's Collection screen bonus raises (ATK, HP or DEF); the % per step follows rarity
        bonus_stat = clean(f.get("collectionBonusStat"))
        if bonus_stat not in ("ATK", "HP", "DEF"):
            issue("Collection bonus", f"Character '{t}': collection bonus stat is "
                  + (f"'{bonus_stat}' (expected ATK, HP or DEF)" if bonus_stat else "empty"))
            bonus_stat = None
        units.append({
            "id": unit_slug[stem], "name": t, "identity": clean(f.get("identity")),
            "collection": collection, "rarity": clean(f.get("rarity")),
            "collectionBonusStat": bonus_stat,
            # the game spreads New Forms over several "New Form" collections when one fills up
            "newForm": bool(collection and collection.lower().startswith("new form")),
            "debutBanner": ban_slug.get(debut[0]) if debut else None,
            # the JST day this wizard first became obtainable (the 2nd wizard of a themed week starts later than its banner)
            "availableFrom": iso_day(f.get("availableFrom")),
            "bannerArt": f"{unit_slug[stem]}.webp" if arts else None,
            "_artFile": arts[0][1] if arts else None,
            "attribute": attr_name(f.get("attribute")), "role": clean(f.get("class")),
            "portrait": urllib.parse.unquote(img.group(1)) if img else None,
            # the full release card (art + sprite + name plate): file in public/cards/
            "card": f"{unit_slug[stem]}.webp" if card_src else None,
            "_cardSrc": card_src,
            "signatureLacrima": None,  # filled after lacrimas get slugs
            "_sig": sig,
            "skills": sorted(sk, key=lambda s: ["Normal", "Special", "Ultimate"].index(s["kind"])
                             if s["kind"] in ("Normal", "Special", "Ultimate") else 9),
        })

    # ---------- lacrimas
    neutral_lacrimas = collections.defaultdict(set)  # neutral stem -> lacrima stems that link it

    def lacrima_layout(f, where, stem):
        """A lacrima is one group (checked 2026-12-28), in the skill layout's shape so the site reads both alike."""
        trigger = parse_trigger(f.get("lacrimaTrigger"), where)
        permanent = bool(set((trigger or {"events": []})["events"]) & skill_layout_rules.PERMANENT_EVENTS)
        seconds, chance = num(f.get("lacrimaDuration")), num(f.get("lacrimaChance"))
        if chance is not None and not 0 < chance <= 1:
            issue("Values out of range", f"{where}: lacrimaChance {chance} is not between 0 and 1")
        effects = []
        for s in ref(f.get("lacrimaEffects"), "NeutralEffectApplications", where, "lacrimaEffects", many=True):
            n = neutral[s]
            neutral_lacrimas[s].add(stem)
            secs, persistent = skill_layout_rules.resolve_duration(
                eff_mechanic.get(n["effect"]), n["target"], seconds, None, permanent)
            effects.append({k: v for k, v in n.items() if not k.startswith("_")}
                           | {"durationSeconds": secs, "persistent": persistent})
        if effects and not trigger:
            issue("Missing required values", f"{where}: Lacrima Effects but no Lacrima Trigger")
        rq = ref(f.get("lacrimaRequirement"), "Requirements", where, "lacrimaRequirement")
        return {"skill": {"trigger": trigger, "chance": chance, "durationSeconds": seconds, "scaling": [],
                          "requirement": requirements.get(rq), "effects": effects},
                "followUp": None, "chance": None, "selfDurationOverride": None, "otherCondition": None}

    lacrimas = []
    lac_slug = {}
    held_lacrima_apps, held_lacrimas = set(), []
    unreleased_signature_lacrimas = 0
    for stem, r in sorted(L.items()):
        f = r["fm"]
        t = clean(f.get("title")) or stem
        lac_slug[stem] = slug_for("lacrima", stem, re.sub(r"^[^\w]+", "", t))
    for stem, r in sorted(L.items()):
        f = r["fm"]
        t = clean(f.get("title")) or stem
        where = f"Lacrima '{t}'"
        # A signature lacrima can belong to more than one wizard (Larcade comes with his own copy of
        # Meredy's). Each signature wizard brings one copy, so the team builder allows that many.
        linked = list(dict.fromkeys(ref(f.get("signatureCharacter"), "Characters", where,
                                        "signatureCharacter", many=True)))
        owners = [o for o in linked if o in unit_slug]
        apps = ref(f.get("lacrimaEffectApplications"), "LacrimaEffectApplications", where,
                   "lacrimaEffectApplications", many=True)
        layout = lacrima_layout(f, where, stem)
        # The signature lacrima of a wizard entered ahead of release is held back with him.
        if linked and not owners:
            if any(owner in unreleased["Characters"] for owner in linked):
                unreleased_signature_lacrimas += 1
            else:
                issue(HELD_BACK, f"{where}: its signature wizard isn't published yet")
            held_lacrima_apps.update(app_slug[("lacrima", a)] for a in apps)
            held_lacrimas.append(stem)
            continue
        # compared after the hold-back, so the report names nothing of an unreleased wizard
        source = text_source(f, where)
        if not layout["skill"]["effects"]:
            issue("Missing required values", f"{where}: Lacrima Effects is empty")
        elif apps:
            reasons, lines = skill_layout_rules.compare(
                t, "Lacrima",
                skill_layout_rules.old_facts([lacrima_app[a] for a in apps if a in lacrima_app], None, eff_mechanic),
                skill_layout_rules.new_facts(layout, eff_mechanic))
            old_triggers = {(lacrima_app[a]["trigger"] or {}).get("raw") for a in apps if a in lacrima_app}
            if old_triggers != {(layout["skill"]["trigger"] or {}).get("raw")}:
                lines.append(f"trigger differs. Old: {sorted(map(str, old_triggers))}. "
                             f"New: {(layout['skill']['trigger'] or {}).get('raw')}")
            for line in lines:
                issue("Lacrima layout differs from the old Lacrima Effect Applications", f"{t}: {line}")
            if reasons:
                issue("Lacrima layout: approved corrections (expected differences)", f"{t}: {'; '.join(reasons)}")
        lacrimas.append({
            "id": lac_slug[stem], "name": re.sub(r"^[^\w]+", "", t).strip(),
            "kind": "signature" if owners else "generic",
            "signatureFor": [unit_slug[o] for o in owners if o in unit_slug],
            "gameText": clean(f.get("gameText")),
            "levelTextSource": source,
            # editor's note, e.g. behaviour tested in play that the game text leaves out
            "notes": clean(f.get("notes")),
            "applications": [app_slug[("lacrima", a)] for a in apps],
            # the new layout (one group of Neutral Effect Applications, in the skill layout's shape)
            "layout": layout,
            **({"issues": lacrima_issues[stem]} if lacrima_issues.get(stem) else {}),
        })
    for u in units:
        sig = u.pop("_sig")
        u["signatureLacrima"] = lac_slug.get(sig) if sig else None
    # Applications used only by held-back wizards and lacrimas are held back too. Shared ones stay, and so do
    # applications no skill links to (those are reported above).
    shown = ({a for u in units for sk in u["skills"] for a in sk["applications"]}
             | {a for lac in lacrimas for a in lac["applications"]})
    held_units = {norm_title(clean(r["fm"].get("title")) or stem) for stem, r in C.items() if stem not in unit_slug}
    held_apps = {app_slug[("unit", a)] for sk in skill_by_title.values()
                 if norm_title(sk["unit"] or "") in held_units for a in sk["_apps"]} | held_lacrima_apps
    dropped = held_apps - shown
    applications[:] = [a for a in applications if a["id"] not in dropped]
    # and their addresses are not recorded yet, so slugs.json names nothing of an unreleased wizard
    for key in [k for k, v in slugs.get("application", {}).items() if v in dropped]:
        del slugs["application"][key]
    for stem in held_lacrimas:
        slugs.get("lacrima", {}).pop(stem, None)
    if unreleased_signature_lacrimas:
        issue(HELD_BACK, f"Signature lacrimas held back by Unreleased: {unreleased_signature_lacrimas}")
    # Both sides of the two-way Lacrima Effects ↔ Lacrimas link must agree.
    lac_title = {stem: clean(r["fm"].get("title")) or stem for stem, r in L.items()}
    for s, n in sorted(neutral.items()):
        listed, linked = set(n["_lacrimas"]), neutral_lacrimas.get(s, set())
        title = clean(NEA[s]["fm"].get("title")) or s
        for x in sorted(linked - listed):
            issue("Neutral Effect Applications: Lacrimas list and lacrimas disagree",
                  f"'{title}': {lac_title.get(x, x)} links it, but is not in its Lacrimas list")
        for x in sorted(listed - linked):
            issue("Neutral Effect Applications: Lacrimas list and lacrimas disagree",
                  f"'{title}': lists {lac_title.get(x, x)}, which does not link it")
    # The one-way Companions list on a Neutral Effect Application must match the companion skills that link it.
    comp_title = {stem: clean(r["fm"].get("title")) or stem for stem, r in companions_src.items()}
    for s, n in sorted(neutral.items()):
        listed, linked = set(n["_companions"]), neutral_companions.get(s, set())
        title = clean(NEA[s]["fm"].get("title")) or s
        for x in sorted(linked - listed):
            issue("Neutral Effect Applications: Companions list and companion skills disagree",
                  f"'{title}': {comp_title.get(x, x)}'s skill links it, but {comp_title.get(x, x)} is not in its Companions list")
        for x in sorted(listed - linked):
            issue("Neutral Effect Applications: Companions list and companion skills disagree",
                  f"'{title}': lists {comp_title.get(x, x)}, whose skill does not link it")

    # ---------- banners
    banners = []
    debut_of = {u["id"]: u["debutBanner"] for u in units}
    introduction_of = {c["id"]: c["introducedBanner"] for c in companions}
    for stem, r in sorted(B.items()):
        if stem not in ban_slug:
            continue
        f = r["fm"]
        t = clean(f.get("title")) or stem
        where = f"Banner '{t}'"
        chars = ref(f.get("characters"), "Characters", where, "characters", many=True)
        ids = [unit_slug[c] for c in chars if c in unit_slug]
        for uid in ids:
            if debut_of.get(uid) != ban_slug[stem]:
                issue("Debut banners", f"{where} lists '{uid}', whose Debut Banner is '{debut_of.get(uid)}'")
        companion_ids = list(dict.fromkeys(companion_slug[c] for c in
                             ref(f.get("companions"), "Companions", where, "companions", many=True)
                             if c in companion_slug))
        for cid in companion_ids:
            if introduction_of[cid] != ban_slug[stem]:
                issue("Companion banners", f"{where} lists '{cid}', whose introducedBanner is '{introduction_of[cid]}'")
        start, end = iso_day(f.get("startDate")), iso_day(f.get("endDate"))
        source = clean(f.get("dateSource"))
        if source and not start and not end:
            source = None  # a source label with no date says nothing
        if start and end and end < start:
            issue("Values out of range", f"{where}: ends ({end}) before it starts ({start})")
        cov = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("coverImage") or ""))
        cover_src = urllib.parse.unquote(cov.group(1)) if cov else None
        if not cover_src:
            issue("Banner covers", f"{where}: no cover image (event banner)")
        banners.append({"id": ban_slug[stem], "name": t, "type": clean(f.get("bannerType")),
                        "start": start, "end": end, "dateSource": source, "units": ids,
                        "companions": companion_ids,
                        "cover": (re.sub(r"[^a-z0-9]+", "-", os.path.splitext(cover_src)[0].lower()).strip("-") + ".webp")
                                 if cover_src else None,
                        "_coverSrc": cover_src})
    banners.sort(key=lambda b: (b["start"] or "9999", b["name"]))
    companions_on_banner = {b["id"]: set(b["companions"]) for b in banners}
    for c in companions:
        banner = c["introducedBanner"]
        if banner and c["id"] not in companions_on_banner[banner]:
            issue("Companion banners", f"Companion '{c['name']}': introducedBanner '{banner}' does not list it")

    # ---------- enemies and events (their applications never enter the wizard finder)
    enemy_slug = {s: slug_for("enemy", s, clean(r["fm"].get("title")) or s) for s, r in sorted(enemies_src.items())}
    event_slug = {s: slug_for("event", s, clean(r["fm"].get("title")) or s) for s, r in sorted(events_src.items())}
    trial_names = {s: clean(r["fm"].get("title")) or s for s, r in data["Trials"].items()}
    enemy_apps = {s: application(s, r["fm"], "enemy", "EnemyEffectApplication")
                  for s, r in sorted(enemy_apps_src.items())}
    enemy_skills, used_enemy_apps, used_enemy_skills = {}, set(), set()
    skill_owners, application_owners = {}, {}
    for stem, r in sorted(enemy_apps_src.items()):
        f = r["fm"]
        application_owners[stem] = ref(f.get("enemy"), "Enemies", f"EnemyEffectApplication '{f.get('title')}'",
                                        "enemy", many=True, required=True)
    enemy_kinds = KINDS + ["Additional"]
    neutral_enemies = collections.defaultdict(set)  # neutral stem -> enemy stems whose skills link it
    for stem, r in sorted(enemy_skills_src.items()):
        f = r["fm"]
        where = f"Enemy Skill '{f.get('title')}'"
        skill_owners[stem] = ref(f.get("enemies"), "Enemies", where, "enemies", many=True, required=True)
        apps = ref(f.get("effectApplications"), "EnemyEffectApplications", where,
                   "effectApplications", many=True)
        used_enemy_apps.update(apps)
        for prop in ("skillName", "gameText", "kind"):
            if not f.get(prop):
                issue("Missing required values", f"{where}: {prop} is empty")
        if f.get("kind") and f["kind"] not in enemy_kinds:
            issue("Enemy skills", f"{where}: unrecognized kind '{f['kind']}'")
        for app in apps:
            if not set(skill_owners[stem]) <= set(application_owners[app]):
                issue("Enemy links", f"{where}: application '{app}' does not name the same enemies")
        # Capacities may serialize this tag with or without spaces.
        publish_note = tag_names(f.get("tags")) & {"publish skill note", "publishskillnote"}
        note = clean(f.get("skillNote")) if publish_note else None
        layout = skill_layout(f, where, None, users=neutral_enemies, owners=skill_owners[stem], enemy=True)
        has_layout = any(g and g["effects"] for g in (layout["skill"], layout["followUp"], layout["chance"]))
        if has_layout and apps:
            owner = clean(enemies_src[skill_owners[stem][0]]["fm"].get("title")) if skill_owners[stem] else stem
            old = skill_layout_rules.old_facts([enemy_apps[a] for a in apps], f.get("kind"), eff_mechanic)
            reasons, lines = skill_layout_rules.compare(
                owner, f.get("kind"), old, skill_layout_rules.new_facts(layout, eff_mechanic))
            for line in lines + [f"approved correction: {x}" for x in reasons]:
                issue("Enemy layout differs from the old Enemy Effect Applications", f"{where}: {line}")
        elif apps:
            issue("Enemy layout: not filled in yet", where)
        enemy_skills[stem] = {
            "kind": clean(f.get("kind")), "name": clean(f.get("skillName")),
            "icon": skill_icon(f, "skillIcon", where), "gameText": clean(f.get("gameText")),
            "levelTextSource": text_source(f, where),
            "applications": [enemy_apps[a]["id"] for a in apps],
            # the new layout (Skill, Follow-Up and Chance groups of Neutral Effect Applications), or null
            "layout": layout if has_layout else None,
            **({"notes": re.sub(r"\*\*(.+?)\*\*", r"\1", note)} if isinstance(note, str) else {}),
            **({"issues": enemy_skill_issues[stem]} if enemy_skill_issues.get(stem) else {}),
        }
    enemies, events, enemy_images, event_images = [], [], {}, {}
    enemy_golden_images = {}
    enemy_events, event_enemies = {}, {}
    for stem, r in sorted(enemies_src.items()):
        f = r["fm"]
        name = clean(f.get("title")) or stem
        where = f"Enemy '{name}'"
        skills = ref(f.get("skills"), "EnemySkills", where, "skills", many=True, required=True)
        used_enemy_skills.update(skills)
        for s in skills:
            if stem not in skill_owners[s]:
                issue("Enemy links", f"{where}: skill '{s}' does not name this enemy")
        enemy_events[stem] = ref(f.get("events"), "Events", where, "events", many=True)
        trials = ref(f.get("trial"), "Trials", where, "trial", many=True)
        # The banner whose event challenge this boss is (Grand Battle, Event Hard Challenge); held banners drop out.
        challenge_of = ref(f.get("bannerChallenge"), "Banners", where, "bannerChallenge", many=True)
        immune = ref(f.get("immuneTo"), "Effects", where, "immuneTo", many=True)
        for prop in ("type_", "role"):
            if not f.get(prop):
                issue("Missing required values", f"{where}: {prop} is empty")
        image = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("coverImage") or ""))
        if image:
            enemy_images[enemy_slug[stem]] = urllib.parse.unquote(image.group(1))
        # A golden version of a minion looks different and gives more Defeat Points; both are optional.
        golden = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("goldenVariant") or ""))
        if golden:
            enemy_golden_images[enemy_slug[stem]] = urllib.parse.unquote(golden.group(1))
        gdp = f.get("goldenDefeatPoints")
        if type(gdp) in (int, float) and math.isfinite(gdp) and gdp >= 0:
            gdp = int(gdp) if float(gdp).is_integer() else gdp
        else:
            if gdp is not None:
                issue("Values out of range", f"{where}: goldenDefeatPoints needs a number")
            gdp = None
        # Defeat Points a minion gives toward summoning the boss; the boss itself has none.
        dp = f.get("defeatPoints")
        if type(dp) in (int, float) and math.isfinite(dp) and dp >= 0:
            dp = int(dp) if float(dp).is_integer() else dp
        else:
            if dp is not None:
                issue("Values out of range", f"{where}: defeatPoints needs a number")
            elif clean(f.get("role")) == "Minion":
                issue("Missing required values", f"{where}: defeatPoints is empty")
            dp = None
        enemies.append({
            "id": enemy_slug[stem], "name": name, "type": clean(f.get("type_")), "role": clean(f.get("role")),
            "image": None, "goldenImage": None, "defeatPoints": dp,
            "goldenDefeatPoints": gdp, "immuneTo": [eff_slug[e] for e in immune],
            "events": [event_slug[e] for e in enemy_events[stem]],
            "trials": [trial_names[t] for t in trials],
            "banners": [ban_slug[b] for b in challenge_of if b in ban_slug],
            "skills": sorted([enemy_skills[s] for s in skills],
                             key=lambda s: enemy_kinds.index(s["kind"]) if s["kind"] in enemy_kinds else 99),
        })
    for stem, r in sorted(events_src.items()):
        f = r["fm"]
        name = clean(f.get("title")) or stem
        where = f"Event '{name}'"
        event_enemies[stem] = ref(f.get("enemies"), "Enemies", where, "enemies", many=True)
        days = {}
        for prop in ("start", "end"):
            raw = iso_day(f.get(prop))
            try:
                days[prop] = date.fromisoformat(raw).isoformat() if raw else None
            except ValueError:
                issue("Event dates", f"{where}: {prop} needs a date")
                days[prop] = None
            if not days[prop]:
                issue("Missing required values", f"{where}: {prop} is empty")
        if days["start"] and days["end"] and days["end"] < days["start"]:
            issue("Event dates", f"{where}: ends before it starts")
        moments = {k: iso_moment(f.get(p)) for k, p in (("startAt", "start"), ("endAt", "end"),
                                                          ("rankingStartAt", "rankingStart"), ("rankingEndAt", "rankingEnd"))}
        if not moments["startAt"] or not moments["endAt"]:
            issue("Event dates", f"{where}: start and end have no time of day (shown as dates only)")
        elif moments["endAt"] <= moments["startAt"]:
            issue("Event dates", f"{where}: ends before it starts")
        if moments["rankingStartAt"] and moments["rankingEndAt"] and moments["rankingEndAt"] <= moments["rankingStartAt"]:
            issue("Event dates", f"{where}: the ranking period ends before it starts")
        date_note = clean(f.get("dateNote"))
        note = clean(r["body"])
        date_disputed = bool(note and "unresolved" in note.lower())
        if note:
            note = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1", note)
            if date_disputed:
                issue("Event date sources need review", f"{where}: {note}")
        image = re.search(r"\]\(\.\./Images/Media/(.+?)\)(?=['\"\]]|\s*$)", str(f.get("coverImage") or ""))
        if image:
            event_images[event_slug[stem]] = urllib.parse.unquote(image.group(1))
        events.append({"id": event_slug[stem], "name": name, "type": clean(f.get("type_")), **days, **moments,
                       "image": None, "dateSource": "Conflicting" if date_disputed else None,
                       "dateNote": date_note,
                       "enemies": [enemy_slug[e] for e in event_enemies[stem]]})
    for stem, linked in enemy_events.items():
        for event in linked:
            if stem not in event_enemies[event]:
                issue("Enemy links", f"Enemy '{stem}': Event '{event}' does not list it")
    for stem, linked in event_enemies.items():
        for enemy in linked:
            if stem not in enemy_events[enemy]:
                issue("Enemy links", f"Event '{stem}': Enemy '{enemy}' does not list it")
    for stem in enemy_apps_src.keys() - used_enemy_apps:
        issue("Enemy applications no skill links to", stem)
    for stem in enemy_skills_src.keys() - used_enemy_skills:
        issue("Enemy skills no enemy links to", stem)
    # The one-way Enemies list on a Neutral Effect Application must match the enemy skills that link it.
    en_title = {stem: clean(r["fm"].get("title")) or stem for stem, r in enemies_src.items()}
    for s, n in sorted(neutral.items()):
        listed, linked = set(n["_enemies"]), neutral_enemies.get(s, set())
        title = clean(NEA[s]["fm"].get("title")) or s
        for x in sorted(linked - listed):
            issue("Neutral Effect Applications: Enemies list and enemy skills disagree",
                  f"'{title}': {en_title.get(x, x)}'s skills link it, but {en_title.get(x, x)} is not in its Enemies list")
        for x in sorted(listed - linked):
            issue("Neutral Effect Applications: Enemies list and enemy skills disagree",
                  f"'{title}': lists {en_title.get(x, x)}, whose skills do not link it")
    for s in sorted(set(neutral) - set(neutral_users) - set(neutral_lacrimas) - set(neutral_companions)
                    - set(neutral_enemies)):
        issue("Neutral Effect Applications nothing links to", clean(NEA[s]["fm"].get("title")) or s)

    # banner art images -> public/banner-art/<unit id>.webp
    art_files = {u["id"]: u.pop("_artFile") for u in units}
    if public_dir:
        from PIL import Image
        media = os.path.join(root, "Images", "Media")
        dest = os.path.join(public_dir, "banner-art")
        os.makedirs(dest, exist_ok=True)
        wanted = {f"{uid}.webp" for uid, fn in art_files.items() if fn}
        for old in os.listdir(dest):
            if old not in wanted:
                os.remove(os.path.join(dest, old))
        for uid, fn in art_files.items():
            if not fn:
                continue
            src = os.path.join(media, fn)
            if not os.path.exists(src):
                issue("Banner art", f"'{uid}': image file '{fn}' is not in the export")
                continue
            Image.open(src).convert("RGB").save(os.path.join(dest, f"{uid}.webp"), "WEBP", quality=82, method=6)

        # event banners (banner cover images) -> public/event-banners/<name>.webp, 800 px wide.
        # Banners that share one source image (e.g. the launch pickups) share one file.
        cdest = os.path.join(public_dir, "event-banners")
        os.makedirs(cdest, exist_ok=True)
        done = set()
        for b in banners:
            if not b["cover"] or b["cover"] in done:
                continue
            src = os.path.join(media, b["_coverSrc"])
            if not os.path.exists(src):
                issue("Banner covers", f"'{b['id']}': image file '{b['_coverSrc']}' is not in the export")
                b["cover"] = None
                continue
            im = Image.open(src).convert("RGB")
            w, h = im.size
            if abs(w / h - 16 / 9) > 0.15:
                issue("Banner covers", f"'{b['id']}': {w}x{h} is not close to 16:9 (the card crops it to fit)")
            if w > 800:
                im = im.resize((800, round(h * 800 / w)), Image.LANCZOS)
            im.save(os.path.join(cdest, b["cover"]), "WEBP", quality=82, method=6)
            done.add(b["cover"])
        for old in os.listdir(cdest):
            if old not in {b["cover"] for b in banners if b["cover"]}:
                os.remove(os.path.join(cdest, old))

        # release cards: 3:4 portrait art, shown in a lightbox on the character page
        kdest = os.path.join(public_dir, "cards")
        os.makedirs(kdest, exist_ok=True)
        for u in units:
            if not u["card"]:
                continue
            src = os.path.join(media, u["_cardSrc"])
            if not os.path.exists(src):
                issue("Release cards", f"'{u['id']}': card image '{u['_cardSrc']}' is not in the export")
                u["card"] = None
                continue
            im = Image.open(src).convert("RGB")
            if abs(im.width / im.height - 0.75) > 0.03:
                issue("Release cards", f"'{u['id']}': card is {im.width}x{im.height}, not 3:4")
            im.thumbnail((720, 960), Image.LANCZOS)
            im.save(os.path.join(kdest, u["card"]), "WEBP", quality=82, method=6)
        for old in os.listdir(kdest):
            if old not in {u["card"] for u in units if u["card"]}:
                os.remove(os.path.join(kdest, old))
        # No report for wizards without a card: most never get one (cards come from X/Twitter posts)

        # companion release cards: square (most) or 3:4, shown in a lightbox on the companion page.
        # Their own folder, so the wizard card clean-up above never touches them and slugs can't collide.
        qdest = os.path.join(public_dir, "companion-cards")
        os.makedirs(qdest, exist_ok=True)
        for c in companions:
            if not c["card"]:
                continue
            src = os.path.realpath(os.path.join(media, c["_cardSrc"]))
            if os.path.dirname(src) != os.path.realpath(media) or not os.path.isfile(src):
                issue("Companion release cards", f"'{c['id']}': card image '{c['_cardSrc']}' is not in the export")
                c["card"] = None
                continue
            try:
                with Image.open(src) as original:
                    im = original.convert("RGB")
            except OSError:
                issue("Companion release cards", f"'{c['id']}': could not read card image '{c['_cardSrc']}'")
                c["card"] = None
                continue
            ratio = im.width / im.height
            if abs(ratio - 1) > 0.03 and abs(ratio - 0.75) > 0.03:
                issue("Companion release cards", f"'{c['id']}': card is {im.width}x{im.height}, not square or 3:4")
            im.thumbnail((960, 960), Image.LANCZOS)
            im.save(os.path.join(qdest, c["card"]), "WEBP", quality=82, method=6)
            c["cardWidth"], c["cardHeight"] = im.size
        for old in os.scandir(qdest):
            if old.is_file() and old.name not in {c["card"] for c in companions if c["card"]}:
                os.remove(old.path)
        # No report for companions without a card either, for the same reason

        # portraits: only for wizards that don't have one yet; hand-made portraits are never replaced
        pdest = os.path.join(public_dir, "portraits")
        os.makedirs(pdest, exist_ok=True)
        for u in units:
            out_p = os.path.join(pdest, f"{u['id']}.webp")
            if os.path.exists(out_p) or not u["portrait"]:
                continue
            src = os.path.join(media, u["portrait"])
            if not os.path.exists(src):
                issue("Portraits", f"'{u['id']}': cover image '{u['portrait']}' is not in the export")
                continue
            with Image.open(src) as original:
                im = original.convert("RGBA" if "A" in original.getbands() or "transparency" in original.info else "RGB")
            im.thumbnail((640, 640))
            im.save(out_p, "WEBP", quality=80, method=6)
            issue("Portraits added (new wizards; check they look right)", u["id"])

        write_roster_thumbnails(root, public_dir, idx["Characters"], unit_slug)

        for folder, records, images, size in [("companions", companions, companion_images, 320),
                                               ("enemies", enemies, enemy_images, 640),
                                               ("events", events, event_images, 800)]:
            dest = os.path.join(public_dir, folder)
            os.makedirs(dest, exist_ok=True)
            for record in records:
                fn = images.get(record["id"])
                if not fn:
                    continue
                src = os.path.realpath(os.path.join(media, fn))
                if os.path.dirname(src) != os.path.realpath(media) or not os.path.isfile(src):
                    issue(f"{folder.capitalize()} images", f"'{record['name']}': cover image '{fn}' is not in the export media folder")
                    continue
                filename = f"{record['id']}.webp"
                try:
                    with Image.open(src) as original:
                        im = original.convert("RGBA")
                except OSError:
                    issue(f"{folder.capitalize()} images", f"'{record['name']}': could not read cover image '{fn}'")
                    continue
                im.thumbnail((size, size), Image.LANCZOS)
                im.save(os.path.join(dest, filename), "WEBP", quality=80, method=6)
                record["image"] = filename
            # remove images of records that no longer exist or lost their cover (enemies keep their golden versions)
            wanted = {record["image"] for record in records if record["image"]}
            if folder == "enemies":
                wanted |= {f"{record['id']}-golden.webp" for record in records if enemy_golden_images.get(record["id"])}
            for old in os.scandir(dest):
                if old.is_file() and old.name.endswith(".webp") and old.name not in wanted:
                    os.remove(old.path)
        # golden versions of minions get their own picture beside the normal one
        gdest = os.path.join(public_dir, "enemies")
        for record in enemies:
            fn = enemy_golden_images.get(record["id"])
            if not fn:
                continue
            src = os.path.realpath(os.path.join(media, fn))
            if os.path.dirname(src) != os.path.realpath(media) or not os.path.isfile(src):
                issue("Enemies images", f"'{record['name']}': golden image '{fn}' is not in the export media folder")
                continue
            try:
                with Image.open(src) as original:
                    im = original.convert("RGBA")
            except OSError:
                issue("Enemies images", f"'{record['name']}': could not read golden image '{fn}'")
                continue
            im.thumbnail((640, 640), Image.LANCZOS)
            filename = f"{record['id']}-golden.webp"
            im.save(os.path.join(gdest, filename), "WEBP", quality=80, method=6)
            record["goldenImage"] = filename

    # ---------- vocabulary checks
    near_duplicates([u["identity"] for u in units], "identity")
    for kind in COMPANION_TYPES:  # identities never match across types (or against wizards)
        near_duplicates([c["identity"] for c in companions if c["type"] == kind], f"{kind} identity")
    near_duplicates([e["name"] for e in effects], "Effect title")
    near_duplicates([a["target"] for a in applications], "target")
    near_duplicates([e["value"]["unit"] for e in effects if e["value"]] +
                    [a["valueOverride"]["unit"] for a in applications if a["valueOverride"]], "valueUnit")
    near_duplicates([p for a in applications if a["trigger"] for p in a["trigger"]["raw"].split(", ")],
                    "activationInterval")
    skill_typo = collections.Counter(a["trigger"]["raw"] for a in applications
                                     if a["trigger"] and "SKill" in a["trigger"]["raw"])
    for raw, n in skill_typo.items():
        issue("Typos", f"activationInterval '{raw}': {n} records")

    # ---------- write
    for b in banners:
        b.pop("_coverSrc", None)
    for u in units:
        u.pop("_cardSrc", None)
    for c in companions:
        c.pop("_cardSrc", None)
    payload = {"effects": effects, "families": families_out, "applications": applications + list(companion_apps.values()),
               "units": units, "lacrimas": lacrimas, "banners": banners, "companions": companions,
               "enemies": enemies, "events": events}
    payload["applications"] += list(enemy_apps.values())

    # guard: nothing personal leaked
    blob = json.dumps(payload, ensure_ascii=False)
    leaked = [k for k in PERSONAL if f'"{k}"' in blob]
    if leaked:
        raise AssertionError(f"personal fields leaked: {leaked}")
    # guard: no sentence from a Character page body (personal strategy notes) reached the output
    for stem, r in C.items():
        for line in (r.get("_private_body") or "").splitlines():
            line = re.sub(r"^[>#*\-\s]+", "", line).strip()
            if len(line) >= 40 and line in blob:
                raise AssertionError(f"text from Character page '{stem}' leaked into the output: {line[:60]}…")

    for k, v in payload.items():
        with open(os.path.join(out, f"{k}.json"), "w", encoding="utf-8") as fh:
            json.dump(v, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "slugs.json"), "w", encoding="utf-8") as fh:
        json.dump(slugs, fh, ensure_ascii=False, indent=1, sort_keys=True)

    with open(os.path.join(out, "validation-report.md"), "w", encoding="utf-8") as fh:
        total = sum(len(v) for v in issues.values())
        fh.write("# Validation report\n\n")
        fh.write(f"{len(units)} units, {len(lacrimas)} lacrimas, {len(effects)} effects in {len(families_out)} families, "
                 f"{len(applications)} effect applications, {len(banners)} banners, "
                 f"{sum(1 for u in units if u['bannerArt'])} banner arts, "
                 f"{len(companions)} companions, {len(companion_apps)} companion effect applications, "
                 f"{len(enemies)} enemies, {len(enemy_skills)} enemy skills, {len(enemy_apps)} enemy effect applications, "
                 f"{len(events)} events, {len(live_issues)} live game issues. "
                 f"{total} issues in {len(issues)} categories.\n\n")
        for cat in sorted(issues, key=lambda c: -len(issues[c])):
            fh.write(f"## {cat} ({len(issues[cat])})\n\n")
            for m in sorted(set(issues[cat])):
                fh.write(f"- {m}\n")
            fh.write("\n")
    print({k: len(v) for k, v in payload.items()}, {c: len(set(v)) for c, v in issues.items()})


if __name__ == "__main__":
    main(*sys.argv[1:])
