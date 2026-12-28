// The map: a light Mercator canvas (pale water, white land) with DOM pins on top,
// so every site is a real link that works with keyboard and touch. Zoomed in, map tiles
// (OpenStreetMap, when the diary has them switched on) add the islands and reefs.

const d3 = window.d3;
const topojson = window.topojson;
const D2R = Math.PI / 180;
const my = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * D2R) / 2));
const LAT_N = 80, LAT_S = -60;

const INK = {
  water: "#dff1fc",
  shallow: "#ecf7fe",
  land: "#ffffff",
  coast: "#a9d6f0",
  grat: "rgba(2,132,199,.09)",
  equator: "rgba(2,132,199,.22)",
};

const landCache = {};
const loadLand = (res) =>
  (landCache[res] ??= fetch(`/data/land-${res}.json`)
    .then((r) => r.json())
    .then((t) => topojson.feature(t, t.objects.land)));

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeOut = (t) => (t >= 1 ? 1 : 1 - Math.pow(1 - t, 3));
const LABEL_H = 28, LABEL_GAP = 14;

// Tiles start at zoom 5, so the world view never asks for any, and stop at the most detailed zoom there is.
const TILE_MIN = 5, TILE_MAX = 19, TILE_KEEP = 256;
const zoomOf = (k) => Math.log2((2 * Math.PI * k) / 256);
export const scaleOf = (zoom) => (256 * 2 ** zoom) / (2 * Math.PI);

export class Chart {
  /**
   * opts: sites [{slug,name,lat,lng,dive_count}], interactive, padding {top,right,bottom,left},
   * selected (slug), labels, zoomK (scale for a single site), tiles (address with {z}/{x}/{y}, or nothing)
   */
  constructor(root, opts = {}) {
    this.root = root;
    this.o = { interactive: true, sites: [], padding: { top: 44, right: 44, bottom: 44, left: 44 }, labels: true, ...opts };
    this.sites = this.o.sites.filter((s) => s.lat != null && s.lng != null);
    root.classList.add("chart");
    this.canvas = document.createElement("canvas");
    this.canvas.setAttribute("aria-hidden", "true");
    this.pins = document.createElement("div");
    this.pins.className = "pins";
    root.append(this.canvas, this.pins);
    this.tiles = new Map();
    if (this.o.tiles) {
      this.credit = document.createElement("a");
      this.credit.className = "map-credit";
      this.credit.href = "https://www.openstreetmap.org/copyright";
      this.credit.target = "_blank";
      this.credit.rel = "noopener";
      this.credit.textContent = "© OpenStreetMap contributors";
      this.credit.hidden = true;
      root.append(this.credit);
    }
    this.ctx = this.canvas.getContext("2d");
    this.proj = d3.geoMercator().center([0, 0]).rotate([0, 0]).precision(0.4);
    this.k = 200; this.tx = 0; this.ty = 0; this.w = 0; this.h = 0;
    this.fade = reduced() ? 1 : 0;
    this.touched = false;
    this.res = "110m";
    this.buildPins();
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(root);
    loadLand("110m").then((f) => {
      if (this.dead) return;
      this.land ??= f; // the finer one may have come first
      this.draw();
      this.fadeIn();
    });
    if (this.o.interactive) this.bind();
  }

  destroy() {
    this.dead = true;
    this.ro.disconnect();
    cancelAnimationFrame(this.raf);
    clearTimeout(this.tileTimer);
    this.dropTiles(() => true);
    this.abort?.abort();
  }

