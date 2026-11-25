# Relatório Técnico — Plataforma RIATOTAI (Smart RIAT Audit)

## 1. Sumário Executivo

A plataforma **RIATOTAI** (*RIAT Optimization Through Artificial Intelligence*) é uma aplicação web desenvolvida em Python/Streamlit concebida para apoiar empresas e centros de investigação na autoavaliação da **Inovação Responsável** (*Responsible Research and Innovation — RRI*) antes da submissão de candidaturas a programas de financiamento competitivo (como *Horizonte Europa*, *PRR* e *Portugal 2030*).

O sistema combina:
- **Gestão persistente de perfis de clientes** numa base de dados relacional SQLite ([riatotai.db](riatotai.db)), evitando a repetição da caracterização da empresa em visitas posteriores.
- **Arquitetura Híbrida de IA (Gemini API + Fallback Local)** ([generate_ai_questionnaire](backend.py) e [generate_ai_report_analysis](backend.py)): utiliza IA generativa (`gemini-3-flash-preview`, com fallback automático entre modelos) para selecionar dimensões críticas e **reescrever perguntas e orientações de evidência à medida do CAE, dimensão, perfil financeiro e descrição do projeto**, recorrendo automaticamente ao motor determinístico local caso não exista chave ou falhe a ligação à internet.
- **Diagnóstico visual, deteção de incoerências, histórico auditável e exportação vetorial em PDF** sem dependências externas de geração documental.

---

## 2. Arquitetura do Sistema

A aplicação segue uma arquitetura modular de duas camadas que separa claramente a interface de utilizador da lógica de negócio, persistência SQL e geração de relatórios:

```mermaid
flowchart LR
    U["Utilizador (Browser)"] --> UI["app.py (Interface Streamlit)"]
    UI --> AUTH["Gestao de Sessao e Navegacao Condicional"]
    UI --> THEME["Temas Claro/Escuro e Idioma PT/EN"]
    UI --> AI["backend.py: IA Hibrida (Gemini API + Regras)"]
    AI --> GEM["Google Gemini Developer API (JSON Estruturado)"]
    UI --> DB["backend.py: Camada CRUD SQLite"]
    UI --> PDF["backend.py: Gerador PDF Vetorial"]
    DB --> SQL[("riatotai.db (SQLite)")]
    UI --> PLOT["Plotly (Grafico Radar RIAT)"]
```

### Estrutura de Ficheiros

| Ficheiro / Diretório | Responsabilidade Principal |
| :--- | :--- |
| [app.py](app.py) | Camada de apresentação Streamlit: 5 páginas, gestão de `st.session_state`, CSS dinâmico (tema claro/escuro), traduções PT/EN, gráfico radar Plotly e visualização de relatórios. |
| [backend.py](backend.py) | Catálogos bilingues do domínio (16 dimensões RIAT, setores, programas, fases), persistência relacional SQLite (`companies` e `assessments`), motor de otimização IA e gerador nativo de PDF (`%PDF-1.4`). |
| [riatotai.db](riatotai.db) | Base de dados SQLite local criada automaticamente no arranque, com migração não destrutiva de colunas e dados iniciais de demonstração. |
| [.env.example](.env.example) | Modelo de configuração local da `GEMINI_API_KEY` e `GEMINI_MODEL` (o ficheiro real `.env` é excluído do Git via [.gitignore](.gitignore)). |
| `assets/` | Logótipos vetoriais em PNG de alta resolução (`logo-blue.png`, `logo-light.png`) carregados em `base64` data URI para nitidez independente da densidade de ecrã. |

---

## 3. Fluxo Funcional e Gestão de Sessão

O acesso às funcionalidades da aplicação é controlado pelo estado de autenticação da empresa (`st.session_state.active_company_id`), garantindo separação entre área pública e área reservada:

