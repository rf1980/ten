import base64
import html
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import backend

# Configuração da página
st.set_page_config(
    page_title="RIATOTAI - Smart RIAT Audit",
    page_icon="assets/logo-blue.png",
    layout="wide",
)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

# Garantir que a base de dados SQLite existe e tem dados iniciais de demonstração
backend.init_db()
backend.seed_demo_company_if_empty()

TRANSLATIONS: dict[str, dict[str, Any]] = {
    "PT": {
        "theme_light": "Claro",
        "theme_dark": "Escuro",
        "nav_home": "Início",
        "nav_client": "Área de Cliente",
        "nav_questionnaire": "Questionário RIAT",
        "nav_reports": "Relatórios",
        "nav_about": "Sobre",
        "active_client_lbl": "Cliente ativo",
        "no_client_lbl": "Sem cliente selecionado",
        "hero_tag": "RIAT Optimization Through Artificial Intelligence",
        "hero_title_lead": "Avalie e otimize a ",
        "hero_title_accent": "inovação responsável",
        "hero_title_tail": " da sua candidatura",
        "hero_desc": (
            "Plataforma de autoavaliação inteligente baseada no referencial RIAT. "
            "Registe o perfil da empresa uma única vez, deixe a IA selecionar as dimensões "
            "críticas para o seu projeto, obtenha recomendações priorizadas e exporte o relatório em PDF."
        ),
        "btn_home_client": "Aceder à Área de Cliente",
        "btn_home_about": "Saber mais sobre o projeto",
        "home_what_eyebrow": "O que é o RIATOTAI?",
        "home_what_title": "Diagnóstico inteligente para candidaturas a financiamento",
        "home_what_p1": (
            "O RIATOTAI combina o quadro de auditoria RIAT (Responsible Innovation Assessment Tool) "
            "com otimização por Inteligência Artificial para ajudar empresas e centros de investigação "
            "a alinhar propostas com as exigências éticas, sociais, ambientais e de mercado de programas "
            "como o Horizonte Europa, PRR e Portugal 2030."
        ),
        "home_what_p2": (
            "Não faz juízos de valor. O objetivo é apoiar a reflexão contínua, identificar lacunas "
            "antes da submissão e registar a evolução histórica da organização numa base de dados SQL."
        ),
        "home_benefits": [
            ("Área de cliente persistente", "Os dados de caracterização são guardados em SQL na 1ª visita; em visitas futuras avança diretamente para a avaliação."),
            ("Otimização dinâmica por IA", "Seleciona as dimensões críticas das 16 métricas RIAT em função do setor, maturidade (TRL/MRL/SRL), dimensão e aviso."),
            ("Relatório executivo em PDF", "Gera síntese automática, gráfico radar, recomendações priorizadas e exportação imediata em PDF e CSV."),
            ("Histórico de avaliações", "Guarda todas as respostas e pontuações com código único para acompanhar a evolução entre candidaturas."),
        ],
        "home_how_eyebrow": "Como funciona",
        "home_how_title": "Quatro passos até ao relatório PDF",
        "home_steps": [
            ("01", "Área de Cliente", "Na 1ª visita preenche o perfil completo da empresa. Nas visitas seguintes entra rapidamente pelo NIF."),
            ("02", "Contexto do Projeto", "Indica ou atualiza o programa de apoio, objetivo, fase e níveis TRL, MRL e SRL da candidatura."),
            ("03", "Questionário RIAT IA", "Responde apenas às dimensões críticas selecionadas pela IA para o perfil da organização e projeto."),
            ("04", "Relatório PDF e Histórico", "Consulta o gráfico radar, ações prioritárias, exporta em PDF/CSV e acede ao histórico SQL."),
        ],
        "home_phases_eyebrow": "Fases de utilização",
        "home_phases_title": "Quando utilizar o RIATOTAI?",
        "home_phases_sub": "A auditoria adapta-se a três momentos distintos do ciclo de vida do projeto.",
        "home_phases": [
            ("1", "Conceção e Escopo", "Avaliação inicial da ideia para estruturar ética, inclusão de stakeholders e conformidade legal desde o início."),
            ("2", "Execução e Desenvolvimento", "Monitorização intermédia (25% a 75%) para ajustar governança, transparência, eco-design e viabilidade."),
            ("3", "Pré-Lançamento e Mercado", "Validação final de industrialização, transição circular, propriedade intelectual e exploração comercial."),
        ],
        "home_dims_eyebrow": "Critérios de avaliação",
        "home_dims_title": "As 16 dimensões do referencial RIAT",
        "home_dims_sub": "O motor de IA filtra dinamicamente estas 16 dimensões consoante a caracterização do candidato.",
        # Área de Cliente
        "client_eyebrow": "Área de Cliente",
        "client_title": "Identificação e Caracterização do Candidato",
        "client_sub": "Aceda a uma conta existente pelo NIF ou registe a empresa na primeira visita para personalizar o questionário RIAT.",
        "tab_existing_client": "Já sou cliente (Acesso rápido)",
        "tab_new_client": "1ª visita — Registar nova empresa",
        "login_select_lbl": "Selecionar empresa registada na base de dados SQL",
        "btn_login_select": "Entrar com empresa selecionada",
        "login_nif_lbl": "Ou aceder diretamente pelo NIF (9 dígitos)",
        "btn_login_nif": "Entrar por NIF",
        "nif_not_found": "Não foi encontrada nenhuma empresa com esse NIF. Registe-a no separador '1ª visita'.",
        "client_welcome": "Sessão ativa na Área de Cliente",
        "client_history_count": "{n} avaliação(ões) guardada(s) no histórico SQL",
        "btn_logout": "Terminar Sessão",
        "btn_view_client_history": "Ver histórico",
        "tab_quick_eval": "Nova avaliação RIAT (sem repetir caracterização)",
        "tab_edit_profile": "Editar dados de caracterização da empresa",
        "quick_eval_info": (
            "O perfil estrutural da empresa já se encontra guardado na base de dados SQL. "
            "Confirme apenas os dados do projeto atual e os níveis de maturidade para a IA otimizar o questionário RIAT."
        ),
        "sec_company_data": "Dados gerais da empresa",
        "sec_structural_data": "Capacidade estrutural, equipa e finanças",
        "sec_project_data": "Dados do projeto e maturidade (para otimização IA)",
        "lbl_company_name": "Nome da empresa",
        "lbl_nif": "NIF",
        "lbl_sector": "Setor de atividade",
        "lbl_cae": "CAE principal",
        "lbl_region": "Região (NUTS II)",
        "lbl_founded": "Ano de constituição",
        "lbl_website": "Website",
        "lbl_size": "Dimensão da empresa",
        "lbl_employees": "Número de trabalhadores",
        "lbl_higher_ed": "Colaboradores com formação superior",
        "lbl_turnover": "Volume de negócios (último ano)",
        "lbl_exports": "Peso das exportações no volume de negócios",
        "lbl_autonomy": "Autonomia financeira (capitais próprios / ativo)",
        "lbl_prev_funding": "Experiência anterior em apoios públicos",
        "lbl_contact_name": "Responsável pela avaliação",
        "lbl_contact_role": "Função na empresa",
        "lbl_contact_email": "Email de contacto",
        "lbl_activity_desc": "Breve descrição da atividade e produtos/serviços da empresa (para a IA afinar o questionário)",
        "lbl_proj_name": "Nome / Acrónimo do Projeto",
        "lbl_project_desc": "Breve descrição do projeto a candidatar (objetivo técnico, inovação e mercado)",
        "lbl_program": "Programa / aviso de candidatura",
        "lbl_investment": "Investimento previsto",
        "lbl_objective": "Objetivo principal do investimento",
        "lbl_scope": "Âmbito da inovação proposta",
        "lbl_phase": "Fase atual do projeto",
        "maturity_title": "**Níveis de Maturidade (Escala 1 a 9):**",
        "trl_label": "TRL (Tecnologia)",
        "mrl_label": "MRL (Mercado)",
        "srl_label": "SRL (Sociedade)",
        "maturity_stages": {
            "TRL": ("Investigação", "Validação", "Implementação"),
            "MRL": ("Identificação", "Validação", "Comercialização"),
            "SRL": ("Consciencialização", "Co-design", "Adoção Social"),
        },
        "btn_register_and_start": "Guardar perfil na base de dados SQL e iniciar RIAT",
        "btn_update_profile": "Atualizar perfil da empresa na base de dados SQL",
        "btn_launch_riat": "Otimizar questionário RIAT com IA e avançar",
        "err_required": "Preencha pelo menos o Nome da empresa e o NIF (9 dígitos).",
        "msg_profile_updated": "Perfil da empresa atualizado com sucesso na base de dados SQL.",
        # Questionário RIAT
        "q_eyebrow": "Questionário RIAT Otimizado",
        "q_title": "Avaliação de Maturidade e Inovação Responsável",
        "q_sub": "Responda às afirmações selecionadas pela IA para o perfil da sua empresa e projeto.",
        "q_no_client": "Para preencher o questionário RIAT otimizado, aceda primeiro à Área de Cliente e identifique ou registe a empresa.",
        "btn_goto_client": "Ir para a Área de Cliente",
        "ai_reasons_title": "Critérios aplicados pela IA na otimização ({n} de 16 dimensões selecionadas)",
        "ai_mode_gemini": "Motor ativo: IA Generativa (Gemini API) — perguntas afinadas ao perfil, CAE e projeto",
        "ai_mode_rules": "Motor ativo: Modo Local (Regras) — configure GEMINI_API_KEY no ficheiro .env para perguntas personalizadas por IA",
        "ai_generating_q": "A gerar questionário RIAT personalizado com Gemini IA...",
        "ai_generating_rep": "A analisar respostas e gerar recomendações com Gemini IA...",
        "lbl_justification": "Evidência ou justificação opcional (ajuda a IA a personalizar o relatório)",
        "ai_inconsistencies_title": "Alertas de coerência detetados pela IA:",
        "lbl_ai_engine": "Motor de otimização",
        "scale_1": "Discordo Totalmente / Inexistente",
        "scale_4": "Em Desenvolvimento / Implementação Parcial",
        "scale_7": "Concordo Plenamente / Prática Estabelecida",
        "scored_criterion": "Critério pontuado ({idx} de {total})",
        "ai_guidance": "Orientação IA:",
        "slider_label": "Grau de Cumprimento ({dim})",
        "slider_help": "1 = Discordo Totalmente / Inexistente; 7 = Concordo Plenamente / Prática Estabelecida",
        "btn_submit_riat": "Submeter avaliação, guardar histórico e gerar relatório",
        "btn_back_client": "Voltar à Área de Cliente",
        # Relatórios e Histórico
        "rep_eyebrow": "Relatórios e Histórico SQL",
        "rep_title": "Relatório de Auditoria e Exportação PDF",
        "rep_empty": "Ainda não abriu nenhum relatório nesta sessão. Selecione uma avaliação no histórico abaixo ou realize uma nova avaliação.",
        "level_high": "ALTO",
        "level_mid": "MÉDIO",
        "level_low": "BAIXO",
        "status_high": "Excelente maturidade de inovação responsável. Forte probabilidade de aprovação de financiamento.",
        "status_mid": "Maturidade intermédia. O projeto tem bom potencial, mas necessita de mitigar lacunas críticas.",
        "status_low": "Maturidade insuficiente. Risco elevado de chumbo da candidatura por falta de práticas responsáveis.",
        "global_score": "pontuação global",
        "level_prefix": "Nível",
        "avg_prefix": "Média",
        "id_heading": "Identificação e Caracterização",
        "lbl_criteria_eval": "Critérios avaliados",
        "lbl_maturity": "Maturidade",
        "criteria_count_fmt": "{n} de 16 dimensões RIAT",
        "lbl_total_score": "Pontuação total",
        "points_fmt": "{total} / {max_pts} pontos",
        "lbl_code": "Código do relatório",
        "lbl_date": "Data de submissão",
        "ai_box_title": "Análise RIATOTAI",
        "ai_box_note": "Síntese gerada automaticamente a partir da caracterização do cliente e das respostas RIAT.",
        "radar_heading": "Perfil de Maturidade — Gráfico Radar RIAT",
        "radar_benchmark": "Benchmark de Aprovação (5.5)",
        "bars_heading": "Pontuação por dimensão",
        "legend_low": "Baixo (1-2)",
        "legend_mid": "Médio (3-4)",
        "legend_high": "Alto (5-7)",
        "recs_heading": "Recomendações Prioritárias",
        "prio_high": "Alta",
        "prio_mid": "Média",
        "current_score_fmt": "Pontuação atual: {score}/7",
        "expander_title_fmt": "Plano de ação — Reforçar {dim} ({score}/7)",
        "rec_action_label": "**Ação Recomendada:**",
        "rec_dossier_tip": (
            "*Sugestão para o Dossier de Candidatura:* Integrar um capítulo formal dedicado "
            "a esta métrica, indicando metas quantitativas e parceiros de suporte."
        ),
        "recs_none": "Sem recomendações críticas: todas as dimensões avaliadas cumprem o patamar de excelência (>= 5/7)!",
        "strengths_heading": "Pontos fortes",
        "strengths_none": "Ainda não existem dimensões avaliadas com pontuação igual ou superior a 5/7.",
        "btn_download_pdf": "Exportar Relatório em PDF (.pdf)",
        "btn_download_csv": "Exportar Respostas (.csv)",
        "csv_cols": ["Dimensao", "Pontuacao"],
        "btn_new_eval": "Nova avaliação na Área de Cliente",
        "btn_back_client_short": "Voltar",
        "hist_title": "Histórico de Avaliações Guardadas (Base de Dados SQL)",
        "hist_search_code": "Abrir relatório por código (ex.: ABCD-1234)",
        "btn_search_code": "Procurar código",
        "code_not_found": "Código não encontrado na base de dados.",
        "hist_filter_client": "Mostrar apenas avaliações do cliente ativo",
        "hist_empty": "Não existem avaliações registadas para os filtros atuais.",
        "btn_open_report": "Abrir",
        "btn_delete_report": "Apagar",
        # Sobre
        "about_eyebrow": "Sobre o projeto",
        "about_title": "Sobre o RIATOTAI",
        "about_sub": "RIAT Optimization Through Artificial Intelligence — Metodologia, cálculo e arquitetura.",
        "about_obj_title": "Objetivo e Âmbito",
        "about_obj_text": (
            "O RIATOTAI é uma plataforma de autoavaliação concebida para apoiar empresas e entidades "
            "de I&D na preparação de candidaturas a financiamentos competitivos. A ferramenta recolhe "
            "a caracterização da organização na Área de Cliente e aplica regras inteligentes sobre as "
            "16 dimensões do referencial RIAT para focar o diagnóstico nos critérios com maior impacto na avaliação."
        ),
        "about_calc_title": "Como funciona a otimização IA e o cálculo da pontuação?",
        "about_calc_text": (
            "Com base na fase do projeto, níveis TRL/MRL/SRL, setor, dimensão, intensidade exportadora, "
            "autonomia financeira e programa de apoio, o motor de IA filtra as dimensões mais críticas. "
            "Cada afirmação é avaliada de 1 a 7. A pontuação global corresponde à percentagem face ao máximo "
            "possível, classificando a prontidão em Baixo (< 50%), Médio (50% a 74%) ou Alto (>= 75%)."
        ),
        "about_levels_title": "Níveis de preparação",
        "about_levels": [
            ("Baixo (< 50%)", "Maturidade insuficiente; recomenda-se trabalho preparatório significativo antes da submissão."),
            ("Médio (50% - 74%)", "Base sólida, mas existem lacunas críticas que podem penalizar a pontuação de mérito."),
            ("Alto (>= 75%)", "Elevada maturidade de inovação responsável e forte alinhamento com o benchmark europeu."),
        ],
        "about_scale_title": "Escala de maturidade (1 a 7)",
        "tbl_level": "Nível",
        "tbl_desc": "Descrição",
        "about_scale_rows": [
            ("1 - 2", "Inexistente / Inicial", "Sem prática formal ou apenas ações pontuais sem documentação."),
            ("3 - 4", "Em desenvolvimento", "Práticas parcialmente implementadas, ainda sem metas quantitativas."),
            ("5 - 6", "Consolidado", "Processos documentados, acompanhados e alinhados com o benchmark (5.5)."),
            ("7", "Otimizado", "Prática estabelecida, auditada e melhorada de forma contínua."),
        ],
        "about_sql_title": "Base de Dados SQL e Exportação PDF",
        "about_sql_text": (
            "Os perfis das empresas clientes e todo o histórico de avaliações são armazenados de forma "
            "relacional numa base de dados SQL (SQLite em riatotai.db). Esta abordagem elimina a necessidade "
            "de repetir a caracterização da empresa em visitas posteriores e garante rastreabilidade integral, "
            "permitindo exportar qualquer relatório histórico para PDF ou CSV."
        ),
        "footer_text": "Ferramenta de autoavaliação para a preparação de candidaturas a apoios. Copyright (c) RIATOTAI 2026",
    },
    "EN": {
        "theme_light": "Light",
        "theme_dark": "Dark",
        "nav_home": "Home",
        "nav_client": "Client Area",
        "nav_questionnaire": "RIAT Questionnaire",
        "nav_reports": "Reports",
        "nav_about": "About",
        "active_client_lbl": "Active client",
        "no_client_lbl": "No client selected",
        "hero_tag": "RIAT Optimization Through Artificial Intelligence",
        "hero_title_lead": "Assess and optimize ",
        "hero_title_accent": "responsible innovation",
        "hero_title_tail": " in your proposal",
        "hero_desc": (
            "Intelligent self-assessment platform built on the RIAT framework. "
            "Register your company profile once, let AI select the critical dimensions for your "
            "project, get prioritized recommendations, and export executive PDF reports."
        ),
        "btn_home_client": "Go to Client Area",
        "btn_home_about": "Learn more about the project",
        "home_what_eyebrow": "What is RIATOTAI?",
        "home_what_title": "Intelligent diagnostics for funding applications",
        "home_what_p1": (
            "RIATOTAI combines the RIAT (Responsible Innovation Assessment Tool) framework with "
            "AI-driven optimization to help companies and research centers align funding proposals "
            "with ethical, social, environmental, and market expectations in programs like Horizon Europe, PRR, and PT2030."
        ),
        "home_what_p2": (
            "Rather than making value judgments, the platform supports continuous improvement, highlights "
            "critical gaps before submission, and tracks historical progress in a SQL database."
        ),
        "home_benefits": [
            ("Persistent client area", "Company characterization is saved in SQL on your first visit; returning visits skip straight to assessment."),
            ("AI-driven optimization", "Selects critical dimensions from the 16 RIAT metrics based on sector, TRL/MRL/SRL, company size, and funding program."),
            ("Executive PDF reporting", "Generates automated narrative synthesis, radar chart, prioritized actions, and instant PDF/CSV export."),
            ("SQL audit history", "Stores every answer and score under a unique report code to track progress across funding proposals."),
        ],
        "home_how_eyebrow": "How it works",
        "home_how_title": "Four steps to your PDF report",
        "home_steps": [
            ("01", "Client Area", "On your first visit, complete the company profile. On returning visits, sign in quickly via Tax ID (NIF)."),
            ("02", "Project Context", "Confirm or update the funding program, objective, phase, and TRL/MRL/SRL maturity levels."),
            ("03", "AI RIAT Questionnaire", "Answer only the critical dimensions selected dynamically by AI for your profile and project."),
            ("04", "PDF Report & History", "Explore the radar chart, priority actions, export to PDF/CSV, and browse SQL history."),
        ],
        "home_phases_eyebrow": "Project phases",
        "home_phases_title": "When should you use RIATOTAI?",
        "home_phases_sub": "The assessment adapts to three distinct stages of the project lifecycle.",
        "home_phases": [
            ("1", "Concept & Scoping", "Early evaluation of the idea to embed ethics, stakeholder co-design, and regulatory alignment from day one."),
            ("2", "Execution & Development", "Mid-stage review (25% to 75%) to strengthen governance, open science, eco-design, and economic viability."),
            ("3", "Pre-Launch & Go-to-Market", "Final readiness check covering industrial scaling, circularity, IP protection, and commercialization."),
        ],
        "home_dims_eyebrow": "Evaluation criteria",
        "home_dims_title": "The 16 RIAT framework dimensions",
        "home_dims_sub": "The AI engine dynamically filters these 16 dimensions according to candidate profiling.",
        # Client Area
        "client_eyebrow": "Client Area",
        "client_title": "Candidate Identification and Characterization",
        "client_sub": "Sign in with an existing Tax ID (NIF) or register your company on your first visit to personalize the RIAT assessment.",
        "tab_existing_client": "Existing client (Quick sign-in)",
        "tab_new_client": "1st visit — Register new company",
        "login_select_lbl": "Select registered company from SQL database",
        "btn_login_select": "Sign in with selected company",
        "login_nif_lbl": "Or sign in directly by Tax ID / NIF (9 digits)",
        "btn_login_nif": "Sign in by NIF",
        "nif_not_found": "No company found with that Tax ID / NIF. Please register under '1st visit'.",
        "client_welcome": "Active Client Area Session",
        "client_history_count": "{n} assessment(s) stored in SQL history",
        "btn_logout": "Sign Out",
        "btn_view_client_history": "View history",
        "tab_quick_eval": "New RIAT assessment (skip characterization)",
        "tab_edit_profile": "Edit company characterization profile",
        "quick_eval_info": (
            "Your structural company profile is already saved in the SQL database. "
            "Simply confirm the current project parameters and maturity levels so AI can optimize the RIAT questionnaire."
        ),
        "sec_company_data": "General company details",
        "sec_structural_data": "Structural capacity, team, and finance",
        "sec_project_data": "Project parameters and maturity (for AI optimization)",
        "lbl_company_name": "Company name",
        "lbl_nif": "Tax ID (NIF)",
        "lbl_sector": "Activity sector",
        "lbl_cae": "Primary NACE / CAE code",
        "lbl_region": "Region (NUTS II)",
        "lbl_founded": "Year founded",
        "lbl_website": "Website",
        "lbl_size": "Company size",
        "lbl_employees": "Number of employees",
        "lbl_higher_ed": "Staff with higher education",
        "lbl_turnover": "Annual turnover (last fiscal year)",
        "lbl_exports": "Exports share of turnover",
        "lbl_autonomy": "Financial autonomy (equity / total assets)",
        "lbl_prev_funding": "Previous public funding experience",
        "lbl_contact_name": "Assessment lead name",
        "lbl_contact_role": "Role in company",
        "lbl_contact_email": "Contact email",
        "lbl_activity_desc": "Brief description of company activity and products/services (helps AI tailor questions)",
        "lbl_proj_name": "Project Name / Acronym",
        "lbl_project_desc": "Brief project description (technical innovation, target market, expected impact)",
        "lbl_program": "Funding program / call",
        "lbl_investment": "Planned investment",
        "lbl_objective": "Primary investment objective",
        "lbl_scope": "Scope of proposed innovation",
        "lbl_phase": "Current project phase",
        "maturity_title": "**Maturity Levels (Scale 1 to 9):**",
        "trl_label": "TRL (Technology)",
        "mrl_label": "MRL (Market)",
        "srl_label": "SRL (Society)",
        "maturity_stages": {
            "TRL": ("Research", "Validation", "Deployment"),
            "MRL": ("Identification", "Validation", "Commercialization"),
            "SRL": ("Awareness", "Co-design", "Social Adoption"),
        },
        "btn_register_and_start": "Save profile to SQL database and start RIAT",
        "btn_update_profile": "Update company profile in SQL database",
        "btn_launch_riat": "Optimize RIAT questionnaire with AI and proceed",
        "err_required": "Please enter at least the Company Name and Tax ID (NIF).",
        "msg_profile_updated": "Company profile successfully updated in the SQL database.",
        # Questionnaire
        "q_eyebrow": "Optimized RIAT Questionnaire",
        "q_title": "Responsible Innovation Maturity Assessment",
        "q_sub": "Rate the statements selected by AI for your company and project profile.",
        "q_no_client": "To complete the AI-optimized RIAT questionnaire, please visit the Client Area first to sign in or register your company.",
        "btn_goto_client": "Go to Client Area",
        "ai_reasons_title": "AI optimization rationale ({n} of 16 dimensions selected)",
        "ai_mode_gemini": "Active engine: Generative AI (Gemini API) — questions tailored to profile, NACE/CAE, and project",
        "ai_mode_rules": "Active engine: Local Rules Mode — set GEMINI_API_KEY in .env to enable AI-tailored questions",
        "ai_generating_q": "Generating tailored RIAT questionnaire with Gemini AI...",
        "ai_generating_rep": "Analyzing responses and generating recommendations with Gemini AI...",
        "lbl_justification": "Optional evidence or justification (helps AI personalize the report)",
        "ai_inconsistencies_title": "Consistency alerts detected by AI:",
        "lbl_ai_engine": "Optimization engine",
        "scale_1": "Strongly Disagree / Non-existent",
        "scale_4": "In Development / Partial Implementation",
        "scale_7": "Strongly Agree / Established Practice",
        "scored_criterion": "Scored criterion ({idx} of {total})",
        "ai_guidance": "AI Guidance:",
        "slider_label": "Compliance Level ({dim})",
        "slider_help": "1 = Strongly Disagree / Non-existent; 7 = Strongly Agree / Established Practice",
        "btn_submit_riat": "Submit assessment, save to history, and generate report",
        "btn_back_client": "Back to Client Area",
        # Reports & History
        "rep_eyebrow": "Reports and SQL History",
        "rep_title": "Audit Report and PDF Export",
        "rep_empty": "No report is currently open in this session. Select an assessment from the SQL history below or start a new assessment.",
        "level_high": "HIGH",
        "level_mid": "MEDIUM",
        "level_low": "LOW",
        "status_high": "Excellent responsible innovation maturity. Strong likelihood of funding approval.",
        "status_mid": "Intermediate maturity. The project shows solid potential but needs to address critical gaps.",
        "status_low": "Insufficient maturity. High risk of proposal rejection due to missing responsible practices.",
        "global_score": "overall score",
        "level_prefix": "Level",
        "avg_prefix": "Average",
        "id_heading": "Identification and Profile",
        "lbl_criteria_eval": "Evaluated criteria",
        "lbl_maturity": "Maturity",
        "criteria_count_fmt": "{n} of 16 RIAT dimensions",
        "lbl_total_score": "Total score",
        "points_fmt": "{total} / {max_pts} points",
        "lbl_code": "Report code",
        "lbl_date": "Submission date",
        "ai_box_title": "RIATOTAI Analysis",
        "ai_box_note": "Summary automatically generated from client profiling and RIAT responses.",
        "radar_heading": "Maturity Profile — RIAT Radar Chart",
        "radar_benchmark": "Approval Benchmark (5.5)",
        "bars_heading": "Score by dimension",
        "legend_low": "Low (1-2)",
        "legend_mid": "Medium (3-4)",
        "legend_high": "High (5-7)",
        "recs_heading": "Priority Recommendations",
        "prio_high": "High",
        "prio_mid": "Medium",
        "current_score_fmt": "Current score: {score}/7",
        "expander_title_fmt": "Action plan — Strengthen {dim} ({score}/7)",
        "rec_action_label": "**Recommended Action:**",
        "rec_dossier_tip": (
            "*Proposal Dossier Tip:* Include a dedicated formal section for this metric, "
            "specifying quantitative targets and supporting partners."
        ),
        "recs_none": "No critical recommendations: all evaluated dimensions meet the excellence threshold (>= 5/7)!",
        "strengths_heading": "Strengths",
        "strengths_none": "No evaluated dimensions have reached a score of 5/7 or higher yet.",
        "btn_download_pdf": "Export Report as PDF (.pdf)",
        "btn_download_csv": "Export Answers (.csv)",
        "csv_cols": ["Dimension", "Score"],
        "btn_new_eval": "New assessment in Client Area",
        "btn_back_client_short": "Back",
        "hist_title": "Saved Assessment History (SQL Database)",
        "hist_search_code": "Open report by code (e.g., ABCD-1234)",
        "btn_search_code": "Find code",
        "code_not_found": "Report code not found in the database.",
        "hist_filter_client": "Show only active client assessments",
        "hist_empty": "No saved assessments match the current filter.",
        "btn_open_report": "Open",
        "btn_delete_report": "Delete",
        # About
        "about_eyebrow": "About the project",
        "about_title": "About RIATOTAI",
        "about_sub": "RIAT Optimization Through Artificial Intelligence — Methodology, scoring, and architecture.",
        "about_obj_title": "Objective and Scope",
        "about_obj_text": (
            "RIATOTAI is a self-assessment platform built to support companies and R&D organizations "
            "preparing competitive grant proposals. It captures company characterization in the Client Area "
            "and applies AI selection rules over the 16 RIAT dimensions so candidates focus on the criteria "
            "with highest merit impact."
        ),
        "about_calc_title": "How do AI optimization and scoring work?",
        "about_calc_text": (
            "Based on project phase, TRL/MRL/SRL maturity, sector, company size, export intensity, "
            "financial autonomy, and funding program, the AI engine filters critical dimensions. "
            "Each statement is rated from 1 to 7. Overall score is normalized to a percentage of the maximum "
            "possible score, classifying readiness as Low (< 50%), Medium (50%-74%), or High (>= 75%)."
        ),
        "about_levels_title": "Readiness levels",
        "about_levels": [
            ("Low (< 50%)", "Insufficient maturity; substantial preparatory work is recommended prior to submission."),
            ("Medium (50% - 74%)", "Solid foundation, but critical gaps remain that could lower evaluation scores."),
            ("High (>= 75%)", "High responsible innovation maturity and strong alignment with European benchmarks."),
        ],
        "about_scale_title": "Maturity scale (1 to 7)",
        "tbl_level": "Level",
        "tbl_desc": "Description",
        "about_scale_rows": [
            ("1 - 2", "Non-existent / Initial", "No formal practice or only ad-hoc undocumented initiatives."),
            ("3 - 4", "In development", "Partially implemented practices without quantitative targets yet."),
            ("5 - 6", "Consolidated", "Documented, monitored practices aligned with the 5.5 benchmark."),
            ("7", "Optimized", "Established practice continuously audited and improved."),
        ],
        "about_sql_title": "SQL Database and PDF Export",
        "about_sql_text": (
            "Client company profiles and complete assessment histories are stored relationally in a SQL "
            "database (SQLite in riatotai.db). Returning clients skip repetitive company questionnaires and "
            "retain full traceability, with one-click export of any historical report to PDF or CSV."
        ),
        "footer_text": "Self-assessment tool for funding proposal preparation. Copyright (c) RIATOTAI 2026",
    },
}

