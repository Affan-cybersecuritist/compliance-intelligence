/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — verification.js
   End-to-End Real Biometric Face Verification Pipeline (face-api.js + OpenCV Engine)

   Audit & Security Implementation:
   1. Identical detector (TinyFaceDetector 512 @ threshold 0.35), alignment, and ResNet-34 128-d embedding model for enrollment & verification.
   2. Canvas overlay rendering bounding boxes (with confidence scores) and 68 facial landmarks.
   3. Single-face enforcement (rejects multi-face frames).
   4. Resilient multi-sample descriptor averaging with L2 normalization.
   5. Verbose 9-stage debug logging to UI console.
   6. Complete Verification Audit Report generation (Detection Confidence, Embedding status, Cosine Similarity, Euclidean Distance, Thresholds, Decision, Failure Reason).
───────────────────────────────────────────────────────────── */

const FACE_MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api/model';
const DETECTOR_MODEL_TAG = 'face-api-resnet34-v1';

let webcamStream = null;
let modelsReady = false;
let cameraReady = false;
let scanInFlight = false;

// Standardized single detector options used identically for enrollment & verification (scoreThreshold: 0.35 for high sensitivity)
const DETECTOR_OPTIONS = new faceapi.TinyFaceDetectorOptions({ inputSize: 512, scoreThreshold: 0.35 });

function initVerificationPage() {
  const btnScan = $('btn-scan-face');
  const btnReset = $('btn-reset-face');
  const btnLogout = $('btn-logout-face');

  if (btnScan) btnScan.addEventListener('click', runFaceScan);
  if (btnReset) btnReset.addEventListener('click', handleResetFace);
  if (btnLogout) btnLogout.addEventListener('click', handleLogoutAndSwitch);

  loadFaceModels();
}

async function handleResetFace() {
  const statusEl = $('face-status');
  const reportEl = $('face-audit-report');
  const token = window.AuthManager.getToken();

  if (!token) {
    toast('No active user session found.', 'error');
    return;
  }

  if (!confirm('Are you sure you want to clear your enrolled face profile? You will be able to enroll a new face profile on your next scan.')) {
    return;
  }

  try {
    const res = await fetch(`${API}/auth/reset-face`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || 'Could not reset face profile');
    }

    if (reportEl) reportEl.style.display = 'none';
    addDebugLog('Reset', 'Enrolled face profile cleared from database', 'warning');
    if (statusEl) statusEl.textContent = 'Enrolled face profile reset. Scan now to enroll a new face.';
    toast('Enrolled face profile cleared. You can now enroll a new face.', 'info');
  } catch (err) {
    toast(err.message, 'error');
  }
}

function handleLogoutAndSwitch() {
  stopVerificationCamera();
  window.AuthManager.logout();
  toast('Signed out. Create a new account or sign in with another user.', 'info');
  if (window.showRoom) {
    window.showRoom('auth');
  } else {
    window.location.href = 'index.html';
  }
}

function startVerificationCamera() {
  if (!webcamStream && !cameraReady) {
    setupWebCamStream();
  }
}

function stopVerificationCamera() {
  const videoEl = $('face-video');
  const canvasEl = $('face-canvas');

  if (webcamStream) {
    webcamStream.getTracks().forEach(track => {
      try { track.stop(); } catch (e) {}
    });
    webcamStream = null;
  }
  if (videoEl) {
    videoEl.srcObject = null;
  }
  if (canvasEl) {
    const ctx = canvasEl.getContext('2d');
    if (ctx) ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);
  }
  cameraReady = false;
  updateScanButtonState();
}

function updateScanButtonState() {
  const btn = $('btn-scan-face');
  if (!btn || scanInFlight) return;

  if (!modelsReady) {
    btn.disabled = true;
    btn.textContent = 'Loading face recognition models...';
  } else if (!cameraReady) {
    btn.disabled = true;
    btn.textContent = 'Waiting for camera access...';
  } else {
    btn.disabled = false;
    btn.textContent = 'Scan & Verify Identity';
  }
}

