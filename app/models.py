from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    LargeBinary,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(20), default="USER", nullable=False)  # ADMIN | USER
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    stock_logs = relationship("StockLog", back_populates="user")


class Location(Base):
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, default="", nullable=False)
    parent_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)

    parent = relationship("Location", remote_side=[id], backref="children")
    items = relationship("Item", back_populates="location")


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    color = Column(String(32), default="#3b82f6", nullable=False)

    items = relationship("Item", back_populates="category")


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    sku_mpn = Column(String(120), default="", nullable=False, index=True)
    description = Column(Text, default="", nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    location_id = Column(Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)
    bin_detail = Column(String(120), default="", nullable=False)
    track_stock = Column(Boolean, default=True, nullable=False)
    quantity_total = Column(Integer, default=0, nullable=False)
    quantity_reserved = Column(Integer, default=0, nullable=False)
    min_stock = Column(Integer, default=0, nullable=False)
    unit = Column(String(32), default="pcs", nullable=False)
    unit_price = Column(Float, default=0.0, nullable=False)
    checked_out_by = Column(String(120), default="", nullable=False)
    checked_out_note = Column(String(300), default="", nullable=False)
    checked_out_at = Column(DateTime, nullable=True)
    supplier_name = Column(String(120), default="", nullable=False)
    supplier_url = Column(String(500), default="", nullable=False)
    datasheet_url = Column(String(500), default="", nullable=False)
    tags = Column(String(300), default="", nullable=False)
    attributes = Column(JSON, default=dict, nullable=False)
    image_blob = Column(LargeBinary, nullable=True)
    image_mime = Column(String(64), default="", nullable=False)
    image_size = Column(Integer, default=0, nullable=False)
    embedding_blob = Column(LargeBinary, nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    category = relationship("Category", back_populates="items")
    location = relationship("Location", back_populates="items")
    attachments = relationship("Attachment", back_populates="item", cascade="all, delete-orphan")
    project_items = relationship("ProjectItem", back_populates="item", cascade="all, delete-orphan")
    stock_logs = relationship("StockLog", back_populates="item", cascade="all, delete-orphan")

    @property
    def quantity_available(self) -> int:
        return self.quantity_total - self.quantity_reserved


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    stored_name = Column(String(255), nullable=False, unique=True)
    mime_type = Column(String(120), default="application/octet-stream", nullable=False)
    size_bytes = Column(Integer, default=0, nullable=False)
    file_blob = Column(LargeBinary, nullable=True)
    extracted_text = Column(Text, default="", nullable=False)
    uploaded_at = Column(DateTime, default=utcnow, nullable=False)

    item = relationship("Item", back_populates="attachments")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="", nullable=False)
    status = Column(String(32), default="DRAFT", nullable=False)  # DRAFT | RESERVED | COMPLETED | CANCELLED
    deduct_stock = Column(Boolean, default=False, nullable=False)
    produced_item_id = Column(Integer, ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    items = relationship("ProjectItem", back_populates="project", cascade="all, delete-orphan")
    stock_logs = relationship("StockLog", back_populates="project")
    produced_item = relationship("Item", foreign_keys=[produced_item_id], backref="origin_projects")


class ProjectItem(Base):
    __tablename__ = "project_items"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_required = Column(Integer, default=1, nullable=False)
    quantity_consumed = Column(Integer, default=0, nullable=False)
    consumed_at = Column(DateTime, nullable=True)
    notes = Column(String(300), default="", nullable=False)

    project = relationship("Project", back_populates="items")
    item = relationship("Item", back_populates="project_items")


class StockLog(Base):
    __tablename__ = "stock_logs"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    delta = Column(Integer, nullable=False)
    movement_type = Column(String(32), default="ADJUST", nullable=False)  # ADJUST | SCRAP | CONSUME | RECEIPT | RETURN | CORRECTION | TRANSFER
    reason = Column(String(300), default="", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    item = relationship("Item", back_populates="stock_logs")
    project = relationship("Project", back_populates="stock_logs")
    user = relationship("User", back_populates="stock_logs")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    key_prefix = Column(String(32), nullable=False)
    key_hash = Column(String(128), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    last_used_at = Column(DateTime, nullable=True)

    user = relationship("User")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(64), primary_key=True, index=True)
    value = Column(String(255), default="", nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
