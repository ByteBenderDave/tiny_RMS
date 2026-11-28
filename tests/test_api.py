import io
import os
import tempfile
import pytest

# Use an isolated temporary data directory for the test suite
TEST_DATA_DIR = tempfile.mkdtemp(prefix="tiny_rms_test_")
os.environ["TINY_RMS_DATA_DIR"] = TEST_DATA_DIR
os.environ["TINY_RMS_ADMIN_USER"] = "admin"
os.environ["TINY_RMS_ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def get_auth_headers(username="admin", password="admin123"):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_and_multi_user():
    # Unauthenticated request must fail
    unauth = client.get("/api/dashboard")
    assert unauth.status_code == 401

    headers = get_auth_headers()
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "admin"
    assert me.json()["role"] == "ADMIN"

    # Create a standard user account
    new_user = client.post(
        "/api/users",
        headers=headers,
        json={"username": "maker_dave", "password": "secret456", "role": "USER"},
    )
    assert new_user.status_code == 201
    assert new_user.json()["username"] == "maker_dave"

    # Log in as the new user
    user_headers = get_auth_headers("maker_dave", "secret456")
    # Standard user cannot list all users
    forbidden = client.get("/api/users", headers=user_headers)
    assert forbidden.status_code == 403


def test_hierarchical_locations_and_items_and_qr():
    headers = get_auth_headers()

    # Create hierarchy: Workshop -> Shelf A -> Box 3
    r1 = client.post("/api/locations", headers=headers, json={"name": "Workshop", "description": "Main room"})
    assert r1.status_code == 201
    workshop_id = r1.json()["id"]

    r2 = client.post(
        "/api/locations",
        headers=headers,
        json={"name": "Shelf A", "parent_id": workshop_id},
    )
    assert r2.status_code == 201
    shelf_id = r2.json()["id"]

    r3 = client.post(
        "/api/locations",
        headers=headers,
        json={"name": "Box 3", "parent_id": shelf_id},
    )
    assert r3.status_code == 201
    box_id = r3.json()["id"]
    assert r3.json()["full_path"] == "Workshop / Shelf A / Box 3"

    # Create an inventory item in Box 3 with custom specs
    item_resp = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "ESP32-S3-WROOM-1",
            "sku_mpn": "ESP32-S3-N16R8",
            "location_id": box_id,
            "bin_detail": "Drawer 2",
            "quantity_total": 10,
            "min_stock": 5,
            "unit": "pcs",
            "supplier_name": "Mouser",
            "supplier_url": "https://mouser.com/esp32",
            "attributes": {"Voltage": "3.3V", "Flash": "16MB"},
        },
    )
    assert item_resp.status_code == 201
    item = item_resp.json()
    item_id = item["id"]
    assert item["location_path"] == "Workshop / Shelf A / Box 3"
    assert item["quantity_available"] == 10
    assert item["attributes"]["Flash"] == "16MB"

    # Filtering by top-level "Workshop" subtree must return the item in "Box 3"
    subtree_items = client.get(f"/api/items?location_id={workshop_id}", headers=headers)
    assert subtree_items.status_code == 200
    assert any(i["id"] == item_id for i in subtree_items.json())

    # Search by custom attribute ("16MB") must find the item
    search_items = client.get("/api/items?q=16MB", headers=headers)
    assert search_items.status_code == 200
    assert len(search_items.json()) == 1

    # Stock adjustment (+5) and audit log verification
    adj = client.post(
        f"/api/items/{item_id}/adjust",
        headers=headers,
        json={"mode": "delta", "amount": 5, "reason": "Restocked from LCSC"},
    )
    assert adj.status_code == 200
    assert adj.json()["quantity_total"] == 15

    logs = client.get(f"/api/items/{item_id}/logs", headers=headers)
    assert logs.status_code == 200
    assert len(logs.json()) >= 2
    assert logs.json()[0]["delta"] == 5

    # QR code generation for both item and location
    qr_item = client.get(f"/api/qr/item/{item_id}.svg", headers=headers)
    assert qr_item.status_code == 200
    assert "image/svg+xml" in qr_item.headers["content-type"]
    assert "<svg" in qr_item.text

    qr_loc = client.get(f"/api/qr/location/{box_id}.svg", headers=headers)
    assert qr_loc.status_code == 200
    assert "<svg" in qr_loc.text

    # Create an untracked article (storage location only, no stock tracking)
    tool_resp = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "Pinecil V2 Soldering Iron",
            "location_id": shelf_id,
            "bin_detail": "Tool Holder",
            "track_stock": False,
            "quantity_total": 99,  # should be ignored and stored as 0
            "min_stock": 5,        # should be ignored and stored as 0
        },
    )
    assert tool_resp.status_code == 201
    tool = tool_resp.json()
    assert tool["track_stock"] is False
    assert tool["quantity_total"] == 0
    assert tool["is_low_stock"] is False
    assert tool["location_path"] == "Workshop / Shelf A"

    # Verify existing bins are exposed in locations and dashboard for the Bin/Compartment dropdown
    locs_after = client.get("/api/locations", headers=headers).json()
    box3_entry = next(l for l in locs_after if l["id"] == box_id)
    assert "Drawer 2" in box3_entry["bins"]
    dash_after = client.get("/api/dashboard", headers=headers).json()
    assert "Drawer 2" in dash_after["all_bins"]
    assert "Tool Holder" in dash_after["all_bins"]
    bad_adj = client.post(
        f"/api/items/{tool['id']}/adjust",
        headers=headers,
        json={"mode": "delta", "amount": 1, "reason": "Should fail"},
    )
    assert bad_adj.status_code == 400


