"""
KadaiMate - Customers & Khata (Udhar) API Routes
Customer registration, balance tracking, credit issuing, and repayments ledger.
"""

from typing import List, Optional
from decimal import Decimal
from fastapi import APIRouter, Query, Path, HTTPException, status, Depends
from backend.database import get_db_cursor, get_db_connection
from backend.utils.security import get_current_user
from backend.utils.validators import (
    CustomerCreate, CustomerUpdate, CustomerResponse,
    CustomerTransactionCreate, CustomerTransactionResponse
)

router = APIRouter(prefix="/api/customers", tags=["Customers & Khata"])


@router.get("", response_model=List[CustomerResponse])
def list_customers(
    search: Optional[str] = Query(None, description="Search by name or phone"),
    has_balance_only: bool = Query(False, description="Filter customers with outstanding Udhar"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves customers list for the authenticated user with balances and credit limits.
    """
    query = """
    SELECT id, name, phone, email, address, credit_limit, current_balance, is_active, created_at
    FROM customers
    WHERE user_id = %s AND is_active = TRUE
    """
    params = [current_user["user_id"]]

    if has_balance_only:
        query += " AND current_balance > 0"

    if search:
        search_pattern = f"%{search.strip()}%"
        query += " AND (name LIKE %s OR phone LIKE %s)"
        params.extend([search_pattern, search_pattern])

    query += " ORDER BY current_balance DESC, name ASC LIMIT %s OFFSET %s;"
    params.extend([limit, offset])

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, tuple(params))
        return cursor.fetchall()


@router.post("", response_model=CustomerResponse, status_code=201)
def add_customer(data: CustomerCreate, current_user: dict = Depends(get_current_user)):
    """
    Registers a new customer for Khata credit tracking owned by the authenticated user.
    """
    user_id = current_user["user_id"]
    with get_db_cursor(dictionary=True) as cursor:
        if data.phone:
            cursor.execute(
                "SELECT id FROM customers WHERE phone = %s AND user_id = %s;",
                (data.phone.strip(), user_id),
            )
            if cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Customer with phone '{data.phone}' already exists."
                )

        query = """
        INSERT INTO customers (user_id, name, phone, email, address, credit_limit, current_balance, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, 0.00, TRUE);
        """
        cursor.execute(
            query,
            (
                user_id,
                data.name.strip(),
                data.phone.strip() if data.phone else None,
                data.email.strip() if data.email else None,
                data.address.strip() if data.address else None,
                float(data.credit_limit),
            )
        )
        new_id = cursor.lastrowid
        cursor.execute(
            "SELECT id, name, phone, email, address, credit_limit, current_balance, is_active, created_at FROM customers WHERE id = %s AND user_id = %s;",
            (new_id, user_id)
        )
        return cursor.fetchone()


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int = Path(..., ge=1),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves a single customer by ID, scoped to the authenticated user.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT id, name, phone, email, address, credit_limit, current_balance, is_active, created_at FROM customers WHERE id = %s AND user_id = %s;",
            (customer_id, current_user["user_id"])
        )
        customer = cursor.fetchone()
        if not customer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
        return customer


@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int = Path(..., ge=1),
    data: CustomerUpdate = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Updates customer details or credit limits for the authenticated owner.
    """
    user_id = current_user["user_id"]
    updates = []
    params = []

    if data.name is not None:
        updates.append("name = %s")
        params.append(data.name.strip())
    if data.phone is not None:
        updates.append("phone = %s")
        params.append(data.phone.strip() if data.phone else None)
    if data.email is not None:
        updates.append("email = %s")
        params.append(data.email.strip() if data.email else None)
    if data.address is not None:
        updates.append("address = %s")
        params.append(data.address.strip() if data.address else None)
    if data.credit_limit is not None:
        updates.append("credit_limit = %s")
        params.append(float(data.credit_limit))
    if data.is_active is not None:
        updates.append("is_active = %s")
        params.append(bool(data.is_active))

    if updates:
        query = f"UPDATE customers SET {', '.join(updates)} WHERE id = %s AND user_id = %s;"
        params.extend([customer_id, user_id])
        with get_db_cursor() as cursor:
            cursor.execute(query, tuple(params))

    return get_customer(customer_id, current_user)


@router.post("/{customer_id}/transactions", response_model=CustomerTransactionResponse, status_code=201)
def record_customer_transaction(
    customer_id: int = Path(..., ge=1),
    data: CustomerTransactionCreate = ...,
    current_user: dict = Depends(get_current_user),
):
    """
    Records a payment or credit adjustment in the customer Khata ledger for the authenticated owner:
    - PAYMENT: Customer pays money back (decreases outstanding balance).
    - CREDIT: Customer takes additional credit (increases balance).
    - ADJUSTMENT: Manual balance correction.
    """
    user_id = current_user["user_id"]
    amount = Decimal(str(data.amount))
    if amount <= Decimal("0.00"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Amount must be positive.")

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, name, current_balance FROM customers WHERE id = %s AND user_id = %s FOR UPDATE;",
                (customer_id, user_id),
            )
            customer = cursor.fetchone()
            if not customer:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

            curr_bal = Decimal(str(customer["current_balance"]))

            if data.type == "PAYMENT":
                new_bal = curr_bal - amount
            elif data.type == "CREDIT":
                new_bal = curr_bal + amount
            else:  # ADJUSTMENT
                new_bal = curr_bal + amount

            cursor.execute(
                "UPDATE customers SET current_balance = %s WHERE id = %s AND user_id = %s;",
                (float(new_bal), customer_id, user_id),
            )

            cursor.execute(
                """
                INSERT INTO customer_transactions (
                    user_id, customer_id, type, amount, payment_mode, description, balance_after
                ) VALUES (%s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    user_id,
                    customer_id,
                    data.type,
                    float(amount),
                    data.payment_mode or "CASH",
                    data.description or f"Khata {data.type.lower()}",
                    float(new_bal),
                )
            )
            tx_id = cursor.lastrowid
            conn.commit()

            cursor.execute(
                """
                SELECT id, customer_id, sale_id, type, amount, payment_mode, description, balance_after, created_at
                FROM customer_transactions WHERE id = %s AND user_id = %s;
                """,
                (tx_id, user_id)
            )
            return cursor.fetchone()

        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


@router.get("/{customer_id}/ledger", response_model=List[CustomerTransactionResponse])
def get_customer_ledger(
    customer_id: int = Path(..., ge=1),
    limit: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves the chronological audit ledger for a customer's Udhar account owned by the authenticated user.
    """
    user_id = current_user["user_id"]
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT id FROM customers WHERE id = %s AND user_id = %s;",
            (customer_id, user_id),
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

        cursor.execute(
            """
            SELECT id, customer_id, sale_id, type, amount, payment_mode, description, balance_after, created_at
            FROM customer_transactions
            WHERE customer_id = %s AND user_id = %s
            ORDER BY created_at DESC, id DESC
            LIMIT %s;
            """,
            (customer_id, user_id, limit)
        )
        return cursor.fetchall()
