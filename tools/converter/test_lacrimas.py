"""Signature lacrimas: shared ones list every wizard; an unreleased wizard's lacrima is held back with him."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_issues import record


def wizard(root, name, lacrima=None, apps=(), released=True, tags=None):
    fields = {"rarity": "UR", "attribute": "Technique"} if released else {}
    if tags is not None:
        fields["tags"] = tags
    record(root, "Characters", name, identity=name, collection="Test",
           skills=[f"[[{name} — {k}]]" for k in ("Normal", "Special", "Ultimate")],
           **fields, **({"signatureLacrima": f"[[{lacrima}]]"} if lacrima else {}))
    for kind in ("Normal", "Special", "Ultimate"):
        record(root, "Skills", f"{name} — {kind}", unit=f"[[{name}]]", kind=kind, skillName=kind,
               **({"effectApplications": [f"[[{a}]]" for a in apps]} if kind == "Normal" and apps else {}))


class LacrimaConverterTest(unittest.TestCase):
    def test_signature_for_lists_every_wizard(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory) / "export", Path(directory) / "json"
            wizard(root, "Mage One", "✨ Shared Lacrima")
            wizard(root, "Mage Two", "✨ Shared Lacrima")
            wizard(root, "Mage Three", "✨ Own Lacrima")
            record(root, "Lacrimas", "✨ Shared Lacrima", gameText="ATK + 1",
                   signatureCharacter=["[[Mage One]]", "[[Mage Two]]", "[[Mage One]]"])
            record(root, "Lacrimas", "✨ Own Lacrima", gameText="ATK + 2", signatureCharacter="[[Mage Three]]")
            record(root, "Lacrimas", "Stat Lacrima", gameText="ATK + 3")
            subprocess.run([sys.executable, "-O", str(Path(__file__).with_name("convert.py")), str(root),
                            str(output), str(output / "slugs.json")], check=True, capture_output=True)
            read = lambda name: json.loads((output / f"{name}.json").read_text())
            lac = {l["name"]: l for l in read("lacrimas")}
            unit = {u["name"]: u for u in read("units")}
            shared = lac["Shared Lacrima"]
            self.assertEqual(shared["kind"], "signature")
            self.assertEqual(shared["signatureFor"], [unit["Mage One"]["id"], unit["Mage Two"]["id"]])
            self.assertEqual(lac["Own Lacrima"]["signatureFor"], [unit["Mage Three"]["id"]])
            self.assertEqual(lac["Stat Lacrima"]["kind"], "generic")
            self.assertEqual(lac["Stat Lacrima"]["signatureFor"], [])
            self.assertEqual(unit["Mage One"]["signatureLacrima"], shared["id"])
            self.assertEqual(unit["Mage Two"]["signatureLacrima"], shared["id"])

    def test_unreleased_wizard_holds_back_his_lacrima_and_own_applications(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory) / "export", Path(directory) / "json"
            record(root, "EffectFamilies", "ATK", mechanic="Stat Modifier")
            record(root, "Effects", "ATK Up", effectFamily=["[[ATK]]"], direction="Up")
            # one application shared with a released wizard (it lists both), one only the new wizard uses
            record(root, "EffectApplications", "Shared ATK Up", effect="[[ATK Up]]",
                   character=["[[Old Mage]]", "[[New Mage]]"])
            record(root, "EffectApplications", "New ATK Up", effect="[[ATK Up]]", character=["[[New Mage]]"])
            record(root, "LacrimaEffectApplications", "New Lacrima ATK Up", effect="[[ATK Up]]",
                   lacrima=["[[✨ New Lacrima]]"])
            wizard(root, "Old Mage", apps=["Shared ATK Up"])
            wizard(root, "New Mage", "✨ New Lacrima", apps=["Shared ATK Up", "New ATK Up"], released=False)
            record(root, "Lacrimas", "✨ New Lacrima", gameText="ATK + 9", signatureCharacter="[[New Mage]]",
                   lacrimaEffectApplications=["[[New Lacrima ATK Up]]"])
            subprocess.run([sys.executable, "-O", str(Path(__file__).with_name("convert.py")), str(root),
                            str(output), str(output / "slugs.json")], check=True, capture_output=True)
            read = lambda name: json.loads((output / f"{name}.json").read_text())
            self.assertEqual([u["name"] for u in read("units")], ["Old Mage"])
            self.assertEqual(read("lacrimas"), [])
            published = "".join(p.read_text() for p in output.glob("*.json"))
            self.assertNotIn("New Lacrima", published)
            # the shared application stays (Old Mage uses it); his own one is held back
            self.assertEqual([a["id"] for a in read("applications")], ["shared-atk-up"])
            report = (output / "validation-report.md").read_text()
            self.assertIn("Lacrima '✨ New Lacrima': its signature wizard isn't published yet", report)

    def test_wizard_tagged_unreleased_is_held_back_with_attribute_filled_in(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory) / "export", Path(directory) / "json"
            record(root, "EffectFamilies", "ATK", mechanic="Stat Modifier")
            record(root, "Effects", "ATK Up", effectFamily=["[[ATK]]"], direction="Up")
            record(root, "EffectApplications", "Shared ATK Up", effect="[[ATK Up]]",
                   character=["[[Old Mage]]", "[[Leaked Mage]]"])
            record(root, "EffectApplications", "Leaked ATK Up", effect="[[ATK Up]]", character=["[[Leaked Mage]]"])
            wizard(root, "Old Mage", apps=["Shared ATK Up"], tags=["AppliesAtkIncrease"])
            # Attribute and Rarity filled in; only the tag holds him back. Spelling and case as typed vary.
            wizard(root, "Leaked Mage", "✨ Leaked Lacrima", apps=["Shared ATK Up", "Leaked ATK Up"],
                   tags=["AppliesAtkIncrease", "UNRELEASED"])
            wizard(root, "Link Mage", tags=["[[Unreleased]]"])
            wizard(root, "Hash Mage", tags="#unreleased")
            record(root, "Lacrimas", "✨ Leaked Lacrima", gameText="ATK + 9", signatureCharacter="[[Leaked Mage]]")
            subprocess.run([sys.executable, "-O", str(Path(__file__).with_name("convert.py")), str(root),
                            str(output), str(output / "slugs.json")], check=True, capture_output=True)
            read = lambda name: json.loads((output / f"{name}.json").read_text())
            self.assertEqual([u["name"] for u in read("units")], ["Old Mage"])
            self.assertEqual(read("lacrimas"), [])
            self.assertEqual([a["id"] for a in read("applications")], ["shared-atk-up"])
            published = "".join(p.read_text() for p in output.glob("*.json"))
            for text in ("Leaked", "Link Mage", "Hash Mage", "nreleased", "NRELEASED"):
                self.assertNotIn(text, published)
            report = (output / "validation-report.md").read_text()
            for name in ("Leaked Mage", "Link Mage", "Hash Mage"):
                self.assertIn(f"Character '{name}': tagged Unreleased", report)
            self.assertIn("Lacrima '✨ Leaked Lacrima': its signature wizard isn't published yet", report)


if __name__ == "__main__":
    unittest.main()
