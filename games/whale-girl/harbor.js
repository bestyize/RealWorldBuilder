import * as THREE from 'three';

// Work in the painting's coordinates so all three panes share a shoreline and ferry route.
export function moonlitHarbor(map) {
  map.updateMatrix();
  return new THREE.ShaderMaterial({
    toneMapped: false,
    uniforms: {
      chart: { value: map },
      crop: { value: map.matrix },
      seconds: { value: 0 },
      berth: { value: 0 },
      reply: { value: 0 },
    },
    vertexShader: `
      uniform mat3 crop;
      varying vec2 coast;
      varying vec2 rippleUV;
      varying float waveScale;
      void main() {
        coast = (crop * vec3(uv, 1.0)).xy;
        vec3 pane = (modelMatrix * vec4(position, 1.0)).xyz;
        // Project the ripples onto water beyond the window. Calibrate their size
        // against the overview camera, where the painted panorama was framed.
        const float waterDistance = 9.0;
        const vec3 overviewEye = vec3(.61, 4.52, 11.82);
        vec2 ray = (pane.xy - cameraPosition.xy) / max(cameraPosition.z - pane.z, .5);
        vec2 overviewRay = (pane.xy - overviewEye.xy) / (overviewEye.z - pane.z);
        float overviewScale = 1.0 + waterDistance / (overviewEye.z - pane.z);
        rippleUV = coast + (ray - overviewRay) * waterDistance / (vec2(9.6, 3.2) * overviewScale);
        waveScale = min(1.0, overviewScale / (1.0 + waterDistance / max(cameraPosition.z - pane.z, .5)));
        gl_Position = projectionMatrix * viewMatrix * vec4(pane, 1.0);
      }`,
    fragmentShader: `
      uniform sampler2D chart;
      uniform float seconds;
      uniform float berth;
      uniform float reply;
      varying vec2 coast;
      varying vec2 rippleUV;
      varying float waveScale;
      void main() {
        vec2 p = coast;
        // The near rocks, quay and outer breakwater end at different depths in the painting.
        // Leave a still-water margin around each silhouette, wider than the maximum UV shift.
        float shoreline = .125 + .126 * smoothstep(.142, .168, p.x)
                              + .042 * smoothstep(.23, .28, p.x)
                              + .163 * smoothstep(.353, .388, p.x);
        float sea = 1.0 - smoothstep(shoreline - .022, shoreline, p.y);
        float sail = (1.0 - smoothstep(.014, .026, abs(p.x - .694))) * smoothstep(.365, .385, p.y);
        sea *= 1.0 - sail;

        // Compress the wave spacing toward the horizon. Both phases travel toward the sill.
        float depth = clamp(p.y / .47, 0.0, 1.0);
        float across = rippleUV.x * 31.0;
        float phase = rippleUV.y * (68.0 + 85.0 * depth) + 2.8 * sin(across * .42) + seconds * 1.85;
        float swell = sin(phase);
        float chop = sin(phase * 1.63 + across + seconds * .35);
        float wave = swell + .38 * chop;
        float amplitude = mix(1.0, .26, depth) * sea;
        vec2 drift = waveScale * vec2(.0034 * sin(phase + across * .38), .009 * wave);
        vec3 color = texture2D(chart, p + amplitude * drift).rgb;
        float crest = smoothstep(.65, 1.25, wave) * (.55 + .45 * sin(across + phase * .32));
        float sparkle = amplitude * mix(.55, 1.0, waveScale);
        color = color * (1.0 + sparkle * .14 * wave) + vec3(.04, .11, .15) * sparkle * crest;
        // Follow the curve of the channel through the two eastern windows.
        // The captain answers in the clear half of the eastern pane, away from its mullion.
        float ferry = mix(.52 + .134 * sin(seconds * .093 - .4), .575, berth);
        vec2 d = p - vec2(ferry, .379 + .0008 * swell);
        float lane = smoothstep(.31, .38, ferry);
        float hull = (1.0 - smoothstep(.010, .014, abs(d.x))) * (1.0 - smoothstep(.002, .006, abs(d.y)));
        color = mix(color, vec3(.039, .061, .105), hull * lane * sea);
        vec2 lamp = (d - vec2(0.0, .007)) * vec2(2.99, 1.0);
        float glow = exp(-length(lamp) * 184.0);
        float cabins = exp(-abs(lamp.y) * 490.0) * (1.0 - smoothstep(.014, .022, abs(lamp.x)));
        float reflection = exp(-abs(d.x + wave * .0018) * 315.0) * exp(-abs(d.y) * 29.0)
                         * step(d.y, -.004) * (.45 + .35 * sin(p.y * 440.0 + swell));
        color += vec3(.98, .57, .21) * (glow + .72 * cabins + reflection * .63) * lane * sea;
        float signal = exp(-length(lamp) * 82.0) + reflection * 1.8;
        color += vec3(1.0, .78, .41) * signal * reply * 3.2 * sea;
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
      }`,
  });
}
