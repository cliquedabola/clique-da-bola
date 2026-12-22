#!/usr/bin/env python3
"""
CLIQUE DA BOLA - coletor automatico (somente biblioteca padrao do Python).

Coleta noticias de feeds RSS publicos (titulo, resumo curto do proprio feed,
fonte e link para a materia original - nunca o texto integral de terceiros)
e dados do Brasileirao via TheSportsDB (chave publica gratuita "123").

Gera:
  data/news.json    - noticias deduplicadas e classificadas
  data/matches.json - tabela, ultimos resultados e proximos jogos
  data/status.json  - saude de cada fonte (ok/erro, quantidade, horario)

Respeita data/blocklist.json. Se uma fonte falhar, as noticias anteriores
dela sao preservadas (merge com o ultimo news.json valido) e o erro e
registrado no status - o portal nunca inventa dados.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
USER_AGENT = "CliqueDaBola/1.0 (portal de futebol; +https://github.com/USUARIO/clique-da-bola)"
TIMEOUT = 20
MAX_BYTES = 6_000_000
MAX_NEWS = 120
MAX_AGE_DAYS = 5
TZ_BR = timezone(timedelta(hours=-3), "America/Sao_Paulo")

# ---------------------------------------------------------------- fontes RSS
# filter: funcao(link, titulo_norm, categorias_norm) -> bool
def _only(path_part):
    return lambda link, title, cats: path_part in link

_OTHER_SPORTS = (
    "volei", "basquete", "tenis", "formula-1", "formula 1", "f1", "mma",
    "ufc", "boxe", "surf", "skate", "ginastica", "natacao", "atletismo",
    "ciclismo", "golfe", "nba", "nfl", "olimpiadas", "paralimpiadas",
)

def _metropoles(link, title, cats):
    if "/esportes/" not in link:
        return False
    hay = norm(link + " " + title)
    return not any(s in hay for s in _OTHER_SPORTS)

def _footballish(link, title, cats):
    """Para fontes esportivas gerais (opcionais): so futebol."""
    if "/futebol" in link or "futebol" in cats:
        return True
    return bool(detect_clubs(title)) or any(
        k in title for k in ("brasileirao", "copa do brasil", "libertadores",
                             "selecao brasileira", "mercado da bola"))

SOURCES = [
    {"id": "espn", "name": "ESPN Brasil", "url": "https://www.espn.com.br/rss",
     "enabled": True, "optional": False, "filter": _only("/futebol/")},
    {"id": "cnn", "name": "CNN Brasil", "url": "https://admin.cnnbrasil.com.br/rss",
     "enabled": True, "optional": False, "filter": _only("/esportes/futebol/")},
    {"id": "metropoles", "name": "Metrópoles", "url": "https://www.metropoles.com/feed/",
     "enabled": True, "optional": False, "filter": _metropoles},
    # Opcionais: tentativa com falha graciosa. Nao confirmados a partir da
    # rede de desenvolvimento (403/sem resposta); se responderem no GitHub
    # Actions, entram automaticamente. Desative em blocklist.json se quiser.
    {"id": "ge", "name": "GE (Globo Esporte)", "url": "https://ge.globo.com/rss/ge/",
     "enabled": True, "optional": True, "filter": _footballish},
    {"id": "folha", "name": "Folha de S.Paulo — Esporte",
     "url": "https://feeds.folha.uol.com.br/esporte/rss091.xml",
     "enabled": True, "optional": True, "filter": _footballish},
    {"id": "agencia-brasil", "name": "Agência Brasil — Esportes",
     "url": "https://agenciabrasil.ebc.com.br/rss/esportes/feed.xml",
     "enabled": True, "optional": True, "filter": _footballish},
]

THESPORTSDB = "https://www.thesportsdb.com/api/v1/json/123"
LEAGUE_ID = "4351"  # Brazilian Serie A

# ------------------------------------------------------------ classificacao
CLUBS = [
    ("flamengo", "Flamengo", ["flamengo", "mengao", "rubro-negro carioca"]),
    ("palmeiras", "Palmeiras", ["palmeiras", "verdao"]),
    ("corinthians", "Corinthians", ["corinthians", "timao"]),
    ("sao-paulo", "São Paulo", ["sao paulo fc", "sao paulo futebol", "tricolor paulista", "spfc"]),
    ("santos", "Santos", ["santos fc", "peixe da vila", "santos (time)"]),
    ("gremio", "Grêmio", ["gremio"]),
    ("internacional", "Internacional", ["internacional de porto alegre", "colorado gaucho", "inter de porto alegre"]),
    ("atletico-mg", "Atlético-MG", ["atletico-mg", "atletico mineiro", "galo mineiro"]),
    ("cruzeiro", "Cruzeiro", ["cruzeiro", "raposa mineira"]),
    ("botafogo", "Botafogo", ["botafogo"]),
    ("fluminense", "Fluminense", ["fluminense", "tricolor carioca", "fluzao"]),
    ("vasco", "Vasco", ["vasco da gama", "vasco", "cruzmaltino"]),
    ("bahia", "Bahia", ["bahia", "esquadrao de aco"]),
    ("fortaleza", "Fortaleza", ["fortaleza ec", "leao do pici", "fortaleza (time)"]),
    ("athletico-pr", "Athletico-PR", ["athletico", "atletico-pr", "atletico paranaense", "furacao"]),
    ("bragantino", "Bragantino", ["bragantino", "red bull bragantino", "massa bruta"]),
    ("coritiba", "Coritiba", ["coritiba", "coxa"]),
    ("vitoria", "Vitória", ["vitoria (time)", "leao da barra", "ec vitoria"]),
    ("ceara", "Ceará", ["ceara sc", "vozao", "ceara (time)"]),
    ("sport", "Sport", ["sport recife", "sport club do recife", "leao da ilha"]),
]
# nomes simples que tambem sao palavras comuns: exigem contexto de futebol
_CLUB_SIMPLE = {"santos": "santos", "bahia": "bahia", "vasco": "vasco",
                "fortaleza": "fortaleza", "cruzeiro": "cruzeiro",
                "vitoria": "vitoria", "ceara": "ceara", "sport": "sport"}
_FOOTBALL_CTX = ("futebol", "time", "clube", "jogador", "tecnico", "gol",
                 "campeonato", "brasileirao", "contrat", "elenco", "torcida",
                 "estadio", "partida", "jogo", "serie a", "serie b", "copa")

CATEGORY_KEYWORDS = {
    "mercado": ["mercado da bola", "contrata", "contratacao", "reforco",
                "negocia", "emprestimo", "transferencia", "renova",
                "renovacao", "rescinde", "rescisao", "venda de", "vendido",
                "compra de", "emprestad", "sonda", "interesse em",
                "acerta com", "fecha com", "anuncia a chegada", "deixa o clube",
                "saida de", "chegada de"],
    "brasileirao": ["brasileirao", "campeonato brasileiro", "serie a do brasileiro",
                    "serie b do brasileiro", "tabela do brasileirao", "pontos corridos",
                    "zona de rebaixamento", "g-4", "g-6"],
    "copas": ["copa do brasil", "libertadores", "sul-americana", "sulamericana",
              "copa do mundo", "mundial de clubes", "recopa", "supercopa"],
    "selecao": ["selecao brasileira", "selecao de futebol", "convocad",
                "convocacao", "cbf", "amarelinha", "eliminatorias"],
    "internacional": ["champions league", "liga dos campeoes", "premier league",
                      "la liga", "serie a italiana", "bundesliga", "ligue 1",
                      "real madrid", "barcelona", "manchester", "liverpool",
                      "arsenal", "chelsea", "bayern", "psg", "paris saint",
                      "inter de milao", "milan", "juventus", "atletico de madrid",
                      "futebol europeu", "futebol internacional", "boca juniors",
                      "river plate", "penarol", "nacional do uruguai"],
}

def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()

def detect_clubs(title_norm: str, extra_norm: str = "") -> list[str]:
    hay = f" {title_norm} {extra_norm} "
    found = []
    for slug, _name, aliases in CLUBS:
        for alias in aliases:
            if re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", hay):
                found.append(slug)
                break
    for word, slug in _CLUB_SIMPLE.items():
        if slug in found:
            continue
        if re.search(r"(?<![a-z0-9])" + word + r"(?![a-z0-9])", hay) and \
                any(ctx in hay for ctx in _FOOTBALL_CTX):
            # 'sao paulo'/'rio' etc. nao entram aqui; santos/bahia como
            # cidade/estado sem clube citado sao raros em feed de futebol.
            found.append(slug)
    if "sao paulo" in hay and any(c in hay for c in _FOOTBALL_CTX + ("tricolor",)):
        if "sao-paulo" not in found:
            found.append("sao-paulo")
    if re.search(r"(?<![a-z0-9])inter(?![a-z0-9])", hay) and \
            any(c in hay for c in ("porto alegre", "colorado", "gaucho", "beira-rio")):
        if "internacional" not in found:
            found.append("internacional")
    order = [c[0] for c in CLUBS]
    return sorted(set(found), key=order.index)

def classify(title: str, summary: str, link: str, feed_cats: list[str]) -> list[str]:
    hay = norm(f"{title} {summary} {' '.join(feed_cats)} {link}")
    cats = [cat for cat, kws in CATEGORY_KEYWORDS.items()
            if any(k in hay for k in kws)]
    return cats

# ------------------------------------------------------------------- rede
def fetch(url: str, accept: str) -> tuple[bytes, int]:
    """GET com timeout e retry com backoff. Retorna (corpo, http_status)."""
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT, "Accept": accept})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError("resposta maior que o limite de seguranca")
                return body, resp.status
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (400, 401, 403, 404, 410):
                raise  # nao adianta repetir
        except Exception as e:  # rede, timeout, TLS...
            if "403" in str(e) or "404" in str(e):
                raise  # bloqueio/ausente: repetir nao resolve
            last_err = e
        if attempt < 2:
            time.sleep(2 * (attempt + 1) ** 2)  # 2s, 8s
    raise last_err if last_err else RuntimeError("falha desconhecida")

# -------------------------------------------------------------------- RSS
def clean_text(raw: str, limit: int = 260) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if text.lower() in ("null", "none", ""):
        return ""
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return text

def parse_date(raw: str) -> datetime | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def child_text(item: ET.Element, names: tuple[str, ...]) -> str:
    for child in item:
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names and child.text and child.text.strip():
            return child.text.strip()
        if tag == "link" and "link" in names and child.get("href"):
            return child.get("href", "").strip()
    return ""

def parse_feed(body: bytes, source: dict) -> list[dict]:
    if b"<!ENTITY" in body[:20000].upper():
        raise ValueError("feed com ENTITY recusado por seguranca")
    root = ET.fromstring(body)
    items = [el for el in root.iter()
             if el.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")]
    out = []
    for item in items:
        title = clean_text(child_text(item, ("title",)), 300)
        link = child_text(item, ("link",))
        if not title or not link.startswith(("http://", "https://")):
            continue
        feed_cats = [clean_text(c.text or "", 80) for c in item
                     if c.tag.rsplit("}", 1)[-1].lower() == "category" and c.text]
        if not source["filter"](link, norm(title), norm(" ".join(feed_cats))):
            continue
        summary = clean_text(child_text(item, ("description", "summary")))
        published = parse_date(child_text(item, ("pubdate", "published", "updated", "date")))
        if published is None:
            continue  # sem data confiavel, nao publica
        clubs = detect_clubs(norm(title), norm(" ".join(feed_cats)) + " " + norm(link))
        out.append({
            "id": hashlib.sha1(canonical_link(link).encode()).hexdigest()[:16],
            "title": title,
            "summary": summary,
            "link": link,
            "source": source["name"],
            "source_id": source["id"],
            "published_at": published.isoformat().replace("+00:00", "Z"),
            "categories": classify(title, summary, link, feed_cats),
            "clubs": clubs,
        })
    return out

def canonical_link(link: str) -> str:
    parts = urllib.parse.urlsplit(link.strip())
    query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query)
             if not k.lower().startswith(("utm_", "fbclid", "gclid"))]
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                                     parts.path.rstrip("/"), urllib.parse.urlencode(query), ""))

def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", norm(title)).strip()

# -------------------------------------------------------------- TheSportsDB
def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

def fetch_matches(statuses: list[dict], now: datetime) -> dict | None:
    base = {"source": "TheSportsDB", "source_url": "https://www.thesportsdb.com",
            "league": "Brasileirão Série A", "league_id": LEAGUE_ID,
            "live": False,
            "note": "Dados da API gratuita TheSportsDB (limite de 30 requisições/min). "
                    "Sem placar ao vivo: resultados e tabela refletem a última atualização da API."}
    table, season = [], None
    errors = []
    for year in (now.year, now.year - 1):
        try:
            body, _ = fetch(f"{THESPORTSDB}/lookuptable.php?l={LEAGUE_ID}&s={year}",
                            "application/json")
            rows = (json.loads(body) or {}).get("table") or []
            if rows:
                season = str(year)
                table = [{
                    "rank": _int(r.get("intRank")), "team": r.get("strTeam", ""),
                    "played": _int(r.get("intPlayed")), "won": _int(r.get("intWin")),
                    "drawn": _int(r.get("intDraw")), "lost": _int(r.get("intLoss")),
                    "goals_for": _int(r.get("intGoalsFor")),
                    "goals_against": _int(r.get("intGoalsAgainst")),
                    "goal_diff": _int(r.get("intGoalDifference")),
                    "points": _int(r.get("intPoints")),
                    "form": r.get("strForm") or "",
                } for r in rows if r.get("strTeam")]
                break
        except Exception as e:
            errors.append(f"tabela {year}: {type(e).__name__}: {e}")

    def events(endpoint: str) -> list[dict]:
        body, _ = fetch(f"{THESPORTSDB}/{endpoint}?id={LEAGUE_ID}", "application/json")
        rows = (json.loads(body) or {}).get("events") or []
        out = []
        for r in rows:
            stamp = r.get("strTimestamp") or ""
            date = r.get("dateEvent") or ""
            when = None
            if stamp:
                try:
                    when = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
                except ValueError:
                    when = None
            out.append({
                "home": r.get("strHomeTeam", ""), "away": r.get("strAwayTeam", ""),
                "home_score": _int(r.get("intHomeScore")),
                "away_score": _int(r.get("intAwayScore")),
                "round": _int(r.get("intRound")),
                "venue": r.get("strVenue") or "",
                "date": date,
                "kickoff_at": when.isoformat().replace("+00:00", "Z") if when else None,
                "status": r.get("strStatus") or "",
            })
        return [e for e in out if e["home"] and e["away"]]

    results, upcoming = [], []
    try:
        results = events("eventspastleague.php")
        results.sort(key=lambda e: e["kickoff_at"] or e["date"], reverse=True)
    except Exception as e:
        errors.append(f"resultados: {type(e).__name__}: {e}")
    try:
        upcoming = events("eventsnextleague.php")
        upcoming.sort(key=lambda e: e["kickoff_at"] or e["date"])
    except Exception as e:
        errors.append(f"proximos: {type(e).__name__}: {e}")

    ok = bool(table or results or upcoming)
    statuses.append({
        "id": "thesportsdb", "name": "TheSportsDB (tabela/jogos)",
        "url": "https://www.thesportsdb.com", "enabled": True, "optional": False,
        "status": "ok" if ok and not errors else ("parcial" if ok else "erro"),
        "items": len(table), "checked_at": now.isoformat().replace("+00:00", "Z"),
        "error": "; ".join(errors)[:400] or None,
        "detail": f"tabela {len(table)} times (temporada {season}), "
                  f"{len(results)} resultados, {len(upcoming)} próximos jogos",
    })
    if not ok:
        return None
    if 0 < len(table) < 20:
        base["note"] += (f" A chave gratuita retorna apenas os {len(table)} primeiros "
                         "colocados da tabela e poucos resultados recentes; nao completamos "
                         "com dados inventados.")
    return {**base, "season": season, "table_complete": len(table) >= 20, "generated_at": now.isoformat().replace("+00:00", "Z"),
            "table": table, "results": results[:20], "upcoming": upcoming[:20]}

# ------------------------------------------------------------------ arquivos
def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default

def save_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    tmp.replace(path)

def main() -> int:
    now = datetime.now(timezone.utc)
    blocklist = load_json(DATA / "blocklist.json", {})
    blocked_links = {canonical_link(u) for u in blocklist.get("links", [])}
    blocked_titles = [norm(t) for t in blocklist.get("titles_contains", []) if t]
    disabled = set(blocklist.get("sources_disabled", []))

    previous = load_json(DATA / "news.json", {})
    prev_items = previous.get("items", []) if isinstance(previous, dict) else []

    statuses: list[dict] = []
    fresh: list[dict] = []
    for source in SOURCES:
        entry = {"id": source["id"], "name": source["name"], "url": source["url"],
                 "enabled": source["enabled"] and source["id"] not in disabled,
                 "optional": source["optional"],
                 "checked_at": now.isoformat().replace("+00:00", "Z"),
                 "items": 0, "error": None}
        if not entry["enabled"]:
            entry["status"] = "desativada"
            statuses.append(entry)
            continue
        try:
            body, http_status = fetch(source["url"],
                                      "application/rss+xml, application/xml, text/xml")
            items = parse_feed(body, source)
            fresh.extend(items)
            entry.update(status="ok", items=len(items), http_status=http_status)
            print(f"[ok]   {source['name']}: {len(items)} noticias de futebol")
        except Exception as e:
            code = getattr(e, "code", None)
            entry.update(status="erro", http_status=code,
                         error=f"{type(e).__name__}: {e}"[:300])
            print(f"[erro] {source['name']}: {entry['error']}", file=sys.stderr)
        statuses.append(entry)

    # merge: novas primeiro; antigas preservam fontes que falharam
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    merged, seen_links, seen_titles = [], set(), set()
    candidates = sorted(fresh, key=lambda i: i["published_at"], reverse=True) + \
        sorted(prev_items, key=lambda i: i.get("published_at", ""), reverse=True)
    for item in candidates:
        try:
            published = datetime.fromisoformat(
                item["published_at"].replace("Z", "+00:00"))
        except Exception:
            continue
        if published < cutoff or published > now + timedelta(hours=6):
            continue
        link_key = canonical_link(item["link"])
        tkey = title_key(item["title"])
        if link_key in seen_links or (tkey and tkey in seen_titles):
            continue
        if link_key in blocked_links or any(b in norm(item["title"]) for b in blocked_titles):
            continue
        seen_links.add(link_key)
        seen_titles.add(tkey)
        merged.append(item)
        if len(merged) >= MAX_NEWS:
            break
    merged.sort(key=lambda i: i["published_at"], reverse=True)

    if merged:
        save_json(DATA / "news.json", {
            "generated_at": now.isoformat().replace("+00:00", "Z"),
            "timezone": "America/Sao_Paulo", "count": len(merged),
            "note": "Títulos e resumos curtos dos feeds RSS das fontes; "
                    "a matéria completa está no link original de cada notícia.",
            "items": merged,
        })
    else:
        print("[aviso] nenhuma noticia valida; news.json anterior preservado",
              file=sys.stderr)

    matches = fetch_matches(statuses, now)
    if matches:
        save_json(DATA / "matches.json", matches)
    else:
        print("[aviso] TheSportsDB indisponivel; matches.json anterior preservado",
              file=sys.stderr)

    save_json(DATA / "status.json", {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "generated_at_br": now.astimezone(TZ_BR).strftime("%d/%m/%Y %H:%M") + " (Brasília)",
        "news_count": len(merged),
        "sources": statuses,
    })
    ok_sources = sum(1 for s in statuses if s["status"] in ("ok", "parcial"))
    print(f"Concluido: {len(merged)} noticias, {ok_sources}/{len(statuses)} fontes ok.")
    return 0 if merged else 1

if __name__ == "__main__":
    raise SystemExit(main())
