from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=4)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4)
    role: str = "USER"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime


class LocationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    parent_id: Optional[int] = None


class LocationUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    parent_id: Optional[int] = None


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: str = "#3b82f6"


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = None


class ItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    sku_mpn: str = ""
    description: str = ""
    category_id: Optional[int] = None
    location_id: Optional[int] = None
    bin_detail: str = ""
    track_stock: bool = True
    quantity_total: int = Field(0, ge=0)
    min_stock: int = Field(0, ge=0)
    unit: str = "pcs"
    unit_price: float = Field(0.0, ge=0.0)
    supplier_name: str = ""
    supplier_url: str = ""
    datasheet_url: str = ""
    tags: str = ""
    attributes: Dict[str, Any] = Field(default_factory=dict)


class ItemUpdate(BaseModel):
    name: Optional[str] = None
    sku_mpn: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[int] = None
    location_id: Optional[int] = None
    bin_detail: Optional[str] = None
    track_stock: Optional[bool] = None
    min_stock: Optional[int] = Field(None, ge=0)
    unit: Optional[str] = None
    unit_price: Optional[float] = Field(None, ge=0.0)
    supplier_name: Optional[str] = None
    supplier_url: Optional[str] = None
    datasheet_url: Optional[str] = None
    tags: Optional[str] = None
    attributes: Optional[Dict[str, Any]] = None


class StockAdjustRequest(BaseModel):
    mode: str = "delta"  # "delta" | "set"
    amount: int
    reason: str = "Manual adjustment"


class StockMovementRequest(BaseModel):
    movement_type: str  # SCRAP | CONSUME | RECEIPT | RETURN | CORRECTION | TRANSFER
    quantity: int = Field(1, ge=0)
    reason: str = ""
    project_id: Optional[int] = None
    location_id: Optional[int] = None
    bin_detail: str = ""


class ItemPurgeRequest(BaseModel):
    item_ids: List[int] = Field(..., min_length=1)


class ItemCheckoutRequest(BaseModel):
    checked_out_by: str = Field(..., min_length=1, max_length=120)
    note: str = Field("", max_length=300)


class ProjectCloneRequest(BaseModel):
    name: str = ""
    deduct_stock: bool = False


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class AIIngestItemInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    quantity_total: int = Field(1, ge=0)
    sku_mpn: str = ""
    description: str = ""
    category_id: Optional[int] = None
    category_name: str = ""
    location_id: Optional[int] = None
    location_name: str = ""
    bin_detail: str = ""
    track_stock: bool = True
    min_stock: int = Field(0, ge=0)
    unit: str = "pcs"
    unit_price: float = Field(0.0, ge=0.0)
    supplier_name: str = ""
    supplier_url: str = ""
    datasheet_url: str = ""
    tags: str = ""
    attributes: Dict[str, Any] = Field(default_factory=dict)
    image_base64: Optional[str] = None
    if_exists: str = "create"  # "create" | "add_stock" | "update"


class AIItemManageRequest(BaseModel):
    name: Optional[str] = None
    sku_mpn: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    location_id: Optional[int] = None
    location_name: Optional[str] = None
    bin_detail: Optional[str] = None
    track_stock: Optional[bool] = None
    quantity_total: Optional[int] = Field(None, ge=0)
    quantity_delta: Optional[int] = None
    movement_type: Optional[str] = None  # SCRAP | CONSUME | RECEIPT | RETURN | CORRECTION | TRANSFER
    reason: str = "AI update"
    min_stock: Optional[int] = Field(None, ge=0)
    unit: Optional[str] = None
    unit_price: Optional[float] = Field(None, ge=0.0)
    tags: Optional[str] = None
    attributes: Optional[Dict[str, Any]] = None
    image_base64: Optional[str] = None


class ProjectItemInput(BaseModel):
    item_id: int
    quantity_required: int = Field(..., ge=1)
    notes: str = ""


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    deduct_stock: bool = False
    items: List[ProjectItemInput] = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    deduct_stock: Optional[bool] = None


class FinishedItemSpec(BaseModel):
    name: str = ""
    sku_mpn: str = ""
    description: str = ""
    category_id: Optional[int] = None
    location_id: Optional[int] = None
    bin_detail: str = ""
    track_stock: bool = True
    quantity_total: int = Field(1, ge=0)
    min_stock: int = Field(0, ge=0)
    unit: str = "pcs"
    unit_price: Optional[float] = Field(None, ge=0.0)


class ProjectStatusTransition(BaseModel):
    status: str  # DRAFT | RESERVED | COMPLETED | CANCELLED
    deduct_stock: bool = True
    create_finished_item: bool = False
    finished_item: Optional[FinishedItemSpec] = None
