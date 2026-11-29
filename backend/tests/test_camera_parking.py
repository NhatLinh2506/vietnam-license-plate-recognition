from contextlib import ExitStack
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
from fastapi.testclient import TestClient
import numpy as np
from sqlalchemy import create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

with patch.dict(os.environ, {
    "DB_USER": "camera_test",
    "DB_PASSWORD": secrets.token_hex(16),
    "DB_NAME": "camera_test",
    "JWT_SECRET_KEY": secrets.token_hex(32),
}):
    from backend.app import main
    from backend.app.api import camera
    from backend.app.core.security import create_access_token
    from backend.app.database.connection import Base, get_db
    from backend.app.models.tables import RecognitionHistory, User, Vehicle


PLATE = "51A12345"


class CameraParkingTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.upload_root = root / "data" / "uploads"
        self.engine = create_engine(
            f"sqlite:///{(root / 'parking-test.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )
        event.listen(self.engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as db:
            db.add_all([
                User(id=1, username="camera_operator", password_hash="unused", role="staff"),
                User(id=2, username="other_operator", password_hash="unused", role="staff"),
                Vehicle(id=1, plate_number=PLATE, vehicle_type="car"),
            ])
            db.commit()

        def test_db():
            with Session(self.engine) as db:
                yield db

        stack.enter_context(patch.dict(main.app.dependency_overrides, {get_db: test_db}))
        stack.enter_context(patch.object(main, "ROOT", root))
        stack.enter_context(patch.object(main, "UPLOAD_DIR", self.upload_root))
        stack.enter_context(patch.object(camera, "ROOT", root))
        stack.enter_context(patch.object(camera, "recognize_plate", return_value={
            "total_plates": 1,
            "plates": [{"plate_number": PLATE, "confidence": 0.91, "bounding_box": [10, 10, 40, 24]}],
        }))
        _, encoded = cv2.imencode(".jpg", np.full((75, 150, 3), 180, dtype=np.uint8))
        self.frame = encoded.tobytes()
        self.client = stack.enter_context(TestClient(main.app, headers={
            "Authorization": f"Bearer {create_access_token(1)}",
        }))

    def preview(self):
        response = self.client.post("/api/camera/preview", files={"file": ("frame.jpg", self.frame, "image/jpeg")})
        self.assertEqual(response.status_code, 200)
        return response.json()["plates"][0]["confirmation_token"]

    def confirm(self, token, direction, *, frame=None, **options):
        return self.client.post("/api/camera/confirm", data={"confirmation_token": token, "direction": direction},
                                files={"file": ("frame.jpg", self.frame if frame is None else frame, "image/jpeg")},
                                **options)

    def log_recognition(self, token):
        return self.client.post("/api/camera/log", data={"confirmation_token": token},
                                files={"file": ("frame.jpg", self.frame, "image/jpeg")})

    def test_camera_log_then_confirmation_updates_the_same_history_record(self):
        token = self.preview()
        logged = self.log_recognition(token)
        self.assertEqual(logged.status_code, 201)
        self.assertEqual(self.log_recognition(token).json(), logged.json())
        self.assertEqual(self.client.get("/api/parking/summary").json()["vehicles_inside"], 0)
        history = self.client.get("/api/history").json()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["direction"], "UNKNOWN")
        self.assertEqual(self.client.get(history[0]["image_url"]).content, self.frame)

        confirmed = self.confirm(token, "IN")
        self.assertEqual(confirmed.status_code, 201)
        self.assertEqual(confirmed.json()["history_id"], logged.json()["history_id"])
        history = self.client.get("/api/history").json()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["direction"], "IN")
        self.assertEqual(len(list(self.upload_root.glob("*.jpg"))), 1)

    def test_rejected_parking_does_not_remove_an_already_logged_recognition(self):
        token = self.preview()
        logged = self.log_recognition(token)
        self.assertEqual(self.confirm(token, "OUT").status_code, 404)
        history = self.client.get("/api/history").json()
        self.assertEqual([(row["id"], row["direction"]) for row in history],
                         [(logged.json()["history_id"], "UNKNOWN")])
        self.assertEqual(self.client.get(history[0]["image_url"]).content, self.frame)
        self.assertEqual(self.client.get("/api/parking/sessions").json(), [])

    def test_camera_confirm_updates_parking_history_and_image(self):
        entry_token = self.preview()
        self.assertEqual(self.client.get("/api/history").json(), [])
        self.assertEqual(self.client.get("/api/parking/sessions").json(), [])

        entry = self.confirm(entry_token, "IN")
        self.assertEqual(entry.status_code, 201)
        self.assertEqual(self.client.get("/api/parking/summary").json()["vehicles_inside"], 1)
        self.assertEqual(self.client.get("/api/parking/sessions").json()[0]["status"], "IN")
        self.assertEqual(entry.json()["session"]["vehicle_id"], 1)
        history = self.client.get("/api/history").json()
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0]["plate_number"], history[0]["direction"], history[0]["confidence"]),
                         (PLATE, "IN", 0.91))
        self.assertEqual(self.client.get(history[0]["image_url"]).content, self.frame)

        self.assertEqual(self.confirm(self.preview(), "IN").status_code, 409)
        self.assertEqual(self.confirm(self.preview(), "OUT").status_code, 201)
        self.assertEqual(self.confirm(entry_token, "IN").status_code, 409)
        self.assertEqual(self.client.get("/api/parking/summary").json()["vehicles_inside"], 0)
        self.assertEqual(self.client.get("/api/parking/sessions").json()[0]["status"], "OUT")
        self.assertEqual([row["direction"] for row in self.client.get("/api/history").json()], ["OUT", "IN"])
        self.assertEqual(len(list(self.upload_root.glob("*.jpg"))), 2)

    def test_confirmation_checks_account_and_exact_camera_frame(self):
        token = self.preview()
        self.assertEqual(self.confirm(token, "IN", frame=self.frame + b"changed").status_code, 400)
        other_user = {"Authorization": f"Bearer {create_access_token(2)}"}
        self.assertEqual(self.confirm(token, "IN", headers=other_user).status_code, 400)
        self.assertEqual(self.confirm(token, "IN", headers={"Authorization": "Bearer " + token}).status_code, 401)
        self.assertEqual(self.client.get("/api/parking/sessions").json(), [])

    def test_history_failure_rolls_back_check_in_and_removes_photo(self):
        def fail_write(*args):
            raise SQLAlchemyError("simulated history write failure")

        event.listen(RecognitionHistory, "before_insert", fail_write)
        try:
            self.assertEqual(self.confirm(self.preview(), "IN").status_code, 500)
        finally:
            event.remove(RecognitionHistory, "before_insert", fail_write)

        self.assertEqual(self.client.get("/api/parking/sessions").json(), [])
        self.assertEqual(self.client.get("/api/history").json(), [])
        self.assertEqual(list(self.upload_root.glob("*.jpg")), [])

    def test_manual_parking_remains_available(self):
        body = {"plate_number": PLATE}
        self.assertEqual(self.client.post("/api/parking/check-in", json=body).status_code, 201)
        self.assertEqual(self.client.post("/api/parking/check-out", json=body).status_code, 200)
        self.assertEqual(self.client.get("/api/history").json(), [])

    def test_photo_recognition_still_saves_history_without_opening_parking(self):
        with patch.object(main, "recognize_plate", return_value={
            "success": True, "plates": [{"plate_number": PLATE, "confidence": 0.85}],
        }):
            response = self.client.post("/api/recognize", files={"file": ("image.jpg", self.frame, "image/jpeg")})
        self.assertEqual(response.status_code, 200)
        history = self.client.get("/api/history").json()
        self.assertEqual(history[0]["direction"], "UNKNOWN")
        self.assertEqual(self.client.get(history[0]["image_url"]).content, self.frame)
        self.assertEqual(self.client.get("/api/parking/sessions").json(), [])


if __name__ == "__main__":
    unittest.main()
