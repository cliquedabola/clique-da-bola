#!/usr/bin/env python3
"""
CLIQUE DA BOLA - coletor automatico (somente biblioteca padrao do Python).

ESCOPO EXCLUSIVO: futebol brasileiro e Selecao Brasileira (Brasileirao
A/B/C/D, os 27 estaduais, Copa do Brasil, Copas Estaduais/regionais,
clubes brasileiros em competicoes sul-americanas e mundiais, mercado da
bola e Selecao). Noticias de outros esportes ou de ligas/clubes
estrangeiros sem envolvimento brasileiro sao descartadas na coleta.

Coleta noticias de feeds RSS publicos (titulo, resumo curto do proprio feed,
fonte e link para a materia original - nunca o texto integral de terceiros)
e dados do Brasileirao via TheSportsDB (chave publica gratuita "123").
Cada noticia e classificada num modulo principal (module) e em todos os
modulos aplicaveis (categories) por pontuacao de palavras-chave.

Gera:
  data/news.json    - noticias deduplicadas e classificadas
  data/matches.json - tabela, ultimos resultados e proximos jogos
  data/status.json  - saude de cada fonte (ok/erro, quantidade, horario)
  data/clubs.json   - cadastro persistente de clubes (semeado + aprendidos
                      automaticamente pelo padrao de URL das fontes; nunca
                      apaga clube ja aprendido)

Respeita data/blocklist.json. Se uma fonte falhar, as noticias anteriores
dela sao preservadas (merge com o ultimo news.json valido) e o erro e
registrado no status - o portal nunca inventa dados.
"""
from __future__ import annotations

import gzip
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
# Formato "Mozilla/5.0 (compatible; ...)" mantendo a identificacao do
# portal: com o UA cru anterior, a ESPN Brasil passou a responder 200
# com corpo vazio para o GitHub Actions (27/12/2026), embora o feed
# abra normalmente no navegador.
USER_AGENT = "Mozilla/5.0 (compatible; CliqueDaBola/1.0; +https://cliquedabola.com.br)"
TIMEOUT = 20
MAX_BYTES = 6_000_000
MAX_NEWS = 150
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
    "nbb", "futsal", "handebol", "superliga",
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
    return True  # o filtro de escopo brasileiro decide na classificacao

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
# Modulos do menu (ordem de exibicao no portal; "ultimas" = todas as aceitas)
MODULES = [
    ("mercado", "Mercado da Bola"),
    ("brasileirao-a", "Campeonato Brasileiro"),
    ("brasileirao-b", "Campeonato Brasileiro B"),
    ("brasileirao-c", "Campeonato Brasileiro C"),
    ("brasileirao-d", "Campeonato Brasileiro D"),
    ("estaduais", "Estaduais"),
    ("libertadores", "Libertadores"),
    ("sul-americana", "Sul-Americana"),
    ("copas-estaduais", "Copas Estaduais"),
    ("copa-do-brasil", "Copa do Brasil"),
    ("copinha", "Copa São Paulo de Futebol Jr"),
    ("ultimas", "Últimas Notícias"),
    ("selecao", "Seleção Brasileira"),
    ("futebol-feminino", "Futebol Feminino"),
]
MODULE_IDS = [m[0] for m in MODULES if m[0] != "ultimas"]
# categorias internas sem item de menu (clube brasileiro em torneio mundial etc.)
INTERNAL_CATEGORIES = ("mundial", "supercopa")

