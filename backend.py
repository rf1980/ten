"""Backend do RIATOTAI — Analisador IA de Candidaturas e Editais (Gemini API + SQLite + PDF)."""

from __future__ import annotations

import base64
import io
import json
import math
import os
import secrets
import sqlite3
import textwrap
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import requests

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "riatotai_analyzer.db"
ENV_PATH = BASE_DIR / ".env"
DEFAULT_GEMINI_MODEL = "gemini-3-flash-preview"
FALLBACK_GEMINI_MODELS = ("gemini-3-flash-preview", "gemini-flash-lite-latest", "gemini-flash-latest")
MAX_PDF_BYTES = 15 * 1024 * 1024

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


def get_gemini_config() -> tuple[str, str]:
    """Devolve (api_key, model) a partir do ambiente ou do ficheiro local .env."""
    env_vals = _read_env_file()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip() or env_vals.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "").strip() or env_vals.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    return api_key, model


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
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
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
                overall_score REAL NOT NULL,
                level_key TEXT NOT NULL,
                ai_mode TEXT NOT NULL DEFAULT 'gemini',
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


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


def get_company_by_id(company_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return dict(row) if row else None


def get_company_by_nif(nif: str, db_path: Path | None = None) -> dict[str, Any] | None:
    cleaned = nif.strip()
    if not cleaned:
        return None
    with _get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM companies WHERE nif = ?", (cleaned,)).fetchone()
        return dict(row) if row else None


def list_companies(db_path: Path | None = None) -> list[dict[str, Any]]:
    with _get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM companies ORDER BY updated_at DESC, id DESC").fetchall()
        return [dict(r) for r in rows]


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
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grava uma análise completa (Edital + Candidatura) na base de dados SQL."""
    overall = float(result.get("overall_score", 0.0))
    overall = max(0.0, min(100.0, overall))
    level_key = _score_to_level(overall)
    now = _now_iso()

    with _get_conn(db_path) as conn:
        code = _gen_unique_code(conn)
        conn.execute(
            """
            INSERT INTO analyses (
                code, company_id, title, call_filename, proposal_filename, riat_filename,
                overall_score, level_key, ai_mode, result_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                int(company_id),
                title.strip() or "Analise de Candidatura",
                call_filename.strip(),
                proposal_filename.strip(),
                riat_filename.strip(),
                overall,
                level_key,
                str(ai_mode or "gemini"),
                json.dumps(result),
                now,
            ),
        )
        conn.commit()
    saved = get_analysis_by_code(code, db_path)
    if saved is None:
        raise RuntimeError("Erro ao recuperar analise gravada.")
    return saved


def _hydrate_analysis(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["result"] = json.loads(d.pop("result_json"))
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
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code in (404, 429, 500, 503):
                last_err = RuntimeError(f"Modelo {m_name} indisponivel (HTTP {resp.status_code}).")
                continue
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
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("JSON devolvido pelo Gemini nao e um objeto.")
            return parsed
        except Exception as exc:
            last_err = exc
            continue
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
            ("Objetivos e alinhamento com o aviso", ["objetivo", "aviso", "meta", "objective", "call"]),
            ("Plano de trabalhos e cronograma", ["cronograma", "plano", "marco", "atividade", "timeline", "milestone"]),
            ("Orçamento e viabilidade financeira", ["orcamento", "orçamento", "investimento", "budget", "viabilidade"]),
            ("Inovação, TRL e diferenciação", ["inovacao", "inovação", "trl", "prototipo", "protótipo", "innovation"]),
            ("Sustentabilidade ambiental / DNSH", ["dnsh", "carbono", "ambiental", "circular", "sustainability"]),
            ("Ética, RGPD e impacto social", ["etica", "ética", "rgpd", "gdpr", "social", "inclusao", "inclusão"]),
        ]
        total = 0
        for name, kws in checks_spec:
            hits = sum(1 for kw in kws if kw in prop_low)
            score = min(90, 25 + hits * 20) if proposal_text and not proposal_text.startswith("[PDF:") else 55
            total += score
            status = "cumprido" if score >= 70 else ("parcial" if score >= 45 else "em_falta")
            eligibility.append({
                "requirement": name,
                "status": status,
                "note": (
                    "Evidence detected in proposal text." if (is_en and status == "cumprido")
                    else ("Evidencia detetada no texto da candidatura." if status == "cumprido"
                          else ("Needs stronger detail and quantitative evidence." if is_en else "Necessita de maior detalhe e evidencias quantitativas."))
                ),
            })
            criteria.append({
                "criterion": name,
                "weight": "N/D",
                "score": score,
                "evidence": "Topico abordado na candidatura." if not is_en else "Topic addressed in proposal.",
                "gap": "" if score >= 70 else ("Reforcar indicadores mensuraveis e alinhamento com o edital." if not is_en else "Strengthen measurable KPIs and call alignment."),
            })
            if score >= 70:
                strengths.append(f"{name}: cobertura consistente no documento submetido.")
            else:
                recs.append({
                    "priority": "alta" if score < 45 else "media",
                    "criterion": name,
                    "section": name,
                    "issue": f"Cobertura insuficiente em '{name}' face ao edital." if not is_en else f"Insufficient coverage of '{name}' against the call.",
                    "suggestion": (
                        f"Adicionar subseccao dedicada a '{name}' com metas quantitativas, entregaveis e evidencia documental."
                        if not is_en
                        else f"Add a dedicated subsection for '{name}' with quantitative targets, deliverables, and documentary evidence."
                    ),
                })
        overall = round(total / len(checks_spec), 1)
        eval_mode = "call_and_riat"
    else:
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


