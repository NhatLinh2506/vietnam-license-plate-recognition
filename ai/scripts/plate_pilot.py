"""Stage and freeze a small, source-separated pilot from the audited Kaggle archive."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shutil

from ai.scripts.plate_dataset import (
    SPLITS, TAGS, configure_console, duplicate_groups, prepare_split, read_label,
    review_images, safe_name, scan, sha256, validate_prepared,
)
from ai.scripts.plate_kaggle import PACKAGE, SOURCE, family
from ai.scripts.plate_review import HOME, scaffold


def draft(package, output, specs, seed):
    images = package / "extracted" / "images"
    labels = package / "extracted" / "labels"
    if not (package / "audit.json").is_file() or output.exists():
        raise ValueError("Cần hoàn tất audit nguồn và chọn tên batch chưa dùng.")
    audit = json.loads((package / "audit.json").read_text(encoding="utf-8"))
    if audit["license"] != "MIT" or audit["source"] != SOURCE:
        raise ValueError("Nguồn dữ liệu khác với bản đã xác minh.")
    rng = random.Random(seed)
    plan, hashes = {}, set()
    used_families = set()
    for split, name, count in specs:
        if name in used_families or split not in SPLITS or name not in {"xemay", "xemayBigPlate", "CarLongPlate", "quandoi", "ngoaigiao"}:
            raise ValueError("Kế hoạch cần nhóm nguồn thật và mỗi nhóm chỉ nằm trong một tập.")
        used_families.add(name)
        count = int(count)
        if not 1 <= count <= 150:
            raise ValueError("Số ảnh mỗi nhóm trong pilot cần từ 1 đến 150.")
        pool = sorted(path for path in (images / split).glob("*.jpg") if family(path.name) == name)
        rng.shuffle(pool)
        accepted = 0
        for path in pool:
            label = (labels / split / path.name).with_suffix(".txt")
            boxes = read_label(label)
            payload, text = path.read_bytes(), label.read_bytes()
            digest = sha256(payload)
            if not boxes or digest in hashes:
                continue
            hashes.add(digest)
            relative = Path(split) / path.name
            to_image, to_label = output / "images" / relative, output / "labels" / relative.with_suffix(".txt")
            to_image.parent.mkdir(parents=True, exist_ok=True)
            to_label.parent.mkdir(parents=True, exist_ok=True)
            to_image.write_bytes(payload)
            to_label.write_bytes(text)
            plan[relative.as_posix()] = {"source_family": name, "split": split, "image_sha256": digest,
                                        "label_sha256": sha256(text)}
            accepted += 1
            if accepted == count:
                break
        if accepted != count:
            raise ValueError(f"Không đủ {count} ảnh sạch cho nhóm {name}/{split}.")
    records = scan(output / "images", output / "labels")
    metadata = {name: {"source_group": row["source_family"]} for name, row in plan.items()}
    groups, _, _ = duplicate_groups(records, metadata)
    if any(len({plan[name]["split"] for name in group}) > 1 for group in groups):
        raise ValueError("Bản nháp có ảnh gần trùng qua nhóm. Đổi mẫu hoặc giảm số ảnh.")
    (output / "draft.json").write_text(json.dumps({"origin": SOURCE, "seed": seed, "images": plan}, indent=2), encoding="utf-8")
    for split in SPLITS:
        selected = [item for item in records if plan[item.name]["split"] == split]
        if not selected:
            raise ValueError(f"Chưa có ảnh cho {split}.")
        for sequence, position in enumerate(range(0, len(selected), 12), 1):
            review_images(selected, output / "images", output / "visual" / split / f"{sequence:02}",
                          offset=position, limit=12)
    print(json.dumps(Counter(row["split"] for row in plan.values())), flush=True)


def freeze(output, name, exclusions):
    draft_data = json.loads((output / "draft.json").read_text(encoding="utf-8"))
    plan = draft_data["images"]
    source, labels = output / "images", output / "labels"
    records = scan(source, labels)
    if {item.name for item in records} != plan.keys():
        raise ValueError("Ảnh hiện tại đã thay đổi sau khi xuất bản rà soát.")
    if set(exclusions) - plan.keys() or any(not reason for reason in exclusions.values()):
        raise ValueError("Danh sách loại ảnh sau rà soát không hợp lệ.")
    metadata = {}
    for item in records:
        row = plan[item.name]
        if item.error or not item.boxes or item.file_hash != row["image_sha256"] or sha256(item.label_path.read_bytes()) != row["label_sha256"]:
            raise ValueError("Ảnh hoặc nhãn đã thay đổi sau bước rà soát trực quan.")
        source_family = row["source_family"]
        tags = ("car", "camera") if source_family == "CarLongPlate" else ("motorbike_two_line",) if source_family.startswith("xemay") else ()
        metadata[item.name] = {
            "source_group": f"kaggle-mia-v1-{source_family}", "origin": "real",
            "decision": "exclude" if item.name in exclusions else "include",
            "note": exclusions.get(item.name), "permission": "approved", "label_review": "positive",
            **{tag: "yes" if tag in tags else "" for tag in TAGS},
        }
    groups, _, _ = duplicate_groups(records, metadata)
    prepare_split(records, metadata, groups, source, HOME / "prepared" / name, draft_data["seed"],
                  assigned_plan={name: row["split"] for name, row in plan.items() if name not in exclusions})


def publish(name):
    prepared = HOME / "prepared" / name
    manifest = validate_prepared(prepared)
    scaffold()
    pairs = []
    for item in manifest["images"]:
        directory = Path(item["split"])
        image = directory / item["image"]
        for relative in (Path("images") / image, Path("labels") / image.with_suffix(".txt")):
            pairs.append((prepared / relative, HOME / relative))
    pairs.append((prepared / "manifest.json", HOME / "manifest.json"))

    targets = {target for _, target in pairs}
    for kind in ("images", "labels"):
        if any(path.is_file() and path not in targets for path in (HOME / kind).rglob("*")):
            raise ValueError("Thư mục dataset đích có tệp của một bản khác.")
    if any(target.exists() and target.read_bytes() != source.read_bytes() for source, target in pairs):
        raise ValueError("Dataset hiện tại khác snapshot. Bản sẵn có được giữ lại.")
    for source, target in pairs:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    validate_prepared(HOME)
    print(f"Dataset chuẩn hóa: {HOME / 'data.yaml'}")


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("draft", "freeze", "publish"))
    parser.add_argument("--name", type=safe_name, default="kaggle-pilot-v1")
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("--group", nargs=3, metavar=("SPLIT", "FAMILY", "COUNT"), action="append")
    parser.add_argument("--confirm-reviewed", action="store_true")
    parser.add_argument("--exclusions", type=Path, help="JSON ánh xạ ảnh đã xem cần loại sang lý do.")
    args = parser.parse_args()
    output = PACKAGE / "pilots" / args.name
    try:
        if args.mode == "draft":
            if not args.group:
                raise ValueError("Chỉ định nhóm nguồn và số ảnh cho từng split.")
            draft(PACKAGE, output, args.group, args.seed)
        elif args.mode == "freeze":
            if not args.confirm_reviewed:
                raise ValueError("Cần trực tiếp kiểm tra các ảnh overlay trước khi xác nhận bản chia.")
            exclusions = json.loads(args.exclusions.read_text(encoding="utf-8-sig")) if args.exclusions else {}
            freeze(output, args.name, exclusions)
        else:
            publish(args.name)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
