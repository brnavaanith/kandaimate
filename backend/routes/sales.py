"""
KadaiMate - Sales and Billing API Routes
Invoice generation, atomic multi-item POS checkout, sales history, and transaction details.
"""

from typing import List, Optional
import datetime
from fastapi import APIRouter, Query, Path
from backend.services import sales_service
from backend.utils.validators import SaleCreate, SaleResponse

router = APIRouter(prefix="/api/sales", tags=["Sales"])


@router.post("", response_model=SaleResponse, status_code=201)
def create_new_sale(sale_data: SaleCreate):
    """
    Executes a complete checkout sale:
    - Atomically deducts inventory stock.
    - Generates invoice number.
    - If Udhar/Credit, updates customer balance and logs ledger transaction.
    """
    return sales_service.create_sale(sale_data)


@router.get("", response_model=List[SaleResponse])
def list_sales(
    start_date: Optional[datetime.date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[datetime.date] = Query(None, description="End date (YYYY-MM-DD)"),
    payment_method: Optional[str] = Query(None, description="Filter by CASH, UPI, CARD, UDHAR"),
    search: Optional[str] = Query(None, description="Search invoice number or customer name"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """
    Lists sales history with optional date range and payment method filters.
    """
    return sales_service.get_sales(
        start_date=start_date,
        end_date=end_date,
        payment_method=payment_method,
        search=search,
        limit=limit,
        offset=offset
    )


@router.get("/{sale_id}", response_model=SaleResponse)
def get_sale_details(sale_id: int = Path(..., ge=1)):
    """
    Retrieves full sale receipt details including itemized lines.
    """
    return sales_service.get_sale_by_id(sale_id)
