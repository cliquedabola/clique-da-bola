"use strict";
const CATEGORIES = [
  ["ultimas", "Últimas"], ["brasileirao", "Brasileirão"],
  ["mercado", "Mercado da Bola"], ["internacional", "Internacional"],
  ["selecao", "Seleção"], ["copas", "Copas"],
];
const CAT_LABEL = Object.fromEntries(CATEGORIES);
const CLUB_LABEL = {
  "flamengo":"Flamengo","palmeiras":"Palmeiras","corinthians":"Corinthians",
  "sao-paulo":"São Paulo","santos":"Santos","gremio":"Grêmio",
  "internacional":"Internacional","atletico-mg":"Atlético-MG","cruzeiro":"Cruzeiro",
  "botafogo":"Botafogo","fluminense":"Fluminense","vasco":"Vasco","bahia":"Bahia",
  "fortaleza":"Fortaleza","athletico-pr":"Athletico-PR","bragantino":"Bragantino",
  "coritiba":"Coritiba","vitoria":"Vitória","ceara":"Ceará","sport":"Sport",
};
let NEWS = [], state = { cat: "ultimas", club: "", q: "" };

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

function fmtDate(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  return new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo",
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(d);
}
function relTime(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 60000);
  if (min < 1) return "agora há pouco";
  if (min < 60) return `há ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `há ${h} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? "há 1 dia" : `há ${d} dias`;
}
function metaHTML(item) {
  return `<div class="meta"><span class="source-tag">${esc(item.source)}</span>
    <time datetime="${esc(item.published_at)}" title="${fmtDate(item.published_at)} (Brasília)">${relTime(item.published_at)} · ${fmtDate(item.published_at)}</time></div>`;
}
function tagsHTML(item) {
  const tags = [...(item.categories || []).map((c) => CAT_LABEL[c]).filter(Boolean),
    ...(item.clubs || []).map((c) => CLUB_LABEL[c]).filter(Boolean)];
  return tags.length ? `<div class="tags">${tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : "";
}

function filtered() {
  return NEWS.filter((item) => {
    if (state.cat !== "ultimas" && !(item.categories || []).includes(state.cat)) return false;
    if (state.club && !(item.clubs || []).includes(state.club)) return false;
    if (state.q && !norm(item.title + " " + item.summary + " " + item.source).includes(norm(state.q))) return false;
    return true;
  });
}

function renderNews() {
  const items = filtered();
  const heroBox = $("#hero"), grid = $("#news-grid"), empty = $("#news-empty");
  $("#result-count").textContent = items.length
    ? `${items.length} notícia${items.length > 1 ? "s" : ""}` : "";
  if (!items.length) {
    heroBox.innerHTML = ""; grid.innerHTML = ""; empty.hidden = false; return;
  }
  empty.hidden = true;
  const [first, ...rest] = items;
  heroBox.innerHTML = `<a class="hero" href="${esc(first.link)}" target="_blank" rel="noopener noreferrer">
      <span class="kicker">Destaque</span><h2>${esc(first.title)}</h2>
      ${first.summary ? `<p>${esc(first.summary)}</p>` : ""}${metaHTML(first)}</a>`;
  grid.innerHTML = rest.map((item) => `<article class="card">
      ${metaHTML(item)}
      <h3><a href="${esc(item.link)}" target="_blank" rel="noopener noreferrer">${esc(item.title)}</a></h3>
      ${item.summary ? `<p>${esc(item.summary)}</p>` : "<p></p>"}
      ${tagsHTML(item)}
      <a class="read" href="${esc(item.link)}" target="_blank" rel="noopener noreferrer"
         aria-label="Ler matéria completa em ${esc(item.source)}: ${esc(item.title)}">Ler na fonte →</a>
    </article>`).join("");
}

function initials(team) {
  const words = team.replace(/[^A-Za-zÀ-ÿ ]/g, "").split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words[1][0] : team.slice(0, 2)).toUpperCase();
}
function zoneClass(rank) {
  if (rank <= 4) return "zone-lib";
  if (rank <= 6) return "zone-pre";
  if (rank <= 12) return "zone-sul";
  if (rank >= 17) return "zone-reb";
  return "";
}
function matchHTML(m, played) {
  const score = played && m.home_score != null && m.away_score != null
    ? `${m.home_score} × ${m.away_score}` : "×";
  const when = m.kickoff_at ? `${fmtDate(m.kickoff_at)} (Brasília)` : (m.date || "");
  const extra = [m.round ? `Rodada ${m.round}` : "", m.venue || ""].filter(Boolean).join(" · ");
  return `<div class="match"><div class="score">
      <span class="n">${esc(m.home)}</span><span class="s">${score}</span>
      <span class="n away">${esc(m.away)}</span></div>
    <div class="when">${esc(when)}${extra ? " · " + esc(extra) : ""}</div></div>`;
}

function renderMatches(data) {
  if (!data) return;
  const season = data.season ? ` ${data.season}` : "";
  const partial = data.table_complete === false && (data.table || []).length;
  $("#table-title").textContent = partial
    ? `Tabela do Brasileirão${season} — top ${(data.table || []).length}`
    : `Tabela do Brasileirão${season}`;
  const rows = data.table || [];
  $("#table-box").innerHTML = rows.length ? `<table>
    <caption class="sr-only" style="position:absolute;left:-9999px">Classificação do Brasileirão${season}</caption>
    <thead><tr><th scope="col">#</th><th scope="col" class="team">Time</th><th scope="col">P</th>
    <th scope="col">J</th><th scope="col">V</th><th scope="col">E</th><th scope="col">D</th>
    <th scope="col">GP</th><th scope="col">GC</th><th scope="col">SG</th></tr></thead>
    <tbody>${rows.map((r) => `<tr class="${zoneClass(r.rank)}">
      <td><span class="pos">${r.rank ?? "–"}</span></td>
      <td class="team"><span class="initials" aria-hidden="true">${esc(initials(r.team))}</span>${esc(r.team)}</td>
      <td><strong>${r.points ?? "–"}</strong></td><td>${r.played ?? "–"}</td><td>${r.won ?? "–"}</td>
      <td>${r.drawn ?? "–"}</td><td>${r.lost ?? "–"}</td><td>${r.goals_for ?? "–"}</td>
      <td>${r.goals_against ?? "–"}</td><td>${r.goal_diff ?? "–"}</td></tr>`).join("")}
    </tbody></table>`
    : `<div class="empty">Tabela indisponível no momento. Tentaremos de novo na próxima atualização.</div>`;
  const results = data.results || [], upcoming = data.upcoming || [];
  $("#results-box").innerHTML = results.length
    ? results.slice(0, 10).map((m) => matchHTML(m, true)).join("")
    : `<div class="empty">Nenhum resultado recente retornado pela fonte.</div>`;
  $("#upcoming-box").innerHTML = upcoming.length
    ? upcoming.slice(0, 10).map((m) => matchHTML(m, false)).join("")
    : `<div class="empty">Nenhum próximo jogo agendado na fonte no momento — pode ser recesso entre temporadas. Assim que houver jogos, eles aparecem aqui.</div>`;
  $("#matches-note").textContent =
    `${data.note || ""} Última coleta: ${fmtDate(data.generated_at)} (Brasília). Fonte: TheSportsDB.`;
}

async function loadJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(path + " HTTP " + r.status);
  return r.json();
}

function initTheme() {
  const saved = localStorage.getItem("clique-theme");
  if (saved) document.documentElement.dataset.theme = saved;
  else if (matchMedia("(prefers-color-scheme: dark)").matches)
    document.documentElement.dataset.theme = "dark";
  $("#theme-btn").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("clique-theme", next);
  });
}

async function init() {
  initTheme();
  const nav = $("#cat-nav");
  nav.innerHTML = CATEGORIES.map(([id, label]) =>
    `<button type="button" class="chip" data-cat="${id}" aria-pressed="${id === "ultimas"}">${label}</button>`).join("");
  nav.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cat]");
    if (!btn) return;
    state.cat = btn.dataset.cat;
    nav.querySelectorAll(".chip").forEach((c) =>
      c.setAttribute("aria-pressed", String(c.dataset.cat === state.cat)));
    renderNews();
  });
  const clubSel = $("#club-filter");
  clubSel.innerHTML = `<option value="">Todos os clubes</option>` +
    Object.entries(CLUB_LABEL).map(([id, label]) => `<option value="${id}">${label}</option>`).join("");
  clubSel.addEventListener("change", () => { state.club = clubSel.value; renderNews(); });
  $("#search-input").addEventListener("input", (e) => { state.q = e.target.value.trim(); renderNews(); });

  await loadData();
  // A pagina verifica novos dados a cada minuto; a coleta no servidor
  // roda no menor intervalo que o GitHub Actions permite (5 minutos).
  setInterval(() => { if (!document.hidden) loadData(); }, 60000);
}

async function loadData() {
  try {
    const [news, matches, status] = await Promise.allSettled([
      loadJSON("data/news.json"), loadJSON("data/matches.json"), loadJSON("data/status.json")]);
    if (news.status === "fulfilled") { NEWS = news.value.items || []; renderNews(); }
    else $("#news-empty").hidden = false;
    if (matches.status === "fulfilled") renderMatches(matches.value);
    const generated = (status.status === "fulfilled" && status.value.generated_at) ||
      (news.status === "fulfilled" && news.value.generated_at);
    if (generated) $("#last-update").innerHTML =
      `Última atualização: <strong>${fmtDate(generated)} (Brasília)</strong> · ${relTime(generated)}`;
    if (status.status === "fulfilled") {
      $("#footer-sources").innerHTML = (status.value.sources || []).map((s) =>
        `<li>${esc(s.name)} — <span class="${s.status === "ok" || s.status === "parcial" ? "status-ok" : "status-err"}">${esc(s.status)}</span>${s.items ? ` (${s.items})` : ""}</li>`).join("");
    }
  } catch (err) {
    $("#news-empty").hidden = false;
    console.error(err);
  }
}
document.addEventListener("DOMContentLoaded", init);