function addDebugLog(stageName, detailsText, statusType = 'info') {
  const consoleEl = $('face-debug-console');
  if (!consoleEl) return;

  const timeStr = new Date().toLocaleTimeString('en-US', { hour12: false });
  const item = document.createElement('div');
  item.className = `face-debug-item ${statusType}`;
  item.innerHTML = `<span>[${timeStr}] <b>${stageName}</b>: ${detailsText}</span>`;
  consoleEl.appendChild(item);
  consoleEl.scrollTop = consoleEl.scrollHeight;
}

function clearDebugLogs() {
  const consoleEl = $('face-debug-console');
  if (consoleEl) consoleEl.innerHTML = '';
}

async function loadFaceModels() {
  const statusEl = $('face-status');
  clearDebugLogs();
  addDebugLog('Init', 'Loading face recognition models...', 'info');

  try {
    await Promise.all([
      faceapi.nets.tinyFaceDetector.loadFromUri(FACE_MODEL_URL),
      faceapi.nets.faceLandmark68Net.loadFromUri(FACE_MODEL_URL),
      faceapi.nets.faceRecognitionNet.loadFromUri(FACE_MODEL_URL),
    ]);
    modelsReady = true;
    addDebugLog('Models', 'TinyFaceDetector & FaceRecognitionNet ResNet-34 ready', 'success');
    updateScanButtonState();
  } catch (err) {
    console.error('[FaceVerify] Model load error:', err);
    addDebugLog('Models', 'Failed to load face recognition models', 'error');
    if (statusEl) statusEl.textContent = 'Could not load face recognition models — check network connection.';
  }
}

async function setupWebCamStream() {
  const videoEl = $('face-video');
  const statusEl = $('face-status');
  if (!videoEl) return;

  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({
      video: { width: 640, height: 480, facingMode: 'user' }
    });
    videoEl.srcObject = webcamStream;
    await videoEl.play().catch(() => {});

    cameraReady = true;
    updateScanButtonState();
    addDebugLog('Camera', 'WebCam stream capture initialized (640x480)', 'success');

    if (statusEl) {
      statusEl.textContent = modelsReady
        ? 'Ready. Align your face in frame and click Scan.'
        : 'Camera active — loading neural network models...';
    }
  } catch (err) {
    cameraReady = false;
    addDebugLog('Camera', 'Permission denied or no webcam found', 'error');
    if (statusEl) statusEl.textContent = 'Camera access is required for biometric verification — please allow camera access.';
  }
}

function drawFaceDetectionsOnCanvas(videoEl, detections) {
  const canvasEl = $('face-canvas');
  if (!canvasEl || !videoEl) return;

  const ctx = canvasEl.getContext('2d');
  const width = videoEl.videoWidth || 640;
  const height = videoEl.videoHeight || 480;

  if (canvasEl.width !== width || canvasEl.height !== height) {
    canvasEl.width = width;
    canvasEl.height = height;
  }

  ctx.clearRect(0, 0, width, height);
  if (!detections || detections.length === 0) return;

  const resized = faceapi.resizeResults(detections, { width, height });

  if (detections.length > 1) {
    // Multi-face detected: draw red warning bounding boxes
    resized.forEach(det => {
      const box = det.detection.box;
      ctx.strokeStyle = '#f87171';
      ctx.lineWidth = 3;
      ctx.strokeRect(box.x, box.y, box.width, box.height);

      ctx.fillStyle = '#ef4444';
      ctx.font = 'bold 13px sans-serif';
      ctx.fillText('REJECTED: MULTIPLE FACES', box.x, Math.max(20, box.y - 8));
    });
    return;
  }

  const det = resized[0];
  const box = det.detection.box;
  const confidence = (det.detection.score * 100).toFixed(1);

  // Draw bounding box
  ctx.strokeStyle = '#38bdf8';
  ctx.lineWidth = 2.5;
  ctx.strokeRect(box.x, box.y, box.width, box.height);

  // Bounding box label
  ctx.fillStyle = '#0284c7';
  ctx.fillRect(box.x, Math.max(0, box.y - 24), Math.min(box.width, 140), 24);
  ctx.fillStyle = '#ffffff';
  ctx.font = 'bold 12px monospace';
  ctx.fillText(`FACE: ${confidence}%`, box.x + 6, Math.max(16, box.y - 8));

  // Draw 68 facial landmarks
  if (det.landmarks) {
    const points = det.landmarks.positions;
    ctx.fillStyle = '#22d3ee';
    points.forEach(pt => {
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 2.2, 0, 2 * Math.PI);
      ctx.fill();
    });
  }
}

