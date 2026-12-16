import base64
import html
import importlib
import json
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import streamlit as st

import backend

if getattr(backend, "_MODULE_MTIME", None) != Path(backend.__file__).resolve().stat().st_mtime:
    backend = importlib.reload(backend)

# Configuração da página
st.set_page_config(
    page_title="RIATOTAI — Analisador IA de Candidaturas",
    page_icon="assets/logo-blue.png",
    layout="wide",
)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

backend.init_db()

TRANSLATIONS: dict[str, dict[str, Any]] = {
    "PT": {
        "theme_light": "Claro",
        "theme_dark": "Escuro",
        "nav_home": "Início",
        "nav_client": "Área de Cliente",
        "nav_analyze": "Analisar Candidatura",
        "nav_reports": "Relatórios",
        "nav_about": "Sobre",
        "active_client_lbl": "Cliente ativo",
        "no_client_lbl": "Sem cliente selecionado",
        "btn_logout": "Terminar Sessão",
        "hero_tag": "RIAT Optimization Through Artificial Intelligence",
        "hero_title_lead": "Otimize a sua candidatura em ",
        "hero_title_accent": "Inovação Responsável",
        "hero_title_tail": " com Inteligência Artificial",
        "hero_desc": (
            "Ferramenta complementar ao ecossistema RIAT do INESC TEC. "
            "Submeta a sua candidatura (e opcionalmente o edital do concurso) em PDF, DOCX ou texto "
            "para avaliar o alinhamento com as 16 Dimensões de Inovação Responsável, identificar lacunas "
            "e receber recomendações substantivas de melhoria."
        ),
        "home_what_eyebrow": "Âmbito do RIATOTAI",
        "home_what_title": "Avaliação com foco em Inovação Responsável",
        "home_what_p1": (
            "O RIATOTAI facilita a análise de candidaturas através da Gemini API em modo multimodal, "
            "com foco exclusivo na Inovação Responsável."
        ),
        "home_what_p2": (
            "A análise do documento da candidatura e, opcionalmente, do Edital do Concurso permite obter "
            "um relatório detalhado com recomendações concretas e um Plano de Melhoria Prioritário."
        ),
        "home_what_p3": (
            "Quando o Edital do Concurso é submetido, o sistema identifica automaticamente os critérios "
            "e requisitos obrigatórios relacionados com a Inovação Responsável e completa a avaliação "
            "com as restantes dimensões RIAT."
        ),
        "home_benefits": [
            ("Validação automática de documentos", "Verifica no Passo 0 se os ficheiros carregados são efetivamente uma candidatura (e um edital), bloqueando documentos inválidos."),
            ("Filtro estrito por Inovação Responsável", "Retém apenas critérios e requisitos obrigatórios do edital ligados ao RIAT, complementando sempre com as 16 dimensões."),
            ("Diagnóstico e plano de melhoria", "Apresenta pontos fortes, fragilidades em Inovação Responsável e recomendações prioritárias focadas nos objetivos do projeto."),
            ("Relatório executivo PDF e histórico SQL", "Exporta toda a análise (incluindo gráfico radar de 16 eixos) para PDF vetorial A4 e guarda o histórico por empresa."),
        ],
        "home_how_eyebrow": "Como funciona",
        "home_how_title": "Quatro passos para reforçar a candidatura",
        "home_steps": [
            ("01", "Área de Cliente", "Inicie sessão pelo NIF ou registe a empresa uma única vez para manter o histórico organizado em SQL."),
            ("02", "Submeter Documentos", "Carregue a Candidatura (obrigatória) e, se aplicável, o Edital do Concurso (opcional) em PDF, DOCX ou texto."),
            ("03", "Análise RIAT por IA", "A IA valida os documentos, mapeia critérios de inovação responsável do edital e avalia todas as 16 dimensões RIAT."),
            ("04", "Melhorar e Exportar PDF", "Analise o radar de 16 eixos, o diagnóstico e o plano de melhoria prioritário, e descarregue o relatório PDF."),
        ],
        "home_dims_eyebrow": "Referencial INESC TEC",
        "home_dims_title": "As 16 Dimensões de Inovação Responsável (RIAT)",
        "home_dims_sub": "Todas as candidaturas são avaliadas de forma consistente nestas 16 dimensões canónicas, combinadas com os critérios RIAT do edital quando disponível.",
        "home_dims_cards": [
            ("D01", "Antecipação", "Prevê impactos futuros, riscos emergentes e cenários de evolução tecnológica ou societal do projeto."),
            ("D02", "Reflexão", "Questiona pressupostos, motivações, limites metodológicos e consequências éticas das soluções propostas."),
            ("D03", "Inclusão", "Envolve ativamente cidadãos, utilizadores finais, comunidades e partes interessadas não académicas."),
            ("D04", "Responsividade", "Demonstra capacidade de ajustar objetivos, planos e entregas perante feedback e novas evidências."),
            ("D05", "Transparência", "Promove ciência aberta, partilha de dados FAIR, rastreabilidade metodológica e comunicação clara."),
            ("D06", "Governança", "Define estruturas de gestão, comités consultivos, responsabilidades claras e mitigação formal de riscos."),
            ("D07", "Conformidade Legal", "Assegura o cumprimento do RGPD, propriedade intelectual, regulamentos europeus e normas setoriais."),
            ("D08", "Ética", "Integra salvaguardas de privacidade, consentimento informado, equidade, não discriminação e revisão ética."),
            ("D09", "Ambiental", "Avalia pegada carbónica, economia circular, eficiência de recursos e conformidade com o princípio DNSH."),
            ("D10", "Social", "Foca a melhoria do bem-estar, coesão social, redução de desigualdades e resposta a desafios societais."),
            ("D11", "Económica", "Demonstra viabilidade financeira, eficiência na alocação de recursos, criação de valor e emprego."),
            ("D12", "Tecnológica", "Evidencia maturidade tecnológica (TRL), robustez, segurança, interoperabilidade e diferenciação técnica."),
            ("D13", "Organizacional", "Reflete capacidade interna, diversidade da equipa, igualdade de género (GEP) e cultura de responsabilidade."),
            ("D14", "Educacional", "Inclui ações de capacitação, formação, literacia científica e disseminação de conhecimento."),
            ("D15", "Industrial", "Assegura escalabilidade produtiva, articulação com cadeias de valor e transferência tecnológica industrial."),
            ("D16", "Empreendedorismo", "Define estratégia de exploração comercial, proteção de propriedade intelectual e entrada no mercado."),
        ],
        # Área de Cliente
        "client_eyebrow": "Área de Cliente",
        "client_title": "Identificação da Entidade Candidata",
        "client_sub": "Inicie sessão com o seu NIF ou email e palavra-passe, ou crie uma nova conta de empresa para aceder ao analisador e ao histórico SQL.",
        "tab_existing_client": "Iniciar Sessão",
        "tab_new_client": "Criar Conta",
        "tab_admin_login": "Administrador",
        "login_ident_lbl": "NIF ou Email de contacto",
        "login_pwd_lbl": "Palavra-passe",
        "btn_login_submit": "Entrar",
        "err_invalid_creds": "Credenciais inválidas. Verifique o NIF/email e a palavra-passe.",
        "lbl_password": "Palavra-passe (mín. 6 caracteres)",
        "lbl_password_confirm": "Confirmar palavra-passe",
        "lbl_password_current": "Palavra-passe atual",
        "lbl_password_new": "Nova palavra-passe (mín. 6 caracteres)",
        "lbl_password_optional": "Nova palavra-passe (deixe vazio para manter)",
        "err_pwd_mismatch": "As palavras-passe não coincidem.",
        "err_pwd_short": "A palavra-passe deve ter pelo menos 6 caracteres.",
        "err_pwd_current_wrong": "A palavra-passe atual está incorreta.",
        "sec_change_pwd": "Alterar palavra-passe",
        "btn_change_pwd": "Atualizar palavra-passe",
        "msg_pwd_updated": "Palavra-passe atualizada com sucesso.",
        "client_welcome": "Sessão ativa",
        "client_history_count": "{n} análise(s) guardada(s) no histórico SQL",
        "btn_view_history": "Ver histórico",
        "btn_go_analyze": "Nova análise (Edital + Candidatura)",
        "sec_company_data": "Dados da empresa candidata",
        "lbl_company_name": "Nome da empresa / entidade",
        "lbl_nif": "NIF",
        "lbl_sector": "Setor de atividade",
        "lbl_cae": "CAE principal",
        "lbl_contact_name": "Responsável pela candidatura",
        "lbl_contact_email": "Email de contacto",
        "btn_register_client": "Guardar empresa e iniciar sessão",
        "btn_update_client": "Atualizar dados da empresa",
        "err_required": "Preencha pelo menos o Nome da empresa e o NIF.",
        "msg_profile_updated": "Dados da empresa atualizados na base de dados SQL.",
        # Analisar Candidatura
        "an_eyebrow": "Análise IA de Documentos",
        "an_title": "Analisar Candidatura face ao Edital do Concurso",
        "an_sub": "Carregue os documentos submetidos no processo RIAT do INESC TEC (PDF, DOCX ou TXT) ou cole o texto diretamente.",
        "ai_ready_badge": "Motor ativo: IA Generativa (Gemini API) — análise multimodal de PDF, DOCX e texto",
        "ai_fallback_badge": "Motor ativo: Modo Local de Recurso — configure GEMINI_API_KEY no ficheiro .env para análise semântica completa com Gemini",
        "btn_load_demo": "Carregar exemplo de demonstração (COMPETE 2030 + BioPlast)",
        "demo_loaded_msg": "Exemplo de demonstração carregado! Clique em 'Analisar Candidatura com IA' abaixo para testar.",
        "lbl_analysis_title": "Título da análise / projeto",
        "card_prop_title": "1. Candidatura / Proposta (Obrigatório)",
        "card_prop_sub": "Carregue o rascunho da candidatura ou cole o texto da proposta.",
        "lbl_prop_file": "Ficheiro da Candidatura (PDF, DOCX, TXT)",
        "lbl_prop_text": "Ou cole o texto da Candidatura",
        "card_call_title": "2. Edital / Aviso do Concurso (Opcional)",
        "card_call_sub": "Opcional: se carregado, são identificados os critérios do edital relacionados com as 16 Dimensões de Inovação Responsável (RIAT), complementando-se com as restantes dimensões.",
        "lbl_call_file": "Ficheiro do Edital (PDF, DOCX, TXT)",
        "lbl_call_text": "Ou cole o texto do Edital",
        "lbl_phase": "Fase da candidatura",
        "phase_pre": "Pré-Candidatura (Antes de submeter)",
        "phase_post": "Pós-Candidatura (Já submetida / Resubmissão)",
        "phase_pre_short": "Pré-Candidatura",
        "phase_post_short": "Pós-Candidatura",
        "lbl_trl": "Nível de Maturidade Tecnológica (TRL 1-9)",
        "trl_weight_hint": "Ponderação RIAT ativa para TRL {trl}: 1.ªs 8 dimensões (D01-D08) = {w1}% | 2.ªs 8 dimensões (D09-D16) = {w2}% — {focus}",
        "trl_focus_low": "TRL baixo: maior peso em Antecipação, Reflexão, Inclusão, Responsividade, Transparência, Governança, Conformidade Legal e Ética.",
        "trl_focus_mid": "TRL intermédio: peso equilibrado entre as 1.ªs 8 e as 2.ªs 8 dimensões RIAT.",
        "trl_focus_high": "TRL elevado: maior peso em impacto Ambiental, Social, Económico, Tecnológico, Organizacional, Educacional, Industrial e Empreendedorismo.",
        "card_jury_title": "3. Relatório de Avaliação do Júri (Opcional — Pós-Candidatura)",
        "card_jury_sub": "Opcional: carregue o parecer ou relatório do júri do concurso anterior para cruzar críticas e gerar um plano de resubmissão.",
        "lbl_jury_file": "Ficheiro do Relatório do Júri (PDF, DOCX, TXT)",
        "lbl_jury_text": "Ou cole o texto do Relatório do Júri",
        "lbl_phase_trl": "Fase / Nível TRL",
        "riat_trl_breakdown": "Ponderação TRL {trl}: D01-D08 = {a1:.1f}% (peso {w1}%) | D09-D16 = {a2:.1f}% (peso {w2}%) | Média Ponderada TRL = {wa:.1f}%",
        "jury_heading": "Análise do Relatório de Avaliação do Júri (Plano de Resubmissão)",
        "jury_point_lbl": "Crítica / observação do júri:",
        "jury_root_lbl": "Causa raiz na candidatura:",
        "jury_action_lbl": "Ação obrigatória para resubmissão:",
        "btn_admin_premium": "Premium",
        "premium_dialog_title": "Consultoria RIATOTAI — Relatório Topo de Gama (Premium)",
        "premium_intro": (
            "Produto comercializável do plano de negócios RIATOTAI. Gera um Dossier de Consultoria exaustivo "
            "com projeção de subida de pontuação, diagnóstico estratégico TRL, blueprint de reescrita por "
            "dimensão (com parágrafos prontos a inserir na candidatura), roteiro faseado de execução e checklist final."
        ),
        "btn_gen_premium": "Gerar Relatório Premium de Consultoria (IA)",
        "btn_regen_premium": "Regenerar Relatório Premium",
        "btn_download_premium_pdf": "Exportar Dossier Premium (.pdf)",
        "btn_download_premium_json": "Exportar Dossier (.json)",
        "spinner_premium": "A gerar Dossier Premium de Consultoria com IA (análise exaustiva, 20-40s)...",
        "prem_score_now": "Score Atual",
        "prem_score_proj": "Score Projetado",
        "prem_score_gain": "Ganho Estimado",
        "prem_sec_verdict": "1. Veredito Executivo e Diagnóstico Estratégico TRL",
        "prem_sec_positioning": "2. Estratégia de Posicionamento Competitivo",
        "prem_sec_blueprint": "3. Blueprint de Reescrita por Dimensão RIAT (Texto Pronto a Inserir)",
        "prem_sec_roadmap": "4. Roteiro Faseado de Execução (Pré-Submissão / Resubmissão)",
        "prem_sec_checklist": "5. Checklist Final de Prontidão para Aprovação",
        "prem_snippet_lbl": "Parágrafo pronto a inserir na candidatura:",
        "btn_run_analysis": "Analisar Candidatura com IA",
        "err_missing_docs": "Forneça pelo menos a Candidatura / Proposta (ficheiro ou texto). O Edital do Concurso é opcional.",
        "err_invalid_doc_title": "Documento rejeitado na validação automática",
        "err_invalid_proposal_default": "O documento carregado como Candidatura não corresponde a uma candidatura ou proposta de projeto de financiamento.",
        "err_invalid_call_default": "O documento carregado como Edital não corresponde a um aviso ou regulamento de concurso.",
        "err_detected_type_lbl": "Tipo de documento detetado:",
        "err_invalid_hint": "Verifique os ficheiros selecionados e carregue uma candidatura/proposta de projeto válida (a análise não foi gravada no histórico).",
        "spinner_analyzing": "A validar e analisar a documentação com IA (pode demorar 15 a 30 segundos em PDFs extensos)...",
        # Relatórios e Resultado
        "res_eyebrow": "Resultado da Análise",
        "res_title": "Relatório de Análise e Recomendações de Melhoria",
        "rep_eyebrow": "Relatórios e Histórico SQL",
        "rep_title": "Histórico de Relatórios Guardados",
        "rep_sub": "Consulte, pesquise por código ou abra qualquer relatório de análise guardado na base de dados SQL.",
        "rep_empty": "Nenhuma análise selecionada. Escolha um relatório no histórico ou realize uma nova análise.",
        "btn_go_reports": "Ver Relatórios",
        "btn_new_analysis": "Nova Análise",
        "btn_download_pdf": "Exportar Relatório em PDF (.pdf)",
        "btn_download_json": "Exportar JSON (.json)",
        "btn_back": "Voltar",
        "level_high": "ALTO",
        "level_mid": "MÉDIO",
        "level_low": "BAIXO",
        "global_score": "alinhamento estimado",
        "level_prefix": "Nível",
        "id_heading": "Identificação da Análise",
        "lbl_code": "Código",
        "lbl_date": "Data",
        "lbl_call_name": "Edital / Aviso",
        "lbl_funding_entity": "Entidade financiadora",
        "lbl_documents": "Documentos analisados",
        "lbl_ai_engine": "Motor de análise",
        "ai_box_title": "Síntese Executiva RIATOTAI",
        "ai_box_note": "Análise automática de suporte à decisão. Valide sempre os critérios legais diretamente no aviso oficial.",
        "elig_heading": "Requisitos Obrigatórios de Inovação Responsável no Edital",
        "status_cumprido": "Cumprido",
        "status_parcial": "Parcial",
        "status_em_falta": "Em falta",
        "crit_heading": "Critérios do Edital Relacionados com Inovação Responsável (RIAT)",
        "crit_related_riat": "Dimensões RIAT associadas:",
        "crit_evidence": "Evidência encontrada:",
        "crit_gap": "Lacuna detetada:",
        "riat_heading": "Avaliação das 16 Dimensões RIAT (Inovação Responsável)",
        "riat_avg_lbl": "Média RIAT",
        "riat_benchmark": "Referência (75%)",
        "riat_details_heading": "Evidências e Lacunas Detalhadas das 16 Dimensões RIAT",
        "riat_details_sub_linked": "Dimensões RIAT relacionadas com os critérios do edital",
        "riat_details_sub_other": "Restantes dimensões RIAT (sem relação direta no edital)",
        "riat_tag_linked": "Relacionada com o Edital",
        "riat_tag_complementary": "RIAT Complementar",
        "btn_reset_chart": "Repor vista do gráfico",
        "mode_riat_only_no_call": "Nenhum edital foi carregado. A análise foi efetuada exclusivamente segundo as 16 Dimensões RIAT.",
        "mode_riat_only_no_criteria": "O edital submetido não apresenta critérios diretamente relacionados com as 16 Dimensões de Inovação Responsável (RIAT). A avaliação foi efetuada com base nas 16 Dimensões RIAT.",
        "recs_heading": "Plano de Melhoria Prioritário",
        "prio_alta": "Alta",
        "prio_media": "Média",
        "prio_baixa": "Baixa",
        "rec_section": "Área / objetivo do projeto:",
        "rec_issue": "Lacuna identificada:",
        "rec_suggestion": "Sugestão concreta de melhoria:",
        "strengths_heading": "Pontos Fortes em Inovação Responsável",
        "risks_heading": "Fragilidades e Riscos em Inovação Responsável",
        "hist_title": "Histórico de Análises Guardadas (Base de Dados SQL)",
        "hist_search_code": "Abrir relatório por código (ex.: ABCD-1234)",
        "btn_search_code": "Procurar código",
        "code_not_found": "Código não encontrado na base de dados.",
        "hist_filter_client": "Mostrar apenas análises do cliente ativo",
        "hist_empty": "Ainda não existem análises guardadas para os filtros atuais.",
        "btn_open_report": "Abrir",
        "btn_delete_report": "Apagar",
        # Sobre
        "about_eyebrow": "Sobre o projeto",
        "about_title": "Sobre o RIATOTAI",
        "about_sub": "Otimização de candidaturas em Inovação Responsável (RIAT) com Inteligência Artificial no contexto do INESC TEC.",
        "about_obj_title": "Objetivo e Âmbito em Inovação Responsável (RIAT)",
        "about_obj_text": (
            "O questionário RIAT do INESC TEC avalia a maturidade de inovação responsável das entidades "
            "candidatas. O RIATOTAI complementa esse processo analisando diretamente a Candidatura "
            "(obrigatória) e o Edital do Concurso (opcional) exclusivamente sob a ótica das 16 Dimensões "
            "de Inovação Responsável (D01-D16), ignorando aspetos meramente formais, estéticos ou alheios "
            "à inovação responsável."
        ),
        "about_how_title": "Como funciona a Análise Multimodal e Validação IA?",
        "about_how_text": (
            "Os documentos submetidos (PDF nativo, DOCX ou texto) são enviados à Gemini Developer API em "
            "modo JSON estruturado. Num Passo 0 obrigatório, a IA valida se os ficheiros correspondem "
            "efetivamente a uma candidatura (e a um edital, se fornecido), rejeitando documentos inválidos. "
            "Quando existe edital, identifica apenas os critérios e requisitos obrigatórios ligados à "
            "Inovação Responsável e completa a avaliação com as restantes dimensões RIAT; sem edital "
            "(ou sem critérios RIAT no edital), avalia diretamente todas as 16 dimensões RIAT."
        ),
        "about_riat_title": "Diagnóstico, Plano de Melhoria e Exportação PDF",
        "about_riat_text": (
            "Cada análise produz um índice global de alinhamento, gráfico radar de 16 eixos (com referência "
            "de 75%), diagnóstico de Pontos Fortes e Fragilidades em Inovação Responsável, um Plano de "
            "Melhoria Prioritário focado no cumprimento substantivo dos objetivos e o detalhe completo de "
            "evidências e lacunas das 16 dimensões — tudo exportável num relatório executivo em PDF vetorial A4."
        ),
        "about_sql_title": "Histórico SQL, Auditoria IA e Modo Administrador",
        "about_sql_text": (
            "As empresas e o histórico de análises ficam guardados numa base de dados SQLite "
            "(riatotai_analyzer.db), permitindo acompanhar a evolução entre versões da mesma candidatura. "
            "O Modo Administrador (acessível na Área de Cliente) disponibiliza gestão CRUD de clientes, "
            "acesso a todas as simulações e um Relatório Técnico de Auditoria IA ('Nos Bastidores') que "
            "explica passo-a-passo como o modelo chegou aos resultados."
        ),
        "footer_text": "Ferramenta IA de análise de candidaturas e editais. Copyright (c) RIATOTAI 2026",
        "contact_line": "Contactos RIATOTAI: Tel.: 222 333 444 | Email: contacto@riatotai.com",
        "about_contact_title": "Contactos e Serviço de Consultoria",
        "about_contact_text": (
            "Precisa de apoio especializado para elevar a maturidade em Inovação Responsável da sua candidatura "
            "ou contratar o Dossier Premium de Consultoria RIATOTAI? Fale diretamente com a nossa equipa:"
        ),
        "cta_eyebrow": "RIATOTAI CONSULTING — SERVIÇO ESPECIALIZADO",
        "cta_title": "Quer maximizar a probabilidade de aprovação da sua candidatura?",
        "cta_desc": (
            "Contrate o Serviço de Consultoria RIATOTAI e receba o Dossier Premium completo: diagnóstico "
            "exaustivo por dimensão RIAT, parágrafos prontos a inserir na proposta, estratégia TRL, roteiro "
            "faseado de execução e acompanhamento técnico dedicado."
        ),
        "btn_hire_consulting": "Contratar Consultoria RIATOTAI",
        "cta_dialog_sub": "O nosso serviço de consultoria transforma esta análise num Dossier Premium pronto para maximizar a aprovação da candidatura.",
        "cta_dialog_includes": [
            "Projeção de ganho de pontuação e diagnóstico estratégico ajustado ao TRL",
            "Blueprint de reescrita dimensão a dimensão com parágrafos prontos a inserir",
            "Roteiro faseado de execução (Pré-Candidatura ou Resubmissão) e checklist final",
            "Reunião de acompanhamento com consultor RIATOTAI",
        ],
        "cta_dialog_notes_lbl": "Notas ou prazo de submissão (opcional)",
        "cta_dialog_notes_ph": "Ex.: Prazo do concurso dia 30, foco nas dimensões D09-D16...",
        "cta_btn_confirm": "Enviar Pedido de Consultoria",
        "cta_confirmed_msg": "Pedido de consultoria registado para o relatório {code}! A equipa RIATOTAI recebeu o pedido e entrará em contacto em breve através de {email} ou pelo telefone {phone}.",
        "cta_confirmed_email_sent": "Notificação por email enviada automaticamente para a equipa de consultoria.",
        "admin_kpi_consulting": "Pedidos Consultoria",
        "admin_cons_title": "Pedidos de Consultoria Recebidos (Clientes)",
        "admin_cons_empty": "Ainda não existem pedidos de consultoria submetidos por clientes.",
        "admin_cons_pending": "PENDENTE",
        "admin_cons_done": "CONCLUÍDO",
        "btn_mark_done": "Concluir",
        "btn_reopen": "Reabrir",
        # Modo Administrador
        "nav_admin": "Admin",
        "admin_eyebrow": "Modo Administrador — Auditoria IA",
        "admin_title": "Painel de Administração e Explicação dos Bastidores",
        "admin_sub": "Aceda a todas as simulações de todos os clientes e consulte o relatório técnico que explica passo-a-passo como a IA chegou aos resultados.",
        "admin_login_title": "Acesso ao Modo Administrador",
        "admin_login_desc": "Introduza a palavra-passe de administrador para aceder a todas as simulações e relatórios de auditoria IA. (Predefinição académica: riatotai-admin, configurável via ADMIN_PASSWORD em .env)",
        "admin_pwd_lbl": "Palavra-passe de administrador",
        "btn_admin_login": "Entrar em Modo Admin",
        "btn_admin_logout": "Sair do Modo Admin",
        "admin_pwd_err": "Palavra-passe incorreta.",
        "admin_active_pill": "Modo Administrador ativo",
        "admin_kpi_companies": "Empresas registadas",
        "admin_kpi_analyses": "Total de simulações",
        "admin_kpi_avg": "Média global",
        "admin_kpi_gemini": "Via Gemini API",
        "admin_all_sims": "Todas as Simulações de Todos os Clientes",
        "admin_filter_company": "Filtrar por empresa",
        "admin_all_companies": "Todas as empresas",
        "admin_search_lbl": "Pesquisar por código ou título",
        "btn_admin_audit": "Auditar",
        "admin_audit_heading": "Relatório Técnico de Auditoria IA (Nos Bastidores)",
        "btn_download_audit_pdf": "Exportar Auditoria Técnica (.pdf)",
        "btn_download_audit_json": "Exportar Trace Técnico (.json)",
        "admin_sec_telemetry": "1. Parâmetros Técnicos de Execução e Telemetria",
        "admin_sec_pipeline": "2. Pipeline de Decisão Passo-a-Passo",
        "admin_sec_drivers": "3. Fatores Determinantes da Pontuação (Dimensões Mais Fortes vs. Mais Fracas)",
        "admin_sec_prompt": "4. Prompt / Instruções Exatas e JSON Bruto",
        "admin_exp_prompt": "Ver instruções / prompt exato enviado ao modelo IA",
        "admin_exp_raw": "Ver JSON bruto devolvido pela análise",
        "admin_select_hint": "Clique em 'Auditar' em qualquer simulação acima para gerar a explicação detalhada dos bastidores.",
        "admin_clients_eyebrow": "Modo Administrador — Gestão de Clientes",
        "admin_clients_title": "Gestão Completa de Clientes Registados (CRUD)",
        "admin_clients_sub": "Crie, pesquise, edite ou elimine entidades clientes registadas na base de dados SQL.",
        "admin_clients_new_title": "Registar novo cliente",
        "admin_clients_list_title": "Clientes registados na base de dados",
        "admin_clients_search": "Pesquisar por nome, NIF ou setor",
        "admin_clients_edit_title": "Editar dados do cliente",
        "btn_edit": "Editar",
        "btn_cancel": "Cancelar",
        "btn_save_changes": "Guardar alterações",
        "btn_create_client": "Criar cliente",
        "msg_client_created": "Novo cliente criado na base de dados SQL.",
        "msg_client_deleted": "Cliente e respetivas simulações eliminados.",
        "admin_clients_empty": "Nenhum cliente encontrado.",
        "admin_sims_count": "{n} simulação(ões)",
    },
    "EN": {
        "theme_light": "Light",
        "theme_dark": "Dark",
        "nav_home": "Home",
        "nav_client": "Client Area",
        "nav_analyze": "Analyze Proposal",
        "nav_reports": "Reports",
        "nav_about": "About",
        "active_client_lbl": "Active client",
        "no_client_lbl": "No client selected",
        "btn_logout": "Sign Out",
        "hero_tag": "RIAT Optimization Through Artificial Intelligence",
        "hero_title_lead": "Optimize your proposal in ",
        "hero_title_accent": "Responsible Innovation",
        "hero_title_tail": " with Artificial Intelligence",
        "hero_desc": (
            "Companion tool to the INESC TEC RIAT ecosystem. "
            "Upload your proposal (and optionally the funding call notice) in PDF, DOCX, or text to "
            "assess alignment across the 16 Responsible Innovation Dimensions, uncover gaps, and receive "
            "substantive improvement recommendations."
        ),
        "home_what_eyebrow": "RIATOTAI Scope",
        "home_what_title": "Evaluation focused on Responsible Innovation",
        "home_what_p1": (
            "RIATOTAI streamlines grant proposal analysis via the multimodal Gemini API, "
            "with an exclusive focus on Responsible Innovation."
        ),
        "home_what_p2": (
            "Analyzing the proposal document — and optionally the Funding Call Notice — delivers a "
            "detailed report with actionable recommendations and a Priority Improvement Plan."
        ),
        "home_what_p3": (
            "When a Funding Call Notice is uploaded, the system automatically identifies criteria and "
            "mandatory requirements linked to Responsible Innovation and completes the assessment with "
            "the remaining RIAT dimensions."
        ),
        "home_benefits": [
            ("Automatic document validation", "Checks in Step 0 whether uploaded files are genuinely a project proposal (and funding call), rejecting invalid documents."),
            ("Strict Responsible Innovation filter", "Retains only RIAT-related call criteria and mandatory requirements, always complemented by all 16 RIAT dimensions."),
            ("Diagnosis & improvement plan", "Delivers Responsible Innovation strengths, weaknesses, and prioritized recommendations tied to project objectives."),
            ("Executive PDF & SQL history", "Exports the complete analysis (including the 16-axis radar chart) to A4 vector PDF and tracks SQL history per company."),
        ],
        "home_how_eyebrow": "How it works",
        "home_how_title": "Four steps to strengthen your proposal",
        "home_steps": [
            ("01", "Client Area", "Sign in by Tax ID (NIF) or register your organization once to keep your SQL history organized."),
            ("02", "Upload Documents", "Upload your Proposal (required) and, if applicable, the Funding Call Notice (optional) in PDF, DOCX, or text."),
            ("03", "RIAT AI Analysis", "AI validates the documents, maps RIAT-related call criteria, and evaluates all 16 Responsible Innovation dimensions."),
            ("04", "Improve & Export PDF", "Inspect the 16-axis radar, diagnosis, and priority improvement plan, then download the executive PDF report."),
        ],
        "home_dims_eyebrow": "INESC TEC Framework",
        "home_dims_title": "The 16 Responsible Innovation Dimensions (RIAT)",
        "home_dims_sub": "Every proposal is consistently assessed across these 16 canonical dimensions, combined with RIAT-related call criteria when available.",
        "home_dims_cards": [
            ("D01", "Anticipation", "Foresees future impacts, emerging risks, and technological or societal scenarios of the project."),
            ("D02", "Reflection", "Questions underlying assumptions, motivations, methodological limits, and ethical consequences."),
            ("D03", "Inclusion", "Actively engages citizens, end-users, communities, and non-academic stakeholders."),
            ("D04", "Responsiveness", "Demonstrates capacity to adapt goals, plans, and outputs in response to feedback and evidence."),
            ("D05", "Transparency", "Promotes open science, FAIR data sharing, methodological traceability, and clear communication."),
            ("D06", "Governance", "Establishes management structures, advisory boards, clear accountability, and formal risk mitigation."),
            ("D07", "Legal Compliance", "Ensures compliance with GDPR, intellectual property, European regulations, and sectoral standards."),
            ("D08", "Ethical", "Integrates privacy safeguards, informed consent, fairness, non-discrimination, and ethics review."),
            ("D09", "Environmental", "Assesses carbon footprint, circularity, resource efficiency, and Do No Significant Harm (DNSH)."),
            ("D10", "Social", "Targets well-being, social cohesion, reduced inequalities, and concrete societal challenges."),
            ("D11", "Economic", "Demonstrates financial viability, resource efficiency, value creation, and qualified employment."),
            ("D12", "Technological", "Evidences technological maturity (TRL), robustness, security, interoperability, and differentiation."),
            ("D13", "Organizational", "Reflects internal capacity, team diversity, gender equality (GEP), and responsible culture."),
            ("D14", "Educational", "Includes training, upskilling, scientific literacy, and structured knowledge dissemination."),
            ("D15", "Industrial", "Ensures production scalability, value-chain alignment, and industrial technology transfer."),
            ("D16", "Entrepreneurial", "Defines commercialization strategy, intellectual property protection, and market entry."),
        ],
        # Client Area
        "client_eyebrow": "Client Area",
        "client_title": "Applicant Organization Identification",
        "client_sub": "Sign in with your Tax ID (NIF) or email and password, or create a new company account to access the analyzer and SQL history.",
        "tab_existing_client": "Sign In",
        "tab_new_client": "Create Account",
        "tab_admin_login": "Administrator",
        "login_ident_lbl": "Tax ID (NIF) or Contact Email",
        "login_pwd_lbl": "Password",
        "btn_login_submit": "Sign In",
        "err_invalid_creds": "Invalid credentials. Please check your NIF/email and password.",
        "lbl_password": "Password (min. 6 characters)",
        "lbl_password_confirm": "Confirm password",
        "lbl_password_current": "Current password",
        "lbl_password_new": "New password (min. 6 characters)",
        "lbl_password_optional": "New password (leave blank to keep current)",
        "err_pwd_mismatch": "Passwords do not match.",
        "err_pwd_short": "Password must be at least 6 characters long.",
        "err_pwd_current_wrong": "Current password is incorrect.",
        "sec_change_pwd": "Change password",
        "btn_change_pwd": "Update password",
        "msg_pwd_updated": "Password updated successfully.",
        "client_welcome": "Active session",
        "client_history_count": "{n} analysis(es) stored in SQL history",
        "btn_view_history": "View history",
        "btn_go_analyze": "New analysis (Call + Proposal)",
        "sec_company_data": "Applicant company details",
        "lbl_company_name": "Company / organization name",
        "lbl_nif": "Tax ID (NIF)",
        "lbl_sector": "Activity sector",
        "lbl_cae": "Primary NACE / CAE code",
        "lbl_contact_name": "Proposal lead name",
        "lbl_contact_email": "Contact email",
        "btn_register_client": "Save company and sign in",
        "btn_update_client": "Update company details",
        "err_required": "Please enter at least the Company Name and Tax ID (NIF).",
        "msg_profile_updated": "Company details updated in the SQL database.",
        # Analyze Proposal
        "an_eyebrow": "AI Document Analysis",
        "an_title": "Analyze Proposal Against Funding Call",
        "an_sub": "Upload the documents submitted in the INESC TEC RIAT workflow (PDF, DOCX, or TXT) or paste the text directly.",
        "ai_ready_badge": "Active engine: Generative AI (Gemini API) — multimodal analysis of PDF, DOCX, and text",
        "ai_fallback_badge": "Active engine: Local Fallback Mode — set GEMINI_API_KEY in .env for full semantic Gemini analysis",
        "btn_load_demo": "Load demonstration sample (COMPETE 2030 + BioPlast)",
        "demo_loaded_msg": "Demonstration sample loaded! Click 'Analyze Proposal with AI' below to run.",
        "lbl_analysis_title": "Analysis / project title",
        "card_prop_title": "1. Candidate Proposal / Application (Required)",
        "card_prop_sub": "Upload the proposal draft or paste the application text.",
        "lbl_prop_file": "Proposal file (PDF, DOCX, TXT)",
        "lbl_prop_text": "Or paste Proposal text",
        "card_call_title": "2. Funding Call / Tender Notice (Optional)",
        "card_call_sub": "Optional: when uploaded, call criteria related to the 16 Responsible Innovation (RIAT) Dimensions are analyzed first, followed by the remaining RIAT dimensions.",
        "lbl_call_file": "Funding Call file (PDF, DOCX, TXT)",
        "lbl_call_text": "Or paste Funding Call text",
        "lbl_phase": "Submission phase",
        "phase_pre": "Pre-Submission (Before submitting)",
        "phase_post": "Post-Submission (Already submitted / Resubmission)",
        "phase_pre_short": "Pre-Submission",
        "phase_post_short": "Post-Submission",
        "lbl_trl": "Technology Readiness Level (TRL 1-9)",
        "trl_weight_hint": "Active RIAT weighting for TRL {trl}: 1st 8 dimensions (D01-D08) = {w1}% | 2nd 8 dimensions (D09-D16) = {w2}% — {focus}",
        "trl_focus_low": "Lower TRL: higher weight on Anticipation, Reflection, Inclusion, Responsiveness, Transparency, Governance, Legal Compliance, and Ethics.",
        "trl_focus_mid": "Mid TRL: balanced weighting between the 1st 8 and 2nd 8 RIAT dimensions.",
        "trl_focus_high": "Higher TRL: higher weight on Environmental, Social, Economic, Technological, Organizational, Educational, Industrial, and Entrepreneurship.",
        "card_jury_title": "3. Jury Evaluation Report (Optional — Post-Submission)",
        "card_jury_sub": "Optional: upload the evaluation panel's feedback report to cross-analyze criticisms and generate a resubmission plan.",
        "lbl_jury_file": "Jury Evaluation Report file (PDF, DOCX, TXT)",
        "lbl_jury_text": "Or paste Jury Evaluation Report text",
        "lbl_phase_trl": "Phase / TRL Level",
        "riat_trl_breakdown": "TRL {trl} weighting: D01-D08 = {a1:.1f}% (weight {w1}%) | D09-D16 = {a2:.1f}% (weight {w2}%) | TRL-Weighted Avg = {wa:.1f}%",
        "jury_heading": "Jury Evaluation Report Analysis (Resubmission Plan)",
        "jury_point_lbl": "Jury criticism / remark:",
        "jury_root_lbl": "Root cause in proposal:",
        "jury_action_lbl": "Mandatory resubmission action:",
        "btn_admin_premium": "Premium",
        "premium_dialog_title": "RIATOTAI Consulting — Premium Top-Tier Report",
        "premium_intro": (
            "Monetizable consulting product of the RIATOTAI business plan. Generates an exhaustive Consulting Dossier "
            "with score uplift projection, TRL strategic diagnosis, deep dimension rewrite blueprint (with ready-to-insert "
            "proposal paragraphs), phased execution roadmap, and final approval readiness checklist."
        ),
        "btn_gen_premium": "Generate Premium Consulting Report (AI)",
        "btn_regen_premium": "Regenerate Premium Report",
        "btn_download_premium_pdf": "Export Premium Dossier (.pdf)",
        "btn_download_premium_json": "Export Dossier (.json)",
        "spinner_premium": "Generating exhaustive AI Premium Consulting Dossier (20-40s)...",
        "prem_score_now": "Current Score",
        "prem_score_proj": "Projected Score",
        "prem_score_gain": "Estimated Uplift",
        "prem_sec_verdict": "1. Executive Verdict & TRL Strategic Diagnosis",
        "prem_sec_positioning": "2. Competitive Positioning Strategy",
        "prem_sec_blueprint": "3. Deep RIAT Rewrite Blueprint (Ready-to-Insert Text)",
        "prem_sec_roadmap": "4. Phased Execution Roadmap",
        "prem_sec_checklist": "5. Final Approval Readiness Checklist",
        "prem_snippet_lbl": "Ready-to-insert proposal text:",
        "btn_run_analysis": "Analyze Proposal with AI",
        "err_missing_docs": "Please provide at least the Proposal / Application (file upload or pasted text). The Funding Call is optional.",
        "err_invalid_doc_title": "Document rejected by automatic validation",
        "err_invalid_proposal_default": "The document uploaded as a Proposal does not appear to be a grant proposal or project application.",
        "err_invalid_call_default": "The document uploaded as a Funding Call does not appear to be a funding call or tender notice.",
        "err_detected_type_lbl": "Detected document type:",
        "err_invalid_hint": "Please check your selected files and upload a valid project proposal (nothing was saved to history).",
        "spinner_analyzing": "Validating and analyzing submitted documents with AI (may take 15-30 seconds for large PDFs)...",
        # Reports & Result
        "res_eyebrow": "Analysis Result",
        "res_title": "Analysis Report and Improvement Recommendations",
        "rep_eyebrow": "Reports and SQL History",
        "rep_title": "Saved Reports History",
        "rep_sub": "Browse, search by code, or open any analysis report stored in the SQL database.",
        "rep_empty": "No analysis is currently selected. Choose a report from the history or run a new analysis.",
        "btn_go_reports": "View Reports",
        "btn_new_analysis": "New Analysis",
        "btn_download_pdf": "Export Report as PDF (.pdf)",
        "btn_download_json": "Export JSON (.json)",
        "btn_back": "Back",
        "level_high": "HIGH",
        "level_mid": "MEDIUM",
        "level_low": "LOW",
        "global_score": "estimated alignment",
        "level_prefix": "Level",
        "id_heading": "Analysis Identification",
        "lbl_code": "Code",
        "lbl_date": "Date",
        "lbl_call_name": "Funding Call",
        "lbl_funding_entity": "Funding authority",
        "lbl_documents": "Analyzed documents",
        "lbl_ai_engine": "Analysis engine",
        "ai_box_title": "RIATOTAI Executive Synthesis",
        "ai_box_note": "Automated decision-support analysis. Always verify legal eligibility directly against the official call notice.",
        "elig_heading": "Mandatory Responsible Innovation Requirements in the Call",
        "status_cumprido": "Compliant",
        "status_parcial": "Partial",
        "status_em_falta": "Missing",
        "crit_heading": "Funding Call Criteria Related to Responsible Innovation (RIAT)",
        "crit_related_riat": "Related RIAT dimensions:",
        "crit_evidence": "Evidence found:",
        "crit_gap": "Detected gap:",
        "riat_heading": "Evaluation of the 16 RIAT Dimensions (Responsible Innovation)",
        "riat_avg_lbl": "RIAT Average",
        "riat_benchmark": "Benchmark (75%)",
        "riat_details_heading": "Detailed Evidence and Gaps for the 16 RIAT Dimensions",
        "riat_details_sub_linked": "RIAT dimensions linked to funding call criteria",
        "riat_details_sub_other": "Remaining RIAT dimensions (not directly linked in the call)",
        "riat_tag_linked": "Linked to Call",
        "riat_tag_complementary": "Complementary RIAT",
        "btn_reset_chart": "Reset chart view",
        "mode_riat_only_no_call": "No funding call was uploaded. Evaluation was performed exclusively against the 16 RIAT Dimensions.",
        "mode_riat_only_no_criteria": "The uploaded funding call has no criteria directly related to the 16 Responsible Innovation (RIAT) Dimensions. Evaluation was performed against the 16 RIAT Dimensions.",
        "recs_heading": "Priority Improvement Plan",
        "prio_alta": "High",
        "prio_media": "Medium",
        "prio_baixa": "Low",
        "rec_section": "Project area / objective:",
        "rec_issue": "Identified gap:",
        "rec_suggestion": "Concrete improvement suggestion:",
        "strengths_heading": "Responsible Innovation Strengths",
        "risks_heading": "Responsible Innovation Weaknesses & Risks",
        "hist_title": "Saved Analysis History (SQL Database)",
        "hist_search_code": "Open report by code (e.g., ABCD-1234)",
        "btn_search_code": "Find code",
        "code_not_found": "Report code not found in the database.",
        "hist_filter_client": "Show only active client analyses",
        "hist_empty": "No saved analyses match the current filter.",
        "btn_open_report": "Open",
        "btn_delete_report": "Delete",
        # About
        "about_eyebrow": "About the project",
        "about_title": "About RIATOTAI",
        "about_sub": "AI-powered Responsible Innovation (RIAT) proposal optimization for the INESC TEC ecosystem.",
        "about_obj_title": "Objective & Responsible Innovation (RIAT) Scope",
        "about_obj_text": (
            "The INESC TEC RIAT questionnaire assesses candidate maturity in responsible innovation. "
            "RIATOTAI complements that process by directly analyzing the Candidate Proposal (required) "
            "and Funding Call Notice (optional) strictly through the lens of the 16 Responsible Innovation "
            "Dimensions (D01-D16), excluding superficial formatting or non-RIAT administrative criteria."
        ),
        "about_how_title": "How Multimodal AI Analysis & Validation Work",
        "about_how_text": (
            "Submitted documents (native PDF, DOCX, or text) are sent to the Gemini Developer API in "
            "structured JSON mode. In a mandatory Step 0, the AI verifies whether the files are genuinely "
            "a project proposal (and funding call, if provided), rejecting unrelated documents. When a call "
            "is uploaded, only Responsible Innovation criteria and mandatory RIAT requirements are retained, "
            "complemented by the remaining RIAT dimensions; without a call (or without RIAT criteria), all "
            "16 RIAT dimensions are evaluated directly."
        ),
        "about_riat_title": "Diagnosis, Improvement Plan & Executive PDF",
        "about_riat_text": (
            "Each analysis delivers an overall readiness score, a 16-axis radar chart (with a 75% benchmark), "
            "Responsible Innovation Strengths and Weaknesses, a substantive Priority Improvement Plan, and "
            "detailed evidence and gaps across all 16 dimensions — all exportable as a complete A4 vector PDF."
        ),
        "about_sql_title": "SQL History, AI Audit & Administrator Mode",
        "about_sql_text": (
            "Companies and full analysis histories are stored in SQLite (riatotai_analyzer.db) to track "
            "progress across proposal iterations. Administrator Mode (accessible via the Client Area) "
            "provides full client CRUD management, global access to all simulations, and a Technical AI "
            "Audit Report ('Behind the Scenes') explaining step-by-step how the model reached its results."
        ),
        "footer_text": "AI grant proposal and tender analysis tool. Copyright (c) RIATOTAI 2026",
        "contact_line": "RIATOTAI Contacts: Phone: 222 333 444 | Email: contacto@riatotai.com",
        "about_contact_title": "Contacts & Consulting Services",
        "about_contact_text": (
            "Need specialist support to strengthen your proposal's Responsible Innovation maturity or "
            "commission the RIATOTAI Premium Consulting Dossier? Reach our team directly:"
        ),
        "cta_eyebrow": "RIATOTAI CONSULTING — SPECIALIST SERVICE",
        "cta_title": "Want to maximize your proposal's approval odds?",
        "cta_desc": (
            "Hire RIATOTAI Consulting and receive the exhaustive Premium Dossier: deep dimension-by-dimension "
            "diagnosis, ready-to-insert proposal paragraphs, TRL positioning strategy, phased execution roadmap, "
            "and dedicated specialist guidance."
        ),
        "btn_hire_consulting": "Hire RIATOTAI Consulting",
        "cta_dialog_sub": "Our consulting service upgrades this report into a complete Premium Dossier designed to maximize proposal approval.",
        "cta_dialog_includes": [
            "Score uplift projection and TRL-tailored strategic diagnosis",
            "Deep dimension-by-dimension rewrite blueprint with ready-to-insert text",
            "Phased execution roadmap (Pre-Submission or Resubmission) and final checklist",
            "Dedicated review session with a RIATOTAI consultant",
        ],
        "cta_dialog_notes_lbl": "Notes or submission deadline (optional)",
        "cta_dialog_notes_ph": "E.g.: Call deadline on the 30th, focus on D09-D16...",
        "cta_btn_confirm": "Submit Consulting Request",
        "cta_confirmed_msg": "Consulting request registered for report {code}! The RIATOTAI team has received your request and will reach out shortly via {email} or phone {phone}.",
        "cta_confirmed_email_sent": "Email notification automatically sent to the consulting team.",
        "admin_kpi_consulting": "Consulting Requests",
        "admin_cons_title": "Incoming Consulting Requests (Clients)",
        "admin_cons_empty": "No consulting requests have been submitted by clients yet.",
        "admin_cons_pending": "PENDING",
        "admin_cons_done": "COMPLETED",
        "btn_mark_done": "Complete",
        "btn_reopen": "Reopen",
        # Admin Mode
        "nav_admin": "Admin",
        "admin_eyebrow": "Admin Mode — AI Audit",
        "admin_title": "Administration Panel & Behind-the-Scenes Explanation",
        "admin_sub": "Access every simulation across all clients and inspect the technical audit report explaining step-by-step how the AI reached its results.",
        "admin_login_title": "Administrator Access",
        "admin_login_desc": "Enter the administrator password to access all client simulations and AI audit reports. (Academic default: riatotai-admin, configurable via ADMIN_PASSWORD in .env)",
        "admin_pwd_lbl": "Administrator password",
        "btn_admin_login": "Sign in to Admin Mode",
        "btn_admin_logout": "Exit Admin Mode",
        "admin_pwd_err": "Incorrect password.",
        "admin_active_pill": "Admin Mode active",
        "admin_kpi_companies": "Registered companies",
        "admin_kpi_analyses": "Total simulations",
        "admin_kpi_avg": "Global average",
        "admin_kpi_gemini": "Via Gemini API",
        "admin_all_sims": "All Simulations Across All Clients",
        "admin_filter_company": "Filter by company",
        "admin_all_companies": "All companies",
        "admin_search_lbl": "Search by code or title",
        "btn_admin_audit": "Audit",
        "admin_audit_heading": "Technical AI Audit Report (Behind the Scenes)",
        "btn_download_audit_pdf": "Export Technical Audit (.pdf)",
        "btn_download_audit_json": "Export Technical Trace (.json)",
        "admin_sec_telemetry": "1. Technical Execution Parameters & Telemetry",
        "admin_sec_pipeline": "2. Step-by-Step Decision Pipeline",
        "admin_sec_drivers": "3. Key Score Drivers (Strongest vs. Weakest Dimensions)",
        "admin_sec_prompt": "4. Exact Prompt Instructions & Raw JSON",
        "admin_exp_prompt": "View exact prompt / instructions sent to the AI model",
        "admin_exp_raw": "View raw JSON returned by the analysis",
        "admin_select_hint": "Click 'Audit' on any simulation above to generate the detailed behind-the-scenes explanation.",
        "admin_clients_eyebrow": "Admin Mode — Client Management",
        "admin_clients_title": "Registered Clients Management (CRUD)",
        "admin_clients_sub": "Create, search, edit, or delete applicant companies stored in the SQL database.",
        "admin_clients_new_title": "Register new client",
        "admin_clients_list_title": "Registered clients in database",
        "admin_clients_search": "Search by name, Tax ID (NIF), or sector",
        "admin_clients_edit_title": "Edit client details",
        "btn_edit": "Edit",
        "btn_cancel": "Cancel",
        "btn_save_changes": "Save changes",
        "btn_create_client": "Create client",
        "msg_client_created": "New client created in SQL database.",
        "msg_client_deleted": "Client and associated simulations deleted.",
        "admin_clients_empty": "No clients found.",
        "admin_sims_count": "{n} simulation(s)",
    },
}

