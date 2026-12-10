"""
KadaiMate - Inventory Service
Business logic for products, stock adjustments, categories, barcode lookup,
and low stock alerts with fractional quantity support.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from fastapi import HTTPException, status
from backend.database import get_db_cursor, get_db_connection
from backend.utils.validators import ProductCreate, ProductUpdate, StockAdjustment


def create_product(user_id: int, data: ProductCreate) -> Dict[str, Any]:
    """
    Creates a new product in the authenticated user's inventory.
    """
    with get_db_cursor(dictionary=True) as cursor:
        # Check barcode uniqueness per user if provided
        if data.barcode:
            cursor.execute(
                "SELECT id FROM products WHERE barcode = %s AND user_id = %s AND is_active = TRUE;",
                (data.barcode, user_id),
            )
            if cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product with barcode '{data.barcode}' already exists."
                )

        query = """
        INSERT INTO products (
            user_id, barcode, name, name_secondary, category, unit,
            cost_price, selling_price, current_stock, min_stock_level, is_active
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE);
        """
        cursor.execute(
            query,
            (
                user_id,
                data.barcode or None,
                data.name.strip(),
                data.name_secondary.strip() if data.name_secondary else None,
                data.category.strip() or "General",
                data.unit.strip() or "pcs",
                float(data.cost_price),
                float(data.selling_price),
                float(data.current_stock),
                float(data.min_stock_level),
            )
        )
        new_id = cursor.lastrowid
        
        # Log initial stock movement if starting stock > 0
        if data.current_stock > Decimal("0"):
            cursor.execute(
                """
                INSERT INTO stock_movements (
                    user_id, product_id, change_type, quantity_change, quantity_after, notes
                ) VALUES (%s, %s, 'PURCHASE', %s, %s, 'Initial opening stock');
                """,
                (user_id, new_id, float(data.current_stock), float(data.current_stock))
            )

    return get_product_by_id(user_id, new_id)


def get_products(
    user_id: int,
    search: Optional[str] = None,
    category: Optional[str] = None,
    low_stock_only: bool = False,
    include_inactive: bool = False,
    limit: int = 200,
    offset: int = 0
) -> List[Dict[str, Any]]:
    """
    Lists products belonging to the authenticated user with flexible search,
    category filtering, and low-stock alerts.
    """
    query = """
    SELECT 
        id, barcode, name, name_secondary, category, unit,
        cost_price, selling_price, current_stock, min_stock_level,
        is_active, created_at, updated_at,
        (current_stock <= min_stock_level) AS is_low_stock
    FROM products
    WHERE user_id = %s
    """
    params = [user_id]

    if not include_inactive:
        query += " AND is_active = TRUE"

    if category:
        query += " AND category = %s"
        params.append(category)

    if low_stock_only:
        query += " AND current_stock <= min_stock_level"

    if search:
        search_pattern = f"%{search.strip()}%"
        query += " AND (name LIKE %s OR name_secondary LIKE %s OR barcode LIKE %s)"
        params.extend([search_pattern, search_pattern, search_pattern])

    query += " ORDER BY name ASC LIMIT %s OFFSET %s;"
    params.extend([limit, offset])

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, tuple(params))
        products = cursor.fetchall()
        for p in products:
            p["is_low_stock"] = bool(p["is_low_stock"])
            p["is_active"] = bool(p["is_active"])
        return products


def get_product_by_id(user_id: int, product_id: int) -> Dict[str, Any]:
    """
    Retrieves a single product by its database ID, scoped to the authenticated user.
    """
    query = """
    SELECT 
        id, barcode, name, name_secondary, category, unit,
        cost_price, selling_price, current_stock, min_stock_level,
        is_active, created_at, updated_at,
        (current_stock <= min_stock_level) AS is_low_stock
    FROM products
    WHERE id = %s AND user_id = %s;
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, (product_id, user_id))
        product = cursor.fetchone()
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product with ID {product_id} not found."
            )
        product["is_low_stock"] = bool(product["is_low_stock"])
        product["is_active"] = bool(product["is_active"])
        return product


