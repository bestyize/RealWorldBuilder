import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { takeEmbeddedModel } from '../../src/embedded-data.js';
import { createTankEnvironment } from '../../src/environment.js';
import { createSwimRoute } from '../swim-route.js';
import { createSnakeheadSwimmer } from './swim.js';

const stage = document.querySelector('#stage');
const status = document.querySelector('#status');
const buttons = [...document.querySelectorAll('[data-view]')];
const swim = document.querySelector('#swim');
const cruise = document.querySelector('#cruise');
const timeline = document.querySelector('#timeline');
const scrubber = document.querySelector('#cruise-time');
const timeLabel = timeline.querySelector('output');

// Two broad, oppositely banked turns, with the crossing at different depths.
const waypoints = Array.from({ length: 32 }, (_, i) => {
  const theta = 2 * Math.PI * i / 32;
  const c = Math.cos(theta);
  const x = 2.20 * Math.sin(theta) / (1 + c * c);
  return [x, .105 * c + .035 * Math.sin(2 * theta), x * c];
});
const route = createSwimRoute(waypoints);
const routePoints = waypoints.map(p => new THREE.Vector3(...p));

async function start() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setClearColor(0, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.30;
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', '雷龙鱼三维模型。方向键旋转，加减键缩放，Home 键复位。');
  stage.prepend(canvas);

  const { scene: fish, animations } = await new GLTFLoader().parseAsync(takeEmbeddedModel(), '');
  const motion = createSnakeheadSwimmer(fish, animations, route);
  const scene = new THREE.Scene();
  const studio = new THREE.Group();
  studio.add(motion.object);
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
  camera.position.set(0, 0, -1.8);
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
  const overview = new THREE.Vector3(.38, .46, -1).normalize();
  const screenRight = new THREE.Vector3();
  const screenUp = new THREE.Vector3();
  const cameraShift = new THREE.Vector3();
  const screenNormal = new THREE.Vector3(0, 0, 1);
  const study = { direction: views.side.clone(), zoom: 1, time: 0, playing: false };
  let cruising = false;
  let playing = false;
  let time = 0;
  let last = null;
  let aspect = 1;

  function followAmount() {
    return aspect < .83 ? .78 : .63;
  }
  function followFish() {
    cameraShift.copy(motion.object.position).multiplyScalar(followAmount()).sub(controls.target);
    camera.position.add(cameraShift);
    controls.target.add(cameraShift);
  }
  function routeExtent(axis) {
    let excursion = 0;
    for (const point of routePoints) excursion = Math.max(excursion, Math.abs(axis.dot(point)));
    const horizontal = Math.hypot(axis.x, axis.z);
    // Fit the unfollowed part of the route plus the turning fish in body lengths.
    return (1 - followAmount()) * (excursion + .37) + .54 * horizontal + .20 * Math.abs(axis.y);
  }
  function fitCamera() {
    let span;
    if (cruising) {
      screenRight.set(1, 0, 0).applyQuaternion(camera.quaternion);
      screenUp.set(0, 1, 0).applyQuaternion(camera.quaternion);
      span = 2.1 * Math.max(routeExtent(screenRight) / aspect, routeExtent(screenUp));
    } else {
      span = aspect < .83 ? Math.max(1.12, .41 / aspect) : Math.max(.407, 1.12 / aspect);
    }
    camera.left = -span * aspect / 2;
    camera.right = -camera.left;
    camera.top = span / 2;
    camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
  }
  function direction(view) {
    return dash.copy(views[view]).applyQuaternion(studio.quaternion);
  }
  function render() {
    renderer.render(scene, camera);
  }
  function markView() {
    fitCamera();
    facing.copy(camera.position).sub(controls.target).normalize();
    for (const b of buttons) {
      b.setAttribute('aria-pressed', String(facing.dot(direction(b.dataset.view)) > .99995));
    }
    render();
  }
  function showView(view) {
    const look = cruising ? overview : direction(view);
    camera.position.copy(controls.target).addScaledVector(look, cruising ? 3.8 : 1.8);
    camera.zoom = 1;
    camera.updateProjectionMatrix();
    controls.update();
    markView();
  }
  function resize() {
    const { clientWidth: width, clientHeight: height } = stage;
    if (!width || !height) return;
    aspect = width / height;
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2, 2700 / Math.max(width, height)));
    renderer.setSize(width, height, false);
    const turn = !cruising && aspect < .83 ? Math.PI / 2 : 0;
    if (turn !== studio.rotation.z) {
      camera.position.sub(controls.target).applyAxisAngle(screenNormal, turn - studio.rotation.z).add(controls.target);
      studio.rotation.z = turn;
    }
    if (cruising) followFish();
    controls.update();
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
  function drawPose() {
    motion.update(time, cruising);
    if (cruising) {
      followFish();
      scrubber.value = time;
      timeLabel.value = `${time.toFixed(1)} / ${motion.duration} 秒`;
    }
    render();
  }
  function tick(now) {
    const duration = cruising ? motion.duration : motion.gentleDuration;
    if (last !== null) time = (time + (now - last) / 1000) % duration;
    last = now;
    drawPose();
  }
  function schedule() {
    last = null;
    renderer.setAnimationLoop(playing && !document.hidden ? tick : null);
    swim.setAttribute('aria-pressed', String(playing));
    swim.textContent = cruising ? (playing ? '暂停巡游' : '继续巡游') : (playing ? '暂停游动' : '播放游动');
  }
  function setCruising(next) {
    if (next === cruising || (next && !motion.duration)) return;
    if (next) {
      study.direction.copy(camera.position).sub(controls.target).normalize().applyAxisAngle(screenNormal, -studio.rotation.z);
      study.zoom = camera.zoom;
      study.time = time;
      study.playing = playing;
    }
    cruising = next;
    time = next ? 0 : study.time;
    playing = next || study.playing;
    controls.target.set(0, 0, 0);
    studio.rotation.z = !next && aspect < .83 ? Math.PI / 2 : 0;
    camera.position.copy(next ? overview : study.direction).applyQuaternion(studio.quaternion).multiplyScalar(next ? 3.8 : 1.8);
    camera.zoom = next ? 1 : study.zoom;
    document.querySelector('nav').hidden = next;
    timeline.hidden = !next;
    cruise.setAttribute('aria-pressed', String(next));
    cruise.textContent = next ? '返回模型' : '开始巡游';
    controls.update();
    drawPose();
    markView();
    schedule();
  }
  swim.disabled = !motion.gentleDuration;
  cruise.disabled = !motion.duration;
  scrubber.max = motion.duration;
  swim.addEventListener('click', () => {
    playing = !playing;
    schedule();
  });
  cruise.addEventListener('click', () => {
    setCruising(!cruising);
    if (cruising || location.hash === '#cruise') {
      const url = new URL(location.href);
      url.hash = cruising ? 'cruise' : '';
      history.replaceState(null, '', url);
    }
  });
  scrubber.addEventListener('input', () => {
    playing = false;
    time = scrubber.valueAsNumber;
    schedule();
    drawPose();
  });
  document.addEventListener('visibilitychange', schedule);
  window.addEventListener('hashchange', () => setCruising(location.hash === '#cruise'));
  motion.update(0, false);
  if (location.hash === '#cruise') setCruising(true);
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    playing = false;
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