def _normalize_riat_dimensions(raw_items: Any, lang: str) -> list[dict[str, Any]]:
    """Garante que todas as 16 dimensões RIAT estão presentes na ordem canónica D01-D16."""
    is_en = lang == "EN"
    by_key: dict[str, dict[str, Any]] = {}
    lookup_by_label = {
        meta["label"][k].lower(): dim_key
        for dim_key, meta in RIAT_DIMENSIONS.items()
        for k in ("PT", "EN")
    }
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            raw_name = str(item.get("dimension", "")).strip()
            canonical = raw_name if raw_name in RIAT_DIMENSIONS else lookup_by_label.get(raw_name.lower())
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
            })
    return normalized


def analyze_proposal_against_call(
    company: dict[str, Any],
    call_part: dict[str, Any] | None,
    proposal_part: dict[str, Any],
    riat_part: dict[str, Any] | None = None,
    call_preview: str = "",
    proposal_preview: str = "",
    lang: str = "PT",
) -> tuple[dict[str, Any], str, str | None]:
    """Analisa a Candidatura face ao Edital (opcional) e às 16 dimensões RIAT via Gemini."""
    has_call = call_part is not None
    if not is_gemini_configured():
        return _fallback_analysis(call_preview, proposal_preview, lang, has_call=has_call), "fallback", None

    is_en = lang == "EN"
    lang_name = "English" if is_en else "Portugues de Portugal"
    comp_ctx = (
        f"Candidato: {company.get('name', '')} | NIF: {company.get('nif', '')} | "
        f"Setor: {company.get('sector', '') or 'N/D'} | CAE: {company.get('cae', '') or 'N/D'}"
    )

    riat_keys_str = ", ".join(RIAT_DIMENSIONS.keys())
    validation_block = (
        "STEP 0 — MANDATORY DOCUMENT VALIDATION (DO THIS FIRST BEFORE ANY SCORING):\n"
        "Verify whether the uploaded Proposal document is genuinely a grant/funding proposal, R&I project application, business investment plan, or project draft submitted by an organization (containing project objectives, scope, activities/methodology, expected results, or budget/work plan).\n"
        "- REJECT (`is_valid_proposal: false`) if the document is NOT a proposal — for example: a cybersecurity guide, user manual, brochure, invoice, CV, general policy/best-practices document, academic paper without a project application, blank template, or unrelated file.\n"
        + (
            "- Also verify whether Document 1 is genuinely a Funding Call / Tender Notice / Program Regulation (`is_valid_call`). Set `is_valid_call: false` if it is clearly an unrelated document or if the user accidentally swapped documents.\n"
            if has_call
            else "- Because no Funding Call was uploaded, set `is_valid_call: true`, `detected_call_type: \"\"`, `call_rejection_reason: \"\"`.\n"
        )
        + "- If `is_valid_proposal` is `false` (or `is_valid_call` is `false`), STOP evaluation: set `overall_score` to 0 and return empty lists `[]` for `eligibility_checks`, `criteria_evaluation`, `riat_dimensions`, `strengths`, `risks`, and `recommendations`, explaining clearly what document was detected and why it was rejected.\n\n"
    )
    if has_call:
        docs_desc = (
            "You will receive:\n"
            "1. DOCUMENT 1: The Funding Call / Tender Notice (Edital / Aviso do Concurso).\n"
            "2. DOCUMENT 2: The Candidate's Proposal / Application (Candidatura).\n"
            "3. DOCUMENT 3 (optional): The INESC TEC RIAT maturity assessment output.\n\n"
            + validation_block
            + "TASK (ONLY IF DOCUMENT VALIDATION PASSES):\n"
            "First, inspect Document 1 carefully to check whether it explicitly specifies official merit/evaluation criteria.\n"
            "A) Official Funding Call Evaluation:\n"
            "   - If Document 1 EXPLICITLY defines official merit/evaluation criteria, evaluate the Proposal against EVERY one of those criteria in `criteria_evaluation`.\n"
            "   - If Document 1 does NOT specify explicit evaluation criteria, you MUST return `criteria_evaluation` as an empty list `[]` (DO NOT invent generic criteria!).\n"
            "   - Populate `eligibility_checks` ONLY with explicit mandatory eligibility requirements found in Document 1 (or `[]` if none are stated).\n"
            "B) 16 RIAT Dimensions Evaluation (ALWAYS REQUIRED WHEN VALID):\n"
            f"   - Score the Proposal across ALL 16 Responsible Innovation (RIAT) dimensions ({riat_keys_str}), identifying explicit evidence and concrete gaps for each.\n"
            "   - If `criteria_evaluation` is empty (because Document 1 does not specify evaluation criteria), base `overall_score` and `recommendations` exclusively on the 16 RIAT dimensions.\n"
            "Do NOT include UN SDGs. Cite specific gaps or sections and give actionable improvement recommendations to maximize approval chances.\n\n"
        )
    else:
        docs_desc = (
            "You will receive:\n"
            "1. DOCUMENT 1: The Candidate's Proposal / Application (Candidatura). (NO Funding Call / Tender Notice was provided.)\n"
            "2. DOCUMENT 2 (optional): The INESC TEC RIAT maturity assessment output.\n\n"
            + validation_block
            + "TASK (ONLY IF DOCUMENT VALIDATION PASSES):\n"
            "Because NO Funding Call / Tender Notice was uploaded, evaluate the Proposal EXCLUSIVELY using the 16 RIAT Dimensions:\n"
            f"- Score the Proposal across ALL 16 Responsible Innovation (RIAT) dimensions ({riat_keys_str}), identifying explicit evidence and concrete gaps for each.\n"
            "- You MUST return `criteria_evaluation` as an empty list `[]` and `eligibility_checks` as an empty list `[]` (DO NOT invent call criteria).\n"
            "- Base `overall_score`, `approval_outlook`, `strengths`, `risks`, and `recommendations` on the 16 RIAT dimensions and proposal readiness.\n"
            "Do NOT include UN SDGs. Cite specific gaps or proposal sections and give actionable improvement recommendations.\n\n"
        )

    instructions = (
        f"You are an expert European and Portuguese funding evaluator (Horizon Europe, Portugal 2030, PRR, INESC TEC RIAT). "
        f"Write ALL output text strictly in {lang_name}. Do NOT use any emojis or icon symbols.\n\n"
        f"COMPANY CONTEXT:\n{comp_ctx}\n\n"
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
        '    "call_name": "Official name/code of the call extracted from Document 1, or N/D if no call was provided",\n'
        '    "funding_entity": "Funding authority / program, or N/D",\n'
        '    "key_focus": "1-2 sentences summarizing the call priorities or the RIAT evaluation focus"\n'
        "  },\n"
        '  "overall_score": 0 to 100 (integer/float estimating current alignment and readiness),\n'
        '  "approval_outlook": "2-3 concise sentences summarizing readiness and main blockers",\n'
        '  "eligibility_checks": [\n'
        '    {"requirement": "Mandatory requirement from the call", "status": "cumprido" | "parcial" | "em_falta", "note": "Short justification"}\n'
        "  ],\n"
        '  "criteria_evaluation": [\n'
        '    {"criterion": "Official merit/evaluation criterion from Document 1", "weight": "e.g. 30% or N/D", "score": 0 to 100, "evidence": "What the proposal already shows", "gap": "What is missing or weak"}\n'
        "  ],\n"
        '  "riat_dimensions": [\n'
        '    {"dimension": "Exact English key from the 16 RIAT dimensions list", "score": 0 to 100, "evidence": "Short evidence found in proposal/RIAT", "gap": "Short gap or empty string if >= 80"}\n'
        "  ],\n"
        '  "strengths": ["Concrete strength 1", "Concrete strength 2"],\n'
        '  "risks": ["Concrete rejection/penalty risk 1", "Concrete risk 2"],\n'
        '  "recommendations": [\n'
        '    {"priority": "alta" | "media" | "baixa", "criterion": "Related call criterion or RIAT dimension", "section": "Proposal section to edit", "issue": "Exact weakness found", "suggestion": "Actionable improvement or text to add"}\n'
        "  ]\n"
        "}"
    )

    parts: list[dict[str, Any]] = [{"text": instructions}]
    if has_call and call_part is not None:
        parts.append({"text": "--- DOCUMENT 1: EDITAL / AVISO DO CONCURSO ---"})
        parts.append(call_part)
        parts.append({"text": "--- DOCUMENT 2: CANDIDATURA / PROPOSTA ---"})
        parts.append(proposal_part)
        if riat_part is not None:
            parts.append({"text": "--- DOCUMENT 3: RESULTADOS DO QUESTIONARIO RIAT (INESC TEC) ---"})
            parts.append(riat_part)
    else:
        parts.append({"text": "--- DOCUMENT 1: CANDIDATURA / PROPOSTA ---"})
        parts.append(proposal_part)
        if riat_part is not None:
            parts.append({"text": "--- DOCUMENT 2: RESULTADOS DO QUESTIONARIO RIAT (INESC TEC) ---"})
            parts.append(riat_part)

    try:
        parsed = _call_gemini_multimodal_json(parts, timeout=85)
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
        parsed.setdefault("criteria_evaluation", [])
        parsed["riat_dimensions"] = _normalize_riat_dimensions(parsed.get("riat_dimensions"), lang)
        parsed.setdefault("strengths", [])
        parsed.setdefault("risks", [])
        parsed.setdefault("recommendations", [])

        if not has_call:
            parsed["evaluation_mode"] = "riat_only"
            parsed["criteria_evaluation"] = []
            parsed["eligibility_checks"] = []
            parsed["call_summary"] = {
                "call_name": "No funding call provided (RIAT Evaluation)" if is_en else "Sem edital submetido (Avaliacao RIAT)",
                "funding_entity": "N/D",
                "key_focus": (
                    "Evaluation performed exclusively against the 16 RIAT dimensions."
                    if is_en
                    else "Avaliacao realizada exclusivamente segundo as 16 dimensoes RIAT."
                ),
            }
        elif not parsed["criteria_evaluation"]:
            parsed["evaluation_mode"] = "riat_only_no_call_criteria"
        else:
            parsed["evaluation_mode"] = "call_and_riat"

        return parsed, "gemini", None
    except Exception as exc:
        return _fallback_analysis(call_preview, proposal_preview, lang, has_call=has_call), "fallback", str(exc)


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
    top_h = 132.0
    left_w = 164.0
    gap = 12.0
    right_w = w_usable - left_w - gap
    card_y = pdf.y - top_h

    # Cartão esquerdo: Score Ring + Pill de Nível
    pdf.rounded_rect(pdf.MARGIN, card_y, left_w, top_h, r=9.0, fill_rgb=white, stroke_rgb=border, line_w=0.8)
    ring_cx = pdf.MARGIN + left_w / 2.0
    ring_cy = card_y + 78.0
    pdf.arc_ring(ring_cx, ring_cy, 36.0, float(analysis["overall_score"]), stroke_w=6.8, fg_rgb=lvl_rgb)
    pdf.text_centered(ring_cx, ring_cy - 3.0, f"{analysis['overall_score']:.0f}%", size=17.5, bold=True, rgb=ink)
    pdf.text_centered(ring_cx, ring_cy - 15.0, "alignment" if is_en else "alinhamento", size=6.8, rgb=muted)

    badge_txt = f"{'LEVEL' if is_en else 'NÍVEL'}: {lvl_name}"
    badge_w = 112.0
    pdf.rounded_rect(ring_cx - badge_w / 2.0, card_y + 12.0, badge_w, 19.0, r=9.5, fill_rgb=lvl_rgb)
    pdf.text_centered(ring_cx, card_y + 18.2, badge_txt, size=8.5, bold=True, rgb=white)

    # Cartão direito: Identificação da Análise
    rx = pdf.MARGIN + left_w + gap
    pdf.rounded_rect(rx, card_y, right_w, top_h, r=9.0, fill_rgb=white, stroke_rgb=border, line_w=0.8)
    pdf.text(rx + 14, card_y + top_h - 19, "Analysis Identification" if is_en else "Identificação da Análise", size=10.2, bold=True, rgb=navy)
    pdf.line(rx + 14, card_y + top_h - 24, rx + right_w - 14, card_y + top_h - 24, stroke_rgb=border, line_w=0.5)

    call_sum = res.get("call_summary") or {}
    doc_parts = [d for d in (analysis["call_filename"], analysis["proposal_filename"], analysis["riat_filename"]) if d]
    docs_str = " + ".join(doc_parts) if doc_parts else "N/D"
    engine_lbl = "Gemini API" if analysis.get("ai_mode") == "gemini" else ("Modo Local" if not is_en else "Local Fallback")
    meta_rows = [
        ("Company" if is_en else "Empresa", f"{analysis['company_name']} (NIF {analysis['company_nif']})"),
        ("Analysis" if is_en else "Análise", str(analysis["title"])),
        ("Funding Call" if is_en else "Edital / Aviso", str(call_sum.get("call_name") or analysis["call_filename"] or "N/D")),
        ("Authority" if is_en else "Entidade", str(call_sum.get("funding_entity") or "N/D")),
        ("Documents" if is_en else "Documentos", docs_str),
        ("AI Engine" if is_en else "Motor IA", engine_lbl),
    ]
    my = card_y + top_h - 38.0
    for k, v in meta_rows:
        pdf.text(rx + 14, my, f"{k}:", size=8.2, bold=True, rgb=muted)
        pdf.text(rx + 84, my, v[:48], size=8.2, rgb=ink)
        my -= 15.2

    pdf.y = card_y - 12.0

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
    pdf.y = box_y - 16.0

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
        pdf.ensure_space(272)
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

        pdf.y = panel_y - 14.0

    sec_idx = 1

    # Caso não existam critérios de edital, mostra aviso e promove as 16 dimensões RIAT para o topo
    if not criteria:
        if eval_mode == "riat_only_no_call_criteria":
            info_msg = (
                "The uploaded funding call does not specify official evaluation criteria. Evaluation was performed exclusively against the 16 RIAT Dimensions."
                if is_en
                else "O edital submetido não especifica critérios oficiais de avaliação. A avaliação foi efetuada exclusivamente segundo as 16 Dimensões RIAT."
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
        pdf.y = iy - 12.0

        _draw_riat_section(sec_idx)
        sec_idx += 1
    else:
        # Critérios Oficiais do Edital em cartões limpos
        pdf.section_heading(
            f"{sec_idx}. Evaluation by Official Funding Call Criteria"
            if is_en
            else f"{sec_idx}. Avaliação por Critérios Oficiais do Edital"
        )
        sec_idx += 1
        for item in criteria:
            sc = max(0.0, min(100.0, float(item.get("score", 0))))
            bcol = lvl_colors["high"] if sc >= 75 else (lvl_colors["mid"] if sc >= 50 else lvl_colors["low"])
            w_txt = f" ({item['weight']})" if item.get("weight") and item.get("weight") != "N/D" else ""
            cname = f"{item.get('criterion', '')}{w_txt}"
            ev_lines = textwrap.wrap(f"{'Evidence:' if is_en else 'Evidência:'} {item['evidence']}", width=90) if item.get("evidence") else []
            gap_lines = textwrap.wrap(f"{'Gap:' if is_en else 'Lacuna:'} {item['gap']}", width=90) if item.get("gap") else []
            ch = 32.0 + len(ev_lines) * 10.6 + len(gap_lines) * 10.6 + (4.0 if (ev_lines or gap_lines) else 0.0)
            pdf.ensure_space(ch + 6)
            cy_bot = pdf.y - ch
            pdf.rounded_rect(pdf.MARGIN, cy_bot, w_usable, ch, r=7.0, fill_rgb=surface, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, cy_bot, 4.0, ch, r=2.0, fill_rgb=bcol)

            top_line_y = pdf.y - 15.0
            pdf.text(pdf.MARGIN + 12, top_line_y, cname[:46], size=9.2, bold=True, rgb=ink)
            bar_x = pdf.MARGIN + 275.0
            bar_w = 185.0
            pdf.rounded_rect(bar_x, top_line_y - 0.5, bar_w, 7.5, r=3.7, fill_rgb=(0.89, 0.92, 0.94))
            if sc > 1.0:
                pdf.rounded_rect(bar_x, top_line_y - 0.5, max(7.0, bar_w * (sc / 100.0)), 7.5, r=3.7, fill_rgb=bcol)
            pdf.text_right(pdf.MARGIN + w_usable - 10.0, top_line_y, f"{sc:.0f}%", size=9.2, bold=True, rgb=bcol)

            ty = top_line_y - 14.0
            for ln in ev_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, rgb=muted)
                ty -= 10.6
            for ln in gap_lines:
                pdf.text(pdf.MARGIN + 12, ty, ln, size=8.1, rgb=(0.55, 0.22, 0.25))
                ty -= 10.6
            pdf.y = cy_bot - 7.0
        pdf.y -= 6.0

        _draw_riat_section(sec_idx)
        sec_idx += 1

    # --- ELEGIBILIDADE (SE EXISTIR) ---
    if elig:
        pdf.section_heading(
            f"{sec_idx}. Eligibility & Formal Requirements"
            if is_en
            else f"{sec_idx}. Verificação de Elegibilidade e Requisitos Formais"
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
            req_txt = str(e.get("requirement", ""))
            note_txt_e = str(e.get("note", ""))
            note_lines = textwrap.wrap(note_txt_e, width=76) if note_txt_e else []
            eh = 22.0 + len(note_lines) * 10.2
            pdf.ensure_space(eh + 5)
            ey_bot = pdf.y - eh
            pdf.rounded_rect(pdf.MARGIN, ey_bot, w_usable, eh, r=6.0, fill_rgb=white, stroke_rgb=border, line_w=0.55)
            pdf.rounded_rect(pdf.MARGIN + 8, pdf.y - 17.5, 62.0, 13.0, r=6.5, fill_rgb=st_bg, stroke_rgb=st_fg, line_w=0.4)
            pdf.text_centered(pdf.MARGIN + 39.0, pdf.y - 13.8, st_lbl, size=6.8, bold=True, rgb=st_fg)
            pdf.text(pdf.MARGIN + 78, pdf.y - 13.8, req_txt[:72], size=8.6, bold=True, rgb=ink)
            ny = pdf.y - 25.0
            for ln in note_lines:
                pdf.text(pdf.MARGIN + 78, ny, ln, size=7.9, rgb=muted)
                ny -= 10.2
            pdf.y = ey_bot - 5.0
        pdf.y -= 8.0

    # --- PLANO DE MELHORIA PRIORITÁRIO ---
    recs = res.get("recommendations") or []
    if recs:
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
            hdr = f"{rec.get('criterion', '')} - {rec.get('section', '')}"
            iss_lines = textwrap.wrap(f"{'Gap:' if is_en else 'Lacuna:'} {rec['issue']}", width=88) if rec.get("issue") else []
            sug_lines = textwrap.wrap(f"{'Suggestion:' if is_en else 'Sugestão:'} {rec['suggestion']}", width=88) if rec.get("suggestion") else []
            rh = 28.0 + len(iss_lines) * 10.8 + len(sug_lines) * 10.8 + (3.0 if (iss_lines and sug_lines) else 0.0)
            pdf.ensure_space(rh + 6)
            ry_bot = pdf.y - rh
            pdf.rounded_rect(pdf.MARGIN, ry_bot, w_usable, rh, r=7.0, fill_rgb=white, stroke_rgb=border, line_w=0.6)
            pdf.rounded_rect(pdf.MARGIN, ry_bot, 4.0, rh, r=2.0, fill_rgb=pr_fg)

            pdf.rounded_rect(pdf.MARGIN + 11, pdf.y - 18.0, 48.0, 13.0, r=6.5, fill_rgb=pr_bg)
            pdf.text_centered(pdf.MARGIN + 35.0, pdf.y - 14.2, pr_lbl, size=7.0, bold=True, rgb=pr_fg)
            pdf.text(pdf.MARGIN + 66, pdf.y - 14.5, hdr[:70], size=9.0, bold=True, rgb=navy)

            ry_t = pdf.y - 29.0
            for ln in iss_lines:
                pdf.text(pdf.MARGIN + 12, ry_t, ln, size=8.2, rgb=ink)
                ry_t -= 10.8
            if iss_lines and sug_lines:
                ry_t -= 2.0
            for ln in sug_lines:
                pdf.text(pdf.MARGIN + 12, ry_t, ln, size=8.2, rgb=primary_dark)
                ry_t -= 10.8
            pdf.y = ry_bot - 6.5
        pdf.y -= 6.0

    # --- PONTOS FORTES E RISCOS (2 COLUNAS LADO A LADO) ---
    strengths = res.get("strengths") or []
    risks = res.get("risks") or []
    if strengths or risks:
        pdf.section_heading(
            f"{sec_idx}. Strengths & Key Risks"
            if is_en
            else f"{sec_idx}. Pontos Fortes e Principais Riscos"
        )
        col_gap = 12.0
        col_w = (w_usable - col_gap) / 2.0
        s_wrapped = [textwrap.wrap(f"+ {s}", width=42) for s in strengths]
        r_wrapped = [textwrap.wrap(f"- {r}", width=42) for r in risks]
        s_h = 30.0 + sum(len(lines) * 10.8 + 4.0 for lines in s_wrapped)
        r_h = 30.0 + sum(len(lines) * 10.8 + 4.0 for lines in r_wrapped)
        box_h = max(64.0, s_h, r_h)
        pdf.ensure_space(box_h + 8)
        by_bot = pdf.y - box_h

        # Cartão esquerdo: Pontos Fortes
        pdf.rounded_rect(pdf.MARGIN, by_bot, col_w, box_h, r=8.0, fill_rgb=lvl_soft["high"], stroke_rgb=lvl_colors["high"], line_w=0.6)
        pdf.text(pdf.MARGIN + 12, pdf.y - 17, "Proposal Strengths" if is_en else "Pontos Fortes da Candidatura", size=9.4, bold=True, rgb=lvl_colors["high"])
        sy = pdf.y - 31.0
        for lines in s_wrapped:
            for ln in lines:
                pdf.text(pdf.MARGIN + 12, sy, ln, size=8.2, rgb=ink)
                sy -= 10.8
            sy -= 4.0

        # Cartão direito: Riscos
        rx2 = pdf.MARGIN + col_w + col_gap
        pdf.rounded_rect(rx2, by_bot, col_w, box_h, r=8.0, fill_rgb=lvl_soft["low"], stroke_rgb=lvl_colors["low"], line_w=0.6)
        pdf.text(rx2 + 12, pdf.y - 17, "Rejection / Penalty Risks" if is_en else "Riscos de Exclusão ou Penalização", size=9.4, bold=True, rgb=lvl_colors["low"])
        ry2 = pdf.y - 31.0
        for lines in r_wrapped:
            for ln in lines:
                pdf.text(rx2 + 12, ry2, ln, size=8.2, rgb=ink)
                ry2 -= 10.8
            ry2 -= 4.0
        pdf.y = by_bot - 10.0

    return pdf.build("RIATOTAI - AI Grant Proposal & Tender Analysis")
