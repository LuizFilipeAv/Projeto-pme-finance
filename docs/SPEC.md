# Projeto 3 — `pme-finance-mcp`
### Servidor MCP de análise financeira para PMEs: a IA interpreta, as ferramentas calculam

> Especificação completa para construir o projeto com agentes.
> **Fluxo de trabalho:** sessões do **OpenCode** escrevem o código bruto de cada tarefa → agentes do **Claude Code** revisam, corrigem e validam → o Luiz aprova e faz o merge.
> Idioma: esta especificação está em português. **Código, nomes, commits, README e documentação do repositório ficam em inglês** (é portfólio para vagas internacionais).

---

## 1. Contexto

### 1.1 Por que este projeto existe
O Luiz é dev full stack e quer se posicionar como **AI Engineer / Forward Deployed Engineer**. As vagas de AI Engineer em geral pedem coisas que hoje não aparecem no perfil dele:

| O que vagas de AI Engineer pedem | Como este projeto prova |
|---|---|
| MCP e tool/function calling | É um servidor MCP completo (tools, resources e prompts) |
| Python-first, tipado, testado, com deploy | Python 3.12, `mypy --strict`, pytest, publicado no PyPI e no Docker |
| Evals (golden set, LLM-as-judge, groundedness) | Harness de avaliação com golden set gerado a partir do ground truth |
| CI/CD estendido para IA | GitHub Actions roda lint, tipos, testes e um subconjunto dos evals |
| Custo, latência e observabilidade | Cada eval registra tokens, custo, latência e chamadas de ferramenta |
| Traduzir técnica em resultado de negócio | As ferramentas respondem em R$ e o README mostra o ganho medido |
| Saber quando **não** usar LLM | Princípio central: toda conta é determinística, o LLM nunca calcula |
| Comparar modelos (custo × qualidade) | Os evals rodam o mesmo golden set em dois modelos e mostram o trade-off |
| Frameworks de agente (LangGraph, Agents SDK etc.) | Não usados de propósito: o loop de tool use é escrito com o SDK direto. Um ADR explica a decisão e quando um framework valeria a pena |

### 1.2 Regra de ouro
**Este projeto é 100% do Luiz.** Não copiar código, nomes, telas, regras ou dados do One CFO (Cria Digital) nem do CodeGuard (UniRitter). Os dados são sintéticos e as regras tributárias vêm da legislação pública. Se algum agente sugerir algo "igual ao CFO", descarte.

### 1.2.1 Custo zero (premissa obrigatória)
O projeto inteiro roda com **custo zero**. Nenhuma etapa obrigatória pode exigir chave de API paga.
- Servidor MCP, dados, analytics, testes e CI de checagens não usam LLM.
- O teste manual das tools é feito conectando o servidor no Claude Code ou no Claude Desktop (assinatura do Luiz), sem chave de API.
- Os evals usam a camada `evals/llm/` com provedores intercambiáveis e a mesma interface (chat + tool calling): `ollama` (**padrão**, modelo local pequeno), `gemini` (plano gratuito, **Gemini Flash-Lite**: modelo de comparação e juiz). Só provedores gratuitos: `ollama` e `gemini` (plano gratuito); nenhum teste, script ou job do CI depende de provedor pago).
- Chaves só por variável de ambiente (`GEMINI_API_KEY`). Sem chave nenhuma, tudo roda com o Ollama.
- Máquina de desenvolvimento: Ryzen 7, 8 GB de RAM, sem GPU, Windows. Só modelos locais de até ~4B parâmetros quantizados em 4 bits, nunca dois carregados ao mesmo tempo; Ollama nativo no Windows; timeouts generosos; cache obrigatório.
- Modelo local sugerido: `qwen3:4b-instruct` (tool calling estável nessa faixa; o `qwen3:4b` puro é só-thinking e estoura o tempo em CPU); alternativa mais leve: `llama3.2:3b`.

### 1.3 A ideia em uma frase
Um servidor MCP que dá a qualquer cliente compatível (Claude Desktop, Claude Code, Cursor etc.) ferramentas para analisar as finanças de uma pequena empresa: DRE, fluxo de caixa, margem por cliente, inadimplência, anomalias, Fator R do Simples Nacional e simulações. **As contas são feitas em código determinístico. O modelo só escolhe as ferramentas, compõe a resposta e explica.**

### 1.4 A tese que o projeto vai provar (e virar post)
> "LLMs erram contas. Coloquei o mesmo modelo para responder 40 perguntas financeiras de duas formas: com os dados brutos no contexto e com ferramentas MCP determinísticas. Sem ferramentas, ele acertou X%; com ferramentas, Y%, e 0 números inventados."

