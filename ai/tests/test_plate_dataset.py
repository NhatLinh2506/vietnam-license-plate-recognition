import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from ai.scripts.plate_dataset import (
    ImageRecord, OUTPUT_HOME, TAGS, annotate, duplicate_groups, prepare_split,
    read_label, readiness, scan, split_groups, validate_prepared,
)
from ai.scripts.plate_runtime import pick_device


BOX = "0 0.5 0.5 0.4 0.3\n"


def approved(group):
    return {"decision": "include", "permission": "approved", "label_review": "positive",
            "source_group": group, **dict.fromkeys(TAGS, "")}


class PrepareTests(unittest.TestCase):
    def setUp(self):
        OUTPUT_HOME.mkdir(parents=True, exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix="test-dataset-", dir=OUTPUT_HOME)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "raw"
        self.labels = self.root / "labels"
        self.source.mkdir()
        self.labels.mkdir()

    def write_image(self, name, seed):
        random_image = np.random.default_rng(seed).integers(0, 256, (60, 80, 3), dtype=np.uint8)
        _, encoded = cv2.imencode(".png", random_image)
        (self.source / name).write_bytes(encoded.tobytes())

    def test_label_format_and_extent(self):
        label = self.labels / "sample.txt"
        for content in ("0 0.9 0.5 0.4 0.2", "0 nan 0.5 0.4 0.2", "1 0.5 0.5 0.2 0.2", BOX + BOX):
            label.write_text(content, encoding="utf-8")
            with self.subTest(content=content), self.assertRaises(ValueError):
                read_label(label)
        label.write_text(BOX, encoding="utf-8")
        self.assertEqual(read_label(label), ((.5, .5, .4, .3),))
        label.write_text("", encoding="utf-8")
        self.assertEqual(read_label(label), ())

    def test_unlabeled_blocked_even_with_manual_approval(self):
        self.write_image("sample.png", 3)
        records = scan(self.source, self.labels)
        self.assertEqual(readiness(records[0], approved("session-a")), "missing_yolo_label")
        with self.assertRaisesRegex(ValueError, "missing_yolo_label"):
            prepare_split(records, {"sample.png": approved("session-a")}, [["sample.png"]],
                          self.source, self.root / "built", 23)
        self.assertFalse((self.root / "built").exists())

    def test_groups_near_duplicates_and_source_groups_are_transitive(self):
        common = {"width": 80, "height": 60, "boxes": ((.5, .5, .4, .3),)}
        records = [
            ImageRecord("a.jpg", **common, file_hash="a", pixel_hash="a", phash=0, dhash=0),
            ImageRecord("b.jpg", **common, file_hash="b", pixel_hash="b", phash=7, dhash=7),
            ImageRecord("c.jpg", **common, file_hash="c", pixel_hash="c", phash=2**40 - 1, dhash=2**40 - 1),
            ImageRecord("d.jpg", **common, file_hash="d", pixel_hash="d", phash=2**54 - 1, dhash=2**54 - 1),
            ImageRecord("e.jpg", **common, file_hash="e", pixel_hash="e", phash=2**62 - 1, dhash=2**8 - 1),
        ]
        groups, counts, _ = duplicate_groups(records, {"b.jpg": approved("shared"), "c.jpg": approved("shared")})
        self.assertIn(["a.jpg", "b.jpg", "c.jpg"], groups)
        self.assertEqual(counts["near_pairs_excluding_pixel_copies"], 1)
        names = {record.name: record for record in records}
        first = split_groups(groups, names, 23)
        self.assertEqual(first, split_groups(groups, names, 23))
        self.assertEqual(first["a.jpg"], first["b.jpg"])
        self.assertEqual(first["a.jpg"], first["c.jpg"])
        self.assertEqual(set(first.values()), {"train", "val", "test"})

    def test_prepared_split_deduplicates_and_detects_mutation(self):
        for index in range(4):
            self.write_image(f"{index}.png", index)
            (self.labels / f"{index}.txt").write_text(BOX, encoding="utf-8")
        (self.source / "copy.png").write_bytes((self.source / "0.png").read_bytes())
        (self.labels / "copy.txt").write_text(BOX, encoding="utf-8")

        records = scan(self.source, self.labels)
        review = {item.name: approved(f"source-{item.name}") for item in records}
        groups, stats, _ = duplicate_groups(records, review)
        self.assertEqual(stats["extra_exact_files"], 1)

        output = self.root / "prepared"
        prepare_split(records, review, groups, self.source, output, 23)
        manifest = validate_prepared(output)
        self.assertEqual(manifest["duplicates_removed"], 1)
        self.assertEqual(len(manifest["images"]), 4)
        self.assertTrue((self.source / "copy.png").is_file())

        row = manifest["images"][0]
        label = (output / "labels" / row["split"] / row["image"]).with_suffix(".txt")
        label.write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            validate_prepared(output)

    def test_review_overlay_draws_the_verified_box(self):
        image = np.zeros((100, 100, 3), dtype=np.uint8)
        annotated = annotate(image, ((.5, .5, .4, .2),))
        self.assertTrue(np.any(annotated[40, 31:70]))
        self.assertFalse(np.any(annotated[50, 50]))

    def test_gpu_unavailable_does_not_satisfy_explicit_cuda_request(self):
        hardware = {"torch_cuda_devices": []}
        self.assertEqual(pick_device("auto", hardware), "cpu")
        with self.assertRaisesRegex(ValueError, "CUDA"):
            pick_device("0", hardware)

    def test_explicit_training_still_requires_prepared_dataset(self):
        import sys
        from ai.scripts.plate_finetune import main

        with (
            patch.object(sys, "argv", ["plate_finetune", "--train", "--device", "cpu", "--dataset", str(self.root)]),
            patch("ai.scripts.plate_finetune.runtime_info", return_value={"torch_cuda_devices": []}),
            patch("ai.scripts.plate_finetune.load_local_detector") as load,
            self.assertRaises(SystemExit) as stopped,
        ):
            main()

        self.assertEqual(stopped.exception.code, 2)
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