# --- ESTADO DA SESSÃO ---
_DEFAULTS = {
    "page": "home",
    "theme": "light",
    "lang": "PT",
    "active_company_id": None,
    "active_project": None,
    "selected_dimensions": [],
    "ai_reasons": [],
    "custom_questions": {},
    "ai_mode": "rules",
    "ai_error": None,
    "answers": {},
    "justifications": {},
    "current_report_code": None,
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
    """Termina a sessão do cliente ativo e limpa os dados da auditoria atual."""
    st.session_state.active_company_id = None
    st.session_state.active_project = None
    st.session_state.selected_dimensions = []
    st.session_state.ai_reasons = []
    st.session_state.custom_questions = {}
    st.session_state.ai_mode = "rules"
    st.session_state.ai_error = None
    st.session_state.answers = {}
    st.session_state.justifications = {}
    st.session_state.current_report_code = None
    if st.session_state.page in ("questionnaire", "reports"):
        st.session_state.page = "client"


# --- ESTILOS E COMPONENTES VISUAIS ---
def _load_logo_data_uri(logo_path: Path) -> str:
    encoded = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _inject_styles(theme: str) -> None:
    is_dark = theme == "dark"
    if is_dark:
        palette_vars = """
  --primary: #008bbe;
  --primary-dark: #2aa3d6;
  --primary-light: #5ec4ea;
  --primary-soft: rgba(0, 139, 190, 0.18);
  --brand-blue: #2aa3d6;
  --navy: #002d46;
  --ink: #e6eef6;
  --text: #dce6f0;
  --muted: #9fb0c2;
  --border: #243b53;
  --bg: #0b1520;
  --surface: #122232;
  --surface-alt: #0e1a27;
  --strength-bg: rgba(25, 135, 84, 0.16);
  --prio-alta-bg: rgba(220, 53, 69, 0.22);
  --prio-alta-fg: #ff8a95;
  --prio-media-bg: rgba(230, 167, 0, 0.22);
  --prio-media-fg: #ffd166;
  --shadow: 0 8px 26px rgba(0, 0, 0, 0.35);
"""
        dark_overrides = """
[data-testid="stHeader"] {
  background: rgba(11, 21, 32, 0.92) !important;
}
.stApp p, .stApp li, .stApp label, .stApp [data-testid="stWidgetLabel"] p {
  color: var(--text) !important;
}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {
  color: var(--muted) !important;
}
.stApp [data-baseweb="input"],
.stApp [data-baseweb="base-input"],
.stApp [data-baseweb="select"] > div {
  background-color: var(--surface-alt) !important;
  border-color: var(--border) !important;
  color: var(--ink) !important;
}
.stApp input, .stApp [data-baseweb="select"] span {
  color: var(--ink) !important;
}
[data-baseweb="popover"], [role="listbox"], [role="option"] {
  background-color: var(--surface) !important;
  color: var(--ink) !important;
}
.stApp [data-testid="stExpander"] {
  background: var(--surface-alt) !important;
  border-color: var(--border) !important;
}
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary p {
  color: var(--ink) !important;
}
.stApp [data-testid="stTabs"] button {
  color: var(--muted) !important;
}
.stApp [data-testid="stTabs"] button[aria-selected="true"] {
  color: var(--primary-light) !important;
}
.stApp [data-testid="stSlider"] [data-testid="stTickBarMin"],
.stApp [data-testid="stSlider"] [data-testid="stTickBarMax"],
.stApp [data-testid="stThumbValue"] {
  color: var(--muted) !important;
}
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
  --muted: #6c757d;
  --border: #dee2e6;
  --bg: #f8f9fa;
  --surface: #ffffff;
  --surface-alt: #f8f9fa;
  --strength-bg: #f4fbf7;
  --prio-alta-bg: #fde8ea;
  --prio-alta-fg: #dc3545;
  --prio-media-bg: #fff5d6;
  --prio-media-fg: #9a6b00;
  --shadow: 0 6px 24px rgba(0, 45, 70, 0.08);
"""
        dark_overrides = ""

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

.stApp {{
  background: var(--bg);
  font-family: 'Inter', system-ui, sans-serif;
  color: var(--text);
}}

.block-container {{
  max-width: 1180px;
  padding-top: 1.15rem;
  padding-bottom: 2.5rem;
}}

h1, h2, h3, h4 {{
  font-family: 'Space Grotesk', 'Inter', sans-serif !important;
  color: var(--ink);
}}

{dark_overrides}

.brand {{
  display: inline-flex;
  align-items: center;
  gap: 12px;
}}

.brand-logo {{
  height: 40px;
  width: auto;
}}

.brand-text {{
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-weight: 700;
  font-size: 1.58rem;
  color: var(--brand-blue);
  letter-spacing: 0.04em;
  line-height: 1;
}}

.session-bar {{
  display: flex;
  align-items: center;
  padding: 2px 2px;
  margin: 4px 0 8px 0;
}}

.client-status-pill {{
  display: inline-block;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--primary-dark);
  background: var(--primary-soft);
  border: 1px solid rgba(0, 139, 190, 0.25);
  padding: 5px 14px;
  border-radius: 99px;
}}

