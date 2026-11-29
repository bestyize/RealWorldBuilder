import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { takeEmbeddedModel } from '../../src/embedded-data.js';
import { createTabletop } from './tabletop.js';
import { lightShell, shadeTableBounce } from './studio-light.js';

const stage = document.querySelector('#stage');
const status = document.querySelector('#status');
const zoomIn = document.querySelector('#in');
const zoomOut = document.querySelector('#out');
const resetButton = document.querySelector('#reset');

async function openEgg() {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0, 0);
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', '褐壳鸡蛋的三维模型。方向键旋转，加减键缩放，Home 键复位。');
  canvas.setAttribute('aria-describedby', 'gestures');
  stage.append(canvas);

  const { scene: egg } = await new GLTFLoader().parseAsync(takeEmbeddedModel(), '');
  egg.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(egg, true);
  const size = bounds.getSize(new THREE.Vector3());
  const center = egg.getObjectByProperty('isMesh', true).getWorldPosition(new THREE.Vector3());
  const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  egg.traverse(mesh => {
    if (!mesh.isMesh) return;
    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const material of materials) {
      shadeTableBounce(material, bounds.min.y);
      for (const map of [material.map, material.normalMap, material.roughnessMap]) {
        if (map) map.anisotropy = anisotropy;
      }
    }
  });

  const scene = new THREE.Scene();
  lightShell(scene, center);
  scene.add(await createTabletop(bounds), egg);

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
  let frame = 0;
  function renderSoon() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      renderer.render(scene, camera);
    });
  }
  function reset() {
    camera.position.copy(homeDirection).multiplyScalar(.31).add(center);
    camera.zoom = 1;
    camera.updateProjectionMatrix();
    controls.target.copy(center);
    controls.update();
    renderSoon();
  }
  function resize() {
    const { clientWidth: width, clientHeight: height } = stage;
    if (!width || !height) return;
    const aspect = width / height;
    // Match the reference frame at 3:2; leave room around the shell on a phone.
    const halfHeight = Math.max(.10724 / 1.5, size.x / (.78 * aspect)) / 2;
    camera.left = -halfHeight * aspect + .00365;
    camera.right = halfHeight * aspect + .00365;
    camera.top = halfHeight - .00148;
    camera.bottom = -halfHeight - .00148;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2, 2400 / Math.max(width, height)));
    renderer.setSize(width, height, false);
    renderSoon();
  }
  resize();
  reset();
  new ResizeObserver(resize).observe(stage);
  controls.addEventListener('change', renderSoon);
  zoomIn.addEventListener('click', () => controls.dollyIn(.82));
  zoomOut.addEventListener('click', () => controls.dollyOut(.82));
  resetButton.addEventListener('click', reset);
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
    controls.enabled = false;
    for (const button of [zoomIn, zoomOut, resetButton]) button.disabled = true;
    status.textContent = '图形连接已中断，请刷新页面重新打开模型。';
    status.hidden = false;
  });
  canvas.addEventListener('webglcontextrestored', () => location.reload());
  renderer.render(scene, camera);
  for (const button of [zoomIn, zoomOut, resetButton]) button.disabled = false;
  stage.dataset.ready = 'true';
  status.hidden = true;
}

openEgg().catch(error => {
  status.textContent = '请用支持 WebGL 2 的浏览器打开模型。';
  console.error(error);
});
