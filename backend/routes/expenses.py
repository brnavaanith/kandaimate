"""
KadaiMate - Expenses API Routes
Tracks Kirana operating expenses (rent, electricity, supplier payments, maintenance, transport).
"""

from typing import List, Optional, Dict, Any
import datetime
from decimal import Decimal
from fastapi import APIRouter, Query, Path, HTTPException, status, Depends
from backend.database import get_db_cursor
from backend.utils.security import get_current_user
from backend.utils.validators import ExpenseCreate, ExpenseUpdate, ExpenseResponse

router = APIRouter(prefix="/api/expenses", tags=["Expenses"])


@router.get("", response_model=List[ExpenseResponse])
def list_expenses(
    start_date: Optional[datetime.date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[datetime.date] = Query(None, description="End date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Category filter"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves operational expenses for the authenticated user with category and date filtering.
    """
    query = """
    SELECT id, title, category, amount, payment_method, expense_date, notes, created_at
    FROM expenses
    WHERE user_id = %s
    """
    params = [current_user["user_id"]]

    if start_date:
        query += " AND expense_date >= %s"
        params.append(start_date)
    if end_date:
        query += " AND expense_date <= %s"
        params.append(end_date)
    if category:
        query += " AND category = %s"
        params.append(category)

    query += " ORDER BY expense_date DESC, id DESC LIMIT %s OFFSET %s;"
    params.extend([limit, offset])

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, tuple(params))
        return cursor.fetchall()


@router.post("", response_model=ExpenseResponse, status_code=201)
def add_expense(data: ExpenseCreate, current_user: dict = Depends(get_current_user)):
    """
    Records a new business expense for the authenticated user.
    """
    user_id = current_user["user_id"]
    expense_date = data.expense_date or datetime.date.today()
    with get_db_cursor(dictionary=True) as cursor:
        query = """
        INSERT INTO expenses (user_id, title, category, amount, payment_method, expense_date, notes)
        VALUES (%s, %s, %s, %s, %s, %s, %s);
        """
        cursor.execute(
            query,
            (
                user_id,
                data.title.strip(),
                data.category.strip() or "General",
                float(data.amount),
                data.payment_method,
                expense_date,
                data.notes.strip() if data.notes else None,
            )
        )
        new_id = cursor.lastrowid
        cursor.execute(
            "SELECT id, title, category, amount, payment_method, expense_date, notes, created_at FROM expenses WHERE id = %s AND user_id = %s;",
            (new_id, user_id)
        )
        return cursor.fetchone()


@router.put("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    expense_id: int = Path(..., ge=1),
    data: ExpenseUpdate = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Modifies an existing expense record owned by the authenticated user.
    """
    user_id = current_user["user_id"]
    updates = []
    params = []

    if data.title is not None:
        updates.append("title = %s")
        params.append(data.title.strip())
    if data.category is not None:
        updates.append("category = %s")
        params.append(data.category.strip())
    if data.amount is not None:
        updates.append("amount = %s")
        params.append(float(data.amount))
    if data.payment_method is not None:
        updates.append("payment_method = %s")
        params.append(data.payment_method)
    if data.expense_date is not None:
        updates.append("expense_date = %s")
        params.append(data.expense_date)
    if data.notes is not None:
        updates.append("notes = %s")
        params.append(data.notes.strip() if data.notes else None)

    if updates:
        query = f"UPDATE expenses SET {', '.join(updates)} WHERE id = %s AND user_id = %s;"
        params.extend([expense_id, user_id])
        with get_db_cursor() as cursor:
            cursor.execute(query, tuple(params))

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT id, title, category, amount, payment_method, expense_date, notes, created_at FROM expenses WHERE id = %s AND user_id = %s;",
            (expense_id, user_id)
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
        return row


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: int = Path(..., ge=1),
    current_user: dict = Depends(get_current_user),
):
    """
    Deletes an expense entry owned by the authenticated user.
    """
    with get_db_cursor() as cursor:
        cursor.execute("DELETE FROM expenses WHERE id = %s AND user_id = %s;", (expense_id, current_user["user_id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    return {"success": True, "message": f"Expense {expense_id} deleted."}


@router.get("/summary/monthly")
def get_monthly_summary(
    year: int = Query(..., ge=2020),
    month: int = Query(..., ge=1, le=12),
    current_user: dict = Depends(get_current_user),
):
    """
    Returns total expenses and breakdown by category for a given month for the authenticated user.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT 
                category, 
                SUM(amount) as total_amount, 
                COUNT(*) as count
            FROM expenses
            WHERE user_id = %s AND YEAR(expense_date) = %s AND MONTH(expense_date) = %s
            GROUP BY category
            ORDER BY total_amount DESC;
            """,
            (current_user["user_id"], year, month)
        )
        breakdown = cursor.fetchall()
        total = sum(Decimal(str(r["total_amount"])) for r in breakdown) if breakdown else Decimal("0.00")
        return {"year": year, "month": month, "total": total, "categories": breakdown}
