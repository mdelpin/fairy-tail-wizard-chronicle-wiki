"""The skill layout that replaces per-skill Effect Applications (wizard skills, Dec 2026).

A Skill holds three groups:
  Skill      trigger, chance, duration, scaling, requirement, effects
  Follow-Up  trigger, duration, scaling, requirement, effects (guaranteed)
  Chance     chance, duration, effects (share the Follow-Up trigger, scaling and requirement)
Effects are Neutral Effect Applications (effect, type, target, value); nothing about when or how
long lives on them. Rules (agreed with Maria, notes/skill-effect-layout.md):
  - an empty chance means guaranteed;
  - the Follow-Up Requirement and Follow-Up Scaling also cover the Chance group;
  - instant effects (family Mechanic below) never have a duration; lasting effects under a
    permanent trigger last while it holds; other lasting effects take the group duration
    (Self Duration Override for Self targets), or none if the game states none.

While both models exist, compare() checks every skill against its old Effect Applications.
"""
INSTANT_MECHANICS = {"Instant Damage", "Instant Heal", "Removal", "Gauge Modifier"}
# New-layout Effects that the old EffectApplications record as another Effect.
COMPARE_AS = {"additional-damage": "damage"}
PERMANENT_EVENTS = {"while on the field", "while unit is on the field", "constant"}
AFTER_EVENTS = {"after attack hits", "special skill hit", "after heal", "on transformation", "after skill hit"}

# Differences from the old records that were checked against the Japanese and approved (2026-12-27).
EACH_ALLY = {("Erza Knightwalker", "Ultimate"), ("Rock'n Magic Juvia", "Ultimate"), ("Bickslow", "Ultimate"),
             ("Hoteye", "Ultimate"), ("Macao", "Ultimate"), ("Master Zero", "Ultimate"), ("Tempester", "Ultimate"),
             ("Tenrou Beast", "Ultimate"), ("Wakaba Mine", "Ultimate"), ("August", "Special"),
             ("✨ Erza Knightwalker Lacrima", "Lacrima")}
INTO_ROLL = {("Kagura Mikazuchi", "Ultimate"), ("Lucy -Aquarius Form-", "Ultimate")}
# Enemy skills (2026-12-28): the old records name the player's characters by attribute as "Brave Allies" etc.;
# the layout counts from the caster's side ("Brave Enemies"), like "All Enemies".
ATTRIBUTE_TARGETS = {(f"{a} Allies", f"{a} Enemies") for a in ("Brave", "Mind", "Technique", "Heart")}
AFTER_HIT = {("What Friends Are For Carla", "Ultimate"),
             ("Ultear -Grimoire Heart-", "Ultimate"), ("Block Natsu", "Ultimate"), ("Juvia -Element 4-", "Ultimate"),
             ("Juvia Lockser", "Special"), ("Minerva Orland", "Special")}


def num(v):
    if v in (None, ""):
        return None
    v = float(v)
    return int(v) if v.is_integer() else v


def resolve_duration(effect_mechanic, target, group_seconds, self_override, permanent):
    """Return (seconds, persistent) for one effect."""
    if effect_mechanic in INSTANT_MECHANICS:
        return None, False
    if permanent:
        return None, True
    if target == "Self" and self_override is not None:
        return self_override, False
    return group_seconds, False


def requirement_key(req):
    if not req:
        return None
    return (tuple(sorted(req["families"])), req["match"], req["subject"], req["timing"], req["state"])


def scaling_key(sc):
    if not sc:
        return None
    return (sc["scalingAttribute"], num(sc["increasePerUnit"]), sc["increaseValueUnit"], sc["scalingBasis"],
            num(sc["maximumNumberOfIncreases"]), num(sc["maximumResult"]))


def old_facts(apps, kind, mechanic):
    """apps: converted old applications of one skill. Normal-skill extras count as after the hit."""
    out = []
    for a in apps:
        events = set(a["trigger"]["events"]) if a["trigger"] else set()
        after = bool(events & AFTER_EVENTS)
        if kind == "Normal" and not (mechanic.get(a["effect"]) == "Instant Damage" and not a["chance"]
                                     and not a["requires"]):
            after = True
        sk = scaling_key(a["scaling"])
        if sk and sk[0] == "Effect Value" and mechanic.get(a["effect"]) == "Instant Heal":
            sk = ("Healing",) + sk[1:]  # heals scale as Healing (Fairy Harvest Festival Makarov)
        v = a["valueOverride"]
        out.append({"effect": a["effect"], "target": a["target"], "value": num(v["amount"]) if v else None,
                    "unit": v["unit"] if v else None, "chance": num(a["chance"]),
                    "duration": None if mechanic.get(a["effect"]) in INSTANT_MECHANICS else num(a["durationSeconds"]),
                    "after": after, "req": requirement_key(a["requires"]), "scaling": sk})
    return out


