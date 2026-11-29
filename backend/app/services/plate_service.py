"""License plate detection shared by the API and offline benchmark."""

from dataclasses import dataclass
from functools import lru_cache
from math import atan2, degrees
from pathlib import Path
from statistics import median
from threading import Lock
from time import perf_counter
import base64

import cv2
import numpy as np

from backend.app.services.plate_ocr import ALLOWLIST, load_easyocr
from backend.app.services.plate_text import (
    assess_plate,
    normalize_plate,
    order_by_rows,
    text_confidence,
)

ROOT = Path(__file__).resolve().parents[3]
MODEL_PATH = ROOT / "ai" / "models" / "license_plate.pt"
_INFERENCE_LOCK = Lock()


@dataclass(frozen=True)
class Profile:
    confidence: float = 0.25
    image_size: int = 640
    adaptive_crop: bool = False
    preprocess: str = "original"
    deskew: bool = False
    row_order: bool = False
    decoder: str = "greedy"
    contrast_retry: bool = False


BASELINE = Profile()


@lru_cache(maxsize=1)
def load_detector():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Không tìm thấy model YOLO: {MODEL_PATH}")

    from ultralytics import YOLO

    return YOLO(str(MODEL_PATH))


def decode_image(image_bytes):
    try:
        image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ValueError("File không phải ảnh hợp lệ") from exc

    if image is None:
        raise ValueError("File không phải ảnh hợp lệ")
    return image


def jpeg_url(image):
    success, buffer = cv2.imencode(".jpg", image)
    if not success:
        raise ValueError("Không thể tạo ảnh kết quả")
    return "data:image/jpeg;base64," + base64.b64encode(buffer).decode("ascii")


def rectify_lines(crop):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 65, 155)
    length = max(14, round(crop.shape[1] * 0.55))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 18, minLineLength=length, maxLineGap=8)
    if lines is None:
        return crop, 0.0

    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        angle = degrees(atan2(int(y2) - int(y1), int(x2) - int(x1)))
        angle = (angle + 90) % 180 - 90
        if abs(angle) <= 18:
            angles.append(angle)

    if len(angles) < 2:
        return crop, 0.0

    angle = median(angles)
    support = [value for value in angles if abs(angle - value) <= 2]
    if abs(angle) < 3 or len(support) < 2 or len(support) <= len(angles) / 2:
        return crop, 0.0

    height, width = crop.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
    # Expand the rotated canvas so the correction does not cut off outer characters.
    bound_width = int(np.ceil(height * abs(matrix[0, 1]) + width * abs(matrix[0, 0])))
    bound_height = int(np.ceil(height * abs(matrix[0, 0]) + width * abs(matrix[0, 1])))
    matrix[:, 2] += [(bound_width - width) / 2, (bound_height - height) / 2]
    return cv2.warpAffine(crop, matrix, (bound_width, bound_height), borderMode=cv2.BORDER_REPLICATE), angle


def prepare_crop(crop, profile):
    if not profile.adaptive_crop:
        return cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), 0.0

    height, width = crop.shape[:2]
    scale = min(4.0, max(1.0, 64 / height), 1024 / max(height, width))
    resized = cv2.resize(
        crop, (max(1, round(width * scale)), max(1, round(height * scale))),
        interpolation=cv2.INTER_CUBIC if scale >= 1 else cv2.INTER_AREA,
    )
    angle = 0.0
    if profile.deskew:
        resized, angle = rectify_lines(resized)
    if profile.preprocess == "original":
        return resized, angle

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    if profile.preprocess == "gray":
        return gray, angle
    if profile.preprocess == "clahe":
        return cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray), angle
    if profile.preprocess == "denoise":
        return cv2.bilateralFilter(gray, 5, 35, 35), angle
    if profile.preprocess == "sharpen":
        blurred = cv2.GaussianBlur(gray, (0, 0), 1)
        return cv2.addWeighted(gray, 1.35, blurred, -0.35, 0), angle
    if profile.preprocess == "adaptive-threshold":
        return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 19, 5), angle
    raise ValueError(f"Tiền xử lý chưa hỗ trợ: {profile.preprocess}")


