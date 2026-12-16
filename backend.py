"""Backend do RIATOTAI — Analisador IA de Candidaturas e Editais (Gemini API + SQLite + PDF)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import math
import os
import secrets
import smtplib
import sqlite3
import textwrap
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Iterator

import requests

BASE_DIR = Path(__file__).resolve().parent
_MODULE_MTIME = Path(__file__).resolve().stat().st_mtime
DB_PATH = BASE_DIR / "riatotai_analyzer.db"
ENV_PATH = BASE_DIR / ".env"
DEFAULT_GEMINI_MODEL = "gemini-3-flash-preview"
FALLBACK_GEMINI_MODELS = (
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-flash-lite-latest",
)
MAX_PDF_BYTES = 15 * 1024 * 1024
COMPANY_PHONE = "222 333 444"
COMPANY_EMAIL = "contacto@riatotai.com"
COMPANY_EMAIL_RECIPIENT = "rfmailbox@gmail.com"

# --- AS 16 DIMENSÕES DO REFERENCIAL RIAT (PT / EN) ---
RIAT_DIMENSIONS: dict[str, dict[str, Any]] = {
    "Anticipation": {"code": "D01", "label": {"PT": "Antecipação", "EN": "Anticipation"}},
    "Reflection": {"code": "D02", "label": {"PT": "Reflexão", "EN": "Reflection"}},
    "Inclusion": {"code": "D03", "label": {"PT": "Inclusão", "EN": "Inclusion"}},
    "Responsiveness": {"code": "D04", "label": {"PT": "Responsividade", "EN": "Responsiveness"}},
    "Transparency": {"code": "D05", "label": {"PT": "Transparência", "EN": "Transparency"}},
    "Governance": {"code": "D06", "label": {"PT": "Governança", "EN": "Governance"}},
    "Legal": {"code": "D07", "label": {"PT": "Conformidade Legal", "EN": "Legal"}},
    "Ethical": {"code": "D08", "label": {"PT": "Ética", "EN": "Ethical"}},
    "Environmental": {"code": "D09", "label": {"PT": "Ambiental", "EN": "Environmental"}},
    "Social": {"code": "D10", "label": {"PT": "Social", "EN": "Social"}},
    "Economic": {"code": "D11", "label": {"PT": "Económica", "EN": "Economic"}},
    "Technological": {"code": "D12", "label": {"PT": "Tecnológica", "EN": "Technological"}},
    "Organizational": {"code": "D13", "label": {"PT": "Organizacional", "EN": "Organizational"}},
    "Educational": {"code": "D14", "label": {"PT": "Educacional", "EN": "Educational"}},
    "Industrial": {"code": "D15", "label": {"PT": "Industrial", "EN": "Industrial"}},
    "Entrepreneurial": {"code": "D16", "label": {"PT": "Empreendedorismo", "EN": "Entrepreneurial"}},
}

FIRST_8_RIAT_KEYS: tuple[str, ...] = tuple(list(RIAT_DIMENSIONS.keys())[:8])
SECOND_8_RIAT_KEYS: tuple[str, ...] = tuple(list(RIAT_DIMENSIONS.keys())[8:])

# --- NÍVEIS TRL (TECHNOLOGY READINESS LEVEL 1-9) ---
TRL_LEVELS: list[dict[str, Any]] = [
    {"level": 1, "tier": "low", "PT": "TRL 1 - Princípios básicos observados", "EN": "TRL 1 - Basic principles observed"},
    {"level": 2, "tier": "low", "PT": "TRL 2 - Conceito tecnológico formulado", "EN": "TRL 2 - Technology concept formulated"},
    {"level": 3, "tier": "low", "PT": "TRL 3 - Prova de conceito experimental", "EN": "TRL 3 - Experimental proof of concept"},
    {"level": 4, "tier": "low", "PT": "TRL 4 - Tecnologia validada em laboratório", "EN": "TRL 4 - Technology validated in lab"},
    {"level": 5, "tier": "mid", "PT": "TRL 5 - Tecnologia validada em ambiente relevante", "EN": "TRL 5 - Technology validated in relevant environment"},
    {"level": 6, "tier": "mid", "PT": "TRL 6 - Tecnologia demonstrada em ambiente relevante", "EN": "TRL 6 - Technology demonstrated in relevant environment"},
    {"level": 7, "tier": "high", "PT": "TRL 7 - Demonstração de protótipo em ambiente operacional", "EN": "TRL 7 - System prototype demonstration in operational environment"},
    {"level": 8, "tier": "high", "PT": "TRL 8 - Sistema completo e qualificado", "EN": "TRL 8 - System complete and qualified"},
    {"level": 9, "tier": "high", "PT": "TRL 9 - Sistema comprovado em ambiente operacional real", "EN": "TRL 9 - Actual system proven in operational environment"},
]


def get_trl_options(lang: str = "PT") -> list[str]:
    k = "EN" if lang == "EN" else "PT"
    return [item[k] for item in TRL_LEVELS]


def get_trl_label(trl_level: int, lang: str = "PT") -> str:
    lvl = max(1, min(9, int(trl_level or 5)))
    k = "EN" if lang == "EN" else "PT"
    return TRL_LEVELS[lvl - 1][k]


def get_trl_weights(trl_level: int) -> tuple[float, float, str]:
    """Devolve (peso_D01_D08, peso_D09_D16, tier) conforme o TRL.

    Regra RIAT: TRL mais baixo (1-4) dá maior peso às 1ªs 8 dimensões (D01-D08: processo/ética/governação);
    TRL mais alto (7-9) dá maior peso às 2ªs 8 dimensões (D09-D16: impacto/mercado/industrialização).
    """
    lvl = max(1, min(9, int(trl_level or 5)))
    if lvl <= 4:
        return 0.65, 0.35, "low"
    if lvl <= 6:
        return 0.50, 0.50, "mid"
    return 0.35, 0.65, "high"


def compute_trl_weighted_riat(riat_dims: list[dict[str, Any]], trl_level: int) -> dict[str, Any]:
    """Calcula a média das 1ªs 8 (D01-D08), 2ªs 8 (D09-D16) e a média ponderada pelo TRL."""
    lvl = max(1, min(9, int(trl_level or 5)))
    w1, w2, tier = get_trl_weights(lvl)
    s1 = [float(d.get("score", 0.0)) for d in riat_dims if d.get("dimension") in FIRST_8_RIAT_KEYS]
    s2 = [float(d.get("score", 0.0)) for d in riat_dims if d.get("dimension") in SECOND_8_RIAT_KEYS]
    avg1 = round(sum(s1) / len(s1), 1) if s1 else 0.0
    avg2 = round(sum(s2) / len(s2), 1) if s2 else 0.0
    weighted = round(avg1 * w1 + avg2 * w2, 1)
    return {
        "trl_level": lvl,
        "trl_tier": tier,
        "w_first8": int(round(w1 * 100)),
        "w_second8": int(round(w2 * 100)),
        "first8_avg": avg1,
        "second8_avg": avg2,
        "weighted_score": weighted,
    }

# --- SETORES DE ATIVIDADE E CAE-REV.3 OFICIAIS DE PORTUGAL (INE) ---
PORTUGAL_SECTORS: list[tuple[str, str, str]] = [
    ("A", "A - Agricultura, produção animal, caça, floresta e pesca", "A - Agriculture, forestry and fishing"),
    ("B", "B - Indústrias extrativas", "B - Mining and quarrying"),
    ("C", "C - Indústrias transformadoras", "C - Manufacturing"),
    ("D", "D - Eletricidade, gás, vapor, água quente e fria e ar frio", "D - Electricity, gas, steam and air conditioning supply"),
    ("E", "E - Captação, tratamento e distribuição de água; saneamento e resíduos", "E - Water supply; sewerage, waste management and remediation"),
    ("F", "F - Construção", "F - Construction"),
    ("G", "G - Comércio por grosso e a retalho; reparação de veículos", "G - Wholesale and retail trade; repair of motor vehicles"),
    ("H", "H - Transportes e armazenagem", "H - Transportation and storage"),
    ("I", "I - Alojamento, restauração e similares", "I - Accommodation and food service activities"),
    ("J", "J - Atividades de informação e de comunicação", "J - Information and communication"),
    ("K", "K - Atividades financeiras e de seguros", "K - Financial and insurance activities"),
    ("L", "L - Atividades imobiliárias", "L - Real estate activities"),
    ("M", "M - Atividades de consultoria, científicas, técnicas e similares", "M - Professional, scientific and technical activities"),
    ("N", "N - Atividades administrativas e dos serviços de apoio", "N - Administrative and support service activities"),
    ("O", "O - Administração Pública e Defesa; Segurança Social Obrigatória", "O - Public administration and defence; compulsory social security"),
    ("P", "P - Educação", "P - Education"),
    ("Q", "Q - Atividades de saúde humana e apoio social", "Q - Human health and social work activities"),
    ("R", "R - Atividades artísticas, de espetáculos, desportivas e recreativas", "R - Arts, entertainment and recreation"),
    ("S", "S - Outras atividades de serviços", "S - Other service activities"),
    ("T", "T - Atividades das famílias empregadoras de pessoal doméstico", "T - Activities of households as employers"),
    ("U", "U - Atividades dos organismos internacionais e instituições extraterritoriais", "U - Activities of extraterritorial organisations and bodies"),
]

# Códigos CAE-Rev.3 (5 dígitos) mais representativos em Portugal agrupados por Secção
PORTUGAL_CAE_CODES: list[tuple[str, str, str]] = [
    # Secção A - Agricultura, floresta e pesca
    ("01111", "A", "Cerealicultura (exceto arroz)"),
    ("01130", "A", "Cultura de produtos hortícolas, raízes e tubérculos"),
    ("01210", "A", "Viticultura"),
    ("01261", "A", "Olivicultura"),
    ("01410", "A", "Criação de bovinos para produção de leite"),
    ("01500", "A", "Agricultura e produção animal combinadas"),
    ("02100", "A", "Silvicultura e outras atividades florestais"),
    ("03111", "A", "Pesca marítima"),
    ("03210", "A", "Aquicultura em águas salgadas e salobras"),
    # Secção B - Indústrias extrativas
    ("08111", "B", "Extração de mármore e outras rochas carbonatadas"),
    ("08121", "B", "Extração de saibro, areia e pedra britada"),
    ("08992", "B", "Extração de outros minerais não metálicos, n.e."),
    # Secção C - Indústrias transformadoras
    ("10110", "C", "Abate de gado (produção de carne)"),
    ("10395", "C", "Preparação e conservação de frutos e produtos hortícolas"),
    ("10412", "C", "Produção de azeite"),
    ("10510", "C", "Indústrias do leite e derivados"),
    ("10711", "C", "Panificação"),
    ("11021", "C", "Produção de vinhos comuns e licorosos"),
    ("13201", "C", "Tecelagem de fio do tipo algodão"),
    ("14131", "C", "Confeção de outro vestuário exterior em série"),
    ("15201", "C", "Fabricação de calçado"),
    ("16101", "C", "Serração de madeira"),
    ("16293", "C", "Indústria de preparação da cortiça"),
    ("17120", "C", "Fabricação de papel e de cartão"),
    ("17211", "C", "Fabricação de papel e cartão canelado e embalagens"),
    ("18120", "C", "Outra impressão"),
    ("20110", "C", "Fabricação de gases industriais"),
    ("20420", "C", "Fabricação de perfumes, cosméticos e produtos de higiene"),
    ("20594", "C", "Fabricação de outros produtos químicos diversos, n.e."),
    ("21100", "C", "Fabricação de produtos farmacêuticos de base"),
    ("21201", "C", "Fabricação de medicamentos"),
    ("22210", "C", "Fabricação de chapas, folhas, tubos e perfis de plástico"),
    ("22220", "C", "Fabricação de embalagens de plástico"),
    ("22292", "C", "Fabricação de outros artigos de plástico, n.e."),
    ("23110", "C", "Fabricação de vidro plano"),
    ("23312", "C", "Fabricação de azulejos, ladrilhos, mosaicos e placas de cerâmica"),
    ("23510", "C", "Fabricação de cimento"),
    ("24100", "C", "Siderurgia e fabricação de ferro-ligas"),
    ("25110", "C", "Fabricação de estruturas de construções metálicas"),
    ("25620", "C", "Atividades de mecânica geral"),
    ("25734", "C", "Fabricação de moldes metálicos"),
    ("26110", "C", "Fabricação de componentes eletrónicos"),
    ("26200", "C", "Fabricação de computadores e equipamento periférico"),
    ("26512", "C", "Fabricação de instrumentos e aparelhos de medida e controlo"),
    ("27110", "C", "Fabricação de motores, geradores e transformadores elétricos"),
    ("27900", "C", "Fabricação de outro equipamento elétrico"),
    ("28293", "C", "Fabricação de outras máquinas diversas de uso geral, n.e."),
    ("28992", "C", "Fabricação de outras máquinas diversas para uso específico"),
    ("29100", "C", "Fabricação de veículos automóveis"),
    ("29320", "C", "Fabricação de outros componentes e acessórios para veículos"),
    ("30111", "C", "Construção de embarcações metálicas e estruturas flutuantes"),
    ("30300", "C", "Fabricação de aeronaves, veículos espaciais e equipamento"),
    ("31010", "C", "Fabricação de mobiliário para escritório e comércio"),
    ("31091", "C", "Fabricação de mobiliário de madeira para outros fins"),
    ("32502", "C", "Fabricação de material ortopédico, próteses e dispositivos médicos"),
    ("33120", "C", "Reparação e manutenção de máquinas e equipamentos"),
    ("33200", "C", "Instalação de máquinas e equipamentos industriais"),
    # Secção D - Energia
    ("35111", "D", "Produção de eletricidade de origem hidroelétrica"),
    ("35113", "D", "Produção de eletricidade de origem eólica, solar e geotérmica"),
    ("35130", "D", "Distribuição de eletricidade"),
    ("35140", "D", "Comércio de eletricidade"),
    ("35210", "D", "Produção de gás"),
    # Secção E - Água, saneamento e resíduos
    ("36001", "E", "Captação e tratamento de água"),
    ("37001", "E", "Recolha e drenagem de águas residuais"),
    ("38112", "E", "Recolha de outros resíduos não perigosos"),
    ("38212", "E", "Tratamento e eliminação de outros resíduos não perigosos"),
    ("38322", "E", "Valorização de resíduos não metálicos (reciclagem)"),
    ("39000", "E", "Descontaminação e atividades similares"),
    # Secção F - Construção
    ("41100", "F", "Promoção imobiliária (desenvolvimento de projetos de edifícios)"),
    ("41200", "F", "Construção de edifícios (residenciais e não residenciais)"),
    ("42110", "F", "Construção de estradas e pistas de aeroportos"),
    ("42220", "F", "Construção de redes de transporte e distribuição de eletricidade e telecomunicações"),
    ("43210", "F", "Instalação elétrica"),
    ("43222", "F", "Instalação de climatização"),
    ("43992", "F", "Outras atividades especializadas de construção diversas, n.e."),
    # Secção G - Comércio
    ("45110", "G", "Comércio de veículos automóveis ligeiros"),
    ("45200", "G", "Manutenção e reparação de veículos automóveis"),
    ("46190", "G", "Agentes do comércio por grosso misto sem predominância"),
    ("46390", "G", "Comércio por grosso não especializado de produtos alimentares"),
    ("46510", "G", "Comércio por grosso de computadores, periféricos e software"),
    ("46690", "G", "Comércio por grosso de outras máquinas e equipamentos"),
    ("46900", "G", "Comércio por grosso não especializado"),
    ("47111", "G", "Comércio a retalho em supermercados e hipermercados"),
    ("47410", "G", "Comércio a retalho de computadores, periféricos e software"),
    ("47730", "G", "Comércio a retalho de produtos farmacêuticos"),
    ("47910", "G", "Comércio a retalho por correspondência ou via Internet"),
    # Secção H - Transportes e armazenagem
    ("49392", "H", "Outros transportes terrestres de passageiros diversos, n.e."),
    ("49410", "H", "Transportes rodoviários de mercadorias"),
    ("50200", "H", "Transportes marítimos de mercadorias"),
    ("51100", "H", "Transportes aéreos de passageiros"),
    ("52102", "H", "Armazenagem não frigorífica"),
    ("52291", "H", "Organização do transporte (transitários e logística)"),
    ("53200", "H", "Outras atividades postais e de courier"),
    # Secção I - Alojamento e restauração
    ("55111", "I", "Hotéis com restaurante"),
    ("55201", "I", "Alojamento mobilado para turistas"),
    ("56101", "I", "Restaurantes tipo tradicional"),
    ("56210", "I", "Fornecimento de refeições para eventos (catering)"),
    # Secção J - Informação e comunicação
    ("58290", "J", "Edição de outros programas informáticos"),
    ("61100", "J", "Atividades de telecomunicações por fio"),
    ("61200", "J", "Atividades de telecomunicações sem fio"),
    ("62010", "J", "Atividades de programação informática"),
    ("62020", "J", "Atividades de consultoria em informática"),
    ("62030", "J", "Gestão e exploração de equipamento informático"),
    ("62090", "J", "Outras atividades relacionadas com tecnologias da informação"),
    ("63110", "J", "Atividades de processamento de dados, domiciliação e cloud"),
    ("63120", "J", "Portais web"),
    # Secção K - Finanças e seguros
    ("64190", "K", "Outra intermediação monetária (banca)"),
    ("64202", "K", "Atividades das sociedades gestoras de participações sociais (SGPS)"),
    ("64992", "K", "Outras atividades de serviços financeiros, n.e. (Fintech)"),
    ("65120", "K", "Seguros não vida"),
    ("66190", "K", "Outras atividades auxiliares de serviços financeiros"),
    # Secção L - Imobiliário
    ("68100", "L", "Compra e venda de bens imobiliários"),
    ("68200", "L", "Arrendamento de bens imobiliários"),
    ("68311", "L", "Mediação imobiliária"),
    # Secção M - Consultoria, científicas e técnicas
    ("69101", "M", "Atividades jurídicas"),
    ("69200", "M", "Atividades de contabilidade, auditoria e consultoria fiscal"),
    ("70220", "M", "Outras atividades de consultoria para os negócios e a gestão"),
    ("71110", "M", "Atividades de arquitetura"),
    ("71120", "M", "Atividades de engenharia e técnicas afins"),
    ("71200", "M", "Atividades de ensaios e análises técnicas"),
    ("72110", "M", "Investigação e desenvolvimento em biotecnologia"),
    ("72190", "M", "Outra investigação e desenvolvimento das ciências físicas e naturais"),
    ("72200", "M", "Investigação e desenvolvimento das ciências sociais e humanas"),
    ("73110", "M", "Agências de publicidade e marketing"),
    ("73200", "M", "Estudos de mercado e sondagens de opinião"),
    ("74100", "M", "Atividades de design"),
    ("74900", "M", "Outras atividades de consultoria, científicas e técnicas, n.e."),
    # Secção N - Serviços administrativos e de apoio
    ("77110", "N", "Aluguer de veículos automóveis ligeiros"),
    ("78100", "N", "Atividades das empresas de seleção e colocação de pessoal"),
    ("79110", "N", "Atividades das agências de viagem"),
    ("80100", "N", "Atividades de segurança privada"),
    ("81210", "N", "Atividades de limpeza geral em edifícios"),
    ("82300", "N", "Organização de feiras, congressos e outros eventos similares"),
    ("82990", "N", "Outras atividades de serviços de apoio prestados às empresas, n.e."),
    # Secção O - Administração Pública
    ("84113", "O", "Administração local (municípios e freguesias)"),
    ("84121", "O", "Regulação das atividades de saúde, educação e serviços sociais"),
    ("84130", "O", "Regulação e apoio às atividades económicas"),
    # Secção P - Educação
    ("85320", "P", "Ensino secundário tecnológico, artístico e profissional"),
    ("85420", "P", "Ensino superior (universidades e politécnicos)"),
    ("85591", "P", "Formação profissional"),
    ("85600", "P", "Atividades de serviços de apoio à educação"),
    # Secção Q - Saúde humana e apoio social
    ("86100", "Q", "Atividades dos estabelecimentos de saúde com internamento"),
    ("86210", "Q", "Atividades de prática médica de clínica geral em ambulatório"),
    ("86220", "Q", "Atividades de prática médica de clínica especializada"),
    ("86906", "Q", "Outras atividades de saúde humana, n.e."),
    ("87301", "Q", "Atividades de apoio social para pessoas idosas com alojamento"),
    ("88990", "Q", "Outras atividades de apoio social sem alojamento (IPSS / ONG)"),
    # Secção R - Cultura, desporto e lazer
    ("90010", "R", "Atividades das artes do espetáculo"),
    ("91020", "R", "Atividades dos museus"),
    ("93110", "R", "Gestão de instalações desportivas"),
    ("93293", "R", "Organização de atividades de animação turística"),
    # Secção S - Outras atividades de serviços
    ("94110", "S", "Atividades de organizações económicas e patronais"),
    ("94120", "S", "Atividades de organizações profissionais"),
    ("94995", "S", "Outras atividades associativas, n.e. (associações sem fins lucrativos)"),
    ("95110", "S", "Reparação de computadores e de equipamento periférico"),
    ("96093", "S", "Outras atividades de serviços pessoais diversas, n.e."),
    # Secção T e U
    ("97000", "T", "Atividades das famílias empregadoras de pessoal doméstico"),
    ("99000", "U", "Atividades dos organismos internacionais e instituições extraterritoriais"),
]


def get_sector_options(lang: str = "PT") -> list[str]:
    """Devolve a lista oficial das 21 secções CAE-Rev.3 de Portugal (com opção vazia inicial)."""
    idx = 2 if lang == "EN" else 1
    empty_lbl = "Select activity sector..." if lang == "EN" else "Selecionar setor de atividade..."
    return [empty_lbl] + [row[idx] for row in PORTUGAL_SECTORS]


def get_cae_options(lang: str = "PT") -> list[str]:
    """Devolve a lista de códigos CAE-Rev.3 (5 dígitos) formatados como 'CODIGO - Designação'."""
    empty_lbl = "Select primary CAE code..." if lang == "EN" else "Selecionar CAE principal..."
    return [empty_lbl] + [f"{code} - {desc}" for code, _sec, desc in PORTUGAL_CAE_CODES]


def extract_cae_code(selection: str) -> str:
    """Extrai o código numérico de 5 dígitos de uma opção CAE selecionada."""
    txt = str(selection or "").strip()
    if not txt or txt.startswith("Selecionar ") or txt.startswith("Select "):
        return ""
    head = txt.split(" - ", 1)[0].strip()
    return head[:5]


def normalize_sector_selection(selection: str) -> str:
    """Normaliza a seleção do setor (devolve '' para a opção placeholder)."""
    txt = str(selection or "").strip()
    if not txt or txt.startswith("Selecionar ") or txt.startswith("Select "):
        return ""
    return txt


def find_cae_option_index(options: list[str], current_cae: str) -> int:
    """Devolve o índice na lista de opções CAE correspondente ao código gravado."""
    cleaned = str(current_cae or "").strip()
    if not cleaned:
        return 0
    for i, opt in enumerate(options):
        if opt.startswith(f"{cleaned} - ") or opt == cleaned:
            return i
    return 0


def find_sector_option_index(options: list[str], current_sector: str) -> int:
    """Devolve o índice na lista de setores correspondente ao valor gravado."""
    cleaned = str(current_sector or "").strip()
    if not cleaned:
        return 0
    low = cleaned.lower()
    for i, opt in enumerate(options):
        if opt.lower() == low or (len(cleaned) >= 2 and opt.lower().startswith(low[:2]) and cleaned[1:2] == " "):
            return i
    return 0


# --- CONFIGURAÇÃO GEMINI (.env) ---
def _read_env_file(env_path: Path = ENV_PATH) -> dict[str, str]:
    """Lê pares CHAVE=VALOR do ficheiro .env local sem dependências externas."""
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def _read_streamlit_secret(key: str) -> str:
    """Lê um segredo do Streamlit Community Cloud (st.secrets), se disponível."""
    try:
        import streamlit as st  # noqa: PLC0415

        val = st.secrets.get(key, "")
        return str(val).strip() if val is not None else ""
    except Exception:
        return ""


def get_gemini_config() -> tuple[str, str]:
    """Devolve (api_key, model) a partir do ambiente, .env ou st.secrets (Streamlit Cloud)."""
    env_vals = _read_env_file()
    api_key = (
        os.environ.get("GEMINI_API_KEY", "").strip()
        or env_vals.get("GEMINI_API_KEY", "").strip()
        or _read_streamlit_secret("GEMINI_API_KEY")
    )
    model = (
        os.environ.get("GEMINI_MODEL", "").strip()
        or env_vals.get("GEMINI_MODEL", "").strip()
        or _read_streamlit_secret("GEMINI_MODEL")
        or DEFAULT_GEMINI_MODEL
    )
    return api_key, model


def get_admin_password() -> str:
    """Lê ADMIN_PASSWORD do ambiente, .env ou st.secrets (predefinição académica: riatotai-admin)."""
    env_file = _read_env_file()
    return (
        os.environ.get("ADMIN_PASSWORD", "").strip()
        or env_file.get("ADMIN_PASSWORD", "").strip()
        or _read_streamlit_secret("ADMIN_PASSWORD")
        or "riatotai-admin"
    )


def get_smtp_config() -> dict[str, Any]:
    """Lê configuração SMTP (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD) para envio automático de emails."""
    env_file = _read_env_file()

    def _pick(key: str, default: str = "") -> str:
        return (
            os.environ.get(key, "").strip()
            or env_file.get(key, "").strip()
            or _read_streamlit_secret(key)
            or default
        )

    port_raw = _pick("SMTP_PORT", "465")
    try:
        port = int(port_raw)
    except ValueError:
        port = 465
    return {
        "host": _pick("SMTP_HOST", "smtp.gmail.com"),
        "port": port,
        "user": _pick("SMTP_USER", ""),
        "password": _pick("SMTP_PASSWORD", ""),
        "recipient": _pick("CONSULTING_NOTIFY_EMAIL", COMPANY_EMAIL_RECIPIENT),
    }


_LAST_GEMINI_MODEL: str = DEFAULT_GEMINI_MODEL


def is_gemini_configured() -> bool:
    """Indica se existe uma chave GEMINI_API_KEY configurada."""
    api_key, _ = get_gemini_config()
    return bool(api_key)


# --- PERSISTÊNCIA SQL (SQLITE) ---
_ANALYSIS_SELECT_SQL = """
    SELECT a.*, c.nif AS company_nif, c.name AS company_name,
           c.sector AS company_sector, c.cae AS company_cae,
           c.contact_name AS company_contact_name, c.contact_email AS company_contact_email
    FROM analyses a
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


