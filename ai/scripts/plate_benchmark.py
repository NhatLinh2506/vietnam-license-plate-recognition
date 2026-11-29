"""Offline ALPR audit, benchmark, and per-image debug tool."""

import argparse
from base64 import b64decode
from collections import Counter
import csv
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import os
import platform
import random
import re
from statistics import mean, median
from time import perf_counter

from ai.scripts.plate_metrics import compare_reads, evaluate, read_labels

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "data" / "results" / "alpr"
IMAGE_TYPES = {".jpg", ".jpeg", ".png"}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "baseline", "compare", "debug"))
    parser.add_argument("--images", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--labels", type=Path, help="JSON xác minh thủ công, xem docs/alpr-benchmark.md")
    parser.add_argument("--limit", type=int, default=16, help="0 dùng tất cả ảnh")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--device", default="cpu", help="cpu hoặc cuda:0")
    parser.add_argument("--name", default="run", help="Tên thư mục trong data/results/alpr")
    parser.add_argument("--draft-labels", action="store_true", help="Xuất danh sách ảnh chưa gán nhãn")
    parser.add_argument("--debug-image", type=Path, help="Đường dẫn ảnh local cho chế độ debug")
    parser.add_argument("--profile", default="baseline", help="Cấu hình dùng cho debug")
    parser.add_argument("--paddle-det", type=Path)
    parser.add_argument("--paddle-rec", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,45}", args.name):
        parser.error("--name chỉ nhận chữ, số, _ và -")
    if args.limit < 0 or not 1 <= args.threads <= 32:
        parser.error("Cần --limit >= 0 và --threads từ 1 đến 32")
    if args.device != "cpu" and not re.fullmatch(r"cuda:[0-9]+", args.device):
        parser.error("--device phải là cpu hoặc cuda:N")
    if args.mode == "debug" and not args.debug_image:
        parser.error("Chế độ debug cần --debug-image")
    if bool(args.paddle_det) != bool(args.paddle_rec):
        parser.error("Cần chỉ định cả --paddle-det và --paddle-rec")
    return args


def choose_samples(paths, limit, seed):
    if not limit or limit >= len(paths):
        return paths
    return sorted(random.Random(seed).sample(paths, limit))


def distribution(values):
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * 0.95
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return {
        "mean": round(mean(ordered), 3),
        "p50": round(median(ordered), 3),
        "p95": round(ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower), 3),
    }


def profiles(baseline):
    crop = replace(baseline, adaptive_crop=True)
    ocr = replace(crop, row_order=True)
    result = {"baseline": baseline, "crop": crop, "ocr-rows": ocr}
    for process in ("gray", "clahe", "denoise", "sharpen", "adaptive-threshold"):
        result[f"prep-{process}"] = replace(crop, preprocess=process)
    result["prep-deskew"] = replace(crop, deskew=True)
    result["ocr-contrast"] = replace(ocr, contrast_retry=True)
    result["ocr-beam"] = replace(ocr, decoder="beamsearch")
    for image_size in (640, 960, 1280):
        for conf in (0.1, 0.15, 0.2, 0.25):
            name = f"det-{image_size}-{conf:.2f}"
            result[name] = replace(baseline, confidence=conf, image_size=image_size)
    return result


def image_inventory(paths, sampled, decode_image):
    sizes = []
    errors = 0
    for path in sampled:
        try:
            height, width = decode_image(path.read_bytes()).shape[:2]
            sizes.append((width, height))
        except (ValueError, OSError):
            errors += 1

    return {
        "images": len(paths), "by_extension": dict(Counter(path.suffix.lower() for path in paths)),
        "decoded_sample": len(sizes), "decode_errors": errors,
        "width": distribution([width for width, _ in sizes]),
        "height": distribution([height for _, height in sizes]),
        "landscape": sum(width > height for width, height in sizes),
        "portrait": sum(width < height for width, height in sizes),
        "square": sum(width == height for width, height in sizes),
        "above_webcam_width": sum(width > 1280 for width, _ in sizes),
    }


def validate_labels(bounds, records, name):
    height, width = bounds[:2]
    if any(box[2] > width or box[3] > height for box, _ in records):
        raise ValueError(f"Nhãn vượt ranh giới ảnh: {name}")