Esse número (X% → Y%) é o entregável mais importante do projeto. Tudo foi desenhado para conseguir medi-lo.

---

## 2. Escopo

### 2.1 Dentro do escopo (v1)
- Gerador de dados sintéticos de uma empresa fictícia, reprodutível por *seed*, com **anomalias plantadas** (ground truth).
- Camada analítica determinística em Python (DuckDB), com testes.
- Servidor MCP (transporte stdio; HTTP streamable opcional) com ~9 tools, 3 resources e 2 prompts.
- Harness de evals: golden set, checagem de proveniência dos números, LLM-as-judge, baseline sem ferramentas, relatório em Markdown.
- Empacotamento: `uv`, PyPI (`uvx pme-finance-mcp`), imagem Docker.
- CI no GitHub Actions.
- README de portfólio, 4 ADRs, vídeo curto de demo.

- Site estático de portfólio (`web/`, GitHub Pages): visão geral, painel financeiro da empresa fictícia, resultados dos evals e catálogo das tools. Lê JSON exportado pelos analytics; não chama LLM nem backend.

### 2.2 Fora do escopo (v1)
- Conectar em ERP ou banco real, autenticação multiusuário, interface web com backend próprio.
- Emissão de guias ou cálculo oficial de impostos. Avisar no README: **"educational, not tax advice"**.
- Reforma tributária (IBS/CBS). Citar como limitação conhecida.

---

## 3. A empresa fictícia

**Nome:** Ipê Studio Digital Ltda. (fictícia; inventar CNPJ com formato válido e marcar como fictício).
**Ramo:** agência de serviços digitais (sites, social media, consultoria), optante do Simples Nacional, sujeita ao **Fator R** (anexo III ou V).
**Período:** 24 meses (ex.: jan/2025 a dez/2026), parametrizável.
**Porte:** receita bruta anual entre R$ 900 mil e R$ 1,4 milhão (faixa 4 do Simples), 8 a 12 funcionários, 15 a 25 clientes ativos.

### 3.1 Entidades e tabelas
Usar DuckDB. Os dados são gerados em Parquet ou CSV em `data/` e carregados num arquivo `.duckdb`.

| Tabela | Campos principais |
|---|---|
| `clients` | `client_id`, `name`, `segment`, `since`, `status` |
| `contracts` | `contract_id`, `client_id`, `service_type`, `monthly_fee_cents`, `start`, `end`, `billing_day` |
| `invoices` | `invoice_id`, `client_id`, `contract_id`, `issue_date`, `due_date`, `amount_cents`, `paid_date` (nullable), `paid_amount_cents` |
| `expenses` | `expense_id`, `date`, `category`, `subcategory`, `amount_cents`, `vendor`, `allocated_client_id` (nullable), `is_recurring` |
| `payroll` | `month`, `employee_id`, `role`, `gross_salary_cents`, `employer_charges_cents`, `pro_labore_cents`, `allocated_hours_by_client` (JSON) |
| `bank_balance` | `date`, `balance_cents` (saldo inicial + movimentos, coerente com invoices pagas e expenses) |
| `tax_tables` | tabelas dos anexos III e V, versionadas (ver 3.3) |

**Regras de dinheiro:** valores sempre em **centavos inteiros** (`int`). Nunca `float`. Converter para `Decimal` só na hora de exibir. Isso vira um ADR.

### 3.2 Anomalias plantadas (o ground truth)
O gerador recebe um `seed` e uma lista de cenários. Cada cenário plantado é salvo em `data/ground_truth.json`, que é o que os testes e os evals usam para conferir as respostas.

| # | Cenário plantado | O que as ferramentas devem detectar |
|---|---|---|
| A1 | Um cliente com **margem negativa** (muitas horas alocadas para uma fee baixa) | `get_margin_by_client` mostra esse cliente com margem < 0 |
| A2 | **Pico de despesa** numa categoria em um mês (ex.: software +180%) | `detect_anomalies` aponta a categoria e o mês |
| A3 | **Fator R cruza 28%** num mês (troca de anexo V → III ou o contrário) | `compute_fator_r` mostra a troca e o impacto em R$ |
| A4 | **Concentração de inadimplência**: um cliente com 3 faturas vencidas | `get_receivables_aging` mostra o cliente na faixa > 60 dias |
| A5 | **Concentração de receita**: um cliente com > 30% da receita | `get_margin_by_client` / `detect_anomalies` sinalizam o risco |
| A6 | **Caixa abaixo de 1 mês de despesa fixa** em algum mês | `get_cash_flow` mostra o runway curto |
| A7 | Uma **despesa duplicada** (mesmo fornecedor, valor e data) | `detect_anomalies` aponta a possível duplicidade |

