"""Local OCR adapters for repeatable plate experiments."""

from functools import lru_cache
from pathlib import Path

ALLOWLIST = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-."


@lru_cache(maxsize=2)
def load_easyocr(gpu=False):
    import easyocr

    return easyocr.Reader(["en"], gpu=gpu, download_enabled=False)


class PaddleReader:
    """Adapt PaddleOCR 3.x output to the EasyOCR fragment shape."""

    def __init__(self, detection_dir, recognition_dir, device):
        paths = [Path(detection_dir), Path(recognition_dir)]
        if not all(path.is_dir() and any(path.iterdir()) for path in paths):
            raise ValueError("Cần hai thư mục model PaddleOCR đã tải về máy.")

        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise RuntimeError("Môi trường này chưa có PaddleOCR/PaddlePaddle 3.x.") from exc

        self.reader = PaddleOCR(
            text_detection_model_dir=str(paths[0]),
            text_recognition_model_dir=str(paths[1]),
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            device=device,
        )

    def read(self, image):
        if image.ndim == 2:
            import cv2

            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)

        return [
            ([(float(x), float(y)) for x, y in polygon], text, float(score))
            for result in self.reader.predict(image)
            for polygon, text, score in zip(
                result["rec_polys"], result["rec_texts"], result["rec_scores"], strict=True
            )
        ]
