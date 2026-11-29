from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import cv2
from fastapi.testclient import TestClient
import jwt
import numpy as np
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.tests import test_camera_parking as fixtures
from backend.app.api import video
from backend.app.core.security import ALGORITHM, SECRET_KEY, hash_password
from backend.app.models.tables import User


TEST_PASSWORD = "local-test-password-only"


class ApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password_hash = hash_password(TEST_PASSWORD)

    def setUp(self):
        self.fixture = fixtures.CameraParkingTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.client = self.fixture.client
        self.app = fixtures.main.app
        self.admin = {"Authorization": f"Bearer {fixtures.create_access_token(3)}"}
        with Session(self.fixture.engine) as db:
            db.get(User, 1).password_hash = self.password_hash
            db.add_all([
                User(id=3, username="test_admin", password_hash=self.password_hash, role="admin"),
                User(id=4, username="broken_hash", password_hash="invalid-legacy-hash", role="staff"),
            ])
            db.commit()

    def test_openapi_and_authentication_on_every_protected_endpoint(self):
        with TestClient(self.app) as anonymous:
            self.assertEqual(anonymous.get("/").status_code, 200)
            self.assertEqual(anonymous.get("/api/health").json(), {"status": "ok"})
            schema = anonymous.get("/openapi.json").json()
            paths = schema["paths"]
            self.assertGreaterEqual(sum(len(operations) for operations in paths.values()), 20)
            for path, operations in paths.items():
                if path in {"/", "/api/health", "/api/auth/login"}:
                    continue
                for method, operation in operations.items():
                    with self.subTest(method=method, path=path):
                        self.assertTrue(operation.get("security"))
                        target = path.replace("{vehicle_id}", "1").replace("{history_id}", "1")
                        self.assertEqual(anonymous.request(method.upper(), target).status_code, 401)

    def test_login_password_errors_and_jwt_expiration(self):
        response = self.client.post("/api/auth/login", data={"username": "test_admin", "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual((payload["role"], payload["token_type"]), ("admin", "bearer"))
        self.assertFalse(any("password" in key for key in payload))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.admin).json()["role"], "admin")

        errors = []
        for username in ("nonexistent_account", "camera_operator", "broken_hash"):
            result = self.client.post("/api/auth/login", data={"username": username, "password": "wrong-test-value"})
            self.assertEqual(result.status_code, 401)
            errors.append(result.json()["detail"])
        self.assertEqual(len(set(errors)), 1)

        exp = datetime.now(timezone.utc) - timedelta(minutes=1)
        expired = jwt.encode({"sub": "1", "exp": exp}, SECRET_KEY, algorithm=ALGORITHM)
        for token in (expired, "invalid-test-token", fixtures.create_access_token(999)):
            res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(res.status_code, 401)
            self.assertEqual(res.headers["www-authenticate"], "Bearer")

    def test_admin_staff_management_validation_and_redaction(self):
        candidate = {"username": "test_staff", "password": TEST_PASSWORD}
        self.assertEqual(self.client.post("/api/auth/users", json=candidate).status_code, 403)
        self.assertEqual(self.client.get("/api/auth/users").status_code, 403)
        bad_password = "test-short"
        invalid = self.client.post("/api/auth/users", json={"username": "a", "password": bad_password},
                                   headers=self.admin)
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn(bad_password, invalid.text)
        self.assertTrue(all("input" not in error for error in invalid.json()["detail"]))
        response = self.client.post("/api/auth/users", json=candidate, headers=self.admin)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], "staff")
        self.assertEqual(self.client.post("/api/auth/users", json=candidate, headers=self.admin).status_code, 409)
        records = self.client.get("/api/auth/users", headers=self.admin).json()
        self.assertTrue(all(set(record) == {"id", "username", "role"} for record in records))

    def test_vehicle_crud_search_conflict_and_staff_permissions(self):
        body = {"plate_number": " 59-A.65432 ", "vehicle_type": "motorbike", "owner_name": " Demo "}
        self.assertEqual(self.client.post("/api/vehicles/", json=body).status_code, 403)
        created = self.client.post("/api/vehicles/", json=body, headers=self.admin)
        self.assertEqual(created.status_code, 201)
        item = created.json()
        self.assertEqual((item["plate_number"], item["owner_name"]), ("59A65432", "Demo"))
        path = f"/api/vehicles/{item['id']}"
        self.assertEqual(self.client.get("/api/vehicles/", params={"search": "59-a.654"}).json(), [item])
        self.assertEqual(self.client.get("/api/vehicles/", params={"limit": 501}).status_code, 422)
        self.assertEqual(self.client.post("/api/vehicles/", json=body, headers=self.admin).status_code, 409)
        self.assertEqual(self.client.put(path, json=body).status_code, 403)
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.assertEqual(self.client.put(path, json={**body, "plate_number": "A"}, headers=self.admin).status_code, 422)
        self.assertEqual(self.client.put(path, json={**body, "plate_number": fixtures.PLATE}, headers=self.admin).status_code, 409)
        self.assertEqual(self.client.put(path, json={**body, "owner_name": " "}, headers=self.admin).json()["owner_name"], None)
        parking_body = {"plate_number": item["plate_number"]}
        self.assertEqual(self.client.post("/api/parking/check-in", json=parking_body).status_code, 201)
        self.assertEqual(self.client.delete(path, headers=self.admin).status_code, 204)
        self.assertEqual(self.client.delete(path, headers=self.admin).status_code, 404)
        self.assertEqual(self.client.get("/api/vehicles/", params={"search": "59A654"}).json(), [])
        parked = self.client.get("/api/parking/sessions").json()[0]
        self.assertEqual((parked["plate_number"], parked["status"], parked["vehicle_id"]),
                         (item["plate_number"], "IN", None))

    def image_request(self, name, content, media_type, route="/api/recognize"):
        return self.client.post(route, files={"file": (name, content, media_type)})

    def test_image_jpeg_png_and_history_filters(self):
        record = {"plate_number": fixtures.PLATE, "confidence": 0.91, "bounding_box": [1, 2, 20, 24]}
        png = cv2.imencode(".png", np.zeros((32, 32, 3), dtype=np.uint8))[1].tobytes()
        with patch.object(fixtures.main, "recognize_plate", side_effect=lambda _: {
            "success": True, "plates": [dict(record)], "total_plates": 1
        }):
            for name, content, media_type in (
                ("test.jpg", self.fixture.frame, "image/jpeg"),
                ("test.jpeg", self.fixture.frame, "image/jpeg"),
                ("test.png", png, "image/png"),
            ):
                response = self.image_request(name, content, media_type)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["plates"][0], {**record, "registered": True})
        with Session(self.fixture.engine) as db:
            db.get(fixtures.RecognitionHistory, 1).recognized_at = datetime(2025, 5, 20, 12)
            db.commit()
        history = self.client.get("/api/history", params={
            "start_date": "2025-05-20", "end_date": "2025-05-20", "search": "51A-123.45", "limit": 1,
        }).json()
        self.assertEqual([entry["id"] for entry in history], [1])
        self.assertEqual(self.client.get(history[0]["image_url"]).content, self.fixture.frame)
        self.assertEqual(self.client.get("/api/history/3/image").headers["content-type"], "image/png")
        self.assertEqual(self.client.get("/api/history/999/image").status_code, 404)
        self.assertEqual(self.client.get("/api/history", params={"limit": 101}).status_code, 422)
        dates = {"start_date": "2025-05-21", "end_date": "2025-05-20"}
        self.assertEqual(self.client.get("/api/history", params=dates).status_code, 400)

    def test_invalid_image_requests_are_rejected_before_inference(self):
        png = cv2.imencode(".png", np.zeros((30, 30, 3), dtype=np.uint8))[1].tobytes()
        with patch.object(fixtures.main, "recognize_plate") as ai:
            self.assertEqual(self.image_request("not.jpg", b"not an image", "image/jpeg").status_code, 400)
            self.assertEqual(self.image_request("empty.jpg", b"", "image/jpeg").status_code, 400)
            self.assertEqual(self.image_request("test.gif", b"fake", "image/gif").status_code, 415)
            self.assertEqual(self.image_request("wrong.jpg", png, "image/jpeg").status_code, 415)
            self.assertEqual(self.image_request("large.jpg", b"x" * (10 * 1024**2 + 1), "image/jpeg").status_code, 413)
            with patch("backend.app.services.recognition_images.MAX_IMAGE_PIXELS", 100):
                for route in ("/api/recognize", "/api/camera/preview"):
                    self.assertEqual(self.image_request("test.png", png, "image/png", route).status_code, 413)
            ai.assert_not_called()
        self.assertEqual(self.client.get("/api/history").json(), [])

    def test_no_plate_image_leaves_history_empty(self):
        with patch.object(fixtures.main, "recognize_plate", return_value={"success": True, "total_plates": 0, "plates": []}):
            result = self.image_request("test.jpg", self.fixture.frame, "image/jpeg")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["total_plates"], 0)
        self.assertEqual(self.client.get("/api/history").json(), [])

    def video_capture(self, count=84, fps=6):
        capture = MagicMock()
        capture.isOpened.return_value = True
        capture.set.return_value = True
        capture.get.side_effect = {
            cv2.CAP_PROP_FPS: fps, cv2.CAP_PROP_FRAME_COUNT: count,
            cv2.CAP_PROP_FRAME_WIDTH: 150, cv2.CAP_PROP_FRAME_HEIGHT: 75,
        }.__getitem__
        return capture

    def video_request(self, media_type="video/mp4", name="test.mp4", content=b"test-fixture"):
        return self.client.post("/api/video/recognize", files={"file": (name, content, media_type)})

    def test_video_rejects_invalid_format_size_duration_and_frames(self):
        self.assertEqual(self.video_request(name="other.mov").status_code, 415)
        self.assertEqual(self.video_request(media_type="image/png").status_code, 415)
        self.assertEqual(self.video_request(content=b"invalid-mp4-fixture").status_code, 400)
        with patch.object(video, "MAX_VIDEO_SIZE", 16):
            self.assertEqual(self.video_request(content=b"x" * 17).status_code, 413)
        for count, fps in ((float("nan"), 6), (366, 6), (84, 0)):
            with self.subTest(count=count, fps=fps), patch.object(
                video.cv2, "VideoCapture", return_value=self.video_capture(count, fps),
            ):
                self.assertEqual(self.video_request().status_code, 400)
        capture = self.video_capture()
        capture.read.return_value = (False, None)
        with patch.object(video.cv2, "VideoCapture", return_value=capture) as opened:
            self.assertEqual(self.video_request().status_code, 400)
            capture.release.assert_called_once()
            self.assertFalse(Path(opened.call_args.args[0]).exists())

    def test_video_reports_partial_processing_and_queries_registry_once(self):
        capture = self.video_capture()
        frame = np.zeros((75, 150, 3), dtype=np.uint8)
        capture.read.side_effect = [(True, frame), (False, None), (True, frame)]
        inference = [{"plates": [{"plate_number": fixtures.PLATE, "confidence": score}]} for score in (.75, .91)]
        registry_queries = []

        def count_registry_queries(_conn, _cursor, sql, *_args):
            if "FROM vehicles" in sql:
                registry_queries.append(sql)

        event.listen(self.fixture.engine, "before_cursor_execute", count_registry_queries)
        try:
            with patch.object(video.cv2, "VideoCapture", return_value=capture), patch.object(
                video, "recognize_plate", side_effect=inference,
            ):
                response = self.video_request()
        finally:
            event.remove(self.fixture.engine, "before_cursor_execute", count_registry_queries)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["sampled_frames"], data["failed_frames"], data["unique_plates"]), (2, 1, 1))
        self.assertEqual(data["events"][0]["confidence"], .91)
        self.assertTrue(data["events"][0]["registered"])
        self.assertAlmostEqual(data["events"][0]["timestamp_seconds"], 11.67)
        self.assertEqual(len(registry_queries), 1)
        self.assertEqual(self.client.get("/api/history").json(), [])

    def test_parking_validation_uniqueness_times_and_dashboard(self):
        body = {"plate_number": "51-A 123.45"}
        self.assertEqual(self.client.post("/api/parking/check-in", json={"plate_number": "X"}).status_code, 422)
        self.assertEqual(self.client.post("/api/parking/check-out", json=body).status_code, 404)
        self.assertEqual(self.client.post("/api/parking/check-in", json=body).status_code, 201)
        self.assertEqual(self.client.post("/api/parking/check-in", json=body).status_code, 409)
        entered = self.client.get("/api/parking/sessions?limit=1").json()[0]
        self.assertEqual(entered["status"], "IN")
        self.assertIsNone(entered["check_out_at"])
        self.assertEqual(self.client.get("/api/parking/summary").json()["vehicles_inside"], 1)
        self.assertEqual(self.client.post("/api/parking/check-out", json=body).status_code, 200)
        exited = self.client.get("/api/parking/sessions?limit=1").json()[0]
        self.assertEqual(exited["status"], "OUT")
        self.assertGreaterEqual(datetime.fromisoformat(exited["check_out_at"]), datetime.fromisoformat(exited["check_in_at"]))
        self.assertEqual(self.client.get("/api/parking/summary").json(),
                         {"vehicles_inside": 0, "total_sessions": 1, "completed_sessions": 1})

        logged = self.fixture.log_recognition(self.fixture.preview())
        with Session(self.fixture.engine) as db:
            db.get(fixtures.RecognitionHistory, logged.json()["history_id"]).recognized_at = datetime.now()
            db.commit()
        stats = self.client.get("/api/dashboard/stats").json()
        self.assertEqual((stats["total_vehicles"], stats["total_recognitions"], stats["today_recognitions"]), (1, 1, 1))
        self.assertEqual(len(stats["by_day"]), 7)
        self.assertEqual(stats["by_day"][-1]["count"], 1)

    def test_database_unavailable_returns_a_generic_503(self):
        def unavailable():
            raise OperationalError("not-public-test-detail", {}, RuntimeError("fixture"))

        with patch.dict(self.app.dependency_overrides, {fixtures.get_db: unavailable}):
            response = self.client.get("/api/history")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("not-public-test-detail", response.text)


if __name__ == "__main__":
    unittest.main()