def run_profile(name, profile, samples, args, model, reader, labels, decode_image, analyze_frame):
    predictions, timings = {}, {}
    boxes_width, boxes_height = [], []
    unreadable_inputs = 0
    with_ocr = reader is not None

    # Warm up this image size and OCR configuration before measuring it.
    for path in samples:
        try:
            image = decode_image(path.read_bytes())
        except (ValueError, OSError):
            continue
        analyze_frame(image, model, reader, profile, device=args.device)
        break

    for path in samples:
        try:
            data = path.read_bytes()
            started = perf_counter()
            image = decode_image(data)
        except (ValueError, OSError):
            unreadable_inputs += 1
            continue

        decode_ms = (perf_counter() - started) * 1000
        name_in_set = path.relative_to(args.images).as_posix()
        validate_labels(image.shape, labels.get(name_in_set, ()), name_in_set)
        output, elapsed, _ = analyze_frame(image, model, reader, profile, device=args.device, diagnostics=True)
        predictions[name_in_set] = output["plates"]
        elapsed["decode_ms"] = decode_ms
        elapsed["total_ms"] += decode_ms
        for stage, duration in elapsed.items():
            timings.setdefault(stage, []).append(duration)

        for plate in output["plates"]:
            x1, y1, x2, y2 = plate["bounding_box"]
            boxes_width.append(x2 - x1)
            boxes_height.append(y2 - y1)

    counts = [len(plates) for plates in predictions.values()]
    total_ms = timings.get("total_ms", [])
    report = {
        "profile": name,
        "config": asdict(profile),
        "frames": len(counts),
        "skipped_inputs": unreadable_inputs,
        "frames_with_detections": sum(value > 0 for value in counts),
        "detections": sum(counts),
        "plate_box_width_px": distribution(boxes_width),
        "plate_box_height_px": distribution(boxes_height),
        "ocr_nonempty": (
            sum(bool(plate["plate_number"]) for plates in predictions.values() for plate in plates)
            if with_ocr else None
        ),
        "timings_ms": {stage: distribution(values) for stage, values in timings.items()},
        "sequential_frames_per_second": round(1000 / mean(total_ms), 3) if total_ms else None,
        "ground_truth": evaluate(predictions, labels, with_ocr=with_ocr),
    }
    latency = report["timings_ms"].get("total_ms", {}).get("p50")
    print(f"{name}: images={report['frames']} boxes={report['detections']} OCR={report['ocr_nonempty']} p50_ms={latency}", flush=True)
    return report, predictions


def export_csv(output, runs):
    fields = (
        "profile", "frames", "frames_with_detections", "detections", "ocr_nonempty",
        "yolo_p50_ms", "ocr_p50_ms", "total_p50_ms", "total_p95_ms",
        "precision", "recall", "map50", "map50_95", "true_positives", "false_positives", "missed",
        "exact_plate_accuracy", "character_error_rate",
    )
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for run in runs:
            gt = run["ground_truth"] or {}
            ocr = gt.get("ocr", {})
            row = {key: run.get(key, gt.get(key, ocr.get(key))) for key in fields}
            for stage, quantile in (("yolo", "p50"), ("ocr", "p50"), ("total", "p50"), ("total", "p95")):
                row[f"{stage}_{quantile}_ms"] = run["timings_ms"].get(f"{stage}_ms", {}).get(quantile)
            writer.writerow(row)


def export_debug(output_dir, args, model, reader, profile, decode_image, analyze_frame):
    import cv2
    import numpy as np

    path = args.debug_image
    if path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
        raise ValueError("Cần chỉ định ảnh JPG hoặc PNG hợp lệ.")
    clean = decode_image(path.read_bytes())
    result, timings, traces = analyze_frame(
        clean.copy(), model, reader, profile, device=args.device, diagnostics=True, debug=True,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "result.jpg").write_bytes(b64decode(result["result_image"].split(",", 1)[1]))

    def write_jpeg(name, image):
        success, encoded = cv2.imencode(".jpg", image)
        if not success:
            raise ValueError(f"Không thể tạo ảnh debug {name}.")
        (output_dir / name).write_bytes(encoded.tobytes())

    for index, trace in enumerate(traces, 1):
        crop = trace.pop("crop")
        prepared = trace.pop("prepared")
        write_jpeg(f"{index:02}-crop.jpg", crop)
        write_jpeg(f"{index:02}-prepared.jpg", prepared)
        overlay = cv2.cvtColor(prepared, cv2.COLOR_GRAY2BGR) if prepared.ndim == 2 else prepared.copy()
        for fragment in trace["fragments"]:
            polygon = np.asarray(fragment["box"], dtype=np.int32)
            cv2.polylines(overlay, [polygon], True, (0, 190, 255), 1)
        write_jpeg(f"{index:02}-ocr.jpg", overlay)
        x1, y1, x2, y2 = trace["bounding_box"]
        cv2.rectangle(clean, (x1, y1), (x2, y2), (0, 230, 0), 2)
    write_jpeg("yolo.jpg", clean)
    return {"profile": args.profile, "timings_ms": timings, "plates": traces}