CLUBS = [
    ("flamengo", "Flamengo", ["flamengo", "mengao", "rubro negro carioca", "fla"]),
    ("palmeiras", "Palmeiras", ["palmeiras", "verdao"]),
    ("corinthians", "Corinthians", ["corinthians", "timao"]),
    ("sao-paulo", "São Paulo", ["sao paulo fc", "sao paulo futebol clube", "tricolor paulista", "spfc"]),
    ("santos", "Santos", ["santos fc", "peixe da vila"]),
    ("gremio", "Grêmio", ["gremio"]),
    ("internacional", "Internacional", ["internacional de porto alegre", "colorado gaucho", "inter de porto alegre"]),
    ("atletico-mg", "Atlético-MG", ["atletico mg", "atletico mineiro", "galo mineiro"]),
    ("cruzeiro", "Cruzeiro", ["cruzeiro esporte clube", "raposa mineira"]),
    ("botafogo", "Botafogo", ["botafogo de futebol e regatas", "glorioso carioca"]),
    ("fluminense", "Fluminense", ["fluminense", "tricolor carioca", "fluzao", "flu"]),
    ("vasco", "Vasco", ["vasco da gama", "cruzmaltino"]),
    ("bahia", "Bahia", ["esporte clube bahia", "esquadrao de aco"]),
    ("fortaleza", "Fortaleza", ["fortaleza esporte clube", "leao do pici"]),
    ("athletico-pr", "Athletico-PR", ["athletico", "atletico pr", "atletico paranaense", "furacao"]),
    ("bragantino", "Bragantino", ["bragantino", "red bull bragantino", "massa bruta"]),
    ("coritiba", "Coritiba", ["coritiba", "coxa"]),
    ("vitoria", "Vitória", ["esporte clube vitoria", "leao da barra"]),
    ("ceara", "Ceará", ["ceara sporting", "vozao"]),
    ("sport", "Sport", ["sport recife", "sport club do recife", "leao da ilha"]),
    ("atletico-go", "Atlético-GO", ["atletico go", "atletico goianiense", "dragao goiano"]),
    ("goias", "Goiás", ["goias esporte clube", "esmeraldino"]),
    ("vila-nova", "Vila Nova", ["vila nova"]),
    ("america-mg", "América-MG", ["america mg", "america mineiro"]),
    ("ponte-preta", "Ponte Preta", ["ponte preta", "macaca campineira"]),
    ("guarani", "Guarani", ["guarani de campinas", "bugre campineiro"]),
    ("botafogo-sp", "Botafogo-SP", ["botafogo sp", "botafogo de ribeirao preto"]),
    ("novorizontino", "Novorizontino", ["novorizontino"]),
    ("mirassol", "Mirassol", ["mirassol"]),
    ("cuiaba", "Cuiabá", ["cuiaba esporte clube", "dourado cuiabano"]),
    ("juventude", "Juventude", ["esporte clube juventude", "juventude de caxias"]),
    ("criciuma", "Criciúma", ["criciuma"]),
    ("chapecoense", "Chapecoense", ["chapecoense", "chape"]),
    ("avai", "Avaí", ["avai"]),
    ("figueirense", "Figueirense", ["figueirense", "figueira catarinense"]),
    ("paysandu", "Paysandu", ["paysandu", "papao da curuzu"]),
    ("remo", "Remo", ["clube do remo", "leao azul paraense"]),
    ("amazonas", "Amazonas", ["amazonas fc", "amazonas futebol clube"]),
    ("operario-pr", "Operário-PR", ["operario pr", "operario ferroviario", "fantasma de ponta grossa"]),
    ("crb", "CRB", ["crb", "clube de regatas brasil"]),
    ("csa", "CSA", ["csa", "centro sportivo alagoano"]),
    ("nautico", "Náutico", ["nautico", "timbu"]),
    ("santa-cruz", "Santa Cruz", ["santa cruz futebol clube", "santa cruz do recife", "tricolor do arruda"]),
    ("abc", "ABC", ["abc futebol clube", "abc de natal"]),
    ("america-rn", "América-RN", ["america rn", "america de natal"]),
    ("londrina", "Londrina", ["londrina esporte clube"]),
    ("maringa", "Maringá", ["maringa futebol clube", "maringa fc"]),
    ("brusque", "Brusque", ["brusque futebol clube"]),
    ("ituano", "Ituano", ["ituano"]),
    ("sao-bernardo", "São Bernardo", ["sao bernardo futebol clube", "sao bernardo fc"]),
    ("ferroviaria", "Ferroviária", ["ferroviaria de araraquara", "ferroviaria futebol"]),
    ("botafogo-pb", "Botafogo-PB", ["botafogo pb", "botafogo da paraiba", "belo paraibano"]),
    ("confianca", "Confiança", ["confianca de aracaju", "dragao sergipano"]),
    ("noroeste", "Noroeste", ["noroeste de bauru"]),
    ("capivariano", "Capivariano", ["capivariano"]),
    ("treze", "Treze", ["treze futebol clube", "galo da borborema"]),
    ("portuguesa", "Portuguesa", ["portuguesa de desportos", "lusa do caninde"]),
    ("portuguesa-santista", "Portuguesa Santista", ["portuguesa santista"]),
    ("sao-caetano", "São Caetano", ["sao caetano futebol", "azulao do abc"]),
    ("santo-andre", "Santo André", ["esporte clube santo andre"]),
    ("inter-de-limeira", "Inter de Limeira", ["inter de limeira", "internacional de limeira"]),
    ("agua-santa", "Água Santa", ["agua santa de diadema"]),
    ("hercilio-luz", "Hercílio Luz", ["hercilio luz"]),
    ("ypiranga", "Ypiranga", ["ypiranga de erechim"]),
    ("brasil-de-pelotas", "Brasil de Pelotas", ["brasil de pelotas", "xavante"]),
    ("sampaio-correa", "Sampaio Corrêa", ["sampaio correa"]),
    ("ferroviario", "Ferroviário", ["ferroviario atletico clube", "tubarao da barra"]),
    ("manaus", "Manaus", ["manaus futebol clube"]),
    ("volta-redonda", "Volta Redonda", ["volta redonda futebol clube", "voltaço"]),
    ("tombense", "Tombense", ["tombense"]),
    ("athletic", "Athletic", ["athletic club de sao joao del rei", "athletic mg"]),
    ("retro", "Retrô", ["retro futebol clube brasil", "retro fc"]),
    ("anapolis", "Anápolis", ["anapolis futebol clube"]),
    ("caxias", "Caxias", ["ser caxias", "caxias do sul futebol"]),
    ("sao-jose-rs", "São José-RS", ["sao jose de porto alegre", "sao jose rs"]),
    ("floresta", "Floresta", ["floresta esporte clube"]),
    ("itabaiana", "Itabaiana", ["itabaiana"]),
    ("marica", "Maricá", ["marica futebol clube"]),
    ("goiatuba", "Goiatuba", ["goiatuba esporte clube"]),
    ("sergipe", "Sergipe", ["club sportivo sergipe", "sergipe futebol"]),
    ("santa-cruz-rn", "Santa Cruz-RN", ["santa cruz de natal", "santa cruz rn"]),
    ("manauara", "Manauara", ["manauara esporte clube", "manauara"]),
    # Sao Jose EC (Sao Jose dos Campos): aliases especificos apenas.
    # "Sao Jose dos Campos" (cidade) NAO marca o clube.
    ("sao-jose-ec", "São José EC",
     ["sao jose ec", "sao jose e c", "sao jose esporte clube", "aguia do vale"]),
]
# nomes simples que tambem sao palavras/cidades/estados: exigem contexto de futebol
_CLUB_SIMPLE = {"santos": "santos", "bahia": "bahia", "vasco": "vasco",
                "fortaleza": "fortaleza", "cruzeiro": "cruzeiro",
                "vitoria": "vitoria", "ceara": "ceara", "sport": "sport",
                "goias": "goias", "cuiaba": "cuiaba", "juventude": "juventude",
                "guarani": "guarani", "botafogo": "botafogo",
                "londrina": "londrina", "maringa": "maringa",
                "brusque": "brusque", "confianca": "confianca",
                "noroeste": "noroeste", "treze": "treze",
                "ferroviaria": "ferroviaria", "caxias": "caxias",
                "anapolis": "anapolis", "itabaiana": "itabaiana", "sergipe": "sergipe", "abc": "abc",
                "goiatuba": "goiatuba", "tombense": "tombense"}
_FOOTBALL_CTX = ("futebol", "time", "clube", "jogador", "tecnico", "gol",
                 "campeonato", "brasileirao", "contrat", "elenco", "torcida",
                 "estadio", "partida", "jogo", "serie a", "serie b", "serie c",
                 "serie d", "copa", "atacante", "zagueiro", "goleiro", "meia",
                 "volante", "lateral", "treinador", "temporada", "rodada",
                 "amistoso", "pre temporada", "jogo treino", "sub 20", "estreia")

