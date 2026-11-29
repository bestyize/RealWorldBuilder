import * as THREE from 'three';
import tabletopLightUrl from './textures/tabletop-light.jpg';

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
    uniforms: { daylight: { value: light } },
    vertexShader: `
      varying vec2 tableMetres;
      void main() {
        vec4 world = modelMatrix * vec4(position, 1.0);
        tableMetres = world.xz;
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: `
      uniform sampler2D daylight;
      varying vec2 tableMetres;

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
        #include <colorspace_fragment>
      }`,
  });
  const tabletop = new THREE.Mesh(new THREE.PlaneGeometry(.65, .65), material);
  tabletop.rotation.x = -Math.PI / 2;
  tabletop.position.y = bounds.min.y;
  return tabletop;
}
