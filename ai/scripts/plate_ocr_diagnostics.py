"""Measure alternate EasyOCR inputs without changing production inference."""

import argparse
from collections import Counter
from dataclasses import replace
from importlib.metadata import version
import json
from math import ceil, floor
from pathlib import Path
from statistics import median
from time import perf_counter

import cv2
import numpy as np

from ai.scripts.plate_dataset import PRODUCTION_MODEL, ROOT, configure_console, sha256
from ai.scripts.plate_metrics import character_edits, match_detections, read_labels
from ai.scripts.plate_runtime import load_local_detector, setup_local_runtime
from backend.app.services.plate_ocr import ALLOWLIST, load_easyocr
from backend.app.services.plate_service import BASELINE, analyze_frame, decode_image, prepare_crop, read_fragments
from backend.app.services.plate_text import normalize_plate, order_by_rows

PROFILE_MODES = {
    "baseline": "baseline",
    "crop-native": "crop-native",
    "crop-adaptive": "crop-adaptive",
    "row-order": "row-order",
    "rows": "rows",
    "rows-clahe": "rows-clahe",
    "fp32-baseline": "baseline",
    "fp32-rows": "rows",
}
DEFAULT_PROFILES = tuple(name for name in PROFILE_MODES if not name.startswith("crop-"))


def plate_crop(image, box):
    h, w = image.shape[:2]
    x1, y1, x2, y2 = box
    return image[max(0, floor(y1)):min(h, ceil(y2)), max(0, floor(x1)):min(w, ceil(x2))]


def row_boxes(gray):
    height, width = gray.shape
    if width / height >= 2.2 or height < 18:
        return [[0, width, 0, height]]

    # Horizontal gradients respond to glyph strokes; look for a gap near mid-height.
    margin = max(1, round(width * 0.1))
    edges = cv2.Sobel(gray[:, margin:-margin], cv2.CV_32F, 1, 0)
    activity = np.abs(edges).mean(axis=1)
    activity = np.convolve(activity, np.ones(5) / 5, mode="same")
    low, high = round(height * 0.38), round(height * 0.62)
    middle = low + int(np.argmin(activity[low:high + 1]))
    return [[0, width, 0, middle], [0, width, middle, height]]


def read_crop(reader, crop, mode):
    if mode == "crop-native":
        return read_fragments(reader, crop, BASELINE)
    if mode == "crop-adaptive":
        prepared, _ = prepare_crop(crop, replace(BASELINE, adaptive_crop=True))
        return read_fragments(reader, prepared, BASELINE)
    prepared, _ = prepare_crop(crop, BASELINE)
    if mode == "baseline":
        return read_fragments(reader, prepared, BASELINE)
    if mode == "row-order":
        return order_by_rows(read_fragments(reader, prepared, BASELINE))

    gray = cv2.cvtColor(prepared, cv2.COLOR_BGR2GRAY)
    if mode == "rows-clahe":
        gray = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
    if gray.shape[1] < 3:
        return []
    return reader.recognize(gray, horizontal_list=row_boxes(gray), free_list=[], allowlist=ALLOWLIST)


def score(reads):
    errors = Counter()
    expected_chars = exact = matched = 0
    times = []
    for expected, actual, elapsed in reads:
        errors.update(
            f"{kind}:{source}>{target}" for kind, source, target in character_edits(expected, actual)
        )
        expected_chars += len(expected)
        exact += actual == expected
        if elapsed is not None:
            matched += 1
            times.append(elapsed)
    return {
        "texts": len(reads), "matched_crops": matched, "exact_count": exact,
        "exact_plate_accuracy": exact / len(reads),
        "exact_plate_accuracy_matched": exact / matched if matched else None,
        "character_error_rate": sum(errors.values()) / expected_chars,
        "character_errors": sum(errors.values()), "expected_chars": expected_chars,
        "ocr_median_ms": round(median(times), 2) if times else None,
        "edit_groups": dict(errors.most_common(12)),
    }