# Regras por modulo: (frase normalizada ou "re:<regex>", pontos-base).
# Peso do campo: titulo x3, URL/categorias do feed x2, resumo x1.
# Competicao explicita no titulo (4-5 pts) vence termo generico (1-2);
# verbo forte de transferencia (5) vence competicao citada de passagem.
_ESTADUAIS = [
    "paulistao", "campeonato paulista", "barezao", "cariocao", "campeonato carioca",
    "campeonato mineiro", "gauchao", "campeonato gaucho",
    "campeonato paranaense", "campeonato catarinense", "baianao",
    "campeonato baiano", "campeonato pernambucano", "campeonato cearense",
    "campeonato goiano", "candagao", "campeonato brasiliense",
    "campeonato capixaba", "parazao", "campeonato paraense",
    "campeonato amazonense", "campeonato maranhense", "campeonato potiguar",
    "campeonato paraibano", "campeonato alagoano", "campeonato sergipano",
    "campeonato piauiense", "campeonato mato grossense",
    "campeonato sul mato grossense", "campeonato tocantinense",
    "campeonato rondoniense", "campeonato acreano", "campeonato amapaense",
    "campeonato roraimense",
]
_ESTADUAIS_POPULARES = [
    "mineiro", "gaucho", "paranaense", "catarinense", "baiano",
    "pernambucano", "cearense", "goiano", "brasiliense", "capixaba",
    "paraense", "amazonense", "maranhense", "potiguar", "paraibano",
    "alagoano", "sergipano", "piauiense", "mato grossense",
    "sul mato grossense", "tocantinense", "rondoniense", "acreano",
    "amapaense", "roraimense", "carioca", "paulista",
]
MODULE_RULES = {
    "mercado": [
        ("mercado da bola", 5), ("vai e vem do mercado", 5),
        ("janela de transferencias", 5), ("janela de transferencia", 5),
        ("transferencia", 4), ("contratacao", 5), ("contratacoes", 5),
        ("contrata", 5), ("contratado", 4), ("contratada", 4),
        ("acerta com", 5), ("acerto com", 4), ("fecha com", 5),
        ("fechado com", 4), ("encaminha contratacao", 5),
        ("encaminha emprestimo", 5), ("encaminha renovacao", 5),
        ("reforco", 4), ("reforcos", 4), ("negociacao", 4),
        ("negocia", 4), ("emprestimo", 4), ("emprestado", 4),
        ("emprestada", 4), ("renovacao", 4), ("renova contrato", 5),
        ("renova com", 4), ("prorroga contrato", 4), ("rescisao", 4),
        ("rescinde", 4), ("sondagem", 4), ("sonda", 3),
        ("proposta", 3), ("propostas", 3), ("oferta", 3),
        ("interesse em", 3), ("demonstra interesse", 4),
        ("anuncia a contratacao", 5), ("anuncia contratacao", 5),
        ("anuncia o atacante", 4), ("anuncia o meia", 4),
        ("anuncia o zagueiro", 4), ("anuncia o goleiro", 4),
        ("anuncia o tecnico", 4), ("anuncia a chegada", 4),
        ("anuncia saida", 4), ("anuncia a saida", 4),
        ("confirma contratacoes", 5), ("confirma a contratacao", 5),
        ("apresentado", 3), ("apresentada", 3), ("apresentados", 3),
        ("apresenta oficialmente", 3), ("novo tecnico", 3),
        ("novo treinador", 3), ("deixa o clube", 4), ("deixa o time", 4),
        ("saida de", 3), ("chegada de", 3), ("a caminho do", 3),
        ("a caminho da", 3), ("vendido", 4), ("venda de", 3),
        ("compra de", 3), ("quer comprar", 4), ("resiste a comprar", 4),
        ("transfer ban", 4), ("lista de negociaveis", 4),
        ("negociaveis", 3), ("dispensado", 3), ("dispensa", 3),
        ("demitido", 3), ("demissao", 3), ("assume o comando", 3),
        ("re:anuncia (o|a|os|as)? ?(atacante|meia|zagueiro|goleiro|volante|lateral|tecnico|treinador|defensor|jogador)", 4),
        ("re:(mira|procura|quer|busca) (o|a|um|uma)? ?(atacante|meia|zagueiro|goleiro|volante|lateral|tecnico|treinador|reforco|jogador)", 4),
        ("re:deixa (o|a) [a-z]+ de cabeca erguida", 4),
        ("re:trocar o [a-z ]+ pelo", 4), ("re:troca o [a-z ]+ pelo", 4),
        ("re:ofertas? de times", 4), ("re:recusa ofertas", 4),
        ("esbarra", 3), ("tentativa de tirar", 3), ("vender jogadores", 4),
        ("vender jogador", 4), ("transfer bans", 4),
        ("quer voltar", 3), ("desejo de retornar", 3),
        ("sonho e voltar", 3), ("de olho em", 3), ("monitora", 3),
        ("re:deixa (o|a)? ?[a-z]+ de cabeca erguida", 4),
    ],
    "brasileirao-a": [
        ("campeonato brasileiro serie a", 5), ("brasileirao serie a", 5),
        ("serie a do brasileirao", 5), ("serie a do campeonato brasileiro", 5),
        ("brasileirao", 4), ("campeonato brasileiro", 3),
        ("tabela do brasileirao", 4), ("pontos corridos", 2),
        ("zona de rebaixamento", 2), ("rebaixamento", 2),
        ("serie a", 2),
    ],
    "brasileirao-b": [
        ("campeonato brasileiro serie b", 5), ("brasileirao serie b", 5),
        ("serie b do brasileirao", 5), ("serie b do campeonato brasileiro", 5),
        ("serie b", 3),
    ],
    "brasileirao-c": [
        ("campeonato brasileiro serie c", 5), ("brasileirao serie c", 5),
        ("serie c do brasileirao", 5), ("serie c do campeonato brasileiro", 5),
        ("serie c", 3),
    ],
    "brasileirao-d": [
        ("campeonato brasileiro serie d", 5), ("brasileirao serie d", 5),
        ("serie d do brasileirao", 5), ("serie d do campeonato brasileiro", 5),
        ("serie d", 3),
    ],
    "estaduais": (
        [(name, 4) for name in _ESTADUAIS]
        + [(name, 2) for name in _ESTADUAIS_POPULARES]
        + [("campeonato estadual", 4), ("campeonatos estaduais", 4),
           ("estaduais", 3), ("titulo estadual", 3), ("estadual", 2),
           ("re:campeonato [a-z ]+ 20[0-9][0-9] e lancado", 3)]
    ),
    "libertadores": [
        ("conmebol libertadores", 5), ("copa libertadores", 5),
        ("taca libertadores", 5), ("libertadores", 4),
    ],
    "sul-americana": [
        ("conmebol sul americana", 5), ("conmebol sudamericana", 5),
        ("copa sul americana", 5), ("sul americana", 4),
        ("sulamericana", 4), ("sudamericana", 4),
    ],
    "copas-estaduais": [
        ("copa paulista", 5), ("copa rio", 5), ("copa santa catarina", 5),
        ("copa parana", 5), ("copa fgf", 5), ("copa espirito santo", 5),
        ("copa alagoas", 5), ("copa pernambuco", 5),
        ("copa do nordeste", 5), ("copa verde", 5),
        ("copa maria bonita", 4), ("paulista cup", 4),
        ("recopa paraibana", 4), ("recopa estadual", 4),
        ("copa estadual", 4), ("copas estaduais", 5),
        ("re:recopa [a-z]+ana", 3),
    ],
    "copa-do-brasil": [
        ("copa do brasil", 5), ("copa brasil", 3),
    ],
    "copinha": [
        ("copa sao paulo de futebol junior", 5),
        ("copa sao paulo junior", 5), ("copa sao paulo de futebol jr", 5), ("copa sp de futebol junior", 5),
        ("copa sp junior", 5), ("copa sao paulo de juniores", 5),
        ("copa sao paulo", 4),
        # "Copinha" sozinha e a Copa SP Jr; com adjetivo regional e outra
        # competicao (ex.: Copinha Potiguar Sub-13) e nao entra.
        ("re:copinha(?! (potiguar|mineira|carioca|gaucha|paranaense|baiana|"
         "cearense|pernambucana|goiana|paraense|amazonense|maranhense|"
         "paraibana|alagoana|sergipana|piauiense|catarinense|capixaba|"
         "brasiliense|tocantinense|rondoniense|acreana|amapaense|"
         "roraimense|mato grossense|sul mato grossense))", 4),
    ],
    "selecao": [
        ("selecao brasileira", 5), ("selecao de futebol do brasil", 5),
        ("convocacao", 4), ("convocados", 4), ("convocado", 3),
        ("lista de convocados", 5), ("selecoes de base do brasil", 4),
        ("selecao sub 20", 4), ("selecao sub 17", 4),
        ("selecao feminina", 4), ("amarelinha", 3),
        ("eliminatorias", 4), ("amistoso da selecao", 5),
        ("na selecao", 3), ("da selecao", 3),
        ("re:copa do mundo[^.]{0,40}(brasil|selecao)", 4),
        ("re:(brasil|selecao)[^.]{0,40}copa do mundo", 4),
        ("re:cbf[^.]{0,40}selecao", 4),
    ],
    "futebol-feminino": [
        ("futebol feminino", 5), ("brasileirao feminino", 5),
        ("campeonato brasileiro feminino", 5),
        ("copa do brasil feminina", 5), ("libertadores feminina", 5),
        ("selecao brasileira feminina", 5), ("selecao feminina", 5),
        ("copa do mundo feminina", 4), ("mundial de clubes feminino", 5),
        ("brabas", 4), ("jogadoras", 3), ("jogadora", 3),
        ("feminino", 3), ("feminina", 3),
    ],
    "mundial": [
        ("mundial de clubes", 5), ("copa do mundo de clubes", 5),
        ("copa intercontinental", 5), ("intercontinental da fifa", 5),
        ("mundial interclubes", 5),
    ],
    "supercopa": [
        ("supercopa rei", 5), ("supercopa do brasil", 5), ("supercopa", 3),
    ],
}
# desempate quando dois modulos empatam em pontos: selecao e mercado (verbo
# forte de transferencia) vencem competicao citada de passagem.
_TIE_PRIORITY = {"futebol-feminino": 10, "selecao": 9, "mercado": 8, "copa-do-brasil": 7,
                 "libertadores": 7, "sul-americana": 7, "brasileirao-a": 6,
                 "brasileirao-b": 6, "brasileirao-c": 6, "brasileirao-d": 6,
                 "copas-estaduais": 5, "estaduais": 5, "copinha": 7}