  buildPins() {
    this.pinEls = this.sites.map((s) => {
      const a = document.createElement("a");
      a.className = "pin" + (s.slug === this.o.selected ? " is-selected" : "");
      a.href = `/sites/${encodeURIComponent(s.slug)}`;
      const n = s.dive_count ?? 0;
      a.setAttribute("aria-label", `${s.name}${s.country ? ", " + s.country : ""}: ${[n || !s.snorkel_count ? `${n} ${n === 1 ? "dive" : "dives"}` : "", s.snorkel_count ? `${s.snorkel_count} snorkelling` : ""].filter(Boolean).join(", ")}`);
      a.innerHTML = `<span class="pin-dot"></span>` + (this.o.labels ? `<span class="pin-label"></span>` : "");
      if (this.o.labels) {
        const l = a.lastElementChild;
        l.textContent = s.name;
        if (n > 1) {
          const c = document.createElement("small");
          c.textContent = n;
          l.append(c);
        }
      }
      this.pins.append(a);
      return a;
    });
  }

  get kmin() { return Math.max(this.w / (2 * Math.PI), 40); }
  get kmax() { return this.o.tiles ? scaleOf(18) : 60000; }

  resize() {
    const w = this.root.clientWidth, h = this.root.clientHeight;
    if (!w || !h) return;
    const first = !this.w;
    const cx = this.w / 2, cy = this.h / 2;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.w = w; this.h = h; this.dpr = dpr;
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    if (first || !this.touched) this.fit();
    else { this.tx += w / 2 - cx; this.ty += h / 2 - cy; this.clamp(); }
    this.finerLand();
    this.draw();
  }

  fit() {
    const p = this.o.padding;
    const fw = Math.max(this.w - p.left - p.right, 80), fh = Math.max(this.h - p.top - p.bottom, 80);
    const cx = p.left + fw / 2, cy = p.top + fh / 2;
    const pts = this.sites;
    if (!pts.length) { this.k = this.kmin; this.tx = this.w / 2; this.ty = this.h / 2 + this.k * my(18); this.clamp(); return; }
    const xs = pts.map((s) => s.lng * D2R), ys = pts.map((s) => my(s.lat));
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const dx = x1 - x0, dy = y1 - y0;
    let k = this.o.zoomK || 2400;
    if (pts.length > 1 && (dx > 1e-6 || dy > 1e-6)) k = Math.min(fw / Math.max(dx, 1e-6), fh / Math.max(dy, 1e-6)) * 0.82;
    this.k = Math.min(Math.max(k, this.kmin), this.o.zoomK || 2400);
    this.tx = cx - this.k * (x0 + x1) / 2;
    this.ty = cy + this.k * (y0 + y1) / 2;
    this.clamp();
  }

  clamp() {
    const W = 2 * Math.PI * this.k;
    // keep the primary world copy near the view; copies are drawn either side
    this.tx = ((((this.tx - this.w / 2) % W) + W + W / 2) % W) - W / 2 + this.w / 2;
    const yN = my(LAT_N) * this.k, yS = my(LAT_S) * this.k;
    if (yN - yS <= this.h) this.ty = this.h / 2 + (yN + yS) / 2;
    else this.ty = Math.min(yN, Math.max(this.h + yS, this.ty));
  }

