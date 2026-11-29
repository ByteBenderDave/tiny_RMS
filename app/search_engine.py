import io
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np
from pypdf import PdfReader
from rapidfuzz import fuzz

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384

_embedder = None


def _get_cache_dir() -> str:
    env_cache = os.environ.get("FASTEMBED_CACHE_PATH")
    if env_cache:
        Path(env_cache).mkdir(parents=True, exist_ok=True)
        return env_cache
    docker_cache = Path("/opt/fastembed_cache")
    if docker_cache.exists():
        return str(docker_cache)
    local_cache = Path.home() / ".cache" / "tiny_rms_fastembed"
    local_cache.mkdir(parents=True, exist_ok=True)
    return str(local_cache)


def get_embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding

        _embedder = TextEmbedding(model_name=MODEL_NAME, cache_dir=_get_cache_dir())
    return _embedder


def _normalize_vec(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 1e-9:
        arr = arr / norm
    return arr


def embed_texts(texts: List[str]) -> np.ndarray:
    if not texts:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
    model = get_embedder()
    raw_vecs = list(model.embed(texts))
    out = np.zeros((len(raw_vecs), EMBEDDING_DIM), dtype=np.float32)
    for idx, v in enumerate(raw_vecs):
        out[idx] = _normalize_vec(v)
    return out


def extract_pdf_text_bytes(pdf_bytes: bytes, max_pages: int = 20, max_chars: int = 30000) -> str:
    if not pdf_bytes:
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        chunks: List[str] = []
        total_len = 0
        for page in reader.pages[:max_pages]:
            txt = page.extract_text() or ""
            txt = re.sub(r"\s+", " ", txt).strip()
            if txt:
                chunks.append(txt)
                total_len += len(txt)
                if total_len >= max_chars:
                    break
        joined = " ".join(chunks)
        return joined[:max_chars]
    except Exception:
        return ""


def extract_pdf_text(file_path: Path, max_pages: int = 20, max_chars: int = 30000) -> str:
    if not file_path.exists() or file_path.suffix.lower() != ".pdf":
        return ""
    try:
        return extract_pdf_text_bytes(file_path.read_bytes(), max_pages=max_pages, max_chars=max_chars)
    except Exception:
        return ""


def build_item_passages(item, location_path: str = "") -> Tuple[str, str]:
    """Return (short_identity_passage, full_context_passage) for dual-vector encoding."""
    cat_name = item.category.name if getattr(item, "category", None) else ""
    title_parts = [item.name or ""]
    if cat_name:
        title_parts.append(cat_name)
    if item.tags:
        title_parts.append(item.tags)
    short_passage = " ".join(p.strip() for p in title_parts if p and p.strip())

    attr_pairs = ", ".join(f"{k}: {v}" for k, v in (item.attributes or {}).items() if v is not None)
    pdf_summaries = []
    for att in getattr(item, "attachments", []) or []:
        ext_txt = getattr(att, "extracted_text", "") or ""
        if ext_txt:
            pdf_summaries.append(ext_txt[:500])
    pdf_header = " ".join(pdf_summaries)[:600]

    full_parts = [
        item.name or "",
        item.sku_mpn or "",
        cat_name,
        item.tags or "",
        item.description or "",
        attr_pairs,
        location_path or "",
        item.bin_detail or "",
        pdf_header,
    ]
    full_passage = " — ".join(p.strip() for p in full_parts if p and p.strip())
    return short_passage or item.name, full_passage or short_passage or item.name


def compute_item_embedding_blob(item, location_path: str = "") -> bytes:
    short_p, full_p = build_item_passages(item, location_path)
    vecs = embed_texts([short_p, full_p])
    # Pack [vec_title (384), vec_full (384)] = 768 float32s (3072 bytes)
    packed = np.concatenate([vecs[0], vecs[1]]).astype(np.float32)
    return packed.tobytes()


def unpack_item_embedding_blob(blob: Optional[bytes]) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    if not blob:
        return None
    arr = np.frombuffer(blob, dtype=np.float32)
    if arr.size == EMBEDDING_DIM * 2:
        return arr[:EMBEDDING_DIM], arr[EMBEDDING_DIM:]
    if arr.size == EMBEDDING_DIM:
        return arr, arr
    return None


def _alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _find_datasheet_match(query_lower: str, query_tokens: List[str], item) -> Tuple[float, str]:
    attachments = getattr(item, "attachments", []) or []
    for att in attachments:
        txt = getattr(att, "extracted_text", "") or ""
        if not txt:
            continue
        txt_lower = txt.lower()
        pos = txt_lower.find(query_lower)
        if pos != -1:
            start = max(0, pos - 40)
            end = min(len(txt), pos + len(query_lower) + 70)
            snippet = txt[start:end].strip()
            return 0.90, f"{att.filename}: ...{snippet}..."

        sig_tokens = [t for t in query_tokens if len(t) >= 2]
        if sig_tokens and all(t in txt_lower for t in sig_tokens):
            first_pos = txt_lower.find(sig_tokens[0])
            start = max(0, first_pos - 35)
            end = min(len(txt), first_pos + 90)
            snippet = txt[start:end].strip()
            return 0.85, f"{att.filename}: ...{snippet}..."
    return 0.0, ""


def rank_items(query: str, items: list, get_full_path) -> List[Tuple[object, dict]]:
    q_clean = (query or "").strip()
    if not q_clean or not items:
        return [(it, None) for it in items]

    q_lower = q_clean.lower()
    q_alnum = _alnum(q_clean)
    q_tokens = [t for t in re.split(r"\s+", q_lower) if t]

    # Encode query vector once (for semantic similarity)
    q_vec: Optional[np.ndarray] = None
    if len(q_clean) >= 3:
        try:
            q_vec = embed_texts([q_clean])[0]
        except Exception:
            q_vec = None

    SEMANTIC_THRESHOLD = 0.40
    SEMANTIC_WITH_EXACT_THRESHOLD = 0.65
    scored_results: List[Tuple[float, object, dict]] = []

    for item in items:
        loc_path = get_full_path(item.location_id)
        cat_name = item.category.name if item.category else ""
        attr_text = " ".join(f"{k} {v}" for k, v in (item.attributes or {}).items() if v is not None)

        name_lower = (item.name or "").lower()
        sku_lower = (item.sku_mpn or "").lower()
        primary_text = f"{name_lower} {sku_lower}"
        meta_text = " ".join(
            [
                item.description or "",
                cat_name,
                item.tags or "",
                item.supplier_name or "",
                attr_text,
            ]
        ).lower()
        location_text = f"{loc_path} {item.bin_detail or ''}".lower()
        all_field_text = f"{primary_text} {meta_text} {location_text}"

        # 1. Exact & Normalized Alphanumeric MPN/Field Signal (tiered by field importance)
        exact_score = 0.0
        if q_lower == name_lower or (sku_lower and q_lower == sku_lower):
            exact_score = 1.0
        elif name_lower.startswith(q_lower) or re.search(rf"\b{re.escape(q_lower)}\b", name_lower):
            exact_score = 0.97
        elif q_lower in primary_text:
            exact_score = 0.94
        elif q_alnum and len(q_alnum) >= 3 and q_alnum in _alnum(primary_text):
            exact_score = 0.91
        elif len(q_tokens) > 1 and all(tok in primary_text for tok in q_tokens):
            exact_score = 0.90
        elif q_lower in meta_text:
            exact_score = 0.85
        elif len(q_tokens) > 1 and all(tok in f"{primary_text} {meta_text}" for tok in q_tokens):
            exact_score = 0.82
        elif q_lower in location_text or (len(q_tokens) > 1 and all(tok in all_field_text for tok in q_tokens)):
            exact_score = 0.76

        # 2. Datasheet PDF Full-Text Signal
        ds_score, ds_snippet = _find_datasheet_match(q_lower, q_tokens, item)
        if ds_score > 0:
            ds_score = min(0.83, ds_score * 0.90)

        # 3. RapidFuzz Typo-Tolerance Signal (word/title similarity, avoid partial-substring noise)
        fuzzy_score = 0.0
        if len(q_lower) >= 4 and exact_score == 0.0:
            name_tokens = [t for t in re.split(r"[^a-z0-9]+", name_lower) if len(t) >= 3]
            token_fuzz = max((fuzz.ratio(q_lower, tok) for tok in name_tokens), default=0.0)
            full_fuzz = fuzz.token_set_ratio(q_lower, f"{name_lower} {item.tags or ''}".lower())
            sku_fuzz = fuzz.ratio(q_alnum, _alnum(sku_lower)) if sku_lower and len(q_alnum) >= 4 else 0.0
            best_fuzz = max(token_fuzz, full_fuzz, sku_fuzz)
            if best_fuzz >= 84.0:
                fuzzy_score = 0.60 + (best_fuzz - 84.0) / 16.0 * 0.14  # maps 84..100 -> 0.60..0.74

        # 4. Multilingual Neural Semantic Similarity Signal
        sem_cosine = 0.0
        sem_score = 0.0
        if q_vec is not None:
            unpacked = unpack_item_embedding_blob(getattr(item, "embedding_blob", None))
            if unpacked is not None:
                v_title, v_full = unpacked
                cos_title = float(np.dot(v_title, q_vec))
                cos_full = float(np.dot(v_full, q_vec))
                sem_cosine = max(cos_title, cos_full * 0.96)
                if sem_cosine >= SEMANTIC_THRESHOLD:
                    # Keep semantic-only matches strictly below exact/location/fuzzy matches
                    sem_score = 0.40 + (sem_cosine - SEMANTIC_THRESHOLD) / (1.0 - SEMANTIC_THRESHOLD) * 0.18

        best_score = max(exact_score, ds_score, fuzzy_score, sem_score)
        if best_score <= 0.0:
            continue

        # Small tie-breaker boost within the same tier when multiple signals agree
        combined_score = min(
            1.0,
            best_score + 0.01 * sum(1 for s in (exact_score, ds_score, fuzzy_score, sem_score) if s > 0),
        )

        if exact_score >= max(ds_score, fuzzy_score, sem_score):
            meta = {
                "score": round(combined_score, 3),
                "match_type": "exact",
                "match_label": "Exact",
                "snippet": "",
            }
        elif ds_score >= max(fuzzy_score, sem_score):
            meta = {
                "score": round(combined_score, 3),
                "match_type": "datasheet",
                "match_label": "Datasheet",
                "snippet": ds_snippet,
            }
        elif fuzzy_score >= sem_score and fuzzy_score >= 0.60:
            meta = {
                "score": round(combined_score, 3),
                "match_type": "fuzzy",
                "match_label": "Fuzzy",
                "snippet": "",
            }
        else:
            pct = int(round(max(0.0, min(1.0, sem_cosine)) * 100))
            meta = {
                "score": round(combined_score, 3),
                "match_type": "semantic",
                "match_label": f"Semantic {pct}%",
                "snippet": "",
                "_sem_cosine": sem_cosine,
            }

        scored_results.append((combined_score, item, meta))

    # If exact/primary matches exist, prune weak semantic-only noise
    has_strong_exact = any(m["match_type"] == "exact" and s >= 0.85 for s, _, m in scored_results)
    if has_strong_exact:
        scored_results = [
            (s, it, m)
            for s, it, m in scored_results
            if m["match_type"] != "semantic" or m.get("_sem_cosine", 0.0) >= SEMANTIC_WITH_EXACT_THRESHOLD
        ]

    for _, _, m in scored_results:
        m.pop("_sem_cosine", None)

    scored_results.sort(key=lambda entry: (entry[0], entry[1].name.lower()), reverse=True)
    return [(it, meta) for _, it, meta in scored_results]
