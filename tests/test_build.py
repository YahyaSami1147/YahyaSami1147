import unittest

from scripts.build import (
    FEATURED_END,
    FEATURED_START,
    choose_featured,
    render_featured_work,
    replace_featured_work,
)


def project(name, pushed, **overrides):
    item = {
        "name": name,
        "pushed": pushed,
        "desc": "",
        "stars": 0,
        "lang": None,
    }
    item.update(overrides)
    return item


class FeaturedWorkTests(unittest.TestCase):
    def test_pins_are_kept_and_recent_public_candidates_fill_remaining_slots(self):
        pinned = [project("pinned", "2024-01-01T00:00:00Z")]
        candidates = [
            project("older", "2025-01-01T00:00:00Z"),
            project("recent", "2026-01-01T00:00:00Z"),
            project("pinned", "2026-02-01T00:00:00Z"),
        ]

        selected = choose_featured(pinned, candidates, limit=3)

        self.assertEqual([item["name"] for item in selected], ["pinned", "recent", "older"])

    def test_featured_markup_links_projects_and_escapes_text(self):
        data = {
            "login": "YahyaSami1147",
            "featured": [project("Data & Viz", "2026-01-01T00:00:00Z",
                                 desc="Build <better> charts", stars=1234, lang="TypeScript")],
        }

        markup = render_featured_work(data)

        self.assertIn("https://github.com/YahyaSami1147/Data%20%26%20Viz", markup)
        self.assertIn("Data &amp; Viz", markup)
        self.assertIn("Build &lt;better&gt; charts", markup)
        self.assertIn("1,234 stars", markup)
        self.assertIn(FEATURED_START, markup)
        self.assertIn(FEATURED_END, markup)

    def test_empty_featured_list_links_to_all_repositories(self):
        markup = render_featured_work({"login": "YahyaSami1147", "featured": []})

        self.assertIn("https://github.com/YahyaSami1147?tab=repositories", markup)

    def test_replace_featured_work_preserves_surrounding_readme(self):
        readme = f"before\n{FEATURED_START}\nold content\n{FEATURED_END}\nafter"

        updated = replace_featured_work(readme, {
            "login": "YahyaSami1147",
            "featured": [project("new-project", "2026-01-01T00:00:00Z")],
        })

        self.assertTrue(updated.startswith("before\n" + FEATURED_START))
        self.assertTrue(updated.endswith(FEATURED_END + "\nafter"))
        self.assertNotIn("old content", updated)
        self.assertIn("new-project", updated)

    def test_missing_markers_are_reported(self):
        with self.assertRaises(ValueError):
            replace_featured_work("README without markers", {"login": "user", "featured": []})


if __name__ == "__main__":
    unittest.main()
