import { useEffect, useRef, useState } from "react";
import { Camera, LogIn, LogOut, ScanLine, Video, VideoOff } from "lucide-react";
import { apiFetch, errorMessage, readJson } from "./api";
import { Badge, EmptyState, Feedback, PageHeading, Panel } from "./components/ui";
import { formatConfidence, formatCount } from "./format";
import "./CameraRecognition.css";

// Cấu hình
const SCAN_INTERVAL = 1800;
const PREVIEW_TIMEOUT_MS = 15000;
const REQUIRED_MATCHES = 3;
const COOLDOWN_MS = 30000;
const SAVED_FRAME_MAX_AGE_MS = 4 * 60 * 1000;
const CAMERA_ERRORS = {
  NotAllowedError: "Trình duyệt chưa được phép dùng camera. Cho phép camera cho trang này rồi tải lại.",
  NotFoundError: "Trình duyệt chưa thấy camera. Nếu vừa đổi quyền, hãy tải lại trang. Nếu vẫn lỗi, thử mở ứng dụng Camera của Windows.",
  NotReadableError: "Không thể mở camera. Hãy đóng ứng dụng hoặc tab đang dùng camera rồi thử lại.",
  OverconstrainedError: "Camera không hỗ trợ cấu hình hiện tại. Hãy chọn camera khác rồi thử lại.",
};

function cameraCaptureForm(detection) {
  const form = new FormData();
  form.append("confirmation_token", detection.confirmationToken);
  form.append("file", detection.frame, "camera_auto.jpg");
  return form;
}

async function saveRecognition(detection, signal) {
  if (detection.historyId) return detection;
  const response = await apiFetch("/api/camera/log", {
    method: "POST", body: cameraCaptureForm(detection), signal,
  });
  const { history_id: historyId } = await readJson(response, "Không thể lưu lịch sử nhận diện.");
  return { ...detection, historyId, message: "" };
}