.site-hero {{
  background: radial-gradient(circle at 85% 20%, rgba(94, 196, 234, 0.25), transparent 45%),
              linear-gradient(135deg, #002d46 0%, #00456b 100%);
  color: #ffffff;
  border-radius: 18px;
  padding: 38px 40px;
  margin-top: 0.5rem;
  margin-bottom: 1.5rem;
  box-shadow: var(--shadow);
}}

.hero-inner {{
  display: grid;
  grid-template-columns: 1.45fr 0.75fr;
  gap: 36px;
  align-items: center;
}}

.hero-tag {{
  display: inline-block;
  font-size: 0.76rem;
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--primary-light);
  border: 1px solid rgba(94, 196, 234, 0.4);
  padding: 4px 12px;
  border-radius: 99px;
  margin-bottom: 14px;
}}

.site-hero h1 {{
  color: #ffffff !important;
  font-size: clamp(1.75rem, 3.3vw, 2.55rem);
  line-height: 1.18;
  margin: 0 0 12px 0;
}}

.site-hero h1 span {{
  color: var(--primary-light);
}}

.site-hero p {{
  font-size: 1rem;
  color: rgba(255, 255, 255, 0.85) !important;
  margin: 0;
  max-width: 640px;
}}

.hero-visual {{
  display: flex;
  justify-content: center;
  align-items: center;
}}