_OTHER_SPORT_TERMS = (
    "formula 1", "formula e", "grand prix", "nba", "nfl", "tenis",
    "volei", "basquete", "surfe", "surf", "skate", "ginastica",
    "natacao", "atletismo", "ciclismo", "golfe", "mma", "ufc", "boxe",
    "esqui", "olimpiadas", "paralimpiadas", "futsal", "handebol",
    "rugby", "beisebol", "hoquei", "motogp", "stock car", "superliga",
    "jungle fight",
    # basquete: o NBB escapava porque clubes como Cruzeiro/Botafogo
    # tambem tem time de basquete e contavam como relevancia (27/12/2026)
    "nbb", "lnb", "wnba", "liga nacional de basquete", "copa super 8",
    "liga de basquete feminino", "campeonato brasileiro de basquete",
    "liga nacional de volei", "superliga de volei", "mundial de volei",
    "liga nacional de futsal", "lnfs", "mundial de futsal",
    "liga nacional de handebol", "roland garros", "wimbledon",
    "copa davis", "grand slam",
    # resumos multiesportivos das editorias regionais do GE
    "destaques do esporte", "principais destaques do esporte",
)
# Segmentos de URL de outros esportes (ex.: ge.globo.com/basquete/nbb/...).
# Vale mesmo com clube de futebol citado: o portal e so de futebol.
_OTHER_SPORT_URL = (
    "/basquete/", "/volei/", "/tenis/", "/formula-1/", "/formula-e/",
    "/mma/", "/ufc/", "/surf/", "/skate/", "/natacao/", "/atletismo/",
    "/ciclismo/", "/golfe/", "/futsal/", "/handebol/", "/ginastica/",
    "/boxe/", "/rugby/", "/olimpiadas/", "/jogos-olimpicos/",
    "/motogp/", "/stock-car/", "/beisebol/", "/hoquei/", "/judo/",
    "/triatlo/", "/maratona/", "/esportes-radicais/", "/nba/",
)
_FOREIGN_TERMS = (
    "premier league", "la liga", "champions league", "liga dos campeoes",
    "bundesliga", "ligue 1", "serie a italiana", "campeonato ingles",
    "campeonato espanhol", "campeonato italiano", "campeonato alemao",
    "campeonato frances", "campeonato portugues", "europa league",
    "liga europa", "conference league", "real madrid", "barcelona",
    "manchester united", "manchester city", "liverpool", "arsenal",
    "chelsea", "tottenham", "newcastle", "bayern", "borussia",
    "paris saint germain", "psg", "inter de milao", "milan", "juventus",
    "napoli", "roma", "atletico de madrid", "sevilla", "valencia",
    "benfica", "porto", "sporting", "ajax", "psv", "boca juniors",
    "river plate", "penarol", "nacional do uruguai", "colo colo",
    "al hilal", "al nassr", "al ahli", "al sadd", "inter miami",
    "futebol europeu", "futebol internacional", "supercopa da arabia",
    "liga saudita", "mls",
)
_BR_CONTEXT_TERMS = (
    "futebol brasileiro", "clubes brasileiros", "times brasileiros",
    "equipes brasileiras", "jogadores brasileiros", "cbf",
    "confederacao brasileira de futebol", "federacao paulista de futebol",
    "federacao carioca", "federacao mineira", "federacao gaucha",
    "federacao baiana", "federacao pernambucana", "federacao cearense",
    "federacao paranaense", "federacao catarinense", "federacao goiana",
    "federacao acreana", "ffac", "saf", "categorias de base",
    "futebol feminino brasileiro", "brasileirao feminino",
    "campeonato brasileiro feminino",
)

def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()

def _hay(text: str) -> str:
    """Texto normalizado so com letras/numeros e espacos, para casar frases."""
    return " " + re.sub(r"[^a-z0-9]+", " ", norm(text)).strip() + " "

def _phrase_in(phrase: str, hay: str) -> bool:
    if phrase.startswith("re:"):
        return bool(re.search(phrase[3:], hay))
    return f" {phrase} " in hay

def detect_clubs(title_norm: str, extra_norm: str = "") -> list[str]:
    hay = _hay(title_norm + " " + extra_norm)
    found = []
    for slug, _name, aliases in CLUBS:
        for alias in aliases:
            if _phrase_in(alias, hay):
                found.append(slug)
                break
    # homonimos estaduais nao sao o clube grande: Flamengo-PI != Flamengo,
    # Botafogo-SP/PB != Botafogo-RJ (os especificos ja entraram acima).
    if " flamengo pi " in hay or " flamengo do piaui " in hay:
        found = [f for f in found if f != "flamengo"]
    if any(s in found for s in ("botafogo-sp", "botafogo-pb")):
        found = [f for f in found if f != "botafogo"]
    if "portuguesa-santista" in found and " santos fc " not in hay:
        found = [f for f in found if f != "santos"]
    for word, slug in _CLUB_SIMPLE.items():
        if slug in found:
            continue
        if _phrase_in(word, hay) and any(ctx in hay for ctx in _FOOTBALL_CTX):
            found.append(slug)
    if " sao paulo " in hay and any(c in hay for c in _FOOTBALL_CTX + ("tricolor",)):
        if "sao-paulo" not in found:
            found.append("sao-paulo")
    if _phrase_in("inter", hay) and "inter de milao" not in hay \
            and "inter de limeira" not in hay \
            and any(c in hay for c in ("porto alegre", "colorado", "gaucho",
                                       "beira rio", "contrat", "elenco")):
        if "internacional" not in found:
            found.append("internacional")
    order = [c[0] for c in CLUBS]
    return sorted(set(found), key=order.index)


# ------------------------------------------------------- clubes dinamicos
# O cadastro de clubes aprende sozinho: quando uma noticia do GE vem de
# ge.globo.com/<uf>/[regiao/]futebol/times/<slug>/ e o slug nao esta
# cadastrado, o
# clube entra no cadastro persistente (data/clubs.json) e passa a aparecer
# no filtro do portal. ESPN/CNN usam /futebol/<slug>/ misturando clube e
# secao generica, entao nelas so aceitamos slug ja conhecido.
_UFS = {"ac","al","ap","am","ba","ce","df","es","go","ma","mt","ms","mg",
        "pa","pb","pr","pe","pi","rj","rn","rs","ro","rr","sc","sp","se","to"}