def test_datasheet_upload_and_inline_serving():
    headers = get_auth_headers()
    item = client.post(
        "/api/items",
        headers=headers,
        json={"name": "LM2596 Buck Converter", "quantity_total": 4},
    ).json()

    fake_pdf = b"%PDF-1.4\n% Fake Datasheet PDF content for testing\n%%EOF"
    files = {"file": ("LM2596_datasheet.pdf", io.BytesIO(fake_pdf), "application/pdf")}
    up = client.post(f"/api/items/{item['id']}/attachments", headers=headers, files=files)
    assert up.status_code == 201
    att_id = up.json()["id"]

    # Stream inline datasheet
    dl = client.get(f"/api/attachments/{att_id}/file", headers=headers)
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "application/pdf"
    assert "inline" in dl.headers["content-disposition"]
    assert dl.content == fake_pdf

    # Delete attachment
    rem = client.delete(f"/api/attachments/{att_id}", headers=headers)
    assert rem.status_code == 200


def test_project_reserve_consume_and_restock_workflow():
    headers = get_auth_headers()

    # Create a part with 10 total, min_stock = 4
    part = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "10k Resistor 0805",
            "sku_mpn": "RC0805FR-0710KL",
            "quantity_total": 10,
            "min_stock": 4,
            "unit": "pcs",
        },
    ).json()
    part_id = part["id"]

    # Create a project requiring 8 resistors (starts in DRAFT)
    proj = client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": "Sensor Node Batch #1",
            "description": "Build 2 sensor boards",
            "items": [{"item_id": part_id, "quantity_required": 8, "notes": "R1-R4"}],
        },
    ).json()
    proj_id = proj["id"]
    assert proj["status"] == "DRAFT"

    # While in DRAFT, physical reserved is still 0, but restock list sees projected available = 10 - 8 = 2 (< min_stock 4)
    restock = client.get("/api/restock", headers=headers).json()
    entry = next(r for r in restock if r["item_id"] == part_id)
    assert entry["recommended_order"] == 2  # needs 2 more to stay at min_stock 4 after draft

    # Transition DRAFT -> RESERVED
    res_proj = client.post(
        f"/api/projects/{proj_id}/status",
        headers=headers,
        json={"status": "RESERVED"},
    ).json()
    assert res_proj["status"] == "RESERVED"

    # Check item reservation: total = 10, reserved = 8, available = 2
    part_after_res = client.get(f"/api/items/{part_id}", headers=headers).json()
    assert part_after_res["quantity_total"] == 10
    assert part_after_res["quantity_reserved"] == 8
    assert part_after_res["quantity_available"] == 2
    assert part_after_res["is_low_stock"] is True

    # Transition RESERVED -> COMPLETED (Consumes stock)
    comp_proj = client.post(
        f"/api/projects/{proj_id}/status",
        headers=headers,
        json={"status": "COMPLETED"},
    ).json()
    assert comp_proj["status"] == "COMPLETED"

    # Check item after completion: total = 2, reserved = 0, available = 2
    part_after_comp = client.get(f"/api/items/{part_id}", headers=headers).json()
    assert part_after_comp["quantity_total"] == 2
    assert part_after_comp["quantity_reserved"] == 0
    assert part_after_comp["quantity_available"] == 2


def test_mobile_webapp_and_barcode_qr_scan_lookup():
    headers = get_auth_headers()

    # 1. Smartphone User-Agent auto-redirects / -> /mobile preserving deep-link query params
    iphone_ua = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148"}
    redir = client.get("/?item=1", headers=iphone_ua, follow_redirects=False)
    assert redir.status_code == 302
    assert redir.headers["location"] == "/mobile?item=1"

    # ?desktop=1 stays on desktop UI even with mobile UA
    desk_override = client.get("/?desktop=1", headers=iphone_ua, follow_redirects=False)
    assert desk_override.status_code == 200
    assert "tiny_RMS" in desk_override.text

    # /mobile and /manifest.json serve properly
    mob_page = client.get("/mobile")
    assert mob_page.status_code == 200
    assert "tinyRMSMobile" in mob_page.text

    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    assert manifest.json()["start_url"] == "/mobile"

    # 2. Create a location and an article with EAN-13 barcode & MPN
    loc = client.post("/api/locations", headers=headers, json={"name": "Mobile Rack"}).json()
    art = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "Flux Syringe 10ml",
            "sku_mpn": "4012345678901",
            "location_id": loc["id"],
            "bin_detail": "Tray A",
            "quantity_total": 3,
            "attributes": {"AltMPN": "SMD291"},
        },
    ).json()

    # Scan lookup: QR deep-link for item
    s_qr_item = client.get(
        f"/api/scan/lookup?code=http://truenas.local:8000/?item={art['id']}",
        headers=headers,
    ).json()
    assert s_qr_item["match_type"] == "item"
    assert s_qr_item["item"]["id"] == art["id"]

    # Scan lookup: QR deep-link for location
    s_qr_loc = client.get(
        f"/api/scan/lookup?code=http://truenas.local:8000/?location={loc['id']}",
        headers=headers,
    ).json()
    assert s_qr_loc["match_type"] == "location"
    assert s_qr_loc["id"] == loc["id"]
    assert s_qr_loc["item_count"] == 1

    # Scan lookup: Direct 1D EAN-13 barcode scan
    s_ean = client.get("/api/scan/lookup?code=4012345678901", headers=headers).json()
    assert s_ean["match_type"] == "item"
    assert s_ean["item"]["name"] == "Flux Syringe 10ml"

    # Scan lookup: Custom attribute match (AltMPN)
    s_attr = client.get("/api/scan/lookup?code=SMD291", headers=headers).json()
    assert s_attr["match_type"] == "item"
    assert s_attr["item"]["id"] == art["id"]

    # Scan lookup: Unknown barcode returns match_type == "none"
    s_none = client.get("/api/scan/lookup?code=9998887776665", headers=headers).json()
    assert s_none["match_type"] == "none"
    assert s_none["raw_code"] == "9998887776665"