.hero-visual img {{
  height: 165px;
  width: auto;
  filter: drop-shadow(0 0 28px rgba(94, 196, 234, 0.48));
  animation: glow 4s ease-in-out infinite;
}}

@keyframes glow {{
  50% {{
    filter: drop-shadow(0 0 46px rgba(94, 196, 234, 0.82));
    transform: translateY(-5px);
  }}
}}

[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stForm"] {{
  background: var(--surface);
  border: 1px solid var(--border) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow);
  padding: 1.15rem 1.35rem;
}}

.eyebrow {{
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--primary-dark);
  margin-bottom: 4px;
}}

.section-title {{
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--ink);
  margin: 0 0 6px 0;
}}

.section-head-inline {{
  margin-bottom: 1rem;
}}

.form-section-title {{
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-weight: 600;
  font-size: 1.03rem;
  color: var(--primary-dark);
  border-bottom: 1px solid var(--border);
  padding-bottom: 8px;
  margin: 8px 0 14px 0;
}}

.muted {{
  color: var(--muted) !important;
}}

.small {{
  font-size: 0.875rem;
}}

/* Home cards */
.benefit-list {{
  display: flex;
  flex-direction: column;
  gap: 10px;
}}

.benefit-item {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 4px solid var(--primary);
  border-radius: 10px;
  padding: 12px 16px;
}}

.benefit-item strong {{
  display: block;
  color: var(--ink);
  font-size: 0.96rem;
  margin-bottom: 2px;
}}

.benefit-item span {{
  font-size: 0.86rem;
  color: var(--muted);
}}

.step-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: var(--shadow);
  height: 100%;
}}

.step-badge {{
  display: inline-block;
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-weight: 700;
  font-size: 0.82rem;
  color: #ffffff;
  background: var(--primary);
  padding: 4px 10px;
  border-radius: 8px;
  margin-bottom: 10px;
}}

.step-card h4 {{
  margin: 0 0 6px 0;
  font-size: 1.04rem;
}}

.step-card p {{
  margin: 0;
  font-size: 0.88rem;
  color: var(--muted);
}}

.phase-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-top: 4px solid var(--primary);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: var(--shadow);
  height: 100%;
}}

.phase-num {{
  display: inline-grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--primary-soft);
  color: var(--primary-dark);
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-weight: 700;
  margin-bottom: 8px;
}}

.dim-chip {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
  height: 100%;
}}

.dim-chip h4 {{
  font-size: 0.98rem;
  margin: 0 0 4px 0;
}}

.dim-chip p {{
  font-size: 0.85rem;
  color: var(--muted);
  margin: 0;
}}

.code-badge {{
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--primary-dark);
  background: var(--primary-soft);
  padding: 2px 8px;
  border-radius: 6px;
  margin-left: 6px;
}}

/* Cliente ativo & Maturidade */
.client-banner {{
  background: linear-gradient(135deg, #002d46 0%, #00456b 100%);
  color: #ffffff;
  border-radius: var(--radius);
  padding: 20px 24px;
  margin-bottom: 1rem;
}}

.client-banner h3 {{
  color: #ffffff !important;
  margin: 0 0 6px 0;
}}

.client-banner p {{
  color: rgba(255, 255, 255, 0.85) !important;
  margin: 0;
  font-size: 0.92rem;
}}

.maturity-preview {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-top: 10px;
}}

.maturity-pill {{
  background: var(--primary-soft);
  border: 1px solid rgba(0, 139, 190, 0.28);
  border-radius: 10px;
  padding: 8px 10px;
  text-align: center;
}}

.maturity-pill strong {{
  display: block;
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-size: 0.84rem;
  color: var(--ink);
}}

.maturity-pill span {{
  font-size: 0.75rem;
  color: var(--primary-dark);
  font-weight: 600;
}}

/* Questionário */
.info-box {{
  background: var(--primary-soft);
  border-left: 4px solid var(--primary);
  padding: 14px 18px;
  border-radius: 8px;
  font-size: 0.92rem;
  color: var(--ink);
  margin-bottom: 12px;
}}

.scale-legend {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  font-size: 0.82rem;
  color: var(--muted);
  padding: 10px 14px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 8px;
  margin-bottom: 14px;
}}

.scale-legend b {{
  color: var(--ink);
}}

.q-head {{
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin-top: 8px;
  margin-bottom: 10px;
}}

.q-num {{
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: #006894;
  color: #ffffff;
  display: grid;
  place-items: center;
  font-size: 0.85rem;
  font-weight: 700;
  font-family: 'Space Grotesk', 'Inter', sans-serif;
}}

.q-text {{
  font-weight: 600;
  color: var(--ink);
  font-size: 1.02rem;
  line-height: 1.35;
}}

.q-type {{
  font-size: 0.78rem;
  color: var(--primary-dark);
  font-weight: 600;
  display: block;
  margin-top: 3px;
}}

.trl-desc {{
  margin-bottom: 10px;
  font-size: 0.875rem;
  color: var(--ink);
  background: var(--primary-soft);
  padding: 9px 14px;
  border-radius: 8px;
}}

/* Relatório */
.card-box {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 24px 26px;
  box-shadow: var(--shadow);
  height: 100%;
}}

.score-card {{
  text-align: center;
}}

.score-ring {{
  width: 190px;
  height: 190px;
  margin: 4px auto 12px;
  display: block;
}}

.level-badge {{
  display: inline-block;
  padding: 6px 18px;
  border-radius: 99px;
  font-weight: 700;
  color: #ffffff;
  font-size: 0.9rem;
  font-family: 'Space Grotesk', 'Inter', sans-serif;
}}

.kv {{
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 7px 20px;
  font-size: 0.91rem;
  margin: 0;
}}

.kv dt {{
  color: var(--muted);
  font-weight: 500;
}}

.kv dd {{
  margin: 0;
  font-weight: 600;
  color: var(--ink);
}}

.report-code {{
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  font-weight: 700;
  font-size: 0.95rem;
  letter-spacing: 0.08em;
  color: var(--primary-dark);
  background: var(--primary-soft);
  padding: 4px 12px;
  border-radius: 8px;
  display: inline-block;
  margin-top: 8px;
}}

.ai-box {{
  background: linear-gradient(135deg, #002d46, #00456b);
  color: #ffffff;
  border-radius: var(--radius);
  padding: 26px 30px;
  box-shadow: var(--shadow);
  margin: 1.25rem 0;
}}

.ai-box h3 {{
  color: #ffffff !important;
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0 0 12px 0;
  font-size: 1.2rem;
}}

.ai-box h3 img {{
  height: 28px;
  width: auto;
}}

.ai-box p {{
  color: rgba(255, 255, 255, 0.92) !important;
  margin: 0 0 10px 0;
  font-size: 0.94rem;
}}

.ai-box .ai-note {{
  font-size: 0.78rem;
  color: rgba(255, 255, 255, 0.65) !important;
  margin: 4px 0 0 0;
}}

.bars {{
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 8px;
}}

.bar-row {{
  display: grid;
  grid-template-columns: 155px 1fr 56px;
  gap: 12px;
  align-items: center;
  font-size: 0.88rem;
}}

.bar-name {{
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}

.bar-track {{
  height: 11px;
  background: var(--surface-alt);
  border-radius: 99px;
  overflow: hidden;
  border: 1px solid var(--border);
}}

.bar-fill {{
  height: 100%;
  border-radius: 99px;
}}

.bar-val {{
  font-weight: 700;
  text-align: right;
  color: var(--ink);
}}

.legend-levels {{
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 16px;
  font-size: 0.82rem;
  color: var(--muted);
}}

.legend-item {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
}}

.legend-dot {{
  width: 10px;
  height: 10px;
  border-radius: 3px;
  display: inline-block;
}}

.rec-list {{
  list-style: none;
  margin: 0 0 14px 0;
  padding: 0;
}}

.rec-list li {{
  display: flex;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--border);
  align-items: flex-start;
}}

.rec-list li:last-child {{
  border-bottom: 0;
}}

.prio {{
  flex-shrink: 0;
  font-size: 0.7rem;
  font-weight: 700;
  text-transform: uppercase;
  padding: 3px 10px;
  border-radius: 6px;
  letter-spacing: 0.05em;
}}

.prio-alta {{
  background: var(--prio-alta-bg);
  color: var(--prio-alta-fg);
}}

.prio-media {{
  background: var(--prio-media-bg);
  color: var(--prio-media-fg);
}}

.rec-dim {{
  font-size: 0.8rem;
  color: var(--muted);
  margin-top: 2px;
}}

.strength-list {{
  list-style: none;
  padding: 0;
  margin: 0;
}}

.strength-list li {{
  padding: 10px 14px;
  border-left: 3px solid var(--success);
  background: var(--strength-bg);
  border-radius: 0 8px 8px 0;
  margin-bottom: 8px;
  font-size: 0.88rem;
  color: var(--ink);
}}

/* Tabela simples na página Sobre */
table.about-tbl {{
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
  margin-top: 8px;
}}
table.about-tbl th {{
  text-align: left;
  padding: 10px;
  border-bottom: 2px solid var(--border);
  color: var(--muted);
  font-size: 0.78rem;
  text-transform: uppercase;
}}
table.about-tbl td {{
  padding: 10px;
  border-bottom: 1px solid var(--border);
  color: var(--ink);
}}

/* Rodapé */
.site-footer {{
  background: #0d141c;
  color: rgba(255, 255, 255, 0.75);
  border-radius: 14px;
  padding: 24px 30px;
  margin-top: 2.25rem;
  font-size: 0.86rem;
}}

.footer-inner {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}}

.footer-brand {{
  display: flex;
  align-items: center;
  gap: 12px;
}}

.footer-brand img {{
  height: 34px;
  width: auto;
}}

.footer-brand strong {{
  display: block;
  color: #ffffff;
  font-family: 'Space Grotesk', 'Inter', sans-serif;
  letter-spacing: 0.04em;
}}

.footer-brand span {{
  font-size: 0.8rem;
  color: rgba(255, 255, 255, 0.65);
}}

.site-footer p {{
  margin: 0;
  color: rgba(255, 255, 255, 0.7) !important;
}}

[data-testid="stFormSubmitButton"],
[data-testid="stFormSubmitButton"] > div {{
  display: flex !important;
  justify-content: flex-end !important;
  width: 100% !important;
}}

/* Botões */
button[kind="primary"],
[data-testid="stFormSubmitButton"] button {{
  background: var(--primary) !important;
  border: 2px solid var(--primary) !important;
  color: #ffffff !important;
  font-family: 'Inter', sans-serif !important;
  font-weight: 600 !important;
  border-radius: 10px !important;
}}

button[kind="primary"]:hover,
[data-testid="stFormSubmitButton"] button:hover {{
  background: #006894 !important;
  border-color: #006894 !important;
}}

button[kind="secondary"],
[data-testid="stDownloadButton"] button {{
  border-radius: 10px !important;
  border: 1.5px solid var(--border) !important;
  font-weight: 600 !important;
  color: var(--ink) !important;
  background: var(--surface) !important;
}}

button[kind="secondary"]:hover,
[data-testid="stDownloadButton"] button:hover {{
  border-color: var(--primary) !important;
  background: var(--primary-soft) !important;
  color: var(--primary-dark) !important;
}}

