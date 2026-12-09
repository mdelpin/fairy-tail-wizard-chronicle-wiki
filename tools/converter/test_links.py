"""Check the link formats written to Capacities export properties."""
import unittest

from common import links, resolve, title_index


class ExportLinkTest(unittest.TestCase):
    def test_same_folder_link_resolves_by_encoded_filename(self):
        records = {
            "Remove All Debuffs": {"fm": {"title": "Cleanse"}},
            "Other Cleanse": {"fm": {"title": "Cleanse"}},
        }
        link, = links("[Cleanse](./Remove%20All%20Debuffs.md)")
        self.assertEqual(resolve(link, records, title_index(records)), ("Remove All Debuffs", None))

    def test_existing_formats_can_share_a_property_with_same_folder_links(self):
        self.assertEqual(links([
            "[[Freeze]]",
            "[Bind](./Bind.md)",
            "[Top Bleed](../Effects/Top%20Bleed.md)",
        ]), [
            ("Freeze", None, None),
            ("Bind", None, "Bind"),
            ("Top Bleed", "Effects", "Top Bleed"),
        ])


if __name__ == "__main__":
    unittest.main()
