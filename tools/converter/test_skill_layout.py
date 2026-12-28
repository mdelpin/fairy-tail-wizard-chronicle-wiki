"""The new skill layout: groups, the duration rule, and the comparison with the old Effect Applications."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_issues import record


def sample(root):
    for family, mechanic in (("Damage", "Instant Damage"), ("Heal", "Instant Heal"), ("Bleed", "Damage Over Time"),
                             ("Continuous Heal", "Heal Over Time"), ("DEF", "Stat Modifier")):
        record(root, "EffectFamilies", family, mechanic=mechanic)
    for effect, family in (("Damage", "Damage"), ("Additional Damage", "Damage"), ("Heal", "Heal"), ("Top Bleed", "Bleed"),
                           ("Top Continuous Heal", "Continuous Heal"), ("High DEF Increase", "DEF")):
        record(root, "Effects", effect, effectFamily=[f"[[{family}]]"], polarity="Harmful")
    record(root, "Characters", "Test Mage", rarity="UR", attribute="Technique", identity="Test", collection="Test",
           skills=[f"[[Test Mage — {k}]]" for k in ("Normal", "Special", "Ultimate")])

    def old(title, effect, trigger, target, chance=None, duration=None, value=None, **extra):
        record(root, "EffectApplications", title, effect=f"[[{effect}]]", activationInterval=trigger,
               applicationType="Inflicts", target=target, chance=chance, durationSeconds=duration,
               effectValue=value, valueUnit="Percent of Own ATK" if value else None, character=["[[Test Mage]]"],
               **extra)
        return f"[[{title}]]"

    def neutral(title, effect, target, value=None, characters=("Test Mage",)):
        record(root, "NeutralEffectApplications", title, effect=f"[[{effect}]]", applicationType="Inflicts",
               target=target, effectValue=value, valueUnit="Percent of Own ATK" if value else None,
               character=[f"[[{c}]]" for c in characters])
        return f"[[{title}]]"

    record(root, "Requirements", "Target Hit has Bleed (after hit)", requiredEffectFamilies=["[[Bleed]]"],
           effectFamilyMatchRule="Any", effectConditionSubject="Target Hit",
           effectEvaluationTiming="After Attack Hits", requiredEffectState="Present")
    # Ultimate: damage, then a 50% roll that needs Bleed; matches its old applications exactly
    record(root, "Skills", "Test Mage — Ultimate", unit="[[Test Mage]]", kind="Ultimate", skillName="Ult",
           effectApplications=[
               old("Old Ult Damage", "Damage", "Every 10 sec", "All Enemies", value=900),
               old("Old Ult Bleed", "Top Bleed", "Every 10 sec, After Attack Hits", "Each Target Hit", chance=0.5,
                   duration=5, requiredEffectFamilies=["[[Bleed]]"], effectFamilyMatchRule="Any",
                   effectConditionSubject="Target Hit", effectEvaluationTiming="After Attack Hits",
                   requiredEffectState="Present"),
               # the old record has no Additional Damage Effect: the same hit is plain Damage there
               old("Old Ult Extra", "Damage", "Every 10 sec, After Attack Hits", "Each Target Hit", value=300,
                   requiredEffectFamilies=["[[Bleed]]"], effectFamilyMatchRule="Any",
                   effectConditionSubject="Target Hit", effectEvaluationTiming="After Attack Hits",
                   requiredEffectState="Present")],
           skillTrigger="Every 10 sec", skillEffects=[neutral("Damage → All Enemies – 900%", "Damage", "All Enemies", 900)],
           followUpTrigger="After Skill Hit", followUpChance=0.5, chanceDuration=5,
           followUpEffects=[neutral("Additional Damage → Each Target Hit – 300%", "Additional Damage",
                                    "Each Target Hit", 300)],
           chanceEffects=[neutral("Top Bleed → Each Target Hit", "Top Bleed", "Each Target Hit")],
           followUpRequirement=["[[Target Hit has Bleed (after hit)]]"])
    # Special: an instant heal followed by a lasting one; the group duration must not reach the heal
    record(root, "Skills", "Test Mage — Special", unit="[[Test Mage]]", kind="Special", skillName="Sp",
           effectApplications=[old("Old Sp Heal", "Heal", "Normal Skill Hit", "Self", value=300),
                               old("Old Sp CH", "Top Continuous Heal", "Normal Skill Hit, After Heal", "Self",
                                   duration=5)],
           skillTrigger="Normal Skill Hit", skillEffects=[neutral("Heal → Self – 300%", "Heal", "Self", 300)],
           followUpTrigger="After Heal", followUpDuration=5,
           followUpEffects=[neutral("Top Continuous Heal → Self", "Top Continuous Heal", "Self")])
    # Normal: the new chance (30%) disagrees with the old record (20%); its neutral application lists a stranger
    record(root, "Skills", "Test Mage — Normal", unit="[[Test Mage]]", kind="Normal", skillName="N",
           effectApplications=[old("Old N Damage", "Damage", "Normal Attack", "Single Enemy", value=130),
                               old("Old N DEF", "High DEF Increase", "Normal Skill Hit", "Self", chance=0.2,
                                   duration=3)],
           skillTrigger="Normal Attack", skillEffects=[neutral("Damage → Single Enemy – 130%", "Damage",
                                                               "Single Enemy", 130)],
           followUpTrigger="After Skill Hit", followUpChance=0.3, chanceDuration=3,
           chanceEffects=[neutral("High DEF Increase → Self", "High DEF Increase", "Self",
                                  characters=("Test Mage", "Other Mage"))])
    record(root, "Characters", "Other Mage", identity="Other")  # a template: no rarity or attribute
    neutral("Unused → Self", "High DEF Increase", "Self")


class SkillLayoutTest(unittest.TestCase):
    def test_layout_and_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory) / "export", Path(directory) / "json"
            sample(root)
            subprocess.run([sys.executable, str(Path(__file__).with_name("convert.py")), str(root), str(output),
                            str(output / "slugs.json")], check=True, capture_output=True)
            unit, = json.loads((output / "units.json").read_text())
            skills = {s["kind"]: s["layout"] for s in unit["skills"]}

            ult = skills["Ultimate"]
            self.assertEqual(ult["skill"]["trigger"]["everySeconds"], 10)
            self.assertEqual([e["effect"] for e in ult["skill"]["effects"]], ["damage"])
            self.assertEqual(ult["chance"]["chance"], 0.5)
            self.assertEqual(ult["chance"]["effects"][0]["durationSeconds"], 5)
            self.assertEqual(ult["followUp"]["requirement"]["families"], ["Bleed"])
            self.assertEqual(ult["followUp"]["requirement"]["subject"], "Target Hit")
            self.assertEqual([e["effect"] for e in ult["followUp"]["effects"]], ["additional-damage"])

            sp = skills["Special"]
            self.assertIsNone(sp["skill"]["effects"][0]["durationSeconds"])  # instant heal
            self.assertEqual(sp["followUp"]["effects"][0]["durationSeconds"], 5)
            self.assertIsNone(sp["chance"])

            published = (output / "units.json").read_text()
            self.assertNotIn("_characters", published)

            report = (output / "validation-report.md").read_text()
            differs = report.split("## Skill layout differs from the old Effect Applications")[1].split("\n## ")[0]
            self.assertIn("Test Mage — Normal: differs in chance", differs)
            self.assertNotIn("Ultimate", differs)
            self.assertNotIn("Special", differs)
            self.assertIn("'High DEF Increase → Self': lists Other Mage, but no skill of Other Mage links it", report)
            self.assertIn("Neutral Effect Applications no skill links to", report)
            self.assertIn("Unused → Self", report)


if __name__ == "__main__":
    unittest.main()
