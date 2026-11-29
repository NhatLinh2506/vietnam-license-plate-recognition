"""Check a frozen pilot and prepare a prioritized, unverified annotation queue."""

import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
from statistics import median

import cv2
import numpy as np

from ai.scripts.plate_dataset import (
    ROOT, configure_console, decode, duplicate_groups, safe_name, safe_relative, scan,
    validate_prepared, write_csv,
)
from ai.scripts.plate_review import HOME, REVIEW, write_review_page
from backend.app.services.plate_service import rectify_lines

REASONS = {
    "no_proposal": "Cần tìm và vẽ mọi biển số hoặc xác nhận ảnh âm tính",
    "dark": "Ảnh hoặc vùng khung gợi ý thiếu sáng",
    "small": "Khung gợi ý có chiều cao dưới 24 pixel",
    "tilt": "Vùng khung gợi ý có đường ngang nghiêng",
    "two_line": "Tỷ lệ khung gợi ý phù hợp để kiểm tra biển hai dòng",
    "one_line": "Tỷ lệ khung gợi ý phù hợp để kiểm tra biển một dòng",
    "multiple": "Nhiều khung gợi ý, cần kiểm tra từng biển",
}


def box_signals(image, boxes):
    h, w = image.shape[:2]
    features = []
    for cx, cy, bw, bh, *_ in boxes:
        box_w, box_h = bw * w, bh * h
        x1, x2 = max(0, round((cx - bw / 2) * w)), min(w, round((cx + bw / 2) * w))
        y1, y2 = max(0, round((cy - bh / 2) * h)), min(h, round((cy + bh / 2) * h))
        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            raise ValueError("Khung nhãn hoặc khung gợi ý bị rỗng.")
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        _, angle = rectify_lines(crop)
        features.append({
            "height_px": round(box_h, 1),
            "height_px_at_320": round(box_h * min(320 / h, 320 / w), 1),
            "height_px_at_640": round(box_h * min(640 / h, 640 / w), 1),
            "aspect_ratio": round(box_w / box_h, 2),
            "luma": round(float(np.median(gray)), 1),
            "tilt_degrees": round(angle, 1),
        })
    return features


def signals(features, luma):
    found = []
    if not features:
        found.append("no_proposal")
    if luma < 65 or any(box["luma"] < 65 for box in features):
        found.append("dark")
    if any(box["height_px"] < 24 for box in features):
        found.append("small")
    if any(abs(box["tilt_degrees"]) >= 3 for box in features):
        found.append("tilt")
    if any(box["aspect_ratio"] < 2.2 for box in features):
        found.append("two_line")
    if any(box["aspect_ratio"] >= 2.2 for box in features):
        found.append("one_line")
    if len(features) > 1:
        found.append("multiple")
    return found


def cross_matches(originals, frozen):
    matches = []
    for photo in originals:
        for reference in frozen:
            exact = photo.pixel_hash == reference.pixel_hash
            near = (
                abs((photo.width * reference.height) / (photo.height * reference.width) - 1) <= .05
                and (photo.phash ^ reference.phash).bit_count() <= 8
                and (photo.dhash ^ reference.dhash).bit_count() <= 8
            )
            if exact or near:
                matches.append({
                    "raw": photo.name, "frozen": reference.name,
                    "match": "identical_pixels" if exact else "similar_hash",
                })
    return matches