@media (max-width: 820px) {{
  .hero-inner {{
    grid-template-columns: 1fr;
  }}
  .hero-visual img {{
    height: 110px;
  }}
  .maturity-preview {{
    grid-template-columns: 1fr;
  }}
}}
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
    """Renderiza a barra de marca, botões tema/idioma e menu de navegação entre páginas."""
    with st.container(border=True):
        c_brand, c_tl, c_td, c_pt, c_en = st.columns(
            [4.8, 0.95, 0.95, 0.65, 0.65],
            gap="small",
            vertical_alignment="center",
        )
        with c_brand:
            st.markdown(
                f"""
<div class="brand">
<img src="{logo_blue_uri}" alt="RIATOTAI" class="brand-logo" />
<span class="brand-text">RIATOTAI</span>
</div>
""",
                unsafe_allow_html=True,
            )
        with c_tl:
            st.button(
                t["theme_light"],
                key="btn_theme_light",
                type="primary" if theme == "light" else "secondary",
                width="stretch",
                on_click=_set_theme,
                args=("light",),
            )
        with c_td:
            st.button(
                t["theme_dark"],
                key="btn_theme_dark",
                type="primary" if theme == "dark" else "secondary",
                width="stretch",
                on_click=_set_theme,
                args=("dark",),
            )
        with c_pt:
            st.button(
                "PT",
                key="btn_lang_pt",
                type="primary" if lang == "PT" else "secondary",
                width="stretch",
                on_click=_set_lang,
                args=("PT",),
            )
        with c_en:
            st.button(
                "EN",
                key="btn_lang_en",
                type="primary" if lang == "EN" else "secondary",
                width="stretch",
                on_click=_set_lang,
                args=("EN",),
            )

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        if active_company is not None:
            nav_items = [
                ("home", t["nav_home"]),
                ("client", t["nav_client"]),
                ("questionnaire", t["nav_questionnaire"]),
                ("reports", t["nav_reports"]),
                ("about", t["nav_about"]),
            ]
        else:
            nav_items = [
                ("home", t["nav_home"]),
                ("client", t["nav_client"]),
                ("about", t["nav_about"]),
            ]
        nav_cols = st.columns(len(nav_items), gap="small")
        for col, (p_key, p_label) in zip(nav_cols, nav_items):
            with col:
                st.button(
                    p_label,
                    key=f"nav_{p_key}",
                    type="primary" if page == p_key else "secondary",
                    width="stretch",
                    on_click=_set_page,
                    args=(p_key,),
                )


def _render_session_bar(active_company: dict[str, Any] | None, t: dict[str, Any]) -> None:
    """Renderiza o balão de estado do cliente fora do cabeçalho e o botão Terminar Sessão."""
    if active_company is not None:
        pill_text = f"{t['active_client_lbl']}: {html.escape(active_company['name'])} (NIF {html.escape(active_company['nif'])})"
        c_pill, c_logout = st.columns([4.8, 1.2], gap="small", vertical_alignment="center")
        with c_pill:
            st.markdown(f'<div class="session-bar"><span class="client-status-pill">{pill_text}</span></div>', unsafe_allow_html=True)
        with c_logout:
            st.button(
                t["btn_logout"],
                key="btn_terminate_session",
                type="secondary",
                width="stretch",
                on_click=_logout_client,
            )
    else:
        st.markdown(
            f'<div class="session-bar"><span class="client-status-pill">{html.escape(t["no_client_lbl"])}</span></div>',
            unsafe_allow_html=True,
        )


def _maturity_stage(score: int, scale_type: str, t: dict[str, Any]) -> str:
    low, mid, high = t["maturity_stages"][scale_type]
    if score <= 3:
        return low
    if score <= 6:
        return mid
    return high


def _render_maturity_preview(trl: int, mrl: int, srl: int, t: dict[str, Any]) -> None:
    st.markdown(
        f"""
<div class="maturity-preview">
<div class="maturity-pill"><strong>TRL {trl}/9</strong><span>{_maturity_stage(trl, "TRL", t)}</span></div>
<div class="maturity-pill"><strong>MRL {mrl}/9</strong><span>{_maturity_stage(mrl, "MRL", t)}</span></div>
<div class="maturity-pill"><strong>SRL {srl}/9</strong><span>{_maturity_stage(srl, "SRL", t)}</span></div>
</div>
""",
        unsafe_allow_html=True,
    )


def _render_home_page(logo_light_uri: str, lang: str, t: dict[str, Any]) -> None:
    """Página inicial (Welcome Page) inspirada em viewHome do site."""
    st.markdown(
        f"""
<section class="site-hero">
<div class="hero-inner">
<div>
<span class="hero-tag">{t["hero_tag"]}</span>
<h1>{t["hero_title_lead"]}<span>{t["hero_title_accent"]}</span>{t["hero_title_tail"]}</h1>
<p>{t["hero_desc"]}</p>
</div>
<div class="hero-visual">
<img src="{logo_light_uri}" alt="RIATOTAI" />
</div>
</div>
</section>
""",
        unsafe_allow_html=True,
    )

    split_left, split_right = st.columns([1.05, 1], gap="large")
    with split_left:
        with st.container(border=True):
            st.markdown(
                f"""
<div class="eyebrow">{t["home_what_eyebrow"]}</div>
<h2 class="section-title">{t["home_what_title"]}</h2>
<p>{t["home_what_p1"]}</p>
<p class="muted">{t["home_what_p2"]}</p>
""",
                unsafe_allow_html=True,
            )
    with split_right:
        items_html = "".join(
            f'<div class="benefit-item"><strong>{html.escape(title)}</strong><span>{html.escape(desc)}</span></div>'
            for title, desc in t["home_benefits"]
        )
        st.markdown(f'<div class="benefit-list">{items_html}</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown(
        f'<div class="eyebrow">{t["home_how_eyebrow"]}</div><h2 class="section-title">{t["home_how_title"]}</h2>',
        unsafe_allow_html=True,
    )
    step_cols = st.columns(4, gap="medium")
    for col, (num, title, desc) in zip(step_cols, t["home_steps"]):
        with col:
            st.markdown(
                f'<div class="step-card"><span class="step-badge">{num}</span><h4>{html.escape(title)}</h4><p>{html.escape(desc)}</p></div>',
                unsafe_allow_html=True,
            )

    st.write("")
    st.markdown(
        f'<div class="eyebrow">{t["home_phases_eyebrow"]}</div><h2 class="section-title">{t["home_phases_title"]}</h2><p class="muted">{t["home_phases_sub"]}</p>',
        unsafe_allow_html=True,
    )
    phase_cols = st.columns(3, gap="medium")
    for col, (p_num, p_title, p_desc) in zip(phase_cols, t["home_phases"]):
        with col:
            st.markdown(
                f'<div class="phase-card"><div class="phase-num">{p_num}</div><h4>{html.escape(p_title)}</h4><p class="muted small">{html.escape(p_desc)}</p></div>',
                unsafe_allow_html=True,
            )

    st.write("")
    st.markdown(
        f'<div class="eyebrow">{t["home_dims_eyebrow"]}</div><h2 class="section-title">{t["home_dims_title"]}</h2><p class="muted">{t["home_dims_sub"]}</p>',
        unsafe_allow_html=True,
    )
    dim_items = list(backend.RIAT_DIMENSIONS.items())
    for start in range(0, len(dim_items), 4):
        row_cols = st.columns(4, gap="small")
        for col, (_, dim_data) in zip(row_cols, dim_items[start : start + 4]):
            with col:
                st.markdown(
                    f'<div class="dim-chip"><h4>{html.escape(dim_data["label"][lang])}<span class="code-badge">{dim_data["code"]}</span></h4>'
                    f'<p>{html.escape(dim_data["short"][lang])}</p></div>',
                    unsafe_allow_html=True,
                )
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)


def _start_riat_for_project(company: dict[str, Any], project_cfg: dict[str, Any], lang: str) -> None:
    """Executa a otimização IA (Gemini API com fallback local) e navega para o questionário RIAT."""
    t = TRANSLATIONS[lang]
    with st.spinner(t["ai_generating_q"]):
        dims, reasons, custom_qs, ai_mode, ai_err = backend.generate_ai_questionnaire(company, project_cfg, lang=lang)
    st.session_state.active_company_id = company["id"]
    st.session_state.active_project = project_cfg
    st.session_state.selected_dimensions = dims
    st.session_state.ai_reasons = reasons
    st.session_state.custom_questions = custom_qs
    st.session_state.ai_mode = ai_mode
    st.session_state.ai_error = ai_err
    st.session_state.answers = {}
    st.session_state.justifications = {}
    st.session_state.page = "questionnaire"
    st.rerun()


