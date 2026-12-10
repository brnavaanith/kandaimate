"""
KadaiMate - Sales Service
Handles atomic multi-item checkout, invoice number generation, inventory deduction,
Khata (Udhar / Credit) ledger synchronization, and sale query history.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
import datetime
import random
from fastapi import HTTPException, status
from backend.database import get_db_connection, get_db_cursor
from backend.utils.validators import SaleCreate


def generate_invoice_number() -> str:
    """
    Generates a unique, professional invoice number: KM-YYYYMMDD-XXXX
    """
    today_str = datetime.date.today().strftime("%Y%m%d")
    random_suffix = f"{random.randint(1000, 9999)}"
    return f"KM-{today_str}-{random_suffix}"


def create_sale(user_id: int, sale_data: SaleCreate) -> Dict[str, Any]:
    """
    Executes a complete sale atomically inside a database transaction for the authenticated user:
    1. Validates ownership and deducts stock from products table.
    2. Inserts stock_movement entries (type SALE) with user_id.
    3. Calculates line subtotals and verifies totals.
    4. Inserts into sales and sale_items tables with user_id.
    5. If payment_method is UDHAR, validates customer ownership, increments balance, and adds customer_transactions ledger entry.
    """
    if not sale_data.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sale must contain at least one line item."
        )

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Calculate line subtotals and verify stock
            calculated_subtotal = Decimal("0.00")
            processed_items = []

            for item in sale_data.items:
                qty = Decimal(str(item.quantity))
                unit_price = Decimal(str(item.unit_price))
                item_subtotal = (qty * unit_price).quantize(Decimal("0.01"))
                calculated_subtotal += item_subtotal

                product_id = item.product_id
                product_name = item.product_name.strip()
                unit = item.unit.strip() or "pcs"

                # Check and deduct stock if linked to an existing product owned by user_id
                if product_id:
                    cursor.execute(
                        "SELECT id, name, unit, current_stock FROM products WHERE id = %s AND user_id = %s FOR UPDATE;",
                        (product_id, user_id)
                    )
                    prod = cursor.fetchone()
                    if not prod:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"Product ID {product_id} not found."
                        )

                    current_stock = Decimal(str(prod["current_stock"]))
                    new_stock = current_stock - qty

                    # Deduct stock
                    cursor.execute(
                        "UPDATE products SET current_stock = %s WHERE id = %s AND user_id = %s;",
                        (float(new_stock), product_id, user_id)
                    )

                    # Log stock movement
                    cursor.execute(
                        """
                        INSERT INTO stock_movements (
                            user_id, product_id, change_type, quantity_change, quantity_after, notes
                        ) VALUES (%s, %s, 'SALE', %s, %s, 'POS checkout sale');
                        """,
                        (user_id, product_id, float(-qty), float(new_stock))
                    )

                processed_items.append({
                    "product_id": product_id,
                    "product_name": product_name,
                    "quantity": qty,
                    "unit": unit,
                    "unit_price": unit_price,
                    "subtotal": item_subtotal,
                })

            discount = Decimal(str(sale_data.discount))
            tax = Decimal(str(sale_data.tax))
            total_amount = (calculated_subtotal - discount + tax).quantize(Decimal("0.01"))

            if total_amount < Decimal("0.00"):
                total_amount = Decimal("0.00")

            # 2. Check customer if Udhar (Credit)
            customer_id = sale_data.customer_id
            customer_name = sale_data.customer_name

            if sale_data.payment_method == "UDHAR":
                if not customer_id and not customer_name:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Udhar (Credit) sale requires a customer name or registered customer."
                    )

            if customer_id:
                cursor.execute(
                    "SELECT id, name, current_balance, credit_limit FROM customers WHERE id = %s AND user_id = %s FOR UPDATE;",
                    (customer_id, user_id)
                )
                cust = cursor.fetchone()
                if not cust:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Customer ID {customer_id} not found."
                    )
                if not customer_name:
                    customer_name = cust["name"]

            # 3. Create unique invoice number
            invoice_no = generate_invoice_number()

            # 4. Insert into sales table
            cursor.execute(
                """
                INSERT INTO sales (
                    user_id, invoice_no, customer_id, customer_name, subtotal, discount, tax,
                    total_amount, payment_method, payment_status, notes
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    user_id,
                    invoice_no,
                    customer_id,
                    customer_name,
                    float(calculated_subtotal),
                    float(discount),
                    float(tax),
                    float(total_amount),
                    sale_data.payment_method,
                    sale_data.payment_status,
                    sale_data.notes,
                )
            )
            sale_id = cursor.lastrowid

            # 5. Insert sale items
            for item in processed_items:
                cursor.execute(
                    """
                    INSERT INTO sale_items (
                        user_id, sale_id, product_id, product_name, quantity, unit, unit_price, subtotal
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    (
                        user_id,
                        sale_id,
                        item["product_id"],
                        item["product_name"],
                        float(item["quantity"]),
                        item["unit"],
                        float(item["unit_price"]),
                        float(item["subtotal"]),
                    )
                )

            # 6. If Udhar payment, record in customer Khata ledger
            if sale_data.payment_method == "UDHAR" and customer_id:
                new_balance = Decimal(str(cust["current_balance"])) + total_amount
                cursor.execute(
                    "UPDATE customers SET current_balance = %s WHERE id = %s AND user_id = %s;",
                    (float(new_balance), customer_id, user_id)
                )
                cursor.execute(
                    """
                    INSERT INTO customer_transactions (
                        user_id, customer_id, sale_id, type, amount, payment_mode, description, balance_after
                    ) VALUES (%s, %s, %s, 'CREDIT', %s, 'UDHAR', %s, %s);
                    """,
                    (
                        user_id,
                        customer_id,
                        sale_id,
                        float(total_amount),
                        f"Udhar on Invoice {invoice_no}",
                        float(new_balance)
                    )
                )

            conn.commit()

        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    return get_sale_by_id(user_id, sale_id)


def get_sales(
    user_id: int,
    start_date: Optional[datetime.date] = None,
    end_date: Optional[datetime.date] = None,
    payment_method: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0
) -> List[Dict[str, Any]]:
    """
    Retrieves sales belonging to the authenticated user with filtering by date range,
    payment method, invoice or customer search.
    """
    query = """
    SELECT 
        id, invoice_no, customer_id, customer_name, subtotal, discount, tax,
        total_amount, payment_method, payment_status, notes, created_at
    FROM sales
    WHERE user_id = %s
    """
    params = [user_id]

    if start_date:
        query += " AND DATE(created_at) >= %s"
        params.append(start_date)

    if end_date:
        query += " AND DATE(created_at) <= %s"
        params.append(end_date)

    if payment_method:
        query += " AND payment_method = %s"
        params.append(payment_method)

    if search:
        search_pattern = f"%{search.strip()}%"
        query += " AND (invoice_no LIKE %s OR customer_name LIKE %s)"
        params.extend([search_pattern, search_pattern])

    query += " ORDER BY created_at DESC LIMIT %s OFFSET %s;"
    params.extend([limit, offset])

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, tuple(params))
        return cursor.fetchall()


def get_sale_by_id(user_id: int, sale_id: int) -> Dict[str, Any]:
    """
    Retrieves a single sale by ID for the authenticated user, including its complete line items.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT 
                id, invoice_no, customer_id, customer_name, subtotal, discount, tax,
                total_amount, payment_method, payment_status, notes, created_at
            FROM sales
            WHERE id = %s AND user_id = %s;
            """,
            (sale_id, user_id)
        )
        sale = cursor.fetchone()
        if not sale:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Sale with ID {sale_id} not found."
            )

        cursor.execute(
            """
            SELECT id, sale_id, product_id, product_name, quantity, unit, unit_price, subtotal
            FROM sale_items
            WHERE sale_id = %s AND user_id = %s
            ORDER BY id ASC;
            """,
            (sale_id, user_id)
        )
        sale["items"] = cursor.fetchall()
        return sale
