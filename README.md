# Propaganda & Media Suppression Checker

A local Streamlit tool that cross-references **GDELT** and **Media Cloud** to detect coordinated narratives, source capture, velocity manipulation, active suppression, and geographic information asymmetry in media coverage of any topic.

---

## What It Does

Enter any search topic and a date range. The tool pulls article data from two independent sources and runs five statistical signal tests:

| Signal | Method | What a High Score Means |
|--------|--------|------------------------|
| **Narrative Concentration** | TF-IDF cosine similarity across all article headlines | Outlets are repeating near-identical language — coordinated messaging |
| **Source Homogeneity** | Herfindahl-Hirschman Index (HHI) on publishing domains | Coverage is captured by a tight cluster of sources |
| **Velocity Spikes** | Z-score per day vs. 7-day rolling baseline | Unnatural publication surges consistent with coordinated pushes |
| **Suppression Signal** | Period-over-period mean daily article count drop | Topic is being actively de-amplified or editorially spiked |
| **Geographic Asymmetry** | Gini coefficient on per-country coverage volumes | Story amplified in some regions, blacked out in others |

The **overall score** (0–100) is a weighted composite: Narrative 25% · Homogeneity 20% · Velocity 20% · Suppression 20% · Geography 15%.

---

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| **Python 3.9+** | 3.10 or 3.11 recommended |
| **pip** | Comes with Python |
| **Media Cloud API key** | Free — sign up at [mediacloud.org](https://mediacloud.org) |
| **GDELT** | No key or account required |
| **Internet connection** | Both APIs are queried at runtime |

---

## Getting a Media Cloud API Key

1. Go to [https://mediacloud.org](https://mediacloud.org) and click **Sign Up**
2. Create a free account
3. After logging in, navigate to your **Profile / API Key** section
4. Copy the key — you will paste it into the app at runtime (it is never stored to disk)

---

## Installation

### 1. Clone or download the repository

```bash
git clone https://github.com/urnamehere/propagandaChecker.git
cd propagandaChecker
```

### 2. (Recommended) Create a virtual environment

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (Command Prompt):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

You should see `(venv)` appear in your terminal prompt.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

This installs: `streamlit`, `pandas`, `plotly`, `requests`, `scikit-learn`, `numpy`, `reportlab`.

Installation takes 1–3 minutes on a typical connection. If you see any errors, make sure you are running Python 3.9+ (`python --version`) and that pip is up to date (`pip install --upgrade pip`).

---

## Running the App

```bash
streamlit run app.py
```

Streamlit will print something like:

```
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://192.168.x.x:8501
```

Open [http://localhost:8501](http://localhost:8501) in any browser. The app loads instantly.

> **Note:** Keep the terminal window open while you use the app. Closing it stops the server.

---

## Using the App

### Step 1 — Enter your Media Cloud API key
Paste it into the **Media Cloud API Key** field in the left sidebar. The key is masked and only used for the current session.

### Step 2 — Enter a search topic
Type a topic or phrase into the **Search Topic** field.

**Query tips:**
- Use quotes for exact phrases: `"gain of function"`, `"weapons of mass destruction"`
- Boolean operators work: `ivermectin AND FDA`, `Ukraine OR Russia`
- Unquoted terms match broadly; quoted phrases match precisely
- GDELT also supports domain filters: `"climate change" domain:foxnews.com`

### Step 3 — Set a date range
The default is the **last 30 days**. Use the From / To date pickers to set a custom range. Longer ranges (90–180 days) give the suppression and velocity signals more data to work with.

### Step 4 — Click **Run Analysis**
The app will:
1. Query GDELT for articles, a daily timeline, and country-level coverage volumes
2. Query Media Cloud for stories and a daily timeline
3. Run all five signal analyses
4. Display results immediately

Results are **cached for 30 minutes** — re-running the same query within that window returns instantly without hitting the APIs again.

---

## Reading the Results

### Overall verdict banner
At the top of the results page, a color-coded banner shows the composite score and a plain-language verdict:

| Color | Score | Meaning |
|-------|-------|---------|
| 🟢 Green | 0–29 | No significant indicators |
| 🟡 Yellow | 30–49 | Moderate signals — warrants scrutiny |
| 🟠 Orange | 50–69 | Strong indicators — multiple anomalies |
| 🔴 Red | 70–100 | High-confidence propaganda or suppression |

### Signal gauges
Five gauges below the banner show individual signal scores. Each uses the same color scale.

### Detail tabs
Click any of the five tabs (**Narrative · Sources · Velocity · Suppression · Geography**) to see:
- The signal's specific verdict text
- Interactive charts (hover for values, zoom in/out, click legend items to toggle)
- Supporting data (top phrases, top sources, daily counts, country breakdown)

---

## Exporting Results

Two export buttons appear at the bottom of the results page:

| Button | Format | Contents |
|--------|--------|----------|
| **Download PDF Report** | `.pdf` | Verdict, all signal scores, supporting detail, source attribution |
| **Download Raw Data (CSV)** | `.csv` | Analysis summary block + full article list with title, domain, date, country, URL |

---

## Interpreting Results Carefully

**Signals that can produce false positives:**
- **Breaking news events** (elections, disasters) naturally produce high velocity and narrative concentration — many outlets legitimately cover the same event the same way. High scores during confirmed news events are expected.
- **Niche topics** with inherently sparse coverage will score high on source homogeneity simply because few outlets cover them — not necessarily due to capture.
- **End-of-range drops** in the suppression signal can reflect a story still developing rather than active suppression. Extending the date range backward provides better baseline context.

**GDELT coverage notes:**
- GDELT indexes primarily English-language sources. Non-English topics may show inflated US/UK geographic scores.
- The article list endpoint returns up to 250 articles per query — for high-traffic topics this is a statistical sample, not exhaustive coverage.
- GDELT data has a ~15–30 minute delay from real-time.

---

## Troubleshooting

**`ModuleNotFoundError` on startup**
Make sure your virtual environment is activated and you ran `pip install -r requirements.txt` inside it.

**`streamlit: command not found`**
Streamlit did not install correctly, or your virtual environment is not active. Re-run `pip install -r requirements.txt`.

**"Invalid or expired Media Cloud API key"**
Double-check your key at mediacloud.org. Keys are case-sensitive. Make sure you are not including extra spaces when pasting.

**"No articles found"**
- Try removing quotes from your query to broaden the search
- Extend the date range
- Check spelling — GDELT and Media Cloud are case-insensitive but typos will return zero results

**Media Cloud returns 0 stories but GDELT returns results**
This is normal for some queries. The tool continues and produces results using GDELT data alone. The narrative concentration and source homogeneity signals will only use GDELT article metadata in that case.

**App is slow on first run**
The first query for a new topic hits both APIs over the network. Subsequent identical queries within 30 minutes use the cache and return immediately.

---

## Project Structure

```
propagandaChecker/
├── app.py                  # Streamlit UI — sidebar, gauges, tabs, export buttons
├── requirements.txt        # Python dependencies
├── src/
│   ├── gdelt_client.py     # GDELT API wrapper (article list, timeline, country coverage)
│   ├── mediacloud_client.py# Media Cloud API wrapper (story list, timeline)
│   ├── signals.py          # All five signal engines + scoring + verdict language
│   └── export.py           # PDF generation (reportlab) and CSV export
└── .gitignore
```

---

## Optional: Running Without a Virtual Environment

If you prefer to install globally (not recommended — may conflict with other Python projects):

```bash
pip install -r requirements.txt
streamlit run app.py
```

---

## Optional: Hosting Publicly with Streamlit Community Cloud

To share the tool with others without them needing to install anything:

1. Push the repository to a public GitHub repo
2. Go to [https://streamlit.io/cloud](https://streamlit.io/cloud) and sign in with GitHub
3. Click **New app** → select your repo → set **Main file path** to `app.py`
4. Deploy

Users will enter their own Media Cloud API key in the sidebar at runtime — no secrets need to be stored in the repo.
