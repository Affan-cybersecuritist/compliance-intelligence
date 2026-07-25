/**
 * Futuristic Three.js WebGL 3D Background Engine & Interactive Particle Constellation.
 */

(function () {
  let scene, camera, renderer;
  let particlesMesh, floatingNodes = [];
  let mouseX = 0, mouseY = 0;
  let targetX = 0, targetY = 0;

  const windowHalfX = window.innerWidth / 2;
  const windowHalfY = window.innerHeight / 2;

  function initThree() {
    if (typeof THREE === 'undefined') return;
    const canvas = document.getElementById('bg-canvas-3d');
    if (!canvas) return;

    // 1. Scene setup
    scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x060814, 0.0015);

    // 2. Camera setup
    camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 1, 3000);
    camera.position.z = 800;

    // 3. Renderer setup
    renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);

    // 4. Lights
    const ambientLight = new THREE.AmbientLight(0x404060, 1.5);
    scene.add(ambientLight);

    const pointLight1 = new THREE.PointLight(0x5B4FE8, 2, 1200);
    pointLight1.position.set(300, 400, 200);
    scene.add(pointLight1);

    const pointLight2 = new THREE.PointLight(0x00F0FF, 1.8, 1200);
    pointLight2.position.set(-400, -300, 100);
    scene.add(pointLight2);

    const pointLight3 = new THREE.PointLight(0xF59E0B, 1.2, 1000);
    pointLight3.position.set(0, 500, -200);
    scene.add(pointLight3);

    // 5. 3D Floating Geometry Nodes (Polyhedrons & Cyber Rings)
    const materials = [
      new THREE.MeshStandardMaterial({ color: 0x5B4FE8, wireframe: true, transparent: true, opacity: 0.25 }),
      new THREE.MeshStandardMaterial({ color: 0x00F0FF, wireframe: true, transparent: true, opacity: 0.20 }),
      new THREE.MeshStandardMaterial({ color: 0xF59E0B, wireframe: true, transparent: true, opacity: 0.18 }),
      new THREE.MeshStandardMaterial({ color: 0x12B886, wireframe: true, transparent: true, opacity: 0.22 }),
    ];

    const geometries = [
      new THREE.IcosahedronGeometry(75, 1),
      new THREE.TorusKnotGeometry(50, 14, 100, 16),
      new THREE.OctahedronGeometry(65, 0),
      new THREE.DodecahedronGeometry(60, 0),
      new THREE.RingGeometry(80, 85, 32),
    ];

    for (let i = 0; i < 16; i++) {
      const geo = geometries[i % geometries.length];
      const mat = materials[i % materials.length];
      const mesh = new THREE.Mesh(geo, mat);

      mesh.position.x = (Math.random() - 0.5) * 1600;
      mesh.position.y = (Math.random() - 0.5) * 1200;
      mesh.position.z = (Math.random() - 0.5) * 1000 - 100;

      mesh.rotation.x = Math.random() * Math.PI;
      mesh.rotation.y = Math.random() * Math.PI;

      mesh.userData = {
        rotSpeedX: (Math.random() - 0.5) * 0.006,
        rotSpeedY: (Math.random() - 0.5) * 0.006,
        floatSpeed: Math.random() * 0.002 + 0.001,
        floatOffset: Math.random() * Math.PI * 2,
        initialY: mesh.position.y
      };

      scene.add(mesh);
      floatingNodes.push(mesh);
    }

    // 6. Interactive Particle Galaxy
    const particleCount = 1800;
    const geometry = new THREE.BufferGeometry();
    const positions = new Float32Array(particleCount * 3);
    const colors = new Float32Array(particleCount * 3);

    const colorChoices = [
      new THREE.Color(0x5B4FE8),
      new THREE.Color(0x00F0FF),
      new THREE.Color(0x9B51E0),
      new THREE.Color(0xFFFFFF)
    ];

    for (let i = 0; i < particleCount * 3; i += 3) {
      positions[i] = (Math.random() - 0.5) * 2200;
      positions[i + 1] = (Math.random() - 0.5) * 1800;
      positions[i + 2] = (Math.random() - 0.5) * 1400;

      const c = colorChoices[Math.floor(Math.random() * colorChoices.length)];
      colors[i] = c.r;
      colors[i + 1] = c.g;
      colors[i + 2] = c.b;
    }

    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));

    const pMaterial = new THREE.PointsMaterial({
      size: 3,
      vertexColors: true,
      transparent: true,
      opacity: 0.65,
      blending: THREE.AdditiveBlending
    });

    particlesMesh = new THREE.Points(geometry, pMaterial);
    scene.add(particlesMesh);

    // 7. Event Listeners
    document.addEventListener('mousemove', onDocumentMouseMove, false);
    window.addEventListener('resize', onWindowResize, false);

    animate();
  }

  function onDocumentMouseMove(event) {
    mouseX = (event.clientX - windowHalfX) * 0.4;
    mouseY = (event.clientY - windowHalfY) * 0.4;
  }

  function onWindowResize() {
    if (!camera || !renderer) return;
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  }

  function animate() {
    requestAnimationFrame(animate);

    targetX += (mouseX - targetX) * 0.03;
    targetY += (mouseY - targetY) * 0.03;

    camera.position.x += (targetX - camera.position.x) * 0.05;
    camera.position.y += (-targetY - camera.position.y) * 0.05;
    camera.lookAt(scene.position);

    // Rotate 3D Floating Geometry Nodes
    const time = Date.now() * 0.001;
    floatingNodes.forEach(node => {
      node.rotation.x += node.userData.rotSpeedX;
      node.rotation.y += node.userData.rotSpeedY;
      node.position.y = node.userData.initialY + Math.sin(time + node.userData.floatOffset) * 20;
    });

    if (particlesMesh) {
      particlesMesh.rotation.y = time * 0.02;
    }

    renderer.render(scene, camera);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initThree);
  } else {
    initThree();
  }
})();
