"use strict";
/* Pinned scroll scenes. Which step is shown depends only on the scroll position,
   so scrolling up and down always gives the same picture. */
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const COUNT = 2200;

/* Fixed pseudo-random numbers, so every visit looks the same */
function random(seed) {
  return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
}

/* Where the picture may be drawn: beside the caption, or below it on a phone */
function area(scene, w, h) {
  if (w < 1000) return { x: 20, y: h * 0.36, w: w - 40, h: h * 0.56 };
  const edge = Math.max(28, w / 2 - 592), text = 380;
  const x = scene.classList.contains("right") ? edge : edge + text;
  return { x, y: 80, w: w - edge * 2 - text, h: h - 130 };
}

function makeScene(id, steps, layout) {
  const scene = $(id), pin = scene.querySelector(".pin"), canvas = scene.querySelector("canvas");
  const rail = scene.querySelector(".rail"), caption = scene.querySelector(".caption");
  const ctx = canvas.getContext("2d");
  const r = random(7);
  const dots = Array.from({ length: COUNT }, () => ({ x: 0, y: 0, a: 0, size: 1 + r() * 1.1, ease: 0.07 + r() * 0.07, placed: false }));
  let w = 0, h = 0, at = -1, places = [], labels = [], visible = false;
  scene.style.height = `${steps.length * 75 + 60}vh`;

  rail.innerHTML = steps.map((s) => `<li>${s.short}</li>`).join("");
  const length = () => scene.offsetHeight - pin.offsetHeight;
  [...rail.children].forEach((li, i) => {
    li.onclick = () => {
      const top = scene.getBoundingClientRect().top + scrollY - 52;
      scrollTo({ top: top + (length() * (i + 0.5)) / steps.length });
    };
  });

  function show(k) {
    at = k;
    const step = steps[k];
    [...rail.children].forEach((li, i) => li.classList.toggle("on", i === k));
    caption.innerHTML = `<h3>${step.unit}</h3><strong>${step.number}</strong><p>${step.text}</p>`;
    ({ places, labels } = layout(k, area(scene, w, h)));
    places.forEach((p, i) => {
      const d = dots[i];
      if (!d.placed || still) Object.assign(d, { x: p.x, y: p.y, a: p.a, placed: true });
    });
  }
  function resize() {
    const ratio = devicePixelRatio || 1;
    w = canvas.clientWidth; h = canvas.clientHeight;
    canvas.width = w * ratio; canvas.height = h * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    dots.forEach((d) => { d.placed = false; });
    at = -1;
    follow();
  }
  function follow() {
    const progress = Math.min(1, Math.max(0, (52 - scene.getBoundingClientRect().top) / length()));
    const k = Math.min(steps.length - 1, Math.floor(progress * steps.length));
    if (k !== at) show(k);
  }
  function draw() {
    if (visible) {
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < COUNT; i++) {
        const d = dots[i], p = places[i];
        if (!p) continue;
        d.x += (p.x - d.x) * d.ease; d.y += (p.y - d.y) * d.ease; d.a += (p.a - d.a) * d.ease;
        if (d.a < 0.02) continue;
        ctx.globalAlpha = d.a;
        ctx.fillStyle = p.colour;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.size, 0, 7);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
      ctx.font = "11px 'IBM Plex Mono', monospace";
      for (const l of labels) {
        ctx.fillStyle = l.colour || C.muted;
        ctx.textAlign = l.align || "center";
        ctx.fillText(l.text, l.x, l.y);
      }
    }
    requestAnimationFrame(draw);
  }
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(scene);
  addEventListener("scroll", follow, { passive: true });
  addEventListener("resize", resize);
  resize();
  requestAnimationFrame(draw);
}

/* Dots spread over a rectangle */
function fill(n, box, colour, a, seed) {
  const r = random(seed);
  return Array.from({ length: n }, () => ({ x: box.x + r() * box.w, y: box.y + r() * box.h, colour, a }));
}

/* Split a number of dots over groups in proportion to their sizes */
function share(sizes, count) {
  const total = sizes.reduce((a, b) => a + b, 0) || 1;
  const out = sizes.map((s) => Math.floor((s / total) * count));
  let left = count - out.reduce((a, b) => a + b, 0);
  for (let i = 0; left > 0 && sizes.some((s) => s > 0); i = (i + 1) % sizes.length) if (sizes[i] > 0) { out[i]++; left--; }
  return out;
}

/* Columns of dots on a baseline. Returns the dots and the top of each column. */
function histogram(values, box, colour, seed = 11) {
  const counts = share(values, COUNT), most = Math.max(...values), band = box.w / values.length, r = random(seed);
  const places = values.flatMap((v, i) => Array.from({ length: counts[i] }, () => ({
    x: box.x + i * band + band * (0.1 + 0.8 * r()),
    y: box.y + box.h - r() * (v / most) * box.h,
    colour: typeof colour === "function" ? colour(i) : colour,
    a: 0.85,
  })));
  const tops = values.map((v, i) => ({ x: box.x + (i + 0.5) * band, y: box.y + box.h - (v / most) * box.h }));
  return { places, tops };
}

/* The first view: dots settle into the target histogram and move away from the pointer.
   One dot in six is drawn on a second canvas that stays on screen: as the page scrolls,
   those dots drift down and flow into the dots of the cleaning scene. */
