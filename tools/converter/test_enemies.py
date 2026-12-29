"""Enemy conversion, graph validation and privacy, alongside the existing companion fixture."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_companions import record, sample


class EnemyConverterTest(unittest.TestCase):
    def test_enemy_skill_notes_require_publication_tag(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "json"
            record(root, "Enemies", "Deliora", type_="Raid", role="Boss",
                   skills=["[[Normal]]", "[[Special]]", "[[Ultimate]]"])
            record(root, "EnemySkills", "Normal", kind="Normal", enemies=["[[Deliora]]"],
                   skillNote="Private battle evidence.")
            record(root, "EnemySkills", "Special", kind="Special", enemies=["[[Deliora]]"],
                   tags=["#PublishSkillNote"], skillNote="**December raid:** Updated effect.")
            record(root, "EnemySkills", "Ultimate", kind="Ultimate", enemies=["[[Deliora]]"],
                   tags=["Publish Skill Note"], skillNote="  ")
            command = [sys.executable, str(Path(__file__).with_name("convert.py")), str(root), str(out)]
            subprocess.run(command, check=True, capture_output=True)
            enemy, = json.loads((out / "enemies.json").read_text())
            normal, special, ultimate = enemy["skills"]
            self.assertNotIn("notes", normal)
            self.assertEqual(special["notes"], "December raid: Updated effect.")
            self.assertNotIn("notes", ultimate)

    def test_enemy_layout_bare_chance_and_enemies_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root, out = Path(directory), Path(directory) / "json"
            record(root, "EffectFamilies", "Damage", mechanic="Instant Damage")
            record(root, "EffectFamilies", "Bleed", mechanic="Damage Over Time")
            record(root, "Effects", "Damage", effectFamily=["[[Damage]]"])
            record(root, "Effects", "Top Bleed", effectFamily=["[[Bleed]]"], magnitudeTier="Top")
            record(root, "NeutralEffectApplications", "Damage → All Enemies – 400% of Own ATK", effect="[[Damage]]",
                   applicationType="Inflicts", target="All Enemies", effectValue=400, valueUnit="Percent of Own ATK",
                   enemies=["[[Rock Dragon]]"])
            record(root, "NeutralEffectApplications", "Top Bleed → Mind Enemies", effect="[[Top Bleed]]",
                   applicationType="Inflicts", target="Mind Enemies", enemies=["[[Rock Dragon]]"])
            # Rock Dragon's skill links this one, but it is missing from the Enemies list
            record(root, "NeutralEffectApplications", "Top Bleed → Brave Enemies", effect="[[Top Bleed]]",
                   applicationType="Inflicts", target="Brave Enemies")
            record(root, "Enemies", "Rock Dragon", type_="Trial", role="Boss", skills=["[[Rock Dragon Ultimate]]"])
            record(root, "EnemySkills", "Rock Dragon Ultimate", kind="Ultimate", skillName="Roar", gameText="...",
                   enemies=["[[Rock Dragon]]"],
                   skillTrigger="Every 8 sec", skillDuration=5, followUpChance=0.3, chanceDuration=5,
                   skillEffects=["[[Damage → All Enemies – 400% of Own ATK]]", "[[Top Bleed → Mind Enemies]]"],
                   chanceEffects=["[[Top Bleed → Brave Enemies]]"])
            subprocess.run([sys.executable, str(Path(__file__).with_name("convert.py")), str(root), str(out)],
                           check=True, capture_output=True)
            enemy, = json.loads((out / "enemies.json").read_text())
            layout = enemy["skills"][0]["layout"]
            # a chance on the skill's own trigger: no Follow-Up group, the Chance group keeps its roll and duration
            self.assertIsNone(layout["followUp"])
            self.assertEqual((layout["chance"]["chance"], layout["chance"]["effects"][0]["durationSeconds"]), (0.3, 5))
            self.assertEqual([e["durationSeconds"] for e in layout["skill"]["effects"]], [None, 5])
            report = (out / "validation-report.md").read_text()
            self.assertNotIn("Follow-Up or Chance effects but no Follow-Up Trigger", report)
            self.assertIn("'Top Bleed → Brave Enemies': Rock Dragon's skills link it, but Rock Dragon is not in its "
                          "Enemies list", report)

    def test_enemy_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output, public = (Path(directory) / name for name in ("export", "json", "public"))
            sample(root)
            command = [sys.executable, str(Path(__file__).with_name("convert.py")), str(root),
                       str(output), str(output / "slugs.json"), str(public)]
            run = lambda: subprocess.run(command, check=True, capture_output=True)
            read = lambda name: json.loads((output / f"{name}.json").read_text())
            run()
            baseline = {name: read(name) for name in ("units", "lacrimas", "banners", "companions")}
            record(root, "Banners", "Untitled")
            for name, family, mechanic in [("Damage", "Damage", "Instant Damage"), ("Shield", "Shield", "Mitigation"),
                                           ("Burn", "Burn", "Damage Over Time")]:
                record(root, "EffectFamilies", family, mechanic=mechanic)
                record(root, "Effects", name, effectFamily=[f"[[{family}]]"], polarity="Harmful")
            record(root, "SkillIcons", "Fixture Icon", number=41)
            neutral = {  # title: effect, type, target, value
                "Damage → Enemies in Range – 140%": ("Damage", "Inflicts", "Enemies in Range", 140),
                "Shield → Self": ("Shield", "Provides", "Self", None),
                "Damage → All Enemies – 650%": ("Damage", "Inflicts", "All Enemies", 650),
                "Burn → Each Target Hit": ("Burn", "Inflicts", "Each Target Hit", None),
                "Burn → All Enemies": ("Burn", "Inflicts", "All Enemies", None),
            }
            for title, (effect, kind, target, value) in neutral.items():
                record(root, "NeutralEffectApplications", title, effect=f"[[{effect}]]", applicationType=kind,
                       target=target, effectValue=value, valueUnit="Percent of Own ATK" if value else None,
                       enemies=["[[Deliora]]"])
            link = lambda title: [f"[[{title}]]"]
            layouts = {
                # a 20% shield after the normal hit
                "Normal": dict(skillTrigger="Normal Attack", skillEffects=link("Damage → Enemies in Range – 140%"),
                               followUpTrigger="After Skill Hit", followUpChance=0.2, chanceDuration=3,
                               chanceEffects=link("Shield → Self")),
                "Special": dict(skillTrigger="Constant", skillEffects=link("Shield → Self")),
                "Ultimate": dict(skillTrigger="Every 8 sec", skillEffects=link("Damage → All Enemies – 650%"),
                                 followUpTrigger="After Skill Hit", followUpDuration=4,
                                 followUpEffects=link("Burn → Each Target Hit")),
                "Additional": dict(skillTrigger="Every 6 sec", skillChance=0.3, skillDuration=3,
                                   skillEffects=link("Burn → All Enemies")),
            }
            for kind, layout in layouts.items():
                record(root, "EnemySkills", f"Deliora {kind}", kind=kind, skillName=f"{kind} skill",
                       enemies=["[[Deliora]]"], gameText=f"Public {kind} game text.",
                       skillIcon=["[[Fixture Icon]]"], levelTextSource="In game", **layout)
            record(root, "Enemies", "Deliora", type_="Raid", role="Boss", currentStars=11,
                   coverImage="[Boss](../Images/Media/fixture-companion.png)",
                   skills=[f"[[Deliora {kind}]]" for kind in reversed(layouts)],
                   events=["[[Guild Raid]]"], immuneTo=[])
            with (root / "Enemies" / "Deliora.md").open("a") as f:
                f.write("\nPRIVATE ENEMY BODY AND UNVERIFIED STATS\n")
            record(root, "Events", "Guild Raid", type_="Guild Raid", start="2026-11-05T00:00:00.000Z",
                   end="2026-11-13T00:00:00.000Z", enemies=["[[Deliora]]"],
                   coverImage="[Event](../Images/Media/fixture-event.png)")
            with (root / "Events" / "Guild Raid.md").open("a") as f:
                f.write("\nDates from the in-game notice: 5–13 November JST. "
                        "[Official source](https://example.com/notice); conflicting dates unresolved.\n\n"
                        "PRIVATE EVENT BODY AND SCREENSHOTS\n")
            run()
            enemy, = read("enemies")
            event, = read("events")
            skills = {s["kind"]: s["layout"] for s in enemy["skills"]}
            self.assertEqual([s["kind"] for s in enemy["skills"]], list(layouts))
            self.assertEqual(enemy["events"], [event["id"]])
            self.assertEqual(event["enemies"], [enemy["id"]])
            self.assertEqual((event["start"], event["end"]), ("2026-11-05", "2026-11-13"))
            self.assertNotIn("sources", event)
            self.assertNotIn("dateNote", event)
            self.assertEqual(event["dateSource"], "Conflicting")
            self.assertTrue((public / "enemies" / enemy["image"]).is_file())
            self.assertTrue((public / "events" / event["image"]).is_file())
            self.assertEqual(skills["Normal"]["chance"]["chance"], 0.2)
            self.assertEqual(skills["Normal"]["chance"]["effects"][0]["durationSeconds"], 3)
            constant = skills["Special"]["skill"]
            self.assertEqual(constant["trigger"]["events"], ["constant"])
            self.assertEqual((constant["effects"][0]["durationSeconds"], constant["effects"][0]["persistent"]), (None, True))
            self.assertEqual(skills["Ultimate"]["followUp"]["effects"][0]["durationSeconds"], 4)
            additional = skills["Additional"]["skill"]
            self.assertEqual((additional["trigger"]["everySeconds"], additional["chance"]), (6, 0.3))
            self.assertTrue(all(s["icon"] == 41 and isinstance(s["gameText"], str) for s in enemy["skills"]))
            for name, before in baseline.items():
                self.assertEqual(read(name), before, name)
            blob = "".join(p.read_text() for p in output.glob("*.json"))
            self.assertNotIn("https://example.com/notice", blob)
            self.assertNotIn("Dates from the in-game notice", blob)
            for private in ('"ownedUnit"', '"currentStars"', "PRIVATE ENEMY", "PRIVATE EVENT"):
                self.assertNotIn(private, blob)
            report = (output / "validation-report.md").read_text()
            self.assertIn("1 enemies, 4 enemy skills, 1 events", report)
            self.assertIn("Event date sources need review", report)
            self.assertNotIn("Broken or ambiguous links", report)
            self.assertNotIn("Missing required values", report)
            self.assertNotIn("Untitled", report)
            self.assertNotIn("Untitled", blob)

            record(root, "EnemySkills", "Deliora Special", kind="Special", skillName="Special skill",
                   enemies=["[[Missing boss]]"], gameText="Permanent buff.", skillTrigger="Constant",
                   skillChance=1.5, skillEffects=["[[Missing effect]]"])
            record(root, "Events", "Guild Raid", start="2026-11-13", end="2026-11-05", enemies=["[[Deliora]]"])
            record(root, "NeutralEffectApplications", "Unused → Self", effect="[[Shield]]",
                   applicationType="Provides", target="Self")
            run()
            report = (output / "validation-report.md").read_text()
            for problem in ("Broken or ambiguous links", "Enemy links", "Neutral Effect Applications nothing links to",
                            "ends before it starts", "skillChance 1.5 is not between 0 and 1"):
                self.assertIn(problem, report)


if __name__ == "__main__":
    unittest.main()
