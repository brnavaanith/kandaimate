"""
KadaiMate - Business Analytics & Reports API Routes
Calculates real-time Kirana metrics: daily sales, estimated profits,
weekly revenue vs expenses, low-stock alerts, and fast-moving products.
"""

from typing import Dict, Any, List
import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends
from backend.database import get_db_cursor
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reports"])


@router.get("/overview")
def get_dashboard_overview(current_user: dict = Depends(get_current_user)) -> Dict[str, Any]:
    """
    Aggregates high-level metrics for the authenticated user's SaaS dashboard:
    - Today's sales count and total revenue
    - Today's expenses
    - Estimated gross profit (Revenue - Cost of Goods Sold)
    - Total active products count
    - Low-stock count
    - Total outstanding Udhar (credit)
    """
    user_id = current_user["user_id"]
    today = datetime.date.today()

    with get_db_cursor(dictionary=True) as cursor:
        # Today's sales
        cursor.execute(
            """
            SELECT 
                COUNT(*) as today_orders,
                COALESCE(SUM(total_amount), 0.00) as today_revenue
            FROM sales
            WHERE user_id = %s AND DATE(created_at) = %s;
            """,
            (user_id, today)
        )
        sales_row = cursor.fetchone() or {"today_orders": 0, "today_revenue": 0.0}

        # Today's expenses
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0.00) as today_expenses FROM expenses WHERE user_id = %s AND expense_date = %s;",
            (user_id, today)
        )
        exp_row = cursor.fetchone() or {"today_expenses": 0.0}

        # Cost of goods sold (COGS) for today
        cursor.execute(
            """
            SELECT COALESCE(SUM(si.quantity * p.cost_price), 0.00) as today_cogs
            FROM sale_items si
            JOIN sales s ON si.sale_id = s.id
            LEFT JOIN products p ON si.product_id = p.id
            WHERE s.user_id = %s AND DATE(s.created_at) = %s;
            """,
            (user_id, today)
        )
        cogs_row = cursor.fetchone() or {"today_cogs": 0.0}

        # Products count and low stock count
        cursor.execute(
            """
            SELECT 
                COUNT(*) as total_products,
                SUM(CASE WHEN current_stock <= min_stock_level THEN 1 ELSE 0 END) as low_stock_count
            FROM products
            WHERE user_id = %s AND is_active = TRUE;
            """,
            (user_id,)
        )
        prod_row = cursor.fetchone() or {"total_products": 0, "low_stock_count": 0}

        # Outstanding customer Udhar
        cursor.execute(
            "SELECT COALESCE(SUM(current_balance), 0.00) as total_udhar FROM customers WHERE user_id = %s AND is_active = TRUE AND current_balance > 0;",
            (user_id,)
        )
        udhar_row = cursor.fetchone() or {"total_udhar": 0.0}

        rev = Decimal(str(sales_row["today_revenue"]))
        cogs = Decimal(str(cogs_row["today_cogs"]))
        exp = Decimal(str(exp_row["today_expenses"]))
        est_profit = (rev - cogs - exp).quantize(Decimal("0.01"))

        return {
            "date": today.isoformat(),
            "today_orders": int(sales_row["today_orders"]),
            "today_revenue": float(rev),
            "today_expenses": float(exp),
            "today_cogs": float(cogs),
            "estimated_profit": float(est_profit),
            "total_products": int(prod_row["total_products"] or 0),
            "low_stock_count": int(prod_row["low_stock_count"] or 0),
            "total_outstanding_udhar": float(udhar_row["total_udhar"]),
        }


@router.get("/weekly")
def get_weekly_trend(current_user: dict = Depends(get_current_user)) -> List[Dict[str, Any]]:
    """
    Returns day-by-day sales and expenses for the last 7 days for the authenticated user.
    """
    user_id = current_user["user_id"]
    today = datetime.date.today()
    start_date = today - datetime.timedelta(days=6)

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT 
                DATE(created_at) as sale_day,
                COUNT(*) as order_count,
                COALESCE(SUM(total_amount), 0.00) as revenue
            FROM sales
            WHERE user_id = %s AND DATE(created_at) BETWEEN %s AND %s
            GROUP BY DATE(created_at);
            """,
            (user_id, start_date, today)
        )
        sales_data = {r["sale_day"].isoformat(): r for r in cursor.fetchall()}

        cursor.execute(
            """
            SELECT 
                expense_date as exp_day,
                COALESCE(SUM(amount), 0.00) as total_expense
            FROM expenses
            WHERE user_id = %s AND expense_date BETWEEN %s AND %s
            GROUP BY expense_date;
            """,
            (user_id, start_date, today)
        )
        exp_data = {r["exp_day"].isoformat(): float(r["total_expense"]) for r in cursor.fetchall()}

    timeline = []
    for day_offset in range(7):
        current_day = start_date + datetime.timedelta(days=day_offset)
        iso_str = current_day.isoformat()
        day_sales = sales_data.get(iso_str, {})
        rev = float(day_sales.get("revenue", 0.0))
        orders = int(day_sales.get("order_count", 0))
        expenses = exp_data.get(iso_str, 0.0)
        timeline.append({
            "date": iso_str,
            "day_name": current_day.strftime("%a"),
            "revenue": rev,
            "orders": orders,
            "expenses": expenses,
            "net": rev - expenses
        })

    return timeline


@router.get("/top-selling")
def get_top_selling_items(
    limit: int = 5,
    current_user: dict = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """
    Returns top fast-moving products by quantity sold and total revenue for the authenticated user.
    """
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT 
                product_name,
                unit,
                SUM(quantity) as total_quantity_sold,
                SUM(subtotal) as total_sales_value,
                COUNT(DISTINCT sale_id) as order_appearances
            FROM sale_items
            WHERE user_id = %s
            GROUP BY product_name, unit
            ORDER BY total_quantity_sold DESC
            LIMIT %s;
            """,
            (current_user["user_id"], limit)
        )
        return cursor.fetchall()
