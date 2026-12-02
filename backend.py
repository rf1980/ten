"""Backend do RIATOTAI — Analisador IA de Candidaturas e Editais (Gemini API + SQLite + PDF)."""

from __future__ import annotations

import base64
import io
import json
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


def _fallback_analysis(
    call_text: str,
    proposal_text: str,
    lang: str,
    has_call: bool = True,
) -> dict[str, Any]:
    """Análise heurística local de recurso caso a Gemini API esteja indisponível."""
    is_en = lang == "EN"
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
    if has_call:
        docs_desc = (
            "You will receive:\n"
            "1. DOCUMENT 1: The Funding Call / Tender Notice (Edital / Aviso do Concurso).\n"
            "2. DOCUMENT 2: The Candidate's Proposal / Application (Candidatura).\n"
            "3. DOCUMENT 3 (optional): The INESC TEC RIAT maturity assessment output.\n\n"
            "TASK:\n"
            "First, inspect Document 1 carefully to check whether it explicitly specifies official merit/evaluation criteria.\n"
            "A) Official Funding Call Evaluation:\n"
            "   - If Document 1 EXPLICITLY defines official merit/evaluation criteria, evaluate the Proposal against EVERY one of those criteria in `criteria_evaluation`.\n"
            "   - If Document 1 does NOT specify explicit evaluation criteria, you MUST return `criteria_evaluation` as an empty list `[]` (DO NOT invent generic criteria!).\n"
            "   - Populate `eligibility_checks` ONLY with explicit mandatory eligibility requirements found in Document 1 (or `[]` if none are stated).\n"
            "B) 16 RIAT Dimensions Evaluation (ALWAYS REQUIRED):\n"
            f"   - Score the Proposal across ALL 16 Responsible Innovation (RIAT) dimensions ({riat_keys_str}), identifying explicit evidence and concrete gaps for each.\n"
            "   - If `criteria_evaluation` is empty (because Document 1 does not specify evaluation criteria), base `overall_score` and `recommendations` exclusively on the 16 RIAT dimensions.\n"
            "Do NOT include UN SDGs. Cite specific gaps or sections and give actionable improvement recommendations to maximize approval chances.\n\n"
        )
    else:
        docs_desc = (
            "You will receive:\n"
            "1. DOCUMENT 1: The Candidate's Proposal / Application (Candidatura). (NO Funding Call / Tender Notice was provided.)\n"
            "2. DOCUMENT 2 (optional): The INESC TEC RIAT maturity assessment output.\n\n"
            "TASK:\n"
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
        overall = float(parsed.get("overall_score", 50.0))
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
        if self.y - needed < self.MARGIN + 24:
            self.new_page()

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
                f"0.6 w 0.87 0.89 0.90 RG {self.MARGIN:.2f} 34.00 m {self.PAGE_W - self.MARGIN:.2f} 34.00 l S\n".encode("ascii")
            )
            buf.extend(b"BT /F1 8.0 Tf 0.42 0.46 0.49 rg 1 0 0 1 44.00 22.00 Tm (")
            buf.extend(_pdf_escape(footer_label))
            buf.extend(b") Tj ET\n")
            buf.extend(f"BT /F1 8.0 Tf 0.42 0.46 0.49 rg 1 0 0 1 {self.PAGE_W - 88:.2f} 22.00 Tm (".encode("ascii"))
            buf.extend(_pdf_escape(f"{idx} / {total_pages}"))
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
    """Gera o relatório executivo em PDF A4 para uma análise de Edital + Candidatura."""
    is_en = lang == "EN"
    res = analysis["result"]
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
    lvl_key = analysis["level_key"]
    lvl_rgb = lvl_colors.get(lvl_key, primary)
    lvl_name = lvl_names["EN" if is_en else "PT"][lvl_key]

    # Cabeçalho
    pdf.rect(0, pdf.PAGE_H - 86, pdf.PAGE_W, 86, fill_rgb=navy)
    pdf.rect(0, pdf.PAGE_H - 90, pdf.PAGE_W, 4, fill_rgb=primary)
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 36, "RIATOTAI", size=20, bold=True, rgb=white)
    sub = (
        "AI Grant Proposal & Tender Analysis Report"
        if is_en
        else "Relatório de Análise IA de Candidatura vs. Edital"
    )
    pdf.text(pdf.MARGIN, pdf.PAGE_H - 56, sub, size=10, rgb=(0.369, 0.769, 0.918))
    date_str = str(analysis["created_at"])[:10]
    code_lbl = f"Code: {analysis['code']} | {date_str}" if is_en else f"Código: {analysis['code']} | {date_str}"
    pdf.text(pdf.PAGE_W - pdf.MARGIN - 165, pdf.PAGE_H - 36, code_lbl, size=9.5, bold=True, rgb=white)
    pdf.y = pdf.PAGE_H - 114

    # Caixa de Score
    pdf.rect(pdf.MARGIN, pdf.y - 54, w_usable, 60, fill_rgb=soft, stroke_rgb=primary, line_w=1.0)
    score_lbl = "Estimated Alignment & Success Readiness" if is_en else "Índice de Alinhamento e Prontidão da Candidatura"
    pdf.text(pdf.MARGIN + 14, pdf.y - 14, score_lbl, size=9.5, bold=True, rgb=navy)
    pdf.text(pdf.MARGIN + 14, pdf.y - 38, f"{analysis['overall_score']:.1f}%", size=20, bold=True, rgb=primary)
    pdf.rect(pdf.PAGE_W - pdf.MARGIN - 145, pdf.y - 38, 130, 26, fill_rgb=lvl_rgb)
    pdf.text(pdf.PAGE_W - pdf.MARGIN - 132, pdf.y - 29, f"{'LEVEL' if is_en else 'NÍVEL'}: {lvl_name}", size=10, bold=True, rgb=white)
    pdf.y -= 72

    # 1. Contexto
    pdf.text(pdf.MARGIN, pdf.y, "1. Context & Executive Summary" if is_en else "1. Contexto e Síntese Executiva", size=12, bold=True, rgb=navy)
    pdf.y -= 16
    call_sum = res.get("call_summary") or {}
    meta = [
        ("Company" if is_en else "Empresa", f"{analysis['company_name']} (NIF: {analysis['company_nif']})"),
        ("Analysis" if is_en else "Análise", analysis["title"]),
        ("Funding Call" if is_en else "Edital / Aviso", str(call_sum.get("call_name") or analysis["call_filename"] or "N/D")),
        ("Funding Entity" if is_en else "Entidade", str(call_sum.get("funding_entity") or "N/D")),
    ]
    for k, v in meta:
        pdf.ensure_space(15)
        pdf.text(pdf.MARGIN, pdf.y, f"{k}:", size=9.2, bold=True, rgb=muted)
        pdf.text(pdf.MARGIN + 105, pdf.y, v[:84], size=9.2, rgb=ink)
        pdf.y -= 14
    pdf.y -= 4
    if res.get("approval_outlook"):
        pdf.wrapped_text(pdf.MARGIN, str(res["approval_outlook"]), width_chars=90, size=9.3, leading=13.0, rgb=ink)
    pdf.y -= 8

    # 2. Critérios de Avaliação do Edital
    criteria = res.get("criteria_evaluation") or []
    eval_mode = res.get("evaluation_mode") or ("call_and_riat" if criteria else "riat_only")
    pdf.ensure_space(34)
    pdf.text(pdf.MARGIN, pdf.y, "2. Evaluation by Official Call Criteria" if is_en else "2. Avaliação por Critérios Oficiais do Edital", size=12, bold=True, rgb=navy)
    pdf.y -= 18
    if criteria:
        for item in criteria:
            pdf.ensure_space(28)
            score = max(0.0, min(100.0, float(item.get("score", 0))))
            bar_x = pdf.MARGIN + 205
            bar_w = 215.0
            fill_w = bar_w * (score / 100.0)
            bar_rgb = lvl_colors["high"] if score >= 75 else (lvl_colors["mid"] if score >= 50 else lvl_colors["low"])
            cname = str(item.get("criterion", ""))[:36]
            pdf.text(pdf.MARGIN, pdf.y, cname, size=9.2, bold=True, rgb=ink)
            pdf.rect(bar_x, pdf.y - 1, bar_w, 8, fill_rgb=(0.91, 0.93, 0.95), stroke_rgb=border, line_w=0.4)
            pdf.rect(bar_x, pdf.y - 1, fill_w, 8, fill_rgb=bar_rgb)
            pdf.text(bar_x + bar_w + 10, pdf.y, f"{score:.0f}%", size=9.2, bold=True, rgb=ink)
            pdf.y -= 14
            if item.get("gap"):
                pdf.wrapped_text(pdf.MARGIN + 8, f"Gap: {item['gap']}", width_chars=86, size=8.4, leading=11.0, rgb=muted)
            pdf.y -= 3
    else:
        if eval_mode == "riat_only_no_call_criteria":
            no_crit_msg = (
                "The uploaded funding call does not specify official evaluation criteria. Evaluation was performed exclusively against the 16 RIAT Dimensions."
                if is_en
                else "O edital submetido nao especifica criterios oficiais de avaliacao. A avaliacao foi efetuada exclusivamente segundo as 16 Dimensoes RIAT."
            )
        else:
            no_crit_msg = (
                "No funding call was uploaded. Evaluation was performed exclusively against the 16 RIAT Dimensions."
                if is_en
                else "Nao foi submetido nenhum edital. A avaliacao foi efetuada exclusivamente segundo as 16 Dimensoes RIAT."
            )
        pdf.wrapped_text(pdf.MARGIN, no_crit_msg, width_chars=90, size=9.0, leading=12.5, rgb=muted)
        pdf.y -= 6

    # 3. Avaliação das 16 Dimensões RIAT
    riat_dims = res.get("riat_dimensions") or []
    if riat_dims:
        pdf.ensure_space(36)
        pdf.text(pdf.MARGIN, pdf.y, "3. Evaluation of the 16 RIAT Dimensions" if is_en else "3. Avaliação das 16 Dimensões RIAT", size=12, bold=True, rgb=navy)
        pdf.y -= 18
        lang_key = "EN" if is_en else "PT"
        for item in riat_dims:
            pdf.ensure_space(16)
            dim_key = str(item.get("dimension", ""))
            dim_meta = RIAT_DIMENSIONS.get(dim_key)
            dim_lbl = f"{dim_meta['code']} {dim_meta['label'][lang_key]}" if dim_meta else dim_key
            score = max(0.0, min(100.0, float(item.get("score", 0))))
            bar_x = pdf.MARGIN + 185
            bar_w = 235.0
            fill_w = bar_w * (score / 100.0)
            bar_rgb = lvl_colors["high"] if score >= 75 else (lvl_colors["mid"] if score >= 50 else lvl_colors["low"])
            pdf.text(pdf.MARGIN, pdf.y, dim_lbl[:32], size=8.8, bold=True, rgb=ink)
            pdf.rect(bar_x, pdf.y - 1, bar_w, 7, fill_rgb=(0.91, 0.93, 0.95), stroke_rgb=border, line_w=0.4)
            pdf.rect(bar_x, pdf.y - 1, fill_w, 7, fill_rgb=bar_rgb)
            pdf.text(bar_x + bar_w + 10, pdf.y, f"{score:.0f}%", size=8.8, bold=True, rgb=ink)
            pdf.y -= 14
        pdf.y -= 6

    # 4. Plano de Melhoria Prioritário
    recs = res.get("recommendations") or []
    pdf.ensure_space(34)
    pdf.text(pdf.MARGIN, pdf.y, "4. Priority Improvement Plan" if is_en else "4. Plano de Melhoria Prioritário", size=12, bold=True, rgb=navy)
    pdf.y -= 16
    for rec in recs:
        prio = str(rec.get("priority", "media")).upper()
        sec = str(rec.get("section", ""))
        crit = str(rec.get("criterion", ""))
        pdf.ensure_space(40)
        pdf.text(pdf.MARGIN, pdf.y, f"[{prio}] {crit} - {sec}"[:88], size=9.6, bold=True, rgb=primary)
        pdf.y -= 12.5
        if rec.get("issue"):
            pdf.wrapped_text(pdf.MARGIN + 10, str(rec["issue"]), width_chars=86, size=8.8, leading=11.5, rgb=ink)
        if rec.get("suggestion"):
            pdf.wrapped_text(pdf.MARGIN + 10, f"Sugestao: {rec['suggestion']}" if not is_en else f"Suggestion: {rec['suggestion']}", width_chars=86, size=8.8, leading=11.5, rgb=muted)
        pdf.y -= 4

    # 5. Pontos Fortes e Riscos
    strengths = res.get("strengths") or []
    risks = res.get("risks") or []
    if strengths or risks:
        pdf.ensure_space(34)
        pdf.text(pdf.MARGIN, pdf.y, "5. Strengths & Key Risks" if is_en else "5. Pontos Fortes e Principais Riscos", size=12, bold=True, rgb=navy)
        pdf.y -= 15
        for s in strengths:
            pdf.wrapped_text(pdf.MARGIN + 8, f"+ {s}", width_chars=88, size=8.8, leading=11.5, rgb=lvl_colors["high"])
        pdf.y -= 4
        for r in risks:
            pdf.wrapped_text(pdf.MARGIN + 8, f"- {r}", width_chars=88, size=8.8, leading=11.5, rgb=lvl_colors["low"])

    return pdf.build("RIATOTAI - AI Grant Proposal & Tender Analysis")