def _make_pdf_bytes_with_text(text_line: str) -> bytes:
    """Create a minimal valid single-page PDF containing extractable ASCII text."""
    escaped = text_line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def test_intelligent_hybrid_search():
    headers = get_auth_headers()

    # Create Emergency Off Switch (no word 'button' anywhere in the record!)
    estop = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "Emergency Off Switch",
            "sku_mpn": "XW1E-BV402M-R",
            "description": "22mm red mushroom-head safety cutoff actuator NC contact",
            "quantity_total": 2,
        },
    ).json()

    # 1. Semantic Concept Connection: "emergency button" -> "Emergency Off Switch"
    sem_en = client.get("/api/items?q=emergency button", headers=headers).json()
    assert len(sem_en) >= 1
    assert sem_en[0]["id"] == estop["id"]
    assert sem_en[0]["search_meta"]["match_type"] == "semantic"

    # 2. Cross-Lingual Semantic Connection: "Not-Aus Schalter" -> "Emergency Off Switch"
    sem_de = client.get("/api/items?q=Not-Aus Schalter", headers=headers).json()
    assert any(i["id"] == estop["id"] for i in sem_de)

    # 3. Typo-Tolerant Fuzzy Match: "emergncy of swich" -> "Emergency Off Switch"
    fuzz_res = client.get("/api/items?q=emergncy of swich", headers=headers).json()
    assert any(i["id"] == estop["id"] for i in fuzz_res)

    # 4. Normalized Part-Number Match: "esp32s3n16r8" -> "ESP32-S3-N16R8"
    mpn_res = client.get("/api/items?q=esp32s3n16r8", headers=headers).json()
    assert any(i["sku_mpn"] == "ESP32-S3-N16R8" for i in mpn_res)
    assert mpn_res[0]["search_meta"]["match_type"] == "exact"

    # 5. PDF Datasheet Full-Text Extraction & Search
    pdf_bytes = _make_pdf_bytes_with_text("Galvanic isolation rating 5300 Vrms reinforced insulation")
    files = {"file": ("XW1E_specsheet.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    up = client.post(f"/api/items/{estop['id']}/attachments", headers=headers, files=files)
    assert up.status_code == 201

    ds_res = client.get("/api/items?q=5300 Vrms", headers=headers).json()
    matched = next((i for i in ds_res if i["id"] == estop["id"]), None)
    assert matched is not None
    assert matched["search_meta"]["match_type"] == "datasheet"
    assert "5300 Vrms" in matched["search_meta"]["snippet"]


def test_item_picture_resizing_1mb_and_sqlite_blob_storage():
    import numpy as np
    from PIL import Image
    from app.database import SessionLocal
    from app.models import Item, Attachment

    headers = get_auth_headers()

    item = client.post(
        "/api/items",
        headers=headers,
        json={"name": "Oscilloscope Probe 100MHz", "sku_mpn": "P6100", "quantity_total": 2},
    ).json()
    item_id = item["id"]
    assert item["has_image"] is False

    # Generate a > 3 MB high-entropy noisy image (2400x2400 RGB)
    rng = np.random.default_rng(42)
    noisy_pixels = rng.integers(0, 256, size=(2400, 2400, 3), dtype=np.uint8)
    big_img = Image.fromarray(noisy_pixels, mode="RGB")
    raw_buf = io.BytesIO()
    big_img.save(raw_buf, format="PNG")
    raw_bytes = raw_buf.getvalue()
    assert len(raw_bytes) > 2_500_000  # > 2.5 MB input

    # Upload item picture -> must be resized/compressed to <= 1 MB (1,048,576 bytes)
    img_up = client.post(
        f"/api/items/{item_id}/image",
        headers=headers,
        files={"file": ("camera_snap.png", io.BytesIO(raw_bytes), "image/png")},
    )
    assert img_up.status_code == 200
    updated_item = img_up.json()
    assert updated_item["has_image"] is True
    assert 0 < updated_item["image_size"] <= 1_048_576
    assert updated_item["image_url"].startswith(f"/api/items/{item_id}/image")

    # Fetch stored image from Master Data image endpoint
    img_get = client.get(f"/api/items/{item_id}/image", headers=headers)
    assert img_get.status_code == 200
    assert img_get.headers["content-type"] == "image/jpeg"
    assert len(img_get.content) <= 1_048_576

    # Upload a PDF datasheet separately and verify BOTH image and PDF live inside SQLite DB
    pdf_bytes = _make_pdf_bytes_with_text("Bandwidth DC to 100 MHz attenuation 1X 10X")
    pdf_up = client.post(
        f"/api/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("P6100_manual.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert pdf_up.status_code == 201
    att_id = pdf_up.json()["id"]

    db = SessionLocal()
    try:
        db_item = db.query(Item).filter(Item.id == item_id).first()
        db_att = db.query(Attachment).filter(Attachment.id == att_id).first()
        assert db_item.image_blob is not None and len(db_item.image_blob) <= 1_048_576
        assert db_att.file_blob == pdf_bytes
    finally:
        db.close()

    # Delete item picture while keeping the separately uploaded PDF intact
    del_img = client.delete(f"/api/items/{item_id}/image", headers=headers)
    assert del_img.status_code == 200
    assert del_img.json()["has_image"] is False
    assert len(del_img.json()["attachments"]) == 1


def test_bin_is_strict_child_of_storage_location():
    headers = get_auth_headers()

    shelf1 = client.post("/api/locations", headers=headers, json={"name": "Shelf1"}).json()
    shelf2 = client.post("/api/locations", headers=headers, json={"name": "Shelf2"}).json()

    # 1. Setting a Bin/Compartment without a parent Storage Location must fail
    no_parent = client.post(
        "/api/items",
        headers=headers,
        json={"name": "Floating Part", "location_id": None, "bin_detail": "C01"},
    )
    assert no_parent.status_code == 400

    # 2. Creating an article in Shelf1 with crate C01 auto-creates child location 'Shelf1 / C01'
    art1 = client.post(
        "/api/items",
        headers=headers,
        json={"name": "M4 Hex Nut", "location_id": shelf1["id"], "bin_detail": "C01", "quantity_total": 50},
    )
    assert art1.status_code == 201

    all_locs = client.get("/api/locations", headers=headers).json()
    s1_loc = next(l for l in all_locs if l["id"] == shelf1["id"])
    s2_loc = next(l for l in all_locs if l["id"] == shelf2["id"])
    c01_loc = next((l for l in all_locs if l["name"] == "C01"), None)

    assert c01_loc is not None
    assert c01_loc["parent_id"] == shelf1["id"]
    assert c01_loc["full_path"] == "Shelf1 / C01"
    assert c01_loc["total_item_count"] == 1
    assert "C01" in s1_loc["bins"]
    assert "C01" not in s2_loc["bins"]

    # Filtering items by child location C01 returns the article stored in Shelf1 [C01]
    c01_items = client.get(f"/api/items?location_id={c01_loc['id']}", headers=headers).json()
    assert len(c01_items) == 1
    assert c01_items[0]["name"] == "M4 Hex Nut"

    # 3. Creating a child bin C01 under a DIFFERENT parent (Shelf2 / C01) is allowed and scoped independently
    s2_c01 = client.post(
        "/api/locations",
        headers=headers,
        json={"name": "C01", "parent_id": shelf2["id"]},
    )
    assert s2_c01.status_code == 201
    assert s2_c01.json()["full_path"] == "Shelf2 / C01"

    # 4. Creating a duplicate child location named C01 under the SAME parent (Shelf1) must be rejected (400)
    dup_child = client.post(
        "/api/locations",
        headers=headers,
        json={"name": "C01", "parent_id": shelf1["id"]},
    )
    assert dup_child.status_code == 400


def test_qr_scan_shelf_and_crate_opens_location_and_contained_items():
    headers = get_auth_headers()

    shelf = client.post("/api/locations", headers=headers, json={"name": "Rack-A"}).json()
    item_c10 = client.post(
        "/api/items",
        headers=headers,
        json={"name": "10k Resistor Pack", "location_id": shelf["id"], "bin_detail": "Crate-10", "quantity_total": 100},
    ).json()
    item_c20 = client.post(
        "/api/items",
        headers=headers,
        json={"name": "100nF Ceramic Cap", "location_id": shelf["id"], "bin_detail": "Crate-20", "quantity_total": 200},
    ).json()

    all_locs = client.get("/api/locations", headers=headers).json()
    crate10 = next(l for l in all_locs if l["name"] == "Crate-10")
    crate20 = next(l for l in all_locs if l["name"] == "Crate-20")

    # 1. Smartphone native camera scanning shelf/crate QR redirects /?location=ID -> /mobile?location=ID
    iphone_ua = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148"}
    loc_redir = client.get(f"/?location={crate10['id']}", headers=iphone_ua, follow_redirects=False)
    assert loc_redir.status_code == 302
    assert loc_redir.headers["location"] == f"/mobile?location={crate10['id']}"

    # 2. Scanning parent shelf QR returns the shelf and ALL items across its crates
    scan_shelf = client.get(
        f"/api/scan/lookup?code=http://truenas.local:8000/?location={shelf['id']}",
        headers=headers,
    ).json()
    assert scan_shelf["match_type"] == "location"
    assert scan_shelf["id"] == shelf["id"]
    assert scan_shelf["item_count"] == 2
    shelf_items = client.get(f"/api/items?location_id={shelf['id']}", headers=headers).json()
    assert {i["id"] for i in shelf_items} == {item_c10["id"], item_c20["id"]}

    # 3. Scanning individual crate QR returns ONLY that crate and its contained items
    scan_crate = client.get(
        f"/api/scan/lookup?code=http://truenas.local:8000/?location={crate10['id']}",
        headers=headers,
    ).json()
    assert scan_crate["match_type"] == "location"
    assert scan_crate["id"] == crate10["id"]
    assert scan_crate["full_path"] == "Rack-A / Crate-10"
    assert scan_crate["item_count"] == 1
    assert scan_crate["items"][0]["id"] == item_c10["id"]

    crate_items = client.get(f"/api/items?location_id={crate10['id']}", headers=headers).json()
    assert [i["id"] for i in crate_items] == [item_c10["id"]]

    # 4. Scanning a plain-text crate QR label ("Crate-20") also resolves directly to that crate
    scan_plain = client.get("/api/scan/lookup?code=Crate-20", headers=headers).json()
    assert scan_plain["match_type"] == "location"
    assert scan_plain["id"] == crate20["id"]
    assert [i["id"] for i in scan_plain["items"]] == [item_c20["id"]]


def test_project_immediate_deduction_finished_item_and_bidirectional_bom_traceability():
    headers = get_auth_headers()

    # Create two components: Emergency Switch (qty 3) and Servo Motor (qty 5)
    eswitch = client.post(
        "/api/items",
        headers=headers,
        json={"name": "Emergency Switch", "sku_mpn": "ESW-01", "quantity_total": 3, "unit": "pcs"},
    ).json()
    servo = client.post(
        "/api/items",
        headers=headers,
        json={"name": "Servo Motor 20kg", "sku_mpn": "SRV-20", "quantity_total": 5, "unit": "pcs"},
    ).json()

    # 1. Create Project "My Robot" with immediate stock deduction enabled + initial Emergency Switch
    proj = client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": "My Robot",
            "description": "6-wheel rover build",
            "deduct_stock": True,
            "items": [{"item_id": eswitch["id"], "quantity_required": 1, "notes": "Main E-Stop"}],
        },
    ).json()
    assert proj["deduct_stock"] is True
    assert proj["items"][0]["quantity_consumed"] == 1

    # Emergency Switch stock was immediately deducted (3 -> 2)
    esw_after_create = client.get(f"/api/items/{eswitch['id']}", headers=headers).json()
    assert esw_after_create["quantity_total"] == 2

    # Adding 2x Servo Motor to this auto-deduct project also deducts immediately (5 -> 3)
    proj_updated = client.post(
        f"/api/projects/{proj['id']}/items",
        headers=headers,
        json={"item_id": servo["id"], "quantity_required": 2, "notes": "Steering"},
    ).json()
    servo_line = next(x for x in proj_updated["items"] if x["item_id"] == servo["id"])
    assert servo_line["quantity_consumed"] == 2
    assert client.get(f"/api/items/{servo['id']}", headers=headers).json()["quantity_total"] == 3

    # 2. Finish Project "My Robot" and create the finished item itself (with 0 stock = currently not in stock!)
    completed = client.post(
        f"/api/projects/{proj['id']}/status",
        headers=headers,
        json={
            "status": "COMPLETED",
            "deduct_stock": True,  # Must NOT double-deduct already consumed items!
            "create_finished_item": True,
            "finished_item": {
                "name": "My Robot",
                "sku_mpn": "ASM-ROBOT-1",
                "track_stock": True,
                "quantity_total": 0,  # Deployed / currently not in stock
                "unit": "pcs",
            },
        },
    ).json()
    assert completed["status"] == "COMPLETED"
    assert completed["produced_item"] is not None
    robot_id = completed["produced_item"]["id"]
    assert completed["produced_item"]["in_stock"] is False
    assert "Not in Stock" in completed["produced_item"]["stock_status_label"]

    # Verify zero double-deduction on completion (Emergency Switch remains 2, Servo remains 3)
    esw_detail = client.get(f"/api/items/{eswitch['id']}", headers=headers).json()
    assert esw_detail["quantity_total"] == 2
    assert client.get(f"/api/items/{servo['id']}", headers=headers).json()["quantity_total"] == 3

    # 3. Open Emergency Switch -> see that 1 pcs recently went into "My Robot" which is currently NOT in stock!
    assert len(esw_detail["used_in"]) == 1
    usage = esw_detail["used_in"][0]
    assert usage["project_id"] == proj["id"]
    assert usage["project_name"] == "My Robot"
    assert usage["quantity_consumed"] == 1
    assert usage["produced_item"]["id"] == robot_id
    assert usage["produced_item"]["name"] == "My Robot"
    assert usage["produced_item"]["in_stock"] is False
    assert "Not in Stock" in usage["produced_item"]["stock_status_label"]

    # 4. Open "My Robot" item -> see every material that went into building it!
    robot_detail = client.get(f"/api/items/{robot_id}", headers=headers).json()
    assert len(robot_detail["built_from"]) == 1
    bom_materials = robot_detail["built_from"][0]["materials"]
    assert {m["item_name"]: m["quantity_required"] for m in bom_materials} == {
        "Emergency Switch": 1,
        "Servo Motor 20kg": 2,
    }


def test_stock_movements_scrap_correction_and_transfer():
    headers = get_auth_headers()

    bench = client.post("/api/locations", headers=headers, json={"name": "Electronics Bench"}).json()
    storage = client.post("/api/locations", headers=headers, json={"name": "Main Storage"}).json()

    mosfet = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "IRFZ44N N-Channel MOSFET",
            "sku_mpn": "IRFZ44N",
            "location_id": bench["id"],
            "bin_detail": "Tray-M1",
            "quantity_total": 5,
            "unit": "pcs",
        },
    ).json()

    # 1. Scrap 1 damaged component during testing (5 -> 4)
    scrapped = client.post(
        f"/api/items/{mosfet['id']}/movements",
        headers=headers,
        json={
            "movement_type": "SCRAP",
            "quantity": 1,
            "reason": "Damaged during testing",
        },
    )
    assert scrapped.status_code == 200
    scrapped_data = scrapped.json()
    assert scrapped_data["quantity_total"] == 4
    assert scrapped_data["scrapped_total"] == 1

    # Attempt to scrap more than available in stock -> 400
    over_scrap = client.post(
        f"/api/items/{mosfet['id']}/movements",
        headers=headers,
        json={"movement_type": "SCRAP", "quantity": 10, "reason": "Too many"},
    )
    assert over_scrap.status_code == 400

    # 2. Goods Receipt (+3 -> 7)
    rec = client.post(
        f"/api/items/{mosfet['id']}/movements",
        headers=headers,
        json={"movement_type": "RECEIPT", "quantity": 3, "reason": "Reordered"},
    ).json()
    assert rec["quantity_total"] == 7

    # 3. Inventory Count Correction (set counted quantity to 6)
    corr = client.post(
        f"/api/items/{mosfet['id']}/movements",
        headers=headers,
        json={"movement_type": "CORRECTION", "quantity": 6, "reason": "Cycle count"},
    ).json()
    assert corr["quantity_total"] == 6

    # 4. Transfer location from Electronics Bench [Tray-M1] -> Main Storage [Box-B2]
    xfer = client.post(
        f"/api/items/{mosfet['id']}/movements",
        headers=headers,
        json={
            "movement_type": "TRANSFER",
            "quantity": 0,
            "location_id": storage["id"],
            "bin_detail": "Box-B2",
            "reason": "Moved back to main storage",
        },
    ).json()
    assert xfer["location_id"] == storage["id"]
    assert xfer["bin_detail"] == "Box-B2"

    # Verify Stock Journal logs recorded movement types and reasons
    logs = client.get(f"/api/items/{mosfet['id']}/logs", headers=headers).json()
    types = [l["movement_type"] for l in logs]
    assert "SCRAP" in types
    assert "RECEIPT" in types
    assert "CORRECTION" in types
    assert "TRANSFER" in types
    scrap_log = next(l for l in logs if l["movement_type"] == "SCRAP")
    assert scrap_log["delta"] == -1
    assert "Damaged during testing" in scrap_log["reason"]

    # 5. Batch Purge endpoint (/api/items/purge) deletes duplicate/unwanted articles and cleans up logs/BOMs
    dup1 = client.post("/api/items", headers=headers, json={"name": "Duplicate Cap", "sku_mpn": "CAP-100"}).json()
    dup2 = client.post("/api/items", headers=headers, json={"name": "Duplicate Cap", "sku_mpn": "CAP-100"}).json()

    purge_res = client.post(
        "/api/items/purge",
        headers=headers,
        json={"item_ids": [dup1["id"], dup2["id"]]},
    )
    assert purge_res.status_code == 200
    assert purge_res.json()["deleted_count"] == 2
    assert client.get(f"/api/items/{dup1['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/items/{dup2['id']}", headers=headers).status_code == 404


