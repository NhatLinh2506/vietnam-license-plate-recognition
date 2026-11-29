"""Preview or explicitly start fine-tuning from the local production checkpoint."""

import argparse
import json
from pathlib import Path

from ai.scripts.plate_dataset import (
    DATASET_HOME, OUTPUT_HOME, PRODUCTION_MODEL, ROOT, configure_console, safe_name, sha256, validate_prepared,
)
from ai.scripts.plate_runtime import load_local_detector, pick_device, runtime_info

CONFIG = ROOT / "ai" / "config" / "plate_finetune.json"


def main():
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET_HOME / "prepared" / "v1")
    parser.add_argument("--name", type=safe_name, default="v1")
    parser.add_argument("--device", default="auto", help="auto, cpu hoặc chỉ số GPU, ví dụ 0")
    parser.add_argument("--device-info", action="store_true")
    parser.add_argument("--imgsz", type=int, help="Bội số dương của 32 để thử kích thước ảnh khác.")
    parser.add_argument("--cpu-threads", type=int, default=4, help="Giới hạn số luồng PyTorch khi huấn luyện bằng CPU.")
    parser.add_argument("--train", action="store_true", help="Bắt đầu huấn luyện sau khi dataset vượt kiểm tra.")
    args = parser.parse_args()

    try:
        hardware = runtime_info()
        if args.device_info:
            print(json.dumps(hardware, ensure_ascii=False, indent=2))
            return

        device = pick_device(args.device, hardware)
        if not 1 <= args.cpu_threads <= 8:
            raise ValueError("Số luồng cho cấu hình CPU nhẹ cần từ 1 đến 8.")
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        options = {**config["shared"], **config["cpu_smoke" if device == "cpu" else "gpu_4gb"]}
        if device != "cpu":
            vram = hardware["torch_cuda_devices"][device]["vram_mib"]
            options["batch"] = 1 if vram < 4096 else 2 if vram < 6144 else 4 if vram < 10240 else 8
        if args.imgsz is not None:
            if args.imgsz < 32 or args.imgsz % 32:
                raise ValueError("imgsz phải là bội số dương của 32.")
            options["imgsz"] = args.imgsz
        dataset = args.dataset.resolve()
        prepared = validate_prepared(dataset)
        source_hash = sha256(PRODUCTION_MODEL.read_bytes())
        output = OUTPUT_HOME / "training" / args.name
        metadata = {
            "checkpoint": PRODUCTION_MODEL.relative_to(ROOT).as_posix(),
            "checkpoint_sha256": source_hash,
            "dataset_manifest_sha256": sha256((dataset / "manifest.json").read_bytes()),
            "dataset_images": len(prepared["images"]),
            "device": device,
            "settings": options,
            "hardware": hardware,
            "cpu_threads": args.cpu_threads if device == "cpu" else None,
        }
        print(json.dumps(metadata, ensure_ascii=False, indent=2), flush=True)
        if not args.train:
            print("Đã kiểm tra cấu hình. Huấn luyện chỉ bắt đầu khi có --train.")
            return
        if device == "cpu" and args.device != "cpu":
            raise ValueError("PyTorch chưa dùng được CUDA. Chỉ chạy smoke test CPU nếu chọn rõ --device cpu.")
        if output.exists():
            raise ValueError("Tên lượt huấn luyện đã tồn tại. Chọn tên khác để bảo toàn checkpoint cũ.")

        if device == "cpu":
            import torch
            torch.set_num_threads(args.cpu_threads)

        model = load_local_detector(PRODUCTION_MODEL)
        model.train(data=str(dataset / "data.yaml"), project=str(output.parent), name=output.name,
                    device=device, exist_ok=False, **options)
        best = Path(model.trainer.best)
        if not best.is_file():
            raise ValueError("Trainer chưa tạo weights/best.pt.")
        metadata["best_sha256"] = sha256(best.read_bytes())
        (best.parent.parent / "provenance.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        if sha256(PRODUCTION_MODEL.read_bytes()) != source_hash:
            raise RuntimeError("Checksum checkpoint production đã thay đổi trong khi huấn luyện.")
        print(f"Checkpoint ứng viên: {best}")
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