```mermaid
flowchart TD
    START["Visita Inicial"] --> PUB["Menu Publico: Inicio | Area de Cliente | Sobre"]
    PUB --> CLIENT["Area de Cliente"]
    CLIENT --> FIRST{"1.a Visita?"}
    FIRST -- "Sim (Novo Cliente)" --> REG["Registo de Perfil Completo + Projeto -> Grava em SQL"]
    FIRST -- "Nao (Cliente Existente)" --> LOGIN["Acesso Rapido por NIF ou Selecao -> Carrega Perfil SQL"]
    LOGIN --> QUICK["Confirmacao apenas do Projeto e TRL/MRL/SRL"]
    REG --> AI_OPT["Motor IA otimiza 16 dimensoes RIAT"]
    QUICK --> AI_OPT
    AI_OPT --> PRIV["Menu Completo: + Questionario RIAT + Relatorios"]
    PRIV --> QUEST["Preenchimento do Questionario RIAT (Escala 1-7)"]
    QUEST --> SAVE["Gravacao em SQL com Codigo Unico XXXX-XXXX"]
    SAVE --> REP["Relatorio: Anel SVG, Analise IA, Radar, PDF/CSV e Historico"]
    REP --> LOGOUT["Terminar Sessao -> Limpa Estado e Regressa ao Menu Publico"]
```

### Páginas Implementadas em [app.py](app.py)

1. **Início (`_render_home_page`)**: *Welcome page* institucional que apresenta o âmbito do projeto RIATOTAI, benefícios, os 4 passos até ao relatório PDF, as 3 fases de utilização e a grelha das 16 dimensões RIAT.
2. **Área de Cliente (`_render_client_page`)**:
   - **1.ª visita**: recolhe os dados estruturais da empresa, indicadores financeiros/equipa e parâmetros iniciais do projeto, gravando o perfil na tabela `companies`.
   - **Visitas posteriores**: após entrada por NIF (ou seleção), omite a caracterização estrutural já persistida e pede apenas a confirmação dos parâmetros da nova candidatura (projeto, programa, investimento, objetivo, âmbito, fase e TRL/MRL/SRL). Permite também atualizar o perfil guardado ou aceder ao histórico.
3. **Questionário RIAT (`_render_questionnaire_page`)**: acessível apenas após login. Apresenta o resumo do perfil ativo, um painel expansível com as **justificações exatas da otimização IA** e apenas as dimensões selecionadas, cada uma avaliada numa escala de 1 a 7 com orientação contextual.
4. **Relatórios (`_render_reports_page`)**: acessível apenas após login. Apresenta o relatório completo (anel circular SVG, ficha de identificação, caixa de síntese automática *Análise RIATOTAI*, gráfico radar Plotly com benchmark `5.5`, barras por dimensão, recomendações priorizadas e pontos fortes), exportação em **PDF** e **CSV**, botão **Voltar** para a Área de Cliente e consulta/eliminação do **Histórico SQL** com pesquisa por código único (`XXXX-XXXX`).
5. **Sobre (`_render_about_page`)**: documenta o objetivo do referencial, a metodologia de otimização e pontuação, os níveis de prontidão, a escala 1–7 e a arquitetura SQL/PDF.

---

## 4. Modelo de Dados Relacional (SQLite)