_GENERIC_URL_SLUGS = {
    "mercado-da-bola", "brasileirao", "campeonato-brasileiro", "serie-a",
    "serie-b", "serie-c", "serie-d", "copa-do-brasil", "libertadores",
    "sul-americana", "selecao", "selecao-brasileira", "estaduais",
    "campeonato-paulista", "campeonato-carioca", "campeonato-mineiro",
    "campeonato-gaucho", "paulista", "carioca", "mineiro", "gaucho",
    "futebol", "noticias", "ultimas-noticias", "agenda", "tabela",
    "tabelas", "jogos", "resultados", "mercado", "transferencias",
    "copas-estaduais", "copa-do-nordeste", "copa-verde", "supercopa",
    "mundial-de-clubes", "copa-do-mundo", "eliminatorias", "amistosos",
    "futebol-feminino", "categorias-de-base", "arbitragem", "var",
}
# slug de URL -> slug canonico do cadastro
_URL_CLUB_ALIASES = {
    "amazonas-fc": "amazonas", "sao-jose-sp": "sao-jose-ec",
    "atletico-mineiro": "atletico-mg", "america-mineiro": "america-mg",
    "red-bull-bragantino": "bragantino", "vasco-da-gama": "vasco",
    "athletico": "athletico-pr", "atletico-paranaense": "athletico-pr",
    "sport-recife": "sport", "santos-fc": "santos",
    "sao-paulo-fc": "sao-paulo", "gremio-fbpa": "gremio",
    "internacional-rs": "internacional", "botafogo-rj": "botafogo",
    "fluminense-fc": "fluminense", "ec-bahia": "bahia",
    "ec-vitoria": "vitoria", "ceara-sc": "ceara", "fortaleza-ec": "fortaleza",
    "goias-ec": "goias", "cuiaba-ec": "cuiaba", "avai-fc": "avai",
    "chapecoense-af": "chapecoense", "coritiba-fc": "coritiba",
}
# nomes de exibicao conhecidos para clubes aprendidos pelo slug
_LEARNED_LABELS = {
    "asa": "ASA", "atletico-pi": "Atlético-PI", "comercial-sp": "Comercial-SP",
    "falcon": "Falcon", "humaita": "Humaitá", "luminense": "Luminense",
    "sao-jose-ec": "São José EC",
}
# aliases de texto para clubes aprendidos (evitar palavra comum solta)
_LEARNED_ALIASES = {
    "asa": ["asa de arapiraca"],
    "atletico-pi": ["atletico pi", "atletico piauiense"],
    "comercial-sp": ["comercial de ribeirao preto", "comercial sp"],
    "falcon": ["falcon futebol clube", "falcon de barra dos coqueiros"],
    "humaita": ["humaita futebol clube", "humaita do acre"],
    "luminense": ["luminense atletico clube", "luminense"],
}
_ACRONYMS = {"asa", "crb", "csa", "abc", "ec", "fc", "sc", "af", "se", "aa"}

def label_from_slug(slug: str) -> str:
    if slug in _LEARNED_LABELS:
        return _LEARNED_LABELS[slug]
    parts = slug.split("-")
    words = []
    for i, part in enumerate(parts):
        if part in _UFS and i == len(parts) - 1 and len(parts) > 1:
            words.append(part.upper())
        elif part in _ACRONYMS:
            words.append(part.upper())
        elif part in ("de", "da", "do", "das", "dos", "e") and i > 0:
            words.append(part)
        else:
            words.append(part.capitalize())
    label = " ".join(words)
    # sufixo de UF com hifen: "Comercial SP" -> "Comercial-SP"
    if len(parts) > 1 and parts[-1] in _UFS:
        label = label.rsplit(" ", 1)[0] + "-" + parts[-1].upper()
    return label

def seed_club_registry() -> dict:
    return {slug: {"name": name, "aliases": list(aliases), "source": "cadastro"}
            for slug, name, aliases in CLUBS}

def load_club_registry(path: Path) -> dict:
    """Cadastro persistente mesclado com a semente; nunca apaga aprendidos."""
    registry = seed_club_registry()
    saved = load_json(path, {})
    clubs = saved.get("clubs", {}) if isinstance(saved, dict) else {}
    if isinstance(clubs, dict):
        for slug, entry in clubs.items():
            if not isinstance(entry, dict) or not re.fullmatch(r"[a-z0-9-]+", slug or ""):
                continue
            if slug in registry:
                # mantem nome/aliases da semente, preserva metadados salvos
                for key in ("first_seen",):
                    if entry.get(key):
                        registry[slug][key] = entry[key]
                continue
            name = entry.get("name") or label_from_slug(slug)
            aliases = [a for a in entry.get("aliases", []) if isinstance(a, str)]
            registry[slug] = {"name": name, "aliases": aliases,
                              "source": entry.get("source", "aprendido")}
            if entry.get("first_seen"):
                registry[slug]["first_seen"] = entry["first_seen"]
    return registry

def save_club_registry(path: Path, registry: dict) -> None:
    save_json(path, {
        "note": "Cadastro persistente de clubes do Clique da Bola: clubes do "
                "cadastro inicial + clubes aprendidos automaticamente pelo "
                "padrao de URL das fontes. Nunca apaga clube ja aprendido.",
        "count": len(registry),
        "clubs": {slug: registry[slug] for slug in sorted(registry)},
    })

def _valid_club_slug(slug: str) -> bool:
    if not slug or slug in _GENERIC_URL_SLUGS or len(slug) > 32:
        return False
    parts = slug.split("-")
    if len(parts) > 4 or any(p.isdigit() for p in parts):
        return False
    return bool(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug))

def club_slugs_from_url(link: str, registry: dict) -> list[str]:
    """Detecta clube pelo padrao de URL; aprende clube novo do GE.

    Retorna slugs canonicos. Clube novo so e aprendido do padrao forte
    ge.globo.com/<uf>/futebol/times/<slug>/ (edicoes regionais brasileiras).
    Em ESPN/CNN (/futebol/<slug>/) so retorna slug ja conhecido, para nao
    aprender clube estrangeiro nem secao generica.
    """
    path = urllib.parse.urlsplit(link or "").path.lower()
    found: list[str] = []
    m = re.match(r"^/([a-z]{2})/(?:[a-z0-9-]+/)?futebol/times/([a-z0-9-]+)/", path)
    if m and m.group(1) in _UFS:
        raw = m.group(2)
        slug = _URL_CLUB_ALIASES.get(raw, raw)
        if _valid_club_slug(raw):
            if slug not in registry:
                registry[slug] = {
                    "name": label_from_slug(slug),
                    "aliases": _LEARNED_ALIASES.get(
                        slug, [slug.replace("-", " ")] if len(slug) >= 4 else []),
                    "source": "aprendido-url-ge",
                    "first_seen": datetime.now(timezone.utc).date().isoformat(),
                }
                print(f"[clube novo] {slug} ({registry[slug]['name']}) aprendido de {link}")
            found.append(slug)
        return found
    for pattern in (r"^/esportes/futebol/([a-z0-9-]+)/",
                    r"^/futebol/([a-z0-9-]+)/artigo/"):
        m = re.match(pattern, path)
        if m:
            raw = m.group(1)
            slug = _URL_CLUB_ALIASES.get(raw, raw)
            if _valid_club_slug(raw) and slug in registry:
                found.append(slug)
            break
    return found

