# ⚽ Clique da Bola — Portal de Futebol Autônomo 24/7 (custo zero)

Portal profissional de futebol brasileiro e internacional, **totalmente
autônomo**: coleta notícias de feeds RSS públicos, tabela/resultados do
Brasileirão de API gratuita, e se atualiza sozinho a cada 5 minutos — sem
depender do seu computador ligado, sem servidor pago e sem mensalidade.

**URL após publicar:** `https://jvffb2802.github.io/clique-da-bola/`
(troque `jvffb2802` pelo seu usuário do GitHub)

---

## Como funciona (arquitetura)

```
GitHub Actions (cron a cada 5 min, grátis em repo público)
        │  roda scripts/update.py (Python, só biblioteca padrão)
        ▼
  Coleta RSS: ESPN Brasil · CNN Brasil · Metrópoles
              (+ GE, Folha e Agência Brasil como tentativa opcional)
  Coleta TheSportsDB: tabela, últimos resultados, próximos jogos
        │  deduplica, classifica (categoria/clube), valida, registra status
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
| `assets/config.js` | **Edite aqui** o nome do seu repositório (`jvffb2802/clique-da-bola`) |
| `scripts/update.py` | Coletor automático (RSS + TheSportsDB, só stdlib) |
| `data/news.json` | Notícias publicadas (gerado automaticamente) |
| `data/matches.json` | Tabela/resultados/próximos jogos (gerado) |
| `data/status.json` | Saúde de cada fonte (gerado) |
| `data/blocklist.json` | **Edite aqui** para bloquear links/títulos ou desligar fontes |
| `.github/workflows/update.yml` | Automação: cron de 5 em 5 min + execução manual |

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
     `jvffb2802/clique-da-bola` pelo seu, ex.: `joaoexemplo/clique-da-bola`
   - (Opcional, para SEO) faça a mesma troca em `robots.txt` e `sitemap.xml`
   - **Commit changes**

4. **Ative o site (GitHub Pages)**
   - No repositório: **Settings → Pages**
   - Em "Build and deployment": Source = **Deploy from a branch**,
     Branch = **main**, pasta = **/ (root)** → **Save**
   - Em 1–2 minutos o site estará em
     `https://SEU-jvffb2802.github.io/clique-da-bola/`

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

## Funcionalidades

- 📰 Últimas notícias com destaque principal e cards (fonte, horário
  relativo/absoluto em Brasília, link original)
- 🏷️ Filtros por categoria: Últimas, Brasileirão, Mercado da Bola,
  Internacional, Seleção e Copas
- 🛡️ Filtro por clube (20 principais clubes brasileiros) e busca por texto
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

## Limitações honestas

- **Sem placar ao vivo:** não existe fonte gratuita e confiável de livescore
  para o Brasileirão; resultados/tabela refletem a última coleta (5 min).
  Nunca apresentamos dado velho como "ao vivo".
- **Tabela parcial (top 5)** e poucos resultados recentes: limitação da
  chave gratuita da TheSportsDB, exibida com transparência no site.
- **GE / UOL / Lance não confirmados:** sem RSS público confirmado acessível;
  GE/Folha/Agência Brasil estão como tentativa opcional com falha graciosa.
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
