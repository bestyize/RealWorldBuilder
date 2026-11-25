import * as THREE from 'three';
import { windowChat } from './window-chat.js';

function surfSound() {
  let audio, volume;
  return {
    prepare() {
      if (!window.AudioContext) return;
      if (!audio) {
        audio = new AudioContext();
        const buffer = audio.createBuffer(1, audio.sampleRate * 4, audio.sampleRate);
        const samples = buffer.getChannelData(0);
        for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1;
        const noise = audio.createBufferSource();
        noise.buffer = buffer;
        noise.loop = true;
        const surf = audio.createBiquadFilter();
        surf.type = 'lowpass';
        surf.frequency.value = 640;
        const swell = audio.createOscillator();
        swell.frequency.value = .12;
        const depth = audio.createGain();
        depth.gain.value = 420;
        swell.connect(depth).connect(surf.frequency);
        volume = audio.createGain();
        volume.gain.value = 0;
        noise.connect(surf).connect(volume).connect(audio.destination);
        noise.start();
        swell.start();
      }
      audio.resume().catch(() => {});
    },
    fade(audible) {
      if (volume) volume.gain.setTargetAtTime(audible ? .18 : 0, audio.currentTime, .5);
    },
  };
}

export function tideWatch(reducedMotion, shellLamp, harbor, actor, getBook, leave) {
  const panel = document.querySelector('#tide-watch');
  const line = panel.querySelector('p');
  const ask = panel.querySelector('[data-ask]');
  const quiet = panel.querySelector('[data-quiet]');
  const signal = panel.querySelector('[data-signal]');
  const exit = panel.querySelector('[data-leave]');
  const speaker = panel.querySelector('h2');
  const sound = surfSound();
  const shot = new THREE.PerspectiveCamera();
  const eye = new THREE.Vector3(-2.65, 1.62, -.92);
  const horizon = new THREE.Vector3(.40, 1.22, -4.04);
  const look = new THREE.Vector3();
  const lampBounds = new THREE.Sphere(shellLamp.center, .34);
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  const canvas = document.querySelector('#world');
  let blend = 0;
  let signalTime = null;
  const smooth = THREE.MathUtils.smoothstep;
  const talk = panel.querySelector('[data-talk]');
  const actorBounds = new THREE.Sphere(new THREE.Vector3(), .63);
  let signalSeen = false;
  const chat = windowChat(panel, getBook, sitQuietly);
  talk.onclick = () => chat.open(signalSeen);

  function sendSignal() {
    if (signal.hidden || !panel.open) return;
    talk.hidden = true;
    signalTime = 0;
    signal.hidden = ask.hidden = quiet.hidden = true;
    speaker.hidden = false;
    line.textContent = '好，就让它亮一会儿。看那边的船尾……';
    exit.focus({ preventScroll: true });
  }
  signal.onclick = sendSignal;
  // A modal sends clicks on the scene behind it to the dialog's backdrop.
  // Use the rendered tide camera so the shell itself also works as a touch target.
  panel.addEventListener('click', (event) => {
    if (event.target !== panel || chat.active || signalTime !== null || !blend) return;
    const rect = canvas.getBoundingClientRect();
    pointer.set(2 * (event.clientX - rect.left) / rect.width - 1, 1 - 2 * (event.clientY - rect.top) / rect.height);
    raycaster.setFromCamera(pointer, shot);
    actorBounds.center.copy(actor.position).y += .85;
    if (raycaster.ray.intersectsSphere(actorBounds)) chat.open(signalSeen);
    else if (raycaster.ray.intersectsSphere(lampBounds)) sendSignal();
  });
  function updateSignal(dt) {
    if (signalTime === null) {
      harbor.berth.value = reducedMotion ? 1 : THREE.MathUtils.damp(harbor.berth.value, 0, .8, dt);
      return;
    }
    signalTime += dt;
    const t = signalTime;
    shellLamp.setBrightness(smooth(t, 0, .45) * (1 - smooth(t, 2.2, 3.5)));
    harbor.berth.value = reducedMotion ? 1 : THREE.MathUtils.damp(harbor.berth.value, 1, 1.25, dt);
    const long = smooth(t, 4.0, 4.3) * (1 - smooth(t, 5.3, 5.65));
    const short = smooth(t, 6.15, 6.35) * (1 - smooth(t, 6.6, 6.9));
    harbor.reply.value = long + short;
    if (t >= 7.3) {
      signalTime = null;
      line.textContent = '一长，一短。嗯，他看见你了。';
      quiet.hidden = talk.hidden = false;
      signalSeen = true;
    }
  }
  ask.onclick = () => {
    speaker.hidden = false;
    line.textContent = '看船尾那排小灯。白天它载人去对岸，晚上回来，最后一程总给码头留着灯。';
    ask.hidden = true;
    quiet.focus();
  };
  function sitQuietly() {
    speaker.hidden = true;
    line.textContent = '';
    ask.hidden = true;
    quiet.hidden = true;
    talk.focus({ preventScroll: true });
  }
  quiet.onclick = sitQuietly;
  exit.onclick = () => panel.close();
  panel.addEventListener('close', () => {
    chat.close();
    signalTime = null;
    shellLamp.setBrightness(0);
    harbor.reply.value = 0;
    sound.fade(false);
    leave();
  });
  document.addEventListener('visibilitychange', () => sound.fade(panel.open && !document.hidden));
  return {
    prepare: sound.prepare,
    get open() { return panel.open; },
    get lookToBoat() {
      if (chat.active && !reducedMotion) return -.27;
      if (signalTime === null || reducedMotion) return 0;
      return .46 * smooth(signalTime, .5, 2.0) * (1 - smooth(signalTime, 6.6, 7.3));
    },
    show(startChat) {
      talk.hidden = false;
      speaker.hidden = false;
      ask.hidden = false;
      quiet.hidden = false;
      signal.hidden = false;
      line.textContent = '末班船来了。平时我都用窗台的贝壳灯跟船长打招呼。今天换你，好吗？';
      panel.showModal();
      sound.fade(!document.hidden);
      if (startChat) chat.open(signalSeen);
    },
    frame(dt, gameCamera, target) {
      updateSignal(dt);
      blend = reducedMotion ? Number(panel.open) : THREE.MathUtils.clamp(blend + (panel.open ? dt : -dt) / 1.15, 0, 1);
      if (!blend) return gameCamera;
      const t = THREE.MathUtils.smoothstep(blend, 0, 1);
      shot.copy(gameCamera, false);
      shot.fov = THREE.MathUtils.lerp(gameCamera.fov, gameCamera.aspect < .8 ? 60 : 48, t);
      shot.updateProjectionMatrix();
      shot.position.lerp(eye, t);
      shot.lookAt(look.lerpVectors(target, horizon, t));
      return shot;
    },
  };
}
