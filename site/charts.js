// Charts, the results table, the section bar and the reveal-on-scroll. Numbers come from data/charts.json and
// data/results.json, which scripts/site_data.py copies from the reports in docs/.
(function () {
  "use strict";
  const V = "?v=2026-12-23", $ = (s) => document.querySelector(s), INK = "#22201C", STORM = "#8C4A32", WET = "#2F5F73", UP = "#7D5F33", CALM = "#6A6456", CALM2 = "#A8A395";
  const f2 = (x) => x.toFixed(2), signed = (x) => (x < 0 ? "−" : "+") + Math.abs(x).toFixed(2), pct = (x) => (x * 100).toFixed(1) + "%";
  const getJSON = (n) => fetch(`data/${n}${V}`).then((r) => { if (!r.ok) throw new Error(n); return r.json(); });

  // ---- reveal once. The class that hides things first is set here, so nothing stays hidden if this file doesn't load
  document.documentElement.classList.add("motion");
  const seen = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("seen"); seen.unobserve(e.target); } }), { rootMargin: "0px 0px -12% 0px" });
  document.querySelectorAll(".rise").forEach((n) => seen.observe(n));

  // ---- section bar: a marker slides to the section being read
  const bar = $(".bar-in"), mark = $(".bar-mark"), links = [...bar.querySelectorAll("a")], targets = links.map((a) => $(a.hash));
  let current;
  function place(force) {
    let i = 0; targets.forEach((t, k) => { if (t.getBoundingClientRect().top < innerHeight * 0.35) i = k; });
    if (scrollY + innerHeight > document.documentElement.scrollHeight - 4) i = links.length - 1;
    if (i === current && !force) return;
    current = i;
    links.forEach((a, k) => { if (k === i) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    const a = links[i]; mark.style.transform = `translateX(${a.offsetLeft}px) scaleX(${a.offsetWidth})`;
    bar.scrollTo({ left: a.offsetLeft - (bar.clientWidth - a.offsetWidth) / 2, behavior: "auto" });
  }
  let tick = false;
  addEventListener("scroll", () => { if (!tick) { tick = true; requestAnimationFrame(() => { tick = false; place(); }); } }, { passive: true });
  addEventListener("resize", () => place(true)); place(); if (document.fonts) document.fonts.ready.then(() => place(true));

  // ---- small SVG helpers
  const svg = (w, h, alt, body) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${alt}">${body}</svg>`;
  const line = (x1, y1, x2, y2, c, extra) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${c}" ${extra || ""}/>`;
  const text = (x, y, s, c, anchor, extra) => `<text x="${x}" y="${y}" class="${c || ""}" text-anchor="${anchor || "start"}" ${extra || ""}>${s}</text>`;
  const legend = (items) => `<ul class="legend">${items.map(([c, l, k]) => `<li><i class="${k || ""}" style="${k ? "border-color" : "background"}:${c}"></i>${l}</li>`).join("")}</ul>`;
  const table = (cap, head, rows) => `<details><summary>The numbers</summary><div class="scroll"><table><caption>${cap}</caption><thead><tr>${head.map((h, i) => `<th class="${i ? "n" : ""}" scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i ? "n" : ""}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;

  // draw(width) returns the chart's HTML; it is drawn again when the width changes, so type stays the same size on a phone
  function mount(id, extra, draw, after) {
    const box = $(id); let w = 0; box.insertAdjacentHTML("afterend", extra);
    new ResizeObserver(() => { const n = Math.round(box.clientWidth); if (n && n !== w) { w = n; box.innerHTML = draw(w, box.dataset.alt); if (after) after(box, w); } }).observe(box);
  }

  // ---- 1. storm against no storm: bars that start at chance
  function controls(d) {
    const S = [["storm", STORM, "Across the storm, 5 to 17 Oct 2026"], ["calm_2026", CALM, "No storm, 11 to 23 Sep 2026"], ["calm_2025", CALM2, "No storm, 22 Oct to 3 Nov 2025"]];
    mount("#chart-controls", table("AUC, damaged against intact forest", ["", "Storm", "Sep 2026", "Oct 2025"], d.map((g) => [g.group, f2(g.storm), f2(g.calm_2026), f2(g.calm_2025)])), (w, alt) => {
      const bh = 17, gh = 3 * (bh + 4) + 42, H = d.length * gh + 34, x = (v) => (v - 0.5) / 0.4 * (w - 46);
      let b = "";
      for (const t of [0.6, 0.7, 0.8, 0.9]) b += line(x(t), 0, x(t), H - 24, "grid") + text(x(t), H - 6, t.toFixed(1), "", "middle");
      d.forEach((g, i) => {
        const y0 = i * gh; b += text(0, y0 + 16, g.group, "head halo") + line(0.5, y0 + 26, 0.5, y0 + 28 + 3 * (bh + 4), "base");
        S.forEach(([k, c], j) => { const y = y0 + 28 + j * (bh + 4), e = x(g[k]); b += `<rect class="grow" style="--d:${j * 0.09}s" x="0" y="${y}" width="${e}" height="${bh}" fill="${c}"/>` + text(e + 7, y + 13, f2(g[k]), "strong halo fade", "start", `style="--d:.5s"`); });
      });
      b += text(0, H - 6, w > 520 ? "0.5, chance" : "0.5");
      return legend(S.map(([, c, l]) => [c, l])) + svg(w, H, alt, b);
    });
  }

  // ---- 2. does the signal last: two small panels
  function persistence(d) {
    const day = (s) => (Date.UTC(2026, +s.slice(0, 2) - 1, +s.slice(3)) - Date.UTC(2026, 9, 17)) / 864e5, date = (s) => +s.slice(3) + (s[0] === "1" && s[1] === "0" ? " Oct" : " Nov");
    const S = [["nisar_hv", STORM, "NISAR HV", ""], ["nisar_hh", STORM, "NISAR HH", "5 4"], ["s1_vh", WET, "Sentinel-1 VH", ""]];
    const rows = d.flatMap((p) => S.map(([k, , n]) => [`${p.domain}, ${n}`, ...p[k].map(([t, v]) => `${signed(v)} (${date(t)})`)]));
    mount("#chart-persistence", table("Damaged minus intact forest, dB", ["", "First date", "Second date"], rows), (w, alt) => {
      const two = w >= 560, pw = two ? (w - 44) / 2 : w, ph = 268, H = two ? ph : 2 * ph + 8; let b = "";
      d.forEach((p, i) => {
        const L0 = 30, R = 46, T = 40, B = 30, x = (t) => L0 + 26 + day(t) / 22 * (pw - L0 - R - 26), y = (v) => T + (1.15 - v) / 1.15 * (ph - T - B); let g = text(0, 16, p.domain, "head");
        for (const t of [0, 0.5, 1]) g += line(L0, y(t), pw - 6, y(t), t ? "grid" : "base") + text(L0 - 8, y(t) + 4, t ? t.toFixed(1) : "0", "", "end");
        g += `<rect x="${L0}" y="${y(p.calm[1])}" width="${pw - 6 - L0}" height="${y(p.calm[0]) - y(p.calm[1])}" fill="${CALM2}" opacity=".75"/>`;
        for (const t of ["10-17", "10-29", "11-08"]) g += text(x(t), ph - 8, date(t), "", "middle");
        S.forEach(([k, c, , dash], j) => {
          const [[t1, v1], [t2, v2]] = p[k], close = k === "nisar_hh" && Math.abs(v2 - p.nisar_hv[1][1]) < 0.12;
          g += dash ? `<line class="fade" x1="${x(t1)}" y1="${y(v1)}" x2="${x(t2)}" y2="${y(v2)}" stroke="${c}" stroke-width="2" stroke-dasharray="${dash}"/>` : `<line class="draw" pathLength="1" x1="${x(t1)}" y1="${y(v1)}" x2="${x(t2)}" y2="${y(v2)}" stroke="${c}" stroke-width="2.5" style="--d:${j * 0.15}s"/>`;
          for (const [t, v] of p[k]) g += `<circle class="fade" cx="${x(t)}" cy="${y(v)}" r="4" fill="${dash ? "#EDEDE7" : c}" stroke="${c}" stroke-width="1.8"/>`;
          const end = k === "s1_vh" ? [x(t2) + 9, y(v2) + 4, "start"] : [x(t1), y(v1) + (k === "nisar_hh" && v1 < 0.2 ? -10 : -11), "middle"];
          g += text(end[0], end[1], signed(k === "s1_vh" ? v2 : v1), "strong halo fade", end[2]);
          if (k !== "s1_vh") g += text(x(t2), y(v2) + (close ? 21 : -11), signed(v2), "strong halo fade", "middle");
        });
        b += `<g transform="translate(${two ? i * (pw + 44) : 0} ${two ? 0 : i * (ph + 8)})">${g}</g>`;
      });
      return legend([[STORM, "NISAR HV", "ln"], [STORM, "NISAR HH", "ln dash"], [WET, "Sentinel-1 VH, orbit 92", "ln"], [CALM2, "NISAR HV, no storm"]]) + `<p class="label" style="margin:0 0 10px">Damaged minus intact forest, dB</p>` + svg(w, H, alt, b);
    });
  }

  // ---- 3. wind and damage on one distance axis: gusts above, damage below, with a readout that follows the pointer
  function wind(d) {
    const B = d.bins, K = [["wetland", WET, "Woody wetland"], ["upland", UP, "Upland forest"], ["all", INK, "All forest"]], side = (k) => `${Math.abs(k)} km ${k < 0 ? "west" : "east"}`;
    const rest = "Move along the chart, or use the arrow keys, to read each 5 km bin.";
    mount("#chart-wind", table("Share of forest in the damage mask, by 5 km bin", ["Bin center", "All forest", "Upland", "Wetland"], B.map((q) => [side(q.km), pct(q.all), pct(q.upland), pct(q.wetland)])), (w, alt) => {
      const L0 = 34, R = 8, x = (k) => L0 + (k + 105) / 180 * (w - L0 - R), g0 = 24, g1 = 158, yG = (g) => g1 - (g - 20) / 90 * (g1 - g0), p0 = 206, p1 = 392, yP = (s) => p1 - s / 0.5 * (p1 - p0), H = 446;
      let b = text(0, 12, "Peak gust, kt", "strong") + text(0, 194, "Forest in the damage mask, %", "strong");
      for (const g of [40, 70, 100]) b += line(L0, yG(g), w - R, yG(g), "grid") + text(L0 - 8, yG(g) + 4, g, "", "end");
      for (const s of [0, 0.1, 0.2, 0.3, 0.4]) b += line(L0, yP(s), w - R, yP(s), "grid") + text(L0 - 8, yP(s) + 4, s * 100, "", "end");
      for (const k of w > 520 ? [-100, -75, -50, -25, 25, 50, 75] : [-100, -50, 50]) b += text(x(k), p1 + 20, Math.abs(k), "", k === 75 ? "end" : "middle");
      b += line(x(0), g0 - 6, x(0), p1, "base") + text(x(0), p1 + 20, "track", "strong", "middle") + text(x(-52), p1 + 42, "km west of the track", "", "middle") + text(x(38), p1 + 42, w > 520 ? "km east of the track" : "km east", "", "middle");
      for (const [k, c] of K) b += `<polyline class="draw" pathLength="1" fill="none" stroke="${c}" stroke-width="${k === "all" ? 1.6 : 2.5}" stroke-linejoin="round" points="${B.map((q) => `${x(q.km).toFixed(1)},${yP(q[k]).toFixed(1)}`).join(" ")}"/>`;
      const tag = { Jay: [-9, 4, "end"], "Oriole Beach": [2, -10, "start"], "Whiting Field South": [10, 9, "start"], Pensacola: [-9, 4, "end"], "Eglin AFB": [9, -2, "start"], Destin: [9, 10, "start"] };
      for (const s of d.stations) {
        b += `<circle class="fade" cx="${x(s.km)}" cy="${yG(s.gust)}" r="5" fill="${s.sparse ? "#EDEDE7" : STORM}" stroke="${s.sparse ? STORM : "#EDEDE7"}" stroke-width="1.5"><title>${s.name}, ${s.gust} kt</title></circle>`;
        const t = tag[s.name]; if (t) b += text(x(s.km) + t[0], yG(s.gust) + t[1], w > 520 ? s.name : s.name.replace(" Field South", "").replace(" AFB", ""), "halo fade", t[2]);
      }
      b += `<g class="cursor" visibility="hidden">${line(0, g0 - 6, 0, p1, "", `stroke="${INK}" stroke-dasharray="2 3"`)}${K.map(([k, c]) => `<circle data-k="${k}" r="4.5" fill="${c}" stroke="#EDEDE7" stroke-width="1.5"/>`).join("")}</g>`;
      b += `<rect class="hit" x="${L0}" y="${g0 - 6}" width="${w - L0 - R}" height="${p1 - g0 + 6}" fill="transparent" tabindex="0" role="slider" aria-label="Distance from the track" aria-valuemin="0" aria-valuemax="${B.length - 1}" aria-valuenow="0" aria-valuetext="${rest}"/>`;
      return legend(K.map(([, c, l]) => [c, l, "ln"])) + `<p class="readout">${rest}</p>` + svg(w, H, alt, b).replace('role="img"', 'role="group"');
    }, (box, w) => {
      const hit = box.querySelector(".hit"), cur = box.querySelector(".cursor"), out = box.querySelector(".readout"), L0 = 34, R = 8; let i = -1;
      const x = (k) => L0 + (k + 105) / 180 * (w - L0 - R), y = (s) => 392 - s / 0.5 * 186;
      function at(n) {
        i = Math.max(0, Math.min(B.length - 1, n)); const q = B[i], s = `${side(q.km)}: all forest ${pct(q.all)}, upland ${pct(q.upland)}, wetland ${pct(q.wetland)}`;
        cur.setAttribute("visibility", "visible"); const l = cur.querySelector("line"); l.setAttribute("x1", x(q.km)); l.setAttribute("x2", x(q.km));
        cur.querySelectorAll("circle").forEach((c) => { c.setAttribute("cx", x(q.km)); c.setAttribute("cy", y(q[c.dataset.k])); });
        out.textContent = s; hit.setAttribute("aria-valuenow", i); hit.setAttribute("aria-valuetext", s);
      }
      const move = (e) => { const r = hit.getBoundingClientRect(); at(Math.floor((e.clientX - r.left) / r.width * B.length)); };
      const off = () => { cur.setAttribute("visibility", "hidden"); out.textContent = rest; };
      hit.addEventListener("pointermove", move); hit.addEventListener("pointerdown", move);
      hit.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") off(); }); hit.addEventListener("blur", off);
      hit.addEventListener("keydown", (e) => { const step = { ArrowLeft: -1, ArrowRight: 1, Home: -99, End: 99 }[e.key]; if (step) { e.preventDefault(); at(i < 0 ? B.findIndex((q) => q.km > -60) : i + step); } });
    });
  }

  // ---- results: the final test on hand labels, then the F1 scores and the second test folded away
  function results(d) {
    const NOTE = { Threshold: "one layer, no training", "U-Net v2": "neural network, labels as amended", "U-Net v1": "neural network, first design", "GBM v2": "boosted trees, labels as amended", "GBM v1": "boosted trees, first design" };
    const LO = 0.3, pos = (v) => Math.max(0, Math.min(100, (v - LO) / (1 - LO) * 100)), span = (m) => `${f2(m.ci95[0])}–${f2(m.ci95[1])}`;
    const bar = (m) => `<div class="score" title="95% interval ${span(m)}"><b>${f2(m.value)}</b><small class="ci">${span(m)}</small><span class="range"><s style="left:${pos(0.5)}%"></s><i style="left:${pos(m.ci95[0])}%;width:${pos(m.ci95[1]) - pos(m.ci95[0])}%"></i><u style="left:${pos(m.value)}%"></u></span></div>`;
    const plain = (m) => `<b>${f2(m.value)}</b> <small>${span(m)}</small>`;
    function grid(caption, head, cells) {
      let group = "", rows = "";
      for (const r of d.rows) {
        if (r.group !== group) { group = r.group; rows += `<tr class="group"><th colspan="${head.length + 1}" scope="rowgroup">${group} <small>${NOTE[group] || ""}</small></th></tr>`; }
        rows += `<tr><td>${r.name}</td>${cells(r).map((c) => `<td class="n">${c}</td>`).join("")}</tr>`;
      }
      return `<table><caption>${caption}</caption><thead><tr><th scope="col">Method</th>${head.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
    }
    const D = ["upland", "wetland"], fold = (title, t) => `<details><summary>${title}</summary><div class="scroll">${t}</div></details>`;
    $("#results-table").innerHTML = grid('AUC against hand labels from aerial photos, with 95% intervals<span class="wide">. The line runs from 0.3 to 1.0, and the tick marks 0.5, chance</span>', ["Upland", "Wetland"], (r) => D.map((k) => bar(r.hand[k].auc)));
    $("#results-more").innerHTML = [["5.6", "ai"], ["5.5", "ai_second"]].map(([v, t]) => fold(`Scores against Claude Opus ${v}'s labels, 400 cells`, grid(`AUC against labels by Claude Opus ${v}, an AI model, with 95% intervals`, ["Upland", "Wetland"], (r) => D.map((k) => plain(r[t][k].auc))))).join("")
      + fold("F1 scores on the hand labels", grid("F1 for the damaged class at each method's frozen threshold, with 95% intervals", ["Upland", "Wetland"], (r) => D.map((k) => plain(r.hand[k].f1))));
  }

  getJSON("charts.json").then((d) => { controls(d.controls); persistence(d.persistence); wind(d.wind); })
    .catch(() => {});   // the still figures in the page stay
  getJSON("results.json").then(results).catch(() => {});   // the link to the scores stays
})();
