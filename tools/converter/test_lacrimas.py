"""Signature lacrimas: one shared by two wizards publishes both, so the team builder allows two copies."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_issues import record


def wizard(root, name, lacrima=None):
    record(root, "Characters", name, rarity="UR", attribute="Technique", identity=name, collection="Test",
           skills=[f"[[{name} — {k}]]" for k in ("Normal", "Special", "Ultimate")],
           **({"signatureLacrima": f"[[{lacrima}]]"} if lacrima else {}))
    for kind in ("Normal", "Special", "Ultimate"):
        record(root, "Skills", f"{name} — {kind}", unit=f"[[{name}]]", kind=kind, skillName=kind)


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


if __name__ == "__main__":
    unittest.main()
