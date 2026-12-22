"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
function fmtDate(iso) {
  const d = new Date(iso);
  return isNaN(d) ? "—" : new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo",
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}
async function loadJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(path + " HTTP " + r.status);
  return r.json();
}
async function init() {
  const saved = localStorage.getItem("clique-theme");
  if (saved) document.documentElement.dataset.theme = saved;
  else if (matchMedia("(prefers-color-scheme: dark)").matches)
    document.documentElement.dataset.theme = "dark";

  const repo = (window.CLIQUE_CONFIG || {}).repo || "USUARIO/clique-da-bola";
  const base = `https://github.com/${repo}`;
  $("#repo-name").textContent = repo;
  const links = {
    "link-actions": `${base}/actions`,
    "link-workflow": `${base}/actions/workflows/update.yml`,
    "link-blocklist": `${base}/edit/main/data/blocklist.json`,
    "link-sources": `${base}/edit/main/scripts/update.py`,
    "link-config": `${base}/edit/main/assets/config.js`,
    "link-settings-pages": `${base}/settings/pages`,
    "link-repo": base,
  };
  for (const [id, href] of Object.entries(links)) {
    const el = document.getElementById(id);
    if (el) el.href = href;
  }
  if (repo.startsWith("USUARIO/")) $("#config-warning").hidden = false;

  try {
    const [status, news] = await Promise.allSettled([
      loadJSON("data/status.json"), loadJSON("data/news.json")]);
    if (status.status === "fulfilled") {
      const s = status.value;
      $("#last-update").textContent = fmtDate(s.generated_at) + " (Brasília)";
      $("#news-count").textContent = s.news_count ?? "—";
      const ok = (s.sources || []).filter((x) => x.status === "ok" || x.status === "parcial").length;
      $("#sources-ok").textContent = `${ok}/${(s.sources || []).length}`;
      $("#sources-body").innerHTML = (s.sources || []).map((src) => `<tr>
        <td class="team"><strong>${esc(src.name)}</strong>${src.optional ? " <span class='tag'>opcional</span>" : ""}
          <br><small>${esc(src.url)}</small></td>
        <td class="${src.status === "ok" || src.status === "parcial" ? "status-ok" : "status-err"}">${esc(src.status)}</td>
        <td>${src.items ?? 0}</td>
        <td>${fmtDate(src.checked_at)}</td>
        <td class="team"><small>${esc(src.detail || src.error || "—")}</small></td></tr>`).join("");
    }
    if (news.status === "fulfilled") {
      $("#recent-news").innerHTML = (news.value.items || []).slice(0, 15).map((item) =>
        `<li><a href="${esc(item.link)}" target="_blank" rel="noopener noreferrer">${esc(item.title)}</a>
         <small>— ${esc(item.source)}, ${fmtDate(item.published_at)}</small></li>`).join("");
    }
  } catch (err) { console.error(err); }
}
document.addEventListener("DOMContentLoaded", init);
