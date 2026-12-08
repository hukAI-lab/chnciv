// Top-bar search over cities, states, and counties/districts: exact & prefix matches first, multi-token "city + district",
// duplicate disambiguation by admin code, ties by kind and population.
import { esc, popShort } from "../format.js";
import { icon } from "../ui/icon.js";

const norm = (s) => String(s || "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const joined = (s) => norm(s).replaceAll(" ", "");
const stripProv = (s) => String(s || "").replace(/(?:特别行政区|壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, "");
const stripCity = (s) => String(s || "").replace(/(?:市|地区|自治州|盟)$/, "");
const stripCounty = (s) => String(s || "").replace(/(?:自治县|自治旗|区|县|市|旗)$/, "");
const searchKeys = (entry) => [entry.search?.pinyin, entry.search?.initials, ...(entry.search?.aliases || [])]
  .filter(Boolean).map(joined);
const MAX = 8;

/**
 * opts: {cities, states (list of {name, abbr, population?}), counties? ([{geoid, name, city, stateName, stateAbbr, stateIndex, index}]),
 *        onPick({kind:'city'|'state'|'county', city?, index?, county?})}
 */
export function initSearch(opts) {
  const input = document.getElementById("search-input");
  const box = document.getElementById("search-results");
  if (!input || !box) return { focus() {}, close() {}, get isOpen() { return false; } };
  // The full placeholder only fits the wide search box; narrower ones say just "Search".
  const narrow = matchMedia("(max-width: 1120px)");
  const setPlaceholder = () => (input.placeholder = narrow.matches ? "搜索地名" : "搜索省、市、区县或拼音");
  setPlaceholder();
  narrow.addEventListener?.("change", setPlaceholder);

  const entries = [];
  for (const c of opts.cities || []) {
    const provs = (c.states || []).join(" ");
    entries.push({
      kind: "city", city: c, name: c.name, n: norm(c.name), full: norm(c.full), pop: c.population || 0,
      keys: searchKeys(c), hay: norm(`${c.name} ${stripCity(c.name)} ${c.full || ""} ${provs}`),
      sub: c.full === c.name ? "城市" : c.full || "", label: c.name,
    });
  }
  (opts.states || []).forEach((s, index) => {
    if (!s) return;
    entries.push({
      kind: "state", index, name: s.name, n: norm(s.name), full: norm(s.abbr), abbr: (s.abbr || "").toLowerCase(),
      keys: searchKeys(s), hay: norm(`${s.name} ${stripProv(s.name)} ${s.abbr || ""}`),
      pop: s.population || 0, sub: "省级行政区", label: s.name,
    });
  });

  const countyNameCount = new Map();
  for (const c of opts.counties || []) {
    countyNameCount.set(c.name, (countyNameCount.get(c.name) || 0) + 1);
  }
  for (const c of opts.counties || []) {
    const provFull = c.stateName || "";
    const provShort = stripProv(provFull);
    const cityFull = c.city || "";
    const cityShort = stripCity(cityFull);
    const shortN = norm(stripCounty(c.name));
    const dup = (countyNameCount.get(c.name) || 0) > 1;
    const pathParts = [provFull];
    if (cityFull && cityFull !== provFull) pathParts.push(cityFull);
    pathParts.push(c.name);
    const sub = `${pathParts.join(" · ")}${dup ? `（${c.geoid}）` : ` · ${c.geoid}`}`;
    const joinedAdmin = [
      cityShort ? joined(`${cityShort}${c.name}`) : "",
      cityShort && shortN ? joined(`${cityShort}${shortN}`) : "",
      cityFull ? joined(`${cityFull}${c.name}`) : "",
      provShort ? joined(`${provShort}${c.name}`) : "",
    ].filter(Boolean);
    entries.push({
      kind: "county", county: c, geoid: c.geoid, name: c.name,
      n: norm(c.name), shortN, full: norm(pathParts.join(" ")),
      hay: norm(`${provFull} ${provShort} ${c.stateAbbr || ""} ${cityFull} ${cityShort} ${c.name} ${shortN} ${c.geoid}`),
      joinedAdmin, keys: [], pop: c.population || 0, sub, label: c.name,
    });
  }

  let results = [];
  let sel = -1;

  function score(e, q, key, tokens) {
    if (tokens.length >= 2) {
      if (!tokens.every((t) => e.hay.includes(t))) return -1;
      if (e.kind === "county") {
        const last = tokens[tokens.length - 1];
        if (e.n === last || e.shortN === last) return 0;
        if (e.n.startsWith(last)) return 1;
        return 2;
      }
      return 3;
    }
    if (e.kind === "county") {
      if (e.geoid === q) return 0;
      if (e.n === q) return 0.5;
      if (e.joinedAdmin.some((a) => a === key)) return 0.8;
      if (e.shortN && e.shortN === q) return 1.5;
      if (e.joinedAdmin.some((a) => a.startsWith(key)) && key.length >= 3) return 1.6;
      if (e.n.startsWith(q)) return 2.5;
      if (e.n.includes(q)) return 4.5;
      return -1;
    }
    if (e.n === q) return 0;
    if (e.abbr === q || e.keys.includes(key)) return 1;
    if (e.n.startsWith(q) || e.keys.some((k) => k.startsWith(key))) return 2;
    if ((" " + e.n).includes(" " + q)) return 2;
    if ((" " + e.full).includes(" " + q)) return 3;
    if (e.n.includes(q)) return 4;
    if (e.full.includes(q)) return 5;
    return -1;
  }

  const kindRank = (e) => (e.kind === "city" ? 0 : e.kind === "state" ? 1 : 2);
  function query(raw) {
    const q = norm(raw);
    if (!q) return [];
    const tokens = q.split(/\s+/).filter(Boolean);
    const out = [];
    const key = joined(q);
    for (const e of entries) {
      const s = score(e, q, key, tokens);
      if (s >= 0) out.push([s, e]);
    }
    out.sort((a, b) => a[0] - b[0] || kindRank(a[1]) - kindRank(b[1]) || b[1].pop - a[1].pop || String(a[1].geoid || "").localeCompare(String(b[1].geoid || "")));
    return out.slice(0, MAX).map((x) => x[1]);
  }

  function position() {
    const r = input.getBoundingClientRect();
    const width = Math.min(Math.max(r.width, 340), window.innerWidth - 16);
    box.style.top = r.bottom + 6 + "px";
    box.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left)) + "px";
    box.style.width = width + "px";
  }

  function render() {
    if (!results.length) {
      box.innerHTML = input.value.trim() ? `<div class="sr-empty">未找到与“${esc(input.value.trim())}”匹配的省、市或区县</div>` : "";
      box.hidden = !input.value.trim();
      input.setAttribute("aria-expanded", String(!box.hidden));
      input.removeAttribute("aria-activedescendant");
      if (!box.hidden) position();
      return;
    }
    box.innerHTML = results
      .map((e, i) => `<div class="sr-item ${i === sel ? "sel" : ""}" role="option" id="sr-${i}" aria-selected="${i === sel}" data-i="${i}">
        <span class="sr-ic">${e.kind === "state" ? icon("terrain", "🗺️", { size: 16 }) : e.kind === "county" ? icon("l-developed", "📍", { size: 16 }) : icon("pop", "🏙️", { size: 16 })}</span>
        <span class="sr-main"><b>${esc(e.label)}</b><span class="sr-sub">${esc(e.sub)}</span></span>
        <span class="sr-pop">${e.pop ? popShort(e.pop) : (e.kind === "county" ? "区县" : "")}</span></div>`)
      .join("");
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `sr-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    position();
  }

  function choose(i) {
    const e = results[i];
    if (!e) return;
    close();
    input.value = "";
    input.blur();
    if (e.kind === "city") opts.onPick({ kind: "city", city: e.city });
    else if (e.kind === "state") opts.onPick({ kind: "state", index: e.index });
    else opts.onPick({ kind: "county", county: e.county });
  }

  function close() {
    box.hidden = true;
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  input.addEventListener("input", () => {
    results = query(input.value);
    sel = results.length ? 0 : -1;
    render();
  });
  input.addEventListener("focus", () => {
    if (input.value.trim()) {
      results = query(input.value);
      sel = results.length ? 0 : -1;
      render();
    }
  });
  input.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
      box.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (!box.hidden && input.value) { input.value = ""; close(); }
      else { close(); input.blur(); }
    }
  });
  input.addEventListener("blur", () => setTimeout(() => {
    if (document.activeElement !== input) close();
  }, 150));
  box.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus in the input
  box.addEventListener("click", (e) => {
    const it = e.target.closest(".sr-item");
    if (it) choose(+it.dataset.i);
  });
  box.addEventListener("pointermove", (e) => {
    const it = e.target.closest(".sr-item");
    if (it && +it.dataset.i !== sel) {
      sel = +it.dataset.i;
      box.querySelectorAll(".sr-item").forEach((x, i) => {
        x.classList.toggle("sel", i === sel);
        x.setAttribute("aria-selected", String(i === sel));
      });
    }
  });
  window.addEventListener("resize", () => !box.hidden && position());

  return {
    focus() {
      input.focus();
      input.select();
    },
    close() {
      close();
      input.blur();
    },
    query,
    get isOpen() { return document.activeElement === input || !box.hidden; },
  };
}
