import unittest

from ai.scripts.plate_review import normalize_box, read_approval


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.batch = {"name": "sample", "manual_only": False, "items": [{"name": "image.jpg", "sha256": "abc"}]}
        self.row = {
            "name": "image.jpg", "sha256": "abc", "status": "verified",
            "permission": True, "origin": "real", "group": "camera-session-b",
            "role": "development", "independent": False, "boxes": [[.5, .5, .2, .1]],
        }

    def with_change(self, **changes):
        return {"batch": "sample", "items": [{**self.row, **changes}]}

    def test_proposal_never_imports_before_confirmation(self):
        with self.assertRaisesRegex(ValueError, "Thiếu xác nhận"):
            read_approval(self.with_change(status="unverified"), self.batch)
        with self.assertRaisesRegex(ValueError, "Thiếu xác nhận"):
            read_approval(self.with_change(permission=False), self.batch)
        values = read_approval(self.with_change(), self.batch)
        self.assertEqual(values["image.jpg"][1], "0 0.5 0.5 0.2 0.1")

    def test_test_images_require_manual_batch_and_independent_real_source(self):
        with self.assertRaisesRegex(ValueError, "thủ công"):
            read_approval(self.with_change(role="test", independent=True), self.batch)
        self.batch["manual_only"] = True
        with self.assertRaisesRegex(ValueError, "ảnh thật"):
            read_approval(self.with_change(role="test", independent=True, origin="synthetic"), self.batch)
        with self.assertRaisesRegex(ValueError, "phiên độc lập"):
            read_approval(self.with_change(role="test"), self.batch)
        self.assertIn("image.jpg", read_approval(self.with_change(role="test", independent=True), self.batch))

    def test_changed_file_hash_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "khác ảnh gốc"):
            read_approval(self.with_change(sha256="changed"), self.batch)

    def test_proposals_are_clipped_and_normalized(self):
        self.assertEqual(normalize_box([-9, 0, 50, 40], 100, 80), [.25, .25, .5, .5])
        self.assertIsNone(normalize_box([10, 10, 10, 30], 100, 80))


if __name__ == "__main__":
    unittest.main()