Requisitos do gerador:
- Determinístico: mesmo `seed` → mesmos dados, byte a byte.
- Sazonalidade leve (dezembro e janeiro mais fracos, reajuste anual de contratos).
- Coerência contábil: o saldo bancário fecha com recebimentos menos pagamentos.
- CLI: `pme-finance-mcp generate --seed 42 --months 24 --out data/`.

### 3.3 Regras do Simples Nacional (Fator R)
Fonte oficial: **Lei Complementar 123/2006, Anexos III e V**, com a redação da LC 155/2016. **O agente deve conferir os valores abaixo no texto oficial antes de usar** e registrar no código a fonte e a data da conferência. As tabelas ficam num arquivo versionado (`src/pme_finance_mcp/tax/tables_2026.json`), não espalhadas pelo código.

- **Fator R** = folha de salários dos últimos 12 meses (salários + pró-labore + encargos, conforme a lei) ÷ receita bruta dos últimos 12 meses (RBT12).
- Fator R **≥ 28%** → tributa no **Anexo III**. Fator R **< 28%** → **Anexo V**.
- **Alíquota efetiva** = (RBT12 × alíquota nominal − parcela a deduzir) ÷ RBT12.

Valores de referência (conferir na fonte):

| Faixa (RBT12) | Anexo III nominal | III dedução | Anexo V nominal | V dedução |
|---|---|---|---|---|
| até 180.000,00 | 6,00% | 0 | 15,50% | 0 |
| 180.000,01 a 360.000,00 | 11,20% | 9.360,00 | 18,00% | 4.500,00 |
| 360.000,01 a 720.000,00 | 13,50% | 17.640,00 | 19,50% | 9.900,00 |
| 720.000,01 a 1.800.000,00 | 16,00% | 35.640,00 | 20,50% | 17.100,00 |
| 1.800.000,01 a 3.600.000,00 | 21,00% | 125.640,00 | 23,00% | 62.100,00 |
| 3.600.000,01 a 4.800.000,00 | 33,00% | 648.000,00 | 30,50% | 540.000,00 |

Simplificações aceitas (documentar no README): sem repartição por tributo, sem sublimites estaduais, sem ISS fixo.

---

## 4. Arquitetura

```
┌──────────────────────┐     stdio / HTTP      ┌───────────────────────────────┐
│ MCP client           │ ───────────────────▶ │ pme-finance-mcp (FastMCP)      │
│ Claude Desktop/Code, │                       │  tools/  resources/  prompts/  │
│ Cursor, eval harness │ ◀─────────────────── │            │                   │
└──────────────────────┘   JSON estruturado    │            ▼                   │
                                               │  analytics/ (puro, testado)    │
                                               │            │                   │
                                               │            ▼                   │
                                               │  DuckDB  ◀── data/ (sintético) │
                                               └───────────────────────────────┘
```

**Camadas (regra de dependência: só para baixo):**
1. `data/`: gerador sintético e loader do DuckDB.
2. `analytics/`: funções puras que recebem uma conexão e parâmetros validados e devolvem modelos Pydantic. **Toda a matemática mora aqui.** Zero dependência de MCP ou de LLM.
3. `server/`: adaptadores MCP finos. Validam a entrada, chamam `analytics`, serializam a saída e registram log.
4. `evals/`: harness que conecta um LLM ao servidor como cliente MCP e mede o resultado.

### 4.1 Stack
- Python 3.12+, gerenciador **uv**
- **SDK oficial do MCP em Python** (`mcp`, com `FastMCP`). **Antes de começar, o agente confere a versão atual do SDK e a API de registro de tools, resources e prompts na documentação oficial.**
- DuckDB, Pydantic v2, Typer (CLI), structlog (logs JSON)
- Testes: pytest, hypothesis (testes de propriedade), pytest-cov
- Qualidade: ruff (lint e format), mypy `--strict`, pre-commit
- Evals: camada própria `evals/llm/` com provedores `ollama` (padrão, local), `gemini` (Flash-Lite, plano gratuito); só provedores gratuitos. Limites por minuto e por dia em `evals/providers.yaml`, rate limiter e `--resume`
- Observabilidade nos evals: JSONL próprio de traces; Langfuse só na versão self-hosted gratuita, opcional
- Frontend (`web/`): Vite + React + TypeScript, site estático no GitHub Pages, dados em JSON gerados por `pme-finance-mcp export-site`

