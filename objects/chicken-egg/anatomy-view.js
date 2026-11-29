import * as THREE from 'three';

// Centers in metres from the intact egg's origin. The upright layout leaves
// room to read the same five pieces on a narrow screen.
const layout = [
  { name: 'ShellBlunt', across: [-.101, .012, 0], upright: [-.006, .193, 0], turn: [-.08, -.76, .18], delay: 0 },
  { name: 'Membrane',   across: [-.054, .012, 0], upright: [.002, .146, 0],  turn: [.14, -.65, .12], delay: .07 },
  { name: 'Albumen',    across: [0, .010, 0],     upright: [-.004, .097, 0], turn: [.04, -.12, .13], delay: .13 },
  { name: 'Yolk',       across: [.055, .009, 0],  upright: [.002, .051, 0],  turn: [0, .12, -.07], delay: .13 },
  { name: 'ShellTip',   across: [.106, .012, 0],  upright: [.004, .008, 0],  turn: [.10, .25, -.16], delay: 0 },
];

export function createAnatomy(model, origin, labelLayer) {
  const group = new THREE.Group();
  const box = new THREE.Box3();
  model.updateMatrixWorld(true);
  const pieces = layout.map(({ name, across, upright, turn, delay }) => {
    const node = model.getObjectByName(name);
    if (!node) throw new Error('Missing egg part ' + name);
    const pivot = new THREE.Group();
    const home = box.setFromObject(node, true).getCenter(new THREE.Vector3());
    group.add(pivot);
    pivot.position.copy(home);
    pivot.attach(node);
    return {
      pivot, home, delay,
      across: new THREE.Vector3(...across).add(origin),
      upright: new THREE.Vector3(...upright).add(origin),
      turn: new THREE.Quaternion().setFromEuler(new THREE.Euler(...turn, 'YXZ')),
      center: new THREE.Vector3(), size: new THREE.Vector3(),
      label: labelLayer.querySelector('[data-part="' + name + '"]'),
    };
  });
  group.visible = false;

  function arrange(amount, portrait) {
    group.visible = amount > 0;
    labelLayer.hidden = amount < .68;
    if (!group.visible) return;
    for (const piece of pieces) {
      const step = THREE.MathUtils.smoothstep(amount, piece.delay, 1);
      piece.pivot.position.lerpVectors(piece.home, portrait ? piece.upright : piece.across, step);
      piece.pivot.quaternion.identity().slerp(piece.turn, step);
      box.setFromObject(piece.pivot, true);
      box.getCenter(piece.center);
      box.getSize(piece.size);
    }
  }

  const projected = new THREE.Vector3();
  const screenAxis = new THREE.Vector3();
  function placeLabels(camera, width, height, portrait) {
    if (labelLayer.hidden) return;
    const scale = height * camera.zoom / (camera.top - camera.bottom);
    screenAxis.setFromMatrixColumn(camera.matrixWorld, portrait ? 0 : 1);
    screenAxis.set(Math.abs(screenAxis.x), Math.abs(screenAxis.y), Math.abs(screenAxis.z));
    const occupied = [];
    for (const { label, center, size } of pieces) {
      if (!label) continue;
      projected.copy(center).project(camera);
      const edge = size.dot(screenAxis) * .5 * scale;
      const x = (1 + projected.x) * width / 2 + (portrait ? edge + 10 : 0);
      const y = (1 - projected.y) * height / 2 - (portrait ? 0 : edge + 10);
      // Looking straight down the row can hide pieces behind one another.
      label.hidden = x < 22 || x > width - 42 || y < 28 || y > height - 26
        || occupied.some(p => Math.abs(x - p.x) < 46 && Math.abs(y - p.y) < 23);
      if (label.hidden) continue;
      label.style.left = (100 * x / width) + '%';
      label.style.top = (100 * y / height) + '%';
      occupied.push({ x, y });
    }
  }
  return { group, pieces, arrange, placeLabels };
}
