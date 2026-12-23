# ⚽ Clique da Bola — Portal de Futebol Autônomo 24/7 (custo zero)

Portal profissional **exclusivo sobre futebol brasileiro e Seleção
Brasileira**, **totalmente
autônomo**: coleta notícias de feeds RSS públicos, tabela/resultados do
Brasileirão de API gratuita, e se atualiza sozinho a cada 5 minutos — sem
depender do seu computador ligado, sem servidor pago e sem mensalidade.

**URL publicada:** https://cliquedabola.github.io/clique-da-bola/

---

## Como funciona (arquitetura)

```
GitHub Actions (cron a cada 5 min em minutos quebrados — 2,7,12,… — grátis em repo público)
        │  roda scripts/update.py (Python, só biblioteca padrão)
        ▼
  Coleta RSS: ESPN Brasil · CNN Brasil · Metrópoles
              (+ GE, Folha e Agência Brasil como tentativa opcional)
  Coleta TheSportsDB: tabela, últimos resultados, próximos jogos
        │  deduplica, classifica por módulo/clube, filtra o escopo
              brasileiro, valida, registra status
        ▼
  Commita data/news.json · data/matches.json · data/status.json
        │  (somente se algo mudou)
        ▼
GitHub Pages (hospedagem estática gratuita, HTTPS incluído)
        ▼
  index.html + assets/ leem os JSONs e montam o portal no navegador
  admin.html mostra a saúde das fontes e atalhos de manutenção
```

Não há banco de dados nem servidor: os JSONs versionados no repositório são o
" banco de dados". Isso mantém o custo em **zero** e a manutenção mínima.

### Estrutura do repositório

| Arquivo | Função |
|---|---|
| `index.html` | Página inicial do portal |
| `admin.html` | Painel de status (somente leitura) + atalhos administrativos |
| `assets/style.css` / `assets/app.js` / `assets/admin.js` | Visual e comportamento (vanilla, sem build) |
| `assets/config.js` | **Edite aqui** o nome do seu repositório (`cliquedabola/clique-da-bola`) |
| `scripts/update.py` | Coletor automático (RSS + TheSportsDB, só stdlib) |
| `data/news.json` | Notícias publicadas (gerado automaticamente) |
| `data/matches.json` | Tabela/resultados/próximos jogos (gerado) |
| `data/status.json` | Saúde de cada fonte (gerado) |
| `data/blocklist.json` | **Edite aqui** para bloquear links/títulos ou desligar fontes |
| `.github/workflows/update.yml` | Automação: cron de 5 em 5 min (minutos quebrados) + execução manual |
| `data/clubs.json` | Cadastro persistente de clubes: inicial + aprendidos automaticamente pela URL das fontes (nunca apaga clube aprendido) |

---

## Publicação passo a passo (única parte manual, ~5 minutos)

Você precisa de uma **conta gratuita no GitHub**. Depois:

1. **Crie o repositório**
   - Acesse <https://github.com/new>
   - Repository name: `clique-da-bola`
   - Visibilidade: **Public** (obrigatório para Pages + Actions gratuitos)
   - **Não** marque "Add a README file" (o projeto já tem um)
   - Clique em **Create repository**

2. **Suba os arquivos**
   - Na página do repositório vazio, clique em
     **"uploading an existing file"**
   - Arraste **todo o conteúdo** da pasta do projeto (incluindo as pastas
     `assets`, `data`, `scripts` e `.github`) — ou descompacte o
     `clique-da-bola.zip` e arraste os arquivos de dentro dele
   - ⚠️ Confira se a pasta `.github/workflows/update.yml` subiu junto
     (pastas ocultas às vezes ficam de fora no arrastar; se faltar, crie o
     arquivo pelo botão **Add file → Create new file** com o caminho
     `.github/workflows/update.yml` e cole o conteúdo)
   - Clique em **Commit changes**

