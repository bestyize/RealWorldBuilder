import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { takeEmbeddedModel } from '../../src/embedded-data.js';
import { createTabletop, setTabletopParts } from './tabletop.js';
import { lightShell, shadeTableBounce, reflectWindow } from './studio-light.js';
import { createAnatomy } from './anatomy-view.js';
import anatomyUrl from './anatomy.glb';

const stage = document.querySelector('#stage');
const status = document.querySelector('#status');
const zoomIn = document.querySelector('#in');
const zoomOut = document.querySelector('#out');
const resetButton = document.querySelector('#reset');
const splitButton = document.querySelector('#explode-toggle');
const slider = document.querySelector('#explode-range');
const percentage = document.querySelector('#explode-value');
const labels = document.querySelector('#part-labels');

async function openEgg() {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0, 0);
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', '褐壳鸡蛋的三维模型。方向键旋转，加减键缩放，Home 键复位。');
  canvas.setAttribute('aria-describedby', 'gestures');
  stage.append(canvas);

  const loader = new GLTFLoader();
  const { scene: egg } = await loader.parseAsync(takeEmbeddedModel(), '');
  egg.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(egg, true);
  const size = bounds.getSize(new THREE.Vector3());
  const center = egg.getObjectByProperty('isMesh', true).getWorldPosition(new THREE.Vector3());
  const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  function finishMaterials(model) {
    const materials = new Set();
    model.traverse(mesh => {
      if (mesh.isMesh) for (const m of [].concat(mesh.material)) materials.add(m);
    });
    for (const material of materials) {
      shadeTableBounce(material, bounds.min.y);
      for (const map of [material.map, material.normalMap, material.roughnessMap]) {
        if (map) map.anisotropy = anisotropy;
      }
    }
  }
  finishMaterials(egg);

  const scene = new THREE.Scene();
  lightShell(scene, center);
  const tabletop = await createTabletop(bounds);
  scene.add(tabletop, egg);

  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, size.x * .01, size.x * 50);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.rotateSpeed = .78;
  controls.zoomSpeed = .84;
  controls.minZoom = .35;
  controls.maxZoom = 3.8;
  controls.target.copy(center);

  const homeDirection = new THREE.Vector3().setFromSphericalCoords(1,
    THREE.MathUtils.degToRad(77), THREE.MathUtils.degToRad(2.7));
  let anatomy, amount = 0, animation = 0, targetAmount = null, frame = 0;
  let width, height, portrait, closedHeight, openHeight, openOffsetY;
  const focus = new THREE.Vector3(), shift = new THREE.Vector3();
  function renderSoon() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      renderer.render(scene, camera);
      anatomy?.placeLabels(camera, width, height, portrait);
    });
  }
  function updateUI() {
    const open = (targetAmount ?? amount) > 0;
    const value = Math.round(amount * 100);
    splitButton.textContent = open ? '合拢' : '拆解';
    splitButton.setAttribute('aria-pressed', String(open));
    slider.value = String(value);
    slider.setAttribute('aria-valuetext', value === 0 ? '完整' : value === 100 ? '完全拆解' : value + '%');
    percentage.value = value + '%';
  }
  function positionModel() {
    const t = THREE.MathUtils.smoothstep(amount, 0, 1);
    egg.visible = amount === 0;
    anatomy?.arrange(amount, portrait);
    setTabletopParts(tabletop, t, anatomy?.pieces ?? []);

    focus.copy(center);
    focus.x += (portrait ? 0 : .002) * t;
    focus.y += (portrait ? .097 : .011) * t;
    shift.subVectors(focus, controls.target);
    camera.position.add(shift);
    controls.target.copy(focus);
    const span = THREE.MathUtils.lerp(closedHeight, openHeight, t);
    const halfWidth = span * width / height / 2;
    const x = THREE.MathUtils.lerp(.00365, portrait ? .011 : 0, t);
    const y = THREE.MathUtils.lerp(-.00148, openOffsetY, t);
    camera.left = -halfWidth + x;
    camera.right = halfWidth + x;
    camera.top = span / 2 + y;
    camera.bottom = -span / 2 + y;
    camera.updateProjectionMatrix();
    controls.update();
    renderSoon();
  }
  function setAmount(value) {
    amount = value;
    positionModel();
    updateUI();
  }
  function stopAnimation() {
    cancelAnimationFrame(animation);
    animation = 0;
    targetAmount = null;
  }
  function moveTo(target) {
    stopAnimation();
    const start = amount;
    if (start === target || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setAmount(target);
      return;
    }
    targetAmount = target;
    updateUI();
    const duration = 650 * Math.sqrt(Math.abs(target - start));
    const begin = performance.now();
    function step(now) {
      const progress = Math.min(1, (now - begin) / duration);
      if (progress < 1) animation = requestAnimationFrame(step);
      else stopAnimation();
      setAmount(THREE.MathUtils.lerp(start, target, progress));
    }
    animation = requestAnimationFrame(step);
  }
  function reset() {
    stopAnimation();
    setAmount(0);
    camera.position.copy(homeDirection).multiplyScalar(.31).add(center);
    camera.zoom = 1;
    camera.updateProjectionMatrix();
    controls.target.copy(center);
    controls.update();
    renderSoon();
  }
  function resize() {
    width = stage.clientWidth;
    height = stage.clientHeight;
    if (!width || !height) return;
    const aspect = width / height;
    portrait = width <= height;
    closedHeight = Math.max(.10724 / 1.5, size.x / (.78 * aspect));
    const top = document.querySelector('h1').getBoundingClientRect().bottom + 12;
    const bottom = document.querySelector('footer').getBoundingClientRect().top - 12;
    const available = Math.max(height * .44, bottom - top);
    openHeight = Math.max((portrait ? .239 : .078) * height / available,
      (portrait ? .102 : .259) / (.94 * aspect));
    openOffsetY = ((bottom + top) / (2 * height) - .5) * openHeight;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2, 2400 / Math.max(width, height)));
    renderer.setSize(width, height, false);
    positionModel();
  }
  resize();
  reset();
  new ResizeObserver(resize).observe(stage);
  controls.addEventListener('change', renderSoon);
  zoomIn.addEventListener('click', () => controls.dollyIn(.82));
  zoomOut.addEventListener('click', () => controls.dollyOut(.82));
  resetButton.addEventListener('click', reset);
  splitButton.addEventListener('click', () => moveTo((targetAmount ?? amount) > 0 ? 0 : 1));
  slider.addEventListener('input', () => {
    stopAnimation();
    setAmount(Number(slider.value) / 100);
  });
  canvas.addEventListener('dblclick', reset);
  canvas.addEventListener('keydown', event => {
    switch (event.key) {
      case 'ArrowLeft': controls.rotateLeft(.17); break;
      case 'ArrowRight': controls.rotateLeft(-.17); break;
      case 'ArrowUp': controls.rotateUp(.15); break;
      case 'ArrowDown': controls.rotateUp(-.15); break;
      case '=': case '+': controls.dollyIn(.82); break;
      case '-': controls.dollyOut(.82); break;
      case 'Home': reset(); break;
      default: return;
    }
    event.preventDefault();
  });
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    stopAnimation();
    controls.enabled = false;
    for (const input of [zoomIn, zoomOut, resetButton, splitButton, slider]) input.disabled = true;
    status.textContent = '图形连接已中断，请刷新页面重新打开模型。';
    status.hidden = false;
  });
  canvas.addEventListener('webglcontextrestored', () => location.reload());
  renderer.render(scene, camera);
  for (const button of [zoomIn, zoomOut, resetButton]) button.disabled = false;
  stage.dataset.ready = 'true';
  status.hidden = true;

  try {
    const { scene: parts } = await loader.loadAsync(anatomyUrl);
    finishMaterials(parts);
    reflectWindow(parts, renderer);
    anatomy = createAnatomy(parts, center, labels);
    scene.add(anatomy.group);
    if (!controls.enabled) return;
    splitButton.disabled = slider.disabled = false;
    const linkedAmount = () => location.hash === '#exploded' ? 1 : 0;
    setAmount(linkedAmount());
    window.addEventListener('hashchange', () => moveTo(linkedAmount()));
  } catch (error) {
    status.textContent = '内部结构载入失败，刷新可重试。';
    status.hidden = false;
    console.error(error);
  }
}

openEgg().catch(error => {
  status.textContent = '请用支持 WebGL 2 的浏览器打开模型。';
  console.error(error);
});
