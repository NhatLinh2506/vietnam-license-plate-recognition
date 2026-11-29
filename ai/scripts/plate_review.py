"""Propose plate boxes offline and prepare a dataset from human-reviewed labels."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from urllib.parse import quote

import cv2

from ai.scripts.plate_dataset import (
    OUTPUT_HOME, PRODUCTION_MODEL, ROOT, TAGS, configure_console, decode,
    duplicate_groups, prepare_split, read_review, safe_name, safe_relative, scan, sha256, write_yaml,
)
from ai.scripts.plate_runtime import load_local_detector, setup_local_runtime

HOME = ROOT / "ai" / "datasets" / "vietnam_plates"
PAGE = ROOT / "ai" / "tools" / "plate_review.html"
REVIEW = HOME / "review"


def scaffold():
    for split in ("train", "val", "test"):
        for kind in ("images", "labels"):
            (HOME / kind / split).mkdir(parents=True, exist_ok=True)
    if not (HOME / "data.yaml").exists():
        write_yaml(HOME / "data.yaml", HOME)


def normalize_box(bounds, width, height):
    x1, y1, x2, y2 = bounds
    x1, x2 = max(0, x1), min(width, x2)
    y1, y2 = max(0, y1), min(height, y2)
    if x1 >= x2 or y1 >= y2:
        return None
    return [(x1 + x2) / (2 * width), (y1 + y2) / (2 * height), (x2 - x1) / width, (y2 - y1) / height]


def proposals(source, labels, threshold, limit, manual):
    records = scan(source, labels)
    groups, duplicates, pairs = duplicate_groups(records, {})
    group_for = {name: i for i, group in enumerate(groups, 1) for name in group}
    duplicates_by_group = {name: len(group) for group in groups for name in group}
    old_review = HOME.parent / "license_plate" / "annotations" / "review.csv"
    prior = read_review(old_review)
    model = None
    if not manual:
        setup_local_runtime()
        import torch

        torch.set_num_threads(4)
        cv2.setNumThreads(1)
        model = load_local_detector(PRODUCTION_MODEL)

    seen = set()
    items = []
    for record in records:
        if record.error or record.pixel_hash in seen:
            continue
        if limit and len(items) >= limit:
            break
        seen.add(record.pixel_hash)
        path = source / record.name
        image = decode(path.read_bytes())
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blur = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
        boxes = []
        if model is not None:
            if record.boxes is not None:
                boxes = [[*box, None] for box in record.boxes]
            else:
                result = model.predict(image, imgsz=640, conf=threshold, iou=0.5, device="cpu", verbose=False)[0]
                for box in result.boxes:
                    candidate = normalize_box(box.xyxy[0].tolist(), record.width, record.height)
                    if candidate is not None:
                        boxes.append([*candidate, round(float(box.conf[0]), 4)])
        items.append({
            "name": record.name, "sha256": record.file_hash, "boxes": boxes,
            "status": "unverified", "group_hint": f"hash-{group_for[record.name]:04}" if duplicates_by_group[record.name] > 1 else "",
            "width": record.width, "height": record.height, "luma": record.light, "laplacian_variance": blur,
            "cohort": "carlong" if record.name.lower().startswith("carlong_") else "original" if record.name in prior else "other",
        })
        if len(items) % 200 == 0:
            print(f"{len(items)} ảnh đã xử lý", flush=True)

    if not items:
        raise ValueError("Không có ảnh hợp lệ để tạo batch.")
    return items, {
        "images": len(records), "existing_valid_labels": sum(item.boxes is not None and not item.error for item in records),
        "invalid_images_or_labels": sum(bool(item.error) for item in records), **duplicates,
        "linked_clusters": sum(len(group) > 1 for group in groups),
        "image_formats": dict(Counter(Path(item.name).suffix.lower() for item in records)),
        "dimensions": dict(Counter(f"{item.width}x{item.height}" for item in records if item.width).most_common()),
        "median_laplacian_variance": median(item["laplacian_variance"] for item in items),
        "low_luma_candidates": sum(item["luma"] < 65 for item in items),
        "batch_cohorts": dict(Counter(item["cohort"] for item in items)),
        "examples_without_proposals": sum(not item["boxes"] for item in items),
        "proposal_boxes": sum(len(item["boxes"]) for item in items),
        "verified_labels": 0,
        "near_candidates": pairs,
    }


def write_review_page(directory, batch):
    directory.mkdir(parents=True)
    (directory / "batch.json").write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
    source = Path(batch["source"])
    display = {
        "name": batch["name"], "manualOnly": batch["manual_only"],
        "items": [{**item, "url": quote(Path(os.path.relpath(source / item["name"], directory)).as_posix())}
                  for item in batch["items"]],
    }
    page = PAGE.read_text(encoding="utf-8").replace("__REVIEW_DATA__", json.dumps(display, ensure_ascii=False)
        .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"))
    (directory / "index.html").write_text(page, encoding="utf-8")


def export_batch(source, labels, threshold, limit, manual, name):
    directory = REVIEW / name
    if directory.exists():
        raise ValueError("Tên batch đã có. Dùng tên mới để giữ bản rà soát cũ.")
    items, report = proposals(source, labels, threshold, limit, manual)
    batch = {
        "source": str(source), "name": name, "manual_only": manual,
        "model_sha256": None if manual else sha256(PRODUCTION_MODEL.read_bytes()),
        "threshold": None if manual else threshold, "items": items,
    }
    write_review_page(directory, batch)
    report["batch_items"] = len(items)
    report["model_sha256"] = batch["model_sha256"]
    (directory / "audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Batch: {len(items)} ảnh · {report['proposal_boxes']} khung · {report['examples_without_proposals']} ảnh chưa có khung", flush=True)
    print(directory / "index.html")


def read_approval(document, batch):
    if document.get("batch") != batch["name"] or not isinstance(document.get("items"), list):
        raise ValueError("Tệp rà soát không khớp batch.")
    available = {item["name"]: item for item in batch["items"]}
    approved = {}
    for row in document["items"]:
        name = row["name"]
        safe_relative(name)
        original = available.get(name)
        if not original or name in approved or row.get("sha256") != original["sha256"]:
            raise ValueError(f"Ảnh rà soát bị trùng hoặc khác ảnh gốc: {name}")
        if (
            row.get("status") != "verified" or row.get("permission") is not True
            or row.get("origin") not in {"real", "synthetic"}
            or not isinstance(row.get("group"), str) or not row["group"].strip()
        ):
            raise ValueError(f"Thiếu xác nhận, nguồn hoặc nhóm phiên: {name}")
        if row.get("role") not in {"development", "test"}:
            raise ValueError(f"Vai trò ảnh không hợp lệ: {name}")
        if row["role"] == "test" and (
            row["origin"] != "real" or not batch["manual_only"] or row.get("independent") is not True
        ):
            raise ValueError("Tập test cần ảnh thật từ phiên độc lập, gán trong batch thủ công.")
        if not isinstance(row.get("boxes"), list):
            raise ValueError(f"Thiếu danh sách khung đã xác nhận: {name}")
        tokens = []
        for box in row["boxes"]:
            if not isinstance(box, list) or len(box) != 4 or any(type(v) not in (int, float) for v in box):
                raise ValueError(f"Sai dạng khung: {name}")
            tokens.append("0 " + " ".join(format(value, ".9g") for value in box))
        approved[name] = (row, "\n".join(tokens))
    return approved


def build(args):
    data = []
    for batch_name, approval in args.batch_export:
        batch_file = REVIEW / safe_relative(batch_name) / "batch.json"
        batch = json.loads(batch_file.read_text(encoding="utf-8"))
        approved = read_approval(json.loads(Path(approval).read_text(encoding="utf-8-sig")), batch)
        data.append((Path(batch["source"]).resolve(), approved))
    if not any(row["role"] == "test" for _, approved in data for row, _ in approved.values()):
        raise ValueError("Chưa có ảnh test thật độc lập đã xác nhận.")

    OUTPUT_HOME.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="review-merge-", dir=OUTPUT_HOME) as temporary:
        source, labels = Path(temporary) / "images", Path(temporary) / "labels"
        source.mkdir()
        labels.mkdir()
        review, test = {}, set()
        names = set()
        for original_source, approved in data:
            for name, (row, content) in approved.items():
                original_file = original_source / name
                if not original_file.resolve().is_relative_to(original_source):
                    raise ValueError("Tệp ảnh nằm ngoài nguồn đã rà soát.")
                payload = original_file.read_bytes()
                if sha256(payload) != row["sha256"] or row["sha256"] in names:
                    raise ValueError(f"Ảnh đã thay đổi hoặc xuất hiện ở hai batch: {name}")
                names.add(row["sha256"])
                stem = row["sha256"]
                image = stem + Path(name).suffix.lower()
                (source / image).write_bytes(payload)
                (labels / f"{stem}.txt").write_text(content, encoding="utf-8")
                review[image] = {
                    "decision": "include", "permission": "approved",
                    "label_review": "positive" if content else "negative",
                    "source_group": row["group"].strip(),
                    "origin": row["origin"],
                    **{tag: "yes" if tag in row.get("tags", []) else "" for tag in TAGS},
                }
                if row["role"] == "test":
                    test.add(image)
        records = scan(source, labels)
        groups, _, _ = duplicate_groups(records, review)
        prepare_split(
            records, review, groups, source, HOME / "prepared" / args.name, args.seed, fixed_test=test,
        )


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    propose = commands.add_parser("propose")
    propose.add_argument("--source", type=Path, default=ROOT / "data" / "raw")
    propose.add_argument("--labels", type=Path, default=HOME.parent / "license_plate" / "annotations" / "labels")
    propose.add_argument("--threshold", type=float, default=.75)
    propose.add_argument("--manual", action="store_true")
    propose.add_argument("--limit", type=int, default=0)
    propose.add_argument("--name", default="raw-cpu-v1")
    freeze = commands.add_parser("build")
    freeze.add_argument("--batch-export", nargs=2, action="append", metavar=("BATCH", "REVIEW_JSON"), required=True)
    freeze.add_argument("--name", default="v1")
    freeze.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    try:
        safe_name(args.name)
        scaffold()
        if args.mode == "propose":
            if not 0 < args.threshold <= 1 or args.limit < 0:
                raise ValueError("Ngưỡng cần từ 0 đến 1, limit cần không âm.")
            export_batch(args.source.resolve(), args.labels.resolve(), args.threshold, args.limit, args.manual, args.name)
        else:
            build(args)
    except (ValueError, OSError, argparse.ArgumentTypeError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