# --- ESTADO DA SESSÃO ---
_DEFAULTS = {
    "page": "home",
    "theme": "light",
    "lang": "PT",
    "active_company_id": None,
    "current_analysis_code": None,
    "demo_loaded": False,
    "is_admin": False,
    "admin_audit_code": None,
    "admin_edit_company_id": None,
}
for _k, _v in _DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


def _set_theme(new_theme: str) -> None:
    st.session_state.theme = new_theme


def _set_lang(new_lang: str) -> None:
    st.session_state.lang = new_lang


def _set_page(new_page: str) -> None:
    st.session_state.page = new_page


def _logout_client() -> None:
    st.session_state.active_company_id = None
    st.session_state.current_analysis_code = None
    st.session_state.demo_loaded = False
    if st.session_state.page in ("analyze", "reports", "result"):
        st.session_state.page = "client"


def _logout_admin() -> None:
    st.session_state.is_admin = False
    st.session_state.admin_audit_code = None
    st.session_state.admin_edit_company_id = None
    st.session_state.current_analysis_code = None
    st.session_state.page = "home"


def _load_logo_data_uri(logo_path: Path) -> str:
    encoded = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _inject_styles(theme: str) -> None:
    is_dark = theme == "dark"
    if is_dark:
        palette_vars = """
  --primary: #008bbe;
  --primary-dark: #3ab4e6;
  --primary-light: #6fd0f2;
  --primary-soft: rgba(0, 139, 190, 0.22);
  --brand-blue: #3ab4e6;
  --navy: #002d46;
  --ink: #f0f6fc;
  --text: #e2ecf5;
  --muted: #b0c4d8;
  --border: #2c4a66;
  --bg: #0b1520;
  --surface: #122232;
  --surface-alt: #162a3e;
  --ok-bg: rgba(25, 135, 84, 0.24);
  --ok-fg: #6ee7b7;
  --warn-bg: rgba(230, 167, 0, 0.24);
  --warn-fg: #ffd166;
  --err-bg: rgba(220, 53, 69, 0.24);
  --err-fg: #ff8a95;
  --shadow: 0 8px 26px rgba(0, 0, 0, 0.42);
"""
        theme_overrides = """
/* Garante que TODAS as bordas nativas do Streamlit (st.container(border=True), forms, expanders, tabs, alerts) ficam visíveis no modo escuro */
.stApp [data-testid="stVerticalBlockBorderWrapper"],
.stApp [data-testid="stVerticalBlockBorderWrapper"] > div,
.stApp [data-testid="stForm"],
.stApp [data-testid="stExpander"] > details {
  background-color: var(--surface) !important;
  border-color: var(--border) !important;
}
.stApp [data-testid="stVerticalBlock"],
.stApp [data-testid="stHorizontalBlock"],
.stApp [data-testid="stLayoutWrapper"],
.stApp [data-testid="stElementContainer"],
.stApp [data-testid="stAlert"],
.stApp hr {
  border-color: var(--border) !important;
}
.stApp [data-testid="stAlert"], .stApp [data-testid="stAlert"] > div, .stApp [role="alert"] {
  background-color: var(--surface-alt) !important; border-color: var(--border) !important; color: var(--ink) !important;
}
.stApp [data-testid="stAlert"] { border: 1px solid var(--border) !important; border-radius: 10px !important; }
.stApp [data-testid="stAlert"] p, .stApp [data-testid="stAlert"] div { color: var(--ink) !important; }
.stApp p, .stApp li, .stApp label, .stApp [data-testid="stWidgetLabel"] p { color: var(--text) !important; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { color: var(--muted) !important; }
.stApp [data-baseweb="input"], .stApp [data-baseweb="input"] > div, .stApp [data-baseweb="base-input"], .stApp [data-baseweb="base-input"] > div,
.stApp [data-baseweb="textarea"], .stApp [data-baseweb="textarea"] > div, .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="select"] > div > div {
  background-color: var(--surface-alt) !important; border-color: var(--border) !important; color: var(--ink) !important;
}
.stApp input, .stApp textarea {
  background-color: var(--surface-alt) !important; color: var(--ink) !important; -webkit-text-fill-color: var(--ink) !important; caret-color: var(--ink) !important;
}
.stApp input:disabled, .stApp textarea:disabled {
  background-color: var(--surface) !important; color: var(--muted) !important; -webkit-text-fill-color: var(--muted) !important; opacity: 1 !important;
}
.stApp input::placeholder, .stApp textarea::placeholder { color: var(--muted) !important; -webkit-text-fill-color: var(--muted) !important; }
.stApp [data-baseweb="select"] span, .stApp [data-baseweb="select"] div { color: var(--ink) !important; }
.stApp [data-baseweb="select"] svg { fill: var(--ink) !important; }
[data-baseweb="popover"], [data-baseweb="popover"] > div, [role="listbox"], [role="option"] {
  background-color: var(--surface) !important; color: var(--ink) !important; border-color: var(--border) !important;
}
[role="option"]:hover { background-color: var(--surface-alt) !important; }
.stApp [data-testid="stFileUploaderDropzone"] { background-color: var(--surface-alt) !important; border: 1px dashed var(--border) !important; color: var(--ink) !important; }
.stApp [data-testid="stFileUploaderDropzone"] small, .stApp [data-testid="stFileUploaderDropzone"] span { color: var(--muted) !important; }
.stApp [data-testid="stFileUploaderDropzone"] button { background-color: var(--surface) !important; color: var(--ink) !important; border: 1px solid var(--border) !important; }
.stApp [data-testid="stFileUploaderFile"], .stApp [data-testid="stFileUploaderFile"] > div {
  background-color: var(--surface) !important; border-color: var(--border) !important; color: var(--ink) !important;
}
.stApp [data-testid="stFileUploaderFile"] small { color: var(--muted) !important; }
.stApp [data-testid="stFileUploaderFile"] svg, .stApp [data-baseweb="input"] button svg { fill: var(--ink) !important; color: var(--ink) !important; }
.stApp [data-testid="stSpinner"] p, .stApp [data-testid="stSpinner"] div { color: var(--ink) !important; }
.stApp [data-testid="stExpander"] { background: var(--surface-alt) !important; border: 1px solid var(--border) !important; border-radius: 10px !important; }
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary p, .stApp [data-testid="stExpander"] svg { color: var(--ink) !important; fill: var(--ink) !important; }
.stApp [data-testid="stTabs"] button, .stApp [data-testid="stTabs"] button p { color: var(--muted) !important; font-weight: 600 !important; }
.stApp [data-testid="stTabs"] button[aria-selected="true"], .stApp [data-testid="stTabs"] button[aria-selected="true"] p { color: var(--primary-light) !important; }
.stApp [data-baseweb="tab-highlight"] { background-color: var(--primary-light) !important; }
.stApp [data-baseweb="tab-border"] { background-color: var(--border) !important; }
.stApp [data-testid="stCheckbox"] label, .stApp [data-testid="stCheckbox"] p { color: var(--text) !important; }
.stApp pre, .stApp code, .stApp [data-testid="stCodeBlock"] { background-color: var(--surface-alt) !important; color: var(--ink) !important; border: 1px solid var(--border) !important; border-radius: 5px; }
.stApp [data-testid="stJson"] { background-color: var(--surface-alt) !important; border: 1px solid var(--border) !important; border-radius: 8px; padding: 8px; }
[data-testid="stDialog"] [role="dialog"] { background-color: var(--surface) !important; color: var(--ink) !important; border: 1px solid var(--border) !important; }
[data-testid="stDialog"] [role="dialog"] p, [data-testid="stDialog"] [role="dialog"] h1, [data-testid="stDialog"] [role="dialog"] h2,
[data-testid="stDialog"] [role="dialog"] h3, [data-testid="stDialog"] [role="dialog"] h4, [data-testid="stDialog"] [role="dialog"] span,
[data-testid="stDialog"] [role="dialog"] strong, [data-testid="stDialog"] [role="dialog"] dd { color: var(--ink) !important; }
[data-testid="stDialog"] [role="dialog"] dt, [data-testid="stDialog"] [role="dialog"] [data-testid="stCaptionContainer"] p { color: var(--muted) !important; }
[data-testid="stDialog"] button[aria-label="Close"] svg { fill: var(--ink) !important; color: var(--ink) !important; }
[data-testid="stDialog"] [data-testid="stExpander"] { background: var(--surface-alt) !important; border: 1px solid var(--border) !important; border-radius: 10px !important; }
[data-testid="stDialog"] [data-testid="stExpander"] summary, [data-testid="stDialog"] [data-testid="stExpander"] summary p, [data-testid="stDialog"] [data-testid="stExpander"] svg { color: var(--ink) !important; fill: var(--ink) !important; }
[data-testid="stDialog"] pre, [data-testid="stDialog"] code, [data-testid="stDialog"] [data-testid="stJson"] { background-color: var(--surface-alt) !important; color: var(--ink) !important; border: 1px solid var(--border) !important; }
[data-testid="stDialog"] [data-testid="stDownloadButton"] button { background-color: var(--surface-alt) !important; color: var(--ink) !important; border: 1.5px solid var(--border) !important; }
[data-testid="stDialog"] [data-testid="stDownloadButton"] button p { color: var(--ink) !important; }
.site-footer { border: 1px solid var(--border) !important; }
"""
    else:
        palette_vars = """
  --primary: #008bbe;
  --primary-dark: #006f98;
  --primary-light: #5ec4ea;
  --primary-soft: #e6f5fb;
  --brand-blue: #006894;
  --navy: #002d46;
  --ink: #0d141c;
  --text: #212529;
  --muted: #55606b;
  --border: #d0d7de;
  --bg: #f8f9fa;
  --surface: #ffffff;
  --surface-alt: #f4f7fa;
  --ok-bg: #d6f2e3;
  --ok-fg: #0f5132;
  --warn-bg: #fff5d6;
  --warn-fg: #9a6b00;
  --err-bg: #fde8ea;
  --err-fg: #dc3545;
  --shadow: 0 6px 24px rgba(0, 45, 70, 0.08);
"""
        theme_overrides = """
.stApp p, .stApp li, .stApp label, .stApp [data-testid="stWidgetLabel"] p { color: var(--ink) !important; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { color: var(--muted) !important; }
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="textarea"], .stApp [data-baseweb="select"] > div {
  background-color: var(--surface) !important; border: 1px solid var(--border) !important; color: var(--ink) !important;
}
.stApp input, .stApp textarea, .stApp [data-baseweb="select"] span, .stApp [data-baseweb="select"] div { color: var(--ink) !important; }
.stApp [data-baseweb="select"] svg { fill: var(--ink) !important; }
[data-baseweb="popover"], [role="listbox"], [role="option"] { background-color: var(--surface) !important; color: var(--ink) !important; }
.stApp [data-testid="stFileUploaderDropzone"] { background-color: var(--surface-alt) !important; border: 1px dashed var(--border) !important; color: var(--ink) !important; }
.stApp [data-testid="stExpander"] { background: var(--surface) !important; border-color: var(--border) !important; }
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary p { color: var(--ink) !important; }
.stApp [data-testid="stTabs"] button, .stApp [data-testid="stTabs"] button p { color: #3d4852 !important; font-weight: 600 !important; }
.stApp [data-testid="stTabs"] button[aria-selected="true"], .stApp [data-testid="stTabs"] button[aria-selected="true"] p { color: var(--primary-dark) !important; }
.stApp [data-baseweb="tab-highlight"] { background-color: var(--primary) !important; }
"""

    st.markdown(
        f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root {{
{palette_vars}
  --success: #198754;
  --warning: #e6a700;
  --danger: #dc3545;
  --radius: 14px;
}}
.stApp {{ background: var(--bg); font-family: 'Inter', system-ui, sans-serif; color: var(--text); }}
header[data-testid="stHeader"], [data-testid="stDecoration"] {{ display: none !important; height: 0 !important; }}
.block-container {{ max-width: 1180px; padding-top: 1.15rem; padding-bottom: 2.5rem; }}
h1, h2, h3, h4 {{ font-family: 'Space Grotesk', 'Inter', sans-serif !important; color: var(--ink); }}
{theme_overrides}
.brand {{ display: inline-flex; align-items: center; gap: 12px; }}
.brand-logo {{ height: 40px; width: auto; }}
.brand-text {{ font-family: 'Space Grotesk', 'Inter', sans-serif; font-weight: 700; font-size: 1.58rem; color: var(--brand-blue); letter-spacing: 0.04em; line-height: 1; }}
.session-bar {{ display: flex; align-items: center; padding: 2px; margin: 4px 0 8px 0; }}
.client-status-pill {{ display: inline-block; font-size: 0.82rem; font-weight: 600; color: var(--primary-dark); background: var(--primary-soft); border: 1px solid rgba(0,139,190,0.25); padding: 5px 14px; border-radius: 99px; }}
.site-hero {{ background: radial-gradient(circle at 85% 20%, rgba(94,196,234,0.25), transparent 45%), linear-gradient(135deg, #002d46 0%, #00456b 100%); color: #fff; border-radius: 18px; padding: 38px 40px; margin-top: 0.5rem; margin-bottom: 1.5rem; box-shadow: var(--shadow); }}
.hero-inner {{ display: grid; grid-template-columns: 1.45fr 0.75fr; gap: 36px; align-items: center; }}
.hero-tag {{ display: inline-block; font-size: 0.76rem; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: var(--primary-light); border: 1px solid rgba(94,196,234,0.4); padding: 4px 12px; border-radius: 99px; margin-bottom: 14px; }}
.site-hero h1 {{ color: #fff !important; font-size: clamp(1.75rem, 3.3vw, 2.55rem); line-height: 1.18; margin: 0 0 12px 0; }}
.site-hero h1 span {{ color: var(--primary-light); }}
.site-hero p {{ font-size: 1rem; color: rgba(255,255,255,0.85) !important; margin: 0; max-width: 640px; }}
.hero-visual {{ display: flex; justify-content: center; align-items: center; }}
.hero-visual img {{ height: 165px; width: auto; filter: drop-shadow(0 0 28px rgba(94,196,234,0.48)); animation: glow 4s ease-in-out infinite; }}
@keyframes glow {{ 50% {{ filter: drop-shadow(0 0 46px rgba(94,196,234,0.82)); transform: translateY(-5px); }} }}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stForm"] {{ background: var(--surface); border: 1px solid var(--border) !important; border-radius: var(--radius) !important; box-shadow: var(--shadow); padding: 1.15rem 1.35rem; }}
.eyebrow {{ font-size: 0.78rem; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: var(--primary-dark); margin-bottom: 4px; }}
.section-title {{ font-family: 'Space Grotesk', 'Inter', sans-serif; font-size: 1.5rem; font-weight: 700; color: var(--ink); margin: 0 0 6px 0; }}
.section-head-inline {{ margin-bottom: 1rem; }}
.form-section-title {{ font-family: 'Space Grotesk', 'Inter', sans-serif; font-weight: 600; font-size: 1.03rem; color: var(--primary-dark); border-bottom: 1px solid var(--border); padding-bottom: 8px; margin: 4px 0 12px 0; }}
.muted {{ color: var(--muted) !important; }}
.small {{ font-size: 0.875rem; }}
.benefit-list {{ display: flex; flex-direction: column; gap: 10px; }}
.benefit-item {{ background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--primary); border-radius: 10px; padding: 12px 16px; }}
.benefit-item strong {{ display: block; color: var(--ink); font-size: 0.96rem; margin-bottom: 2px; }}
.benefit-item span {{ font-size: 0.86rem; color: var(--muted); }}
.steps-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-auto-rows: 1fr; gap: 14px; margin-top: 0.5rem; }}
.step-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; box-shadow: var(--shadow); display: flex; flex-direction: column; height: 100%; box-sizing: border-box; }}
.step-badge {{ display: inline-block; align-self: flex-start; font-family: 'Space Grotesk', 'Inter', sans-serif; font-weight: 700; font-size: 0.82rem; color: #fff; background: var(--primary); padding: 4px 10px; border-radius: 8px; margin-bottom: 10px; }}
.step-card h4 {{ margin: 0 0 6px 0; font-size: 1.04rem; }}
.step-card p {{ margin: 0; font-size: 0.88rem; color: var(--muted); flex: 1; }}
.riat-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-auto-rows: 1fr; gap: 14px; margin-top: 0.75rem; }}
.riat-dim-card {{ background: var(--surface); border: 1px solid var(--border); border-top: 3px solid var(--primary); border-radius: 12px; padding: 16px 16px 14px; box-shadow: var(--shadow); display: flex; flex-direction: column; height: 100%; box-sizing: border-box; }}
.riat-dim-code {{ display: inline-block; align-self: flex-start; font-family: 'Space Grotesk', 'Inter', sans-serif; font-size: 0.72rem; font-weight: 700; color: var(--primary-dark); background: var(--primary-soft); padding: 2px 8px; border-radius: 6px; margin-bottom: 8px; }}
.riat-dim-card h4 {{ margin: 0 0 6px 0; font-size: 0.96rem; line-height: 1.25; }}
.riat-dim-card p {{ margin: 0; font-size: 0.83rem; color: var(--muted); line-height: 1.42; flex: 1; }}
@media (max-width: 1024px) {{ .steps-grid, .riat-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (max-width: 600px) {{ .steps-grid, .riat-grid {{ grid-template-columns: 1fr; }} }}
.client-banner {{ background: linear-gradient(135deg, #002d46 0%, #00456b 100%); color: #fff; border-radius: var(--radius); padding: 20px 24px; margin-bottom: 1rem; }}
.client-banner h3 {{ color: #fff !important; margin: 0 0 6px 0; }}
.client-banner p {{ color: rgba(255,255,255,0.85) !important; margin: 0; font-size: 0.92rem; }}
.card-box {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 24px 26px; box-shadow: var(--shadow); height: 100%; }}
.score-card {{ text-align: center; }}
.score-ring {{ width: 190px; height: 190px; margin: 4px auto 12px; display: block; }}
.level-badge {{ display: inline-block; padding: 6px 18px; border-radius: 99px; font-weight: 700; color: #fff; font-size: 0.9rem; font-family: 'Space Grotesk', 'Inter', sans-serif; }}
.kv {{ display: grid; grid-template-columns: auto 1fr; gap: 7px 20px; font-size: 0.91rem; margin: 0; }}
.kv dt {{ color: var(--muted); font-weight: 500; }}
.kv dd {{ margin: 0; font-weight: 600; color: var(--ink); }}
.ai-box {{ background: linear-gradient(135deg, #002d46, #00456b); color: #fff; border-radius: var(--radius); padding: 26px 30px; box-shadow: var(--shadow); margin: 1.25rem 0; }}
.ai-box h3 {{ color: #fff !important; display: flex; align-items: center; gap: 10px; margin: 0 0 12px 0; font-size: 1.2rem; }}
.ai-box h3 img {{ height: 28px; width: auto; }}
.ai-box p {{ color: rgba(255,255,255,0.92) !important; margin: 0 0 10px 0; font-size: 0.95rem; }}
.ai-box .ai-note {{ font-size: 0.78rem; color: rgba(255,255,255,0.65) !important; margin: 4px 0 0 0; }}
.elig-list {{ list-style: none; padding: 0; margin: 0; }}
.elig-list li {{ display: flex; gap: 12px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid var(--border); font-size: 0.9rem; }}
.elig-list li:last-child {{ border-bottom: 0; }}
.status-pill {{ flex-shrink: 0; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; padding: 3px 10px; border-radius: 6px; letter-spacing: 0.04em; }}
.st-ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
.st-warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
.st-err {{ background: var(--err-bg); color: var(--err-fg); }}
.bar-row {{ display: grid; grid-template-columns: 185px 1fr 48px; gap: 10px; align-items: center; font-size: 0.87rem; margin-bottom: 10px; }}
.bar-name {{ font-weight: 600; color: var(--ink); }}
.bar-track {{ height: 10px; background: var(--surface-alt); border-radius: 99px; overflow: hidden; border: 1px solid var(--border); }}
.bar-fill {{ height: 100%; border-radius: 99px; }}
.bar-val {{ font-weight: 700; text-align: right; color: var(--ink); }}
.strength-item {{ padding: 10px 14px; border-left: 3px solid var(--success); background: var(--ok-bg); border-radius: 0 8px 8px 0; margin-bottom: 8px; font-size: 0.89rem; color: var(--ink); }}
.risk-item {{ padding: 10px 14px; border-left: 3px solid var(--danger); background: var(--err-bg); border-radius: 0 8px 8px 0; margin-bottom: 8px; font-size: 0.89rem; color: var(--ink); }}
.engine-banner-ok {{ padding: 12px 16px; border-radius: 10px; border: 1px solid var(--success); border-left: 5px solid var(--success); background: var(--ok-bg); color: var(--ok-fg); font-weight: 600; font-size: 0.92rem; margin-bottom: 14px; }}
.engine-banner-info {{ padding: 12px 16px; border-radius: 10px; border: 1px solid var(--primary); border-left: 5px solid var(--primary); background: var(--primary-soft); color: var(--primary-dark); font-weight: 600; font-size: 0.92rem; margin-bottom: 14px; }}
.site-footer {{ background: #0d141c; color: rgba(255,255,255,0.75); border-radius: 14px; padding: 24px 30px; margin-top: 2.25rem; font-size: 0.86rem; }}
.footer-inner {{ display: flex; justify-content: space-between; align-items: center; gap: 20px; flex-wrap: wrap; }}
.footer-brand {{ display: flex; align-items: center; gap: 12px; }}
.footer-brand img {{ height: 34px; width: auto; }}
.footer-brand strong {{ display: block; color: #fff; font-family: 'Space Grotesk', 'Inter', sans-serif; letter-spacing: 0.04em; }}
.footer-brand span {{ font-size: 0.8rem; color: rgba(255,255,255,0.65); }}
.site-footer p {{ margin: 0; color: rgba(255,255,255,0.7) !important; }}
[data-testid="stFormSubmitButton"], [data-testid="stFormSubmitButton"] > div {{ display: flex !important; justify-content: flex-end !important; width: 100% !important; }}
button[kind="primary"], [data-testid="stFormSubmitButton"] button {{ background: var(--primary) !important; border: 2px solid var(--primary) !important; color: #fff !important; font-family: 'Inter', sans-serif !important; font-weight: 600 !important; border-radius: 10px !important; }}
button[kind="primary"] p, button[kind="primary"] span, [data-testid="stFormSubmitButton"] button p {{ color: #fff !important; }}
button[kind="primary"]:hover, [data-testid="stFormSubmitButton"] button:hover {{ background: #006894 !important; border-color: #006894 !important; }}
button[kind="secondary"], [data-testid="stDownloadButton"] button {{ border-radius: 10px !important; border: 1.5px solid var(--border) !important; font-weight: 600 !important; color: var(--ink) !important; background: var(--surface) !important; }}
button[kind="secondary"] p, [data-testid="stDownloadButton"] button p {{ color: var(--ink) !important; }}
button[kind="secondary"]:hover, [data-testid="stDownloadButton"] button:hover {{ border-color: var(--primary) !important; background: var(--primary-soft) !important; color: var(--primary-dark) !important; }}
@media (max-width: 820px) {{ .hero-inner {{ grid-template-columns: 1fr; }} .hero-visual img {{ height: 110px; }} }}
</style>
""",
        unsafe_allow_html=True,
    )


def _render_navbar(
    logo_blue_uri: str,
    active_company: dict[str, Any] | None,
    page: str,
    lang: str,
    theme: str,
    t: dict[str, Any],
) -> None:
    with st.container(border=True):
        c_brand, c_tl, c_td, c_pt, c_en = st.columns([4.8, 0.95, 0.95, 0.65, 0.65], gap="small", vertical_alignment="center")
        with c_brand:
            st.markdown(
                f'<div class="brand"><img src="{logo_blue_uri}" alt="RIATOTAI" class="brand-logo" /><span class="brand-text">RIATOTAI</span></div>',
                unsafe_allow_html=True,
            )
        with c_tl:
            st.button(t["theme_light"], key="btn_theme_light", type="primary" if theme == "light" else "secondary", width="stretch", on_click=_set_theme, args=("light",))
        with c_td:
            st.button(t["theme_dark"], key="btn_theme_dark", type="primary" if theme == "dark" else "secondary", width="stretch", on_click=_set_theme, args=("dark",))
        with c_pt:
            st.button("PT", key="btn_lang_pt", type="primary" if lang == "PT" else "secondary", width="stretch", on_click=_set_lang, args=("PT",))
        with c_en:
            st.button("EN", key="btn_lang_en", type="primary" if lang == "EN" else "secondary", width="stretch", on_click=_set_lang, args=("EN",))

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        if st.session_state.is_admin:
            nav_items = [
                ("admin", t["nav_home"]),
                ("admin_clients", t["nav_client"]),
            ]
        elif active_company is not None:
            nav_items = [
                ("home", t["nav_home"]),
                ("client", t["nav_client"]),
                ("analyze", t["nav_analyze"]),
                ("reports", t["nav_reports"]),
                ("about", t["nav_about"]),
            ]
        else:
            nav_items = [
                ("home", t["nav_home"]),
                ("client", t["nav_client"]),
                ("about", t["nav_about"]),
            ]
        for col, (p_key, p_label) in zip(st.columns(len(nav_items), gap="small"), nav_items):
            with col:
                is_active = (
                    (page == p_key)
                    or (page == "result" and p_key == ("admin" if st.session_state.is_admin else "reports"))
                )
                st.button(p_label, key=f"nav_{p_key}", type="primary" if is_active else "secondary", width="stretch", on_click=_set_page, args=(p_key,))


def _render_session_bar(active_company: dict[str, Any] | None, t: dict[str, Any]) -> None:
    if st.session_state.is_admin:
        c_pill, c_out = st.columns([4.8, 1.2], gap="small", vertical_alignment="center")
        with c_pill:
            st.markdown(
                f'<div class="session-bar"><span class="client-status-pill" '
                f'style="background:var(--warn-bg); color:var(--warn-fg); border-color:rgba(230,167,0,0.45);">'
                f'{html.escape(t["admin_active_pill"])}</span></div>',
                unsafe_allow_html=True,
            )
        with c_out:
            st.button(t["btn_logout"], key="btn_terminate_admin_session", type="secondary", width="stretch", on_click=_logout_admin)
        return
    if active_company is not None:
        pill = f"{t['active_client_lbl']}: {html.escape(active_company['name'])} (NIF {html.escape(active_company['nif'])})"
        c_pill, c_out = st.columns([4.8, 1.2], gap="small", vertical_alignment="center")
        with c_pill:
            st.markdown(f'<div class="session-bar"><span class="client-status-pill">{pill}</span></div>', unsafe_allow_html=True)
        with c_out:
            st.button(t["btn_logout"], key="btn_terminate_session", type="secondary", width="stretch", on_click=_logout_client)
    else:
        st.markdown(f'<div class="session-bar"><span class="client-status-pill">{html.escape(t["no_client_lbl"])}</span></div>', unsafe_allow_html=True)


def _render_home_page(logo_light_uri: str, t: dict[str, Any]) -> None:
    st.markdown(
        f"""
<section class="site-hero">
<div class="hero-inner">
<div>
<span class="hero-tag">{t["hero_tag"]}</span>
<h1>{t["hero_title_lead"]}<span>{t["hero_title_accent"]}</span>{t["hero_title_tail"]}</h1>
<p>{t["hero_desc"]}</p>
</div>
<div class="hero-visual"><img src="{logo_light_uri}" alt="RIATOTAI" /></div>
</div>
</section>
""",
        unsafe_allow_html=True,
    )

    s_left, s_right = st.columns([1.05, 1], gap="large")
    with s_left:
        with st.container(border=True):
            st.markdown(
                f'<div class="eyebrow">{t["home_what_eyebrow"]}</div><h2 class="section-title">{t["home_what_title"]}</h2>'
                f'<p>{t["home_what_p1"]}</p><p>{t["home_what_p2"]}</p><p>{t["home_what_p3"]}</p>',
                unsafe_allow_html=True,
            )
    with s_right:
        items = "".join(
            f'<div class="benefit-item"><strong>{html.escape(title)}</strong><span>{html.escape(desc)}</span></div>'
            for title, desc in t["home_benefits"]
        )
        st.markdown(f'<div class="benefit-list">{items}</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown(f'<div class="eyebrow">{t["home_how_eyebrow"]}</div><h2 class="section-title">{t["home_how_title"]}</h2>', unsafe_allow_html=True)
    steps_html = "".join(
        f'<div class="step-card"><span class="step-badge">{num}</span><h4>{html.escape(title)}</h4><p>{html.escape(desc)}</p></div>'
        for num, title, desc in t["home_steps"]
    )
    st.markdown(f'<div class="steps-grid">{steps_html}</div>', unsafe_allow_html=True)

    st.write("")
    st.write("")
    st.markdown(
        f'<div class="eyebrow">{t["home_dims_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["home_dims_title"]}</h2>'
        f'<p class="muted">{t["home_dims_sub"]}</p>',
        unsafe_allow_html=True,
    )
    dims_html = "".join(
        f'<div class="riat-dim-card"><span class="riat-dim-code">{html.escape(code)}</span>'
        f'<h4>{html.escape(title)}</h4><p>{html.escape(desc)}</p></div>'
        for code, title, desc in t["home_dims_cards"]
    )
    st.markdown(f'<div class="riat-grid">{dims_html}</div>', unsafe_allow_html=True)


def _sector_selectbox(label: str, lang: str, current_val: str, key: str) -> str:
    """Seletor pesquisável dos 21 setores oficiais CAE-Rev.3 de Portugal (preserva valores antigos)."""
    opts = backend.get_sector_options(lang)
    idx = backend.find_sector_option_index(opts, current_val)
    if current_val.strip() and idx == 0:
        opts = opts + [current_val.strip()]
        idx = len(opts) - 1
    chosen = st.selectbox(label, opts, index=idx, key=key)
    return backend.normalize_sector_selection(chosen)


def _cae_selectbox(label: str, lang: str, current_val: str, key: str) -> str:
    """Seletor pesquisável de códigos CAE-Rev.3 (5 dígitos) de Portugal (preserva valores antigos)."""
    opts = backend.get_cae_options(lang)
    idx = backend.find_cae_option_index(opts, current_val)
    if current_val.strip() and idx == 0:
        opts = opts + [current_val.strip()]
        idx = len(opts) - 1
    chosen = st.selectbox(label, opts, index=idx, key=key)
    return backend.extract_cae_code(chosen)


def _render_client_page(t: dict[str, Any], active_company: dict[str, Any] | None) -> None:
    lang = st.session_state.lang
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["client_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["client_title"]}</h2><p class="muted">{t["client_sub"]}</p></div>',
        unsafe_allow_html=True,
    )

    if active_company is not None:
        history = backend.list_analyses(active_company["id"])
        st.markdown(
            f"""
<div class="client-banner">
<h3>{html.escape(active_company["name"])} (NIF {html.escape(active_company["nif"])})</h3>
<p>{t["client_welcome"]} | {html.escape(active_company["sector"] or "N/D")} | CAE {html.escape(active_company["cae"] or "N/D")} | {t["client_history_count"].format(n=len(history))}</p>
</div>
""",
            unsafe_allow_html=True,
        )
        a1, a2, _ = st.columns([1.4, 1.1, 2.5], gap="small")
        with a1:
            st.button(t["btn_go_analyze"], key="btn_client_go_analyze", type="primary", width="stretch", on_click=_set_page, args=("analyze",))
        with a2:
            st.button(t["btn_view_history"], key="btn_client_hist", width="stretch", on_click=_set_page, args=("reports",))

        st.write("")
        with st.form("edit_company_form"):
            st.markdown(f'<div class="form-section-title">{t["sec_company_data"]}</div>', unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input(t["lbl_company_name"], value=active_company["name"], key="ed_name")
                sector = _sector_selectbox(t["lbl_sector"], lang, active_company["sector"], key="ed_sec")
                cname = st.text_input(t["lbl_contact_name"], value=active_company["contact_name"], key="ed_cn")
            with c2:
                st.text_input(t["lbl_nif"], value=active_company["nif"], disabled=True, key="ed_nif")
                cae = _cae_selectbox(t["lbl_cae"], lang, active_company["cae"], key="ed_cae")
                cemail = st.text_input(t["lbl_contact_email"], value=active_company["contact_email"], key="ed_ce")
            if st.form_submit_button(t["btn_update_client"], type="primary"):
                if not name.strip():
                    st.error(t["err_required"])
                else:
                    backend.upsert_company({
                        "nif": active_company["nif"],
                        "name": name,
                        "sector": sector,
                        "cae": cae,
                        "contact_name": cname,
                        "contact_email": cemail,
                    })
                    st.success(t["msg_profile_updated"])
                    st.rerun()

        st.write("")
        with st.expander(t["sec_change_pwd"], expanded=False):
            with st.form("change_pwd_form"):
                cur_pwd = st.text_input(t["lbl_password_current"], type="password", key="chg_cur_pwd")
                new_pwd = st.text_input(t["lbl_password_new"], type="password", key="chg_new_pwd")
                new_pwd2 = st.text_input(t["lbl_password_confirm"], type="password", key="chg_new_pwd2")
                if st.form_submit_button(t["btn_change_pwd"], type="primary"):
                    if backend.authenticate_company(active_company["nif"], cur_pwd) is None:
                        st.error(t["err_pwd_current_wrong"])
                    elif len(new_pwd.strip()) < 6:
                        st.error(t["err_pwd_short"])
                    elif new_pwd.strip() != new_pwd2.strip():
                        st.error(t["err_pwd_mismatch"])
                    else:
                        backend.update_company_password(active_company["id"], new_pwd)
                        st.success(t["msg_pwd_updated"])
        return

    tab_existing, tab_new, tab_admin = st.tabs([t["tab_existing_client"], t["tab_new_client"], t["tab_admin_login"]])
    with tab_existing:
        with st.form("client_login_form"):
            st.markdown(f'<div class="form-section-title">{t["tab_existing_client"]}</div>', unsafe_allow_html=True)
            ident_in = st.text_input(t["login_ident_lbl"], value="", key="login_ident_in")
            pwd_in = st.text_input(t["login_pwd_lbl"], type="password", key="login_pwd_in")
            if st.form_submit_button(t["btn_login_submit"], type="primary"):
                auth_comp = backend.authenticate_company(ident_in, pwd_in)
                if auth_comp is not None:
                    st.session_state.active_company_id = auth_comp["id"]
                    st.session_state.page = "analyze"
                    st.rerun()
                else:
                    st.error(t["err_invalid_creds"])

    with tab_new:
        with st.form("new_company_form"):
            st.markdown(f'<div class="form-section-title">{t["sec_company_data"]}</div>', unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input(t["lbl_company_name"], value="", key="new_name")
                sector = _sector_selectbox(t["lbl_sector"], lang, "", key="new_sec")
                cname = st.text_input(t["lbl_contact_name"], value="", key="new_cn")
                pwd1 = st.text_input(t["lbl_password"], type="password", key="new_pwd1")
            with c2:
                nif = st.text_input(t["lbl_nif"], value="", max_chars=9, key="new_nif")
                cae = _cae_selectbox(t["lbl_cae"], lang, "", key="new_cae")
                cemail = st.text_input(t["lbl_contact_email"], value="", key="new_ce")
                pwd2 = st.text_input(t["lbl_password_confirm"], type="password", key="new_pwd2")
            if st.form_submit_button(t["btn_register_client"], type="primary"):
                if not name.strip() or not nif.strip():
                    st.error(t["err_required"])
                elif len(pwd1.strip()) < 6:
                    st.error(t["err_pwd_short"])
                elif pwd1.strip() != pwd2.strip():
                    st.error(t["err_pwd_mismatch"])
                else:
                    try:
                        saved = backend.register_company(
                            {
                                "nif": nif,
                                "name": name,
                                "sector": sector,
                                "cae": cae,
                                "contact_name": cname,
                                "contact_email": cemail,
                            },
                            password=pwd1,
                        )
                        st.session_state.active_company_id = saved["id"]
                        st.session_state.page = "analyze"
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

    with tab_admin:
        with st.form("admin_login_tab_form"):
            st.markdown(f"### {t['admin_login_title']}")
            st.caption(t["admin_login_desc"])
            pwd = st.text_input(t["admin_pwd_lbl"], type="password", key="admin_tab_pwd_in")
            if st.form_submit_button(t["btn_admin_login"], type="primary"):
                if pwd.strip() == backend.get_admin_password():
                    st.session_state.active_company_id = None
                    st.session_state.current_analysis_code = None
                    st.session_state.demo_loaded = False
                    st.session_state.is_admin = True
                    st.session_state.page = "admin"
                    st.rerun()
                else:
                    st.error(t["admin_pwd_err"])


def _render_analyze_page(lang: str, t: dict[str, Any], active_company: dict[str, Any]) -> None:
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["an_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["an_title"]}</h2><p class="muted">{t["an_sub"]}</p></div>',
        unsafe_allow_html=True,
    )

    if backend.is_gemini_configured():
        st.markdown(f'<div class="engine-banner-ok">{html.escape(t["ai_ready_badge"])}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="engine-banner-info">{html.escape(t["ai_fallback_badge"])}</div>', unsafe_allow_html=True)

    if "an_title" not in st.session_state:
        st.session_state["an_title"] = f"{active_company['name']} - Candidatura"
    if "txt_prop" not in st.session_state:
        st.session_state["txt_prop"] = ""
    if "txt_call" not in st.session_state:
        st.session_state["txt_call"] = ""
    if "txt_jury" not in st.session_state:
        st.session_state["txt_jury"] = ""

    # Controlos reativos (fora do st.form) para Fase e Nível TRL
    with st.container(border=True):
        cfg_l, cfg_r = st.columns([1.05, 1.25], gap="large")
        with cfg_l:
            phase_labels = {"pre": t["phase_pre"], "post": t["phase_post"]}
            submission_phase = st.radio(
                t["lbl_phase"],
                options=["pre", "post"],
                format_func=lambda k: phase_labels[k],
                horizontal=True,
                key="an_phase_radio",
            )
        with cfg_r:
            trl_labels = backend.get_trl_options(lang)
            sel_trl_idx = st.selectbox(
                t["lbl_trl"],
                options=list(range(len(trl_labels))),
                index=4,
                format_func=lambda i: trl_labels[i],
                key="an_trl_select",
            )
            trl_level = sel_trl_idx + 1

        w1_f, w2_f, tier = backend.get_trl_weights(trl_level)
        focus_key = f"trl_focus_{tier}"
        st.caption(
            t["trl_weight_hint"].format(
                trl=trl_level,
                w1=int(round(w1_f * 100)),
                w2=int(round(w2_f * 100)),
                focus=t[focus_key],
            )
        )

    with st.form("analyze_form"):
        title = st.text_input(t["lbl_analysis_title"], key="an_title")

        col_prop, col_call = st.columns(2, gap="large")
        with col_prop:
            st.markdown(f'<div class="form-section-title">{t["card_prop_title"]}</div>', unsafe_allow_html=True)
            st.caption(t["card_prop_sub"])
            prop_file = st.file_uploader(t["lbl_prop_file"], type=["pdf", "docx", "txt", "md"], key="up_prop")
            prop_text = st.text_area(t["lbl_prop_text"], height=210, key="txt_prop")

        with col_call:
            st.markdown(f'<div class="form-section-title">{t["card_call_title"]}</div>', unsafe_allow_html=True)
            st.caption(t["card_call_sub"])
            call_file = st.file_uploader(t["lbl_call_file"], type=["pdf", "docx", "txt", "md"], key="up_call")
            call_text = st.text_area(t["lbl_call_text"], height=210, key="txt_call")

        jury_file = None
        jury_text = ""
        if submission_phase == "post":
            st.divider()
            st.markdown(f'<div class="form-section-title">{t["card_jury_title"]}</div>', unsafe_allow_html=True)
            st.caption(t["card_jury_sub"])
            jc1, jc2 = st.columns(2, gap="large")
            with jc1:
                jury_file = st.file_uploader(t["lbl_jury_file"], type=["pdf", "docx", "txt", "md"], key="up_jury")
            with jc2:
                jury_text = st.text_area(t["lbl_jury_text"], height=130, key="txt_jury")

        st.write("")
        if st.form_submit_button(t["btn_run_analysis"], type="primary"):
            try:
                prop_part, prop_prev = backend.prepare_document_part(
                    "CANDIDATURA",
                    prop_file.name if prop_file else None,
                    prop_file.getvalue() if prop_file else None,
                    prop_text,
                )
                call_part, call_prev = backend.prepare_document_part(
                    "EDITAL",
                    call_file.name if call_file else None,
                    call_file.getvalue() if call_file else None,
                    call_text,
                )
                jury_part, jury_prev = (
                    backend.prepare_document_part(
                        "RELATORIO_JURI",
                        jury_file.name if jury_file else None,
                        jury_file.getvalue() if jury_file else None,
                        jury_text,
                    )
                    if submission_phase == "post"
                    else (None, "")
                )
            except ValueError as err:
                st.error(str(err))
                return

            if prop_part is None:
                st.error(t["err_missing_docs"])
                return

            with st.spinner(t["spinner_analyzing"]):
                res, ai_mode, err_msg = backend.analyze_proposal_against_call(
                    active_company,
                    call_part,
                    prop_part,
                    riat_part=None,
                    call_preview=call_prev,
                    proposal_preview=prop_prev,
                    lang=lang,
                    submission_phase=submission_phase,
                    trl_level=trl_level,
                    jury_part=jury_part,
                    jury_preview=jury_prev,
                )
            if err_msg:
                st.warning(f"Gemini fallback: {err_msg}")

            if res.get("validation_failed"):
                dv = res.get("document_validation") or {}
                lines = [f"**{t['err_invalid_doc_title']}**"]
                if not dv.get("is_valid_proposal", True):
                    if dv.get("detected_proposal_type"):
                        lines.append(f"- {t['err_detected_type_lbl']} {dv['detected_proposal_type']}")
                    lines.append(f"- {dv.get('proposal_rejection_reason') or t['err_invalid_proposal_default']}")
                if not dv.get("is_valid_call", True):
                    if dv.get("detected_call_type"):
                        lines.append(f"- {t['err_detected_type_lbl']} {dv['detected_call_type']}")
                    lines.append(f"- {dv.get('call_rejection_reason') or t['err_invalid_call_default']}")
                lines.append(f"\n{t['err_invalid_hint']}")
                st.error("\n".join(lines))
                return

            call_label = (
                call_file.name
                if call_file
                else (("Texto colado" if lang == "PT" else "Pasted text") if call_text.strip() else "")
            )
            prop_label = prop_file.name if prop_file else ("Texto colado" if lang == "PT" else "Pasted text")
            jury_label = (
                jury_file.name
                if jury_file
                else (("Texto colado" if lang == "PT" else "Pasted text") if jury_text.strip() else "")
            ) if submission_phase == "post" else ""
            saved = backend.save_analysis(
                active_company["id"],
                title,
                call_label,
                prop_label,
                "",
                res,
                ai_mode=ai_mode,
                submission_phase=submission_phase,
                trl_level=trl_level,
                jury_filename=jury_label,
            )
            st.session_state.current_analysis_code = saved["code"]
            st.session_state.demo_loaded = False
            st.session_state.page = "result"
            st.rerun()


def _score_ring_svg(score: float, color: str, theme: str, t: dict[str, Any]) -> str:
    r = 80
    c = 2 * 3.141592653589793 * r
    dash = (c * score) / 100.0
    is_dark = theme == "dark"
    track = "#243b53" if is_dark else "#e9ecef"
    val_col = "#e6eef6" if is_dark else "#0d141c"
    sub_col = "#9fb0c2" if is_dark else "#6c757d"
    return (
        f'<svg class="score-ring" viewBox="0 0 190 190">'
        f'<circle cx="95" cy="95" r="{r}" fill="none" stroke="{track}" stroke-width="14"/>'
        f'<circle cx="95" cy="95" r="{r}" fill="none" stroke="{color}" stroke-width="14" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {c:.2f}" transform="rotate(-90 95 95)"/>'
        f'<text x="95" y="100" text-anchor="middle" font-family="Space Grotesk, Inter, sans-serif" '
        f'font-weight="700" font-size="38" fill="{val_col}">{score:.0f}%</text>'
        f'<text x="95" y="126" text-anchor="middle" font-family="Inter, sans-serif" '
        f'font-size="11" fill="{sub_col}">{html.escape(t["global_score"])}</text></svg>'
    )


def _build_criteria_chart(criteria: list[dict[str, Any]], theme: str) -> go.Figure:
    labels = [str(c.get("criterion", ""))[:26] for c in criteria]
    scores = [max(0.0, min(100.0, float(c.get("score", 0)))) for c in criteria]
    is_dark = theme == "dark"
    font_col = "#dce6f0" if is_dark else "#212529"
    grid_col = "#243b53" if is_dark else "#dee2e6"

    if len(labels) >= 3:
        fig = go.Figure(
            go.Scatterpolar(
                r=scores + [scores[0]],
                theta=labels + [labels[0]],
                fill="toself",
                fillcolor="rgba(0, 139, 190, 0.24)",
                line=dict(color="#008bbe", width=2.5),
                marker=dict(size=6, color="#008bbe"),
            )
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter, sans-serif", color=font_col, size=11),
            polar=dict(
                bgcolor="rgba(18,34,50,0.6)" if is_dark else "rgba(248,249,250,0.7)",
                radialaxis=dict(visible=True, range=[0, 100], gridcolor=grid_col),
                angularaxis=dict(gridcolor=grid_col),
            ),
            showlegend=False,
            margin=dict(l=40, r=40, t=20, b=20),
            height=360,
        )
        return fig

    bar_colors = ["#198754" if s >= 75 else ("#e6a700" if s >= 50 else "#dc3545") for s in scores]
    bench_col = "#5ec4ea" if is_dark else "#002d46"
    fig = go.Figure(
        go.Bar(
            x=scores,
            y=labels,
            orientation="h",
            width=0.42,
            marker=dict(color=bar_colors, line=dict(width=0)),
            text=[f" {s:.0f}%" for s in scores],
            textposition="outside",
            textfont=dict(color=font_col, size=12, family="Inter, sans-serif"),
            hovertemplate="%{y}: %{x:.0f}%<extra></extra>",
        )
    )
    fig.add_vline(
        x=75,
        line_width=1.6,
        line_dash="dash",
        line_color=bench_col,
        annotation_text="Ref. 75%",
        annotation_position="top",
        annotation_font=dict(color=bench_col, size=11),
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=font_col, size=12),
        xaxis=dict(range=[0, 112], tickvals=[0, 25, 50, 75, 100], ticksuffix="%", gridcolor=grid_col, zeroline=False),
        yaxis=dict(autorange="reversed", showgrid=False),
        margin=dict(l=10, r=24, t=28, b=16),
        height=175 if len(labels) == 1 else 215,
        bargap=0.45,
    )
    return fig


def _build_riat_radar_chart(riat_dims: list[dict[str, Any]], lang: str, theme: str, t: dict[str, Any]) -> go.Figure:
    """Constrói o gráfico radar completo das 16 dimensões RIAT (0-100%)."""
    labels = []
    scores = []
    for item in riat_dims:
        dim_key = str(item.get("dimension", ""))
        meta = backend.RIAT_DIMENSIONS.get(dim_key)
        labels.append(meta["label"][lang] if meta else dim_key)
        scores.append(max(0.0, min(100.0, float(item.get("score", 0)))))

    is_dark = theme == "dark"
    font_col = "#dce6f0" if is_dark else "#212529"
    grid_col = "#243b53" if is_dark else "#dee2e6"
    bench_col = "#5ec4ea" if is_dark else "#002d46"

    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=[75] * (len(labels) + 1),
            theta=labels + [labels[0]],
            fill=None,
            name=t["riat_benchmark"],
            line=dict(color=bench_col, dash="dash", width=1.4),
        )
    )
    fig.add_trace(
        go.Scatterpolar(
            r=scores + [scores[0]],
            theta=labels + [labels[0]],
            fill="toself",
            name="RIAT",
            fillcolor="rgba(0, 139, 190, 0.22)",
            line=dict(color="#008bbe", width=2.4),
            marker=dict(size=5, color="#008bbe"),
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=font_col, size=11),
        polar=dict(
            bgcolor="rgba(18,34,50,0.6)" if is_dark else "rgba(248,249,250,0.7)",
            radialaxis=dict(visible=True, range=[0, 100], tickvals=[25, 50, 75, 100], gridcolor=grid_col),
            angularaxis=dict(gridcolor=grid_col),
        ),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(color=font_col)),
        margin=dict(l=55, r=55, t=25, b=50),
        height=460,
    )
    return fig


@st.dialog("Contratar Consultoria RIATOTAI", width="medium")
def _show_consulting_request_dialog(analysis: dict[str, Any], lang: str, t: dict[str, Any]) -> None:
    st.markdown(f"### {t['btn_hire_consulting']} — `{analysis['code']}`")
    st.write(t["cta_dialog_sub"])
    for item in t["cta_dialog_includes"]:
        st.markdown(f'<div class="strength-item">{html.escape(item)}</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown(
        f'<div class="card-box" style="padding:14px 18px; margin-bottom:12px; border-left:4px solid #c49225;">'
        f'<strong>RIATOTAI Consulting</strong><br>'
        f'<span>{"Telefone" if lang == "PT" else "Phone"}: <strong>{backend.COMPANY_PHONE}</strong> &nbsp;|&nbsp; '
        f'Email: <strong>{backend.COMPANY_EMAIL}</strong></span><br>'
        f'<span class="small muted">{"Referência do relatório" if lang == "PT" else "Report reference"}: {html.escape(analysis["code"])} ({html.escape(analysis["company_name"])})</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    notes = st.text_area(
        t["cta_dialog_notes_lbl"],
        placeholder=t["cta_dialog_notes_ph"],
        height=90,
        key=f"cta_notes_{analysis['code']}",
    )
    if st.button(t["cta_btn_confirm"], key=f"cta_submit_{analysis['code']}", type="primary", width="stretch"):
        _, email_sent, _ = backend.create_consulting_request(analysis, notes=notes)
        msg = t["cta_confirmed_msg"].format(
            code=analysis["code"],
            email=backend.COMPANY_EMAIL,
            phone=backend.COMPANY_PHONE,
        )
        if email_sent:
            msg = f"{msg} {t['cta_confirmed_email_sent']}"
        st.success(msg)


def _render_result_page(
    logo_light_uri: str,
    lang: str,
    theme: str,
    t: dict[str, Any],
    active_company: dict[str, Any],
) -> None:
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["res_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["res_title"]}</h2></div>',
        unsafe_allow_html=True,
    )

    analysis = (
        backend.get_analysis_by_code(st.session_state.current_analysis_code)
        if st.session_state.current_analysis_code
        else None
    )

    if analysis is None:
        st.info(t["rep_empty"])
        c_b1, c_b2 = st.columns([1, 1], gap="small")
        with c_b1:
            st.button(t["btn_go_reports"], key="btn_res_go_reports", type="primary", on_click=_set_page, args=("reports",))
        with c_b2:
            st.button(t["btn_new_analysis"], key="btn_res_new_an", on_click=_set_page, args=("analyze",))
        return

    res = analysis["result"]
    if analysis.get("ai_mode") != "gemini":
        fb_reason = str((res.get("audit_trace") or {}).get("fallback_reason") or "").strip()
        if lang == "PT":
            msg = "Esta análise foi executada em Modo Local de recurso porque a Gemini API não respondeu."
            if fb_reason:
                msg += f" Motivo técnico: {fb_reason}"
        else:
            msg = "This analysis ran in Local Fallback Mode because the Gemini API did not respond."
            if fb_reason:
                msg += f" Technical reason: {fb_reason}"
        st.warning(msg)

    lvl_map = {
        "high": (t["level_high"], "#198754"),
        "mid": (t["level_mid"], "#e6a700"),
        "low": (t["level_low"], "#dc3545"),
    }
    nivel, level_color = lvl_map[analysis["level_key"]]
    pdf_bytes = backend.generate_analysis_pdf(analysis, lang=lang)

    b1, b2, b3 = st.columns([1.3, 1.1, 1.0], gap="small")
    with b1:
        st.download_button(t["btn_download_pdf"], data=pdf_bytes, file_name=f"RIATOTAI_{analysis['code']}.pdf", mime="application/pdf", type="primary", width="stretch")
    with b2:
        st.download_button(t["btn_download_json"], data=json.dumps(analysis, ensure_ascii=False, indent=2), file_name=f"RIATOTAI_{analysis['code']}.json", mime="application/json", width="stretch")
    with b3:
        back_target = "admin" if st.session_state.is_admin else "reports"
        st.button(t["btn_back"], key="btn_reports_back", width="stretch", on_click=_set_page, args=(back_target,))

    st.write("")
    call_sum = res.get("call_summary") or {}
    top_l, top_r = st.columns([1, 1.8], gap="large")
    with top_l:
        st.markdown(
            f"""
<div class="card-box score-card">
{_score_ring_svg(analysis["overall_score"], level_color, theme, t)}
<span class="level-badge" style="background:{level_color};">{t["level_prefix"]} {nivel}</span>
</div>
""",
            unsafe_allow_html=True,
        )
    with top_r:
        phase_code = str(analysis.get("submission_phase") or res.get("submission_phase") or "pre").lower()
        phase_lbl = t["phase_post_short"] if phase_code == "post" else t["phase_pre_short"]
        trl_lvl = int(analysis.get("trl_level") or res.get("trl_level") or 5)
        trl_sum = res.get("trl_summary") or backend.compute_trl_weighted_riat(res.get("riat_dimensions") or [], trl_lvl)
        phase_trl_str = f"{phase_lbl} | TRL {trl_lvl} (D01-D08: {trl_sum['w_first8']}% | D09-D16: {trl_sum['w_second8']}%)"
        doc_parts = [
            d
            for d in (
                analysis.get("proposal_filename"),
                analysis.get("call_filename"),
                analysis.get("jury_filename"),
                analysis.get("riat_filename"),
            )
            if d
        ]
        docs_str = " + ".join(doc_parts) if doc_parts else "N/D"
        engine_lbl = "Gemini API" if analysis.get("ai_mode") == "gemini" else ("Modo Local" if lang == "PT" else "Local Fallback")
        st.markdown(
            f"""
<div class="card-box">
<h3 style="margin-top:0;">{t["id_heading"]}</h3>
<dl class="kv">
<dt>{t["lbl_code"]}</dt><dd>{html.escape(analysis["code"])}</dd>
<dt>{t["lbl_date"]}</dt><dd>{html.escape(str(analysis["created_at"])[:10])}</dd>
<dt>{t["lbl_company_name"]}</dt><dd>{html.escape(analysis["company_name"])} (NIF {html.escape(analysis["company_nif"])})</dd>
<dt>{t["lbl_phase_trl"]}</dt><dd>{html.escape(phase_trl_str)}</dd>
<dt>{t["lbl_call_name"]}</dt><dd>{html.escape(str(call_sum.get("call_name") or "N/D"))}</dd>
<dt>{t["lbl_funding_entity"]}</dt><dd>{html.escape(str(call_sum.get("funding_entity") or "N/D"))}</dd>
<dt>{t["lbl_documents"]}</dt><dd>{html.escape(docs_str)}</dd>
<dt>{t["lbl_ai_engine"]}</dt><dd>{engine_lbl}</dd>
</dl>
</div>
""",
            unsafe_allow_html=True,
        )

    outlook = html.escape(str(res.get("approval_outlook") or ""))
    key_focus = html.escape(str(call_sum.get("key_focus") or ""))
    st.markdown(
        f"""
<div class="ai-box">
<h3><img src="{logo_light_uri}" alt="" /> {t["ai_box_title"]}</h3>
<p>{outlook}</p>
{f"<p>{key_focus}</p>" if key_focus else ""}
<p class="ai-note">{t["ai_box_note"]}</p>
</div>
""",
        unsafe_allow_html=True,
    )

    criteria = res.get("criteria_evaluation") or []
    elig = res.get("eligibility_checks") or []
    riat_dims = res.get("riat_dimensions") or []
    eval_mode = res.get("evaluation_mode") or ("call_and_riat" if criteria else "riat_only")

    def _bump_chart_reset(nonce_key: str) -> None:
        st.session_state[nonce_key] = int(st.session_state.get(nonce_key, 0)) + 1

    radar_cfg = {
        "displaylogo": False,
        "scrollZoom": False,
        "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
    }

    def _render_riat_section() -> None:
        if not riat_dims:
            return
        trl_lvl_r = int(analysis.get("trl_level") or res.get("trl_level") or 5)
        trl_s = res.get("trl_summary") or backend.compute_trl_weighted_riat(riat_dims, trl_lvl_r)
        with st.container(border=True):
            st.markdown(f"### {t['riat_heading']} — {t['riat_avg_lbl']}: {trl_s['weighted_score']:.1f}%")
            st.caption(
                t["riat_trl_breakdown"].format(
                    trl=trl_lvl_r,
                    a1=trl_s["first8_avg"],
                    w1=trl_s["w_first8"],
                    a2=trl_s["second8_avg"],
                    w2=trl_s["w_second8"],
                    wa=trl_s["weighted_score"],
                )
            )
            r_chart_col, r_bars_col = st.columns([1.15, 1], gap="large")
            with r_chart_col:
                riat_nonce = int(st.session_state.get("riat_radar_nonce", 0))
                st.plotly_chart(
                    _build_riat_radar_chart(riat_dims, lang, theme, t),
                    width="stretch",
                    config=radar_cfg,
                    key=f"riat_radar_{analysis['code']}_{riat_nonce}",
                )
                st.button(
                    t["btn_reset_chart"],
                    key=f"btn_reset_riat_radar_{analysis['code']}",
                    type="secondary",
                    on_click=_bump_chart_reset,
                    args=("riat_radar_nonce",),
                )
            with r_bars_col:
                for item in riat_dims:
                    dim_key = str(item.get("dimension", ""))
                    meta = backend.RIAT_DIMENSIONS.get(dim_key)
                    lbl = f"{meta['code']} {meta['label'][lang]}" if meta else dim_key
                    sc = max(0.0, min(100.0, float(item.get("score", 0))))
                    bcol = "#198754" if sc >= 75 else ("#e6a700" if sc >= 50 else "#dc3545")
                    st.markdown(
                        f'<div class="bar-row"><span class="bar-name">{html.escape(lbl)}</span>'
                        f'<div class="bar-track"><div class="bar-fill" style="width:{sc:.1f}%; background:{bcol};"></div></div>'
                        f'<span class="bar-val">{sc:.0f}%</span></div>',
                        unsafe_allow_html=True,
                    )

    def _render_riat_details_section() -> None:
        if not riat_dims:
            return

        def _render_dim_grid(items: list[dict[str, Any]], show_tag: bool) -> None:
            col_a, col_b = st.columns(2, gap="medium")
            for idx, item in enumerate(items):
                dim_key = str(item.get("dimension", ""))
                meta = backend.RIAT_DIMENSIONS.get(dim_key)
                lbl = f"{meta['code']} — {meta['label'][lang]}" if meta else dim_key
                sc = max(0.0, min(100.0, float(item.get("score", 0))))
                bcol = "#198754" if sc >= 75 else ("#e6a700" if sc >= 50 else "#dc3545")
                tag_html = ""
                if show_tag:
                    is_lnk = bool(item.get("linked_to_call", False))
                    tag_lbl = t["riat_tag_linked"] if is_lnk else t["riat_tag_complementary"]
                    tag_bg = "var(--primary-soft)" if is_lnk else "var(--surface-alt)"
                    tag_fg = "var(--primary-dark)" if is_lnk else "var(--muted)"
                    tag_html = (
                        f'<span class="status-pill" style="background:{tag_bg}; color:{tag_fg}; '
                        f'border:1px solid var(--border); font-weight:600; margin-right:6px;">{html.escape(tag_lbl)}</span>'
                    )
                target_col = col_a if (idx % 2 == 0) else col_b
                with target_col:
                    ev_html = (
                        f'<p class="small" style="margin:4px 0;"><strong>{html.escape(t["crit_evidence"])}</strong> '
                        f'{html.escape(str(item["evidence"]))}</p>'
                        if item.get("evidence")
                        else ""
                    )
                    gap_html = (
                        f'<p class="small muted" style="margin:4px 0 0;"><strong>{html.escape(t["crit_gap"])}</strong> '
                        f'{html.escape(str(item["gap"]))}</p>'
                        if item.get("gap")
                        else ""
                    )
                    st.markdown(
                        f'<div class="card-box" style="padding:14px 16px; margin-bottom:10px; border-left:4px solid {bcol};">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:4px;">'
                        f'<strong>{html.escape(lbl)}</strong>'
                        f'<div>{tag_html}<span class="status-pill" style="background:{bcol}; color:#fff; font-weight:700;">{sc:.0f}%</span></div>'
                        f'</div>{ev_html}{gap_html}</div>',
                        unsafe_allow_html=True,
                    )

        st.write("")
        with st.container(border=True):
            st.markdown(f"### {t['riat_details_heading']}")
            linked_dims = [d for d in riat_dims if d.get("linked_to_call")]
            other_dims = [d for d in riat_dims if not d.get("linked_to_call")]
            if criteria and linked_dims:
                st.markdown(f"#### {t['riat_details_sub_linked']} ({len(linked_dims)})")
                _render_dim_grid(linked_dims, show_tag=True)
                if other_dims:
                    st.write("")
                    st.markdown(f"#### {t['riat_details_sub_other']} ({len(other_dims)})")
                    _render_dim_grid(other_dims, show_tag=True)
            else:
                _render_dim_grid(riat_dims, show_tag=False)

    def _render_jury_feedback_section() -> None:
        jury_items = res.get("jury_feedback_analysis") or []
        if not jury_items:
            return
        st.write("")
        with st.container(border=True):
            st.markdown(f"### {t['jury_heading']}")
            for ji in jury_items:
                dims_j = ji.get("related_riat_dimensions") or []
                dims_lbl = ", ".join(
                    f"{backend.RIAT_DIMENSIONS[d]['code']} {backend.RIAT_DIMENSIONS[d]['label'][lang]}"
                    for d in dims_j if d in backend.RIAT_DIMENSIONS
                )
                dims_html = (
                    f'<p class="small" style="margin:4px 0; color:var(--primary-dark); font-weight:600;">'
                    f'{html.escape(t["crit_related_riat"])} {html.escape(dims_lbl)}</p>'
                    if dims_lbl
                    else ""
                )
                rc_html = (
                    f'<p class="small muted" style="margin:4px 0;"><strong>{html.escape(t["jury_root_lbl"])}</strong> '
                    f'{html.escape(str(ji.get("root_cause", "")))}</p>'
                    if ji.get("root_cause")
                    else ""
                )
                act_html = (
                    f'<p class="small" style="margin:4px 0 0;"><strong>{html.escape(t["jury_action_lbl"])}</strong> '
                    f'{html.escape(str(ji.get("resubmission_action", "")))}</p>'
                    if ji.get("resubmission_action")
                    else ""
                )
                st.markdown(
                    f'<div class="card-box" style="padding:14px 16px; margin-bottom:10px; border-left:4px solid var(--primary-dark);">'
                    f'<p style="margin:0 0 4px;"><strong>{html.escape(t["jury_point_lbl"])}</strong> '
                    f'{html.escape(str(ji.get("jury_point", "")))}</p>'
                    f'{dims_html}{rc_html}{act_html}</div>',
                    unsafe_allow_html=True,
                )

    _render_jury_feedback_section()

    if not criteria:
        mode_msg = (
            t["mode_riat_only_no_criteria"]
            if eval_mode == "riat_only_no_call_criteria"
            else t["mode_riat_only_no_call"]
        )
        st.info(mode_msg)
        _render_riat_section()
        st.write("")
        c_left, c_right = st.columns([1, 1.15], gap="large")
        with c_left:
            if elig:
                with st.container(border=True):
                    st.markdown(f"### {t['elig_heading']}")
                    rows = []
                    for e in elig:
                        st_raw = str(e.get("status", "parcial")).lower()
                        cls = "st-ok" if st_raw == "cumprido" else ("st-err" if st_raw == "em_falta" else "st-warn")
                        lbl = t.get(f"status_{st_raw}", t["status_parcial"])
                        rows.append(
                            f'<li><span class="status-pill {cls}">{lbl}</span>'
                            f'<div><strong>{html.escape(str(e.get("requirement", "")))}</strong><br>'
                            f'<span class="small muted">{html.escape(str(e.get("note", "")))}</span></div></li>'
                        )
                    st.markdown(f'<ul class="elig-list">{"".join(rows)}</ul>', unsafe_allow_html=True)
                st.write("")
            with st.container(border=True):
                st.markdown(f"#### {t['strengths_heading']}")
                for s in (res.get("strengths") or []):
                    st.markdown(f'<div class="strength-item">{html.escape(str(s))}</div>', unsafe_allow_html=True)
                st.markdown(f"#### {t['risks_heading']}")
                for r in (res.get("risks") or []):
                    st.markdown(f'<div class="risk-item">{html.escape(str(r))}</div>', unsafe_allow_html=True)
        with c_right:
            with st.container(border=True):
                st.markdown(f"### {t['recs_heading']}")
                recs = res.get("recommendations") or []
                for idx, rec in enumerate(recs, start=1):
                    pr = str(rec.get("priority", "media")).lower()
                    pr_lbl = t.get(f"prio_{pr}", t["prio_media"])
                    with st.expander(f"[{pr_lbl.upper()}] {rec.get('criterion', '')} — {rec.get('section', '')}", expanded=(idx <= 2)):
                        st.write(f"**{t['rec_section']}** {rec.get('section', '')}")
                        st.write(f"**{t['rec_issue']}** {rec.get('issue', '')}")
                        st.write(f"**{t['rec_suggestion']}** {rec.get('suggestion', '')}")
        _render_riat_details_section()
    else:
        c_left, c_right = st.columns([1.1, 1], gap="large")
        with c_left:
            with st.container(border=True):
                st.markdown(f"### {t['crit_heading']}")
                crit_nonce = int(st.session_state.get("crit_radar_nonce", 0))
                crit_cfg = radar_cfg if len(criteria) >= 3 else {"displayModeBar": False, "staticPlot": False}
                st.plotly_chart(
                    _build_criteria_chart(criteria, theme),
                    width="stretch",
                    config=crit_cfg,
                    key=f"crit_chart_{analysis['code']}_{crit_nonce}",
                )
                if len(criteria) >= 3:
                    st.button(
                        t["btn_reset_chart"],
                        key=f"btn_reset_crit_radar_{analysis['code']}",
                        type="secondary",
                        on_click=_bump_chart_reset,
                        args=("crit_radar_nonce",),
                    )
                for item in criteria:
                    sc = max(0.0, min(100.0, float(item.get("score", 0))))
                    bcol = "#198754" if sc >= 75 else ("#e6a700" if sc >= 50 else "#dc3545")
                    w_txt = f" ({item['weight']})" if item.get("weight") and item.get("weight") != "N/D" else ""
                    st.markdown(
                        f'<div class="bar-row"><span class="bar-name">{html.escape(str(item.get("criterion", "")) + w_txt)}</span>'
                        f'<div class="bar-track"><div class="bar-fill" style="width:{sc:.1f}%; background:{bcol};"></div></div>'
                        f'<span class="bar-val">{sc:.0f}%</span></div>',
                        unsafe_allow_html=True,
                    )
                    rel_keys = item.get("related_riat_dimensions") or []
                    rel_names = [
                        f"{backend.RIAT_DIMENSIONS[rk]['code']} {backend.RIAT_DIMENSIONS[rk]['label'][lang]}"
                        for rk in rel_keys if rk in backend.RIAT_DIMENSIONS
                    ]
                    if rel_names:
                        st.caption(f"{t['crit_related_riat']} {', '.join(rel_names)}")
                    if item.get("evidence"):
                        st.caption(f"{t['crit_evidence']} {item['evidence']}")
                    if item.get("gap"):
                        st.caption(f"{t['crit_gap']} {item['gap']}")

            if elig:
                st.write("")
                with st.container(border=True):
                    st.markdown(f"### {t['elig_heading']}")
                    rows = []
                    for e in elig:
                        st_raw = str(e.get("status", "parcial")).lower()
                        cls = "st-ok" if st_raw == "cumprido" else ("st-err" if st_raw == "em_falta" else "st-warn")
                        lbl = t.get(f"status_{st_raw}", t["status_parcial"])
                        rows.append(
                            f'<li><span class="status-pill {cls}">{lbl}</span>'
                            f'<div><strong>{html.escape(str(e.get("requirement", "")))}</strong><br>'
                            f'<span class="small muted">{html.escape(str(e.get("note", "")))}</span></div></li>'
                        )
                    st.markdown(f'<ul class="elig-list">{"".join(rows)}</ul>', unsafe_allow_html=True)

        with c_right:
            with st.container(border=True):
                st.markdown(f"#### {t['strengths_heading']}")
                for s in (res.get("strengths") or []):
                    st.markdown(f'<div class="strength-item">{html.escape(str(s))}</div>', unsafe_allow_html=True)
                st.markdown(f"#### {t['risks_heading']}")
                for r in (res.get("risks") or []):
                    st.markdown(f'<div class="risk-item">{html.escape(str(r))}</div>', unsafe_allow_html=True)

            st.write("")
            with st.container(border=True):
                st.markdown(f"### {t['recs_heading']}")
                recs = res.get("recommendations") or []
                for idx, rec in enumerate(recs, start=1):
                    pr = str(rec.get("priority", "media")).lower()
                    pr_lbl = t.get(f"prio_{pr}", t["prio_media"])
                    with st.expander(f"[{pr_lbl.upper()}] {rec.get('criterion', '')} — {rec.get('section', '')}", expanded=(idx <= 2)):
                        st.write(f"**{t['rec_section']}** {rec.get('section', '')}")
                        st.write(f"**{t['rec_issue']}** {rec.get('issue', '')}")
                        st.write(f"**{t['rec_suggestion']}** {rec.get('suggestion', '')}")

        if riat_dims:
            st.write("")
            _render_riat_section()
            _render_riat_details_section()

    # CTA de Contratação de Consultoria RIATOTAI no fundo do relatório (visível para o cliente)
    if not st.session_state.is_admin:
        st.write("")
        st.markdown(
            f"""
<div class="ai-box" style="border-left:5px solid #c49225; background:linear-gradient(135deg,#002d46 0%,#0b3b57 100%);">
<div style="font-size:0.75rem; letter-spacing:0.08em; font-weight:700; color:#f2d28b; margin-bottom:4px;">{html.escape(t["cta_eyebrow"])}</div>
<h3 style="margin:0 0 8px; color:#ffffff;">{html.escape(t["cta_title"])}</h3>
<p style="margin:0 0 10px; color:#dce9f2;">{html.escape(t["cta_desc"])}</p>
<p class="small" style="margin:0; color:#f2d28b; font-weight:600;">{html.escape(t["contact_line"])}</p>
</div>
""",
            unsafe_allow_html=True,
        )
        cta_l, cta_r = st.columns([1.2, 1.8], gap="small")
        with cta_l:
            if st.button(
                t["btn_hire_consulting"],
                key=f"btn_hire_cons_{analysis['code']}",
                type="primary",
                width="stretch",
            ):
                _show_consulting_request_dialog(analysis, lang, t)


def _render_reports_history_page(t: dict[str, Any], active_company: dict[str, Any]) -> None:
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["rep_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["rep_title"]}</h2><p class="muted">{t["rep_sub"]}</p></div>',
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        st.markdown(f"### {t['hist_title']}")
        sc1, sc2, sc3 = st.columns([1.8, 0.9, 1.5], vertical_alignment="bottom")
        with sc1:
            q_code = st.text_input(t["hist_search_code"], value="", max_chars=9, key="hist_code_in")
        with sc2:
            if st.button(t["btn_search_code"], key="btn_find_code", width="stretch"):
                found = backend.get_analysis_by_code(q_code)
                if found:
                    st.session_state.current_analysis_code = found["code"]
                    st.session_state.page = "result"
                    st.rerun()
                else:
                    st.warning(t["code_not_found"])
        with sc3:
            only_active = st.checkbox(t["hist_filter_client"], value=True, key="hist_only_active")

        records = backend.list_analyses(active_company["id"] if only_active else None)
        if not records:
            st.caption(t["hist_empty"])
        else:
            lvl_names = {"high": t["level_high"], "mid": t["level_mid"], "low": t["level_low"]}
            for rec in records:
                c1, c2, c3, c4 = st.columns([2.8, 1.2, 0.7, 0.7], vertical_alignment="center")
                p_lbl = t["phase_post_short"] if rec.get("submission_phase") == "post" else t["phase_pre_short"]
                trl_r = int(rec.get("trl_level") or 5)
                with c1:
                    st.markdown(
                        f"**{rec['code']}** — {rec['company_name']} | *{rec['title']}* "
                        f"({p_lbl} | TRL {trl_r} | {str(rec['created_at'])[:10]})"
                    )
                with c2:
                    st.markdown(f"**{rec['overall_score']:.1f}%** ({lvl_names[rec['level_key']]})")
                with c3:
                    if st.button(t["btn_open_report"], key=f"open_{rec['code']}", width="stretch"):
                        st.session_state.current_analysis_code = rec["code"]
                        st.session_state.page = "result"
                        st.rerun()
                with c4:
                    if st.button(t["btn_delete_report"], key=f"del_{rec['code']}", width="stretch"):
                        backend.delete_analysis(rec["code"])
                        if st.session_state.current_analysis_code == rec["code"]:
                            st.session_state.current_analysis_code = None
                        st.rerun()

    st.write("")
    st.button(t["btn_new_analysis"], key="btn_hist_new_an", type="primary", on_click=_set_page, args=("analyze",))


@st.dialog("Relatório Técnico de Auditoria IA (Nos Bastidores)", width="large")
def _show_admin_audit_dialog(code: str, lang: str, t: dict[str, Any]) -> None:
    audit_analysis = backend.get_analysis_by_code(code)
    if audit_analysis is None:
        st.warning(t["code_not_found"])
        return

    audit = backend.build_admin_audit_report(audit_analysis, lang=lang)
    audit_pdf = backend.generate_admin_audit_pdf(audit_analysis, lang=lang)

    st.markdown(f"### {t['admin_audit_heading']} — `{audit['code']}`")
    st.caption(f"{audit['company_name']} (NIF {audit['company_nif']}) | {audit['title']} | {audit['created_at']}")

    ab1, ab2 = st.columns([1.2, 1.0], gap="small")
    with ab1:
        st.download_button(
            t["btn_download_audit_pdf"],
            data=audit_pdf,
            file_name=f"RIATOTAI_AUDIT_{audit['code']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )
    with ab2:
        st.download_button(
            t["btn_download_audit_json"],
            data=json.dumps(audit, ensure_ascii=False, indent=2),
            file_name=f"RIATOTAI_AUDIT_{audit['code']}.json",
            mime="application/json",
            width="stretch",
        )

    st.write("")
    st.markdown(f"#### {t['admin_sec_telemetry']}")
    elapsed_txt = f"{audit['elapsed_seconds']:.2f}s" if audit["elapsed_seconds"] is not None else "N/D"
    temp_txt = str(audit["temperature"]) if audit["temperature"] is not None else "N/D"
    crit_avg_txt = f"{audit['criteria_avg']:.1f}%" if audit["criteria_avg"] is not None else "N/D"
    st.markdown(
        f"""
<div class="card-box" style="padding:16px 20px; margin-bottom:12px;">
<dl class="kv">
<dt>Motor / Modelo IA</dt><dd>{html.escape(audit['ai_mode'].upper())} — {html.escape(audit['model_used'])}</dd>
<dt>Modo de avaliação</dt><dd>{html.escape(audit['evaluation_mode'])}</dd>
<dt>Tempo / Temperatura</dt><dd>{html.escape(elapsed_txt)} | temperature={html.escape(temp_txt)}</dd>
<dt>Score Global vs. Média RIAT</dt><dd>{audit['overall_score']:.1f}% | RIAT: {audit['riat_avg']:.1f}% | Edital: {crit_avg_txt}</dd>
<dt>Cobertura RIAT (16 Dimensões)</dt><dd>{audit['linked_riat_count']} ligada(s) ao edital | {audit['complementary_riat_count']} complementar(es) | Faixas: &gt;=75% ({audit['distribution']['high']}), 50-74% ({audit['distribution']['mid']}), &lt;50% ({audit['distribution']['low']})</dd>
</dl>
</div>
""",
        unsafe_allow_html=True,
    )

    st.markdown(f"#### {t['admin_sec_pipeline']}")
    for st_item in audit["steps"]:
        st.markdown(
            f'<div class="benefit-item" style="margin-bottom:8px;">'
            f'<strong>{html.escape(st_item["step"])}</strong>'
            f'<span>{html.escape(st_item["detail"])}</span></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    st.markdown(f"#### {t['admin_sec_drivers']}")
    d1, d2 = st.columns(2, gap="medium")
    with d1:
        for nm, sc in audit["strongest_dims"]:
            st.markdown(f'<div class="strength-item"><strong>{html.escape(nm)}</strong> — {sc:.0f}%</div>', unsafe_allow_html=True)
    with d2:
        for nm, sc in audit["weakest_dims"]:
            st.markdown(f'<div class="risk-item"><strong>{html.escape(nm)}</strong> — {sc:.0f}%</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown(f"#### {t['admin_sec_prompt']}")
    with st.expander(t["admin_exp_prompt"], expanded=False):
        if audit["prompt_instructions"]:
            st.code(audit["prompt_instructions"], language="text")
        else:
            st.caption("Trace de prompt indisponível para análises anteriores à ativação do Modo Administrador.")
    with st.expander(t["admin_exp_raw"], expanded=False):
        st.json(audit_analysis["result"])


@st.dialog("RIATOTAI Consulting — Relatório Topo de Gama (Premium)", width="large")
def _show_admin_premium_dialog(code: str, lang: str, t: dict[str, Any]) -> None:
    analysis = backend.get_analysis_by_code(code)
    if analysis is None:
        st.warning(t["code_not_found"])
        return

    phase_lbl = t["phase_post_short"] if analysis.get("submission_phase") == "post" else t["phase_pre_short"]
    trl_lvl = int(analysis.get("trl_level") or 5)
    st.markdown(f"### {t['premium_dialog_title']} — `{analysis['code']}`")
    st.caption(
        f"{analysis['company_name']} (NIF {analysis['company_nif']}) | {analysis['title']} | "
        f"{phase_lbl} | TRL {trl_lvl} | {str(analysis['created_at'])[:10]}"
    )

    premium = analysis.get("premium_report")
    if not premium:
        st.info(t["premium_intro"])
        if st.button(t["btn_gen_premium"], key=f"btn_gen_prem_{code}", type="primary", width="stretch"):
            with st.spinner(t["spinner_premium"]):
                prem_data, _, err_msg = backend.generate_premium_consulting_report(analysis, lang=lang)
                backend.save_premium_report(code, prem_data)
            if err_msg:
                st.warning(f"Gemini fallback: {err_msg}")
            st.rerun()
        return

    prem_pdf = backend.generate_premium_consulting_pdf(analysis, premium, lang=lang)
    pb1, pb2, pb3 = st.columns([1.3, 1.0, 1.0], gap="small")
    with pb1:
        st.download_button(
            t["btn_download_premium_pdf"],
            data=prem_pdf,
            file_name=f"RIATOTAI_PREMIUM_{analysis['code']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )
    with pb2:
        st.download_button(
            t["btn_download_premium_json"],
            data=json.dumps(premium, ensure_ascii=False, indent=2),
            file_name=f"RIATOTAI_PREMIUM_{analysis['code']}.json",
            mime="application/json",
            width="stretch",
        )
    with pb3:
        if st.button(t["btn_regen_premium"], key=f"btn_regen_prem_{code}", width="stretch"):
            with st.spinner(t["spinner_premium"]):
                prem_data, _, err_msg = backend.generate_premium_consulting_report(analysis, lang=lang)
                backend.save_premium_report(code, prem_data)
            if err_msg:
                st.warning(f"Gemini fallback: {err_msg}")
            st.rerun()

    st.write("")
    cur_sc = float(premium.get("current_score", analysis["overall_score"]))
    proj_sc = float(premium.get("projected_score", min(96.0, cur_sc + 18.0)))
    gain_sc = max(0.0, proj_sc - cur_sc)
    k1, k2, k3 = st.columns(3, gap="medium")
    for col, lbl, val, col_hex in (
        (k1, t["prem_score_now"], f"{cur_sc:.1f}%", "#b8860b"),
        (k2, t["prem_score_proj"], f"{proj_sc:.1f}%", "#198754"),
        (k3, t["prem_score_gain"], f"+{gain_sc:.1f} pp", "#006894"),
    ):
        with col:
            st.markdown(
                f'<div class="card-box" style="padding:14px 16px; text-align:center; border-top:3px solid {col_hex};">'
                f'<div class="small muted" style="font-weight:600;">{html.escape(lbl)}</div>'
                f'<div style="font-family:Space Grotesk,sans-serif; font-size:1.5rem; font-weight:700; color:{col_hex}; margin-top:4px;">{html.escape(val)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.write("")
    st.markdown(f"#### {t['prem_sec_verdict']}")
    st.markdown(
        f'<div class="card-box" style="padding:14px 18px; margin-bottom:10px;">'
        f'<p style="margin:0 0 8px;">{html.escape(str(premium.get("executive_verdict", "")))}</p>'
        f'<p class="small muted" style="margin:0;">{html.escape(str(premium.get("trl_strategic_diagnosis", "")))}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if premium.get("positioning_strategy"):
        st.markdown(f"#### {t['prem_sec_positioning']}")
        st.markdown(
            f'<div class="card-box" style="padding:14px 18px; margin-bottom:10px;">'
            f'<p style="margin:0;">{html.escape(str(premium.get("positioning_strategy", "")))}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )

    blueprint = premium.get("deep_dimension_blueprint") or []
    if blueprint:
        st.markdown(f"#### {t['prem_sec_blueprint']}")
        for idx_b, bp in enumerate(blueprint, start=1):
            hdr = f"{bp.get('dimension_code', '')} — {bp.get('dimension_name', '')} ({bp.get('current_score', 0):.0f}% -> {bp.get('target_score', 85):.0f}%)"
            with st.expander(hdr, expanded=(idx_b <= 2)):
                st.write(f"**Diagnóstico / Diagnosis:** {bp.get('diagnosis', '')}")
                st.write(f"**Secção alvo / Target section:** {bp.get('proposal_section_target', '')}")
                if bp.get("evidence_to_add"):
                    st.write(f"**Evidência / KPIs:** {bp.get('evidence_to_add', '')}")
                if bp.get("suggested_text_snippet"):
                    st.markdown(f"**{t['prem_snippet_lbl']}**")
                    st.code(str(bp["suggested_text_snippet"]), language="text")

    roadmap = premium.get("action_roadmap") or []
    if roadmap:
        st.markdown(f"#### {t['prem_sec_roadmap']}")
        for rm in roadmap:
            st.markdown(
                f'<div class="benefit-item" style="margin-bottom:8px;">'
                f'<strong>{html.escape(str(rm.get("phase", "")))} ({html.escape(str(rm.get("owner", "")))})</strong>'
                f'<span>{html.escape(str(rm.get("action", "")))} — <em>{html.escape(str(rm.get("deliverable", "")))}</em></span>'
                f'</div>',
                unsafe_allow_html=True,
            )

    checklist = premium.get("compliance_checklist") or []
    if checklist:
        st.markdown(f"#### {t['prem_sec_checklist']}")
        for chk in checklist:
            st.markdown(f'<div class="strength-item">[ ] {html.escape(str(chk))}</div>', unsafe_allow_html=True)


def _render_admin_page(lang: str, t: dict[str, Any]) -> None:
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["admin_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["admin_title"]}</h2><p class="muted">{t["admin_sub"]}</p></div>',
        unsafe_allow_html=True,
    )

    if not st.session_state.is_admin:
        st.session_state.page = "client"
        st.rerun()

    companies = backend.list_companies()
    all_records = backend.list_analyses(company_id=None)
    cons_requests = backend.list_consulting_requests()
    pending_cons = sum(1 for r in cons_requests if r.get("status") != "completed")

    # KPIs globais
    avg_global = (
        sum(float(r["overall_score"]) for r in all_records) / len(all_records)
        if all_records
        else 0.0
    )
    gemini_cnt = sum(1 for r in all_records if r.get("ai_mode") == "gemini")
    k1, k2, k3, k4, k5 = st.columns(5, gap="medium")
    for col, lbl, val in (
        (k1, t["admin_kpi_companies"], str(len(companies))),
        (k2, t["admin_kpi_analyses"], str(len(all_records))),
        (k3, t["admin_kpi_avg"], f"{avg_global:.1f}%"),
        (k4, t["admin_kpi_gemini"], f"{gemini_cnt} / {len(all_records)}"),
        (k5, t["admin_kpi_consulting"], f"{pending_cons} / {len(cons_requests)}"),
    ):
        with col:
            st.markdown(
                f'<div class="card-box" style="padding:16px 14px; text-align:center;">'
                f'<div class="small muted" style="font-weight:600;">{html.escape(lbl)}</div>'
                f'<div style="font-family:Space Grotesk,sans-serif; font-size:1.5rem; font-weight:700; color:var(--primary-dark); margin-top:4px;">{html.escape(val)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.write("")
    with st.container(border=True):
        st.markdown(f"### {t['admin_cons_title']}")
        if not cons_requests:
            st.caption(t["admin_cons_empty"])
        else:
            for rq in cons_requests:
                is_done = rq.get("status") == "completed"
                st_cls = "st-ok" if is_done else "st-warn"
                st_lbl = t["admin_cons_done"] if is_done else t["admin_cons_pending"]
                email_tag = " | Email enviado" if rq.get("email_sent") else ""
                r1, r2, r3, r4 = st.columns([3.0, 0.85, 0.8, 0.65], vertical_alignment="center")
                with r1:
                    notes_html = (
                        f"<br><span class='small'><strong>Notas:</strong> {html.escape(str(rq['notes']))}</span>"
                        if rq.get("notes")
                        else ""
                    )
                    st.markdown(
                        f'<span class="status-pill {st_cls}" style="margin-right:6px;">{st_lbl}</span>'
                        f'<strong>{html.escape(rq["analysis_code"])}</strong> — {html.escape(rq["company_name"])} '
                        f'(NIF {html.escape(rq["company_nif"])}) | <em>{html.escape(rq["analysis_title"])}</em>'
                        f'<br><span class="small muted">{html.escape(rq["contact_name"] or "N/D")} '
                        f'({html.escape(rq["contact_email"] or "N/D")}) | {html.escape(str(rq["created_at"])[:16].replace("T", " "))}{email_tag}</span>'
                        f'{notes_html}',
                        unsafe_allow_html=True,
                    )
                with r2:
                    if st.button(
                        t["btn_admin_premium"],
                        key=f"cons_prem_{rq['id']}",
                        type="primary",
                        width="stretch",
                    ):
                        _show_admin_premium_dialog(rq["analysis_code"], lang, t)
                with r3:
                    btn_st_lbl = t["btn_reopen"] if is_done else t["btn_mark_done"]
                    next_st = "pending" if is_done else "completed"
                    if st.button(btn_st_lbl, key=f"cons_st_{rq['id']}", width="stretch"):
                        backend.update_consulting_request_status(rq["id"], next_st)
                        st.rerun()
                with r4:
                    if st.button(t["btn_delete_report"], key=f"cons_del_{rq['id']}", width="stretch"):
                        backend.delete_consulting_request(rq["id"])
                        st.rerun()

    st.write("")
    with st.container(border=True):
        st.markdown(f"### {t['admin_all_sims']}")
        f1, f2 = st.columns([1.4, 1.6], gap="medium")
        with f1:
            comp_opts = [t["admin_all_companies"]] + [f"{c['name']} (NIF {c['nif']})" for c in companies]
            sel_comp_lbl = st.selectbox(t["admin_filter_company"], comp_opts, key="admin_comp_filter")
        with f2:
            q_search = st.text_input(t["admin_search_lbl"], value="", key="admin_search_in").strip().lower()

        filtered = all_records
        if sel_comp_lbl != t["admin_all_companies"]:
            idx_c = comp_opts.index(sel_comp_lbl) - 1
            sel_cid = companies[idx_c]["id"]
            filtered = [r for r in filtered if r["company_id"] == sel_cid]
        if q_search:
            filtered = [
                r for r in filtered
                if q_search in r["code"].lower()
                or q_search in r["title"].lower()
                or q_search in r["company_name"].lower()
            ]

        if not filtered:
            st.caption(t["hist_empty"])
        else:
            lvl_names = {"high": t["level_high"], "mid": t["level_mid"], "low": t["level_low"]}
            for rec in filtered:
                c1, c2, c3, c4, c5, c6 = st.columns([2.35, 0.9, 0.85, 0.72, 0.68, 0.65], vertical_alignment="center")
                p_lbl = t["phase_post_short"] if rec.get("submission_phase") == "post" else t["phase_pre_short"]
                trl_r = int(rec.get("trl_level") or 5)
                prem_badge = " [Premium]" if rec.get("has_premium") else ""
                with c1:
                    st.markdown(
                        f"**{rec['code']}**{prem_badge} — {rec['company_name']} (NIF {rec['company_nif']}) | "
                        f"*{rec['title']}* ({p_lbl} | TRL {trl_r} | {str(rec['created_at'])[:10]})"
                    )
                with c2:
                    st.markdown(f"**{rec['overall_score']:.1f}%** ({lvl_names[rec['level_key']]})")
                with c3:
                    if st.button(
                        t["btn_admin_premium"],
                        key=f"adm_prem_{rec['code']}",
                        type="primary",
                        width="stretch",
                    ):
                        _show_admin_premium_dialog(rec["code"], lang, t)
                with c4:
                    if st.button(
                        t["btn_admin_audit"],
                        key=f"adm_aud_{rec['code']}",
                        type="secondary",
                        width="stretch",
                    ):
                        _show_admin_audit_dialog(rec["code"], lang, t)
                with c5:
                    if st.button(t["btn_open_report"], key=f"adm_open_{rec['code']}", width="stretch"):
                        st.session_state.current_analysis_code = rec["code"]
                        st.session_state.page = "result"
                        st.rerun()
                with c6:
                    if st.button(t["btn_delete_report"], key=f"adm_del_{rec['code']}", width="stretch"):
                        backend.delete_analysis(rec["code"])
                        if st.session_state.current_analysis_code == rec["code"]:
                            st.session_state.current_analysis_code = None
                        st.rerun()


def _render_admin_clients_page(t: dict[str, Any]) -> None:
    lang = st.session_state.lang
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["admin_clients_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["admin_clients_title"]}</h2><p class="muted">{t["admin_clients_sub"]}</p></div>',
        unsafe_allow_html=True,
    )

    # CREATE — Novo cliente
    with st.expander(t["admin_clients_new_title"], expanded=False):
        with st.form("admin_create_client_form"):
            c1, c2 = st.columns(2)
            with c1:
                new_name = st.text_input(t["lbl_company_name"], value="", key="adm_new_name")
                new_sec = _sector_selectbox(t["lbl_sector"], lang, "", key="adm_new_sec")
                new_cn = st.text_input(t["lbl_contact_name"], value="", key="adm_new_cn")
                new_pwd = st.text_input(t["lbl_password"], type="password", key="adm_new_pwd")
            with c2:
                new_nif = st.text_input(t["lbl_nif"], value="", max_chars=9, key="adm_new_nif")
                new_cae = _cae_selectbox(t["lbl_cae"], lang, "", key="adm_new_cae")
                new_ce = st.text_input(t["lbl_contact_email"], value="", key="adm_new_ce")
            if st.form_submit_button(t["btn_create_client"], type="primary"):
                if not new_name.strip() or not new_nif.strip():
                    st.error(t["err_required"])
                elif len(new_pwd.strip()) < 6:
                    st.error(t["err_pwd_short"])
                else:
                    try:
                        backend.register_company(
                            {
                                "nif": new_nif,
                                "name": new_name,
                                "sector": new_sec,
                                "cae": new_cae,
                                "contact_name": new_cn,
                                "contact_email": new_ce,
                            },
                            password=new_pwd,
                        )
                        st.success(t["msg_client_created"])
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

    # UPDATE — Formulário de edição quando um cliente é selecionado
    edit_id = st.session_state.admin_edit_company_id
    if edit_id is not None:
        comp_ed = backend.get_company_by_id(edit_id)
        if comp_ed is not None:
            st.write("")
            with st.form("admin_edit_client_form"):
                st.markdown(f"### {t['admin_clients_edit_title']} — {comp_ed['name']}")
                e1, e2 = st.columns(2)
                with e1:
                    ed_name = st.text_input(t["lbl_company_name"], value=comp_ed["name"], key=f"adm_ed_name_{edit_id}")
                    ed_sec = _sector_selectbox(t["lbl_sector"], lang, comp_ed["sector"], key=f"adm_ed_sec_{edit_id}")
                    ed_cn = st.text_input(t["lbl_contact_name"], value=comp_ed["contact_name"], key=f"adm_ed_cn_{edit_id}")
                    ed_pwd = st.text_input(t["lbl_password_optional"], type="password", key=f"adm_ed_pwd_{edit_id}")
                with e2:
                    ed_nif = st.text_input(t["lbl_nif"], value=comp_ed["nif"], max_chars=9, key=f"adm_ed_nif_{edit_id}")
                    ed_cae = _cae_selectbox(t["lbl_cae"], lang, comp_ed["cae"], key=f"adm_ed_cae_{edit_id}")
                    ed_ce = st.text_input(t["lbl_contact_email"], value=comp_ed["contact_email"], key=f"adm_ed_ce_{edit_id}")
                if st.form_submit_button(t["btn_save_changes"], type="primary"):
                    try:
                        backend.update_company_by_id(
                            edit_id,
                            {
                                "nif": ed_nif,
                                "name": ed_name,
                                "sector": ed_sec,
                                "cae": ed_cae,
                                "contact_name": ed_cn,
                                "contact_email": ed_ce,
                            },
                            new_password=ed_pwd,
                        )
                        st.session_state.admin_edit_company_id = None
                        st.success(t["msg_profile_updated"])
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))
            if st.button(t["btn_cancel"], key="btn_adm_cancel_edit"):
                st.session_state.admin_edit_company_id = None
                st.rerun()
        else:
            st.session_state.admin_edit_company_id = None

    # READ + DELETE — Listagem completa de clientes registados
    st.write("")
    with st.container(border=True):
        st.markdown(f"### {t['admin_clients_list_title']}")
        q_cli = st.text_input(t["admin_clients_search"], value="", key="adm_cli_search").strip().lower()
        companies = backend.list_companies()
        all_analyses = backend.list_analyses(company_id=None)
        counts_by_cid: dict[int, int] = {}
        for a in all_analyses:
            cid = int(a["company_id"])
            counts_by_cid[cid] = counts_by_cid.get(cid, 0) + 1

        if q_cli:
            companies = [
                c for c in companies
                if q_cli in c["name"].lower()
                or q_cli in c["nif"].lower()
                or q_cli in (c.get("sector") or "").lower()
            ]

        if not companies:
            st.caption(t["admin_clients_empty"])
        else:
            for c in companies:
                n_sims = counts_by_cid.get(int(c["id"]), 0)
                col_info, col_meta, col_ed, col_del = st.columns([2.6, 1.5, 0.75, 0.75], vertical_alignment="center")
                with col_info:
                    st.markdown(
                        f"**{c['name']}** (NIF `{c['nif']}`)  \n"
                        f"<span class='small muted'>{html.escape(c['sector'] or 'N/D')} | CAE {html.escape(c['cae'] or 'N/D')} | {html.escape(c['contact_name'] or 'N/D')} ({html.escape(c['contact_email'] or 'N/D')})</span>",
                        unsafe_allow_html=True,
                    )
                with col_meta:
                    st.markdown(f"**{t['admin_sims_count'].format(n=n_sims)}**")
                with col_ed:
                    if st.button(t["btn_edit"], key=f"adm_cli_ed_{c['id']}", width="stretch"):
                        st.session_state.admin_edit_company_id = c["id"]
                        st.rerun()
                with col_del:
                    if st.button(t["btn_delete_report"], key=f"adm_cli_del_{c['id']}", width="stretch"):
                        backend.delete_company(c["id"])
                        if st.session_state.admin_edit_company_id == c["id"]:
                            st.session_state.admin_edit_company_id = None
                        st.rerun()


def _render_about_page(t: dict[str, Any]) -> None:
    st.markdown(
        f'<div class="section-head-inline"><div class="eyebrow">{t["about_eyebrow"]}</div>'
        f'<h2 class="section-title">{t["about_title"]}</h2><p class="muted">{t["about_sub"]}</p></div>',
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown(f"### {t['about_obj_title']}")
            st.write(t["about_obj_text"])
            st.write("")
            st.markdown(f"### {t['about_how_title']}")
            st.write(t["about_how_text"])
        with c2:
            st.markdown(f"### {t['about_riat_title']}")
            st.write(t["about_riat_text"])
            st.write("")
            st.markdown(f"### {t['about_sql_title']}")
            st.write(t["about_sql_text"])
        st.divider()
        st.markdown(f"### {t['about_contact_title']}")
        st.write(t["about_contact_text"])
        st.markdown(f"**{t['contact_line']}**")


def _render_footer(logo_light_uri: str, t: dict[str, Any]) -> None:
    st.markdown(
        f"""
<footer class="site-footer">
<div class="footer-inner">
<div class="footer-brand">
<img src="{logo_light_uri}" alt="" />
<div><strong>RIATOTAI</strong><span>RIAT Optimization Through Artificial Intelligence</span></div>
</div>
<div style="text-align:right;">
<p style="margin:0 0 4px;"><strong>{html.escape(t["contact_line"])}</strong></p>
<p style="margin:0;">{t["footer_text"]}</p>
</div>
</div>
</footer>
""",
        unsafe_allow_html=True,
    )


# --- EXECUÇÃO PRINCIPAL ---
_lang = st.session_state.lang
_theme = st.session_state.theme
_t = TRANSLATIONS[_lang]

_active_company = (
    backend.get_company_by_id(st.session_state.active_company_id)
    if st.session_state.active_company_id is not None
    else None
)
if st.session_state.active_company_id is not None and _active_company is None:
    st.session_state.active_company_id = None
if st.session_state.is_admin:
    if st.session_state.page not in ("admin", "admin_clients", "result"):
        st.session_state.page = "admin"
elif _active_company is None and st.session_state.page in ("analyze", "reports", "result", "admin", "admin_clients"):
    st.session_state.page = "client"

_inject_styles(_theme)
_logo_blue_uri = _load_logo_data_uri(ASSETS_DIR / "logo-blue.png")
_logo_light_uri = _load_logo_data_uri(ASSETS_DIR / "logo-light.png")

_render_navbar(_logo_blue_uri, _active_company, st.session_state.page, _lang, _theme, _t)
_render_session_bar(_active_company, _t)

_page = st.session_state.page
if st.session_state.is_admin:
    if _page == "admin":
        _render_admin_page(_lang, _t)
    elif _page == "admin_clients":
        _render_admin_clients_page(_t)
    elif _page == "result":
        _render_result_page(_logo_light_uri, _lang, _theme, _t, None)
else:
    if _page == "home":
        _render_home_page(_logo_light_uri, _t)
    elif _page == "client":
        _render_client_page(_t, _active_company)
    elif _page == "analyze" and _active_company is not None:
        _render_analyze_page(_lang, _t, _active_company)
    elif _page == "result" and _active_company is not None:
        _render_result_page(_logo_light_uri, _lang, _theme, _t, _active_company)
    elif _page == "reports" and _active_company is not None:
        _render_reports_history_page(_t, _active_company)
    elif _page == "about":
        _render_about_page(_t)

_render_footer(_logo_light_uri, _t)
