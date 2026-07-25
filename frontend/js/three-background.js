/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — three-background.js
   Ultra-Clean, Vibrant & Symmetrically Arranged 3D WebGL Engine
   8 Distinct Luxury Color Palettes & Non-Cluttered Perimeter Framing
───────────────────────────────────────────────────────────── */

(function () {
  let scene, camera, renderer;
  let floatingNodes = [];
  let particleMesh = null;
  let lightViolet, lightCyan, lightRose, lightEmerald, lightGold;
  let mouseX = 0, mouseY = 0;
  let targetX = 0, targetY = 0;

  // ── 8 High-Vibrancy Luxury Color Palettes ──
  const COLOR_PALETTES = [
    { top: 0x8B5CF6, bottom: 0xEC4899, emissive: 0x6D28D9, name: 'Electric Violet & Magenta' },
    { top: 0xF59E0B, bottom: 0xEF4444, emissive: 0xB45309, name: 'Gold Champagne & Amber' },
    { top: 0x06B6D4, bottom: 0x38BDF8, emissive: 0x0284C7, name: 'Cyan Spark & Aqua' },
    { top: 0x10B981, bottom: 0x34D399, emissive: 0x047857, name: 'Emerald & Mint' },
    { top: 0x3B82F6, bottom: 0x6366F1, emissive: 0x1D4ED8, name: 'Sapphire & Indigo' },
    { top: 0xF43F5E, bottom: 0xA855F7, emissive: 0xBE123C, name: 'Rose Crimson & Purple' },
    { top: 0xFF7A00, bottom: 0xFFD600, emissive: 0xC2410C, name: 'Sunburst Orange & Gold' },
    { top: 0x00F0FF, bottom: 0x1D4ED8, emissive: 0x0369A1, name: 'Turquoise & Deep Ocean' },
  ];

  // Shared third stop for every gradient — the app's own "Highlight" token
  // (#E0F2FE). A straight two-color lerp is fairly low-contrast when the
  // two endpoints are close in tone; punching a bright band through the
  // middle of every shape gives each one a visible light-to-dark-to-light
  // sweep instead of a flat blend, regardless of which palette it's using.
  const GRADIENT_HIGHLIGHT = 0xE0F2FE;

  function paintGradient(geometry, colorTopHex, colorBottomHex, colorMidHex = GRADIENT_HIGHLIGHT) {
    geometry.computeBoundingBox();
    const { min, max } = geometry.boundingBox;
    const range = Math.max(max.y - min.y, 0.0001);
    const pos = geometry.attributes.position;
    const colors = new Float32Array(pos.count * 3);
    const top = new THREE.Color(colorTopHex);
    const mid = new THREE.Color(colorMidHex);
    const bottom = new THREE.Color(colorBottomHex);
    const c = new THREE.Color();
    for (let i = 0; i < pos.count; i++) {
      const t = (pos.getY(i) - min.y) / range;
      if (t < 0.5) {
        c.copy(bottom).lerp(mid, t / 0.5);
      } else {
        c.copy(mid).lerp(top, (t - 0.5) / 0.5);
      }
      colors[i * 3] = c.r;
      colors[i * 3 + 1] = c.g;
      colors[i * 3 + 2] = c.b;
    }
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  }

  function createGlassMaterial(palette) {
    return new THREE.MeshPhysicalMaterial({
      color: 0xffffff,
      vertexColors: true,
      metalness: 0.12,
      roughness: 0.1,
      clearcoat: 1.0,
      clearcoatRoughness: 0.04,
      transparent: true,
      opacity: 0.94,
      emissive: palette.emissive,
      emissiveIntensity: 0.25,
      reflectivity: 0.95,
      side: THREE.DoubleSide
    });
  }

  function createMetallicMaterial(colorHex = 0xf8fafc) {
    return new THREE.MeshStandardMaterial({
      color: colorHex,
      metalness: 0.9,
      roughness: 0.15,
      transparent: true,
      opacity: 0.95,
      side: THREE.DoubleSide
    });
  }

  function createRoundedRectGeometry(halfW, halfH, depth, radius) {
    const shape = new THREE.Shape();
    shape.moveTo(-halfW + radius, -halfH);
    shape.lineTo(halfW - radius, -halfH);
    shape.absarc(halfW - radius, -halfH + radius, radius, -Math.PI / 2, 0, false);
    shape.lineTo(halfW, halfH - radius);
    shape.absarc(halfW - radius, halfH - radius, radius, 0, Math.PI / 2, false);
    shape.lineTo(-halfW + radius, halfH);
    shape.absarc(-halfW + radius, halfH - radius, radius, Math.PI / 2, Math.PI, false);
    shape.lineTo(-halfW, -halfH + radius);
    shape.absarc(-halfW + radius, -halfH + radius, radius, Math.PI, Math.PI * 1.5, false);
    const geo = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: true, bevelThickness: 1.8, bevelSize: 1.4, bevelSegments: 5, curveSegments: 16 });
    geo.center();
    return geo;
  }

  function makeBar(from, to, thickness, overlap, palette) {
    const dx = to.x - from.x, dy = to.y - from.y;
    const len = Math.hypot(dx, dy) + overlap;
    const angle = Math.atan2(dy, dx);
    const geo = new THREE.CylinderGeometry(thickness / 2, thickness / 2, len, 24, 1);
    paintGradient(geo, palette.top, palette.bottom);
    const mat = createGlassMaterial(palette);
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set((from.x + to.x) / 2, (from.y + to.y) / 2, 0);
    mesh.rotation.z = angle - Math.PI / 2;
    return mesh;
  }

  function createShieldGroup(palette) {
    const w = 34, h = 44;
    const shape = new THREE.Shape();
    shape.moveTo(-w, h * 0.5);
    shape.bezierCurveTo(-w, h * 0.9, -w * 0.5, h, 0, h);
    shape.bezierCurveTo(w * 0.5, h, w, h * 0.9, w, h * 0.5);
    shape.lineTo(w, -h * 0.2);
    shape.bezierCurveTo(w, -h * 0.65, w * 0.4, -h * 0.9, 0, -h);
    shape.bezierCurveTo(-w * 0.4, -h * 0.9, -w, -h * 0.65, -w, -h * 0.2);
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, { depth: 14, bevelEnabled: true, bevelThickness: 3.5, bevelSize: 2.8, bevelSegments: 8, curveSegments: 32 });
    geo.center();
    paintGradient(geo, palette.top, palette.bottom);
    const mat = createGlassMaterial(palette);
    return new THREE.Mesh(geo, mat);
  }

  function createDocumentGroup(palette) {
    const w = 32, h = 42, fold = 13;
    const shape = new THREE.Shape();
    shape.moveTo(-w, h);
    shape.lineTo(w - fold, h);
    shape.lineTo(w, h - fold);
    shape.lineTo(w, -h);
    shape.lineTo(-w, -h);
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, { depth: 7, bevelEnabled: true, bevelThickness: 1.5, bevelSize: 1.2, bevelSegments: 4, curveSegments: 16 });
    geo.center();
    paintGradient(geo, palette.top, palette.bottom);
    const mat = createGlassMaterial(palette);
    return new THREE.Mesh(geo, mat);
  }

  function createLockGroup(palette) {
    const group = new THREE.Group();

    // Metallic shackle
    const shackleGeo = new THREE.TorusGeometry(16, 4.5, 20, 48, THREE.MathUtils.degToRad(220));
    const shackleMat = createMetallicMaterial(0xffffff);
    const shackle = new THREE.Mesh(shackleGeo, shackleMat);
    shackle.rotation.z = THREE.MathUtils.degToRad(-20);
    shackle.position.set(0, 12, 0);

    // Glass body with palette gradient
    const bodyGeo = createRoundedRectGeometry(19, 15, 20, 5);
    paintGradient(bodyGeo, palette.top, palette.bottom);
    const bodyMat = createGlassMaterial(palette);
    const body = new THREE.Mesh(bodyGeo, bodyMat);
    body.position.set(0, -9, 0);

    // Keyhole
    const keyholeGeo = new THREE.CylinderGeometry(3.2, 3.2, 22, 24);
    const keyholeMat = createMetallicMaterial(0x1e293b);
    const keyhole = new THREE.Mesh(keyholeGeo, keyholeMat);
    keyhole.rotation.x = Math.PI / 2;
    keyhole.position.set(0, -9, 0);

    group.add(shackle, body, keyhole);
    return group;
  }

  function createCheckmarkGroup(palette) {
    const V = { x: -6, y: -19 }, A = { x: -30, y: -1 }, B = { x: 36, y: 21 };
    const group = new THREE.Group();
    group.add(makeBar(V, A, 12, 6, palette));
    group.add(makeBar(V, B, 12, 6, palette));
    return group;
  }

  function createMagnifierGroup(palette) {
    const group = new THREE.Group();

    const ringGeo = new THREE.TorusGeometry(19, 4.5, 20, 48);
    paintGradient(ringGeo, palette.top, palette.bottom);
    const ringMat = createGlassMaterial(palette);
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.position.set(-4, 6, 0);

    const handle = makeBar({ x: 10, y: -12 }, { x: 26, y: -30 }, 7.5, 4, palette);
    group.add(ring, handle);
    return group;
  }

  function createBadgeGroup(palette) {
    const group = new THREE.Group();

    const medallionGeo = new THREE.CylinderGeometry(17, 17, 8, 8);
    paintGradient(medallionGeo, palette.top, palette.bottom);
    const medallionMat = createGlassMaterial(palette);
    const medallion = new THREE.Mesh(medallionGeo, medallionMat);
    medallion.rotation.x = Math.PI / 2;
    medallion.position.set(0, 8, 0);

    const ribbonGeo = createRoundedRectGeometry(3.8, 13, 3.8, 1.5);
    paintGradient(ribbonGeo, palette.bottom, palette.top);
    const ribbonMat = createGlassMaterial(palette);

    const ribbonL = new THREE.Mesh(ribbonGeo, ribbonMat);
    ribbonL.position.set(-6, -14, 0);
    ribbonL.rotation.z = 0.3;

    const ribbonR = new THREE.Mesh(ribbonGeo, ribbonMat);
    ribbonR.position.set(6, -14, 0);
    ribbonR.rotation.z = -0.3;

    group.add(medallion, ribbonL, ribbonR);
    return group;
  }

  function createHolographicParticles() {
    const count = 280;
    const geometry = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);

    const particleColors = [
      new THREE.Color(0x8B5CF6),
      new THREE.Color(0xF59E0B),
      new THREE.Color(0x06B6D4),
      new THREE.Color(0x10B981),
      new THREE.Color(0xF43F5E),
      new THREE.Color(0xFF7A00)
    ];

    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 2000;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 1500;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 800 - 100;

      const col = particleColors[i % particleColors.length];
      colors[i * 3] = col.r;
      colors[i * 3 + 1] = col.g;
      colors[i * 3 + 2] = col.b;
    }

    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));

    const material = new THREE.PointsMaterial({
      size: 4.0,
      vertexColors: true,
      transparent: true,
      opacity: 0.5,
      blending: THREE.AdditiveBlending
    });

    return new THREE.Points(geometry, material);
  }

  function calculateAnchorPositions() {
    const halfW = window.innerWidth / 2;
    const halfH = window.innerHeight / 2;

    // 10 Symmetrical Anchor Positions around outer screen perimeter (framing the central content card)
    return [
      { x: -halfW * 0.82, y:  halfH * 0.72, scale: 1.1,  creatorIdx: 0, paletteIdx: 0 }, // Top-Left: Shield (Electric Violet)
      { x:  halfW * 0.82, y:  halfH * 0.72, scale: 1.1,  creatorIdx: 1, paletteIdx: 1 }, // Top-Right: Padlock (Gold Amber)
      { x: -halfW * 0.85, y: -halfH * 0.65, scale: 1.05, creatorIdx: 4, paletteIdx: 2 }, // Bottom-Left: Magnifier (Cyan Aqua)
      { x:  halfW * 0.85, y: -halfH * 0.65, scale: 1.05, creatorIdx: 5, paletteIdx: 3 }, // Bottom-Right: Badge (Emerald Mint)
      { x: -halfW * 0.90, y:  halfH * 0.10, scale: 0.95, creatorIdx: 2, paletteIdx: 4 }, // Mid-Left Upper: Document (Sapphire)
      { x:  halfW * 0.90, y:  halfH * 0.10, scale: 0.95, creatorIdx: 3, paletteIdx: 5 }, // Mid-Right Upper: Checkmark (Rose Purple)
      { x: -halfW * 0.52, y:  halfH * 0.85, scale: 0.85, creatorIdx: 5, paletteIdx: 6 }, // Top-Center-Left: Badge (Sunburst Orange)
      { x:  halfW * 0.52, y:  halfH * 0.85, scale: 0.85, creatorIdx: 0, paletteIdx: 7 }, // Top-Center-Right: Shield (Turquoise)
      { x: -halfW * 0.55, y: -halfH * 0.82, scale: 0.85, creatorIdx: 1, paletteIdx: 0 }, // Bottom-Center-Left: Padlock (Violet)
      { x:  halfW * 0.55, y: -halfH * 0.82, scale: 0.85, creatorIdx: 4, paletteIdx: 1 }, // Bottom-Center-Right: Magnifier (Gold)
    ];
  }

  function initThree() {
    try {
      if (typeof THREE === 'undefined') return;
      const canvas = document.getElementById('bg-canvas-3d');
      if (!canvas) return;

      scene = new THREE.Scene();
      scene.fog = new THREE.FogExp2(0xF8FAFC, 0.00015);

      camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 1, 3000);
      camera.position.z = 700;

      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.setSize(window.innerWidth, window.innerHeight);

      // Lights
      const hemiLight = new THREE.HemisphereLight(0xffffff, 0xe0e7ff, 1.6);
      scene.add(hemiLight);

      const keyLight = new THREE.DirectionalLight(0xffffff, 1.3);
      keyLight.position.set(300, 600, 500);
      scene.add(keyLight);

      // 5 Orbiting Colored Point Lights
      lightViolet = new THREE.PointLight(0x8B5CF6, 2.2, 1600);
      lightViolet.position.set(500, 400, 300);
      scene.add(lightViolet);

      lightCyan = new THREE.PointLight(0x06B6D4, 2.0, 1600);
      lightCyan.position.set(-500, -350, 300);
      scene.add(lightCyan);

      lightRose = new THREE.PointLight(0xF43F5E, 1.8, 1400);
      lightRose.position.set(350, -400, 200);
      scene.add(lightRose);

      lightEmerald = new THREE.PointLight(0x10B981, 1.8, 1400);
      lightEmerald.position.set(-350, 400, 250);
      scene.add(lightEmerald);

      lightGold = new THREE.PointLight(0xF59E0B, 1.6, 1400);
      lightGold.position.set(0, 500, 200);
      scene.add(lightGold);

      // Particle Constellation
      particleMesh = createHolographicParticles();
      scene.add(particleMesh);

      // Model Creators
      const iconCreators = [
        (pal) => createShieldGroup(pal),
        (pal) => createLockGroup(pal),
        (pal) => createDocumentGroup(pal),
        (pal) => createCheckmarkGroup(pal),
        (pal) => createMagnifierGroup(pal),
        (pal) => createBadgeGroup(pal),
      ];

      // Spawn Clean Symmetrical Perimeter Layout
      const anchors = calculateAnchorPositions();
      floatingNodes = [];

      anchors.forEach((anchor, index) => {
        const creator = iconCreators[anchor.creatorIdx % iconCreators.length];
        const palette = COLOR_PALETTES[anchor.paletteIdx % COLOR_PALETTES.length];
        const mesh = creator(palette);

        mesh.position.set(anchor.x, anchor.y, -120);
        mesh.scale.setScalar(anchor.scale);

        // Keep icons upright facing the camera with slight pleasant tilt
        mesh.rotation.x = 0.20;
        mesh.rotation.y = (index % 2 === 0 ? 0.35 : -0.35);
        mesh.rotation.z = 0;

        mesh.userData = {
          anchorX: anchor.x,
          anchorY: anchor.y,
          rotSpeedY: (index % 2 === 0 ? 0.004 : -0.004),
          floatOffset: (index * Math.PI) / 5,
        };

        scene.add(mesh);
        floatingNodes.push(mesh);
      });

      document.addEventListener('mousemove', e => {
        mouseX = (e.clientX - (window.innerWidth / 2)) * 0.25;
        mouseY = (e.clientY - (window.innerHeight / 2)) * 0.25;
      });

      window.addEventListener('resize', () => {
        if (!camera || !renderer) return;
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(window.innerWidth, window.innerHeight);

        // Recalculate anchor positions on window resize
        const newAnchors = calculateAnchorPositions();
        floatingNodes.forEach((node, i) => {
          if (newAnchors[i]) {
            node.userData.anchorX = newAnchors[i].x;
            node.userData.anchorY = newAnchors[i].y;
          }
        });
      });

      animate();
    } catch (err) {
      console.warn('[Three.js] WebGL background skipped:', err);
    }
  }

  function animate() {
    requestAnimationFrame(animate);
    if (!renderer || !scene || !camera) return;

    targetX += (mouseX - targetX) * 0.04;
    targetY += (mouseY - targetY) * 0.04;

    camera.position.x += (targetX - camera.position.x) * 0.04;
    camera.position.y += (-targetY - camera.position.y) * 0.04;
    camera.lookAt(scene.position);

    const time = Date.now() * 0.001;

    // Orbit point lights gracefully
    if (lightViolet) {
      lightViolet.position.x = Math.cos(time * 0.3) * 600;
      lightViolet.position.y = Math.sin(time * 0.25) * 450;
    }
    if (lightCyan) {
      lightCyan.position.x = Math.sin(time * 0.25) * -600;
      lightCyan.position.y = Math.cos(time * 0.35) * -450;
    }
    if (lightRose) {
      lightRose.position.x = Math.cos(time * 0.4) * 450;
      lightRose.position.y = Math.sin(time * 0.3) * -500;
    }
    if (lightEmerald) {
      lightEmerald.position.x = Math.sin(time * 0.35) * -500;
      lightEmerald.position.y = Math.cos(time * 0.25) * 450;
    }
    if (lightGold) {
      lightGold.position.x = Math.sin(time * 0.2) * 300;
      lightGold.position.y = Math.cos(time * 0.3) * 500;
    }

    // Rotate particle halo
    if (particleMesh) {
      particleMesh.rotation.y = time * 0.01;
    }

    // Elegant Upright Floating Animation (No messy tumbling!)
    floatingNodes.forEach((mesh) => {
      // Gentle vertical spin only
      mesh.rotation.y += mesh.userData.rotSpeedY;
      
      // Smooth vertical floating bobbing
      mesh.position.y = mesh.userData.anchorY + Math.sin(time * 0.7 + mesh.userData.floatOffset) * 16;
      mesh.position.x = mesh.userData.anchorX + Math.cos(time * 0.5 + mesh.userData.floatOffset) * 8;
    });

    renderer.render(scene, camera);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initThree);
  } else {
    initThree();
  }
})();
