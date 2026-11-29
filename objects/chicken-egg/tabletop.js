import * as THREE from 'three';
import tabletopLightUrl from './textures/tabletop-light.jpg';

// Blunt shell, membrane, egg white, yolk and pointed shell, in preview order.
const partOpacity = [1, .28, .42, .93, 1];
const lobesPerPart = 3;

// Approximate the footprint of the projected ellipsoid convolved with a broad
// light. The covariance retains the diagonal projection of a tall piece.
function writeProjection(positions, shapes, offset, center, radii, height, dx, dz, blurX, blurZ, opacity) {
  const x = radii.x, y = radii.y, z = radii.z;
  const xx = x * x + y * y * dx * dx;
  const xz = y * y * dx * dz;
  const zz = z * z + y * y * dz * dz;
  const area = Math.sqrt(xx * zz - xz * xz);
  const a = .30 * xx + (height * blurX) ** 2;
  const b = .30 * xz;
  const c = .30 * zz + (height * blurZ) ** 2;
  const det = a * c - b * b;
  positions[offset] = center.x + dx * height;
  positions[offset + 1] = center.z + dz * height;
  positions[offset + 2] = opacity * Math.min(.97, .5 * area / Math.sqrt(det));
  shapes[offset] = c / det;
  shapes[offset + 1] = -2 * b / det;
  shapes[offset + 2] = a / det;
}

export function setTabletopParts(tabletop, amount, parts = []) {
  const uniforms = tabletop.material.uniforms;
  uniforms.partBlend.value = THREE.MathUtils.smoothstep(amount, 0, .64);
  if (uniforms.partBlend.value === 0) return;

  const positions = uniforms.shadowLobes.value;
  const shapes = uniforms.shadowShapes.value;
  const radii = new THREE.Vector3();
  positions.fill(0);
  for (let i = 0; i < partOpacity.length; i++) {
    const piece = parts?.[i];
    if (!piece) continue;
    const { center, size } = piece;
    radii.copy(size).multiplyScalar(.5).clampScalar(.00035, Infinity);
    const height = Math.max(0, center.y - tabletop.position.y);
    const gap = Math.max(0, height - radii.y);
    const offset = 3 * lobesPerPart * i;

    // The window and wall return use the same projected directions and angular
    // spreads as the intact shell's calibrated lightmap.
    const opacity = partOpacity[i];
    writeProjection(positions, shapes, offset, center, radii, height, 1.60, .77, .72, .64, opacity);
    writeProjection(positions, shapes, offset + 3, center, radii, height, 1.50, -1.30, 1.01, .80, opacity);

    // Nearby geometry also occludes room light directly beneath the piece.
    const radius = Math.sqrt(radii.x * radii.z);
    const contact = offset + 6;
    positions[contact] = center.x;
    positions[contact + 1] = center.z;
    positions[contact + 2] = .92 * opacity * (radius / (radius + 2.8 * gap)) ** 2;
    shapes[contact] = 1 / (.44 * radii.x + .48 * gap) ** 2;
    shapes[contact + 1] = 0;
    shapes[contact + 2] = 1 / (.44 * radii.z + .48 * gap) ** 2;
  }
}

// The bake is a horizontal, world-space lightmap centered on the egg.
// Each channel encodes sqrt(linear transmission) to retain detail at contact.
export async function createTabletop(bounds) {
  const light = await new THREE.TextureLoader().loadAsync(tabletopLightUrl);
  light.colorSpace = THREE.NoColorSpace;
  light.flipY = false;
  light.anisotropy = 4;

  const material = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: {
      daylight: { value: light },
      partBlend: { value: 0 },
      shadowLobes: { value: new Float32Array(3 * lobesPerPart * partOpacity.length) },
      shadowShapes: { value: new Float32Array(3 * lobesPerPart * partOpacity.length) },
    },
    vertexShader: `
      varying vec2 tableMetres;
      void main() {
        vec4 world = modelMatrix * vec4(position, 1.0);
        tableMetres = world.xz;
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: `
      uniform sampler2D daylight;
      uniform float partBlend;
      uniform vec3 shadowLobes[15], shadowShapes[15];
      varying vec2 tableMetres;

      float occlusion(int i) {
        vec2 d = tableMetres - shadowLobes[i].xy;
        float q = dot(shadowShapes[i], vec3(d.x*d.x, d.x*d.y, d.y*d.y));
        if (q > 18.) return 0.;
        return shadowLobes[i].z * exp(-.5 * max(0., q));
      }

      vec3 separatedLight() {
        vec3 opening = vec3(1.);
        for (int i = 0; i < 15; i += 3) {
          opening *= 1. - vec3(occlusion(i), occlusion(i+1), occlusion(i+2));
        }
        float light = (.15 + .39 * opening.x + .46 * opening.y) * opening.z;
        return pow(vec3(light), vec3(1.54, 1.67, 1.77));
      }

      float hash(vec2 p) {
        vec3 q = fract(vec3(p.xyx) * 0.1031);
        q += dot(q, q.yzx + 33.33);
        return fract((q.x + q.y) * q.z);
      }

      float grain(vec2 p) {
        vec2 cell = floor(p);
        vec2 t = smoothstep(vec2(0.0), vec2(1.0), fract(p));
        float low = mix(hash(cell), hash(cell + vec2(1.0, 0.0)), t.x);
        float high = mix(hash(cell + vec2(0.0, 1.0)), hash(cell + 1.0), t.x);
        float footprint = max(length(dFdx(p)), length(dFdy(p)));
        return (mix(low, high, t.y) - 0.5) * (1.0 - smoothstep(0.6, 1.5, footprint));
      }

      void main() {
        vec2 ground = tableMetres / 0.058;
        vec3 visibility = texture2D(daylight, 0.5 + tableMetres / 0.290).rgb;
        float distanceTint = tanh(ground.y * 0.55);
        vec3 lit = vec3(0.362, 0.320, 0.276)
                 - vec3(0.025, 0.024, 0.022) * tanh(ground.x * 0.84)
                 + vec3(0.018, 0.021, 0.027) * tanh(ground.y * 0.76)
                 + vec3(0.001, 0.003, 0.005) * distanceTint * distanceTint;
        float paper = 1.0 + 0.035 * grain(ground * 7.3) + 0.092 * grain(ground * 80.0)
                          + 0.095 * grain(ground * 230.0);
        vec3 color = lit * visibility * visibility * paper;
        gl_FragColor = vec4(color, 1.0 - smoothstep(2.1, 5.0, length(ground)));
        if (partBlend > 0.0) {
          gl_FragColor.rgb = mix(color, lit * separatedLight() * paper, partBlend);
          gl_FragColor.a = 1.0 - smoothstep(mix(2.1, 3.3, partBlend), 5.0, length(ground));
        }
        #include <colorspace_fragment>
      }`,
  });
  const tabletop = new THREE.Mesh(new THREE.PlaneGeometry(.65, .65), material);
  tabletop.rotation.x = -Math.PI / 2;
  tabletop.position.y = bounds.min.y;
  tabletop.renderOrder = -10;
  return tabletop;
}