### 4.2 Estrutura do repositório
```
pme-finance-mcp/
├── AGENTS.md                 # regras para OpenCode e Claude (ver seção 9)
├── README.md
├── pyproject.toml
├── Dockerfile
├── .github/workflows/ci.yml
├── docs/
│   ├── adr/0001-tools-compute-model-explains.md
│   ├── adr/0002-integer-cents.md
│   ├── adr/0003-duckdb.md
│   ├── adr/0004-no-agent-framework.md
│   └── tools.md              # catálogo gerado das tools
├── src/pme_finance_mcp/
│   ├── cli.py
│   ├── config.py
│   ├── money.py              # Cents, formatação BRL
│   ├── data/generator.py
│   ├── data/scenarios.py     # anomalias plantadas
│   ├── data/loader.py
│   ├── tax/tables_2026.json
│   ├── tax/simples.py
│   ├── analytics/
│   │   ├── dre.py
│   │   ├── cashflow.py
│   │   ├── clients.py
│   │   ├── receivables.py
│   │   ├── expenses.py
│   │   ├── anomalies.py
│   │   └── scenarios.py      # simulações what-if
│   ├── models.py             # schemas Pydantic de entrada e saída
│   └── server/
│       ├── app.py            # FastMCP
│       ├── tools.py
│       ├── resources.py
│       └── prompts.py
├── tests/
│   ├── unit/
│   ├── property/
│   └── integration/          # sobe o servidor e chama as tools via cliente MCP
├── web/                      # site estático de portfólio (Vite + React + TS)
└── evals/
    ├── llm/                  # provedores: ollama (padrão), gemini (só gratuitos)
    ├── providers.yaml        # modelos, timeouts e limites por minuto/dia
    ├── golden_set.yaml
    ├── build_golden_set.py   # gera as respostas esperadas a partir do ground truth
    ├── run.py
    ├── checks/
    │   ├── numeric.py        # confere os valores esperados
    │   ├── provenance.py     # todo número da resposta veio de uma tool?
    │   └── judge.py          # LLM-as-judge com rubrica
    ├── baseline_no_tools.py
    └── reports/              # relatórios versionados (Markdown + JSON)
```

---

## 5. Contrato das ferramentas MCP

**Regras para todas as tools:**
- Entrada e saída são **modelos Pydantic** com descrições claras. A descrição da tool é o "prompt" que o modelo lê: precisa dizer quando usar, quando **não** usar e o formato dos períodos.
- Períodos no formato `YYYY-MM`, intervalos `start`/`end` inclusivos.
- Valores monetários voltam em **centavos inteiros** e em texto formatado (`"R$ 12.345,67"`).
- Toda saída inclui `provenance`: `{tool, params, computed_at, data_version}`.
- Erros previsíveis (período fora dos dados, cliente inexistente) voltam como erro de tool com mensagem útil, nunca como exceção crua.
- Saída enxuta: nada de despejar tabelas enormes. Limite de linhas e paginação quando precisar (economia de contexto).

| Tool | Entrada | Saída (resumo) | Anomalia que cobre |
|---|---|---|---|
| `list_available_periods` | — | primeiro e último mês, lista de meses | — |
| `get_income_statement` (DRE) | `start`, `end`, `group_by` (`month` \| `total`) | receita bruta, impostos (Simples), receita líquida, custos, despesas por categoria, resultado, margem % | — |
| `get_cash_flow` | `start`, `end` | entradas, saídas, saldo final por mês, runway em meses | A6 |
| `get_margin_by_client` | `start`, `end`, `top_n` | por cliente: receita, custo alocado (horas × custo/hora + despesas alocadas), margem R$ e %, participação na receita | A1, A5 |
| `get_receivables_aging` | `as_of` | faixas 0–30, 31–60, 61–90, >90 por cliente, total vencido | A4 |
| `get_expense_breakdown` | `period`, `compare_to` (opcional) | despesas por categoria com variação % e em R$ | A2 |
| `detect_anomalies` | `start`, `end`, `sensitivity` | lista de anomalias com tipo, severidade, impacto em R$ e evidência (os números que a justificam) | A2, A5, A7 |
| `compute_fator_r` | `reference_month` | folha 12m, RBT12, Fator R, anexo, alíquota efetiva, imposto estimado no mês, **comparação com o outro anexo e a diferença em R$** | A3 |
| `simulate_scenario` | `base_period`, lista de mudanças (`price_change_pct`, `drop_client_id`, `add_payroll_cents`, `cut_expense_category_pct`) | resultado base × simulado, diferença no lucro, no caixa e no Fator R | — |

**Resources (contexto que o cliente pode ler):**
- `company://profile`: dados da empresa fictícia, regime, período disponível.
- `company://data-dictionary`: tabelas, campos e definições (o que é "custo alocado", como a margem é calculada).
- `company://glossary`: DRE, Fator R, RBT12, runway, aging, em linguagem simples.

