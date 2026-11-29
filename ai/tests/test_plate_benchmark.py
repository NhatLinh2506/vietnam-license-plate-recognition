import unittest
from unittest.mock import patch

import numpy as np

from ai.scripts.plate_metrics import character_edits, evaluate, read_labels
from backend.app.services.plate_service import BASELINE, analyze_frame, decode_image, recognize_plate, rectify_lines
from backend.app.services.plate_text import assess_plate, normalize_plate, order_by_rows, text_confidence


def fragment(text, x, y, score=0.7):
    return ([(x, y), (x + 20, y - 2), (x + 20, y + 9), (x, y + 11)], text, score)


class PlateTextTests(unittest.TestCase):
    def test_registry_normalization_and_two_row_format(self):
        self.assertEqual(normalize_plate("59-x1\n123.45"), "59X112345")
        self.assertEqual(assess_plate("59-X1\n123.45"), ("read", None))
        self.assertEqual(assess_plate(""), ("unreadable", None))

    def test_repairs_are_suggestions_and_ambiguous_series_stays_unresolved(self):
        self.assertEqual(assess_plate("29-A 12O.45"), ("needs_review", "29A12045"))
        self.assertEqual(assess_plate("O9AO1234"), ("needs_review", None))
        self.assertEqual(assess_plate("AB12345"), ("needs_review", None))
        self.assertEqual(normalize_plate("29-A 12O.45"), "29A12O45")

    def test_tilted_rows_keep_column_order(self):
        left = fragment("29", 4, 20)
        right = fragment("A1", 80, 12)
        second_row = fragment("12345", 10, 42)
        ordered = order_by_rows([second_row, right, left])
        self.assertEqual([text for _, text, _ in ordered], ["29", "A1", "12345"])
        self.assertAlmostEqual(text_confidence(ordered), 0.7)


class MetricTests(unittest.TestCase):
    def test_metrics_use_only_verified_images_and_count_duplicate_boxes(self):
        box = [1, 1, 18, 8]
        labels = read_labels({"images": [
            {"image": "positive.jpg", "plates": [{"box": box, "text": "29A1234"}]},
            {"image": "negative.jpg", "plates": []},
            {"image": "not-reviewed.jpg", "plates": None},
        ]})
        correct = {"bounding_box": box, "confidence": 0.9, "plate_number": "29A1234"}
        duplicate = {**correct, "confidence": 0.8}
        metrics = evaluate({
            "positive.jpg": [correct, duplicate],
            "negative.jpg": [],
            "not-reviewed.jpg": [duplicate],
        }, labels, with_ocr=True)
        self.assertEqual(metrics["labeled_images"], 2)
        self.assertEqual(metrics["true_positives"], 1)
        self.assertEqual(metrics["false_positives"], 1)
        self.assertEqual(metrics["recall"], 1)
        self.assertEqual(metrics["precision"], 0.5)
        self.assertEqual(metrics["map50_95"], 1)
        self.assertEqual(metrics["ocr"]["exact_plate_accuracy"], 1)

    def test_unlabeled_does_not_report_accuracy_and_edits_are_aligned(self):
        self.assertIsNone(evaluate({"sample.jpg": []}, {}, with_ocr=True))
        self.assertEqual(character_edits("01B", "O1B5"),
                         (("substitution", "0", "O"), ("insertion", "-", "5")))

    def test_malformed_labels_are_rejected(self):
        with self.assertRaises(ValueError):
            read_labels({"images": [{"image": "../image.png", "plates": []}]})
        with self.assertRaises(ValueError):
            read_labels({"images": [{"image": "image.png", "plates": [{"box": [0, 0, 0, 4]}]}]})


class FakeBox:
    xyxy = np.asarray([[-3.2, -1.5, 90.2, 55.8]])
    conf = [0.8724]


class FakeModel:
    def predict(self, **kwargs):
        self.options = kwargs
        return [type("Result", (), {"boxes": [FakeBox()]})()]


class FakeReader:
    def readtext(self, crop, **options):
        self.crop_size = crop.shape
        self.options = options
        return [fragment("29A-1234", 1, 1, 0.61)]


class PipelineTests(unittest.TestCase):
    def test_deskew_supports_both_opencv_line_shapes(self):
        image = np.zeros((50, 100, 3), np.uint8)
        lines = np.array([[3, 8, 91, 18], [3, 22, 91, 32]], np.int32)
        for shape in (lines, lines.reshape(-1, 1, 4)):
            with patch("backend.app.services.plate_service.cv2.HoughLinesP", return_value=shape):
                rotated, angle = rectify_lines(image)
            self.assertGreater(angle, 3)
            self.assertGreater(rotated.shape[0], image.shape[0])

    def test_crop_xyxy_and_distinct_confidences(self):
        image = np.zeros((60, 55, 3), np.uint8)
        model, reader = FakeModel(), FakeReader()
        result, elapsed, traces = analyze_frame(
            image, model, reader, BASELINE, diagnostics=True, debug=True,
        )
        self.assertEqual(result["plates"], [{
            "plate_number": "29A1234", "confidence": 0.872, "bounding_box": [0, 0, 55, 55],
            "detector_score": 0.8724,
        }])
        self.assertEqual(reader.crop_size, (110, 110, 3))
        self.assertEqual(model.options["conf"], 0.25)
        self.assertEqual(model.options["imgsz"], 640)
        self.assertAlmostEqual(traces[0]["ocr_confidence"], 0.61)
        self.assertNotEqual(traces[0]["detector_confidence"], traces[0]["ocr_confidence"])
        self.assertGreaterEqual(elapsed["ocr_ms"], 0)

    def test_api_wrapper_keeps_existing_json_fields(self):
        import cv2

        _, encoded = cv2.imencode(".jpg", np.zeros((60, 55, 3), np.uint8))
        with (
            patch("backend.app.services.plate_service.load_detector", return_value=FakeModel()),
            patch("backend.app.services.plate_service.load_easyocr", return_value=FakeReader()),
        ):
            result = recognize_plate(encoded.tobytes())
        self.assertEqual(set(result), {"success", "total_plates", "plates", "result_image"})
        self.assertEqual(set(result["plates"][0]), {"plate_number", "confidence", "bounding_box"})
        self.assertTrue(result["result_image"].startswith("data:image/jpeg;base64,"))
        with self.assertRaises(ValueError):
            decode_image(b"")


if __name__ == "__main__":
    unittest.main()
