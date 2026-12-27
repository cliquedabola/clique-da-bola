"use strict";
// Modulos do Menu, na ordem definida pelo portal (futebol brasileiro e Selecao)
const MODULES = [
  ["ultimas", "Últimas Notícias"],
  ["mercado", "Mercado da Bola"],
  ["brasileirao-a", "Campeonato Brasileiro"],
  ["estaduais", "Estaduais"],
  ["copa-do-brasil", "Copa do Brasil"],
  ["libertadores", "Libertadores"],
  ["sul-americana", "Sul-Americana"],
  ["brasileirao-b", "Campeonato Brasileiro B"],
  ["brasileirao-c", "Campeonato Brasileiro C"],
  ["brasileirao-d", "Campeonato Brasileiro D"],
  ["copas-estaduais", "Copas Estaduais"],
  ["copinha", "Copa São Paulo de Futebol Jr"],
  ["selecao", "Seleção Brasileira"],
  ["futebol-feminino", "Futebol Feminino"],
  ["jogue-conosco", "Jogue Conosco"],
];
const MODULE_LABEL = Object.fromEntries(MODULES);
const CAT_LABEL = { ...MODULE_LABEL, "mundial": "Mundial de Clubes",
  "supercopa": "Supercopa" };
const MODULE_LEAD = {
  "mercado": "Contratações, negociações, renovações e o vai e vem da janela de transferências dos clubes brasileiros.",
  "brasileirao-a": "Notícias da Série A do Campeonato Brasileiro, com tabela, últimos resultados e próximos jogos.",
  "brasileirao-b": "Notícias da Série B do Campeonato Brasileiro.",
  "brasileirao-c": "Notícias da Série C do Campeonato Brasileiro.",
  "brasileirao-d": "Notícias da Série D do Campeonato Brasileiro.",
  "estaduais": "Os 27 campeonatos estaduais do Brasil: do Paulistão e do Carioca ao Acreano e ao Roraimense.",
  "libertadores": "Clubes brasileiros na CONMEBOL Libertadores.",
  "sul-americana": "Clubes brasileiros na CONMEBOL Sul-Americana.",
  "copas-estaduais": "Copas estaduais e regionais: Copa Paulista, Copa do Nordeste, Copa Verde e outras.",
  "copa-do-brasil": "Notícias da Copa do Brasil.",
  "copinha": "A Copinha: notícias da Copa São Paulo de Futebol Júnior, a maior vitrine das categorias de base do Brasil.",
  "ultimas": "Todas as notícias de futebol brasileiro e da Seleção, classificadas automaticamente por módulo.",
  "selecao": "Seleção Brasileira: próximos compromissos, convocações e notícias, conforme publicado pelas fontes.",
  "futebol-feminino": "Futebol feminino brasileiro: Brasileirão Feminino, Copa do Brasil Feminina, estaduais, Libertadores Feminina e Seleção Brasileira Feminina.",
  "jogue-conosco": "A liga do Clique da Bola no Fantasy do Catimba (antigo Cartola FC).",
};
const CLUB_LABEL = {"flamengo": "Flamengo", "palmeiras": "Palmeiras", "corinthians": "Corinthians", "sao-paulo": "São Paulo", "santos": "Santos", "gremio": "Grêmio", "internacional": "Internacional", "atletico-mg": "Atlético-MG", "cruzeiro": "Cruzeiro", "botafogo": "Botafogo", "fluminense": "Fluminense", "vasco": "Vasco", "bahia": "Bahia", "fortaleza": "Fortaleza", "athletico-pr": "Athletico-PR", "bragantino": "Bragantino", "coritiba": "Coritiba", "vitoria": "Vitória", "ceara": "Ceará", "sport": "Sport", "atletico-go": "Atlético-GO", "goias": "Goiás", "vila-nova": "Vila Nova", "america-mg": "América-MG", "ponte-preta": "Ponte Preta", "guarani": "Guarani", "botafogo-sp": "Botafogo-SP", "novorizontino": "Novorizontino", "mirassol": "Mirassol", "cuiaba": "Cuiabá", "juventude": "Juventude", "criciuma": "Criciúma", "chapecoense": "Chapecoense", "avai": "Avaí", "figueirense": "Figueirense", "paysandu": "Paysandu", "remo": "Remo", "amazonas": "Amazonas", "operario-pr": "Operário-PR", "crb": "CRB", "csa": "CSA", "nautico": "Náutico", "santa-cruz": "Santa Cruz", "abc": "ABC", "america-rn": "América-RN", "londrina": "Londrina", "maringa": "Maringá", "brusque": "Brusque", "ituano": "Ituano", "sao-bernardo": "São Bernardo", "ferroviaria": "Ferroviária", "botafogo-pb": "Botafogo-PB", "confianca": "Confiança", "noroeste": "Noroeste", "capivariano": "Capivariano", "treze": "Treze", "portuguesa": "Portuguesa", "portuguesa-santista": "Portuguesa Santista", "sao-caetano": "São Caetano", "santo-andre": "Santo André", "inter-de-limeira": "Inter de Limeira", "agua-santa": "Água Santa", "hercilio-luz": "Hercílio Luz", "ypiranga": "Ypiranga", "brasil-de-pelotas": "Brasil de Pelotas", "sampaio-correa": "Sampaio Corrêa", "ferroviario": "Ferroviário", "manaus": "Manaus", "volta-redonda": "Volta Redonda", "tombense": "Tombense", "athletic": "Athletic", "retro": "Retrô", "anapolis": "Anápolis", "caxias": "Caxias", "sao-jose-rs": "São José-RS", "floresta": "Floresta", "itabaiana": "Itabaiana", "marica": "Maricá", "goiatuba": "Goiatuba", "sergipe": "Sergipe", "santa-cruz-rn": "Santa Cruz-RN", "manauara": "Manauara"};
let NEWS = [], state = { module: "ultimas", club: "", q: "" };
let lastGenerated = null, lastChecked = null; // coleta (servidor) x verificacao (pagina)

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
function fmtTime(date) {
  return new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo",
    hour: "2-digit", minute: "2-digit" }).format(date);
}
function renderUpdateLine() {
  const el = $("#last-update");
  if (!el || !lastGenerated) return;
  const checked = lastChecked
    ? ` · página verificou às ${fmtTime(lastChecked)}` : "";
  el.innerHTML = `Última coleta: <strong>${fmtDate(lastGenerated)} (Brasília)</strong>` +
    ` · ${relTime(lastGenerated)}${checked}`;
}
function refreshRelTimes() {
  document.querySelectorAll("time[datetime]").forEach((t) => {
    const iso = t.getAttribute("datetime");
    if (iso) t.textContent = `${relTime(iso)} · ${fmtDate(iso)}`;
  });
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
function formatSlug(slug) {
  const ufs = ["ac","al","ap","am","ba","ce","df","es","go","ma","mt","ms","mg",
    "pa","pb","pr","pe","pi","rj","rn","rs","ro","rr","sc","sp","se","to"];
  const parts = String(slug).split("-");
  const words = parts.map((w, i) =>
    (i === parts.length - 1 && parts.length > 1 && ufs.includes(w)) ? w.toUpperCase()
    : ["asa","crb","csa","abc","ec","fc"].includes(w) ? w.toUpperCase()
    : (i > 0 && ["de","da","do","e"].includes(w)) ? w
    : w.charAt(0).toUpperCase() + w.slice(1));
  return (parts.length > 1 && ufs.includes(parts[parts.length - 1]))
    ? words.slice(0, -1).join(" ") + "-" + words[words.length - 1]
    : words.join(" ");
}
function clubLabel(item, slug) {
  return (item && item.club_labels && item.club_labels[slug]) ||
    CLUB_LABEL[slug] || formatSlug(slug);
}
function tagsHTML(item) {
  const tags = [...(item.categories || []).map((c) => CAT_LABEL[c]).filter(Boolean),
    ...(item.clubs || []).map((c) => clubLabel(item, c))];
  return tags.length ? `<div class="tags">${tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : "";
}

// Noticias antigas (sem module) sao mapeadas das categorias anteriores;
// a coleta nova regrava tudo classificado em ate 5 minutos.
function normalizeItem(item) {
  if (item.module) return item;
  const old = item.categories || [];
  const map = { brasileirao: "brasileirao-a", mercado: "mercado",
    selecao: "selecao" };
  const categories = old.map((c) => map[c]).filter(Boolean);
  return { ...item, module: categories[0] || "ultimas", categories };
}
function inModule(item, moduleId) {
  // Futebol feminino so aparece na propria aba, nunca nas principais.
  const feminino = item.module === "futebol-feminino" ||
    (item.categories || []).includes("futebol-feminino");
  if (feminino) return moduleId === "futebol-feminino";
  return moduleId === "ultimas" || item.module === moduleId ||
    (item.categories || []).includes(moduleId);
}
function filtered() {
  return NEWS.filter((item) => {
    if (!inModule(item, state.module)) return false;
    if (state.club && !(item.clubs || []).includes(state.club)) return false;
    if (state.q && !norm(item.title + " " + item.summary + " " + item.source).includes(norm(state.q))) return false;
    return true;
  });
}

// Miniatura da fonte (URL do feed, carregada direto da fonte). Sem imagem
// valida ou com erro de carga, o card volta a ser so texto, sem buraco.
function thumbHTML(item, cls) {
  const src = String(item.image || "");
  if (!/^https:\/\//.test(src)) return "";
  return `<span class="${cls}"><img src="${esc(src)}" alt="" aria-hidden="true"
    loading="lazy" decoding="async" referrerpolicy="no-referrer"
    title="Foto: ${esc(item.source)}"
    onerror="this.parentElement.remove()"></span>`;
}

function renderNews() {
  const items = filtered();
  const heroBox = $("#hero"), grid = $("#news-grid"), empty = $("#news-empty");
  $("#result-count").textContent = items.length
    ? `${items.length} notícia${items.length > 1 ? "s" : ""}` : "";
  if (!items.length) {
    heroBox.innerHTML = ""; grid.innerHTML = ""; empty.hidden = false;
    empty.textContent = state.module === "selecao"
      ? "Nenhuma notícia da Seleção Brasileira no momento. Assim que houver convocação, compromisso ou notícia publicada pelas fontes, ela aparece aqui."
      : `Nenhuma notícia de ${MODULE_LABEL[state.module]} no momento — pode ser recesso da competição ou filtro de clube/busca. O portal coleta notícias novas a cada 5 minutos.`;
    return;
  }
  empty.hidden = true;
  const [first, ...rest] = items;
  heroBox.innerHTML = `<a class="hero" href="${esc(first.link)}" target="_blank" rel="noopener noreferrer">
      ${thumbHTML(first, "hero-img")}
      <span class="hero-body">
      <span class="kicker">Destaque</span><h2>${esc(first.title)}</h2>
      ${first.summary ? `<p>${esc(first.summary)}</p>` : ""}${metaHTML(first)}</span></a>`;
  grid.innerHTML = rest.map((item) => `<article class="card">
      ${metaHTML(item)}
      <div class="card-top">
        <div class="card-text">
          <h3><a href="${esc(item.link)}" target="_blank" rel="noopener noreferrer">${esc(item.title)}</a></h3>
          ${item.summary ? `<p>${esc(item.summary)}</p>` : ""}
        </div>
        ${thumbHTML(item, "card-thumb")}
      </div>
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
    `${data.note || ""} Última coleta: ${fmtDate(data.generated_at)} (Brasília). Fonte: ${data.source || "TheSportsDB"}.`;
}

const QUIZ_URL = "quiz.html";
function renderMenu() {
  const list = $("#menu-list");
  list.innerHTML = MODULES.map(([id, label]) => {
    const count = NEWS.filter((item) => inModule(item, id)).length;
    const countHTML = id === "jogue-conosco" ? "" :
      `<span class="menu-count" aria-label="${count} notícias">${count}</span>`;
    return `<li><button type="button" class="menu-item" data-module="${id}"
      aria-current="${state.module === id ? "true" : "false"}">
      <span>${label}</span>
      ${countHTML}
      <span class="menu-arrow" aria-hidden="true">›</span></button></li>`;
  }).join("") + `<li><a class="menu-item" style="text-decoration:none;box-sizing:border-box" href="${QUIZ_URL}"
      target="_blank" rel="noopener noreferrer">
      <span>QUIZ</span>
      <span class="menu-arrow" aria-hidden="true">›</span></a></li>`;
}
function selectModule(id) {
  state.module = id;
  $("#module-title").textContent = MODULE_LABEL[id];
  $("#nav-module").textContent = MODULE_LABEL[id];
  $("#module-lead").textContent = MODULE_LEAD[id];
  $("#matches-section").hidden = !(id === "ultimas" || id === "brasileirao-a");
  $("#selecao-note").hidden = id !== "selecao";
  const jogue = id === "jogue-conosco";
  $("#jogue-section").hidden = !jogue;
  $("#hero").hidden = jogue;
  $("#news-grid").hidden = jogue;
  $("#news-empty").hidden = jogue || filtered().length > 0;
  $("#result-count").textContent = jogue ? "" : $("#result-count").textContent;
  renderMenu();
  renderNews();
}
function setMenu(open) {
  const drawer = $("#drawer"), overlay = $("#drawer-overlay"), btn = $("#menu-btn");
  drawer.classList.toggle("open", open);
  overlay.hidden = !open;
  btn.setAttribute("aria-expanded", String(open));
  drawer.setAttribute("aria-hidden", String(!open));
  if (open) $("#drawer-close").focus();
  else btn.focus();
}
function initMenu() {
  $("#menu-btn").addEventListener("click", () => setMenu(true));
  $("#drawer-close").addEventListener("click", () => setMenu(false));
  $("#drawer-overlay").addEventListener("click", () => setMenu(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("#drawer").classList.contains("open")) setMenu(false);
  });
  $("#menu-list").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-module]");
    if (!btn) return;
    selectModule(btn.dataset.module);
    setMenu(false);
    $("#conteudo").scrollIntoView({ behavior: "smooth", block: "start" });
  });
}
function renderClubFilter() {
  const sel = $("#club-filter");
  const labels = {};
  for (const item of NEWS)
    for (const slug of item.clubs || [])
      if (!labels[slug]) labels[slug] = clubLabel(item, slug);
  const present = Object.keys(labels);
  // preserva a selecao entre as atualizacoes de 1 minuto, mesmo se o clube
  // sumir temporariamente das noticias
  if (state.club && !labels[state.club])
    labels[state.club] = CLUB_LABEL[state.club] || formatSlug(state.club);
  const ids = Object.keys(labels)
    .sort((a, b) => labels[a].localeCompare(labels[b], "pt-BR"));
  sel.innerHTML = `<option value="">Meu time</option>` +
    ids.map((id) => `<option value="${esc(id)}">${esc(labels[id])}</option>`).join("");
  sel.value = state.club || "";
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
  initMenu();
  renderMenu();
  const clubSel = $("#club-filter");
  clubSel.addEventListener("change", () => { state.club = clubSel.value; renderNews(); });
  $("#search-input").addEventListener("input", (e) => { state.q = e.target.value.trim(); renderNews(); });

  await loadData();
  // A pagina verifica novos dados a cada minuto e atualiza os horarios
  // relativos; a coleta no servidor roda a cada 5 minutos (menor
  // intervalo que o GitHub Actions permite).
  setInterval(() => {
    renderUpdateLine();
    refreshRelTimes();
    if (!document.hidden) loadData();
  }, 60000);
}

async function loadData() {
  try {
    const [news, matches, status] = await Promise.allSettled([
      loadJSON("data/news.json"), loadJSON("data/matches.json"), loadJSON("data/status.json")]);
    if (news.status === "fulfilled") { NEWS = (news.value.items || []).map(normalizeItem); renderMenu(); renderClubFilter(); renderNews(); }
    else $("#news-empty").hidden = false;
    if (matches.status === "fulfilled") renderMatches(matches.value);
    const generated = (status.status === "fulfilled" && status.value.generated_at) ||
      (news.status === "fulfilled" && news.value.generated_at);
    if (generated) lastGenerated = generated;
    lastChecked = new Date();
    renderUpdateLine();
    if (status.status === "fulfilled") {
      // Rodape publico: somente os nomes das fontes, sem status/contagem.
      const names = [...new Set((status.value.sources || []).map((s) => s.name))];
      $("#footer-sources").innerHTML = names.map((n) => `<li>${esc(n)}</li>`).join("");
    }
  } catch (err) {
    $("#news-empty").hidden = false;
    console.error(err);
  }
}
document.addEventListener("DOMContentLoaded", init);