function makeHero(values, funnelMain) {
  const hero = $("#hero"), canvas = $("#hero-canvas"), plot = $("#hero-plot"), ctx = canvas.getContext("2d");
  const r = random(3);
  const dots = Array.from({ length: COUNT }, () => ({ x: 0, y: 0, size: 1 + r() * 1.1, ease: 0.03 + r() * 0.04, phase: r() * 7, placed: false }));
  let w = 0, h = 0, places = [], labels = [], visible = true, pointer = null;
  const STEP = 6;
  dots.forEach((d, i) => {
    if (i % STEP === 0) Object.assign(d, { fx: r(), fy: r(), speed: 0.08 + r() * 0.2, rx: r(), ry: r() });
  });
  const trail = document.createElement("canvas");
  trail.id = "trail";
  trail.setAttribute("aria-hidden", "true");
  document.body.append(trail);
  const tctx = trail.getContext("2d");

  function resize() {
    const ratio = devicePixelRatio || 1, outer = hero.getBoundingClientRect(), inner = plot.getBoundingClientRect();
    w = canvas.clientWidth; h = canvas.clientHeight;
    canvas.width = w * ratio; canvas.height = h * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const box = { x: inner.left - outer.left, y: inner.top - outer.top + 40, w: inner.width, h: inner.height - 80 };
    const colour = (i) => (i === 0 ? C.blue : i === values.length - 1 ? C.orange : C.white);
    const bars = histogram(values, box, colour);
    const base = box.y + box.h + 22, last = values.length - 1, total = values.reduce((a, b) => a + b, 0);
    places = bars.places;
    labels = [
      { x: bars.tops[0].x, y: bars.tops[0].y - 8, text: pct(values[0] / total, 0), colour: C.text },
      { x: bars.tops[last].x, y: bars.tops[last].y - 8, text: pct(values[last] / total, 0), colour: C.text },
      { x: bars.tops[0].x, y: base, text: "0" }, { x: bars.tops[last].x, y: base, text: "1" },
      { x: box.x + box.w / 2, y: base, text: "fraction of the position sold, steps of 0.05" },
    ];
    dots.forEach((d, i) => {
      if (d.placed && !still) return;
      d.placed = true;
      d.x = still ? places[i].x : r() * w;
      d.y = still ? places[i].y : r() * h;
    });
  }
  const clamp = (x) => Math.min(1, Math.max(0, x));
  const smooth = (x) => x * x * (3 - 2 * x);
  /* s: 0 while the hero is on screen, 1 once it has gone. c: 0 until the cleaning scene
     starts to enter, 1 once it is pinned. Position and brightness blend between the three places. */
  function drawTrail() {
    const ratio = devicePixelRatio || 1, W = trail.clientWidth, H = trail.clientHeight;
    if (trail.width !== Math.round(W * ratio)) { trail.width = W * ratio; trail.height = H * ratio; }
    tctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    tctx.clearRect(0, 0, W, H);
    const top = hero.getBoundingClientRect(), s = smooth(clamp((52 - top.top) / (top.height * 0.6)));
    const scene = $("#funnel"), c = smooth(clamp((H - scene.getBoundingClientRect().top) / (H - 52)));
    if (c >= 1) return;
    const box = scene.querySelector("canvas").getBoundingClientRect(), main = funnelMain(area(scene, box.width, box.height));
    dots.forEach((d, i) => {
      if (i % STEP !== 0 || !places[i]) return;
      const frac = (((d.fy - (scrollY * d.speed) / H) % 1) + 1) % 1;
      let x = top.left + d.x, y = top.top + d.y;
      x += (d.fx * W - x) * s; y += (H * (0.08 + 0.84 * frac) - y) * s;
      x += (box.left + main.x + d.rx * main.w - x) * c; y += (box.top + main.y + d.ry * main.h - y) * c;
      let a = 0.85 - 0.55 * s;
      a *= 1 - s * (1 - c) * (1 - Math.sin(Math.PI * frac));
      a += (0.7 - a) * c;
      tctx.globalAlpha = a * (1 - smooth(clamp((c - 0.8) / 0.2)));
      tctx.fillStyle = places[i].colour;
      tctx.beginPath();
      tctx.arc(x, y, d.size, 0, 7);
      tctx.fill();
    });
  }
  function draw(time) {
    if (visible) {
      ctx.clearRect(0, 0, w, h);
      const t = time / 1000;
      dots.forEach((d, i) => {
        const p = places[i];
        if (!p) return;
        let x = p.x, y = p.y;
        if (!still) { x += Math.sin(t * 0.8 + d.phase) * 1.5; y += Math.cos(t * 0.7 + d.phase * 1.3) * 1.5; }
        if (pointer) {
          const dx = x - pointer.x, dy = y - pointer.y, dist = Math.hypot(dx, dy);
          if (dist < 90 && dist > 0) { x += (dx / dist) * (90 - dist) * 0.5; y += (dy / dist) * (90 - dist) * 0.5; }
        }
        d.x += (x - d.x) * d.ease; d.y += (y - d.y) * d.ease;
        if (!still && i % STEP === 0) return;
        ctx.globalAlpha = p.a;
        ctx.fillStyle = p.colour;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.size, 0, 7);
        ctx.fill();
      });
      ctx.globalAlpha = 1;
      ctx.font = "11px 'IBM Plex Mono', monospace";
      ctx.textAlign = "center";
      labels.forEach((l) => { ctx.fillStyle = l.colour || C.muted; ctx.fillText(l.text, l.x, l.y); });
    }
    if (!still) drawTrail();
    requestAnimationFrame(draw);
  }
  hero.onpointermove = (e) => { const b = canvas.getBoundingClientRect(); pointer = { x: e.clientX - b.left, y: e.clientY - b.top }; };
  hero.onpointerleave = () => { pointer = null; };
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(hero);
  new ResizeObserver(resize).observe(hero);
  requestAnimationFrame(draw);
}