**Prompts (fluxos prontos):**
- `monthly_close_review(month)`: roteiro de fechamento do mês (DRE → caixa → anomalias → Fator R) com resumo executivo.
- `client_health_check(client_id)`: margem, inadimplência e dependência de um cliente, com recomendação.

**Detalhes de cálculo que precisam estar documentados em `docs/tools.md`:**
- Custo/hora = (salário bruto + encargos) ÷ horas mensais contratuais. Custo alocado = Σ horas no cliente × custo/hora + despesas com `allocated_client_id`.
- Imposto do mês = receita do mês × alíquota efetiva do anexo vigente naquele mês.
- Anomalia de despesa: variação contra a média móvel de 6 meses acima de `k` desvios-padrão (o `k` depende da sensibilidade) **e** acima de um valor mínimo em R$, para evitar ruído.
- Duplicidade: mesmo fornecedor, mesmo valor e datas com até 3 dias de diferença.

---

## 6. Evals (o coração do portfólio)

### 6.1 Golden set
`evals/golden_set.yaml`, com **40 perguntas** no mínimo, em português (o usuário final é uma PME brasileira). Cada item:

```yaml
- id: q017
  category: fator_r            # dre | cashflow | clients | receivables | expenses | anomalies | fator_r | scenario | multi_step | refusal
  question: "Em qual mês de 2026 a empresa mudou de anexo no Simples, e quanto isso mudou o imposto do mês?"
  expected:
    values:                    # gerados por build_golden_set.py a partir do ground truth, nunca à mão
      month: "2026-07"
      tax_delta_cents: -184230
    tolerance_pct: 0.5
  expected_tools: [compute_fator_r]
  rubric: "Cita o mês correto, a direção da troca (V→III) e a economia em R$; explica o Fator R em uma frase."
```

Distribuição sugerida: 6 DRE, 5 caixa, 6 clientes, 4 recebíveis, 4 despesas, 5 anomalias, 4 Fator R, 3 simulações, 3 multi-etapa (exigem 2 ou mais tools) e **2 de recusa** (ex.: "qual vai ser a Selic em 2027?" → a resposta certa é dizer que não tem essa informação, sem inventar).

**As respostas esperadas são geradas por código** (`build_golden_set.py` chama as funções de `analytics/` e o `ground_truth.json`). Ninguém digita número esperado à mão.

### 6.2 Checagens
1. **Correção numérica** (`numeric.py`): extrai os valores da resposta (o harness pede, no fim, um bloco JSON com os valores-chave) e compara com o esperado, dentro da tolerância.
2. **Proveniência** (`provenance.py`): **todo valor monetário ou percentual citado na resposta final precisa existir nas saídas das tools daquela conversa** (com tolerância de arredondamento e de formatação). Número que não veio de nenhuma tool conta como **número inventado**. É a métrica de groundedness do projeto.
3. **Seleção de ferramentas:** as `expected_tools` foram chamadas? Quantas chamadas sobraram?
4. **LLM-as-judge** (`judge.py`): um modelo avalia a explicação de 1 a 5 com a `rubric`. O juiz recebe a pergunta, a resposta e as saídas das tools, **não** o raciocínio do modelo avaliado. Calibrar o juiz: o Luiz avalia 10 respostas à mão e o relatório mostra a concordância entre ele e o juiz.

### 6.3 Baseline sem ferramentas
`baseline_no_tools.py`: mesmas perguntas, mesmo modelo, mas **sem tools** e com os dados no contexto. Mede a correção numérica e conta os números inventados. É isso que gera o "X% → Y%" do post.
- **Modelo local:** contexto limitado (~8k tokens), só com as tabelas da pergunta já agregadas por mês.
- **Gemini:** janela grande, recebe as tabelas completas em CSV.

### 6.4 Métricas do relatório
Para cada execução, gerar `evals/reports/<data>-<modelo>.md` e `.json` com:
- acurácia numérica (geral e por categoria)
- taxa de números inventados
- acerto na seleção de ferramentas e média de chamadas por pergunta
- nota média do juiz e concordância com a avaliação humana
- tokens de entrada e de saída, latência p50 e p95
- custo real (zero) e **custo estimado se fosse pago**, calculado com a tabela de preços de um modelo pago equivalente e marcado como estimativa
- comparação principal: baseline × com tools, e modelo local gratuito × Gemini gratuito

### 6.5 Execução
- `uv run python -m evals.run --provider ollama|gemini --model <id> --subset smoke|full --repeat 3 [--resume]`
- `smoke` = 8 perguntas (categorias dre, cashflow, clients, receivables, expenses, anomalies, fator_r e refusal). É o que roda no CI.
- `--repeat 3`: LLM não é determinístico. Reportar a média e a variação.
- Respostas cacheadas por hash (pergunta + provedor + modelo + versão das tools), obrigatório: nunca refazer chamadas.
- `--resume`: ao bater o limite diário do plano gratuito, a execução para limpa e continua no dia seguinte do ponto onde parou.
- Chave de API só por variável de ambiente. Nunca no repositório.

