import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { takeEmbeddedModel } from '../../src/embedded-data.js';
import { createTankEnvironment } from '../../src/environment.js';

const stage = document.querySelector('#stage');
const status = document.querySelector('#status');
const buttons = [...document.querySelectorAll('[data-view]')];
const swim = document.querySelector('#swim');

async function start() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setClearColor(0, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.30;
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', '雷龙鱼三维模型。方向键旋转，加减键缩放，Home 键返回照片视角。');
  stage.prepend(canvas);

  const { scene: fish, animations } = await new GLTFLoader().parseAsync(takeEmbeddedModel(), '');
  const scene = new THREE.Scene();
  const studio = new THREE.Group();
  studio.add(fish);
  scene.add(studio);
  scene.environment = createTankEnvironment(renderer);
  scene.environmentIntensity = .42;
  studio.add(new THREE.HemisphereLight(0xfffffc, 0xd6e0e6, 1.40));
  for (const [position, color, power] of [
    [[.55, 1.20, -2.6], 0xfffaf6, 1.28],
    [[-.75, .72, 1.6], 0xf0f8ff, 1.47],
    [[-.70, -.74, -.90], 0xe6f2fb, .36],
  ]) {
    const light = new THREE.DirectionalLight(color, power);
    light.position.set(...position);
    studio.add(light);
  }

  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .01, 10);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.minZoom = .55;
  controls.maxZoom = 4.5;
  controls.rotateSpeed = .76;
  const views = {
    side: new THREE.Vector3(0, 0, -1),
    oblique: new THREE.Vector3(.66, .32, -1).normalize(),
    front: new THREE.Vector3(1, 0, -.00001).normalize(),
    top: new THREE.Vector3(0, 1, -.00001).normalize(),
    reverse: new THREE.Vector3(0, 0, 1),
  };
  const facing = new THREE.Vector3();
  const dash = new THREE.Vector3();
  function direction(view) {
    return dash.copy(views[view]).applyQuaternion(studio.quaternion);
  }
  function render() {
    renderer.render(scene, camera);
  }
  function markView() {
    facing.copy(camera.position).sub(controls.target).normalize();
    for (const b of buttons) {
      b.setAttribute('aria-pressed', String(facing.dot(direction(b.dataset.view)) > .99995));
    }
    render();
  }
  function showView(view) {
    camera.position.copy(direction(view)).multiplyScalar(1.8);
    camera.zoom = 1;
    camera.updateProjectionMatrix();
    controls.update();
    markView();
  }
  let upright;
  function resize() {
    const { clientWidth: width, clientHeight: height } = stage;
    if (!width || !height) return;
    const aspect = width / height;
    const vertical = aspect < .83;
    const span = vertical ? Math.max(1.12, .41 / aspect) : Math.max(.407, 1.12 / aspect);
    camera.left = -span * aspect / 2;
    camera.right = -camera.left;
    camera.top = span / 2;
    camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2, 2700 / Math.max(width, height)));
    renderer.setSize(width, height, false);
    if (vertical !== upright) {
      const turn = vertical ? Math.PI / 2 : 0;
      const delta = turn - studio.rotation.z;
      studio.rotation.z = turn;
      if (upright === undefined) {
        camera.position.copy(direction('side')).multiplyScalar(1.8);
      } else {
        camera.position.applyAxisAngle(new THREE.Vector3(0, 0, 1), delta);
      }
      upright = vertical;
      controls.update();
    }
    markView();
  }
  controls.addEventListener('change', markView);
  new ResizeObserver(resize).observe(stage);
  resize();
  for (const b of buttons) {
    b.disabled = false;
    b.addEventListener('click', () => showView(b.dataset.view));
  }

  canvas.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const key = event.key;
    switch (key) {
      case 'ArrowLeft': controls.rotateLeft(.13); break;
      case 'ArrowRight': controls.rotateLeft(-.13); break;
      case 'ArrowUp': controls.rotateUp(.13); break;
      case 'ArrowDown': controls.rotateUp(-.13); break;
      case '+': case '=': controls.dollyIn(.85); break;
      case '-': controls.dollyOut(.85); break;
      case 'Home': showView('side'); break;
      default: return;
    }
    event.preventDefault();
  });
  if (animations.length) {
    const mixer = new THREE.AnimationMixer(fish);
    mixer.clipAction(animations[0]).play();
    let moving = false;
    let last = null;
    function tick(now) {
      if (last !== null) mixer.update(Math.min(.1, (now - last) / 1000));
      last = now;
      render();
    }
    function schedule() {
      last = null;
      renderer.setAnimationLoop(moving && !document.hidden ? tick : null);
    }
    swim.disabled = false;
    swim.addEventListener('click', () => {
      moving = !moving;
      swim.setAttribute('aria-pressed', String(moving));
      swim.textContent = moving ? '暂停游动' : '播放游动';
      schedule();
    });
    document.addEventListener('visibilitychange', schedule);
  }
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    renderer.setAnimationLoop(null);
    status.textContent = '图形连接已中断，刷新可重新打开模型。';
    status.hidden = false;
  });
  canvas.addEventListener('webglcontextrestored', () => location.reload());
  stage.dataset.ready = 'true';
  status.hidden = true;
}

start().catch(error => {
  status.textContent = '模型载入失败。请用支持 WebGL 2 的浏览器打开。';
  console.error(error);
});
