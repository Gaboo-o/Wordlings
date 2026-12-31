const seeded =
  (n = 8211) =>
  () =>
    (n = (16807 * n) % 2147483647) / 2147483647;
export function paperGrain() {
  const c = document.createElement("canvas");
  c.width = c.height = 448;
  const ctx = c.getContext("2d");
  if (!ctx) return;
  const im = ctx.createImageData(c.width, c.height),
    rd = seeded(8312);
  for (let i = 0; i < im.data.length; i += 4) {
    const a = rd() ** 3;
    im.data[i] = 87;
    im.data[i + 1] = 51;
    im.data[i + 2] = 20;
    im.data[i + 3] = a * 24;
  }
  ctx.putImageData(im, 0, 0);
  for (let i = 0; i < 4200; i++) {
    const x = rd() * 448,
      y = rd() * 448,
      len = rd() ** 4 * 8 + 1,
      angle = rd() * 6.2831;
    ctx.strokeStyle = "rgba(97,58,16," + rd() * 0.14 + ")";
    ctx.lineWidth = 0.1 + rd() * 0.8;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.cos(angle) * len, y + Math.sin(angle) * len);
    ctx.stroke();
  }
  document.documentElement.style.setProperty("--grain", "url(" + c.toDataURL() + ")");
}
export function drawBoard(can: HTMLCanvasElement, landing: boolean) {
  const w = can.clientWidth,
    h = can.clientHeight,
    ctx = can.getContext("2d"),
    d = Math.min(2, devicePixelRatio || 1);
  if (!ctx) return;
  can.width = w * d;
  can.height = h * d;
  ctx.scale(d, d);
  const mobile = w < 670,
    step = mobile ? 26 : 36,
    rd = seeded(4132),
    ink = "#643710",
    margin = mobile ? 15 : 27;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const line = (
    x: number,
    y: number,
    a: number,
    b: number,
    op = 0.2,
    l = 1,
    jit = 0,
    col = ink,
  ) => {
    ctx.strokeStyle = col;
    ctx.lineWidth = l;
    ctx.globalAlpha = op;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo((x + a) / 2 + (rd() - 0.5) * jit, (y + b) / 2 + (rd() - 0.5) * jit, a, b);
    ctx.stroke();
  };
  for (let x = margin; x < w - margin; x += step) line(x, 0, x, h, 0.14, 0.88, 1.1);
  for (let y = margin; y < h - margin; y += step) line(0, y, w, y, 0.14, 0.88, 1.1);
  for (let i = 0; i < Math.floor((w * h) / 210); i++) {
    const x = rd() * w,
      y = rd() * h,
      angle = rd() * 6.28;
    line(
      x,
      y,
      x + rd() * 5 * Math.cos(angle),
      y + rd() * 3 * Math.sin(angle),
      rd() * 0.28,
      rd() * 1.25,
      2,
      rd() < 0.56 ? "#fff7d1" : "#643511",
    );
  }
  ctx.fillStyle = ink;
  for (let side = 0; side < 2; side++) {
    ctx.save();
    if (side) {
      ctx.transform(0, 1, 1, 0, 0, 0);
    }
    const size = side ? h : w;
    line(margin / 2, margin, size - margin / 2, margin, 0.45, 0.9, 1.2);
    for (let i = 0; (i * step) / 4 < size - margin * 2; i++) {
      const u = (i * step) / 4 + margin,
        v = i % 4 === 0 ? 10 : i % 2 === 0 ? 6 : 3;
      line(u, margin - v * (mobile ? 0.72 : 1), u, margin, 0.54, 0.85, 0.8);
      if (i % 16 === 0 && i > 0 && u < size - margin - 8) {
        ctx.globalAlpha = 0.64;
        ctx.font = (mobile ? "10" : "12") + "px monospace";
        if (side) {
          ctx.save();
          ctx.translate(u, margin - (mobile ? 6 : 8));
          ctx.scale(1, -1);
          ctx.fillText(String(i / 4), 3, 0);
          ctx.restore();
        } else ctx.fillText(String(i / 4), u + 3, margin - (mobile ? 6 : 8));
      }
    }
    ctx.restore();
  }
  line(margin / 2, h - margin, w - margin / 2, h - margin, 0.31, 1, 1);
  line(w - margin, margin / 2, w - margin, h - margin / 2, 0.31, 1, 1);
  for (const x of [margin, w - margin])
    for (const y of [margin, h - margin]) {
      const r = mobile ? 4 : 6;
      line(x - 9, y, x + 9, y, 0.6, 1.2);
      line(x, y - 9, x, y + 9, 0.6, 1.2);
      ctx.globalAlpha = 0.5;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 6.28);
      ctx.stroke();
    }
  if (!landing) return;
  const scale = Math.min(w / 1250, h / 760),
    u = (W: number) => W * (mobile ? 0.65 : Math.max(0.6, Math.min(1.25, scale)));
  const sketch = (a: number, b: number, r: number, k = 0, alpha = 0.65) => {
    ctx.save();
    ctx.translate(a * w, b * h);
    ctx.rotate((rd() - 0.5) * 0.41);
    const p: [number, number][] = [];
    for (let j = 0; j < (k ? 10 : 8); j++) {
      let t = (j * Math.PI) / (k ? 5 : 4) - Math.PI / 2,
        rad = u(r) * (j % 2 ? (k ? 0.47 : 0.22) : 1) * (0.94 + 0.2 * rd());
      p.push([Math.cos(t) * rad, Math.sin(t) * rad]);
    }
    for (let j = 0; j < p.length; j++) {
      let v = p[(j + 1) % p.length];
      line(...p[j], ...v, alpha, u(1.8), 2);
    }
    if (k)
      for (let j = 0; j < 4; j++)
        line(-u(4) + j * u(2), u(3) - j * u(2), -u(1) + j * u(2), u(6) - j * u(2), 0.48, 1, 1);
    ctx.restore();
  };
  const specks = mobile
    ? [
        [0.18, 0.354, 9, 1],
        [0.895, 0.38, 13],
        [0.826, 0.655, 9, 1],
        [0.12, 0.69, 12],
        [0.91, 0.21, 6],
        [0.4, 0.136, 10],
        [0.55, 0.87, 14, 1],
        [0.36, 0.685, 6],
      ]
    : [
        [0.066, 0.405, 15, 1],
        [0.269, 0.149, 11],
        [0.325, 0.266, 16, 1],
        [0.75, 0.333, 17],
        [0.77, 0.305, 6],
        [0.913, 0.45, 14, 1],
        [0.15, 0.651, 18],
        [0.173, 0.624, 7],
        [0.278, 0.785, 12, 1],
        [0.661, 0.826, 13],
        [0.706, 0.741, 9, 1],
        [0.875, 0.69, 18],
        [0.84, 0.79, 7],
        [0.467, 0.9, 10, 1],
        [0.606, 0.12, 8],
        [0.8, 0.538, 7],
      ];
  specks.forEach(([x, y, r, k]) => sketch(x, y, r, k));
  const curve = (v: number[]) => {
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(v[0] * w, v[1] * h);
    for (let j = 2; j < v.length; j += 6)
      ctx.bezierCurveTo(
        v[j] * w,
        v[j + 1] * h,
        v[j + 2] * w,
        v[j + 3] * h,
        v[j + 4] * w,
        v[j + 5] * h,
      );
    ctx.strokeStyle = ink;
    ctx.globalAlpha = 0.43;
    ctx.lineWidth = 1.35;
    ctx.setLineDash([u(6), u(7)]);
    ctx.stroke();
    ctx.restore();
  };
  if (!mobile) {
    curve([
      0.025, 0.59, 0.1, 0.47, 0.205, 0.546, 0.204, 0.412, 0.201, 0.361, 0.138, 0.391, 0.177, 0.445,
      0.205, 0.487, 0.251, 0.415, 0.257, 0.397,
    ]);
    curve([
      0.705, 0.915, 0.745, 0.78, 0.818, 0.891, 0.826, 0.826, 0.831, 0.778, 0.757, 0.798, 0.787,
      0.845, 0.818, 0.898, 0.851, 0.919, 0.9, 0.899,
    ]);
    // A pair of measured pencil arcs in the margins.
    for (const [x, y, r, from, to] of [
      [0.02, 0.97, 0.245, 4.8, 6.14],
      [0.983, 0.01, 0.285, 1.85, 3.02],
    ]) {
      let radius = Math.min(w, h) * r;
      ctx.save();
      ctx.translate(x * w, y * h);
      ctx.beginPath();
      ctx.arc(0, 0, radius, from, to);
      ctx.strokeStyle = ink;
      ctx.globalAlpha = 0.35;
      ctx.lineWidth = 1;
      ctx.stroke();
      for (let j = 0; j < 22; j++) {
        let t = from + ((to - from) * j) / 21;
        let len = j % 5 === 0 ? 12 : 5;
        line(
          radius * Math.cos(t),
          radius * Math.sin(t),
          (radius + len) * Math.cos(t),
          (radius + len) * Math.sin(t),
          0.39,
          0.9,
          1,
        );
      }
      ctx.restore();
    }
  } else
    curve([
      0.86, 0.92, 0.65, 0.96, 0.61, 0.82, 0.71, 0.83, 0.78, 0.84, 0.7, 0.88, 0.64, 0.86, 0.57, 0.84,
      0.55, 0.9, 0.48, 0.92,
    ]);
  ctx.globalAlpha = 1;
}
