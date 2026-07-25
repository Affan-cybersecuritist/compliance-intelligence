/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — animations.js
   Master Cinematic 3D Orchestration & Motion Engine
   (Apple Vision Pro / JARVIS / Arc Browser / Linear Motion Architecture)
───────────────────────────────────────────────────────────── */

// 1. Global Cursor Spotlight & Depth Field Engine
function initCursorSpotlight() {
  let spotlight = document.querySelector('.cursor-spotlight');
  if (!spotlight) {
    spotlight = document.createElement('div');
    spotlight.className = 'cursor-spotlight';
    document.body.appendChild(spotlight);
  }

  document.addEventListener('mousemove', e => {
    document.documentElement.style.setProperty('--mouse-x', `${e.clientX}px`);
    document.documentElement.style.setProperty('--mouse-y', `${e.clientY}px`);
  });
}

// 2. Word-by-Word Typography Reveal Converter
function prepareWordReveals(selector) {
  const elements = document.querySelectorAll(selector);
  elements.forEach(el => {
    if (el.dataset.wordPrepared || el.children.length > 0) return;
    el.dataset.wordPrepared = 'true';
    const words = el.textContent.trim().split(/\s+/);
    el.innerHTML = words.map(w => `<span class="word-wrap"><span class="word">${w}</span></span>`).join(' ');
  });
}

// 3. Master 3D Assembly Sequence (1.5s ──► 1.8s Coordinated Build)
function playMasterTimelineSequence(pageType = 'login') {
  prepareWordReveals('.hero-title-anim, .hero-desc-anim, .hero');

  if (window.gsap) {
    const tl = window.gsap.timeline({ defaults: { ease: 'power3.out' } });

    // Stage 1 (0.0s): Background & Atmospheric Volumetric Fog Wakes Up
    tl.fromTo('#bg-canvas-3d, .aurora, .particle-field', 
      { opacity: 0, scale: 0.94 }, 
      { opacity: 1, scale: 1, duration: 0.5 }
    )

    // Stage 2 (0.2s): Sidebar Unfolds from 3D Z-Space
    .fromTo('#sidebar', 
      { x: -88, rotateY: -20, z: -200, opacity: 0 }, 
      { x: 0, rotateY: 0, z: 0, opacity: 1, duration: 0.55, ease: 'back.out(1.2)' }, 
      0.2
    )

    // Stage 3 (0.35s): Topbar & Header Drop from Above
    .fromTo('.sidebar-logo, .res-header, .eyebrow', 
      { y: -45, rotateX: -15, opacity: 0 }, 
      { y: 0, rotateX: 0, opacity: 1, duration: 0.5 }, 
      0.35
    )

    // Stage 4 (0.5s): Headline Word-by-Word Assembly in 3D Space
    .to('.word', {
      y: '0%',
      rotateX: 0,
      opacity: 1,
      filter: 'blur(0px)',
      duration: 0.65,
      stagger: 0.03
    }, 0.5)

    // Stage 5 (0.75s): Multi-Vector Card Entrances (Multi-Directional Converging Vectors)
    // Left Vector
    .fromTo('.security-features .feat-item:nth-child(1)', 
      { x: -70, z: -250, rotateY: 15, opacity: 0 }, 
      { x: 0, z: 0, rotateY: 0, opacity: 1, duration: 0.6, ease: 'back.out(1.4)' }, 
      0.75
    )
    .fromTo('.security-features .feat-item:nth-child(2)', 
      { x: -70, z: -250, rotateY: 15, opacity: 0 }, 
      { x: 0, z: 0, rotateY: 0, opacity: 1, duration: 0.6, ease: 'back.out(1.4)' }, 
      0.85
    )
    .fromTo('.security-features .feat-item:nth-child(3)', 
      { x: -70, z: -250, rotateY: 15, opacity: 0 }, 
      { x: 0, z: 0, rotateY: 0, opacity: 1, duration: 0.6, ease: 'back.out(1.4)' }, 
      0.95
    )

    // Right & Deep Z Vector (Auth Card / Face Card)
    .fromTo('#auth-card, #face-card', 
      { y: 70, z: -400, rotateX: 16, rotateY: -12, scale: 0.9, opacity: 0 }, 
      { y: 0, z: 0, rotateX: 0, rotateY: 0, scale: 1, opacity: 1, duration: 0.85, ease: 'back.out(1.3)' }, 
      0.80
    )

    // Bottom Vector (Dropzone & Options Cards)
    .fromTo('.dropzone, .opt-card', 
      { y: 60, z: -250, rotateX: -10, opacity: 0 }, 
      { y: 0, z: 0, rotateX: 0, opacity: 1, duration: 0.65, stagger: 0.07, ease: 'power2.out' }, 
      0.80
    )

    // Stage 6 (1.1s): Metric Cards & Counter Rolls
    .fromTo('.metric-card', 
      { y: 35, scale: 0.92, opacity: 0 }, 
      { y: 0, scale: 1, opacity: 1, duration: 0.55, stagger: 0.05, ease: 'back.out(1.3)' }, 
      1.10
    )

    // Stage 7 (1.35s): Tab Navigation & Control List Stagger
    .fromTo('.tab-nav, .control-card, .theme-row, .history-card', 
      { y: 20, opacity: 0 }, 
      { y: 0, opacity: 1, duration: 0.45, stagger: 0.035 }, 
      1.35
    )

    // Stage 8 (1.5s - 1.8s): Micro-Interactions & Number Counters
    .add(() => {
      animateNumberCounters();
    }, 1.50);

  } else if (window.anime) {
    window.anime({
      targets: '.word',
      translateY: ['100%', '0%'],
      opacity: [0, 1],
      delay: window.anime.stagger(30),
      duration: 650,
      easing: 'easeOutCubic'
    });
    window.anime({
      targets: '.feat-item, #auth-card, #face-card, .dropzone, .metric-card',
      translateY: [40, 0],
      opacity: [0, 1],
      delay: window.anime.stagger(70, { start: 300 }),
      duration: 750,
      easing: 'easeOutCubic'
    });
  }
}

