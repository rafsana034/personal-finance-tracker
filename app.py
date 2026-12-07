import csv
import io
import sqlite3
from datetime import date
from pathlib import Path

import streamlit as st

# =====================================================
# APPLICATION SETTINGS
# =====================================================

st.set_page_config(
    page_title="Personal Finance Tracker",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "finance.db"

BLUE = "#3498DB"
GREEN = "#2ECC71"
RED = "#E74C3C"


# =====================================================
# DATABASE
# =====================================================

def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                transaction_type TEXT NOT NULL
                    CHECK(transaction_type IN ('Income', 'Expense')),
                category TEXT,
                transaction_date TEXT NOT NULL
            )
        """)
        connection.commit()


def fetch_all(query, parameters=()):
    with get_connection() as connection:
        return connection.execute(query, parameters).fetchall()


def fetch_one(query, parameters=()):
    with get_connection() as connection:
        row = connection.execute(query, parameters).fetchone()
        return row[0] if row else 0


def get_month_totals(month):
    income = fetch_one("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'Income'
          AND substr(transaction_date, 1, 7) = ?
    """, (month,))

    expenses = fetch_one("""
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE transaction_type = 'Expense'
          AND substr(transaction_date, 1, 7) = ?
    """, (month,))

    return income, expenses


def format_krw(amount):
    return f"₩{amount:,.0f}"


initialize_database()


# =====================================================
# PAGE STYLE
# =====================================================

st.markdown("""
<style>
    .main-title {
        font-size: 2.35rem;
        font-weight: 800;
        text-align: center;
        margin: 0.3rem 0 1.5rem 0;
    }
    div[data-testid="stMetric"] {
        background: #2B2B2B;
        border: 1px solid #3A3A3A;
        padding: 16px;
        border-radius: 14px;
    }
    div[data-testid="stForm"] {
        border: 1px solid #444;
        border-radius: 12px;
        padding: 18px;
    }
</style>
""", unsafe_allow_html=True)


# =====================================================
# HEADER AND SUMMARY
# =====================================================

st.markdown(
    '<div class="main-title">💰 Personal Finance Dashboard</div>',
    unsafe_allow_html=True,
)

total_income = fetch_one("""
    SELECT COALESCE(SUM(amount), 0)
    FROM transactions WHERE transaction_type = 'Income'
""")
total_expenses = fetch_one("""
    SELECT COALESCE(SUM(amount), 0)
    FROM transactions WHERE transaction_type = 'Expense'
""")
total_balance = total_income - total_expenses

col1, col2, col3 = st.columns(3)
col1.metric("Total Balance", format_krw(total_balance))
col2.metric("Total Income", format_krw(total_income))
col3.metric("Total Expenses", format_krw(total_expenses))

current_month = date.today().strftime("%Y-%m")
monthly_income, monthly_expenses = get_month_totals(current_month)

st.subheader(f"This Month — {date.today():%B %Y}")
m1, m2, m3 = st.columns(3)
m1.metric("Monthly Income", format_krw(monthly_income))
m2.metric("Monthly Expenses", format_krw(monthly_expenses))
m3.metric("Monthly Net", format_krw(monthly_income - monthly_expenses))


# =====================================================
# ADD TRANSACTION
# =====================================================

st.sidebar.title("➕ Add Transaction")

