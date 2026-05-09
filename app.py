from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3

app = Flask(__name__)
app.secret_key = "expense_tracker_secret_key"


# =========================
# DATABASE CONNECTION
# =========================
def get_db():
    return sqlite3.connect("expense.db")


# =========================
# INIT DATABASE
# =========================
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # USERS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            password TEXT
        )
    """)

    # EXPENSE TABLE (WITH DATE = CALENDAR)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL,
            category TEXT,
            user_id INTEGER,
            date TEXT
        )
    """)

    conn.commit()
    conn.close()


init_db()


# =========================
# LOGIN
# =========================
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, password)
        )
        user = cursor.fetchone()
        conn.close()

        if user:
            session['user_id'] = user[0]
            return redirect('/home')
        else:
            return "❌ Invalid credentials"

    return render_template("login.html")


# =========================
# REGISTER
# =========================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            (username, password)
        )

        conn.commit()
        conn.close()

        return redirect('/')

    return render_template("register.html")


# =========================
# HOME PAGE
# =========================
@app.route('/home')
def home():
    if 'user_id' not in session:
        return redirect('/')
    return render_template("index.html")


# =========================
# ADD EXPENSE (CALENDAR SUPPORT)
# =========================
@app.route('/add', methods=['POST'])
def add_expense():
    if 'user_id' not in session:
        return redirect('/')

    amount = request.form.get('amount')
    category = request.form.get('category')
    date = request.form.get('date')
    user_id = session['user_id']

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO expenses (amount, category, user_id, date)
        VALUES (?, ?, ?, ?)
    """, (amount, category, user_id, date))

    conn.commit()
    conn.close()

    return redirect('/dashboard')


# =========================
# DASHBOARD (FIXED + CLEAN OUTPUT)
# =========================
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/')

    user_id = session['user_id']

    conn = get_db()
    cursor = conn.cursor()

    # ALL EXPENSES
    cursor.execute("""
        SELECT id, amount, category, date
        FROM expenses
        WHERE user_id=?
        ORDER BY date DESC
    """, (user_id,))
    expenses = cursor.fetchall()

    # SUMMARY (FOR ANALYTICS)
    cursor.execute("""
        SELECT category, SUM(amount)
        FROM expenses
        WHERE user_id=?
        GROUP BY category
    """, (user_id,))
    summary = cursor.fetchall()

    conn.close()

    categories = [row[0] for row in summary]
    amounts = [row[1] for row in summary]

    return render_template(
        "dashboard.html",
        expenses=expenses,
        categories=categories,
        amounts=amounts
    )


# =========================
# DELETE EXPENSE
# =========================
@app.route('/delete/<int:id>')
def delete(id):
    if 'user_id' not in session:
        return redirect('/')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM expenses WHERE id=?", (id,))

    conn.commit()
    conn.close()

    return redirect('/dashboard')


# =========================
# MONTHLY STATEMENT
# =========================
@app.route('/statement', methods=['GET', 'POST'])
def statement():
    if 'user_id' not in session:
        return redirect('/')

    user_id = session['user_id']

    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')

    conn = get_db()
    cursor = conn.cursor()

    if start_date and end_date:
        cursor.execute("""
            SELECT category, SUM(amount)
            FROM expenses
            WHERE user_id=? AND date BETWEEN ? AND ?
            GROUP BY category
        """, (user_id, start_date, end_date))
    else:
        cursor.execute("""
            SELECT category, SUM(amount)
            FROM expenses
            WHERE user_id=?
            GROUP BY category
        """, (user_id,))

    data = cursor.fetchall()
    conn.close()

    return render_template("statement.html", data=data)

# =========================
# AI CHATBOT (RULE BASED)
# =========================
@app.route('/chat', methods=['POST'])
def chat():
    msg = request.form.get('message').lower()
    user_id = session.get('user_id')

    conn = get_db()
    cursor = conn.cursor()

    # Total spending
    cursor.execute("""
        SELECT SUM(amount) FROM expenses WHERE user_id=?
    """, (user_id,))
    total = cursor.fetchone()[0] or 0

    # Category-wise spending
    cursor.execute("""
        SELECT category, SUM(amount)
        FROM expenses
        WHERE user_id=?
        GROUP BY category
    """, (user_id,))
    data = cursor.fetchall()

    conn.close()

    # Convert to dictionary
    category_map = {}
    for c, amt in data:
        category_map[c] = amt

    # ---------------- SMART AI LOGIC ----------------

    if "total" in msg or "spend" in msg:
        reply = f"💰 Your total spending is ₹{total}."

    elif "category" in msg or "breakdown" in msg:
        reply = "📊 Your spending breakdown:\n"
        for c, amt in category_map.items():
            reply += f"{c}: ₹{amt}\n"

    elif "save" in msg:
        highest = max(category_map, key=category_map.get) if category_map else "None"
        reply = f"💡 You spend most on {highest}. Try reducing it to save money."

    elif "overspend" in msg:
        if total > 5000:
            reply = "⚠️ High spending detected. Reduce unnecessary expenses."
        else:
            reply = "✅ Your spending is under control."

    elif "food" in msg:
        food = category_map.get("Food", 0)
        reply = f"🍔 You spent ₹{food} on food. Cooking at home can save money."

    elif "predict" in msg:
        avg = total / 30 if total > 0 else 0
        reply = f"📈 Estimated daily spending: ₹{round(avg,2)}. Monthly trend: ₹{total}"

    else:
        reply = "🤖 Ask me: total, breakdown, save, overspend, predict"

    return jsonify({"reply": reply})
# =========================
# LOGOUT
# =========================
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


# =========================
# RUN APP (STABLE FIX)
# =========================
if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)