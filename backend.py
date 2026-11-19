"""Camada de dados SQL (SQLite), motor de otimização IA e exportação PDF para o RIATOTAI."""

from __future__ import annotations

import json
import secrets
import sqlite3
import textwrap
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(__file__).resolve().parent / "riatotai.db"

# --- CATÁLOGOS PARTILHADOS (PT / EN) ---
RIAT_DIMENSIONS: dict[str, dict[str, Any]] = {
    "Anticipation": {
        "code": "D01",
        "label": {"PT": "Antecipação", "EN": "Anticipation"},
        "short": {
            "PT": "Previsão de impactos sociais, éticos e ambientais a médio e longo prazo.",
            "EN": "Forecasting medium- and long-term social, ethical, and environmental impacts.",
        },
        "statement": {
            "PT": "O projeto prevê e modela impactos sociais, éticos e ambientais a médio/longo prazo?",
            "EN": "Does the project anticipate and model medium- and long-term social, ethical, and environmental impacts?",
        },
        "hint": {
            "PT": "Avalie se foram realizados estudos de prospetiva tecnológica e análise de riscos sistémicos.",
            "EN": "Assess whether technology foresight studies and systemic risk analyses have been conducted.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Reflection": {
        "code": "D02",
        "label": {"PT": "Reflexão", "EN": "Reflection"},
        "short": {
            "PT": "Avaliação crítica dos limites do conhecimento e das hipóteses de trabalho.",
            "EN": "Critical assessment of knowledge boundaries and working assumptions.",
        },
        "statement": {
            "PT": "A equipa reflete criticamente sobre os limites do seu conhecimento e hipóteses de trabalho?",
            "EN": "Does the team critically reflect on the limits of its knowledge and working assumptions?",
        },
        "hint": {
            "PT": "Considere a existência de reuniões de reflexão interna e revisão por pares ou peritos externos.",
            "EN": "Consider whether internal reflection sessions and peer or external expert reviews are in place.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Inclusion": {
        "code": "D03",
        "label": {"PT": "Inclusão", "EN": "Inclusion"},
        "short": {
            "PT": "Envolvimento de cidadãos, utilizadores finais e comunidades no codesign.",
            "EN": "Engagement of citizens, end users, and communities in co-design.",
        },
        "statement": {
            "PT": "Cidadãos, utilizadores finais e comunidades afetadas participam no codesign da solução?",
            "EN": "Do citizens, end users, and affected communities participate in co-designing the solution?",
        },
        "hint": {
            "PT": "Envolvimento ativo de utilizadores finais, ONG ou grupos de interesse desde fases precoces.",
            "EN": "Active involvement of end users, NGOs, or stakeholder groups from early stages.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Responsiveness": {
        "code": "D04",
        "label": {"PT": "Responsividade", "EN": "Responsiveness"},
        "short": {
            "PT": "Capacidade de adaptar objetivos e métodos em função de feedback recolhido.",
            "EN": "Ability to adapt objectives and methods based on collected feedback.",
        },
        "statement": {
            "PT": "O projeto adapta os seus objetivos e métodos em função do feedback recolhido?",
            "EN": "Does the project adapt its objectives and methods based on collected feedback?",
        },
        "hint": {
            "PT": "Flexibilidade para iterar o plano de trabalho perante alertas éticos ou novas exigências regulatórias.",
            "EN": "Flexibility to iterate the work plan in response to ethical alerts or new regulatory requirements.",
        },
        "core_in_phases": [2, 3],
    },
    "Transparency": {
        "code": "D05",
        "label": {"PT": "Transparência", "EN": "Transparency"},
        "short": {
            "PT": "Práticas de ciência aberta, dados FAIR e comunicação pública.",
            "EN": "Open Science practices, FAIR data sharing, and public communication.",
        },
        "statement": {
            "PT": "Existe um plano de ciência aberta (Open Access, partilha de dados FAIR e comunicação pública)?",
            "EN": "Is there an Open Science plan (Open Access, FAIR data sharing, and public communication)?",
        },
        "hint": {
            "PT": "Disponibilização de metodologias, publicações e dados sem comprometer segredos industriais.",
            "EN": "Sharing methodologies, publications, and data without compromising industrial secrets.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Governance": {
        "code": "D06",
        "label": {"PT": "Governança", "EN": "Governance"},
        "short": {
            "PT": "Mecanismos formais de comités éticos, gestão de risco e acompanhamento.",
            "EN": "Formal ethics committees, risk management, and oversight mechanisms.",
        },
        "statement": {
            "PT": "O consórcio implementa mecanismos formais de comités éticos e gestão de risco?",
            "EN": "Does the consortium implement formal ethics committees and risk management mechanisms?",
        },
        "hint": {
            "PT": "Existência de um Advisory Board independente ou comité ético no acompanhamento do projeto.",
            "EN": "Presence of an independent Advisory Board or ethics committee overseeing the project.",
        },
        "core_in_phases": [2, 3],
    },
    "Legal": {
        "code": "D07",
        "label": {"PT": "Conformidade Legal", "EN": "Legal"},
        "short": {
            "PT": "Cumprimento de diretivas europeias (RGPD, AI Act, segurança).",
            "EN": "Compliance with European directives (GDPR, AI Act, safety standards).",
        },
        "statement": {
            "PT": "O projeto está em estrita conformidade com diretivas europeias (GDPR, AI Act, normas de segurança)?",
            "EN": "Is the project in strict compliance with European directives (GDPR, AI Act, safety standards)?",
        },
        "hint": {
            "PT": "Mapeamento rigoroso do quadro regulatório comunitário aplicável ao setor.",
            "EN": "Thorough mapping of the EU regulatory framework applicable to the sector.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Ethical": {
        "code": "D08",
        "label": {"PT": "Ética", "EN": "Ethical"},
        "short": {
            "PT": "Salvaguarda de direitos fundamentais, privacidade, equidade e integridade.",
            "EN": "Safeguarding fundamental rights, privacy, fairness, and integrity.",
        },
        "statement": {
            "PT": "São salvaguardados direitos fundamentais, privacidade, equidade e não discriminação?",
            "EN": "Are fundamental rights, privacy, fairness, and non-discrimination safeguarded?",
        },
        "hint": {
            "PT": "Prevenção de enviesamentos algorítmicos, integridade na investigação e respeito pela dignidade humana.",
            "EN": "Prevention of algorithmic bias, research integrity, and respect for human dignity.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Environmental": {
        "code": "D09",
        "label": {"PT": "Ambiental", "EN": "Environmental"},
        "short": {
            "PT": "Redução da pegada de carbono, eco-design e princípio DNSH.",
            "EN": "Carbon footprint reduction, eco-design, and DNSH compliance.",
        },
        "statement": {
            "PT": "A solução reduz a pegada de carbono, consumo hídrico e adota princípios de eco-design?",
            "EN": "Does the solution reduce carbon footprint and water consumption while adopting eco-design principles?",
        },
        "hint": {
            "PT": "Avaliação de Ciclo de Vida (LCA) e conformidade com o princípio DNSH (Do No Significant Harm).",
            "EN": "Life Cycle Assessment (LCA) and compliance with the DNSH (Do No Significant Harm) principle.",
        },
        "core_in_phases": [2, 3],
    },
    "Social": {
        "code": "D10",
        "label": {"PT": "Social", "EN": "Social"},
        "short": {
            "PT": "Inclusão social, saúde pública, coesão territorial e alinhamento ODS.",
            "EN": "Social inclusion, public health, cohesion, and UN SDG alignment.",
        },
        "statement": {
            "PT": "O projeto promove inclusão social, redução de desigualdades ou melhoria de saúde pública?",
            "EN": "Does the project promote social inclusion, inequality reduction, or public health improvement?",
        },
        "hint": {
            "PT": "Geração de valor tangível para o bem-estar comunitário e alinhamento com os ODS.",
            "EN": "Tangible value creation for community well-being and alignment with the UN SDGs.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Economic": {
        "code": "D11",
        "label": {"PT": "Económica", "EN": "Economic"},
        "short": {
            "PT": "Viabilidade financeira, sustentabilidade do modelo e emprego qualificado.",
            "EN": "Financial viability, business model sustainability, and skilled jobs.",
        },
        "statement": {
            "PT": "O modelo de negócio assegura viabilidade financeira e acessibilidade de custos (frugality)?",
            "EN": "Does the business model ensure financial viability and cost accessibility (frugality)?",
        },
        "hint": {
            "PT": "Sustentabilidade económica e criação de postos de trabalho qualificados.",
            "EN": "Economic sustainability and creation of qualified jobs.",
        },
        "core_in_phases": [2, 3],
    },
    "Technological": {
        "code": "D12",
        "label": {"PT": "Tecnológica", "EN": "Technological"},
        "short": {
            "PT": "Interoperabilidade, robustez técnica, modularidade e rastreabilidade.",
            "EN": "Interoperability, technical robustness, modularity, and traceability.",
        },
        "statement": {
            "PT": "A tecnologia desenvolvida é interoperável, robusta e modular?",
            "EN": "Is the developed technology interoperable, robust, and modular?",
        },
        "hint": {
            "PT": "Capacidade de integração em infraestruturas existentes e rastreabilidade técnica.",
            "EN": "Ability to integrate with existing infrastructures and technical traceability.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Organizational": {
        "code": "D13",
        "label": {"PT": "Organizacional", "EN": "Organizational"},
        "short": {
            "PT": "Inovação responsável interna, igualdade de género e formação contínua.",
            "EN": "Internal responsible innovation, gender equality, and team training.",
        },
        "statement": {
            "PT": "A organização adota práticas internas de inovação responsável e igualdade de género?",
            "EN": "Does the organization adopt internal responsible innovation and gender equality practices?",
        },
        "hint": {
            "PT": "Plano de Igualdade de Género (GEP) e formação contínua da equipa em práticas responsáveis.",
            "EN": "Gender Equality Plan (GEP) and ongoing team training in responsible practices.",
        },
        "core_in_phases": [1, 2, 3],
    },
    "Educational": {
        "code": "D14",
        "label": {"PT": "Educacional", "EN": "Educational"},
        "short": {
            "PT": "Disseminação, capacitação técnica, workshops e literacia científica.",
            "EN": "Dissemination, technical capacity building, workshops, and science literacy.",
        },
        "statement": {
            "PT": "O projeto produz materiais de disseminação, capacitação técnica ou educação científica?",
            "EN": "Does the project produce dissemination materials, technical capacity building, or science education?",
        },
        "hint": {
            "PT": "Workshops, programas de formação avançada ou literacia científica para a sociedade.",
            "EN": "Workshops, advanced training programs, or scientific literacy initiatives for society.",
        },
        "core_in_phases": [2, 3],
    },
    "Industrial": {
        "code": "D15",
        "label": {"PT": "Industrial", "EN": "Industrial"},
        "short": {
            "PT": "Alinhamento com cadeias de valor industriais, circularidade e escalabilidade.",
            "EN": "Alignment with industrial value chains, circularity, and scalability.",
        },
        "statement": {
            "PT": "Existe alinhamento com cadeias de valor industriais e transição circular?",
            "EN": "Is there alignment with industrial value chains and circular transition?",
        },
        "hint": {
            "PT": "Simbioses industriais, circularidade de materiais e capacidade de escalabilidade fabril.",
            "EN": "Industrial symbiosis, material circularity, and manufacturing scalability.",
        },
        "core_in_phases": [3],
    },
    "Entrepreneurial": {
        "code": "D16",
        "label": {"PT": "Empreendedorismo", "EN": "Entrepreneurial"},
        "short": {
            "PT": "Exploração comercial, proteção de PI e atração de investimento privado.",
            "EN": "Commercial exploitation, IP protection, and private investment attraction.",
        },
        "statement": {
            "PT": "Existe uma estratégia de exploração comercial, proteção de PI (patentes) e atração de investimento privado?",
            "EN": "Is there a commercial exploitation strategy, IP protection (patents), and private investment attraction?",
        },
        "hint": {
            "PT": "Roadmap de exploração de propriedade intelectual e capacidade de mobilização de capital de risco.",
            "EN": "Intellectual property exploitation roadmap and ability to mobilize venture capital.",
        },
        "core_in_phases": [3],
    },
}

SECTORS: dict[str, list[str]] = {
    "PT": [
        "Indústria transformadora",
        "Tecnologias de informação e comunicação",
        "Agroalimentar e florestal",
        "Turismo",
        "Biotecnologia, saúde e ciências da vida",
        "Energia, clima e economia circular",
        "Construção e materiais avançados",
        "Comércio e serviços",
        "Mobilidade e transportes",
        "Outro",
    ],
    "EN": [
        "Manufacturing industry",
        "Information and communication technologies",
        "Agrifood and forestry",
        "Tourism",
        "Biotechnology, health, and life sciences",
        "Energy, climate, and circular economy",
        "Construction and advanced materials",
        "Commerce and services",
        "Mobility and transport",
        "Other",
    ],
}

COMPANY_SIZES: dict[str, list[str]] = {
    "PT": [
        "Micro empresa (< 10 trabalhadores)",
        "Pequena empresa (10-49)",
        "Média empresa (50-249)",
        "Small Mid Cap (250-499)",
        "Grande empresa (>= 250) / Centro de I&D",
    ],
    "EN": [
        "Micro enterprise (< 10 employees)",
        "Small enterprise (10-49)",
        "Medium enterprise (50-249)",
        "Small Mid Cap (250-499)",
        "Large enterprise (>= 250) / R&D Center",
    ],
}

HIGHER_ED_RATIOS: dict[str, list[str]] = {
    "PT": ["Nenhum", "Menos de 10%", "Entre 10% e 30%", "Entre 30% e 50%", "Mais de 50%"],
    "EN": ["None", "Less than 10%", "10% to 30%", "30% to 50%", "Over 50%"],
}

TURNOVER_RANGES: dict[str, list[str]] = {
    "PT": ["Até 500 mil EUR", "500 mil EUR - 2 M EUR", "2 M EUR - 10 M EUR", "10 M EUR - 50 M EUR", "Mais de 50 M EUR"],
    "EN": ["Up to 500k EUR", "500k EUR - 2M EUR", "2M EUR - 10M EUR", "10M EUR - 50M EUR", "Over 50M EUR"],
}

EXPORT_RATIOS: dict[str, list[str]] = {
    "PT": ["0%", "Até 10%", "Entre 10% e 25%", "Entre 25% e 50%", "Mais de 50%"],
    "EN": ["0%", "Up to 10%", "10% to 25%", "25% to 50%", "Over 50%"],
}

AUTONOMY_LEVELS: dict[str, list[str]] = {
    "PT": ["Negativa", "Inferior a 15%", "Entre 15% e 30%", "Entre 30% e 50%", "Superior a 50%", "Não sei"],
    "EN": ["Negative", "Below 15%", "15% to 30%", "30% to 50%", "Above 50%", "Unknown"],
}

REGIONS: dict[str, list[str]] = {
    "PT": [
        "Norte",
        "Centro",
        "Oeste e Vale do Tejo",
        "Grande Lisboa",
        "Península de Setúbal",
        "Alentejo",
        "Algarve",
        "R. A. Açores",
        "R. A. Madeira",
    ],
    "EN": [
        "North (Norte)",
        "Center (Centro)",
        "West & Tagus Valley",
        "Greater Lisbon",
        "Setubal Peninsula",
        "Alentejo",
        "Algarve",
        "Azores",
        "Madeira",
    ],
}

PREV_FUNDING_OPTIONS: dict[str, list[str]] = {
    "PT": ["Nunca", "Sim, uma vez", "Sim, várias vezes", "Sim, com projetos em execução"],
    "EN": ["Never", "Yes, once", "Yes, several times", "Yes, with ongoing projects"],
}

CONTACT_ROLES: dict[str, list[str]] = {
    "PT": [
        "Administração / Gerência",
        "Direção financeira",
        "Direção técnica / I&D",
        "Gestão de projetos",
        "Consultor externo",
        "Outro",
    ],
    "EN": [
        "Board / Executive Management",
        "Finance Director",
        "Technical / R&D Director",
        "Project Manager",
        "External Consultant",
        "Other",
    ],
}

PROGRAMS: dict[str, list[str]] = {
    "PT": [
        "SI Inovação Produtiva",
        "SI Investigação e Desenvolvimento Tecnológico (I&DT)",
        "SI Qualificação e Internacionalização de PME",
        "PRR — Agendas Mobilizadoras / Descarbonização",
        "Horizonte Europa / EIC Accelerator",
        "Outro / Ainda não definido",
    ],
    "EN": [
        "Productive Innovation Incentive (PT2030)",
        "R&D and Technological Innovation (I&DT)",
        "SME Qualification and Internationalization",
        "PRR — Mobilizing Agendas / Decarbonization",
        "Horizon Europe / EIC Accelerator",
        "Other / Not yet defined",
    ],
}

INVESTMENT_RANGES: dict[str, list[str]] = {
    "PT": ["Até 250 mil EUR", "250 mil EUR - 1 M EUR", "1 M EUR - 5 M EUR", "5 M EUR - 25 M EUR", "Mais de 25 M EUR"],
    "EN": ["Up to 250k EUR", "250k EUR - 1M EUR", "1M EUR - 5M EUR", "5M EUR - 25M EUR", "Over 25M EUR"],
}

INVESTMENT_OBJECTIVES: dict[str, list[str]] = {
    "PT": [
        "Novo produto ou serviço",
        "Aumento de capacidade produtiva",
        "Diversificação de mercados",
        "Modernização / digitalização",
        "Descarbonização / eficiência energética",
        "Atividades de I&D",
    ],
    "EN": [
        "New product or service",
        "Production capacity expansion",
        "Market diversification",
        "Modernization / digitalization",
        "Decarbonization / energy efficiency",
        "R&D activities",
    ],
}

INNOVATION_SCOPES: dict[str, list[str]] = {
    "PT": [
        "Novo para a empresa",
        "Novo para o mercado nacional",
        "Novo para o mercado internacional",
        "Novo a nível mundial",
    ],
    "EN": [
        "New to the company",
        "New to the national market",
        "New to the international market",
        "New worldwide",
    ],
}

PHASE_LABELS: dict[str, dict[int, str]] = {
    "PT": {
        1: "Fase 1: Conceção e Planeamento Inicial (Escopo)",
        2: "Fase 2: Execução e Desenvolvimento Tecnológico (~25%-75%)",
        3: "Fase 3: Pré-Lançamento e Preparação de Mercado (Go-to-market)",
    },
    "EN": {
        1: "Phase 1: Concept and Initial Planning (Scoping)",
        2: "Phase 2: Execution and Technological Development (~25%-75%)",
        3: "Phase 3: Pre-Launch and Market Readiness (Go-to-market)",
    },
}


# --- PERSISTÊNCIA SQL (SQLITE) ---
_ASSESSMENT_SELECT_SQL = """
    SELECT a.*, c.nif AS company_nif, c.name AS company_name,
           c.sector_idx AS company_sector_idx, c.cae AS company_cae,
           c.size_idx AS company_size_idx, c.employees AS company_employees,
           c.higher_ed_idx AS company_higher_ed_idx, c.turnover_idx AS company_turnover_idx,
           c.export_idx AS company_export_idx, c.autonomy_idx AS company_autonomy_idx,
           c.region_idx AS company_region_idx, c.prev_funding_idx AS company_prev_funding_idx,
           c.contact_name AS company_contact_name, c.contact_role_idx AS company_contact_role_idx,
           c.contact_email AS company_contact_email
    FROM assessments a
    JOIN companies c ON c.id = a.company_id
"""


@contextmanager
def _get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Abre ligação SQLite com chaves estrangeiras, commit automático e fecho garantido."""
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Cria as tabelas SQL necessárias se ainda não existirem."""
    with _get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nif TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                sector_idx INTEGER NOT NULL DEFAULT 0,
                cae TEXT NOT NULL DEFAULT '',
                size_idx INTEGER NOT NULL DEFAULT 0,
                employees INTEGER NOT NULL DEFAULT 10,
                higher_ed_idx INTEGER NOT NULL DEFAULT 2,
                turnover_idx INTEGER NOT NULL DEFAULT 1,
                export_idx INTEGER NOT NULL DEFAULT 1,
                autonomy_idx INTEGER NOT NULL DEFAULT 2,
                region_idx INTEGER NOT NULL DEFAULT 0,
                founded INTEGER NOT NULL DEFAULT 2018,
                website TEXT NOT NULL DEFAULT '',
                prev_funding_idx INTEGER NOT NULL DEFAULT 0,
                contact_name TEXT NOT NULL DEFAULT '',
                contact_role_idx INTEGER NOT NULL DEFAULT 0,
                contact_email TEXT NOT NULL DEFAULT '',
                default_program_idx INTEGER NOT NULL DEFAULT 0,
                default_investment_idx INTEGER NOT NULL DEFAULT 1,
                default_objective_idx INTEGER NOT NULL DEFAULT 0,
                default_scope_idx INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                company_id INTEGER NOT NULL,
                project_name TEXT NOT NULL,
                program_idx INTEGER NOT NULL,
                investment_idx INTEGER NOT NULL,
                objective_idx INTEGER NOT NULL,
                scope_idx INTEGER NOT NULL,
                phase INTEGER NOT NULL,
                trl INTEGER NOT NULL,
                mrl INTEGER NOT NULL,
                srl INTEGER NOT NULL,
                selected_dimensions_json TEXT NOT NULL,
                ai_reasons_json TEXT NOT NULL DEFAULT '[]',
                answers_json TEXT NOT NULL,
                total_score INTEGER NOT NULL,
                max_possible INTEGER NOT NULL,
                avg_score REAL NOT NULL,
                percentage REAL NOT NULL,
                level_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


def _now_iso() -> str:
    """Devolve timestamp ISO UTC."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _gen_unique_code(conn: sqlite3.Connection) -> str:
    """Gera um código único no formato XXXX-XXXX para identificar cada relatório."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(25):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        code = f"{raw[:4]}-{raw[4:]}"
        row = conn.execute("SELECT 1 FROM assessments WHERE code = ?", (code,)).fetchone()
        if not row:
            return code
    raise RuntimeError("Não foi possível gerar código único para o relatório.")


def upsert_company(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Cria ou atualiza o perfil completo de uma empresa cliente pelo NIF."""
    nif = str(data.get("nif", "")).strip()
    name = str(data.get("name", "")).strip()
    if not nif or not name:
        raise ValueError("NIF e Nome da empresa são obrigatórios.")

    now = _now_iso()
    payload = {
        "nif": nif,
        "name": name,
        "sector_idx": int(data.get("sector_idx", 0)),
        "cae": str(data.get("cae", "")).strip(),
        "size_idx": int(data.get("size_idx", 0)),
        "employees": int(data.get("employees", 10)),
        "higher_ed_idx": int(data.get("higher_ed_idx", 2)),
        "turnover_idx": int(data.get("turnover_idx", 1)),
        "export_idx": int(data.get("export_idx", 1)),
        "autonomy_idx": int(data.get("autonomy_idx", 2)),
        "region_idx": int(data.get("region_idx", 0)),
        "founded": int(data.get("founded", 2018)),
        "website": str(data.get("website", "")).strip(),
        "prev_funding_idx": int(data.get("prev_funding_idx", 0)),
        "contact_name": str(data.get("contact_name", "")).strip(),
        "contact_role_idx": int(data.get("contact_role_idx", 0)),
        "contact_email": str(data.get("contact_email", "")).strip(),
        "default_program_idx": int(data.get("default_program_idx", 0)),
        "default_investment_idx": int(data.get("default_investment_idx", 1)),
        "default_objective_idx": int(data.get("default_objective_idx", 0)),
        "default_scope_idx": int(data.get("default_scope_idx", 1)),
        "updated_at": now,
    }

    with _get_conn(db_path) as conn:
        existing = conn.execute("SELECT id FROM companies WHERE nif = ?", (nif,)).fetchone()
        if existing:
            cols = ", ".join(f"{k} = :{k}" for k in payload if k != "nif")
            conn.execute(f"UPDATE companies SET {cols} WHERE nif = :nif", payload)
            company_id = int(existing["id"])
        else:
            payload["created_at"] = now
            cols = ", ".join(payload.keys())
            placeholders = ", ".join(f":{k}" for k in payload.keys())
            cur = conn.execute(f"INSERT INTO companies ({cols}) VALUES ({placeholders})", payload)
            company_id = int(cur.lastrowid)
        conn.commit()

    company = get_company_by_id(company_id, db_path)
    if company is None:
        raise RuntimeError("Erro ao recuperar perfil de empresa gravado.")
    return company


def get_company_by_id(company_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Obtém uma empresa pelo ID interno."""
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return dict(row) if row else None


def get_company_by_nif(nif: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Obtém uma empresa pelo NIF."""
    cleaned = nif.strip()
    if not cleaned:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE nif = ?", (cleaned,)).fetchone()
        return dict(row) if row else None


def list_companies(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Lista todas as empresas registadas ordenadas por atualização mais recente."""
    with _get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM companies ORDER BY updated_at DESC, id DESC").fetchall()
        return [dict(r) for r in rows]


def _compute_scores(answers: dict[str, int]) -> tuple[int, int, float, float, str]:
    """Calcula pontuação total, máxima, média, percentagem e chave de nível."""
    if not answers:
        return 0, 0, 0.0, 0.0, "low"
    total_score = sum(int(v) for v in answers.values())
    max_possible = len(answers) * 7
    avg_score = total_score / len(answers)
    percentage = (total_score / max_possible) * 100.0
    if percentage >= 75.0:
        level_key = "high"
    elif percentage >= 50.0:
        level_key = "mid"
    else:
        level_key = "low"
    return total_score, max_possible, avg_score, percentage, level_key


def save_assessment(
    company_id: int,
    project_data: dict[str, Any],
    selected_dimensions: list[str],
    answers: dict[str, int],
    ai_reasons: list[str] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grava uma avaliação RIAT completa no histórico SQL e devolve o registo completo."""
    total_score, max_possible, avg_score, percentage, level_key = _compute_scores(answers)
    now = _now_iso()
    with _get_conn(db_path) as conn:
        code = _gen_unique_code(conn)
        conn.execute(
            """
            INSERT INTO assessments (
                code, company_id, project_name, program_idx, investment_idx,
                objective_idx, scope_idx, phase, trl, mrl, srl,
                selected_dimensions_json, ai_reasons_json, answers_json,
                total_score, max_possible, avg_score, percentage, level_key, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                int(company_id),
                str(project_data.get("project_name", "Projeto RIAT")).strip() or "Projeto RIAT",
                int(project_data.get("program_idx", 0)),
                int(project_data.get("investment_idx", 1)),
                int(project_data.get("objective_idx", 0)),
                int(project_data.get("scope_idx", 1)),
                int(project_data.get("phase", 1)),
                int(project_data.get("trl", 4)),
                int(project_data.get("mrl", 3)),
                int(project_data.get("srl", 4)),
                json.dumps(list(selected_dimensions)),
                json.dumps(list(ai_reasons or [])),
                json.dumps({k: int(v) for k, v in answers.items()}),
                total_score,
                max_possible,
                avg_score,
                percentage,
                level_key,
                now,
            ),
        )
        conn.commit()
    saved = get_assessment_by_code(code, db_path)
    if saved is None:
        raise RuntimeError("Erro ao recuperar avaliação gravada.")
    return saved


def _hydrate_assessment(row: sqlite3.Row) -> dict[str, Any]:
    """Converte uma linha SQL de avaliação juntada com a empresa num dicionário rico."""
    d = dict(row)
    d["selected_dimensions"] = json.loads(d.pop("selected_dimensions_json"))
    d["ai_reasons"] = json.loads(d.pop("ai_reasons_json"))
    d["answers"] = {k: int(v) for k, v in json.loads(d.pop("answers_json")).items()}
    return d


def get_assessment_by_code(code: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Carrega um relatório completo pelo seu código único."""
    cleaned = code.strip().upper()
    if not cleaned:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute(_ASSESSMENT_SELECT_SQL + " WHERE a.code = ?", (cleaned,)).fetchone()
        return _hydrate_assessment(row) if row else None


def list_assessments(company_id: int | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Lista avaliações gravadas, opcionalmente filtradas por empresa."""
    with _get_conn(db_path) as conn:
        if company_id is not None:
            rows = conn.execute(
                _ASSESSMENT_SELECT_SQL + " WHERE a.company_id = ? ORDER BY a.created_at DESC, a.id DESC",
                (int(company_id),),
            ).fetchall()
        else:
            rows = conn.execute(_ASSESSMENT_SELECT_SQL + " ORDER BY a.created_at DESC, a.id DESC").fetchall()
        return [_hydrate_assessment(r) for r in rows]


def delete_assessment(code: str, db_path: Path | None = None) -> bool:
    """Elimina uma avaliação do histórico pelo código único."""
    with _get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM assessments WHERE code = ?", (code.strip().upper(),))
        conn.commit()
        return cur.rowcount > 0


def seed_demo_company_if_empty(db_path: Path | None = None) -> None:
    """Insere uma empresa de demonstração e uma auditoria inicial caso a base de dados esteja vazia."""
    if list_companies(db_path):
        return
    demo_company = upsert_company(
        {
            "nif": "509123456",
            "name": "BioPlast Innovation, Lda.",
            "sector_idx": 0,
            "cae": "22292",
            "size_idx": 1,
            "employees": 28,
            "higher_ed_idx": 3,
            "turnover_idx": 2,
            "export_idx": 3,
            "autonomy_idx": 3,
            "region_idx": 0,
            "founded": 2018,
            "website": "https://bioplast.example.pt",
            "prev_funding_idx": 1,
            "contact_name": "Ana Silva",
            "contact_role_idx": 2,
            "contact_email": "ana.silva@bioplast.example.pt",
            "default_program_idx": 4,
            "default_investment_idx": 2,
            "default_objective_idx": 4,
            "default_scope_idx": 2,
        },
        db_path=db_path,
    )
    project_cfg = {
        "project_name": "BioPlast-Horizon",
        "program_idx": 4,
        "investment_idx": 2,
        "objective_idx": 4,
        "scope_idx": 2,
        "phase": 2,
        "trl": 5,
        "mrl": 4,
        "srl": 5,
    }
    dims, reasons = optimize_dimensions_for_profile(demo_company, project_cfg, lang="PT")
    sample_scores = {
        "Anticipation": 6,
        "Reflection": 5,
        "Inclusion": 4,
        "Responsiveness": 5,
        "Transparency": 6,
        "Governance": 4,
        "Legal": 6,
        "Ethical": 6,
        "Environmental": 7,
        "Social": 5,
        "Economic": 4,
        "Technological": 6,
        "Organizational": 5,
        "Educational": 3,
        "Industrial": 5,
        "Entrepreneurial": 4,
    }
    answers = {d: sample_scores.get(d, 5) for d in dims}
    save_assessment(demo_company["id"], project_cfg, dims, answers, reasons, db_path=db_path)


# --- MOTOR DE OTIMIZAÇÃO IA ---
def optimize_dimensions_for_profile(
    company: dict[str, Any],
    project: dict[str, Any],
    lang: str = "PT",
) -> tuple[list[str], list[str]]:
    """Seleciona dinamicamente as dimensões críticas com base no perfil da empresa e do projeto."""
    phase = int(project.get("phase", 1))
    trl = int(project.get("trl", 4))
    mrl = int(project.get("mrl", 3))
    srl = int(project.get("srl", 4))
    program_idx = int(project.get("program_idx", 0))
    objective_idx = int(project.get("objective_idx", 0))
    scope_idx = int(project.get("scope_idx", 1))

    sector_idx = int(company.get("sector_idx", 0))
    size_idx = int(company.get("size_idx", 0))
    export_idx = int(company.get("export_idx", 0))
    autonomy_idx = int(company.get("autonomy_idx", 2))
    higher_ed_idx = int(company.get("higher_ed_idx", 2))
    prev_funding_idx = int(company.get("prev_funding_idx", 0))

    selected = {dim for dim, data in RIAT_DIMENSIONS.items() if phase in data["core_in_phases"]}
    reasons: list[str] = []

    def _msg(pt: str, en: str) -> str:
        return en if lang == "EN" else pt

    reasons.append(
        _msg(
            f"Base de dimensões nucleares selecionada para a Fase {phase}.",
            f"Core dimension baseline selected for Phase {phase}.",
        )
    )

    if trl < 5 and "Industrial" in selected:
        selected.remove("Industrial")
        reasons.append(
            _msg(
                f"Industrial omitida: TRL {trl} (< 5) indica validação ainda precoce.",
                f"Industrial omitted: TRL {trl} (< 5) indicates early-stage validation.",
            )
        )
    elif trl >= 6 and "Industrial" not in selected:
        selected.add("Industrial")
        reasons.append(
            _msg(
                f"Industrial ativada: TRL {trl} (>= 6) exige alinhamento com escalabilidade fabril.",
                f"Industrial added: TRL {trl} (>= 6) requires industrial scaling alignment.",
            )
        )

    if mrl < 5 and scope_idx < 2 and export_idx < 3 and "Entrepreneurial" in selected:
        selected.remove("Entrepreneurial")
        reasons.append(
            _msg(
                f"Empreendedorismo omitida: MRL {mrl} (< 5) e foco comercial ainda preliminar.",
                f"Entrepreneurial omitted: MRL {mrl} (< 5) indicates preliminary market readiness.",
            )
        )
    elif mrl >= 6 or scope_idx >= 2 or export_idx >= 3:
        if "Entrepreneurial" not in selected:
            selected.add("Entrepreneurial")
            reasons.append(
                _msg(
                    "Empreendedorismo ativada: âmbito internacional/exportador ou MRL elevado.",
                    "Entrepreneurial added: international/export orientation or high MRL.",
                )
            )
        selected.add("Economic")

    if objective_idx == 4 or sector_idx == 5 or program_idx == 3:
        if "Environmental" not in selected:
            selected.add("Environmental")
            reasons.append(
                _msg(
                    "Ambiental reforçada: setor de energia/clima, objetivo de descarbonização ou aviso PRR.",
                    "Environmental prioritized: climate/energy sector, decarbonization goal, or PRR call.",
                )
            )
    elif sector_idx == 1 and phase == 1 and "Environmental" in selected:
        selected.remove("Environmental")
        reasons.append(
            _msg(
                "Ambiental reduzida: projeto de TIC/Software em Fase 1 sem foco ambiental direto.",
                "Environmental deprioritized: Phase 1 ICT/Software project without direct green focus.",
            )
        )

    if program_idx in (1, 4) or higher_ed_idx >= 3:
        selected.update(["Transparency", "Ethical", "Legal"])
        reasons.append(
            _msg(
                "Transparência, Ética e Legal reforçadas para avisos de I&D / Horizonte Europa.",
                "Transparency, Ethical, and Legal reinforced for R&D / Horizon Europe programs.",
            )
        )

    if autonomy_idx in (0, 1) and "Economic" not in selected:
        selected.add("Economic")
        reasons.append(
            _msg(
                "Económica adicionada: autonomia financeira reduzida exige demonstração de viabilidade.",
                "Economic added: lower financial autonomy requires stronger viability proof.",
            )
        )

    if size_idx >= 2 or prev_funding_idx >= 2:
        if "Governance" not in selected:
            selected.add("Governance")
            reasons.append(
                _msg(
                    "Governança ativada: dimensão da empresa ou histórico de apoios exige gestão formal de risco.",
                    "Governance added: enterprise scale or prior funding requires formal risk governance.",
                )
            )

    if srl <= 3:
        selected.update(["Inclusion", "Social"])
        reasons.append(
            _msg(
                f"Inclusão e Social priorizadas: SRL {srl} (<= 3) requer maior envolvimento de stakeholders.",
                f"Inclusion and Social prioritized: SRL {srl} (<= 3) calls for stronger stakeholder engagement.",
            )
        )

    ordered = [dim for dim in RIAT_DIMENSIONS if dim in selected]
    if len(ordered) < 6:
        for dim in RIAT_DIMENSIONS:
            if dim not in ordered:
                ordered.append(dim)
            if len(ordered) >= 6:
                break

    return ordered, reasons


# --- GERADOR DE RELATÓRIO PDF VETORIAL NATIVO ---
def _pdf_escape(text: str) -> bytes:
    """Codifica texto em cp1252 e escapa caracteres reservados de strings PDF."""
    safe = text.replace("\u2014", "-").replace("\u2013", "-")
    raw = safe.encode("cp1252", errors="replace")
    out = bytearray()
    for b in raw:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
        out.append(b)
    return bytes(out)


class _PDFCanvas:
    """Construtor minimalista de documentos PDF A4 multi-página em Python puro."""

    PAGE_W = 595.28
    PAGE_H = 841.89
    MARGIN = 44.0

    def __init__(self) -> None:
        self.pages: list[bytearray] = []
        self.y = self.PAGE_H - self.MARGIN
        self.new_page()

    def new_page(self) -> None:
        self.pages.append(bytearray())
        self.y = self.PAGE_H - self.MARGIN

    @property
    def _buf(self) -> bytearray:
        return self.pages[-1]

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < self.MARGIN + 22:
            self.new_page()

    def rect(self, x: float, y: float, w: float, h: float, fill_rgb: tuple[float, float, float] | None = None, stroke_rgb: tuple[float, float, float] | None = None, line_w: float = 0.8) -> None:
        ops = []
        if fill_rgb is not None:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            ops.append(f"{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}\n")
        self._buf.extend(" ".join(ops).encode("ascii"))

    def text(self, x: float, y: float, content: str, size: float = 10.0, bold: bool = False, rgb: tuple[float, float, float] = (0.05, 0.08, 0.11)) -> None:
        font = "F2" if bold else "F1"
        self._buf.extend(f"BT /{font} {size:.1f} Tf {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg 1 0 0 1 {x:.2f} {y:.2f} Tm (".encode("ascii"))
        self._buf.extend(_pdf_escape(content))
        self._buf.extend(b") Tj ET\n")

    def wrapped_text(self, x: float, content: str, width_chars: int = 88, size: float = 9.5, leading: float = 13.0, bold: bool = False, rgb: tuple[float, float, float] = (0.13, 0.15, 0.16)) -> None:
        lines = textwrap.wrap(content, width=width_chars) or [""]
        for line in lines:
            self.ensure_space(leading)
            self.text(x, self.y, line, size=size, bold=bold, rgb=rgb)
            self.y -= leading

    def build(self, footer_label: str) -> bytes:
        total_pages = len(self.pages)
        for idx, buf in enumerate(self.pages, start=1):
            # Rodapé em cada página
            footer_ops = bytearray()
            footer_ops.extend(f"0.6 w 0.87 0.89 0.90 RG {self.MARGIN:.2f} 34.00 m {self.PAGE_W - self.MARGIN:.2f} 34.00 l S\n".encode("ascii"))
            self.pages[idx - 1].extend(footer_ops)
            # Guardar posição y temporária para desenhar texto do rodapé
            old_buf = self.pages[idx - 1]
            tmp = bytearray()
            tmp.extend(b"BT /F1 8.0 Tf 0.42 0.46 0.49 rg 1 0 0 1 44.00 22.00 Tm (")
            tmp.extend(_pdf_escape(footer_label))
            tmp.extend(b") Tj ET\n")
            tmp.extend(f"BT /F1 8.0 Tf 0.42 0.46 0.49 rg 1 0 0 1 {self.PAGE_W - 88:.2f} 22.00 Tm (".encode("ascii"))
            tmp.extend(_pdf_escape(f"{idx} / {total_pages}"))
            tmp.extend(b") Tj ET\n")
            old_buf.extend(tmp)

        objects: list[bytes] = []
        # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
        # Pages start at object 5 (page + content pairs)
        page_ids = []
        next_id = 5
        page_objs: list[tuple[int, int, bytes]] = []
        for stream in self.pages:
            page_id = next_id
            content_id = next_id + 1
            next_id += 2
            page_ids.append(page_id)
            page_objs.append((page_id, content_id, bytes(stream)))

        kids_ref = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(page_ids)} >>".encode("ascii"))
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        for page_id, content_id, stream in page_objs:
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.PAGE_W:.2f} {self.PAGE_H:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii")
            content_obj = f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
            objects.append(page_dict)
            objects.append(content_obj)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for obj_id, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        return bytes(out)


def generate_report_pdf(report: dict[str, Any], lang: str = "PT") -> bytes:
    """Gera um relatório executivo em formato PDF para a avaliação fornecida."""
    is_en = lang == "EN"
    pdf = _PDFCanvas()
    w_usable = pdf.PAGE_W - 2 * pdf.MARGIN

    navy = (0.000, 0.176, 0.275)
    primary = (0.000, 0.545, 0.745)
    soft = (0.902, 0.961, 0.984)
    border = (0.850, 0.878, 0.902)
    ink = (0.051, 0.078, 0.110)
    muted = (0.424, 0.459, 0.490)
    white = (1.0, 1.0, 1.0)

    lvl_colors = {
        "high": (0.098, 0.529, 0.329),
        "mid": (0.902, 0.655, 0.000),
        "low": (0.863, 0.208, 0.271),
    }
    lvl_names = {
        "PT": {"high": "ALTO", "mid": "MÉDIO", "low": "BAIXO"},
        "EN": {"high": "HIGH", "mid": "MEDIUM", "low": "LOW"},
    }
    lvl_key = report["level_key"]
    lvl_rgb = lvl_colors.get(lvl_key, primary)
    lvl_name = lvl_names["EN" if is_en else "PT"][lvl_key]

    # Cabeçalho principal
    pdf.rect(0, pdf.PAGE_H - 86, pdf.PAGE_W, 86, fill_rgb=navy)
    pdf.rect(0, pdf.PAGE_H - 90, pdf.PAGE_W, 4, fill_rgb=primary)
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 36, "RIATOTAI", size=20, bold=True, rgb=white)
    subtitle = (
        "RIAT Optimization Through Artificial Intelligence - Audit Report"
        if is_en
        else "RIAT Optimization Through Artificial Intelligence - Relatório de Auditoria"
    )
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 56, subtitle, size=10, bold=False, rgb=(0.369, 0.769, 0.918))
    date_str = str(report["created_at"])[:10]
    code_label = f"Code: {report['code']}  |  {date_str}" if is_en else f"Código: {report['code']}  |  {date_str}"
    pdf.text(pdf.PAGE_W - pdf.MARGIN - 165, pdf.PAGE_H - 36, code_label, size=9.5, bold=True, rgb=white)

    pdf.y = pdf.PAGE_H - 114

    # Caixa de pontuação global
    pdf.rect(pdf.MARGIN, pdf.y - 54, w_usable, 60, fill_rgb=soft, stroke_rgb=primary, line_w=1.0)
    pct_txt = f"{report['percentage']:.1f}%"
    avg_txt = f"{report['avg_score']:.2f} / 7.0"
    score_title = "Global Alignment Score" if is_en else "Pontuação Global de Alinhamento"
    pdf.text(pdf.MARGIN + 14, pdf.y - 14, score_title, size=9.5, bold=True, rgb=navy)
    pdf.text(pdf.MARGIN + 14, pdf.y - 38, f"{pct_txt}  ({avg_txt})", size=18, bold=True, rgb=primary)
    pdf.rect(pdf.PAGE_W - pdf.MARGIN - 145, pdf.y - 38, 130, 26, fill_rgb=lvl_rgb)
    lvl_lbl = f"LEVEL: {lvl_name}" if is_en else f"NÍVEL: {lvl_name}"
    pdf.text(pdf.PAGE_W - pdf.MARGIN - 132, pdf.y - 29, lvl_lbl, size=10, bold=True, rgb=white)
    pdf.y -= 74

    # Secção de Identificação
    sec_id = "1. Identification and Profile" if is_en else "1. Identificação e Perfil"
    pdf.text(pdf.MARGIN, pdf.y, sec_id, size=12, bold=True, rgb=navy)
    pdf.y -= 16

    lang_key = "EN" if is_en else "PT"
    sector = SECTORS[lang_key][report["company_sector_idx"]]
    size_lbl = COMPANY_SIZES[lang_key][report["company_size_idx"]]
    region = REGIONS[lang_key][report["company_region_idx"]]
    program = PROGRAMS[lang_key][report["program_idx"]]
    objective = INVESTMENT_OBJECTIVES[lang_key][report["objective_idx"]]
    phase_lbl = PHASE_LABELS[lang_key][report["phase"]]

    meta_rows = [
        ("Company" if is_en else "Empresa", f"{report['company_name']} (NIF: {report['company_nif']})"),
        ("Sector / Region" if is_en else "Setor / Região", f"{sector} | {region}"),
        ("Size" if is_en else "Dimensão", size_lbl),
        ("Project" if is_en else "Projeto", report["project_name"]),
        ("Program" if is_en else "Programa", program),
        ("Objective" if is_en else "Objetivo", objective),
        ("Phase" if is_en else "Fase", phase_lbl),
        ("Maturity" if is_en else "Maturidade", f"TRL {report['trl']} | MRL {report['mrl']} | SRL {report['srl']}"),
    ]
    for k, v in meta_rows:
        pdf.ensure_space(15)
        pdf.text(pdf.MARGIN, pdf.y, f"{k}:", size=9.2, bold=True, rgb=muted)
        pdf.text(pdf.MARGIN + 115, pdf.y, v[:82], size=9.2, bold=False, rgb=ink)
        pdf.y -= 14

    pdf.y -= 8

    # Secção Pontuações por Dimensão
    sec_scores = "2. Scores by RIAT Dimension" if is_en else "2. Pontuações por Dimensão RIAT"
    pdf.ensure_space(36)
    pdf.text(pdf.MARGIN, pdf.y, sec_scores, size=12, bold=True, rgb=navy)
    pdf.y -= 18

    for dim, score in report["answers"].items():
        pdf.ensure_space(18)
        dim_lbl = RIAT_DIMENSIONS[dim]["label"][lang_key]
        bar_x = pdf.MARGIN + 175
        bar_w = 240.0
        fill_w = bar_w * (score / 7.0)
        bar_rgb = lvl_colors["high"] if score >= 5 else (lvl_colors["mid"] if score >= 3 else lvl_colors["low"])

        pdf.text(pdf.MARGIN, pdf.y, dim_lbl, size=9.5, bold=True, rgb=ink)
        pdf.rect(bar_x, pdf.y - 1, bar_w, 8, fill_rgb=(0.91, 0.93, 0.95), stroke_rgb=border, line_w=0.4)
        pdf.rect(bar_x, pdf.y - 1, fill_w, 8, fill_rgb=bar_rgb)
        pdf.text(bar_x + bar_w + 14, pdf.y, f"{score} / 7", size=9.5, bold=True, rgb=ink)
        pdf.y -= 17

    pdf.y -= 10

    # Recomendações prioritárias
    sorted_dims = sorted(report["answers"].items(), key=lambda x: x[1])
    weakest = [d for d in sorted_dims if d[1] < 5][:3]
    sec_recs = "3. Priority Recommendations" if is_en else "3. Recomendações Prioritárias"
    pdf.ensure_space(34)
    pdf.text(pdf.MARGIN, pdf.y, sec_recs, size=12, bold=True, rgb=navy)
    pdf.y -= 16

    if weakest:
        for dim, score in weakest:
            dim_lbl = RIAT_DIMENSIONS[dim]["label"][lang_key]
            hint = RIAT_DIMENSIONS[dim]["hint"][lang_key]
            prio_txt = ("HIGH" if score <= 3 else "MEDIUM") if is_en else ("ALTA" if score <= 3 else "MÉDIA")
            pdf.ensure_space(32)
            pdf.text(pdf.MARGIN, pdf.y, f"[{prio_txt}] {dim_lbl} ({score}/7)", size=9.8, bold=True, rgb=primary)
            pdf.y -= 13
            pdf.wrapped_text(pdf.MARGIN + 10, hint, width_chars=86, size=9.0, leading=12.0, rgb=ink)
            pdf.y -= 4
    else:
        ok_msg = (
            "All evaluated dimensions meet or exceed the excellence threshold (>= 5/7)."
            if is_en
            else "Todas as dimensões avaliadas cumprem o patamar de excelência (>= 5/7)."
        )
        pdf.wrapped_text(pdf.MARGIN, ok_msg, width_chars=88, size=9.5, leading=13.0, rgb=lvl_colors["high"])

    pdf.y -= 8

    # Pontos Fortes
    strengths = [d for d in sorted(report["answers"].items(), key=lambda x: x[1], reverse=True) if d[1] >= 5]
    sec_str = "4. Evaluated Strengths" if is_en else "4. Pontos Fortes Avaliados"
    pdf.ensure_space(30)
    pdf.text(pdf.MARGIN, pdf.y, sec_str, size=12, bold=True, rgb=navy)
    pdf.y -= 16
    if strengths:
        for dim, score in strengths:
            dim_lbl = RIAT_DIMENSIONS[dim]["label"][lang_key]
            stmt = RIAT_DIMENSIONS[dim]["statement"][lang_key]
            pdf.ensure_space(26)
            pdf.text(pdf.MARGIN, pdf.y, f"{dim_lbl} ({score}/7)", size=9.5, bold=True, rgb=lvl_colors["high"])
            pdf.y -= 12
            pdf.wrapped_text(pdf.MARGIN + 10, stmt, width_chars=86, size=8.8, leading=11.5, rgb=muted)
            pdf.y -= 3
    else:
        none_msg = (
            "No evaluated dimensions reached >= 5/7 yet."
            if is_en
            else "Ainda sem dimensões avaliadas com pontuação >= 5/7."
        )
        pdf.wrapped_text(pdf.MARGIN, none_msg, width_chars=88, size=9.2, leading=12.5, rgb=muted)

    footer_lbl = "RIATOTAI - RIAT Optimization Through Artificial Intelligence"
    return pdf.build(footer_lbl)
