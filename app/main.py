import base64
import csv
import io
import json
import os
import re
import secrets
import sqlite3
import tempfile
import uuid
import mimetypes
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageOps
import qrcode
import qrcode.image.svg
from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
    Body,
    Response,
    Request,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db, SessionLocal, UPLOAD_DIR, DATA_DIR, DB_PATH
from app.models import (
    User,
    Location,
    Category,
    Item,
    Attachment,
    Project,
    ProjectItem,
    StockLog,
    ApiKey,
    SystemSetting,
    utcnow,
)
from app.schemas import (
    LoginRequest,
    PasswordChangeRequest,
    UserCreate,
    UserOut,
    LocationCreate,
    LocationUpdate,
    CategoryCreate,
    CategoryUpdate,
    ItemCreate,
    ItemUpdate,
    StockAdjustRequest,
    StockMovementRequest,
    ItemPurgeRequest,
    ItemCheckoutRequest,
    ProjectCloneRequest,
    ApiKeyCreate,
    AIIngestItemInput,
    AIItemManageRequest,
    ProjectCreate,
    ProjectUpdate,
    ProjectItemInput,
    FinishedItemSpec,
    ProjectStatusTransition,
)
from app.auth import (
    COOKIE_NAME,
    verify_password,
    hash_password,
    create_access_token,
    get_current_user,
    require_admin,
    require_write_user,
    ensure_default_admin,
    ensure_guest_user,
    generate_api_key,
)
from app.search_engine import (
    compute_item_embedding_blob,
    extract_pdf_text,
    extract_pdf_text_bytes,
    rank_items,
)

MAX_IMAGE_BYTES = 1_048_576  # 1 MB strict cap


def resize_image_to_max_1mb(raw_bytes: bytes, max_bytes: int = MAX_IMAGE_BYTES) -> Tuple[bytes, str]:
    """Open any uploaded/snapped image, fix EXIF orientation, and resize/compress to <= 1 MB."""
    if not raw_bytes:
        raise ValueError("Empty image file")
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
    except Exception as exc:
        raise ValueError("Invalid or unsupported image format") from exc

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        alpha_img = img.convert("RGBA")
        bg = Image.new("RGB", alpha_img.size, (255, 255, 255))
        bg.paste(alpha_img, mask=alpha_img.split()[3])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")

    # Initial reasonable cap on ultra-high-megapixel camera captures (e.g. 48MP -> 1920px max edge)
    max_edge = 1920
    if max(img.size) > max_edge:
        img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

    # Iteratively compress quality and, if still needed, scale down dimensions until <= max_bytes
    work_img = img
    for _ in range(6):
        for quality in (88, 78, 68, 58, 48, 38):
            buf = io.BytesIO()
            work_img.save(buf, format="JPEG", quality=quality, optimize=True)
            data = buf.getvalue()
            if len(data) <= max_bytes:
                return data, "image/jpeg"
        # Reduce dimensions by 20% and retry quality loop
        new_w = max(160, int(work_img.width * 0.8))
        new_h = max(160, int(work_img.height * 0.8))
        work_img = work_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    work_img.save(buf, format="JPEG", quality=30, optimize=True)
    return buf.getvalue(), "image/jpeg"