3. **Configure seu usuário no site**
   - Abra `assets/config.js`, clique no lápis (editar) e troque
     `cliquedabola/clique-da-bola` pelo seu, ex.: `joaoexemplo/clique-da-bola`
   - (Opcional, para SEO) faça a mesma troca em `robots.txt` e `sitemap.xml`
   - **Commit changes**

4. **Ative o site (GitHub Pages)**
   - No repositório: **Settings → Pages**
   - Em "Build and deployment": Source = **Deploy from a branch**,
     Branch = **main**, pasta = **/ (root)** → **Save**
   - Em 1–2 minutos o site estará em
     `https://SEU-USUARIO.github.io/clique-da-bola/`

5. **Ative e teste a automação**
   - Aba **Actions** → se aparecer um aviso, clique em
     **"I understand my workflows, enable them"**
   - Clique em **"Atualizar Clique da Bola" → Run workflow → Run workflow**
   - Aguarde ficar verde (✓). Pronto: a partir daí ele roda sozinho
     **a cada 5 minutos**, 24/7, mesmo com seu PC desligado.

> Dica: em **Settings → Actions → General → Workflow permissions**, deixe
> **"Read and write permissions"** marcado (necessário para o robô commitar
> as notícias atualizadas). Em repositórios novos isso já costuma vir assim
> para o `GITHUB_TOKEN` com a permissão declarada no workflow.

---

## Fontes integradas e limites gratuitos

| Fonte | O que entra | Limite / observação |
|---|---|---|
| **ESPN Brasil** (RSS) | Notícias de futebol (`/futebol/`) | Feed público; resumos às vezes vêm vazios no próprio feed |
| **CNN Brasil** (RSS) | Só `/esportes/futebol/` | Feed geral filtrado por futebol |
| **Metrópoles** (RSS) | Só `/esportes/`, sem outros esportes | Feed geral filtrado |
| GE, Folha Esporte, Agência Brasil (RSS) | Tentativa opcional | Não confirmados na rede de desenvolvimento (403); se responderem no GitHub Actions, entram sozinhos. Falha é registrada e não quebra nada. Desligue em `data/blocklist.json` se quiser |
| **TheSportsDB** (API, chave pública gratuita `123`) | Tabela, últimos resultados, próximos jogos do Brasileirão | **30 requisições/min** (usamos ≤4 a cada 5 min). A chave gratuita retorna **só os 5 primeiros da tabela** e poucos resultados — o portal rotula "top 5" e não inventa o restante |
| GitHub Pages | Hospedagem + HTTPS + subdomínio `github.io` | Grátis em repo público; pensado para sites estáticos, não para uso comercial pesado |
| GitHub Actions | Cron de atualização | Grátis em repo público. O cron **pode atrasar alguns minutos** em horários de pico e é pausado após 60 dias sem atividade no repositório (os commits automáticos contam como atividade) |

**Direitos autorais:** o portal exibe apenas **título, resumo curto do próprio
feed, nome da fonte, horário e link** para a matéria completa no site
original. Nenhum texto integral de terceiros é reproduzido, e não usamos
imagens de terceiros (escudos são iniciais em círculo, desenhadas em CSS).
O Google News RSS foi descartado de propósito: os termos do feed restringem
o uso a fins pessoais/não comerciais.

---

## Escopo e classificação inteligente por módulo

O portal é **exclusivo de futebol brasileiro e Seleção Brasileira**:
Brasileirão A/B/C/D, os **27 estaduais** (Paulistão, Carioca, Mineiro,
Gaúcho, Paranaense, Catarinense, Baiano, Pernambucano, Cearense, Goiano,
Candangão, Capixaba, Parazão, Amazonense, Maranhense, Potiguar, Paraibano,
Alagoano, Sergipano, Piauiense, Mato-Grossense, Sul-Mato-Grossense,
Tocantinense, Rondoniense, Acreano, Amapaense e Roraimense), Copa do
Brasil, Copas Estaduais/regionais (Copa Paulista, Copa Rio, Copa Santa
Catarina, Copa Paraná, Copa FGF, Copa Espírito Santo, Copa Alagoas, Copa
Pernambuco, **Copa do Nordeste e Copa Verde** neste módulo), clubes
brasileiros em Libertadores, Sul-Americana e torneios mundiais
(Mundial de Clubes/Intercontinental entram em Últimas Notícias, sem item
de menu próprio), mercado da bola/janela de transferências e Seleção
Brasileira (compromissos, convocações e notícias).

