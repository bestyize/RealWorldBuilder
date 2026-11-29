import * as THREE from 'three';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';

export function lightShell(scene, center) {
  RectAreaLightUniformsLib.init();
  function panel(direction, width, height, color, intensity) {
    const light = new THREE.RectAreaLight(color, intensity, width, height);
    light.position.set(...direction).normalize().multiplyScalar(1.1).add(center);
    light.lookAt(center);
    scene.add(light);
  }
  // A fixed window, followed by the broad reflections from the studio walls.
  // The bottom edges of the wall panels sit above the tabletop.
  panel([-.79, .57, -.23], .40, .27, 0xb4caff, 47.9);
  panel([-.70, .38, .62], 1.55, .93, 0xfff3e8, 1.97);
  panel([-.87, .12, .48], 1.0, .30, 0xeef1ff, 5.0);
  panel([-.33, .90, .28], 1.5, 1.4, 0xd2dfff, .86);
  panel([.79, .52, .31], 1.0, 1.39, 0xffedc4, .74);
  scene.add(new THREE.HemisphereLight(0x000000, 0xffb47e, .555));
}

export function shadeTableBounce(material, tableY) {
  material.onBeforeCompile = shader => {
    shader.uniforms.tableY = { value: tableY };
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `
        #include <common>
        uniform float tableY;
        varying float tableVisibility;`)
      .replace('#include <project_vertex>', `
        #include <project_vertex>
        float heightAboveTable = max((modelMatrix * vec4(transformed, 1.0)).y - tableY, 0.0);
        vec3 worldNormal = transformNormalByInverseViewMatrix(transformedNormal, viewMatrix);
        float facesTable = max(-worldNormal.y, 0.0);
        // Downward-facing shell receives very little bounced light at contact.
        tableVisibility = 1.0 - 0.95 * exp(-heightAboveTable / 0.0055) * pow(facesTable, 1.75);`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float tableVisibility;')
      .replace('#include <aomap_fragment>', `
        #include <aomap_fragment>
        reflectedLight.indirectDiffuse *= tableVisibility;`)
      .replace('#include <tonemapping_fragment>', `
        // A smooth display shoulder preserves the shell relief inside the bright window.
        const float knee = 0.79;
        vec3 excess = max(gl_FragColor.rgb - knee, 0.0);
        gl_FragColor.rgb = min(gl_FragColor.rgb, vec3(knee))
          + (1.0 - knee) * (1.0 - exp(-excess / (1.0 - knee)));`);
  };
}