def get_product_by_barcode(user_id: int, barcode: str) -> Optional[Dict[str, Any]]:
    """
    Looks up a product by its barcode for the authenticated user.
    """
    query = """
    SELECT 
        id, barcode, name, name_secondary, category, unit,
        cost_price, selling_price, current_stock, min_stock_level,
        is_active, created_at, updated_at,
        (current_stock <= min_stock_level) AS is_low_stock
    FROM products
    WHERE barcode = %s AND user_id = %s AND is_active = TRUE;
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(query, (barcode.strip(), user_id))
        product = cursor.fetchone()
        if product:
            product["is_low_stock"] = bool(product["is_low_stock"])
            product["is_active"] = bool(product["is_active"])
        return product


def update_product(user_id: int, product_id: int, data: ProductUpdate) -> Dict[str, Any]:
    """
    Updates existing product properties safely for the authenticated owner.
    """
    # Verify product exists and belongs to user
    existing = get_product_by_id(user_id, product_id)

    updates = []
    params = []

    if data.name is not None:
        updates.append("name = %s")
        params.append(data.name.strip())
    if data.name_secondary is not None:
        updates.append("name_secondary = %s")
        params.append(data.name_secondary.strip() if data.name_secondary else None)
    if data.barcode is not None:
        updates.append("barcode = %s")
        params.append(data.barcode.strip() if data.barcode else None)
    if data.category is not None:
        updates.append("category = %s")
        params.append(data.category.strip())
    if data.unit is not None:
        updates.append("unit = %s")
        params.append(data.unit.strip())
    if data.cost_price is not None:
        updates.append("cost_price = %s")
        params.append(float(data.cost_price))
    if data.selling_price is not None:
        updates.append("selling_price = %s")
        params.append(float(data.selling_price))
    if data.min_stock_level is not None:
        updates.append("min_stock_level = %s")
        params.append(float(data.min_stock_level))
    if data.is_active is not None:
        updates.append("is_active = %s")
        params.append(bool(data.is_active))

    if updates:
        query = f"UPDATE products SET {', '.join(updates)} WHERE id = %s AND user_id = %s;"
        params.extend([product_id, user_id])
        with get_db_cursor() as cursor:
            cursor.execute(query, tuple(params))

    # If current_stock was explicitly adjusted through update
    if data.current_stock is not None:
        diff = Decimal(str(data.current_stock)) - Decimal(str(existing["current_stock"]))
        if diff != Decimal("0"):
            adjust_stock(
                user_id,
                product_id,
                StockAdjustment(
                    quantity_change=diff,
                    change_type="ADJUSTMENT",
                    notes="Direct inventory edit"
                )
            )

    return get_product_by_id(user_id, product_id)


def adjust_stock(user_id: int, product_id: int, adjustment: StockAdjustment) -> Dict[str, Any]:
    """
    Adjusts stock level and records an audit movement in stock_movements atomically,
    enforcing user ownership.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            # Lock the product row for update (scoped to owner)
            cursor.execute(
                "SELECT current_stock FROM products WHERE id = %s AND user_id = %s FOR UPDATE;",
                (product_id, user_id),
            )
            row = cursor.fetchone()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Product with ID {product_id} not found."
                )

            current_stock = Decimal(str(row["current_stock"]))
            new_stock = current_stock + Decimal(str(adjustment.quantity_change))

            if new_stock < Decimal("0"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot reduce stock below zero. Current stock is {current_stock}."
                )

            # Update stock in products table
            cursor.execute(
                "UPDATE products SET current_stock = %s WHERE id = %s AND user_id = %s;",
                (float(new_stock), product_id, user_id)
            )

            # Record stock movement
            cursor.execute(
                """
                INSERT INTO stock_movements (
                    user_id, product_id, change_type, quantity_change, quantity_after, notes
                ) VALUES (%s, %s, %s, %s, %s, %s);
                """,
                (
                    user_id,
                    product_id,
                    adjustment.change_type,
                    float(adjustment.quantity_change),
                    float(new_stock),
                    adjustment.notes or "Stock adjustment"
                )
            )

            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    return get_product_by_id(user_id, product_id)


def delete_product(user_id: int, product_id: int) -> Dict[str, Any]:
    """
    Safely soft-deletes a product owned by the authenticated user.
    """
    get_product_by_id(user_id, product_id)  # verify existence & ownership
    with get_db_cursor() as cursor:
        cursor.execute("UPDATE products SET is_active = FALSE WHERE id = %s AND user_id = %s;", (product_id, user_id))
    return {"success": True, "message": f"Product {product_id} deactivated safely."}


def get_categories(user_id: int) -> List[str]:
    """
    Retrieves distinct categories of active products for the authenticated user.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT DISTINCT category FROM products WHERE user_id = %s AND is_active = TRUE ORDER BY category ASC;",
            (user_id,),
        )
        rows = cursor.fetchall()
        return [row["category"] for row in rows if row["category"]]
