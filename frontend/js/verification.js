/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — verification.js
   Page 2 Real Biometric Face Verification (face-api.js)

   This used to be pure theater: a fixed setTimeout chain that always
   declared success after ~2.6s regardless of what the camera saw — a
   blocked/empty camera, someone else's face, or a covered face all
   passed identically. That's fixed here: face-api.js runs real face
   detection + a 128-value face descriptor in the browser, and the
   backend (/auth/verify-face) enrolls the FIRST descriptor an account
   ever submits, then requires every later login to match it within a
   distance threshold (app/services/auth.py: verify_or_enroll_face).
   No face detected, more than one face, or a mismatched face all
   correctly fail — there is no bypass button anymore.
───────────────────────────────────────────────────────────── */

const FACE_MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api/model';

let webcamStream = null;
let modelsReady = false;
let cameraReady = false;
let scanInFlight = false;

function initVerificationPage() {
  const btnScan = $('btn-scan-face');
  if (btnScan) btnScan.addEventListener('click', runFaceScan);

  loadFaceModels();
  // Camera initialization is deferred until user enters the face-verify room
}

function startVerificationCamera() {
  if (!webcamStream && !cameraReady) {
    setupWebCamStream();
  }
}

function stopVerificationCamera() {
  const videoEl = $('face-video');
  if (webcamStream) {
    webcamStream.getTracks().forEach(track => {
      try { track.stop(); } catch (e) {}
    });
    webcamStream = null;
  }
  if (videoEl) {
    videoEl.srcObject = null;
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

async function loadFaceModels() {
  const statusEl = $('face-status');
  try {
    await Promise.all([
      faceapi.nets.tinyFaceDetector.loadFromUri(FACE_MODEL_URL),
      faceapi.nets.faceLandmark68Net.loadFromUri(FACE_MODEL_URL),
      faceapi.nets.faceRecognitionNet.loadFromUri(FACE_MODEL_URL),
    ]);
    modelsReady = true;
    updateScanButtonState();
  } catch (err) {
    console.error('[FaceVerify] Failed to load face recognition models:', err);
    if (statusEl) statusEl.textContent = 'Could not load face recognition models — check your connection and reload the page.';
  }
}

async function setupWebCamStream() {
  const videoEl = $('face-video');
  const statusEl = $('face-status');
  if (!videoEl) return;

  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: 'user' } });
    videoEl.srcObject = webcamStream;
    cameraReady = true;
    updateScanButtonState();
    if (statusEl) statusEl.textContent = modelsReady
      ? 'Ready. Center your face inside the reticle and scan.'
      : 'Camera active — still loading face recognition models...';
  } catch (err) {
    cameraReady = false;
    if (statusEl) statusEl.textContent = 'Camera access is required for biometric verification — please allow camera access and reload.';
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

  [stepScan, stepMap, stepVerify].forEach(s => s && s.classList.remove('active', 'done'));
  if (btn) { btn.disabled = true; btn.textContent = 'Scanning...'; }
  if (stepScan) stepScan.classList.add('active');
  if (statusEl) statusEl.textContent = 'Scanning facial structure & depth topology...';

  try {
    const detections = await faceapi
      .detectAllFaces(videoEl, new faceapi.TinyFaceDetectorOptions())
      .withFaceLandmarks()
      .withFaceDescriptors();

    if (detections.length === 0) {
      throw new Error('No face detected — make sure your face is uncovered, well-lit, and centered in frame.');
    }
    if (detections.length > 1) {
      throw new Error('More than one face detected — only one person can verify at a time.');
    }

    if (stepMap) stepMap.classList.add('active');
    if (statusEl) statusEl.textContent = 'Extracting biometric face descriptor...';

    const descriptor = Array.from(detections[0].descriptor);
    await submitFaceDescriptor(descriptor);

  } catch (err) {
    if (statusEl) statusEl.textContent = err.message;
    toast(err.message, 'error');
    [stepScan, stepMap].forEach(s => s && s.classList.remove('active'));
  } finally {
    scanInFlight = false;
    updateScanButtonState();
  }
}

async function submitFaceDescriptor(descriptor) {
  const statusEl = $('face-status');
  const stepVerify = $('step-verify');
  const token = window.AuthManager.getToken();

  const res = await fetch(`${API}/auth/verify-face`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    },
    body: JSON.stringify({ face_descriptor: descriptor }),
  });
  const data = await res.json();

  if (!res.ok) {
    // A real rejection (mismatched face, expired session, etc.) — stay on
    // this screen. Do NOT mark the account as verified and do NOT navigate
    // away; that would be exactly the fake-always-succeeds bug this replaces.
    throw new Error(data.detail || 'Face verification failed.');
  }

  if (stepVerify) stepVerify.classList.add('done');
  if (statusEl) statusEl.textContent = data.enrolled_now
    ? 'Face enrolled! This is now the only face that can access this account.'
    : `Identity confirmed (distance ${data.distance?.toFixed(3)}).`;

  await executeFaceVerifySuccess(data.enrolled_now);
}

async function executeFaceVerifySuccess(enrolledNow) {
  window.AuthManager.markFaceVerified();
  stopVerificationCamera();

  toast(enrolledNow ? 'Face enrolled — welcome!' : 'Face verified! Entering Enterprise Command Center...', 'success');

  setTimeout(() => {
    if (window.showRoom) {
      window.showRoom('upload');
    } else {
      window.location.href = 'pages/dashboard.html';
    }
  }, 600);
}

window.initVerificationPage = initVerificationPage;
window.startVerificationCamera = startVerificationCamera;
window.stopVerificationCamera = stopVerificationCamera;
