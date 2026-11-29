"""Ground-truth scoring for a single plate-detection class."""

from collections import Counter
from math import isfinite

from backend.app.services.plate_text import normalize_plate


def read_labels(document):
    if not isinstance(document, dict) or not isinstance(document.get("images"), list):
        raise ValueError("Ground truth phải có danh sách images.")

    labels = {}
    names = set()
    for item in document["images"]:
        if not isinstance(item, dict) or not isinstance(item.get("image"), str):
            raise ValueError("Mỗi ảnh trong ground truth cần có đường dẫn image.")
        name = item["image"].replace("\\", "/")
        if not name or name in names or name.startswith("/") or ":" in name or ".." in name.split("/"):
            raise ValueError("Đường dẫn ground truth phải là đường dẫn tương đối và không trùng.")
        names.add(name)
        plates = item.get("plates")
        if plates is None:
            continue
        if not isinstance(plates, list):
            raise ValueError("plates phải là danh sách hoặc null.")

        labels[name] = []
        for plate in plates:
            box = plate.get("box") if isinstance(plate, dict) else None
            if (
                not isinstance(box, list) or len(box) != 4
                or any(type(value) not in (int, float) or not isfinite(value) for value in box)
                or not (0 <= box[0] < box[2] and 0 <= box[1] < box[3])
            ):
                raise ValueError(f"Bounding box XYXY không hợp lệ: {name}")
            text = plate.get("text")
            if text is not None:
                if not isinstance(text, str) or not 1 <= len(normalize_plate(text)) <= 30:
                    raise ValueError(f"Văn bản chuẩn không hợp lệ: {name}")
                text = normalize_plate(text)
            labels[name].append((box, text))
    return labels


def iou(left, right):
    x1, y1 = max(left[0], right[0]), max(left[1], right[1])
    x2, y2 = min(left[2], right[2]), min(left[3], right[3])
    overlap = max(0, x2 - x1) * max(0, y2 - y1)
    area1 = (left[2] - left[0]) * (left[3] - left[1])
    area2 = (right[2] - right[0]) * (right[3] - right[1])
    union = area1 + area2 - overlap
    return overlap / union if union > 0 else 0


def match_detections(ranked, labels, threshold):
    used = set()
    for name, plate in ranked:
        candidates = (
            (iou(plate["bounding_box"], box), index)
            for index, (box, _) in enumerate(labels[name])
            if (name, index) not in used
        )
        overlap, index = max(candidates, default=(0, -1), key=lambda item: item[0])
        if overlap >= threshold:
            used.add((name, index))
            yield name, index, plate
        else:
            yield name, None, plate


def average_precision(matches, total):
    if not total:
        return None
    points = []
    positives = 0
    for rank, (_, index, _) in enumerate(matches, 1):
        if index is not None:
            positives += 1
            points.append((positives / total, positives / rank))
    return sum(
        max((precision for recall, precision in points if recall >= step / 100), default=0)
        for step in range(101)
    ) / 101


def character_edits(expected, actual):
    """Return the operations from a minimum-distance character alignment."""
    previous = [(index, tuple(("insertion", "-", character) for character in actual[:index]))
                for index in range(len(actual) + 1)]
    for i, source in enumerate(expected, 1):
        current = [(i, tuple(("deletion", character, "-") for character in expected[:i]))]
        for j, target in enumerate(actual, 1):
            if source == target:
                current.append(previous[j - 1])
                continue
            candidates = (
                (previous[j - 1], ("substitution", source, target)),
                (previous[j], ("deletion", source, "-")),
                (current[j - 1], ("insertion", "-", target)),
            )
            (distance, operations), operation = min(candidates, key=lambda item: item[0][0])
            current.append((distance + 1, operations + (operation,)))
        previous = current
    return previous[-1][1]


def evaluate(predictions, labels, *, with_ocr):
    # None identifies the absence of an evaluation set, not zero accuracy.
    labels = {name: records for name, records in labels.items() if name in predictions}
    if not labels:
        return None

    ranked = sorted(
        ((name, plate) for name in labels for plate in predictions[name]),
        key=lambda item: item[1].get("detector_score", item[1]["confidence"]),
        reverse=True,
    )
    total = sum(map(len, labels.values()))
    matches = list(match_detections(ranked, labels, 0.5))
    hit = {(name, index): plate for name, index, plate in matches if index is not None}
    ap50 = average_precision(matches, total)
    ap = [average_precision(match_detections(ranked, labels, i / 100), total) for i in range(55, 100, 5)]

    report = {
        "labeled_images": len(labels), "labeled_plates": total,
        "true_positives": len(hit), "false_positives": len(ranked) - len(hit), "missed": total - len(hit),
        "precision": len(hit) / len(ranked) if ranked else None,
        "recall": len(hit) / total if total else None,
        "map50": ap50, "map50_95": (ap50 + sum(ap)) / 10 if ap50 is not None else None,
    }
    if not with_ocr:
        return report

    exact = matched_count = expected_chars = errors = total_texts = 0
    edit_groups = Counter()
    for name, records in labels.items():
        for index, (_, expected) in enumerate(records):
            if expected is None:
                continue
            plate = hit.get((name, index))
            actual = normalize_plate(plate["plate_number"]) if plate else ""
            operations = character_edits(expected, actual)
            total_texts += 1
            matched_count += plate is not None
            exact += expected == actual
            expected_chars += len(expected)
            errors += len(operations)
            edit_groups.update(f"{kind}:{source}>{target}" for kind, source, target in operations)

    report["ocr"] = {
        "labeled_texts": total_texts,
        "matched_texts": matched_count,
        "exact_plate_accuracy": exact / total_texts if total_texts else None,
        "exact_plate_accuracy_matched": exact / matched_count if matched_count else None,
        "character_error_rate": errors / expected_chars if expected_chars else None,
        "character_errors": errors if total_texts else None,
        "edit_groups": dict(edit_groups.most_common(30)),
    }
    return report


def compare_reads(predictions, baseline):
    """Describe changed output on matching boxes, without interpreting it as accuracy."""
    reference = {
        name: [(plate["bounding_box"], plate["plate_number"]) for plate in plates]
        for name, plates in baseline.items() if name in predictions
    }
    ranked = sorted(
        ((name, plate) for name in reference for plate in predictions[name]),
        key=lambda item: item[1]["detector_score"],
        reverse=True,
    )
    comparable = changed = 0
    for name, index, plate in match_detections(ranked, reference, 0.5):
        if index is not None:
            previous = reference[name][index][1]
            actual = plate["plate_number"]
            comparable += 1
            changed += previous != actual
    return {"matching_boxes": comparable, "different_ocr_reads": changed}
