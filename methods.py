"""Database connection and business logic (no HTTP)."""
import os
from pathlib import Path

import psycopg2

from schemas import BudgetCreate, BudgetUpdate, TransactionUpdate


def get_db_connection():
    password = os.getenv("PGPASSWORD")
    if not password or password == "your_password_here":
        raise ValueError(
            "PGPASSWORD is not set. Edit the .env file in the project root and set "
            "PGPASSWORD to your PostgreSQL password."
        )
    return psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        user=os.getenv("PGUSER", "postgres"),
        password=password,
        database=os.getenv("PGDATABASE", "finvisor"),
    )


def _strip_sql_comments(segment: str) -> str:
    """Remove lines that are only comments, so CREATE TABLE isn't skipped."""
    lines = [
        line
        for line in segment.splitlines()
        if line.strip() and not line.strip().startswith("--")
    ]
    return "\n".join(lines).strip()


def run_schema():
    """Run schema.sql to create tables if they don't exist."""
    schema_path = Path(__file__).parent / "schema.sql"
    sql = schema_path.read_text()
    statements = [_strip_sql_comments(s) for s in sql.split(";")]
    statements = [s for s in statements if s]
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            for statement in statements:
                cur.execute(statement)
        conn.commit()
    finally:
        conn.close()


def log_transaction(amount, category, merchant: str, date: str) -> None:
    """Insert one transaction. Caller provides date (e.g. YYYY-MM-DD)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO transactions (date, merchant, amount, category) VALUES (%s, %s, %s, %s)",
                (date, merchant, amount, category),
            )
        conn.commit()
    finally:
        conn.close()


def list_transactions(
    category: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    """Return transactions as list of dicts; optional filter by category and date range (YYYY-MM-DD)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            query = "SELECT id, date, merchant, amount, category FROM transactions WHERE 1=1"
            args = []
            if category:
                query += " AND category = %s"
                args.append(category)
            if date_from:
                query += " AND date >= %s"
                args.append(date_from)
            if date_to:
                query += " AND date <= %s"
                args.append(date_to)
            query += " ORDER BY id"
            if args:
                cur.execute(query, tuple(args))
            else:
                cur.execute(query)
            rows = cur.fetchall()
        return [
            {
                "id": r[0],
                "date": str(r[1]),
                "merchant": r[2],
                "amount": float(r[3]),
                "category": r[4],
            }
            for r in rows
        ]
    finally:
        conn.close()


def delete_transaction(transaction_id: int) -> int:
    """Delete a transaction by id. Returns number of rows deleted (0 or 1)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM transactions WHERE id = %s", (transaction_id,))
            rowcount = cur.rowcount
        conn.commit()
        return rowcount
    finally:
        conn.close()


def update_transaction(transaction_id: int, body: TransactionUpdate) -> int:
    """
    Update a transaction by id. Only updates fields set on body.
    Returns number of rows updated (0 or 1). Caller can use 0 to return 404.
    """
    updates = []
    args = []
    if body.amount is not None:
        updates.append("amount = %s")
        args.append(body.amount)
    if body.category is not None:
        updates.append("category = %s")
        args.append(body.category)
    if body.merchant is not None:
        updates.append("merchant = %s")
        args.append(body.merchant)
    if body.date is not None:
        updates.append("date = %s")
        args.append(body.date)
    if not updates:
        raise ValueError("Provide at least one field to update")
    args.append(transaction_id)
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE transactions SET {', '.join(updates)} WHERE id = %s",
                tuple(args),
            )
            rowcount = cur.rowcount
        conn.commit()
        return rowcount
    finally:
        conn.close()


def get_budget_status(category: str) -> dict:
    """
    Return spent, limit, and remaining for a category.
    Raises ValueError if no budget row exists for the category.
    """
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE category = %s",
                (category,),
            )
            spent = float(cur.fetchone()[0])
            cur.execute(
                "SELECT budget_limit FROM budget WHERE category = %s",
                (category,),
            )
            row = cur.fetchone()
        if row is None:
            raise ValueError(f"No budget defined for category: {category!r}")
        limit_amt = float(row[0])
        return {
            "spent": spent,
            "limit": limit_amt,
            "remaining": limit_amt - spent,
        }
    finally:
        conn.close()


def list_budgets() -> list[dict]:
    """Return all budgets as list of dicts with id, category, budget_limit."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, category, budget_limit FROM budget ORDER BY category")
            rows = cur.fetchall()
        return [
            {"id": r[0], "category": r[1], "budget_limit": float(r[2])}
            for r in rows
        ]
    finally:
        conn.close()


