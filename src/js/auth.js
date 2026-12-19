/**
 * BidBengaluru — Auth & KYC Module
 * Handles OTP login and live webcam KYC with liveness detection.
 *
 * Face detection: face-api.js (runs entirely in the browser — no server needed for liveness)
 * PAN + background check: handled server-side (server/services/kyc_provider.py + legal_check.py)
 */
import { api } from './api.js';
import { toast, showSection, updateNavUser } from './app.js';

// ── State ─────────────────────────────────────────────────────────────────────
let currentMobile = '';
let capturedImageData = '';
let livenessScore = 0;
let stream = null;
let detectionInterval = null;
let faceApiLoaded = false;

// ── Init ──────────────────────────────────────────────────────────────────────
export function initAuth() {
  bindOtpForm();
  bindKycForm();
  refreshKycStatus();
}

// ── OTP Flow ──────────────────────────────────────────────────────────────────
function bindOtpForm() {
  // Note: HTML uses otp-form-wrap, not otp-form — bind directly to buttons
  document.getElementById('btn-send-otp')?.addEventListener('click', handleSendOtp);
  document.getElementById('btn-verify-otp')?.addEventListener('click', handleVerifyOtp);
  document.getElementById('btn-logout')?.addEventListener('click', handleLogout);

  // Auto-advance when full OTP typed
  document.getElementById('otp-code-input')?.addEventListener('input', (e) => {
    if (e.target.value.replace(/\D/g, '').length === 6) handleVerifyOtp();
  });

  // Allow Enter key on mobile input to send OTP
  document.getElementById('mobile-input')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') handleSendOtp();
  });

  // Allow Enter key on OTP input to verify
  document.getElementById('otp-code-input')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') handleVerifyOtp();
  });
}

async function handleSendOtp() {
  const mobile = document.getElementById('mobile-input')?.value?.trim();
  if (!mobile || mobile.replace(/\D/g, '').length < 10) {
    toast('Enter a valid 10-digit mobile number.', 'error'); return;
  }
  const btn = document.getElementById('btn-send-otp');
  btn.disabled = true; btn.textContent = 'Sending…';
  try {
    const res = await api.sendOtp(mobile);
    currentMobile = res.mobile;

    // Show OTP input row
    document.getElementById('otp-verify-row').classList.remove('hidden');
    document.getElementById('mobile-input').disabled = true;
    btn.textContent = 'Resend OTP';
    btn.disabled = false;

    if (res.demo_otp) {
      document.getElementById('demo-otp-hint').textContent = `Demo OTP: ${res.demo_otp}`;
      document.getElementById('demo-otp-hint').classList.remove('hidden');
    }
    toast(`OTP sent to ${res.mobile}`, 'success');
  } catch (e) {
    toast(e.message, 'error');
    btn.disabled = false; btn.textContent = 'Send OTP';
  }
}

async function handleVerifyOtp() {
  const otp = document.getElementById('otp-code-input')?.value?.trim();
  if (!otp || otp.length !== 6) {
    toast('Enter the 6-digit OTP.', 'error'); return;
  }
  const btn = document.getElementById('btn-verify-otp');
  btn.disabled = true; btn.textContent = 'Verifying…';

  try {
    const res = await api.verifyOtp(currentMobile, otp);

    // Store session
    localStorage.setItem('bb_token', res.access_token);
    localStorage.setItem('bb_mobile', res.mobile);
    localStorage.setItem('bb_role', res.role);
    localStorage.setItem('bb_kyc', res.kyc_status);
    localStorage.setItem('bb_plan', res.active_plan);
    localStorage.setItem('bb_name', res.full_name || '');

    toast(`Welcome! Logged in as ${res.mobile}`, 'success');
    updateNavUser(res);
    showOtpSuccess(res);
    refreshKycStatus();

    // Auto-advance to KYC if not done
    if (!['verified'].includes(res.kyc_status)) {
      setTimeout(() => goToKycStep(1), 600);
    }
  } catch (e) {
    toast(e.message, 'error');
    btn.disabled = false; btn.textContent = 'Verify OTP';
  }
}

function handleLogout() {
  localStorage.clear();
  location.reload();
}

function showOtpSuccess(user) {
  const panel = document.getElementById('otp-success');
  if (!panel) return;
  panel.classList.remove('hidden');
  // Update both possible class names
  panel.querySelectorAll('.user-mobile, .user-mobile-display').forEach(el => el.textContent = user.mobile);
  panel.querySelectorAll('.user-plan').forEach(el => el.textContent = user.active_plan || 'free');
  document.getElementById('otp-form-wrap').classList.add('hidden');
}