def _render_company_fields(
    prefix: str,
    lang: str,
    t: dict[str, Any],
    initial: dict[str, Any] | None = None,
    nif_readonly: bool = False,
) -> dict[str, Any]:
    """Renderiza os campos otimizados de caracterização da empresa (reutilizado no registo e edição)."""
    init = initial or {}
    st.markdown(f'<div class="form-section-title">{t["sec_company_data"]}</div>', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        name = st.text_input(t["lbl_company_name"], value=init.get("name", ""), key=f"{prefix}_name")
        sector_idx = st.selectbox(
            t["lbl_sector"],
            list(range(len(backend.SECTORS[lang]))),
            index=int(init.get("sector_idx", 0)),
            format_func=lambda i: backend.SECTORS[lang][i],
            key=f"{prefix}_sector",
        )
        region_idx = st.selectbox(
            t["lbl_region"],
            list(range(len(backend.REGIONS[lang]))),
            index=int(init.get("region_idx", 0)),
            format_func=lambda i: backend.REGIONS[lang][i],
            key=f"{prefix}_region",
        )
        website = st.text_input(t["lbl_website"], value=init.get("website", "https://"), key=f"{prefix}_web")
    with c2:
        nif = st.text_input(
            t["lbl_nif"],
            value=init.get("nif", ""),
            max_chars=9,
            disabled=nif_readonly,
            key=f"{prefix}_nif",
        )
        cae = st.text_input(t["lbl_cae"], value=init.get("cae", ""), max_chars=5, key=f"{prefix}_cae")
        founded = st.number_input(
            t["lbl_founded"],
            min_value=1900,
            max_value=2030,
            value=int(init.get("founded", 2018)),
            key=f"{prefix}_founded",
        )

    st.markdown(f'<div class="form-section-title">{t["sec_structural_data"]}</div>', unsafe_allow_html=True)
    s1, s2 = st.columns(2)
    with s1:
        size_idx = st.selectbox(
            t["lbl_size"],
            list(range(len(backend.COMPANY_SIZES[lang]))),
            index=int(init.get("size_idx", 1)),
            format_func=lambda i: backend.COMPANY_SIZES[lang][i],
            key=f"{prefix}_size",
        )
        employees = st.number_input(
            t["lbl_employees"],
            min_value=1,
            max_value=50000,
            value=int(init.get("employees", 15)),
            key=f"{prefix}_emp",
        )
        higher_ed_idx = st.selectbox(
            t["lbl_higher_ed"],
            list(range(len(backend.HIGHER_ED_RATIOS[lang]))),
            index=int(init.get("higher_ed_idx", 3)),
            format_func=lambda i: backend.HIGHER_ED_RATIOS[lang][i],
            key=f"{prefix}_he",
        )
        prev_funding_idx = st.selectbox(
            t["lbl_prev_funding"],
            list(range(len(backend.PREV_FUNDING_OPTIONS[lang]))),
            index=int(init.get("prev_funding_idx", 0)),
            format_func=lambda i: backend.PREV_FUNDING_OPTIONS[lang][i],
            key=f"{prefix}_prevf",
        )
    with s2:
        turnover_idx = st.selectbox(
            t["lbl_turnover"],
            list(range(len(backend.TURNOVER_RANGES[lang]))),
            index=int(init.get("turnover_idx", 1)),
            format_func=lambda i: backend.TURNOVER_RANGES[lang][i],
            key=f"{prefix}_turn",
        )
        export_idx = st.selectbox(
            t["lbl_exports"],
            list(range(len(backend.EXPORT_RATIOS[lang]))),
            index=int(init.get("export_idx", 1)),
            format_func=lambda i: backend.EXPORT_RATIOS[lang][i],
            key=f"{prefix}_exp",
        )
        autonomy_idx = st.selectbox(
            t["lbl_autonomy"],
            list(range(len(backend.AUTONOMY_LEVELS[lang]))),
            index=int(init.get("autonomy_idx", 2)),
            format_func=lambda i: backend.AUTONOMY_LEVELS[lang][i],
            key=f"{prefix}_aut",
        )

    r1, r2, r3 = st.columns(3)
    with r1:
        contact_name = st.text_input(t["lbl_contact_name"], value=init.get("contact_name", ""), key=f"{prefix}_cname")
    with r2:
        contact_role_idx = st.selectbox(
            t["lbl_contact_role"],
            list(range(len(backend.CONTACT_ROLES[lang]))),
            index=int(init.get("contact_role_idx", 2)),
            format_func=lambda i: backend.CONTACT_ROLES[lang][i],
            key=f"{prefix}_crole",
        )
    with r3:
        contact_email = st.text_input(t["lbl_contact_email"], value=init.get("contact_email", ""), key=f"{prefix}_cemail")

    activity_desc = st.text_area(
        t["lbl_activity_desc"],
        value=init.get("activity_desc", ""),
        height=76,
        max_chars=500,
        key=f"{prefix}_actdesc",
    )

    return {
        "name": name,
        "nif": init.get("nif", "") if nif_readonly else nif,
        "sector_idx": sector_idx,
        "cae": cae,
        "region_idx": region_idx,
        "founded": int(founded),
        "website": website,
        "size_idx": size_idx,
        "employees": int(employees),
        "higher_ed_idx": higher_ed_idx,
        "turnover_idx": turnover_idx,
        "export_idx": export_idx,
        "autonomy_idx": autonomy_idx,
        "prev_funding_idx": prev_funding_idx,
        "contact_name": contact_name,
        "contact_role_idx": contact_role_idx,
        "contact_email": contact_email,
        "activity_desc": activity_desc,
    }


def _render_project_fields(prefix: str, lang: str, t: dict[str, Any], company: dict[str, Any] | None = None) -> dict[str, Any]:
    """Renderiza os parâmetros do projeto e maturidade TRL/MRL/SRL."""
    c = company or {}
    st.markdown(f'<div class="form-section-title">{t["sec_project_data"]}</div>', unsafe_allow_html=True)
    p1, p2 = st.columns(2)
    with p1:
        project_name = st.text_input(t["lbl_proj_name"], value="BioPlast-Horizon", key=f"{prefix}_pname")
        program_idx = st.selectbox(
            t["lbl_program"],
            list(range(len(backend.PROGRAMS[lang]))),
            index=int(c.get("default_program_idx", 4)),
            format_func=lambda i: backend.PROGRAMS[lang][i],
            key=f"{prefix}_prog",
        )
        investment_idx = st.selectbox(
            t["lbl_investment"],
            list(range(len(backend.INVESTMENT_RANGES[lang]))),
            index=int(c.get("default_investment_idx", 2)),
            format_func=lambda i: backend.INVESTMENT_RANGES[lang][i],
            key=f"{prefix}_inv",
        )
    with p2:
        objective_idx = st.selectbox(
            t["lbl_objective"],
            list(range(len(backend.INVESTMENT_OBJECTIVES[lang]))),
            index=int(c.get("default_objective_idx", 0)),
            format_func=lambda i: backend.INVESTMENT_OBJECTIVES[lang][i],
            key=f"{prefix}_obj",
        )
        scope_idx = st.selectbox(
            t["lbl_scope"],
            list(range(len(backend.INNOVATION_SCOPES[lang]))),
            index=int(c.get("default_scope_idx", 1)),
            format_func=lambda i: backend.INNOVATION_SCOPES[lang][i],
            key=f"{prefix}_scope",
        )
        phase = st.radio(
            t["lbl_phase"],
            [1, 2, 3],
            index=1,
            format_func=lambda x: backend.PHASE_LABELS[lang][x],
            key=f"{prefix}_phase",
        )

    st.write(t["maturity_title"])
    m1, m2, m3 = st.columns(3)
    with m1:
        trl = st.slider(t["trl_label"], 1, 9, 4, help="Technology Readiness Level", key=f"{prefix}_trl")
    with m2:
        mrl = st.slider(t["mrl_label"], 1, 9, 3, help="Market Readiness Level", key=f"{prefix}_mrl")
    with m3:
        srl = st.slider(t["srl_label"], 1, 9, 4, help="Societal Readiness Level", key=f"{prefix}_srl")
    _render_maturity_preview(trl, mrl, srl, t)

    project_desc = st.text_area(
        t["lbl_project_desc"],
        value="",
        height=76,
        max_chars=600,
        key=f"{prefix}_pdesc",
    )

    return {
        "project_name": project_name,
        "project_desc": project_desc,
        "program_idx": program_idx,
        "investment_idx": investment_idx,
        "objective_idx": objective_idx,
        "scope_idx": scope_idx,
        "phase": phase,
        "trl": trl,
        "mrl": mrl,
        "srl": srl,
    }


def _render_client_page(lang: str, t: dict[str, Any], active_company: dict[str, Any] | None) -> None:
    """Página da Área de Cliente: acesso rápido em visitas posteriores ou registo na 1ª visita."""
    st.markdown(
        f"""
<div class="section-head-inline">
<div class="eyebrow">{t["client_eyebrow"]}</div>
<h2 class="section-title">{t["client_title"]}</h2>
<p class="muted">{t["client_sub"]}</p>
</div>
""",
        unsafe_allow_html=True,
    )

    if active_company is not None:
        history = backend.list_assessments(active_company["id"])
        sector_lbl = backend.SECTORS[lang][active_company["sector_idx"]]
        size_lbl = backend.COMPANY_SIZES[lang][active_company["size_idx"]]
        region_lbl = backend.REGIONS[lang][active_company["region_idx"]]

        st.markdown(
            f"""
<div class="client-banner">
<h3>{html.escape(active_company["name"])} (NIF {html.escape(active_company["nif"])})</h3>
<p>{t["client_welcome"]} | {html.escape(sector_lbl)} | {html.escape(size_lbl)} | {html.escape(region_lbl)} | {t["client_history_count"].format(n=len(history))}</p>
</div>
""",
            unsafe_allow_html=True,
        )

        act1, _ = st.columns([1.2, 3.8], gap="small")
        with act1:
            if st.button(t["btn_view_client_history"], key="btn_client_hist", width="stretch"):
                st.session_state.page = "reports"
                st.rerun()

        tab_eval, tab_edit = st.tabs([t["tab_quick_eval"], t["tab_edit_profile"]])

        with tab_eval:
            with st.form("returning_project_form"):
                st.markdown(f'<div class="info-box">{t["quick_eval_info"]}</div>', unsafe_allow_html=True)
                proj_cfg = _render_project_fields("ret", lang, t, active_company)
                st.write("")
                if st.form_submit_button(t["btn_launch_riat"], type="primary"):
                    _start_riat_for_project(active_company, proj_cfg, lang)

        with tab_edit:
            with st.form("edit_company_form"):
                updated_fields = _render_company_fields("edit", lang, t, initial=active_company, nif_readonly=True)
                st.write("")
                if st.form_submit_button(t["btn_update_profile"], type="primary"):
                    if not updated_fields["name"].strip():
                        st.error(t["err_required"])
                    else:
                        backend.upsert_company({**active_company, **updated_fields})
                        st.success(t["msg_profile_updated"])
                        st.rerun()
        return

    # Sem cliente ativo: Acesso rápido vs 1ª visita
    tab_existing, tab_new = st.tabs([t["tab_existing_client"], t["tab_new_client"]])

    with tab_existing:
        companies = backend.list_companies()
        c_left, c_right = st.columns(2, gap="large")
        with c_left:
            with st.container(border=True):
                if companies:
                    idx = st.selectbox(
                        t["login_select_lbl"],
                        list(range(len(companies))),
                        format_func=lambda i: f"{companies[i]['name']} (NIF {companies[i]['nif']})",
                        key="login_select_company",
                    )
                    _, btn_col_sel = st.columns([1.1, 1.2])
                    with btn_col_sel:
                        if st.button(t["btn_login_select"], key="btn_login_select", type="primary", width="stretch"):
                            st.session_state.active_company_id = companies[idx]["id"]
                            st.session_state.active_project = None
                            st.session_state.selected_dimensions = []
                            st.rerun()
        with c_right:
            with st.container(border=True):
                nif_input = st.text_input(t["login_nif_lbl"], value="", max_chars=9, key="login_nif_input")
                _, btn_col_nif = st.columns([1.1, 1.2])
                with btn_col_nif:
                    if st.button(t["btn_login_nif"], key="btn_login_nif", type="primary", width="stretch"):
                        found = backend.get_company_by_nif(nif_input)
                        if found:
                            st.session_state.active_company_id = found["id"]
                            st.session_state.active_project = None
                            st.session_state.selected_dimensions = []
                            st.rerun()
                        else:
                            st.warning(t["nif_not_found"])

    with tab_new:
        with st.form("new_company_form"):
            comp_data = _render_company_fields("new", lang, t)
            proj_cfg = _render_project_fields("newp", lang, t)
            st.write("")
            if st.form_submit_button(t["btn_register_and_start"], type="primary"):
                if not comp_data["name"].strip() or not comp_data["nif"].strip():
                    st.error(t["err_required"])
                else:
                    comp_data.update(
                        {
                            "default_program_idx": proj_cfg["program_idx"],
                            "default_investment_idx": proj_cfg["investment_idx"],
                            "default_objective_idx": proj_cfg["objective_idx"],
                            "default_scope_idx": proj_cfg["scope_idx"],
                        }
                    )
                    saved_comp = backend.upsert_company(comp_data)
                    _start_riat_for_project(saved_comp, proj_cfg, lang)


def _render_questionnaire_page(lang: str, t: dict[str, Any], active_company: dict[str, Any] | None) -> None:
    """Página do Questionário RIAT otimizado pela IA."""
    st.markdown(
        f"""
<div class="section-head-inline">
<div class="eyebrow">{t["q_eyebrow"]}</div>
<h2 class="section-title">{t["q_title"]}</h2>
<p class="muted">{t["q_sub"]}</p>
</div>
""",
        unsafe_allow_html=True,
    )

    if active_company is None:
        st.info(t["q_no_client"])
        st.button(
            t["btn_goto_client"],
            key="btn_goto_client",
            type="primary",
            on_click=_set_page,
            args=("client",),
        )
        return

    if not st.session_state.active_project:
        st.session_state.active_project = {
            "project_name": f"{active_company['name']} - RIAT",
            "program_idx": active_company["default_program_idx"],
            "investment_idx": active_company["default_investment_idx"],
            "objective_idx": active_company["default_objective_idx"],
            "scope_idx": active_company["default_scope_idx"],
            "phase": 2,
            "trl": 4,
            "mrl": 3,
            "srl": 4,
        }

    project_cfg = st.session_state.active_project
    if not st.session_state.selected_dimensions:
        with st.spinner(t["ai_generating_q"]):
            dims, reasons, custom_qs, ai_mode, ai_err = backend.generate_ai_questionnaire(
                active_company, project_cfg, lang=lang
            )
        st.session_state.selected_dimensions = dims
        st.session_state.ai_reasons = reasons
        st.session_state.custom_questions = custom_qs
        st.session_state.ai_mode = ai_mode
        st.session_state.ai_error = ai_err

    dims = st.session_state.selected_dimensions
    reasons = st.session_state.ai_reasons
    custom_qs = st.session_state.custom_questions or {}
    ai_mode = st.session_state.ai_mode

    if ai_mode == "gemini":
        st.success(t["ai_mode_gemini"])
    else:
        st.info(t["ai_mode_rules"])
        if st.session_state.ai_error:
            st.caption(f"Gemini fallback: {st.session_state.ai_error}")

    sector_lbl = backend.SECTORS[lang][active_company["sector_idx"]]
    program_lbl = backend.PROGRAMS[lang][project_cfg["program_idx"]]

    with st.expander(t["ai_reasons_title"].format(n=len(dims)), expanded=False):
        for r in reasons:
            st.markdown(f"- {r}")

    with st.form("riat_form"):
        st.markdown(
            f"""
<div class="info-box">
<strong>{html.escape(active_company["name"])}</strong> (NIF {html.escape(active_company["nif"])}) | <strong>{html.escape(project_cfg["project_name"])}</strong> | {html.escape(sector_lbl)} | {html.escape(program_lbl)}<br>
{t["lbl_phase"]}: {project_cfg["phase"]} | TRL {project_cfg["trl"]}, MRL {project_cfg["mrl"]}, SRL {project_cfg["srl"]}
</div>
<div class="scale-legend">
<span><b>1</b> {t["scale_1"]}</span>
<span><b>4</b> {t["scale_4"]}</span>
<span><b>7</b> {t["scale_7"]}</span>
</div>
""",
            unsafe_allow_html=True,
        )

        scores: dict[str, int] = {}
        justifications: dict[str, str] = {}
        total_dims = len(dims)
        for idx, dim in enumerate(dims, start=1):
            data = backend.RIAT_DIMENSIONS[dim]
            dim_label = data["label"][lang]
            custom_q = custom_qs.get(dim) or {}
            statement = custom_q.get("statement") or data["statement"][lang]
            hint = custom_q.get("hint") or data["hint"][lang]
            criterion_sub = t["scored_criterion"].format(idx=idx, total=total_dims)

            st.markdown(
                f"""
<div class="q-head">
<div class="q-num">{idx}</div>
<div class="q-text">{html.escape(statement)}<span class="q-type">{html.escape(dim_label)} — {criterion_sub}</span></div>
</div>
<div class="trl-desc"><strong>{t["ai_guidance"]}</strong> {html.escape(hint)}</div>
""",
                unsafe_allow_html=True,
            )
            scores[dim] = st.slider(
                t["slider_label"].format(dim=dim_label),
                min_value=1,
                max_value=7,
                value=st.session_state.answers.get(dim, 4),
                help=t["slider_help"],
                key=f"score_{dim}",
            )
            justifications[dim] = st.text_input(
                t["lbl_justification"],
                value=st.session_state.justifications.get(dim, ""),
                max_chars=300,
                key=f"just_{dim}",
            )
            if idx < total_dims:
                st.markdown("---")

        st.write("")
        if st.form_submit_button(t["btn_submit_riat"], type="primary"):
            with st.spinner(t["ai_generating_rep"]):
                ai_report, rep_mode = backend.generate_ai_report_analysis(
                    active_company,
                    project_cfg,
                    custom_qs,
                    scores,
                    justifications,
                    lang=lang,
                )
            final_mode = "gemini" if (ai_mode == "gemini" or rep_mode == "gemini") else "rules"
            saved_rep = backend.save_assessment(
                active_company["id"],
                project_cfg,
                dims,
                scores,
                reasons,
                custom_questions=custom_qs,
                justifications=justifications,
                ai_report=ai_report,
                ai_mode=final_mode,
            )
            st.session_state.answers = scores
            st.session_state.justifications = justifications
            st.session_state.current_report_code = saved_rep["code"]
            st.session_state.page = "reports"
            st.rerun()

    st.button(
        t["btn_back_client"],
        key="btn_back_client",
        on_click=_set_page,
        args=("client",),
    )


def _score_ring_svg(percentage: float, color: str, theme: str, t: dict[str, Any]) -> str:
    radius = 80
    circumference = 2 * 3.141592653589793 * radius
    dash = (circumference * percentage) / 100.0
    is_dark = theme == "dark"
    track_color = "#243b53" if is_dark else "#e9ecef"
    value_color = "#e6eef6" if is_dark else "#0d141c"
    sub_color = "#9fb0c2" if is_dark else "#6c757d"
    return (
        f'<svg class="score-ring" viewBox="0 0 190 190">'
        f'<circle cx="95" cy="95" r="{radius}" fill="none" stroke="{track_color}" stroke-width="14"/>'
        f'<circle cx="95" cy="95" r="{radius}" fill="none" stroke="{color}" stroke-width="14" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {circumference:.2f}" transform="rotate(-90 95 95)"/>'
        f'<text x="95" y="100" text-anchor="middle" font-family="Space Grotesk, Inter, sans-serif" '
        f'font-weight="700" font-size="38" fill="{value_color}">{percentage:.0f}%</text>'
        f'<text x="95" y="126" text-anchor="middle" font-family="Inter, sans-serif" '
        f'font-size="12" fill="{sub_color}">{html.escape(t["global_score"])}</text>'
        f"</svg>"
    )


def _build_ai_summary_html(report: dict[str, Any], nivel: str, weakest: list[tuple[str, int]], lang: str) -> str:
    answers = report["answers"]
    sorted_desc = sorted(answers.items(), key=lambda x: x[1], reverse=True)
    best_dim, best_score = sorted_desc[0]
    worst_dim, worst_score = sorted_desc[-1]

    best_label = backend.RIAT_DIMENSIONS[best_dim]["label"][lang]
    worst_label = backend.RIAT_DIMENSIONS[worst_dim]["label"][lang]
    sector_label = backend.SECTORS[lang][report["company_sector_idx"]]
    proj_name = html.escape(str(report["project_name"]))
    comp_name = html.escape(str(report["company_name"]))
    trl = report["trl"]
    pct = report["percentage"]

    if lang == "EN":
        parts = [
            (
                f"Company <strong>{comp_name}</strong> — project <strong>{proj_name}</strong> "
                f"({html.escape(sector_label.lower())} sector, Phase {report['phase']}) achieved an "
                f"overall alignment of <strong>{pct:.1f}%</strong>, corresponding to a "
                f"<strong>{nivel}</strong> responsibility level."
            )
        ]
        if len(answers) > 1:
            parts.append(
                f"The strongest dimension is <strong>{html.escape(best_label)}</strong> ({best_score}/7), "
                f"while <strong>{html.escape(worst_label)}</strong> ({worst_score}/7) requires the most attention."
            )
        if trl < 5:
            parts.append(
                f"At TRL {trl}, the solution is in an early validation stage; reinforce ethical anticipation and responsible R&D planning."
            )
        else:
            parts.append(
                f"At TRL {trl}, the solution is mature enough for demonstrators and industrial scaling, calling for strong governance and market readiness."
            )
        if weakest:
            parts.append(
                f"<strong>{len(weakest)}</strong> critical dimensions scored below 5/7 and should be reinforced before submission."
            )
        else:
            parts.append("All evaluated dimensions meet or exceed the excellence threshold (>= 5/7).")
    else:
        parts = [
            (
                f"A empresa <strong>{comp_name}</strong> — projeto <strong>{proj_name}</strong> "
                f"(setor {html.escape(sector_label.lower())}, Fase {report['phase']}) obteve um "
                f"alinhamento global de <strong>{pct:.1f}%</strong>, correspondendo a um nível de responsabilidade <strong>{nivel}</strong>."
            )
        ]
        if len(answers) > 1:
            parts.append(
                f"O critério mais desenvolvido é <strong>{html.escape(best_label)}</strong> ({best_score}/7). "
                f"O critério que requer maior atenção é <strong>{html.escape(worst_label)}</strong> ({worst_score}/7)."
            )
        if trl < 5:
            parts.append(
                f"Com um TRL {trl}, a solução encontra-se numa fase precoce de validação laboratorial; reforce a antecipação ética e os planos de investigação responsável."
            )
        else:
            parts.append(
                f"Com um TRL {trl}, a solução apresenta maturidade adequada para demonstradores e escalabilidade industrial, exigindo foco em governança e mercado."
            )
        if weakest:
            parts.append(
                f"Foram identificadas <strong>{len(weakest)}</strong> dimensões críticas abaixo do patamar 5/7 a mitigar no dossier antes da submissão."
            )
        else:
            parts.append("Todas as dimensões avaliadas atingiram ou superaram o patamar de excelência (>= 5/7).")

    return "".join(f"<p>{p}</p>" for p in parts)


def _build_radar_chart(answers: dict[str, int], project_name: str, lang: str, theme: str, t: dict[str, Any]) -> go.Figure:
    categories = [backend.RIAT_DIMENSIONS[dim]["label"][lang] for dim in answers]
    values = list(answers.values())
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]

    is_dark = theme == "dark"
    font_color = "#dce6f0" if is_dark else "#212529"
    polar_bg = "rgba(18, 34, 50, 0.78)" if is_dark else "rgba(248, 249, 250, 0.7)"
    grid_color = "#243b53" if is_dark else "#dee2e6"
    tick_color = "#9fb0c2" if is_dark else "#6c757d"
    angular_color = "#e6eef6" if is_dark else "#0d141c"
    bench_color = "#5ec4ea" if is_dark else "#002d46"

    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=[5.5] * len(categories_closed),
            theta=categories_closed,
            fill=None,
            name=t["radar_benchmark"],
            line=dict(color=bench_color, dash="dash", width=1.6),
        )
    )
    fig.add_trace(
        go.Scatterpolar(
            r=values_closed,
            theta=categories_closed,
            fill="toself",
            name=project_name,
            fillcolor="rgba(0, 139, 190, 0.24)",
            line=dict(color="#008bbe", width=2.5),
            marker=dict(size=6, color="#008bbe", line=dict(color="#ffffff", width=1.5)),
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=font_color, size=12),
        polar=dict(
            bgcolor=polar_bg,
            radialaxis=dict(
                visible=True,
                range=[0, 7],
                tickvals=[1, 3, 5, 7],
                gridcolor=grid_color,
                linecolor=grid_color,
                tickfont=dict(size=10, color=tick_color),
            ),
            angularaxis=dict(
                gridcolor=grid_color,
                linecolor=grid_color,
                tickfont=dict(size=11, color=angular_color),
            ),
        ),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(color=font_color)),
        margin=dict(l=45, r=45, t=20, b=50),
        height=420,
    )
    return fig


