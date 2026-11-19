/* RIATOTAI — modelo de avaliação
 * Cada dimensão corresponde a um grupo de critérios de mérito usados na
 * análise de candidaturas a apoios (ex.: Portugal 2030 / PRR).
 * Tipos de questão:
 *   scale  — afirmação avaliada na escala de maturidade (conta para a pontuação)
 *   trl    — nível de prontidão 1–9 (conta para a pontuação, normalizado)
 *   select — questão de contexto (não pontuada)
 *   text   — questão de contexto em texto livre (não pontuada)
 */

const SCALE = [
  { v: 1, label: "Inexistente", desc: "Não existe nem está planeado." },
  { v: 2, label: "Inicial", desc: "Existe a intenção ou ações pontuais." },
  { v: 3, label: "Em desenvolvimento", desc: "Em curso, mas ainda incompleto." },
  { v: 4, label: "Consolidado", desc: "Implementado e documentado." },
  { v: 5, label: "Otimizado", desc: "Implementado, medido e melhorado continuamente." }
];

const PROGRAMS = [
  "SI Inovação Produtiva",
  "SI Investigação e Desenvolvimento Tecnológico (I&DT)",
  "SI Qualificação e Internacionalização de PME",
  "PRR — Agendas Mobilizadoras / Descarbonização",
  "Horizonte Europa / EIC Accelerator",
  "Outro / Ainda não definido"
];

const PHASES = [
  { id: 1, name: "Fase 1 — Ideia", desc: "A empresa está a explorar a oportunidade e ainda não iniciou a candidatura." },
  { id: 2, name: "Fase 2 — Preparação", desc: "A candidatura está em preparação e os dados estão a ser recolhidos." },
  { id: 3, name: "Fase 3 — Submissão / Execução", desc: "A candidatura foi submetida ou o projeto já está em execução." }
];