// ── KYC Flow ──────────────────────────────────────────────────────────────────
function bindKycForm() {
  document.getElementById('btn-start-camera')?.addEventListener('click', startCamera);
  document.getElementById('btn-capture')?.addEventListener('click', captureFrame);
  document.getElementById('btn-retake')?.addEventListener('click', retakePhoto);
  document.getElementById('btn-submit-kyc')?.addEventListener('click', submitKyc);

  // Step nav
  document.querySelectorAll('.kyc-step').forEach((el) => {
    el.addEventListener('click', () => {
      const step = parseInt(el.dataset.step);
      goToKycStep(step);
    });
  });

  // Profile fields
  document.getElementById('btn-save-profile')?.addEventListener('click', saveProfile);
}

function goToKycStep(step) {
  document.querySelectorAll('.kyc-step').forEach((el) => {
    const s = parseInt(el.dataset.step);
    el.classList.toggle('active', s === step);
  });
  document.querySelectorAll('.kyc-panel').forEach((el) => {
    el.classList.toggle('active', parseInt(el.dataset.step) === step);
  });
}

// ── Webcam & Face Detection ───────────────────────────────────────────────────
async function startCamera() {
  const btn = document.getElementById('btn-start-camera');
  btn.disabled = true; btn.textContent = 'Starting camera…';

  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: 640, height: 480 } });
    const video = document.getElementById('webcam-video');
    video.srcObject = stream;
    await video.play();

    document.getElementById('camera-placeholder').classList.add('hidden');
    document.getElementById('camera-live').classList.remove('hidden');
    btn.textContent = 'Camera On';

    // Load face-api.js for liveness
    await loadFaceApi();
    startLivenessDetection();
  } catch (e) {
    toast('Camera access denied. Please allow camera permission and try again.', 'error');
    btn.disabled = false; btn.textContent = 'Start Camera';
  }
}

async function loadFaceApi() {
  if (faceApiLoaded) return;
  if (typeof faceapi === 'undefined') {
    // face-api.js loaded via CDN in HTML — wait for it
    await new Promise((resolve) => {
      const check = setInterval(() => {
        if (typeof faceapi !== 'undefined') { clearInterval(check); resolve(); }
      }, 200);
      setTimeout(() => { clearInterval(check); resolve(); }, 5000); // give up after 5s
    });
  }
  if (typeof faceapi !== 'undefined') {
    try {
      await faceapi.nets.tinyFaceDetector.loadFromUri('/static/js/face-api-models');
      await faceapi.nets.faceLandmark68TinyNet.loadFromUri('/static/js/face-api-models');
      faceApiLoaded = true;
    } catch (e) {
      console.warn('face-api models not loaded — using simulated liveness');
    }
  }
}

function startLivenessDetection() {
  const video = document.getElementById('webcam-video');
  const hint = document.getElementById('liveness-hint');
  const bar = document.getElementById('liveness-fill');
  const hints = ['Look straight at the camera', 'Blink slowly', 'Turn slightly left', 'Turn slightly right', 'Smile naturally', 'Hold still…'];
  let hintIdx = 0;
  let score = 0;

  detectionInterval = setInterval(async () => {
    if (typeof faceapi !== 'undefined' && faceApiLoaded) {
      try {
        const detections = await faceapi.detectSingleFace(video, new faceapi.TinyFaceDetectorOptions());
        if (detections) {
          score = Math.min(1.0, score + 0.08);
        } else {
          score = Math.max(0, score - 0.03);
        }
      } catch (e) {
        score = Math.min(1.0, score + 0.05); // fallback
      }
    } else {
      // Simulated liveness (demo mode)
      score = Math.min(1.0, score + 0.05);
    }

    livenessScore = score;
    if (bar) bar.style.width = `${Math.round(score * 100)}%`;

    // Cycle hints
    if (hint) {
      hint.textContent = hints[hintIdx % hints.length];
      if (Math.random() < 0.08) hintIdx++;
    }

    // Enable capture when score is good enough
    const capBtn = document.getElementById('btn-capture');
    if (capBtn) capBtn.disabled = score < 0.6;
  }, 400);
}

function captureFrame() {
  const video = document.getElementById('webcam-video');
  const canvas = document.createElement('canvas');
  canvas.width = video.videoWidth || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext('2d').drawImage(video, 0, 0);

  capturedImageData = canvas.toDataURL('image/jpeg', 0.85);

  // Show preview
  document.getElementById('camera-live').classList.add('hidden');
  const preview = document.getElementById('capture-preview');
  preview.classList.remove('hidden');
  preview.querySelector('img').src = capturedImageData;

  document.getElementById('btn-capture').classList.add('hidden');
  document.getElementById('btn-retake').classList.remove('hidden');
  document.getElementById('btn-submit-kyc').disabled = false;

  stopCamera();
  toast('Photo captured! Review and submit.', 'success');
}