def detect_registry_clubs(title: str, extra: str, registry: dict) -> list[str]:
    """Clubes aprendidos citados pelo nome/alias no texto."""
    hay = _hay(title + " " + extra)
    seed = {c[0] for c in CLUBS}
    found = []
    for slug, entry in registry.items():
        if slug in seed:
            continue
        for alias in entry.get("aliases", []):
            if alias and _phrase_in(norm(alias), hay):
                found.append(slug)
                break
    return found

def classify(title: str, summary: str, link: str,
             feed_cats: list[str], registry: dict | None = None) -> dict:
    """Classifica a noticia: modulo principal, categorias e escopo.

    Retorna dict com module, categories, clubs, scores e in_scope.
    Fora de escopo (outro esporte ou futebol estrangeiro sem envolvimento
    brasileiro, ou sem nenhuma relevancia brasileira detectavel) deve ser
    descartado pelo chamador.
    """
    fields = [(_hay(title), 3), (_hay(link + " " + " ".join(feed_cats)), 2),
              (_hay(summary), 1)]
    title_hay = fields[0][0]
    clubs = detect_clubs(title, summary + " " + link + " " + " ".join(feed_cats))
    if registry is not None:
        for slug in club_slugs_from_url(link, registry) + \
                detect_registry_clubs(title, summary, registry):
            if slug not in clubs:
                clubs.append(slug)
    scores: dict[str, int] = {}
    serie_bcd_explicit = any(
        _phrase_in(p, title_hay)
        for p in ("serie b", "serie c", "serie d"))
    for module, rules in MODULE_RULES.items():
        total = 0
        for phrase, points in rules:
            for hay, weight in fields:
                if _phrase_in(phrase, hay):
                    # nome popular nao soma quando o nome explicito do mesmo
                    # estadual ja casou no mesmo campo (evita inflar pontos)
                    if module == "estaduais" and phrase in _ESTADUAIS_POPULARES \
                            and any(_phrase_in(e, hay) for e in _ESTADUAIS):
                        continue
                    if phrase in ("libertadores", "sul americana", "supercopa",
                                  "copa brasil") and any(
                            _phrase_in(e, hay) for e in (
                                "conmebol libertadores", "copa libertadores",
                                "conmebol sul americana", "copa sul americana",
                                "supercopa rei", "supercopa do brasil",
                                "copa do brasil")):
                        continue
                    # "brasileirao/campeonato brasileiro" generico nao conta
                    # para a Serie A quando a noticia e da B/C/D.
                    if module == "brasileirao-a" and serie_bcd_explicit \
                            and phrase in ("brasileirao", "campeonato brasileiro"):
                        continue
                    # "serie a" solto so e Brasileirao com contexto brasileiro
                    if phrase == "serie a" and not clubs \
                            and "brasileirao" not in hay and "brasil" not in hay:
                        continue
                    total += points * weight
        if total:
            scores[module] = total
    # ajustes de mercado: emprestimo bancario e cargos administrativos nao
    # sao movimentacao de jogador/tecnico.
    if "mercado" in scores:
        if ("emprestimo de r" in title_hay or "emprestimo de " in title_hay
                and ("milhoes" in title_hay or "banco" in title_hay)):
            scores["mercado"] = max(0, scores["mercado"] - 12)
        if any(t in title_hay for t in (" ceo ", "diretor financeiro",
                                        "vaga para", "linkedin")):
            scores["mercado"] = 0
        if not scores["mercado"]:
            del scores["mercado"]

    # Futebol feminino fica isolado na propria aba (pedido de Joao em
    # 2026-12-23): nao entra em Mercado, Estaduais, Selecao nem nas
    # principais/Ultimas.
    if scores.get("futebol-feminino", 0) >= 6:
        scores = {"futebol-feminino": scores["futebol-feminino"]}
    categories = [m for m in MODULE_IDS if scores.get(m, 0) >= 6]
    categories += [m for m in INTERNAL_CATEGORIES if scores.get(m, 0) >= 6]
    categories.sort(key=lambda m: -scores.get(m, 0))
    module_candidates = [m for m in categories if m in MODULE_IDS]
    module = max(module_candidates,
                 key=lambda m: (scores[m], _TIE_PRIORITY.get(m, 0)),
                 default="ultimas")

    hay_all = " ".join(h for h, _ in fields)
    other_sport = any(_phrase_in(t, title_hay) for t in _OTHER_SPORT_TERMS)
    link_low = (link or "").lower()
    if "/futebol" not in link_low and any(
            seg in link_low for seg in _OTHER_SPORT_URL):
        other_sport = True
    foreign = any(_phrase_in(t, hay_all) for t in _FOREIGN_TERMS)
    br_context = any(_phrase_in(t, hay_all) for t in _BR_CONTEXT_TERMS)
    relevant = bool(categories or clubs or br_context)
    in_scope = relevant
    if other_sport and not categories and "selecao" not in categories:
        in_scope = False
    if other_sport and "futebol" not in title_hay \
            and "selecao" not in categories:
        in_scope = False  # ex.: Superliga Feminina (volei) nao e futebol
    if foreign and not clubs and not br_context \
            and "selecao" not in categories:
        in_scope = False
    if not relevant:
        in_scope = False
    return {"module": module, "categories": categories, "clubs": clubs,
            "scores": scores, "in_scope": in_scope}

# ------------------------------------------------------------------- rede
def fetch(url: str, accept: str,
          extra_headers: dict | None = None) -> tuple[bytes, int]:
    """GET com timeout e retry com backoff. Retorna (corpo, http_status)."""
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            headers = {"User-Agent": USER_AGENT, "Accept": accept,
                       "Accept-Language": "pt-BR,pt;q=0.9",
                       "Accept-Encoding": "gzip"}
            if extra_headers:
                headers.update(extra_headers)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read(MAX_BYTES + 1)
                if resp.headers.get("Content-Encoding", "").lower() == "gzip" \
                        and body:
                    body = gzip.decompress(body)
                if len(body) > MAX_BYTES:
                    raise ValueError("resposta maior que o limite de seguranca")
                if not body.strip():
                    # Algumas fontes (ex.: ESPN Brasil em 27/12/2026)
                    # respondem 200 com corpo vazio de forma intermitente
                    # para o GitHub Actions. Sem retry, isso virava
                    # ParseError e a fonte ficava fora ate a proxima
                    # coleta; tratando como falha repetivel, o backoff
                    # abaixo tenta de novo na mesma rodada.
                    raise ValueError("resposta vazia do servidor")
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

def parse_date(raw: str, source_id: str = "") -> datetime | None:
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
    if source_id == "espn":
        # O RSS da ESPN Brasil carimba o horario de Brasilia com rotulo
        # "EST" (UTC-5): confiar no rotulo joga a noticia 2h para o futuro.
        # Reinterpretar o relogio de parede como America/Sao_Paulo.
        dt = dt.replace(tzinfo=TZ_BR)
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    # Nenhuma noticia pode estar no futuro: carimbo adiantado da fonte
    # (ex.: materia programada) e limitado ao momento da coleta.
    now = datetime.now(timezone.utc)
    if dt > now + timedelta(minutes=15):
        dt = now
    return dt