def get_budget(category: str) -> dict | None:
    """Return one budget by category, or None if not found."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, category, budget_limit FROM budget WHERE category = %s",
                (category,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return {"id": row[0], "category": row[1], "budget_limit": float(row[2])}
    finally:
        conn.close()


def create_budget(body: BudgetCreate) -> None:
    """Create a budget for a category. Raises ValueError if category already exists."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO budget (category, budget_limit) VALUES (%s, %s)",
                (body.category, body.budget_limit),
            )
        conn.commit()
    finally:
        conn.close()


def update_budget(category: str, body: BudgetUpdate) -> int:
    """Update budget_limit for a category. Returns number of rows updated (0 or 1)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE budget SET budget_limit = %s WHERE category = %s",
                (body.budget_limit, category),
            )
            rowcount = cur.rowcount
        conn.commit()
        return rowcount
    finally:
        conn.close()


def delete_budget(category: str) -> int:
    """Delete a budget by category. Returns number of rows deleted (0 or 1)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM budget WHERE category = %s", (category,))
            rowcount = cur.rowcount
        conn.commit()
        return rowcount
    finally:
        conn.close()


def get_all_budget_statuses() -> list[dict]:
    """Return spent, limit, remaining for every category that has a budget."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT b.category, b.budget_limit,
                       COALESCE(SUM(t.amount), 0) AS spent
                FROM budget b
                LEFT JOIN transactions t ON t.category = b.category
                GROUP BY b.category, b.budget_limit
                ORDER BY b.category
                """
            )
            rows = cur.fetchall()
        return [
            {
                "category": r[0],
                "limit": float(r[1]),
                "spent": float(r[2]),
                "remaining": float(r[1]) - float(r[2]),
            }
            for r in rows
        ]
    finally:
        conn.close()


def get_spending_summary(date_from: str, date_to: str) -> dict:
    """Return total and by_category for the date range (YYYY-MM-DD)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT category, SUM(amount) FROM transactions
                WHERE date >= %s AND date <= %s
                GROUP BY category
                """,
                (date_from, date_to),
            )
            rows = cur.fetchall()
        by_category = {r[0]: float(r[1]) for r in rows}
        total = sum(by_category.values())
        return {"total": total, "by_category": by_category}
    finally:
        conn.close()


def write_monthly_snapshots(month_yyyy_mm: str) -> None:
    """Compute category totals for the given month (YYYY-MM) and upsert into monthly_snapshot."""
    # First day of month as DATE
    month_date = f"{month_yyyy_mm}-01"
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT category, SUM(amount) FROM transactions
                WHERE date >= %s::date AND date < (%s::date + INTERVAL '1 month')
                GROUP BY category
                """,
                (month_date, month_date),
            )
            rows = cur.fetchall()
        # Upsert: PostgreSQL uses ON CONFLICT
        conn2 = get_db_connection()
        try:
            with conn2.cursor() as cur:
                for category, total_spent in rows:
                    cur.execute(
                        """
                        INSERT INTO monthly_snapshot (month, category, total_spent)
                        VALUES (%s::date, %s, %s)
                        ON CONFLICT (month, category) DO UPDATE SET total_spent = EXCLUDED.total_spent
                        """,
                        (month_date, category, float(total_spent)),
                    )
            conn2.commit()
        finally:
            conn2.close()
    finally:
        conn.close()


def get_monthly_snapshots(month_yyyy_mm: str | None = None) -> list[dict]:
    """If month given (YYYY-MM), return that month's snapshots; else return last 3 months."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            if month_yyyy_mm:
                month_date = f"{month_yyyy_mm}-01"
                cur.execute(
                    "SELECT month, category, total_spent FROM monthly_snapshot WHERE month = %s::date ORDER BY category",
                    (month_date,),
                )
            else:
                cur.execute(
                    """
                    SELECT month, category, total_spent FROM monthly_snapshot
                    WHERE month >= (DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '3 months')::date
                    ORDER BY month DESC, category
                    """
                )
            rows = cur.fetchall()
        return [
            {"month": str(r[0]), "category": r[1], "total_spent": float(r[2])}
            for r in rows
        ]
    finally:
        conn.close()