// 4. 3D Tab Z-Swap Transition (Fast 350ms 3D Z-Space Shift)
function switchTab3D(oldPaneId, newPaneId) {
  const oldPane = document.getElementById(`tab-${oldPaneId}`);
  const newPane = document.getElementById(`tab-${newPaneId}`);

  // Same race as showRoom(): clicking tabs faster than the 350ms transition
  // can leave a pane stuck between states. Clear any in-flight tweens first.
  if (window.gsap) {
    window.gsap.killTweensOf([oldPane, newPane].filter(Boolean));
    if (oldPane) window.gsap.set(oldPane, { clearProps: 'all' });
    if (newPane) window.gsap.set(newPane, { clearProps: 'all' });
  }

  if (oldPane && window.gsap) {
    window.gsap.to(oldPane, {
      z: -140,
      filter: 'blur(8px)',
      opacity: 0,
      duration: 0.22,
      onComplete: () => {
        oldPane.classList.remove('active');
        if (newPane) {
          newPane.classList.add('active');
          window.gsap.fromTo(newPane, { z: 140, filter: 'blur(8px)', opacity: 0 }, { z: 0, filter: 'blur(0px)', opacity: 1, duration: 0.30, ease: 'power3.out' });
        }
      }
    });
  } else {
    if (oldPane) oldPane.classList.remove('active');
    if (newPane) newPane.classList.add('active');
  }
}