def shortlist(candidates, limit):
    pools = defaultdict(deque)
    for item in sorted(candidates, key=lambda item: (-len(item["reasons"]), item["luma"], item["name"])):
        for reason in item["reasons"]:
            pools[reason].append(item)

    selected, seen = [], set()
    while len(selected) < limit:
        previous = len(selected)
        for reason in REASONS:
            while pools[reason]:
                item = pools[reason].popleft()
                group = item["group_hint"] or item["name"]
                if group not in seen:
                    seen.add(group)
                    selected.append(item)
                    break
            if len(selected) == limit:
                break
        if previous == len(selected):
            break
    return selected


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=HOME)
    parser.add_argument("--batch", type=Path, default=REVIEW / "raw-cpu-v1" / "batch.json")
    parser.add_argument("--name", type=safe_name, default="raw-priority-v1")
    parser.add_argument("--limit", type=int, default=120)
    parser.add_argument("--observations", type=Path,
                        help="JSON ghi chú thủ công theo tên ảnh, gồm note và tùy chọn exclude.")
    args = parser.parse_args()
    output = REVIEW / args.name
    if args.limit < 1 or output.exists():
        parser.error("Cần giới hạn dương và tên mới để giữ nguyên các lượt review cũ.")

    cv2.setNumThreads(1)
    manifest = validate_prepared(args.dataset)
    frozen = scan(args.dataset / "images", args.dataset / "labels")
    groups, duplicates, near_pairs = duplicate_groups(frozen, {})
    for group in groups:
        if len({name.split("/")[0] for name in group}) > 1:
            raise ValueError(f"Ảnh trùng hoặc gần trùng qua các tập: {group}")

    batch = json.loads(args.batch.read_text(encoding="utf-8"))
    source = Path(batch["source"]).resolve()
    raw = scan(source, HOME.parent / "license_plate" / "annotations" / "labels")
    usable = {record.name: record for record in raw if not record.error}
    observations = json.loads(args.observations.read_text(encoding="utf-8-sig")) if args.observations else {}
    if not isinstance(observations, dict) or any(
        name not in usable or not isinstance(row, dict) or not isinstance(row.get("note"), str)
        or type(row.get("exclude", False)) is not bool
        for name, row in observations.items()
    ):
        raise ValueError("Ghi chú phải là JSON theo tên ảnh hợp lệ, có note dạng văn bản và exclude dạng boolean.")
    matches = cross_matches(usable.values(), frozen)
    linked = {item["raw"] for item in matches}
    coverage = {}
    for name in ("train", "val", "test"):
        entries = [record for record in frozen if record.name.split("/")[0] == name]
        features = [
            feature for record in entries
            for feature in box_signals(decode((args.dataset / "images" / record.name).read_bytes()), record.boxes)
        ]
        coverage[name] = {
            "images": len(entries),
            "labels": len(features),
            "capture_groups": dict(Counter(row["source_group"] for row in manifest["images"] if row["split"] == name)),
            "visually_reviewed_tags": dict(Counter(tag for row in manifest["images"] if row["split"] == name
                                                  for tag in row["tags"])),
            "box_signal_counts": dict(Counter(reason for box in features for reason in signals([box], 255))),
            "median_plate_height_px": median(box["height_px"] for box in features),
            "median_plate_height_px_at_320": median(box["height_px_at_320"] for box in features),
            "median_plate_height_px_at_640": median(box["height_px_at_640"] for box in features),
        }

    inventory, candidates = [], []
    seen_pixels = set()
    for item in batch["items"]:
        name = safe_relative(item["name"]).as_posix()
        record = usable.get(name)
        if not record or record.file_hash != item["sha256"]:
            raise ValueError(f"Ảnh trong batch đã thay đổi hoặc thiếu: {name}")
        seen_pixels.add(record.pixel_hash)
        image = decode((source / name).read_bytes())
        reasons = signals(box_signals(image, item["boxes"]), item["luma"])
        observation = observations.get(name, {})
        if observation.get("exclude"):
            reservation = "visually_excluded"
        elif name in linked:
            reservation = "frozen_match"
        elif item["cohort"] == "carlong":
            reservation = "gate_source"
        else:
            reservation = ""
        note = observation.get("note", "")
        inventory.append({
            "image": name, "cohort": item["cohort"], "group_hint": item["group_hint"],
            "proposal_count": len(item["boxes"]), "reasons": "|".join(reasons), "reservation": reservation, "note": note,
        })
        if not reservation:
            candidates.append({
                **item, "status": "unverified", "reasons": reasons,
                "review_hint": " · ".join(filter(None, (note, ". ".join(REASONS[reason] for reason in reasons)))),
            })
    if seen_pixels != {record.pixel_hash for record in usable.values()}:
        raise ValueError("Nguồn ảnh mới có thay đổi; cần tạo batch đề xuất cập nhật.")

    selected = shortlist(candidates, args.limit)
    if not selected:
        raise ValueError("Không có ảnh mới phù hợp để đưa vào lượt review.")
    report = {
        "dataset": str(args.dataset.resolve()), "frozen_coverage": coverage,
        "frozen_duplicates": duplicates, "frozen_near_pairs": near_pairs,
        "raw_source": str(source), "raw_images": len(raw), "raw_unique_pixels": len(seen_pixels),
        "raw_images_with_yolo_label": sum(record.boxes is not None for record in usable.values()),
        "raw_invalid_images_or_labels": len(raw) - len(usable),
        "raw_item_signal_counts": dict(Counter(reason for row in inventory for reason in row["reasons"].split("|") if reason)),
        "raw_frozen_matching_images": len(linked), "raw_frozen_pairs": len(matches),
        "manual_observations": len(observations),
        "reservations": dict(Counter(row["reservation"] for row in inventory if row["reservation"])),
        "review_eligible_images": len(candidates), "review_shortlist": len(selected),
        "review_signal_counts": dict(Counter(reason for item in selected for reason in item["reasons"])),
        "scope": "Geometry and pixel statistics are review hints. Raw proposals remain unverified.",
    }
    write_review_page(output, {**batch, "source": str(source), "name": args.name, "items": selected})
    write_csv(output / "inventory.csv",
              ("image", "cohort", "group_hint", "proposal_count", "reasons", "reservation", "note"), inventory)
    write_csv(output / "frozen-overlap.csv", ("raw", "frozen", "match"), matches)
    write_csv(output / "priority.csv", ("position", "image", "group_hint", "reason"),
              ({"position": index, "image": item["name"], "group_hint": item["group_hint"], "reason": item["review_hint"]}
               for index, item in enumerate(selected, 1)))
    (output / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(raw)} ảnh gốc, {len(seen_pixels)} ảnh pixel riêng; {len(selected)} ảnh ưu tiên duyệt.")
    print(output.relative_to(ROOT) / "index.html")


if __name__ == "__main__":
    main()