const DIMENSIONS = [
  {
    id: "contexto",
    code: "C0",
    name: "Contexto e Estratégia",
    short: "Posicionamento, estratégia e motivação da empresa para a candidatura.",
    icon: "compass",
    time: 4,
    questions: [
      { id: "c0_q1", type: "text", text: "Descreva sucintamente a atividade principal da empresa e os seus produtos/serviços.", max: 500 },
      { id: "c0_q2", type: "select", text: "Qual o principal objetivo do investimento a apoiar?",
        options: ["Novo produto ou serviço", "Aumento de capacidade produtiva", "Diversificação de mercados", "Modernização / digitalização", "Descarbonização / eficiência energética", "Atividades de I&D"] },
      { id: "c0_q3", type: "select", text: "A empresa já beneficiou de apoios públicos anteriormente?",
        options: ["Nunca", "Sim, uma vez", "Sim, várias vezes", "Sim, e tem projetos em execução"] },
      { id: "c0_q4", type: "scale", text: "A empresa tem um plano estratégico formalizado (3–5 anos) com objetivos quantificados.",
        rec: "Formalize um plano estratégico a 3–5 anos com metas mensuráveis e demonstre como o projeto se enquadra nele." },
      { id: "c0_q5", type: "scale", text: "O projeto está claramente alinhado com a estratégia da empresa e com os objetivos do aviso de candidatura.",
        rec: "Elabore uma matriz de alinhamento entre os objetivos do projeto, a estratégia da empresa e os objetivos do aviso." },
      { id: "c0_q6", type: "scale", text: "A empresa conhece o enquadramento do projeto na Estratégia Regional de Especialização Inteligente (EREI/RIS3).",
        rec: "Identifique o domínio prioritário da EREI/RIS3 da sua região e justifique o enquadramento do projeto." }
    ]
  },
  {
    id: "inovacao",
    code: "A1",
    name: "Qualidade e Inovação do Projeto",
    short: "Grau de inovação, coerência e qualidade técnica da proposta.",
    icon: "bulb",
    time: 5,
    questions: [
      { id: "a1_q1", type: "select", text: "Qual o âmbito da inovação proposta?",
        options: ["Novo para a empresa", "Novo para o mercado nacional", "Novo para o mercado internacional", "Novo a nível mundial"] },
      { id: "a1_q2", type: "scale", text: "O problema ou necessidade de mercado que o projeto resolve está claramente identificado e fundamentado com dados.",
        rec: "Fundamente a necessidade com estudos de mercado, dados setoriais ou testemunhos de clientes." },
      { id: "a1_q3", type: "scale", text: "A empresa analisou o estado da arte e consegue demonstrar a diferenciação face às soluções concorrentes.",
        rec: "Realize um levantamento do estado da arte (patentes, publicações, concorrentes) e construa uma tabela comparativa." },
      { id: "a1_q4", type: "scale", text: "O projeto tem um plano de trabalhos com atividades, marcos, entregáveis e cronograma definidos.",
        rec: "Estruture o projeto em atividades com marcos, entregáveis e um cronograma (ex.: diagrama de Gantt)." },
      { id: "a1_q5", type: "scale", text: "Os riscos técnicos do projeto estão identificados e existem medidas de mitigação.",
        rec: "Construa uma matriz de riscos (probabilidade × impacto) com medidas de mitigação para cada risco." },
      { id: "a1_q6", type: "scale", text: "A empresa protege ou tem uma estratégia para proteger a propriedade intelectual gerada.",
        rec: "Defina uma estratégia de propriedade intelectual (patentes, marcas, segredo industrial) e orçamente-a." }
    ]
  },
  {
    id: "maturidade",
    code: "A2",
    name: "Maturidade Tecnológica e de Mercado",
    short: "Níveis TRL, MRL e prontidão da solução para chegar ao mercado.",
    icon: "levels",
    time: 4,
    info: "Technology Readiness Level (TRL) e Market Readiness Level (MRL) são índices usados para determinar a maturidade de uma tecnologia ou produto. Variam entre 1 e 9.",
    questions: [
      { id: "a2_q1", type: "trl", text: "Qual o nível atual de maturidade tecnológica (TRL) da solução?",
        levels: ["Princípios básicos observados", "Conceito tecnológico formulado", "Prova de conceito experimental", "Validação em laboratório", "Validação em ambiente relevante", "Demonstração em ambiente relevante", "Demonstração em ambiente operacional", "Sistema completo e qualificado", "Sistema comprovado em ambiente real"],
        rec: "Planeie as atividades necessárias para subir o TRL e associe cada nível a um marco do projeto." },
      { id: "a2_q2", type: "trl", text: "Qual o nível atual de maturidade de mercado (MRL) da solução?",
        levels: ["Necessidade de mercado hipotética", "Necessidade identificada", "Mercado-alvo definido", "Proposta de valor validada", "Protótipo testado com clientes", "Modelo de negócio validado", "Primeiras vendas", "Vendas recorrentes", "Produto consolidado no mercado"],
        rec: "Valide a proposta de valor com clientes-piloto e documente os resultados (cartas de intenção, pré-encomendas)." },
      { id: "a2_q3", type: "scale", text: "Existem testes, protótipos ou pilotos que comprovem a viabilidade técnica da solução.",
        rec: "Desenvolva uma prova de conceito ou piloto antes da submissão e anexe os resultados à candidatura." },
      { id: "a2_q4", type: "scale", text: "A empresa tem parcerias com entidades do sistema científico (universidades, centros de I&D, interfaces).",
        rec: "Estabeleça parcerias com entidades não empresariais do SI&I; estas valorizam a componente técnica da candidatura." }
    ]
  },
  {
    id: "equipa",
    code: "A3",
    name: "Equipa e Capacidade de Gestão",
    short: "Competências da equipa, recursos humanos e capacidade de execução.",
    icon: "team",
    time: 4,
    questions: [
      { id: "a3_q1", type: "select", text: "Quantos colaboradores têm formação superior?",
        options: ["Nenhum", "Menos de 10%", "Entre 10% e 30%", "Entre 30% e 50%", "Mais de 50%"] },
      { id: "a3_q2", type: "scale", text: "A equipa do projeto tem as competências técnicas necessárias e responsabilidades definidas.",
        rec: "Identifique a equipa técnica, as competências de cada elemento e as lacunas a colmatar com contratação ou formação." },
      { id: "a3_q3", type: "scale", text: "O projeto prevê a criação de emprego qualificado.",
        rec: "Quantifique os postos de trabalho qualificados a criar; este indicador pesa na avaliação de mérito." },
      { id: "a3_q4", type: "scale", text: "A empresa tem experiência na gestão de projetos cofinanciados ou de dimensão semelhante.",
        rec: "Documente projetos anteriores e considere apoio especializado na gestão e reporte do projeto." },
      { id: "a3_q5", type: "scale", text: "Existem procedimentos de gestão da qualidade ou certificações (ex.: ISO 9001, NP 4457).",
        rec: "Avalie a obtenção de certificações de qualidade ou de gestão da IDI (NP 4457), que reforçam a credibilidade." }
    ]
  },
  {
    id: "mercado",
    code: "B1",
    name: "Mercado e Internacionalização",
    short: "Impacto na competitividade, mercados-alvo e orientação exportadora.",
    icon: "globe",
    time: 4,
    questions: [
      { id: "b1_q1", type: "select", text: "Qual o peso atual das exportações no volume de negócios?",
        options: ["0%", "Até 10%", "Entre 10% e 25%", "Entre 25% e 50%", "Mais de 50%"] },
      { id: "b1_q2", type: "scale", text: "O mercado-alvo está caracterizado (dimensão, segmentos, tendências e concorrência).",
        rec: "Caracterize o mercado com dados quantitativos (TAM/SAM/SOM) e fontes citáveis." },
      { id: "b1_q3", type: "scale", text: "Existe um plano de marketing e comercialização para os resultados do projeto.",
        rec: "Defina um plano de go-to-market com canais, preço, parceiros comerciais e metas de vendas." },
      { id: "b1_q4", type: "scale", text: "O projeto contribui para o aumento das exportações ou para a entrada em novos mercados externos.",
        rec: "Projete o aumento da intensidade exportadora e identifique os mercados externos prioritários." },
      { id: "b1_q5", type: "scale", text: "O projeto aumenta o valor acrescentado bruto (VAB) e a produtividade da empresa.",
        rec: "Calcule a evolução prevista do VAB e da produtividade (VAB/trabalhador) no cenário com e sem projeto." }
    ]
  },
  {
    id: "financeira",
    code: "B2",
    name: "Sustentabilidade Económico-Financeira",
    short: "Capacidade de financiamento, autonomia financeira e viabilidade.",
    icon: "chart",
    time: 4,
    questions: [
      { id: "b2_q1", type: "select", text: "Qual o nível de autonomia financeira (capitais próprios / ativo) no último exercício?",
        options: ["Negativa", "Inferior a 15%", "Entre 15% e 30%", "Entre 30% e 50%", "Superior a 50%", "Não sei"] },
      { id: "b2_q2", type: "scale", text: "A empresa tem capacidade para assegurar a parte não financiada do investimento (capitais próprios ou crédito).",
        rec: "Garanta a estrutura de financiamento (capitais próprios, crédito bancário, suprimentos) antes da submissão." },
      { id: "b2_q3", type: "scale", text: "Existem projeções financeiras (demonstração de resultados, cash-flow) para o período do projeto.",
        rec: "Elabore projeções financeiras a 5 anos e calcule indicadores de viabilidade (VAL, TIR, payback)." },
      { id: "b2_q4", type: "scale", text: "O orçamento do projeto está detalhado e suportado por orçamentos de fornecedores.",
        rec: "Recolha orçamentos para cada rubrica e confirme a elegibilidade das despesas face ao aviso." },
      { id: "b2_q5", type: "scale", text: "A empresa tem a situação contributiva e tributária regularizada e cumpre os critérios de elegibilidade.",
        rec: "Verifique a situação perante a AT e a Segurança Social e confirme todos os critérios de elegibilidade do aviso." }
    ]
  },
  {
    id: "digital",
    code: "D1",
    name: "Transição Digital",
    short: "Contributo do projeto para a digitalização dos processos e do negócio.",
    icon: "chip",
    time: 3,
    questions: [
      { id: "d1_q1", type: "scale", text: "A empresa usa sistemas de informação integrados (ERP, CRM, MES) na gestão do negócio.",
        rec: "Mapeie os processos e avalie a integração de sistemas (ERP/CRM/MES) no âmbito do projeto." },
      { id: "d1_q2", type: "scale", text: "O projeto inclui tecnologias digitais avançadas (IA, IoT, análise de dados, automação).",
        rec: "Identifique onde tecnologias como IA, IoT ou análise de dados podem gerar ganhos de eficiência mensuráveis." },
      { id: "d1_q3", type: "scale", text: "A empresa tem práticas de cibersegurança e proteção de dados (RGPD).",
        rec: "Realize um diagnóstico de cibersegurança e inclua medidas de proteção no plano de investimento." },
      { id: "d1_q4", type: "scale", text: "A empresa promove a capacitação digital dos colaboradores.",
        rec: "Inclua um plano de formação em competências digitais associado ao projeto." }
    ]
  },
  {
    id: "ambiental",
    code: "D2",
    name: "Transição Climática e Ambiental",
    short: "Eficiência de recursos, descarbonização e princípio DNSH.",
    icon: "leaf",
    time: 3,
    questions: [
      { id: "d2_q1", type: "scale", text: "A empresa mede os seus consumos energéticos e a sua pegada de carbono.",
        rec: "Realize uma auditoria energética e calcule a pegada de carbono (âmbitos 1 e 2) como linha de base." },
      { id: "d2_q2", type: "scale", text: "O projeto reduz consumos de energia, água ou matérias-primas, ou as emissões de GEE.",
        rec: "Quantifique as reduções de consumos e emissões previstas e inclua-as como indicadores do projeto." },
      { id: "d2_q3", type: "scale", text: "O projeto respeita o princípio de \"não prejudicar significativamente\" (DNSH).",
        rec: "Prepare a autoavaliação DNSH para os seis objetivos ambientais da Taxonomia da UE." },
      { id: "d2_q4", type: "scale", text: "A empresa adota práticas de economia circular (reutilização, reciclagem, ecodesign).",
        rec: "Identifique fluxos de resíduos valorizáveis e oportunidades de ecodesign no produto ou processo." }
    ]
  },
  {
    id: "impacto",
    code: "C1",
    name: "Impacto Regional e Societal",
    short: "Contributo para a região, cadeia de valor e igualdade de oportunidades.",
    icon: "people",
    time: 3,
    questions: [
      { id: "c1_q1", type: "scale", text: "O projeto envolve fornecedores, parceiros ou clientes da região (efeito de arrastamento).",
        rec: "Identifique os efeitos na cadeia de valor regional (fornecedores locais, parceiros, clientes)." },
      { id: "c1_q2", type: "scale", text: "A empresa tem políticas de igualdade de género e de conciliação da vida profissional.",
        rec: "Formalize um plano para a igualdade e indicadores de género na equipa e na gestão." },
      { id: "c1_q3", type: "scale", text: "Os resultados do projeto serão divulgados (eventos, publicações, comunicação).",
        rec: "Defina um plano de comunicação e divulgação de resultados conforme as regras de publicitação dos apoios." },
      { id: "c1_q4", type: "scale", text: "O projeto gera benefícios sociais além da empresa (saúde, inclusão, território de baixa densidade).",
        rec: "Descreva e quantifique os benefícios sociais e territoriais, sobretudo em territórios de baixa densidade." }
    ]
  }
];

const LEVELS = [
  { min: 0, max: 40, name: "Baixo", color: "#dc3545", text: "A empresa está numa fase inicial face aos critérios de avaliação. Recomenda-se trabalho preparatório significativo antes da submissão." },
  { min: 40, max: 70, name: "Médio", color: "#e6a700", text: "A empresa tem uma base sólida, mas existem critérios com lacunas que podem reduzir a pontuação de mérito." },
  { min: 70, max: 101, name: "Alto", color: "#198754", text: "A empresa demonstra elevada maturidade face aos critérios de avaliação e está bem posicionada para a candidatura." }
];
