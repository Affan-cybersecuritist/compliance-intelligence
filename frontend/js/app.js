/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — app.js
   Persistent Application Shell Router & Room Transition Manager
───────────────────────────────────────────────────────────── */

function initAppShell() {
  safeExec(initCursorSpotlight, 'initCursorSpotlight');
  safeExec(spawnParticles, 'spawnParticles');
  safeExec(attachTiltEffect, 'attachTiltEffect');
  safeExec(initAuthPage, 'initAuthPage');
  safeExec(initVerificationPage, 'initVerificationPage');
  safeExec(initDashboardPage, 'initDashboardPage');

  // Room navigation guards
  if (!window.AuthManager.isAuthenticated()) {
    showRoom('auth', true);
  } else if (!window.AuthManager.isFaceVerified()) {
    showRoom('face-verify', true);
  } else {
    showRoom('upload', true);
  }
}

function showRoom(roomName, immediate = false) {
  const sidebar = document.getElementById('sidebar');
  if (sidebar) {
    sidebar.style.display = (roomName === 'auth' || roomName === 'face-verify') ? 'none' : 'flex';
  }

  // Strictly turn camera ON only on face-verify room, turn camera OFF on any other room
  if (roomName === 'face-verify') {
    if (typeof window.startVerificationCamera === 'function') {
      window.startVerificationCamera();
    }
  } else {
    if (typeof window.stopVerificationCamera === 'function') {
      window.stopVerificationCamera();
    }
  }

  const currentView = document.querySelector('.view.active');
  const targetView = document.getElementById(`view-${roomName}`);

  if (!targetView) return;

  // Clicking a nav item again before the previous room transition finished
  // used to queue a second, overlapping GSAP timeline on the same elements.
  // The two timelines fight over the same inline styles/classes, and the
  // loser can leave a view stuck mid-fade — present in the DOM, but with
  // opacity/blur left at a transitional value and never marked '.active'
  // (or vice versa), which looks exactly like "the buttons don't work".
  // Killing any in-flight tweens on both views before starting a new one
  // guarantees every transition starts from a clean, fully-visible state.
  if (window.gsap) {
    window.gsap.killTweensOf([currentView, targetView].filter(Boolean));
    if (currentView) window.gsap.set(currentView, { clearProps: 'all' });
    window.gsap.set(targetView, { clearProps: 'all' });
  }

  if (immediate || !currentView || !window.gsap) {
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    targetView.classList.add('active');
    playMasterTimelineSequence(roomName);
    return;
  }

  if (currentView === targetView) return;

  // 3D Room-to-Room Z-Depth Transition (No page reloads, continuous Three.js environment)
  window.gsap.timeline({
    defaults: { ease: 'power3.inOut' }
  })
  .to(currentView, {
    z: -300,
    rotateX: 12,
    opacity: 0,
    filter: 'blur(8px)',
    duration: 0.35,
    onComplete: () => {
      currentView.classList.remove('active');
      window.gsap.set(currentView, { clearProps: 'all' });
    }
  })
  .fromTo(targetView,
    { z: 300, rotateX: -12, opacity: 0, filter: 'blur(8px)' },
    {
      z: 0,
      rotateX: 0,
      opacity: 1,
      filter: 'blur(0px)',
      duration: 0.45,
      onStart: () => {
        targetView.classList.add('active');
        playMasterTimelineSequence(roomName);
      },
      onComplete: () => {
        window.gsap.set(targetView, { clearProps: 'all' });
      }
    },
    '-=0.15'
  );
}

document.addEventListener('DOMContentLoaded', initAppShell);
window.showRoom = showRoom;