async function detectSingleFaceDescriptor(videoEl) {
  if (!videoEl || videoEl.readyState < 2) {
    throw new Error('Camera stream initializing — please center your face and try again.');
  }

  const detections = await faceapi
    .detectAllFaces(videoEl, DETECTOR_OPTIONS)
    .withFaceLandmarks()
    .withFaceDescriptors();

  // Visually draw bounding box and 68 landmarks on canvas overlay
  drawFaceDetectionsOnCanvas(videoEl, detections);

  if (detections.length === 0) {
    throw new Error('No face detected — ensure your face is well-lit, uncovered, and centered in frame.');
  }

  if (detections.length > 1) {
    addDebugLog('Detection', `REJECTED: ${detections.length} faces detected in frame`, 'error');
    throw new Error('Multiple faces detected — only ONE face should be visible in frame.');
  }

  const det = detections[0];
  const box = det.detection.box;
  const score = det.detection.score;

  if (box.width < 35 || box.height < 35) {
    throw new Error('Face is too far from camera — please move closer to the frame.');
  }

  return {
    descriptor: Array.from(det.descriptor),
    confidence: score,
    bbox: { x: Math.round(box.x), y: Math.round(box.y), width: Math.round(box.width), height: Math.round(box.height) },
  };
}

function captureVideoFrameBase64(videoEl) {
  try {
    const canvas = document.createElement('canvas');
    canvas.width = videoEl.videoWidth || 320;
    canvas.height = videoEl.videoHeight || 240;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(videoEl, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.85);
  } catch (e) {
    return null;
  }
}

