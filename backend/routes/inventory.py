"""
KadaiMate - Inventory API Routes
CRUD for products, fractional stock tracking, barcode lookup, category filtering,
and stock adjustments.
"""

from typing import List, Optional
from fastapi import APIRouter, Query, Path, Depends
from backend.services import inventory_service
from backend.utils.security import get_current_user
from backend.utils.validators import ProductCreate, ProductUpdate, StockAdjustment, ProductResponse

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


@router.get("", response_model=List[ProductResponse])
def list_inventory(
    search: Optional[str] = Query(None, description="Search name, barcode, or vernacular name"),
    category: Optional[str] = Query(None, description="Filter by category"),
    low_stock_only: bool = Query(False, description="Filter items at or below minimum threshold"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    """
    Lists products with optional search, category, and low stock filters.
    """
    return inventory_service.get_products(
        user_id=current_user["user_id"],
        search=search,
        category=category,
        low_stock_only=low_stock_only,
        limit=limit,
        offset=offset
    )


@router.post("", response_model=ProductResponse, status_code=201)
def add_product(data: ProductCreate, current_user: dict = Depends(get_current_user)):
    """
    Adds a new product to inventory.
    """
    return inventory_service.create_product(current_user["user_id"], data)


@router.get("/categories", response_model=List[str])
def list_categories(current_user: dict = Depends(get_current_user)):
    """
    Returns list of all active product categories.
    """
    return inventory_service.get_categories(current_user["user_id"])


@router.get("/barcode/{barcode}", response_model=Optional[ProductResponse])
def get_by_barcode(
    barcode: str = Path(..., description="Product barcode"),
    current_user: dict = Depends(get_current_user),
):
    """
    Looks up a product by its barcode for fast POS scanning.
    """
    return inventory_service.get_product_by_barcode(current_user["user_id"], barcode)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int = Path(..., ge=1),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves details for a single product by ID.
    """
    return inventory_service.get_product_by_id(current_user["user_id"], product_id)


@router.put("/{product_id}", response_model=ProductResponse)
def modify_product(
    product_id: int = Path(..., ge=1),
    data: ProductUpdate = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Updates product specifications, pricing, or stock thresholds.
    """
    return inventory_service.update_product(current_user["user_id"], product_id, data)


@router.post("/{product_id}/adjust", response_model=ProductResponse)
def adjust_product_stock(
    product_id: int = Path(..., ge=1),
    adjustment: StockAdjustment = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Adjusts stock level and records a movement in the audit trail.
    """
    return inventory_service.adjust_stock(current_user["user_id"], product_id, adjustment)


@router.delete("/{product_id}")
def remove_product(
    product_id: int = Path(..., ge=1),
    current_user: dict = Depends(get_current_user),
):
    """
    Safely deactivates a product from inventory.
    """
    return inventory_service.delete_product(current_user["user_id"], product_id)
