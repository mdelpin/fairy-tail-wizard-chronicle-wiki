"""The skill layout: groups, the duration rule and the Character list on Neutral Effect Applications."""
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

    def neutral(title, effect, target, value=None, characters=("Test Mage",)):
        record(root, "NeutralEffectApplications", title, effect=f"[[{effect}]]", applicationType="Inflicts",
               target=target, effectValue=value, valueUnit="Percent of Own ATK" if value else None,
               character=[f"[[{c}]]" for c in characters])
        return f"[[{title}]]"

    record(root, "Requirements", "Target Hit has Bleed (after hit)", requiredEffectFamilies=["[[Bleed]]"],
           effectFamilyMatchRule="Any", effectConditionSubject="Target Hit",
           effectEvaluationTiming="After Attack Hits", requiredEffectState="Present")
    # Ultimate: damage, then a 50% roll that needs Bleed
    record(root, "Skills", "Test Mage — Ultimate", unit="[[Test Mage]]", kind="Ultimate", skillName="Ult",
           skillTrigger="Every 10 sec", skillEffects=[neutral("Damage → All Enemies – 900%", "Damage", "All Enemies", 900)],
           followUpTrigger="After Skill Hit", followUpChance=0.5, chanceDuration=5,
           followUpEffects=[neutral("Additional Damage → Each Target Hit – 300%", "Additional Damage",
                                    "Each Target Hit", 300)],
           chanceEffects=[neutral("Top Bleed → Each Target Hit", "Top Bleed", "Each Target Hit")],
           followUpRequirement=["[[Target Hit has Bleed (after hit)]]"])
    # Special: an instant heal followed by a lasting one; the group duration must not reach the heal
    record(root, "Skills", "Test Mage — Special", unit="[[Test Mage]]", kind="Special", skillName="Sp",
           skillTrigger="Normal Skill Hit", skillEffects=[neutral("Heal → Self – 300%", "Heal", "Self", 300)],
           followUpTrigger="After Heal", followUpDuration=5,
           followUpEffects=[neutral("Top Continuous Heal → Self", "Top Continuous Heal", "Self")])
    # Normal: a 30% roll after the hit; its neutral application lists a stranger
    record(root, "Skills", "Test Mage — Normal", unit="[[Test Mage]]", kind="Normal", skillName="N",
           skillTrigger="Normal Attack", skillEffects=[neutral("Damage → Single Enemy – 130%", "Damage",
                                                               "Single Enemy", 130)],
           followUpTrigger="After Skill Hit", followUpChance=0.3, chanceDuration=3,
           chanceEffects=[neutral("High DEF Increase → Self", "High DEF Increase", "Self",
                                  characters=("Test Mage", "Other Mage"))])
    record(root, "Characters", "Other Mage", identity="Other")  # a template: no rarity or attribute
    neutral("Unused → Self", "High DEF Increase", "Self")


class SkillLayoutTest(unittest.TestCase):
    def test_layout_and_character_list(self):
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
            self.assertEqual(skills["Normal"]["chance"]["chance"], 0.3)
            self.assertIn("'High DEF Increase → Self': lists Other Mage, but no skill of Other Mage links it", report)
            self.assertIn("Neutral Effect Applications nothing links to", report)
            self.assertIn("Unused → Self", report)


if __name__ == "__main__":
    unittest.main()