app = FastAPI(
    title="tiny_RMS",
    description="Lightweight Hobby Inventory & Project Resource Management System",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def disable_static_and_html_cache(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/mobile") or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def init_db_and_defaults():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        cols = [row[1] for row in db.execute(text("PRAGMA table_info(items);")).fetchall()]
        if "track_stock" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN track_stock BOOLEAN NOT NULL DEFAULT 1;"))
            db.commit()
        if "embedding_blob" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN embedding_blob BLOB;"))
            db.commit()
        if "image_blob" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN image_blob BLOB;"))
            db.commit()
        if "image_mime" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN image_mime VARCHAR(64) NOT NULL DEFAULT '';"))
            db.commit()
        if "image_size" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN image_size INTEGER NOT NULL DEFAULT 0;"))
            db.commit()
        if "unit_price" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN unit_price REAL NOT NULL DEFAULT 0.0;"))
            db.commit()
        if "checked_out_by" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN checked_out_by VARCHAR(120) NOT NULL DEFAULT '';"))
            db.commit()
        if "checked_out_note" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN checked_out_note VARCHAR(300) NOT NULL DEFAULT '';"))
            db.commit()
        if "checked_out_at" not in cols:
            db.execute(text("ALTER TABLE items ADD COLUMN checked_out_at DATETIME;"))
            db.commit()

        att_cols = [row[1] for row in db.execute(text("PRAGMA table_info(attachments);")).fetchall()]
        if "extracted_text" not in att_cols:
            db.execute(text("ALTER TABLE attachments ADD COLUMN extracted_text TEXT NOT NULL DEFAULT '';"))
            db.commit()
        if "file_blob" not in att_cols:
            db.execute(text("ALTER TABLE attachments ADD COLUMN file_blob BLOB;"))
            db.commit()

        log_cols = [row[1] for row in db.execute(text("PRAGMA table_info(stock_logs);")).fetchall()]
        if "movement_type" not in log_cols:
            db.execute(text("ALTER TABLE stock_logs ADD COLUMN movement_type VARCHAR(32) NOT NULL DEFAULT 'ADJUST';"))
            db.commit()

        proj_cols = [row[1] for row in db.execute(text("PRAGMA table_info(projects);")).fetchall()]
        if "deduct_stock" not in proj_cols:
            db.execute(text("ALTER TABLE projects ADD COLUMN deduct_stock BOOLEAN NOT NULL DEFAULT 0;"))
            db.commit()
        if "produced_item_id" not in proj_cols:
            db.execute(text("ALTER TABLE projects ADD COLUMN produced_item_id INTEGER REFERENCES items(id) ON DELETE SET NULL;"))
            db.commit()

        pi_cols = [row[1] for row in db.execute(text("PRAGMA table_info(project_items);")).fetchall()]
        added_pi_consumed = False
        if "quantity_consumed" not in pi_cols:
            db.execute(text("ALTER TABLE project_items ADD COLUMN quantity_consumed INTEGER NOT NULL DEFAULT 0;"))
            db.commit()
            added_pi_consumed = True
        if "consumed_at" not in pi_cols:
            db.execute(text("ALTER TABLE project_items ADD COLUMN consumed_at DATETIME;"))
            db.commit()

        if added_pi_consumed:
            comp_projects = db.query(Project).filter(Project.status == "COMPLETED").all()
            for cp in comp_projects:
                for cpi in cp.items:
                    if (cpi.quantity_consumed or 0) == 0:
                        cpi.quantity_consumed = cpi.quantity_required
                        cpi.consumed_at = cp.updated_at
            if comp_projects:
                db.commit()

        ensure_default_admin(db)

        # Migrate any legacy disk-stored attachments into SQLite file_blob
        legacy_atts = db.query(Attachment).filter(Attachment.file_blob.is_(None)).all()
        for att in legacy_atts:
            disk_file = UPLOAD_DIR / att.stored_name
            if disk_file.exists():
                att.file_blob = disk_file.read_bytes()
        if legacy_atts:
            db.commit()

        # Backfill missing PDF text and semantic embeddings for existing records
        unindexed_pdfs = (
            db.query(Attachment)
            .filter((Attachment.extracted_text == "") | (Attachment.extracted_text.is_(None)))
            .all()
        )
        dirty_item_ids: Set[int] = set()
        for att in unindexed_pdfs:
            if att.filename.lower().endswith(".pdf") or att.mime_type == "application/pdf":
                txt = (
                    extract_pdf_text_bytes(att.file_blob)
                    if att.file_blob
                    else extract_pdf_text(UPLOAD_DIR / att.stored_name)
                )
                if txt:
                    att.extracted_text = txt
                    dirty_item_ids.add(att.item_id)
        if dirty_item_ids:
            db.commit()

        items_to_index = (
            db.query(Item)
            .filter((Item.embedding_blob.is_(None)) | (Item.id.in_(dirty_item_ids)))
            .all()
        )
        if items_to_index:
            _, _, _, get_full_path, _ = build_location_maps(db)
            for it in items_to_index:
                it.embedding_blob = compute_item_embedding_blob(it, get_full_path(it.location_id))
            db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Helpers for Locations & Serialization
# ---------------------------------------------------------------------------
def build_location_maps(db: Session):
    locations = db.query(Location).all()
    by_id: Dict[int, Location] = {loc.id: loc for loc in locations}
    children_map: Dict[Optional[int], List[Location]] = {}
    for loc in locations:
        children_map.setdefault(loc.parent_id, []).append(loc)

    def get_full_path(loc_id: Optional[int]) -> str:
        if not loc_id or loc_id not in by_id:
            return ""
        parts = []
        curr = by_id.get(loc_id)
        visited = set()
        while curr and curr.id not in visited:
            visited.add(curr.id)
            parts.append(curr.name)
            curr = by_id.get(curr.parent_id) if curr.parent_id else None
        return " / ".join(reversed(parts))

    def get_subtree_ids(root_id: int) -> Set[int]:
        result = {root_id}
        stack = [root_id]
        while stack:
            curr_id = stack.pop()
            for child in children_map.get(curr_id, []):
                if child.id not in result:
                    result.add(child.id)
                    stack.append(child.id)
        return result

    return locations, by_id, children_map, get_full_path, get_subtree_ids


init_db_and_defaults()


def serialize_item_summary(item: Item, get_full_path) -> dict:
    tracked = bool(item.track_stock)
    avail = item.quantity_available if tracked else 0
    total = item.quantity_total if tracked else 0
    if not tracked:
        status_label = "Location Only (No Stock)"
        in_stock = None
    elif avail > 0:
        status_label = f"In Stock ({avail} {item.unit})"
        in_stock = True
    else:
        status_label = f"Not in Stock (0 {item.unit})"
        in_stock = False
    return {
        "id": item.id,
        "name": item.name,
        "sku_mpn": item.sku_mpn,
        "location_path": get_full_path(item.location_id),
        "bin_detail": item.bin_detail,
        "track_stock": tracked,
        "quantity_total": total,
        "quantity_available": avail,
        "unit": item.unit,
        "in_stock": in_stock,
        "stock_status_label": status_label,
    }


def serialize_item(
    item: Item,
    get_full_path,
    search_meta: Optional[dict] = None,
    include_traceability: bool = False,
) -> dict:
    tracked = bool(item.track_stock)
    available = item.quantity_available if tracked else 0
    has_img = bool(item.image_blob)
    ver = int(item.updated_at.timestamp() * 1000) if item.updated_at else 0
    origin_list = list(getattr(item, "origin_projects", []) or [])
    pi_list = list(item.project_items or [])
    u_price = round(float(item.unit_price or 0.0), 4)
    qty_for_val = item.quantity_total if tracked else 1
    total_val = round(u_price * qty_for_val, 2)
    co_by = (item.checked_out_by or "").strip()

    payload = {
        "id": item.id,
        "name": item.name,
        "sku_mpn": item.sku_mpn,
        "description": item.description,
        "category_id": item.category_id,
        "category_name": item.category.name if item.category else None,
        "category_color": item.category.color if item.category else "#64748b",
        "location_id": item.location_id,
        "location_name": item.location.name if item.location else None,
        "location_path": get_full_path(item.location_id),
        "bin_detail": item.bin_detail,
        "track_stock": tracked,
        "quantity_total": item.quantity_total if tracked else 0,
        "quantity_reserved": item.quantity_reserved if tracked else 0,
        "quantity_available": available,
        "min_stock": item.min_stock if tracked else 0,
        "is_low_stock": tracked and item.min_stock > 0 and available < item.min_stock,
        "unit": item.unit,
        "unit_price": u_price,
        "total_value": total_val,
        "is_checked_out": bool(co_by),
        "checked_out_by": co_by,
        "checked_out_note": item.checked_out_note or "",
        "checked_out_at": item.checked_out_at.isoformat() if item.checked_out_at else None,
        "supplier_name": item.supplier_name,
        "supplier_url": item.supplier_url,
        "datasheet_url": item.datasheet_url,
        "tags": item.tags,
        "attributes": item.attributes or {},
        "has_image": has_img,
        "image_size": item.image_size or 0,
        "image_url": f"/api/items/{item.id}/image?v={ver}" if has_img else None,
        "search_meta": search_meta,
        "used_in_count": len(pi_list),
        "built_from_count": len(origin_list),
        "attachments": [
            {
                "id": a.id,
                "filename": a.filename,
                "mime_type": a.mime_type,
                "size_bytes": a.size_bytes,
                "uploaded_at": a.uploaded_at.isoformat(),
                "url": f"/api/attachments/{a.id}/file",
            }
            for a in item.attachments
        ],
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }

    if include_traceability:
        payload["scrapped_total"] = sum(
            -l.delta for l in (item.stock_logs or []) if (l.movement_type or "") == "SCRAP" and l.delta < 0
        )

        # 1. Where-Used: Projects & finished items where this item was used / planned
        sorted_pis = sorted(
            [p for p in pi_list if p.project is not None],
            key=lambda p: (p.consumed_at or p.project.updated_at or p.project.created_at),
            reverse=True,
        )
        used_in = []
        for pi in sorted_pis:
            proj = pi.project
            prod = proj.produced_item
            ts = pi.consumed_at or proj.updated_at or proj.created_at
            used_in.append(
                {
                    "project_id": proj.id,
                    "project_name": proj.name,
                    "project_status": proj.status,
                    "quantity_required": pi.quantity_required,
                    "quantity_consumed": pi.quantity_consumed or 0,
                    "unit": item.unit,
                    "notes": pi.notes,
                    "used_at": ts.isoformat() if ts else None,
                    "produced_item": serialize_item_summary(prod, get_full_path) if prod else None,
                }
            )
        payload["used_in"] = used_in

        # 2. Built-From BOM: Material that went into building this item (when created from a finished project)
        sorted_origins = sorted(
            origin_list,
            key=lambda pr: pr.updated_at or pr.created_at,
            reverse=True,
        )
        built_from = []
        for pr in sorted_origins:
            mats = []
            proj_cost = 0.0
            for bpi in pr.items:
                comp = bpi.item
                if not comp:
                    continue
                comp_price = round(float(comp.unit_price or 0.0), 4)
                line_cost = round(comp_price * bpi.quantity_required, 2)
                proj_cost += line_cost
                mats.append(
                    {
                        "item_id": comp.id,
                        "item_name": comp.name,
                        "sku_mpn": comp.sku_mpn,
                        "quantity_required": bpi.quantity_required,
                        "quantity_consumed": bpi.quantity_consumed or 0,
                        "unit": comp.unit,
                        "unit_price": comp_price,
                        "line_cost": line_cost,
                        "notes": bpi.notes,
                        "location_path": get_full_path(comp.location_id),
                        "bin_detail": comp.bin_detail,
                        "consumed_at": bpi.consumed_at.isoformat() if bpi.consumed_at else None,
                    }
                )
            built_from.append(
                {
                    "project_id": pr.id,
                    "project_name": pr.name,
                    "project_status": pr.status,
                    "description": pr.description,
                    "total_cost": round(proj_cost, 2),
                    "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
                    "materials": mats,
                }
            )
        payload["built_from"] = built_from

    return payload


def serialize_project(project: Project, get_full_path) -> dict:
    bom_items = []
    has_shortage = False
    unconsumed_lines = 0
    total_cost = 0.0
    for pi in project.items:
        it = pi.item
        if not it:
            continue
        tracked = bool(it.track_stock)
        consumed = pi.quantity_consumed or 0
        remaining_req = max(0, pi.quantity_required - consumed)
        if tracked and remaining_req > 0 and project.status not in ("COMPLETED", "CANCELLED"):
            unconsumed_lines += 1
        if not tracked or remaining_req == 0:
            shortage = 0
        elif project.status == "RESERVED":
            shortage = max(0, remaining_req - it.quantity_total)
        elif project.status == "DRAFT":
            shortage = max(0, remaining_req - it.quantity_available)
        else:
            shortage = 0
        if shortage > 0:
            has_shortage = True
        u_price = round(float(it.unit_price or 0.0), 4)
        l_cost = round(u_price * pi.quantity_required, 2)
        total_cost += l_cost
        bom_items.append(
            {
                "id": pi.id,
                "item_id": it.id,
                "item_name": it.name,
                "sku_mpn": it.sku_mpn,
                "unit": it.unit,
                "unit_price": u_price,
                "line_cost": l_cost,
                "track_stock": tracked,
                "location_path": get_full_path(it.location_id),
                "bin_detail": it.bin_detail,
                "quantity_required": pi.quantity_required,
                "quantity_consumed": consumed,
                "consumed_at": pi.consumed_at.isoformat() if pi.consumed_at else None,
                "quantity_total": it.quantity_total if tracked else 0,
                "quantity_reserved": it.quantity_reserved if tracked else 0,
                "quantity_available": it.quantity_available if tracked else 0,
                "shortage": shortage,
                "notes": pi.notes,
                "supplier_name": it.supplier_name,
                "supplier_url": it.supplier_url,
            }
        )
    prod = project.produced_item
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "status": project.status,
        "deduct_stock": bool(project.deduct_stock),
        "unconsumed_lines": unconsumed_lines,
        "total_cost": round(total_cost, 2),
        "produced_item_id": project.produced_item_id,
        "produced_item": serialize_item_summary(prod, get_full_path) if prod else None,
        "has_shortage": has_shortage,
        "items": bom_items,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Frontend Root & Mobile Web App
# ---------------------------------------------------------------------------
MOBILE_UA_REGEX = re.compile(
    r"Android.*Mobile|iPhone|iPod|Windows Phone|BlackBerry|Opera Mini|IEMobile|Mobile Safari",
    re.IGNORECASE,
)


@app.get("/", response_class=HTMLResponse)
def serve_spa(request: Request):
    # Redirect smartphones automatically to /mobile unless ?desktop=1 is explicitly requested
    if request.query_params.get("desktop") != "1":
        ua = request.headers.get("user-agent", "")
        if MOBILE_UA_REGEX.search(ua):
            qs = str(request.url.query)
            target = f"/mobile?{qs}" if qs else "/mobile"
            return RedirectResponse(url=target, status_code=302)

    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>tiny_RMS UI not found</h1>", status_code=404)
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.get("/mobile", response_class=HTMLResponse)
def serve_mobile_spa():
    mobile_file = STATIC_DIR / "mobile.html"
    if not mobile_file.exists():
        return HTMLResponse("<h1>tiny_RMS Mobile UI not found</h1>", status_code=404)
    return HTMLResponse(mobile_file.read_text(encoding="utf-8"))


@app.get("/manifest.json")
def serve_manifest():
    manifest_file = STATIC_DIR / "manifest.json"
    if manifest_file.exists():
        return FileResponse(str(manifest_file), media_type="application/manifest+json")
    return JSONResponse({"name": "tiny_RMS", "short_name": "tiny_RMS", "start_url": "/mobile", "display": "standalone"})


# ---------------------------------------------------------------------------
# Authentication & Users
# ---------------------------------------------------------------------------
@app.post("/api/auth/login")
def login(req: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not user.is_active or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_access_token(user)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "role": user.role,
        },
    }


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@app.put("/api/auth/password")
def change_password(
    req: PasswordChangeRequest,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    if not verify_password(req.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    current_user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"ok": True}


@app.get("/api/users", response_model=List[UserOut])
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.query(User).order_by(User.id).all()


@app.post("/api/users", response_model=UserOut, status_code=201)
def create_user(req: UserCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == req.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    role = req.role.upper() if req.role.upper() in ("ADMIN", "USER", "GUEST") else "USER"
    user = User(
        username=req.username.strip(),
        password_hash=hash_password(req.password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.delete("/api/users/{user_id}")
def delete_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Guest Account & Passwordless QR Pass (Admin-Activated, View + Check-Out)
# ---------------------------------------------------------------------------
def get_guest_access_config(db: Session) -> Tuple[bool, str, User]:
    enabled_row = db.query(SystemSetting).filter(SystemSetting.key == "guest_access_enabled").first()
    token_row = db.query(SystemSetting).filter(SystemSetting.key == "guest_qr_token").first()

    if not token_row or not (token_row.value or "").strip():
        new_tok = secrets.token_urlsafe(12)
        if not token_row:
            token_row = SystemSetting(key="guest_qr_token", value=new_tok)
            db.add(token_row)
        else:
            token_row.value = new_tok
        db.commit()
        db.refresh(token_row)

    enabled = bool(enabled_row and (enabled_row.value or "").strip().lower() == "true")
    guest_user = ensure_guest_user(db, is_active=enabled)
    return enabled, token_row.value.strip(), guest_user


@app.get("/api/admin/guest-access")
def get_guest_access_admin(
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    enabled, guest_token, guest_user = get_guest_access_config(db)
    base_url = str(request.base_url).rstrip("/")
    return {
        "enabled": enabled,
        "guest_token": guest_token,
        "guest_username": guest_user.username,
        "guest_user_id": guest_user.id,
        "qr_url": f"{base_url}/g/{guest_token}",
        "mobile_path": f"/mobile?guest_token={guest_token}",
        "desktop_path": f"/?guest_token={guest_token}",
    }


@app.put("/api/admin/guest-access")
def update_guest_access_admin(
    request: Request,
    payload: Dict[str, Any] = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    enabled, guest_token, _ = get_guest_access_config(db)

    if "enabled" in payload:
        enabled = bool(payload.get("enabled"))
        enabled_row = db.query(SystemSetting).filter(SystemSetting.key == "guest_access_enabled").first()
        val_str = "true" if enabled else "false"
        if not enabled_row:
            enabled_row = SystemSetting(key="guest_access_enabled", value=val_str)
            db.add(enabled_row)
        else:
            enabled_row.value = val_str

    if payload.get("regenerate_token"):
        guest_token = secrets.token_urlsafe(12)
        token_row = db.query(SystemSetting).filter(SystemSetting.key == "guest_qr_token").first()
        if not token_row:
            token_row = SystemSetting(key="guest_qr_token", value=guest_token)
            db.add(token_row)
        else:
            token_row.value = guest_token

    db.commit()
    guest_user = ensure_guest_user(db, is_active=enabled)
    base_url = str(request.base_url).rstrip("/")
    return {
        "ok": True,
        "enabled": enabled,
        "guest_token": guest_token,
        "guest_username": guest_user.username,
        "guest_user_id": guest_user.id,
        "qr_url": f"{base_url}/g/{guest_token}",
        "mobile_path": f"/mobile?guest_token={guest_token}",
        "desktop_path": f"/?guest_token={guest_token}",
    }


@app.post("/api/auth/guest-qr")
def login_via_guest_qr_token(
    response: Response,
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
):
    provided = str(payload.get("guest_token") or "").strip()
    if not provided:
        raise HTTPException(status_code=400, detail="Missing guest QR token")

    enabled, stored_token, guest_user = get_guest_access_config(db)
    if not enabled or not guest_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest access is currently disabled by the Administrator",
        )
    if not secrets.compare_digest(provided, stored_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Guest QR Pass",
        )

    token = create_access_token(guest_user)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": guest_user.id,
            "username": guest_user.username,
            "role": guest_user.role,
        },
    }


@app.get("/g/{guest_token}")
@app.get("/guest/{guest_token}")
def guest_qr_entry_redirect(
    guest_token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Direct passwordless phone QR scan entry point: sets Guest JWT cookie and opens mobile/desktop UI."""
    clean_tok = (guest_token or "").strip()
    enabled, stored_token, guest_user = get_guest_access_config(db)
    if not enabled or not guest_user.is_active or not secrets.compare_digest(clean_tok, stored_token):
        return HTMLResponse(
            """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Guest Pass Inactive — tiny_RMS</title></head>
<body style="font-family:sans-serif;background:#ebedf0;color:#1e293b;display:flex;align-items:center;justify-content:center;min-height:95vh;margin:0;padding:16px;">
  <div style="background:#fff;border:1px solid #9aa5b1;border-top:4px solid #dc2626;border-radius:4px;max-width:380px;padding:20px;box-shadow:0 8px 20px rgba(0,0,0,0.08);">
    <h2 style="margin:0 0 8px 0;font-size:16px;color:#991b1b;">Guest QR Pass Inactive</h2>
    <p style="margin:0 0 14px 0;font-size:13px;line-height:1.45;color:#475569;">
      Guest access is currently disabled or this QR code pass has been rotated by the system administrator.
    </p>
    <a href="/mobile" style="display:inline-block;padding:8px 14px;background:#005a9e;color:#fff;text-decoration:none;border-radius:3px;font-size:12px;font-weight:bold;">Go to Sign-On</a>
  </div>
</body></html>""",
            status_code=403,
        )

    jwt_token = create_access_token(guest_user)
    ua = request.headers.get("user-agent", "")
    is_mobile = bool(MOBILE_UA_REGEX.search(ua)) and request.query_params.get("desktop") != "1"
    target_url = f"/mobile?guest_token={clean_tok}" if is_mobile else f"/?guest_token={clean_tok}"
    redirect = RedirectResponse(url=target_url, status_code=302)
    redirect.set_cookie(
        key=COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
    )
    return redirect


# ---------------------------------------------------------------------------
# Site-Wide UI Theme & Experience Engine (Admin-Controlled for All Users)
# ---------------------------------------------------------------------------
AVAILABLE_UI_THEMES: Dict[str, Dict[str, str]] = {
    "classic_workbench": {
        "id": "classic_workbench",
        "name": "Classic ERP Workbench",
        "tagline": "Dense steel-blue corporate ERP with docked left navigation tree, top function toolbar, and horizontal lower detail split pane.",
        "layout_mode": "tree_horizontal_split",
    },
    "modern_ribbon": {
        "id": "modern_ribbon",
        "name": "Modern Web ERP (Ribbon & Side Drawer)",
        "tagline": "Next-generation flat slate-teal web ERP with top command ribbon, horizontal storage pill bar, and right-hand slide-over detail inspector.",
        "layout_mode": "ribbon_right_drawer",
    },
    "enterprise_horizon": {
        "id": "enterprise_horizon",
        "name": "Enterprise Launchpad & Object Page",
        "tagline": "Quartz-and-indigo enterprise launchpad with interactive KPI tile header bar and full-focus Object Page view on item selection.",
        "layout_mode": "launchpad_object_page",
    },
    "spatial_2026": {
        "id": "spatial_2026",
        "name": "2026 Spatial Glass Studio",
        "tagline": "Translucent frosted-glass floating islands, left icon rail, visual Bento Card Grid / Table switcher, and floating glass inspector.",
        "layout_mode": "spatial_icon_rail_cards",
    },
    "industrial_terminal": {
        "id": "industrial_terminal",
        "name": "Industrial Dark Lab Terminal",
        "tagline": "High-contrast obsidian-and-cyan bench terminal with function-key command bar and simultaneous 3-column Tree + Grid + Live Telemetry view.",
        "layout_mode": "terminal_three_column",
    },
}


def get_active_ui_theme(db: Session) -> str:
    row = db.query(SystemSetting).filter(SystemSetting.key == "ui_theme").first()
    if row and row.value in AVAILABLE_UI_THEMES:
        return row.value
    return "classic_workbench"


@app.get("/api/settings/theme")
def get_site_theme(db: Session = Depends(get_db)):
    active_id = get_active_ui_theme(db)
    return {
        "theme": active_id,
        "theme_meta": AVAILABLE_UI_THEMES[active_id],
        "available_themes": list(AVAILABLE_UI_THEMES.values()),
    }


@app.put("/api/settings/theme")
def update_site_theme(
    payload: Dict[str, Any] = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    theme_id = str(payload.get("theme") or "").strip()
    if theme_id not in AVAILABLE_UI_THEMES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown theme '{theme_id}'. Valid options: {', '.join(AVAILABLE_UI_THEMES.keys())}",
        )
    row = db.query(SystemSetting).filter(SystemSetting.key == "ui_theme").first()
    if not row:
        row = SystemSetting(key="ui_theme", value=theme_id)
        db.add(row)
    else:
        row.value = theme_id
    db.commit()
    return {
        "ok": True,
        "theme": theme_id,
        "theme_meta": AVAILABLE_UI_THEMES[theme_id],
        "available_themes": list(AVAILABLE_UI_THEMES.values()),
    }


# ---------------------------------------------------------------------------
# Dashboard Summary
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def get_dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(Item).all()
    locations_count = db.query(Location).count()
    projects = db.query(Project).all()
    low_stock_count = sum(
        1 for i in items if i.track_stock and i.min_stock > 0 and i.quantity_available < i.min_stock
    )
    unassigned_count = sum(1 for i in items if i.location_id is None)
    active_projects = sum(1 for p in projects if p.status in ("DRAFT", "RESERVED"))
    total_units = sum(i.quantity_total for i in items if i.track_stock)
    reserved_units = sum(i.quantity_reserved for i in items if i.track_stock)
    total_inventory_value = round(
        sum(float(i.unit_price or 0.0) * (i.quantity_total if i.track_stock else 1) for i in items),
        2,
    )
    checked_out_count = sum(1 for i in items if (i.checked_out_by or "").strip())
    all_bins = sorted({i.bin_detail.strip() for i in items if i.bin_detail and i.bin_detail.strip()}, key=str.lower)
    return {
        "ui_theme": get_active_ui_theme(db),
        "total_items": len(items),
        "unassigned_count": unassigned_count,
        "total_units": total_units,
        "reserved_units": reserved_units,
        "total_inventory_value": total_inventory_value,
        "checked_out_count": checked_out_count,
        "locations_count": locations_count,
        "low_stock_count": low_stock_count,
        "active_projects": active_projects,
        "all_bins": all_bins,
    }


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
@app.get("/api/categories")
def list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cats = db.query(Category).order_by(Category.name).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "color": c.color,
            "item_count": len(c.items),
        }
        for c in cats
    ]


@app.post("/api/categories", status_code=201)
def create_category(
    req: CategoryCreate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    existing = db.query(Category).filter(Category.name == req.name.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")
    cat = Category(name=req.name.strip(), color=req.color)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name, "color": cat.color, "item_count": 0}


@app.put("/api/categories/{cat_id}")
def update_category(
    cat_id: int,
    req: CategoryUpdate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if req.name is not None:
        new_name = req.name.strip()
        existing = db.query(Category).filter(Category.name == new_name, Category.id != cat_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="Category name already exists")
        cat.name = new_name
    if req.color is not None:
        cat.color = req.color.strip()
    db.commit()
    db.refresh(cat)
    return {
        "id": cat.id,
        "name": cat.name,
        "color": cat.color,
        "item_count": len(cat.items),
    }


@app.delete("/api/categories/{cat_id}")
def delete_category(
    cat_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    db.delete(cat)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Hierarchical Storage Locations & Strict Child Bin Ownership
# ---------------------------------------------------------------------------
def validate_unique_location_name(
    db: Session,
    name: str,
    parent_id: Optional[int],
    exclude_loc_id: Optional[int] = None,
):
    clean = (name or "").strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Location name cannot be empty")
    _, by_id, _, get_full_path, _ = build_location_maps(db)
    target_parent_label = get_full_path(parent_id) if parent_id else "Root"

    if parent_id and parent_id in by_id and by_id[parent_id].name.strip().lower() == clean.lower():
        raise HTTPException(
            status_code=400,
            detail=f"Child bin/location '{clean}' cannot have the same name as its parent '{by_id[parent_id].name}'.",
        )

    q_loc = db.query(Location).filter(
        func.lower(Location.name) == clean.lower(),
        Location.parent_id == parent_id,
    )
    if exclude_loc_id is not None:
        q_loc = q_loc.filter(Location.id != exclude_loc_id)
    conflict_loc = q_loc.first()
    if conflict_loc:
        raise HTTPException(status_code=400, detail=f"Location '{clean}' already exists in '{target_parent_label}'.")


def validate_and_sync_bin_child(
    db: Session,
    parent_loc_id: Optional[int],
    bin_name: Optional[str],
    exclude_item_id: Optional[int] = None,
) -> str:
    clean_bin = (bin_name or "").strip()
    if not clean_bin:
        return ""
    if not parent_loc_id:
        raise HTTPException(
            status_code=400,
            detail="Cannot set a Bin / Compartment without selecting a parent Storage Location.",
        )

    _, by_id, _, get_full_path, _ = build_location_maps(db)
    parent_loc = by_id.get(parent_loc_id)
    if not parent_loc:
        raise HTTPException(status_code=400, detail="Selected Storage Location not found.")

    if parent_loc.name.strip().lower() == clean_bin.lower():
        raise HTTPException(
            status_code=400,
            detail=f"Bin/Compartment '{clean_bin}' cannot have the same name as its parent Storage Location.",
        )

    # Ensure this Bin/Compartment exists as a real child Location under parent_loc_id
    existing_child = (
        db.query(Location)
        .filter(
            Location.parent_id == parent_loc_id,
            func.lower(Location.name) == clean_bin.lower(),
        )
        .first()
    )
    if not existing_child:
        new_child = Location(
            name=clean_bin,
            description="",
            parent_id=parent_loc_id,
        )
        db.add(new_child)
        db.flush()
        return clean_bin

    return existing_child.name


@app.get("/api/locations")
def list_locations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    locations, by_id, children_map, get_full_path, get_subtree_ids = build_location_maps(db)
    items = db.query(Item).all()
    direct_counts: Dict[int, int] = {}
    bins_by_loc: Dict[int, Set[str]] = {}

    # Map (parent_id, lower_child_name) -> child_loc_id so items with bin_detail count toward their child bin Location
    child_lookup: Dict[Tuple[int, str], int] = {}
    for loc in locations:
        if loc.parent_id is not None:
            child_lookup[(loc.parent_id, loc.name.strip().lower())] = loc.id
            bins_by_loc.setdefault(loc.parent_id, set()).add(loc.name.strip())

    for item in items:
        if item.location_id:
            b_clean = (item.bin_detail or "").strip()
            if b_clean:
                bins_by_loc.setdefault(item.location_id, set()).add(b_clean)
                mapped_child_id = child_lookup.get((item.location_id, b_clean.lower()))
                if mapped_child_id:
                    direct_counts[mapped_child_id] = direct_counts.get(mapped_child_id, 0) + 1
                else:
                    direct_counts[item.location_id] = direct_counts.get(item.location_id, 0) + 1
            else:
                direct_counts[item.location_id] = direct_counts.get(item.location_id, 0) + 1

    result = []
    for loc in locations:
        subtree = get_subtree_ids(loc.id)
        total_in_subtree = sum(direct_counts.get(lid, 0) for lid in subtree)
        loc_bins = sorted(bins_by_loc.get(loc.id, set()), key=str.lower)
        result.append(
            {
                "id": loc.id,
                "name": loc.name,
                "description": loc.description,
                "parent_id": loc.parent_id,
                "full_path": get_full_path(loc.id),
                "direct_item_count": direct_counts.get(loc.id, 0),
                "total_item_count": total_in_subtree,
                "bins": loc_bins,
            }
        )
    result.sort(key=lambda x: x["full_path"].lower())
    return result


@app.post("/api/locations", status_code=201)
def create_location(
    req: LocationCreate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    if req.parent_id is not None:
        parent = db.query(Location).filter(Location.id == req.parent_id).first()
        if not parent:
            raise HTTPException(status_code=400, detail="Parent location not found")
    validate_unique_location_name(db, req.name, req.parent_id)
    loc = Location(
        name=req.name.strip(),
        description=req.description.strip(),
        parent_id=req.parent_id,
    )
    db.add(loc)
    db.commit()
    db.refresh(loc)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return {
        "id": loc.id,
        "name": loc.name,
        "description": loc.description,
        "parent_id": loc.parent_id,
        "full_path": get_full_path(loc.id),
        "direct_item_count": 0,
        "total_item_count": 0,
        "bins": [],
    }


@app.put("/api/locations/{loc_id}")
def update_location(
    loc_id: int,
    req: LocationUpdate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == loc_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    target_parent_id = loc.parent_id
    if req.parent_id is not None:
        if req.parent_id == loc_id:
            raise HTTPException(status_code=400, detail="Location cannot be its own parent")
        _, _, _, _, get_subtree_ids = build_location_maps(db)
        if req.parent_id in get_subtree_ids(loc_id):
            raise HTTPException(status_code=400, detail="Cannot move location into its own descendant")
        target_parent_id = req.parent_id if req.parent_id > 0 else None
    target_name = req.name.strip() if req.name is not None else loc.name
    validate_unique_location_name(db, target_name, target_parent_id, exclude_loc_id=loc_id)

    loc.parent_id = target_parent_id
    loc.name = target_name
    if req.description is not None:
        loc.description = req.description.strip()
    db.commit()
    db.refresh(loc)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return {
        "id": loc.id,
        "name": loc.name,
        "description": loc.description,
        "parent_id": loc.parent_id,
        "full_path": get_full_path(loc.id),
    }


@app.delete("/api/locations/{loc_id}")
def delete_location(
    loc_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == loc_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    # Re-parent children to loc.parent_id so hierarchy isn't orphaned unexpectedly
    for child in loc.children:
        child.parent_id = loc.parent_id
    for item in loc.items:
        item.location_id = loc.parent_id
    db.delete(loc)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Inventory Items & Stock Adjustments
# ---------------------------------------------------------------------------
def refresh_item_search_index(item: Item, db: Session):
    _, _, _, get_full_path, _ = build_location_maps(db)
    item.embedding_blob = compute_item_embedding_blob(item, get_full_path(item.location_id))
    return get_full_path


@app.post("/api/search/reindex")
def reindex_all_items(
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    _, _, _, get_full_path, _ = build_location_maps(db)
    for att in db.query(Attachment).all():
        if att.filename.lower().endswith(".pdf") or att.mime_type == "application/pdf":
            att.extracted_text = (
                extract_pdf_text_bytes(att.file_blob)
                if att.file_blob
                else extract_pdf_text(UPLOAD_DIR / att.stored_name)
            )
    db.flush()
    all_items = db.query(Item).all()
    for it in all_items:
        it.embedding_blob = compute_item_embedding_blob(it, get_full_path(it.location_id))
    db.commit()
    return {"ok": True, "indexed_items": len(all_items)}


@app.get("/api/items")
def list_items(
    q: Optional[str] = None,
    category_id: Optional[int] = None,
    location_id: Optional[int] = None,
    unassigned_location: bool = False,
    assigned_location: bool = False,
    uncategorized: bool = False,
    master_filter: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_dir: str = "asc",
    low_stock_only: bool = False,
    checked_out_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, by_id, _, get_full_path, get_subtree_ids = build_location_maps(db)
    query = db.query(Item)
    mf = (master_filter or "").strip().lower()

    if uncategorized or mf == "no_category":
        query = query.filter(Item.category_id.is_(None))
    elif category_id:
        query = query.filter(Item.category_id == category_id)

    if unassigned_location or mf == "no_location":
        query = query.filter(Item.location_id.is_(None))
    elif assigned_location or mf == "has_location":
        query = query.filter(Item.location_id.isnot(None))
    elif location_id:
        subtree_ids = get_subtree_ids(location_id)
        target_loc = by_id.get(location_id)
        if target_loc and target_loc.parent_id is not None:
            query = query.filter(
                or_(
                    Item.location_id.in_(subtree_ids),
                    (Item.location_id == target_loc.parent_id)
                    & (func.lower(Item.bin_detail) == target_loc.name.strip().lower()),
                )
            )
        else:
            query = query.filter(Item.location_id.in_(subtree_ids))
    items = query.order_by(Item.name).all()

    eff_low_stock = low_stock_only or (mf == "low_stock")
    eff_checked_out = checked_out_only or (mf == "checked_out")

    def _matches_master_filter(it: Item) -> bool:
        if eff_low_stock and not (it.track_stock and it.min_stock > 0 and it.quantity_available < it.min_stock):
            return False
        if eff_checked_out and not bool((it.checked_out_by or "").strip()):
            return False
        if mf == "out_of_stock" and not (it.track_stock and it.quantity_available <= 0):
            return False
        if mf == "in_stock" and not (it.track_stock and it.quantity_available > 0):
            return False
        if mf == "untracked" and bool(it.track_stock):
            return False
        if mf == "no_image" and bool(it.image_blob):
            return False
        if mf == "has_image" and not bool(it.image_blob):
            return False
        if mf == "has_docs" and len(it.attachments or []) == 0:
            return False
        if mf == "no_docs" and len(it.attachments or []) > 0:
            return False
        if mf == "priced" and float(it.unit_price or 0.0) <= 0:
            return False
        if mf == "unpriced" and float(it.unit_price or 0.0) > 0:
            return False
        return True

    filtered = [item for item in items if _matches_master_filter(item)]

    if q and q.strip():
        ranked = rank_items(q, filtered, get_full_path)
        serialized = [serialize_item(it, get_full_path, meta) for it, meta in ranked]
    else:
        serialized = [serialize_item(it, get_full_path, None) for it in filtered]

    sb = (sort_by or "").strip().lower()
    if sb and sb != "relevance":
        reverse = (sort_dir or "asc").strip().lower() == "desc"

        def _sort_key(d: dict):
            if sb in ("item_no", "id", "sku_mpn"):
                raw_sku = str(d.get("sku_mpn") or "")
                return (0, int(raw_sku)) if raw_sku.isdigit() else (1, d.get("id") or 0)
            if sb == "name":
                return (d.get("name") or "").lower()
            if sb == "category":
                return (d.get("category_name") or "\uffff").lower()
            if sb == "location":
                return (d.get("location_path") or "\uffff").lower()
            if sb == "bin":
                return (d.get("bin_detail") or "\uffff").lower()
            if sb == "available":
                return d.get("quantity_available") if d.get("track_stock") is not False else -1
            if sb == "reserved":
                return d.get("quantity_reserved") if d.get("track_stock") is not False else -1
            if sb in ("total", "quantity_total"):
                return d.get("quantity_total") if d.get("track_stock") is not False else -1
            if sb == "unit_price":
                return float(d.get("unit_price") or 0.0)
            if sb in ("total_value", "value"):
                return float(d.get("total_value") or 0.0)
            if sb == "updated_at":
                return d.get("updated_at") or ""
            return (d.get("name") or "").lower()

        serialized.sort(key=_sort_key, reverse=reverse)

    return serialized


@app.get("/api/items/{item_id}")
def get_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path, include_traceability=True)


@app.post("/api/items", status_code=201)
def create_item(
    req: ItemCreate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    synced_bin = validate_and_sync_bin_child(db, req.location_id, req.bin_detail)
    qty = req.quantity_total if req.track_stock else 0
    min_s = req.min_stock if req.track_stock else 0
    item = Item(
        name=req.name.strip(),
        sku_mpn=req.sku_mpn.strip(),
        description=req.description.strip(),
        category_id=req.category_id,
        location_id=req.location_id,
        bin_detail=synced_bin,
        track_stock=req.track_stock,
        quantity_total=qty,
        quantity_reserved=0,
        min_stock=min_s,
        unit=req.unit.strip() or "pcs",
        unit_price=round(float(req.unit_price or 0.0), 4),
        supplier_name=req.supplier_name.strip(),
        supplier_url=req.supplier_url.strip(),
        datasheet_url=req.datasheet_url.strip(),
        tags=req.tags.strip(),
        attributes=req.attributes or {},
    )
    db.add(item)
    db.flush()
    if not item.sku_mpn:
        item.sku_mpn = f"{item.id:04d}"
    if req.track_stock and qty > 0:
        log = StockLog(
            item_id=item.id,
            user_id=current_user.id,
            delta=qty,
            reason="Initial stock",
        )
        db.add(log)
    get_full_path = refresh_item_search_index(item, db)
    db.commit()
    db.refresh(item)
    return serialize_item(item, get_full_path)


@app.put("/api/items/{item_id}")
def update_item(
    item_id: int,
    req: ItemUpdate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    data = req.model_dump(exclude_unset=True)
    target_loc_id = data.get("location_id", item.location_id)
    target_bin = data.get("bin_detail", item.bin_detail)
    if target_loc_id is None:
        target_bin = ""
    synced_bin = validate_and_sync_bin_child(db, target_loc_id, target_bin, exclude_item_id=item.id)
    data["bin_detail"] = synced_bin

    for field, value in data.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)
    if not item.track_stock:
        item.quantity_total = 0
        item.quantity_reserved = 0
        item.min_stock = 0
    db.flush()
    get_full_path = refresh_item_search_index(item, db)
    db.commit()
    db.refresh(item)
    return serialize_item(item, get_full_path)


def _purge_single_item(item: Item, db: Session) -> None:
    db.query(Project).filter(Project.produced_item_id == item.id).update(
        {Project.produced_item_id: None}, synchronize_session=False
    )
    # Release any active reservations if this item was in a RESERVED project
    for pi in list(item.project_items or []):
        db.delete(pi)
    for log in list(item.stock_logs or []):
        db.delete(log)
    for att in list(item.attachments or []):
        file_path = UPLOAD_DIR / att.stored_name
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        db.delete(att)
    db.delete(item)


@app.post("/api/items/purge")
def purge_items_batch(
    req: ItemPurgeRequest,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    unique_ids = list({int(i) for i in req.item_ids if i})
    if not unique_ids:
        raise HTTPException(status_code=400, detail="No items selected for deletion")
    found = db.query(Item).filter(Item.id.in_(unique_ids)).all()
    if not found:
        raise HTTPException(status_code=404, detail="Selected items not found")
    deleted_ids = [it.id for it in found]
    for it in found:
        _purge_single_item(it, db)
    db.commit()
    return {"ok": True, "deleted_count": len(deleted_ids), "deleted_ids": deleted_ids}


@app.post("/api/items/bulk-assign")
def bulk_assign_items(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Batch-assigns Storage Location (+ Child Bin) and/or Category to multiple items at once."""
    raw_ids = payload.get("item_ids") or []
    unique_ids = list({int(i) for i in raw_ids if i})
    if not unique_ids:
        raise HTTPException(status_code=400, detail="No items selected")

    found = db.query(Item).filter(Item.id.in_(unique_ids)).all()
    if not found:
        raise HTTPException(status_code=404, detail="Selected items not found")

    assign_loc = bool(payload.get("assign_location"))
    assign_cat = bool(payload.get("assign_category"))
    if not assign_loc and not assign_cat:
        raise HTTPException(status_code=400, detail="Choose a Storage Location or Category to assign")

    target_loc_id: Optional[int] = None
    synced_bin = ""
    if assign_loc:
        raw_loc = payload.get("location_id")
        target_loc_id = int(raw_loc) if raw_loc not in (None, "", 0, "0", "CLEAR") else None
        raw_bin = str(payload.get("bin_detail") or "").strip() if target_loc_id else ""
        if target_loc_id:
            synced_bin = validate_and_sync_bin_child(db, target_loc_id, raw_bin)

    target_cat_id: Optional[int] = None
    if assign_cat:
        raw_cat = payload.get("category_id")
        target_cat_id = int(raw_cat) if raw_cat not in (None, "", 0, "0", "CLEAR") else None
        if target_cat_id:
            cat_obj = db.query(Category).filter(Category.id == target_cat_id).first()
            if not cat_obj:
                raise HTTPException(status_code=404, detail="Selected Category not found")

    _, _, _, get_full_path, _ = build_location_maps(db)

    for it in found:
        if assign_loc:
            old_path = get_full_path(it.location_id) or "Unassigned"
            old_bin = it.bin_detail or ""
            it.location_id = target_loc_id
            it.bin_detail = synced_bin
            new_path = get_full_path(target_loc_id) or "Unassigned"
            if old_path != new_path or old_bin != synced_bin:
                old_label = f"{old_path}{f' [{old_bin}]' if old_bin else ''}"
                new_label = f"{new_path}{f' [{synced_bin}]' if synced_bin else ''}"
                db.add(
                    StockLog(
                        item_id=it.id,
                        user_id=current_user.id,
                        delta=0,
                        movement_type="TRANSFER",
                        reason=f"Bulk location assign: {old_label} -> {new_label}"[:300],
                    )
                )
        if assign_cat:
            it.category_id = target_cat_id

    db.flush()
    _, _, _, get_full_path_after, _ = build_location_maps(db)
    for it in found:
        it.embedding_blob = compute_item_embedding_blob(it, get_full_path_after(it.location_id))
    db.commit()
    return {"ok": True, "updated_count": len(found)}


@app.delete("/api/items/{item_id}")
def delete_item(
    item_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    _purge_single_item(item, db)
    db.commit()
    return {"ok": True, "deleted_id": item_id}


@app.post("/api/items/{item_id}/checkout")
def checkout_item(
    item_id: int,
    req: ItemCheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    who = (req.checked_out_by or "").strip() or (
        "Guest" if current_user.role == "GUEST" else current_user.username
    )
    note = (req.note or "").strip()
    item.checked_out_by = who
    item.checked_out_note = note
    item.checked_out_at = utcnow()
    reason_str = f"Checked out / in use by {who}" + (f" ({note})" if note else "")
    db.add(
        StockLog(
            item_id=item.id,
            user_id=current_user.id,
            delta=0,
            movement_type="CHECKOUT",
            reason=reason_str[:300],
        )
    )
    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path, include_traceability=True)


@app.post("/api/items/{item_id}/checkin")
def checkin_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    prev_who = item.checked_out_by or "user"
    item.checked_out_by = ""
    item.checked_out_note = ""
    item.checked_out_at = None
    db.add(
        StockLog(
            item_id=item.id,
            user_id=current_user.id,
            delta=0,
            movement_type="CHECKIN",
            reason=f"Checked back in from {prev_who}"[:300],
        )
    )
    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path, include_traceability=True)


@app.post("/api/items/{item_id}/adjust")
def adjust_item_stock(
    item_id: int,
    req: StockAdjustRequest,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not item.track_stock:
        raise HTTPException(status_code=400, detail="Stock tracking is disabled for this item")
    old_qty = item.quantity_total
    if req.mode == "set":
        if req.amount < 0:
            raise HTTPException(status_code=400, detail="Quantity cannot be negative")
        new_qty = req.amount
        delta = new_qty - old_qty
    else:
        new_qty = old_qty + req.amount
        if new_qty < 0:
            raise HTTPException(status_code=400, detail="Resulting stock cannot be negative")
        delta = req.amount

    item.quantity_total = new_qty
    if delta != 0:
        log = StockLog(
            item_id=item.id,
            user_id=current_user.id,
            delta=delta,
            reason=req.reason.strip() or "Manual adjustment",
        )
        db.add(log)
    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path)


# Stock movement types: direction -1 = goods issue, +1 = goods receipt, 0 = special handling
MOVEMENT_TYPES: Dict[str, Tuple[int, str]] = {
    "SCRAP": (-1, "Scrap / Damaged"),
    "CONSUME": (-1, "Consumption"),
    "RECEIPT": (1, "Goods Receipt"),
    "RETURN": (1, "Return to Stock"),
    "CORRECTION": (0, "Inventory Correction"),
    "TRANSFER": (0, "Transfer"),
}


@app.post("/api/items/{item_id}/movements")
def book_stock_movement(
    item_id: int,
    req: StockMovementRequest,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    mtype = (req.movement_type or "").strip().upper()
    if mtype not in MOVEMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown movement type '{req.movement_type}'")
    direction, label = MOVEMENT_TYPES[mtype]
    note = (req.reason or "").strip()

    project = None
    if req.project_id:
        project = db.query(Project).filter(Project.id == req.project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

    if mtype == "TRANSFER":
        if not req.location_id:
            raise HTTPException(status_code=400, detail="Target storage location is required for a transfer")
        _, _, _, gfp_old, _ = build_location_maps(db)
        old_path = gfp_old(item.location_id) or "Unassigned"
        if item.bin_detail and not old_path.lower().endswith(item.bin_detail.lower()):
            old_path = f"{old_path} [{item.bin_detail}]"
        synced_bin = validate_and_sync_bin_child(db, req.location_id, req.bin_detail, exclude_item_id=item.id)
        if item.location_id == req.location_id and (item.bin_detail or "").lower() == synced_bin.lower():
            raise HTTPException(status_code=400, detail="Item is already stored in this location")
        item.location_id = req.location_id
        item.bin_detail = synced_bin
        db.flush()
        get_full_path = refresh_item_search_index(item, db)
        new_path = get_full_path(item.location_id)
        if synced_bin:
            new_path = f"{new_path} [{synced_bin}]"
        text_reason = f"Transferred from {old_path} to {new_path}"
        db.add(
            StockLog(
                item_id=item.id,
                project_id=project.id if project else None,
                user_id=current_user.id,
                delta=0,
                movement_type="TRANSFER",
                reason=(f"{text_reason} - {note}" if note else text_reason)[:300],
            )
        )
    else:
        if not item.track_stock:
            raise HTTPException(status_code=400, detail="Stock tracking is disabled for this item")
        if mtype == "CORRECTION":
            delta = req.quantity - item.quantity_total
            if delta == 0:
                raise HTTPException(status_code=400, detail="Counted quantity equals the current stock")
        else:
            if req.quantity < 1:
                raise HTTPException(status_code=400, detail="Quantity must be at least 1")
            delta = direction * req.quantity
            if delta < 0 and req.quantity > item.quantity_total:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot book {label} of {req.quantity} {item.unit}: only {item.quantity_total} {item.unit} in stock",
                )
        item.quantity_total += delta
        if item.quantity_reserved > item.quantity_total:
            item.quantity_reserved = item.quantity_total
        reason_text = f"{label}: {note}" if note else label
        if project:
            reason_text = f"{reason_text} (Project: {project.name})"
        db.add(
            StockLog(
                item_id=item.id,
                project_id=project.id if project else None,
                user_id=current_user.id,
                delta=delta,
                movement_type=mtype,
                reason=reason_text[:300],
            )
        )

    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path, include_traceability=True)


@app.get("/api/items/{item_id}/logs")
def get_item_logs(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(StockLog)
        .filter(StockLog.item_id == item_id)
        .order_by(StockLog.created_at.desc(), StockLog.id.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": l.id,
            "delta": l.delta,
            "movement_type": l.movement_type or "ADJUST",
            "reason": l.reason,
            "username": l.user.username if l.user else "system",
            "project_id": l.project_id,
            "project_name": l.project.name if l.project else None,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@app.get("/api/stock-logs")
def get_global_stock_ledger(
    movement_type: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 200,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Global Stock Movement Ledger across all items."""
    query = db.query(StockLog)
    if movement_type and movement_type.strip() and movement_type.upper() != "ALL":
        m_up = movement_type.strip().upper()
        if m_up == "CHECKOUT":
            query = query.filter(StockLog.movement_type.in_(["CHECKOUT", "CHECKIN"]))
        else:
            query = query.filter(StockLog.movement_type == m_up)
    logs = query.order_by(StockLog.created_at.desc(), StockLog.id.desc()).limit(max(1, min(limit, 500))).all()
    q_low = (q or "").strip().lower()
    results = []
    for l in logs:
        it = l.item
        item_name = it.name if it else f"Deleted Item #{l.item_id}"
        sku_mpn = it.sku_mpn if it else ""
        unit = it.unit if it else "pcs"
        proj_name = l.project.name if l.project else None
        if q_low:
            hay = f"{item_name} {sku_mpn} {l.reason or ''} {proj_name or ''} {l.movement_type or ''}".lower()
            if q_low not in hay:
                continue
        results.append(
            {
                "id": l.id,
                "item_id": l.item_id,
                "item_name": item_name,
                "sku_mpn": sku_mpn,
                "unit": unit,
                "delta": l.delta,
                "movement_type": l.movement_type or "ADJUST",
                "reason": l.reason,
                "username": l.user.username if l.user else "system",
                "project_id": l.project_id,
                "project_name": proj_name,
                "created_at": l.created_at.isoformat(),
            }
        )
    return results


# ---------------------------------------------------------------------------
# Item Master Picture (Stored in SQLite DB, Auto-Resized <= 1 MB)
# ---------------------------------------------------------------------------
@app.post("/api/items/{item_id}/image")
async def upload_item_image(
    item_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    raw_bytes = await file.read()
    try:
        resized_bytes, mime = resize_image_to_max_1mb(raw_bytes, MAX_IMAGE_BYTES)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    item.image_blob = resized_bytes
    item.image_mime = mime
    item.image_size = len(resized_bytes)
    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path)


@app.get("/api/items/{item_id}/image")
def serve_item_image(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item or not item.image_blob:
        raise HTTPException(status_code=404, detail="Item image not found")
    return Response(
        content=item.image_blob,
        media_type=item.image_mime or "image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.delete("/api/items/{item_id}/image")
def delete_item_image(
    item_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    item.image_blob = None
    item.image_mime = ""
    item.image_size = 0
    db.commit()
    db.refresh(item)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_item(item, get_full_path)


# ---------------------------------------------------------------------------
# Datasheets & Attachments (Stored Directly in SQLite Database)
# ---------------------------------------------------------------------------
@app.post("/api/items/{item_id}/attachments", status_code=201)
async def upload_attachment(
    item_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    orig_name = Path(file.filename or "attachment").name
    ext = Path(orig_name).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{ext}"

    content = await file.read()

    guessed_mime, _ = mimetypes.guess_type(orig_name)
    mime_type = file.content_type or guessed_mime or "application/octet-stream"
    if ext == ".pdf":
        mime_type = "application/pdf"
    elif mime_type.startswith("image/"):
        # If an image is attached as a document, also cap at 1 MB if decodable
        if len(content) > MAX_IMAGE_BYTES:
            try:
                content, mime_type = resize_image_to_max_1mb(content, MAX_IMAGE_BYTES)
            except ValueError:
                pass

    extracted = extract_pdf_text_bytes(content) if (mime_type == "application/pdf" or ext == ".pdf") else ""

    att = Attachment(
        item_id=item.id,
        filename=orig_name,
        stored_name=stored_name,
        mime_type=mime_type,
        size_bytes=len(content),
        file_blob=content,
        extracted_text=extracted,
    )
    db.add(att)
    db.flush()
    db.refresh(item)
    refresh_item_search_index(item, db)
    db.commit()
    db.refresh(att)
    return {
        "id": att.id,
        "filename": att.filename,
        "mime_type": att.mime_type,
        "size_bytes": att.size_bytes,
        "uploaded_at": att.uploaded_at.isoformat(),
        "url": f"/api/attachments/{att.id}/file",
    }


@app.get("/api/attachments/{att_id}/file")
def serve_attachment(
    att_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = db.query(Attachment).filter(Attachment.id == att_id).first()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    headers = {"Content-Disposition": f'inline; filename="{att.filename}"'}
    if att.file_blob is not None:
        return Response(content=att.file_blob, media_type=att.mime_type, headers=headers)
    file_path = UPLOAD_DIR / att.stored_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing")
    return FileResponse(path=str(file_path), media_type=att.mime_type, headers=headers)


@app.delete("/api/attachments/{att_id}")
def delete_attachment(
    att_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    att = db.query(Attachment).filter(Attachment.id == att_id).first()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    parent_item = att.item
    file_path = UPLOAD_DIR / att.stored_name
    if file_path.exists():
        file_path.unlink(missing_ok=True)
    db.delete(att)
    db.flush()
    if parent_item:
        db.refresh(parent_item)
        refresh_item_search_index(parent_item, db)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Projects / Orders (Reserve & Consume Workflow)
# ---------------------------------------------------------------------------
@app.get("/api/projects")
def list_projects(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, get_full_path, _ = build_location_maps(db)
    projects = db.query(Project).order_by(Project.updated_at.desc(), Project.id.desc()).all()
    return [serialize_project(p, get_full_path) for p in projects]


@app.get("/api/projects/{project_id}")
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


def _deduct_project_materials(
    project: Project,
    current_user: User,
    db: Session,
    reason_prefix: str = "Consumed by project",
) -> None:
    shortages = []
    for pi in project.items:
        if not pi.item or not pi.item.track_stock:
            continue
        rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
        if rem <= 0:
            continue
        avail_for_this = (
            pi.item.quantity_total - max(0, pi.item.quantity_reserved - rem)
            if project.status == "RESERVED"
            else pi.item.quantity_available
        )
        if rem > avail_for_this or rem > pi.item.quantity_total:
            shortages.append(f"{pi.item.name} (need {rem}, available {avail_for_this})")
    if shortages:
        raise HTTPException(
            status_code=400,
            detail="Insufficient stock to deduct material: " + ", ".join(shortages),
        )

    now = utcnow()
    for pi in project.items:
        if not pi.item:
            continue
        rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
        if pi.item.track_stock and rem > 0:
            if project.status == "RESERVED":
                pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - rem)
            pi.item.quantity_total -= rem
            pi.quantity_consumed = (pi.quantity_consumed or 0) + rem
            pi.consumed_at = now
            db.add(
                StockLog(
                    item_id=pi.item.id,
                    project_id=project.id,
                    user_id=current_user.id,
                    delta=-rem,
                    reason=f"{reason_prefix}: {project.name}",
                )
            )
        elif not pi.consumed_at:
            pi.consumed_at = now


def _create_finished_item_for_project(
    project: Project,
    spec: Optional[FinishedItemSpec],
    current_user: User,
    db: Session,
) -> Item:
    s = spec or FinishedItemSpec(name=project.name)
    item_name = (s.name or "").strip() or project.name.strip()
    synced_bin = validate_and_sync_bin_child(db, s.location_id, s.bin_detail)
    qty = s.quantity_total if s.track_stock else 0
    min_s = s.min_stock if s.track_stock else 0

    bom_summary = ", ".join(
        f"{pi.quantity_required}x {pi.item.name}" for pi in project.items if pi.item
    )
    bom_total_cost = round(
        sum(float(pi.item.unit_price or 0.0) * pi.quantity_required for pi in project.items if pi.item),
        4,
    )
    calc_unit_price = (
        round(float(s.unit_price), 4)
        if s.unit_price is not None
        else bom_total_cost
    )
    default_desc = f"Finished assembly from project '{project.name}'." + (
        f" Material: {bom_summary}" if bom_summary else ""
    )
    desc = (s.description or "").strip() or default_desc

    new_item = Item(
        name=item_name,
        sku_mpn=(s.sku_mpn or "").strip(),
        description=desc,
        category_id=s.category_id,
        location_id=s.location_id,
        bin_detail=synced_bin,
        track_stock=s.track_stock,
        quantity_total=qty,
        quantity_reserved=0,
        min_stock=min_s,
        unit=(s.unit or "pcs").strip() or "pcs",
        unit_price=calc_unit_price,
        tags="assembly,project",
        attributes={},
    )
    db.add(new_item)
    db.flush()

    if s.track_stock and qty > 0:
        db.add(
            StockLog(
                item_id=new_item.id,
                project_id=project.id,
                user_id=current_user.id,
                delta=qty,
                reason=f"Produced from finished project: {project.name}",
            )
        )

    project.produced_item_id = new_item.id
    refresh_item_search_index(new_item, db)
    return new_item


@app.post("/api/projects", status_code=201)
def create_project(
    req: ProjectCreate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = Project(
        name=req.name.strip(),
        description=req.description.strip(),
        status="DRAFT",
        deduct_stock=bool(req.deduct_stock),
    )
    db.add(project)
    db.flush()

    for pi in req.items:
        item = db.query(Item).filter(Item.id == pi.item_id).first()
        if not item:
            raise HTTPException(status_code=400, detail=f"Item {pi.item_id} not found")
        db.add(
            ProjectItem(
                project_id=project.id,
                item_id=item.id,
                quantity_required=pi.quantity_required,
                quantity_consumed=0,
                notes=pi.notes.strip(),
            )
        )
    db.flush()
    db.refresh(project)

    if project.deduct_stock and project.items:
        _deduct_project_materials(project, current_user, db, reason_prefix="Deducted for project")

    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.put("/api/projects/{project_id}")
def update_project(
    project_id: int,
    req: ProjectUpdate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if req.name is not None:
        project.name = req.name.strip()
    if req.description is not None:
        project.description = req.description.strip()
    if req.deduct_stock is not None:
        project.deduct_stock = bool(req.deduct_stock)
        if project.deduct_stock and project.status in ("DRAFT", "RESERVED"):
            _deduct_project_materials(project, current_user, db, reason_prefix="Deducted for project")
    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.post("/api/projects/{project_id}/deduct")
def deduct_project_stock_now(
    project_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Project is already {project.status}")
    project.deduct_stock = True
    _deduct_project_materials(project, current_user, db, reason_prefix="Deducted for project")
    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.post("/api/projects/{project_id}/create-item", status_code=201)
def create_finished_item_from_project(
    project_id: int,
    spec: FinishedItemSpec,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    _create_finished_item_for_project(project, spec, current_user, db)
    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.post("/api/projects/{project_id}/clone", status_code=201)
def clone_project(
    project_id: int,
    req: Optional[ProjectCloneRequest] = Body(default=None),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Duplicates a project and all its BOM items into a fresh DRAFT project ('Build Another One')."""
    source = db.query(Project).filter(Project.id == project_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source project not found")
    clone_name = ((req.name if req else "") or "").strip() or f"{source.name} (Copy)"
    deduct = bool(req.deduct_stock) if req else False
    new_proj = Project(
        name=clone_name[:200],
        description=source.description,
        status="DRAFT",
        deduct_stock=deduct,
    )
    db.add(new_proj)
    db.flush()

    for pi in source.items:
        if not pi.item:
            continue
        db.add(
            ProjectItem(
                project_id=new_proj.id,
                item_id=pi.item_id,
                quantity_required=pi.quantity_required,
                quantity_consumed=0,
                notes=pi.notes,
            )
        )
    db.flush()
    db.refresh(new_proj)
    if deduct and new_proj.items:
        _deduct_project_materials(new_proj, current_user, db, reason_prefix="Deducted for cloned project")
    db.commit()
    db.refresh(new_proj)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(new_proj, get_full_path)


@app.post("/api/projects/{project_id}/items", status_code=201)
def add_or_update_project_item(
    project_id: int,
    req: ProjectItemInput,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Cannot modify items of a {project.status} project")

    item = db.query(Item).filter(Item.id == req.item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    existing = (
        db.query(ProjectItem)
        .filter(ProjectItem.project_id == project.id, ProjectItem.item_id == item.id)
        .first()
    )
    if existing:
        old_unconsumed = max(0, existing.quantity_required - (existing.quantity_consumed or 0))
        existing.quantity_required = req.quantity_required
        existing.notes = req.notes.strip()
        if project.deduct_stock and item.track_stock:
            delta_consume = req.quantity_required - (existing.quantity_consumed or 0)
            if delta_consume > 0:
                if delta_consume > item.quantity_available:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient stock for {item.name} (need {delta_consume}, available {item.quantity_available})",
                    )
                item.quantity_total -= delta_consume
                existing.quantity_consumed = (existing.quantity_consumed or 0) + delta_consume
                existing.consumed_at = utcnow()
                db.add(
                    StockLog(
                        item_id=item.id,
                        project_id=project.id,
                        user_id=current_user.id,
                        delta=-delta_consume,
                        reason=f"Deducted for project: {project.name}",
                    )
                )
            elif delta_consume < 0:
                refund = -delta_consume
                item.quantity_total += refund
                existing.quantity_consumed = max(0, (existing.quantity_consumed or 0) - refund)
                db.add(
                    StockLog(
                        item_id=item.id,
                        project_id=project.id,
                        user_id=current_user.id,
                        delta=refund,
                        reason=f"Returned excess from project: {project.name}",
                    )
                )
        elif project.status == "RESERVED" and item.track_stock:
            new_unconsumed = max(0, req.quantity_required - (existing.quantity_consumed or 0))
            item.quantity_reserved = max(0, item.quantity_reserved + (new_unconsumed - old_unconsumed))
    else:
        pi = ProjectItem(
            project_id=project.id,
            item_id=item.id,
            quantity_required=req.quantity_required,
            quantity_consumed=0,
            notes=req.notes.strip(),
        )
        db.add(pi)
        db.flush()
        if project.deduct_stock:
            if item.track_stock:
                if req.quantity_required > item.quantity_available:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient stock for {item.name} (need {req.quantity_required}, available {item.quantity_available})",
                    )
                item.quantity_total -= req.quantity_required
                pi.quantity_consumed = req.quantity_required
                pi.consumed_at = utcnow()
                db.add(
                    StockLog(
                        item_id=item.id,
                        project_id=project.id,
                        user_id=current_user.id,
                        delta=-req.quantity_required,
                        reason=f"Deducted for project: {project.name}",
                    )
                )
            else:
                pi.consumed_at = utcnow()
        elif project.status == "RESERVED" and item.track_stock:
            item.quantity_reserved += req.quantity_required

    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.delete("/api/projects/{project_id}/items/{project_item_id}")
def remove_project_item(
    project_id: int,
    project_item_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status == "COMPLETED":
        raise HTTPException(status_code=400, detail="Cannot modify a COMPLETED project")
    pi = (
        db.query(ProjectItem)
        .filter(ProjectItem.id == project_item_id, ProjectItem.project_id == project_id)
        .first()
    )
    if not pi:
        raise HTTPException(status_code=404, detail="BOM entry not found")
    consumed = pi.quantity_consumed or 0
    unconsumed = max(0, pi.quantity_required - consumed)
    if project.status == "RESERVED" and pi.item and pi.item.track_stock:
        pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - unconsumed)
    if consumed > 0 and pi.item and pi.item.track_stock:
        pi.item.quantity_total += consumed
        db.add(
            StockLog(
                item_id=pi.item.id,
                project_id=project.id,
                user_id=current_user.id,
                delta=consumed,
                reason=f"Returned removed BOM material from project: {project.name}",
            )
        )
    db.delete(pi)
    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.post("/api/projects/{project_id}/status")
def transition_project_status(
    project_id: int,
    req: ProjectStatusTransition,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    target = req.status.upper()
    if target not in ("DRAFT", "RESERVED", "COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Invalid project status")

    current = project.status
    if current == target:
        _, _, _, get_full_path, _ = build_location_maps(db)
        return serialize_project(project, get_full_path)

    if current == "COMPLETED":
        raise HTTPException(status_code=400, detail="Completed project cannot transition to another state")

    # 1. DRAFT / CANCELLED -> RESERVED: reserve remaining unconsumed quantities
    if current in ("DRAFT", "CANCELLED") and target == "RESERVED":
        for pi in project.items:
            rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
            if pi.item and pi.item.track_stock and rem > 0:
                pi.item.quantity_reserved += rem

    # 2. RESERVED -> DRAFT: release unconsumed reservation
    elif current == "RESERVED" and target == "DRAFT":
        for pi in project.items:
            rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
            if pi.item and pi.item.track_stock and rem > 0:
                pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - rem)

    # 3. DRAFT / RESERVED -> CANCELLED: release unconsumed reservation and return any pre-deducted stock
    elif current in ("DRAFT", "RESERVED") and target == "CANCELLED":
        for pi in project.items:
            consumed = pi.quantity_consumed or 0
            rem = max(0, pi.quantity_required - consumed)
            if current == "RESERVED" and pi.item and pi.item.track_stock and rem > 0:
                pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - rem)
            if consumed > 0 and pi.item and pi.item.track_stock:
                pi.item.quantity_total += consumed
                pi.quantity_consumed = 0
                pi.consumed_at = None
                db.add(
                    StockLog(
                        item_id=pi.item.id,
                        project_id=project.id,
                        user_id=current_user.id,
                        delta=consumed,
                        reason=f"Returned from cancelled project: {project.name}",
                    )
                )

    # 4. DRAFT / RESERVED -> COMPLETED: optionally deduct remaining stock & create finished item
    elif current in ("DRAFT", "RESERVED") and target == "COMPLETED":
        if req.deduct_stock:
            _deduct_project_materials(project, current_user, db, reason_prefix="Consumed by project")
        else:
            now = utcnow()
            for pi in project.items:
                rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
                if current == "RESERVED" and pi.item and pi.item.track_stock and rem > 0:
                    pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - rem)
                if not pi.consumed_at:
                    pi.consumed_at = now

        if req.create_finished_item:
            _create_finished_item_for_project(project, req.finished_item, current_user, db)

    project.status = target
    db.commit()
    db.refresh(project)
    _, _, _, get_full_path, _ = build_location_maps(db)
    return serialize_project(project, get_full_path)


@app.delete("/api/projects/{project_id}")
def delete_project(
    project_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status == "RESERVED":
        for pi in project.items:
            rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
            if pi.item and rem > 0:
                pi.item.quantity_reserved = max(0, pi.item.quantity_reserved - rem)
    db.delete(project)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Restock & Shopping List
# ---------------------------------------------------------------------------
@app.get("/api/restock")
def get_restock_list(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, _, _, get_full_path, _ = build_location_maps(db)
    items = db.query(Item).order_by(Item.name).all()
    draft_projects = db.query(Project).filter(Project.status == "DRAFT").all()
    draft_demand: Dict[int, int] = {}
    project_names_by_item: Dict[int, List[str]] = {}

    for p in draft_projects:
        for pi in p.items:
            rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
            if rem > 0:
                draft_demand[pi.item_id] = draft_demand.get(pi.item_id, 0) + rem
                project_names_by_item.setdefault(pi.item_id, []).append(f"{p.name} (Draft: {rem})")

    reserved_projects = db.query(Project).filter(Project.status == "RESERVED").all()
    for p in reserved_projects:
        for pi in p.items:
            rem = max(0, pi.quantity_required - (pi.quantity_consumed or 0))
            if rem > 0:
                project_names_by_item.setdefault(pi.item_id, []).append(f"{p.name} (Reserved: {rem})")

    restock_entries = []
    for item in items:
        if not item.track_stock:
            continue
        unreserved_Demand = draft_demand.get(item.id, 0)
        # Net projected available after fulfilling all RESERVED and DRAFT projects:
        projected_available = item.quantity_total - item.quantity_reserved - unreserved_Demand
        shortage_for_projects = max(0, -projected_available)
        below_min = max(0, item.min_stock - max(0, projected_available)) if item.min_stock > 0 else 0
        recommended_order = shortage_for_projects + below_min

        if recommended_order > 0:
            restock_entries.append(
                {
                    "item_id": item.id,
                    "name": item.name,
                    "sku_mpn": item.sku_mpn,
                    "unit": item.unit,
                    "location_path": get_full_path(item.location_id),
                    "quantity_total": item.quantity_total,
                    "quantity_reserved": item.quantity_reserved,
                    "draft_demand": unreserved_Demand,
                    "min_stock": item.min_stock,
                    "shortage_for_projects": shortage_for_projects,
                    "recommended_order": recommended_order,
                    "supplier_name": item.supplier_name,
                    "supplier_url": item.supplier_url,
                    "projects": project_names_by_item.get(item.id, []),
                }
            )
    return restock_entries


# ---------------------------------------------------------------------------
# QR Code Label Generation (SVG)
# ---------------------------------------------------------------------------
def generate_svg_qr(payload: str) -> str:
    factory = qrcode.image.svg.SvgPathImage
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(image_factory=factory)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


@app.get("/api/qr/item/{item_id}.svg")
def qr_for_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    canonical_code = f"ART-{item.id:04d}"
    svg_data = generate_svg_qr(canonical_code)
    return Response(content=svg_data, media_type="image/svg+xml")


@app.get("/api/qr/location/{loc_id}.svg")
def qr_for_location(
    loc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == loc_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    canonical_code = f"LOC-{loc.id:04d}"
    svg_data = generate_svg_qr(canonical_code)
    return Response(content=svg_data, media_type="image/svg+xml")


# ---------------------------------------------------------------------------
# 203-DPI (8 dots/mm) High-Contrast Monochrome Thermal Label PNG Generator
# Optimized for Phomemo M110 / Print Master / ESC-POS Bluetooth printers
# ---------------------------------------------------------------------------
PHOMEMO_SIZE_PRESETS: Dict[str, Tuple[int, int]] = {
    "40x30": (320, 240),  # 40 x 30 mm @ 203 DPI (8 dots/mm) — Phomemo M110 Default
    "50x30": (400, 240),  # 50 x 30 mm @ 203 DPI
    "40x20": (320, 160),  # 40 x 20 mm @ 203 DPI
    "30x20": (240, 160),  # 30 x 20 mm @ 203 DPI
    "50x50": (400, 400),  # 50 x 50 mm @ 203 DPI
    "62x29": (496, 232),  # 62 x 29 mm @ 203 DPI
}


def _load_thermal_font(size: int, bold: bool = False) -> Any:
    candidates = (
        ["arialbd.ttf", "SegoeUIBold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
        if bold
        else ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size=size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _wrap_text_lines(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        candidate = f"{cur} {w}".strip() if cur else w
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    break
                cur = w
            else:
                # Single word exceeds max_width: hard-slice characters
                part = w
                while len(part) > 1 and (draw.textbbox((0, 0), part, font=font)[2]) > max_width:
                    part = part[:-1]
                lines.append(part)
                if len(lines) >= max_lines:
                    cur = ""
                    break
                cur = w[len(part):]
    if cur and len(lines) < max_lines:
        lines.append(cur)
    # Clamp final line width if still too wide
    if lines:
        last = lines[-1]
        while len(last) > 1 and (draw.textbbox((0, 0), last, font=font)[2]) > max_width:
            last = last[:-1]
        lines[-1] = last
    return lines


def render_thermal_label_png(
    label_type: str,
    title: str,
    subtitle: str,
    path_text: str,
    qr_payload: str,
    size_preset: str = "40x30",
) -> bytes:
    width, height = PHOMEMO_SIZE_PRESETS.get(size_preset, (320, 240))
    canvas = Image.new("L", (width, height), color=255)
    draw = ImageDraw.Draw(canvas)

    # Outer border (2px black frame inside 2px margin so thermal edges don't clip)
    draw.rectangle([2, 2, width - 3, height - 3], outline=0, width=2)

    # Generate crisp 1-bit QR matrix without anti-aliasing
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=1,
    )
    qr.add_data(qr_payload)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("L")

    pad = 8 if height >= 200 else 5
    if size_preset == "50x50":
        # Square layout: large QR centered on top, text block below
        qr_target = min(width - 2 * pad, int(height * 0.46))
        qr_resized = qr_img.resize((qr_target, qr_target), resample=Image.Resampling.NEAREST)
        qr_x = (width - qr_target) // 2
        qr_y = pad
        canvas.paste(qr_resized, (qr_x, qr_y))
        text_x = pad + 4
        text_y = qr_y + qr_target + 6
        text_w = width - 2 * (pad + 4)
    else:
        # Horizontal sticker layout: compact Version-1 QR on the left, wide bold text area on the right
        max_qr_w = int(width * 0.45) if label_type == "guest" else int(width * 0.36)
        qr_target = min(height - 2 * pad, max_qr_w)
        qr_resized = qr_img.resize((qr_target, qr_target), resample=Image.Resampling.NEAREST)
        qr_x = pad
        qr_y = (height - qr_target) // 2
        canvas.paste(qr_resized, (qr_x, qr_y))
        text_x = qr_x + qr_target + (10 if width >= 300 else 6)
        text_y = pad + 2
        text_w = max(60, width - text_x - pad)

    compact = height <= 165 or width <= 250

    if label_type == "guest":
        # GUEST PASS QR STICKER: Large bold GUEST PASS header, SCAN WITH PHONE, View & Check Out
        f_badge = _load_thermal_font(15 if compact else 18, bold=True)
        f_main = _load_thermal_font(20 if compact else 25, bold=True)
        f_sub = _load_thermal_font(15 if compact else 18, bold=True)

        badge_text = "GUEST PASS"
        bb = draw.textbbox((0, 0), badge_text, font=f_badge)
        bw = min(text_w, (bb[2] - bb[0]) + 14)
        bh = (bb[3] - bb[1]) + 8
        draw.rectangle([text_x, text_y, text_x + bw, text_y + bh], fill=0)
        draw.text((text_x + 7, text_y + 3), badge_text, fill=255, font=f_badge)
        cur_y = text_y + bh + (6 if compact else 12)

        main_lines = _wrap_text_lines(draw, title or "SCAN WITH PHONE", f_main, text_w, max_lines=2)
        for ln in main_lines:
            draw.text((text_x, cur_y), ln, fill=0, font=f_main)
            lb = draw.textbbox((0, 0), ln, font=f_main)
            cur_y += max(22 if compact else 28, (lb[3] - lb[1]) + 4)

        if path_text:
            cur_y += 4
            draw.line([(text_x, cur_y), (width - pad, cur_y)], fill=0, width=2)
            cur_y += 5
            sub_lines = _wrap_text_lines(draw, path_text, f_sub, text_w, max_lines=2)
            for sl in sub_lines:
                if cur_y + 16 > height - 3:
                    break
                draw.text((text_x, cur_y), sl, fill=0, font=f_sub)
                lb = draw.textbbox((0, 0), sl, font=f_sub)
                cur_y += max(18 if compact else 22, (lb[3] - lb[1]) + 3)
    elif label_type == "location":
        # STORAGE LOCATION STICKER: Make the storage path (e.g. S2 / C1 / Box 1) huge and bold
        f_badge = _load_thermal_font(15 if compact else 18, bold=True)
        f_main = _load_thermal_font(24 if compact else 32, bold=True)
        f_sub = _load_thermal_font(17 if compact else 22, bold=True)

        badge_text = f"STORAGE  {subtitle}" if subtitle else "STORAGE BIN"
        bb = draw.textbbox((0, 0), badge_text, font=f_badge)
        bw = min(text_w, (bb[2] - bb[0]) + 12)
        bh = (bb[3] - bb[1]) + 8
        draw.rectangle([text_x, text_y, text_x + bw, text_y + bh], fill=0)
        draw.text((text_x + 6, text_y + 3), badge_text, fill=255, font=f_badge)
        cur_y = text_y + bh + (8 if compact else 14)

        display_loc = path_text or title
        loc_lines = _wrap_text_lines(draw, display_loc, f_main, text_w, max_lines=3)
        for ln in loc_lines:
            draw.text((text_x, cur_y), ln, fill=0, font=f_main)
            lb = draw.textbbox((0, 0), ln, font=f_main)
            cur_y += max(26 if compact else 36, (lb[3] - lb[1]) + 6)
    else:
        # ITEM STICKER: Large bold Item No. badge, large bold Item Name, and large bold Storage Location
        f_badge = _load_thermal_font(15 if compact else 19, bold=True)
        f_title = _load_thermal_font(19 if compact else 24, bold=True)
        f_path = _load_thermal_font(18 if compact else 24, bold=True)

        # Top Badge combines "ITEM" and the numeric Item No. (e.g. "ITEM #0002") to save vertical space
        clean_num = (subtitle or "").replace("ART-", "")
        badge_text = f"ITEM #{clean_num}" if clean_num else "ITEM"
        bb = draw.textbbox((0, 0), badge_text, font=f_badge)
        bw = min(text_w, (bb[2] - bb[0]) + 12)
        bh = (bb[3] - bb[1]) + 8
        draw.rectangle([text_x, text_y, text_x + bw, text_y + bh], fill=0)
        draw.text((text_x + 6, text_y + 3), badge_text, fill=255, font=f_badge)
        cur_y = text_y + bh + (6 if compact else 10)

        # Bold Item Name (2 lines max on compact, 3 lines on 40x30 / 50x30)
        max_title_lines = 2 if compact else 3
        title_lines = _wrap_text_lines(draw, title, f_title, text_w, max_lines=max_title_lines)
        for ln in title_lines:
            draw.text((text_x, cur_y), ln, fill=0, font=f_title)
            lb = draw.textbbox((0, 0), ln, font=f_title)
            cur_y += max(21 if compact else 27, (lb[3] - lb[1]) + 4)

        # Prominent Bold Storage Location block at bottom
        if path_text:
            cur_y += 4
            draw.line([(text_x, cur_y), (width - pad, cur_y)], fill=0, width=2)
            cur_y += 5
            path_lines = _wrap_text_lines(draw, path_text, f_path, text_w, max_lines=1 if compact else 2)
            for pl in path_lines:
                if cur_y + 18 > height - 3:
                    break
                draw.text((text_x, cur_y), pl, fill=0, font=f_path)
                lb = draw.textbbox((0, 0), pl, font=f_path)
                cur_y += max(20 if compact else 26, (lb[3] - lb[1]) + 3)

    # Threshold strictly to pure black/white (0 or 255) so thermal printhead produces razor-sharp edges
    bw_img = canvas.point(lambda p: 255 if p > 150 else 0, mode="1")
    out = io.BytesIO()
    bw_img.save(out, format="PNG", dpi=(203, 203))
    return out.getvalue()


def resolve_location_full_path(db: Session, loc_id: Optional[int]) -> Optional[str]:
    if not loc_id:
        return None
    locs = {l.id: l for l in db.query(Location).all()}
    cur = locs.get(loc_id)
    if not cur:
        return None
    parts: List[str] = []
    seen: Set[int] = set()
    while cur and cur.id not in seen:
        seen.add(cur.id)
        parts.append(cur.name)
        cur = locs.get(cur.parent_id) if cur.parent_id else None
    return " / ".join(reversed(parts)) if parts else None


@app.get("/api/qr/item/{item_id}/label.png")
def thermal_label_png_for_item(
    item_id: int,
    size: str = "40x30",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    canonical_code = f"ART-{item.id:04d}"
    loc_path = resolve_location_full_path(db, item.location_id)
    if loc_path and item.bin_detail:
        if loc_path.lower().endswith(item.bin_detail.strip().lower()):
            full_loc = loc_path
        else:
            full_loc = f"{loc_path} / {item.bin_detail}"
    elif loc_path:
        full_loc = loc_path
    elif item.bin_detail:
        full_loc = item.bin_detail
    else:
        full_loc = "Unassigned"
    subtitle = item.sku_mpn if (item.sku_mpn and item.sku_mpn.isdigit()) else f"{item.id:04d}"
    png_bytes = render_thermal_label_png(
        label_type="item",
        title=item.name,
        subtitle=subtitle,
        path_text=full_loc,
        qr_payload=canonical_code,
        size_preset=size,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="label_item_{item.id}_{size}.png"'},
    )


@app.get("/api/qr/location/{loc_id}/label.png")
def thermal_label_png_for_location(
    loc_id: int,
    size: str = "40x30",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == loc_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    canonical_code = f"LOC-{loc.id:04d}"
    full_path = resolve_location_full_path(db, loc.id) or loc.name
    subtitle = loc.description or canonical_code
    png_bytes = render_thermal_label_png(
        label_type="location",
        title=loc.name,
        subtitle=subtitle,
        path_text=full_path,
        qr_payload=canonical_code,
        size_preset=size,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="label_loc_{loc.id}_{size}.png"'},
    )


@app.get("/api/qr/guest-pass.svg")
def qr_for_guest_pass(
    request: Request,
    base_url: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _, guest_token, _ = get_guest_access_config(db)
    eff_base = (base_url or str(request.base_url)).strip().rstrip("/")
    qr_url = f"{eff_base}/g/{guest_token}"
    svg_data = generate_svg_qr(qr_url)
    return Response(content=svg_data, media_type="image/svg+xml")


@app.get("/api/qr/guest-pass/label.png")
def thermal_label_png_for_guest_pass(
    request: Request,
    size: str = "40x30",
    base_url: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _, guest_token, _ = get_guest_access_config(db)
    eff_base = (base_url or str(request.base_url)).strip().rstrip("/")
    qr_url = f"{eff_base}/g/{guest_token}"
    png_bytes = render_thermal_label_png(
        label_type="guest",
        title="SCAN WITH PHONE",
        subtitle="GUEST PASS",
        path_text="View & Check Out",
        qr_payload=qr_url,
        size_preset=size,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="label_guest_pass_{size}.png"'},
    )


# ---------------------------------------------------------------------------
# Server-Side Direct Bluetooth Printing Engine (MX06 Cat Printer + Phomemo M110 + ESC/POS)
# Works from ALL browsers (Brave, Firefox, Safari, Chrome, Mobile) without
# needing browser Web Bluetooth flags enabled.
# ---------------------------------------------------------------------------
def _crc8_mx06(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if (crc & 0x80) else (crc << 1) & 0xFF
    return crc


def _make_mx06_packet(cmd: int, payload: bytes) -> bytes:
    ln = len(payload)
    return bytes([0x51, 0x78, cmd, 0x00, ln & 0xFF, (ln >> 8) & 0xFF]) + payload + bytes([_crc8_mx06(payload), 0xFF])


def build_mx06_cat_printer_commands(
    png_bytes: bytes,
    density: int = 12,
    feed_lines: int = 55,
) -> List[bytes]:
    """Builds the 51 78 command list for MX06 / MX05 / MX10 / GB01 / GT01 (0000AE30 -> 0000AE01) 384-dot printers."""
    im = Image.open(io.BytesIO(png_bytes)).convert("L")
    if im.width > 384:
        new_h = max(1, int(round(im.height * (384 / im.width))))
        im = im.resize((384, new_h), resample=Image.Resampling.NEAREST)
    canvas = Image.new("L", (384, im.height), color=255)
    canvas.paste(im, ((384 - im.width) // 2, 0))
    px = canvas.load()

    density_clamped = max(1, min(15, int(density or 12)))
    energy = int(6000 + (density_clamped / 15.0) * 11000)  # 6000..17000

    cmds: List[bytes] = [
        _make_mx06_packet(0xA4, bytes([0x33])),
        _make_mx06_packet(0xA6, bytes([0xAA, 0x55, 0x17, 0x38, 0x44, 0x5F, 0x5F, 0x5F, 0x44, 0x38, 0x2C])),
        _make_mx06_packet(0xAF, energy.to_bytes(2, "little")),
        _make_mx06_packet(0xBE, bytes([0x00])),
        _make_mx06_packet(0xBD, bytes([25])),
    ]

    for y in range(canvas.height):
        row = bytearray(48)
        for xb in range(48):
            b = 0
            x_base = xb * 8
            for bit in range(8):
                if px[x_base + bit, y] < 150:
                    b |= 1 << bit
            row[xb] = b
        cmds.append(_make_mx06_packet(0xA2, bytes(row)))

    cmds.extend(
        [
            _make_mx06_packet(0xA1, int(feed_lines).to_bytes(2, "little")),
            _make_mx06_packet(0xA6, bytes([0xAA, 0x55, 0x17, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x17])),
            _make_mx06_packet(0xA3, bytes([0x00])),
        ]
    )
    return cmds


def build_thermal_printer_packet(
    png_bytes: bytes,
    protocol: str = "phomemo_m110",
    density: int = 12,
    speed: int = 5,
    media_type: str = "gaps",
) -> bytes:
    """Converts a 203-DPI monochrome PNG into a binary MX06, Phomemo M110, or ESC/POS raster command stream."""
    if protocol in ("mx06_cat", "mx06"):
        return b"".join(build_mx06_cat_printer_commands(png_bytes, density=density))

    img = Image.open(io.BytesIO(png_bytes)).convert("L")
    orig_w, height = img.size
    width = ((orig_w + 7) // 8) * 8
    if width != orig_w:
        padded = Image.new("L", (width, height), color=255)
        padded.paste(img, (0, 0))
        img = padded

    bytes_per_row = width // 8
    px = img.load()
    raster = bytearray(bytes_per_row * height)
    for y in range(height):
        row_offset = y * bytes_per_row
        for x_byte in range(bytes_per_row):
            b = 0
            x_base = x_byte * 8
            for bit in range(8):
                if px[x_base + bit, y] < 150:
                    b |= 1 << (7 - bit)
            raster[row_offset + x_byte] = b

    density_val = max(1, min(15, int(density or 12)))
    speed_val = max(1, min(5, int(speed or 5)))
    media_map = {"gaps": 0x0A, "continuous": 0x0B, "mark": 0x26}
    media_byte = media_map.get(media_type, 0x0A)

    if protocol == "phomemo_m110":
        # Authentic Phomemo M110 / M120 / M200 protocol:
        # Speed (1B 4E 0D), Density (1B 4E 04), Media type (1F 11),
        # 127-line GS v 0 stripes (1D 76 30 00), and M110 end-of-job gap feed (1F F0 05 00 + 1F F0 03 00)
        out = bytearray([0x1B, 0x4E, 0x0D, speed_val, 0x1B, 0x4E, 0x04, density_val, 0x1F, 0x11, media_byte])
        max_block_lines = 127
        for y0 in range(0, height, max_block_lines):
            lines = min(max_block_lines, height - y0)
            out.extend(
                [
                    0x1D,
                    0x76,
                    0x30,
                    0x00,
                    bytes_per_row & 0xFF,
                    (bytes_per_row >> 8) & 0xFF,
                    lines & 0xFF,
                    (lines >> 8) & 0xFF,
                ]
            )
            out.extend(raster[y0 * bytes_per_row : (y0 + lines) * bytes_per_row])
        out.extend([0x1F, 0xF0, 0x05, 0x00, 0x1F, 0xF0, 0x03, 0x00])
        return bytes(out)

    # Generic ESC/POS / Phomemo D30 raster packet
    out = bytearray(
        [
            0x1B,
            0x40,
            0x1B,
            0x61,
            0x01,
            0x1D,
            0x76,
            0x30,
            0x00,
            bytes_per_row & 0xFF,
            (bytes_per_row >> 8) & 0xFF,
            height & 0xFF,
            (height >> 8) & 0xFF,
        ]
    )
    out.extend(raster)
    out.extend([0x1B, 0x64, 0x02])
    return bytes(out)


@app.get("/api/bt/discover")
async def discover_server_bluetooth_printers(
    current_user: User = Depends(get_current_user),
):
    """Discovers BLE devices, OS-paired Bluetooth Classic RFCOMM devices, and Serial/Bluetooth COM ports from the server."""
    devices: List[Dict[str, Any]] = []
    seen_keys: Set[str] = set()

    # 1. Serial & Bluetooth SPP COM Ports (pyserial)
    try:
        import serial.tools.list_ports

        for p in serial.tools.list_ports.comports():
            key = f"serial:{p.device}"
            if key not in seen_keys:
                seen_keys.add(key)
                desc = p.description or p.device
                devices.append(
                    {
                        "transport": "serial",
                        "address": p.device,
                        "name": f"{desc} ({p.device})",
                        "details": f"Serial / Bluetooth SPP Port ({p.hwid or 'COM'})",
                    }
                )
    except Exception:
        pass

    # 2. Windows Paired Bluetooth Classic Devices (extract 12-hex MAC for direct AF_BLUETOOTH RFCOMM socket)
    if os.name == "nt":
        try:
            import subprocess

            cmd = [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | Select-Object FriendlyName, InstanceId, Status | ConvertTo-Json -Compress",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
            if proc.returncode == 0 and proc.stdout.strip():
                raw_list = json.loads(proc.stdout.strip())
                if isinstance(raw_list, dict):
                    raw_list = [raw_list]
                for entry in raw_list:
                    inst = str(entry.get("InstanceId") or "")
                    fname = str(entry.get("FriendlyName") or "").strip()
                    m = re.search(r"DEV_([0-9A-Fa-f]{12})", inst)
                    if m and fname:
                        hex_mac = m.group(1).upper()
                        mac = ":".join(hex_mac[i : i + 2] for i in range(0, 12, 2))
                        # Register both RFCOMM (Bluetooth Classic) and BLE candidate for this paired device
                        rf_key = f"rfcomm:{mac}"
                        if rf_key not in seen_keys:
                            seen_keys.add(rf_key)
                            devices.append(
                                {
                                    "transport": "rfcomm",
                                    "address": mac,
                                    "name": f"{fname} [{mac}]",
                                    "details": f"Paired Bluetooth Classic (RFCOMM) — Status: {entry.get('Status', 'OK')}",
                                }
                            )
                        ble_key = f"ble:{mac}"
                        if ble_key not in seen_keys:
                            seen_keys.add(ble_key)
                            devices.append(
                                {
                                    "transport": "ble",
                                    "address": mac,
                                    "name": f"{fname} [{mac}]",
                                    "details": f"Paired Bluetooth Low Energy (BLE) — Status: {entry.get('Status', 'OK')}",
                                }
                            )
        except Exception:
            pass

    # 3. Live BLE Scan via BleakScanner (with return_adv=True to capture local_name & service UUIDs)
    try:
        from bleak import BleakScanner

        ble_found = await BleakScanner.discover(timeout=4.5, return_adv=True)
        for addr_key, (d, adv) in ble_found.items():
            addr = str(d.address or addr_key or "").strip()
            name = str(d.name or getattr(adv, "local_name", "") or "").strip()
            uuids = [str(u).lower() for u in (getattr(adv, "service_uuids", []) or [])]
            is_printer = any(
                k in name.lower() for k in ("mx0", "mx1", "phomemo", "m110", "m120", "m200", "gb0", "gt0", "printer", "niimbot", "q199")
            ) or any(u.startswith(("0000af30", "0000ae30", "0000ff00", "000018f0", "0000fee7")) for u in uuids)
            if not name and not is_printer:
                continue
            disp_name = name or f"BLE Printer {addr}"
            key = f"ble:{addr.upper()}"
            if key not in seen_keys:
                seen_keys.add(key)
                devices.append(
                    {
                        "transport": "ble",
                        "address": addr,
                        "name": f"{disp_name} [{addr}]",
                        "details": "Live BLE Thermal Printer" if is_printer else "Live Discovered BLE Device",
                        "is_printer": is_printer,
                    }
                )
    except Exception:
        pass

    devices.sort(key=lambda x: (0 if x.get("is_printer") else 1, 0 if "mx06" in x.get("name", "").lower() else 1))
    return {"devices": devices}


@app.post("/api/bt/print")
async def server_direct_bluetooth_print(
    request: Request,
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Renders a 203-DPI 1-bit sticker and transmits it directly from the server over BLE, RFCOMM, or Serial COM."""
    import asyncio
    import socket
    import time

    target_type = str(payload.get("target_type") or "item").strip().lower()
    target_id = int(payload.get("target_id") or 0)
    transport = str(payload.get("transport") or "ble").strip().lower()
    address = str(payload.get("address") or "").strip()
    rfcomm_channel = int(payload.get("channel") or 1)
    size_preset = str(payload.get("size") or "40x30").strip()
    protocol = str(payload.get("protocol") or "auto").strip().lower()
    density = int(payload.get("density") or 12)
    speed = int(payload.get("speed") or 5)
    media_type = str(payload.get("media_type") or "gaps").strip()

    # If no address was provided (or user hasn't scanned yet), auto-discover MX06 / BLE thermal printer!
    if not address or address.upper() == "AUTO":
        try:
            from bleak import BleakScanner

            ble_found = await BleakScanner.discover(timeout=4.5, return_adv=True)
            for addr_key, (d, adv) in ble_found.items():
                nm = str(d.name or getattr(adv, "local_name", "") or "").strip()
                uuids = [str(u).lower() for u in (getattr(adv, "service_uuids", []) or [])]
                if "mx06" in nm.lower() or any(
                    u.startswith(("0000af30", "0000ae30", "0000ff00", "000018f0")) for u in uuids
                ):
                    address = str(d.address or addr_key)
                    transport = "ble"
                    break
        except Exception:
            pass

    if not address:
        raise HTTPException(
            status_code=400,
            detail="No Bluetooth printer address found. Make sure your MX06 / Phomemo printer is powered on and click 'Scan Bluetooth Printers'.",
        )

    if target_type == "location":
        loc = db.query(Location).filter(Location.id == target_id).first()
        if not loc:
            raise HTTPException(status_code=404, detail="Location not found")
        canonical_code = f"LOC-{loc.id:04d}"
        full_path = resolve_location_full_path(db, loc.id) or loc.name
        subtitle = loc.description or canonical_code
        title = loc.name
        png_bytes = render_thermal_label_png("location", title, subtitle, full_path, canonical_code, size_preset)
    else:
        item = db.query(Item).filter(Item.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        canonical_code = f"ART-{item.id:04d}"
        loc_path = resolve_location_full_path(db, item.location_id)
        if loc_path and item.bin_detail:
            full_loc = f"{loc_path} [{item.bin_detail}]"
        elif loc_path:
            full_loc = loc_path
        elif item.bin_detail:
            full_loc = item.bin_detail
        else:
            full_loc = "Unassigned"
        subtitle = item.sku_mpn or canonical_code
        title = item.name
        png_bytes = render_thermal_label_png("item", title, subtitle, full_loc, canonical_code, size_preset)

    try:
        if transport == "ble":
            from bleak import BleakClient

            preferred = ("0000ae01", "0000ff02", "0000fe02", "00002af1", "49535343-8841")
            async with BleakClient(address, timeout=14.0) as client:
                write_char_uuid = None
                notify_ae02_uuid = None
                use_response = False
                for svc in client.services:
                    for ch in svc.characteristics:
                        cu = str(ch.uuid).lower()
                        props = [p.lower() for p in (ch.properties or [])]
                        if "0000ae02" in cu and "notify" in props:
                            notify_ae02_uuid = ch.uuid
                        if "write-without-response" in props or "write" in props:
                            if any(p in cu for p in preferred) or not write_char_uuid:
                                write_char_uuid = ch.uuid
                                use_response = "write-without-response" not in props
                                if any(p in cu for p in preferred):
                                    break
                if not write_char_uuid:
                    raise RuntimeError(f"Connected to BLE device {address}, but found no writable characteristic.")

                is_mx06_ae01 = "0000ae01" in str(write_char_uuid).lower()
                use_mx06_proto = protocol in ("mx06_cat", "mx06") or (protocol == "auto" and is_mx06_ae01)

                if use_mx06_proto:
                    paused = False

                    def _on_ae02_notify(sender, data: bytearray):
                        nonlocal paused
                        if len(data) >= 7 and data[0] == 0x51 and data[1] == 0x78 and data[2] == 0xAE:
                            paused = data[6] != 0x00

                    if notify_ae02_uuid:
                        try:
                            await client.start_notify(notify_ae02_uuid, _on_ae02_notify)
                        except Exception:
                            pass

                    cmds = build_mx06_cat_printer_commands(png_bytes, density=density, feed_lines=55)
                    total_bytes = 0
                    for cmd_pkt in cmds:
                        while paused:
                            await asyncio.sleep(0.02)
                        await client.write_gatt_char(write_char_uuid, cmd_pkt, response=use_response)
                        total_bytes += len(cmd_pkt)
                        await asyncio.sleep(0.014)
                    await asyncio.sleep(0.4)
                    return {
                        "status": "printed",
                        "transport": "ble",
                        "protocol": "mx06_cat",
                        "address": address,
                        "title": title,
                        "bytes_sent": total_bytes,
                    }

                eff_proto = "phomemo_m110" if protocol == "auto" else protocol
                packet = build_thermal_printer_packet(
                    png_bytes=png_bytes,
                    protocol=eff_proto,
                    density=density,
                    speed=speed,
                    media_type=media_type,
                )
                chunk_sz = 96
                for i in range(0, len(packet), chunk_sz):
                    await client.write_gatt_char(write_char_uuid, packet[i : i + chunk_sz], response=use_response)
                    await asyncio.sleep(0.015)

                return {
                    "status": "printed",
                    "transport": "ble",
                    "protocol": eff_proto,
                    "address": address,
                    "title": title,
                    "bytes_sent": len(packet),
                }

        eff_proto = "phomemo_m110" if protocol == "auto" else protocol
        packet = build_thermal_printer_packet(
            png_bytes=png_bytes,
            protocol=eff_proto,
            density=density,
            speed=speed,
            media_type=media_type,
        )

        if transport == "serial":
            import serial

            def _send_serial():
                with serial.Serial(address, baudrate=115200, timeout=4, write_timeout=4) as ser:
                    chunk_sz = 256
                    for i in range(0, len(packet), chunk_sz):
                        ser.write(packet[i : i + chunk_sz])
                        ser.flush()
                        time.sleep(0.01)

            await asyncio.to_thread(_send_serial)
            return {
                "status": "printed",
                "transport": "serial",
                "address": address,
                "title": title,
                "bytes_sent": len(packet),
            }

        elif transport == "rfcomm":
            if not hasattr(socket, "AF_BLUETOOTH"):
                raise RuntimeError("Python AF_BLUETOOTH RFCOMM sockets are not supported on this OS build.")

            clean_mac = address.upper().replace("-", ":")

            def _send_rfcomm():
                channels_to_try = [rfcomm_channel] + [c for c in (1, 2, 3, 4, 5, 6) if c != rfcomm_channel]
                last_err = None
                for ch in channels_to_try:
                    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
                    s.settimeout(5.0)
                    try:
                        s.connect((clean_mac, ch))
                        chunk_sz = 256
                        for i in range(0, len(packet), chunk_sz):
                            s.sendall(packet[i : i + chunk_sz])
                            time.sleep(0.01)
                        time.sleep(0.15)
                        return ch
                    except Exception as exc:
                        last_err = exc
                    finally:
                        try:
                            s.close()
                        except Exception:
                            pass
                raise RuntimeError(f"RFCOMM connection to {clean_mac} failed: {last_err} (Note: MX06 is a BLE printer; switch Bluetooth Mode from RFCOMM to BLE!)")

            used_ch = await asyncio.to_thread(_send_rfcomm)
            return {
                "status": "printed",
                "transport": "rfcomm",
                "address": clean_mac,
                "channel": used_ch,
                "title": title,
                "bytes_sent": len(packet),
            }

        else:
            raise HTTPException(status_code=400, detail=f"Unsupported Bluetooth transport '{transport}'")

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Direct Bluetooth print to {address} ({transport.upper()}) failed: {exc}",
        ) from exc


# ---------------------------------------------------------------------------
# Camera QR & Barcode Scan Lookup + Distributor 2D Barcode Parser
# ---------------------------------------------------------------------------
def parse_distributor_barcode(raw: str) -> Optional[dict]:
    """
    Parses 2D QR / DataMatrix strings from electronics distributors:
    - LCSC: {pbn:PICK...,on:SO...,pc:C2040,pm:ESP32-S3-WROOM-1,qty:10,...}
    - Mouser / DigiKey ANSI MH10.8.2: [)>...1P<MPN>...Q<QTY>...P<DIST_PN>...
    - Key-Value strings: MPN=...|QTY=...|SUPPLIER=...
    """
    s = (raw or "").strip()
    if len(s) < 6:
        return None

    # 1. LCSC curly-brace key:value format (valid JSON or unquoted keys {pbn:...,pc:...,pm:...,qty:...})
    if s.startswith("{") and s.endswith("}") and (":" in s):
        kv: Dict[str, str] = {}
        try:
            loaded = json.loads(s)
            if isinstance(loaded, dict):
                kv = {str(k).strip().lower(): str(v).strip() for k, v in loaded.items() if v is not None}
        except Exception:
            inner = s[1:-1]
            for part in inner.split(","):
                if ":" in part:
                    k, v = part.split(":", 1)
                    kv[k.strip().strip('"\'').lower()] = v.strip().strip('"\'')
        if "pm" in kv or "pc" in kv:
            mpn = kv.get("pm") or kv.get("pc") or ""
            lcsc_pn = kv.get("pc") or ""
            qty_str = re.sub(r"[^\d]", "", kv.get("qty") or kv.get("q") or "1")
            qty = int(qty_str) if qty_str else 1
            attrs = {}
            if lcsc_pn:
                attrs["LCSC Part #"] = lcsc_pn
            if kv.get("on"):
                attrs["Order No."] = kv["on"]
            return {
                "distributor": "LCSC",
                "sku_mpn": mpn,
                "name": mpn,
                "quantity_total": max(1, qty),
                "supplier_name": "LCSC",
                "supplier_url": f"https://www.lcsc.com/search?q={lcsc_pn or mpn}" if (lcsc_pn or mpn) else "",
                "attributes": attrs,
            }

    # 2. ANSI MH10.8.2 DataMatrix / 2D barcode used by Mouser, DigiKey, TI, etc. ([)> + RS/GS separators or 1P / Q tokens)
    if s.startswith("[)>") or ("1P" in s and any(sep in s for sep in ("\x1d", "\x1e", "|", ";", " "))):
        tokens = [t.strip() for t in re.split(r"[\x1d\x1e\x1c|;\r\n]+", s) if t.strip()]
        mpn = ""
        dist_pn = ""
        qty = 1
        vendor = "Mouser / DigiKey"
        for tok in tokens:
            if tok.startswith("1P") and len(tok) > 2:
                mpn = tok[2:].strip()
            elif tok.startswith("P") and len(tok) > 1 and not tok.startswith("PO"):
                dist_pn = tok[1:].strip()
            elif tok.startswith("Q") and len(tok) > 1 and tok[1:].strip().isdigit():
                qty = max(1, int(tok[1:].strip()))
            elif tok.startswith("1V") and len(tok) > 2:
                vendor = tok[2:].strip()
        if mpn or dist_pn:
            code_val = mpn or dist_pn
            attrs = {}
            if dist_pn and dist_pn != code_val:
                attrs["Distributor P/N"] = dist_pn
            return {
                "distributor": vendor,
                "sku_mpn": code_val,
                "name": code_val,
                "quantity_total": qty,
                "supplier_name": vendor,
                "supplier_url": "",
                "attributes": attrs,
            }

    return None


@app.get("/api/scan/lookup")
def scan_lookup(
    code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = (code or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty scan code")

    _, _, _, get_full_path, get_subtree_ids = build_location_maps(db)

    def build_location_payload(loc: Location) -> dict:
        subtree = get_subtree_ids(loc.id)
        if loc.parent_id is not None:
            loc_items = (
                db.query(Item)
                .filter(
                    or_(
                        Item.location_id.in_(subtree),
                        (Item.location_id == loc.parent_id)
                        & (func.lower(Item.bin_detail) == loc.name.strip().lower()),
                    )
                )
                .order_by(Item.name)
                .all()
            )
        else:
            loc_items = (
                db.query(Item)
                .filter(Item.location_id.in_(subtree))
                .order_by(Item.name)
                .all()
            )
        return {
            "id": loc.id,
            "name": loc.name,
            "description": loc.description,
            "parent_id": loc.parent_id,
            "full_path": get_full_path(loc.id),
            "item_count": len(loc_items),
            "items": [serialize_item(i, get_full_path) for i in loc_items],
        }

    # 1. Check canonical short QR IDs: ART-0001 / RMS:ITEM:1 and LOC-0001 / LOC-001 / RMS:LOC:1
    art_m = re.match(r"^(?:ART-|RMS:ITEM:|ITEM:)0*(\d+)$", raw, re.IGNORECASE)
    if art_m:
        found_item = db.query(Item).filter(Item.id == int(art_m.group(1))).first()
        if found_item:
            return {
                "match_type": "item",
                "raw_code": raw,
                "item": serialize_item(found_item, get_full_path),
            }

    loc_m = re.match(r"^(?:LOC-|RMS:LOC:|LOCATION:)0*(\d+)$", raw, re.IGNORECASE)
    if loc_m:
        found_loc = db.query(Location).filter(Location.id == int(loc_m.group(1))).first()
        if found_loc:
            return {
                "match_type": "location",
                "raw_code": raw,
                **build_location_payload(found_loc),
            }

    # 1b. Legacy support: URL / QR deep-link containing ?item=ID or ?location=ID
    if "item=" in raw or "location=" in raw:
        try:
            parsed = urlparse(raw)
            qs = parse_qs(parsed.query)
            if not qs and "?" in raw:
                qs = parse_qs(raw.split("?", 1)[1])
            if "item" in qs and qs["item"]:
                item_id = int(qs["item"][0])
                found_item = db.query(Item).filter(Item.id == item_id).first()
                if found_item:
                    return {
                        "match_type": "item",
                        "raw_code": raw,
                        "item": serialize_item(found_item, get_full_path),
                    }
            if "location" in qs and qs["location"]:
                loc_id = int(qs["location"][0])
                found_loc = db.query(Location).filter(Location.id == loc_id).first()
                if found_loc:
                    return {
                        "match_type": "location",
                        "raw_code": raw,
                        **build_location_payload(found_loc),
                    }
        except ValueError:
            pass

    all_items = db.query(Item).order_by(Item.name).all()
    raw_lower = raw.lower()

    # 2. Exact match on SKU/MPN, Tags token, or custom attribute value (e.g. Barcode / EAN)
    exact_matches = []
    for it in all_items:
        sku_match = it.sku_mpn and it.sku_mpn.strip().lower() == raw_lower
        tag_tokens = [t.strip().lower() for t in re.split(r"[,;\s]+", it.tags or "") if t.strip()]
        attr_vals = [str(v).strip().lower() for v in (it.attributes or {}).values() if v is not None]
        if sku_match or raw_lower in tag_tokens or raw_lower in attr_vals:
            exact_matches.append(it)

    if len(exact_matches) == 1:
        return {
            "match_type": "item",
            "raw_code": raw,
            "item": serialize_item(exact_matches[0], get_full_path),
        }
    elif len(exact_matches) > 1:
        return {
            "match_type": "multiple_items",
            "raw_code": raw,
            "items": [serialize_item(i, get_full_path) for i in exact_matches],
        }

    # 3. Check human-readable ID patterns ART-0001 or LOC-001
    art_m = re.match(r"^ART-0*(\d+)$", raw, re.IGNORECASE)
    if art_m:
        found_item = db.query(Item).filter(Item.id == int(art_m.group(1))).first()
        if found_item:
            return {
                "match_type": "item",
                "raw_code": raw,
                "item": serialize_item(found_item, get_full_path),
            }

    loc_m = re.match(r"^LOC-0*(\d+)$", raw, re.IGNORECASE)
    if loc_m:
        found_loc = db.query(Location).filter(Location.id == int(loc_m.group(1))).first()
        if found_loc:
            return {
                "match_type": "location",
                "raw_code": raw,
                **build_location_payload(found_loc),
            }

    # 3b. Exact match on Storage Location full_path or name (e.g. "Shelf1 / C01", "Shelf1", "C01")
    all_locs = db.query(Location).all()
    for loc in all_locs:
        fp = get_full_path(loc.id)
        if fp.strip().lower() == raw_lower or loc.name.strip().lower() == raw_lower:
            return {
                "match_type": "location",
                "raw_code": raw,
                **build_location_payload(loc),
            }

    # 3c. Parse Distributor 2D QR/DataMatrix (LCSC, Mouser, DigiKey) before fuzzy/partial fallback
    parsed_dist = parse_distributor_barcode(raw)
    if parsed_dist and parsed_dist.get("sku_mpn"):
        dist_mpn_low = parsed_dist["sku_mpn"].strip().lower()
        for it in all_items:
            if (it.sku_mpn or "").strip().lower() == dist_mpn_low or it.name.strip().lower() == dist_mpn_low:
                return {
                    "match_type": "item",
                    "raw_code": raw,
                    "parsed_distributor": parsed_dist,
                    "item": serialize_item(it, get_full_path),
                }

    # 4. Distributor 2D QR/DataMatrix payload (e.g., LCSC / Mouser / DigiKey strings containing a known MPN)
    partial_matches = []
    for it in all_items:
        sku_clean = (it.sku_mpn or "").strip().lower()
        if len(sku_clean) >= 4 and (sku_clean in raw_lower or raw_lower in sku_clean):
            partial_matches.append(it)
        elif len(raw_lower) >= 3 and raw_lower in it.name.lower():
            partial_matches.append(it)

    if len(partial_matches) == 1:
        return {
            "match_type": "item",
            "raw_code": raw,
            "parsed_distributor": parsed_dist,
            "item": serialize_item(partial_matches[0], get_full_path),
        }
    elif len(partial_matches) > 1:
        return {
            "match_type": "multiple_items",
            "raw_code": raw,
            "parsed_distributor": parsed_dist,
            "items": [serialize_item(i, get_full_path) for i in partial_matches],
        }

    return {
        "match_type": "none",
        "raw_code": raw,
        "parsed_distributor": parsed_dist,
        "items": [],
    }


def _decode_qr_or_barcode_from_image_bytes(raw_bytes: bytes) -> Optional[str]:
    """Server-side multi-scale QR code and 1D barcode decoder using Pillow + OpenCV."""
    import cv2
    import numpy as np

    try:
        pil_img = Image.open(io.BytesIO(raw_bytes))
        pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}")

    rgb = np.array(pil_img)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    qr_det = cv2.QRCodeDetector()
    bc_det = None
    try:
        bc_det = cv2.barcode.BarcodeDetector()
    except Exception:
        bc_det = None

    def _try_frame(frame_bgr) -> Optional[str]:
        try:
            val, _, _ = qr_det.detectAndDecode(frame_bgr)
            if val and val.strip():
                return val.strip()
        except Exception:
            pass
        try:
            ok, decoded_info, _, _ = qr_det.detectAndDecodeMulti(frame_bgr)
            if ok and decoded_info:
                for d in decoded_info:
                    if d and d.strip():
                        return d.strip()
        except Exception:
            pass
        if bc_det is not None:
            try:
                res = bc_det.detectAndDecodeWithType(frame_bgr)
                if isinstance(res, tuple) and len(res) >= 2:
                    decoded_list = res[1] if isinstance(res[0], bool) else res[0]
                    if isinstance(decoded_list, (list, tuple)):
                        for d in decoded_list:
                            if d and str(d).strip():
                                return str(d).strip()
            except Exception:
                pass
        return None

    h, w = bgr.shape[:2]
    candidates = [bgr]

    # Multi-scale resized passes
    for max_dim in (1400, 1000, 640):
        if max(h, w) > max_dim:
            scale = max_dim / float(max(h, w))
            resized = cv2.resize(
                bgr,
                (max(32, int(w * scale)), max(32, int(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
            candidates.append(resized)

    # Center 60% crop pass (when QR code is in the center of a wide phone camera photo)
    if h >= 200 and w >= 200:
        cy0, cy1 = int(h * 0.2), int(h * 0.8)
        cx0, cx1 = int(w * 0.2), int(w * 0.8)
        candidates.append(bgr[cy0:cy1, cx0:cx1])

    for cand in candidates:
        found = _try_frame(cand)
        if found:
            return found
        # Grayscale + contrast-equalized + Otsu threshold pass
        gray = cv2.cvtColor(cand, cv2.COLOR_BGR2GRAY)
        found = _try_frame(gray)
        if found:
            return found
        eq = cv2.equalizeHist(gray)
        found = _try_frame(eq)
        if found:
            return found
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        found = _try_frame(thresh)
        if found:
            return found

    return None


@app.post("/api/scan/decode-image")
async def decode_barcode_or_qr_from_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Decodes a QR code or barcode from a captured phone/webcam image on the server."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty image upload")
    decoded = _decode_qr_or_barcode_from_image_bytes(raw_bytes)
    if not decoded:
        raise HTTPException(
            status_code=422,
            detail="No readable QR code or barcode detected in photo. Move slightly closer and keep the code in focus.",
        )
    return {"ok": True, "decoded_text": decoded}


def ensure_tls_certificate() -> Tuple[Path, Path]:
    """Generates a self-signed SAN TLS certificate covering localhost and all local LAN IPs so smartphones get HTTPS secure context."""
    import datetime as dt
    import ipaddress
    import socket
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    cert_dir = DATA_DIR / "certs"
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "server.crt"
    key_path = cert_dir / "server.key"
    if cert_path.exists() and key_path.exists() and cert_path.stat().st_size > 200 and key_path.stat().st_size > 200:
        return cert_path, key_path

    # Collect current host IPs
    ips: Set[str] = {"127.0.0.1"}
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            addr = info[4][0]
            if ":" not in addr:
                ips.add(addr)
    except Exception:
        pass
    for probe_target in ("8.8.8.8", "10.255.255.255"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe_target, 80))
            ips.add(s.getsockname()[0])
            s.close()
        except Exception:
            pass

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "tiny_RMS Homeserver"),
            x509.NameAttribute(NameOID.COMMON_NAME, "tiny_RMS Local HTTPS"),
        ]
    )
    san_entries: List[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName("truenas.local"),
    ]
    for ip_str in sorted(ips):
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))
        except ValueError:
            pass

    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


# ---------------------------------------------------------------------------
# Database Backup & Restore + CSV Export & Import
# ---------------------------------------------------------------------------
@app.get("/api/admin/backup")
def download_sqlite_backup(
    current_user: User = Depends(require_write_user),
):
    """Creates a consistent online backup of the SQLite database (including all photos and PDFs) and downloads it."""
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".db", prefix="tiny_rms_backup_")
    os.close(tmp_fd)
    try:
        src_conn = sqlite3.connect(str(DB_PATH))
        dst_conn = sqlite3.connect(tmp_name)
        with dst_conn:
            src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()
        data = Path(tmp_name).read_bytes()
    finally:
        Path(tmp_name).unlink(missing_ok=True)

    ts = utcnow().strftime("%Y%m%d_%H%M%S")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="tiny_rms_backup_{ts}.db"'},
    )


@app.post("/api/admin/restore")
async def restore_sqlite_backup(
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_user),
):
    """Restores the SQLite database from an uploaded .db backup file."""
    raw = await file.read()
    if len(raw) < 100 or not raw.startswith(b"SQLite format 3\x00"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid SQLite 3 database backup")

    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".db", prefix="tiny_rms_restore_")
    os.close(tmp_fd)
    try:
        Path(tmp_name).write_bytes(raw)
        # Verify integrity of uploaded SQLite DB before overwriting
        chk_conn = sqlite3.connect(tmp_name)
        tables = [r[0] for r in chk_conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
        if "items" not in tables or "users" not in tables:
            chk_conn.close()
            raise HTTPException(status_code=400, detail="Uploaded SQLite database is missing required tiny_RMS tables")

        engine.dispose()
        dst_conn = sqlite3.connect(str(DB_PATH))
        with dst_conn:
            chk_conn.backup(dst_conn)
        dst_conn.close()
        chk_conn.close()
    finally:
        Path(tmp_name).unlink(missing_ok=True)

    init_db_and_defaults()
    return {"ok": True, "message": "Database restored and migrated"}


@app.get("/api/export/items.csv")
def export_items_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, _, _, get_full_path, _ = build_location_maps(db)
    items = db.query(Item).order_by(Item.id).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "name",
            "sku_mpn",
            "category_name",
            "location_path",
            "bin_detail",
            "track_stock",
            "quantity_total",
            "quantity_reserved",
            "quantity_available",
            "min_stock",
            "unit",
            "unit_price",
            "total_value",
            "checked_out_by",
            "checked_out_note",
            "supplier_name",
            "supplier_url",
            "datasheet_url",
            "tags",
            "description",
        ]
    )
    for it in items:
        tracked = bool(it.track_stock)
        qty = it.quantity_total if tracked else 0
        up = round(float(it.unit_price or 0.0), 4)
        writer.writerow(
            [
                it.id,
                it.name,
                it.sku_mpn,
                it.category.name if it.category else "",
                get_full_path(it.location_id),
                it.bin_detail,
                "1" if tracked else "0",
                qty,
                it.quantity_reserved if tracked else 0,
                it.quantity_available if tracked else 0,
                it.min_stock if tracked else 0,
                it.unit,
                up,
                round(up * (qty if tracked else 1), 2),
                it.checked_out_by or "",
                it.checked_out_note or "",
                it.supplier_name,
                it.supplier_url,
                it.datasheet_url,
                it.tags,
                it.description,
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tiny_rms_articles.csv"'},
    )


@app.get("/api/export/restock.csv")
def export_restock_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = get_restock_list(current_user=current_user, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "item_id",
            "sku_mpn",
            "name",
            "recommended_order",
            "unit",
            "quantity_total",
            "quantity_reserved",
            "draft_demand",
            "min_stock",
            "supplier_name",
            "supplier_url",
            "projects",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["item_id"],
                r["sku_mpn"],
                r["name"],
                r["recommended_order"],
                r["unit"],
                r["quantity_total"],
                r["quantity_reserved"],
                r["draft_demand"],
                r["min_stock"],
                r["supplier_name"],
                r["supplier_url"],
                "; ".join(r.get("projects") or []),
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tiny_rms_restock_list.csv"'},
    )


@app.get("/api/export/projects/{project_id}/bom.csv")
def export_project_bom_csv(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    _, _, _, get_full_path, _ = build_location_maps(db)
    ser = serialize_project(project, get_full_path)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "pos",
            "item_id",
            "sku_mpn",
            "item_name",
            "quantity_required",
            "quantity_consumed",
            "unit",
            "unit_price",
            "line_cost",
            "location_path",
            "bin_detail",
            "supplier_name",
            "notes",
        ]
    )
    for idx, pi in enumerate(ser["items"], start=1):
        writer.writerow(
            [
                idx * 10,
                pi["item_id"],
                pi["sku_mpn"],
                pi["item_name"],
                pi["quantity_required"],
                pi["quantity_consumed"],
                pi["unit"],
                pi["unit_price"],
                pi["line_cost"],
                pi["location_path"],
                pi["bin_detail"],
                pi["supplier_name"],
                pi["notes"],
            ]
        )
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", project.name).strip("_") or f"project_{project.id}"
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_bom.csv"'},
    )


@app.post("/api/import/items.csv", status_code=201)
async def import_items_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Bulk-imports items from a CSV file (matching/auto-creating Categories and Storage Locations/Bins)."""
    raw_bytes = await file.read()
    try:
        text_content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text_content = raw_bytes.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text_content))
    imported_count = 0
    created_items: List[Item] = []

    for row in reader:
        if not row:
            continue
        norm = {str(k).strip().lower(): (str(v).strip() if v is not None else "") for k, v in row.items() if k}
        name = norm.get("name") or norm.get("designation") or norm.get("article_name") or ""
        if not name:
            continue
        sku = norm.get("sku_mpn") or norm.get("mpn") or norm.get("sku") or norm.get("article_no") or ""
        cat_name = norm.get("category_name") or norm.get("category") or ""
        loc_name = norm.get("location_path") or norm.get("location_name") or norm.get("location") or ""
        bin_det = norm.get("bin_detail") or norm.get("bin") or ""
        try:
            qty = max(0, int(float(norm.get("quantity_total") or norm.get("quantity") or norm.get("qty") or "0")))
        except ValueError:
            qty = 0
        try:
            min_s = max(0, int(float(norm.get("min_stock") or "0")))
        except ValueError:
            min_s = 0
        try:
            u_price = max(0.0, float(norm.get("unit_price") or norm.get("price") or "0"))
        except ValueError:
            u_price = 0.0
        ts_raw = norm.get("track_stock", "1").lower()
        track_stock = ts_raw not in ("0", "false", "no")

        spec = AIIngestItemInput(
            name=name[:200],
            sku_mpn=sku[:120],
            description=norm.get("description") or "",
            category_name=cat_name,
            location_name=loc_name,
            bin_detail=bin_det,
            track_stock=track_stock,
            quantity_total=qty,
            min_stock=min_s,
            unit=(norm.get("unit") or "pcs")[:32],
            unit_price=u_price,
            supplier_name=(norm.get("supplier_name") or norm.get("supplier") or "")[:120],
            supplier_url=(norm.get("supplier_url") or "")[:500],
            datasheet_url=(norm.get("datasheet_url") or "")[:500],
            tags=(norm.get("tags") or "")[:300],
            if_exists="create",
        )
        it, _ = _ingest_single_ai_item(spec, current_user, db)
        created_items.append(it)
        imported_count += 1

    db.commit()
    return {"ok": True, "imported_count": imported_count}


# ---------------------------------------------------------------------------
# Cloud AI Interface: API Keys, Warehouse Context, Vision Photo Ingestion & OpenAPI
# ---------------------------------------------------------------------------
def _resolve_or_create_category(
    db: Session,
    category_id: Optional[int],
    category_name: Optional[str],
) -> Optional[int]:
    if category_id:
        cat = db.query(Category).filter(Category.id == category_id).first()
        if cat:
            return cat.id
    cname = (category_name or "").strip()
    if not cname:
        return None
    existing = db.query(Category).filter(func.lower(Category.name) == cname.lower()).first()
    if existing:
        return existing.id
    new_cat = Category(name=cname[:100], color="#005a9e")
    db.add(new_cat)
    db.flush()
    return new_cat.id


def _resolve_or_create_location_and_bin(
    db: Session,
    location_id: Optional[int],
    location_name: Optional[str],
    bin_detail: Optional[str],
    exclude_item_id: Optional[int] = None,
) -> Tuple[Optional[int], str]:
    locations, by_id, _, get_full_path, _ = build_location_maps(db)
    target_loc_id: Optional[int] = None
    target_bin = (bin_detail or "").strip()

    if location_id and location_id in by_id:
        target_loc_id = location_id
    else:
        lname = (location_name or "").strip()
        if lname:
            # 1. Exact match on full_path or name
            for loc in locations:
                fp = get_full_path(loc.id)
                if fp.strip().lower() == lname.lower() or loc.name.strip().lower() == lname.lower():
                    target_loc_id = loc.id
                    break
            # 2. If not found and contains " / ", split parent / child bin
            if target_loc_id is None and "/" in lname:
                parts = [p.strip() for p in lname.split("/") if p.strip()]
                if len(parts) >= 2:
                    parent_name = parts[0]
                    parent_loc = next(
                        (l for l in locations if l.name.strip().lower() == parent_name.lower()),
                        None,
                    )
                    if not parent_loc:
                        parent_loc = Location(name=parent_name[:120], description="")
                        db.add(parent_loc)
                        db.flush()
                    target_loc_id = parent_loc.id
                    if not target_bin:
                        target_bin = parts[-1]
            # 3. Auto-create root location if still not found
            if target_loc_id is None:
                new_loc = Location(name=lname[:120], description="")
                db.add(new_loc)
                db.flush()
                target_loc_id = new_loc.id

    # If target_loc_id points to a leaf child bin and target_bin is empty, normalize to parent + bin_detail
    if target_loc_id:
        loc_obj = db.query(Location).filter(Location.id == target_loc_id).first()
        has_children = (
            db.query(Location).filter(Location.parent_id == target_loc_id).first() is not None
        )
        if loc_obj and loc_obj.parent_id and not has_children and not target_bin:
            target_bin = loc_obj.name
            target_loc_id = loc_obj.parent_id

    if not target_loc_id:
        return None, ""

    synced_bin = validate_and_sync_bin_child(
        db, target_loc_id, target_bin, exclude_item_id=exclude_item_id
    )
    return target_loc_id, synced_bin


def _decode_and_attach_base64_image(item: Item, b64_str: Optional[str]) -> None:
    if not b64_str or not b64_str.strip():
        return
    clean = b64_str.strip()
    if "," in clean and clean.lower().startswith("data:"):
        clean = clean.split(",", 1)[1].strip()
    try:
        raw_bytes = base64.b64decode(clean)
        resized_bytes, mime = resize_image_to_max_1mb(raw_bytes)
        item.image_blob = resized_bytes
        item.image_mime = mime
        item.image_size = len(resized_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image_base64 payload: {exc}")


@app.get("/api/ai/keys")
def list_api_keys(
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.user_id == current_user.id, ApiKey.is_active == True)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "created_at": k.created_at.isoformat(),
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        }
        for k in keys
    ]


@app.post("/api/ai/keys", status_code=201)
def create_api_key(
    req: ApiKeyCreate,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    raw_key, prefix, key_hash = generate_api_key()
    rec = ApiKey(
        name=req.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        user_id=current_user.id,
        is_active=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "name": rec.name,
        "api_key": raw_key,  # Shown once on creation
        "key_prefix": rec.key_prefix,
        "created_at": rec.created_at.isoformat(),
    }


@app.delete("/api/ai/keys/{key_id}")
def revoke_api_key(
    key_id: int,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="API key not found")
    db.delete(rec)
    db.commit()
    return {"ok": True}


@app.get("/api/ai/context")
def get_ai_warehouse_context(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns a compact snapshot of categories, storage locations/bins, and existing items for a Cloud AI."""
    locations, _, _, get_full_path, _ = build_location_maps(db)
    categories = db.query(Category).order_by(Category.name).all()
    items = db.query(Item).order_by(Item.name).all()

    bins_by_loc: Dict[int, Set[str]] = {}
    for loc in locations:
        if loc.parent_id:
            bins_by_loc.setdefault(loc.parent_id, set()).add(loc.name)
    for it in items:
        if it.location_id and it.bin_detail:
            bins_by_loc.setdefault(it.location_id, set()).add(it.bin_detail)

    return {
        "categories": [{"id": c.id, "name": c.name} for c in categories],
        "locations": [
            {
                "id": l.id,
                "name": l.name,
                "parent_id": l.parent_id,
                "full_path": get_full_path(l.id),
                "bins": sorted(bins_by_loc.get(l.id, set())),
            }
            for l in locations
        ],
        "items": [
            {
                "id": it.id,
                "name": it.name,
                "sku_mpn": it.sku_mpn,
                "category_name": it.category.name if it.category else None,
                "location_path": get_full_path(it.location_id),
                "bin_detail": it.bin_detail,
                "quantity_total": it.quantity_total if it.track_stock else 0,
                "unit": it.unit,
                "track_stock": bool(it.track_stock),
            }
            for it in items
        ],
    }


def _ingest_single_ai_item(
    spec: AIIngestItemInput,
    current_user: User,
    db: Session,
    fallback_image_b64: Optional[str] = None,
    fallback_location_id: Optional[int] = None,
    fallback_bin_detail: Optional[str] = None,
) -> Tuple[Item, str]:
    cat_id = _resolve_or_create_category(db, spec.category_id, spec.category_name)
    loc_id, synced_bin = _resolve_or_create_location_and_bin(
        db,
        spec.location_id or fallback_location_id,
        spec.location_name,
        spec.bin_detail or fallback_bin_detail,
    )

    mode = (spec.if_exists or "create").strip().lower()
    existing_item: Optional[Item] = None
    if mode in ("add_stock", "update"):
        if spec.sku_mpn and spec.sku_mpn.strip():
            existing_item = (
                db.query(Item)
                .filter(func.lower(Item.sku_mpn) == spec.sku_mpn.strip().lower())
                .first()
            )
        if not existing_item:
            existing_item = (
                db.query(Item)
                .filter(func.lower(Item.name) == spec.name.strip().lower())
                .first()
            )

    img_b64 = spec.image_base64 or fallback_image_b64

    if existing_item and mode == "add_stock":
        added_qty = max(0, int(spec.quantity_total or 0))
        if existing_item.track_stock and added_qty > 0:
            existing_item.quantity_total += added_qty
            db.add(
                StockLog(
                    item_id=existing_item.id,
                    user_id=current_user.id,
                    delta=added_qty,
                    movement_type="RECEIPT",
                    reason=f"AI Vision Count (+{added_qty})",
                )
            )
        if img_b64 and not existing_item.image_blob:
            _decode_and_attach_base64_image(existing_item, img_b64)
        db.flush()
        refresh_item_search_index(existing_item, db)
        return existing_item, "added_stock"

    if existing_item and mode == "update":
        if spec.description:
            existing_item.description = spec.description.strip()
        if cat_id is not None:
            existing_item.category_id = cat_id
        if loc_id is not None:
            existing_item.location_id = loc_id
            existing_item.bin_detail = synced_bin
        if spec.attributes:
            merged = dict(existing_item.attributes or {})
            merged.update(spec.attributes)
            existing_item.attributes = merged
        if img_b64:
            _decode_and_attach_base64_image(existing_item, img_b64)
        db.flush()
        refresh_item_search_index(existing_item, db)
        return existing_item, "updated"

    qty = max(0, int(spec.quantity_total or 0)) if spec.track_stock else 0
    min_s = max(0, int(spec.min_stock or 0)) if spec.track_stock else 0
    raw_ai_sku = (spec.sku_mpn or "").strip()
    merged_attrs = dict(spec.attributes or {})
    if raw_ai_sku and not raw_ai_sku.isdigit():
        merged_attrs.setdefault("Model / MPN", raw_ai_sku)
        clean_numeric_sku = ""
    else:
        clean_numeric_sku = raw_ai_sku

    item = Item(
        name=spec.name.strip(),
        sku_mpn=clean_numeric_sku,
        description=(spec.description or "").strip(),
        category_id=cat_id,
        location_id=loc_id,
        bin_detail=synced_bin,
        track_stock=bool(spec.track_stock),
        quantity_total=qty,
        quantity_reserved=0,
        min_stock=min_s,
        unit=(spec.unit or "pcs").strip() or "pcs",
        unit_price=round(float(spec.unit_price or 0.0), 4),
        supplier_name=(spec.supplier_name or "").strip(),
        supplier_url=(spec.supplier_url or "").strip(),
        datasheet_url=(spec.datasheet_url or "").strip(),
        tags=(spec.tags or "").strip(),
        attributes=merged_attrs,
    )
    if img_b64:
        _decode_and_attach_base64_image(item, img_b64)
    db.add(item)
    db.flush()
    if not item.sku_mpn:
        item.sku_mpn = f"{item.id:04d}"

    if spec.track_stock and qty > 0:
        db.add(
            StockLog(
                item_id=item.id,
                user_id=current_user.id,
                delta=qty,
                movement_type="RECEIPT",
                reason="Created via AI Vision Ingestion",
            )
        )
    refresh_item_search_index(item, db)
    return item, "created"


@app.post("/api/ai/ingest", status_code=201)
def ai_ingest_items(
    payload: Any = Body(...),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """
    Universal Cloud AI Ingestion endpoint.
    Accepts:
      - A single item JSON object: {"name": "NE555 Timer IC", "quantity_total": 12, ...}
      - A JSON list of items: [{"name": "...", "quantity_total": 5}, ...]
      - A batch wrapper: {"items": [...], "image_base64": "...", "default_location_id": 1, "default_bin_detail": "C01"}
    """
    raw_items: List[dict] = []
    shared_img: Optional[str] = None
    default_loc_id: Optional[int] = None
    default_bin: Optional[str] = None

    if isinstance(payload, list):
        raw_items = payload
    elif isinstance(payload, dict):
        shared_img = payload.get("image_base64")
        default_loc_id = payload.get("default_location_id")
        default_bin = payload.get("default_bin_detail")
        if "items" in payload and isinstance(payload["items"], list):
            raw_items = payload["items"]
        else:
            raw_items = [payload]
    else:
        raise HTTPException(status_code=400, detail="Payload must be a JSON object or array of item objects")

    if not raw_items:
        raise HTTPException(status_code=400, detail="No items provided in payload")

    created_records: List[Tuple[Item, str]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        # Tolerate common AI field aliases ("quantity" / "count" -> "quantity_total", "mpn" / "sku" -> "sku_mpn", "category" -> "category_name", "location" -> "location_name", "bin" -> "bin_detail")
        normalized = dict(entry)
        if "quantity_total" not in normalized:
            for alias in ("quantity", "count", "qty"):
                if alias in normalized and normalized[alias] is not None:
                    normalized["quantity_total"] = normalized[alias]
                    break
        if "sku_mpn" not in normalized:
            for alias in ("mpn", "sku", "part_number", "article_number"):
                if alias in normalized and normalized[alias]:
                    normalized["sku_mpn"] = str(normalized[alias])
                    break
        if "category_name" not in normalized and isinstance(normalized.get("category"), str):
            normalized["category_name"] = normalized["category"]
        if "location_name" not in normalized and isinstance(normalized.get("location"), str):
            normalized["location_name"] = normalized["location"]
        if "bin_detail" not in normalized and isinstance(normalized.get("bin"), str):
            normalized["bin_detail"] = normalized["bin"]

        spec = AIIngestItemInput(**normalized)
        item_obj, action = _ingest_single_ai_item(
            spec,
            current_user,
            db,
            fallback_image_b64=shared_img,
            fallback_location_id=int(default_loc_id) if default_loc_id else None,
            fallback_bin_detail=default_bin,
        )
        created_records.append((item_obj, action))

    db.commit()
    _, _, _, get_full_path, _ = build_location_maps(db)
    results = []
    for it, act in created_records:
        db.refresh(it)
        ser = serialize_item(it, get_full_path)
        ser["ai_action"] = act
        results.append(ser)

    return {
        "ok": True,
        "processed_count": len(results),
        "items": results,
        "item": results[0] if len(results) == 1 else None,
    }


@app.post("/api/ai/ingest-multipart", status_code=201)
async def ai_ingest_multipart(
    name: str = Form(...),
    quantity_total: int = Form(1),
    sku_mpn: str = Form(""),
    description: str = Form(""),
    category_name: str = Form(""),
    location_name: str = Form(""),
    bin_detail: str = Form(""),
    unit: str = Form("pcs"),
    tags: str = Form(""),
    attributes_json: str = Form("{}"),
    if_exists: str = Form("create"),
    file: Optional[UploadFile] = File(None),
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Single-request multipart upload for Cloud AI agents / scripts sending a photo file + detected item fields."""
    attrs: Dict[str, Any] = {}
    if attributes_json and attributes_json.strip():
        try:
            parsed_attrs = json.loads(attributes_json)
            if isinstance(parsed_attrs, dict):
                attrs = parsed_attrs
        except Exception:
            pass

    b64_img: Optional[str] = None
    if file is not None:
        raw_bytes = await file.read()
        if raw_bytes:
            b64_img = base64.b64encode(raw_bytes).decode("ascii")

    spec = AIIngestItemInput(
        name=name,
        quantity_total=quantity_total,
        sku_mpn=sku_mpn,
        description=description,
        category_name=category_name,
        location_name=location_name,
        bin_detail=bin_detail,
        unit=unit,
        tags=tags,
        attributes=attrs,
        image_base64=b64_img,
        if_exists=if_exists,
    )
    item_obj, action = _ingest_single_ai_item(spec, current_user, db)
    db.commit()
    db.refresh(item_obj)
    _, _, _, get_full_path, _ = build_location_maps(db)
    ser = serialize_item(item_obj, get_full_path)
    ser["ai_action"] = action
    return {"ok": True, "action": action, "item": ser}


@app.api_route("/api/ai/items/{item_id}", methods=["PATCH", "PUT"])
def ai_manage_existing_item(
    item_id: int,
    req: AIItemManageRequest,
    current_user: User = Depends(require_write_user),
    db: Session = Depends(get_db),
):
    """Allows a Cloud AI to update metadata, replace photo, or adjust/move stock of an existing item in one call."""
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    if req.name is not None:
        item.name = req.name.strip()
    if req.sku_mpn is not None:
        item.sku_mpn = req.sku_mpn.strip()
    if req.description is not None:
        item.description = req.description.strip()
    if req.unit is not None:
        item.unit = req.unit.strip() or "pcs"
    if req.unit_price is not None:
        item.unit_price = round(float(req.unit_price), 4)
    if req.min_stock is not None:
        item.min_stock = req.min_stock
    if req.track_stock is not None:
        item.track_stock = req.track_stock
    if req.tags is not None:
        item.tags = req.tags.strip()
    if req.attributes is not None:
        merged = dict(item.attributes or {})
        merged.update(req.attributes)
        item.attributes = merged

    if req.category_id is not None or req.category_name is not None:
        item.category_id = _resolve_or_create_category(db, req.category_id, req.category_name)

    if req.location_id is not None or req.location_name is not None or req.bin_detail is not None:
        loc_id, synced_bin = _resolve_or_create_location_and_bin(
            db,
            req.location_id if req.location_id is not None else item.location_id,
            req.location_name,
            req.bin_detail if req.bin_detail is not None else item.bin_detail,
            exclude_item_id=item.id,
        )
        item.location_id = loc_id
        item.bin_detail = synced_bin

    if req.image_base64:
        _decode_and_attach_base64_image(item, req.image_base64)

    # Stock adjustment or movement
    if item.track_stock:
        delta = 0
        mtype = (req.movement_type or "ADJUST").strip().upper()
        if req.quantity_total is not None:
            delta = req.quantity_total - item.quantity_total
            item.quantity_total = req.quantity_total
            if mtype == "ADJUST":
                mtype = "CORRECTION"
        elif req.quantity_delta is not None:
            delta = req.quantity_delta
            if item.quantity_total + delta < 0:
                raise HTTPException(status_code=400, detail="Resulting stock cannot be negative")
            item.quantity_total += delta
        if delta != 0:
            db.add(
                StockLog(
                    item_id=item.id,
                    user_id=current_user.id,
                    delta=delta,
                    movement_type=mtype,
                    reason=(req.reason or "AI stock update").strip()[:300],
                )
            )

    db.flush()
    get_full_path = refresh_item_search_index(item, db)
    db.commit()
    db.refresh(item)
    return serialize_item(item, get_full_path, include_traceability=True)


@app.get("/api/ai/prompt")
def get_ai_vision_system_prompt(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates a ready-to-copy System Prompt for ChatGPT, Claude, or Gemini Vision with live locations & categories."""
    base_url = str(request.base_url).rstrip("/")
    locations, _, _, get_full_path, _ = build_location_maps(db)
    categories = db.query(Category).order_by(Category.name).all()

    cat_names = [c.name for c in categories] or ["Electronics", "Mechanical", "Tools", "Connectors"]
    loc_paths = [get_full_path(l.id) for l in locations] or ["Shelf 1", "Shelf 1 / C01"]

    prompt_text = f"""You are an AI Inventory Vision Assistant connected to my self-hosted tiny_RMS system ({base_url}).

When I show you one or more pictures of electronic components, hardware, tools, or items laying around:
1. IDENTIFY each distinct item in the image (Designation/Name, visible Part Number/MPN/Marking, package type, and key technical specifications).
2. COUNT how many pieces of each item are visible in the image (`quantity_total`).
3. CATEGORIZE & ASSIGN LOCATION using my existing categories and storage locations when appropriate:
   - Existing Categories: {", ".join(cat_names)}
   - Existing Storage Locations / Crates: {", ".join(loc_paths)}

If you have direct API / Action access to `{base_url}`, call `POST {base_url}/api/ai/ingest` with the `X-API-Key` header.
Otherwise, output a single clean JSON block in this exact format so I can import it into tiny_RMS in one click:

```json
{{
  "items": [
    {{
      "name": "Clear Item Name (e.g. NE555P Timer IC)",
      "sku_mpn": "NE555P",
      "quantity_total": 4,
      "unit": "pcs",
      "category_name": "{cat_names[0]}",
      "location_name": "{loc_paths[0].split(' / ')[0]}",
      "bin_detail": "{loc_paths[0].split(' / ')[1] if ' / ' in loc_paths[0] else ''}",
      "description": "Counted from photo. Precision timer IC.",
      "tags": "timer,ic,dip8",
      "attributes": {{
        "Package": "DIP-8",
        "Supply Voltage": "4.5V - 16V"
      }},
      "if_exists": "create"
    }}
  ]
}}
```"""
    return {
        "base_url": base_url,
        "openapi_url": f"{base_url}/api/ai/openapi.json",
        "ingest_url": f"{base_url}/api/ai/ingest",
        "context_url": f"{base_url}/api/ai/context",
        "system_prompt": prompt_text,
    }


@app.get("/api/ai/openapi.json")
def get_ai_openapi_spec(request: Request):
    """Self-contained OpenAPI 3.1.0 schema for ChatGPT Custom GPT Actions, Claude, OpenWebUI, and n8n AI Agents."""
    base_url = str(request.base_url).rstrip("/")
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "tiny_RMS Cloud AI Vision & Inventory Interface",
            "version": "1.0.0",
            "description": "Interface for Cloud AI agents to inspect warehouse context, digest photos of items, count quantities, create items with pictures, and manage stock on the tiny_RMS homeserver.",
        },
        "servers": [{"url": base_url}],
        "components": {
            "securitySchemes": {
                "ApiKeyAuth": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-API-Key",
                    "description": "API Key generated in tiny_RMS (starts with rms_...)",
                }
            },
            "schemas": {
                "AIIngestItem": {
                    "type": "object",
                    "required": ["name", "quantity_total"],
                    "properties": {
                        "name": {"type": "string", "description": "Identified item name / designation"},
                        "quantity_total": {"type": "integer", "description": "Counted number of items visible in the photo"},
                        "sku_mpn": {"type": "string", "description": "Manufacturer Part Number or marking read from the component"},
                        "description": {"type": "string", "description": "Short description and visual notes"},
                        "category_name": {"type": "string", "description": "Category name (matched or auto-created)"},
                        "location_name": {"type": "string", "description": "Parent storage shelf/location name (e.g. Shelf1)"},
                        "bin_detail": {"type": "string", "description": "Child crate/bin name inside location (e.g. C01)"},
                        "unit": {"type": "string", "default": "pcs"},
                        "tags": {"type": "string", "description": "Comma-separated search tags"},
                        "attributes": {"type": "object", "description": "Key-value technical specs (e.g. Package, Voltage, Value)"},
                        "image_base64": {"type": "string", "description": "Optional base64-encoded JPEG/PNG photo of the item (auto-resized <= 1MB)"},
                        "if_exists": {
                            "type": "string",
                            "enum": ["create", "add_stock", "update"],
                            "default": "create",
                            "description": "How to handle if an item with the same MPN or name already exists",
                        },
                    },
                }
            },
        },
        "security": [{"ApiKeyAuth": []}],
        "paths": {
            "/api/ai/context": {
                "get": {
                    "operationId": "getWarehouseContext",
                    "summary": "List existing categories, storage locations/bins, and items",
                    "responses": {"200": {"description": "Current warehouse snapshot"}},
                }
            },
            "/api/ai/ingest": {
                "post": {
                    "operationId": "ingestItemsFromPhotoAnalysis",
                    "summary": "Create or update one or more items identified and counted from a photo",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "items": {
                                            "type": "array",
                                            "items": {"$ref": "#/components/schemas/AIIngestItem"},
                                        },
                                        "image_base64": {
                                            "type": "string",
                                            "description": "Optional shared base64 image attached to created item(s)",
                                        },
                                    },
                                }
                            }
                        },
                    },
                    "responses": {"201": {"description": "Created or updated item records"}},
                }
            },
            "/api/ai/items/{item_id}": {
                "patch": {
                    "operationId": "manageExistingItem",
                    "summary": "Update item metadata, location, technical attributes, or stock count/movement",
                    "parameters": [
                        {"name": "item_id", "in": "path", "required": True, "schema": {"type": "integer"}}
                    ],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"type": "object"}}},
                    },
                    "responses": {"200": {"description": "Updated item"}},
                }
            },
        },
    }


if __name__ == "__main__":
    import asyncio
    import uvicorn

    cert_file, key_file = ensure_tls_certificate()

    async def _serve_http_and_https():
        cfg_http = uvicorn.Config("app.main:app", host="0.0.0.0", port=8000, log_level="info")
        cfg_https = uvicorn.Config(
            "app.main:app",
            host="0.0.0.0",
            port=8443,
            ssl_certfile=str(cert_file),
            ssl_keyfile=str(key_file),
            log_level="info",
        )
        srv_http = uvicorn.Server(cfg_http)
        srv_https = uvicorn.Server(cfg_https)
        await asyncio.gather(srv_http.serve(), srv_https.serve())

    asyncio.run(_serve_http_and_https())
