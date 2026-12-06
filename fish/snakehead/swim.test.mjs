import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { MeshBasicMaterial } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { createSwimRoute } from '../swim-route.js';
import { createSnakeheadSwimmer } from './swim.js';

test('the exported snakehead can seek through a turn, loop, and return to its original pose', async () => {
  const bytes = await readFile(new URL('./snakehead.glb', import.meta.url));
  const loader = new GLTFLoader();
  // Exercise the shipped bones and clips without decoding textures in Node.
  loader.register(() => ({ name: 'TestMaterials', loadMaterial: async () => new MeshBasicMaterial() }));
  const { scene, animations } = await loader.parseAsync(
    bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), '',
  );
  assert.equal(animations[0].name, 'Snakehead | Gentle swim');
  assert.equal(animations.find(clip => clip.name === 'Snakehead | Slow cruise')?.duration, 4);
  const route = createSwimRoute([[0, 0, -1], [2, .1, -1], [2, 0, 1], [0, -.1, 1], [-2, 0, 1], [-2, .1, -1]]);
  const fish = createSnakeheadSwimmer(scene, animations, route);
  assert.equal(fish.gentleDuration, 3);
  assert.equal(fish.duration, 24);

  function pose(time, cruising) {
    fish.update(time, cruising);
    const values = [...fish.object.position.toArray(), ...fish.object.quaternion.toArray()];
    scene.traverse(node => { if (node.isBone) values.push(...node.quaternion.toArray()); });
    assert.ok(values.every(Number.isFinite));
    return values;
  }
  const study = pose(.75, false);
  const start = pose(0, true);
  const turn = pose(4.8, true);
  const far = pose(15.4, true);
  assert.notDeepEqual(turn.slice(0, 3), far.slice(0, 3));
  assert.notDeepEqual(turn.slice(7), far.slice(7));
  assert.deepEqual(pose(4.8, true), turn);
  assert.deepEqual(pose(4.8, true), turn);
  assert.deepEqual(pose(fish.duration, true), start);
  pose(fish.duration - .01, true);
  const endPosition = fish.object.position.clone();
  const endHeading = fish.object.quaternion.clone();
  pose(.01, true);
  assert.ok(endPosition.distanceTo(fish.object.position) < .03);
  assert.ok(endHeading.angleTo(fish.object.quaternion) < .03);
  assert.deepEqual(pose(.75, false), study);
});
