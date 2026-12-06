import { AnimationClip, AnimationMixer, Group, MathUtils, PropertyBinding, Quaternion, Vector3 } from 'three';

export function createSnakeheadSwimmer(fish, clips, route) {
  const object = new Group();
  object.add(fish);
  const mixer = new AnimationMixer(fish);
  const gentleClip = AnimationClip.findByName(clips, 'Snakehead | Gentle swim') ?? clips[0];
  const cruiseClip = AnimationClip.findByName(clips, 'Snakehead | Slow cruise');
  const gentle = gentleClip && mixer.clipAction(gentleClip);
  const cruise = cruiseClip && mixer.clipAction(cruiseClip);
  const cyclesPerLap = 6;
  const duration = cruise ? cruiseClip.duration * cyclesPerLap : 0;

  function joint(name) {
    const bone = fish.getObjectByName(PropertyBinding.sanitizeNodeName(name));
    const inverse = bone.getWorldQuaternion(new Quaternion()).invert();
    return {
      bone, rest: bone.getWorldPosition(new Vector3()), stroke: new Quaternion(),
      up: new Vector3(0, 1, 0).applyQuaternion(inverse),
    };
  }
  const spine = cruise ? ['Shoulder', 'Spine.01', 'Spine.02', 'Spine.03', 'Peduncle', 'Caudal', 'Caudal.tip'].map(joint) : [];
  const fins = cruise ? [joint('Pectoral.L'), joint('Pectoral.R')] : [];
  const joints = [...spine, ...fins];
  const head = cruise ? (joint('Cranium').rest.x + spine[0].rest.x) / 2 : 0;
  const point = new Vector3();
  const tangent = new Vector3();
  const previous = new Vector3();
  const turn = new Quaternion();
  let active;
  let steered = false;

  function update(time, cruising = true) {
    // The mixer can skip identical keys. Restore its last pose before seeking
    // so applying the route twice at the same time cannot accumulate a turn.
    if (steered) for (const j of joints) j.bone.quaternion.copy(j.stroke);
    const action = cruising && cruise ? cruise : gentle;
    if (action !== active) {
      active?.stop();
      action?.reset().play();
      active = action;
    }
    if (action) mixer.setTime(time);
    steered = Boolean(cruise && action === cruise);
    if (!steered) {
      object.position.set(0, 0, 0);
      object.quaternion.identity();
      return;
    }
    for (const j of joints) j.stroke.copy(j.bone.quaternion);

    const lap = MathUtils.euclideanModulo(time, duration) / duration;
    const cycleRadians = 2 * Math.PI * cyclesPerLap;
    // Carry momentum into the glide after each bout of tail beats.
    const distance = route.length * (lap - .31 * (Math.sin(cycleRadians * lap - .55) + Math.sin(.55)) / cycleRadians);
    const curvature = route.sample(distance, point, tangent);
    const steering = Math.tanh(.85 * curvature);
    object.position.copy(point).addScaledVector(tangent, -head);
    object.rotation.set(-.03 * steering, Math.atan2(-tangent.z, tangent.x), Math.asin(tangent.y), 'YZX');
    previous.copy(tangent);
    for (const j of spine) {
      // Each section follows the water the head has already passed through.
      route.sample(distance + j.rest.x - head, point, tangent);
      const yaw = Math.atan2(previous.z * tangent.x - previous.x * tangent.z,
        previous.x * tangent.x + previous.z * tangent.z);
      j.bone.quaternion.multiply(turn.setFromAxisAngle(j.up, .86 * yaw));
      previous.copy(tangent);
    }
    for (const j of fins) {
      const side = Math.sign(j.rest.z);
      const open = .16 * Math.max(0, -side * steering);
      j.bone.quaternion.multiply(turn.setFromAxisAngle(j.up, side * open));
    }
  }

  return { object, update, duration, gentleDuration: gentleClip?.duration ?? 0 };
}
