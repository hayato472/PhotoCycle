export type Frame = { heading: number; pitch: number; width: number; height: number };
type Camera = { azimuth_deg: number; altitude_deg: number; ellipsoid_height_m: number };
type Angles = {
  frame_width_deg: number; frame_height_deg: number;
  landmark_heading_delta_deg: number; landmark_pitch_deg: number;
  landmark_width_deg: number; landmark_height_deg: number;
};

export function previewFrames(camera?: Camera, angles?: Angles) {
  if (!camera || !angles) return;
  const full = {heading: camera.azimuth_deg, pitch: camera.altitude_deg,
    width: angles.frame_width_deg, height: angles.frame_height_deg};
  const target = {heading: (full.heading + angles.landmark_heading_delta_deg + 360) % 360,
    pitch: angles.landmark_pitch_deg, width: angles.landmark_width_deg,
    height: angles.landmark_height_deg};
  if (![full, target].every(f => Object.values(f).every(Number.isFinite) &&
      f.width > 0 && f.height > 0 && Math.abs(f.pitch) <= 90)) return;
  return {full, target, eye: camera.ellipsoid_height_m};
}

type Disk = { azimuth_deg: number; altitude_deg: number; angular_diameter_deg: number };

// Perspective slopes in camera space. The focal length convention uses a 36 mm width.
export function fitFrame(frame: Frame, aspect: number, disk?: Disk) {
  const rad = Math.PI / 180;
  const ratio = Number.isFinite(aspect) && aspect > 0 ? aspect : 1.6;
  const pitchDegrees = Math.max(-60, Math.min(85, frame.pitch));
  const cp = Math.cos(pitchDegrees * rad), sp = Math.sin(pitchDegrees * rad);
  let scale = 0;
  function include(offset: number, altitude: number, radius = 0) {
    const east = Math.cos(altitude) * Math.sin(offset);
    const north = Math.cos(altitude) * Math.cos(offset);
    const up = Math.sin(altitude);
    const depth = north * cp + up * sp;
    if (depth <= 1e-9) { scale = Infinity; return; }
    scale = Math.max(scale, (Math.abs(east) + radius) / depth,
      ratio * (Math.abs(up * cp - north * sp) + radius) / depth);
  }

  // The domain is symmetric in heading. At fixed heading both projected
  // coordinates are monotone in tan(altitude), so only the two horizontal
  // edges are needed. Check the internal horizontal extremum on each edge.
  const half = Math.min(180, frame.width / 2) * rad;
  for (const sign of [-1, 1]) {
    const altitude = Math.max(-90, Math.min(90, frame.pitch + sign * frame.height / 2)) * rad;
    include(0, altitude);
    include(half, altitude);
    const b = sp * Math.sin(altitude);
    if (b > 0) {
      const root = -cp * Math.cos(altitude) / b;
      if (root > Math.cos(half) && root < 1) include(Math.acos(root), altitude);
    }
  }
  // The renderer uses a camera-facing billboard, whose radius at unit distance
  // is tan(angular diameter / 2). Use the actual ephemeris response.
  if (disk && [disk.azimuth_deg, disk.altitude_deg, disk.angular_diameter_deg].every(Number.isFinite)
      && disk.angular_diameter_deg > 0 && disk.angular_diameter_deg < 180) {
    include((disk.azimuth_deg - frame.heading) * rad, disk.altitude_deg * rad,
      Math.tan(disk.angular_diameter_deg * rad / 2));
  }
  return {
    headingDegrees: frame.heading,
    pitchDegrees,
    focalLength: Math.max(24, Math.min(300, 18 / (scale * 1.24))),
    clipped: scale > 18 / 24,
  };
}

export async function loadDistrict<T>(detail: boolean, load: (lod: 1|2) => Promise<T>) {
  if (detail) {
    try { return {tiles: await load(2), lod: 2}; }
    catch (error) {
      if (error instanceof Error && error.name === "AbortError") throw error;
    }
  }
  return {tiles: await load(1), lod: 1};
}
