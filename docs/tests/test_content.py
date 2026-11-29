from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

DOCS_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DOCS_ROOT))

from scripts import content  # noqa: E402


class ContentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.groups = content.normalize_all(write=False)

    def test_all_records_are_valid(self) -> None:
        content.validate_all(self.groups)

    def test_json_is_canonical(self) -> None:
        for records in self.groups:
            for path, record in records:
                expected = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
                self.assertEqual(path.read_text(encoding="utf-8"), expected, path)

    def test_generated_pages_are_current(self) -> None:
        content.check_pages(content.rendered_pages(self.groups))

    def test_every_content_group_has_records(self) -> None:
        publications, talks, software = self.groups
        self.assertTrue(publications)
        self.assertTrue(talks)
        self.assertTrue(software)

    def test_activity_date_labels(self) -> None:
        self.assertEqual(
            content.activity_date({"year": 2026, "month": "June", "day": 9, "end_day": 10}),
            ("2026-06-09", "9–10 June 2026"),
        )
        self.assertEqual(
            content.activity_date({"year": 2023, "month": "January"}),
            ("2023-01", "January 2023"),
        )
        self.assertEqual(
            content.activity_date({"year": 2011}),
            ("2011", "2011"),
        )

    def test_activity_types_are_canonical(self) -> None:
        _, activities, _ = self.groups
        self.assertEqual(
            {record["type"] for _, record in activities},
            set(content.ACTIVITY_TYPE_LABELS),
        )


if __name__ == "__main__":
    unittest.main()
