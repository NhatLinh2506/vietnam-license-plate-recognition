"""Audit, review and prepare a local Ultralytics plate dataset."""

import argparse
import csv
import hashlib
import json
import math
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import yaml

from ai.scripts.plate_benchmark import IMAGE_TYPES, ROOT

DATASET_HOME = ROOT / "ai" / "datasets" / "license_plate"
OUTPUT_HOME = ROOT / "data" / "results" / "plate_yolo"
PRODUCTION_MODEL = ROOT / "ai" / "models" / "license_plate.pt"
SPLITS = ("train", "val", "test")
RATIOS = (0.70, 0.15, 0.15)
TAGS = ("motorbike_two_line", "car", "low_light", "tilted", "small_plate", "camera")
REVIEW_FIELDS = ("image", "decision", "label_review", "permission", "source_group", *TAGS, "note")
FLAGS = {"yes", "no", "unknown", ""}


@dataclass
class ImageRecord:
    name: str
    width: int = 0
    height: int = 0
    light: float | None = None
    file_hash: str = ""
    pixel_hash: str = ""
    phash: int = 0
    dhash: int = 0
    label_path: Path | None = None
    boxes: tuple | None = None
    error: str = ""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def image_paths(source):
    if not source.is_dir():
        raise ValueError(f"Không tìm thấy thư mục ảnh: {source}")
    return sorted(path for path in source.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_TYPES)


def safe_relative(name):
    path = Path(name)
    if not name or path.is_absolute() or "\\" in name or ":" in name or ".." in path.parts or path.as_posix() != name:
        raise ValueError(f"Đường dẫn tương đối không hợp lệ: {name}")
    return path


def decode(data):
    try:
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ValueError("Ảnh không giải mã được") from exc
    if image is None or min(image.shape[:2]) < 10:
        raise ValueError("Ảnh không giải mã được hoặc cạnh nhỏ hơn 10 px")
    return image


def bits(values):
    return int.from_bytes(np.packbits(values).tobytes(), "big")


def fingerprints(gray):
    thumbnail = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
    frequencies = cv2.dct(thumbnail.astype(np.float32))[:8, :8].flatten()[1:]
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    return bits(frequencies > np.median(frequencies)), bits((small[:, 1:] > small[:, :-1]).flatten())


def read_label(path):
    boxes = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        values = line.split()
        if len(values) != 5 or values[0] != "0":
            raise ValueError(f"Dòng {line_no}: cần class 0 và bốn tọa độ xywh.")
        try:
            x, y, w, h = map(float, values[1:])
        except ValueError as exc:
            raise ValueError(f"Dòng {line_no}: tọa độ không phải số.") from exc
        if (
            not all(math.isfinite(v) and 0 <= v <= 1 for v in (x, y, w, h))
            or not (w > 0 and h > 0)
            or min(x - w / 2, y - h / 2) < -1e-6
            or max(x + w / 2, y + h / 2) > 1 + 1e-6
        ):
            raise ValueError(f"Dòng {line_no}: bounding box rỗng hoặc vượt biên ảnh.")
        box = (x, y, w, h)
        if box in boxes:
            raise ValueError(f"Dòng {line_no}: bounding box bị lặp.")
        boxes.append(box)
    return tuple(sorted(boxes))


def scan(source, labels):
    paths = image_paths(source)
    stems = Counter(path.relative_to(source).with_suffix(".txt").as_posix().casefold() for path in paths)
    records = []
    for path in paths:
        relative = path.relative_to(source)
        record = ImageRecord(relative.as_posix())
        records.append(record)
        label = relative.with_suffix(".txt")
        primary, adjacent = labels / label, source / label
        record.label_path = primary if primary.is_file() else adjacent if adjacent.is_file() else None
        try:
            data = path.read_bytes()
            record.file_hash = sha256(data)
            image = decode(data)
            record.height, record.width = image.shape[:2]
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            record.light = round(float(np.median(gray)), 1)
            record.pixel_hash = sha256(f"{image.shape}:".encode() + image.tobytes())
            record.phash, record.dhash = fingerprints(gray)
            if stems[label.as_posix().casefold()] > 1:
                raise ValueError("Nhiều ảnh dùng chung tên TXT, cần đổi tên để tách nhãn.")
            if record.label_path:
                record.boxes = read_label(record.label_path)
            if primary != adjacent and primary.is_file() and adjacent.is_file():
                if read_label(primary) != read_label(adjacent):
                    raise ValueError("Hai bản nhãn ở thư mục annotation và cạnh ảnh khác nhau.")
        except (ValueError, OSError) as exc:
            record.error = str(exc)
    return records