def run_cohort(source, label_path, model, detector, profiles):
    labels = read_labels(json.loads(label_path.read_text(encoding="utf-8-sig")))
    reads = {(box_source, name): [] for box_source in ("detected", "ground_truth") for name in profiles}
    for name, targets in labels.items():
        if not any(expected for _, expected in targets):
            continue
        image = decode_image((source / name).read_bytes())
        height, width = image.shape[:2]
        if any(box[2] > width + 0.01 or box[3] > height + 0.01 for box, _ in targets):
            raise ValueError(f"Nhãn nằm ngoài ảnh: {name}")
        result, _, _ = analyze_frame(image, model, None, detector, diagnostics=True)
        predictions = sorted(result["plates"], key=lambda plate: plate["detector_score"], reverse=True)
        detected = {
            index: plate["bounding_box"]
            for _, index, plate in match_detections(((name, plate) for plate in predictions), labels, 0.5)
            if index is not None
        }
        for index, (truth_box, expected) in enumerate(targets):
            if expected is None:
                continue
            for box_source, box in (("detected", detected.get(index)), ("ground_truth", truth_box)):
                crop = plate_crop(image, box) if box is not None else None
                for profile, (reader, mode) in profiles.items():
                    actual, elapsed = "", None
                    if crop is not None:
                        started = perf_counter()
                        fragments = read_crop(reader, crop, mode)
                        elapsed = (perf_counter() - started) * 1000
                        actual = normalize_plate("".join(fragment[1] for fragment in fragments))
                    reads[box_source, profile].append((expected, actual, elapsed))
    if not next(iter(reads.values())):
        raise ValueError(f"Không có nhãn văn bản chuẩn: {label_path}")
    return [
        {"box_source": box_source, "profile": profile, **score(predictions)}
        for (box_source, profile), predictions in reads.items()
    ]


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", nargs=3, action="append", required=True,
                        metavar=("NAME", "IMAGES", "MANUAL_JSON"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--imgsz", type=int, default=BASELINE.image_size)
    parser.add_argument("--profile", choices=PROFILE_MODES, action="append")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads phải lớn hơn 0.")
    if args.imgsz < 32 or args.imgsz % 32:
        parser.error("--imgsz phải là bội số dương của 32.")
    if len({name for name, _, _ in args.cohort}) != len(args.cohort):
        parser.error("Tên cohort bị trùng.")
    if args.output.exists():
        parser.error("Tệp báo cáo đã tồn tại. Chọn tên mới để giữ kết quả cũ.")

    setup_local_runtime()
    import easyocr
    import torch

    torch.set_num_threads(args.threads)
    cv2.setNumThreads(1)
    model = load_local_detector(PRODUCTION_MODEL)
    detector = replace(BASELINE, image_size=args.imgsz)
    requested = dict.fromkeys(args.profile or DEFAULT_PROFILES)
    readers = {}
    profiles = {}
    for name in requested:
        fp32 = name.startswith("fp32-")
        if fp32 not in readers:
            readers[fp32] = (
                easyocr.Reader(["en"], gpu=False, quantize=False, download_enabled=False)
                if fp32 else load_easyocr()
            )
        profiles[name] = (readers[fp32], PROFILE_MODES[name])
    warmup = np.full((64, 160, 3), 220, np.uint8)
    analyze_frame(warmup, model, None, detector)
    for reader, mode in profiles.values():
        read_crop(reader, warmup, mode)
    report = {
        "scope": "Exploratory, labeled text only. Missed detections count as empty predictions.",
        "checkpoint": PRODUCTION_MODEL.relative_to(ROOT).as_posix(),
        "checkpoint_sha256": sha256(PRODUCTION_MODEL.read_bytes()),
        "easyocr": version("easyocr"),
        "torch": torch.__version__,
        "cpu_threads": args.threads,
        "imgsz": detector.image_size,
        "confidence": detector.confidence,
        "match_iou": 0.5,
        "cohorts": {},
    }
    for name, source, path in args.cohort:
        label_path = Path(path)
        rows = run_cohort(Path(source), label_path, model, detector, profiles)
        report["cohorts"][name] = {
            "images": str(Path(source).resolve()), "labels_sha256": sha256(label_path.read_bytes()), "profiles": rows,
        }
        for row in rows:
            print(f"{name} {row['box_source']} {row['profile']}: "
                  f"{row['exact_count']}/{row['texts']} exact, CER {row['character_error_rate']:.2%}", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
