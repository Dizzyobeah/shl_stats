"use client";
// The seasons race: cumulative seasons per team as an animated bar chart (custom SVG + requestAnimationFrame, ported from race.html).
// Bars grow continuously (no per-season steps), rows glide when the ranking changes and shrink as teams drop in, the logo sits at the
// bar's tip, and a name wider than the label column is squeezed to fit. Sized from its own box, so it fits any screen.
import { useEffect, useRef, useState } from "react";
import type { Race } from "@/lib/types";

const NS = "http://www.w3.org/2000/svg";

export function RaceChart({ data }: { data: Race }) {
  const box = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const ctl = useRef({ t: 0, playing: false, speed: 1 });
  const [playing, setPlaying] = useState(false);
  const [t, setT] = useState(0);
  const S = data.seasons.length;

  useEffect(() => {
    const svg = svgRef.current!, host = box.current!, ids = Object.keys(data.teams), topN = ids.length;
    let W = 0, H = 0, ROW = 0, LABEL = 0, X0 = 0, BARMAX = 0, LOGO = 0, rows = 8, scaleMax = 5, last = performance.now(), raf = 0;
    const el = (tag: string, attrs: Record<string, string | number>, parent: Element = svg) => {
      const e = document.createElementNS(NS, tag);
      for (const k in attrs) e.setAttribute(k, String(attrs[k]));
      parent.appendChild(e);
      return e as SVGGraphicsElement;
    };
    svg.replaceChildren();
    const state: Record<string, { g: Element; bar: Element; name: SVGTextContentElement; img: Element; val: Element; y: number | null; op: number; hasLogo: boolean }> = {};
    for (const id of ids) {
      const d = data.teams[id], colour = d.colour ?? "#888", g = el("g", {});
      const bar = el("rect", { rx: 4, fill: colour }, g);
      const name = el("text", { class: "name" }, g) as SVGTextContentElement;
      name.textContent = d.name;
      const img = d.logo ? el("image", { href: d.logo, preserveAspectRatio: "xMidYMid meet" }, g) : el("circle", { fill: colour, stroke: "#fff" }, g);
      const val = el("text", { class: "val" }, g);
      state[id] = { g, bar, name, img, val, y: null, op: 0, hasLogo: !!d.logo };
    }
    const season = el("text", { class: "season" });

    function layout() { // fit the chart to its box; runs on start, resize and whenever the row count changes
      W = host.clientWidth; H = Math.max(host.clientHeight, 200);
      ROW = Math.min(H / rows, 80); LOGO = ROW * 0.8;
      const phone = W < 640, fs = Math.max(phone ? 9 : 11, ROW * 0.4);
      LABEL = Math.min(W * (phone ? 0.28 : 0.16), fs * 8); X0 = LABEL + 12; BARMAX = Math.max(W - X0 - LOGO - fs * 3 - 20, 50);
      svg.setAttribute("width", String(W)); svg.setAttribute("height", String(H)); svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.style.setProperty("--fs", fs + "px");
      for (const id in state) {
        const s = state[id];
        if (s.hasLogo) { s.img.setAttribute("width", String(LOGO)); s.img.setAttribute("height", String(LOGO)); } else s.img.setAttribute("r", String(LOGO / 2 - 2));
        s.bar.setAttribute("height", String(ROW * 0.8)); s.bar.setAttribute("y", String(ROW * 0.1)); s.name.setAttribute("x", String(LABEL));
        s.name.removeAttribute("textLength"); // Swehockey's full club names are squeezed to fit, not cut off
        if (s.name.getComputedTextLength() > LABEL) { s.name.setAttribute("textLength", String(LABEL)); s.name.setAttribute("lengthAdjust", "spacingAndGlyphs"); }
      }
      season.setAttribute("x", String(W - 10)); season.setAttribute("y", String(H - 8)); (season as unknown as SVGElement).style.fontSize = ROW * 1.6 + "px";
    }
    const value = (id: string, t: number) => {
      const c = data.teams[id].counts, k = Math.min(Math.floor(t), S - 1), f = t - k;
      return c[k] + (c[Math.min(k + 1, S - 1)] - c[k]) * f;
    };
    let shown = -1;
    function frame(now: number) {
      const dt = Math.min(Math.max((now - last) / 1000, 0), 0.1); last = now; // the first timestamp can precede performance.now()
      const c = ctl.current;
      if (c.playing) { // 1× = one season per second
        c.t += c.speed * dt;
        if (c.t >= S - 1) { c.t = S - 1; c.playing = false; setPlaying(false); }
      }
      if (Math.abs(c.t - shown) > 0.02) { shown = c.t; setT(c.t); }
      const vals: Record<string, number> = {}; let max = 0;
      for (const id of ids) { vals[id] = value(id, c.t); max = Math.max(max, vals[id]); }
      scaleMax += (Math.max(max * 1.08, 5) - scaleMax) * (1 - Math.exp(-dt * 5));
      const order = ids.filter((i) => vals[i] > 0.001).sort((a, b) => vals[b] - vals[a] || data.teams[b].counts[S - 1] - data.teams[a].counts[S - 1] || (a < b ? -1 : 1));
      rows += (Math.max(order.length, 8) - rows) * (1 - Math.exp(-dt * 4)); // rows shrink smoothly as teams drop in
      if (Math.abs(Math.min(H / rows, 80) - ROW) > 0.05) layout();
      const rank = Object.fromEntries(order.map((i, r) => [i, r]));
      season.textContent = data.seasons[Math.min(Math.round(c.t), S - 1)];
      const sm = 1 - Math.exp(-dt * 10);
      for (const id of ids) {
        const s = state[id], v = vals[id], r = rank[id], visible = r !== undefined && r < topN;
        const ty = r === undefined ? ROW * topN : Math.min(r, topN) * ROW;
        if (s.y === null) s.y = ty; // new teams appear in place
        s.y += (ty - s.y) * sm; // rows glide when the ranking changes
        s.op += ((visible ? 1 : 0) - s.op) * sm;
        s.g.setAttribute("opacity", s.op.toFixed(3));
        s.g.setAttribute("transform", `translate(0 ${s.y.toFixed(1)})`);
        const w = Math.min(Math.max(v / scaleMax, 0), 1) * BARMAX, lx = X0 + w + 6, ly = (ROW - LOGO) / 2;
        s.bar.setAttribute("x", String(X0)); s.bar.setAttribute("width", w.toFixed(1));
        s.name.setAttribute("y", String(ROW / 2));
        if (s.hasLogo) { s.img.setAttribute("x", lx.toFixed(1)); s.img.setAttribute("y", String(ly)); }
        else { s.img.setAttribute("cx", (lx + LOGO / 2).toFixed(1)); s.img.setAttribute("cy", String(ROW / 2)); }
        s.val.setAttribute("x", (lx + LOGO + 8).toFixed(1)); s.val.setAttribute("y", String(ROW / 2));
        s.val.textContent = String(Math.round(v));
      }
      raf = requestAnimationFrame(frame);
    }
    layout();
    const resize = new ResizeObserver(layout);
    resize.observe(host);
    raf = requestAnimationFrame(frame);
    return () => { cancelAnimationFrame(raf); resize.disconnect(); };
  }, [data, S]);

  const toggle = () => {
    const c = ctl.current;
    if (c.t >= S - 1) c.t = 0;
    c.playing = !c.playing;
    setPlaying(c.playing);
  };
  return (
    <div className="race">
      <div className="race-bar">
        <button type="button" className="pill on" onClick={toggle}>{playing ? "⏸ Pause" : "▶ Play"}</button>
        <input type="range" min={0} max={S - 1} step="any" value={t} aria-label="Season"
               onChange={(e) => { ctl.current.t = +e.target.value; setT(+e.target.value); }} />
        <label><span>Speed </span>
          <select defaultValue="1" onChange={(e) => { ctl.current.speed = +e.target.value; }}>
            <option value="0.5">0.5×</option><option value="1">1×</option><option value="2">2×</option><option value="4">4×</option>
          </select>
        </label>
      </div>
      <div ref={box} className="race-box"><svg ref={svgRef} /></div>
    </div>
  );
}
