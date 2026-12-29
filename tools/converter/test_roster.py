import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
import yaml


def record(root, folder, title, body="", stem=None, **fields):
    target = root / folder / f"{stem or title}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"---\n{yaml.safe_dump({'title': title, **fields})}---\n{body}", encoding="utf-8")


class RosterExportTests(unittest.TestCase):
    def test_unreleased_records_stay_off_released_pages(self):
        converter = Path(__file__).with_name("convert.py")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record(root, "Banners", "Current Banner", companions=["[[Secret Companion]]"])
            record(root, "Companions", "Secret Companion", tags=["#Unreleased"], companionType="Dragon", rarity="UR")
            record(root, "Enemies", "Secret Enemy", tags=["[[Unreleased]]"], events=["[[Current Event]]"])
            record(root, "Events", "Secret Event", tags=["unRELEASED"], enemies=["[[Current Enemy]]"])
            record(root, "Enemies", "Current Enemy", events=["[[Secret Event]]"])
            record(root, "Events", "Current Event", enemies=["[[Secret Enemy]]"])
            record(root, "EnemySkills", "Secret Skill", enemies=["[[Secret Enemy]]"], skillTrigger="Every 8 sec",
                   skillEffects=["[[Secret Application]]"])
            # used only by the unreleased enemy, with an unreleased effect: held back, never named in the report
            record(root, "NeutralEffectApplications", "Secret Application", effect="[[Secret Effect]]",
                   applicationType="Inflicts", target="All Enemies", enemies=["[[Secret Enemy]]"])
            record(root, "Effects", "Secret Effect", tags=["Unreleased"])
            out = root / "output"
            subprocess.run([sys.executable, "-I", str(converter), str(root), str(out)],
                           check=True, capture_output=True)
            self.assertEqual(json.loads((out / "banners.json").read_text())[0]["companions"], [])
            self.assertEqual(json.loads((out / "enemies.json").read_text())[0]["events"], [])
            self.assertEqual(json.loads((out / "events.json").read_text())[0]["enemies"], [])
            for path in out.iterdir():
                self.assertNotIn("secret", path.read_text().lower(), path.name)
            self.assertNotIn("Broken or ambiguous links", (out / "validation-report.md").read_text())

    def test_released_skill_linking_a_held_back_application_is_reported_without_naming_it(self):
        converter = Path(__file__).with_name("convert.py")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record(root, "Effects", "Shield")
            record(root, "Enemies", "Secret Enemy", tags=["Unreleased"])
            record(root, "Characters", "Leaked Mage", tags=["Unreleased"], rarity="UR", attribute="Brave",
                   identity="Leaked", skills=[f"[[Leaked Mage — {k}]]" for k in ("Normal", "Special", "Ultimate")])
            record(root, "Characters", "Open Mage", rarity="UR", attribute="Brave", identity="Open",
                   skills=[f"[[Open Mage — {k}]]" for k in ("Normal", "Special", "Ultimate")])
            for mage in ("Leaked Mage", "Open Mage"):
                for kind in ("Normal", "Special", "Ultimate"):
                    record(root, "Skills", f"{mage} — {kind}", unit=f"[[{mage}]]", kind=kind, skillName=kind,
                           skillTrigger="Normal Attack", skillEffects=["[[Hidden Shield]]"] if kind == "Normal" else [])
            # lists only unreleased owners, but the released Open Mage links it too
            record(root, "NeutralEffectApplications", "Hidden Shield", effect="[[Shield]]", applicationType="Provides",
                   target="Self", enemies=["[[Secret Enemy]]"], character=["[[Leaked Mage]]"])
            out = root / "output"
            subprocess.run([sys.executable, "-I", str(converter), str(root), str(out)], check=True, capture_output=True)
            report = (out / "validation-report.md").read_text()
            self.assertIn("Skill 'Open Mage — Normal': skillEffects links 1 application(s) whose owner lists", report)
            self.assertNotIn("Leaked Mage — Normal", report)
            for text in ("Hidden Shield", "Secret", "Leaked"):
                self.assertNotIn(text, report)
            unit, = json.loads((out / "units.json").read_text())
            self.assertEqual(unit["name"], "Open Mage")

    def test_collection_titles_and_unreleased_banner(self):
        converter = Path(__file__).with_name("convert.py")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            media = root / "Images" / "Media"
            media.mkdir(parents=True)
            full = Image.new("RGBA", (400, 400))
            full.paste((200, 30, 30, 255), (20, 20, 380, 380))
            full.save(media / "Gray Fullbuster.png")
            thumb = Image.new("RGBA", (256, 256))
            thumb.paste((30, 80, 200, 255), (8, 8, 248, 248))
            thumb.save(media / "Gray Fullbuster (1).png")
            record(root, "Images", "Gray Fullbuster", "Media: ![Image](./Media/Gray%20Fullbuster.png)",
                   collections="UR-Units")
            record(root, "Images", "Gray Fullbuster", "Media: ![Image](./Media/Gray%20Fullbuster%20%281%29.png)",
                   stem="Gray Fullbuster (1)", collections="Roster Thumbnails")
            record(root, "Characters", "Gray Fullbuster", attribute="Brave", rarity="UR", skills=["[[Normal]]"],
                   coverImage="[image](../Images/Media/Gray%20Fullbuster.png)", debutBanner="[[Coming Soon]]")
            record(root, "Banners", "Already Released")
            record(root, "Banners", "Coming Soon", tags=["unRELEASED"], bannerArts=["[[Gray Art]]"],
                   characters=["[[Gray Fullbuster]]"])
            record(root, "BannerArts", "Gray Art", bannerUnit="[[Gray Fullbuster]]",
                   bannerArt="[image](../Images/Media/Gray%20Fullbuster.png)")

            out, public = root / "output", root / "public"
            subprocess.run([sys.executable, "-I", str(converter), str(root), str(out),
                            str(root / "slugs.json"), str(public)], check=True, capture_output=True)
            banners = json.loads((out / "banners.json").read_text())
            units = json.loads((out / "units.json").read_text())
            self.assertEqual([banner["name"] for banner in banners], ["Already Released"])
            self.assertIsNone(units[0]["debutBanner"])
            self.assertIsNone(units[0]["bannerArt"])
            self.assertNotIn("Coming Soon", (out / "slugs.json").read_text())
            report = (out / "validation-report.md").read_text()
            self.assertIn("Banners tagged Unreleased: 1", report)
            self.assertNotIn("Coming Soon", report)
            with Image.open(public / "roster-thumbnails" / "gray-fullbuster.webp") as image:
                self.assertEqual(image.getchannel("A").getextrema(), (0, 255))
                self.assertGreater(image.getpixel((128, 128))[2], 150)
            with Image.open(public / "portraits" / "gray-fullbuster.webp") as image:
                self.assertEqual(image.getchannel("A").getextrema(), (0, 255))
                self.assertGreater(image.getpixel((200, 200))[0], 150)


if __name__ == "__main__":
    unittest.main()