def _render_reports_page(
    logo_light_uri: str,
    lang: str,
    theme: str,
    t: dict[str, Any],
    active_company: dict[str, Any] | None,
) -> None:
    """Página de Relatórios (Exportação PDF/CSV + Histórico persistido em SQL)."""
    st.markdown(
        f"""
<div class="section-head-inline">
<div class="eyebrow">{t["rep_eyebrow"]}</div>
<h2 class="section-title">{t["rep_title"]}</h2>
</div>
""",
        unsafe_allow_html=True,
    )

    report = None
    if st.session_state.current_report_code:
        report = backend.get_assessment_by_code(st.session_state.current_report_code)

    if report is not None:
        answers = report["answers"]
        lvl_map = {
            "high": (t["level_high"], "#198754", t["status_high"]),
            "mid": (t["level_mid"], "#e6a700", t["status_mid"]),
            "low": (t["level_low"], "#dc3545", t["status_low"]),
        }
        nivel, level_color, resumo_status = lvl_map[report["level_key"]]
        sorted_dims = sorted(answers.items(), key=lambda x: x[1])
        weakest = [d for d in sorted_dims if d[1] < 5][:3]
        strengths = [d for d in sorted(answers.items(), key=lambda x: x[1], reverse=True) if d[1] >= 5]

        # Barra de exportação no topo do relatório
        pdf_bytes = backend.generate_report_pdf(report, lang=lang)
        export_rows = [(backend.RIAT_DIMENSIONS[dim]["label"][lang], score) for dim, score in answers.items()]
        csv_data = pd.DataFrame(export_rows, columns=t["csv_cols"]).to_csv(index=False)

        b1, b2, b3 = st.columns([1.2, 1.2, 1.4], gap="small")
        with b1:
            st.download_button(
                label=t["btn_download_pdf"],
                data=pdf_bytes,
                file_name=f"RIATOTAI_{report['code']}.pdf",
                mime="application/pdf",
                type="primary",
                width="stretch",
            )
        with b2:
            st.download_button(
                label=t["btn_download_csv"],
                data=csv_data,
                file_name=f"RIATOTAI_{report['code']}.csv",
                mime="text/csv",
                width="stretch",
            )
        with b3:
            st.button(
                t["btn_back_client_short"],
                key="btn_reports_back",
                width="stretch",
                on_click=_set_page,
                args=("client",),
            )

        st.write("")
        top_left, top_right = st.columns([1, 1.8], gap="large")
        with top_left:
            st.markdown(
                f"""
<div class="card-box score-card">
{_score_ring_svg(report["percentage"], level_color, theme, t)}
<span class="level-badge" style="background:{level_color};">{t["level_prefix"]} {nivel}</span>
<p class="muted small" style="margin-top:12px;">{html.escape(resumo_status)}</p>
<div class="report-code">{t["avg_prefix"]} {report["avg_score"]:.2f} / 7.0</div>
</div>
""",
                unsafe_allow_html=True,
            )

        with top_right:
            sector_lbl = backend.SECTORS[lang][report["company_sector_idx"]]
            program_lbl = backend.PROGRAMS[lang][report["program_idx"]]
            obj_lbl = backend.INVESTMENT_OBJECTIVES[lang][report["objective_idx"]]
            criteria_eval = t["criteria_count_fmt"].format(n=len(answers))
            points_str = t["points_fmt"].format(total=report["total_score"], max_pts=report["max_possible"])
            st.markdown(
                f"""
<div class="card-box">
<h3 style="margin-top:0;">{t["id_heading"]}</h3>
<dl class="kv">
<dt>{t["lbl_code"]}</dt><dd>{html.escape(report["code"])}</dd>
<dt>{t["lbl_date"]}</dt><dd>{html.escape(str(report["created_at"])[:10])}</dd>
<dt>{t["lbl_company_name"]}</dt><dd>{html.escape(report["company_name"])} (NIF {html.escape(report["company_nif"])})</dd>
<dt>{t["lbl_sector"]}</dt><dd>{html.escape(sector_lbl)}</dd>
<dt>{t["lbl_proj_name"]}</dt><dd>{html.escape(report["project_name"])}</dd>
<dt>{t["lbl_program"]}</dt><dd>{html.escape(program_lbl)}</dd>
<dt>{t["lbl_objective"]}</dt><dd>{html.escape(obj_lbl)}</dd>
<dt>{t["lbl_phase"]}</dt><dd>{html.escape(backend.PHASE_LABELS[lang][report["phase"]])}</dd>
<dt>{t["lbl_maturity"]}</dt><dd>TRL {report["trl"]} | MRL {report["mrl"]} | SRL {report["srl"]}</dd>
<dt>{t["lbl_criteria_eval"]}</dt><dd>{criteria_eval}</dd>
<dt>{t["lbl_total_score"]}</dt><dd>{points_str}</dd>
<dt>{t["lbl_ai_engine"]}</dt><dd>{"Gemini API" if report.get("ai_mode") == "gemini" else ("Modo Local (Regras)" if lang == "PT" else "Local Rules Mode")}</dd>
</dl>
</div>
""",
                unsafe_allow_html=True,
            )

        ai_report = report.get("ai_report") or {}
        if ai_report.get("executive_summary"):
            ai_html = "".join(f"<p>{html.escape(str(p))}</p>" for p in ai_report["executive_summary"])
            incons = ai_report.get("inconsistencies") or []
            if incons:
                inc_items = "".join(f"<li>{html.escape(str(x))}</li>" for x in incons)
                ai_html += f"<p><strong>{html.escape(t['ai_inconsistencies_title'])}</strong></p><ul>{inc_items}</ul>"
        else:
            ai_html = _build_ai_summary_html(report, nivel, weakest, lang)
        st.markdown(
            f"""
<div class="ai-box">
<h3><img src="{logo_light_uri}" alt="" /> {t["ai_box_title"]}</h3>
{ai_html}
<p class="ai-note">{t["ai_box_note"]}</p>
</div>
""",
            unsafe_allow_html=True,
        )

        col_chart, col_recs = st.columns([1.15, 1], gap="large")
        with col_chart:
            with st.container(border=True):
                st.markdown(f"### {t['radar_heading']}")
                st.plotly_chart(
                    _build_radar_chart(answers, str(report["project_name"]), lang, theme, t),
                    width="stretch",
                )
                st.markdown(f"#### {t['bars_heading']}")
                bars_html = []
                for dim, score in answers.items():
                    dim_label = backend.RIAT_DIMENSIONS[dim]["label"][lang]
                    pct_dim = (score / 7.0) * 100
                    bar_color = "#198754" if score >= 5 else ("#e6a700" if score >= 3 else "#dc3545")
                    bars_html.append(
                        f'<div class="bar-row"><span class="bar-name">{html.escape(dim_label)}</span>'
                        f'<div class="bar-track"><div class="bar-fill" style="width:{pct_dim:.1f}%; background:{bar_color};"></div></div>'
                        f'<span class="bar-val">{score}/7</span></div>'
                    )
                st.markdown(
                    f'<div class="bars">{"".join(bars_html)}</div>'
                    '<div class="legend-levels">'
                    f'<span class="legend-item"><span class="legend-dot" style="background:#dc3545;"></span>{t["legend_low"]}</span>'
                    f'<span class="legend-item"><span class="legend-dot" style="background:#e6a700;"></span>{t["legend_mid"]}</span>'
                    f'<span class="legend-item"><span class="legend-dot" style="background:#198754;"></span>{t["legend_high"]}</span>'
                    "</div>",
                    unsafe_allow_html=True,
                )

        with col_recs:
            with st.container(border=True):
                st.markdown(f"### {t['recs_heading']}")
                ai_plan = (report.get("ai_report") or {}).get("action_plan") or []
                if ai_plan:
                    rec_items = []
                    for item in ai_plan:
                        dim = item["dim"]
                        score = answers.get(dim, "-")
                        dim_label = backend.RIAT_DIMENSIONS[dim]["label"][lang] if dim in backend.RIAT_DIMENSIONS else dim
                        prio_cls = "prio-alta" if item.get("priority") == "alta" else "prio-media"
                        prio_label = t["prio_high"] if item.get("priority") == "alta" else t["prio_mid"]
                        curr_score_txt = t["current_score_fmt"].format(score=score)
                        rec_items.append(
                            f'<li><span class="prio {prio_cls}">{prio_label}</span>'
                            f'<div><div>{html.escape(str(item.get("action", "")))}</div>'
                            f'<div class="rec-dim">{html.escape(dim_label)} — {curr_score_txt}</div></div></li>'
                        )
                    st.markdown(f'<ul class="rec-list">{"".join(rec_items)}</ul>', unsafe_allow_html=True)

                    for item in ai_plan:
                        dim = item["dim"]
                        score = answers.get(dim, "-")
                        dim_label = backend.RIAT_DIMENSIONS[dim]["label"][lang] if dim in backend.RIAT_DIMENSIONS else dim
                        with st.expander(t["expander_title_fmt"].format(dim=dim_label, score=score)):
                            st.write(f"{t['rec_action_label']} {item.get('action', '')}")
                            if item.get("dossier_tip"):
                                st.write(item["dossier_tip"])
                elif weakest:
                    rec_items = []
                    for dim, score in weakest:
                        dim_label = backend.RIAT_DIMENSIONS[dim]["label"][lang]
                        hint = (report.get("custom_questions", {}).get(dim) or {}).get("hint") or backend.RIAT_DIMENSIONS[dim]["hint"][lang]
                        prio_cls = "prio-alta" if score <= 3 else "prio-media"
                        prio_label = t["prio_high"] if score <= 3 else t["prio_mid"]
                        curr_score_txt = t["current_score_fmt"].format(score=score)
                        rec_items.append(
                            f'<li><span class="prio {prio_cls}">{prio_label}</span>'
                            f'<div><div>{html.escape(hint)}</div>'
                            f'<div class="rec-dim">{html.escape(dim_label)} — {curr_score_txt}</div></div></li>'
                        )
                    st.markdown(f'<ul class="rec-list">{"".join(rec_items)}</ul>', unsafe_allow_html=True)

                    for dim, score in weakest:
                        dim_label = backend.RIAT_DIMENSIONS[dim]["label"][lang]
                        hint = (report.get("custom_questions", {}).get(dim) or {}).get("hint") or backend.RIAT_DIMENSIONS[dim]["hint"][lang]
                        with st.expander(t["expander_title_fmt"].format(dim=dim_label, score=score)):
                            st.write(f"{t['rec_action_label']} {hint}")
                            st.write(t["rec_dossier_tip"])
                else:
                    st.success(t["recs_none"])

                st.markdown(f"#### {t['strengths_heading']}")
                if strengths:
                    strength_items = "".join(
                        f"<li><strong>{html.escape(backend.RIAT_DIMENSIONS[dim]['label'][lang])} ({score}/7)</strong><br>"
                        f'<span class="small muted">{html.escape(backend.RIAT_DIMENSIONS[dim]["statement"][lang])}</span></li>'
                        for dim, score in strengths
                    )
                    st.markdown(f'<ul class="strength-list">{strength_items}</ul>', unsafe_allow_html=True)
                else:
                    st.caption(t["strengths_none"])
    else:
        st.info(t["rep_empty"])
        st.button(
            t["btn_back_client_short"],
            key="btn_reports_back",
            on_click=_set_page,
            args=("client",),
        )

    st.write("")
    with st.container(border=True):
        st.markdown(f"### {t['hist_title']}")
        sc1, sc2, sc3 = st.columns([1.8, 0.9, 1.5], vertical_alignment="bottom")
        with sc1:
            code_query = st.text_input(t["hist_search_code"], value="", max_chars=9, key="hist_code_in")
        with sc2:
            if st.button(t["btn_search_code"], key="btn_find_code", width="stretch"):
                found_rep = backend.get_assessment_by_code(code_query)
                if found_rep:
                    st.session_state.current_report_code = found_rep["code"]
                    st.rerun()
                else:
                    st.warning(t["code_not_found"])
        with sc3:
            only_active = False
            if active_company is not None:
                only_active = st.checkbox(t["hist_filter_client"], value=False, key="hist_only_active")

        records = backend.list_assessments(active_company["id"] if (active_company and only_active) else None)
        if not records:
            st.caption(t["hist_empty"])
        else:
            lvl_names = {"high": t["level_high"], "mid": t["level_mid"], "low": t["level_low"]}
            for rec in records:
                r_col1, r_col2, r_col3, r_col4 = st.columns([2.8, 1.3, 0.7, 0.7], vertical_alignment="center")
                with r_col1:
                    st.markdown(
                        f"**{rec['code']}** — {rec['company_name']} | *{rec['project_name']}* "
                        f"(Fase {rec['phase']}, {str(rec['created_at'])[:10]})"
                    )
                with r_col2:
                    st.markdown(f"**{rec['percentage']:.1f}%** ({lvl_names[rec['level_key']]})")
                with r_col3:
                    if st.button(t["btn_open_report"], key=f"open_{rec['code']}", width="stretch"):
                        st.session_state.current_report_code = rec["code"]
                        st.rerun()
                with r_col4:
                    if st.button(t["btn_delete_report"], key=f"del_{rec['code']}", width="stretch"):
                        backend.delete_assessment(rec["code"])
                        if st.session_state.current_report_code == rec["code"]:
                            st.session_state.current_report_code = None
                        st.rerun()