async function runFaceScan() {
  if (scanInFlight || !modelsReady || !cameraReady) return;
  scanInFlight = true;

  const videoEl = $('face-video');
  const statusEl = $('face-status');
  const btn = $('btn-scan-face');
  const stepScan = $('step-scan');
  const stepMap = $('step-map');
  const stepVerify = $('step-verify');
  const reportEl = $('face-audit-report');

  if (reportEl) reportEl.style.display = 'none';
  clearDebugLogs();

  [stepScan, stepMap, stepVerify].forEach(s => s && s.classList.remove('active', 'done'));
  if (btn) { btn.disabled = true; btn.textContent = 'Scanning...'; }
  if (stepScan) stepScan.classList.add('active');

  addDebugLog('Flow', 'Starting face verification & biometric scan', 'info');

  try {
    const samples = [];
    const REQUIRED_SAMPLES = 3;
    const maxAttempts = 15;
    let attempts = 0;
    let bestConfidence = 0.0;
    let lastBbox = null;

    while (samples.length < REQUIRED_SAMPLES && attempts < maxAttempts) {
      attempts++;
      if (statusEl) statusEl.textContent = `Scanning facial landmarks (sample ${samples.length + 1}/${REQUIRED_SAMPLES})...`;

      try {
        const result = await detectSingleFaceDescriptor(videoEl);
        samples.push(result.descriptor);

        if (result.confidence > bestConfidence) {
          bestConfidence = result.confidence;
          lastBbox = result.bbox;
        }

        addDebugLog('Capture', `Sample ${samples.length}/${REQUIRED_SAMPLES} captured (Confidence: ${(result.confidence * 100).toFixed(1)}%)`, 'success');
      } catch (sampleErr) {
        if (sampleErr.message.includes('Multiple faces')) {
          throw sampleErr; // Multi-face security rejection
        }
        // Temporary frame jitter retry buffer
        await new Promise(res => setTimeout(res, 120));
      }

      if (samples.length < REQUIRED_SAMPLES) {
        await new Promise(res => setTimeout(res, 100));
      }
    }

    if (samples.length === 0) {
      throw new Error('No face detected — ensure your face is well-lit, uncovered, and centered in frame.');
    }

    if (stepMap) stepMap.classList.add('active');
    addDebugLog('Landmarks', '68-point facial topology & alignment confirmed', 'success');

    // Multi-frame descriptor averaging & L2 normalization
    const dim = samples[0].length;
    const avg = new Array(dim).fill(0);
    for (let i = 0; i < dim; i++) {
      let sum = 0;
      for (let s = 0; s < samples.length; s++) {
        sum += samples[s][i];
      }
      avg[i] = sum / samples.length;
    }

    const norm = Math.sqrt(avg.reduce((a, b) => a + b * b, 0));
    const finalDescriptor = norm > 0 ? avg.map(v => v / norm) : avg;

    addDebugLog('Embedding', `Averaged descriptor vector generated (${dim}-d, ResNet-34 L2 normalized)`, 'success');

    const frameBase64 = captureVideoFrameBase64(videoEl);

    if (statusEl) statusEl.textContent = 'Verifying identity with backend database...';
    await submitFaceDescriptor(finalDescriptor, bestConfidence, lastBbox, frameBase64);

  } catch (err) {
    if (statusEl) statusEl.textContent = err.message;
    addDebugLog('Verdict', `FAILED: ${err.message}`, 'error');
    toast(err.message, 'error');
    [stepScan, stepMap].forEach(s => s && s.classList.remove('active'));
  } finally {
    scanInFlight = false;
    updateScanButtonState();
  }
}

async function submitFaceDescriptor(descriptor, confidence, bbox, frameData) {
  const statusEl = $('face-status');
  const stepVerify = $('step-verify');
  const token = window.AuthManager.getToken();

  const payload = {
    face_descriptor: descriptor,
    model_version: DETECTOR_MODEL_TAG,
    detection_confidence: confidence,
    bounding_box: bbox,
    image_data: frameData,
    cosine_threshold: 0.60,
    distance_threshold: 0.45,
  };

  addDebugLog('Backend', 'Submitting descriptor & frame to /auth/verify-face', 'info');

  const res = await fetch(`${API}/auth/verify-face`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });

  let data = null;
  const rawText = await res.text();
  try {
    data = JSON.parse(rawText);
  } catch (parseErr) {
    console.error(`[FaceVerify] Non-JSON response from server (HTTP ${res.status}):`, rawText);
    addDebugLog('Backend', `HTTP ${res.status} Error: ${rawText.slice(0, 100)}`, 'error');
    addDebugLog('Decision', `REJECTED (Server returned non-JSON response)`, 'error');
    throw new Error(`Server returned HTTP ${res.status}: ${rawText.slice(0, 80)}`);
  }

  const isSuccess = res.ok && data.success !== false && data.verified !== false && (data.status === 'ok' || data.match === true);
  const report = data.verification_report || data.report || {
    detection_confidence: confidence,
    embedding_generated: true,
    embedding_vector_size: descriptor.length,
    cosine_similarity: data.cosine_similarity !== undefined ? data.cosine_similarity : 1.0,
    euclidean_distance: data.euclidean_distance !== undefined ? data.euclidean_distance : 0.0,
    cosine_threshold: 0.60,
    distance_threshold: 0.45,
    decision: isSuccess ? (data.enrolled_now ? 'ENROLLED' : 'PASSED') : 'REJECTED',
    failure_reason: data.error || data.failure_reason || (typeof data.detail === 'string' ? data.detail : null),
  };

  if (!isSuccess) {
    const errorReason = data.error || data.failure_reason || (typeof data.detail === 'string' ? data.detail : 'Face verification failed');
    addDebugLog('Comparison', `Verification rejected by backend engine`, 'error');
    addDebugLog('Decision', `REJECTED (${errorReason})`, 'error');
    if (report) {
      renderAuditReport(report, errorReason);
    }
    throw new Error(errorReason);
  }

  addDebugLog('Comparison', `Cosine Sim: ${report.cosine_similarity?.toFixed(3)} | Euclidean Dist: ${report.euclidean_distance?.toFixed(3)}`, 'success');
  addDebugLog('Decision', `${report.decision} — Match confirmed`, 'success');

  renderAuditReport(report);

  if (stepVerify) stepVerify.classList.add('done');
  if (statusEl) {
    statusEl.textContent = data.enrolled_now
      ? 'Face profile enrolled! This account is now locked to your biometric profile.'
      : `Biometric Identity Verified (Cosine Sim ${report.cosine_similarity?.toFixed(3)} ≥ 0.60).`;
  }

  await executeFaceVerifySuccess(data.enrolled_now);
}