def duplicate_groups(records, review):
    """Join exact copies, similar frames and declared capture groups transitively."""
    parent = list(range(len(records)))

    def root(index):
        while index != parent[index]:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def join(left, right):
        parent[root(right)] = root(left)

    seen_files, seen_pixels, seen_capture = {}, {}, {}
    near_pairs = []
    for i, record in enumerate(records):
        for seen, digest in (
            (seen_files, record.file_hash),
            (seen_pixels, record.pixel_hash),
            (seen_capture, review.get(record.name, {}).get("source_group")),
        ):
            if not digest:
                continue
            if digest in seen:
                join(seen[digest], i)
            else:
                seen[digest] = i

        if not record.pixel_hash:
            continue
        aspect = record.width / record.height
        for j in range(i):
            other = records[j]
            if not other.pixel_hash or other.pixel_hash == record.pixel_hash:
                continue
            if abs(aspect / (other.width / other.height) - 1) > .05:
                continue
            if (record.phash ^ other.phash).bit_count() <= 8 and (record.dhash ^ other.dhash).bit_count() <= 8:
                near_pairs.append({"first": other.name, "second": record.name})
                join(j, i)

    groups = defaultdict(list)
    for index, record in enumerate(records):
        groups[root(index)].append(record.name)
    return list(groups.values()), {
        "extra_exact_files": sum(bool(record.file_hash) for record in records) - len(seen_files),
        "extra_pixel_identical": sum(bool(record.pixel_hash) for record in records) - len(seen_pixels),
        "near_pairs_excluding_pixel_copies": len(near_pairs),
    }, near_pairs


def read_review(path):
    if not path.is_file():
        return {}
    review = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not set(REVIEW_FIELDS).issubset(reader.fieldnames or []):
            raise ValueError(f"Thiếu cột trong {path.name}. Giữ nguyên tiêu đề của mẫu.")
        for item in reader:
            if any(item[field] is None for field in REVIEW_FIELDS) or None in item:
                raise ValueError("Có dòng CSV sai số cột.")
            row = {field: item[field].strip() for field in REVIEW_FIELDS}
            image = row["image"]
            safe_relative(image)
            if image in review:
                raise ValueError(f"Ảnh xuất hiện hai lần trong review.csv: {image}")
            review[image] = row
    return review


def readiness(record, row):
    if row.get("decision") == "exclude":
        return "excluded" if row.get("note") else "exclude_needs_note"
    if record.error:
        return "invalid_image_or_label"
    if record.boxes is None:
        return "missing_yolo_label"
    if row.get("decision") != "include":
        return "missing_decision"
    if row.get("permission") != "approved":
        return "permission_unverified"
    if row.get("label_review") != ("positive" if record.boxes else "negative"):
        return "label_needs_review"
    if not row.get("source_group"):
        return "source_group_missing"
    if any(row.get(tag) not in FLAGS for tag in TAGS):
        return "invalid_tag"
    return "ready"


def prepare_template(dataset_home):
    for split in SPLITS:
        for directory in ("images", "labels"):
            (dataset_home / "template" / directory / split).mkdir(parents=True, exist_ok=True)
    write_yaml(dataset_home / "template" / "data.yaml", dataset_home / "template")
    (dataset_home / "annotations" / "labels").mkdir(parents=True, exist_ok=True)


def write_yaml(file, root):
    values = {
        "path": root.resolve().as_posix(),
        **{split: f"images/{split}" for split in SPLITS},
        "names": {0: "license_plate"},
    }
    file.write_text(yaml.safe_dump(values, sort_keys=False), encoding="utf-8")


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)