---

## 7. Qualidade, CI e entrega

### 7.1 Testes
- **Unit:** cada função de `analytics/` com dados pequenos montados à mão (fixtures com 2 ou 3 clientes e valores redondos que dá para conferir de cabeça).
- **Propriedade (hypothesis):** receita líquida = bruta − impostos; a soma das margens por cliente fecha com o resultado operacional (menos o não alocado); o saldo de caixa final = inicial + entradas − saídas; o Fator R fica sempre entre 0 e 1.
- **Cenários:** com `seed=42`, cada anomalia de A1 a A7 é detectada pela tool certa.
- **Integração:** sobe o servidor via stdio com um cliente MCP de teste e chama cada tool.
- Cobertura mínima de **90% em `analytics/` e `tax/`**.

### 7.2 CI (`.github/workflows/ci.yml`)
- Em todo PR: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` e build do pacote.
- Job `evals-smoke`: instala o Ollama no runner (repositório público: 4 vCPU, 16 GB de RAM, 14 GB de disco, gratuito), baixa o modelo com cache do Actions e roda as 8 perguntas do smoke. Roda com o label `run-evals` e no merge na `main`. Falha se a acurácia ficar abaixo do limite de `evals/thresholds.yaml` ou se aparecer número inventado.
- Job `evals-full` (manual, `workflow_dispatch`): golden set inteiro com o modelo local; relatório salvo como artefato.
- Job `pages`: build do `web/` e publicação no GitHub Pages.
- Release por tag `v*`: publica no PyPI (trusted publishing) e a imagem no GHCR.

### 7.3 Como o usuário instala (vai no README)
```bash
# Claude Code
claude mcp add pme-finance -- uvx pme-finance-mcp serve --demo
# Claude Desktop: claude_desktop_config.json → "command": "uvx", "args": ["pme-finance-mcp", "serve", "--demo"]
# Docker
docker run -i ghcr.io/luizfilipeav/pme-finance-mcp serve --demo
```
`--demo` gera os dados sintéticos (seed fixo) na primeira execução.

### 7.4 Observabilidade
- Log estruturado (JSON) de cada chamada de tool: nome, parâmetros, duração em ms, tamanho da saída, erro.
- Nos evals: um trace por pergunta (mensagens, tool calls, tokens, latência, custo estimado), salvo em JSONL próprio. Langfuse só self-hosted e opcional.

---

## 8. Plano de execução (fases e tarefas)

Cada tarefa é um **card**: o OpenCode implementa numa branch própria, o Claude revisa e corrige, o CI fica verde e o Luiz faz o merge. Uma tarefa = um PR pequeno.

### Fase 0 — Fundação (dia 1)
- **T0.1** Repositório com `uv`, `pyproject.toml`, ruff, mypy strict, pytest, pre-commit, CI básico, licença MIT e `AGENTS.md` (seção 9).
- **T0.2** `money.py` (tipo `Cents`, formatação BRL, arredondamento bancário) com testes. ADR 0002.

### Fase 1 — Dados (dias 2–4)
- **T1.1** Schemas das tabelas e o loader do DuckDB.
- **T1.2** Gerador base: clientes, contratos, faturas, despesas, folha e saldo, com sazonalidade e coerência contábil.
- **T1.3** Cenários A1–A7 plantados e `ground_truth.json`.
- **T1.4** CLI `generate` e teste de determinismo (mesmo seed → mesmo hash dos arquivos).

### Fase 2 — Analytics (dias 5–9)
- **T2.1** DRE e fluxo de caixa.
- **T2.2** Margem por cliente e aging de recebíveis.
- **T2.3** Breakdown de despesas e detecção de anomalias.
- **T2.4** `tax/simples.py`: tabelas conferidas na lei, Fator R, alíquota efetiva e comparação entre anexos.
- **T2.5** Simulações what-if.
- **T2.6** Testes de propriedade e de cenários (A1–A7 detectados).

### Fase 3 — Servidor MCP (dias 10–12)
- **T3.1** App FastMCP e as 9 tools com schemas, descrições e `provenance`.
- **T3.2** Resources e prompts.
- **T3.3** Testes de integração via cliente MCP e geração de `docs/tools.md`.
- **T3.4** Teste manual no Claude Desktop ou no Claude Code com as perguntas do golden set. Anotar as falhas das descrições das tools e corrigir.

### Fase 4 — Evals (dias 13–17, custo zero)
- **T4.1** `build_golden_set.py` e as 42 perguntas (feito).
- **T4.2a** `evals/llm/`: interface comum (chat + tool calling) e provedores `ollama` e `gemini` (só gratuitos); `providers.yaml`, rate limiter por minuto e por dia, timeouts.
- **T4.2b** `run.py` independente de provedor: cliente MCP + loop de tool use, cache por hash, `--resume`, tokens e latência.
- **T4.3** Checagens numérica, de proveniência e de seleção de ferramentas (feito).
- **T4.4** Juiz com rubrica (Gemini Flash-Lite; sem chave, juiz pulado com aviso) e calibração contra 10 avaliações humanas.
- **T4.5** Baseline sem ferramentas (contexto agregado de ~8k tokens no modelo local, completo no Gemini).
- **T4.6** Relatório Markdown e JSON com custo estimado, comparação local × Gemini e `thresholds.yaml`.
- **T4.7** CI: jobs `evals-smoke` (Ollama no runner) e `evals-full` (manual).

### Fase 4b — Frontend de portfólio (`web/`)
Simples e bem feito. Cada tela é um card de um agente OpenCode, em commits pequenos. Design: skill `impeccable`, com `PRODUCT.md` e `DESIGN.md` na raiz.
- **T6.0** `pme-finance-mcp export-site`: exporta JSON dos analytics (e do último relatório de evals, se houver) para `web/public/data/`.
- **T6.1** Esqueleto: Vite + React + TS, tokens de design, layout, navegação, roteamento (hash) e build no GitHub Pages.
- **T6.2** Tela Visão geral: a tese, como funciona, instalação.
- **T6.3** Tela Painel: DRE, caixa e runway, margem por cliente, aging e Fator R da empresa fictícia.
- **T6.4** Tela Evals: baseline × tools, local × Gemini, por categoria, números inventados e explorador de traces. Sem relatório ainda: estado vazio honesto, nunca números fictícios.
- **T6.5** Tela Tools: catálogo das 9 tools, resources e prompts, com exemplo de saída e `provenance`.

### Fase 5 — Entrega (dias 18–20)
- **T5.1** Dockerfile, publicação no PyPI e no GHCR.
- **T5.2** README de portfólio (seção 10), ADRs 0001, 0003 e 0004, diagrama. O ADR 0004 explica por que o loop de tool use usa o SDK direto em vez de LangGraph ou outro framework (menos abstração, controle total do que entra no contexto, traces mais legíveis) e em que cenário um framework valeria a pena (vários agentes, estado longo, retomada).
- **T5.3** Vídeo de 60–90 s: pergunta no Claude Desktop → tools sendo chamadas → resposta com números → relatório de evals.
- **T5.4** Post no LinkedIn e linha no currículo (seção 11).

---

## 9. Orquestração dos agentes

### 9.1 Papéis
| Papel | Quem | Faz | Não faz |
|---|---|---|---|
| Implementador | Sessão do **OpenCode** | Escreve o código e os testes de **um card** | Mudar arquitetura, mexer fora do escopo do card |
| Revisor e corretor | Agente do **Claude Code** | Revisa contra o checklist, corrige, roda as checagens e reporta | Reescrever do zero sem motivo, adicionar escopo |
| Dono | **Luiz** | Escolhe o próximo card, decide os trade-offs, aprova o merge, faz o teste manual | — |

### 9.2 Ciclo de cada card
1. `git switch -c t2.4-fator-r`
2. **OpenCode** recebe o prompt de implementação (9.3).
3. Rodar `uv run ruff check . && uv run mypy && uv run pytest`.
4. **Claude Code** recebe o prompt de revisão (9.4) e corrige o que achar.
5. Rodar as checagens de novo e abrir o PR. O CI precisa ficar verde.
6. O Luiz lê o diff (principalmente os testes) e faz o merge.

Dica: rodar mais de um card em paralelo só quando eles não tocam nos mesmos arquivos (ex.: T2.2 e T2.4). Use `git worktree` para cada sessão.

### 9.3 Prompt modelo para o OpenCode
```
Você está implementando o card {ID} do projeto pme-finance-mcp.
Leia AGENTS.md e a seção {N} de docs/SPEC.md antes de começar.

