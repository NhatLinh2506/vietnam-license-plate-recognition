"""Audit and unpack the licensed Vietnamese plate dataset from Kaggle."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import random
import re
from zipfile import ZipFile

from ai.scripts.plate_dataset import configure_console, read_label, review_images, scan
from ai.scripts.plate_review import HOME

PACKAGE = HOME / "sources" / "kaggle-mia-v1"
SOURCE = "https://www.kaggle.com/datasets/miahuynh04/vietnamese-license-plate-detection"


def family(name):
    return re.split(r"\d", Path(name).stem, maxsplit=1)[0].rstrip("_.-")


def import_archive(package):
    metadata = json.loads((package / "metadata.json").read_text(encoding="utf-8-sig"))
    if metadata.get("licenseName") != "MIT" or metadata.get("currentVersionNumber") != 1:
        raise ValueError("Giấy phép hoặc phiên bản chưa khớp bản đã kiểm tra.")
    archive, target = package / "dataset.zip.part", package / "extracted"
    parsed = {}
    families, splits = Counter(), Counter()
    normalized = defaultdict(set)
    exact_images = defaultdict(set)
    invalid, boxes = [], 0
    with ZipFile(archive) as bundle:
        members = [item for item in bundle.infolist() if not item.is_dir()]
        if sum(item.file_size for item in members) > 600_000_000:
            raise ValueError("Dung lượng giải nén vượt kích thước đã kiểm tra.")
        for member in members:
            path = PurePosixPath(member.filename)
            if len(path.parts) != 4 or path.parts[0] != "License Plate Detection Dataset" or "\\" in member.filename or ":" in member.filename:
                raise ValueError(f"Đường dẫn ZIP không hợp lệ: {member.filename}")
            _, kind, split, name = path.parts
            expected = {"images": ".jpg", "labels": ".txt"}
            if kind not in expected or split not in {"train", "val", "test"} or Path(name).suffix.lower() != expected[kind]:
                raise ValueError(f"Tệp ZIP ngoài cấu trúc dự kiến: {member.filename}")
            key = (kind, split, Path(name).stem.casefold())
            if key in parsed or member.file_size > 12_000_000:
                raise ValueError("ZIP có đường dẫn trùng hoặc ảnh vượt kích thước cho phép.")
            parsed[key] = (member, target / kind / split / name)
        for (kind, split, stem), (member, path) in parsed.items():
            contents = bundle.read(member)
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_bytes(contents)
            elif path.read_bytes() != contents:
                raise ValueError("Tệp đã tách khác bản tải. Giữ nguyên và kiểm tra lại tên thư mục.")
            if kind == "labels":
                try:
                    boxes += len(read_label(path))
                except (ValueError, OSError) as exc:
                    invalid.append({"split": split, "stem": stem, "error": str(exc)})
            else:
                splits[split] += 1
                families[family(path.name)] += 1
                base = re.sub(r"^(boder|rotate|brightness|crop)(?=(quandoi|ngoaigiao))", "", stem)
                normalized[base].add(split)
                exact_images[hashlib.sha256(contents).hexdigest()].add(split)

    mismatched = [
        {"kind": kind, "split": split, "stem": stem} for kind, split, stem in parsed
        if (("images" if kind == "labels" else "labels"), split, stem) not in parsed
    ]
    with archive.open("rb") as stream:
        archive_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    report = {
        "source": SOURCE, "creator": metadata.get("creatorName"), "license": "MIT", "version": 1,
        "archive_sha256": archive_hash,
        "images_by_origin_split": dict(splits), "families": dict(families),
        "box_count_in_valid_labels": boxes, "invalid_labels": invalid, "missing_pairs": mismatched,
        "exact_bytes_groups_crossing_original_splits": sum(len(value) > 1 for value in exact_images.values()),
        "same_filename_after_stripping_augmentation_prefix_crossing_original_splits": sum(len(value) > 1 for value in normalized.values()),
    }
    (package / "audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key not in {"invalid_labels", "missing_pairs"}}, ensure_ascii=False, indent=2))
    print(f"Invalid labels: {len(invalid)} · missing pairs: {len(mismatched)}", flush=True)
    return target


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    directory = import_archive(args.package)
    families = ("CarLongPlate", "CarLongPlateGen", "xemay", "xemayBigPlate")
    records = scan(directory / "images", directory / "labels")
    studies = args.package / "visual-check"
    for group in families:
        candidates = [item for item in records if family(item.name) == group and not item.error and item.boxes]
        if candidates:
            review_images(candidates, directory / "images", studies / group, limit=12, seed=29)


if __name__ == "__main__":
    main()