def audit(records, review, groups, duplicates, near_pairs, dataset_home, output):
    prepare_template(dataset_home)
    review_file = dataset_home / "annotations" / "review.csv"
    if not review_file.exists():
        write_csv(review_file, REVIEW_FIELDS, ({"image": item.name} for item in records))

    statuses = Counter(readiness(item, review.get(item.name, {})) for item in records)
    summary = {
        "images": len(records),
        "formats": dict(Counter(Path(item.name).suffix.lower() for item in records)),
        "resolutions": dict(Counter(f"{item.width}x{item.height}" for item in records if item.width).most_common()),
        "readable_images": sum(bool(item.pixel_hash) for item in records),
        "width_median": float(np.median([item.width for item in records if item.width])) if any(item.width for item in records) else None,
        "height_median": float(np.median([item.height for item in records if item.height])) if any(item.height for item in records) else None,
        "labels_on_disk": sum(item.label_path is not None for item in records),
        "valid_labels": sum(item.boxes is not None and not item.error for item in records),
        "missing_or_invalid_labels": sum(item.boxes is None or bool(item.error) for item in records),
        "ready_for_split": statuses["ready"],
        "readiness": dict(statuses),
        **duplicates,
        "duplicate_or_capture_clusters": sum(len(group) > 1 for group in groups),
        "images_in_linked_clusters": sum(len(group) for group in groups if len(group) > 1),
        "dark_image_candidates_median_luma_below_65": sum(item.light is not None and item.light < 65 for item in records),
        "human_tags_on_valid_reviewed_labels": {
            tag: sum(item.boxes is not None and not item.error
                     and review.get(item.name, {}).get("label_review") == ("positive" if item.boxes else "negative")
                     and review.get(item.name, {}).get(tag) == "yes" for item in records)
            for tag in TAGS
        },
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(output / "images.csv", ("image", "width", "height", "median_luma", "readiness", "error"), (
        {"image": item.name, "width": item.width, "height": item.height, "median_luma": item.light,
         "readiness": readiness(item, review.get(item.name, {})), "error": item.error}
        for item in records
    ))
    write_csv(output / "groups.csv", ("cluster", "image"), (
        {"cluster": index, "image": name}
        for index, group in enumerate(groups, 1) if len(group) > 1
        for name in group
    ))
    representatives = {}
    copies = []
    for item in records:
        if item.pixel_hash:
            representative = representatives.setdefault(item.pixel_hash, item.name)
            if representative != item.name:
                copies.append({"copy": item.name, "representative": representative})
    write_csv(output / "exact-copies.csv", ("copy", "representative"), copies)
    write_csv(output / "near-candidates.csv", ("first", "second"), near_pairs)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def write_jpeg(path, image):
    success, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not success:
        raise ValueError("Không thể mã hóa ảnh rà soát.")
    path.write_bytes(buffer.tobytes())


def annotate(image, boxes):
    height, width = image.shape[:2]
    for x, y, w, h in boxes or ():
        left, top = round((x - w / 2) * width), round((y - h / 2) * height)
        right, bottom = min(width - 1, round((x + w / 2) * width)), min(height - 1, round((y + h / 2) * height))
        cv2.rectangle(image, (max(0, left), max(0, top)), (right, bottom), (103, 220, 26), 2)
        cv2.putText(image, "0: license_plate", (max(0, left), max(14, top - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, .46, (103, 220, 26), 1, cv2.LINE_AA)
    return image


def review_images(records, source, output, *, limit=24, offset=0, seed=None, specific=None):
    valid = [item for item in records if item.pixel_hash]
    if specific:
        valid = [item for item in valid if item.name == specific]
    if seed is not None:
        sampled = sorted(random.Random(seed).sample(valid, min(limit, len(valid))), key=lambda item: item.name)
    else:
        sampled = valid[offset:offset + limit]
    if not sampled:
        raise ValueError("Không tìm thấy ảnh hợp lệ để hiển thị.")
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    tile_w, tile_h, columns, page_size = 272, 230, 4, 12
    for offset_index in range(0, len(sampled), page_size):
        page_items = sampled[offset_index:offset_index + page_size]
        sheet = np.full((tile_h * math.ceil(len(page_items) / columns), tile_w * columns, 3), (37, 31, 20), np.uint8)
        for index, item in enumerate(page_items):
            image = annotate(decode((source / item.name).read_bytes()), item.boxes)
            if specific:
                write_jpeg(output / "image-with-labels.jpg", image)
            thumbnail_scale = min((tile_w - 18) / item.width, (tile_h - 45) / item.height)
            thumbnail = cv2.resize(
                image, (max(1, int(item.width * thumbnail_scale)), max(1, int(item.height * thumbnail_scale))),
                interpolation=cv2.INTER_AREA if thumbnail_scale <= 1 else cv2.INTER_LINEAR,
            )
            y, x = divmod(index, columns)
            px = x * tile_w + (tile_w - thumbnail.shape[1]) // 2
            py = y * tile_h + 9
            sheet[py:py + thumbnail.shape[0], px:px + thumbnail.shape[1]] = thumbnail
            status = "INVALID" if item.error else "NO LABEL" if item.boxes is None else f"{len(item.boxes)} BOX(ES)"
            number = offset_index + index + 1
            cv2.putText(sheet, f"{number:03}   {item.width}x{item.height}   {status}",
                        (x * tile_w + 8, (y + 1) * tile_h - 12), cv2.FONT_HERSHEY_SIMPLEX,
                        .46, (231, 237, 242), 1, cv2.LINE_AA)
            rows.append({"tile": number, "image": item.name, "status": status, "error": item.error})
        write_jpeg(output / f"review-{offset_index // page_size + 1:02}.jpg", sheet)
    write_csv(output / "review-map.csv", ("tile", "image", "status", "error"), rows)
    print(f"Đã tạo ảnh rà soát cho {len(sampled)} ảnh.")


def split_groups(groups, records, seed, splits=SPLITS, ratios=RATIOS):
    """Allocate indivisible groups, reserving a positive group for each split."""
    groups = [tuple(name for name in group if name in records) for group in groups]
    groups = [group for group in groups if group]
    positives = [group for group in groups if any(records[name].boxes for name in group)]
    negatives = [group for group in groups if not any(records[name].boxes for name in group)]
    if len(positives) < len(splits):
        raise ValueError(f"Cần ít nhất {len(splits)} nhóm độc lập có biển số để các tập đều có mẫu dương.")
    rng = random.Random(seed)
    rng.shuffle(positives)
    rng.shuffle(negatives)
    positives.sort(key=len, reverse=True)
    negatives.sort(key=len, reverse=True)

    targets = {split: len(records) * ratio for split, ratio in zip(splits, ratios, strict=True)}
    sizes = dict.fromkeys(splits, 0)
    missing = set(splits)
    assigned = {}
    for index, group in enumerate(positives + negatives):
        positive = index < len(positives)
        candidates = [split for split in splits if split in missing] if positive and len(positives) - index == len(missing) else splits
        split = min(candidates, key=lambda key: (sizes[key] + len(group) - targets[key]) ** 2 - (sizes[key] - targets[key]) ** 2)
        sizes[split] += len(group)
        if positive:
            missing.discard(split)
        for name in group:
            assigned[name] = split
    return assigned


def prepare_split(records, review, groups, source, target, seed, *, fixed_test=None, assigned_plan=None):
    if target.exists():
        raise ValueError("Tên bản chia tập đã tồn tại. Dùng tên mới để giữ tập test trước.")
    current = {item.name: item for item in records}
    if set(review) - current.keys():
        raise ValueError("review.csv có ảnh ngoài thư mục hiện tại.")
    blocked = Counter(readiness(item, review.get(item.name, {})) for item in records)
    blockers = {key: value for key, value in blocked.items() if key not in {"ready", "excluded"} and value}
    if blockers:
        raise ValueError(f"Dữ liệu chưa sẵn sàng để chia tập: {blockers}")

    eligible, pixel_owners = {}, {}
    for item in records:
        if readiness(item, review.get(item.name, {})) != "ready":
            continue
        existing = pixel_owners.get(item.pixel_hash)
        if existing is not None:
            if existing.boxes != item.boxes:
                raise ValueError(f"Ảnh giống pixel có nhãn khác nhau: {existing.name} và {item.name}")
            continue
        pixel_owners[item.pixel_hash] = item
        eligible[item.name] = item
    if assigned_plan is not None:
        if set(assigned_plan) != set(eligible):
            raise ValueError("Kế hoạch chia tập phải khớp với tập ảnh đã xác minh sau khi loại bản sao.")
        if any(len({assigned_plan[name] for name in group if name in assigned_plan}) > 1 for group in groups):
            raise ValueError("Kế hoạch chia tập đưa ảnh trùng, gần trùng hoặc cùng phiên vào nhiều tập.")
        if any(value not in SPLITS for value in assigned_plan.values()) or any(
            not any(eligible[name].boxes for name, value in assigned_plan.items() if value == split) for split in SPLITS
        ):
            raise ValueError("Train, val và test đều cần nhãn dương trong kế hoạch chia tập.")
        assigned = assigned_plan
    elif fixed_test is None:
        assigned = split_groups(groups, eligible, seed)
    else:
        if any(fixed_test.intersection(group) and not fixed_test.issuperset(group) for group in groups):
            raise ValueError("Tập test có nhóm phiên, ảnh trùng hoặc gần trùng với ảnh train/validation.")
        held_out = {name: item for name, item in eligible.items() if name in fixed_test}
        if not any(item.boxes for item in held_out.values()):
            raise ValueError("Tập test độc lập phải có ít nhất một ảnh dương đã xác nhận.")
        development = {name: item for name, item in eligible.items() if name not in fixed_test}
        assigned = split_groups(groups, development, seed, ("train", "val"), (.82, .18))
        assigned.update(dict.fromkeys(held_out, "test"))
    group_by_name = {name: index for index, group in enumerate(groups, 1) for name in group}
    target.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="prepare-", dir=target.parent) as temporary:
        staged = Path(temporary) / "dataset"
        for split in SPLITS:
            (staged / "images" / split).mkdir(parents=True)
            (staged / "labels" / split).mkdir(parents=True)

        manifest = []
        for name, split in assigned.items():
            item = eligible[name]
            relative = Path(name)
            image = staged / "images" / split / relative
            label = staged / "labels" / split / relative.with_suffix(".txt")
            image.parent.mkdir(parents=True, exist_ok=True)
            label.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, image)
            shutil.copyfile(item.label_path, label)
            image_hash = sha256(image.read_bytes())
            if image_hash != item.file_hash or read_label(label) != item.boxes:
                raise ValueError(f"Ảnh hoặc nhãn đã thay đổi trong khi chia tập: {name}")
            manifest.append({
                "image": name, "split": split, "cluster": group_by_name[name],
                "source_group": review[name]["source_group"], "image_sha256": image_hash,
                "label_sha256": sha256(label.read_bytes()), "boxes": len(item.boxes),
                "origin": review[name].get("origin"),
                "tags": [tag for tag in TAGS if review[name].get(tag) == "yes"],
            })

        summary = {
            split: {
                "images": sum(value == split for value in assigned.values()),
                "positive_images": sum(value == split and bool(eligible[name].boxes) for name, value in assigned.items()),
                "tags": {tag: sum(value == split and review[name][tag] == "yes"
                                  for name, value in assigned.items()) for tag in TAGS},
            }
            for split in SPLITS
        }
        write_yaml(staged / "data.yaml", target)
        (staged / "manifest.json").write_text(json.dumps({
            "schema": 1, "seed": seed, "images": manifest,
            "fixed_independent_test": fixed_test is not None or assigned_plan is not None,
            "duplicates_removed": blocked["ready"] - len(eligible),
            "summary": summary,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        staged.rename(target)
    print(json.dumps({split: sum(row["split"] == split for row in manifest) for split in SPLITS}, indent=2))


def validate_prepared(root):
    """Require a verified, unchanged dataset before a trainer or validator uses it."""
    manifest_file = root / "manifest.json"
    if not manifest_file.is_file():
        raise ValueError("Chưa có dataset đã xác nhận. Cần hoàn tất review.csv và chạy split.")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("images"), list):
        raise ValueError("Manifest dataset không hợp lệ.")

    data = root / "data.yaml"
    expected = {"path": root.resolve().as_posix(), **{split: f"images/{split}" for split in SPLITS},
                "names": {0: "license_plate"}}
    if yaml.safe_load(data.read_text(encoding="utf-8")) != expected:
        raise ValueError("data.yaml không còn khớp với bản chia tập đã xác nhận.")

    registered_images, registered_labels, hashes = set(), set(), set()
    clusters, source_groups = {}, {}
    positive = Counter()
    for row in manifest["images"]:
        name, split = safe_relative(row["image"]), row["split"]
        if split not in SPLITS or not row.get("source_group") or not row.get("cluster"):
            raise ValueError("Manifest chứa bản ghi sai nhóm hoặc sai tập.")
        image = root / "images" / split / name
        label = root / "labels" / split / name.with_suffix(".txt")
        if (
            image in registered_images or label in registered_labels
            or not image.is_file() or not image.resolve().is_relative_to(root.resolve())
            or not label.is_file() or not label.resolve().is_relative_to(root.resolve())
            or name.suffix.lower() not in IMAGE_TYPES
            or clusters.setdefault(row["cluster"], split) != split
            or source_groups.setdefault(row["source_group"], split) != split
        ):
            raise ValueError(f"Ảnh, nhãn hoặc nhóm bị thiếu/trùng giữa các tập: {name}")
        image_hash = sha256(image.read_bytes())
        if image_hash in hashes or image_hash != row["image_sha256"] or sha256(label.read_bytes()) != row["label_sha256"]:
            raise ValueError(f"Ảnh trùng hoặc ảnh/nhãn đã thay đổi: {name}")
        boxes = read_label(label)
        if len(boxes) != row["boxes"]:
            raise ValueError(f"Số khung nhãn đã thay đổi: {name}")
        if boxes:
            positive[split] += 1
        registered_images.add(image)
        registered_labels.add(label)
        hashes.add(image_hash)

    if (registered_images != set(image_paths(root / "images"))
        or registered_labels != set((root / "labels").rglob("*.txt"))
        or any(not positive[split] for split in SPLITS)):
        raise ValueError("Dataset có tệp ngoài manifest hoặc có tập chưa chứa biển số.")
    return manifest


def safe_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,44}", value):
        raise argparse.ArgumentTypeError("Tên cần bắt đầu bằng chữ hoặc số, dùng tối đa 45 ký tự.")
    return value


def configure_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "review", "split"))
    parser.add_argument("--source", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--labels", type=Path, default=DATASET_HOME / "annotations" / "labels")
    parser.add_argument("--review", type=Path, default=DATASET_HOME / "annotations" / "review.csv")
    parser.add_argument("--name", type=safe_name, default="local")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--limit", type=int, default=24)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--sample", action="store_true", help="Chọn mẫu ngẫu nhiên khi review.")
    parser.add_argument("--image", help="Tên ảnh tương đối để review riêng.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 96 or args.offset < 0:
        parser.error("--limit cần từ 1 đến 96, --offset cần >= 0.")
    try:
        source = args.source.resolve()
        records = scan(source, args.labels.resolve())
        output = OUTPUT_HOME / args.name
        if args.mode == "review":
            review_images(records, source, output, limit=args.limit, offset=args.offset,
                          seed=args.seed if args.sample else None, specific=args.image)
            return
        review = read_review(args.review)
        groups, duplicates, near_pairs = duplicate_groups(records, review)
        if args.mode == "audit":
            audit(records, review, groups, duplicates, near_pairs, DATASET_HOME, output)
        else:
            prepare_split(records, review, groups, source, DATASET_HOME / "prepared" / args.name, args.seed)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