def hash_password(password: str) -> str:
    """Gera hash PBKDF2-SHA256 com salt aleatório para armazenamento seguro de palavras-passe."""
    pwd = password.strip()
    if len(pwd) < 6:
        raise ValueError("A palavra-passe deve ter pelo menos 6 caracteres.")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pwd.encode("utf-8"), bytes.fromhex(salt), 120_000).hex()
    return f"pbkdf2_sha256${salt}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica uma palavra-passe em tempo constante contra o hash guardado."""
    if not stored_hash or not password:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt_hex, expected_hex = parts
    try:
        dk = hashlib.pbkdf2_hmac("sha256", password.strip().encode("utf-8"), bytes.fromhex(salt_hex), 120_000).hex()
    except ValueError:
        return False
    return hmac.compare_digest(dk, expected_hex)


def _sanitize_company(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    d.pop("password_hash", None)
    return d


def init_db(db_path: Path | None = None) -> None:
    """Cria as tabelas SQL necessárias se ainda não existirem."""
    with _get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nif TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                sector TEXT NOT NULL DEFAULT '',
                cae TEXT NOT NULL DEFAULT '',
                contact_name TEXT NOT NULL DEFAULT '',
                contact_email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        # Migração segura para bases de dados anteriores sem coluna password_hash
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(companies)").fetchall()}
        if "password_hash" not in cols:
            conn.execute("ALTER TABLE companies ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")
        # Remove conta de exemplo legada BioPlast caso exista sem palavra-passe
        conn.execute("DELETE FROM companies WHERE nif = '509123456' AND password_hash = ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                company_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                call_filename TEXT NOT NULL DEFAULT '',
                proposal_filename TEXT NOT NULL DEFAULT '',
                riat_filename TEXT NOT NULL DEFAULT '',
                jury_filename TEXT NOT NULL DEFAULT '',
                submission_phase TEXT NOT NULL DEFAULT 'pre',
                trl_level INTEGER NOT NULL DEFAULT 5,
                overall_score REAL NOT NULL,
                level_key TEXT NOT NULL,
                ai_mode TEXT NOT NULL DEFAULT 'gemini',
                result_json TEXT NOT NULL,
                premium_report_json TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
            )
            """
        )
        # Migração segura para bases de dados anteriores
        a_cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(analyses)").fetchall()}
        if "jury_filename" not in a_cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN jury_filename TEXT NOT NULL DEFAULT ''")
        if "submission_phase" not in a_cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN submission_phase TEXT NOT NULL DEFAULT 'pre'")
        if "trl_level" not in a_cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN trl_level INTEGER NOT NULL DEFAULT 5")
        if "premium_report_json" not in a_cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN premium_report_json TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS consulting_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_code TEXT NOT NULL,
                company_id INTEGER NOT NULL,
                company_name TEXT NOT NULL DEFAULT '',
                company_nif TEXT NOT NULL DEFAULT '',
                contact_name TEXT NOT NULL DEFAULT '',
                contact_email TEXT NOT NULL DEFAULT '',
                analysis_title TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                email_sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


def send_consulting_notification_email(req: dict[str, Any], analysis: dict[str, Any]) -> tuple[bool, str | None]:
    """Envia notificação automática por email (SMTP) para o destinatário RIATOTAI."""
    cfg = get_smtp_config()
    if not cfg["user"] or not cfg["password"]:
        return False, "SMTP_USER / SMTP_PASSWORD nao configurados."

    phase_lbl = "Pos-Candidatura" if analysis.get("submission_phase") == "post" else "Pre-Candidatura"
    trl_lvl = int(analysis.get("trl_level") or 5)
    msg = EmailMessage()
    msg["Subject"] = f"[RIATOTAI Consultoria] Novo pedido - {req['company_name']} ({req['analysis_code']})"
    msg["From"] = cfg["user"]
    msg["To"] = cfg["recipient"]
    if req.get("contact_email"):
        msg["Reply-To"] = req["contact_email"]
    body = (
        "Foi recebido um novo pedido de Consultoria RIATOTAI na plataforma.\n\n"
        f"Codigo do Relatorio: {req['analysis_code']}\n"
        f"Projeto / Titulo: {req['analysis_title']}\n"
        f"Fase / TRL: {phase_lbl} | TRL {trl_lvl}\n"
        f"Pontuacao Atual: {float(analysis.get('overall_score', 0.0)):.1f}%\n\n"
        f"Empresa: {req['company_name']} (NIF {req['company_nif']})\n"
        f"Responsavel: {req['contact_name'] or 'N/D'}\n"
        f"Email do Cliente: {req['contact_email'] or 'N/D'}\n\n"
        f"Notas / Prazo indicado pelo cliente:\n{req['notes'] or '(Sem notas adicionais)'}\n\n"
        "Aceda ao Painel de Administracao do RIATOTAI para gerar e exportar o Dossier Premium deste cliente.\n"
    )
    msg.set_content(body)
    try:
        if cfg["port"] == 465:
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=15) as server:
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as server:
                server.starttls()
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, str(exc)


def create_consulting_request(
    analysis: dict[str, Any],
    notes: str = "",
    db_path: Path | None = None,
) -> tuple[dict[str, Any], bool, str | None]:
    """Grava o pedido de consultoria na BD SQL e tenta enviar notificação por email."""
    now = _now_iso()
    req_data = {
        "analysis_code": str(analysis["code"]),
        "company_id": int(analysis["company_id"]),
        "company_name": str(analysis.get("company_name") or ""),
        "company_nif": str(analysis.get("company_nif") or ""),
        "contact_name": str(analysis.get("company_contact_name") or ""),
        "contact_email": str(analysis.get("company_contact_email") or ""),
        "analysis_title": str(analysis.get("title") or ""),
        "notes": notes.strip(),
        "status": "pending",
        "created_at": now,
    }
    sent, err_msg = send_consulting_notification_email(req_data, analysis)
    with _get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO consulting_requests
                (analysis_code, company_id, company_name, company_nif, contact_name, contact_email,
                 analysis_title, notes, status, email_sent, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req_data["analysis_code"],
                req_data["company_id"],
                req_data["company_name"],
                req_data["company_nif"],
                req_data["contact_name"],
                req_data["contact_email"],
                req_data["analysis_title"],
                req_data["notes"],
                "pending",
                1 if sent else 0,
                now,
            ),
        )
        req_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM consulting_requests WHERE id = ?", (req_id,)).fetchone()
    return dict(row), sent, err_msg


def list_consulting_requests(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Lista todos os pedidos de consultoria registados (mais recentes primeiro)."""
    with _get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM consulting_requests ORDER BY created_at DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def update_consulting_request_status(req_id: int, status: str, db_path: Path | None = None) -> None:
    """Atualiza o estado de um pedido de consultoria ('pending' ou 'completed')."""
    st_val = "completed" if status == "completed" else "pending"
    with _get_conn(db_path) as conn:
        conn.execute("UPDATE consulting_requests SET status = ? WHERE id = ?", (st_val, int(req_id)))


def delete_consulting_request(req_id: int, db_path: Path | None = None) -> None:
    """Elimina um pedido de consultoria da base de dados SQL."""
    with _get_conn(db_path) as conn:
        conn.execute("DELETE FROM consulting_requests WHERE id = ?", (int(req_id),))


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _gen_unique_code(conn: sqlite3.Connection) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(25):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        code = f"{raw[:4]}-{raw[4:]}"
        if not conn.execute("SELECT 1 FROM analyses WHERE code = ?", (code,)).fetchone():
            return code
    raise RuntimeError("Nao foi possivel gerar codigo unico para a analise.")


def upsert_company(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Cria ou atualiza o perfil da empresa cliente pelo NIF."""
    nif = str(data.get("nif", "")).strip()
    name = str(data.get("name", "")).strip()
    if not nif or not name:
        raise ValueError("NIF e Nome da empresa sao obrigatorios.")

    now = _now_iso()
    payload = {
        "nif": nif,
        "name": name,
        "sector": str(data.get("sector", "")).strip(),
        "cae": str(data.get("cae", "")).strip(),
        "contact_name": str(data.get("contact_name", "")).strip(),
        "contact_email": str(data.get("contact_email", "")).strip(),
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

    comp = get_company_by_id(company_id, db_path)
    if comp is None:
        raise RuntimeError("Erro ao recuperar empresa gravada.")
    return comp


def register_company(data: dict[str, Any], password: str, db_path: Path | None = None) -> dict[str, Any]:
    """Regista uma nova empresa cliente com palavra-passe encriptada (PBKDF2-SHA256)."""
    nif = str(data.get("nif", "")).strip()
    name = str(data.get("name", "")).strip()
    if not nif or not name:
        raise ValueError("NIF e Nome da empresa sao obrigatorios.")
    pwd_hash = hash_password(password)
    now = _now_iso()
    payload = {
        "nif": nif,
        "name": name,
        "sector": str(data.get("sector", "")).strip(),
        "cae": str(data.get("cae", "")).strip(),
        "contact_name": str(data.get("contact_name", "")).strip(),
        "contact_email": str(data.get("contact_email", "")).strip(),
        "password_hash": pwd_hash,
        "created_at": now,
        "updated_at": now,
    }
    with _get_conn(db_path) as conn:
        if conn.execute("SELECT 1 FROM companies WHERE nif = ?", (nif,)).fetchone():
            raise ValueError("Ja existe uma conta registada com esse NIF.")
        if payload["contact_email"] and conn.execute(
            "SELECT 1 FROM companies WHERE lower(contact_email) = lower(?)", (payload["contact_email"],)
        ).fetchone():
            raise ValueError("Ja existe uma conta registada com esse email.")
        cols = ", ".join(payload.keys())
        placeholders = ", ".join(f":{k}" for k in payload.keys())
        cur = conn.execute(f"INSERT INTO companies ({cols}) VALUES ({placeholders})", payload)
        company_id = int(cur.lastrowid)
        conn.commit()
    comp = get_company_by_id(company_id, db_path)
    if comp is None:
        raise RuntimeError("Erro ao recuperar empresa registada.")
    return comp


def authenticate_company(identifier: str, password: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Autentica uma empresa cliente por NIF ou Email de contacto + palavra-passe."""
    ident = identifier.strip()
    if not ident or not password:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM companies WHERE nif = ? OR (contact_email != '' AND lower(contact_email) = lower(?))",
            (ident, ident),
        ).fetchone()
    if row is None:
        return None
    if not verify_password(password, str(row["password_hash"] or "")):
        return None
    return _sanitize_company(row)


def update_company_password(company_id: int, new_password: str, db_path: Path | None = None) -> None:
    """Atualiza a palavra-passe de uma empresa existente."""
    pwd_hash = hash_password(new_password)
    with _get_conn(db_path) as conn:
        conn.execute(
            "UPDATE companies SET password_hash = ?, updated_at = ? WHERE id = ?",
            (pwd_hash, _now_iso(), int(company_id)),
        )
        conn.commit()


def get_company_by_id(company_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return _sanitize_company(row)


def get_company_by_nif(nif: str, db_path: Path | None = None) -> dict[str, Any] | None:
    cleaned = nif.strip()
    if not cleaned:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE nif = ?", (cleaned,)).fetchone()
        return _sanitize_company(row)


def list_companies(db_path: Path | None = None) -> list[dict[str, Any]]:
    with _get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM companies ORDER BY updated_at DESC, id DESC").fetchall()
        return [_sanitize_company(r) for r in rows if r is not None]


def update_company_by_id(
    company_id: int,
    data: dict[str, Any],
    new_password: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Atualiza uma empresa existente pelo ID (usado no CRUD do Modo Administrador)."""
    nif = str(data.get("nif", "")).strip()
    name = str(data.get("name", "")).strip()
    if not nif or not name:
        raise ValueError("NIF e Nome da empresa sao obrigatorios.")
    now = _now_iso()
    payload: dict[str, Any] = {
        "id": int(company_id),
        "nif": nif,
        "name": name,
        "sector": str(data.get("sector", "")).strip(),
        "cae": str(data.get("cae", "")).strip(),
        "contact_name": str(data.get("contact_name", "")).strip(),
        "contact_email": str(data.get("contact_email", "")).strip(),
        "updated_at": now,
    }
    set_pwd_sql = ""
    if new_password.strip():
        payload["password_hash"] = hash_password(new_password)
        set_pwd_sql = ", password_hash = :password_hash"
    with _get_conn(db_path) as conn:
        conflict = conn.execute(
            "SELECT id FROM companies WHERE nif = ? AND id != ?", (nif, int(company_id))
        ).fetchone()
        if conflict:
            raise ValueError("Ja existe outra empresa registada com esse NIF.")
        conn.execute(
            f"""
            UPDATE companies
            SET nif = :nif, name = :name, sector = :sector, cae = :cae,
                contact_name = :contact_name, contact_email = :contact_email, updated_at = :updated_at{set_pwd_sql}
            WHERE id = :id
            """,
            payload,
        )
        conn.commit()
    updated = get_company_by_id(company_id, db_path)
    if updated is None:
        raise RuntimeError("Empresa nao encontrada.")
    return updated


def delete_company(company_id: int, db_path: Path | None = None) -> bool:
    """Elimina uma empresa e todas as suas simulações/análises associadas."""
    with _get_conn(db_path) as conn:
        conn.execute("DELETE FROM analyses WHERE company_id = ?", (int(company_id),))
        cur = conn.execute("DELETE FROM companies WHERE id = ?", (int(company_id),))
        conn.commit()
        return cur.rowcount > 0


def _score_to_level(score: float) -> str:
    if score >= 75.0:
        return "high"
    if score >= 50.0:
        return "mid"
    return "low"


def save_analysis(
    company_id: int,
    title: str,
    call_filename: str,
    proposal_filename: str,
    riat_filename: str,
    result: dict[str, Any],
    ai_mode: str = "gemini",
    submission_phase: str = "pre",
    trl_level: int = 5,
    jury_filename: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grava uma análise completa (Pré ou Pós-Candidatura + TRL) na base de dados SQL."""
    overall = float(result.get("overall_score", 0.0))
    overall = max(0.0, min(100.0, overall))
    level_key = _score_to_level(overall)
    phase_clean = "post" if str(submission_phase).lower() == "post" else "pre"
    trl_clean = max(1, min(9, int(trl_level or 5)))
    now = _now_iso()

    with _get_conn(db_path) as conn:
        code = _gen_unique_code(conn)
        conn.execute(
            """
            INSERT INTO analyses (
                code, company_id, title, call_filename, proposal_filename, riat_filename,
                jury_filename, submission_phase, trl_level,
                overall_score, level_key, ai_mode, result_json, premium_report_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                int(company_id),
                title.strip() or "Analise de Candidatura",
                call_filename.strip(),
                proposal_filename.strip(),
                riat_filename.strip(),
                jury_filename.strip(),
                phase_clean,
                trl_clean,
                overall,
                level_key,
                str(ai_mode or "gemini"),
                json.dumps(result),
                "",
                now,
            ),
        )
        conn.commit()
    saved = get_analysis_by_code(code, db_path)
    if saved is None:
        raise RuntimeError("Erro ao recuperar analise gravada.")
    return saved


def save_premium_report(code: str, premium_report: dict[str, Any], db_path: Path | None = None) -> None:
    """Guarda o Dossier Premium de Consultoria gerado pelo Modo Administrador."""
    with _get_conn(db_path) as conn:
        conn.execute(
            "UPDATE analyses SET premium_report_json = ? WHERE code = ?",
            (json.dumps(premium_report), code.strip().upper()),
        )
        conn.commit()


def _hydrate_analysis(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["result"] = json.loads(d.pop("result_json"))
    raw_prem = str(d.pop("premium_report_json", "") or "").strip()
    d["premium_report"] = json.loads(raw_prem) if raw_prem else None
    d.setdefault("submission_phase", "pre")
    d.setdefault("trl_level", 5)
    d.setdefault("jury_filename", "")
    return d


def get_analysis_by_code(code: str, db_path: Path | None = None) -> dict[str, Any] | None:
    cleaned = code.strip().upper()
    if not cleaned:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute(_ANALYSIS_SELECT_SQL + " WHERE a.code = ?", (cleaned,)).fetchone()
        return _hydrate_analysis(row) if row else None


def list_analyses(company_id: int | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    with _get_conn(db_path) as conn:
        if company_id is not None:
            rows = conn.execute(
                _ANALYSIS_SELECT_SQL + " WHERE a.company_id = ? ORDER BY a.created_at DESC, a.id DESC",
                (int(company_id),),
            ).fetchall()
        else:
            rows = conn.execute(_ANALYSIS_SELECT_SQL + " ORDER BY a.created_at DESC, a.id DESC").fetchall()
        return [_hydrate_analysis(r) for r in rows]


def delete_analysis(code: str, db_path: Path | None = None) -> bool:
    with _get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM analyses WHERE code = ?", (code.strip().upper(),))
        conn.commit()
        return cur.rowcount > 0


def seed_demo_company_if_empty(db_path: Path | None = None) -> None:
    """Cria uma empresa de demonstração se a base de dados estiver vazia."""
    if list_companies(db_path):
        return
    upsert_company(
        {
            "nif": "509123456",
            "name": "BioPlast Innovation, Lda.",
            "sector": "Indústria transformadora / Economia Circular",
            "cae": "22292",
            "contact_name": "Ana Silva",
            "contact_email": "ana.silva@bioplast.example.pt",
        },
        db_path=db_path,
    )


# --- EXTRAÇÃO DE DOCUMENTOS (PDF NATIVO, DOCX, TXT) ---
def _extract_docx_text(raw_bytes: bytes) -> str:
    """Extrai texto de parágrafos e tabelas de um ficheiro .docx usando apenas stdlib."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: list[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        if texts:
            paragraphs.append("".join(texts))
    return "\n".join(paragraphs)


def prepare_document_part(
    label: str,
    file_name: str | None = None,
    file_bytes: bytes | None = None,
    raw_text: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """Converte um documento submetido (PDF, DOCX, TXT ou texto colado) num part para o Gemini.

    Devolve (gemini_part, plain_text_preview). Para PDFs usa inline_data nativo (application/pdf).
    """
    if file_bytes and file_name:
        ext = Path(file_name).suffix.lower()
        if ext == ".pdf":
            if len(file_bytes) > MAX_PDF_BYTES:
                raise ValueError(f"{file_name}: ficheiro PDF excede o limite de 15 MB.")
            b64 = base64.b64encode(file_bytes).decode("ascii")
            return {"inline_data": {"mime_type": "application/pdf", "data": b64}}, f"[PDF: {file_name}]"
        if ext == ".docx":
            extracted = _extract_docx_text(file_bytes).strip()
            if not extracted:
                raise ValueError(f"{file_name}: nao foi possivel extrair texto do DOCX.")
            return {"text": f"=== {label} ({file_name}) ===\n{extracted[:45000]}"}, extracted
        # TXT / MD / CSV / outros ficheiros de texto
        try:
            decoded = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            decoded = file_bytes.decode("latin-1", errors="replace")
        decoded = decoded.strip()
        if decoded:
            return {"text": f"=== {label} ({file_name}) ===\n{decoded[:45000]}"}, decoded

    cleaned = raw_text.strip()
    if cleaned:
        return {"text": f"=== {label} ===\n{cleaned[:45000]}"}, cleaned
    return None, ""


# --- MOTOR DE ANÁLISE IA (GEMINI MULTIMODAL + FALLBACK LOCAL) ---
def _call_gemini_multimodal_json(parts: list[dict[str, Any]], timeout: int = 60) -> dict[str, Any]:
    """Envia múltiplos parts (texto + PDFs inline_data) à Gemini API e devolve JSON validado."""
    api_key, model = get_gemini_config()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY nao configurada.")

    candidate_models = list(dict.fromkeys([model, *FALLBACK_GEMINI_MODELS]))
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.25,
        },
    }
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    last_err: Exception | None = None
    for m_name in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent"
        for attempt in range(2):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
                if resp.status_code in (429, 500, 503) and attempt == 0:
                    last_err = RuntimeError(f"Modelo {m_name} indisponivel (HTTP {resp.status_code}).")
                    time.sleep(2.0)
                    continue
                if resp.status_code in (404, 429, 500, 503):
                    last_err = RuntimeError(f"Modelo {m_name} indisponivel (HTTP {resp.status_code}).")
                    break
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise ValueError("Resposta Gemini sem candidatos.")
                out_parts = candidates[0].get("content", {}).get("parts") or []
                raw_text = "".join(str(p.get("text", "")) for p in out_parts if not p.get("thought")).strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text.strip("`")
                    if raw_text.lower().startswith("json"):
                        raw_text = raw_text[4:].strip()
                if not raw_text.startswith("{"):
                    s_idx = raw_text.find("{")
                    e_idx = raw_text.rfind("}")
                    if s_idx != -1 and e_idx > s_idx:
                        raw_text = raw_text[s_idx : e_idx + 1]
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    raise ValueError("JSON devolvido pelo Gemini nao e um objeto.")
                global _LAST_GEMINI_MODEL
                _LAST_GEMINI_MODEL = m_name
                return parsed
            except Exception as exc:
                last_err = exc
                break
    raise last_err or RuntimeError("Nao foi possivel contactar a Gemini API.")


def _looks_like_proposal_text(proposal_text: str) -> bool:
    """Heurística local rápida para verificar se um texto parece ser uma candidatura/proposta de projeto."""
    cleaned = proposal_text.strip()
    if not cleaned:
        return False
    if cleaned.startswith("[PDF:"):
        return True
    if len(cleaned) < 80:
        return False
    low = cleaned.lower()
    proposal_signals = (
        "candidatura", "proposta", "projeto", "projecto", "objetivo", "objectivo",
        "orcamento", "orçamento", "investimento", "cronograma", "plano de trabalho",
        "entidade", "consorcio", "consórcio", "financiamento", "inovacao", "inovação",
        "trl", "entregave", "entregáve", "beneficiario", "beneficiário", "promotor",
        "proposal", "project", "applicant", "budget", "milestone", "deliverable",
        "work package", "funding", "consortium", "objectives", "methodology",
    )
    hits = sum(1 for kw in proposal_signals if kw in low)
    return hits >= 2


def _fallback_analysis(
    call_text: str,
    proposal_text: str,
    lang: str,
    has_call: bool = True,
) -> dict[str, Any]:
    """Análise heurística local de recurso caso a Gemini API esteja indisponível."""
    is_en = lang == "EN"
    if not _looks_like_proposal_text(proposal_text):
        return {
            "validation_failed": True,
            "document_validation": {
                "is_valid_proposal": False,
                "detected_proposal_type": "Unrelated or insufficient text document" if is_en else "Documento de texto não identificável como candidatura",
                "proposal_rejection_reason": (
                    "The submitted text does not appear to be a grant proposal or project application (missing project objectives, work plan, budget, or applicant context)."
                    if is_en
                    else "O texto submetido não parece corresponder a uma candidatura ou proposta de projeto (faltam objetivos de projeto, plano de trabalhos, orçamento ou enquadramento da entidade promotora)."
                ),
                "is_valid_call": True,
                "detected_call_type": "",
                "call_rejection_reason": "",
            },
            "overall_score": 0.0,
            "criteria_evaluation": [],
            "eligibility_checks": [],
            "riat_dimensions": [],
            "recommendations": [],
            "strengths": [],
            "risks": [],
        }

    prop_low = proposal_text.lower()
    call_low = call_text.lower()

    # Verifica se o edital (quando fornecido em texto) menciona critérios de avaliação
    criteria_hints = ("criterio", "critério", "merito", "mérito", "pondera", "peso", "criterion", "criteria", "weight", "scoring")
    call_specifies_criteria = has_call and (
        call_text.startswith("[PDF:") or any(h in call_low for h in criteria_hints)
    )

    riat_kw_map = {
        "Anticipation": ["risco", "impacto", "prospetiva", "futuro", "forecast", "risk"],
        "Reflection": ["revisao", "revisão", "hipotese", "hipótese", "critica", "review"],
        "Inclusion": ["stakeholder", "cidadao", "cidadão", "utilizador", "codesign", "comunidade"],
        "Responsiveness": ["feedback", "adaptacao", "adaptação", "iterar", "flexibilidade"],
        "Transparency": ["open access", "fair", "ciencia aberta", "ciência aberta", "dados abertos", "divulgacao"],
        "Governance": ["governanca", "governança", "comite", "comité", "advisory", "gestao de risco"],
        "Legal": ["rgpd", "gdpr", "ai act", "legal", "regulamento", "diretiva", "seguranca"],
        "Ethical": ["etica", "ética", "privacidade", "direitos", "equidade", "discriminacao"],
        "Environmental": ["dnsh", "carbono", "lca", "ambiental", "circular", "residuo", "biodegradavel"],
        "Social": ["social", "inclusao", "inclusão", "saude", "saúde", "bem-estar", "desigualdade"],
        "Economic": ["orcamento", "orçamento", "viabilidade", "val", "tir", "financeir", "emprego"],
        "Technological": ["trl", "tecnologia", "prototipo", "protótipo", "modular", "interoperavel"],
        "Organizational": ["igualdade", "genero", "género", "gep", "equipa", "formacao"],
        "Educational": ["workshop", "formacao", "formação", "disseminacao", "literacia", "educacao"],
        "Industrial": ["industrial", "fabril", "cadeia de valor", "extrusora", "escalabilidade"],
        "Entrepreneurial": ["patente", "propriedade intelectual", "comercial", "mercado", "exporta", "go-to-market"],
    }
    riat_dims = []
    for dim_key, kws in riat_kw_map.items():
        hits = sum(1 for kw in kws if kw in prop_low)
        sc = min(90, 30 + hits * 20) if proposal_text and not proposal_text.startswith("[PDF:") else 50
        riat_dims.append({
            "dimension": dim_key,
            "score": sc,
            "evidence": (
                "Indicadores identificados no texto da candidatura." if (not is_en and hits > 0)
                else ("Indicators detected in proposal text." if (is_en and hits > 0)
                      else ("Sem evidencia explicita no modo local." if not is_en else "No explicit evidence in local mode."))
            ),
            "gap": "" if sc >= 70 else ("Reforcar evidencia especifica nesta dimensao RIAT." if not is_en else "Strengthen explicit evidence for this RIAT dimension."),
        })

    criteria = []
    eligibility = []
    strengths = []
    recs = []
    if call_specifies_criteria:
        checks_spec = [
            ("Sustentabilidade ambiental / DNSH", ["dnsh", "carbono", "ambiental", "circular", "sustainability"], ["Environmental"]),
            ("Ética, RGPD e direitos fundamentais", ["etica", "ética", "rgpd", "gdpr", "privacidade", "consentimento"], ["Ethical", "Legal"]),
            ("Impacto social e inclusão de stakeholders", ["social", "inclusao", "inclusão", "stakeholder", "comunidade"], ["Social", "Inclusion"]),
            ("Governança e gestão de riscos", ["governanca", "governança", "risco", "comite", "comité", "genero", "género"], ["Governance", "Anticipation"]),
            ("Transparência e ciência aberta", ["transparencia", "transparência", "dados abertos", "fair", "open access"], ["Transparency"]),
        ]
        total = 0
        linked_keys_fb: set[str] = set()
        for name, kws, rel_dims in checks_spec:
            hits = sum(1 for kw in kws if kw in prop_low)
            score = min(90, 25 + hits * 20) if proposal_text and not proposal_text.startswith("[PDF:") else 55
            total += score
            linked_keys_fb.update(rel_dims)
            status = "cumprido" if score >= 70 else ("parcial" if score >= 45 else "em_falta")
            eligibility.append({
                "requirement": name,
                "status": status,
                "note": (
                    "Responsible Innovation evidence detected in proposal text." if (is_en and status == "cumprido")
                    else ("Evidência de Inovação Responsável detetada na candidatura." if status == "cumprido"
                          else ("Needs stronger Responsible Innovation evidence." if is_en else "Necessita de maior evidência de Inovação Responsável."))
                ),
            })
            criteria.append({
                "criterion": name,
                "weight": "N/D",
                "score": score,
                "related_riat_dimensions": rel_dims,
                "evidence": "Tópico de Inovação Responsável abordado na candidatura." if not is_en else "Responsible Innovation topic addressed in proposal.",
                "gap": "" if score >= 70 else ("Reforçar indicadores mensuráveis de Inovação Responsável." if not is_en else "Strengthen measurable Responsible Innovation indicators."),
            })
            if score >= 70:
                strengths.append(f"{name}: cobertura consistente de Inovação Responsável.")
            else:
                recs.append({
                    "priority": "alta" if score < 45 else "media",
                    "criterion": name,
                    "section": name,
                    "issue": f"Cobertura insuficiente em '{name}' no domínio da Inovação Responsável." if not is_en else f"Insufficient Responsible Innovation coverage in '{name}'.",
                    "suggestion": (
                        f"Reforçar '{name}' com compromissos concretos, metas mensuráveis e evidências verificáveis."
                        if not is_en
                        else f"Strengthen '{name}' with concrete commitments, measurable targets, and verifiable evidence."
                    ),
                })
        for d_item in riat_dims:
            d_item["linked_to_call"] = d_item["dimension"] in linked_keys_fb
        overall = round(total / len(checks_spec), 1)
        eval_mode = "call_and_riat"
    else:
        for d_item in riat_dims:
            d_item["linked_to_call"] = False
        overall = round(sum(float(d["score"]) for d in riat_dims) / len(riat_dims), 1)
        eval_mode = "riat_only" if not has_call else "riat_only_no_call_criteria"
        lang_key = "EN" if is_en else "PT"
        sorted_dims = sorted(riat_dims, key=lambda x: x["score"])
        for d in sorted_dims[:5]:
            meta = RIAT_DIMENSIONS[d["dimension"]]
            lbl = f"{meta['code']} {meta['label'][lang_key]}"
            recs.append({
                "priority": "alta" if d["score"] < 45 else "media",
                "criterion": lbl,
                "section": lbl,
                "issue": f"Maturidade reduzida na dimensao RIAT '{lbl}'." if not is_en else f"Low maturity in RIAT dimension '{lbl}'.",
                "suggestion": (
                    f"Incluir evidencias concretas, metas e medidas de mitigacao para a dimensao '{lbl}'."
                    if not is_en
                    else f"Include concrete evidence, targets, and mitigation measures for dimension '{lbl}'."
                ),
            })
        for d in sorted_dims[-3:]:
            if d["score"] >= 60:
                meta = RIAT_DIMENSIONS[d["dimension"]]
                lbl = f"{meta['code']} {meta['label'][lang_key]}"
                strengths.append(
                    f"{lbl}: evidencia positiva identificada na candidatura."
                    if not is_en
                    else f"{lbl}: positive evidence identified in the proposal."
                )

    call_name_fb = (
        ("Sem edital submetido (Avaliacao RIAT)" if not is_en else "No funding call provided (RIAT Evaluation)")
        if not has_call
        else ("Analise local (Configure GEMINI_API_KEY para leitura completa de PDFs)" if not is_en else "Local analysis (Set GEMINI_API_KEY for full PDF reading)")
    )
    return {
        "evaluation_mode": eval_mode,
        "call_summary": {
            "call_name": call_name_fb,
            "funding_entity": "N/D",
            "key_focus": (
                "Avaliacao exclusiva segundo as 16 dimensoes RIAT." if (not call_specifies_criteria and not is_en)
                else ("Evaluation exclusively based on the 16 RIAT dimensions." if not call_specifies_criteria
                      else ("Verificacao heuristica de cobertura tematica." if not is_en else "Heuristic thematic coverage check."))
            ),
        },
        "overall_score": overall,
        "approval_outlook": (
            "Analise efetuada em modo local de recurso. Ative a Gemini API em .env para analise semantica completa (incluindo PDFs)."
            if not is_en
            else "Analysis executed in local fallback mode. Enable the Gemini API in .env for full semantic analysis (including PDFs)."
        ),
        "eligibility_checks": eligibility,
        "criteria_evaluation": criteria,
        "riat_dimensions": riat_dims,
        "strengths": strengths or (["Estrutura inicial identificada."] if not is_en else ["Initial structure identified."]),
        "risks": [
            "Modo local nao interpreta tabelas ou clausulas complexas de PDFs."
            if not is_en
            else "Local mode cannot parse complex PDF tables or clauses."
        ],
        "recommendations": recs[:5],
    }


_RIAT_LABEL_LOOKUP: dict[str, str] = {
    meta["label"][k].lower(): dim_key
    for dim_key, meta in RIAT_DIMENSIONS.items()
    for k in ("PT", "EN")
}
for _dk, _meta in RIAT_DIMENSIONS.items():
    _RIAT_LABEL_LOOKUP[_dk.lower()] = _dk
    _RIAT_LABEL_LOOKUP[_meta["code"].lower()] = _dk


def _canonical_riat_key(raw_name: Any) -> str | None:
    txt = str(raw_name or "").strip()
    if not txt:
        return None
    if txt in RIAT_DIMENSIONS:
        return txt
    return _RIAT_LABEL_LOOKUP.get(txt.lower())


def _normalize_riat_dimensions(
    raw_items: Any,
    lang: str,
    linked_keys: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Garante que todas as 16 dimensões RIAT estão presentes na ordem canónica D01-D16."""
    is_en = lang == "EN"
    linked_set = set(linked_keys or ())
    by_key: dict[str, dict[str, Any]] = {}
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            canonical = _canonical_riat_key(item.get("dimension", ""))
            if canonical:
                try:
                    sc = round(max(0.0, min(100.0, float(item.get("score", 0)))), 1)
                except (TypeError, ValueError):
                    sc = 0.0
                by_key[canonical] = {
                    "dimension": canonical,
                    "score": sc,
                    "evidence": str(item.get("evidence", "")).strip(),
                    "gap": str(item.get("gap", "")).strip(),
                    "linked_to_call": bool(item.get("linked_to_call", False)) or (canonical in linked_set),
                }
    normalized = []
    for dim_key in RIAT_DIMENSIONS:
        if dim_key in by_key:
            normalized.append(by_key[dim_key])
        else:
            normalized.append({
                "dimension": dim_key,
                "score": 0.0,
                "evidence": "Not explicitly addressed in the proposal." if is_en else "Nao abordado explicitamente na candidatura.",
                "gap": "Include concrete evidence for this RIAT dimension." if is_en else "Incluir evidencias concretas para esta dimensao RIAT.",
                "linked_to_call": dim_key in linked_set,
            })
    return normalized


def _describe_part(label: str, part: dict[str, Any] | None, preview: str = "") -> dict[str, Any]:
    if part is None:
        return {"label": label, "provided": False, "format": "N/D", "size": 0}
    if "inline_data" in part:
        b64_len = len(str(part["inline_data"].get("data", "")))
        approx_bytes = int(b64_len * 0.75)
        return {
            "label": label,
            "provided": True,
            "format": f"PDF nativo ({part['inline_data'].get('mime_type', 'application/pdf')})",
            "size": approx_bytes,
            "preview": preview[:120],
        }
    txt = str(part.get("text", ""))
    return {
        "label": label,
        "provided": True,
        "format": "Texto / DOCX extraido",
        "size": len(txt),
        "preview": preview[:120],
    }


def analyze_proposal_against_call(
    company: dict[str, Any],
    call_part: dict[str, Any] | None,
    proposal_part: dict[str, Any],
    riat_part: dict[str, Any] | None = None,
    call_preview: str = "",
    proposal_preview: str = "",
    lang: str = "PT",
    submission_phase: str = "pre",
    trl_level: int = 5,
    jury_part: dict[str, Any] | None = None,
    jury_preview: str = "",
) -> tuple[dict[str, Any], str, str | None]:
    """Analisa a Candidatura em Pré ou Pós-Submissão com ponderação TRL e (opcionalmente) Edital e Relatório do Júri."""
    has_call = call_part is not None
    phase = "post" if str(submission_phase).lower() == "post" else "pre"
    has_jury = (phase == "post") and (jury_part is not None)
    trl = max(1, min(9, int(trl_level or 5)))
    w1, w2, trl_tier = get_trl_weights(trl)
    w1_pct, w2_pct = int(round(w1 * 100)), int(round(w2 * 100))

    t0 = time.perf_counter()
    input_docs = [
        _describe_part("Candidatura", proposal_part, proposal_preview),
        _describe_part("Edital", call_part, call_preview),
    ]
    if phase == "post":
        input_docs.append(_describe_part("Relatorio do Juri", jury_part, jury_preview))

    if not is_gemini_configured():
        fb = _fallback_analysis(call_preview, proposal_preview, lang, has_call=has_call)
        fb["submission_phase"] = phase
        fb["trl_level"] = trl
        fb["trl_summary"] = compute_trl_weighted_riat(fb.get("riat_dimensions") or [], trl)
        fb["jury_feedback_analysis"] = []
        if not fb.get("validation_failed") and not has_call:
            fb["overall_score"] = fb["trl_summary"]["weighted_score"]
        fb["audit_trace"] = {
            "timestamp_utc": _now_iso(),
            "engine": "fallback",
            "model_used": "local-heuristic-rules",
            "temperature": None,
            "response_mime_type": "local/dict",
            "elapsed_seconds": round(time.perf_counter() - t0, 2),
            "has_call": has_call,
            "has_jury": has_jury,
            "submission_phase": phase,
            "trl_level": trl,
            "trl_weights": f"D01-D08: {w1_pct}% | D09-D16: {w2_pct}%",
            "input_documents": input_docs,
            "prompt_instructions": "Modo local heuristico (sem chamada a Gemini API).",
            "fallback_reason": "GEMINI_API_KEY nao configurada.",
        }
        return fb, "fallback", None

    is_en = lang == "EN"
    lang_name = "English" if is_en else "Portugues de Portugal"
    trl_desc = get_trl_label(trl, "EN" if is_en else "PT")
    comp_ctx = (
        f"Candidato: {company.get('name', '')} | NIF: {company.get('nif', '')} | "
        f"Setor: {company.get('sector', '') or 'N/D'} | CAE: {company.get('cae', '') or 'N/D'} | "
        f"TRL: {trl_desc} | Fase: {'POS-CANDIDATURA (resubmissao)' if phase == 'post' else 'PRE-CANDIDATURA'}"
    )

    riat_keys_str = ", ".join(RIAT_DIMENSIONS.keys())
    first8_str = ", ".join(FIRST_8_RIAT_KEYS)
    second8_str = ", ".join(SECOND_8_RIAT_KEYS)
    trl_guidance = (
        f"TRL MATURITY WEIGHTING (CRITICAL — APPLY THIS TO SCORING & PRIORITIZATION):\n"
        f"- Declared Technology Readiness Level: {trl_desc} (tier: {trl_tier}).\n"
        f"- First 8 RIAT dimensions ({first8_str}) carry {w1_pct}% weight (Process, Anticipation, Inclusion, Governance, Legal & Ethics — most decisive in low TRL 1-4).\n"
        f"- Second 8 RIAT dimensions ({second8_str}) carry {w2_pct}% weight (Environmental, Social, Economic, Technological, Organizational, Educational, Industrial & Entrepreneurial — most decisive in high TRL 7-9).\n"
        f"- Weight your `overall_score`, `risks`, and `recommendations` priority accordingly!\n\n"
    )

    phase_guidance = (
        (
            "EVALUATION PHASE: POST-SUBMISSION (POS-CANDIDATURA — RESUBMISSION IMPROVEMENT):\n"
            "- This proposal was ALREADY submitted to a funding call. The applicant wants to understand Responsible Innovation weaknesses and prepare a winning resubmission for the next call cycle.\n"
            + (
                "- A JURY EVALUATION REPORT was uploaded! Cross-analyze the Jury's criticisms against the Proposal and the 16 RIAT dimensions:\n"
                "  * Populate `jury_feedback_analysis` with every Responsible Innovation-related criticism/penalty from the Jury Report, mapping it to canonical RIAT dimensions, root cause, and concrete resubmission fix.\n"
                "  * Prioritize recommendations that directly resolve Jury penalties in Responsible Innovation.\n\n"
                if has_jury
                else "- NO Jury Evaluation Report was uploaded. Diagnose likely Responsible Innovation weaknesses that reduce competitiveness and propose concrete resubmission upgrades for the next call cycle. Return `jury_feedback_analysis` as `[]`.\n\n"
            )
        )
        if phase == "post"
        else (
            "EVALUATION PHASE: PRE-SUBMISSION (PRE-CANDIDATURA):\n"
            "- This proposal is being prepared BEFORE final submission. Focus on preventive Responsible Innovation improvements that maximize approval probability before the deadline. Return `jury_feedback_analysis` as `[]`.\n\n"
        )
    )

    validation_block = (
        "STEP 0 — MANDATORY DOCUMENT VALIDATION (DO THIS FIRST BEFORE ANY SCORING):\n"
        "Verify whether the uploaded Proposal document is genuinely a grant/funding proposal, R&I project application, business investment plan, or project draft submitted by an organization (containing project objectives, scope, activities/methodology, expected results, or budget/work plan).\n"
        "- REJECT (`is_valid_proposal: false`) if the document is NOT a proposal — for example: a cybersecurity guide, user manual, brochure, invoice, CV, general policy/best-practices document, academic paper without a project application, blank template, or unrelated file.\n"
        + (
            "- Also verify whether the Funding Call document is genuinely a Funding Call / Tender Notice / Program Regulation (`is_valid_call`). Set `is_valid_call: false` if it is clearly an unrelated document or if the user accidentally swapped documents.\n"
            if has_call
            else "- Because no Funding Call was uploaded, set `is_valid_call: true`, `detected_call_type: \"\"`, `call_rejection_reason: \"\"`.\n"
        )
        + "- If `is_valid_proposal` is `false` (or `is_valid_call` is `false`), STOP evaluation: set `overall_score` to 0 and return empty lists `[]` for `eligibility_checks`, `criteria_evaluation`, `riat_dimensions`, `jury_feedback_analysis`, `strengths`, `risks`, and `recommendations`, explaining clearly what document was detected and why it was rejected.\n\n"
    )

    doc_list_lines = ["You will receive:"]
    idx_d = 1
    if has_call:
        doc_list_lines.append(f"{idx_d}. DOCUMENT {idx_d}: The Funding Call / Tender Notice (Edital / Aviso do Concurso).")
        idx_d += 1
    doc_list_lines.append(f"{idx_d}. DOCUMENT {idx_d}: The Candidate's Proposal / Application (Candidatura).")
    idx_d += 1
    if has_jury:
        doc_list_lines.append(f"{idx_d}. DOCUMENT {idx_d}: The Jury Evaluation Report (Relatorio de Avaliacao do Juri).")
    doc_list_str = "\n".join(doc_list_lines) + "\n\n"

    if has_call:
        docs_desc = (
            doc_list_str
            + validation_block
            + trl_guidance
            + phase_guidance
            + "STRICT SCOPE — RESPONSIBLE INNOVATION (RIAT) ONLY:\n"
            "Your ONLY mandate is to evaluate the proposal strictly from the perspective of Responsible Innovation (the 16 RIAT Dimensions: "
            f"{riat_keys_str}).\n"
            "- DO NOT evaluate general document structure, writing style, formatting, or generic funding-call criteria that are NOT related to Responsible Innovation.\n\n"
            "TASK (ONLY IF DOCUMENT VALIDATION PASSES):\n"
            "A) Funding Call Criteria Related to Responsible Innovation (RIAT):\n"
            "   - Inspect the Funding Call and identify ONLY the official evaluation criteria that directly relate to one or more of the 16 Responsible Innovation (RIAT) dimensions.\n"
            "   - IGNORE any call criteria that have no direct relation to Responsible Innovation (such as pure statistical soundness, scientific novelty, formatting, or administrative eligibility).\n"
            "   - For each RIAT-related call criterion found, evaluate the Proposal against it in `criteria_evaluation` and list the mapped canonical RIAT dimension key(s) in `related_riat_dimensions`.\n"
            "   - If the Funding Call has NO evaluation criteria related to Responsible Innovation (or specifies no evaluation criteria), return `criteria_evaluation` as an empty list `[]`.\n"
            "   - For `eligibility_checks`: include ONLY mandatory requirements from the Call that DIRECTLY belong to Responsible Innovation (e.g., DNSH / environmental compliance, Ethics / GDPR / participant consent, Gender Equality Plan, Open Science / FAIR data, mandatory non-academic stakeholder engagement). STRICTLY EXCLUDE administrative, formatting, anonymization (e.g., triple-blind), budget cap, or pure statistical/methodological rules. If none exist, return `[]`.\n"
            "B) Complete 16 RIAT Dimensions Evaluation (ALWAYS REQUIRED WHEN VALID):\n"
            f"   - Evaluate the Proposal across ALL 16 Responsible Innovation (RIAT) dimensions ({riat_keys_str}), giving specific, concrete evidence and actionable gaps for each:\n"
            "     1. Mark `linked_to_call: true` for dimensions directly connected to the RIAT-related criteria found in the Funding Call.\n"
            "     2. Mark `linked_to_call: false` for all remaining RIAT dimensions that had no direct relation to the call's criteria, still evaluating them thoroughly.\n"
            "C) Responsible Innovation Strengths, Weaknesses/Risks & Priority Improvement Plan:\n"
            "   - EVERY item in `strengths` and `risks` MUST focus STRICTLY on Responsible Innovation (referencing the relevant RIAT dimension, e.g., 'D10 Social: ...', 'D08 Ethical: ...'). DO NOT comment on general statistical sampling, scientific novelty, or document formatting.\n"
            "   - Provide 4 to 6 high-impact `recommendations` strictly strengthening Responsible Innovation compliance (and Jury penalties if in post-submission). Do NOT include UN SDGs.\n\n"
        )
    else:
        docs_desc = (
            doc_list_str
            + validation_block
            + trl_guidance
            + phase_guidance
            + "STRICT SCOPE — RESPONSIBLE INNOVATION (RIAT) ONLY:\n"
            "Your ONLY mandate is to evaluate the proposal strictly from the perspective of Responsible Innovation (the 16 RIAT Dimensions).\n"
            "- DO NOT evaluate general document structure, writing style, statistical methodology, or formatting.\n\n"
            "TASK (ONLY IF DOCUMENT VALIDATION PASSES — DEEP NO-CALL RIAT BENCHMARK):\n"
            "Because NO Funding Call was uploaded, compensate by delivering an EXTRA-THOROUGH, richly detailed Responsible Innovation benchmark tailored to the company's sector/CAE and declared TRL:\n"
            f"- Score ALL 16 Responsible Innovation (RIAT) dimensions ({riat_keys_str}) with `linked_to_call: false`, citing specific concrete evidence from the proposal and detailed, practical gaps for every dimension scoring below 85.\n"
            "- Return `criteria_evaluation` as `[]` and `eligibility_checks` as `[]`.\n"
            "- Provide 4-5 concrete Responsible Innovation `strengths`, 4-5 concrete Responsible Innovation `risks`, and 5-6 high-impact, TRL-prioritized `recommendations` (each citing the exact RIAT dimension, project area, exact gap, and concrete measurable improvement to add).\n"
            "- DO NOT suggest document structure, formatting, aesthetic, or non-RIAT tweaks. Do NOT include UN SDGs.\n\n"
        )

    instructions = (
        f"You are an expert European and Portuguese funding evaluator (Horizon Europe, Portugal 2030, PRR, INESC TEC RIAT). "
        f"Write ALL output text strictly in {lang_name}. Do NOT use any emojis or icon symbols.\n\n"
        f"COMPANY & PROJECT CONTEXT:\n{comp_ctx}\n\n"
        f"{docs_desc}"
        f"Return STRICT JSON with this exact schema:\n"
        "{\n"
        '  "document_validation": {\n'
        '    "is_valid_proposal": true | false,\n'
        '    "detected_proposal_type": "Short description of what the uploaded proposal document actually is",\n'
        '    "proposal_rejection_reason": "Clear explanation if is_valid_proposal is false, otherwise empty string",\n'
        '    "is_valid_call": true | false,\n'
        '    "detected_call_type": "Short description of the funding call document, or empty string if none uploaded",\n'
        '    "call_rejection_reason": "Clear explanation if a call was uploaded and is_valid_call is false, otherwise empty string"\n'
        "  },\n"
        '  "call_summary": {\n'
        '    "call_name": "Official name/code of the call extracted from the Funding Call, or N/D if no call was provided",\n'
        '    "funding_entity": "Funding authority / program, or N/D",\n'
        '    "key_focus": "1-2 sentences summarizing the call priorities or the TRL-adjusted RIAT evaluation focus"\n'
        "  },\n"
        '  "overall_score": 0 to 100 (integer/float reflecting TRL-weighted RIAT alignment and funding readiness),\n'
        '  "approval_outlook": "3-4 concise sentences summarizing Responsible Innovation readiness, TRL alignment, and main blockers",\n'
        '  "eligibility_checks": [\n'
        '    {"requirement": "Mandatory Responsible Innovation requirement from Call ONLY (e.g. DNSH, Ethics/GDPR, Gender Equality, Open Science, Stakeholder engagement)", "status": "cumprido" | "parcial" | "em_falta", "note": "Short justification"}\n'
        "  ],\n"
        '  "criteria_evaluation": [\n'
        '    {"criterion": "Official call criterion related to Responsible Innovation (RIAT)", "weight": "e.g. 30% or N/D", "score": 0 to 100, "related_riat_dimensions": ["Environmental", "Social"], "evidence": "What the proposal already shows", "gap": "What is missing or weak"}\n'
        "  ],\n"
        '  "jury_feedback_analysis": [\n'
        '    {"jury_point": "Criticism or penalty raised in the Jury Report related to Responsible Innovation", "related_riat_dimensions": ["Inclusion", "Ethical"], "root_cause": "Why the proposal triggered this penalty", "resubmission_action": "Concrete change required for next year resubmission"}\n'
        "  ],\n"
        '  "riat_dimensions": [\n'
        '    {"dimension": "Exact English key from the 16 RIAT dimensions list", "score": 0 to 100, "linked_to_call": true | false, "evidence": "Specific concrete evidence found in proposal", "gap": "Specific concrete gap or empty string if >= 85"}\n'
        "  ],\n"
        '  "strengths": ["Responsible Innovation strength citing the RIAT dimension (e.g., D10 Social: ...)"],\n'
        '  "risks": ["Responsible Innovation weakness/risk citing the RIAT dimension (e.g., D08 Ethical: ...)"],\n'
        '  "recommendations": [\n'
        '    {"priority": "alta" | "media" | "baixa", "criterion": "Related call criterion or RIAT dimension", "section": "Project area / objective to strengthen", "issue": "Exact Responsible Innovation gap found", "suggestion": "Concrete measurable improvement to implement"}\n'
        "  ]\n"
        "}"
    )

    parts: list[dict[str, Any]] = [{"text": instructions}]
    doc_num = 1
    if has_call and call_part is not None:
        parts.append({"text": f"--- DOCUMENT {doc_num}: EDITAL / AVISO DO CONCURSO ---"})
        parts.append(call_part)
        doc_num += 1
    parts.append({"text": f"--- DOCUMENT {doc_num}: CANDIDATURA / PROPOSTA ---"})
    parts.append(proposal_part)
    doc_num += 1
    if has_jury and jury_part is not None:
        parts.append({"text": f"--- DOCUMENT {doc_num}: RELATORIO DE AVALIACAO DO JURI ---"})
        parts.append(jury_part)

    try:
        parsed = _call_gemini_multimodal_json(parts, timeout=120)
        doc_val = parsed.get("document_validation")
        if not isinstance(doc_val, dict):
            doc_val = {}
        is_valid_prop = bool(doc_val.get("is_valid_proposal", True))
        is_valid_call = bool(doc_val.get("is_valid_call", True)) if has_call else True
        if not is_valid_prop or not is_valid_call:
            return {
                "validation_failed": True,
                "document_validation": {
                    "is_valid_proposal": is_valid_prop,
                    "detected_proposal_type": str(doc_val.get("detected_proposal_type", "")).strip(),
                    "proposal_rejection_reason": str(doc_val.get("proposal_rejection_reason", "")).strip(),
                    "is_valid_call": is_valid_call,
                    "detected_call_type": str(doc_val.get("detected_call_type", "")).strip(),
                    "call_rejection_reason": str(doc_val.get("call_rejection_reason", "")).strip(),
                },
                "overall_score": 0.0,
                "criteria_evaluation": [],
                "eligibility_checks": [],
                "riat_dimensions": [],
                "recommendations": [],
                "strengths": [],
                "risks": [],
            }, "gemini", None

        overall = float(parsed.get("overall_score", 50.0))
        parsed["validation_failed"] = False
        parsed["document_validation"] = doc_val
        parsed["overall_score"] = round(max(0.0, min(100.0, overall)), 1)
        parsed.setdefault("call_summary", {})
        parsed.setdefault("approval_outlook", "")
        parsed.setdefault("eligibility_checks", [])
        raw_criteria = parsed.get("criteria_evaluation") or []
        linked_dim_keys: set[str] = set()
        cleaned_criteria: list[dict[str, Any]] = []
        if has_call and isinstance(raw_criteria, list):
            for c_item in raw_criteria:
                if not isinstance(c_item, dict):
                    continue
                rel_raw = c_item.get("related_riat_dimensions") or []
                rel_clean: list[str] = []
                if isinstance(rel_raw, list):
                    for rk in rel_raw:
                        ck = _canonical_riat_key(rk)
                        if ck and ck not in rel_clean:
                            rel_clean.append(ck)
                            linked_dim_keys.add(ck)
                c_copy = dict(c_item)
                c_copy["related_riat_dimensions"] = rel_clean
                cleaned_criteria.append(c_copy)
        parsed["criteria_evaluation"] = cleaned_criteria
        parsed["riat_dimensions"] = _normalize_riat_dimensions(
            parsed.get("riat_dimensions"),
            lang,
            linked_keys=linked_dim_keys if has_call else None,
        )
        parsed["submission_phase"] = phase
        parsed["trl_level"] = trl
        parsed["trl_summary"] = compute_trl_weighted_riat(parsed["riat_dimensions"], trl)
        raw_jury = parsed.get("jury_feedback_analysis")
        parsed["jury_feedback_analysis"] = raw_jury if (has_jury and isinstance(raw_jury, list)) else []
        parsed.setdefault("strengths", [])
        parsed.setdefault("risks", [])
        parsed.setdefault("recommendations", [])

        if not has_call:
            parsed["evaluation_mode"] = "riat_only"
            parsed["criteria_evaluation"] = []
            parsed["eligibility_checks"] = []
            for d_item in parsed["riat_dimensions"]:
                d_item["linked_to_call"] = False
            parsed["overall_score"] = parsed["trl_summary"]["weighted_score"]
            parsed["call_summary"] = {
                "call_name": "No funding call provided (RIAT Evaluation)" if is_en else "Sem edital submetido (Avaliação RIAT)",
                "funding_entity": "N/D",
                "key_focus": (
                    f"TRL-weighted evaluation across the 16 RIAT dimensions (TRL {trl}: D01-D08 {w1_pct}% / D09-D16 {w2_pct}%)."
                    if is_en
                    else f"Avaliação ponderada pelo TRL nas 16 dimensões RIAT (TRL {trl}: D01-D08 {w1_pct}% / D09-D16 {w2_pct}%)."
                ),
            }
        elif not parsed["criteria_evaluation"]:
            parsed["evaluation_mode"] = "riat_only_no_call_criteria"
            for d_item in parsed["riat_dimensions"]:
                d_item["linked_to_call"] = False
            parsed["overall_score"] = parsed["trl_summary"]["weighted_score"]
        else:
            parsed["evaluation_mode"] = "call_and_riat"

        parsed["audit_trace"] = {
            "timestamp_utc": _now_iso(),
            "engine": "gemini",
            "model_used": _LAST_GEMINI_MODEL,
            "temperature": 0.25,
            "response_mime_type": "application/json",
            "elapsed_seconds": round(time.perf_counter() - t0, 2),
            "has_call": has_call,
            "has_jury": has_jury,
            "submission_phase": phase,
            "trl_level": trl,
            "trl_weights": f"D01-D08: {w1_pct}% | D09-D16: {w2_pct}%",
            "input_documents": input_docs,
            "prompt_instructions": instructions,
            "linked_riat_count": sum(1 for d in parsed["riat_dimensions"] if d.get("linked_to_call")),
            "complementary_riat_count": sum(1 for d in parsed["riat_dimensions"] if not d.get("linked_to_call")),
            "criteria_retained_count": len(parsed["criteria_evaluation"]),
            "eligibility_retained_count": len(parsed["eligibility_checks"]),
        }

        return parsed, "gemini", None
    except Exception as exc:
        fb = _fallback_analysis(call_preview, proposal_preview, lang, has_call=has_call)
        fb["submission_phase"] = phase
        fb["trl_level"] = trl
        fb["trl_summary"] = compute_trl_weighted_riat(fb.get("riat_dimensions") or [], trl)
        fb["jury_feedback_analysis"] = []
        if not fb.get("validation_failed") and not has_call:
            fb["overall_score"] = fb["trl_summary"]["weighted_score"]
        fb["audit_trace"] = {
            "timestamp_utc": _now_iso(),
            "engine": "fallback",
            "model_used": "local-heuristic-rules",
            "temperature": None,
            "response_mime_type": "local/dict",
            "elapsed_seconds": round(time.perf_counter() - t0, 2),
            "has_call": has_call,
            "has_jury": has_jury,
            "submission_phase": phase,
            "trl_level": trl,
            "trl_weights": f"D01-D08: {w1_pct}% | D09-D16: {w2_pct}%",
            "input_documents": input_docs,
            "prompt_instructions": instructions,
            "fallback_reason": str(exc),
        }
        return fb, "fallback", str(exc)


# --- EXEMPLO DE DEMONSTRAÇÃO (EDITAL + CANDIDATURA + RIAT) ---
DEMO_CALL_TEXT = """AVISO DE CONCURSO: COMPETE 2030 - SI INOVACAO PRODUTIVA E TRANSICAO CIRCULAR (AVISO N. 14/2026)
Entidade Financiadora: Autoridade de Gestao COMPETE 2030 / IAPMEI
Taxa de Cofinanciamento: Ate 45% a fundo perdido (majoracao +10% para projetos com eco-design e reducao de GEE >= 25%).
Elegibilidade Obrigatoria:
1. Beneficiarios: PME com situacao tributaria e contributiva regularizada e autonomia financeira >= 15%.
2. Investimento elegivel minimo: 250.000 EUR; prazo maximo de execucao: 24 meses.
3. Obrigatoriedade de demonstrar conformidade com o principio DNSH (Do No Significant Harm) nos 6 objetivos ambientais da Taxonomia da UE.
4. Obrigatoriedade de apresentar plano de comercializacao e orientacao exportadora (aumento minimo de 15% nas exportacoes pos-projeto).
5. Obrigatoriedade de criacao de pelo menos 2 postos de trabalho qualificados (nivel 6 ou superior).

Criterios de Avaliacao de Merito:
- Criterio A: Grau de Inovacao e Maturidade Tecnologica (Peso 30%) - exige TRL >= 5 demonstrado, estado da arte comparado e estrategia de Protecao de Propriedade Intelectual (PI).
- Criterio B: Impacto Economico, Mercado e Exportacoes (Peso 25%) - exige caracterizacao quantitativa do mercado (TAM/SAM/SOM), plano go-to-market e projecoes financeiras a 5 anos (VAL, TIR).
- Criterio C: Transicao Climatica, Circularidade e DNSH (Peso 25%) - exige Avaliacao de Ciclo de Vida (LCA) ou quantificacao da reducao de emissões de CO2 e residuos.
- Criterio D: Equipa, Governanca e Inovacao Responsavel / RIAT (Peso 20%) - exige plano de gestao de risco, igualdade de genero (GEP) e envolvimento de stakeholders/utilizadores finais.
"""

DEMO_PROPOSAL_TEXT = """CANDIDATURA: PROJETO BIOPLAST-CIRCULAR (BioPlast Innovation, Lda. - NIF 509123456)
1. Resumo do Projeto
A BioPlast Innovation propoe desenvolver uma nova linha industrial de embalagens alimentares 100% biodegradaveis produzidas a partir de subprodutos agroindustriais (cascas de arroz e bagaco de azeitona). O investimento previsto e de 680.000 EUR durante 20 meses.

2. Inovacao e Tecnologia
A formulacao de biopolimeros foi testada em laboratorio (TRL 4) com bons resultados de resistencia mecanica. A empresa pretende adquirir uma extrusora piloto para validar em ambiente industrial. Ainda nao foi efetuado registo de patente nem analise formal de patentes concorrentes.

3. Mercado e Plano Comercial
O mercado europeu de embalagens sustentaveis esta em forte crescimento. A empresa ja exporta 30% da sua fatura atual para Espanha e Franca e pretende crescer com este produto, embora ainda nao disponha de estudo quantitativo TAM/SAM/SOM nem de projecoes financeiras detalhadas (VAL/TIR) a 5 anos.

4. Sustentabilidade Ambiental
O novo material substitui plastico convencional de origem fossil e decompoe-se em compostagem industrial em 90 dias. Nao foi ainda realizada uma Avaliacao de Ciclo de Vida (LCA) nem preenchida a grelha formal de conformidade DNSH.

5. Equipa e Gestao
A empresa tem 28 trabalhadores e preve contratar 3 engenheiros de materiais (nivel 6/7). A gestao sera assegurada pela direcao tecnica. Nao existe ainda plano formal de igualdade de genero nem matriz documentada de gestao de riscos.
"""

DEMO_RIAT_TEXT = """Resumo RIAT (INESC TEC):
- Maturidade Tecnologica: Media (TRL 4, falta validacao em ambiente relevante).
- Maturidade Ambiental: Media-Alta (produto circular, mas sem medicao LCA/DNSH).
- Governanca e Etica: Baixa (ausencia de comite de risco e plano de igualdade de genero).
- Prontidao de Mercado: Media (carteira de clientes existente, mas falta plano financeiro formal).
"""


# --- GERADOR DE RELATÓRIO PDF VETORIAL NATIVO ---
def _pdf_escape(text: str) -> bytes:
    safe = text.replace("\u2014", "-").replace("\u2013", "-")
    raw = safe.encode("cp1252", errors="replace")
    out = bytearray()
    for b in raw:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
        out.append(b)
    return bytes(out)


class _PDFCanvas:
    PAGE_W = 595.28
    PAGE_H = 841.89
    MARGIN = 40.0

    def __init__(self, running_header: str = "") -> None:
        self.pages: list[bytearray] = []
        self.running_header = running_header
        self.y = self.PAGE_H - self.MARGIN
        self.new_page(is_first=True)

    def new_page(self, is_first: bool = False) -> None:
        self.pages.append(bytearray())
        if is_first:
            self.y = self.PAGE_H - self.MARGIN
        else:
            # Mini cabeçalho consistente nas páginas seguintes
            self.rect(0, self.PAGE_H - 28, self.PAGE_W, 28, fill_rgb=(0.000, 0.176, 0.275))
            self.rect(0, self.PAGE_H - 30.5, self.PAGE_W, 2.5, fill_rgb=(0.000, 0.545, 0.745))
            self.text(self.MARGIN, self.PAGE_H - 18, "RIATOTAI", size=9.5, bold=True, rgb=(1.0, 1.0, 1.0))
            if self.running_header:
                self.text_right(
                    self.PAGE_W - self.MARGIN,
                    self.PAGE_H - 18,
                    self.running_header,
                    size=8.0,
                    bold=False,
                    rgb=(0.68, 0.87, 0.95),
                )
            self.y = self.PAGE_H - 48.0

    @property
    def _buf(self) -> bytearray:
        return self.pages[-1]

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < self.MARGIN + 22:
            self.new_page()

    @staticmethod
    def _approx_width(content: str, size: float, bold: bool = False) -> float:
        factor = 0.555 if bold else 0.515
        return len(content) * size * factor

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_w: float = 0.8,
    ) -> None:
        ops = []
        if fill_rgb is not None:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            ops.append(f"{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}\n")
        self._buf.extend(" ".join(ops).encode("ascii"))

    def rounded_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        r: float = 6.0,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_w: float = 0.8,
    ) -> None:
        r = max(0.0, min(r, w / 2.0, h / 2.0))
        if r < 0.5:
            self.rect(x, y, w, h, fill_rgb=fill_rgb, stroke_rgb=stroke_rgb, line_w=line_w)
            return
        k = r * 0.55228475
        ops = ["q"]
        if fill_rgb is not None:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            ops.append(f"{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        x0, y0, x1, y1 = x, y, x + w, y + h
        path = (
            f"{x0 + r:.2f} {y0:.2f} m "
            f"{x1 - r:.2f} {y0:.2f} l "
            f"{x1 - r + k:.2f} {y0:.2f} {x1:.2f} {y0 + r - k:.2f} {x1:.2f} {y0 + r:.2f} c "
            f"{x1:.2f} {y1 - r:.2f} l "
            f"{x1:.2f} {y1 - r + k:.2f} {x1 - r + k:.2f} {y1:.2f} {x1 - r:.2f} {y1:.2f} c "
            f"{x0 + r:.2f} {y1:.2f} l "
            f"{x0 + r - k:.2f} {y1:.2f} {x0:.2f} {y1 - r + k:.2f} {x0:.2f} {y1 - r:.2f} c "
            f"{x0:.2f} {y0 + r:.2f} l "
            f"{x0:.2f} {y0 + r - k:.2f} {x0 + r - k:.2f} {y0:.2f} {x0 + r:.2f} {y0:.2f} c h"
        )
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(f"{path} {op} Q\n")
        self._buf.extend(" ".join(ops).encode("ascii"))

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        stroke_rgb: tuple[float, float, float] = (0.85, 0.88, 0.90),
        line_w: float = 0.7,
        dashed: bool = False,
    ) -> None:
        dash_cmd = "[3 2] 0 d " if dashed else ""
        cmd = (
            f"q {dash_cmd}{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG "
            f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q\n"
        )
        self._buf.extend(cmd.encode("ascii"))

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_w: float = 0.8,
    ) -> None:
        k = r * 0.55228475
        ops = ["q"]
        if fill_rgb is not None:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            ops.append(f"{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        path = (
            f"{cx + r:.2f} {cy:.2f} m "
            f"{cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} c "
            f"{cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} c "
            f"{cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} c "
            f"{cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {cx + r:.2f} {cy:.2f} c h"
        )
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(f"{path} {op} Q\n")
        self._buf.extend(" ".join(ops).encode("ascii"))

    def polygon(
        self,
        points: list[tuple[float, float]],
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_w: float = 1.0,
        dashed: bool = False,
    ) -> None:
        if len(points) < 3:
            return
        ops = ["q"]
        if dashed:
            ops.append("[3 2] 0 d")
        if fill_rgb is not None:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            ops.append(f"{line_w:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        seg = [f"{points[0][0]:.2f} {points[0][1]:.2f} m"]
        for px, py in points[1:]:
            seg.append(f"{px:.2f} {py:.2f} l")
        seg.append("h")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        ops.append(" ".join(seg) + f" {op} Q\n")
        self._buf.extend(" ".join(ops).encode("ascii"))

    def arc_ring(
        self,
        cx: float,
        cy: float,
        r: float,
        pct: float,
        stroke_w: float,
        fg_rgb: tuple[float, float, float],
        bg_rgb: tuple[float, float, float] = (0.90, 0.92, 0.94),
    ) -> None:
        """Desenha o anel circular de pontuação (igual ao score ring do site)."""
        self.circle(cx, cy, r, stroke_rgb=bg_rgb, line_w=stroke_w)
        clamped = max(0.0, min(100.0, pct))
        if clamped <= 0.5:
            return
        steps = max(8, int(round(72 * (clamped / 100.0))))
        sweep = 2.0 * math.pi * (clamped / 100.0)
        start_a = math.pi / 2.0
        pts = []
        for i in range(steps + 1):
            a = start_a - sweep * (i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        seg = [f"{pts[0][0]:.2f} {pts[0][1]:.2f} m"] + [f"{px:.2f} {py:.2f} l" for px, py in pts[1:]]
        cmd = (
            f"q 1 J 1 j {stroke_w:.2f} w {fg_rgb[0]:.3f} {fg_rgb[1]:.3f} {fg_rgb[2]:.3f} RG "
            + " ".join(seg)
            + " S Q\n"
        )
        self._buf.extend(cmd.encode("ascii"))

    def draw_radar_16(
        self,
        cx: float,
        cy: float,
        radius: float,
        codes: list[str],
        scores: list[float],
        benchmark: float = 75.0,
    ) -> None:
        """Desenha o gráfico radar vetorial de 16 eixos diretamente no PDF."""
        n = len(codes)
        if n < 3:
            return
        # Grelha concêntrica (25%, 50%, 75%, 100%)
        for pct in (25, 50, 75, 100):
            rr = radius * (pct / 100.0)
            ring_pts = []
            for i in range(n):
                ang = math.pi / 2.0 - (2.0 * math.pi * i / n)
                ring_pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
            if pct == 100:
                self.polygon(ring_pts, fill_rgb=(0.973, 0.984, 0.992), stroke_rgb=(0.82, 0.86, 0.90), line_w=0.6)
            else:
                self.polygon(ring_pts, stroke_rgb=(0.86, 0.89, 0.92), line_w=0.45)

        # Raios e etiquetas D01-D16
        for i, code in enumerate(codes):
            ang = math.pi / 2.0 - (2.0 * math.pi * i / n)
            ex = cx + radius * math.cos(ang)
            ey = cy + radius * math.sin(ang)
            self.line(cx, cy, ex, ey, stroke_rgb=(0.86, 0.89, 0.92), line_w=0.45)
            lx = cx + (radius + 13.0) * math.cos(ang)
            ly = cy + (radius + 11.0) * math.sin(ang) - 2.5
            self.text_centered(lx, ly, code, size=7.0, bold=True, rgb=(0.22, 0.30, 0.38))

        # Polígono de referência 75% (tracejado âmbar)
        bm_pts = []
        bm_r = radius * (benchmark / 100.0)
        for i in range(n):
            ang = math.pi / 2.0 - (2.0 * math.pi * i / n)
            bm_pts.append((cx + bm_r * math.cos(ang), cy + bm_r * math.sin(ang)))
        self.polygon(bm_pts, stroke_rgb=(0.88, 0.64, 0.02), line_w=0.9, dashed=True)

        # Polígono da candidatura (azul claro preenchido + contorno #008bbe)
        data_pts = []
        for i, sc in enumerate(scores):
            rr = radius * (max(0.0, min(100.0, sc)) / 100.0)
            ang = math.pi / 2.0 - (2.0 * math.pi * i / n)
            data_pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        self.polygon(data_pts, fill_rgb=(0.81, 0.93, 0.98), stroke_rgb=(0.000, 0.545, 0.745), line_w=1.5)
        for px, py in data_pts:
            self.circle(px, py, 2.2, fill_rgb=(0.000, 0.545, 0.745))

    def text(
        self,
        x: float,
        y: float,
        content: str,
        size: float = 10.0,
        bold: bool = False,
        rgb: tuple[float, float, float] = (0.05, 0.08, 0.11),
    ) -> None:
        font = "F2" if bold else "F1"
        self._buf.extend(
            f"BT /{font} {size:.1f} Tf {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg 1 0 0 1 {x:.2f} {y:.2f} Tm (".encode("ascii")
        )
        self._buf.extend(_pdf_escape(content))
        self._buf.extend(b") Tj ET\n")

    def text_centered(
        self,
        cx: float,
        y: float,
        content: str,
        size: float = 10.0,
        bold: bool = False,
        rgb: tuple[float, float, float] = (0.05, 0.08, 0.11),
    ) -> None:
        w = self._approx_width(content, size, bold)
        self.text(cx - w / 2.0, y, content, size=size, bold=bold, rgb=rgb)

    def text_right(
        self,
        rx: float,
        y: float,
        content: str,
        size: float = 10.0,
        bold: bool = False,
        rgb: tuple[float, float, float] = (0.05, 0.08, 0.11),
    ) -> None:
        w = self._approx_width(content, size, bold)
        self.text(rx - w, y, content, size=size, bold=bold, rgb=rgb)

    def section_heading(self, title: str, badge: str | None = None) -> None:
        self.ensure_space(36)
        w_usable = self.PAGE_W - 2 * self.MARGIN
        self.text(self.MARGIN, self.y, title, size=12.0, bold=True, rgb=(0.000, 0.176, 0.275))
        if badge:
            bw = max(78.0, self._approx_width(badge, 8.2, bold=True) + 18.0)
            bx = self.PAGE_W - self.MARGIN - bw
            self.rounded_rect(bx, self.y - 3.5, bw, 16.0, r=8.0, fill_rgb=(0.902, 0.961, 0.984), stroke_rgb=(0.000, 0.545, 0.745), line_w=0.6)
            self.text_centered(bx + bw / 2.0, self.y + 1.5, badge, size=8.2, bold=True, rgb=(0.000, 0.408, 0.580))
        self.y -= 6.5
        self.line(self.MARGIN, self.y, self.MARGIN + 42.0, self.y, stroke_rgb=(0.000, 0.545, 0.745), line_w=2.0)
        self.line(self.MARGIN + 42.0, self.y, self.MARGIN + w_usable, self.y, stroke_rgb=(0.87, 0.90, 0.92), line_w=0.6)
        self.y -= 13.5

    def wrapped_text(
        self,
        x: float,
        content: str,
        width_chars: int = 88,
        size: float = 9.2,
        leading: float = 12.5,
        bold: bool = False,
        rgb: tuple[float, float, float] = (0.13, 0.15, 0.16),
    ) -> None:
        for line in (textwrap.wrap(content, width=width_chars) or [""]):
            self.ensure_space(leading)
            self.text(x, self.y, line, size=size, bold=bold, rgb=rgb)
            self.y -= leading

    def build(self, footer_label: str) -> bytes:
        total_pages = len(self.pages)
        for idx, buf in enumerate(self.pages, start=1):
            buf.extend(
                f"0.6 w 0.87 0.89 0.90 RG {self.MARGIN:.2f} 32.00 m {self.PAGE_W - self.MARGIN:.2f} 32.00 l S\n".encode("ascii")
            )
            buf.extend(f"BT /F1 7.8 Tf 0.42 0.46 0.49 rg 1 0 0 1 {self.MARGIN:.2f} 20.00 Tm (".encode("ascii"))
            buf.extend(_pdf_escape(footer_label))
            buf.extend(b") Tj ET\n")
            pg_txt = f"{idx} / {total_pages}"
            pg_x = self.PAGE_W - self.MARGIN - self._approx_width(pg_txt, 7.8, bold=True)
            buf.extend(f"BT /F2 7.8 Tf 0.00 0.41 0.58 rg 1 0 0 1 {pg_x:.2f} 20.00 Tm (".encode("ascii"))
            buf.extend(_pdf_escape(pg_txt))
            buf.extend(b") Tj ET\n")

        objects: list[bytes] = []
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

        for _, content_id, stream in page_objs:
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


def generate_analysis_pdf(analysis: dict[str, Any], lang: str = "PT") -> bytes:
    """Gera o relatório executivo em PDF A4 vetorial com design alinhado com a interface web RIATOTAI."""
    is_en = lang == "EN"
    res = analysis["result"]
    date_str = str(analysis["created_at"])[:10]
    run_hdr = (
        f"Code: {analysis['code']} | {analysis['company_name']} | {date_str}"
        if is_en
        else f"Código: {analysis['code']} | {analysis['company_name']} | {date_str}"
    )
    pdf = _PDFCanvas(running_header=run_hdr)
    w_usable = pdf.PAGE_W - 2 * pdf.MARGIN

    navy = (0.000, 0.176, 0.275)
    navy_soft = (0.039, 0.255, 0.376)
    primary = (0.000, 0.545, 0.745)
    primary_dark = (0.000, 0.408, 0.580)
    soft = (0.922, 0.969, 0.988)
    surface = (0.980, 0.988, 0.994)
    border = (0.840, 0.875, 0.905)
    ink = (0.051, 0.078, 0.110)
    muted = (0.404, 0.443, 0.482)
    white = (1.0, 1.0, 1.0)
    lvl_colors = {
        "high": (0.098, 0.529, 0.329),
        "mid": (0.880, 0.620, 0.000),
        "low": (0.863, 0.208, 0.271),
    }
    lvl_soft = {
        "high": (0.910, 0.969, 0.937),
        "mid": (0.996, 0.969, 0.878),
        "low": (0.992, 0.925, 0.933),
    }
    lvl_names = {
        "PT": {"high": "ALTO", "mid": "MÉDIO", "low": "BAIXO"},
        "EN": {"high": "HIGH", "mid": "MEDIUM", "low": "LOW"},
    }
    lvl_key = analysis["level_key"]
    lvl_rgb = lvl_colors.get(lvl_key, primary)
    lvl_name = lvl_names["EN" if is_en else "PT"][lvl_key]

    # --- CABEÇALHO HERO (PÁGINA 1) ---
    pdf.rect(0, pdf.PAGE_H - 92, pdf.PAGE_W, 92, fill_rgb=navy)
    pdf.rect(0, pdf.PAGE_H - 96, pdf.PAGE_W, 4, fill_rgb=primary)
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 38, "RIATOTAI", size=22, bold=True, rgb=white)
    sub = (
        "AI Grant Proposal & Tender Analysis Report"
        if is_en
        else "Relatório de Análise IA de Candidatura e Maturidade RIAT"
    )
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 56, sub, size=9.8, rgb=(0.45, 0.81, 0.94))
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 74, "RIAT Optimization Through Artificial Intelligence", size=7.8, rgb=(0.68, 0.84, 0.92))

    # Pill direita com código e data
    pill_w, pill_h = 158.0, 42.0
    pill_x = pdf.PAGE_W - pdf.MARGIN - pill_w
    pill_y = pdf.PAGE_H - 68.0
    pdf.rounded_rect(pill_x, pill_y, pill_w, pill_h, r=8.0, fill_rgb=navy_soft, stroke_rgb=primary, line_w=0.8)
    pdf.text(pill_x + 12, pill_y + 26, f"{'REPORT CODE' if is_en else 'CÓDIGO DO RELATÓRIO'}", size=6.8, bold=True, rgb=(0.56, 0.84, 0.95))
    pdf.text(pill_x + 12, pill_y + 11, f"{analysis['code']}  |  {date_str}", size=9.6, bold=True, rgb=white)
    pdf.y = pdf.PAGE_H - 112.0

    # --- LINHA SUPERIOR EM 2 CARTÕES (SCORE RING + IDENTIFICAÇÃO) ---
    call_sum = res.get("call_summary") or {}
    phase_code = str(analysis.get("submission_phase") or res.get("submission_phase") or "pre").lower()
    phase_lbl = (
        ("Post-Submission (Resubmission)" if is_en else "Pós-Candidatura (Resubmissão)")
        if phase_code == "post"
        else ("Pre-Submission" if is_en else "Pré-Candidatura")
    )
    trl_lvl = int(analysis.get("trl_level") or res.get("trl_level") or 5)
    trl_sum = res.get("trl_summary") or compute_trl_weighted_riat(res.get("riat_dimensions") or [], trl_lvl)
    trl_lbl = f"TRL {trl_lvl} (D01-D08: {trl_sum['w_first8']}% | D09-D16: {trl_sum['w_second8']}%)"
    doc_parts = [d for d in (analysis.get("proposal_filename"), analysis.get("call_filename"), analysis.get("jury_filename"), analysis.get("riat_filename")) if d]
    docs_str = " + ".join(doc_parts) if doc_parts else "N/D"
    engine_lbl = "Gemini API" if analysis.get("ai_mode") == "gemini" else ("Modo Local" if not is_en else "Local Fallback")
    meta_rows = [
        ("Company" if is_en else "Empresa", f"{analysis['company_name']} (NIF {analysis['company_nif']})"),
        ("Phase / TRL" if is_en else "Fase / TRL", f"{phase_lbl}  |  {trl_lbl}"),
        ("Funding Call" if is_en else "Edital / Aviso", str(call_sum.get("call_name") or analysis["call_filename"] or "N/D")),
        ("Authority" if is_en else "Entidade", str(call_sum.get("funding_entity") or "N/D")),
        ("Documents" if is_en else "Documentos", docs_str),
        ("AI Engine" if is_en else "Motor IA", engine_lbl),
    ]
    wrapped_meta = [(k, textwrap.wrap(v, width=48) or ["N/D"]) for k, v in meta_rows]
    meta_content_h = sum(len(lines) * 10.6 + 4.2 for _, lines in wrapped_meta)
    top_h = max(134.0, 38.0 + meta_content_h)
    left_w = 164.0
    gap = 12.0
    right_w = w_usable - left_w - gap
    card_y = pdf.y - top_h

    # Cartão esquerdo: Score Ring + Pill de Nível
    pdf.rounded_rect(pdf.MARGIN, card_y, left_w, top_h, r=9.0, fill_rgb=white, stroke_rgb=border, line_w=0.8)
    ring_cx = pdf.MARGIN + left_w / 2.0
    ring_cy = card_y + (top_h / 2.0) + 13.0
    pdf.arc_ring(ring_cx, ring_cy, 36.0, float(analysis["overall_score"]), stroke_w=6.8, fg_rgb=lvl_rgb)
    pdf.text_centered(ring_cx, ring_cy - 3.0, f"{analysis['overall_score']:.0f}%", size=17.5, bold=True, rgb=ink)
    pdf.text_centered(ring_cx, ring_cy - 15.0, "alignment" if is_en else "alinhamento", size=6.8, rgb=muted)

    badge_txt = f"{'LEVEL' if is_en else 'NÍVEL'}: {lvl_name}"
    badge_w = 112.0
    pdf.rounded_rect(ring_cx - badge_w / 2.0, card_y + 13.0, badge_w, 19.0, r=9.5, fill_rgb=lvl_rgb)
    pdf.text_centered(ring_cx, card_y + 19.2, badge_txt, size=8.5, bold=True, rgb=white)

    # Cartão direito: Identificação da Análise (sem truncar nomes longos)
    rx = pdf.MARGIN + left_w + gap
    pdf.rounded_rect(rx, card_y, right_w, top_h, r=9.0, fill_rgb=white, stroke_rgb=border, line_w=0.8)
    pdf.text(rx + 14, card_y + top_h - 19, "Analysis Identification" if is_en else "Identificação da Análise", size=10.2, bold=True, rgb=navy)
    pdf.line(rx + 14, card_y + top_h - 24, rx + right_w - 14, card_y + top_h - 24, stroke_rgb=border, line_w=0.5)

    my = card_y + top_h - 38.0
    for k, lines in wrapped_meta:
        pdf.text(rx + 14, my, f"{k}:", size=8.2, bold=True, rgb=muted)
        for ln in lines:
            pdf.text(rx + 84, my, ln, size=8.2, rgb=ink)
            my -= 10.6
        my -= 4.2

    pdf.y = card_y - 14.0

    # --- CAIXA DE SÍNTESE EXECUTIVA IA (ESPELHO DA .ai-box DO SITE) ---
    outlook_txt = str(res.get("approval_outlook") or "").strip()
    focus_txt = str(call_sum.get("key_focus") or "").strip()
    out_lines = textwrap.wrap(outlook_txt, width=88) if outlook_txt else []
    foc_lines = textwrap.wrap(focus_txt, width=88) if focus_txt else []
    note_txt = (
        "Automated decision-support analysis. Always verify legal eligibility directly against the official call notice."
        if is_en
        else "Análise automática de suporte à decisão. Valide sempre os critérios legais diretamente no aviso oficial."
    )
    ai_h = 34.0 + (len(out_lines) * 11.8) + (len(foc_lines) * 11.2 + (5.0 if foc_lines else 0.0)) + 16.0
    pdf.ensure_space(ai_h + 8)
    box_y = pdf.y - ai_h
    pdf.rounded_rect(pdf.MARGIN, box_y, w_usable, ai_h, r=9.0, fill_rgb=navy)
    pdf.rounded_rect(pdf.MARGIN, box_y, 5.0, ai_h, r=2.0, fill_rgb=primary)
    cur_y = pdf.y - 18.0
    pdf.text(pdf.MARGIN + 15, cur_y, "RIATOTAI Executive Synthesis" if is_en else "Síntese Executiva RIATOTAI", size=10.5, bold=True, rgb=white)
    cur_y -= 15.0
    for ln in out_lines:
        pdf.text(pdf.MARGIN + 15, cur_y, ln, size=8.8, rgb=(0.91, 0.96, 0.99))
        cur_y -= 11.8
    if foc_lines:
        cur_y -= 3.0
        for ln in foc_lines:
            pdf.text(pdf.MARGIN + 15, cur_y, ln, size=8.4, rgb=(0.74, 0.89, 0.96))
            cur_y -= 11.2
    pdf.text(pdf.MARGIN + 15, box_y + 9.0, note_txt, size=7.4, rgb=(0.56, 0.78, 0.89))
    pdf.y = box_y - 18.0

    # --- SECÇÕES DE AVALIAÇÃO ---
    criteria = res.get("criteria_evaluation") or []
    elig = res.get("eligibility_checks") or []
    riat_dims = res.get("riat_dimensions") or []
    eval_mode = res.get("evaluation_mode") or ("call_and_riat" if criteria else "riat_only")

    def _draw_riat_section(sec_num: int) -> None:
        if not riat_dims:
            return
        riat_avg = sum(float(x.get("score", 0)) for x in riat_dims) / len(riat_dims)
        badge = f"{'RIAT Avg' if is_en else 'Média RIAT'}: {riat_avg:.1f}%"
        sec_title = (
            f"{sec_num}. Evaluation of the 16 RIAT Dimensions"
            if is_en
            else f"{sec_num}. Avaliação das 16 Dimensões RIAT"
        )
        # Mantém cabeçalho + radar + 16 barras juntos num bloco limpo
        pdf.ensure_space(274)
        pdf.section_heading(sec_title, badge=badge)

        panel_h = 236.0
        panel_y = pdf.y - panel_h
        pdf.rounded_rect(pdf.MARGIN, panel_y, w_usable, panel_h, r=9.0, fill_rgb=white, stroke_rgb=border, line_w=0.75)

        lang_key = "EN" if is_en else "PT"
        codes = []
        scores = []
        for item in riat_dims:
            dk = str(item.get("dimension", ""))
            meta = RIAT_DIMENSIONS.get(dk)
            codes.append(meta["code"] if meta else dk[:3])
            scores.append(max(0.0, min(100.0, float(item.get("score", 0)))))

        # Radar vetorial à esquerda
        radar_cx = pdf.MARGIN + 112.0
        radar_cy = panel_y + 124.0
        pdf.draw_radar_16(radar_cx, radar_cy, 80.0, codes, scores, benchmark=75.0)
        # Legenda compacta abaixo do radar
        leg_y = panel_y + 14.0
        pdf.rect(pdf.MARGIN + 22, leg_y + 1, 10, 5, fill_rgb=primary)
        pdf.text(pdf.MARGIN + 36, leg_y, "Proposal" if is_en else "Candidatura", size=7.4, bold=True, rgb=ink)
        pdf.line(pdf.MARGIN + 106, leg_y + 3.5, pdf.MARGIN + 120, leg_y + 3.5, stroke_rgb=(0.88, 0.64, 0.02), line_w=1.1, dashed=True)
        pdf.text(pdf.MARGIN + 124, leg_y, "Ref. 75%", size=7.4, bold=True, rgb=muted)

        # Divisória vertical suave
        div_x = pdf.MARGIN + 224.0
        pdf.line(div_x, panel_y + 12, div_x, panel_y + panel_h - 12, stroke_rgb=border, line_w=0.5)

        # 16 Barras arredondadas à direita
        bar_start_x = div_x + 12.0
        track_x = div_x + 122.0
        track_w = 132.0
        row_y = panel_y + panel_h - 19.0
        for item in riat_dims:
            dk = str(item.get("dimension", ""))
            meta = RIAT_DIMENSIONS.get(dk)
            lbl = f"{meta['code']} {meta['label'][lang_key]}" if meta else dk
            sc = max(0.0, min(100.0, float(item.get("score", 0))))
            bcol = lvl_colors["high"] if sc >= 75 else (lvl_colors["mid"] if sc >= 50 else lvl_colors["low"])
            pdf.text(bar_start_x, row_y, lbl[:22], size=7.6, bold=True, rgb=ink)
            pdf.rounded_rect(track_x, row_y - 0.5, track_w, 6.2, r=3.1, fill_rgb=(0.91, 0.93, 0.95))
            if sc > 1.0:
                pdf.rounded_rect(track_x, row_y - 0.5, max(6.0, track_w * (sc / 100.0)), 6.2, r=3.1, fill_rgb=bcol)
            pdf.text_right(pdf.MARGIN + w_usable - 10.0, row_y, f"{sc:.0f}%", size=7.6, bold=True, rgb=ink)
            row_y -= 13.7

        pdf.y = panel_y - 22.0

    def _draw_riat_details_section(sec_num: int) -> None:
        if not riat_dims:
            return
        lang_key = "EN" if is_en else "PT"

        def _riat_card_metrics(it: dict[str, Any]) -> tuple[list[str], list[str], float]:
            ev_t = str(it.get("evidence", "")).strip()
            gp_t = str(it.get("gap", "")).strip()
            ev_l = textwrap.wrap(f"{'Evidence found:' if is_en else 'Evidência encontrada:'} {ev_t}", width=92) if ev_t else []
            gp_l = textwrap.wrap(f"{'Detected gap:' if is_en else 'Lacuna detetada:'} {gp_t}", width=92) if gp_t else []
            h = 25.0 + len(ev_l) * 10.4 + len(gp_l) * 10.4 + (3.0 if (ev_l and gp_l) else 0.0)
            return ev_l, gp_l, h

        _, _, first_h = _riat_card_metrics(riat_dims[0])
        pdf.ensure_space(first_h + 46.0)
        sub_title = (
            f"{sec_num}. Detailed Evidence and Gaps for the 16 RIAT Dimensions"
            if is_en
            else f"{sec_num}. Evidências e Lacunas Detalhadas das 16 Dimensões RIAT"
        )
        pdf.section_heading(sub_title)

        for item in riat_dims:
            dk = str(item.get("dimension", ""))
            meta = RIAT_DIMENSIONS.get(dk)
            lbl = f"{meta['code']} - {meta['label'][lang_key]}" if meta else dk
            sc = max(0.0, min(100.0, float(item.get("score", 0))))
            bcol = lvl_colors["high"] if sc >= 75 else (lvl_colors["mid"] if sc >= 50 else lvl_colors["low"])
            bg_soft = lvl_soft["high"] if sc >= 75 else (lvl_soft["mid"] if sc >= 50 else lvl_soft["low"])
            ev_lines, gap_lines, dh = _riat_card_metrics(item)
            pdf.ensure_space(dh + 7.0)
            dy_bot = pdf.y - dh
            pdf.rounded_rect(pdf.MARGIN, dy_bot, w_usable, dh, r=6.5, fill_rgb=surface, stroke_rgb=border, line_w=0.55)
            pdf.rounded_rect(pdf.MARGIN, dy_bot, 3.8, dh, r=1.8, fill_rgb=bcol)

            hdr_y = pdf.y - 14.5
            pdf.text(pdf.MARGIN + 12, hdr_y, lbl, size=8.8, bold=True, rgb=navy)
            pill_w_sc = 38.0
            pill_x_sc = pdf.MARGIN + w_usable - pill_w_sc - 8.0
            pdf.rounded_rect(pill_x_sc, hdr_y - 3.2, pill_w_sc, 13.0, r=6.5, fill_rgb=bg_soft, stroke_rgb=bcol, line_w=0.4)
            pdf.text_centered(pill_x_sc + pill_w_sc / 2.0, hdr_y + 0.5, f"{sc:.0f}%", size=7.6, bold=True, rgb=bcol)
            if criteria:
                is_linked = bool(item.get("linked_to_call", False))
                tag_txt = (
                    ("Linked to Call" if is_en else "Relacionada com o Edital")
                    if is_linked
                    else ("Complementary RIAT" if is_en else "RIAT Complementar")
                )
                tag_w = max(84.0, pdf._approx_width(tag_txt, 6.8, bold=True) + 12.0)
                tag_x = pill_x_sc - tag_w - 6.0
                tag_bg = soft if is_linked else (0.93, 0.94, 0.95)
                tag_fg = primary_dark if is_linked else muted
                pdf.rounded_rect(tag_x, hdr_y - 3.2, tag_w, 13.0, r=6.5, fill_rgb=tag_bg)
                pdf.text_centered(tag_x + tag_w / 2.0, hdr_y + 0.6, tag_txt, size=6.8, bold=True, rgb=tag_fg)

            ty = hdr_y - 13.0
            for ln in ev_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.0, rgb=ink)
                ty -= 10.4
            if ev_lines and gap_lines:
                ty -= 2.5
            for ln in gap_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.0, rgb=(0.55, 0.22, 0.25))
                ty -= 10.4
            pdf.y = dy_bot - 7.0
        pdf.y -= 16.0

    sec_idx = 1

    # Caso não existam critérios de edital, mostra aviso e promove as 16 dimensões RIAT para o topo
    if not criteria:
        if eval_mode == "riat_only_no_call_criteria":
            info_msg = (
                "The uploaded funding call does not specify criteria directly related to the 16 Responsible Innovation (RIAT) dimensions. Evaluation was performed exclusively against the 16 RIAT Dimensions."
                if is_en
                else "O edital submetido não apresenta critérios diretamente relacionados com as 16 Dimensões de Inovação Responsável (RIAT). A avaliação foi efetuada com base nas 16 Dimensões RIAT."
            )
        else:
            info_msg = (
                "No funding call was uploaded. Evaluation was performed exclusively against the 16 RIAT Dimensions."
                if is_en
                else "Não foi submetido nenhum edital. A avaliação foi efetuada exclusivamente segundo as 16 Dimensões RIAT."
            )
        info_lines = textwrap.wrap(info_msg, width=90)
        ih = 16.0 + len(info_lines) * 11.5
        pdf.ensure_space(ih + 8)
        iy = pdf.y - ih
        pdf.rounded_rect(pdf.MARGIN, iy, w_usable, ih, r=7.0, fill_rgb=soft, stroke_rgb=primary, line_w=0.6)
        cy = pdf.y - 14.0
        for ln in info_lines:
            pdf.text(pdf.MARGIN + 12, cy, ln, size=8.5, bold=True, rgb=primary_dark)
            cy -= 11.5
        pdf.y = iy - 28.0

        _draw_riat_section(sec_idx)
        sec_idx += 1
    else:
        # Critérios Oficiais do Edital em cartões limpos (sem truncar nomes)
        def _crit_card_metrics(it: dict[str, Any]) -> tuple[list[str], list[str], list[str], list[str], float]:
            w_t = f" ({it['weight']})" if it.get("weight") and it.get("weight") != "N/D" else ""
            cn_l = textwrap.wrap(f"{it.get('criterion', '')}{w_t}", width=48) or [""]
            rel_keys = it.get("related_riat_dimensions") or []
            lang_k = "EN" if is_en else "PT"
            rel_names = [
                f"{RIAT_DIMENSIONS[rk]['code']} {RIAT_DIMENSIONS[rk]['label'][lang_k]}"
                for rk in rel_keys if rk in RIAT_DIMENSIONS
            ]
            rel_l = textwrap.wrap(
                f"{'Related RIAT dimensions:' if is_en else 'Dimensões RIAT associadas:'} {', '.join(rel_names)}",
                width=92,
            ) if rel_names else []
            ev_t = str(it.get("evidence", "")).strip()
            gp_t = str(it.get("gap", "")).strip()
            ev_l = textwrap.wrap(f"{'Evidence found:' if is_en else 'Evidência encontrada:'} {ev_t}", width=92) if ev_t else []
            gp_l = textwrap.wrap(f"{'Detected gap:' if is_en else 'Lacuna detetada:'} {gp_t}", width=92) if gp_t else []
            h = (
                18.0
                + len(cn_l) * 11.5
                + len(rel_l) * 10.4
                + len(ev_l) * 10.6
                + len(gp_l) * 10.6
                + (5.0 if (rel_l or ev_l or gp_l) else 0.0)
                + (2.5 if (ev_l and gp_l) else 0.0)
            )
            return cn_l, rel_l, ev_l, gp_l, h

        _, _, _, _, first_ch = _crit_card_metrics(criteria[0])
        if len(criteria) >= 3:
            pdf.ensure_space(190.0)
        else:
            pdf.ensure_space(first_ch + 46.0)
        pdf.section_heading(
            f"{sec_idx}. Call Criteria Related to Responsible Innovation (RIAT)"
            if is_en
            else f"{sec_idx}. Critérios do Edital Relacionados com Inovação Responsável (RIAT)"
        )
        sec_idx += 1

        if len(criteria) >= 3:
            # Gráfico radar vetorial dos critérios do edital (espelho do gráfico do site)
            c_codes = [f"C{i}" for i in range(1, len(criteria) + 1)]
            c_scores = [max(0.0, min(100.0, float(c.get("score", 0)))) for c in criteria]
            c_panel_h = max(148.0, 24.0 + len(criteria) * 16.0)
            c_panel_y = pdf.y - c_panel_h
            pdf.rounded_rect(pdf.MARGIN, c_panel_y, w_usable, c_panel_h, r=8.0, fill_rgb=white, stroke_rgb=border, line_w=0.65)
            pdf.draw_radar_16(pdf.MARGIN + 92.0, c_panel_y + c_panel_h / 2.0, 52.0, c_codes, c_scores, benchmark=75.0)
            div_cx = pdf.MARGIN + 184.0
            pdf.line(div_cx, c_panel_y + 12.0, div_cx, c_panel_y + c_panel_h - 12.0, stroke_rgb=border, line_w=0.5)
            ly_c = c_panel_y + c_panel_h - 20.0
            for idx_c, item_c in enumerate(criteria, start=1):
                sc_c = max(0.0, min(100.0, float(item_c.get("score", 0))))
                bcol_c = lvl_colors["high"] if sc_c >= 75 else (lvl_colors["mid"] if sc_c >= 50 else lvl_colors["low"])
                w_c = f" ({item_c['weight']})" if item_c.get("weight") and item_c.get("weight") != "N/D" else ""
                lbl_c = f"C{idx_c}: {item_c.get('criterion', '')}{w_c}"
                pdf.text(div_cx + 12.0, ly_c, lbl_c[:52], size=8.0, bold=True, rgb=ink)
                pdf.text_right(pdf.MARGIN + w_usable - 12.0, ly_c, f"{sc_c:.0f}%", size=8.0, bold=True, rgb=bcol_c)
                ly_c -= 16.0
            pdf.y = c_panel_y - 12.0

        for item in criteria:
            sc = max(0.0, min(100.0, float(item.get("score", 0))))
            bcol = lvl_colors["high"] if sc >= 75 else (lvl_colors["mid"] if sc >= 50 else lvl_colors["low"])
            cn_lines, rel_lines, ev_lines, gap_lines, ch = _crit_card_metrics(item)
            pdf.ensure_space(ch + 8)
            cy_bot = pdf.y - ch
            pdf.rounded_rect(pdf.MARGIN, cy_bot, w_usable, ch, r=7.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, cy_bot, 4.0, ch, r=2.0, fill_rgb=bcol)

            top_line_y = pdf.y - 15.0
            bar_x = pdf.MARGIN + 282.0
            bar_w = 178.0
            pdf.rounded_rect(bar_x, top_line_y - 0.5, bar_w, 7.5, r=3.7, fill_rgb=(0.89, 0.92, 0.94))
            if sc > 1.0:
                pdf.rounded_rect(bar_x, top_line_y - 0.5, max(7.0, bar_w * (sc / 100.0)), 7.5, r=3.7, fill_rgb=bcol)
            pdf.text_right(pdf.MARGIN + w_usable - 10.0, top_line_y, f"{sc:.0f}%", size=9.2, bold=True, rgb=bcol)

            ty = top_line_y
            for ln in cn_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=9.0, bold=True, rgb=ink)
                ty -= 11.5
            ty -= 3.5
            for ln in rel_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.0, bold=True, rgb=primary_dark)
                ty -= 10.4
            for ln in ev_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, rgb=muted)
                ty -= 10.6
            if ev_lines and gap_lines:
                ty -= 2.5
            for ln in gap_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, rgb=(0.55, 0.22, 0.25))
                ty -= 10.6
            pdf.y = cy_bot - 8.0
        pdf.y -= 18.0

        _draw_riat_section(sec_idx)
        sec_idx += 1

    # --- REQUISITOS OBRIGATÓRIOS DE INOVAÇÃO RESPONSÁVEL NO EDITAL (SE EXISTIREM) ---
    if elig:
        first_e = elig[0]
        f_req_l = textwrap.wrap(str(first_e.get("requirement", "")), width=74) or [""]
        f_note_l = textwrap.wrap(str(first_e.get("note", "")), width=76) if first_e.get("note") else []
        first_eh = 16.0 + len(f_req_l) * 10.8 + len(f_note_l) * 10.2
        pdf.ensure_space(first_eh + 46.0)
        pdf.section_heading(
            f"{sec_idx}. Mandatory Responsible Innovation Requirements in the Call"
            if is_en
            else f"{sec_idx}. Requisitos Obrigatórios de Inovação Responsável no Edital"
        )
        sec_idx += 1
        st_map = {
            "cumprido": ("COMPLIANT" if is_en else "CUMPRIDO", lvl_colors["high"], lvl_soft["high"]),
            "parcial": ("PARTIAL" if is_en else "PARCIAL", lvl_colors["mid"], lvl_soft["mid"]),
            "em_falta": ("MISSING" if is_en else "EM FALTA", lvl_colors["low"], lvl_soft["low"]),
        }
        for e in elig:
            st_raw = str(e.get("status", "parcial")).lower()
            st_lbl, st_fg, st_bg = st_map.get(st_raw, st_map["parcial"])
            req_lines = textwrap.wrap(str(e.get("requirement", "")), width=74) or [""]
            note_txt_e = str(e.get("note", "")).strip()
            note_lines = textwrap.wrap(note_txt_e, width=76) if note_txt_e else []
            eh = 16.0 + len(req_lines) * 10.8 + len(note_lines) * 10.2 + (2.0 if note_lines else 0.0)
            pdf.ensure_space(eh + 7)
            ey_bot = pdf.y - eh
            pdf.rounded_rect(pdf.MARGIN, ey_bot, w_usable, eh, r=6.0, fill_rgb=white, stroke_rgb=border, line_w=0.55)
            pdf.rounded_rect(pdf.MARGIN + 8, pdf.y - 18.0, 62.0, 13.0, r=6.5, fill_rgb=st_bg, stroke_rgb=st_fg, line_w=0.4)
            pdf.text_centered(pdf.MARGIN + 39.0, pdf.y - 14.3, st_lbl, size=6.8, bold=True, rgb=st_fg)
            ny = pdf.y - 14.3
            for ln in req_lines:
                pdf.text(pdf.MARGIN + 78, ny, ln, size=8.5, bold=True, rgb=ink)
                ny -= 10.8
            if note_lines:
                ny -= 1.5
            for ln in note_lines:
                pdf.text(pdf.MARGIN + 78, ny, ln, size=7.9, rgb=muted)
                ny -= 10.2
            pdf.y = ey_bot - 7.0
        pdf.y -= 18.0

    # --- ANÁLISE DO RELATÓRIO DE AVALIAÇÃO DO JÚRI (PÓS-CANDIDATURA, SE FORNECIDO) ---
    jury_items = res.get("jury_feedback_analysis") or []
    if jury_items:
        pdf.ensure_space(86.0)
        pdf.section_heading(
            f"{sec_idx}. Jury Evaluation Report Analysis (Resubmission)"
            if is_en
            else f"{sec_idx}. Análise do Relatório de Avaliação do Júri (Resubmissão)"
        )
        sec_idx += 1
        lang_key_j = "EN" if is_en else "PT"
        for ji in jury_items:
            crit_l = textwrap.wrap(
                f"{'Jury point:' if is_en else 'Crítica do júri:'} {str(ji.get('jury_point', ''))}",
                width=92,
            )
            dims_j = ji.get("related_riat_dimensions") or []
            dims_lbl_j = ", ".join(
                f"{RIAT_DIMENSIONS[d]['code']} {RIAT_DIMENSIONS[d]['label'][lang_key_j]}"
                for d in dims_j if d in RIAT_DIMENSIONS
            )
            dims_l = textwrap.wrap(
                f"{'Linked RIAT:' if is_en else 'Dimensões RIAT:'} {dims_lbl_j}",
                width=92,
            ) if dims_lbl_j else []
            rc_l = textwrap.wrap(
                f"{'Root cause:' if is_en else 'Causa raiz:'} {str(ji.get('root_cause', ''))}",
                width=92,
            ) if ji.get("root_cause") else []
            act_l = textwrap.wrap(
                f"{'Resubmission action:' if is_en else 'Ação para resubmissão:'} {str(ji.get('resubmission_action', ''))}",
                width=92,
            ) if ji.get("resubmission_action") else []
            jh = 18.0 + (len(crit_l) + len(dims_l) + len(rc_l) + len(act_l)) * 10.6 + 6.0
            pdf.ensure_space(jh + 8.0)
            jy_bot = pdf.y - jh
            pdf.rounded_rect(pdf.MARGIN, jy_bot, w_usable, jh, r=7.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, jy_bot, 4.0, jh, r=2.0, fill_rgb=primary_dark)
            jy = pdf.y - 14.0
            for ln in crit_l:
                pdf.text(pdf.MARGIN + 12, jy, ln, size=8.6, bold=True, rgb=ink)
                jy -= 10.8
            for ln in dims_l:
                pdf.text(pdf.MARGIN + 12, jy, ln, size=7.9, bold=True, rgb=primary_dark)
                jy -= 10.4
            for ln in rc_l:
                pdf.text(pdf.MARGIN + 12, jy, ln, size=8.1, rgb=muted)
                jy -= 10.4
            for ln in act_l:
                pdf.text(pdf.MARGIN + 12, jy, ln, size=8.2, bold=True, rgb=(0.07, 0.36, 0.22))
                jy -= 10.6
            pdf.y = jy_bot - 7.0
        pdf.y -= 14.0

    # --- PONTOS FORTES E FRAGILIDADES/RISCOS EM INOVAÇÃO RESPONSÁVEL (DIAGNÓSTICO ANTES DO PLANO DE AÇÃO) ---
    strengths = res.get("strengths") or []
    risks = res.get("risks") or []
    if strengths or risks:
        col_gap = 12.0
        col_w = (w_usable - col_gap) / 2.0
        s_wrapped = [textwrap.wrap(f"+ {s}", width=42) for s in strengths]
        r_wrapped = [textwrap.wrap(f"- {r}", width=42) for r in risks]
        s_h = 32.0 + sum(len(lines) * 10.8 + 4.5 for lines in s_wrapped)
        r_h = 32.0 + sum(len(lines) * 10.8 + 4.5 for lines in r_wrapped)
        box_h = max(68.0, s_h, r_h)

        if box_h <= 560.0:
            pdf.ensure_space(box_h + 46.0)
            pdf.section_heading(
                f"{sec_idx}. Responsible Innovation Strengths & Weaknesses"
                if is_en
                else f"{sec_idx}. Pontos Fortes e Fragilidades em Inovação Responsável"
            )
            by_bot = pdf.y - box_h

            pdf.rounded_rect(pdf.MARGIN, by_bot, col_w, box_h, r=8.0, fill_rgb=lvl_soft["high"], stroke_rgb=lvl_colors["high"], line_w=0.6)
            pdf.text(pdf.MARGIN + 12, pdf.y - 17, "Responsible Innovation Strengths" if is_en else "Pontos Fortes em Inovação Responsável", size=9.0, bold=True, rgb=lvl_colors["high"])
            sy = pdf.y - 32.0
            for lines in s_wrapped:
                for ln in lines:
                    pdf.text(pdf.MARGIN + 12, sy, ln, size=8.2, rgb=ink)
                    sy -= 10.8
                sy -= 4.5

            rx2 = pdf.MARGIN + col_w + col_gap
            pdf.rounded_rect(rx2, by_bot, col_w, box_h, r=8.0, fill_rgb=lvl_soft["low"], stroke_rgb=lvl_colors["low"], line_w=0.6)
            pdf.text(rx2 + 12, pdf.y - 17, "Responsible Innovation Weaknesses & Risks" if is_en else "Fragilidades e Riscos em Inovação Responsável", size=8.6, bold=True, rgb=lvl_colors["low"])
            ry2 = pdf.y - 32.0
            for lines in r_wrapped:
                for ln in lines:
                    pdf.text(rx2 + 12, ry2, ln, size=8.2, rgb=ink)
                    ry2 -= 10.8
                ry2 -= 4.5
            pdf.y = by_bot - 22.0
        else:
            pdf.ensure_space(90.0)
            pdf.section_heading(
                f"{sec_idx}. Responsible Innovation Strengths & Weaknesses"
                if is_en
                else f"{sec_idx}. Pontos Fortes e Fragilidades em Inovação Responsável"
            )
            for title_blk, items_blk, fg_blk, bg_blk, prefix in (
                ("Responsible Innovation Strengths" if is_en else "Pontos Fortes em Inovação Responsável", strengths, lvl_colors["high"], lvl_soft["high"], "+ "),
                ("Responsible Innovation Weaknesses & Risks" if is_en else "Fragilidades e Riscos em Inovação Responsável", risks, lvl_colors["low"], lvl_soft["low"], "- "),
            ):
                if not items_blk:
                    continue
                pdf.ensure_space(36.0)
                pdf.text(pdf.MARGIN, pdf.y, title_blk, size=9.6, bold=True, rgb=fg_blk)
                pdf.y -= 14.0
                for it_txt in items_blk:
                    w_lines = textwrap.wrap(f"{prefix}{it_txt}", width=90) or [""]
                    ih_item = 12.0 + len(w_lines) * 10.8
                    pdf.ensure_space(ih_item + 6)
                    iy_b = pdf.y - ih_item
                    pdf.rounded_rect(pdf.MARGIN, iy_b, w_usable, ih_item, r=6.0, fill_rgb=bg_blk, stroke_rgb=fg_blk, line_w=0.5)
                    ty_b = pdf.y - 12.5
                    for ln in w_lines:
                        pdf.text(pdf.MARGIN + 10, ty_b, ln, size=8.2, rgb=ink)
                        ty_b -= 10.8
                    pdf.y = iy_b - 6.0
                pdf.y -= 12.0
        sec_idx += 1

    # --- PLANO DE MELHORIA PRIORITÁRIO (PRESCRIÇÃO APÓS DIAGNÓSTICO) ---
    recs = res.get("recommendations") or []
    if recs:
        def _rec_card_metrics(rc: dict[str, Any]) -> tuple[list[str], list[str], list[str], list[str], float]:
            crit_l = textwrap.wrap(str(rc.get("criterion", "") or "Geral"), width=74) or [""]
            sec_t = str(rc.get("section", "")).strip()
            iss_t = str(rc.get("issue", "")).strip()
            sug_t = str(rc.get("suggestion", "")).strip()
            sec_l = textwrap.wrap(f"{'Project area / objective:' if is_en else 'Área / objetivo do projeto:'} {sec_t}", width=90) if sec_t else []
            iss_l = textwrap.wrap(f"{'Identified gap:' if is_en else 'Lacuna identificada:'} {iss_t}", width=90) if iss_t else []
            sug_l = textwrap.wrap(f"{'Concrete improvement suggestion:' if is_en else 'Sugestão concreta de melhoria:'} {sug_t}", width=90) if sug_t else []
            h = (
                20.0
                + len(crit_l) * 11.2
                + len(sec_l) * 10.6
                + len(iss_l) * 10.8
                + len(sug_l) * 10.8
                + (2.5 if sec_l else 0.0)
                + (2.5 if (iss_l and sug_l) else 0.0)
            )
            return crit_l, sec_l, iss_l, sug_l, h

        _, _, _, _, first_rh = _rec_card_metrics(recs[0])
        pdf.ensure_space(first_rh + 46.0)
        pdf.section_heading(
            f"{sec_idx}. Priority Improvement Plan"
            if is_en
            else f"{sec_idx}. Plano de Melhoria Prioritário"
        )
        sec_idx += 1
        prio_styles = {
            "alta": ("HIGH" if is_en else "ALTA", lvl_colors["low"], lvl_soft["low"]),
            "media": ("MEDIUM" if is_en else "MÉDIA", lvl_colors["mid"], lvl_soft["mid"]),
            "baixa": ("LOW" if is_en else "BAIXA", primary, soft),
        }
        for rec in recs:
            pr = str(rec.get("priority", "media")).lower()
            pr_lbl, pr_fg, pr_bg = prio_styles.get(pr, prio_styles["media"])
            crit_lines, sec_lines, iss_lines, sug_lines, rh = _rec_card_metrics(rec)
            pdf.ensure_space(rh + 8)
            ry_bot = pdf.y - rh
            pdf.rounded_rect(pdf.MARGIN, ry_bot, w_usable, rh, r=7.0, fill_rgb=white, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, ry_bot, 4.0, rh, r=2.0, fill_rgb=pr_fg)

            pdf.rounded_rect(pdf.MARGIN + 11, pdf.y - 18.0, 48.0, 13.0, r=6.5, fill_rgb=pr_bg)
            pdf.text_centered(pdf.MARGIN + 35.0, pdf.y - 14.2, pr_lbl, size=7.0, bold=True, rgb=pr_fg)

            ry_t = pdf.y - 14.5
            for ln in crit_lines:
                pdf.text(pdf.MARGIN + 66, ry_t, ln, size=9.0, bold=True, rgb=navy)
                ry_t -= 11.2
            ry_t -= 3.0
            for ln in sec_lines:
                pdf.text(pdf.MARGIN + 12, ry_t, ln, size=8.1, bold=True, rgb=muted)
                ry_t -= 10.6
            if sec_lines:
                ry_t -= 2.0
            for ln in iss_lines:
                pdf.text(pdf.MARGIN + 12, ry_t, ln, size=8.2, rgb=ink)
                ry_t -= 10.8
            if iss_lines and sug_lines:
                ry_t -= 2.5
            for ln in sug_lines:
                pdf.text(pdf.MARGIN + 12, ry_t, ln, size=8.2, rgb=primary_dark)
                ry_t -= 10.8
            pdf.y = ry_bot - 8.0
        pdf.y -= 20.0

    # --- DETALHE DAS 16 DIMENSÕES RIAT (APÓS DIAGNÓSTICO E PLANO DE MELHORIA) ---
    _draw_riat_details_section(sec_idx)

    # --- BLOCO FINAL DE CONSULTORIA RIATOTAI (CTA COMERCIAL + CONTACTOS) ---
    gold = (0.769, 0.573, 0.145)
    cta_title = (
        "Want to maximize your approval odds? Hire RIATOTAI Consulting"
        if is_en
        else "Quer maximizar a probabilidade de aprovação? Contrate a Consultoria RIATOTAI"
    )
    cta_desc = (
        "Upgrade this diagnostic to our exhaustive Premium Consulting Dossier: deep dimension-by-dimension "
        "rewrite blueprint with ready-to-insert proposal text, TRL strategic diagnosis, phased action roadmap, "
        "and specialist review to strengthen your submission."
        if is_en
        else "Evolua este diagnóstico para o Dossier Premium de Consultoria RIATOTAI: análise exaustiva por "
        "dimensão com parágrafos prontos a inserir na candidatura, diagnóstico estratégico TRL, roteiro "
        "faseado de execução e acompanhamento especializado para reforçar a aprovação."
    )
    cta_btn = "REQUEST PREMIUM CONSULTING" if is_en else "CONTRATAR CONSULTORIA PREMIUM"
    cta_contact = (
        f"Phone: {COMPANY_PHONE}   |   Email: {COMPANY_EMAIL}   |   Ref.: {analysis['code']}"
        if is_en
        else f"Telefone: {COMPANY_PHONE}   |   Email: {COMPANY_EMAIL}   |   Ref.: {analysis['code']}"
    )
    desc_lines = textwrap.wrap(cta_desc, width=92)
    cta_h = 68.0 + len(desc_lines) * 11.0
    pdf.ensure_space(cta_h + 16.0)
    cta_y = pdf.y - cta_h
    pdf.rounded_rect(pdf.MARGIN, cta_y, w_usable, cta_h, r=9.0, fill_rgb=navy, stroke_rgb=gold, line_w=1.2)
    pdf.rounded_rect(pdf.MARGIN, cta_y + cta_h - 4.0, w_usable, 4.0, r=2.0, fill_rgb=gold)
    pdf.text(pdf.MARGIN + 16.0, cta_y + cta_h - 21.0, cta_title, size=10.4, bold=True, rgb=white)
    dy_cta = cta_y + cta_h - 35.5
    for ln in desc_lines:
        pdf.text(pdf.MARGIN + 16.0, dy_cta, ln, size=8.2, rgb=(0.82, 0.90, 0.96))
        dy_cta -= 11.0
    btn_w = 186.0
    pdf.rounded_rect(pdf.MARGIN + 16.0, cta_y + 11.0, btn_w, 19.0, r=9.5, fill_rgb=gold)
    pdf.text_centered(pdf.MARGIN + 16.0 + btn_w / 2.0, cta_y + 17.5, cta_btn, size=7.8, bold=True, rgb=navy)
    pdf.text(pdf.MARGIN + 16.0 + btn_w + 14.0, cta_y + 17.5, cta_contact, size=8.0, bold=True, rgb=(0.95, 0.86, 0.62))
    pdf.y = cta_y - 10.0

    return pdf.build(f"RIATOTAI  |  Tel.: {COMPANY_PHONE}  |  {COMPANY_EMAIL}")


# --- AUDITORIA TÉCNICA ("NOS BASTIDORES") PARA MODO ADMINISTRADOR ---
def build_admin_audit_report(analysis: dict[str, Any], lang: str = "PT") -> dict[str, Any]:
    """Constrói o relatório técnico explicativo ('nos bastidores') para qualquer análise gravada."""
    is_en = lang == "EN"
    lang_key = "EN" if is_en else "PT"
    res = analysis.get("result") or {}
    trace = res.get("audit_trace") or {}
    doc_val = res.get("document_validation") or {}
    criteria = res.get("criteria_evaluation") or []
    elig = res.get("eligibility_checks") or []
    riat_dims = res.get("riat_dimensions") or []
    recs = res.get("recommendations") or []
    eval_mode = res.get("evaluation_mode") or ("call_and_riat" if criteria else "riat_only")

    riat_scores = [float(d.get("score", 0.0)) for d in riat_dims]
    riat_avg = round(sum(riat_scores) / len(riat_scores), 1) if riat_scores else 0.0
    crit_scores = [float(c.get("score", 0.0)) for c in criteria]
    crit_avg = round(sum(crit_scores) / len(crit_scores), 1) if crit_scores else None

    high_cnt = sum(1 for s in riat_scores if s >= 75.0)
    mid_cnt = sum(1 for s in riat_scores if 50.0 <= s < 75.0)
    low_cnt = sum(1 for s in riat_scores if s < 50.0)

    linked_dims = [d for d in riat_dims if d.get("linked_to_call")]
    comp_dims = [d for d in riat_dims if not d.get("linked_to_call")]

    def _dim_label(dk: str) -> str:
        m = RIAT_DIMENSIONS.get(dk)
        return f"{m['code']} {m['label'][lang_key]}" if m else dk

    sorted_dims = sorted(riat_dims, key=lambda x: float(x.get("score", 0.0)))
    weakest = [(_dim_label(str(d.get("dimension", ""))), float(d.get("score", 0.0))) for d in sorted_dims[:3]]
    strongest = [(_dim_label(str(d.get("dimension", ""))), float(d.get("score", 0.0))) for d in reversed(sorted_dims[-3:])]

    mode_explanations = {
        "PT": {
            "call_and_riat": (
                "Foi submetido um Edital com critérios relacionados com a Inovação Responsável (RIAT). "
                "O motor avaliou primeiro esses critérios do edital (mapeando-os às dimensões RIAT correspondentes) "
                "e completou a análise com as restantes dimensões das 16 Dimensões RIAT."
            ),
            "riat_only_no_call_criteria": (
                "Foi submetido um Edital, mas não foram identificados critérios diretamente relacionados com "
                "as 16 Dimensões de Inovação Responsável (RIAT). Por esse motivo, a avaliação incidiu "
                "exclusivamente sobre as 16 Dimensões RIAT."
            ),
            "riat_only": (
                "Não foi submetido nenhum Edital. A análise avaliou a candidatura exclusivamente "
                "segundo as 16 Dimensões de Inovação Responsável (RIAT)."
            ),
        },
        "EN": {
            "call_and_riat": (
                "A Funding Call was uploaded containing criteria related to Responsible Innovation (RIAT). "
                "The engine first evaluated those RIAT-related call criteria (mapping them to their corresponding RIAT dimensions) "
                "and then completed the evaluation across the remaining RIAT dimensions."
            ),
            "riat_only_no_call_criteria": (
                "A Funding Call was uploaded, but no criteria directly related to the 16 Responsible Innovation (RIAT) "
                "dimensions were found. Therefore, evaluation was performed exclusively against the 16 RIAT Dimensions."
            ),
            "riat_only": (
                "No Funding Call was uploaded. The proposal was evaluated exclusively against the 16 Responsible Innovation (RIAT) Dimensions."
            ),
        },
    }

    has_trace = bool(trace)
    model_used = str(
        trace.get("model_used")
        or ("Gemini API (registo anterior ao audit_trace)" if analysis.get("ai_mode") == "gemini" else "local-heuristic-rules")
    )
    elapsed = trace.get("elapsed_seconds")
    temp = trace.get("temperature")

    steps = [
        {
            "step": "Passo 0 — Validação Automática de Documentos" if not is_en else "Step 0 — Automatic Document Validation",
            "detail": (
                (
                    f"Candidatura validada: {doc_val.get('detected_proposal_type') or analysis.get('proposal_filename') or 'N/D'}. "
                    + (
                        f"Edital validado: {doc_val.get('detected_call_type') or analysis.get('call_filename')}."
                        if analysis.get("call_filename")
                        else "Nenhum edital carregado (modo opcional)."
                    )
                )
                if not is_en
                else (
                    f"Validated proposal: {doc_val.get('detected_proposal_type') or analysis.get('proposal_filename') or 'N/D'}. "
                    + (
                        f"Validated call: {doc_val.get('detected_call_type') or analysis.get('call_filename')}."
                        if analysis.get("call_filename")
                        else "No funding call uploaded (optional mode)."
                    )
                )
            ),
        },
        {
            "step": "Passo 1 — Filtragem por Inovação Responsável (RIAT)" if not is_en else "Step 1 — Responsible Innovation (RIAT) Filtering",
            "detail": mode_explanations[lang_key].get(eval_mode, mode_explanations[lang_key]["riat_only"]),
        },
        {
            "step": "Passo 2 — Mapeamento e Cobertura das 16 Dimensões RIAT" if not is_en else "Step 2 — 16 RIAT Dimensions Mapping & Coverage",
            "detail": (
                f"Foram retidos {len(criteria)} critério(s) do edital e {len(elig)} requisito(s) de elegibilidade. "
                f"Nas 16 dimensões RIAT canónicas (D01-D16): {len(linked_dims)} ligada(s) diretamente ao edital e "
                f"{len(comp_dims)} dimensão(ões) complementar(es) avaliadas para garantir cobertura total."
                if not is_en
                else f"Retained {len(criteria)} call criterion/criteria and {len(elig)} eligibility check(s). "
                     f"Across the 16 canonical RIAT dimensions (D01-D16): {len(linked_dims)} directly linked to the call and "
                     f"{len(comp_dims)} complementary dimension(s) evaluated for full coverage."
            ),
        },
        {
            "step": "Passo 3 — Cálculo de Pontuação, Nível e Recomendações" if not is_en else "Step 3 — Scoring, Classification & Recommendations",
            "detail": (
                f"Pontuação global atribuída: {analysis['overall_score']:.1f}% (Média aritmética RIAT: {riat_avg:.1f}%"
                + (f"; Média dos critérios do edital: {crit_avg:.1f}%" if crit_avg is not None else "")
                + f"). Regra de classificação SQL: >=75% ALTO, 50-74.9% MÉDIO, <50% BAIXO -> Nível '{analysis['level_key'].upper()}'. "
                f"Foram geradas {len(recs)} recomendação(ões) prioritária(s) focadas nas principais lacunas detetadas."
                if not is_en
                else f"Assigned overall score: {analysis['overall_score']:.1f}% (RIAT arithmetic mean: {riat_avg:.1f}%"
                     + (f"; Call criteria mean: {crit_avg:.1f}%" if crit_avg is not None else "")
                     + f"). SQL classification rule: >=75% HIGH, 50-74.9% MEDIUM, <50% LOW -> Level '{analysis['level_key'].upper()}'. "
                     f"Generated {len(recs)} priority recommendation(s) targeting the weakest dimensions/criteria."
            ),
        },
    ]

    return {
        "code": analysis["code"],
        "company_name": analysis["company_name"],
        "company_nif": analysis["company_nif"],
        "title": analysis["title"],
        "created_at": str(analysis["created_at"])[:19].replace("T", " "),
        "ai_mode": analysis.get("ai_mode", "gemini"),
        "model_used": model_used,
        "elapsed_seconds": elapsed,
        "temperature": temp,
        "has_trace": has_trace,
        "evaluation_mode": eval_mode,
        "overall_score": float(analysis["overall_score"]),
        "riat_avg": riat_avg,
        "criteria_avg": crit_avg,
        "criteria_count": len(criteria),
        "eligibility_count": len(elig),
        "linked_riat_count": len(linked_dims),
        "complementary_riat_count": len(comp_dims),
        "distribution": {"high": high_cnt, "mid": mid_cnt, "low": low_cnt},
        "strongest_dims": strongest,
        "weakest_dims": weakest,
        "input_documents": trace.get("input_documents") or [],
        "prompt_instructions": str(trace.get("prompt_instructions") or ""),
        "fallback_reason": str(trace.get("fallback_reason") or ""),
        "steps": steps,
    }


def generate_admin_audit_pdf(analysis: dict[str, Any], lang: str = "PT") -> bytes:
    """Gera o Relatório Técnico de Auditoria IA ('Nos Bastidores') em PDF A4 para o Modo Administrador."""
    is_en = lang == "EN"
    audit = build_admin_audit_report(analysis, lang=lang)
    date_str = str(analysis["created_at"])[:10]
    run_hdr = (
        f"ADMIN AUDIT | Code: {audit['code']} | {audit['company_name']} | {date_str}"
        if is_en
        else f"AUDITORIA ADMIN | Código: {audit['code']} | {audit['company_name']} | {date_str}"
    )
    pdf = _PDFCanvas(running_header=run_hdr)
    w_usable = pdf.PAGE_W - 2 * pdf.MARGIN

    navy = (0.000, 0.176, 0.275)
    navy_soft = (0.039, 0.255, 0.376)
    primary = (0.000, 0.545, 0.745)
    primary_dark = (0.000, 0.408, 0.580)
    soft = (0.922, 0.969, 0.988)
    surface = (0.980, 0.988, 0.994)
    border = (0.840, 0.875, 0.905)
    ink = (0.051, 0.078, 0.110)
    muted = (0.404, 0.443, 0.482)
    white = (1.0, 1.0, 1.0)
    green = (0.098, 0.529, 0.329)
    amber = (0.880, 0.620, 0.000)
    red = (0.863, 0.208, 0.271)

    # Cabeçalho Hero Admin
    pdf.rect(0, pdf.PAGE_H - 92, pdf.PAGE_W, 92, fill_rgb=navy)
    pdf.rect(0, pdf.PAGE_H - 96, pdf.PAGE_W, 4, fill_rgb=amber)
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 36, "RIATOTAI — ADMIN AUDIT", size=19, bold=True, rgb=white)
    pdf.text(
        pdf.MARGIN,
        pdf.PAGE_H - 55,
        "Technical Behind-the-Scenes AI Analysis Explanation" if is_en else "Relatório Técnico de Auditoria IA — Explicação dos Bastidores",
        size=9.6,
        rgb=(0.98, 0.85, 0.48),
    )
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 73, f"{audit['company_name']} (NIF {audit['company_nif']}) — {audit['title'][:58]}", size=8.0, rgb=(0.75, 0.89, 0.95))

    pill_w, pill_h = 152.0, 40.0
    pill_x = pdf.PAGE_W - pdf.MARGIN - pill_w
    pill_y = pdf.PAGE_H - 66.0
    pdf.rounded_rect(pill_x, pill_y, pill_w, pill_h, r=8.0, fill_rgb=navy_soft, stroke_rgb=amber, line_w=0.8)
    pdf.text(pill_x + 12, pill_y + 24, "SIMULATION CODE" if is_en else "CÓDIGO DA SIMULAÇÃO", size=6.6, bold=True, rgb=(0.98, 0.85, 0.48))
    pdf.text(pill_x + 12, pill_y + 10, f"{audit['code']}  |  {date_str}", size=9.4, bold=True, rgb=white)
    pdf.y = pdf.PAGE_H - 114.0

    # 1. Parâmetros Técnicos de Execução
    pdf.section_heading("1. Execution Parameters & Telemetry" if is_en else "1. Parâmetros Técnicos de Execução e Telemetria")
    elapsed_str = f"{audit['elapsed_seconds']:.2f}s" if audit["elapsed_seconds"] is not None else "N/D"
    temp_str = str(audit["temperature"]) if audit["temperature"] is not None else "N/D"
    meta_pairs = [
        ("AI Engine / Model" if is_en else "Motor / Modelo IA", f"{audit['ai_mode'].upper()} — {audit['model_used']}"),
        ("Evaluation Mode" if is_en else "Modo de Avaliação", audit["evaluation_mode"]),
        ("Response Time / Temp." if is_en else "Tempo / Temperatura", f"{elapsed_str}  |  temperature={temp_str}"),
        ("Overall vs. RIAT Avg" if is_en else "Score Global vs. Média RIAT", f"{audit['overall_score']:.1f}%  |  RIAT Avg: {audit['riat_avg']:.1f}%"),
        ("Distribution (16 RIAT)" if is_en else "Distribuição (16 RIAT)", f">=75%: {audit['distribution']['high']}  |  50-74%: {audit['distribution']['mid']}  |  <50%: {audit['distribution']['low']}"),
    ]
    box_h = 18.0 + len(meta_pairs) * 15.0
    by = pdf.y - box_h
    pdf.rounded_rect(pdf.MARGIN, by, w_usable, box_h, r=8.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
    my = pdf.y - 16.0
    for k, v in meta_pairs:
        pdf.text(pdf.MARGIN + 12, my, f"{k}:", size=8.4, bold=True, rgb=muted)
        pdf.text(pdf.MARGIN + 155, my, v[:68], size=8.4, bold=True, rgb=ink)
        my -= 15.0
    pdf.y = by - 20.0

    # 2. Pipeline de Decisão Passo-a-Passo
    pdf.section_heading("2. Behind-the-Scenes Decision Pipeline" if is_en else "2. Pipeline de Decisão Passo-a-Passo (Nos Bastidores)")
    for st_item in audit["steps"]:
        lines = textwrap.wrap(st_item["detail"], width=90) or [""]
        sh = 26.0 + len(lines) * 10.8
        pdf.ensure_space(sh + 8)
        sy = pdf.y - sh
        pdf.rounded_rect(pdf.MARGIN, sy, w_usable, sh, r=7.0, fill_rgb=white, stroke_rgb=border, line_w=0.6)
        pdf.rounded_rect(pdf.MARGIN, sy, 4.0, sh, r=2.0, fill_rgb=primary)
        pdf.text(pdf.MARGIN + 12, pdf.y - 14.5, st_item["step"], size=9.0, bold=True, rgb=navy)
        ty = pdf.y - 27.5
        for ln in lines:
            pdf.text(pdf.MARGIN + 12, ty, ln, size=8.2, rgb=ink)
            ty -= 10.8
        pdf.y = sy - 8.0
    pdf.y -= 14.0

    # 3. Extremos Estatísticos (Top 3 mais fortes vs. Top 3 mais fracas)
    pdf.ensure_space(120.0)
    pdf.section_heading("3. Key Score Drivers (Strongest vs. Weakest RIAT Dimensions)" if is_en else "3. Fatores Determinantes da Pontuação (Dimensões Mais Fortes vs. Mais Fracas)")
    col_gap = 12.0
    col_w = (w_usable - col_gap) / 2.0
    bh_ext = 78.0
    by_ext = pdf.y - bh_ext
    pdf.rounded_rect(pdf.MARGIN, by_ext, col_w, bh_ext, r=8.0, fill_rgb=(0.910, 0.969, 0.937), stroke_rgb=green, line_w=0.6)
    pdf.text(pdf.MARGIN + 12, pdf.y - 16, "Top 3 Strongest Dimensions" if is_en else "Top 3 Dimensões Mais Fortes", size=9.0, bold=True, rgb=green)
    ey1 = pdf.y - 32.0
    for nm, sc in audit["strongest_dims"]:
        pdf.text(pdf.MARGIN + 12, ey1, f"+ {nm[:32]}", size=8.2, rgb=ink)
        pdf.text_right(pdf.MARGIN + col_w - 10, ey1, f"{sc:.0f}%", size=8.2, bold=True, rgb=green)
        ey1 -= 14.0

    rx_ext = pdf.MARGIN + col_w + col_gap
    pdf.rounded_rect(rx_ext, by_ext, col_w, bh_ext, r=8.0, fill_rgb=(0.992, 0.925, 0.933), stroke_rgb=red, line_w=0.6)
    pdf.text(rx_ext + 12, pdf.y - 16, "Top 3 Weakest Dimensions (Gap Drivers)" if is_en else "Top 3 Dimensões Mais Fracas (Origem das Lacunas)", size=9.0, bold=True, rgb=red)
    ey2 = pdf.y - 32.0
    for nm, sc in audit["weakest_dims"]:
        pdf.text(rx_ext + 12, ey2, f"- {nm[:32]}", size=8.2, rgb=ink)
        pdf.text_right(rx_ext + col_w - 10, ey2, f"{sc:.0f}%", size=8.2, bold=True, rgb=red)
        ey2 -= 14.0
    pdf.y = by_ext - 20.0

    # 4. Prompt / Instruções enviadas à IA
    prompt_txt = audit["prompt_instructions"] or (
        "Prompt trace not stored for legacy analyses run before Admin Audit tracking was enabled."
        if is_en
        else "Trace de prompt não disponível para análises anteriores à ativação do Modo Administrador."
    )
    pdf.ensure_space(80.0)
    pdf.section_heading("4. Exact System Prompt / Instructions Sent to AI" if is_en else "4. Instruções / Prompt Enviado ao Modelo IA")
    for raw_para in prompt_txt.splitlines():
        if not raw_para.strip():
            pdf.y -= 5.0
            continue
        for ln in textwrap.wrap(raw_para, width=96):
            pdf.ensure_space(11.0)
            pdf.text(pdf.MARGIN, pdf.y, ln, size=7.6, rgb=muted)
            pdf.y -= 10.2

    return pdf.build("RIATOTAI - Admin Technical AI Audit Report")


# --- RELATÓRIO PREMIUM DE CONSULTORIA ("TOPO DE GAMA" — MONETIZAÇÃO ADMIN) ---
def _fallback_premium_consulting_report(analysis: dict[str, Any], lang: str = "PT") -> dict[str, Any]:
    """Gera um Dossier Premium estruturado localmente caso a Gemini API esteja indisponível."""
    is_en = lang == "EN"
    lang_key = "EN" if is_en else "PT"
    res = analysis.get("result") or {}
    riat_dims = res.get("riat_dimensions") or []
    trl_lvl = int(analysis.get("trl_level") or res.get("trl_level") or 5)
    phase = str(analysis.get("submission_phase") or res.get("submission_phase") or "pre").lower()
    trl_sum = res.get("trl_summary") or compute_trl_weighted_riat(riat_dims, trl_lvl)
    cur_score = float(analysis.get("overall_score", 0.0))
    projected = min(96.0, round(cur_score + max(8.0, (92.0 - cur_score) * 0.55), 1))

    sorted_weak = sorted(riat_dims, key=lambda x: float(x.get("score", 0.0)))[:6]
    blueprint = []
    for d in sorted_weak:
        dk = str(d.get("dimension", ""))
        meta = RIAT_DIMENSIONS.get(dk)
        lbl = f"{meta['code']} {meta['label'][lang_key]}" if meta else dk
        sc = float(d.get("score", 0.0))
        blueprint.append({
            "dimension": lbl,
            "current_score": sc,
            "target_score": min(92.0, round(sc + 22.0, 0)),
            "consulting_diagnosis": (
                f"Dimension '{lbl}' currently scores {sc:.0f}%. {d.get('gap') or 'Needs concrete measurable evidence.'}"
                if is_en
                else f"A dimensão '{lbl}' apresenta atualmente {sc:.0f}%. {d.get('gap') or 'Necessita de evidências mensuráveis concretas.'}"
            ),
            "kpis_to_add": (
                "Define 2-3 quantitative KPIs with baseline, target value, verification method, and responsible owner."
                if is_en
                else "Definir 2 a 3 KPIs quantitativos com linha de base, meta, meio de verificação e responsável."
            ),
            "suggested_text_snippet": (
                f"To ensure excellence in {lbl}, the consortium will implement a dedicated verification protocol with quarterly milestones, documented stakeholder validation, and auditable indicators integrated into the project work plan."
                if is_en
                else f"Para assegurar excelência na dimensão {lbl}, a entidade promotora implementará um protocolo dedicado de verificação com marcos trimestrais, validação documentada com partes interessadas e indicadores auditáveis integrados no plano de trabalhos."
            ),
        })

    return {
        "generated_at": _now_iso(),
        "current_score": cur_score,
        "projected_score": projected,
        "executive_verdict": (
            f"Premium Consulting Assessment ({'Post-Submission Resubmission' if phase == 'post' else 'Pre-Submission'} | TRL {trl_lvl}): "
            f"Current alignment is {cur_score:.1f}%. By executing the prioritized Responsible Innovation interventions below, the proposal can reach an estimated {projected:.1f}%, substantially raising approval probability."
            if is_en
            else f"Parecer Executivo de Consultoria Premium ({'Pós-Candidatura / Resubmissão' if phase == 'post' else 'Pré-Candidatura'} | TRL {trl_lvl}): "
                 f"O alinhamento atual é de {cur_score:.1f}%. Aplicando as intervenções prioritárias de Inovação Responsável abaixo, estima-se uma subida para {projected:.1f}%, maximizando decisivamente a probabilidade de aprovação."
        ),
        "trl_strategic_diagnosis": (
            f"At TRL {trl_lvl}, the first 8 RIAT dimensions (D01-D08: Process/Ethics/Governance, avg {trl_sum['first8_avg']:.1f}%) carry {trl_sum['w_first8']}% weight, while the second 8 dimensions (D09-D16: Impact/Market/Industrialization, avg {trl_sum['second8_avg']:.1f}%) carry {trl_sum['w_second8']}% weight."
            if is_en
            else f"No nível TRL {trl_lvl}, as primeiras 8 dimensões RIAT (D01-D08: Processo/Ética/Governança, média {trl_sum['first8_avg']:.1f}%) têm peso de {trl_sum['w_first8']}%, enquanto as segundas 8 dimensões (D09-D16: Impacto/Mercado/Industrialização, média {trl_sum['second8_avg']:.1f}%) têm peso de {trl_sum['w_second8']}%."
        ),
        "positioning_strategy": (
            "Anchor every proposal section explicitly to Responsible Innovation deliverables, linking ethics, stakeholder co-design, and environmental/industrial KPIs directly to evaluator scoring rubrics."
            if is_en
            else "Ancorar explicitamente cada objetivo do projeto a entregáveis de Inovação Responsável, ligando ética, envolvimento de partes interessadas e indicadores ambientais/industriais diretamente aos critérios de avaliação."
        ),
        "deep_dimension_blueprint": blueprint,
        "action_roadmap": [
            {
                "phase": "Fase 1 — Correções Críticas (Semana 1-2)" if not is_en else "Phase 1 — Critical Fixes (Weeks 1-2)",
                "owner": "Coordenação Científica / Técnica" if not is_en else "Technical / Scientific Lead",
                "actions": "Colmatar lacunas de prioridade ALTA nas dimensões RIAT com maior peso para o TRL declarado." if not is_en else "Resolve HIGH-priority gaps in the highest-weight RIAT dimensions for the declared TRL.",
                "expected_gain": "+8 a +12 pts",
            },
            {
                "phase": "Fase 2 — Evidências, KPIs e Stakeholders (Semana 3-4)" if not is_en else "Phase 2 — Evidence, KPIs & Stakeholders (Weeks 3-4)",
                "owner": "Gestão de Projeto e Parceiros" if not is_en else "Project Management & Partners",
                "actions": "Integrar cartas de apoio de stakeholders, grelha DNSH/Ética/RGPD e metas quantitativas verificáveis." if not is_en else "Integrate stakeholder commitment letters, DNSH/Ethics/GDPR matrix, and verifiable quantitative targets.",
                "expected_gain": "+6 a +10 pts",
            },
            {
                "phase": "Fase 3 — Revisão Final Pré-Submissão (Semana 5)" if not is_en else "Phase 3 — Final Pre-Submission Audit (Week 5)",
                "owner": "Consultoria RIATOTAI + Promotor" if not is_en else "RIATOTAI Consulting + Applicant",
                "actions": "Simulação final no RIATOTAI para validar pontuação >= 85% em todas as dimensões críticas." if not is_en else "Final RIATOTAI dry-run validating >= 85% across all critical RIAT dimensions.",
                "expected_gain": "+3 a +5 pts",
            },
        ],
        "compliance_checklist": [
            {"item": "Conformidade Ética, RGPD e Consentimento Informado" if not is_en else "Ethics, GDPR & Informed Consent Compliance", "status": "Verificar" if not is_en else "Verify"},
            {"item": "Princípio DNSH / Indicadores de Sustentabilidade Ambiental" if not is_en else "DNSH / Environmental Sustainability Indicators", "status": "Verificar" if not is_en else "Verify"},
            {"item": "Plano de Envolvimento de Partes Interessadas Não Académicas" if not is_en else "Non-Academic Stakeholder Engagement Plan", "status": "Verificar" if not is_en else "Verify"},
            {"item": "Ciência Aberta / Gestão de Dados FAIR (DMP)" if not is_en else "Open Science / FAIR Data Management Plan (DMP)", "status": "Verificar" if not is_en else "Verify"},
            {"item": "Plano de Igualdade de Género (GEP) e Governança de Risco" if not is_en else "Gender Equality Plan (GEP) & Risk Governance", "status": "Verificar" if not is_en else "Verify"},
        ],
    }


def generate_premium_consulting_report(
    analysis: dict[str, Any],
    lang: str = "PT",
) -> tuple[dict[str, Any], str, str | None]:
    """Gera o Dossier Premium de Consultoria (produto vendável no Modo Admin) via Gemini API."""
    if not is_gemini_configured():
        return _fallback_premium_consulting_report(analysis, lang), "fallback", None

    is_en = lang == "EN"
    lang_name = "English" if is_en else "Portugues de Portugal"
    res = analysis.get("result") or {}
    trl_lvl = int(analysis.get("trl_level") or res.get("trl_level") or 5)
    phase = str(analysis.get("submission_phase") or res.get("submission_phase") or "pre").lower()
    trl_sum = res.get("trl_summary") or compute_trl_weighted_riat(res.get("riat_dimensions") or [], trl_lvl)

    compact_ctx = {
        "company": analysis.get("company_name"),
        "sector": analysis.get("company_sector"),
        "cae": analysis.get("company_cae"),
        "title": analysis.get("title"),
        "submission_phase": phase,
        "trl_level": trl_lvl,
        "trl_summary": trl_sum,
        "overall_score": analysis.get("overall_score"),
        "call_summary": res.get("call_summary"),
        "criteria_evaluation": res.get("criteria_evaluation"),
        "jury_feedback_analysis": res.get("jury_feedback_analysis"),
        "riat_dimensions": res.get("riat_dimensions"),
        "strengths": res.get("strengths"),
        "risks": res.get("risks"),
        "recommendations": res.get("recommendations"),
    }

    prompt = (
        f"You are the Lead Senior Funding & Responsible Innovation Consultant at RIATOTAI Consulting. "
        f"A paying client purchased our flagship PREMIUM CONSULTING DOSSIER to maximize their grant approval probability. "
        f"Write ALL output strictly in {lang_name}. Do NOT use any emojis or icon symbols.\n\n"
        f"BASELINE EVALUATION DATA:\n{json.dumps(compact_ctx, ensure_ascii=False)}\n\n"
        f"TASK:\n"
        f"Produce an exhaustive, high-value, actionable consulting dossier focused strictly on Responsible Innovation (16 RIAT dimensions) and TRL {trl_lvl} alignment "
        f"(remember: for TRL 1-4 D01-D08 carry higher weight; for TRL 7-9 D09-D16 carry higher weight; current weights D01-D08={trl_sum['w_first8']}% / D09-D16={trl_sum['w_second8']}%).\n"
        f"For the 6 weakest or highest-leverage RIAT dimensions in `deep_dimension_blueprint`, write specific consulting diagnoses, exact measurable KPIs to add, AND a realistic ready-to-insert model paragraph (`suggested_text_snippet`) tailored to THIS exact proposal.\n"
        f"Provide a 3-phase `action_roadmap` with concrete steps, owners, and realistic expected score gains, plus a 6-item `compliance_checklist`.\n\n"
        "Return STRICT JSON with this exact schema:\n"
        "{\n"
        '  "current_score": float,\n'
        '  "projected_score": float (realistic target score after implementing the consulting roadmap, <= 98),\n'
        '  "executive_verdict": "4-5 authoritative sentences summarizing competitive position, approval potential, and key levers",\n'
        '  "trl_strategic_diagnosis": "3-4 sentences analyzing the balance between D01-D08 and D09-D16 specifically for this TRL",\n'
        '  "positioning_strategy": "3-4 sentences defining the winning positioning strategy (pre-submission or post-submission resubmission)",\n'
        '  "deep_dimension_blueprint": [\n'
        '    {"dimension": "e.g. D09 Ambiental", "current_score": 0-100, "target_score": 0-100, "consulting_diagnosis": "Detailed diagnosis", "kpis_to_add": "Specific quantitative KPIs & evidence", "suggested_text_snippet": "Ready-to-insert model paragraph tailored to the proposal"}\n'
        "  ],\n"
        '  "action_roadmap": [\n'
        '    {"phase": "Phase name & timeframe", "owner": "Responsible role", "actions": "Concrete deliverables and steps", "expected_gain": "e.g. +8 to +12 pts"}\n'
        "  ],\n"
        '  "compliance_checklist": [\n'
        '    {"item": "Specific Responsible Innovation verification item", "status": "Cumprido" | "Reforçar" | "Crítico"}\n'
        "  ]\n"
        "}"
    )

    try:
        parsed = _call_gemini_multimodal_json([{"text": prompt}], timeout=95)
        parsed["generated_at"] = _now_iso()
        parsed["current_score"] = round(float(analysis.get("overall_score", 0.0)), 1)
        proj = float(parsed.get("projected_score", min(96.0, parsed["current_score"] + 14.0)))
        parsed["projected_score"] = round(max(parsed["current_score"], min(98.0, proj)), 1)
        parsed.setdefault("deep_dimension_blueprint", [])
        parsed.setdefault("action_roadmap", [])
        parsed.setdefault("compliance_checklist", [])
        return parsed, "gemini", None
    except Exception as exc:
        return _fallback_premium_consulting_report(analysis, lang), "fallback", str(exc)


def generate_premium_consulting_pdf(
    analysis: dict[str, Any],
    premium: dict[str, Any],
    lang: str = "PT",
) -> bytes:
    """Gera o Dossier Premium de Consultoria RIATOTAI em PDF A4 vetorial (edição vendável com branding Dourado & Azul-Marinho)."""
    is_en = lang == "EN"
    res = analysis.get("result") or {}
    date_str = str(analysis["created_at"])[:10]
    trl_lvl = int(analysis.get("trl_level") or res.get("trl_level") or 5)
    phase_code = str(analysis.get("submission_phase") or res.get("submission_phase") or "pre").lower()
    phase_lbl = (
        ("Post-Submission (Resubmission)" if is_en else "Pós-Candidatura (Resubmissão)")
        if phase_code == "post"
        else ("Pre-Submission" if is_en else "Pré-Candidatura")
    )
    trl_sum = res.get("trl_summary") or compute_trl_weighted_riat(res.get("riat_dimensions") or [], trl_lvl)

    run_hdr = (
        f"RIATOTAI CONSULTING PREMIUM | {analysis['code']} | {analysis['company_name']}"
        if is_en
        else f"RIATOTAI CONSULTORIA PREMIUM | {analysis['code']} | {analysis['company_name']}"
    )
    pdf = _PDFCanvas(running_header=run_hdr)
    w_usable = pdf.PAGE_W - 2 * pdf.MARGIN

    navy = (0.000, 0.145, 0.235)
    navy_soft = (0.045, 0.235, 0.345)
    gold = (0.780, 0.560, 0.120)
    gold_soft = (0.992, 0.968, 0.895)
    primary = (0.000, 0.545, 0.745)
    primary_dark = (0.000, 0.408, 0.580)
    surface = (0.980, 0.988, 0.994)
    border = (0.840, 0.875, 0.905)
    ink = (0.051, 0.078, 0.110)
    muted = (0.404, 0.443, 0.482)
    white = (1.0, 1.0, 1.0)
    green = (0.098, 0.529, 0.329)
    green_soft = (0.910, 0.969, 0.937)

    # Cabeçalho Hero Premium (Azul-Marinho + Ouro)
    pdf.rect(0, pdf.PAGE_H - 98, pdf.PAGE_W, 98, fill_rgb=navy)
    pdf.rect(0, pdf.PAGE_H - 103, pdf.PAGE_W, 5, fill_rgb=gold)
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 36, "RIATOTAI CONSULTING", size=20, bold=True, rgb=white)
    pdf.text(
        pdf.MARGIN,
        pdf.PAGE_H - 55,
        "PREMIUM RESPONSIBLE INNOVATION OPTIMIZATION DOSSIER"
        if is_en
        else "DOSSIER PREMIUM DE OTIMIZAÇÃO EM INOVAÇÃO RESPONSÁVEL",
        size=9.2,
        bold=True,
        rgb=(0.97, 0.83, 0.45),
    )
    pdf.text(
        pdf.MARGIN,
        pdf.PAGE_H - 74,
        f"{analysis['company_name']} (NIF {analysis['company_nif']})  |  {phase_lbl}  |  TRL {trl_lvl}",
        size=8.2,
        rgb=(0.76, 0.89, 0.96),
    )
    pill_w, pill_h = 150.0, 42.0
    pill_x = pdf.PAGE_W - pdf.MARGIN - pill_w
    pill_y = pdf.PAGE_H - 70.0
    pdf.rounded_rect(pill_x, pill_y, pill_w, pill_h, r=8.0, fill_rgb=navy_soft, stroke_rgb=gold, line_w=1.0)
    pdf.text(pill_x + 12, pill_y + 26, "PREMIUM EDITION" if is_en else "EDIÇÃO PREMIUM", size=6.8, bold=True, rgb=(0.97, 0.83, 0.45))
    pdf.text(pill_x + 12, pill_y + 11, f"{analysis['code']}  |  {date_str}", size=9.4, bold=True, rgb=white)
    pdf.y = pdf.PAGE_H - 120.0

    # Caixa de Potencial de Valorização (Score Atual -> Score Projetado + Ponderação TRL)
    cur_sc = float(premium.get("current_score", analysis.get("overall_score", 0.0)))
    proj_sc = float(premium.get("projected_score", min(96.0, cur_sc + 14.0)))
    uplift = max(0.0, round(proj_sc - cur_sc, 1))
    top_h = 84.0
    ty_bot = pdf.y - top_h
    pdf.rounded_rect(pdf.MARGIN, ty_bot, w_usable, top_h, r=9.0, fill_rgb=gold_soft, stroke_rgb=gold, line_w=0.9)
    c_w = w_usable / 3.0
    for idx_k, (lbl_k, val_k, col_k) in enumerate((
        ("Current Score" if is_en else "Pontuação Atual", f"{cur_sc:.1f}%", navy),
        ("Projected Score" if is_en else "Pontuação Projetada", f"{proj_sc:.1f}% (+{uplift:.1f})", green),
        (f"TRL {trl_lvl} Weights" if is_en else f"Pesos TRL {trl_lvl}", f"D01-08: {trl_sum['w_first8']}% | D09-16: {trl_sum['w_second8']}%", primary_dark),
    )):
        cx_k = pdf.MARGIN + idx_k * c_w + c_w / 2.0
        if idx_k > 0:
            pdf.line(pdf.MARGIN + idx_k * c_w, ty_bot + 14, pdf.MARGIN + idx_k * c_w, ty_bot + top_h - 14, stroke_rgb=gold, line_w=0.5)
        pdf.text_centered(cx_k, ty_bot + 56, lbl_k, size=8.0, bold=True, rgb=muted)
        pdf.text_centered(cx_k, ty_bot + 30, val_k, size=13.5 if idx_k < 2 else 10.2, bold=True, rgb=col_k)
    pdf.y = ty_bot - 18.0

    # 1. Parecer Executivo, Diagnóstico TRL e Estratégia
    pdf.section_heading("1. Executive Verdict & TRL Strategic Positioning" if is_en else "1. Parecer Executivo e Posicionamento Estratégico TRL")
    for sub_t, body_t in (
        ("Executive Verdict" if is_en else "Parecer Executivo de Competitividade", str(premium.get("executive_verdict") or "")),
        (f"TRL {trl_lvl} Diagnosis (D01-D08 vs. D09-D16)" if is_en else f"Diagnóstico TRL {trl_lvl} (D01-D08 vs. D09-D16)", str(premium.get("trl_strategic_diagnosis") or "")),
        ("Winning Positioning Strategy" if is_en else "Estratégia de Posicionamento e Aprovação", str(premium.get("positioning_strategy") or "")),
    ):
        if not body_t.strip():
            continue
        lines = textwrap.wrap(body_t.strip(), width=92)
        bh = 26.0 + len(lines) * 11.0
        pdf.ensure_space(bh + 8)
        by = pdf.y - bh
        pdf.rounded_rect(pdf.MARGIN, by, w_usable, bh, r=7.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
        pdf.rounded_rect(pdf.MARGIN, by, 4.0, bh, r=2.0, fill_rgb=gold)
        pdf.text(pdf.MARGIN + 12, pdf.y - 14.5, sub_t, size=9.2, bold=True, rgb=navy)
        cy = pdf.y - 27.5
        for ln in lines:
            pdf.text(pdf.MARGIN + 12, cy, ln, size=8.3, rgb=ink)
            cy -= 11.0
        pdf.y = by - 8.0
    pdf.y -= 12.0

    # 2. Blueprint Detalhado por Dimensão Prioritária (com Texto Modelo Pronto a Inserir)
    blueprints = premium.get("deep_dimension_blueprint") or []
    if blueprints:
        pdf.ensure_space(110.0)
        pdf.section_heading(
            "2. Deep Dimension Blueprint & Ready-to-Insert Proposal Text"
            if is_en
            else "2. Blueprint Detalhado por Dimensão e Texto Modelo Pronto a Inserir"
        )
        for bp in blueprints:
            dim_lbl = str(bp.get("dimension", ""))
            c_s = float(bp.get("current_score", 0))
            t_s = float(bp.get("target_score", min(95.0, c_s + 20.0)))
            diag_l = textwrap.wrap(f"{'Diagnosis:' if is_en else 'Diagnóstico:'} {bp.get('consulting_diagnosis', '')}", width=90)
            kpi_l = textwrap.wrap(f"{'KPIs & Evidence:' if is_en else 'KPIs e Evidências:'} {bp.get('kpis_to_add', '')}", width=90)
            snip_l = textwrap.wrap(f"{'Model Text to Insert:' if is_en else 'Texto Modelo Sugerido:'} \"{bp.get('suggested_text_snippet', '')}\"", width=88)
            bh = 30.0 + (len(diag_l) + len(kpi_l) + len(snip_l)) * 10.6 + 10.0
            pdf.ensure_space(bh + 8)
            by = pdf.y - bh
            pdf.rounded_rect(pdf.MARGIN, by, w_usable, bh, r=7.5, fill_rgb=white, stroke_rgb=border, line_w=0.65)
            pdf.rounded_rect(pdf.MARGIN, by, 4.2, bh, r=2.0, fill_rgb=primary)
            pdf.text(pdf.MARGIN + 12, pdf.y - 15.0, dim_lbl[:56], size=9.2, bold=True, rgb=navy)
            badge_sc = f"{c_s:.0f}% -> {t_s:.0f}%"
            bw_sc = 72.0
            bx_sc = pdf.MARGIN + w_usable - bw_sc - 8.0
            pdf.rounded_rect(bx_sc, pdf.y - 18.5, bw_sc, 13.5, r=6.5, fill_rgb=green_soft, stroke_rgb=green, line_w=0.4)
            pdf.text_centered(bx_sc + bw_sc / 2.0, pdf.y - 14.7, badge_sc, size=7.4, bold=True, rgb=green)

            ty = pdf.y - 29.0
            for ln in diag_l:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, rgb=ink)
                ty -= 10.6
            ty -= 2.5
            for ln in kpi_l:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, bold=True, rgb=primary_dark)
                ty -= 10.6
            ty -= 3.0
            for ln in snip_l:
                pdf.text(pdf.MARGIN + 16, ty, ln, size=8.0, rgb=muted)
                ty -= 10.6
            pdf.y = by - 8.0
        pdf.y -= 12.0

    # 3. Roadmap de Execução Faseado
    roadmap = premium.get("action_roadmap") or []
    if roadmap:
        pdf.ensure_space(90.0)
        pdf.section_heading("3. Phased Implementation Roadmap" if is_en else "3. Roadmap Faseado de Implementação")
        for rm in roadmap:
            act_l = textwrap.wrap(str(rm.get("actions", "")), width=90)
            rh = 32.0 + len(act_l) * 10.8
            pdf.ensure_space(rh + 8)
            ry = pdf.y - rh
            pdf.rounded_rect(pdf.MARGIN, ry, w_usable, rh, r=7.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, ry, 4.0, rh, r=2.0, fill_rgb=green)
            pdf.text(pdf.MARGIN + 12, pdf.y - 15.0, str(rm.get("phase", ""))[:60], size=9.0, bold=True, rgb=navy)
            gain_txt = str(rm.get("expected_gain", ""))
            if gain_txt:
                pdf.text_right(pdf.MARGIN + w_usable - 10, pdf.y - 15.0, gain_txt, size=8.4, bold=True, rgb=green)
            pdf.text(pdf.MARGIN + 12, pdf.y - 26.0, f"{'Owner:' if is_en else 'Responsável:'} {rm.get('owner', 'N/D')}", size=7.8, bold=True, rgb=muted)
            ty = pdf.y - 37.5
            for ln in act_l:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.2, rgb=ink)
                ty -= 10.8
            pdf.y = ry - 7.0
        pdf.y -= 12.0

    # 4. Checklist Final de Conformidade em Inovação Responsável
    checklist = premium.get("compliance_checklist") or []
    if checklist:
        pdf.ensure_space(80.0)
        pdf.section_heading("4. Final Responsible Innovation Readiness Checklist" if is_en else "4. Checklist Final de Prontidão em Inovação Responsável")
        for ck in checklist:
            pdf.ensure_space(22.0)
            cy = pdf.y - 18.0
            pdf.rounded_rect(pdf.MARGIN, cy, w_usable, 18.0, r=5.0, fill_rgb=white, stroke_rgb=border, line_w=0.5)
            pdf.text(pdf.MARGIN + 12, cy + 6.0, str(ck.get("item", ""))[:74], size=8.2, bold=True, rgb=ink)
            pdf.text_right(pdf.MARGIN + w_usable - 10, cy + 6.0, str(ck.get("status", "")).upper(), size=7.6, bold=True, rgb=gold)
            pdf.y = cy - 5.0

    return pdf.build(f"RIATOTAI Consulting  |  Tel.: {COMPANY_PHONE}  |  {COMPANY_EMAIL}")
