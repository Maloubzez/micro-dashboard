import os
import csv
import io
from contextlib import contextmanager
from datetime import datetime
from functools import wraps
from flask import (
    Flask, request, redirect, url_for, session,
    render_template_string, Response
)
import psycopg2
import psycopg2.extras

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

DATABASE_URL = os.environ.get("DATABASE_URL")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "admin")

CAT_VENTES = ["Revente Cartes Pokémon", "Création Vidéo / Réseaux", "Autre"]
CAT_DEPENSES = [
    "Achat lots / cartes",
    "Frais de port / Emballages",
    "Abonnements / Outils",
    "Matériel",
    "Autre",
]

@contextmanager
def get_conn():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    if not DATABASE_URL:
        return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS operations (
                    id SERIAL PRIMARY KEY,
                    type VARCHAR(20) NOT NULL,
                    category VARCHAR(100) NOT NULL,
                    date DATE NOT NULL,
                    description TEXT NOT NULL,
                    amount NUMERIC(10,2) NOT NULL,
                    notes TEXT DEFAULT ''
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key VARCHAR(50) PRIMARY KEY,
                    value NUMERIC(5,2) NOT NULL
                );
            """)
            cur.execute("""
                INSERT INTO settings (key, value) VALUES
                ('taux_vente', 12.30),
                ('taux_service', 21.10)
                ON CONFLICT (key) DO NOTHING;
            """)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

LOGIN_HTML = """
<!doctype html>
<html lang="fr" class="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Connexion - Micro-entreprise</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen flex items-center justify-center p-4">
  <form method="post" class="bg-slate-900 border border-slate-800 rounded-2xl p-6 w-full max-w-sm shadow-xl space-y-4">
    <h1 class="text-xl font-bold">Micro-entreprise</h1>
    <p class="text-sm text-slate-400">Entre ton mot de passe pour accéder au tableau de bord.</p>
    {% if error %}<p class="text-sm text-rose-400">{{ error }}</p>{% endif %}
    <input type="password" name="password" placeholder="Mot de passe" required autofocus
      class="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm focus:outline-none focus:border-indigo-500">
    <button type="submit"
      class="w-full rounded-lg bg-indigo-600 hover:bg-indigo-500 py-2 text-sm font-medium">
      Se connecter
    </button>
  </form>