def test_cloud_ai_api_key_photo_ingestion_and_item_management():
    import base64
    from PIL import Image

    headers = get_auth_headers()

    # 1. Create a persistent API key for the external Cloud AI
    key_resp = client.post("/api/ai/keys", headers=headers, json={"name": "ChatGPT Vision Action"})
    assert key_resp.status_code == 201
    key_data = key_resp.json()
    raw_api_key = key_data["api_key"]
    assert raw_api_key.startswith("rms_")

    # Create a separate client without session cookies to simulate external Cloud AI using X-API-Key
    ai_headers = {"X-API-Key": raw_api_key}
    client.cookies.clear()

    # 2. Fetch OpenAPI 3.1 spec, AI system prompt, and warehouse context via X-API-Key
    openapi_spec = client.get("/api/ai/openapi.json").json()
    assert openapi_spec["openapi"] == "3.1.0"
    assert "/api/ai/ingest" in openapi_spec["paths"]

    ctx = client.get("/api/ai/context", headers=ai_headers)
    assert ctx.status_code == 200
    assert "categories" in ctx.json() and "locations" in ctx.json()

    prompt_res = client.get("/api/ai/prompt", headers=ai_headers)
    assert prompt_res.status_code == 200
    assert "quantity_total" in prompt_res.json()["system_prompt"]

    # 3. Cloud AI digests a photo of 7x NE555P chips and sends JSON + base64 image to /api/ai/ingest
    img = Image.new("RGB", (640, 480), color=(40, 90, 160))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    ingest_res = client.post(
        "/api/ai/ingest",
        headers=ai_headers,
        json={
            "items": [
                {
                    "name": "NE555P Precision Timer IC",
                    "sku_mpn": "NE555P",
                    "count": 7,  # AI alias for quantity_total
                    "category_name": "Integrated Circuits",
                    "location_name": "AI-Rack",
                    "bin_detail": "Bin-555",
                    "description": "Counted 7 DIP-8 chips from workbench photo",
                    "attributes": {"Package": "DIP-8"},
                }
            ],
            "image_base64": f"data:image/jpeg;base64,{img_b64}",
        },
    )
    assert ingest_res.status_code == 201
    ingested = ingest_res.json()
    assert ingested["processed_count"] == 1
    created_item = ingested["item"]
    assert created_item["name"] == "NE555P Precision Timer IC"
    assert created_item["quantity_total"] == 7
    assert created_item["category_name"] == "Integrated Circuits"
    assert created_item["location_path"] == "AI-Rack"
    assert created_item["bin_detail"] == "Bin-555"
    assert created_item["has_image"] is True
    assert 0 < created_item["image_size"] <= 1_048_576

    # 4. Cloud AI sends a second photo of the same part with if_exists='add_stock' (+3 -> 10)
    add_res = client.post(
        "/api/ai/ingest",
        headers=ai_headers,
        json={
            "name": "NE555P Precision Timer IC",
            "sku_mpn": "NE555P",
            "quantity_total": 3,
            "if_exists": "add_stock",
        },
    ).json()
    assert add_res["item"]["quantity_total"] == 10
    assert add_res["item"]["ai_action"] == "added_stock"

    # 5. Cloud AI multipart upload (/api/ai/ingest-multipart) with raw image file
    mp_res = client.post(
        "/api/ai/ingest-multipart",
        headers=ai_headers,
        data={
            "name": "LM358 Dual Op-Amp",
            "quantity_total": "4",
            "sku_mpn": "LM358P",
            "category_name": "Integrated Circuits",
            "location_name": "AI-Rack",
            "bin_detail": "Bin-358",
            "attributes_json": '{"Channels": "2"}',
        },
        files={"file": ("lm358_photo.jpg", io.BytesIO(buf.getvalue()), "image/jpeg")},
    )
    assert mp_res.status_code == 201
    assert mp_res.json()["item"]["quantity_total"] == 4
    assert mp_res.json()["item"]["has_image"] is True

    # 6. Cloud AI manages existing item via PATCH /api/ai/items/{id}
    patch_res = client.patch(
        f"/api/ai/items/{created_item['id']}",
        headers=ai_headers,
        json={"quantity_delta": -1, "movement_type": "SCRAP", "reason": "AI detected bent pins on 1 IC"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["quantity_total"] == 9

    # 7. Revoke API key and verify it is no longer accepted
    rev = client.delete(f"/api/ai/keys/{key_data['id']}", headers=headers)
    assert rev.status_code == 200
    denied = client.get("/api/ai/context", headers=ai_headers)
    assert denied.status_code == 401


def test_server_side_qr_image_decoder_and_tls_cert():
    import qrcode
    from app.main import ensure_tls_certificate

    headers = get_auth_headers()

    # 1. Generate a real QR code PNG image for a storage location URL and decode it via /api/scan/decode-image
    expected_payload = "http://localhost:8000/?location=2"
    qr_pil = qrcode.make(expected_payload).convert("RGB")
    buf = io.BytesIO()
    qr_pil.save(buf, format="JPEG", quality=92)

    dec_res = client.post(
        "/api/scan/decode-image",
        headers=headers,
        files={"file": ("phone_qr_capture.jpg", io.BytesIO(buf.getvalue()), "image/jpeg")},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["decoded_text"] == expected_payload

    # 2. Verify SAN TLS certificate generation for HTTPS live camera support
    cert_path, key_path = ensure_tls_certificate()
    assert cert_path.exists() and cert_path.stat().st_size > 200
    assert key_path.exists() and key_path.stat().st_size > 200


def test_pricing_checkout_clone_ledger_distributor_parser_csv_and_backup():
    headers = get_auth_headers()

    # 1. Unit Price & Valuation
    fc = client.post(
        "/api/items",
        headers=headers,
        json={
            "name": "SpeedyBee F405 V4 Flight Controller",
            "sku_mpn": "SB-F405-V4",
            "quantity_total": 2,
            "unit": "pcs",
            "unit_price": 45.50,
        },
    ).json()
    assert fc["unit_price"] == 45.50
    assert fc["total_value"] == 91.00

    dash = client.get("/api/dashboard", headers=headers).json()
    assert dash["total_inventory_value"] >= 91.00

    # 2. Borrowed / Checked-Out Tool & Equipment Tracking
    co = client.post(
        f"/api/items/{fc['id']}/checkout",
        headers=headers,
        json={"checked_out_by": "Field Backpack", "note": "FPV session"},
    ).json()
    assert co["is_checked_out"] is True
    assert co["checked_out_by"] == "Field Backpack"

    co_list = client.get("/api/items?checked_out_only=true", headers=headers).json()
    assert any(i["id"] == fc["id"] for i in co_list)

    ci = client.post(f"/api/items/{fc['id']}/checkin", headers=headers).json()
    assert ci["is_checked_out"] is False

    # 3. Project Cost Calculation & Clone Project ("Build Another One")
    proj = client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": "5-Inch Freestyle Quad",
            "items": [{"item_id": fc["id"], "quantity_required": 1, "notes": "FC"}],
        },
    ).json()
    assert proj["total_cost"] == 45.50
    assert proj["items"][0]["line_cost"] == 45.50

    cloned = client.post(
        f"/api/projects/{proj['id']}/clone",
        headers=headers,
        json={"name": "5-Inch Freestyle Quad #2"},
    ).json()
    assert cloned["id"] != proj["id"]
    assert cloned["name"] == "5-Inch Freestyle Quad #2"
    assert len(cloned["items"]) == 1
    assert cloned["total_cost"] == 45.50

    # 4. Global Stock Movement Ledger (/api/stock-logs)
    ledger = client.get("/api/stock-logs?movement_type=CHECKOUT", headers=headers).json()
    assert any(l["item_id"] == fc["id"] for l in ledger)

    # 5. Distributor 2D Barcode Parsing (LCSC & Mouser/ANSI MH10.8.2)
    lcsc_code = "{pbn:PICK2026,on:SO12345,pc:C2040,pm:STM32F405RGT6,qty:15}"
    lcsc_lookup = client.get(f"/api/scan/lookup?code={lcsc_code}", headers=headers).json()
    assert lcsc_lookup["parsed_distributor"] is not None
    assert lcsc_lookup["parsed_distributor"]["distributor"] == "LCSC"
    assert lcsc_lookup["parsed_distributor"]["sku_mpn"] == "STM32F405RGT6"
    assert lcsc_lookup["parsed_distributor"]["quantity_total"] == 15
    assert lcsc_lookup["parsed_distributor"]["attributes"]["LCSC Part #"] == "C2040"

    mouser_code = "[)>06|1PTPS63020DSJR|Q25|1VMouser"
    mouser_lookup = client.get(f"/api/scan/lookup?code={mouser_code}", headers=headers).json()
    assert mouser_lookup["parsed_distributor"] is not None
    assert mouser_lookup["parsed_distributor"]["sku_mpn"] == "TPS63020DSJR"
    assert mouser_lookup["parsed_distributor"]["quantity_total"] == 25

    # 6. CSV Export & Import
    csv_exp = client.get("/api/export/items.csv", headers=headers)
    assert csv_exp.status_code == 200
    assert "SpeedyBee F405 V4 Flight Controller" in csv_exp.text

    bom_csv = client.get(f"/api/export/projects/{proj['id']}/bom.csv", headers=headers)
    assert bom_csv.status_code == 200
    assert "SB-F405-V4" in bom_csv.text

    csv_to_import = (
        "name,sku_mpn,category_name,location_path,bin_detail,quantity_total,unit,unit_price\n"
        "XT60H-M Lipo Connector,XT60H-M,FPV,Drone Shelf,Box-XT,20,pcs,0.85\n"
    ).encode("utf-8")
    imp_res = client.post(
        "/api/import/items.csv",
        headers=headers,
        files={"file": ("import.csv", io.BytesIO(csv_to_import), "text/csv")},
    )
    assert imp_res.status_code == 201
    assert imp_res.json()["imported_count"] == 1

    # 7. Online SQLite Database Backup Download
    bkp = client.get("/api/admin/backup", headers=headers)
    assert bkp.status_code == 200
    assert bkp.content.startswith(b"SQLite format 3\x00")

    # 8. Phomemo M110 203-DPI High-Contrast Monochrome Thermal PNG Label Generation
    from PIL import Image
    item_lbl = client.get(f"/api/qr/item/{fc['id']}/label.png?size=40x30", headers=headers)
    assert item_lbl.status_code == 200
    assert item_lbl.headers["content-type"] == "image/png"
    im1 = Image.open(io.BytesIO(item_lbl.content))
    assert im1.size == (320, 240)
    assert im1.mode == "1"

    loc_lbl = client.get(f"/api/qr/location/{loc['id']}/label.png?size=50x30", headers=headers)
    assert loc_lbl.status_code == 200
    assert loc_lbl.headers["content-type"] == "image/png"
    im2 = Image.open(io.BytesIO(loc_lbl.content))
    assert im2.size == (400, 240)
    assert im2.mode == "1"