def _render_about_page(t: dict[str, Any]) -> None:
    """Página Sobre inspirada em viewAbout do site."""
    st.markdown(
        f"""
<div class="section-head-inline">
<div class="eyebrow">{t["about_eyebrow"]}</div>
<h2 class="section-title">{t["about_title"]}</h2>
<p class="muted">{t["about_sub"]}</p>
</div>
""",
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown(f"### {t['about_obj_title']}")
            st.write(t["about_obj_text"])

            st.markdown(f"### {t['about_calc_title']}")
            st.write(t["about_calc_text"])

            st.markdown(f"### {t['about_levels_title']}")
            levels_html = "".join(
                f'<div class="benefit-item"><strong>{html.escape(name)}</strong><span>{html.escape(desc)}</span></div>'
                for name, desc in t["about_levels"]
            )
            st.markdown(f'<div class="benefit-list">{levels_html}</div>', unsafe_allow_html=True)

        with c2:
            st.markdown(f"### {t['about_scale_title']}")
            rows_html = "".join(
                f"<tr><td><strong>{html.escape(rng)}</strong></td><td>{html.escape(lbl)}</td><td class='small'>{html.escape(desc)}</td></tr>"
                for rng, lbl, desc in t["about_scale_rows"]
            )
            st.markdown(
                f'<table class="about-tbl"><thead><tr><th>1-7</th><th>{t["tbl_level"]}</th><th>{t["tbl_desc"]}</th></tr></thead><tbody>{rows_html}</tbody></table>',
                unsafe_allow_html=True,
            )

            st.write("")
            st.markdown(f"### {t['about_sql_title']}")
            st.write(t["about_sql_text"])


def _render_footer(logo_light_uri: str, t: dict[str, Any]) -> None:
    st.markdown(
        f"""
<footer class="site-footer">
<div class="footer-inner">
<div class="footer-brand">
<img src="{logo_light_uri}" alt="" />
<div>
<strong>RIATOTAI</strong>
<span>RIAT Optimization Through Artificial Intelligence</span>
</div>
</div>
<p>{t["footer_text"]}</p>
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
if _active_company is None and st.session_state.page in ("questionnaire", "reports"):
    st.session_state.page = "client"

_inject_styles(_theme)
_logo_blue_uri = _load_logo_data_uri(ASSETS_DIR / "logo-blue.png")
_logo_light_uri = _load_logo_data_uri(ASSETS_DIR / "logo-light.png")

_render_navbar(_logo_blue_uri, _active_company, st.session_state.page, _lang, _theme, _t)
_render_session_bar(_active_company, _t)

_page = st.session_state.page
if _page == "home":
    _render_home_page(_logo_light_uri, _lang, _t)
elif _page == "client":
    _render_client_page(_lang, _t, _active_company)
elif _page == "questionnaire":
    _render_questionnaire_page(_lang, _t, _active_company)
elif _page == "reports":
    _render_reports_page(_logo_light_uri, _lang, _theme, _t, _active_company)
elif _page == "about":
    _render_about_page(_t)

_render_footer(_logo_light_uri, _t)