with st.sidebar.form("add_transaction_form", clear_on_submit=True):
    description = st.text_input(
        "Description", placeholder="e.g. Monthly salary"
    )
    amount = st.number_input(
        "Amount (KRW)", min_value=0.0, value=0.0,
        step=1000.0, format="%.0f"
    )
    transaction_type = st.selectbox(
        "Transaction Type", ["Expense", "Income"]
    )
    category = st.text_input(
        "Category", placeholder="Food, Salary, Transport..."
    )
    transaction_date = st.date_input(
        "Transaction Date", value=date.today()
    )

    submitted = st.form_submit_button(
        "Save Transaction", use_container_width=True, type="primary"
    )

    if submitted:
        if not description.strip():
            st.sidebar.error("Please enter a description.")
        elif amount <= 0:
            st.sidebar.error("Enter an amount greater than zero.")
        else:
            try:
                with get_connection() as connection:
                    connection.execute("""
                        INSERT INTO transactions
                        (description, amount, transaction_type,
                         category, transaction_date)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        description.strip(),
                        float(amount),
                        transaction_type,
                        category.strip(),
                        transaction_date.isoformat(),
                    ))
                    connection.commit()
                st.sidebar.success("Transaction saved successfully!")
                st.rerun()
            except sqlite3.Error as error:
                st.sidebar.error(f"Database error: {error}")


# =====================================================
# TRANSACTION FILTERS
# =====================================================

st.divider()
st.header("Transactions")

month_rows = fetch_all("""
    SELECT DISTINCT substr(transaction_date, 1, 7) AS month
    FROM transactions
    ORDER BY month DESC
""")
month_options = ["All Months"] + [row["month"] for row in month_rows]

f1, f2, f3 = st.columns([2, 1, 1])
with f1:
    search_text = st.text_input(
        "Search", placeholder="Search description or category..."
    )
with f2:
    selected_type = st.selectbox(
        "Transaction Type", ["All Types", "Income", "Expense"]
    )
with f3:
    selected_month = st.selectbox("Month", month_options)

query = """
    SELECT id, description, amount, transaction_type,
           category, transaction_date
    FROM transactions
    WHERE 1 = 1
"""
parameters = []

if selected_type in ("Income", "Expense"):
    query += " AND transaction_type = ?"
    parameters.append(selected_type)

if selected_month != "All Months":
    query += " AND substr(transaction_date, 1, 7) = ?"
    parameters.append(selected_month)

if search_text.strip():
    query += " AND (description LIKE ? OR category LIKE ?)"
    term = f"%{search_text.strip()}%"
    parameters.extend([term, term])

query += " ORDER BY transaction_date DESC, id DESC"
records = fetch_all(query, parameters)

st.caption(f"Showing {len(records)} transaction(s)")

if not records:
    st.info("No matching transactions. Add a transaction or change your filters.")
else:
    for record in records:
        with st.container(border=True):
            info_col, amount_col, delete_col = st.columns([5, 2, 1])

            with info_col:
                st.markdown(f"**{record['description']}**")
                st.caption(
                    f"{record['category'] or 'Uncategorized'}"
                    f"  |  {record['transaction_date']}"
                )

            with amount_col:
                sign = "+" if record["transaction_type"] == "Income" else "−"
                st.markdown(f"**{sign} {format_krw(record['amount'])}**")

            with delete_col:
                if st.button(
                    "Delete",
                    key=f"delete_{record['id']}",
                    use_container_width=True,
                ):
                    st.session_state["delete_transaction_id"] = record["id"]

        if st.session_state.get("delete_transaction_id") == record["id"]:
            st.warning(f"Delete '{record['description']}'?")
            yes_col, no_col, _ = st.columns([1, 1, 4])
            with yes_col:
                if st.button("Confirm", key=f"confirm_{record['id']}"):
                    with get_connection() as connection:
                        connection.execute(
                            "DELETE FROM transactions WHERE id = ?",
                            (record["id"],),
                        )
                        connection.commit()
                    del st.session_state["delete_transaction_id"]
                    st.success("Transaction deleted.")
                    st.rerun()
            with no_col:
                if st.button("Cancel", key=f"cancel_{record['id']}"):
                    del st.session_state["delete_transaction_id"]
                    st.rerun()


# =====================================================
# CSV EXPORT
# =====================================================

st.divider()
st.subheader("Export Transactions")

all_records = fetch_all("""
    SELECT id, description, amount, transaction_type,
           category, transaction_date
    FROM transactions
    ORDER BY transaction_date DESC, id DESC
""")

if all_records:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Description", "Amount (KRW)",
        "Type", "Category", "Date"
    ])
    for record in all_records:
        writer.writerow([
            record["id"], record["description"], record["amount"],
            record["transaction_type"], record["category"],
            record["transaction_date"],
        ])

    st.download_button(
        "⬇️ Export CSV",
        data=output.getvalue().encode("utf-8-sig"),
        file_name="finance_transactions.csv",
        mime="text/csv",
        type="primary",
    )
else:
    st.caption("Add a transaction before exporting.")


# =====================================================
# FINANCIAL ANALYTICS
# =====================================================

st.divider()
st.header("📊 Financial Analytics")

a1, a2, a3 = st.columns(3)
a1.metric("Total Income", format_krw(total_income))
a2.metric("Total Expenses", format_krw(total_expenses))
a3.metric("Net Balance", format_krw(total_balance))

expense_categories = fetch_all("""
    SELECT COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS category,
           SUM(amount) AS total
    FROM transactions
    WHERE transaction_type = 'Expense'
    GROUP BY COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized')
    ORDER BY total DESC
""")

monthly_data = fetch_all("""
    SELECT substr(transaction_date, 1, 7) AS month,
           SUM(CASE WHEN transaction_type = 'Income'
                    THEN amount ELSE 0 END) AS income,
           SUM(CASE WHEN transaction_type = 'Expense'
                    THEN amount ELSE 0 END) AS expenses
    FROM transactions
    GROUP BY substr(transaction_date, 1, 7)
    ORDER BY month
""")

chart_left, chart_right = st.columns(2)

with chart_left:
    st.subheader("Expense Breakdown")
    if expense_categories:
        pie_values = [
            {"category": row["category"], "amount": row["total"]}
            for row in expense_categories
        ]
        pie_spec = {
            "data": {"values": pie_values},
            "mark": {"type": "arc", "innerRadius": 35},
            "encoding": {
                "theta": {"field": "amount", "type": "quantitative"},
                "color": {
                    "field": "category",
                    "type": "nominal",
                    "legend": {"title": "Category"},
                },
                "tooltip": [
                    {"field": "category", "type": "nominal"},
                    {
                        "field": "amount", "type": "quantitative",
                        "format": ",.0f", "title": "Amount (KRW)"
                    },
                ],
            },
            "view": {"stroke": None},
        }
        st.vega_lite_chart(pie_spec, use_container_width=True)
    else:
        st.info("No expense data available for the pie chart.")

with chart_right:
    st.subheader("Income vs Expenses")
    comparison_data = [
        {"type": "Income", "amount": total_income},
        {"type": "Expenses", "amount": total_expenses},
    ]
    comparison_spec = {
        "data": {"values": comparison_data},
        "mark": {
            "type": "bar",
            "cornerRadiusTopLeft": 5,
            "cornerRadiusTopRight": 5,
        },
        "encoding": {
            "x": {
                "field": "type", "type": "nominal",
                "axis": {"title": None, "labelAngle": 0}
            },
            "y": {
                "field": "amount", "type": "quantitative",
                "axis": {"title": "Amount (KRW)", "format": "~s"}
            },
            "color": {
                "field": "type", "type": "nominal",
                "scale": {
                    "domain": ["Income", "Expenses"],
                    "range": [GREEN, RED],
                },
                "legend": None,
            },
            "tooltip": [
                {"field": "type", "type": "nominal"},
                {
                    "field": "amount", "type": "quantitative",
                    "format": ",.0f", "title": "Amount (KRW)"
                },
            ],
        },
        "view": {"stroke": None},
    }
    st.vega_lite_chart(comparison_spec, use_container_width=True)

st.subheader("Monthly Income and Expenses")

if monthly_data:
    monthly_chart_data = []
    for row in monthly_data:
        monthly_chart_data.append({
            "month": row["month"], "type": "Income",
            "amount": row["income"],
        })
        monthly_chart_data.append({
            "month": row["month"], "type": "Expenses",
            "amount": row["expenses"],
        })

    monthly_spec = {
        "data": {"values": monthly_chart_data},
        "mark": {"type": "bar"},
        "encoding": {
            "x": {
                "field": "month", "type": "ordinal",
                "axis": {"title": "Month", "labelAngle": -30}
            },
            "xOffset": {"field": "type"},
            "y": {
                "field": "amount", "type": "quantitative",
                "axis": {"title": "Amount (KRW)", "format": "~s"}
            },
            "color": {
                "field": "type", "type": "nominal",
                "scale": {
                    "domain": ["Income", "Expenses"],
                    "range": [GREEN, RED],
                },
                "legend": {"title": None},
            },
            "tooltip": [
                {"field": "month", "type": "ordinal"},
                {"field": "type", "type": "nominal"},
                {
                    "field": "amount", "type": "quantitative",
                    "format": ",.0f", "title": "Amount (KRW)"
                },
            ],
        },
        "view": {"stroke": None},
    }
    st.vega_lite_chart(monthly_spec, use_container_width=True)
else:
    st.info("No monthly data available yet. Add transactions to see the chart.")


# =====================================================
# FOOTER
# =====================================================

st.divider()
st.caption(
    "Personal Finance Tracker | Data is stored in the SQLite database "
    "file finance.db."
)