def read_fragments(reader, prepared, profile):
    # EasyOCR and the local Paddle adapter expose different inference interfaces.
    if hasattr(reader, "readtext"):
        options = {"detail": 1, "allowlist": ALLOWLIST, "decoder": profile.decoder}
        if profile.contrast_retry:
            options.update(min_size=12, contrast_ths=0.2, adjust_contrast=0.65)
        fragments = reader.readtext(prepared, **options)
    else:
        fragments = reader.read(prepared)

    if profile.row_order:
        return order_by_rows(fragments)
    return sorted(fragments, key=lambda item: (item[0][0][1], item[0][0][0]))


def analyze_frame(image, model, reader, profile=BASELINE, *, device="cpu", diagnostics=False, debug=False):
    """Run inference without database writes and return the legacy payload and measurements."""
    started = perf_counter()
    results = model.predict(
        source=image, conf=profile.confidence, imgsz=profile.image_size,
        device=device, verbose=False,
    )
    elapsed = {"yolo_ms": (perf_counter() - started) * 1000, "crop_ms": 0.0, "ocr_ms": 0.0}
    height, width = image.shape[:2]
    plates = []
    traces = []
    # Preserve baseline crop behavior for comparison. The experimental crop uses clean pixels.
    annotated = image.copy() if profile.adaptive_crop and reader is not None else image

    for box in results[0].boxes:
        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(width, x2), min(height, y2)
        if x2 <= x1 or y2 <= y1:
            continue

        bbox = [x1, y1, x2, y2]
        confidence = float(box.conf[0])
        number = ""
        if reader is not None:
            stage = perf_counter() if diagnostics else 0
            margin_x = max(2, round((x2 - x1) * 0.05)) if profile.adaptive_crop else 0
            margin_y = max(2, round((y2 - y1) * 0.05)) if profile.adaptive_crop else 0
            crop = image[max(0, y1 - margin_y):min(height, y2 + margin_y),
                         max(0, x1 - margin_x):min(width, x2 + margin_x)]
            prepared, angle = prepare_crop(crop, profile)
            if diagnostics:
                elapsed["crop_ms"] += (perf_counter() - stage) * 1000
                stage = perf_counter()

            fragments = read_fragments(reader, prepared, profile)
            raw_text = "".join(item[1] for item in fragments)
            number = normalize_plate(raw_text)

            if diagnostics:
                elapsed["ocr_ms"] += (perf_counter() - stage) * 1000

            if debug:
                status, suggestion = assess_plate(raw_text)
                traces.append({
                    "crop": crop.copy(), "prepared": prepared,
                    "detector_confidence": confidence, "ocr_confidence": text_confidence(fragments),
                    "bounding_box": bbox, "raw_ocr": raw_text, "plate_number": number,
                    "ocr_status": status, "suggestion": suggestion, "deskew_degrees": angle,
                    "fragments": [
                        {"box": [[float(x), float(y)] for x, y in polygon], "text": text,
                         "score": None if score is None else float(score)}
                        for polygon, text, score in fragments
                    ],
                })

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(annotated, number or "Unknown", (x1, max(25, y1 - 10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        plate = {
            "plate_number": number,
            "confidence": round(confidence, 3),
            "bounding_box": bbox,
        }
        if diagnostics:
            plate["detector_score"] = confidence
        plates.append(plate)

    output = {"success": True, "total_plates": len(plates), "plates": plates}
    stage = perf_counter()
    if reader is not None:
        output["result_image"] = jpeg_url(annotated)
    elapsed["encode_ms"] = (perf_counter() - stage) * 1000
    elapsed["total_ms"] = (perf_counter() - started) * 1000
    return output, elapsed, traces


def recognize_plate(image_bytes):
    """Run the existing CPU baseline for API callers."""
    image = decode_image(image_bytes)
    # A shared predictor and OCR reader stay exclusive during initialization and inference.
    with _INFERENCE_LOCK:
        output, _, _ = analyze_frame(image, load_detector(), load_easyocr())
    return output