A persistência é gerida em [backend.py](backend.py#L488-L814) com `PRAGMA foreign_keys = ON` e fecho determinístico de ligações via `@contextmanager` (`_get_conn`).

```mermaid
erDiagram
    COMPANIES ||--o{ ASSESSMENTS : "realiza"
    COMPANIES {
        INTEGER id PK
        TEXT nif UK
        TEXT name
        INTEGER sector_idx
        TEXT cae
        INTEGER size_idx
        INTEGER employees
        INTEGER higher_ed_idx
        INTEGER turnover_idx
        INTEGER export_idx
        INTEGER autonomy_idx
        INTEGER region_idx
        INTEGER founded
        TEXT website
        INTEGER prev_funding_idx
        TEXT contact_name
        INTEGER contact_role_idx
        TEXT contact_email
        TEXT activity_desc
        INTEGER default_program_idx
        INTEGER default_investment_idx
        INTEGER default_objective_idx
        INTEGER default_scope_idx
        TEXT created_at
        TEXT updated_at
    }
    ASSESSMENTS {
        INTEGER id PK
        TEXT code UK
        INTEGER company_id FK
        TEXT project_name
        TEXT project_desc
        INTEGER program_idx
        INTEGER investment_idx
        INTEGER objective_idx
        INTEGER scope_idx
        INTEGER phase
        INTEGER trl
        INTEGER mrl
        INTEGER srl
        TEXT selected_dimensions_json
        TEXT ai_reasons_json
        TEXT custom_questions_json
        TEXT answers_json
        TEXT justifications_json
        TEXT ai_report_json
        TEXT ai_mode
        INTEGER total_score
        INTEGER max_possible
        REAL avg_score
        REAL percentage
        TEXT level_key
        TEXT created_at
    }
```

- **Chave de negócio (`nif`)**: permite a operação idempotente `upsert_company`, atualizando perfis existentes sem duplicar registos.
- **Rastreabilidade completa**: cada avaliação guarda em formato JSON as dimensões selecionadas pela IA (`selected_dimensions_json`), as justificações aplicadas (`ai_reasons_json`), as **perguntas personalizadas geradas pelo Gemini** (`custom_questions_json`), as respostas e evidências do utilizador (`answers_json`, `justifications_json`), o relatório narrativo IA (`ai_report_json`) e o motor utilizado (`ai_mode`: `gemini` ou `rules`).

---

## 5. Como a IA Otimiza os Questionários RIAT

> [!NOTE]
> **Arquitetura Híbrida (IA Generativa + Fallback Determinístico):** A plataforma integra a **Gemini Developer API** (`gemini-3-flash-preview`, com fallback automático para `gemini-flash-lite-latest` e `gemini-flash-latest` via cabeçalho `x-goog-api-key`) com resposta forçada em JSON estruturado (`responseMimeType: "application/json"`). Caso não exista `GEMINI_API_KEY` configurada em `.env` ou falhe a ligação à rede, o sistema ativa automaticamente o **Motor Local Baseado em Regras** (`optimize_dimensions_for_profile`), garantindo 100% de disponibilidade.

### 5.0. Personalização Generativa com Gemini API (`generate_ai_questionnaire` e `generate_ai_report_analysis`)

Quando o modo **Gemini API** está ativo, cada auditoria realiza apenas **2 chamadas à API** (zero consumo adicional durante a navegação, consulta de histórico ou exportação PDF):

1. **Geração do Questionário Afinado (`generate_ai_questionnaire`)**:
   - Envia o perfil completo da empresa (`CAE`, setor, dimensão, n.º de trabalhadores, formação superior, faturação, exportações, autonomia financeira, região, histórico de apoios e descrição da atividade) e do projeto (descrição, programa, investimento, objetivo, âmbito, fase e `TRL/MRL/SRL`).
   - O Gemini seleciona entre 6 e 11 dimensões críticas das 16 dimensões RIAT, justifica a seleção e **redige perguntas concretas e orientações de evidência adaptadas ao negócio daquela empresa** (ex.: para *CAE 22292 — plásticos*, pergunta sobre libertação de microplásticos biodegradáveis e economia circular; para *CAE 62010 — software*, pergunta sobre *AI Act* e RGPD).
2. **Análise Crítica e Plano de Ação (`generate_ai_report_analysis`)**:
   - Analisa o perfil em conjunto com as pontuações (1–7) e eventuais justificações/evidências preenchidas pelo utilizador.
   - Produz uma **síntese executiva personalizada**, **alertas de coerência** (detetando contradições como `TRL` elevado com baixa maturidade tecnológica/legal) e um **plano de ação concreto** por dimensão, incluído tanto na interface como no relatório PDF exportado.

### 5.1. Base de Conhecimento: As 16 Dimensões RIAT

Cada dimensão em [RIAT_DIMENSIONS](backend.py#L16-L246) possui um conjunto de fases nucleares (`core_in_phases`) que define o ponto de partida da filtragem:

| Código | Dimensão (PT / EN) | Fases Nucleares (`core_in_phases`) | Foco Principal |
| :--- | :--- | :---: | :--- |
| `D01` | Antecipação / *Anticipation* | 1, 2, 3 | Prospetiva de impactos sociais, éticos e ambientais |
| `D02` | Reflexão / *Reflection* | 1, 2, 3 | Revisão crítica de hipóteses e limites do conhecimento |
| `D03` | Inclusão / *Inclusion* | 1, 2, 3 | Co-design com cidadãos, utilizadores e comunidades |
| `D04` | Responsividade / *Responsiveness* | 2, 3 | Iteração do plano perante alertas éticos ou regulatórios |
| `D05` | Transparência / *Transparency* | 1, 2, 3 | Ciência aberta (*Open Access*, dados *FAIR*) |
| `D06` | Governança / *Governance* | 2, 3 | Comités éticos, *Advisory Board* e gestão de risco |
| `D07` | Conformidade Legal / *Legal* | 1, 2, 3 | RGPD, *AI Act* e normas europeias de segurança |
| `D08` | Ética / *Ethical* | 1, 2, 3 | Direitos fundamentais, privacidade e não discriminação |
| `D09` | Ambiental / *Environmental* | 2, 3 | Pegada de carbono, LCA, eco-design e princípio DNSH |
| `D10` | Social / *Social* | 1, 2, 3 | Inclusão social, saúde pública e alinhamento ODS |
| `D11` | Económica / *Economic* | 2, 3 | Viabilidade financeira, *frugality* e emprego qualificado |
| `D12` | Tecnológica / *Technological* | 1, 2, 3 | Interoperabilidade, robustez e modularidade |
| `D13` | Organizacional / *Organizational* | 1, 2, 3 | Igualdade de género (GEP) e formação interna |
| `D14` | Educacional / *Educational* | 2, 3 | Disseminação, capacitação e literacia científica |
| `D15` | Industrial / *Industrial* | 3 | Cadeias de valor industriais e escalabilidade fabril |
| `D16` | Empreendedorismo / *Entrepreneurial* | 3 | Exploração comercial, patentes (PI) e capital privado |

### 5.2. Pipeline de Inferência (7 Regras de Otimização)

Ao iniciar uma avaliação, o motor cruza **13 variáveis de entrada** — 6 estruturais da empresa (`sector_idx`, `size_idx`, `export_idx`, `autonomy_idx`, `higher_ed_idx`, `prev_funding_idx`) e 7 do projeto (`phase`, `trl`, `mrl`, `srl`, `program_idx`, `objective_idx`, `scope_idx`) — aplicando o seguinte encadeamento:

1. **Seleção Base por Fase**: inicia o conjunto `selected` com todas as dimensões cujo `core_in_phases` inclui a fase atual (`1`, `2` ou `3`).
2. **Regra de Maturidade Tecnológica (`TRL`)**:
   - Se `TRL < 5` -> **omite** `Industrial` (tecnologia ainda em validação laboratorial).
   - Se `TRL >= 6` -> **ativa** `Industrial` mesmo em fases anteriores (exige preparação de escalabilidade fabril).
3. **Regra de Maturidade de Mercado e Exportação (`MRL`, `scope_idx`, `export_idx`)**:
   - Se `MRL < 5`, âmbito não internacional (`scope_idx < 2`) e exportações `< 25%` (`export_idx < 3`) -> **omite** `Entrepreneurial`.
   - Se `MRL >= 6` **ou** inovação internacional/mundial (`scope_idx >= 2`) **ou** exportações `>= 25%` (`export_idx >= 3`) -> **ativa** `Entrepreneurial` e `Economic`.
4. **Regra de Sustentabilidade e Setor (`objective_idx`, `sector_idx`, `program_idx`)**:
   - Se objetivo = *Descarbonização / eficiência energética* (`objective_idx == 4`) **ou** setor = *Energia, clima e economia circular* (`sector_idx == 5`) **ou** programa = *PRR* (`program_idx == 3`) -> **força** `Environmental` mesmo na Fase 1.
   - Caso contrário, se setor = *TIC / Software* (`sector_idx == 1`) na Fase 1 -> **remove** `Environmental` por não haver impacto ambiental direto na conceção inicial.
5. **Regra de I&D e Qualificação Científica (`program_idx`, `higher_ed_idx`)**:
   - Se programa = *I&DT* (`1`) ou *Horizonte Europa / EIC* (`4`) **ou** `>= 30%` de quadros com formação superior (`higher_ed_idx >= 3`) -> **reforça** obrigatoriamente `Transparency`, `Ethical` e `Legal`.
6. **Regra de Risco Financeiro (`autonomy_idx`)**:
   - Se autonomia financeira é negativa ou inferior a 15% (`autonomy_idx in (0, 1)`) -> **adiciona** `Economic` para exigir demonstração reforçada de viabilidade.
7. **Regra de Dimensão/Experiência (`size_idx`, `prev_funding_idx`) e Maturidade Societal (`SRL`)**:
   - Se média/grande empresa (`size_idx >= 2`) ou histórico recorrente de apoios (`prev_funding_idx >= 2`) -> **ativa** `Governance`.
   - Se `SRL <= 3` -> **prioriza** `Inclusion` e `Social` para compensar baixa prontidão societal.

**Salvaguarda de Equilíbrio:** o resultado é ordenado segundo a sequência canónica `D01`–`D16` e garante sempre um mínimo de **6 dimensões** para preservar a representatividade do gráfico radar. Cada regra disparada acrescenta uma justificação textual bilingue a `reasons`, exibida ao utilizador antes do questionário.

### 5.3. Exemplos Práticos de Otimização

| Cenário de Candidato | Entradas-Chave | Resultado da Otimização IA |
| :--- | :--- | :--- |
| **Startup de Software (Fase 1)** | TIC (`sector=1`), Micro empresa, `TRL 3`, `MRL 2`, `SRL 3`, autonomia `< 15%`, objetivo Digitalização | Reduz o questionário de 16 para **10 dimensões**: omite `Environmental`, `Industrial`, `Entrepreneurial`, `Governance`, `Responsiveness` e `Educational`; **adiciona** `Economic` (devido à baixa autonomia financeira) e prioriza `Inclusion` e `Social` (`SRL <= 3`). |
| **PME Industrial Exportadora (Fase 2)** | Indústria transformadora, `TRL 6`, `MRL 5`, exportações `> 25%`, objetivo Descarbonização, Horizonte Europa | Seleciona **15 dimensões**: ativa `Industrial` (`TRL >= 6`), ativa `Entrepreneurial` e `Economic` (perfil exportador), reforça `Environmental` (descarbonização) e `Transparency`/`Ethical`/`Legal` (Horizonte Europa). |

---

## 6. Cálculo de Pontuação, Síntese Automática e Exportação PDF

### 6.1. Métricas e Classificação ([_compute_scores](backend.py#L653-L667))

Para um conjunto de $N$ dimensões avaliadas com pontuações $s_i \in \{1, \dots, 7\}$:

$$\text{Média} = \frac{\sum_{i=1}^{N} s_i}{N} \qquad \text{Alinhamento (\%)} = \frac{\sum_{i=1}^{N} s_i}{7N} \times 100$$

- **Nível ALTO (`high`)**: Alinhamento $\ge 75\%$ (verde `#198754`).
- **Nível MÉDIO (`mid`)**: $50\% \le \text{Alinhamento} < 75\%$ (âmbar `#e6a700`).
- **Nível BAIXO (`low`)**: Alinhamento $< 50\%$ (vermelho `#dc3545`).
- **Benchmark visual no gráfico radar**: linha tracejada de referência nos `5.5 / 7.0`.
- **Recomendações prioritárias**: até às 3 dimensões com pontuação mais baixa abaixo de `5/7` (prioridade **Alta** se $\le 3$; prioridade **Média** se $= 4$).
- **Pontos fortes**: todas as dimensões avaliadas com pontuação $\ge 5/7$.

### 6.2. Síntese Narrativa e Gerador PDF Nativo

- **Síntese *Análise RIATOTAI*** ([_build_ai_summary_html](app.py#L2072-L2142)): gera automaticamente um parecer executivo cruzando a pontuação global, a dimensão mais forte, a dimensão mais frágil, o enquadramento do `TRL` e o número de lacunas críticas.
- **Exportação PDF** ([generate_report_pdf](backend.py#L1101-L1264)): constrói diretamente um ficheiro vetorial A4 (`%PDF-1.4`) através da classe `_PDFCanvas` usando fontes Type1 standard (`Helvetica` / `Helvetica-Bold`, codificação `WinAnsiEncoding`/`cp1252` para acentuação portuguesa), com quebra automática de páginas, tabela de `xref` calculada por *byte offset*, barras vetoriais de pontuação, recomendações e pontos fortes.

---

## 7. Segurança, Quotas e Evoluções Futuras

1. **Segurança e Privacidade da API**: a chave `GEMINI_API_KEY` reside exclusivamente no ficheiro local `.env` (ignorado pelo Git). Em ambiente académico utiliza-se o *Free Tier* (sujeito a limites dinâmicos de RPM/TPM/RPD por projeto); em produção comercial com dados reais confidenciais de empresas, deverá ser ativado o plano pago (*Pay-as-you-go*, sem utilização de dados para treino) ou um LLM alojado localmente.
2. **Autenticação com Palavra-Passe / OAuth**: evoluir o acesso por NIF na Área de Cliente para credenciais com hash (`bcrypt`/`argon2`) caso a plataforma passe a ser exposta publicamente na internet.
3. **Análise Documental e Migração para PostgreSQL**: expandir a integração Gemini para analisar anexos PDF do dossier de candidatura e, em cenários multi-utilizador concorrentes, migrar a função `_get_conn` de [backend.py](backend.py) de SQLite para PostgreSQL.