Objetivo do card: {descrição}
Arquivos que você pode criar ou alterar: {lista}
Critérios de aceite:
- {critério 1}
- {critério 2}
- testes cobrindo os casos normais e os de borda; uv run pytest passando
- mypy --strict e ruff sem erros

Não altere arquivos fora da lista. Não adicione dependências sem justificar no fim.
No fim, liste: o que foi feito, decisões tomadas e dúvidas em aberto.
```

### 9.4 Prompt modelo para o Claude Code (revisão)
```
Revise a branch atual contra a main. O card é {ID}: {descrição}.
Leia AGENTS.md e a seção {N} de docs/SPEC.md.

Checklist:
1. Os critérios de aceite do card foram cumpridos?
2. Contas de dinheiro: só centavos inteiros? Algum float escapou? Arredondamento correto?
3. A lógica está em analytics/ (pura) e não na camada MCP?
4. Os testes conferem valores calculados à mão, ou só que "não deu erro"? Faltam casos de borda
   (período vazio, cliente sem fatura, divisão por zero, mês fora do intervalo)?
5. Schemas e descrições das tools: um LLM entenderia quando usar cada uma?
6. Tipagem completa, nomes claros, nada de código morto ou comentário óbvio.
7. Segredos, chaves ou dados reais no código?