  fadeIn() {
    this.root.classList.add("is-ready");
    if (this.fade >= 1) return;
    const t0 = performance.now(), dur = 450;
    const step = (now) => {
      if (this.dead) return;
      const t = Math.min((now - t0) / dur, 1);
      this.fade = easeOut(t);
      this.draw();
      if (t < 1) this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  schedule() {
    if (this.pending) return;
    this.pending = true;
    requestAnimationFrame(() => { this.pending = false; if (!this.dead) this.draw(); });
  }

  zoomAt(x, y, f) {
    const k1 = Math.min(Math.max(this.k * f, this.kmin), this.kmax);
    const r = k1 / this.k;
    this.tx = x - (x - this.tx) * r;
    this.ty = y - (y - this.ty) * r;
    this.k = k1;
    this.touched = true;
    this.clamp();
    this.finerLand();
    this.schedule();
  }

  finerLand() {
    if (this.k <= 520 || this.res !== "110m") return;
    this.res = "50m";
    loadLand("50m").then((f) => { if (!this.dead) { this.land = f; this.draw(); } });
  }

  zoomBy(f) {
    const p = this.o.padding;
    const cx = p.left + (this.w - p.left - p.right) / 2, cy = p.top + (this.h - p.top - p.bottom) / 2;
    if (reduced()) return this.zoomAt(cx, cy, f);
    const t0 = performance.now(), from = this.k, to = Math.min(Math.max(from * f, this.kmin), this.kmax);
    const step = (now) => {
      if (this.dead) return;
      const t = Math.min((now - t0) / 260, 1);
      const target = from * Math.pow(to / from, easeOut(t));
      this.zoomAt(cx, cy, target / this.k);
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  reset() { this.touched = false; this.fit(); this.draw(); }

  bind() {
    this.abort = new AbortController();
    const sig = { signal: this.abort.signal };
    const el = this.root;
    const ptrs = new Map();
    let pinch = null;
    const local = (e) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    el.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".pin, .map-credit") || e.button > 0) return;
      el.setPointerCapture(e.pointerId);
      ptrs.set(e.pointerId, local(e));
      el.classList.add("is-dragging");
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()];
        pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 };
      }
    }, sig);
    el.addEventListener("pointermove", (e) => {
      if (!ptrs.has(e.pointerId)) return;
      const prev = ptrs.get(e.pointerId), cur = local(e);
      ptrs.set(e.pointerId, cur);
      if (ptrs.size === 1) {
        this.tx += cur[0] - prev[0];
        this.ty += cur[1] - prev[1];
        this.touched = true;
        this.clamp();
        this.schedule();
      } else if (ptrs.size === 2 && pinch) {
        const [a, b] = [...ptrs.values()];
        const d = Math.hypot(a[0] - b[0], a[1] - b[1]), x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2;
        this.tx += x - pinch.x; // the map follows the fingers as well
        this.ty += y - pinch.y;
        if (pinch.d > 0) this.zoomAt(x, y, d / pinch.d);
        pinch = { d, x, y };
      }
    }, sig);
    const up = (e) => {
      ptrs.delete(e.pointerId);
      if (ptrs.size < 2) pinch = null;
      if (!ptrs.size) el.classList.remove("is-dragging");
    };
    el.addEventListener("pointerup", up, sig);
    el.addEventListener("pointercancel", up, sig);
    // The wheel zooms, except while the page is being scrolled past the map or the map cannot zoom any further out.
    let scrolled = -1e9;
    addEventListener("scroll", () => { scrolled = performance.now(); }, { passive: true, signal: this.abort.signal });
    el.addEventListener("wheel", (e) => {
      const pinched = e.ctrlKey || e.metaKey;
      if (!pinched && (performance.now() - scrolled < 350 || !e.deltaY || (e.deltaY > 0 && this.k <= this.kmin * 1.001))) return;
      e.preventDefault();
      const [x, y] = local(e), dy = e.deltaY * (e.deltaMode === 1 ? 16 : 1);
      this.zoomAt(x, y, Math.exp(-Math.max(-60, Math.min(60, dy)) * (pinched ? 0.012 : 0.004)));
    }, { passive: false, signal: this.abort.signal });
    el.addEventListener("dblclick", (e) => {
      if (e.target.closest(".pin, .map-credit")) return;
      const [x, y] = local(e);
      this.zoomAt(x, y, 1.8);
    }, sig);
  }

  draw() {
    const { ctx, w, h, k, dpr } = this;
    if (!w || !ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.globalAlpha = 1;
    ctx.fillStyle = INK.water;
    ctx.fillRect(0, 0, w, h);

    const W = 2 * Math.PI * k;
    const copies = [-1, 0, 1].filter((n) => this.tx + n * W + W / 2 > 0 && this.tx + n * W - W / 2 < w);
    const step = k > 5200 ? 1 : k > 1300 ? 5 : k > 420 ? 10 : 30;
    const grat = d3.geoGraticule().step([step, step]).extent([[-180, LAT_S - 0.01], [180, LAT_N + 0.01]])();
    const sw = Math.min(1 + k / 900, 2.4);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, this.ty - k * my(LAT_N), w, k * (my(LAT_N) - my(LAT_S)));
    ctx.clip();
    for (const n of copies) {
      this.proj.scale(k).translate([this.tx + n * W, this.ty]).clipExtent([[-60, -60], [w + 60, h + 60]]);
      const path = d3.geoPath(this.proj, ctx);
      ctx.globalAlpha = 1;
      ctx.beginPath(); path(grat);
      ctx.lineWidth = 1; ctx.strokeStyle = INK.grat; ctx.stroke();
      ctx.beginPath(); path({ type: "LineString", coordinates: [[-180, 0], [-90, 0], [0, 0], [90, 0], [180, 0]] });
      ctx.strokeStyle = INK.equator; ctx.setLineDash([5, 5]); ctx.stroke(); ctx.setLineDash([]);
      if (!this.land) continue;
      ctx.globalAlpha = this.fade;
      ctx.beginPath(); path(this.land);
      ctx.lineJoin = "round"; ctx.lineCap = "round";
      ctx.lineWidth = 9 * sw; ctx.strokeStyle = INK.shallow; ctx.stroke();
      ctx.fillStyle = INK.land; ctx.fill();
      ctx.lineWidth = 1; ctx.strokeStyle = INK.coast; ctx.stroke();
    }
    ctx.restore();
    ctx.globalAlpha = 1;
    this.drawTiles();
    this.placePins();
  }

  /** The tiles in view, over the built-in map, which stays visible wherever a tile is missing. */
  drawTiles() {
    if (!this.o.tiles) return;
    const { ctx, w, h, k, dpr } = this;
    const zoom = zoomOf(k), on = zoom >= TILE_MIN;
    this.credit.hidden = !on;
    clearTimeout(this.tileTimer);
    if (!on) return;
    const z = Math.min(Math.round(zoom + (dpr > 1 ? 0.4 : 0)), TILE_MAX), n = 2 ** z, size = (2 * Math.PI * k) / n;
    const left = this.tx - Math.PI * k, top = this.ty - Math.PI * k;
    const view = [];
    for (let y = Math.max(0, Math.floor(-top / size)); y <= Math.min(n - 1, Math.floor((h - 1 - top) / size)); y++)
      for (let x = Math.floor(-left / size); x <= Math.floor((w - 1 - left) / size); x++) view.push([z, ((x % n) + n) % n, y, x]);
    // whole screen pixels, so that no seams show between tiles
    const px = (v) => Math.round(v * dpr) / dpr;
    for (const [, x, y, col] of view) {
      const x0 = px(left + col * size), y0 = px(top + y * size), x1 = px(left + (col + 1) * size), y1 = px(top + (y + 1) * size);
      // until a tile arrives, the part of a coarser one that covers it, already loaded for an earlier view
      for (let up = 0; up <= 6 && z - up >= 0; up++) {
        const t = this.tiles.get(`${z - up}/${x >> up}/${y >> up}`);
        if (!t?.ready) continue;
        const part = t.img.naturalWidth / 2 ** up;
        ctx.drawImage(t.img, (x % 2 ** up) * part, (y % 2 ** up) * part, part, part, x0, y0, x1 - x0, y1 - y0);
        break;
      }
    }
    // Only what is on screen is asked for, and only once the map has come to rest.
    this.tileTimer = setTimeout(() => this.loadTiles(view), 150);
  }

  loadTiles(view) {
    const wanted = new Set(view.map(([z, x, y]) => `${z}/${x}/${y}`));
    this.dropTiles((key, t) => !t.ready && !t.failed && !wanted.has(key));
    for (const key of wanted) {
      const had = this.tiles.get(key);
      if (had && !(had.failed && performance.now() - had.failed > 30000)) {
        this.tiles.delete(key); // most recently used last
        this.tiles.set(key, had);
        continue;
      }
      const [z, x, y] = key.split("/"), img = new Image(), t = { img, ready: false, failed: 0 };
      this.tiles.set(key, t);
      img.decoding = "async";
      img.referrerPolicy = "strict-origin-when-cross-origin"; // the tile server asks for the site's address; the page's own stays private
      img.onload = () => { t.ready = true; if (!this.dead) this.schedule(); };
      img.onerror = () => { t.failed = performance.now(); };
      img.src = this.o.tiles.replace("{z}", z).replace("{x}", x).replace("{y}", y);
    }
    let extra = this.tiles.size - TILE_KEEP;
    this.dropTiles((key) => extra > 0 && !wanted.has(key) && extra-- > 0);
  }

  /** Forgets the tiles that match, stopping any that are still loading. */
  dropTiles(match) {
    for (const [key, t] of this.tiles) {
      if (!match(key, t)) continue;
      t.img.onload = t.img.onerror = null;
      if (!t.ready) t.img.removeAttribute("src");
      this.tiles.delete(key);
    }
  }

  placePins() {
    const { w, h, k } = this;
    const W = 2 * Math.PI * k, edge = 8;
    const placed = [];
    const order = this.sites.map((s, i) => i).sort((a, b) =>
      (this.sites[b].slug === this.o.selected) - (this.sites[a].slug === this.o.selected) ||
      (this.sites[b].dive_count ?? 0) - (this.sites[a].dive_count ?? 0) ||
      String(this.sites[b].last_dived || "").localeCompare(String(this.sites[a].last_dived || "")));
    // first pass: where every pin sits, so labels can avoid other pins too
    for (const s of this.sites) {
      let px = this.tx + s.lng * D2R * k;
      while (px < 0) px += W;
      while (px > w) px -= W;
      s._xy = [px, this.ty - k * my(s.lat)];
    }
    for (const i of order) {
      const s = this.sites[i], el = this.pinEls[i];
      const [x, y] = s._xy;
      const inside = x > edge && x < w - edge && y > edge && y < h - edge;
      el.hidden = !inside;
      if (!inside) continue;
      el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
      const label = el.querySelector(".pin-label");
      if (!label) continue;
      const lw = (el._lw ??= label.offsetWidth || 120), lh = LABEL_H, g = LABEL_GAP;
      const cx = Math.min(Math.max(x - lw / 2, edge), w - edge - lw);
      const spots = {
        right: [x + g, y - lh / 2, x + g + lw, y + lh / 2],
        left: [x - g - lw, y - lh / 2, x - g, y + lh / 2],
        above: [cx, y - g - lh, cx + lw, y - g],
        below: [cx, y + g, cx + lw, y + g + lh],
      };
      const free = (r) => r[0] >= edge && r[2] <= w - edge && r[1] >= edge && r[3] <= h - edge &&
        !placed.some((q) => r[0] < q[2] + 6 && r[2] > q[0] - 6 && r[1] < q[3] + 4 && r[3] > q[1] - 4) &&
        !this.sites.some((o, j) => j !== i && o._xy && o._xy[0] > r[0] - 10 && o._xy[0] < r[2] + 10 && o._xy[1] > r[1] - 10 && o._xy[1] < r[3] + 10);
      const side = ["right", "left", "above", "below"].find((key) => free(spots[key]));
      for (const key of ["left", "above", "below"]) el.classList.toggle("label-" + key, side === key);
      el.classList.toggle("is-quiet", !side);
      if (side) {
        placed.push(spots[side]);
        label.style.setProperty("--dx", side === "above" || side === "below" ? `${(cx - x).toFixed(1)}px` : "0px");
      }
      placed.push([x - 11, y - 11, x + 11, y + 11]);
    }
  }
}