Na coleta, cada notícia é pontuada por palavras-chave em título (peso 3),
URL/categorias do feed (peso 2) e resumo (peso 1), com acentos normalizados:

- **Competição explícita vence termo genérico** (ex.: "Campeonato
  Piauiense" > "piauiense" solto; "Série B do Brasileirão" não conta como
  Série A).
- **Verbo forte de transferência vence competição citada de passagem**
  (ex.: "anuncia zagueiro para o Campeonato Piauiense" vai para Mercado da
  Bola e também aparece em Estaduais). Empréstimo bancário e cargos
  administrativos (CEO etc.) não contam como mercado.
- **Seleção não cai em Mercado** por convocação; transferência de jogador
  da Seleção para clube brasileiro vai para Mercado da Bola.
- Cada notícia guarda `module` (principal) e `categories` (todos os
  módulos aplicáveis), então ela aparece no módulo principal e nos demais
  módulos pertinentes.
- **Filtro de escopo:** outros esportes (F1, NBA, tênis, vôlei, surfe,
  esqui etc.) e ligas/clubes estrangeiros sem envolvimento brasileiro
  (Premier League, La Liga, Champions League etc.) são descartados, assim
  como notícias sem nenhuma relevância brasileira detectável.

## Funcionalidades

- 📰 Últimas notícias com destaque principal e cards (fonte, horário
  relativo/absoluto em Brasília, link original)
- ☰ **Menu** (hambúrguer) com gaveta lateral e os 12 módulos, nesta ordem:
  Mercado da Bola · Campeonato Brasileiro · Campeonato Brasileiro B ·
  Campeonato Brasileiro C · Campeonato Brasileiro D · Estaduais ·
  Libertadores · Sul-Americana · Copas Estaduais · Copa do Brasil ·
  Últimas Notícias · Seleção Brasileira (com contador de notícias por módulo)
- 🛡️ Filtro por clube (clubes brasileiros reconhecidos, incluindo Série
  B/C e tradicionais estaduais) e busca por texto, combináveis com o módulo
- 🏆 Tabela do Brasileirão (top 5 na API gratuita, rotulado com honestidade),
  últimos resultados e próximos jogos
- 🌙 Modo claro/escuro (lembra sua escolha), responsivo, acessível
  (teclado, foco visível, ARIA) e SEO básico
- 🩺 Painel `admin.html`: última atualização, saúde por fonte, erros,
  últimas notícias e atalhos — ações exigem o **login real do seu GitHub**
  (não há senha fake no frontend)
- ♻️ Resiliência: retry com backoff, timeout, deduplicação por link e
  título, preservação das últimas notícias válidas se uma fonte cair,
  registro de falhas em `data/status.json`


## Clubes dinâmicos (cadastro que aprende)

O filtro "Todos os clubes" não é uma lista fixa. O coletor mantém
`data/clubs.json` (cadastro persistente, versionado junto com os dados):
começa com os clubes cadastrados e **aprende clube novo sozinho** quando uma
notícia do GE vem de `ge.globo.com/<uf>/futebol/times/<slug>/` com slug
desconhecido (ex.: ASA, Atlético-PI, Comercial-SP, Falcon, Humaitá,
Luminense). Em ESPN/CNN (`/futebol/<slug>/`) só entra slug já conhecido,
para não aprender clube estrangeiro nem seção genérica (mercado-da-bola,
campeonato-paulista etc. são ignorados). Clube aprendido nunca é apagado do
cadastro. O São José EC (São José dos Campos) está cadastrado com aliases
específicos ("São José EC", "Águia do Vale", slug de URL `sao-jose-sp`);
a cidade "São José dos Campos" citada numa notícia **não** marca o clube.