Corrija diretamente o que for problema. Rode ruff, mypy e pytest até passar.
No fim, entregue: lista do que corrigiu, o que NÃO corrigiu e por quê, e riscos que ficaram.
```

### 9.5 `AGENTS.md` (colar na raiz do repositório na T0.1)
```markdown
# AGENTS.md — pme-finance-mcp

## Principles
- Tools compute, the model explains. No business math outside src/pme_finance_mcp/analytics and tax/.
- Money is integer cents (type Cents). Never float for money.
- analytics/ functions are pure: (connection, validated params) -> Pydantic model. No MCP/LLM imports there.
- Every tool output includes `provenance`.
- Synthetic data only. Never add real company data. Do not copy code from other projects.

## Commands
- Install: uv sync
- Lint/format: uv run ruff check . && uv run ruff format .
- Types: uv run mypy
- Tests: uv run pytest
- Generate demo data: uv run pme-finance-mcp generate --seed 42
- Evals (costs money): uv run evals/run.py --subset smoke

## Conventions
- Python 3.12, mypy --strict, Pydantic v2.
- English for code, docs and commits (Conventional Commits).
- One card = one branch = one small PR.
- Tests check hand-computed values, not just "no exception".
```

Coloque também esta especificação no repositório como `docs/SPEC.md`, para os agentes lerem.

---

## 10. README de portfólio (estrutura)
1. **Uma frase + GIF** do Claude respondendo com as tools.
2. **O resultado dos evals logo no topo:** tabela "baseline sem tools × com tools" (acurácia, números inventados, custo por pergunta).
3. **Por que existe:** LLMs erram contas; aqui as contas são determinísticas.
4. Instalação em 1 linha (Claude Code, Claude Desktop, Docker).
5. Catálogo das tools (link para `docs/tools.md`).
6. Arquitetura (diagrama) e links para os ADRs.
7. Como rodar os evals e ler o relatório.
8. Limitações: dados sintéticos, Simples simplificado, não é consultoria tributária.

---

## 11. Como isso vai para o perfil

**Linha no currículo (preencher com os números reais):**
> **pme-finance-mcp** — Open-source MCP server for SME financial analysis (Python, DuckDB). 9 deterministic tools (P&L, cash flow, client margin, Brazil's Simples Nacional "Fator R"); LLM orchestrates, code computes. 40-question golden set with provenance checks and LLM-as-judge: accuracy **X% → Y%** vs. raw-data baseline, **0 hallucinated figures**, run at zero cost on a local 4B model (est. $0.00Z/query on a paid API). Evals gated in CI; published on PyPI and Docker.

**Competências para adicionar no LinkedIn:** Model Context Protocol (MCP), Python, DuckDB, LLM Evaluation, Function Calling, GitHub Actions, Docker.

**Gancho do post:** "Dei os mesmos dados financeiros para o mesmo modelo de IA de dois jeitos. Num, ele errou X% das contas. No outro, 0 números inventados. A diferença foi uma só: ele parou de calcular."

---

## 12. Definição de pronto (checklist final)
- [ ] `uvx pme-finance-mcp serve --demo` funciona numa máquina limpa
- [ ] As 9 tools, os 3 resources e os 2 prompts funcionam no Claude Desktop e no Claude Code
- [ ] A1–A7 são detectadas pelos testes de cenário
- [ ] Cobertura ≥ 90% em `analytics/` e `tax/`
- [ ] Tabelas do Simples conferidas na lei, com a fonte registrada
- [ ] Relatório de evals completo com baseline, 2 modelos, custo e latência
- [ ] CI verde, com o job `evals-smoke` funcionando
- [ ] Publicado no PyPI e no GHCR
- [ ] README com os resultados no topo, 4 ADRs e o vídeo
- [ ] Post publicado e projeto cadastrado no LinkedIn