function CameraRecognition() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const requestRef = useRef(null);
  const runIdRef = useRef(0);
  const mountedRef = useRef(false);
  const confirmingRef = useRef(false);
  const recentDetectionsRef = useRef(new Map());

  const waitTimerRef = useRef(null);
  const wakeRef = useRef(null);

  const [gate, setGate] = useState("check-in");
  const [cameraDevices, setCameraDevices] = useState([]);
  const [cameraDeviceId, setCameraDeviceId] = useState("");
  const [cameraOn, setCameraOn] = useState(false);
  const [starting, setStarting] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const [scanCount, setScanCount] = useState(0);
  const [candidate, setCandidate] = useState(null);
  const [lastDetection, setLastDetection] = useState(null);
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

  useEffect(() => {
    const mediaDevices = navigator.mediaDevices;
    if (!mediaDevices?.enumerateDevices) return;
    let cancelled = false;

    async function refreshCameraDevices() {
      try {
        const devices = await mediaDevices.enumerateDevices();
        if (cancelled) return;
        const cameras = devices.filter((device) => device.kind === "videoinput" && device.deviceId);
        setCameraDevices(cameras);
        setCameraDeviceId((id) => cameras.some((camera) => camera.deviceId === id) ? id : "");
      } catch {
        // Trình duyệt có thể chỉ cho chọn thiết bị sau lần cấp quyền đầu tiên.
      }
    }

    void refreshCameraDevices();
    mediaDevices.addEventListener("devicechange", refreshCameraDevices);
    return () => {
      cancelled = true;
      mediaDevices.removeEventListener("devicechange", refreshCameraDevices);
    };
  }, [cameraOn]);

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

    setStarting(false);
    setCameraOn(false);
    setProcessing(false);
    setCandidate(null);
    setScanCount(0);
    setLastDetection((previous) => previous && { ...previous, confirmationToken: null, frame: null });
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
    const isCurrent = () => mountedRef.current && runId === runIdRef.current;

    setStarting(true);
    setError("");

    let stream = null;

    try {
      const mediaDevices = navigator.mediaDevices;
      if (!mediaDevices?.getUserMedia) {
        throw new Error("Camera cần trình duyệt hỗ trợ và kết nối HTTPS hoặc localhost.");
      }

      const video = { width: { ideal: 1280 }, height: { ideal: 720 } };
      if (cameraDeviceId) video.deviceId = { exact: cameraDeviceId };
      let usedDefault = false;
      try {
        stream = await mediaDevices.getUserMedia({ video, audio: false });
      } catch (err) {
        if (!isCurrent()) return;
        if (err.name !== "NotFoundError" && err.name !== "OverconstrainedError") throw err;
        stream = await mediaDevices.getUserMedia({ video: true, audio: false });
        usedDefault = true;
      }

      if (!isCurrent()) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      if (usedDefault) setCameraDeviceId("");
      streamRef.current = stream;
      stream.getVideoTracks()[0]?.addEventListener("ended", () => {
        if (!isCurrent()) return;
        stopCamera();
        setError("Camera đã ngắt kết nối hoặc mất quyền truy cập. Hãy kiểm tra thiết bị rồi bật lại.");
      }, { once: true });

      videoRef.current.srcObject = stream;
      await videoRef.current.play();

      if (!isCurrent()) {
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

      if (isCurrent()) {
        stopCamera();
        setError(CAMERA_ERRORS[err.name] || err.message || "Lỗi camera.");
      }
    } finally {
      if (isCurrent()) setStarting(false);
    }
  }

  // =====================================
  // 5. QUÉT BIỂN SỐ
  // =====================================

  async function runAutoScan(runId, selectedGate) {
    let previousPlate = "";
    let matches = 0;
    let nextLogAttempt = 0;

    const recentDetections = recentDetectionsRef.current;
    recentDetections.clear();

    const isActive = () =>
      mountedRef.current &&
      runId === runIdRef.current &&
      streamRef.current !== null;

    while (isActive()) {
      if (confirmingRef.current) {
        await waitBeforeNextScan();
        continue;
      }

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
        const previewTimeout = AbortSignal.timeout(PREVIEW_TIMEOUT_MS);
        const previewSignal = AbortSignal.any([controller.signal, previewTimeout]);
        const response = await apiFetch("/api/camera/preview", {
          method: "POST",
          body: formData,
          signal: previewSignal,
        });

        const data = await readJson(response, "Không thể nhận diện từ camera.");

        if (!isActive()) break;
        if (confirmingRef.current) continue;

        setScanCount((n) => n + 1);

        const now = Date.now();
        for (const [plate, entry] of recentDetections) {
          if (now - entry.seenAt > COOLDOWN_MS || now - entry.detection.id > SAVED_FRAME_MAX_AGE_MS) {
            recentDetections.delete(plate);
          }
        }

        const detected = (data.plates || [])
          .filter((item) => item.plate_number)
          .sort((a, b) => Number(b.confidence) - Number(a.confidence));

        const best = detected.find((item) => !recentDetections.get(item.plate_number)?.detection.success);

        if (!best) {
          previousPlate = "";
          matches = 0;
          setCandidate(null);
        } else {
          if (best.plate_number === previousPlate) {
            matches = Math.min(matches + 1, REQUIRED_MATCHES);
          } else {
            previousPlate = best.plate_number;
            matches = 1;
            nextLogAttempt = 0;
          }

          setCandidate({
            plate_number: best.plate_number,
            matches,
          });
        }

        const visibleRead = best || detected[0];
        if (visibleRead) {
          const recent = recentDetections.get(visibleRead.plate_number);
          if (recent) recent.seenAt = now;
          const detection = recent ? { ...recent.detection, matches: best ? matches : null } : {
            id: now,
            plate_number: visibleRead.plate_number,
            photo: frame.snapshot,
            frame: frame.blob,
            platePhoto: visibleRead.plate_image,
            confirmationToken: visibleRead.confirmation_token,
            confidence: visibleRead.confidence,
            registered: visibleRead.registered,
            direction: selectedGate,
            matches: best ? matches : null,
            time: new Date(now).toLocaleString("vi-VN"),
          };
          setLastDetection(detection);

          if (best && !recent && matches === REQUIRED_MATCHES && detection.confirmationToken && now >= nextLogAttempt) {
            nextLogAttempt = now + COOLDOWN_MS;
            confirmingRef.current = true;
            setConfirming(true);
            try {
              const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]);
              const saved = await saveRecognition(detection, signal);
              if (isActive()) {
                recentDetections.set(saved.plate_number, { detection: saved, seenAt: Date.now() });
                setLastDetection(saved);
                setError("");
                nextLogAttempt = 0;
              }
            } catch (err) {
              if (isActive()) setError(errorMessage(err, "Không thể tự lưu lịch sử nhận diện."));
            } finally {
              confirmingRef.current = false;
              if (mountedRef.current) setConfirming(false);
            }
          }
        }
      } catch (err) {
        if (controller.signal.aborted || !isActive()) {
          break;
        }

        setError(err.name === "TimeoutError" ? "Máy chủ nhận diện phản hồi quá lâu. Hãy bật lại camera." : errorMessage(err, "Lỗi nhận diện từ camera."));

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

  async function saveDetection(detection, recordParking) {
    if (confirmingRef.current) return;
    confirmingRef.current = true;
    setConfirming(true);
    setError("");
    let saved = detection;

    try {
      saved = await saveRecognition(detection, AbortSignal.timeout(15000));
      recentDetectionsRef.current.set(saved.plate_number, { detection: saved, seenAt: Date.now() });
      if (!mountedRef.current) return;
      setLastDetection(saved);
      if (!recordParking) return;

      const isEntry = saved.direction === "check-in";
      const form = cameraCaptureForm(saved);
      form.append("direction", isEntry ? "IN" : "OUT");
      const response = await apiFetch("/api/camera/confirm", {
        method: "POST", body: form, signal: AbortSignal.timeout(15000),
      });
      const result = await readJson(response, "Không thể ghi nhận xe vào/ra.");
      if (!mountedRef.current) return;
      const event = {
        id: result.history_id,
        plate_number: saved.plate_number,
        photo: saved.platePhoto || saved.photo,
        platePhoto: saved.platePhoto,
        direction: saved.direction,
        time: saved.time,
      };
      setEvents((previous) => [event, ...previous].slice(0, 10));
      const confirmed = {
        ...saved,
        registered: result.session.registered,
        success: true,
        message: isEntry ? "Xe đã vào bãi và được lưu vào lịch sử." : "Xe đã ra bãi và được lưu vào lịch sử.",
      };
      recentDetectionsRef.current.set(saved.plate_number, { detection: confirmed, seenAt: Date.now() });
      setLastDetection(confirmed);
    } catch (err) {
      if (mountedRef.current) {
        const failed = { ...saved, success: false, message: errorMessage(err, "Không thể lưu nhận diện.") };
        if (failed.historyId) {
          recentDetectionsRef.current.set(failed.plate_number, { detection: failed, seenAt: Date.now() });
        }
        setLastDetection(failed);
      }
    } finally {
      confirmingRef.current = false;
      if (mountedRef.current) setConfirming(false);
    }
  }

  const cameraStatus = cameraOn ? "Đang bật" : starting ? "Đang kết nối" : "Đã tắt";
  const aiStatus = confirming ? "Đang lưu nhận diện" : processing ? "Đang xử lý khung hình" : cameraOn ? "Đang quét tự động" : "Tạm dừng";
  const canConfirm = cameraOn && lastDetection?.confirmationToken
    && lastDetection.matches !== null && !lastDetection.success;

  return (
    <main className="module-page">
      <PageHeading title="Camera trực tiếp" description="Giám sát cổng và xác nhận biển số để lưu lượt xe vào hoặc ra." />

      <div className="module-split camera-layout">
        <Panel
          id="camera-preview-title"
          title="Khung hình trực tiếp"
          action={<Badge tone={cameraOn ? "green" : starting ? "amber" : "neutral"}><span className="ui-status-dot" />{cameraStatus}</Badge>}
        >
          <div className="module-body">
            <div className="camera-controls">
              <div className="ui-field">
                <label htmlFor="camera-gate">Cổng giám sát</label>
                <select id="camera-gate" value={gate} disabled={cameraOn || starting} onChange={(event) => setGate(event.target.value)}>
                  <option value="check-in">Cổng vào</option>
                  <option value="check-out">Cổng ra</option>
                </select>
              </div>
              {cameraDevices.length > 0 && (
                <div className="ui-field">
                  <label htmlFor="camera-device">Thiết bị camera</label>
                  <select id="camera-device" value={cameraDeviceId} disabled={cameraOn || starting}
                    onChange={(event) => setCameraDeviceId(event.target.value)}>
                    <option value="">Camera mặc định</option>
                    {cameraDevices.map((camera, index) => (
                      <option key={camera.deviceId} value={camera.deviceId}>{camera.label || `Camera ${index + 1}`}</option>
                    ))}
                  </select>
                </div>
              )}
              <div className="module-actions">
                <button className="ui-button ui-button-primary" type="button" disabled={cameraOn || starting} onClick={startCamera}>
                  <Video size={17} aria-hidden="true" /> Bật camera
                </button>
                <button className="ui-button" type="button" disabled={confirming || (!cameraOn && !starting)} onClick={stopCamera}>
                  <VideoOff size={17} aria-hidden="true" /> Tắt camera
                </button>
              </div>
            </div>

            <div className="camera-screen">
              <video ref={videoRef} autoPlay muted playsInline aria-label="Hình ảnh camera trực tiếp" />
              {!cameraOn && (
                <div className="camera-placeholder">
                  <Camera size={36} strokeWidth={1.5} aria-hidden="true" />
                  <strong>{starting ? "Đang kết nối camera" : "Camera chưa được bật"}</strong>
                  <span>{starting ? "Cấp quyền nếu trình duyệt yêu cầu." : "Chọn cổng và bật camera để bắt đầu quét."}</span>
                </div>
              )}
            </div>

            <div className="camera-readout">
              <div><span>Trạng thái AI</span><strong>{aiStatus}</strong></div>
              <div><span>Khung hình đã quét</span><strong>{formatCount(scanCount)}</strong></div>
              <div><span>Biển số đang quét</span><strong>{candidate ? `${candidate.plate_number} · ${candidate.matches}/${REQUIRED_MATCHES}` : "—"}</strong></div>
            </div>
            <Feedback>{error}</Feedback>
          </div>
        </Panel>

        <Panel id="camera-last-title" title="Phương tiện vừa nhận diện">
          {lastDetection ? (
            <div className="module-body camera-event">
              <img src={lastDetection.photo} alt="Khung hình phương tiện vừa nhận diện" />
              {lastDetection.platePhoto && (
                <img className="camera-event-crop" src={lastDetection.platePhoto} alt="Ảnh cắt biển số vừa nhận diện" />
              )}
              <div className="camera-event-heading">
                <strong className="ui-mono">{lastDetection.plate_number}</strong>
                <Badge tone={lastDetection.direction === "check-in" ? "green" : "blue"}>
                  {lastDetection.direction === "check-in" ? <LogIn size={14} aria-hidden="true" /> : <LogOut size={14} aria-hidden="true" />}
                  {lastDetection.direction === "check-in" ? "Cổng vào" : "Cổng ra"}
                </Badge>
              </div>
              {lastDetection.message ? (
                <Feedback tone={lastDetection.success ? "success" : "error"}>{lastDetection.message}</Feedback>
              ) : (
                <p className="camera-event-status">
                  {lastDetection.matches === null
                    ? "Biển số đang trong thời gian chống ghi trùng."
                    : `Số lần đọc trùng ${lastDetection.matches}/${REQUIRED_MATCHES}`}
                </p>
              )}
              <dl className="camera-event-details">
                <div><dt>Độ tin cậy YOLO</dt><dd>{formatConfidence(lastDetection.confidence)}</dd></div>
                <div><dt>Đăng ký</dt><dd>{lastDetection.registered ? "Đã đăng ký" : "Chưa đăng ký"}</dd></div>
                <div><dt>Thời điểm</dt><dd>{lastDetection.time}</dd></div>
              </dl>
              {(canConfirm || lastDetection.historyId) && (
                <div className="module-actions">
                  {canConfirm && (
                    <button className="ui-button ui-button-primary" type="button"
                      disabled={confirming} onClick={() => saveDetection(lastDetection, true)}>
                      {confirming ? "Đang lưu" : lastDetection.direction === "check-in" ? "Xác nhận xe vào" : "Xác nhận xe ra"}
                    </button>
                  )}
                  {canConfirm && !lastDetection.historyId && (
                    <button className="ui-button" type="button" disabled={confirming}
                      onClick={() => saveDetection(lastDetection, false)}>
                      Lưu nhận diện
                    </button>
                  )}
                  {lastDetection.success && <a className="ui-button" href="#parking">Quản lý bãi xe</a>}
                  {lastDetection.historyId && <a className="ui-button" href="#history">Xem lịch sử nhận diện</a>}
                </div>
              )}
              {lastDetection.historyId && !lastDetection.success && (
                <p className="camera-event-status">Đã lưu lịch sử nhận diện.</p>
              )}
            </div>
          ) : (
            <EmptyState icon={ScanLine} title="Chưa nhận diện phương tiện" description="Ảnh và biển số xuất hiện khi camera có kết quả nhận diện." />
          )}
        </Panel>
      </div>

      <Panel id="camera-history-title" title="Lượt ghi nhận gần nhất" description="Tối đa 10 lượt trong phiên camera này.">
        {events.length === 0 ? (
          <EmptyState icon={Camera} title="Chưa có lượt ghi nhận" />
        ) : (
          <div className="ui-table-wrap camera-history">
            <table className="ui-table ui-table-responsive">
              <thead><tr><th scope="col">Ảnh</th><th scope="col">Biển số</th><th scope="col">Kết quả</th><th scope="col">Thời điểm</th></tr></thead>
              <tbody>
                {events.map((event) => (
                  <tr key={event.id}>
                    <td data-label="Ảnh"><img className="camera-history-photo" src={event.photo} alt={event.platePhoto ? "Ảnh biển số" : "Khung hình phương tiện"} /></td>
                    <td data-label="Biển số"><strong className="ui-mono">{event.plate_number}</strong></td>
                    <td data-label="Kết quả"><Badge tone={event.direction === "check-in" ? "green" : "blue"}>
                      {event.direction === "check-in" ? "Xe vào" : "Xe ra"}
                    </Badge></td>
                    <td data-label="Thời điểm">{event.time}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </main>
  );
}

export default CameraRecognition;
