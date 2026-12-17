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