</body>
</html>
"""

DASH_HTML = """
<!doctype html>
<html lang="fr" class="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Dashboard Micro-entreprise</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen p-4 md:p-8">
  <div class="max-w-6xl mx-auto space-y-6">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold">Tableau de bord Micro-entreprise</h1>
        <p class="text-sm text-slate-400">Suivi achats, ventes & estimation URSSAF</p>
      </div>
      <div class="flex items-center gap-2">
        <a href="{{ url_for('export_csv', year=year, month=month) }}"
           class="rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-2 text-sm">Exporter CSV</a>
        <a href="{{ url_for('logout') }}"
           class="rounded-lg bg-slate-800 hover:bg-rose-900/60 px-3 py-2 text-sm text-slate-300">Déconnexion</a>
      </div>
    </div>

    <!-- Filtres -->
    <form method="get" class="flex flex-wrap items-center gap-3 bg-slate-900 border border-slate-800 rounded-xl p-4">
      <label class="text-sm text-slate-400">Année :</label>
      <select name="year" onchange="this.form.submit()" class="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm">
        <option value="all" {% if year == 'all' %}selected{% endif %}>Toutes</option>
        {% for y in years %}
        <option value="{{ y }}" {% if year == y|string %}selected{% endif %}>{{ y }}</option>
        {% endfor %}
      </select>
      <label class="text-sm text-slate-400 ml-2">Mois :</label>
      <select name="month" onchange="this.form.submit()" class="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm">
        <option value="all" {% if month == 'all' %}selected{% endif %}>Tous</option>
        {% for m in range(1, 13) %}
        <option value="{{ '%02d'|format(m) }}" {% if month == '%02d'|format(m) %}selected{% endif %}>{{ '%02d'|format(m) }}</option>
        {% endfor %}
      </select>
    </form>

    <!-- KPI Cards -->
    <div class="grid grid-cols-2 lg:grid-cols-5 gap-4">
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-4">
        <p class="text-xs text-slate-400">CA Brut (Ventes)</p>
        <p class="text-xl font-bold text-emerald-400 mt-1">{{ '%.2f'|format(ca) }} €</p>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-4">
        <p class="text-xs text-slate-400">Dépenses / Achats</p>
        <p class="text-xl font-bold text-rose-400 mt-1">{{ '%.2f'|format(depenses) }} €</p>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-4">
        <p class="text-xs text-slate-400">Bénéfice brut</p>
        <p class="text-xl font-bold mt-1">{{ '%.2f'|format(benef_brut) }} €</p>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-4">
        <p class="text-xs text-slate-400">Cotisations URSSAF est.</p>
        <p class="text-xl font-bold text-amber-400 mt-1">{{ '%.2f'|format(urssaf) }} €</p>
      </div>
      <div class="bg-slate-900 border border-indigo-500/40 rounded-xl p-4">
        <p class="text-xs text-slate-400">Net réel estimé</p>
        <p class="text-xl font-bold text-indigo-400 mt-1">{{ '%.2f'|format(net_reel) }} €</p>
      </div>
    </div>

    <!-- Formulaire + Graphique -->
    <div class="grid lg:grid-cols-3 gap-6">
      <form method="post" action="{{ url_for('add_op') }}" class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
        <h2 class="font-semibold">Nouvelle opération</h2>
        <div class="grid grid-cols-2 gap-2">
          <select name="type" id="opType" onchange="updateCats()" class="bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-sm">
            <option value="Vente">Vente</option>
            <option value="Dépense">Dépense / Achat</option>
          </select>
          <input type="date" name="date" value="{{ today }}" required class="bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-sm">
        </div>
        <select name="category" id="opCat" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-sm"></select>
        <input type="text" name="description" placeholder="Description (ex: Display, Lot Wizards...)" required class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm">
        <input type="text" name="amount" placeholder="Montant en € (ex: 45,50)" required class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm">
        <input type="text" name="notes" placeholder="Plateforme / Notes (facultatif)" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm">
        <button type="submit" class="w-full rounded-lg bg-indigo-600 hover:bg-indigo-500 py-2 text-sm font-medium">Ajouter</button>
      </form>

      <div class="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-5">
        <h2 class="font-semibold mb-3">Ventes vs Dépenses (par mois)</h2>
        <canvas id="chart" height="120"></canvas>
      </div>
    </div>

    <!-- Récap URSSAF + Paramètres -->
    <div class="grid md:grid-cols-2 gap-6">
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-2 text-sm">
        <h2 class="font-semibold text-base">Récapitulatif à déclarer URSSAF</h2>
        <p class="text-slate-300">Vente de marchandises (Cartes) : <span class="font-bold text-white">{{ '%.2f'|format(ca_vente) }} €</span> (taux {{ taux_vente }}%)</p>
        <p class="text-slate-300">Prestations de services (Vidéo / Autre) : <span class="font-bold text-white">{{ '%.2f'|format(ca_service) }} €</span> (taux {{ taux_service }}%)</p>
      </div>
      <form method="post" action="{{ url_for('update_settings') }}" class="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-wrap items-end gap-3 text-sm">
        <div>
          <label class="block text-xs text-slate-400 mb-1">Taux Vente (%)</label>
          <input type="text" name="taux_vente" value="{{ taux_vente }}" class="w-24 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5">
        </div>
        <div>
          <label class="block text-xs text-slate-400 mb-1">Taux Service (%)</label>
          <input type="text" name="taux_service" value="{{ taux_service }}" class="w-24 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5">
        </div>
        <button type="submit" class="rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5">Enregistrer taux</button>
      </form>
    </div>

    <!-- Liste des opérations -->
    <div class="bg-slate-900 border border-slate-800 rounded-xl overflow-x-auto">
      <table class="w-full text-sm text-left">
        <thead class="text-xs text-slate-400 border-b border-slate-800">
          <tr>
            <th class="p-3">Date</th>
            <th class="p-3">Type</th>
            <th class="p-3">Catégorie</th>
            <th class="p-3">Description</th>
            <th class="p-3 text-right">Montant</th>
            <th class="p-3 text-right">Action</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-800/60">
          {% for op in ops %}
          <tr class="hover:bg-slate-800/40">
            <td class="p-3 whitespace-nowrap">{{ op.date }}</td>
            <td class="p-3">
              <span class="px-2 py-0.5 rounded text-xs {% if op.type == 'Vente' %}bg-emerald-500/20 text-emerald-300{% else %}bg-rose-500/20 text-rose-300{% endif %}">
                {{ op.type }}
              </span>
            </td>
            <td class="p-3 text-slate-300">{{ op.category }}</td>
            <td class="p-3">{{ op.description }} {% if op.notes %}<span class="text-slate-500 text-xs">({{ op.notes }})</span>{% endif %}</td>
            <td class="p-3 text-right font-medium {% if op.type == 'Vente' %}text-emerald-400{% else %}text-rose-400{% endif %}">
              {{ '%.2f'|format(op.amount) }} €
            </td>
            <td class="p-3 text-right">
              <form method="post" action="{{ url_for('delete_op', op_id=op.id) }}" onsubmit="return confirm('Supprimer cette opération ?');">
                <button class="text-xs text-slate-400 hover:text-rose-400">Suppr.</button>
              </form>
            </td>
          </tr>
          {% else %}
          <tr><td colspan="6" class="p-6 text-center text-slate-500">Aucune opération pour cette période.</td></tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>

  <script>
    const catVentes = {{ cat_ventes|tojson }};
    const catDepenses = {{ cat_depenses|tojson }};
    function updateCats() {
      const t = document.getElementById('opType').value;
      const sel = document.getElementById('opCat');
      const list = t === 'Vente' ? catVentes : catDepenses;
      sel.innerHTML = list.map(c => `<option value="${c}">${c}</option>`).join('');
    }
    updateCats();

    new Chart(document.getElementById('chart'), {
      type: 'bar',
      data: {
        labels: ['Jan','Fév','Mar','Avr','Mai','Jun','Jul','Aoû','Sep','Oct','Nov','Déc'],
        datasets: [
          { label: 'Ventes (€)', data: {{ chart_ventes|tojson }}, backgroundColor: '#10b981' },
          { label: 'Dépenses (€)', data: {{ chart_depenses|tojson }}, backgroundColor: '#f43f5e' }
        ]
      },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  </script>
</body>
</html>
"""

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == APP_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("index"))
        error = "Mot de passe incorrect."
    return render_template_string(LOGIN_HTML, error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def index():
    init_db()
    year = request.args.get("year", str(datetime.now().year))
    month = request.args.get("month", "all")

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT key, value FROM settings")
            st = {r["key"]: float(r["value"]) for r in cur.fetchall()}
            taux_vente = st.get("taux_vente", 12.3)
            taux_service = st.get("taux_service", 21.1)

            cur.execute("SELECT DISTINCT EXTRACT(YEAR FROM date)::int AS y FROM operations ORDER BY y DESC")
            years = [r["y"] for r in cur.fetchall()]
            if datetime.now().year not in years:
                years.insert(0, datetime.now().year)

            q = "SELECT * FROM operations WHERE 1=1"
            params = []
            if year != "all":
                q += " AND EXTRACT(YEAR FROM date) = %s"
                params.append(int(year))
            if month != "all":
                q += " AND EXTRACT(MONTH FROM date) = %s"
                params.append(int(month))
            q += " ORDER BY date DESC, id DESC"
            cur.execute(q, params)
            ops = cur.fetchall()

            chart_ventes = [0.0] * 12
            chart_depenses = [0.0] * 12
            cq = "SELECT EXTRACT(MONTH FROM date)::int AS m, type, SUM(amount) AS total FROM operations"
            cparams = []
            if year != "all":
                cq += " WHERE EXTRACT(YEAR FROM date) = %s"
                cparams.append(int(year))
            cq += " GROUP BY m, type"
            cur.execute(cq, cparams)
            for r in cur.fetchall():
                idx = r["m"] - 1
                if r["type"] == "Vente":
                    chart_ventes[idx] = float(r["total"])
                else:
                    chart_depenses[idx] = float(r["total"])

    ca_vente = sum(float(o["amount"]) for o in ops if o["type"] == "Vente" and o["category"] == "Revente Cartes Pokémon")
    ca_service = sum(float(o["amount"]) for o in ops if o["type"] == "Vente" and o["category"] != "Revente Cartes Pokémon")
    ca = ca_vente + ca_service
    depenses = sum(float(o["amount"]) for o in ops if o["type"] != "Vente")
    benef_brut = ca - depenses
    urssaf = (ca_vente * taux_vente / 100.0) + (ca_service * taux_service / 100.0)
    net_reel = benef_brut - urssaf

    return render_template_string(
        DASH_HTML,
        ops=ops, years=years, year=year, month=month,
        ca=ca, ca_vente=ca_vente, ca_service=ca_service,
        depenses=depenses, benef_brut=benef_brut, urssaf=urssaf, net_reel=net_reel,
        taux_vente=taux_vente, taux_service=taux_service,
        cat_ventes=CAT_VENTES, cat_depenses=CAT_DEPENSES,
        today=datetime.now().strftime("%Y-%m-%d"),
        chart_ventes=chart_ventes, chart_depenses=chart_depenses,
    )

@app.route("/add", methods=["POST"])
@login_required
def add_op():
    amt = float(request.form["amount"].replace(",", ".").strip())
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO operations (type, category, date, description, amount, notes) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    request.form["type"],
                    request.form["category"],
                    request.form["date"],
                    request.form["description"].strip(),
                    amt,
                    request.form.get("notes", "").strip(),
                ),
            )
    return redirect(url_for("index"))

@app.route("/delete/<int:op_id>", methods=["POST"])
@login_required
def delete_op(op_id):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM operations WHERE id = %s", (op_id,))
    return redirect(url_for("index"))

@app.route("/settings", methods=["POST"])
@login_required
def update_settings():
    tv = float(request.form["taux_vente"].replace(",", ".").strip())
    ts = float(request.form["taux_service"].replace(",", ".").strip())
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE settings SET value = %s WHERE key = 'taux_vente'", (tv,))
            cur.execute("UPDATE settings SET value = %s WHERE key = 'taux_service'", (ts,))
    return redirect(url_for("index"))

@app.route("/export")
@login_required
def export_csv():
    year = request.args.get("year", "all")
    month = request.args.get("month", "all")

    q = "SELECT date, type, category, description, amount, notes FROM operations WHERE 1=1"
    params = []
    suffix = ""
    if year != "all" and year.isdigit():
        year_int = int(year)
        q += " AND EXTRACT(YEAR FROM date) = %s"
        params.append(year_int)
        suffix += f"_{year_int}"
    if month != "all" and month.isdigit():
        month_int = int(month)
        q += " AND EXTRACT(MONTH FROM date) = %s"
        params.append(month_int)
        suffix += f"_{month_int:02d}"
    q += " ORDER BY date DESC, id DESC"

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(q, params)
            rows = cur.fetchall()
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Date", "Type", "Catégorie", "Description", "Montant (€)", "Notes"])
    for r in rows:
        writer.writerow([r["date"], r["type"], r["category"], r["description"], str(r["amount"]).replace(".", ","), r["notes"]])
    filename = f"micro_entreprise{suffix}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