// 5. Interactive 3D Card Tilt with Specular Glass Reflection
//
// Cards are re-queried every time a room/tab re-renders (new analysis, new
// history load, etc.) — attachTiltEffect() gets called a lot over a session.
// It used to add a brand-new `document` 'mousemove' listener on every call
// and never remove the old ones, so listeners piled up forever: after a few
// analyses/history views the page was running dozens of duplicate
// getBoundingClientRect() passes over every card on every single mouse
// pixel movement, which is exactly what made the UI feel like it got
// laggier the longer a session went on. Fixed by keeping exactly one
// listener for the app's lifetime and just refreshing which cards it tracks,
// plus coalescing work to one pass per animation frame instead of one pass
// per raw mousemove event.
//
// `.control-card` is deliberately excluded — a full analysis renders 100+
// of them, and per-card tilt math on every mousemove for that many elements
// is the single biggest source of jank; the hover lift/shadow in
// dashboard.css already gives those cards feedback without JS.
let _tiltCards = [];
let _tiltMouseX = 0, _tiltMouseY = 0, _tiltFrameQueued = false;

function attachTiltEffect() {
  _tiltCards = document.querySelectorAll('.auth-card, .face-card, .dropzone, .opt-card, .history-card, .metric-card');
}

function _runTiltFrame() {
  _tiltFrameQueued = false;
  _tiltCards.forEach(card => {
    const rect = card.getBoundingClientRect();
    const cardX = rect.left + rect.width / 2;
    const cardY = rect.top + rect.height / 2;
    const diffX = (_tiltMouseX - cardX) / (rect.width / 2);
    const diffY = (_tiltMouseY - cardY) / (rect.height / 2);

    if (Math.abs(diffX) <= 1.3 && Math.abs(diffY) <= 1.3) {
      const tiltX = (diffY * -6).toFixed(2);
      const tiltY = (diffX * 6).toFixed(2);
      card.style.transform = `perspective(1000px) rotateX(${tiltX}deg) rotateY(${tiltY}deg) translateZ(4px)`;
      card.style.boxShadow = `0 20px 40px rgba(15,23,42,0.12), ${-diffX * 10}px ${-diffY * 10}px 30px rgba(59,130,246,0.08)`;
    } else {
      card.style.transform = '';
      card.style.boxShadow = '';
    }
  });
}

document.addEventListener('mousemove', e => {
  if (!_tiltCards.length) return;
  _tiltMouseX = e.clientX;
  _tiltMouseY = e.clientY;
  if (!_tiltFrameQueued) {
    _tiltFrameQueued = true;
    requestAnimationFrame(_runTiltFrame);
  }
});

// 6. Particle Constellation
function spawnParticles(count = 26) {
  const field = document.getElementById('particle-field');
  if (!field) return;
  field.innerHTML = '';
  for (let i = 0; i < count; i++) {
    const p = document.createElement('div');
    p.className = 'particle';
    const sz = Math.random() * 4 + 2;
    p.style.width = `${sz}px`;
    p.style.height = `${sz}px`;
    p.style.left = `${Math.random() * 100}%`;
    p.style.animationDuration = `${Math.random() * 14 + 10}s`;
    p.style.animationDelay = `${Math.random() * 8}s`;
    p.style.setProperty('--drift', `${(Math.random() - 0.5) * 80}px`);
    field.appendChild(p);
  }
}

// 7. Number Counter Roll Animation
function animateNumberCounters() {
  const elements = document.querySelectorAll('.metric-val');
  elements.forEach(el => {
    const targetText = el.textContent.trim();
    const match = targetText.match(/^(\d+(?:\.\d+)?)(.*)$/);
    if (!match) return;
    const num = parseFloat(match[1]);
    const suffix = match[2] || '';

    let current = 0;
    const startTime = Date.now();
    const duration = 1000;

    const update = () => {
      const elapsed = Date.now() - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const ease = 1 - Math.pow(1 - progress, 3);
      current = num * ease;
      el.textContent = `${Math.round(current)}${suffix}`;
      if (progress < 1) requestAnimationFrame(update);
    };
    requestAnimationFrame(update);
  });
}

window.initCursorSpotlight = initCursorSpotlight;
window.playMasterTimelineSequence = playMasterTimelineSequence;
window.switchTab3D = switchTab3D;
window.attachTiltEffect = attachTiltEffect;
window.spawnParticles = spawnParticles;
window.animateNumberCounters = animateNumberCounters;