def child_text(item: ET.Element, names: tuple[str, ...]) -> str:
    for child in item:
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names and child.text and child.text.strip():
            return child.text.strip()
        if tag == "link" and "link" in names and child.get("href"):
            return child.get("href", "").strip()
    return ""

_IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".avif")
_IMG_SKIP = ("logo", "avatar", "icon", "favicon", "placeholder",
             "pixel", "tracking", "blank.", "spacer")

def _valid_image(url: str) -> str:
    url = html.unescape((url or "").strip())
    if not url.startswith(("http://", "https://")):
        return ""
    low = url.lower()
    if any(s in low for s in _IMG_SKIP):
        return ""
    return url

def extract_image(item: ET.Element) -> str:
    """URL da imagem da noticia no feed (miniatura da fonte, sem baixar).

    Procura, nesta ordem: media:content/media:thumbnail (maior largura),
    enclosure de imagem, itunes:image e a primeira <img> da descricao ou
    do conteudo. Retorna "" quando o feed nao traz imagem utilizavel.
    """
    best, best_w = "", -1
    for el in item.iter():
        tag = el.tag.rsplit("}", 1)[-1].lower()
        if tag in ("content", "thumbnail") and el.get("url"):
            medium = (el.get("medium") or "").lower()
            mime = (el.get("type") or "").lower()
            if medium and medium != "image":
                continue
            if mime and not mime.startswith("image/"):
                continue
            url = _valid_image(el.get("url", ""))
            if not url:
                continue
            try:
                width = int(el.get("width") or 0)
            except ValueError:
                width = 0
            if width and width < 120:
                continue  # miniatura pequena demais / pixel de rastreio
            if width > best_w:
                best, best_w = url, width
    if best:
        return best
    for el in item.iter():
        tag = el.tag.rsplit("}", 1)[-1].lower()
        if tag == "enclosure" and el.get("url"):
            mime = (el.get("type") or "").lower()
            url = _valid_image(el.get("url", ""))
            if url and (mime.startswith("image/")
                        or url.lower().split("?")[0].endswith(_IMG_EXT)):
                return url
        if tag == "image" and el.get("href"):
            url = _valid_image(el.get("href", ""))
            if url:
                return url
    for el in item.iter():
        tag = el.tag.rsplit("}", 1)[-1].lower()
        if tag in ("description", "summary", "encoded") and el.text:
            for m in re.finditer(
                    r"<img[^>]+(?:src|data-src)\s*=\s*[\"']([^\"']+)[\"']",
                    el.text, re.IGNORECASE):
                url = _valid_image(m.group(1))
                if url:
                    return url
    return ""