def build_report(args, output, paths, samples):
    import cv2
    import torch

    from backend.app.services.plate_ocr import PaddleReader, load_easyocr
    from backend.app.services.plate_service import BASELINE, MODEL_PATH, analyze_frame, decode_image, load_detector
    from ultralytics import __version__ as yolo_version
    from ultralytics.cfg import DEFAULT_CFG
    from ultralytics.models.yolo.detect.predict import DetectionPredictor

    torch.set_num_threads(args.threads)
    cv2.setNumThreads(1)
    cuda = torch.cuda.is_available()
    if args.device != "cpu" and (not cuda or int(args.device.split(":")[1]) >= torch.cuda.device_count()):
        raise ValueError("Thiết bị CUDA đã chọn không có trong bản PyTorch hiện tại.")

    start = perf_counter()
    model = load_detector()
    load_ms = (perf_counter() - start) * 1000
    report = {
        "mode": args.mode,
        "runtime": {"python": platform.python_version(), "torch": str(torch.__version__),
                    "opencv": cv2.__version__, "ultralytics": yolo_version, "cuda": cuda,
                    "device": args.device, "torch_threads": args.threads},
        "model": {"task": model.task, "name": model.model.yaml.get("yaml_file") or model.ckpt.get("train_args", {}).get("model"),
                  "classes": model.names, "sha256": hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest(),
                  "params": sum(parameter.numel() for parameter in model.model.parameters()),
                  "load_ms": round(load_ms, 3), "default_iou": DEFAULT_CFG.iou if DEFAULT_CFG.iou is not None else DetectionPredictor.default_iou,
                  "default_max_det": DEFAULT_CFG.max_det},
        "sample": {"seed": args.seed, "limit": args.limit, **image_inventory(paths, samples, decode_image)},
    }
    if args.mode == "audit":
        return report

    labels = read_labels(json.loads(args.labels.read_text(encoding="utf-8-sig"))) if args.labels else {}
    available = {path.relative_to(args.images).as_posix() for path in paths}
    if any(name not in available for name in labels):
        raise ValueError("Ground truth có ảnh nằm ngoài thư mục dữ liệu hoặc đã mất.")
    if args.labels and args.mode != "debug":
        samples = choose_samples([path for path in paths if path.relative_to(args.images).as_posix() in labels], args.limit, args.seed)
        if not samples:
            raise ValueError("Ground truth chưa có ảnh đã được xác minh.")
        report["sample"].update(image_inventory(paths, samples, decode_image))

    paddle = PaddleReader(args.paddle_det, args.paddle_rec, args.device.replace("cuda", "gpu")) if args.paddle_det else None
    start = perf_counter()
    reader = load_easyocr(gpu=False if args.device == "cpu" else args.device)
    report["runtime"]["easyocr_load_ms"] = round((perf_counter() - start) * 1000, 3)
    configurations = profiles(BASELINE)
    if labels:
        for size in (640, 960, 1280):
            configurations[f"det-{size}-0.001"] = replace(BASELINE, confidence=0.001, image_size=size)
    if args.mode == "debug":
        if args.profile == "paddle" and paddle is not None:
            profile, engine = configurations["ocr-rows"], paddle
        elif args.profile in configurations:
            profile, engine = configurations[args.profile], reader
        else:
            raise ValueError("Cấu hình debug không hợp lệ hoặc chưa có model PaddleOCR.")
        report["debug"] = export_debug(output / "debug", args, model, engine, profile, decode_image, analyze_frame)
        return report

    if not samples:
        raise ValueError("Không tìm thấy ảnh JPG hoặc PNG để chạy benchmark.")

    names = list(configurations) if args.mode == "compare" else ["baseline"]
    if paddle is not None and args.mode == "compare":
        configurations["paddle"] = configurations["ocr-rows"]
        names.append("paddle")

    runs = []
    baseline_predictions = None
    for name in names:
        engine = None if name.startswith("det-") else paddle if name == "paddle" else reader
        run, predictions = run_profile(name, configurations[name], samples, args, model,
                                       engine, labels, decode_image, analyze_frame)
        if name == "baseline":
            baseline_predictions = predictions
        elif engine is not None:
            run["compared_to_baseline"] = compare_reads(predictions, baseline_predictions)
        runs.append(run)

    report["labeled_images_in_manifest"] = len(labels)
    report["runs"] = runs
    export_csv(output / "comparison.csv", runs)
    return report


def main():
    args = arguments()
    args.images = args.images.resolve()
    paths = sorted(path for path in args.images.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_TYPES)
    samples = choose_samples(paths, args.limit, args.seed)
    output = RESULTS / args.name
    output.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("YOLO_CONFIG_DIR", str(RESULTS / ".ultralytics"))

    if args.draft_labels:
        draft = {"images": [{"image": path.relative_to(args.images).as_posix(), "plates": None} for path in paths]}
        with (output / "labels-draft.json").open("x", encoding="utf-8") as stream:
            json.dump(draft, stream, ensure_ascii=False, indent=2)

    report = build_report(args, output, paths, samples)
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Report: {output.relative_to(ROOT)} / report.json", flush=True)


if __name__ == "__main__":
    main()