## Horários e fontes no site

O topo distingue **"Última coleta"** (quando o robô coletou no servidor,
a cada 5 minutos — menor intervalo do GitHub Actions, que pode atrasar) de
**"página verificou às HH:MM"** (a página aberta busca dados novos e
atualiza os horários relativos a cada 1 minuto). O rodapé público lista
somente os nomes das fontes, sem status; o estado de cada fonte
(ok/erro/contagem) fica no painel `admin.html`, para o dono.

## Limitações honestas

- **Sem placar ao vivo:** não existe fonte gratuita e confiável de livescore
  para o Brasileirão; resultados/tabela refletem a última coleta (5 min).
  Nunca apresentamos dado velho como "ao vivo".
- **Tabela parcial (top 5)** e poucos resultados recentes: limitação da
  chave gratuita da TheSportsDB, exibida com transparência no site.
- **Módulos podem ficar vazios no recesso:** em dezembro, Série C/D, Copa do
  Brasil e Sul-Americana têm pouca ou nenhuma notícia nos feeds; o módulo
  mostra mensagem honesta em vez de conteúdo inventado. Estaduais menores
  dependem do volume que os feeds publicam sobre eles.
- **Classificação é automática e pode errar** em títulos ambíguos (ex.:
  jogador brasileiro em clube estrangeiro só entra se houver envolvimento
  de clube brasileiro ou da Seleção).
- **Cron pode atrasar** alguns minutos (limitação do GitHub Actions).
- **GitHub Pages** não é indicado para uso comercial pesado (termos do
  GitHub). Se o portal crescer, o caminho gratuito natural é migrar o mesmo
  site estático para **Cloudflare Pages** (também grátis, com domínio
  próprio opcional) mantendo o coletor.
- Resumos dependem do feed: quando a fonte não manda resumo (ex.: ESPN
  manda `null`), o card mostra só título, fonte e link — sem inventar texto.

## Manutenção do dia a dia

- **Ver se está tudo bem:** abra `admin.html` no seu site ou a aba
  **Actions** do repositório (execuções verdes = saudável).
- **Atualizar agora:** Actions → "Atualizar Clique da Bola" → Run workflow.
- **Remover uma notícia:** copie o link dela para `links` em
  `data/blocklist.json` (pelo editor do GitHub) e rode o workflow manual.
- **Desligar uma fonte:** adicione o id dela (`espn`, `cnn`, `metropoles`,
  `ge`, `folha`, `agencia-brasil`) em `sources_disabled` na blocklist.
- **Adicionar fonte RSS:** inclua um item na lista `SOURCES` em
  `scripts/update.py` (nome, URL e filtro) — feeds gerais devem ser
  filtrados para futebol.
- **Rodar localmente (opcional):** `python3 scripts/update.py` e depois
  `python3 -m http.server` na pasta do projeto.

## Segurança

- Nenhuma chave secreta no código: a única "chave" é a pública e gratuita
  `123` da TheSportsDB, feita para uso público.
- Se um dia usar uma API com chave (ex.: football-data.org), guarde-a em
  **Settings → Secrets and variables → Actions** e leia via variável de
  ambiente no workflow — nunca commite a chave.
- Conteúdo externo (RSS/API) é tratado como dado não confiável: validação
  de campos, limite de tamanho, recusa de XML com entidades e escape de
  HTML na exibição.
- Administração = sua conta GitHub. Ative a **verificação em duas etapas**
  nela.

## Custo

**R$ 0** — hospedagem, HTTPS, subdomínio, automação e APIs são todos
gratuitos, sem período de teste que vire cobrança e sem cartão cadastrado.
