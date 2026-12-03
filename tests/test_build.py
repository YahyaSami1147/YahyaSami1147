import unittest
from xml.etree import ElementTree

from scripts.build import choose_featured, constellation, hero, wrap_text


def project(name, pushed, **overrides):
    item = {
        "name": name,
        "desc": "",
        "stars": 0,
        "forks": 0,
        "created": "2025-01-01T00:00:00Z",
        "pushed": pushed,
        "lang": "TypeScript",
        "color": "#3178c6",
        "pinned": False,
    }
    item.update(overrides)
    return item


class FeaturedProjectTests(unittest.TestCase):
    def test_hero_intro_uses_roles_instead_of_repository_languages(self):
        svg = hero({
            "name": "Yahya Sami",
            "login": "YahyaSami1147",
            "location": "Pakistan",
            "langs": [("TypeScript", "#3178c6", 100), ("ShaderLab", "#65758b", 50), ("HTML", "#e34c26", 25)],
            "repos_public": 25,
            "repos_private": 0,
            "stars": 5,
            "contributions": 227,
            "followers": 7,
        }, None)
        ElementTree.fromstring(svg)

        self.assertIn("Software Engineer", svg)
        self.assertIn("Full Stack Developer", svg)
        self.assertNotIn("TypeScript", svg)
        self.assertNotIn("ShaderLab", svg)
        self.assertNotIn(">HTML<", svg)

    def test_only_first_four_unique_pinned_projects_are_selected(self):
        pinned = [
            project("pinned-one", "2024-01-01T00:00:00Z"),
            project("pinned-two", "2024-02-01T00:00:00Z"),
            project("pinned-one", "2024-03-01T00:00:00Z"),
            project("pinned-three", "2024-04-01T00:00:00Z"),
            project("pinned-four", "2024-05-01T00:00:00Z"),
            project("pinned-five", "2024-06-01T00:00:00Z"),
        ]

        selected = choose_featured(pinned)

        self.assertEqual(
            [item["name"] for item in selected],
            ["pinned-one", "pinned-two", "pinned-three", "pinned-four"],
        )
        self.assertTrue(all(item["pinned"] for item in selected))

    def test_showcase_renders_project_details_as_valid_svg_cards(self):
        data = {
            "login": "YahyaSami1147",
            "featured": [
                project("Product-Website", "2026-12-03T14:54:02Z",
                        desc="Create <useful> products & experiences", lang="TypeScript", pinned=True),
                project("Study-Flow", "2026-08-31T14:31:46Z", lang="JavaScript", pinned=True),
                project("Animal-Shelter", "2026-05-14T15:41:36Z", lang="PHP", pinned=True),
                project("Fourth-Project", "2026-05-01T15:41:36Z", lang="Python", pinned=True),
            ],
        }

        svg = constellation(data)
        ElementTree.fromstring(svg)

        self.assertIn("Product-Website", svg)
        self.assertIn("Create &lt;useful&gt; products &amp; experiences", svg)
        self.assertIn("Study-Flow", svg)
        self.assertIn("Animal-Shelter", svg)
        self.assertIn("Fourth-Project", svg)
        self.assertIn("PINNED PROJECT / 01", svg)
        self.assertIn("PINNED PROJECT / 04", svg)
        self.assertNotIn("RECENT", svg)
        self.assertEqual(svg.count('width="448" height="148"'), 4)
        self.assertEqual(svg.count('class="reveal" style="animation-delay:'), 4)

    def test_single_pinned_project_uses_same_card_layout(self):
        svg = constellation({
            "login": "YahyaSami1147",
            "featured": [project("APlus-indicator", "2026-08-03T22:05:53Z", pinned=True)],
        })
        ElementTree.fromstring(svg)

        self.assertIn("PINNED PROJECT / 01", svg)
        self.assertIn("APlus-indicator", svg)
        self.assertIn('width="448" height="148"', svg)
        self.assertNotIn('width="920" height="298"', svg)

    def test_empty_showcase_has_a_clear_empty_state(self):
        svg = constellation({"login": "YahyaSami1147", "featured": []})
        ElementTree.fromstring(svg)

        self.assertIn("No public projects yet", svg)

    def test_wrapped_descriptions_are_bounded_and_mark_truncation(self):
        lines = wrap_text("A description that is much too long to fit on a single line", 20, 2)

        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("..."))
        self.assertTrue(all(len(line) <= 20 for line in lines))


if __name__ == "__main__":
    unittest.main()
