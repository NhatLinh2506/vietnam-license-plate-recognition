import { useEffect, useRef, useState } from "react";
import { apiFetch } from "./api";
import "./CameraRecognition.css";

// Cấu hình
const SCAN_INTERVAL = 1800;
const REQUIRED_MATCHES = 3;
const COOLDOWN_MS = 30000;

function CameraRecognition() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const requestRef = useRef(null);
  const runIdRef = useRef(0);
  const mountedRef = useRef(false);

  const waitTimerRef = useRef(null);
  const wakeRef = useRef(null);

  const [gate, setGate] = useState("check-in");
  const [cameraOn, setCameraOn] = useState(false);
  const [starting, setStarting] = useState(false);
  const [processing, setProcessing] = useState(false);

  const [scanCount, setScanCount] = useState(0);
  const [candidate, setCandidate] = useState(null);
  const [lastEvent, setLastEvent] = useState(null);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");

  // =====================================
  // 1. GIẢI PHÓNG CAMERA
  // =====================================

  useEffect(() => {
    mountedRef.current = true;

    return () => {
      mountedRef.current = false;
      runIdRef.current += 1;

      requestRef.current?.abort();

      clearTimeout(waitTimerRef.current);
      wakeRef.current?.();

      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function stopCamera() {
    runIdRef.current += 1;

    requestRef.current?.abort();

    clearTimeout(waitTimerRef.current);
    wakeRef.current?.();
    wakeRef.current = null;

    streamRef.current?.getTracks().forEach((track) => track.stop());

    streamRef.current = null;

    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }

    setCameraOn(false);
    setProcessing(false);
    setCandidate(null);
    setScanCount(0);

    // Giữ lại kết quả xe vừa ghi nhận
    // để người dùng xem bên dưới Camera
  }

  // =====================================
  // 2. CHỤP KHUNG HÌNH NỘI BỘ
  // =====================================

  async function captureFrame() {
    const video = videoRef.current;

    if (!video?.videoWidth || !video?.videoHeight) {
      throw new Error("Camera chưa có hình ảnh");
    }

    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 1280 / video.videoWidth);

    canvas.width = Math.round(video.videoWidth * scale);

    canvas.height = Math.round(video.videoHeight * scale);

    const ctx = canvas.getContext("2d");

    if (!ctx) {
      throw new Error("Không thể tạo khung hình");
    }

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise((resolve) => {
      canvas.toBlob(resolve, "image/jpeg", 0.85);
    });

    if (!blob) {
      throw new Error("Không thể tạo ảnh");
    }

    return {
      blob,
      snapshot: canvas.toDataURL("image/jpeg", 0.8),
    };
  }

  // =====================================
  // 3. CHỜ GIỮA CÁC LẦN QUÉT
  // =====================================

  function waitBeforeNextScan() {
    return new Promise((resolve) => {
      wakeRef.current = resolve;

      waitTimerRef.current = setTimeout(() => {
        wakeRef.current = null;
        resolve();
      }, SCAN_INTERVAL);
    });
  }

  // =====================================
  // 4. BẬT CAMERA
  // =====================================

  async function startCamera() {
    if (cameraOn || starting) return;

    const runId = ++runIdRef.current;

    setStarting(true);
    setError("");

    let stream = null;

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });

      if (!mountedRef.current || runId !== runIdRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      streamRef.current = stream;

      videoRef.current.srcObject = stream;
      await videoRef.current.play();

      if (!mountedRef.current || runId !== runIdRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      setCameraOn(true);
      setScanCount(0);
      setCandidate(null);

      // Bật Camera là bắt đầu quét
      void runAutoScan(runId, gate);
    } catch (err) {
      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }

      if (runId === runIdRef.current) {
        setError(
          err.name === "NotAllowedError"
            ? "Bạn chưa cấp quyền Camera"
            : err.name === "NotFoundError"
              ? "Không tìm thấy Camera"
              : err.message || "Lỗi Camera",
        );
      }
    } finally {
      if (mountedRef.current) {
        setStarting(false);
      }
    }
  }

  // =====================================
  // 5. QUÉT + TỰ ĐỘNG GHI NHẬN XE
  // =====================================

  async function runAutoScan(runId, selectedGate) {
    let previousPlate = "";
    let matches = 0;

    const cooldown = new Map();

    const isActive = () =>
      mountedRef.current &&
      runId === runIdRef.current &&
      streamRef.current !== null;

    while (isActive()) {
      const controller = new AbortController();
      requestRef.current = controller;

      if (isActive()) {
        setProcessing(true);
      }

      try {
        const frame = await captureFrame();

        if (!isActive()) break;

        const formData = new FormData();

        formData.append("file", frame.blob, "camera_auto.jpg");

        // BƯỚC 1: YOLO + OCR nhận diện
        const response = await apiFetch("/api/camera/preview", {
          method: "POST",
          body: formData,
          signal: controller.signal,
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            typeof data.detail === "string"
              ? data.detail
              : "Không thể nhận diện Camera",
          );
        }

        if (!isActive()) break;

        setScanCount((n) => n + 1);

        const now = Date.now();

        // Bỏ qua biển số vừa ghi nhận
        const detected = (data.plates || [])
          .filter(
            (item) =>
              item.plate_number &&
              (cooldown.get(item.plate_number) || 0) <= now,
          )
          .sort((a, b) => Number(b.confidence) - Number(a.confidence));

        const best = detected[0];

        if (!best) {
          previousPlate = "";
          matches = 0;
          setCandidate(null);
        } else {
          if (best.plate_number === previousPlate) {
            matches += 1;
          } else {
            previousPlate = best.plate_number;
            matches = 1;
          }

          setCandidate({
            ...best,
            matches,
          });

          // BƯỚC 2: ĐỦ 3 LẦN ĐỌC GIỐNG NHAU
          if (matches >= REQUIRED_MATCHES) {
            const plate = best.plate_number;

            // Chụp ảnh biển số vừa nhận diện
            const photo = best.plate_image || frame.snapshot;

            // Chống lặp cùng biển số
            cooldown.set(plate, Date.now() + COOLDOWN_MS);

            previousPlate = "";
            matches = 0;

            // BƯỚC 3: TỰ GHI NHẬN XE VÀO / RA
            const parkingResponse = await apiFetch(
              `/api/parking/${selectedGate}`,
              {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                },
                body: JSON.stringify({
                  plate_number: plate,
                }),
                signal: controller.signal,
              },
            );

            const parkingData = await parkingResponse.json();

            if (!isActive()) break;

            const isSuccess = parkingResponse.ok;

            const detail = Array.isArray(parkingData.detail)
              ? parkingData.detail.map((x) => x.msg).join("; ")
              : parkingData.detail;

            const event = {
              id: Date.now(),
              plate_number: plate,
              photo,
              confidence: best.confidence,
              registered: best.registered,
              direction: selectedGate,
              success: isSuccess,
              time: new Date().toLocaleString("vi-VN"),
              message: isSuccess
                ? selectedGate === "check-in"
                  ? "Xe vào bãi thành công"
                  : "Xe ra bãi thành công"
                : typeof detail === "string"
                  ? detail
                  : "Không thể ghi nhận xe",
            };

            // BƯỚC 4: HIỂN THỊ ẢNH VÀ THÔNG BÁO
            setLastEvent(event);

            setEvents((old) => [event, ...old].slice(0, 10));
          }
        }
      } catch (err) {
        if (controller.signal.aborted || !isActive()) {
          break;
        }

        setError(err.message || "Lỗi nhận diện");

        // Ngừng Camera khi gặp lỗi hệ thống
        stopCamera();
        break;
      } finally {
        if (requestRef.current === controller) {
          requestRef.current = null;
        }

        if (isActive()) {
          setProcessing(false);
        }
      }

      if (!isActive()) break;

      // Chờ lần quét trước hoàn thành
      await waitBeforeNextScan();
    }
  }

  // =====================================
  // 6. GIAO DIỆN
  // =====================================

  return (
    <main className="camera-page">
      <section className="camera-card">
        <h2>Camera nhận diện tự động</h2>

        <p>
          Camera sẽ tự quét biển số và ghi nhận xe vào/ra khi đủ 3 lần đọc
          trùng.
        </p>

        <label className="camera-gate-label">
          Chọn vị trí Camera
          <select
            value={gate}
            disabled={cameraOn || starting}
            onChange={(e) => setGate(e.target.value)}
          >
            <option value="check-in">Camera cổng vào</option>

            <option value="check-out">Camera cổng ra</option>
          </select>
        </label>

        <div className="camera-screen">
          <video ref={videoRef} autoPlay muted playsInline />

          {!cameraOn && (
            <div className="camera-placeholder">Camera chưa được bật</div>
          )}
        </div>

        <div className="camera-controls">
          <button
            className="camera-start"
            disabled={cameraOn || starting}
            onClick={startCamera}
          >
            {starting ? "Đang bật..." : "Bật Camera & Quét tự động"}
          </button>

          <button
            className="camera-stop"
            disabled={!cameraOn && !starting}
            onClick={stopCamera}
          >
            Tắt Camera
          </button>
        </div>

        <div className="camera-auto-status">
          <p>
            Trạng thái:{" "}
            <strong>{cameraOn ? "Đang quét tự động" : "Camera đã tắt"}</strong>
          </p>

          <p>Số khung hình đã quét: {scanCount}</p>

          {processing && <p>YOLO + OCR đang xử lý...</p>}

          {candidate && (
            <p>
              Biển số tạm đọc: <strong>{candidate.plate_number}</strong>
              {" — "}
              {candidate.matches}/{REQUIRED_MATCHES}
            </p>
          )}
        </div>

        {error && <p className="camera-error">{error}</p>}
      </section>

      {/* KẾT QUẢ HIỂN THỊ BÊN DƯỚI CAMERA */}

      {lastEvent && (
        <section className="camera-card camera-event">
          <h2>Phương tiện vừa nhận diện</h2>

          <div className="camera-event-grid">
            <img
              src={lastEvent.photo}
              alt="Ảnh biển số vừa nhận diện"
              className="camera-event-photo"
            />

            <div className="camera-event-info">
              <h3>{lastEvent.plate_number}</h3>

              <p
                className={
                  lastEvent.success ? "camera-success" : "camera-error"
                }
              >
                {lastEvent.message}
              </p>

              <p>
                Trạng thái đăng ký:{" "}
                <strong>
                  {lastEvent.registered ? "Đã đăng ký" : "Chưa đăng ký"}
                </strong>
              </p>

              <p>
                Độ tin cậy YOLO:{" "}
                {(Number(lastEvent.confidence) * 100).toFixed(1)}%
              </p>

              <p>Thời điểm: {lastEvent.time}</p>
            </div>
          </div>
        </section>
      )}

      {/* LỊCH SỬ QUÉT GẦN NHẤT */}

      <section className="camera-card">
        <h2>Lịch sử Camera gần nhất</h2>

        {events.length === 0 ? (
          <p>Chưa ghi nhận phương tiện nào.</p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="camera-event-table">
              <thead>
                <tr>
                  <th>Ảnh</th>
                  <th>Biển số</th>
                  <th>Sự kiện</th>
                  <th>Thời gian</th>
                </tr>
              </thead>

              <tbody>
                {events.map((event) => (
                  <tr key={event.id}>
                    <td>
                      <img
                        src={event.photo}
                        alt={event.plate_number}
                        width="90"
                      />
                    </td>

                    <td>
                      <strong>{event.plate_number}</strong>
                    </td>

                    <td>
                      {event.success
                        ? event.direction === "check-in"
                          ? "Xe vào"
                          : "Xe ra"
                        : "Lỗi ghi nhận"}
                    </td>

                    <td>{event.time}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

export default CameraRecognition;