def fetch_og_image(link: str) -> str:
    """og:image da materia (imagem de compartilhamento da propria fonte).

    Fallback para feeds sem imagem no item (ex.: ESPN Brasil). Le so o
    comeco do HTML, uma tentativa, timeout curto; qualquer falha vira "".
    """
    try:
        req = urllib.request.Request(link, headers={
            "User-Agent": USER_AGENT, "Accept": "text/html",
            "Accept-Language": "pt-BR,pt;q=0.9"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = resp.read(400_000).decode("utf-8", "ignore")
    except Exception:
        return ""
    for pattern in (
            r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
            r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']',
            r'name=["\']twitter:image["\'][^>]*content=["\']([^"\']+)'):
        m = re.search(pattern, body, re.IGNORECASE)
        if m:
            return _valid_image(m.group(1))
    return ""

def parse_feed(body: bytes, source: dict, registry: dict) -> list[dict]:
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
        published = parse_date(child_text(item, ("pubdate", "published", "updated", "date")), source["id"])
        if published is None:
            continue  # sem data confiavel, nao publica
        result = classify(title, summary, link, feed_cats, registry)
        if not result["in_scope"]:
            continue  # fora do escopo: so futebol brasileiro e Selecao
        out.append({
            "id": hashlib.sha1(canonical_link(link).encode()).hexdigest()[:16],
            "title": title,
            "summary": summary,
            "image": extract_image(item),
            "link": link,
            "source": source["name"],
            "source_id": source["id"],
            "published_at": published.isoformat().replace("+00:00", "Z"),
            "module": result["module"],
            "categories": result["categories"],
            "clubs": result["clubs"],
            "club_labels": {c: registry[c]["name"] for c in result["clubs"]
                            if c in registry},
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


# ------------------------------------------------------- GE (tabela completa)
GE_TABLE_URL = "https://ge.globo.com/futebol/brasileirao-serie-a/"

def _extract_const_json(script: str, name: str):
    marker = f"const {name}"
    i = script.index(marker)
    j = script.index("{", i)
    depth, instr, esc = 0, False, False
    for k in range(j, len(script)):
        c = script[k]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return json.loads(script[j:k + 1])
    raise ValueError(f"const {name} incompleta")

def fetch_ge_matches(statuses: list[dict], now: datetime) -> dict | None:
    """Tabela completa do Brasileirao a partir da pagina publica do GE
    (JSON de classificacao embutido na pagina). So dados factuais da
    tabela/jogos, com fonte e link; sem reproduzir materia."""
    try:
        body, _ = fetch(GE_TABLE_URL, "text/html")
        html_text = body.decode("utf-8", "ignore")
        m = re.search(r'<script type="text/javascript" id="scriptReact">'
                      r'([\s\S]*?)</script>', html_text)
        if not m:
            raise ValueError("scriptReact nao encontrado na pagina do GE")
        data = _extract_const_json(m.group(1), "classificacao")
        rows = data.get("classificacao") or []
        table = [{
            "rank": _int(r.get("ordem")), "team": r.get("nome_popular", ""),
            "played": _int(r.get("jogos")), "won": _int(r.get("vitorias")),
            "drawn": _int(r.get("empates")), "lost": _int(r.get("derrotas")),
            "goals_for": _int(r.get("gols_pro")),
            "goals_against": _int(r.get("gols_contra")),
            "goal_diff": _int(r.get("saldo_gols")),
            "points": _int(r.get("pontos")),
            "form": "".join({"v": "W", "e": "D", "d": "L"}.get(
                str(x).lower(), "") for x in (r.get("ultimos_jogos") or [])),
        } for r in rows if r.get("nome_popular")]
        if len(table) < 20:
            raise ValueError(f"tabela do GE com apenas {len(table)} times")
        results, upcoming = [], []
        rodada = _int((data.get("rodada") or {}).get("atual"))
        for g in data.get("lista_jogos") or []:
            eq = g.get("equipes") or {}
            home = (eq.get("mandante") or {}).get("nome_popular", "")
            away = (eq.get("visitante") or {}).get("nome_popular", "")
            if not home or not away:
                continue
            when = None
            raw = g.get("data_realizacao") or ""
            try:
                when = datetime.fromisoformat(raw).replace(tzinfo=TZ_BR)
            except ValueError:
                when = None
            item = {
                "home": home, "away": away,
                "home_score": _int(g.get("placar_oficial_mandante")),
                "away_score": _int(g.get("placar_oficial_visitante")),
                "round": rodada,
                "venue": (g.get("sede") or {}).get("nome_popular") or "",
                "date": raw[:10],
                "kickoff_at": when.astimezone(timezone.utc).isoformat().replace(
                    "+00:00", "Z") if when else None,
                "status": "",
            }
            if item["home_score"] is not None and g.get("jogo_ja_comecou"):
                results.append(item)
            else:
                upcoming.append(item)
        edition = (data.get("edicao") or {}).get("nome", "")
        season_match = re.search(r"(20\d\d)", edition)
        statuses.append({
            "id": "ge-tabela", "name": "GE (tabela do Brasileirão)",
            "url": GE_TABLE_URL, "enabled": True, "optional": False,
            "status": "ok", "items": len(table),
            "checked_at": now.isoformat().replace("+00:00", "Z"),
            "error": None,
            "detail": f"tabela completa {len(table)} times, rodada {rodada}, "
                      f"{len(results)} resultados, {len(upcoming)} próximos jogos",
        })
        return {
            "source": "GE (Globo Esporte)", "source_url": GE_TABLE_URL,
            "league": "Brasileirão Série A", "league_id": "ge-serie-a",
            "live": False,
            "note": "Tabela completa do Brasileirão a partir da página "
                    "pública do GE, atualizada a cada coleta. Sem placar "
                    "ao vivo garantido: vale a última coleta.",
            "season": season_match.group(1) if season_match else None,
            "table_complete": True,
            "generated_at": now.isoformat().replace("+00:00", "Z"),
            "table": table, "results": results[:20],
            "upcoming": upcoming[:20],
        }
    except Exception as e:
        statuses.append({
            "id": "ge-tabela", "name": "GE (tabela do Brasileirão)",
            "url": GE_TABLE_URL, "enabled": True, "optional": False,
            "status": "erro", "items": 0,
            "checked_at": now.isoformat().replace("+00:00", "Z"),
            "error": f"{type(e).__name__}: {e}"[:400],
            "detail": "fallback TheSportsDB (top 5)",
        })
        return None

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

    registry = load_club_registry(DATA / "clubs.json")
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
            fetch_url = source["url"]
            if source["id"] == "espn":
                # A ESPN Brasil responde 200 com corpo vazio de forma
                # intermitente para o GitHub Actions (27/12/2026: ok em
                # algumas coletas, vazio na maioria), embora o feed abra
                # no navegador. O parametro anti-cache muda a chave de
                # cache do CDN e forca uma resposta nova do feed; a URL
                # canonica continua sendo a registrada no status.
                fetch_url += f"?cb={int(now.timestamp())}"
            if source["id"] == "espn":
                # Cabecalhos completos (UA continua identificado): a
                # ESPN responde corpo vazio para parte das requisicoes
                # do GitHub Actions, embora o feed abra no navegador.
                body, http_status = fetch(
                    fetch_url, "*/*",
                    {"Referer": "https://www.espn.com.br/"})
            else:
                body, http_status = fetch(
                    fetch_url,
                    "application/rss+xml, application/xml, text/xml")
            items = parse_feed(body, source, registry)
            fresh.extend(items)
            entry.update(status="ok", items=len(items), http_status=http_status)
            print(f"[ok]   {source['name']}: {len(items)} noticias de futebol")
        except Exception as e:
            # So HTTPError tem codigo HTTP; ParseError tambem tem .code
            # (codigo interno do expat) e ja apareceu como http_status=3.
            code = e.code if isinstance(e, urllib.error.HTTPError) else None
            entry.update(status="erro", http_status=code,
                         error=f"{type(e).__name__}: {e}"[:300])
            print(f"[erro] {source['name']}: {entry['error']}", file=sys.stderr)
        statuses.append(entry)

    # imagens: reaproveita a ja conhecida da coleta anterior (cache pelo
    # link) e, para as sem imagem no feed, busca o og:image da materia,
    # com teto por rodada para nao pesar nas fontes. Tentativa que falha
    # fica registrada (og_tried_at) e so repete depois de 12h, para nao
    # gastar o teto toda rodada nas mesmas materias sem og:image.
    prev_images = {canonical_link(i["link"]): i["image"]
                   for i in prev_items if i.get("image") and i.get("link")}
    prev_tried = {canonical_link(i["link"]): i["og_tried_at"]
                  for i in prev_items if i.get("og_tried_at") and i.get("link")}
    og_budget = 40

    def og_due(item) -> bool:
        tried = item.get("og_tried_at", "")
        if not tried:
            return True
        try:
            when = datetime.fromisoformat(tried.replace("Z", "+00:00"))
        except Exception:
            return True
        return now - when > timedelta(hours=12)

    def try_og(item) -> None:
        nonlocal og_budget
        if item.get("image") or og_budget <= 0 or not og_due(item):
            return
        og_budget -= 1
        item["og_tried_at"] = now.isoformat().replace("+00:00", "Z")
        item["image"] = fetch_og_image(item["link"])

    for item in sorted(fresh, key=lambda i: i["published_at"], reverse=True):
        if item.get("image"):
            continue
        key = canonical_link(item["link"])
        item["image"] = prev_images.get(key, "")
        if not item["image"] and prev_tried.get(key):
            item["og_tried_at"] = prev_tried[key]
        try_og(item)

    # merge: novas primeiro; antigas preservam fontes que falharam
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    merged, seen_links, seen_titles = [], set(), set()
    candidates = sorted(fresh, key=lambda i: i["published_at"], reverse=True) + \
        sorted(prev_items, key=lambda i: i.get("published_at", ""), reverse=True)
    for item in candidates:
        result = classify(item.get("title", ""), item.get("summary", ""),
                          item.get("link", ""), [], registry)
        if not result["in_scope"]:
            continue
        clubs = list(result["clubs"])
        for slug in item.get("clubs", []):
            if slug in registry and slug not in clubs:
                clubs.append(slug)
        item = {**item, "module": result["module"],
                "categories": result["categories"],
                "clubs": clubs,
                "club_labels": {c: registry[c]["name"] for c in clubs
                                if c in registry}}
        try:
            published = datetime.fromisoformat(
                item["published_at"].replace("Z", "+00:00"))
            if published > now + timedelta(minutes=15):
                # carimbo no futuro (ex.: rotulo EST da ESPN em coleta
                # antiga): limitar ao agora; itens ainda no feed sao
                # substituidos pela versao fresca ja corrigida na origem.
                published = now
                item["published_at"] = published.isoformat().replace(
                    "+00:00", "Z")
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
    # noticias preservadas de coletas anteriores (ja fora do feed) tambem
    # ganham a busca de og:image, com o teto que sobrou da rodada: sem
    # isso, item antigo sem foto ficava sem foto para sempre.
    for item in merged:
        if og_budget <= 0:
            break
        try_og(item)

    if merged:
        save_json(DATA / "news.json", {
            "generated_at": now.isoformat().replace("+00:00", "Z"),
            "timezone": "America/Sao_Paulo", "count": len(merged),
            "note": "Títulos, resumos curtos e miniaturas dos feeds RSS das "
                    "fontes; a matéria completa está no link original de "
                    "cada notícia.",
            "items": merged,
        })
    else:
        print("[aviso] nenhuma noticia valida; news.json anterior preservado",
              file=sys.stderr)

    matches = fetch_ge_matches(statuses, now) or fetch_matches(statuses, now)
    if matches:
        save_json(DATA / "matches.json", matches)
    else:
        print("[aviso] TheSportsDB indisponivel; matches.json anterior preservado",
              file=sys.stderr)

    save_club_registry(DATA / "clubs.json", registry)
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
