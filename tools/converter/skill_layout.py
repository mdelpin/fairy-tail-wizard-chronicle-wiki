"""Rules of the skill layout (wizard, lacrima, companion and enemy skills; Dec 2026).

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

Enemy Skills (2026-12-28) may also have Chance effects on the skill's own trigger, without a Follow-Up.
The old per-skill Effect Applications, and the comparison against them, were removed on 2026-12-28.
"""
INSTANT_MECHANICS = {"Instant Damage", "Instant Heal", "Removal", "Gauge Modifier"}
PERMANENT_EVENTS = {"while on the field", "while unit is on the field", "constant"}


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


def character_mismatches(uses):
    """uses: {neutral title: (listed character titles, units whose skills link it)}."""
    out = []
    for title, (listed, used_by) in sorted(uses.items()):
        for c in sorted(set(used_by) - set(listed)):
            out.append(f"'{title}': used by {c}'s skill but {c} is not in its Character list")
        for c in sorted(set(listed) - set(used_by)):
            out.append(f"'{title}': lists {c}, but no skill of {c} links it")
    return out