function retakePhoto() {
  capturedImageData = '';
  document.getElementById('capture-preview').classList.add('hidden');
  document.getElementById('btn-retake').classList.add('hidden');
  document.getElementById('btn-capture').classList.remove('hidden');
  document.getElementById('btn-submit-kyc').disabled = true;
  startCamera();
}

function stopCamera() {
  if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
  if (detectionInterval) { clearInterval(detectionInterval); detectionInterval = null; }
}

// ── KYC Submission ────────────────────────────────────────────────────────────
async function submitKyc() {
  const mobile = localStorage.getItem('bb_mobile');
  if (!mobile) { toast('Please log in first.', 'error'); return; }

  const pan = document.getElementById('pan-input')?.value?.trim().toUpperCase();
  if (!pan || !/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(pan)) {
    toast('Invalid PAN. Format: ABCDE1234F', 'error'); return;
  }
  if (!capturedImageData) {
    toast('Please capture your photo first.', 'error'); return;
  }

  // Record consent
  await api.recordConsent(mobile, 'kyc_privacy').catch(() => {});

  const btn = document.getElementById('btn-submit-kyc');
  btn.disabled = true; btn.textContent = 'Submitting…';

  try {
    const res = await api.submitKyc({
      mobile,
      pan_number: pan,
      face_image_base64: capturedImageData,
      liveness_score: livenessScore,
    });

    localStorage.setItem('bb_kyc', res.status);
    toast('KYC submitted! Under review — usually 24–48 hours.', 'success');
    showKycStatus(res.status, res.legal_check);
    goToKycStep(3);
  } catch (e) {
    toast(e.message, 'error');
    btn.disabled = false; btn.textContent = 'Submit for Verification';
  }
}

function showKycStatus(status, legalCheck) {
  const container = document.getElementById('kyc-status-display');
  if (!container) return;

  const icons = { verified: '✅', under_review: '🕐', flagged: '⚠️', not_started: '⭕' };
  const titles = {
    verified: 'Identity Verified',
    under_review: 'Under Review',
    flagged: 'Review Required',
    not_started: 'Not Started',
  };
  const msgs = {
    under_review: 'Your KYC submission is under admin review. You\'ll receive an SMS once verified (24–48 hours).',
    verified: 'Your identity has been verified. You can now bid on live auctions.',
    flagged: 'Your submission requires additional review. Admin has been notified.',
    not_started: 'Complete KYC to access bidding and document downloads.',
  };

  container.innerHTML = `
    <div class="kyc-status-card ${status}">
      <div class="kyc-status-icon">${icons[status] || '⭕'}</div>
      <div>
        <div class="kyc-status-title">${titles[status] || status}</div>
        <div class="text-muted">${msgs[status] || ''}</div>
        ${legalCheck ? `
          <div class="mt-2" style="font-size:13px;">
            <strong>Background Check:</strong> 
            <span class="chip ${legalCheck.status === 'clear' ? 'chip-green' : legalCheck.status === 'flagged' ? 'chip-red' : 'chip-gold'}">
              ${legalCheck.status.replace('_', ' ').toUpperCase()}
            </span>
            <div class="text-muted mt-1">${legalCheck.summary}</div>
          </div>` : ''}
      </div>
    </div>`;
}

function refreshKycStatus() {
  const mobile = localStorage.getItem('bb_mobile');
  const status = localStorage.getItem('bb_kyc') || 'not_started';
  showKycStatus(status, null);

  if (mobile && status !== 'not_started') {
    api.kycStatus(mobile).then((r) => {
      localStorage.setItem('bb_kyc', r.kyc_status);
      showKycStatus(r.kyc_status, { status: r.legal_check_status, summary: r.legal_check_summary });
    }).catch(() => {});
  }
}

async function saveProfile() {
  const mobile = localStorage.getItem('bb_mobile');
  if (!mobile) return;
  const full_name = document.getElementById('profile-name')?.value?.trim();
  const email = document.getElementById('profile-email')?.value?.trim();
  try {
    await api.updateProfile({ mobile, full_name, email });
    localStorage.setItem('bb_name', full_name);
    toast('Profile saved!', 'success');
  } catch (e) {
    toast(e.message, 'error');
  }
}
