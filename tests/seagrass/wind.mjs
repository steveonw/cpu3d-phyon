// Transform the original vertices using the pinned wind.js, exactly as the
// camera and shadow vertex stages do. Never derive the reference from Python.
export function windPoint(wind, w, geo, m, vertex, time) {
  const i = vertex * 3, p = geo.positions, x = p[i], y = p[i + 1], z = p[i + 2];
  const wx = m[0]*x + m[4]*y + m[8]*z + m[12];
  const wy = m[1]*x + m[5]*y + m[9]*z + m[13];
  const wz = m[2]*x + m[6]*y + m[10]*z + m[14];
  wind.windAt(w, y, geo.min[1], wx, wz, time);
  return [wx + wind.DX, wy + wind.DY, wz + wind.DZ];
}

export function windFrame(wind, scene) {
  const moving = scene.meshes.filter(m => m.wind);
  const data = new Float64Array(moving.reduce((n, m) => n + m.geometry.positions.length, 0));
  let index = 0;
  for (const m of moving) {
    for (let v = 0; v < m.geometry.vertexCount; v++) {
      data.set(windPoint(wind, m.wind, m.geometry, m.matrix, v, scene.time), index);
      index += 3;
    }
  }
  return data;
}
