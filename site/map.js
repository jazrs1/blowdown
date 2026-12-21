// The map. Order of importance: the study data (Leaflet images and lines) never waits on, or fails with, the detailed
// basemap. That basemap (OpenFreeMap through MapLibre, about 1 MB and WebGL) is added last, and only as decoration.
(function () {
  "use strict";
  const DATA_VERSION = "2026-12-21";   // change when files in site/data change, so browsers drop their cached copies
  const MAPLIBRE = [   // [url, integrity]; both pinned. MapLibre 6 is ES modules only, which the Leaflet plugin can't use.
    ["https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.2/dist/maplibre-gl.js", "sha384-X6kbdejl82fAIaiA17OIV7LfhWyT6rQvwuUjE6h1+vcrMM+DMjVkzy6lgHDrNksF"],
    ["https://cdn.jsdelivr.net/npm/@maplibre/maplibre-gl-leaflet@0.1.4/leaflet-maplibre-gl.js", "sha384-tXYNKOHx4T02jMP7YYCtBxPIv1B5gaA5mcVPBzqMp6d7VzWzxJgI2aWF/nJLrQdS"]
  ];
  const CREDIT = '<a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openmaptiles.org/">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
  const RDBU = "linear-gradient(90deg,#2166ac,#92c5de,#f7f7f7,#f4a582,#b2182b)", BRBG = "linear-gradient(90deg,#8c510a,#dfc27d,#f5f5f5,#80cdc1,#01665e)";
  const VIEWS = {
    damage: { files: ["damage.png"], ramp: "var(--damage)", ends: [], text: "Forest that lost greenness and burn ratio after the storm, from Sentinel-2. The provisional reference." },
    nisar: { files: ["nisar_hv.png"], ramp: RDBU, ends: ["−2 dB", "0", "+2 dB"], text: "NISAR HV, after minus before. Red means brighter after the storm." },
    s1: { files: ["s1_vh.png"], ramp: RDBU, ends: ["−2 dB", "0", "+2 dB"], text: "Sentinel-1 VH, after minus before. Red means brighter after the storm." },
    ndvi: { files: ["s2_ndvi.png"], ramp: BRBG, ends: ["−0.25", "0", "+0.25"], text: "Sentinel-2 NDVI, after minus before. Brown means greenness lost." },
    compare: { files: ["s2_before.jpg", "s2_after.jpg"], text: "Sentinel-2 in true color: September to early October, then mid October to early November." }
  };
  const $ = (s) => document.querySelector(s), el = $("#map"), key = $("#key"), statusEl = $("#map-status");
  const say = (msg, retry) => {
    statusEl.textContent = msg;
    if (retry) { const b = document.createElement("button"); b.type = "button"; b.textContent = "Try again"; b.onclick = retry; statusEl.append(" ", b); }
  };
  if (!window.L) { say("The map code did not load. Reloading the page usually fixes this."); return; }

  const still = matchMedia("(prefers-reduced-motion: reduce)").matches, touch = matchMedia("(pointer: coarse)").matches;
  const wide = () => matchMedia("(min-width: 900px)").matches;
  const map = L.map(el, { zoomControl: false, scrollWheelZoom: false, dragging: !touch, minZoom: 7.5, maxZoom: 13, zoomSnap: 0.25, zoomDelta: 0.5 });
  L.control.zoom({ position: "topright" }).addTo(map);
  map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
  map.on("focus", () => map.scrollWheelZoom.enable()).on("blur", () => map.scrollWheelZoom.disable());
  // bottom to top: land, detailed basemap (tilePane, 200), county lines, imagery, change, sealed areas, track and stations
  for (const [name, z] of [["land", 150], ["lines", 250], ["imagery", 380], ["change", 400], ["held", 450], ["marks", 500]]) map.createPane(name).style.zIndex = z;
  const marks = L.svg({ pane: "marks" });

  const getJSON = (name) => fetch(`data/${name}?v=${DATA_VERSION}`).then((r) => { if (!r.ok) throw new Error(name); return r.json(); });
  const only = (g, kind) => ({ type: "FeatureCollection", features: g.features.filter((f) => f.properties.kind === kind) });

  // ---- basemap
  getJSON("basemap_lines.json").then((g) => {
    L.geoJSON(only(g, "land"), { pane: "land", interactive: false, style: { stroke: false, fillColor: "#F4F4EF", fillOpacity: 1 } }).addTo(map);
    L.geoJSON(only(g, "county"), { pane: "lines", interactive: false, style: { color: "#D6D2C6", weight: 1 } }).addTo(map);
    L.geoJSON(only(g, "state"), { pane: "lines", interactive: false, style: { color: "#A8A395", weight: 1.4 } }).addTo(map);
    for (const f of only(g, "place").features) {
      const [lng, lat] = f.geometry.coordinates;
      const west = f.properties.name === "Pensacola" || f.properties.name === "Monroeville";
      L.tooltip({ permanent: true, direction: west ? "left" : "right", offset: [west ? -10 : 10, 0], className: "map-word place", interactive: false, pane: "marks" }).setLatLng([lat, lng]).setContent(f.properties.name).addTo(map);
    }
  }).catch(() => {});   // the study data still draws on a plain background

  const script = ([src, integrity]) => new Promise((ok, no) => {
    const s = document.createElement("script");
    Object.assign(s, { src, integrity, crossOrigin: "anonymous", onload: ok, onerror: no }); document.head.append(s);
  });
  async function detailedBasemap() {
    if (!document.createElement("canvas").getContext("webgl2")) return;
    const style = await getJSON("basemap_style.json");
    for (const s of MAPLIBRE) await script(s);
    const layer = L.maplibreGL({ style, attributionControl: { customAttribution: CREDIT }, interactive: false });
    layer.addTo(map);
    layer.getMaplibreMap().once("idle", () => {   // "idle" also fires when every tile failed, so look for a drawn one
      if (layer.getMaplibreMap().queryRenderedFeatures().length) el.classList.add("detailed"); else map.removeLayer(layer);
    });
  }

  // ---- study data
  let bounds, view = "damage", shown = [], seq = 0;
  const overlays = {}, extras = {};
  function overlay(file, shade) {
    const id = file + (shade ? "+" : "");
    return overlays[id] = overlays[id] || L.imageOverlay(`data/${file}?v=${DATA_VERSION}`, bounds, { pane: /jpg$/.test(file) ? "imagery" : "change", opacity: 0, className: "ov" + (shade ? " ov-shade" : ""), zIndex: shade ? 2 : 1 });
  }
  function load(o) {   // resolves once the picture is decoded; a failed one is forgotten, so choosing it again retries
    o._ready = o._ready || new Promise((ok, no) => o.once("load", ok).once("error", no)).catch((e) => { o._ready = null; map.removeLayer(o); for (const k in overlays) if (overlays[k] === o) delete overlays[k]; throw e; });
    o.addTo(map); return o._ready;
  }
  const hide = (o) => { o.setOpacity(0); setTimeout(() => { if (!o.options.opacity) map.removeLayer(o); }, still ? 0 : 460); };

  function drawKey(v) {
    const q = VIEWS[v];
    key.innerHTML = (v === "compare"
      ? '<div class="slider-row"><span class="label">Before</span><input type="range" id="split" min="0" max="100" step="1" aria-label="Divider between the before and after images"><span class="label">After</span></div>'
      : `<div class="key-ramp" style="background:${q.ramp}"></div><div class="key-ends label">${q.ends.map((e) => `<span>${e}</span>`).join("")}</div>`) + `<p class="key-text">${q.text}</p>`;
    if (v === "compare") { const s = $("#split"); s.value = split; s.addEventListener("input", () => { split = +s.value; placeSplit(); }); }
  }
  async function show(v) {
    const mine = ++seq, next = VIEWS[v].files.map((f) => overlay(f));
    view = v; say(""); drawKey(v); key.classList.add("loading");
    try { await Promise.all(next.map(load)); } catch (e) { 
      if (mine !== seq) return;
      key.classList.remove("loading"); divider.hidden = true; shown.forEach(hide); shown = [];   // don't leave another layer under this one's key
      say("That layer did not load.", () => show(v)); return;
    }
    if (mine !== seq) { next.filter((o) => !shown.includes(o)).forEach((o) => map.removeLayer(o)); return; }
    key.classList.remove("loading");
    next.forEach((o) => o.addTo(map));   // an earlier, overtaken choice of the same view may have taken it off again
    shown.filter((o) => !next.includes(o)).forEach(hide);
    shown = next;
    divider.hidden = v !== "compare"; el.classList.toggle("photo", v === "compare");
    if (v === "compare") placeSplit();
    requestAnimationFrame(() => { if (mine === seq) next.forEach((o) => o.setOpacity(v === "compare" ? 1 : 0.92)); });
  }
  function setExtra(name, on) {
    if (name === "shade") {
      const o = overlay("damage.png", true);
      const box = $("[data-extra=shade]");
      if (on) load(o).then(() => requestAnimationFrame(() => { if (box.checked) o.setOpacity(0.42); else hide(o); }), () => { box.checked = false; say("The damage mask did not load."); }); else hide(o);
    } else if (on) extras[name].addTo(map); else map.removeLayer(extras[name]);
  }

  // ---- before and after divider: drag it on the map, or use the slider in the panel
  let split = 50, dragging = false;
  const divider = L.DomUtil.create("div", "split-line", el);
  divider.hidden = true;
  divider.innerHTML = '<span class="split-tag split-before">Before</span><span class="split-tag split-after">After</span><span class="split-grip"></span>';
  L.DomEvent.disableClickPropagation(divider);
  function span() {   // 0 to 100 runs across the part of the image that is on screen
    const a = map.latLngToContainerPoint(bounds.getNorthWest()).x, b = map.latLngToContainerPoint(bounds.getSouthEast()).x, lo = Math.max(0, a), hi = Math.min(map.getSize().x, b);
    return hi - lo > 20 ? [lo, hi, a] : [0, map.getSize().x, a];
  }
  function placeSplit() {
    if (view !== "compare") return;
    const [lo, hi, left] = span(), x = Math.round(lo + (hi - lo) * split / 100), cut = Math.max(0, x - left);
    divider.style.left = x + "px";
    const [before, after] = VIEWS.compare.files.map((f) => overlay(f).getElement());
    if (before) before.style.clipPath = `inset(0 calc(100% - ${cut}px) 0 0)`;
    if (after) after.style.clipPath = `inset(0 0 0 ${cut}px)`;
  }
  const dragTo = (x) => { const [lo, hi] = span(); split = Math.max(0, Math.min(100, (x - el.getBoundingClientRect().left - lo) / (hi - lo) * 100)); $("#split").value = split; placeSplit(); };
  const setDrag = (on) => { dragging = on; divider.classList.toggle("dragging", on); if (!touch) map.dragging[on ? "disable" : "enable"](); };
  divider.addEventListener("pointerdown", (e) => { setDrag(true); try { divider.setPointerCapture(e.pointerId); } catch (_) { /* pointer already gone */ } dragTo(e.clientX); e.preventDefault(); });
  divider.addEventListener("pointermove", (e) => { if (dragging) dragTo(e.clientX); });
  for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) divider.addEventListener(t, () => dragging && setDrag(false));
  map.on("move zoomend resize", placeSplit).on("zoomanim", () => { divider.style.opacity = 0; }).on("zoomend", () => { divider.style.opacity = 1; });

  // ---- one finger scrolls the page, two move the map
  if (touch) {
    const hint = L.DomUtil.create("div", "two-finger", el); hint.textContent = "Use two fingers to move the map"; let t;
    el.addEventListener("touchmove", (e) => { if (e.touches.length > 1 || dragging) return; hint.classList.add("on"); clearTimeout(t); t = setTimeout(() => hint.classList.remove("on"), 700); }, { passive: true });
  }

  function vectors(track, stations, held, study) {
    L.geoJSON(study, { pane: "held", interactive: false, style: { color: "#6A6456", weight: 1, dashArray: "3 3", fill: false } }).addTo(map);
    const sealed = L.geoJSON(held, {
      pane: "held", interactive: false, style: { color: "#6A6456", weight: 1, fillOpacity: 1, className: "sealed-area" },
      onEachFeature: (f, l) => l.bindTooltip(f.properties.label.replace("out until ", "out\nuntil\n"), { permanent: true, direction: "center", className: "map-word sealed-word", pane: "marks" })
    }).addTo(map);
    const svg = sealed.getLayers()[0]._path.ownerSVGElement;
    svg.insertAdjacentHTML("afterbegin", '<defs><pattern id="sealed-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#DCD9CF"/><rect width="1.6" height="7" fill="#C4C0B3"/></pattern></defs>');
    const fit = () => sealed.eachLayer((l) => { const b = l.getBounds(), w = map.latLngToContainerPoint(b.getNorthEast()).x - map.latLngToContainerPoint(b.getSouthWest()).x; l.getTooltip().setOpacity(w > 58 ? 1 : 0); });
    map.on("zoomend", fit); fit();

    const time = (t) => `${+t.slice(6, 8)} Oct ${t.slice(8, 10)}:00 UTC`;
    const dot = (r, fill) => (f, ll) => L.circleMarker(ll, { renderer: marks, pane: "marks", radius: r, color: "#22201C", weight: r > 4 ? 2 : 1.2, fillColor: fill, fillOpacity: 1 });
    const line = L.geoJSON(only(track, "track"), { interactive: false, style: { renderer: marks, pane: "marks", color: "#22201C", weight: 2.5 } });
    extras.track = L.layerGroup([line,
      L.geoJSON(only(track, "fix"), { pointToLayer: dot(3.5, "#EDEDE7"), onEachFeature: (f, l) => l.on("add", () => l.getElement().setAttribute("tabindex", -1)).bindTooltip(`${time(f.properties.time)}, ${f.properties.vmax_kt} kt`) }),
      L.geoJSON(only(track, "landfall"), { pointToLayer: dot(6, "#22201C"), onEachFeature: (f, l) => l.bindTooltip("Landfall, " + f.properties.note) })]);

    extras.stations = L.layerGroup();
    L.geoJSON(stations, {
      pointToLayer: (f, ll) => L.circleMarker(ll, { renderer: marks, pane: "marks", radius: 4 + Math.max(0, f.properties.gust_kt - 30) / 12, color: f.properties.sparse ? "#8C4A32" : "#fff", weight: 1.5, fillColor: f.properties.sparse ? "#fff" : "#8C4A32", fillOpacity: 1 }),
      onEachFeature: (f, l) => {
        const p = f.properties, name = p.name.split(" (")[0], g = Math.round(p.gust_kt);
        l.bindPopup(`<b>${p.name}</b><br>Peak gust ${p.gust_kt.toFixed(1)} kt<br>${p.source}${p.approx ? ". Location approximate." : ""}${p.sparse ? ". Few reports during the storm; the station may have failed." : ""}`);
        if (p.gust_kt > 90) l.bindTooltip(wide() ? `${name} ${g} kt` : `${g} kt`, { permanent: true, direction: "right", offset: [9, 0], className: "map-word gust" });
        else l.bindTooltip(`${name} ${g} kt`);
        l.on("add", () => { const n = l.getElement(); n.setAttribute("tabindex", 0); n.setAttribute("role", "button"); n.setAttribute("aria-label", `${name}, peak gust ${g} knots`); n.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); l.openPopup(); } }; });
        extras.stations.addLayer(l);
      }
    });
    return line;
  }
  function drawIn(line) {   // the track draws itself south to north, once
    const path = line.getLayers()[0].getElement(); if (still || !path || !path.getTotalLength) return;
    const n = path.getTotalLength(), a = path.animate([{ strokeDasharray: `${n} ${n}`, strokeDashoffset: n }, { strokeDasharray: `${n} ${n}`, strokeDashoffset: 0 }], { duration: 1600, easing: "cubic-bezier(.4,0,.2,1)" });
    map.once("zoomstart", () => a.cancel());
  }

  function start() {
    Promise.all(["layers.json", "track.geojson", "stations.geojson", "heldout.geojson", "study.geojson"].map(getJSON)).then(([meta, track, stations, held, study]) => {
      bounds = L.latLngBounds(meta.bounds);
      const frame = () => map.fitBounds(bounds, { paddingTopLeft: [wide() ? $("#map-panel").offsetWidth + $("#map-panel").offsetLeft : 6, 6], paddingBottomRight: [touch || !wide() ? 6 : 40, 6], animate: false });
      frame(); map.setMaxBounds(bounds.pad(1.2));
      const line = vectors(track, stations, held, study);
      document.querySelectorAll("[data-extra]").forEach((c) => { c.addEventListener("change", () => setExtra(c.dataset.extra, c.checked)); if (c.checked) setExtra(c.dataset.extra, true); });
      document.querySelectorAll("[name=view]").forEach((r) => r.addEventListener("change", () => show(r.value)));
      const asked = /[?&]compare\b/.test(location.search) ? "compare" : (/[?&]view=(\w+)/.exec(location.search) || [])[1];   // ?compare or ?view=nisar
      const first = document.querySelector(`[name=view][value=${Object.hasOwn(VIEWS, asked || "") ? asked : $("[name=view]:checked").value}]`);
      first.checked = true; show(first.value); drawIn(line);
      detailedBasemap().catch(() => {});   // on any failure the simple basemap stays
    }).catch(() => { drawKey("damage"); say("The map data did not load. Reloading the page usually fixes this."); });
  }
  drawKey("damage"); key.classList.add("loading");
  // Nothing is fetched until the map is about a screen away.
  const io = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { io.disconnect(); start(); } }, { rootMargin: "800px 0px" });
  io.observe(el);
})();
