"""Compare local YOLO checkpoints on the frozen test split or report raw-image latency."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import cv2

from ai.scripts.plate_benchmark import choose_samples, distribution
from ai.scripts.plate_dataset import (
    OUTPUT_HOME, PRODUCTION_MODEL, ROOT, TAGS, configure_console, decode, image_paths, read_label, safe_name,
    sha256, validate_prepared, write_csv,
)
from ai.scripts.plate_metrics import match_detections
from ai.scripts.plate_runtime import load_local_detector, pick_device, runtime_info

COLUMNS = ("model", "status", "map50", "map50_95", "precision", "recall",
           "false_positives", "false_negatives", "latency_mean_ms", "latency_p50_ms", "latency_p95_ms", "images_timed")


def measure_latency(model, images, device, image_size):
    import torch

    def synchronize():
        if device != "cpu":
            torch.cuda.synchronize(device)

    for _ in range(3):
        model.predict(images[0], imgsz=image_size, device=device, conf=0.25, iou=0.5, verbose=False)
    durations = []
    for image in images:
        synchronize()
        start = perf_counter()
        model.predict(image, imgsz=image_size, device=device, conf=0.25, iou=0.5, verbose=False)
        synchronize()
        durations.append((perf_counter() - start) * 1000)
    return distribution(durations)


def operating_point(model, dataset, manifest, split, device, image_size):
    tags = ("all", *TAGS)
    counts = {tag: {"images": 0, "true_positives": 0, "false_positives": 0, "false_negatives": 0} for tag in tags}
    for item in manifest["images"]:
        if item["split"] != split:
            continue
        name = item["image"]
        image = decode((dataset / "images" / split / name).read_bytes())
        height, width = image.shape[:2]
        label_file = (dataset / "labels" / split / name).with_suffix(".txt")
        truth = [
            ([(x-w/2)*width, (y-h/2)*height, (x+w/2)*width, (y+h/2)*height], None)
            for x, y, w, h in read_label(label_file)
        ]
        result = model.predict(image, imgsz=image_size, device=device, conf=.25, iou=.5, verbose=False)[0]
        ranked = [(name, {"bounding_box": box.xyxy[0].tolist()}) for box in result.boxes]
        matched = sum(1 for _, index, _ in match_detections(ranked, {name: truth}, .5) if index is not None)
        for tag in ("all", *(tag for tag in item.get("tags", []) if tag in TAGS)):
            counts[tag]["images"] += 1
            counts[tag]["true_positives"] += matched
            counts[tag]["false_positives"] += len(ranked) - matched
            counts[tag]["false_negatives"] += len(truth) - matched
    return {tag: row for tag, row in counts.items() if row["images"]}


def row_for(checkpoint, name, dataset, manifest, split, images, device, image_size, output):
    model = load_local_detector(checkpoint)
    if dataset is None:
        status = "Chỉ đo độ trễ trên ảnh chưa gán nhãn"
        metrics = {}
    else:
        status = "Đã đánh giá trên test" if split == "test" else "Chẩn đoán trên validation"
        result = model.val(
            data=str(dataset / "data.yaml"), split=split, imgsz=image_size,
            batch=1, conf=0.001, iou=0.7, device=device, workers=0, plots=False,
            save_json=False, verbose=False, project=str(output), name=name, exist_ok=False,
        )
        metrics = {
            "map50": float(result.box.map50),
            "map50_95": float(result.box.map),
            "precision": float(result.box.mp),
            "recall": float(result.box.mr),
        }
        counts = operating_point(model, dataset, manifest, split, device, image_size)
        metrics.update(false_positives=counts["all"]["false_positives"],
                       false_negatives=counts["all"]["false_negatives"], tagged_slices=counts)

    timing = measure_latency(model, images, device, image_size)
    return {
        "model": name, "status": status, **metrics,
        "latency_mean_ms": timing["mean"],
        "latency_p50_ms": timing["p50"], "latency_p95_ms": timing["p95"],
        "images_timed": len(images),
    }


def check_candidate(candidate, dataset):
    if candidate.resolve() == PRODUCTION_MODEL.resolve():
        raise ValueError("Checkpoint ứng viên cần là tệp riêng với model production.")
    if sha256(candidate.read_bytes()) == sha256(PRODUCTION_MODEL.read_bytes()):
        raise ValueError("Hai checkpoint có nội dung giống nhau.")
    provenance = candidate.parent.parent / "provenance.json"
    if provenance.is_file() and dataset is not None:
        record = json.loads(provenance.read_text(encoding="utf-8"))
        if record["dataset_manifest_sha256"] != sha256((dataset / "manifest.json").read_bytes()):
            raise ValueError("Tập test hiện tại khác manifest đã dùng khi huấn luyện ứng viên.")
        if record["best_sha256"] != sha256(candidate.read_bytes()):
            raise ValueError("Checksum ứng viên khác checkpoint đã ghi trong provenance.")
        return "verified"
    return "unknown"


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--dataset", type=Path, help="Bản chia đã xác minh, chỉ đánh giá tập test.")
    inputs.add_argument("--raw-latency", type=Path, help="Ảnh chưa gán nhãn, chỉ đo tốc độ.")
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--split", choices=("test", "val"), default="test",
                        help="val dành để chẩn đoán, test dùng cho so sánh độc lập.")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--limit", type=int, default=32, help="Giới hạn ảnh đo thời gian, 0 dùng tất cả.")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--name", type=safe_name, default="comparison")
    args = parser.parse_args()

    if args.limit < 0 or not 1 <= args.threads <= 32 or args.imgsz < 32 or args.imgsz % 32:
        parser.error("limit phải >= 0, threads từ 1–32 và imgsz phải là bội số dương của 32.")
    if args.raw_latency and args.split != "test":
        parser.error("--split chỉ áp dụng cùng --dataset.")
    try:
        dataset = args.dataset.resolve() if args.dataset else None
        manifest = validate_prepared(dataset) if dataset else None
        source = dataset / "images" / args.split if dataset else args.raw_latency
        sampled = choose_samples(image_paths(source), args.limit, args.seed)
        if not sampled:
            raise ValueError("Chưa có ảnh để đo.")
        images = [decode(path.read_bytes()) for path in sampled]
        hardware = runtime_info()
        import torch

        torch.set_num_threads(args.threads)
        cv2.setNumThreads(1)
        device = pick_device(args.device, hardware)
        provenance = check_candidate(args.candidate, dataset) if args.candidate else None
        output = OUTPUT_HOME / args.name
        output.mkdir(parents=True, exist_ok=True)

        rows = [row_for(PRODUCTION_MODEL, "baseline", dataset, manifest, args.split, images, device, args.imgsz, output)]
        rows.append(
            row_for(args.candidate, "fine-tune", dataset, manifest, args.split, images, device, args.imgsz, output)
            if args.candidate else {"model": "fine-tune", "status": "Chưa có checkpoint"}
        )
        write_csv(output / "comparison.csv", COLUMNS, ({key: row.get(key) for key in COLUMNS} for row in rows))
        report = {
            "scope": ("frozen_test" if args.split == "test" else "validation_diagnostic")
                     if dataset else "unlabeled_latency_only",
            "dataset_manifest_sha256": sha256((dataset / "manifest.json").read_bytes()) if dataset else None,
            "candidate_provenance": provenance,
            "device": device, "imgsz": args.imgsz, "threads": args.threads,
            "latency_files_sha256": [sha256(path.read_bytes()) for path in sampled],
            "seed": args.seed, "hardware": hardware, "models": rows,
            "operating_point": {"confidence": 0.25, "nms_iou": 0.5, "match_iou": 0.5} if dataset else None,
        }
        (output / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Bảng so sánh: {(output / 'comparison.csv').relative_to(ROOT)}")
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