def new_facts(layout, mechanic):
    out = []
    groups = [("skill", layout["skill"], layout["skill"]),
              ("followUp", layout["followUp"], layout["followUp"]),
              ("chance", layout["chance"], layout["followUp"])]
    for name, g, rules_from in groups:
        if not g:
            continue
        rules = [scaling_key(s) for s in (rules_from or {}).get("scaling", [])]
        req = requirement_key((rules_from or {}).get("requirement"))
        for e in g["effects"]:
            m = mechanic.get(e["effect"])
            sk = None
            for k in rules:
                if (k[0] == "Duration" and m not in INSTANT_MECHANICS) or (
                        k[0] != "Duration" and e["value"] and (k[0] == "Healing") == (m == "Instant Heal")):
                    sk = k
            # The old EffectApplications have no Additional Damage Effect (added 2026-12-27); compare it as Damage.
            out.append({"effect": COMPARE_AS.get(e["effect"], e["effect"]), "target": e["target"],
                        "value": num(e["value"]["amount"]) if e["value"] else None,
                        "unit": e["value"]["unit"] if e["value"] else None,
                        "chance": num(g.get("chance")) if name != "followUp" else None,
                        # Chance Effects without a Follow-Up (enemy skills) roll on the skill's own trigger
                        "duration": e["durationSeconds"],
                        "after": name == "followUp" or (name == "chance" and layout["followUp"] is not None),
                        "req": req, "scaling": sk})
    return out


KEYS = ["effect", "target", "value", "unit", "chance", "duration", "after", "req", "scaling"]


def show(x):
    if not x:
        return "—"
    s = f"{x['effect']} → {x['target']}"
    if x["value"] is not None:
        s += f" {x['value']} {x['unit'] or ''}".rstrip()
    s += f", chance {x['chance'] if x['chance'] is not None else '—'}, {x['duration'] or '—'} sec"
    s += ", after the hit" if x["after"] else ", main"
    if x["req"]:
        s += f", needs {' or '.join(x['req'][0])} ({x['req'][2]}, {x['req'][3]})"
    if x["scaling"]:
        s += f", scales {x['scaling'][0]} per {x['scaling'][3]}"
    return s


def _explain(key, o, n):
    diff = {k for k in KEYS if o[k] != n[k]}
    why = []
    if "target" in diff and (o["target"], n["target"]) in ATTRIBUTE_TARGETS:
        why.append("Allies → Enemies (the player's characters, counted from the enemy)"); diff.discard("target")
    if "target" in diff and key in EACH_ALLY and (o["target"], n["target"]) == ("All Allies", "Each Ally"):
        why.append("All Allies → Each Ally (味方ごと)"); diff.discard("target")
    if key in INTO_ROLL and diff <= {"chance", "duration"} and n["chance"] is not None:
        why.append("moved into the chance roll"); diff -= {"chance", "duration"}
    if key in AFTER_HIT and diff <= {"after", "chance", "req"} and n["after"]:
        why.append("after the hit (攻撃が命中後)"); diff -= {"after", "chance", "req"}
    if "after" in diff and o["req"] and n["after"] and o["effect"] == n["effect"] and o["value"] is not None:
        why.append("conditional extra damage is a follow-up"); diff -= {"after", "chance"}
    if "req" in diff and n["req"] and not o["req"] and n["after"]:
        why.append("the requirement covers the whole Follow-Up group"); diff.discard("req")
    if "scaling" in diff and o["scaling"] is None and n["scaling"] and n["scaling"][0] == "Duration":
        why.append("Follow-Up Scaling covers the group"); diff.discard("scaling")
    return why, diff


def compare(unit, kind, old, new):
    """Return (approved reasons, unexpected lines) for one skill."""
    ro, rn = list(old), list(new)
    for x in old:
        for y in rn:
            if all(x[k] == y[k] for k in KEYS):
                rn.remove(y); ro.remove(x); break
    reasons, lines = set(), []
    for x in list(ro):
        cand = [y for y in rn if y["effect"] == x["effect"] and y["value"] == x["value"]] or \
               [y for y in rn if y["effect"] == x["effect"]]
        if not cand:
            continue
        y = min(cand, key=lambda y: sum(x[k] != y[k] for k in KEYS))
        why, left = _explain((unit, kind), x, y)
        if left:
            lines.append(f"differs in {', '.join(sorted(left))}. Old: {show(x)}. New: {show(y)}")
        else:
            reasons.update(why)
        ro.remove(x); rn.remove(y)
    lines += [f"only in the old applications: {show(x)}" for x in ro]
    lines += [f"only in the new layout: {show(y)}" for y in rn]
    return sorted(reasons), lines


def character_mismatches(uses):
    """uses: {neutral title: (listed character titles, units whose skills link it)}."""
    out = []
    for title, (listed, used_by) in sorted(uses.items()):
        for c in sorted(set(used_by) - set(listed)):
            out.append(f"'{title}': used by {c}'s skill but {c} is not in its Character list")
        for c in sorted(set(listed) - set(used_by)):
            out.append(f"'{title}': lists {c}, but no skill of {c} links it")
    return out