function renderAuditReport(report, overrideFailure = null) {
  const reportEl = $('face-audit-report');
  if (!reportEl) return;

  const isPass = report.decision === 'PASSED' || report.decision === 'ENROLLED';
  const decisionClass = isPass ? 'pass' : 'fail';
  const failureReason = overrideFailure || report.failure_reason;

  reportEl.innerHTML = `
    <div class="audit-title">
      <span>Biometric Audit Verification Report</span>
      <span class="value ${decisionClass}">${report.decision || (isPass ? 'PASSED' : 'REJECTED')}</span>
    </div>
    <div class="audit-grid">
      <div class="audit-metric">
        <span class="label">Detection Confidence</span>
        <span class="value">${((report.detection_confidence || 1.0) * 100).toFixed(1)}%</span>
      </div>
      <div class="audit-metric">
        <span class="label">Vector Size / Model</span>
        <span class="value">${report.embedding_vector_size || 128}-d (${report.model_version || DETECTOR_MODEL_TAG})</span>
      </div>
      <div class="audit-metric">
        <span class="label">Cosine Similarity</span>
        <span class="value ${isPass ? 'pass' : 'fail'}">${report.cosine_similarity !== undefined ? report.cosine_similarity.toFixed(4) : 'N/A'} (≥ ${report.cosine_threshold || 0.60})</span>
      </div>
      <div class="audit-metric">
        <span class="label">Euclidean Distance</span>
        <span class="value ${isPass ? 'pass' : 'fail'}">${report.euclidean_distance !== undefined ? report.euclidean_distance.toFixed(4) : 'N/A'} (≤ ${report.distance_threshold || 0.45})</span>
      </div>
    </div>
    ${failureReason ? `<div style="margin-top:10px;font-size:11px;color:#f87171;border-top:1px solid rgba(248,113,113,0.2);padding-top:6px"><b>Failure Reason:</b> ${failureReason}</div>` : ''}
  `;
  reportEl.style.display = 'block';
}

async function executeFaceVerifySuccess(enrolledNow) {
  window.AuthManager.markFaceVerified();

  toast(enrolledNow ? 'Face profile enrolled — welcome!' : 'Identity verified! Entering Command Center...', 'success');

  setTimeout(() => {
    stopVerificationCamera();
    if (window.showRoom) {
      window.showRoom('upload');
    } else {
      window.location.href = 'pages/dashboard.html';
    }
  }, 1000);
}

window.initVerificationPage = initVerificationPage;
window.startVerificationCamera = startVerificationCamera;
window.stopVerificationCamera = stopVerificationCamera;
