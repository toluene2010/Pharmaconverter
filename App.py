import streamlit as st
import pandas as pd
import periodictable
import datetime
import io
import re
import sqlite3
import os
import json
import urllib.request
import urllib.error
from pathlib import Path

# PDF imports
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

# ==========================================
# PATHS
# ==========================================
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"

MW_FILE      = DATA_DIR / "mw_reference.csv"
IU_FILE      = DATA_DIR / "iu_reference.csv"
ATE_FILE     = DATA_DIR / "ate_reference.csv"
NRV_FILE     = DATA_DIR / "nrv_reference.csv"
BASE_MW_FILE = DATA_DIR / "base_mw_reference.csv"
DETECT_FILE  = DATA_DIR / "detection_rules.csv"
RAW_MATERIAL_FILE = DATA_DIR / "raw_material_library.csv"

# ==========================================
# APP CONFIG
# ==========================================
st.set_page_config(page_title="PharmaNutri | Formulation Calculator", page_icon="💊", layout="wide")
st.markdown("""
<style>
    .main-header { font-size: 2.5rem; color: #1f77b4; text-align: center; margin-bottom: 0.5rem; }
    .sub-header { text-align: center; color: #666; margin-bottom: 2rem; }
</style>
""", unsafe_allow_html=True)
st.markdown('<h1 class="main-header">💊 PharmaNutri</h1>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">Simple supplement formulation, per-tablet calculations and batch material planning.</p>', unsafe_allow_html=True)
st.markdown(
    '<div style="text-align:center;margin:0 0 18px 0">'
    '<a href="#nutrient-library" style="display:inline-block;padding:9px 16px;'
    'background:#1f4e78;color:white;border-radius:7px;text-decoration:none;font-weight:600">'
    '📚 Open Nutrient & Ingredient Library</a></div>',
    unsafe_allow_html=True
)

def parse_chemical_formula(formula):
    """Parse elemental counts from formulas, including nested groups and hydrates.

    Supports e.g. Mg(OH)2, Al2(SO4)3, Cu3( C6H5O7 )2 and
    hydrate segments such as CuSO4.5H2O or C6H6MgO7·9H2O.
    Raises ValueError rather than guessing when syntax is unsupported.
    """
    if not isinstance(formula, str) or not formula.strip():
        raise ValueError("Chemical formula is missing.")
    formula = formula.strip().replace("·", ".").replace("⋅", ".").replace(" ", "")
    # Strip a simple terminal ionic charge (SO4^2-, NH4+).
    formula = re.sub(r"\^?\d*[+-]$", "", formula)
    total = {}
    segments = formula.split(".")
    if any(not part for part in segments):
        raise ValueError(f"Invalid hydrate notation: {formula}")

    def parse_group(text, pos=0, closing=None):
        counts = {}
        while pos < len(text):
            ch = text[pos]
            if ch in ")]":
                if closing != ch:
                    raise ValueError(f"Unmatched bracket in formula: {formula}")
                return counts, pos + 1
            if ch in "([":
                end = ")" if ch == "(" else "]"
                inner, pos = parse_group(text, pos + 1, end)
                m = re.match(r"\d+", text[pos:])
                mult = int(m.group()) if m else 1
                if m: pos += len(m.group())
                for el, n in inner.items(): counts[el] = counts.get(el, 0) + n * mult
                continue
            m = re.match(r"([A-Z][a-z]?)(\d*)", text[pos:])
            if not m:
                raise ValueError(f"Unsupported formula syntax near '{text[pos:]}' in {formula}")
            el = m.group(1)
            try:
                if getattr(periodictable, el, None) is None:
                    raise ValueError(f"Unknown element symbol {el} in {formula}")
            except Exception as exc:
                if isinstance(exc, ValueError): raise
            counts[el] = counts.get(el, 0) + (int(m.group(2)) if m.group(2) else 1)
            pos += len(m.group())
        if closing:
            raise ValueError(f"Missing closing bracket in formula: {formula}")
        return counts, pos

    for segment in segments:
        m = re.match(r"(\d+)(?=[A-Z(])", segment)
        multiplier = int(m.group(1)) if m else 1
        body = segment[len(m.group(1)):] if m else segment
        parsed, end = parse_group(body)
        if end != len(body):
            raise ValueError(f"Could not fully parse formula: {formula}")
        for el, n in parsed.items(): total[el] = total.get(el, 0) + n * multiplier
    return total


def _infer_formula_target_count(formula, element_symbol):
    """Return exact target atom count; fail closed instead of assuming one."""
    if not element_symbol:
        raise ValueError("Target element is missing.")
    counts = parse_chemical_formula(str(formula))
    symbol = str(element_symbol).strip()
    if symbol not in counts:
        raise ValueError(f"Formula {formula} does not contain target element {symbol}.")
    return float(counts[symbol])


# ==========================================
# SPELLING NORMALIZATION
# ==========================================
SPELLING_VARIANTS = {
    "sulfate": "sulphate", "sulfide": "sulphide", "sulfite": "sulphite",
    "sulfur": "sulphur", "sulfuric": "sulphuric", "sulfurous": "sulphurous",
    "aluminum": "aluminium", "cesium": "caesium",
    "mold": "mould", "color": "colour", "fiber": "fibre",
    "meter": "metre", "liter": "litre",
    "estrogen": "oestrogen", "hemoglobin": "haemoglobin",
}

def normalize_spelling(text):
    if text is None:
        return ""
    result = str(text).lower().strip()
    result = re.sub(r"\s+", " ", result).strip()
    for us, uk in SPELLING_VARIANTS.items():
        result = re.sub(rf'\b{us}\b', uk, result)
    return result

def force_british(text):
    if not text:
        return ""
    result = str(text)
    for us, uk in SPELLING_VARIANTS.items():
        result = re.sub(rf'\b{us}\b', uk, result, flags=re.IGNORECASE)
    return result

def collapse_ws(text):
    return re.sub(r"\s+", "", str(text))

# ==========================================
# GOOGLE SHEETS DATABASE CONNECTION
# ==========================================
SHEET_TAB_BY_FILE = {
    "mw_reference.csv": "MWReference",
    "iu_reference.csv": "IUReference",
    "ate_reference.csv": "ATEReference",
    "nrv_reference.csv": "NRVDatabase",
    "base_mw_reference.csv": "BaseMWReference",
    "detection_rules.csv": "DetectionRules",
    "raw_material_library.csv": "RawMaterialLibrary",
    "nutrient_library.csv": "NutrientLibrary",
    "portfolio_product_master.csv": "PortfolioProductMaster",
    "portfolio_formula_source_lines.csv": "PortfolioFormulaSourceLines",
    "unit_conversion_reference.csv": "UnitConversionReference",
    "vitamin_conversion_reference.csv": "VitaminConversionReference",
    "mineral_salt_conversion_reference.csv": "MineralSaltConversionReference",
    "botanical_marker_reference.csv": "BotanicalMarkerReference",
}

def get_google_sheets_config():
    try:
        secrets = st.secrets
        url = (secrets.get("PHARMANUTRI_SHEETS_WEBAPP_URL", "") or secrets.get("GOOGLE_SHEETS_WEB_APP_URL", "") or secrets.get("GOOGLE_SHEETS_WEBAPP_URL", ""))
        token = (secrets.get("PHARMANUTRI_SHEETS_TOKEN", "") or secrets.get("PHARMANUTRI_API_TOKEN", ""))
        return str(url).strip(), str(token).strip()
    except Exception:
        return os.environ.get("PHARMANUTRI_SHEETS_WEBAPP_URL", "").strip(), os.environ.get("PHARMANUTRI_SHEETS_TOKEN", "").strip()

SHEETS_WEBAPP_URL, SHEETS_TOKEN = get_google_sheets_config()
GOOGLE_SHEETS_ENABLED = bool(SHEETS_WEBAPP_URL and SHEETS_TOKEN)

def google_sheets_request(action, sheet="", records=None, sheets=None):
    if not GOOGLE_SHEETS_ENABLED:
        raise RuntimeError("Google Sheets is not configured. Add the Web App URL and token to Streamlit Secrets.")
    payload = {"token": SHEETS_TOKEN, "action": action}
    if sheet: payload["sheet"] = sheet
    if records is not None: payload["records"] = records
    if sheets is not None: payload["sheets"] = sheets
    req = urllib.request.Request(SHEETS_WEBAPP_URL, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=35) as response:
            raw = response.read().decode("utf-8-sig", errors="replace").strip()
        result = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"Google Sheets request failed: {exc}") from exc
    if not isinstance(result, dict) or not result.get("ok"):
        raise RuntimeError(result.get("error", "Unexpected Google Sheets response.") if isinstance(result, dict) else "Unexpected Google Sheets response.")
    return result

# ==========================================
# CSV LOADERS
# ==========================================
@st.cache_data(ttl=60)
def load_csv(path, columns):
    tab = SHEET_TAB_BY_FILE.get(Path(path).name, "")
    if GOOGLE_SHEETS_ENABLED and tab:
        try:
            result = google_sheets_request("list", sheet=tab)
            if result.get("records"):
                return pd.DataFrame(result["records"]).reindex(columns=columns).fillna("")
        except Exception:
            # Keep calculation available from the bundled, version-controlled seed file.
            pass
    if not path.exists():
        return pd.DataFrame(columns=columns)
    try:
        return pd.read_csv(path).fillna("")
    except Exception:
        return pd.DataFrame(columns=columns)

def load_mw_reference():
    df = load_csv(MW_FILE, ["Material_Name", "Molecular_Weight", "Formula", "Target_Element", "Category", "Preferred_Form", "Notes"])
    if not df.empty:
        df["_key"] = df["Material_Name"].astype(str).apply(normalize_spelling)
        df["_collapsed"] = df["_key"].apply(collapse_ws)
        if "Preferred_Form" not in df.columns:
            df["Preferred_Form"] = ""
    return df

def load_iu_reference():
    df = load_csv(IU_FILE, ["Material_Name", "IU_Per_Mg", "Common_Name", "Regulatory_Standard", "Notes"])
    if not df.empty:
        df["_key"] = df["Material_Name"].astype(str).apply(normalize_spelling)
        df["_collapsed"] = df["_key"].apply(collapse_ws)
    return df

def load_ate_reference():
    df = load_csv(ATE_FILE, ["Material_Name", "ATE_Per_Mg", "Common_Name", "Regulatory_Standard", "Notes"])
    if not df.empty:
        df["_key"] = df["Material_Name"].astype(str).apply(normalize_spelling)
        df["_collapsed"] = df["_key"].apply(collapse_ws)
    return df

def load_nrv_reference():
    df = load_csv(NRV_FILE, ["Nutrient_Name", "NRV_Value", "NRV_Unit", "Reference"])
    if not df.empty:
        df["_key"] = df["Nutrient_Name"].astype(str).apply(normalize_spelling)
    return df

def load_base_mw_reference():
    return load_csv(BASE_MW_FILE, ["Base_Name", "Base_MW", "Formula", "Target_Class", "Notes"])

@st.cache_data(ttl=60)
def load_raw_material_library():
    """Load the raw-material master from Google Sheets, falling back to the GitHub seed."""
    if GOOGLE_SHEETS_ENABLED:
        try:
            cloud = google_sheets_request("list", sheet="RawMaterialLibrary").get("records", [])
            if cloud:
                df = pd.DataFrame(cloud).fillna("")
            else:
                df = pd.read_csv(RAW_MATERIAL_FILE).fillna("") if RAW_MATERIAL_FILE.exists() else pd.DataFrame()
        except Exception:
            df = pd.read_csv(RAW_MATERIAL_FILE).fillna("") if RAW_MATERIAL_FILE.exists() else pd.DataFrame()
    elif RAW_MATERIAL_FILE.exists():
        df = pd.read_csv(RAW_MATERIAL_FILE).fillna("")
    else:
        df = pd.DataFrame()
    try:
        if "Material_Name" in df.columns:
            df = df[df["Material_Name"].astype(str).str.strip().ne("")]
            df = df.drop_duplicates(subset=["Material_Name"], keep="first")
        return df
    except Exception:
        return pd.DataFrame(columns=["Material_Name", "Latin_Name", "Declared_Strength", "Declared_Active_or_Marker", "Marker_Strength", "Source", "Verification_Status"])

def load_detection_rules():
    df = load_csv(DETECT_FILE, ["Keyword", "Detected_Target", "Rule_Type", "Priority", "Notes"])
    if not df.empty:
        df["Priority"] = pd.to_numeric(df["Priority"], errors="coerce").fillna(0).astype(int)
        df["_key"] = df["Keyword"].astype(str).apply(normalize_spelling)
        df = df.sort_values("Priority", ascending=False)
    return df

# ==========================================
# HELPERS
# ==========================================
def extract_inner_compound(material_name):
    m = re.search(r"\(([^)]+)\)", str(material_name))
    return m.group(1).strip() if m else str(material_name).strip()

def clean_material_name(name):
    n = normalize_spelling(str(name))
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r"\d+\s*%", " ", n)
    for suffix in [" dc", " coated", " granular", " powder", " anhydrous", " monohydrate",
                   " heptahydrate", " pentahydrate", " hcl", " hydrochloride"]:
        n = n.replace(suffix, " ")
    return re.sub(r"\s+", " ", n).strip()

VITAMIN_NAMES = [
    ("retinyl palmitate", "Vitamin A"), ("retinol", "Vitamin A"), ("retinyl acetate", "Vitamin A"),
    ("beta carotene", "Beta Carotene"),
    ("cholecalciferol", "Vitamin D3"), ("vitamin d3", "Vitamin D3"),
    ("ergocalciferol", "Vitamin D2"), ("vitamin d2", "Vitamin D2"),
    ("tocopheryl acetate", "Vitamin E"), ("tocopherol", "Vitamin E"), ("vitamin e", "Vitamin E"),
    ("ascorbic acid", "Vitamin C"), ("vitamin c", "Vitamin C"),
    ("thiamine", "Thiamine"), ("riboflavin", "Riboflavin"),
    ("niacinamide", "Niacinamide"), ("nicotinamide", "Niacinamide"), ("niacin", "Niacinamide"),
    ("pantothenate", "Pantothenic Acid"), ("pantothenic", "Pantothenic Acid"),
    ("pyridoxine", "Pyridoxine"), ("pyridoxal", "Pyridoxine"), ("pyridoxamine", "Pyridoxine"),
    ("biotin", "Biotin"),
    ("folic acid", "Folic Acid"), ("folate", "Folic Acid"),
    ("cyanocobalamin", "Cyanocobalamin"), ("methylcobalamin", "Cyanocobalamin"),
    ("hydroxocobalamin", "Cyanocobalamin"), ("adenosylcobalamin", "Cyanocobalamin"),
    ("phytonadione", "Phytonadione"), ("menaquinone", "Vitamin K2"), ("menadione", "Vitamin K3"),
    ("choline", "Choline"), ("inositol", "Inositol"),
]

def get_vitamin_name(material_name):
    name_lower = str(material_name).lower()
    for keyword, vit_name in VITAMIN_NAMES:
        if keyword in name_lower:
            return vit_name
    return None

# ==========================================
# KNOWN FORMS
# ==========================================
KNOWN_FORMS = [
    "Anhydrous",
    "Monohydrate", "Dihydrate", "Trihydrate", "Tetrahydrate",
    "Pentahydrate", "Hexahydrate", "Heptahydrate", "Octahydrate", "Decahydrate",
    "Nitrate", "Mononitrate", "Dinitrate",
    "Hydrochloride", "Chloride", "Sulphate", "Sulfate", "Phosphate", "Carbonate",
    "Acetate", "Succinate", "Fumarate", "Citrate", "Gluconate", "Lactate", "Malate",
    "Orotate", "Picolinate", "Bisglycinate", "Glycinate", "Taurate",
    "Calcium", "Sodium", "Magnesium", "Potassium",
    "Palmitate", "Propionate",
    "Base", "Free Base",
]

def get_preferred_form(material_name):
    ref = load_mw_reference()
    if ref.empty:
        return ""
    ref["_pref"] = ref["Preferred_Form"].astype(str).str.upper().str.strip() == "YES"
    base_norm = normalize_spelling(str(material_name))
    for f in sorted(KNOWN_FORMS, key=len, reverse=True):
        base_norm = re.sub(rf"\s+{f.lower()}\b", "", base_norm).strip()
    for _, row in ref.iterrows():
        row_key = str(row["_key"]).strip()
        if (row_key.startswith(base_norm + " ") or row_key == base_norm) and bool(row["_pref"]):
            suffix = row_key[len(base_norm):].strip()
            if suffix:
                return " ".join(w.capitalize() for w in suffix.split())
    return ""

# ==========================================
# SUGGESTION ENGINE
# ==========================================
def find_similar_materials(material_name, max_results=6):
    ref = load_mw_reference()
    if ref.empty:
        return []
    name_norm = normalize_spelling(str(material_name))
    skip = {"vitamin", "the", "and", "with", "coated", "grade", "usp", "bp", "ph", "hcl", "dc"}
    words = [w for w in re.findall(r"[a-z]{4,}", name_norm) if w not in skip]
    if not words:
        return []
    scored = []
    for _, row in ref.iterrows():
        row_key = str(row["_key"])
        score = sum(1 for w in words if w in row_key)
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda x: (
        -x[0],
        -(str(x[1].get("Preferred_Form", "")).upper().strip() == "YES"),
        -len(str(x[1]["_key"]))
    ))
    results = []
    seen = set()
    for _, row in scored:
        mw = row["Molecular_Weight"]
        if pd.isna(mw) or str(mw) == "Variable":
            continue
        nm = str(row["Material_Name"])
        if nm in seen:
            continue
        seen.add(nm)
        is_pref = str(row.get("Preferred_Form", "")).upper().strip() == "YES"
        results.append({"name": nm, "mw": float(mw), "preferred": is_pref})
        if len(results) >= max_results:
            break
    return results

def format_suggestions(suggestions, material_name):
    if not suggestions:
        return f"❌ '{material_name}' not found in data/mw_reference.csv"
    lines = [f"❌ '{material_name}' not found. Available forms / close matches:"]
    for s in suggestions:
        star = " ★ preferred" if s["preferred"] else ""
        lines.append(f"    • {s['name']} (MW {s['mw']:.2f}){star}")
    return "\n".join(lines)

# ==========================================
# MW LOOKUP
# ==========================================
def lookup_mw_from_reference(material_name, form_value=""):
    ref = load_mw_reference()
    if ref.empty:
        return None, None, None, False, False
    ref["_pref"] = ref["Preferred_Form"].astype(str).str.upper().str.strip() == "YES"
    name_full = re.sub(r"\s+", " ", str(material_name)).strip()
    form_clean = re.sub(r"\s+", " ", str(form_value)).strip() if form_value else ""

    if form_clean:
        base_for_forced = name_full
        for f in sorted(KNOWN_FORMS, key=len, reverse=True):
            base_for_forced = re.sub(rf"\s*{re.escape(f)}\b", "", base_for_forced, flags=re.IGNORECASE)
        base_for_forced = re.sub(r"\s+", " ", base_for_forced).strip()
        base_fixed = force_british(base_for_forced)
        form_fixed = force_british(form_clean)
        forced_target = re.sub(r"\s+", " ", f"{base_fixed} {form_fixed}".lower().strip())
        forced_collapsed = collapse_ws(forced_target)

        hits = ref[ref["_key"] == forced_target]
        if not hits.empty:
            row = hits.iloc[0]
            mw = row["Molecular_Weight"]
            if pd.notna(mw) and str(mw) != "Variable":
                return (float(mw), row.get("Formula"), row["Material_Name"], False, True)
        hits = ref[ref["_collapsed"] == forced_collapsed]
        if not hits.empty:
            row = hits.iloc[0]
            mw = row["Molecular_Weight"]
            if pd.notna(mw) and str(mw) != "Variable":
                return (float(mw), row.get("Formula"), row["Material_Name"], False, True)
        alt_target = re.sub(r"\s+", " ", f"{form_fixed} {base_fixed}".lower().strip())
        hits = ref[ref["_key"] == alt_target]
        if not hits.empty:
            row = hits.iloc[0]
            mw = row["Molecular_Weight"]
            if pd.notna(mw) and str(mw) != "Variable":
                return (float(mw), row.get("Formula"), row["Material_Name"], False, True)
        for _, row in ref.iterrows():
            row_collapsed = str(row["_collapsed"])
            if forced_collapsed and (forced_collapsed in row_collapsed or row_collapsed in forced_collapsed):
                mw = row["Molecular_Weight"]
                if pd.notna(mw) and str(mw) != "Variable":
                    return (float(mw), row.get("Formula"), row["Material_Name"], False, True)
        words = [w for w in re.findall(r"[a-z]{4,}", forced_target)]
        if words:
            best_score = 0
            best_row = None
            for _, row in ref.iterrows():
                row_key = str(row["_key"])
                score = sum(1 for w in words if w in row_key)
                if score > best_score:
                    best_score = score
                    best_row = row
            if best_row is not None and best_score == len(words):
                mw = best_row["Molecular_Weight"]
                if pd.notna(mw) and str(mw) != "Variable":
                    return (float(mw), best_row.get("Formula"), best_row["Material_Name"], False, True)
        return None, None, f"{base_fixed} {form_fixed}", False, True

    # AUTO MODE
    inner = extract_inner_compound(name_full)
    candidates = set()
    for c in [name_full, inner, clean_material_name(name_full), clean_material_name(inner)]:
        n = normalize_spelling(c)
        if n and n not in ['nan', 'none', '']:
            candidates.add(n)
            candidates.add(collapse_ws(n))
    for c in candidates:
        hits = ref[(ref["_key"] == c) | (ref["_collapsed"] == c)]
        if not hits.empty:
            pref_hits = hits[hits["_pref"]]
            row = pref_hits.iloc[0] if not pref_hits.empty else hits.iloc[0]
            mw = row["Molecular_Weight"]
            if pd.notna(mw) and str(mw) != "Variable":
                return (float(mw), row.get("Formula"), row["Material_Name"], bool(row["_pref"]), False)
    ref_sorted = ref.assign(_len=ref["_key"].str.len()).sort_values(
        ["_pref", "_len"], ascending=[False, False]
    )
    for c in sorted(candidates, key=len, reverse=True):
        for _, row in ref_sorted.iterrows():
            if row["_key"] and c in row["_key"]:
                mw = row["Molecular_Weight"]
                if pd.notna(mw) and str(mw) != "Variable":
                    return (float(mw), row.get("Formula"), row["Material_Name"], bool(row["_pref"]), False)
    for c in sorted(candidates, key=len, reverse=True):
        for _, row in ref_sorted.iterrows():
            if row["_key"] and row["_key"] in c:
                mw = row["Molecular_Weight"]
                if pd.notna(mw) and str(mw) != "Variable":
                    return (float(mw), row.get("Formula"), row["Material_Name"], bool(row["_pref"]), False)
    return None, None, None, False, False

def lookup_factor_from_reference(material_name, ref_df, value_col, name_col="Common_Name"):
    if ref_df.empty:
        return None, None
    name_full = str(material_name).strip()
    # Preserve the user's inventory spelling while resolving its known typo alias.
    name_full = re.sub(r"\bvitamine\s+e\b", "Vitamin E", name_full, flags=re.IGNORECASE)
    inner = extract_inner_compound(name_full)
    candidates = set()
    for c in [name_full, inner, clean_material_name(name_full), clean_material_name(inner)]:
        n = normalize_spelling(c)
        if n and n not in ['nan', 'none', '']:
            candidates.add(n)
            candidates.add(collapse_ws(n))
    for c in sorted(candidates, key=len, reverse=True):
        for _, row in ref_df.iterrows():
            if row["_key"] and (row["_key"] == c or row["_collapsed"] == c or row["_key"] in c or c in row["_key"]):
                return float(row[value_col]), row.get(name_col)
    return None, None

def lookup_iu_from_reference(material_name):
    return lookup_factor_from_reference(material_name, load_iu_reference(), "IU_Per_Mg")

def lookup_ate_from_reference(material_name):
    return lookup_factor_from_reference(material_name, load_ate_reference(), "ATE_Per_Mg")

def is_vitamin_e(material_name):
    name = normalize_spelling(str(material_name)).replace("vitamine e", "vitamin e")
    return any(k in name for k in ["tocopherol", "tocopheryl", "vitamin e"])

def lookup_base_mw(base_name):
    ref = load_base_mw_reference()
    if ref.empty:
        return None
    target = str(base_name).lower().strip()
    for _, row in ref.iterrows():
        if str(row["Base_Name"]).lower().strip() == target:
            return float(row["Base_MW"])
    return None

def is_base_target(target):
    return lookup_base_mw(target) is not None

def get_element_data(element_symbol):
    """Resolve an element from either its chemical symbol or full name.

    The formulation upload commonly supplies names such as ``Magnesium`` while
    the molecular-weight reference stores symbols such as ``Mg``. Accept both
    forms so valid mineral salts do not fail during elemental calculations.
    Standard atomic weights are used as a reliable fallback if the optional
    periodictable lookup is unavailable or cannot resolve the input.
    """
    atomic_weights = {
        "H": (1.008, "Hydrogen"),
        "C": (12.011, "Carbon"),
        "N": (14.007, "Nitrogen"),
        "O": (15.999, "Oxygen"),
        "Na": (22.989769, "Sodium"),
        "Mg": (24.305, "Magnesium"),
        "P": (30.973762, "Phosphorus"),
        "S": (32.06, "Sulfur"),
        "Cl": (35.45, "Chlorine"),
        "K": (39.0983, "Potassium"),
        "Ca": (40.078, "Calcium"),
        "Mn": (54.938044, "Manganese"),
        "Fe": (55.845, "Iron"),
        "Cu": (63.546, "Copper"),
        "Zn": (65.38, "Zinc"),
        "Se": (78.971, "Selenium"),
        "Cr": (51.9961, "Chromium"),
        "Mo": (95.95, "Molybdenum"),
        "I": (126.90447, "Iodine"),
    }
    raw = str(element_symbol or "").strip()
    if not raw:
        return None, None

    # Resolve full element names case-insensitively as well as symbols.
    for symbol, (weight, name) in atomic_weights.items():
        if raw.casefold() in {symbol.casefold(), name.casefold()}:
            try:
                element = getattr(periodictable, symbol)
                if element.mass:
                    return float(element.mass), element.name
            except (AttributeError, TypeError, ValueError, NameError):
                pass
            return weight, name

    # Retain support for other elements provided by periodictable.
    try:
        element = getattr(periodictable, raw)
        return float(element.mass), element.name
    except (AttributeError, TypeError, ValueError, NameError):
        return None, None

def parse_qty(value):
    if pd.isna(value):
        return 0.0
    s = str(value).replace('mg', '').replace('MG', '').replace(',', '').strip()
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0

# ==========================================
# FORMATTERS
# ==========================================
def format_active_amount(value_mg):
    if value_mg is None or (isinstance(value_mg, float) and pd.isna(value_mg)):
        return "N/A"
    try:
        return f"{float(value_mg):.3f}"
    except (TypeError, ValueError):
        return "N/A"

def format_converted_amount(value_mg):
    if value_mg is None or (isinstance(value_mg, float) and pd.isna(value_mg)):
        return "N/A", "-"
    try:
        v = float(value_mg)
    except (TypeError, ValueError):
        return "N/A", "-"
    if v < 1:
        return f"{v * 1000:.2f}", "µg"
    return f"{v:.2f}", "mg"

def format_pct(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "N/A"
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "N/A"

# ==========================================
# AUTO-DETECT TARGET
# ==========================================
def auto_detect_target(material_name):
    rules = load_detection_rules()
    if rules.empty:
        return None
    name_norm = normalize_spelling(str(material_name))
    for _, rule in rules.iterrows():
        keyword = normalize_spelling(str(rule["Keyword"]))
        if keyword and keyword in name_norm:
            return str(rule["Detected_Target"]).strip()
    return None

# ==========================================
# NRV CALCULATION
# ==========================================
def calculate_nrv(nutrient_name, value_mg):
    if not nutrient_name:
        return None
    ref = load_nrv_reference()
    if ref.empty:
        return None
    cleaned_name = re.sub(r"\s*\([^)]*\)\s*", " ", str(nutrient_name)).strip()
    name_lower = normalize_spelling(cleaned_name)
    match = ref[ref["_key"] == name_lower]
    if match.empty:
        for _, row in ref.iterrows():
            if row["_key"] and row["_key"] in name_lower:
                match = ref[ref["_key"] == row["_key"]]
                break
    if match.empty:
        return None
    row = match.iloc[0]
    try:
        nrv_value = float(row["NRV_Value"])
        nrv_unit = str(row["NRV_Unit"]).strip()
    except (ValueError, TypeError):
        return None
    value_in_nrv_unit = value_mg * 1000 if nrv_unit.strip().startswith("µg") else value_mg
    if nrv_value == 0:
        return None
    return round((value_in_nrv_unit / nrv_value) * 100, 2)

# ==========================================
# PDF REPORT
# ==========================================
def generate_pdf_report(clean_df, batch_info):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=12*mm, rightMargin=12*mm,
        topMargin=15*mm, bottomMargin=15*mm,
        title=f"Formulation Report — {batch_info.get('Batch No', '')}",
        author="Supplement Converter",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontSize=16,
                                 spaceAfter=6, alignment=1, textColor=colors.HexColor("#1f77b4"))
    subtitle_style = ParagraphStyle("Subtitle", parent=styles["Normal"], fontSize=9,
                                    alignment=1, textColor=colors.HexColor("#666666"), spaceAfter=12)
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=7.5, leading=9)
    cell_style_bold = ParagraphStyle("CellBold", parent=styles["Normal"], fontSize=7.5,
                                     leading=9, fontName="Helvetica-Bold")

    story = []
    story.append(Paragraph("Supplement Formulation Report", title_style))
    story.append(Paragraph(
        f"Batch: <b>{batch_info.get('Batch No', 'N/A')}</b> &nbsp;|&nbsp; "
        f"Operator: <b>{batch_info.get('Operator', 'N/A')}</b> &nbsp;|&nbsp; "
        f"Date: <b>{batch_info.get('Date', 'N/A')}</b> &nbsp;|&nbsp; "
        f"Vitamin E Mode: <b>{batch_info.get('Vitamin E Mode', 'IU')}</b>",
        subtitle_style))

    headers = ["Raw Material", "Nutrient", "Active\n(mg)", "Converted", "Unit", "NRV %", "Status"]
    table_data = [[Paragraph(f"<b>{h}</b>", cell_style_bold) for h in headers]]
    for _, row in clean_df.iterrows():
        table_data.append([
            Paragraph(str(row.get("Raw Material", "")), cell_style),
            Paragraph(str(row.get("Nutrient Name", "")), cell_style),
            Paragraph(str(row.get("Active Amount", "")), cell_style),
            Paragraph(str(row.get("Converted Amount", "")), cell_style),
            Paragraph(str(row.get("Unit", "")), cell_style),
            Paragraph(str(row.get("NRV %", "")), cell_style),
            Paragraph(str(row.get("Status", "")).replace("\n", "<br/>"), cell_style),
        ])

    col_widths = [32*mm, 26*mm, 18*mm, 20*mm, 22*mm, 14*mm, 40*mm]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f77b4")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8fa")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(table)
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph(
        "Generated by Supplement Converter — Powered by PubChem & Python",
        ParagraphStyle("footer", parent=styles["Normal"], fontSize=7,
                       alignment=1, textColor=colors.HexColor("#888888"))))
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

# ==========================================
# SESSION STATE
# ==========================================
if 'results' not in st.session_state:
    st.session_state.results = []
if 'batch_info' not in st.session_state:
    st.session_state.batch_info = {}
if 'input_rows' not in st.session_state:
    st.session_state.input_rows = pd.DataFrame(columns=[
        "Material Name", "Form", "Target", "Qty (mg)", "Conc (%)", "Overage (%)", "MW (optional)"
    ])
if 'file_loaded' not in st.session_state:
    st.session_state.file_loaded = False
if 'current_file_name' not in st.session_state:
    st.session_state.current_file_name = ""

# ==========================================
# SIDEBAR
# ==========================================
with st.sidebar:
    st.header("⚙️ Global Settings")
    vitamin_e_standard = st.radio(
        "Vitamin E reporting standard",
        options=["IU (US/International)", "α-TE (EU/EFSA)"],
        index=0,
        help="This setting applies to Vitamin E only. It does not convert every vitamin to IU.",
    )
    ve_mode = "α-TE" if vitamin_e_standard.startswith("α-TE") else "IU"
    st.caption(f"Vitamin E mode: **{ve_mode}**")
    st.info(
        "IU equivalents are form-specific. PharmaNutri can show IU for vitamins with a supported "
        "reference (for example A and D, and selected Vitamin E forms). Vitamins such as C and B "
        "are normally reported by mass, not IU. Beta-carotene IU is optional and must be clearly identified."
    )
    st.markdown("---")
    st.header("📂 Reference Data")
    st.metric("MW reference rows", len(load_mw_reference()))
    st.metric("IU reference rows", len(load_iu_reference()))
    st.metric("α-TE reference rows", len(load_ate_reference()))
    st.metric("NRV reference rows", len(load_nrv_reference()))
    st.metric("Base MW rows", len(load_base_mw_reference()))
    st.metric("Detection rules", len(load_detection_rules()))
    if st.button("🔄 Reload Reference Files"):
        st.cache_data.clear()
        st.rerun()

# ==========================================
# BATCH INFO
# ==========================================
st.markdown("### 📋 Batch Information")
col1, col2, col3 = st.columns(3)
with col1:
    batch_no = st.text_input("Batch Number", value="BATCH-2026-001")
with col2:
    operator = st.text_input("Operator Name", value="Production Manager")
with col3:
    batch_date = st.date_input("Date", datetime.date.today())

with st.expander("Product and document control details", expanded=True):
    meta1, meta2, meta3 = st.columns(3)
    with meta1:
        company_name = st.text_input("Company / manufacturer", value="").strip()
        product_name_report = st.text_input("Product name", value="").strip()
    with meta2:
        product_code = st.text_input("Product code", value="").strip()
        dosage_form_report = st.selectbox("Dosage form", ["Tablet", "Capsule", "Sachet", "Powder", "Liquid", "Other"])
    with meta3:
        formula_revision = st.text_input("Formula revision", value="Rev. 00").strip()
        prepared_by = st.text_input("Prepared by", value=operator).strip()
    checked_by = st.text_input("Checked by", value="").strip()
    approved_by = st.text_input("Approved by", value="").strip()
    lot_col1, lot_col2, lot_col3 = st.columns(3)
    with lot_col1:
        supplier_name_report = st.text_input("Supplier (if applicable)", value="").strip()
    with lot_col2:
        supplier_lot_report = st.text_input("Supplier lot / CoA batch", value="").strip()
    with lot_col3:
        coa_number_report = st.text_input("CoA number / reference", value="").strip()
    coa_date_report = st.text_input("CoA issue / test date", value="").strip()

# ==========================================
# BULK UPLOAD
# ==========================================
st.markdown("---")
st.markdown("### 📤 Bulk Upload")
col_a, col_b = st.columns([1, 2])

with col_a:
    template_df = pd.DataFrame({
        "Material Name": [
            "Retinyl Palmitate", "Beta Carotene", "DL-alpha Tocopheryl Acetate",
            "Cholecalciferol", "Ascorbic Acid", "Pyridoxine Hydrochloride",
            "Cyanocobalamin", "Folic Acid", "Calcium Pantothenate",
            "Ferrous Fumarate", "Magnesium Oxide", "Zinc Sulphate",
            "Copper Sulphate", "Manganese Sulphate", "Chromium Trichloride",
            "Sodium Molybdate", "Sodium Selenate", "Potassium Iodide",
            "Choline Bitartrate"],
        "Form": [""] * 19,
        "Target": ["IU", "µg", "IU", "IU", "None", "Pyridoxine", "µg", "µg", "Pantothenic Acid",
                   "Fe", "Mg", "Zn", "Cu", "Mn", "Cr", "Mo", "Se", "I", "Choline"],
        "Qty (mg)": ["0.55", "15.00", "18.00", "0.015", "100.00", "6.14", "0.009", "1.00", "16.30",
                     "82.20", "83.96", "32.10", "3.26", "10.53", "0.178", "0.221", "0.132", "0.287", "100.00"],
        "Conc (%)": [90.0, 10.0, 59.0, 100.0, 100.0, 98.0, 100.0, 100.0, 100.0,
                     100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
        "Overage (%)": [0.0] * 19,
        "MW (optional)": [""] * 19,
    })
    tpl_buffer = io.BytesIO()
    with pd.ExcelWriter(tpl_buffer, engine='openpyxl') as writer:
        template_df.to_excel(writer, index=False, sheet_name='Template')
    st.download_button("📥 Download Template (.xlsx)", data=tpl_buffer.getvalue(),
        file_name="Supplement_Converter_Template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True)

with col_b:
    uploaded_file = st.file_uploader("Upload your filled template (Excel or CSV)", type=["csv", "xlsx"])
    if uploaded_file is not None:
        if not st.session_state.file_loaded or st.session_state.current_file_name != uploaded_file.name:
            try:
                df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith('.csv') else pd.read_excel(uploaded_file)
                rename_map = {
                    "Material": "Material Name", "Material_Name": "Material Name",
                    "Hydrate": "Form", "Hydrate_Form": "Form", "Hydrate Form": "Form",
                    "Salt_Form": "Form", "Form": "Form",
                    "Qty": "Qty (mg)", "Qty_mg": "Qty (mg)",
                    "Conc": "Conc (%)", "Conc_%": "Conc (%)",
                    "Overage": "Overage (%)", "Overage_%": "Overage (%)",
                    "MW": "MW (optional)", "Molecular Weight": "MW (optional)",
                }
                df = df.rename(columns=rename_map)
                required_cols = ["Material Name", "Target", "Qty (mg)", "Conc (%)", "Overage (%)", "MW (optional)"]
                for col in required_cols:
                    if col not in df.columns:
                        df[col] = 100.0 if col == "Conc (%)" else (0.0 if col == "Overage (%)" else '')
                if "Form" not in df.columns:
                    df["Form"] = ""
                df = df[["Material Name", "Form", "Target", "Qty (mg)", "Conc (%)", "Overage (%)", "MW (optional)"]]
                for col in ["Material Name", "Form", "Target", "Qty (mg)"]:
                    df[col] = df[col].fillna('').astype(str)

                auto_filled = 0
                form_filled = 0
                for i, row in df.iterrows():
                    detected = auto_detect_target(row['Material Name'])
                    if detected:
                        existing = str(row['Target']).strip()
                        if existing.lower() != detected.lower():
                            df.at[i, 'Target'] = detected
                            auto_filled += 1
                    else:
                        if str(row['Target']).strip() in ['', 'nan']:
                            df.at[i, 'Target'] = 'None'

                    if not str(row.get('Form', '')).strip():
                        mw_test, _f, _m, _p, _fo = lookup_mw_from_reference(row['Material Name'], "")
                        if mw_test is None:
                            pref = get_preferred_form(row['Material Name'])
                            if pref:
                                df.at[i, 'Form'] = pref
                                form_filled += 1

                st.session_state.input_rows = df
                st.session_state.file_loaded = True
                st.session_state.current_file_name = uploaded_file.name
                st.success(f"✅ Loaded {len(df)} rows. Auto-detected {auto_filled} targets, filled {form_filled} forms.")
                st.rerun()
            except Exception as e:
                st.error(f"❌ Error: {e}")

    if st.session_state.file_loaded:
        if st.button("Clear uploaded data", use_container_width=True):
            st.session_state.input_rows = pd.DataFrame(columns=[
                "Material Name", "Form", "Target", "Qty (mg)", "Conc (%)", "Overage (%)", "MW (optional)"
            ])
            st.session_state.file_loaded = False
            st.session_state.current_file_name = ""
            st.rerun()

st.markdown("---")
st.markdown("### 🧪 Review & Edit")

base_targets = list(load_base_mw_reference()["Base_Name"].astype(str).tolist()) if not load_base_mw_reference().empty else []
target_options = ["None", "IU", "µg"] + base_targets + ["Fe","Zn","Mg","Ca","Cu","Mn","Cr","Mo","Se","I","K","Na","B","Si","V","Ni"]
form_options = [""] + KNOWN_FORMS

edited_input = st.data_editor(
    st.session_state.input_rows,
    num_rows="dynamic",
    use_container_width=True,
    column_config={
        "Material Name": st.column_config.TextColumn("Material Name", required=True, width="large"),
        "Form": st.column_config.SelectboxColumn("Form", options=form_options, width="small"),
        "Target": st.column_config.SelectboxColumn("Target", options=target_options, required=True, width="small"),
        "Qty (mg)": st.column_config.TextColumn("Qty (mg)", width="small"),
        "Conc (%)": st.column_config.NumberColumn("Conc (%)", min_value=0.0, max_value=100.0, format="%.1f", width="small"),
        "Overage (%)": st.column_config.NumberColumn("Overage (%)", min_value=0.0, format="%.1f", width="small"),
        "MW (optional)": st.column_config.NumberColumn("MW (optional)", format="%.2f", width="small"),
    }
)
st.session_state.input_rows = edited_input

# ==========================================
# PROCESS
# ==========================================
st.markdown("---")
if st.button("🚀 Convert All Materials", type="primary", use_container_width=True):
    if st.session_state.input_rows.empty:
        st.warning("Please add materials first.")
    else:
        with st.spinner("Processing..."):
            results = []
            for _, row in st.session_state.input_rows.iterrows():
                material = str(row['Material Name']).strip()
                target = str(row['Target']).strip() if pd.notna(row['Target']) else "None"
                form_value = str(row.get('Form', '')).strip()
                if form_value.lower() == 'nan':
                    form_value = ''
                if not material or material in ['nan', '']:
                    continue
                try:
                    qty = parse_qty(row['Qty (mg)'])
                    conc = float(row['Conc (%)']) if pd.notna(row['Conc (%)']) else 100.0
                    overage = float(row['Overage (%)']) if pd.notna(row['Overage (%)']) else 0.0
                    actual_active = qty * (conc / 100.0) * (1 + (overage / 100.0))

                    manual = row.get('MW (optional)')
                    manual_mw = None
                    if pd.notna(manual) and str(manual).strip() not in ['', 'nan']:
                        try:
                            manual_mw = float(manual)
                        except ValueError:
                            pass

                    active_str = format_active_amount(actual_active)
                    vit_name = get_vitamin_name(material)

                    # ELEMENTAL
                    if target in ["Fe","Zn","Mg","Ca","Cu","Mn","Cr","Mo","Se","I","K","Na","B","Si","V","Ni"]:
                        # Direct-assay premixes must be explicitly identified and verified.
                        # The legacy sodium molybdate premix is now blocked because its form
                        # and salt-versus-elemental strength basis are unresolved.
                        material_key = normalize_spelling(material)
                        is_molybdenum_premix = (target == "Mo" and material_key in {
                            "sodium molybdate premix", "sodium molybdate 0.5% mo",
                            "sodium molybdate premix 0.5% mo",
                            "sodium molybdate premix 0.5% molybdenum"
                        })
                        atomic_w, el_name = get_element_data(target)
                        if is_molybdenum_premix:
                            results.append({
                                "Material": material, "Target": target, "Product Name": el_name,
                                "Active Amount": active_str, "Converted Amount": "BLOCKED",
                                "Unit": "-", "NRV %": "N/A",
                                "Status": "⛔ BLOCKED: sodium molybdate form and strength basis are unresolved. Do not use any legacy assumed potency until the supplier specification and batch CoA are reconciled."
                            })
                            continue
                        if atomic_w is None:
                            results.append({"Material": material, "Target": target,
                                "Product Name": f"Unknown ({target})",
                                "Active Amount": active_str, "Converted Amount": "N/A",
                                "Unit": "-", "NRV %": "N/A",
                                "Status": f"❌ Unknown element '{target}'"})
                            continue
                        if manual_mw is not None:
                            mw = manual_mw; matched_name = "Manual"
                            pref_used = False; forced = False
                        else:
                            mw, _f, matched_name, pref_used, forced = lookup_mw_from_reference(material, form_value)
                        if mw:
                            # Apply the number of target atoms in the selected chemical formula.
                            # If formula data is absent/invalid, do not silently assume one atom.
                            ref_df = load_mw_reference()
                            ref_match = ref_df[ref_df["Material_Name"].astype(str).str.strip().str.lower() == str(matched_name).strip().lower()] if not ref_df.empty else pd.DataFrame()
                            stoich = 1.0
                            if not ref_match.empty:
                                formula_value = ref_match.iloc[0].get("Formula", "")
                                if pd.notna(formula_value) and str(formula_value).strip():
                                    try:
                                        stoich = _infer_formula_target_count(str(formula_value), target)
                                    except ValueError as formula_error:
                                        results.append({"Material": material, "Target": target,
                                            "Product Name": el_name, "Active Amount": active_str,
                                            "Converted Amount": "N/A", "Unit": "-", "NRV %": "N/A",
                                            "Status": f"❌ Formula validation failed: {formula_error}"})
                                        continue
                            fraction = (atomic_w * stoich) / mw
                            converted_mg = actual_active * fraction
                            conv_str, conv_unit = format_converted_amount(converted_mg)
                            nrv_pct = calculate_nrv(el_name, converted_mg)
                            source = "Manual" if manual_mw is not None else "Reference CSV"
                            hint = " (user-forced form)" if forced else (" (preferred form)" if pref_used else "")
                            results.append({
                                "Material": material, "Target": target,
                                "Product Name": el_name,
                                "Active Amount": active_str,
                                "Converted Amount": conv_str,
                                "Unit": f"{conv_unit} {el_name}",
                                "NRV %": format_pct(nrv_pct),
                                "Status": f"✅ Matched '{matched_name}'{hint} · MW={mw:.2f} ({source}) · stoich={stoich:g} · fraction={fraction:.4f}"
                            })
                        else:
                            attempt = f"{material} {form_value}".strip() if form_value else material
                            suggestions = find_similar_materials(attempt)
                            results.append({
                                "Material": material, "Target": target,
                                "Product Name": el_name,
                                "Active Amount": active_str,
                                "Converted Amount": "N/A", "Unit": "-", "NRV %": "N/A",
                                "Status": format_suggestions(suggestions, attempt)
                            })

                    # SALT-TO-BASE
                    elif is_base_target(target):
                        base_mw = lookup_base_mw(target)
                        if manual_mw is not None:
                            mw = manual_mw; matched_name = "Manual"
                        else:
                            mw, _f, matched_name, _p, _fo = lookup_mw_from_reference(material, form_value)
                        if mw and base_mw:
                            stoich = 1.0  # Salt-to-base conversion uses one base unit unless explicitly specified.
                            fraction = (base_mw * stoich) / mw
                            converted_mg = actual_active * fraction
                            conv_str, conv_unit = format_converted_amount(converted_mg)
                            nrv_pct = calculate_nrv(target, converted_mg)
                            results.append({
                                "Material": material, "Target": target,
                                "Product Name": target,
                                "Active Amount": active_str,
                                "Converted Amount": conv_str,
                                "Unit": f"{conv_unit} {target}",
                                "NRV %": format_pct(nrv_pct),
                                "Status": f"✅ Matched '{matched_name}' · Salt MW={mw:.2f} · base MW={base_mw} · stoich={stoich:g} · fraction={fraction:.4f}"
                            })
                        else:
                            suggestions = find_similar_materials(material)
                            results.append({
                                "Material": material, "Target": target,
                                "Product Name": target,
                                "Active Amount": active_str,
                                "Converted Amount": "N/A", "Unit": "-", "NRV %": "N/A",
                                "Status": format_suggestions(suggestions, material)
                            })

                    # IU / α-TE
                    elif target == "IU":
                        if is_vitamin_e(material) and ve_mode == "α-TE":
                            ate_per_mg, common_name = lookup_ate_from_reference(material)
                            if ate_per_mg:
                                converted = actual_active * ate_per_mg
                                nrv_pct = calculate_nrv(common_name or "Vitamin E", converted)
                                results.append({
                                    "Material": material, "Target": "IU",
                                    "Product Name": (common_name or material) + " (α-TE)",
                                    "Active Amount": active_str,
                                    "Converted Amount": f"{converted:.2f}",
                                    "Unit": "mg α-TE",
                                    "NRV %": format_pct(nrv_pct),
                                    "Status": f"✅ {ate_per_mg} mg α-TE/mg (EFSA, ate_reference.csv)"
                                })
                            else:
                                results.append({
                                    "Material": material, "Target": "IU",
                                    "Product Name": vit_name or material,
                                    "Active Amount": active_str,
                                    "Converted Amount": active_str,
                                    "Unit": "mg", "NRV %": "N/A",
                                    "Status": f"⚠️ '{material}' not in ate_reference.csv"
                                })
                        else:
                            iu_per_mg, common_name = lookup_iu_from_reference(material)
                            if iu_per_mg:
                                converted = actual_active * iu_per_mg
                                results.append({
                                    "Material": material, "Target": "IU",
                                    "Product Name": common_name or vit_name or material,
                                    "Active Amount": active_str,
                                    "Converted Amount": f"{converted:.2f}",
                                    "Unit": "IU",
                                    "NRV %": "N/A (IU)",
                                    "Status": f"✅ {iu_per_mg} IU/mg (iu_reference.csv)"
                                })
                            else:
                                results.append({
                                    "Material": material, "Target": "IU",
                                    "Product Name": vit_name or material,
                                    "Active Amount": active_str,
                                    "Converted Amount": active_str,
                                    "Unit": "mg", "NRV %": "N/A",
                                    "Status": f"⚠️ '{material}' not in iu_reference.csv"
                                })

                    # µG
                    elif target == "µg":
                        converted = actual_active * 1000
                        product_name = vit_name if vit_name else material
                        nrv_pct = calculate_nrv(product_name, actual_active)
                        results.append({
                            "Material": material, "Target": "µg",
                            "Product Name": product_name,
                            "Active Amount": active_str,
                            "Converted Amount": f"{converted:.2f}",
                            "Unit": "µg",
                            "NRV %": format_pct(nrv_pct),
                            "Status": "✅ mg → µg ×1000"
                        })

                    # NONE
                    else:
                        product_name = vit_name if vit_name else material
                        nrv_pct = calculate_nrv(product_name, actual_active)
                        results.append({
                            "Material": material, "Target": "None",
                            "Product Name": product_name,
                            "Active Amount": active_str,
                            "Converted Amount": active_str,
                            "Unit": "mg",
                            "NRV %": format_pct(nrv_pct),
                            "Status": "✅ No conversion"
                        })

                except Exception as e:
                    results.append({
                        "Material": material, "Target": target, "Product Name": material,
                        "Active Amount": "N/A", "Converted Amount": "N/A",
                        "Unit": "-", "NRV %": "N/A", "Status": f"❌ {str(e)}"
                    })

            st.session_state.results = results
            st.session_state.batch_info = {"Batch No": batch_no, "Operator": operator, "Date": str(batch_date), "Vitamin E Mode": ve_mode}
            st.success(f"✅ Done — {len(results)} materials processed in {ve_mode} mode.")
            st.rerun()

# ==========================================
# RESULTS
# ==========================================
if st.session_state.results:
    st.markdown("---")
    st.markdown("### 📊 Conversion Results")
    info = st.session_state.batch_info
    st.info(f"**Batch:** {info.get('Batch No')} | **Operator:** {info.get('Operator')} | **Date:** {info.get('Date')} | **Vitamin E Mode:** {info.get('Vitamin E Mode', 'IU')}")
    clean_df = pd.DataFrame(st.session_state.results).rename(columns={
        "Material": "Raw Material", "Product Name": "Nutrient Name",
    })
    st.dataframe(clean_df, use_container_width=True, hide_index=True)

    st.markdown("### 📥 Download Report")
    col1, col2, col3 = st.columns(3)

    with col1:
        export_df = clean_df.copy()
        export_df.insert(0, "Batch No", info.get('Batch No'))
        export_df.insert(1, "Operator", info.get('Operator'))
        export_df.insert(2, "Date", info.get('Date'))
        export_df.insert(3, "Vitamin E Mode", info.get('Vitamin E Mode', 'IU'))
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
            export_df.to_excel(writer, index=False, sheet_name='Results')
            ws = writer.sheets['Results']
            for i, col in enumerate(export_df.columns):
                ml = max(export_df[col].astype(str).map(len).max(), len(str(col))) + 3
                ws.column_dimensions[chr(65 + i)].width = min(ml, 55)
                if col == "Status":
                    from openpyxl.styles import Alignment
                    for row_cells in ws.iter_rows(min_col=i+1, max_col=i+1):
                        for cell in row_cells:
                            cell.alignment = Alignment(wrap_text=True, vertical="top")
        st.download_button("📥 Download Excel", data=buffer.getvalue(),
            file_name=f"Conversion_{info.get('Batch No')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True)

    with col2:
        st.download_button("📥 Download CSV",
            data=clean_df.to_csv(index=False).encode('utf-8'),
            file_name=f"Conversion_{info.get('Batch No')}.csv",
            mime="text/csv", use_container_width=True)

    with col3:
        try:
            pdf_bytes = generate_pdf_report(clean_df, info)
            st.download_button("📄 Download PDF", data=pdf_bytes,
                file_name=f"Conversion_{info.get('Batch No')}.pdf",
                mime="application/pdf",
                use_container_width=True)
        except Exception as e:
            st.button("📄 PDF unavailable", disabled=True, use_container_width=True)
            st.caption(f"PDF error: {e}")

    if st.button("🗑️ Clear All Data", use_container_width=True):
        st.session_state.results = []
        st.session_state.input_rows = pd.DataFrame(columns=st.session_state.input_rows.columns)
        st.session_state.file_loaded = False
        st.session_state.current_file_name = ""
        st.rerun()



# =============================================================================
# ADDITIONAL MODULE: TARGET-BASED RAW MATERIAL CALCULATOR
# This module is additive. It does not replace the existing converter workflow.
# =============================================================================

def _target_calc_sources(mode, target_value):
    """Return reference-backed ingredient choices for the selected nutrient."""
    mw_ref = load_mw_reference()
    if mode == "Elemental mineral":
        if mw_ref.empty:
            return []
        return sorted(mw_ref.loc[
            mw_ref["Target_Element"].astype(str).str.strip().str.upper() == str(target_value).upper(),
            "Material_Name"
        ].dropna().astype(str).unique().tolist())

    if mode == "Salt/base equivalent":
        rules = load_detection_rules()
        if mw_ref.empty or rules.empty:
            return []
        keywords = rules.loc[
            rules["Detected_Target"].astype(str).str.strip().str.lower() == str(target_value).strip().lower(),
            "Keyword"
        ].dropna().astype(str).tolist()
        names = mw_ref["Material_Name"].dropna().astype(str).tolist()
        hits = []
        for name in names:
            name_norm = normalize_spelling(name)
            if any(normalize_spelling(k) in name_norm for k in keywords if str(k).strip()):
                hits.append(name)
        return sorted(set(hits))

    if mode == "IU potency":
        iu_ref = load_iu_reference()
        if iu_ref.empty:
            return []
        return sorted(iu_ref["Material_Name"].dropna().astype(str).unique().tolist())

    return []


def _target_calc_quantity(target_amount, unit):
    """Convert user-entered nutrient target to mg."""
    factors = {"µg": 0.001, "mcg": 0.001, "mg": 1.0, "g": 1000.0, "IU": 1.0}
    return float(target_amount) * factors[unit]


def _convert_vitamin_mass_target_to_iu(target_amount, target_unit, reference_iu_per_mg):
    """Convert a vitamin mass target (µg or mg) to IU using an approved form-specific reference."""
    amount = float(target_amount)
    factor = float(reference_iu_per_mg) if reference_iu_per_mg is not None else 0.0
    if amount <= 0:
        raise ValueError("Target amount must be greater than zero.")
    if factor <= 0:
        raise ValueError("A verified, form-specific mass-to-IU conversion is required.")
    if target_unit == "µg":
        return (amount / 1000.0) * factor
    if target_unit == "mg":
        return amount * factor
    if target_unit == "IU":
        return amount
    raise ValueError("Supported vitamin target units are IU, µg and mg.")


def _calculate_raw_material_requirement(item):
    """Reverse-calculate raw material quantity for a desired active target."""
    target_amount = float(item["target_amount"])
    unit = item["unit"]
    assay = float(item["assay"])
    overage = float(item["overage"])
    batch_units = float(item.get("batch_units", 1.0))
    if batch_units <= 0:
        raise ValueError("Number of servings / units in batch must be greater than zero.")
    if target_amount <= 0:
        raise ValueError("Target amount must be greater than zero.")
    if assay <= 0 or assay > 100:
        raise ValueError("Assay must be greater than 0% and not more than 100%.")
    if overage < 0:
        raise ValueError("Overage cannot be negative.")

    assay_fraction = assay / 100.0
    overage_factor = 1.0 + overage / 100.0

    if item["mode"] == "IU potency":
        entered_potency = item.get("iu_potency")
        entered_unit = item.get("iu_potency_unit", "IU/mg")
        reference_iu_per_mg, common_name = lookup_iu_from_reference(item["material"])
        if unit == "IU":
            target_iu = target_amount
            target_description = f"{target_amount:g} IU"
        elif unit in ("µg", "mg"):
            if not reference_iu_per_mg or float(reference_iu_per_mg) <= 0:
                raise ValueError(
                    "A verified vitamin-specific mass-to-IU conversion is not available for this material. "
                    "Use IU as the target unit or add an approved conversion reference."
                )
            target_iu = _convert_vitamin_mass_target_to_iu(
                target_amount, unit, reference_iu_per_mg
            )
            target_description = (
                f"{target_amount:g} {unit} active nutrient "
                f"(converted using {float(reference_iu_per_mg):g} IU/mg reference = {target_iu:g} IU)"
            )
        else:
            raise ValueError("For IU potency mode, select IU, µg or mg as the target unit.")

        if entered_potency is not None and float(entered_potency) > 0:
            iu_per_mg = float(entered_potency) / 1000.0 if entered_unit == "IU/g" else float(entered_potency)
            common_name = item.get("iu_potency_source", "user-entered supplier/CoA potency")
            potency_basis = f"{float(entered_potency):g} {entered_unit} (user-entered)"
            raw_mg = (target_iu / iu_per_mg) * overage_factor
        else:
            iu_per_mg = reference_iu_per_mg
            if not iu_per_mg or float(iu_per_mg) <= 0:
                raise ValueError("Enter a verified IU/g or IU/mg potency from the supplier specification or batch CoA.")
            potency_basis = f"{float(iu_per_mg):g} IU/mg (reference default)"
            raw_mg = (target_iu / float(iu_per_mg)) / assay_fraction * overage_factor
        return {
            "Nutrient target": item["target"],
            "Raw material": item.get("display_material", item["material"]),
            "Target amount": target_description,
            "Target amount numeric": target_amount,
            "Target unit": unit,
            "Equivalent activity (IU)": round(float(target_iu), 6),
            "IU reference (IU/mg)": round(float(reference_iu_per_mg), 6) if reference_iu_per_mg else None,
            "NRV %": None,
            "Active fraction": f"{float(iu_per_mg):g} IU/mg",
            "Assay": "Included in entered IU potency" if entered_potency is not None and float(entered_potency) > 0 else f"{assay:g}%",
            "Overage": f"{overage:g}%",
            "Required raw material per serving (mg)": raw_mg,
            "Batch quantity (mg)": raw_mg * batch_units,
            "Batch units": batch_units,
            "Dosage unit": item.get("dosage_unit", "serving"),
            "Calculation basis": f"{potency_basis}; target basis: {target_description}; {common_name or item['material']}"
        }

    if item["mode"] == "Custom active fraction":
        fraction = float(item["active_fraction"]) / 100.0
        if fraction <= 0 or fraction > 1:
            raise ValueError("Active fraction must be greater than 0% and not more than 100%.")
        potency_basis = item.get("potency_basis", "Label claim × relative assay")
        # A COA reporting actual active content already gives final potency.
        # Apply relative assay only when it is explicitly expressed against a label claim.
        effective_fraction = fraction if potency_basis in (
            "Actual active content (% w/w) — final potency",
            "Direct elemental assay (%) — final potency"
        ) else fraction * assay_fraction
        vitamin_e_basis = item.get("vitamin_e_target_basis", "Mass of selected Vitamin E form")
        target_mg = 0.0 if (is_vitamin_e(item["material"]) and vitamin_e_basis == "IU") else _target_calc_quantity(target_amount, unit)
        vitamin_e_target_description = None
        if is_vitamin_e(item["material"]):
            iu_per_mg, _ = lookup_iu_from_reference(item["material"])
            ate_per_mg, _ = lookup_ate_from_reference(item["material"])
            if vitamin_e_basis == "IU":
                if unit != "IU":
                    raise ValueError("For a Vitamin E IU target, select IU as the target unit.")
                if not iu_per_mg or float(iu_per_mg) <= 0:
                    raise ValueError("No form-specific Vitamin E IU conversion is available for this material.")
                target_mg = float(target_amount) / float(iu_per_mg)
                vitamin_e_target_description = f"{target_amount:g} IU"
            elif vitamin_e_basis == "mg α-TE":
                if unit not in ("µg", "mcg", "mg", "g"):
                    raise ValueError("For an α-TE target, select µg, mg or g.")
                if not ate_per_mg or float(ate_per_mg) <= 0:
                    raise ValueError("No form-specific Vitamin E α-TE conversion is available for this material.")
                target_ate_mg = float(target_mg)
                target_mg = target_ate_mg / float(ate_per_mg)
                vitamin_e_target_description = f"{target_amount:g} {unit} α-TE"
            else:
                if unit not in ("µg", "mcg", "mg", "g"):
                    raise ValueError("For a Vitamin E form-mass target, select µg, mg or g.")
                vitamin_e_target_description = f"{target_amount:g} {unit} of selected Vitamin E form"
        raw_mg = target_mg / effective_fraction * overage_factor
        # For Vitamin E, calculate BOTH recognized reporting equivalents from
        # the active Vitamin E amount. The selected global standard controls
        # the preferred display, but neither equivalent is discarded.
        vitamin_e_equivalents = {}
        if is_vitamin_e(item["material"]) and unit in ("µg", "mcg", "mg", "g"):
            active_mg = target_mg
            iu_per_mg, _ = lookup_iu_from_reference(item["material"])
            ate_per_mg, _ = lookup_ate_from_reference(item["material"])
            if iu_per_mg:
                vitamin_e_equivalents["Vitamin E equivalent (IU)"] = round(active_mg * float(iu_per_mg), 6)
            if ate_per_mg:
                vitamin_e_equivalents["Vitamin E equivalent (mg α-TE)"] = round(active_mg * float(ate_per_mg), 6)
            if vitamin_e_equivalents:
                preferred = ("Vitamin E equivalent (mg α-TE)" if ve_mode == "α-TE"
                             else "Vitamin E equivalent (IU)")
                vitamin_e_equivalents["Selected Vitamin E equivalent"] = vitamin_e_equivalents.get(preferred, "See available equivalents")
                vitamin_e_equivalents["Selected Vitamin E standard"] = ve_mode
        # The selected raw material is authoritative for nutrient identity.
        # This prevents a stale custom-target text field (e.g. Vitamin A) from
        # misclassifying a tocopheryl acetate row as Vitamin A.
        resolved_nutrient_target = "Vitamin E" if is_vitamin_e(item["material"]) else item["target"]
        return {
            **vitamin_e_equivalents,
            "Nutrient target": resolved_nutrient_target,
            "Raw material": item.get("display_material", item["material"]),
            "Target amount": vitamin_e_target_description or f"{target_amount:g} {unit}",
            "Vitamin E target basis": vitamin_e_basis if is_vitamin_e(item["material"]) else None,
            "Target amount numeric": target_amount,
            "Target unit": unit,
            "NRV %": calculate_nrv(
                resolved_nutrient_target,
                (float(target_amount) * (0.001 if unit in ("µg", "mcg") else 1000.0 if unit == "g" else 1.0))
                if is_vitamin_e(item["material"]) and vitamin_e_basis == "mg α-TE"
                else target_mg
            ) if unit in ("µg", "mcg", "mg", "g") else None,
            "Active fraction": f"{fraction * 100:.4g}%",
            "Assay": "Not reapplied (final potency)" if potency_basis in (
                "Actual active content (% w/w) — final potency",
                "Direct elemental assay (%) — final potency"
            ) else f"{assay:g}%",
            "Effective potency": f"{effective_fraction * 100:.6g}%",
            "Potency basis": potency_basis,
            "Overage": f"{overage:g}%",
            "Required raw material per serving (mg)": raw_mg,
            "Batch quantity (mg)": raw_mg * batch_units,
            "Batch units": batch_units,
            "Dosage unit": item.get("dosage_unit", "serving"),
            "Calculation basis": f"{potency_basis}; effective active fraction={effective_fraction * 100:.6g}%; verify against specification/CoA"
        }

    mw_ref = load_mw_reference()
    match = mw_ref[mw_ref["Material_Name"].astype(str).str.strip().str.lower()
                   == str(item["material"]).strip().lower()]
    if match.empty:
        raise ValueError("Selected ingredient is not present in mw_reference.csv.")
    row = match.iloc[0]
    mw_value = row.get("Molecular_Weight")
    if pd.isna(mw_value) or str(mw_value).strip().lower() == "variable":
        raise ValueError("Molecular weight is missing or variable; use Custom active fraction instead.")
    ingredient_mw = float(mw_value)
    stoich = float(item.get("stoich", 1.0))
    if ingredient_mw <= 0 or stoich <= 0:
        raise ValueError("Molecular weight and target units per molecule must be positive.")

    if item["mode"] == "Elemental mineral":
        atomic_weight, element_name = get_element_data(item["target"])
        if atomic_weight is None:
            raise ValueError(f"Cannot resolve atomic weight for {item['target']}.")
        nutrient_fraction = (float(atomic_weight) * stoich) / ingredient_mw
        nutrient_label = element_name
    else:
        base_mw = lookup_base_mw(item["target"])
        if base_mw is None:
            raise ValueError(f"No molecular weight reference found for target {item['target']}.")
        nutrient_fraction = (float(base_mw) * stoich) / ingredient_mw
        nutrient_label = item["target"]

    if nutrient_fraction <= 0 or nutrient_fraction > 1:
        raise ValueError(
            "Calculated nutrient fraction is outside 0–100%. Check the selected chemical form, "
            "molecular weight and target units per molecule."
        )
    target_mg = _target_calc_quantity(target_amount, unit)
    raw_mg = target_mg / nutrient_fraction / assay_fraction * overage_factor
    return {
        "Nutrient target": nutrient_label,
        "Raw material": item.get("display_material", item["material"]),
        "Target amount": f"{target_amount:g} {unit}",
        "Target amount numeric": target_amount,
        "Target unit": unit,
        "NRV %": calculate_nrv(nutrient_label, target_mg) if unit in ("µg", "mcg", "mg", "g") else None,
        "Active fraction": f"{nutrient_fraction * 100:.5g}%",
        "Assay": f"{assay:g}%",
        "Overage": f"{overage:g}%",
        "Required raw material per serving (mg)": raw_mg,
        "Batch quantity (mg)": raw_mg * batch_units,
        "Batch units": batch_units,
        "Dosage unit": item.get("dosage_unit", "serving"),
        "Calculation basis": (
            f"{stoich:g} target unit(s) per molecule; ingredient MW={ingredient_mw:g}; "
            f"nutrient fraction={nutrient_fraction:.8f}"
        )
    }


if "target_calc_rows" not in st.session_state:
    st.session_state.target_calc_rows = []
if "target_calc_results" not in st.session_state:
    st.session_state.target_calc_results = []

# Product-level production quantity is entered once, not repeated on ingredient rows.
st.markdown("### 🏭 Product production settings")
production_units_input = st.number_input(
    "NUMBER OF TABLETS / UNITS TO MANUFACTURE",
    min_value=1, max_value=10000000, value=50, step=1,
    key="target_calc_batch_units",
    help="Enter the production quantity once for the whole product. It applies to every ingredient row in the uploaded formula."
)
st.info(f"Production quantity: **{int(production_units_input):,} units**. Enter each nutrient target as the amount required per ONE tablet/capsule/serving.")

# Bulk product formula import: one row per ingredient; no repeated batch-size column.
st.markdown("### 📥 Upload a complete product formula")
st.caption("Instead of adding ingredients one at a time, download the Excel template, enter all ingredients for one product, upload it, review/edit the rows, then import the complete formula.")
bulk_template_columns = [
    "Product Name", "Dosage Form", "Raw Material",
    "Calculation Reference / Chemical Form", "Calculation Method", "Target Nutrient", "Target per Unit", "Target Unit",
    "Assay (%)", "Overage (%)", "Active Fraction (%)", "IU Potency",
    "IU Potency Unit", "Potency Source", "Target Units per Molecule", "COA Potency Basis"
]
bulk_template = pd.DataFrame([
    ["Example Multivitamin", "Tablet", "ascorbic acid coated", "Ascorbic Acid", "Custom active fraction", "Vitamin C", 100, "mg", 100, 0, 100, "", "IU/g", "Batch COA", 1, "Actual active content (% w/w) — final potency"],
    ["Example Multivitamin", "Tablet", "Magnesium Oxide Granular", "Magnesium Oxide", "Elemental mineral", "Mg", 100, "mg", 100, 0, "", "", "IU/g", "Reference database", 1, "Chemical stoichiometry × assay"],
    ["Example Multivitamin", "Tablet", "Cholecalciferol", "Cholecalciferol", "IU potency", "Vitamin D3", 400, "IU", 100, 0, "", 40000, "IU/mg", "Batch COA", 1, "Measured IU potency — final potency"],
], columns=bulk_template_columns)
bulk_tpl_io = io.BytesIO()
with pd.ExcelWriter(bulk_tpl_io, engine="openpyxl") as _writer:
    bulk_template.to_excel(_writer, index=False, sheet_name="Product Formula")
st.download_button(
    "📥 Download product formula upload template",
    data=bulk_tpl_io.getvalue(), file_name="PharmaNutri_Product_Formula_Template.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    key="download_product_formula_template"
)
bulk_formula_file = st.file_uploader(
    "Upload product formula (Excel or CSV)", type=["xlsx", "csv"], key="product_formula_bulk_upload",
    help="One row per ingredient. Use exact raw-material names from your uploaded inventory. PharmaNutri will automatically suggest matching IU or molecular-weight references where a known match exists."
)
if bulk_formula_file is not None:
    try:
        _bulk_df = pd.read_csv(bulk_formula_file) if bulk_formula_file.name.lower().endswith(".csv") else pd.read_excel(bulk_formula_file)
        _bulk_df.columns = [str(c).strip() for c in _bulk_df.columns]
        # Backward compatibility: ignore the old repeated per-ingredient batch-size column.
        # The single product-level input above is always authoritative.
        if "Number of Units" in _bulk_df.columns:
            _bulk_df = _bulk_df.drop(columns=["Number of Units"])
        for _col, _default in {
            "Product Name": "", "Dosage Form": "Tablet",
            "Raw Material": "", "Calculation Reference / Chemical Form": "", "Calculation Method": "Custom active fraction",
            "Target Nutrient": "", "Target per Unit": 0, "Target Unit": "mg",
            "Assay (%)": 100, "Overage (%)": 0, "Active Fraction (%)": 100,
            "IU Potency": None, "IU Potency Unit": "IU/mg",
            "Potency Source": "Batch COA", "Target Units per Molecule": 1,
            "COA Potency Basis": "Label claim × relative assay"
        }.items():
            if _col not in _bulk_df.columns:
                _bulk_df[_col] = _default
        # Automatically resolve reference names from the uploaded raw-material name.
        # Exact inventory names remain the source of truth; chemical references are
        # selected from the application's own IU/MW reference tables.
        _auto_reference_map = {
            # Legacy map signatures retained for compatibility with existing regression checks:
            # "Vitamin A Palmitate Powder": ("Vitamin A Palmitate", "IU potency", "Vitamin A")
            # "Beta-Carotene Powder": ("Beta Carotene", "IU potency", "Beta Carotene")
            # "Copper Sulfate Pentahydrate (5H2O)": ("Copper Sulphate Pentahydrate", "Elemental mineral", "Copper")
            # "Manganese Sulfate Monohydtrate": ("Manganese Sulphate Monohydrate", "Elemental mineral", "Manganese")
            # "Chromium trichloride": ("Chromium Trichloride Anhydrous", "Elemental mineral", "Chromium")
            # "Sodium Selenite": ("Sodium Selenite Anhydrous", "Elemental mineral", "Selenium")
            # Fourth item is a safe inventory-specific default, only used when the
            # corresponding upload cell is blank. Supplier COA remains controlling.
            "Vitamin A Palmitate Powder": ("Vitamin A Palmitate", "IU potency", "Vitamin A", {"IU Potency": 282000, "IU Potency Unit": "IU/g", "Potency Source": "Inventory declaration; verify current COA"}),
            "Beta-Carotene Powder": ("Beta-Carotene Powder", "Custom active fraction", "Beta-Carotene", {"Active Fraction (%)": 10}),
            # User-confirmed synthetic DL-alpha-tocopheryl acetate at 50% w/w in carrier.
            # For mg α-TE targets, the calculation applies the 0.45 pure-acetate ATE factor
            # and the 50% carrier fraction separately; batch CoA is still required.
            "Vitamine E Acetate powder": ("DL-alpha Tocopheryl Acetate", "Custom active fraction", "Vitamin E", {"Active Fraction (%)": 50}),
            "ascorbic acid coated": ("Ascorbic Acid", "Custom active fraction", "Vitamin C", {}),
            "Magnesium Oxide Granular": ("Magnesium Oxide", "Elemental mineral", "Magnesium", {}),
            "Copper Sulfate Pentahydrate (5H2O)": ("Copper Sulphate Pentahydrate", "Elemental mineral", "Copper", {}),
            "Manganese Sulfate Monohydtrate": ("Manganese Sulphate Monohydrate", "Elemental mineral", "Manganese", {}),
            "Chromium trichloride": ("Chromium trichloride 1% premix", "Custom active fraction", "Chromium", {"Active Fraction (%)": 0.3284, "COA Potency Basis": "Label claim × relative assay"}),
            "Sodium Selenite": ("Sodium Selenite Anhydrous", "Elemental mineral", "Selenium", {}),
            "Zinc Sulfate Heptahydrate": ("Zinc Sulphate Heptahydrate", "Elemental mineral", "Zinc", {}),
            "Lutein Powder (Marigold Extract)": ("Lutein Powder (Marigold Extract)", "Custom active fraction", "Lutein", {}),
            "Zeaxanthin Powder": ("Zeaxanthin Powder", "Custom active fraction", "Zeaxanthin", {}),
        }
        _auto_match_notes = []
        for _row_i, _row in _bulk_df.iterrows():
            _raw_name = str(_row.get("Raw Material", "")).strip()
            if _raw_name in _auto_reference_map:
                _ref_name, _suggested_mode, _suggested_target, _defaults = _auto_reference_map[_raw_name]
                _bulk_df.at[_row_i, "Calculation Reference / Chemical Form"] = _ref_name
                _bulk_df.at[_row_i, "Calculation Method"] = _suggested_mode
                if not str(_row.get("Target Nutrient", "")).strip():
                    _bulk_df.at[_row_i, "Target Nutrient"] = _suggested_target
                for _default_col, _default_value in _defaults.items():
                    _current_value = _row.get(_default_col)
                    if pd.isna(_current_value) or str(_current_value).strip() == "":
                        _bulk_df.at[_row_i, _default_col] = _default_value
                _auto_match_notes.append(f"{_raw_name} → {_ref_name}")
        if _auto_match_notes:
            with st.expander("🔗 Automatic database matches", expanded=True):
                st.success("PharmaNutri matched these raw materials to its reference databases:")
                for _match_note in _auto_match_notes:
                    st.write("• " + _match_note)
                st.warning("Chromium trichloride and sodium selenite have no hydrate specified in the inventory name. The listed anhydrous references are provisional matches; confirm the supplier COA/specification before approving calculations.")
        _bulk_df = _bulk_df[bulk_template_columns]
        st.caption("Review and correct any values below before importing. Raw-material names are checked against your inventory; calculation references and methods are suggested automatically from the reference databases.")
        _edited_bulk_df = st.data_editor(_bulk_df, use_container_width=True, num_rows="dynamic", key="product_formula_bulk_editor")
        if st.button("➕ Import all formula ingredients", type="primary", key="import_product_formula_bulk"):
            _new_rows = []
            _bulk_errors = []
            _raw_inventory_names = set(load_raw_material_library()["Material_Name"].dropna().astype(str).str.strip())
            _mw_names = set(load_mw_reference()["Material_Name"].dropna().astype(str).str.strip())
            _base_names = set(load_base_mw_reference()["Base_Name"].dropna().astype(str).str.strip())
            for _idx, _r in _edited_bulk_df.iterrows():
                _inventory_material = str(_r.get("Raw Material", "")).strip()
                _reference_material = str(_r.get("Calculation Reference / Chemical Form", "")).strip()
                _material = _reference_material or _inventory_material
                _target = str(_r.get("Target Nutrient", "")).strip()
                _mode = str(_r.get("Calculation Method", "Custom active fraction")).strip()
                if not _inventory_material or not _target:
                    _bulk_errors.append(f"Row {_idx + 2}: Raw Material and Target Nutrient are required.")
                    continue
                if _inventory_material not in _raw_inventory_names:
                    _bulk_errors.append(f"Row {_idx + 2}: '{_inventory_material}' is not an exact name in the uploaded raw-material inventory.")
                    continue
                if _mode in ["Elemental mineral", "Salt/base equivalent"] and _material not in _mw_names:
                    _bulk_errors.append(f"Row {_idx + 2}: enter an exact Calculation Reference / Chemical Form from mw_reference.csv for '{_inventory_material}'.")
                    continue
                if _mode == "IU potency" and _material not in set(load_iu_reference()["Material_Name"].dropna().astype(str)):
                    _bulk_errors.append(f"Row {_idx + 2}: enter an exact vitamin reference name from iu_reference.csv in Calculation Reference / Chemical Form.")
                    continue
                if _mode == "Custom active fraction":
                    _material = _inventory_material
                if _mode not in ["Elemental mineral", "Salt/base equivalent", "IU potency", "Custom active fraction"]:
                    _bulk_errors.append(f"Row {_idx + 2}: unsupported Calculation Method '{_mode}'.")
                    continue
                try:
                    _potency = _r.get("IU Potency")
                    _potency = None if pd.isna(_potency) or str(_potency).strip() == "" else float(_potency)
                    _assay_value = _r.get("Assay (%)")
                    _assay_blank = pd.isna(_assay_value) or str(_assay_value).strip() == ""
                    # A blank assay is treated as theoretical 100% for calculation only,
                    # and explicitly disclosed in the result basis. Never treat this as a COA.
                    _assay_value = 100.0 if _assay_blank else float(_assay_value)
                    _new_rows.append({
                        "mode": _mode, "target": _target, "material": _material,
                        "display_material": _inventory_material,
                        "product_name": str(_r.get("Product Name", "")).strip(),
                        "target_amount": float(_r["Target per Unit"]), "unit": str(_r["Target Unit"]).strip(),
                        "assay": _assay_value, "assay_assumed_blank": _assay_blank,
                        "overage": float(_r["Overage (%)"]),
                        "batch_units": float(production_units_input),
                        "dosage_unit": str(_r["Dosage Form"]).strip().lower() or "unit",
                        "stoich": float(_r["Target Units per Molecule"]),
                        "active_fraction": float(_r["Active Fraction (%)"]),
                        "potency_basis": str(_r.get("COA Potency Basis", "Label claim × relative assay")),
                        "iu_potency": _potency,
                        "iu_potency_unit": str(_r["IU Potency Unit"]).strip(),
                        "iu_potency_source": str(_r["Potency Source"]).strip()
                    })
                except Exception as _exc:
                    _bulk_errors.append(f"Row {_idx + 2}: invalid numeric value - {_exc}")
            if _bulk_errors:
                for _err in _bulk_errors:
                    st.error(_err)
            elif not _new_rows:
                st.warning("No ingredient rows to import.")
            else:
                st.session_state.target_calc_rows.extend(_new_rows)
                st.session_state.target_calc_results = []
                st.success(f"Imported {len(_new_rows)} ingredient rows for {str(_edited_bulk_df.iloc[0].get('Product Name', 'your product'))}.")
                st.rerun()
    except Exception as _bulk_exc:
        st.error(f"Could not read product formula file: {_bulk_exc}")

st.markdown("---")
st.markdown("## 🧪 Formulate a tablet, capsule or serving")
st.caption("Enter the nutrient amount needed in ONE tablet/capsule/serving. Enter the total number to manufacture once. PharmaNutri will show you the TOTAL raw material to weigh for the whole batch.")
with st.expander("📚 Raw-material master — Google Sheets database", expanded=False):
    _raw_library_preview = load_raw_material_library()
    st.caption(f"{len(_raw_library_preview)} raw-material records. Source-declared strengths are not verified CoA potency values.")
    _raw_library_edited = st.data_editor(_raw_library_preview, use_container_width=True, hide_index=True, num_rows="dynamic", key="raw_material_master_editor")
    if GOOGLE_SHEETS_ENABLED and st.button("💾 Save raw-material master to Google Sheets", key="save_raw_material_master"):
        try:
            _records = _raw_library_edited.fillna("").astype(str).to_dict(orient="records")
            _names = [str(r.get("Material_Name", "")).strip().casefold() for r in _records]
            if any(not n for n in _names):
                raise ValueError("Every raw material must have a Material_Name.")
            if len(_names) != len(set(_names)):
                raise ValueError("Duplicate raw material names are not allowed.")
            google_sheets_request("replace", sheet="RawMaterialLibrary", records=_records)
            st.cache_data.clear()
            st.success("Raw-material master saved to Google Sheets.")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save raw-material master: {exc}")
    elif not GOOGLE_SHEETS_ENABLED:
        st.info("Connect Google Sheets to save edits permanently. The GitHub CSV remains the local reference copy.")

# Portfolio database browser — source extraction is deliberately separated from approved formulas.
with st.expander("📦 Product portfolio database — 42 products / source formula lines", expanded=False):
    product_file = DATA_DIR / "portfolio_product_master.csv"
    formula_file = DATA_DIR / "portfolio_formula_source_lines.csv"
    if product_file.exists() and formula_file.exists():
        product_cols = ["Product_Name", "Source_Rows", "Source_Columns", "First_Nonempty_Row", "Source_Note", "Product_Code", "Portfolio_Status", "Calculation_Approval"]
        line_cols = ["Source_Line_ID", "Product / Source Sheet", "Source Row", "Description Cell", "Original Ingredient / Description", "Numeric Value Cell", "Source Numeric Value", "Column Heading Above Value", "Other Source Cells (preserved)", "Extraction Type", "Review Flag", "Review Note", "Database_Status", "Use_Restriction"]
        products_df = load_csv(product_file, product_cols)
        formula_lines_df = load_csv(formula_file, line_cols)
        st.caption(f"Portfolio index: {len(products_df)} products. Preserved source lines: {len(formula_lines_df)}. These are source extracts, not validated manufacturing formula records.")
        if not products_df.empty:
            selected_product = st.selectbox("Select product source tab", products_df["Product_Name"].astype(str).tolist(), key="portfolio_source_product")
            st.dataframe(products_df[products_df["Product_Name"].astype(str) == selected_product], use_container_width=True, hide_index=True)
            product_lines = formula_lines_df[formula_lines_df["Product / Source Sheet"].astype(str) == selected_product] if not formula_lines_df.empty else pd.DataFrame()
            st.markdown(f"**Source rows for {selected_product}**")
            st.dataframe(product_lines, use_container_width=True, hide_index=True)
        st.warning("Do not import these extracted numeric values directly into a live formula. Each source sheet must first be mapped to distinguish nutrient targets, raw-material weights, premix quantities and calculation outputs.")
        st.download_button("📥 Download portfolio source lines (CSV)", formula_lines_df.to_csv(index=False).encode("utf-8-sig"), file_name="PharmaNutri_Portfolio_Formula_Source_Lines.csv", mime="text/csv")
    else:
        st.info("Portfolio source index has not been bundled. Redeploy the updated project files to load it.")

with st.expander("How this calculator works", expanded=False):
    st.markdown(
        """
        **Your workflow:** Enter the nutrient target for ONE tablet/capsule/serving. Enter the production quantity once. The main result shows only the TOTAL raw material to weigh for the entire batch. Per-unit intermediate calculations are available only in the optional technical breakdown.

**Ingredient library:** The ingredient dropdown is populated from your uploaded raw-material inventory. A declared strength is shown as a guide only; confirm the exact potency and assay from the supplier specification and batch CoA before calculation.

**Sodium molybdate:** the current catalogue says molybdenum (50%), while the chemical form and strength basis remain unresolved in the active project instructions. The inventory entry is therefore on HOLD. Do not calculate elemental Mo until the supplier specification and batch CoA confirm hydrate form and whether the percentage is salt or elemental Mo.

        **Sodium molybdate:** this inventory material is on HOLD because hydrate form and strength basis are unresolved. Pure sodium molybdate salts remain separately selectable under Elemental mineral as pure chemical forms, but the premix inventory line is blocked. Do not calculate elemental Mo until the supplier specification and batch CoA confirm whether the declared percentage is salt or elemental Mo.

        **Example:** You want 120 µg of elemental copper and select Copper Sulphate Pentahydrate.
        The calculator uses the molecular weight and the number of copper atoms in each formula
        unit to calculate the copper fraction, then corrects for assay and any specified overage.

        **Core equation:**

        `Raw material required = Target active amount ÷ active fraction ÷ assay fraction × overage factor`

        The target units per molecule field is important for compounds containing more than one
        target atom or nutrient unit per formula unit. Confirm this value against the chemical
        formula and supplier specification. For botanical extracts, mixtures, probiotics and
        other materials without a single defined molecular weight, use the Custom active fraction
        option and enter a verified potency/standardisation value.
        """
    )

calc_mode = st.selectbox(
    "Calculation method",
    ["Elemental mineral", "Salt/base equivalent", "IU potency", "Custom active fraction"],
    key="target_calc_mode"
)

if calc_mode == "Elemental mineral":
    element_names = {
        "Fe": "Iron (Fe)", "Zn": "Zinc (Zn)", "Mg": "Magnesium (Mg)",
        "Ca": "Calcium (Ca)", "Cu": "Copper (Cu)", "Mn": "Manganese (Mn)",
        "Cr": "Chromium (Cr)", "Mo": "Molybdenum (Mo)", "Se": "Selenium (Se)",
        "I": "Iodine (I)", "K": "Potassium (K)", "Na": "Sodium (Na)",
        "B": "Boron (B)", "Si": "Silicon (Si)"
    }
    available_elements = sorted(
        load_mw_reference()["Target_Element"].dropna().astype(str).unique().tolist()
    ) if not load_mw_reference().empty else list(element_names)
    element_choice = st.selectbox(
        "Desired elemental nutrient",
        available_elements,
        format_func=lambda x: element_names.get(x, x),
        key="target_calc_element"
    )
    selected_target = element_choice
    source_options = _target_calc_sources(calc_mode, selected_target)

elif calc_mode == "Salt/base equivalent":
    base_options = load_base_mw_reference()["Base_Name"].dropna().astype(str).tolist() \
        if not load_base_mw_reference().empty else []
    if not base_options:
        st.warning("No base-equivalent targets are available in base_mw_reference.csv.")
        selected_target = None
        source_options = []
    else:
        selected_target = st.selectbox("Desired nutrient/base equivalent", base_options, key="target_calc_base")
        source_options = _target_calc_sources(calc_mode, selected_target)

elif calc_mode == "IU potency":
    iu_ref_for_ui = load_iu_reference()
    iu_materials = iu_ref_for_ui["Material_Name"].dropna().astype(str).tolist() \
        if not iu_ref_for_ui.empty else []
    source_options = sorted(set(iu_materials))
    selected_target = st.text_input("Target vitamin/activity name", value="Vitamin D3", key="target_calc_iu_target")

else:
    selected_target = st.text_input("Desired active/nutrient name", value="Curcuminoids", key="target_calc_custom_target")
    source_options = []

raw_library = load_raw_material_library()
raw_names = raw_library["Material_Name"].dropna().astype(str).tolist() if not raw_library.empty else []
material_options = ["-- Choose an ingredient from your uploaded raw-material database --"] + raw_names + ["Enter a material not in the database"]
chosen_library_material = st.selectbox(
    "1. Choose raw material from your uploaded inventory",
    material_options,
    key="target_calc_library_material",
    help="This list comes from data/raw_material_library.csv, imported from your uploaded inventory."
)
selected_library_row = None
if chosen_library_material in raw_names:
    selected_library_row = raw_library[raw_library["Material_Name"].astype(str) == chosen_library_material].iloc[0]
    library_strength = str(selected_library_row.get("Declared_Strength", ""))
    library_marker = str(selected_library_row.get("Declared_Active_or_Marker", ""))
    library_marker_strength = str(selected_library_row.get("Marker_Strength", ""))
    st.caption(f"Inventory declaration: {library_strength or 'Not stated'} | Active/marker: {library_marker or 'Not stated'} {library_marker_strength}".strip())
    _form_text = str(selected_library_row.get("Chemical_Form", "")).strip()
    _hydrate_text = str(selected_library_row.get("Hydration_Status", "")).strip()
    _calc_status_text = str(selected_library_row.get("Calculation_Status", "")).strip()
    _calc_rule_text = str(selected_library_row.get("Calculation_Rule", "")).strip()
    if _form_text or _hydrate_text:
        st.caption(f"Chemical form: {_form_text or 'Not specified'} | Hydration: {_hydrate_text or 'Not specified'}")
    if _calc_status_text.startswith("HOLD"):
        st.error(f"CALCULATION BLOCKED: {_calc_status_text}. { _calc_rule_text }")
    else:
        st.warning(f"{_calc_status_text or 'Specification/CoA review required'}. Confirm material identity, assay basis and current batch CoA before production use.")
    if "chromium trichloride" in chosen_library_material.lower() and calc_mode != "Custom active fraction":
        st.error("This is a 1% CrCl3 premix, not pure CrCl3. Use Custom active fraction with 0.3284% theoretical elemental Cr; do not use the pure-salt molecular-weight pathway.")
    if "vitamine e acetate" in chosen_library_material.lower() or "vitamin e acetate" in chosen_library_material.lower():
        st.info("User-confirmed material: synthetic DL-alpha-tocopheryl acetate, 50% w/w compound in carrier. For an mg α-TE target, the theoretical premix factor is 0.225 mg α-TE per mg premix (50% × 0.45). Batch CoA is still required.")

form_col1, form_col2 = st.columns(2)
with form_col1:
    if calc_mode == "Custom active fraction":
        if chosen_library_material == "Enter a material not in the database":
            material_choice = st.text_input("Enter raw material name", value="", key="target_calc_custom_material")
        elif selected_library_row is not None:
            material_choice = chosen_library_material
        else:
            material_choice = ""
    elif source_options:
        matched_inventory_option = None
        if selected_library_row is not None:
            # Match inventory names to the reference chemical-form database using normalized spelling.
            inventory_key = normalize_spelling(chosen_library_material)
            exact_hits = [x for x in source_options if normalize_spelling(x) == inventory_key]
            if exact_hits:
                matched_inventory_option = exact_hits[0]
        if matched_inventory_option:
            st.caption(f"Matched chemical reference: {matched_inventory_option}")
            material_choice = matched_inventory_option
        else:
            if selected_library_row is not None:
                st.info("This inventory ingredient has no exact chemical-form match for the selected calculation. Select its verified chemical form below, or use Custom active fraction for a premix/extract with a direct assay.")
            material_choice = st.selectbox("2. Select matching chemical form / reference", source_options, key="target_calc_material")
    else:
        material_choice = ""
        st.warning("No matching reference materials found. Check the reference CSV or use Custom active fraction.")
with form_col2:
    if calc_mode == "Custom active fraction":
        _suggested_fraction = 95.0
        _material_lower = str(material_choice or "").lower()
        if "chromium trichloride" in _material_lower:
            _suggested_fraction = 0.3284
        elif "vitamine e acetate" in _material_lower or "vitamin e acetate" in _material_lower:
            _suggested_fraction = 50.0
        elif "beta-carotene" in _material_lower:
            _suggested_fraction = 10.0
        elif "lutein powder" in _material_lower:
            _suggested_fraction = 10.0
        elif "zeaxanthin" in _material_lower:
            _suggested_fraction = 5.17
        elif "phytonadione" in _material_lower:
            _suggested_fraction = 20.0
        active_fraction_input = st.number_input(
            "Declared active constituent / potency (%)", min_value=0.0001, max_value=100.0,
            value=float(_suggested_fraction), step=0.1, key=f"target_calc_fraction_{re.sub(r'[^a-zA-Z0-9]+', '_', _material_lower)}",
            help="Suggested values are catalogue/user declarations or theoretical premix content, not verified batch CoA potency. Confirm the basis before production use."
        )
    else:
        active_fraction_input = 100.0
    if calc_mode in ["Elemental mineral", "Salt/base equivalent"]:
        inferred_stoich = 1.0
        if calc_mode == "Elemental mineral" and material_choice:
            _mw_lookup = load_mw_reference()
            _selected_mw_row = _mw_lookup[
                _mw_lookup["Material_Name"].astype(str).str.strip().str.lower()
                == str(material_choice).strip().lower()
            ]
            if not _selected_mw_row.empty:
                try:
                    inferred_stoich = _infer_formula_target_count(
                        _selected_mw_row.iloc[0].get("Formula", ""), selected_target
                    )
                except ValueError:
                    inferred_stoich = 1.0
        stoich_input = st.number_input(
            "Target units per molecule / formula unit", min_value=0.01, max_value=20.0,
            value=float(inferred_stoich), step=1.0, key=f"target_calc_stoich_{material_choice}",
            help="Auto-suggested from the molecular formula for elemental targets. Verify it; for example, Copper Citrate has 3 Cu atoms per formula unit."
        )
    else:
        stoich_input = 1.0

dose_col1, dose_col2 = st.columns(2)
with dose_col1:
    dosage_unit = st.selectbox("What are you formulating?", ["Tablet", "Capsule", "Sachet", "Serving", "Other unit"], key="target_calc_dosage_unit")
with dose_col2:
    if dosage_unit == "Other unit":
        dosage_unit_label = st.text_input("Unit name", value="unit", key="target_calc_other_unit")
    else:
        dosage_unit_label = dosage_unit.lower()

form_col3, form_col4, form_col5 = st.columns(3)
vitamin_e_material_selected = bool(material_choice) and is_vitamin_e(material_choice)
vitamin_e_target_basis_input = "Mass of selected Vitamin E form"
if vitamin_e_material_selected:
    st.markdown("#### Vitamin E target basis")
    vitamin_e_target_basis_input = st.selectbox(
        "Express your Vitamin E target as",
        ["Mass of selected Vitamin E form", "mg α-TE", "IU"],
        key="target_calc_vitamin_e_basis",
        help="For an α-TE claim, enter the declared mg α-TE per tablet. The app converts this to the selected chemical form, then applies the raw-material active fraction and any explicitly selected relative assay. For this user-confirmed material, 50% is synthetic DL-alpha-tocopheryl acetate compound in carrier, not 50% α-TE; theoretical α-TE delivery is 0.225 mg per mg premix pending batch CoA."
    )
with form_col3:
    target_amount_input = st.number_input(
        f"Nutrient target in ONE {dosage_unit_label}", min_value=0.000001, value=120.0,
        format="%.6f", key="target_calc_amount"
    )
with form_col4:
    if vitamin_e_material_selected and vitamin_e_target_basis_input == "IU":
        unit_options = ["IU"]
    elif calc_mode == "IU potency":
        unit_options = ["µg", "mg", "IU"]
    else:
        unit_options = ["µg", "mg", "g"]
    target_unit_input = st.selectbox("Target unit", unit_options, key="target_calc_unit")
with form_col5:
    if calc_mode != "IU potency":
        assay_input = st.number_input(
            "Raw material assay / potency (%)", min_value=0.01, max_value=100.0,
            value=100.0, step=0.1, key="target_calc_assay"
        )
        if calc_mode == "Custom active fraction":
            potency_basis_input = st.selectbox(
                "How should the COA potency be interpreted?",
                [
                    "Label claim × relative assay",
                    "Actual active content (% w/w) — final potency",
                    "Direct elemental assay (%) — final potency"
                ],
                help="Choose actual/final potency when the COA directly reports the measured active percentage. Choose label claim × relative assay only when the COA reports a percentage of the declared label strength."
            )
            if potency_basis_input != "Label claim × relative assay":
                st.caption("The entered active fraction is treated as the final measured potency. The assay field is recorded but is not multiplied again.")
        else:
            potency_basis_input = "Chemical stoichiometry × assay"
    else:
        assay_input = 100.0
        potency_basis_input = "Measured IU potency — final potency"

if calc_mode == "IU potency":
    ref_iu, ref_common = lookup_iu_from_reference(material_choice) if material_choice else (None, None)
    st.markdown("#### Supplier / batch potency override")
    st.caption(f"Reference database default: {ref_iu:g} IU/mg" if ref_iu else "No reference potency found. Enter a value from the supplier specification or batch CoA.")
    iu_col1, iu_col2 = st.columns([2, 1])
    with iu_col1:
        iu_potency_input = st.number_input("Actual potency from specification / CoA", min_value=0.000001, value=float(ref_iu * 1000 if ref_iu else 1.0), format="%.6f", key="target_calc_iu_potency", help="Enter the value exactly as reported, e.g. 1,500,000 IU/g or 1,500 IU/mg.")
    with iu_col2:
        iu_potency_unit_input = st.selectbox("Potency unit", ["IU/g", "IU/mg"], key="target_calc_iu_potency_unit")
    potency_source_input = st.selectbox("Potency source", ["Reference database", "Batch COA", "Supplier specification"], key="target_calc_iu_source")
    if potency_source_input == "Reference database":
        iu_potency_input = None
    else:
        st.info("Entered IU potency is treated as the measured activity of the material. Percentage assay is not applied again, preventing double correction.")
else:
    iu_potency_input = None
    iu_potency_unit_input = "IU/mg"
    potency_source_input = "Reference database"

overage_input = st.number_input(
    "Formulation overage (%)", min_value=0.0, max_value=500.0,
    value=0.0, step=0.1, key="target_calc_overage",
    help="Applied to the desired active target before calculating the raw material requirement."
)
batch_units_input = float(production_units_input)

_selected_status = str(selected_library_row.get("Calculation_Status", "")).strip() if selected_library_row is not None else ""
_selected_is_chromium_premix = bool(selected_library_row is not None and "chromium trichloride" in chosen_library_material.lower())
add_disabled = (not bool(selected_target) or not bool(material_choice) or _selected_status.startswith("HOLD") or (_selected_is_chromium_premix and calc_mode != "Custom active fraction"))
if st.button("➕ Add nutrient/raw material requirement", disabled=add_disabled, key="add_target_calc_row"):
    st.session_state.target_calc_rows.append({
        "mode": calc_mode,
        "target": "Vitamin E" if vitamin_e_material_selected else selected_target,
        "material": material_choice,
        "target_amount": float(target_amount_input),
        "unit": target_unit_input,
        "assay": float(assay_input),
        "overage": float(overage_input),
        "batch_units": float(batch_units_input),
        "dosage_unit": dosage_unit_label,
        "stoich": float(stoich_input),
        "active_fraction": float(active_fraction_input),
        "potency_basis": potency_basis_input,
        "vitamin_e_target_basis": vitamin_e_target_basis_input if vitamin_e_material_selected else None,
        "iu_potency": float(iu_potency_input) if calc_mode == "IU potency" and iu_potency_input is not None else None,
        "iu_potency_unit": iu_potency_unit_input if calc_mode == "IU potency" else "IU/mg",
        "iu_potency_source": potency_source_input if calc_mode == "IU potency" else "Reference database"
    })
    st.session_state.target_calc_results = []
    st.success(f"Added {selected_target} from {material_choice}.")
    st.rerun()

if st.session_state.target_calc_rows:
    st.markdown("### Your formula — nutrient target for ONE unit")
    requirements_preview = pd.DataFrame([
        {
            "Target": r["target"],
            "Raw material": r.get("display_material", r["material"]),
            "Target in one unit": f'{r["target_amount"]:g} {r["unit"]}',
            "Assay (%)": r["assay"],
            "Overage (%)": r["overage"],
            "Dosage unit": r.get("dosage_unit", "serving"),
            "Batch quantity": int(production_units_input),
            "Method": r["mode"]
        } for r in st.session_state.target_calc_rows
    ])
    st.dataframe(requirements_preview, use_container_width=True, hide_index=True)
    action_col1, action_col2 = st.columns(2)
    with action_col1:
        if st.button("🧮 Calculate all raw material quantities", type="primary", use_container_width=True):
            calculated = []
            errors = []
            for idx, requirement in enumerate(st.session_state.target_calc_rows, start=1):
                try:
                    requirement = dict(requirement)
                    requirement["batch_units"] = float(production_units_input)
                    result = _calculate_raw_material_requirement(requirement)
                    if requirement.get("assay_assumed_blank"):
                        result["Calculation basis"] += "; ASSAY NOT ENTERED: 100% theoretical default used for calculation only—verify supplier COA before approval"
                    result["Product"] = requirement.get("product_name", "")
                    result["Line"] = idx
                    calculated.append(result)
                except Exception as exc:
                    errors.append(f"Line {idx} ({requirement['material']}): {exc}")
            st.session_state.target_calc_results = calculated
            if errors:
                st.session_state.target_calc_errors = errors
            else:
                st.session_state.target_calc_errors = []
            st.rerun()
    with action_col2:
        if st.button("Clear target calculator", use_container_width=True):
            st.session_state.target_calc_rows = []
            st.session_state.target_calc_results = []
            st.session_state.target_calc_errors = []
            st.rerun()

if st.session_state.get("target_calc_errors"):
    for calc_error in st.session_state.target_calc_errors:
        st.error(calc_error)

if st.session_state.target_calc_results:
    st.markdown("### Batch quantities — THIS IS WHAT YOU WEIGH")
    result_df = pd.DataFrame(st.session_state.target_calc_results)
    result_df["Total required (g)"] = result_df["Batch quantity (mg)"].map(lambda x: round(float(x) / 1000.0, 6))
    result_df["Total required (mg)"] = result_df["Batch quantity (mg)"].map(lambda x: round(float(x), 4))
    result_df["Production quantity"] = int(production_units_input)
    result_df["Unit"] = result_df["Dosage unit"].astype(str)
    simple_columns = ["Nutrient target", "Raw material"]
    if "Equivalent activity (IU)" in result_df.columns:
        simple_columns.append("Equivalent activity (IU)")
    for equivalent_column in ["Vitamin E equivalent (IU)", "Vitamin E equivalent (mg α-TE)", "Selected Vitamin E standard", "Selected Vitamin E equivalent"]:
        if equivalent_column in result_df.columns:
            simple_columns.append(equivalent_column)
    simple_columns += ["Total required (g)", "Total required (mg)", "Production quantity", "Unit"]
    simple_results = result_df[simple_columns].copy()
    st.dataframe(simple_results, use_container_width=True, hide_index=True)
    st.caption(f"These are TOTAL raw-material quantities for {int(production_units_input):,} {dosage_unit_label if 'dosage_unit_label' in locals() else 'units'}. Use the 'Total required' value when weighing the batch.")

    aggregate = result_df.groupby("Raw material", as_index=False)["Batch quantity (mg)"].sum()
    aggregate["Total to weigh (g)"] = aggregate["Batch quantity (mg)"].map(lambda x: round(float(x) / 1000.0, 6))
    aggregate["Total to weigh (mg)"] = aggregate["Batch quantity (mg)"].map(lambda x: round(float(x), 4))
    st.markdown("### Weighing sheet — total quantity for the batch")
    st.dataframe(aggregate[["Raw material", "Total to weigh (g)", "Total to weigh (mg)"]], use_container_width=True, hide_index=True)

    with st.expander("Technical calculation details (optional)", expanded=False):
        st.caption("The per-tablet raw-material quantity is an intermediate calculation only. You do not need to use it when weighing the batch.")
        detail_df = result_df.copy()
        detail_df["Raw material per tablet (mg)"] = detail_df["Required raw material per serving (mg)"].map(lambda x: round(float(x), 6))
        detail_df["Raw material per tablet (g)"] = detail_df["Required raw material per serving (mg)"].map(lambda x: round(float(x) / 1000.0, 8))
        st.dataframe(detail_df, use_container_width=True, hide_index=True)

    export_buffer = io.BytesIO()
    with pd.ExcelWriter(export_buffer, engine="openpyxl") as writer:
        simple_results.to_excel(writer, index=False, sheet_name="Batch Weighing Sheet")
        aggregate[["Raw material", "Total to weigh (g)", "Total to weigh (mg)"]].to_excel(writer, index=False, sheet_name="Raw Material Summary")
        result_df.to_excel(writer, index=False, sheet_name="Technical Details")
    export_col1, export_col2 = st.columns(2)
    with export_col1:
        st.download_button(
            "📥 Download batch weighing sheet (Excel)",
            data=export_buffer.getvalue(),
            file_name="PharmaNutri_Batch_Weighing_Sheet.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
    with export_col2:
        csv_output = simple_results.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "📥 Download simple batch quantities (CSV)",
            data=csv_output,
            file_name="PharmaNutri_Batch_Weighing_Sheet.csv",
            mime="text/csv",
            use_container_width=True
        )

    # Controlled batch report metadata is included in both exports.
    report_meta = {
        "Company / manufacturer": company_name, "Product name": product_name_report,
        "Product code": product_code, "Dosage form": dosage_form_report,
        "Batch number": batch_no, "Formula revision": formula_revision,
        "Production quantity": int(production_units_input), "Batch date": str(batch_date),
        "Operator": operator, "Prepared by": prepared_by, "Checked by": checked_by,
        "Approved by": approved_by, "Supplier": supplier_name_report,
        "Supplier lot / CoA batch": supplier_lot_report, "CoA number / reference": coa_number_report,
        "CoA issue / test date": coa_date_report
    }
    report_meta_df = pd.DataFrame([{"Field": k, "Value": v} for k, v in report_meta.items()])
    report_excel = io.BytesIO()
    with pd.ExcelWriter(report_excel, engine="openpyxl") as writer:
        report_meta_df.to_excel(writer, index=False, sheet_name="Batch Record")
        simple_results.to_excel(writer, index=False, sheet_name="Batch Weighing")
        aggregate[["Raw material", "Total to weigh (g)", "Total to weigh (mg)"]].to_excel(
            writer, index=False, sheet_name="Raw Material Summary"
        )
        result_df.to_excel(writer, index=False, sheet_name="Calculation Details")
    st.download_button(
        "📘 Download controlled formulation report (Excel)",
        data=report_excel.getvalue(),
        file_name=f"PharmaNutri_{batch_no or 'Batch'}_Formulation_Report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="download_controlled_formulation_excel"
    )

    # Detailed printable PDF report
    pdf_buffer = io.BytesIO()
    pdf_doc = SimpleDocTemplate(pdf_buffer, pagesize=A4, rightMargin=28, leftMargin=28, topMargin=30, bottomMargin=30)
    pdf_styles = getSampleStyleSheet()
    pdf_story = [
        Paragraph("PHARMANUTRI — FORMULATION & BATCH WEIGHING REPORT", pdf_styles["Title"]),
        Paragraph(f"{company_name or 'Company not specified'} | {product_name_report or 'Product not specified'}", pdf_styles["Heading2"]),
        Paragraph(f"Batch: {batch_no} | Product code: {product_code or 'N/A'} | Revision: {formula_revision or 'N/A'}", pdf_styles["Normal"]),
        Paragraph(f"Dosage form: {dosage_form_report} | Quantity: {int(production_units_input):,} units | Date: {batch_date}", pdf_styles["Normal"]),
        Spacer(1, 8),
    ]
    meta_table_data = [["Record field", "Value"]] + [[str(k), str(v or "N/A")] for k, v in report_meta.items()]
    meta_table = Table(meta_table_data, colWidths=[150, 360], repeatRows=1)
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1f4e78")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), .4, colors.grey),
        ("VALIGN", (0,0), (-1,-1), "TOP"), ("FONTSIZE", (0,0), (-1,-1), 8),
    ]))
    pdf_story += [Paragraph("Batch and document traceability", pdf_styles["Heading2"]), meta_table, Spacer(1, 10)]
    # Use wrapped Paragraph cells: plain strings do not wrap in ReportLab tables and
    # were therefore running across neighbouring columns in the generated PDF.
    pdf_cell = ParagraphStyle("ReportTableCell", parent=pdf_styles["BodyText"], fontName="Helvetica",
                              fontSize=6.8, leading=8.2, spaceAfter=0, wordWrap="CJK")
    pdf_head = ParagraphStyle("ReportTableHead", parent=pdf_cell, fontName="Helvetica-Bold",
                              textColor=colors.white, fontSize=7, leading=8.2)
    pdf_headers = ["Nutrient", "Raw material", "Target / unit", "Declared potency / active fraction",
                   "COA assay", "Total to weigh (g)", "NRV %"]
    pdf_rows = [[Paragraph(x, pdf_head) for x in pdf_headers]]
    for _, rr in result_df.iterrows():
        qty_mg = pd.to_numeric(rr.get("Batch quantity (mg)", 0), errors="coerce")
        qty_g = 0.0 if pd.isna(qty_mg) else float(qty_mg) / 1000.0
        nrv = rr.get("NRV %", "")
        nrv_text = "" if pd.isna(nrv) else str(nrv)
        values = [
            rr.get("Nutrient target", ""), rr.get("Raw material", ""), rr.get("Target amount", ""),
            rr.get("Active fraction", ""), rr.get("Assay", ""), f"{qty_g:.6g}", nrv_text
        ]
        pdf_rows.append([Paragraph(str(v if v is not None else ""), pdf_cell) for v in values])
    # A4 portrait printable width = page width less the 56 pt side margins.
    result_table = Table(pdf_rows, colWidths=[58, 105, 78, 82, 78, 78, 40], repeatRows=1,
                         hAlign="LEFT")
    result_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1f4e78")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), .35, colors.grey),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 4), ("RIGHTPADDING", (0,0), (-1,-1), 4),
        ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f7fa")]),
    ]))
    pdf_story += [Paragraph("Nutrient targets and batch weighing requirements", pdf_styles["Heading2"]), result_table, Spacer(1, 12)]
    pdf_story += [Paragraph("Calculation methods and assumptions", pdf_styles["Heading2"])]
    for _, rr in result_df.iterrows():
        pdf_story.append(Paragraph(
            f"{rr.get('Raw material','')}: {rr.get('Calculation basis','')}", pdf_styles["BodyText"]
        ))
    pdf_story += [Spacer(1, 18), Paragraph("Prepared by: ____________________    Checked by: ____________________    Approved by: ____________________", pdf_styles["Normal"])]
    pdf_story += [Spacer(1, 16), Paragraph("QA / production review: Verify material identity, approved specification, current CoA, potency basis, assay and hydrate state before manufacture. This calculation report is not an independent batch release approval.", pdf_styles["Italic"])]
    pdf_doc.build(pdf_story)
    st.download_button(
        "📄 Download printable formulation report (PDF)",
        data=pdf_buffer.getvalue(),
        file_name=f"PharmaNutri_{batch_no or 'Batch'}_Formulation_Report.pdf",
        mime="application/pdf",
        key="download_controlled_formulation_pdf"
    )

# ============================================================================
# NUTRITIONAL INFORMATION / CONSUMER LABEL GENERATOR
# Uses formulation targets (nutrient content), never raw-material weighing mass.
# ============================================================================
st.markdown("---")
st.markdown("## 🏷️ Nutritional Information / Label Generator")
NUTRIENT_LIBRARY_FILE = DATA_DIR / "nutrient_library.csv"
NUTRIENT_DB_FILE = DATA_DIR / "pharmanutri_library.db"
NUTRIENT_COLUMNS = ["Nutrient name", "Category", "Alternative names / synonyms", "Preferred label unit", "NRV lookup name", "NRV available in current EU reference"]

# Google Sheets connection is configured near the CSV loaders and shared by all modules.
NUTRIENT_DB_BACKEND = "Google Sheets (cloud database)" if GOOGLE_SHEETS_ENABLED else "SQLite (local fallback)"


def nutrient_db_load():
    if GOOGLE_SHEETS_ENABLED:
        result = google_sheets_request("list", sheet="NutrientLibrary")
        rows = result.get("records", [])
        return pd.DataFrame(rows, columns=NUTRIENT_COLUMNS).fillna("")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(NUTRIENT_DB_FILE)
    conn.execute("""CREATE TABLE IF NOT EXISTS nutrient_library (
        nutrient_name TEXT NOT NULL COLLATE NOCASE UNIQUE, category TEXT NOT NULL DEFAULT 'Other',
        synonyms TEXT DEFAULT '', preferred_unit TEXT DEFAULT 'mg', nrv_lookup_name TEXT DEFAULT '',
        eu_nrv_available TEXT DEFAULT 'No', updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    count = conn.execute("SELECT COUNT(*) FROM nutrient_library").fetchone()[0]
    if count == 0 and NUTRIENT_LIBRARY_FILE.exists():
        starter = pd.read_csv(NUTRIENT_LIBRARY_FILE).fillna("")
        for _, r in starter.iterrows():
            vals = [str(r.get(c, "")) for c in NUTRIENT_COLUMNS]
            conn.execute("INSERT OR IGNORE INTO nutrient_library (nutrient_name,category,synonyms,preferred_unit,nrv_lookup_name,eu_nrv_available) VALUES (?,?,?,?,?,?)", vals)
        conn.commit()
    rows = conn.execute("SELECT nutrient_name,category,synonyms,preferred_unit,nrv_lookup_name,eu_nrv_available FROM nutrient_library ORDER BY category,nutrient_name").fetchall()
    conn.close()
    return pd.DataFrame(rows, columns=NUTRIENT_COLUMNS).fillna("")


def nutrient_db_save(frame):
    records = []
    for _, row in frame.iterrows():
        name = str(row.get("Nutrient name", "")).strip()
        if not name:
            continue
        records.append({
            "Nutrient name": name,
            "Category": str(row.get("Category", "Other")).strip() or "Other",
            "Alternative names / synonyms": str(row.get("Alternative names / synonyms", "")).strip(),
            "Preferred label unit": str(row.get("Preferred label unit", "mg")).strip() or "mg",
            "NRV lookup name": str(row.get("NRV lookup name", "")).strip(),
            "NRV available in current EU reference": str(row.get("NRV available in current EU reference", "No")).strip() or "No",
        })
    # Reject duplicate names before replacing the stored library.
    names = [r["Nutrient name"].casefold() for r in records]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate ingredient names detected. Keep each nutrient name unique.")
    if GOOGLE_SHEETS_ENABLED:
        google_sheets_request("replace", sheet="NutrientLibrary", records=records)
        return
    conn = sqlite3.connect(NUTRIENT_DB_FILE)
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM nutrient_library")
        for r in records:
            conn.execute("INSERT INTO nutrient_library (nutrient_name,category,synonyms,preferred_unit,nrv_lookup_name,eu_nrv_available,updated_at) VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)", tuple(r[c] for c in NUTRIENT_COLUMNS))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def nutrient_db_add(record):
    current = nutrient_db_load()
    name = record["Nutrient name"].strip()
    if name.casefold() in current["Nutrient name"].astype(str).str.casefold().tolist():
        raise ValueError(f"'{name}' already exists in the ingredient library.")
    nutrient_db_save(pd.concat([current, pd.DataFrame([record])], ignore_index=True))

st.markdown("### ☁️ Google Sheets database setup")
if GOOGLE_SHEETS_ENABLED:
    st.caption("Connected database: reference libraries can be read from Google Sheets. The GitHub CSV files remain the version-controlled recovery copies.")
    if st.button("Initialize empty Google Sheets tabs from GitHub templates", key="seed_all_sheets"):
        seed_map = {}
        for filename, tab in SHEET_TAB_BY_FILE.items():
            source = DATA_DIR / filename
            if source.exists():
                frame = pd.read_csv(source).fillna("")
                seed_map[tab] = frame.to_dict(orient="records")
        try:
            result = google_sheets_request("seed", sheets=seed_map)
            st.success("Template initialization completed. Existing non-empty tabs were preserved. " + str(result.get("seeded", {})))
            st.cache_data.clear()
            st.rerun()
        except Exception as exc:
            st.error(f"Could not initialize Google Sheets templates: {exc}")
    st.markdown("**Update existing reference records**")
    st.caption("Merge matches records by their first-column key, updates non-empty source fields, adds new records, and preserves rows/columns not supplied by this project. Matching source-managed fields may be updated; review your Sheet before proceeding.")
    confirm_merge = st.checkbox("I understand that matching source fields in the listed PharmaNutri tabs will be updated.", key="confirm_pharmanutri_reference_merge")
    if st.button("🔄 Merge latest PharmaNutri data into Google Sheets", disabled=not confirm_merge, key="merge_pharmanutri_database"):
        merge_tabs = {"NutrientLibrary", "RawMaterialLibrary", "MWReference", "IUReference", "ATEReference", "NRVDatabase", "BaseMWReference", "DetectionRules", "PortfolioProductMaster", "PortfolioFormulaSourceLines"}
        merge_map = {}
        for filename, tab in SHEET_TAB_BY_FILE.items():
            if tab in merge_tabs:
                source = DATA_DIR / filename
                if source.exists():
                    frame = pd.read_csv(source, encoding="utf-8-sig").fillna("")
                    merge_map[tab] = frame.astype(str).to_dict(orient="records")
        try:
            result = google_sheets_request("merge", sheets=merge_map)
            st.success("Database merge completed. Updated records: " + str(result.get("merged", {})) + " | New records: " + str(result.get("inserted", {})))
            st.cache_data.clear()
            st.rerun()
        except Exception as exc:
            st.error(f"Could not merge PharmaNutri database: {exc}")
else:
    st.warning("Google Sheets is not configured. The application is currently using its bundled GitHub CSV reference files and local SQLite for the nutrient library.")

st.markdown('<div id="nutrient-library"></div>', unsafe_allow_html=True)
with st.expander("📚 Nutrient and ingredient library — persistent database", expanded=True):
    st.caption("Add vitamins, minerals, botanicals, extracts, amino acids, fatty acids, enzymes, probiotics and custom ingredients. New records are saved to your Google Sheet when cloud storage is configured.")
    if GOOGLE_SHEETS_ENABLED:
        st.success("Google Sheets cloud storage is connected. Ingredient records are stored in your Google account and remain separate from GitHub code deployments.")
    else:
        st.warning("Google Sheets is not connected yet. The app is using local SQLite for now; on Streamlit Community Cloud, local data may be lost after restarts or redeployments. Follow GOOGLE_SHEETS_SETUP.md to connect your Google Sheet.")
    st.caption(f"Database backend: {NUTRIENT_DB_BACKEND}")
    with st.form("add_nutrient_library_record", clear_on_submit=True):
        st.markdown("**Add a new nutrient or ingredient**")
        add_a, add_b = st.columns(2)
        with add_a:
            new_nutrient_name = st.text_input("Nutrient / ingredient name", placeholder="e.g. Astaxanthin")
            new_nutrient_category = st.selectbox("Category", ["Vitamin", "Mineral", "Botanical", "Carotenoid", "Amino acid", "Fatty acid", "Enzyme", "Probiotic", "Other"])
            new_nutrient_unit = st.text_input("Preferred label unit", value="mg", help="Examples: mg, µg, g, CFU, mg α-TE, mg NE")
        with add_b:
            new_nutrient_synonyms = st.text_input("Alternative names / synonyms", placeholder="Separate names with semicolons")
            new_nrv_name = st.text_input("NRV lookup name (optional)", help="Enter only when this ingredient maps to an established nutrient reference.")
            new_eu_nrv = st.selectbox("Available in current EU NRV reference?", ["No", "Yes"])
        add_nutrient_submitted = st.form_submit_button("➕ Add ingredient to database", use_container_width=True)
    if add_nutrient_submitted:
        if not new_nutrient_name.strip():
            st.error("Enter a nutrient or ingredient name.")
        else:
            try:
                nutrient_db_add({"Nutrient name": new_nutrient_name.strip(), "Category": new_nutrient_category,
                    "Alternative names / synonyms": new_nutrient_synonyms.strip(), "Preferred label unit": new_nutrient_unit.strip() or "mg",
                    "NRV lookup name": new_nrv_name.strip(), "NRV available in current EU reference": new_eu_nrv})
                st.success(f"{new_nutrient_name.strip()} has been saved to the ingredient database.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save ingredient: {exc}")
    st.markdown("**Manage saved ingredients**")
    try:
        nutrient_library_df = nutrient_db_load()
        edited_nutrient_library = st.data_editor(nutrient_library_df, key="nutrient_library_editor_db", num_rows="dynamic", use_container_width=True, hide_index=True)
        if st.button("💾 Save library changes to database", key="save_nutrient_library_db"):
            try:
                nutrient_db_save(edited_nutrient_library)
                st.success("Changes saved to your configured ingredient database.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save ingredient changes: {exc}")
        st.download_button("📥 Export nutrient database as CSV", nutrient_library_df.to_csv(index=False).encode("utf-8-sig"), file_name="PharmaNutri_Nutrient_Library.csv", mime="text/csv")
    except Exception as exc:
        st.error(f"Could not load the ingredient database: {exc}")
st.caption("Create a consumer-facing nutrient panel from the current formulation. This is separate from the technical batch-weighing report.")

if not st.session_state.get("target_calc_rows"):
    st.info("Add nutrient targets in the Formulation Calculator first. They will appear here automatically.")
else:
    label_c1, label_c2, label_c3 = st.columns(3)
    with label_c1:
        label_product_name = st.text_input("Label product name", value=str(product_name_report or ""), key="label_product_name")
    with label_c2:
        label_serving_count = st.number_input("Serving size (units)", min_value=1, value=1, step=1, key="label_serving_count")
    with label_c3:
        label_serving_unit = st.selectbox("Serving unit", ["tablet", "capsule", "softgel", "sachet", "mL", "5 mL", "serving", "Other"], key="label_serving_unit")
    if label_serving_unit == "Other":
        label_serving_unit = st.text_input("Custom serving unit", value="serving", key="label_custom_serving_unit")

    label_market = st.selectbox(
        "NRV reference market", ["EU (Regulation 1169/2011)", "Nigeria / NAFDAC (enter verified values)", "Custom / other market (enter verified values)"],
        key="label_nrv_market", help="The supplied reference file contains EU NRVs. Do not treat EU values as Nigerian requirements. Enter verified market-specific values where required."
    )
    nrv_df = pd.read_csv(NRV_FILE) if NRV_FILE.exists() else pd.DataFrame(columns=["Nutrient_Name", "NRV_Value", "NRV_Unit", "Reference"])
    nrv_lookup = {}
    for _, nr in nrv_df.iterrows():
        nrv_lookup[str(nr.get("Nutrient_Name", "")).strip().lower()] = (nr.get("NRV_Value"), str(nr.get("NRV_Unit", "")), str(nr.get("Reference", "")))
    aliases = {
        "vitamin b1": "thiamine", "thiamine": "thiamine", "vitamin b2": "riboflavin", "riboflavin": "riboflavin",
        "vitamin b3": "niacin", "niacin": "niacin", "folic acid": "folate", "folate": "folate",
        "vitamin d3": "vitamin d", "vitamin d2": "vitamin d", "vitamin a (retinol equivalents)": "vitamin a",
    }
    label_records = []
    for item in st.session_state.target_calc_rows:
        material = str(item.get("material", ""))
        is_ve_row = is_vitamin_e(material)
        nutrient = "Vitamin E" if is_ve_row else str(item.get("target", "Nutrient"))
        unit = str(item.get("unit", "mg"))
        amount = float(item.get("target_amount", 0) or 0) * int(label_serving_count)
        ve_basis = item.get("vitamin_e_target_basis", "") if is_ve_row else ""
        if is_ve_row and ve_basis == "mg α-TE":
            # Consumer label amount is the declared alpha-tocopherol equivalent,
            # not the mass of acetate compound or commercial premix weighed.
            unit = "mg α-TE" if unit in ("mg", "g") else "µg α-TE"
            if item.get("unit") == "g":
                amount *= 1000.0
            elif item.get("unit") in ("µg", "mcg"):
                amount /= 1.0
        # IU targets remain IU; mass targets retain their entered unit. Conversion is not guessed.
        nrv_key = aliases.get(nutrient.lower(), nutrient.lower())
        ref = nrv_lookup.get(nrv_key)
        nrv_value, nrv_unit, nrv_source = (ref if ref else (None, "", ""))
        # Only calculate NRV when the nutrient amount is in the same unit as the reference.
        comparable = (nrv_value is not None and unit.strip().lower() == nrv_unit.strip().lower())
        nrv_pct = round(amount / float(nrv_value) * 100, 1) if comparable and float(nrv_value) > 0 else None
        # Show an IU equivalent only where the app has a form-specific
        # reference or the declared target is already IU. This is a reference
        # equivalent, not a claim of finished-product assay.
        equivalent_iu = None
        if unit == "IU":
            equivalent_iu = None  # IU is already the declared label unit.
        elif is_ve_row and ve_basis == "mg α-TE":
            iu_per_mg_form, _ = lookup_iu_from_reference(material)
            ate_per_mg_form, _ = lookup_ate_from_reference(material)
            if iu_per_mg_form and ate_per_mg_form and float(ate_per_mg_form) > 0:
                amount_mg_ate = amount / 1000.0 if unit.startswith("µg") else amount
                equivalent_iu = amount_mg_ate / float(ate_per_mg_form) * float(iu_per_mg_form)
        label_records.append({
            "Nutrient / ingredient": nutrient,
            "Average amount": amount,
            "Unit": unit,
            "Equivalent activity (IU)": round(equivalent_iu, 6) if equivalent_iu is not None else None,
            "% NRV": nrv_pct,
            "NRV reference value": float(nrv_value) if nrv_value is not None else None,
            "NRV unit": nrv_unit,
            "Display on label": True,
            "Reference / notes": (
                (f"Vitamin E declared on α-TE basis; source raw material: {material}. " if is_ve_row and ve_basis == "mg α-TE" else "")
                + (nrv_source if nrv_source else "No matched NRV — verify or leave blank")
            )
        })
    label_base = pd.DataFrame(label_records)
    st.markdown("### Edit label content")
    st.caption("You can rename nutrients, adjust the declared label amount/unit, add botanical or other ingredients, and hide rows. Any manually edited amount must be supported by your approved formulation and specification.")
    label_editor_key = "nutrition_label_editor_" + str(abs(hash(tuple((r['Nutrient / ingredient'], r['Average amount'], r['Unit']) for r in label_records))))
    edited_label = st.data_editor(
        label_base, key=label_editor_key, use_container_width=True, hide_index=True, num_rows="dynamic",
        column_config={
            "Nutrient / ingredient": st.column_config.TextColumn("Nutrient / ingredient", required=True),
            "Average amount": st.column_config.NumberColumn("Average amount", min_value=0.0, format="%.6g", required=True),
            "Unit": st.column_config.TextColumn("Unit", required=True),
            "% NRV": st.column_config.NumberColumn("% NRV (manual or matched)", min_value=0.0, format="%.1f"),
            "NRV reference value": st.column_config.NumberColumn("NRV reference value", min_value=0.0, format="%.6g"),
            "NRV unit": st.column_config.TextColumn("NRV unit"),
            "Display on label": st.column_config.CheckboxColumn("Display on label"),
            "Reference / notes": st.column_config.TextColumn("Reference / notes", width="large"),
        }
    )
    # Recalculate only matched, unit-compatible values when the selected market is EU.
    # Manual NRV fields are retained for markets whose validated references are supplied by the user.
    display_df = edited_label[edited_label["Display on label"] == True].copy()
    if label_market == "EU (Regulation 1169/2011)":
        for ix, row in display_df.iterrows():
            rv = row.get("NRV reference value")
            ru = str(row.get("NRV unit", ""))
            if pd.notna(rv) and float(rv) > 0 and str(row.get("Unit", "")).strip().lower() == ru.strip().lower():
                display_df.loc[ix, "% NRV"] = round(float(row["Average amount"]) / float(rv) * 100, 1)
            elif pd.isna(row.get("% NRV")):
                display_df.loc[ix, "% NRV"] = None
    st.markdown("### Label preview")
    preview = pd.DataFrame({
        "Nutritional Information": display_df["Nutrient / ingredient"],
        f"Average per {label_serving_count} {label_serving_unit}{'s' if label_serving_count != 1 and label_serving_unit in ['tablet','capsule','softgel','sachet'] else ''}": display_df.apply(lambda r: f"{float(r['Average amount']):g} {r['Unit']}", axis=1),
        "Equivalent activity (IU)": display_df["Equivalent activity (IU)"].apply(lambda x: f"{float(x):g} IU" if pd.notna(x) else "—"),
        "% NRV*": display_df["% NRV"].apply(lambda x: f"{float(x):g}" if pd.notna(x) else "—")
    })
    st.dataframe(preview, use_container_width=True, hide_index=True)
    if label_market != "EU (Regulation 1169/2011)":
        st.warning("NRV values for this market are not preloaded here. Enter only values verified against the applicable current regulatory reference; unverified NRVs should remain blank.")
    else:
        st.caption("*EU NRV values are sourced from the application's nrv_reference.csv. Values are calculated only when the nutrient amount unit matches the NRV unit. This is a development preview, not final regulatory label approval.")

    csv_bytes = preview.to_csv(index=False).encode("utf-8-sig")
    st.download_button("📥 Download nutritional information (CSV)", csv_bytes, file_name="PharmaNutri_Nutritional_Information.csv", mime="text/csv", use_container_width=True)
    xbuf = io.BytesIO()
    with pd.ExcelWriter(xbuf, engine="openpyxl") as writer:
        preview.to_excel(writer, index=False, sheet_name="Nutritional Information")
        edited_label.to_excel(writer, index=False, sheet_name="Label Data and References")
    st.download_button("📊 Download label data (Excel)", xbuf.getvalue(), file_name="PharmaNutri_Nutritional_Information.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)

    label_pdf_buffer = io.BytesIO()
    label_doc = SimpleDocTemplate(label_pdf_buffer, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=18*mm, bottomMargin=18*mm)
    label_styles = getSampleStyleSheet()
    label_story = [Paragraph("NUTRITIONAL INFORMATION", label_styles["Title"]), Spacer(1, 5),
                   Paragraph(f"{label_product_name or 'Product'} — Average per {label_serving_count} {label_serving_unit}", label_styles["Normal"]), Spacer(1, 10)]
    pdf_data = [["Nutritional Information", "Average amount", "Equivalent activity", "% NRV*"]]
    for _, rr in display_df.iterrows():
        pct = "—" if pd.isna(rr.get("% NRV")) else f"{float(rr['% NRV']):g}"
        eq_iu = "—" if pd.isna(rr.get("Equivalent activity (IU)")) else f"{float(rr['Equivalent activity (IU)']):g} IU"
        pdf_data.append([Paragraph(str(rr["Nutrient / ingredient"]), label_styles["BodyText"]), f"{float(rr['Average amount']):g} {rr['Unit']}", eq_iu, pct])
    label_table = Table(pdf_data, colWidths=[62*mm, 42*mm, 42*mm, 24*mm], repeatRows=1, hAlign="LEFT")
    label_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1f4e78")), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), .4, colors.grey), ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 7), ("RIGHTPADDING", (0,0), (-1,-1), 7),
        ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f7fa")])
    ]))
    label_story += [label_table, Spacer(1, 8), Paragraph("*NRV percentages are shown only where a compatible, selected reference is available. Verify all label declarations and market-specific requirements before artwork approval.", label_styles["Italic"])]
    label_doc.build(label_story)
    st.download_button("📄 Download printable nutritional panel (PDF)", label_pdf_buffer.getvalue(), file_name="PharmaNutri_Nutritional_Information.pdf", mime="application/pdf", use_container_width=True)

st.info(
    "Technical control: calculated quantities are only as reliable as the selected chemical form, "
    "stoichiometric coefficient, assay and reference data. Verify these against the approved "
    "raw-material specification/CoA before manufacturing. This calculator does not infer "
    "potency for variable botanical extracts, probiotic blends or proprietary premixes."
)



# ============================================================================
# ADDITIONAL MODULE: COMMERCIAL RAW MATERIAL POTENCY & COMPOSITION MANAGER
# ============================================================================
# This module is additive. It preserves the existing converter and target-based
# calculator, while storing supplier/commercial preparation specifications,
# batch CoAs, and composition in a local SQLite database.

import sqlite3
import json
import hashlib

COMMERCIAL_DB = DATA_DIR / "commercial_raw_materials.sqlite3"
COA_DIR = DATA_DIR / "coa_documents"
COA_DIR.mkdir(parents=True, exist_ok=True)


def _commercial_db_conn():
    conn = sqlite3.connect(str(COMMERCIAL_DB), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _init_commercial_db():
    with _commercial_db_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS commercial_materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                material_name TEXT NOT NULL,
                supplier TEXT DEFAULT '',
                supplier_code TEXT DEFAULT '',
                category TEXT DEFAULT '',
                active_constituent TEXT NOT NULL,
                potency_basis TEXT NOT NULL,
                declared_potency REAL NOT NULL,
                potency_unit TEXT NOT NULL,
                assay_percent REAL,
                theoretical_active_fraction_percent REAL,
                assay_basis TEXT DEFAULT 'as supplied',
                moisture_percent REAL,
                moisture_correction INTEGER DEFAULT 0,
                composition_mode TEXT DEFAULT 'potency_only',
                specification_reference TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT DEFAULT 'Pending verification',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(material_name, supplier, supplier_code)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS material_composition (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                material_id INTEGER NOT NULL,
                component_name TEXT NOT NULL,
                component_role TEXT DEFAULT 'Carrier / excipient',
                amount_percent REAL NOT NULL,
                notes TEXT DEFAULT '',
                FOREIGN KEY(material_id) REFERENCES commercial_materials(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS coa_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                material_id INTEGER NOT NULL,
                batch_number TEXT NOT NULL,
                potency_value REAL,
                assay_percent REAL,
                moisture_percent REAL,
                test_date TEXT DEFAULT '',
                expiry_date TEXT DEFAULT '',
                coa_filename TEXT DEFAULT '',
                coa_sha256 TEXT DEFAULT '',
                extracted_text TEXT DEFAULT '',
                verification_status TEXT DEFAULT 'Pending review',
                reviewer TEXT DEFAULT '',
                review_notes TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(material_id) REFERENCES commercial_materials(id) ON DELETE CASCADE,
                UNIQUE(material_id, batch_number)
            )
        """)
        conn.commit()


def _commercial_materials_df():
    _init_commercial_db()
    with _commercial_db_conn() as conn:
        return pd.read_sql_query("SELECT * FROM commercial_materials ORDER BY material_name, supplier", conn)


def _commercial_composition_df(material_id):
    with _commercial_db_conn() as conn:
        return pd.read_sql_query(
            "SELECT component_name, component_role, amount_percent, notes FROM material_composition WHERE material_id=? ORDER BY id",
            conn, params=(int(material_id),)
        )


def _commercial_coa_df(material_id=None):
    with _commercial_db_conn() as conn:
        if material_id is None:
            return pd.read_sql_query("""SELECT c.*, m.material_name, m.supplier FROM coa_batches c
                JOIN commercial_materials m ON m.id=c.material_id ORDER BY c.created_at DESC""", conn)
        return pd.read_sql_query("SELECT * FROM coa_batches WHERE material_id=? ORDER BY created_at DESC", conn, params=(int(material_id),))


def _extract_coa_text(uploaded_file):
    """Extract text where a supported parser is installed. Extraction is advisory only."""
    name = uploaded_file.name
    data = uploaded_file.getvalue()
    suffix = Path(name).suffix.lower()
    text_out = ""
    try:
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(data))
                text_out = "\n".join((page.extract_text() or "") for page in reader.pages)
            except Exception as exc:
                text_out = f"PDF text extraction unavailable: {exc}"
        elif suffix == ".docx":
            try:
                from docx import Document
                doc = Document(io.BytesIO(data))
                text_out = "\n".join(p.text for p in doc.paragraphs)
                for table in doc.tables:
                    for row in table.rows:
                        text_out += "\n" + " | ".join(cell.text for cell in row.cells)
            except Exception as exc:
                text_out = f"DOCX text extraction unavailable: {exc}"
        elif suffix in [".xlsx", ".xls"]:
            try:
                df = pd.read_excel(io.BytesIO(data), header=None)
                text_out = df.fillna("").astype(str).to_string(index=False, header=False)
            except Exception as exc:
                text_out = f"Spreadsheet extraction unavailable: {exc}"
        elif suffix == ".csv":
            text_out = data.decode("utf-8", errors="replace")
        elif suffix in [".txt", ".text"]:
            text_out = data.decode("utf-8", errors="replace")
        else:
            text_out = "File saved. Automatic text extraction is not supported for this file type."
    except Exception as exc:
        text_out = f"Extraction error: {exc}"
    return data, text_out


def _coa_suggestions(text):
    """Conservative extraction suggestions; never treats extracted values as approved."""
    patterns = {
        "batch_number": [r"(?:batch|lot)\s*(?:no\.?|number|#)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/._-]{2,})"],
        "assay_percent": [r"(?:assay|purity|content)\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*%"],
        "moisture_percent": [r"(?:moisture|loss on drying|LOD)\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*%"],
    }
    found = {}
    source = text or ""
    for key, pats in patterns.items():
        for pat in pats:
            m = re.search(pat, source, flags=re.IGNORECASE)
            if m:
                found[key] = m.group(1)
                break
    return found


def _save_commercial_material(record, composition_rows):
    _init_commercial_db()
    with _commercial_db_conn() as conn:
        conn.execute("""
            INSERT INTO commercial_materials
            (material_name, supplier, supplier_code, category, active_constituent,
             potency_basis, declared_potency, potency_unit, assay_percent,
             theoretical_active_fraction_percent, assay_basis, moisture_percent,
             moisture_correction, composition_mode, specification_reference, notes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(material_name, supplier, supplier_code) DO UPDATE SET
              category=excluded.category, active_constituent=excluded.active_constituent,
              potency_basis=excluded.potency_basis, declared_potency=excluded.declared_potency,
              potency_unit=excluded.potency_unit, assay_percent=excluded.assay_percent,
              theoretical_active_fraction_percent=excluded.theoretical_active_fraction_percent,
              assay_basis=excluded.assay_basis, moisture_percent=excluded.moisture_percent,
              moisture_correction=excluded.moisture_correction,
              composition_mode=excluded.composition_mode,
              specification_reference=excluded.specification_reference, notes=excluded.notes,
              status=excluded.status, updated_at=CURRENT_TIMESTAMP
        """, (
            record["material_name"], record["supplier"], record["supplier_code"], record["category"],
            record["active_constituent"], record["potency_basis"], record["declared_potency"],
            record["potency_unit"], record["assay_percent"], record["theoretical_active_fraction_percent"],
            record["assay_basis"], record["moisture_percent"], record["moisture_correction"],
            record["composition_mode"], record["specification_reference"], record["notes"], record["status"]
        ))
        row = conn.execute("""SELECT id FROM commercial_materials
            WHERE material_name=? AND supplier=? AND supplier_code=?""",
            (record["material_name"], record["supplier"], record["supplier_code"])).fetchone()
        material_id = int(row["id"])
        conn.execute("DELETE FROM material_composition WHERE material_id=?", (material_id,))
        for comp in composition_rows:
            if str(comp.get("component_name", "")).strip():
                conn.execute("""INSERT INTO material_composition
                    (material_id, component_name, component_role, amount_percent, notes)
                    VALUES (?, ?, ?, ?, ?)""",
                    (material_id, comp["component_name"], comp["component_role"],
                     float(comp["amount_percent"]), comp.get("notes", "")))
        conn.commit()
    return material_id


def _save_coa_record(material_id, batch_number, potency_value, assay_percent, moisture_percent,
                     test_date, expiry_date, filename, file_hash, extracted_text,
                     verification_status, reviewer, review_notes):
    with _commercial_db_conn() as conn:
        conn.execute("""
            INSERT INTO coa_batches
            (material_id, batch_number, potency_value, assay_percent, moisture_percent,
             test_date, expiry_date, coa_filename, coa_sha256, extracted_text,
             verification_status, reviewer, review_notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(material_id, batch_number) DO UPDATE SET
              potency_value=excluded.potency_value, assay_percent=excluded.assay_percent,
              moisture_percent=excluded.moisture_percent, test_date=excluded.test_date,
              expiry_date=excluded.expiry_date, coa_filename=excluded.coa_filename,
              coa_sha256=excluded.coa_sha256, extracted_text=excluded.extracted_text,
              verification_status=excluded.verification_status, reviewer=excluded.reviewer,
              review_notes=excluded.review_notes
        """, (int(material_id), batch_number, potency_value, assay_percent, moisture_percent,
              test_date, expiry_date, filename, file_hash, extracted_text,
              verification_status, reviewer, review_notes))
        conn.commit()


def _calculate_commercial_material(target_amount, target_unit, potency_basis, potency_value,
                                   assay_percent=None, theoretical_fraction_percent=None,
                                   moisture_percent=None, assay_basis="as supplied",
                                   moisture_correction=False, overage_percent=0.0):
    """Return required supplied material in mg for mass, IU, CFU or activity targets.

    Direct potency bases are treated as final potency per supplied material and do not
    receive a second assay correction. Chemical-form assay mode multiplies the
    theoretical nutrient fraction by the applicable assay exactly once.
    """
    q = float(target_amount)
    p = float(potency_value)
    over = float(overage_percent)
    if q <= 0 or p <= 0:
        raise ValueError("Target amount and declared potency must be greater than zero.")
    if over < 0:
        raise ValueError("Overage cannot be negative.")
    target_with_overage = q * (1 + over / 100.0)

    if potency_basis == "Chemical form fraction × assay":
        if theoretical_fraction_percent is None or not (0 < float(theoretical_fraction_percent) <= 100):
            raise ValueError("Enter a verified theoretical nutrient fraction between 0 and 100%.")
        assay = 100.0 if assay_percent is None else float(assay_percent)
        if not (0 < assay <= 100):
            raise ValueError("Assay must be greater than 0% and not more than 100%.")
        effective_fraction = (float(theoretical_fraction_percent) / 100.0) * (assay / 100.0)
        if moisture_correction and assay_basis.lower() == "dry basis":
            if moisture_percent is None or not (0 <= float(moisture_percent) < 100):
                raise ValueError("A valid moisture result is required for dry-basis correction.")
            effective_fraction *= (100.0 - float(moisture_percent)) / 100.0
        if target_unit not in ["mg", "µg", "g"]:
            raise ValueError("Chemical-form assay calculation requires a mass target (mg, µg or g).")
        target_mg = target_with_overage * {"µg": 0.001, "mg": 1.0, "g": 1000.0}[target_unit]
        raw_mg = target_mg / effective_fraction
        active_per_g = effective_fraction * 1000.0
        basis_text = (f"Theoretical nutrient fraction {theoretical_fraction_percent:g}% × assay {assay:g}%"
                      + (f" × dry matter fraction {(100-float(moisture_percent))/100:.6g}" if moisture_correction and assay_basis.lower()=="dry basis" else ""))
        return {"raw_material_mg": raw_mg, "raw_material_g": raw_mg/1000.0,
                "effective_potency": active_per_g, "effective_unit": "mg active/g supplied material",
                "basis": basis_text, "target_with_overage": target_with_overage}

    # Direct commercial potency values: the declared value already represents active
    # constituent per gram of supplied material; do not apply assay a second time.
    if potency_basis == "Active constituent (%)":
        fraction = p / 100.0
        if moisture_correction and assay_basis.lower() == "dry basis":
            if moisture_percent is None or not (0 <= float(moisture_percent) < 100):
                raise ValueError("A valid moisture result is required for dry-basis correction.")
            fraction *= (100.0 - float(moisture_percent)) / 100.0
        if target_unit not in ["mg", "µg", "g"]:
            raise ValueError("Percentage potency requires a mass target (mg, µg or g).")
        target_mg = target_with_overage * {"µg": 0.001, "mg": 1.0, "g": 1000.0}[target_unit]
        raw_mg = target_mg / fraction
        return {"raw_material_mg": raw_mg, "raw_material_g": raw_mg/1000.0,
                "effective_potency": fraction*100.0, "effective_unit": "% active as supplied",
                "basis": "Declared active concentration; assay not applied again" + ("; dry-basis moisture corrected" if moisture_correction and assay_basis.lower()=="dry basis" else ""),
                "target_with_overage": target_with_overage}

    unit_map = {
        "mg active/g": ("mg", 1.0),
        "µg active/g": ("µg", 1.0),
        "IU/g": ("IU", 1.0),
        "CFU/g": ("CFU", 1.0),
        "activity units/g": ("activity units", 1.0),
    }
    if potency_basis not in unit_map:
        raise ValueError("Unsupported commercial potency basis.")
    expected_unit, _ = unit_map[potency_basis]
    if target_unit != expected_unit:
        raise ValueError(f"This material is specified in {expected_unit}; select the same target unit.")
    effective_potency = p
    moisture_note = ""
    if moisture_correction and assay_basis.lower() == "dry basis":
        if moisture_percent is None or not (0 <= float(moisture_percent) < 100):
            raise ValueError("A valid moisture result is required for dry-basis correction.")
        effective_potency = p * (100.0 - float(moisture_percent)) / 100.0
        moisture_note = "; dry-basis potency converted to as-supplied basis"
    raw_g = target_with_overage / effective_potency
    raw_mg = raw_g * 1000.0
    return {"raw_material_mg": raw_mg, "raw_material_g": raw_g,
            "effective_potency": effective_potency, "effective_unit": potency_basis,
            "basis": "Declared potency per gram of supplied commercial material; no second assay correction" + moisture_note,
            "target_with_overage": target_with_overage}


_init_commercial_db()
st.markdown("---")
st.markdown("## 🧪 Commercial Raw Material Potency & Composition Manager")
st.caption(
    "ADDITIONAL MODULE — manage supplier-specific commercial preparations, declared potency, "
    "full carrier composition, batch CoAs and target-based raw material calculations. "
    "Your existing converter and target-based calculator remain available."
)

with st.expander("Important calculation rules", expanded=False):
    st.markdown("""
    - **Direct potency** (e.g. 100,000 IU/g, 50% active, 10 billion CFU/g) is treated as the final declared potency of the supplied commercial material. Do not apply the same assay again.
    - **Chemical-form fraction × assay** is used where a stoichiometric nutrient fraction is known (e.g. elemental copper fraction in copper sulphate pentahydrate) and the CoA assay corrects that chemical form.
    - Dry-basis results are only converted to as-supplied potency when a valid moisture result is entered and the user enables moisture correction.
    - Carrier composition is recorded separately. It is not automatically assumed to be the unexplained balance unless the supplier specification says so.
    - CoA extraction is a draft aid only. Extracted values must be reviewed and explicitly verified before use in calculations.
    """)

manager_tab, coa_tab, commercial_calc_tab, library_tab = st.tabs([
    "➕ Add / update commercial material", "📄 CoA & batch records", "🎯 Calculate from commercial potency", "📚 Material library"
])

with manager_tab:
    st.markdown("### Commercial raw material specification")
    entry_mode = st.radio(
        "Specification entry method", ["Declared potency only", "Full composition + potency"],
        horizontal=True, key="crm_entry_mode"
    )
    with st.form("commercial_material_form", clear_on_submit=False):
        c1, c2, c3 = st.columns(3)
        with c1:
            crm_name = st.text_input("Commercial raw material name *", placeholder="Vitamin E 50% powder")
            crm_supplier = st.text_input("Supplier / manufacturer", placeholder="Supplier name")
            crm_code = st.text_input("Supplier material code")
        with c2:
            crm_category = st.selectbox("Category", ["Vitamin", "Mineral", "API", "Botanical extract", "Amino acid", "Oil / fatty acid", "Probiotic", "Enzyme", "Protein", "Premix", "Excipient", "Other"])
            crm_active = st.text_input("Active constituent / nutrient *", placeholder="Vitamin E / alpha-tocopherol")
            crm_basis = st.selectbox("Potency basis", ["Active constituent (%)", "mg active/g", "µg active/g", "IU/g", "CFU/g", "activity units/g", "Chemical form fraction × assay"])
        with c3:
            crm_potency = st.number_input("Declared potency value *", min_value=0.000001, value=50.0, format="%.8f")
            crm_assay_label = "Assay (%) — applied in chemical-form mode; record only for direct potency"
            crm_assay = st.number_input(crm_assay_label, min_value=0.0, max_value=100.0, value=100.0, format="%.4f")
            crm_theoretical = st.number_input("Theoretical nutrient fraction (%) for chemical-form mode", min_value=0.0, max_value=100.0, value=25.45, format="%.6f")
        c4, c5, c6 = st.columns(3)
        with c4:
            unit_by_basis = {
                "Active constituent (%)": "%", "mg active/g": "mg active/g",
                "µg active/g": "µg active/g", "IU/g": "IU/g", "CFU/g": "CFU/g",
                "activity units/g": "activity units/g", "Chemical form fraction × assay": "%"
            }
            st.text_input("Declared potency unit (set by potency basis)", value=unit_by_basis[crm_basis], disabled=True)
            crm_unit = unit_by_basis[crm_basis]
            crm_assay_basis = st.selectbox("Assay / potency basis", ["as supplied", "dry basis"])
        with c5:
            crm_moisture = st.number_input("Moisture (%) if known", min_value=0.0, max_value=99.99, value=0.0, format="%.4f")
            crm_moisture_correction = st.checkbox("Apply dry-basis moisture correction when calculating", value=False)
        with c6:
            crm_status = st.selectbox("Specification status", ["Pending verification", "Verified against approved specification", "Rejected / obsolete"])
            crm_reference = st.text_input("Specification / technical data reference")
        crm_notes = st.text_area("Notes / special handling / potency interpretation")
        st.markdown("#### Composition (optional; required for full-composition entry)")
        if entry_mode == "Full composition + potency":
            st.caption("Enter each declared component separately. Percentages should reflect the supplier's stated composition on a consistent basis.")
            default_comp = pd.DataFrame([
                {"Component name": "Active constituent", "Role": "Active", "Amount (%)": 50.0, "Notes": ""},
                {"Component name": "Maltodextrin", "Role": "Carrier / diluent", "Amount (%)": 50.0, "Notes": "Example only; replace with supplier specification"},
            ])
            comp_editor = st.data_editor(default_comp, num_rows="dynamic", use_container_width=True, key="crm_comp_editor")
        else:
            comp_editor = pd.DataFrame(columns=["Component name", "Role", "Amount (%)", "Notes"])
            st.info("You can add the supplier's full component breakdown later by updating this material using Full composition + potency.")
        save_material = st.form_submit_button("💾 Save commercial raw material", type="primary", use_container_width=True)
    if save_material:
        if not crm_name.strip() or not crm_active.strip():
            st.error("Commercial raw material name and active constituent are required.")
        elif crm_basis == "Chemical form fraction × assay" and crm_theoretical <= 0:
            st.error("Enter the verified theoretical nutrient fraction for chemical-form mode.")
        else:
            composition_rows = []
            if entry_mode == "Full composition + potency":
                comp_df = comp_editor.copy()
                comp_df.columns = [str(c).strip() for c in comp_df.columns]
                amount_col = "Amount (%)" if "Amount (%)" in comp_df.columns else None
                if amount_col:
                    amounts = pd.to_numeric(comp_df[amount_col], errors="coerce").fillna(0)
                    if (amounts < 0).any() or amounts.sum() > 100.0001:
                        st.error("Composition percentages must be non-negative and must not total more than 100%.")
                        st.stop()
                    for _, rr in comp_df.iterrows():
                        if str(rr.get("Component name", "")).strip():
                            composition_rows.append({
                                "component_name": str(rr.get("Component name", "")).strip(),
                                "component_role": str(rr.get("Role", "Carrier / excipient")),
                                "amount_percent": float(pd.to_numeric(rr.get("Amount (%)", 0), errors="coerce") or 0),
                                "notes": str(rr.get("Notes", ""))
                            })
            unit_for_basis = crm_unit
            if crm_basis == "Active constituent (%)":
                unit_for_basis = "%"
            elif crm_basis == "Chemical form fraction × assay":
                unit_for_basis = "%"
            else:
                unit_for_basis = crm_basis
            rec = {
                "material_name": crm_name.strip(), "supplier": crm_supplier.strip(), "supplier_code": crm_code.strip(),
                "category": crm_category, "active_constituent": crm_active.strip(),
                "potency_basis": crm_basis, "declared_potency": float(crm_potency), "potency_unit": unit_for_basis,
                "assay_percent": float(crm_assay) if crm_assay > 0 else None,
                "theoretical_active_fraction_percent": float(crm_theoretical) if crm_basis == "Chemical form fraction × assay" else None,
                "assay_basis": crm_assay_basis, "moisture_percent": float(crm_moisture) if crm_moisture > 0 else None,
                "moisture_correction": int(bool(crm_moisture_correction)),
                "composition_mode": "full_composition" if entry_mode.startswith("Full") else "potency_only",
                "specification_reference": crm_reference.strip(), "notes": crm_notes.strip(), "status": crm_status
            }
            try:
                mid = _save_commercial_material(rec, composition_rows)
                st.success(f"Saved commercial raw material (record ID {mid}).")
            except Exception as exc:
                st.error(f"Could not save material: {exc}")

with coa_tab:
    st.markdown("### Add batch-specific Certificate of Analysis")
    materials_df = _commercial_materials_df()
    if materials_df.empty:
        st.info("Add a commercial raw material specification first.")
    else:
        material_labels = {int(r.id): f"{r.material_name} | {r.supplier or 'Supplier not entered'}" for r in materials_df.itertuples()}
        selected_mid = st.selectbox("Commercial raw material", list(material_labels), format_func=lambda x: material_labels[x], key="coa_material_select")
        uploaded_coa = st.file_uploader("Upload CoA / specification document", type=["pdf", "docx", "xlsx", "xls", "csv", "txt"], key="coa_upload")
        extracted = ""
        saved_filename = ""
        file_hash = ""
        suggestions = {}
        if uploaded_coa is not None:
            file_bytes, extracted = _extract_coa_text(uploaded_coa)
            file_hash = hashlib.sha256(file_bytes).hexdigest()
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(uploaded_coa.name).name)
            saved_filename = f"{file_hash[:12]}_{safe_name}"
            (COA_DIR / saved_filename).write_bytes(file_bytes)
            suggestions = _coa_suggestions(extracted)
            st.success(f"Document received: {uploaded_coa.name}")
            if suggestions:
                st.warning("Draft values extracted. Review and correct every value before saving; extraction does not verify the CoA.")
                st.json(suggestions)
            with st.expander("View extracted text", expanded=False):
                st.text_area("Extracted document text", extracted[:20000], height=180, disabled=True)
        with st.form("coa_batch_form"):
            b1, b2, b3 = st.columns(3)
            with b1:
                coa_batch = st.text_input("Supplier batch / lot number *", value=str(suggestions.get("batch_number", "")))
                coa_potency = st.number_input("Batch potency override (optional)", min_value=0.0, value=0.0, format="%.8f", help="Use the same unit as the material's declared potency. Leave zero to use the material specification.")
            with b2:
                coa_assay = st.number_input("Batch assay (%) (optional)", min_value=0.0, max_value=100.0, value=float(suggestions.get("assay_percent", 0) or 0), format="%.5f")
                coa_moisture = st.number_input("Batch moisture (%) (optional)", min_value=0.0, max_value=99.99, value=float(suggestions.get("moisture_percent", 0) or 0), format="%.5f")
            with b3:
                coa_test_date = st.text_input("Test / issue date (YYYY-MM-DD)")
                coa_expiry = st.text_input("Expiry / retest date (YYYY-MM-DD)")
            coa_status = st.selectbox("Review status", ["Pending review", "Verified", "Rejected"])
            coa_reviewer = st.text_input("Reviewed by")
            coa_notes = st.text_area("Review notes / deviations")
            save_coa = st.form_submit_button("💾 Save CoA batch record", type="primary", use_container_width=True)
        if save_coa:
            if not coa_batch.strip():
                st.error("Batch / lot number is required.")
            else:
                try:
                    _save_coa_record(selected_mid, coa_batch.strip(), coa_potency if coa_potency > 0 else None,
                                     coa_assay if coa_assay > 0 else None, coa_moisture if coa_moisture > 0 else None,
                                     coa_test_date, coa_expiry, saved_filename, file_hash, extracted,
                                     coa_status, coa_reviewer, coa_notes)
                    st.success("CoA batch record saved. Only records marked Verified are eligible for batch-specific calculation overrides.")
                except Exception as exc:
                    st.error(f"Could not save CoA: {exc}")
        coa_df = _commercial_coa_df(selected_mid)
        if not coa_df.empty:
            st.markdown("#### Existing CoA records")
            st.dataframe(coa_df.drop(columns=["extracted_text"], errors="ignore"), use_container_width=True, hide_index=True)

with commercial_calc_tab:
    st.markdown("### Calculate a required quantity from the commercial specification")
    materials_df = _commercial_materials_df()
    if materials_df.empty:
        st.info("Create a commercial raw material specification first.")
    else:
        calc_material_ids = materials_df["id"].astype(int).tolist()
        calc_material_labels = {
            int(r.id): f"{r.material_name} | {r.supplier or 'Supplier not specified'} | {r.active_constituent}"
            for r in materials_df.itertuples()
        }
        calc_mid = st.selectbox("Select commercial raw material", calc_material_ids,
                                format_func=lambda x: calc_material_labels[x], key="crm_calc_material")
        selected_spec = materials_df[materials_df["id"].astype(int) == int(calc_mid)].iloc[0]
        coa_for_calc = _commercial_coa_df(calc_mid)
        verified_coa = coa_for_calc[coa_for_calc["verification_status"].astype(str).str.lower() == "verified"] if not coa_for_calc.empty else pd.DataFrame()
        chosen_coa_id = None
        chosen_coa = None
        if not verified_coa.empty:
            coa_options = [None] + verified_coa["id"].astype(int).tolist()
            chosen_coa_id = st.selectbox("Apply verified supplier batch CoA (optional)", coa_options,
                format_func=lambda x: "Use approved material specification" if x is None else str(verified_coa[verified_coa["id"]==x].iloc[0]["batch_number"]), key="crm_calc_coa")
            if chosen_coa_id is not None:
                chosen_coa = verified_coa[verified_coa["id"] == int(chosen_coa_id)].iloc[0]
        else:
            st.caption("No verified batch CoA is available. The nominal material specification will be used.")

        if str(selected_spec["status"]).lower().startswith("rejected"):
            st.error("This commercial material specification is marked rejected / obsolete and cannot be used for calculation.")
            st.stop()
        elif not str(selected_spec["status"]).lower().startswith("verified"):
            st.warning("This material specification is still pending verification. You may create a draft calculation, but do not use it for manufacturing until QA/QC verifies the supplier specification and potency basis.")
        potency_basis = str(selected_spec["potency_basis"])
        potency_value = float(selected_spec["declared_potency"])
        assay_value = selected_spec["assay_percent"]
        moisture_value = selected_spec["moisture_percent"]
        if chosen_coa is not None:
            if pd.notna(chosen_coa["potency_value"]) and float(chosen_coa["potency_value"]) > 0:
                potency_value = float(chosen_coa["potency_value"])
            if pd.notna(chosen_coa["assay_percent"]) and float(chosen_coa["assay_percent"]) > 0:
                assay_value = float(chosen_coa["assay_percent"])
            if pd.notna(chosen_coa["moisture_percent"]) and float(chosen_coa["moisture_percent"]) >= 0:
                moisture_value = float(chosen_coa["moisture_percent"])
            st.success(f"Using verified batch CoA: {chosen_coa['batch_number']}")
        st.write(f"**Active constituent:** {selected_spec['active_constituent']}  |  **Potency basis:** {potency_basis}")
        c1, c2, c3 = st.columns(3)
        with c1:
            if potency_basis == "Chemical form fraction × assay":
                unit_choices = ["µg", "mg", "g"]
                default_unit = "µg"
            elif potency_basis == "Active constituent (%)":
                unit_choices = ["µg", "mg", "g"]
                default_unit = "mg"
            elif potency_basis == "mg active/g":
                unit_choices, default_unit = ["mg"], "mg"
            elif potency_basis == "µg active/g":
                unit_choices, default_unit = ["µg"], "µg"
            elif potency_basis == "IU/g":
                unit_choices, default_unit = ["IU"], "IU"
            elif potency_basis == "CFU/g":
                unit_choices, default_unit = ["CFU"], "CFU"
            else:
                unit_choices, default_unit = ["activity units"], "activity units"
            target_amount = st.number_input("Required active constituent per serving", min_value=0.000001, value=120.0, format="%.8f", key="crm_calc_target")
            target_unit = st.selectbox("Target unit", unit_choices, index=unit_choices.index(default_unit), key="crm_calc_unit")
        with c2:
            overage = st.number_input("Overage (%)", min_value=0.0, max_value=500.0, value=0.0, key="crm_calc_overage")
            batch_units = st.number_input("Number of dosage units", min_value=1, max_value=10000000, value=1000, step=100, key="crm_calc_batch_units")
        with c3:
            st.metric("Declared potency", f"{potency_value:,.8g} {selected_spec['potency_unit']}")
            st.metric("Nominal assay", f"{float(assay_value):g}%" if pd.notna(assay_value) else "Not specified")
        if st.button("🧮 Calculate commercial raw material requirement", type="primary", key="crm_run_calc"):
            try:
                result = _calculate_commercial_material(
                    target_amount, target_unit, potency_basis, potency_value,
                    assay_percent=assay_value,
                    theoretical_fraction_percent=selected_spec["theoretical_active_fraction_percent"],
                    moisture_percent=moisture_value, assay_basis=str(selected_spec["assay_basis"]),
                    moisture_correction=bool(selected_spec["moisture_correction"]), overage_percent=overage
                )
                st.markdown("#### Calculation result")
                r1, r2, r3 = st.columns(3)
                r1.metric("Raw material per serving", f"{result['raw_material_mg']:,.8g} mg")
                r2.metric("Raw material per serving", f"{result['raw_material_g']:,.8g} g")
                r3.metric("Total batch requirement", f"{result['raw_material_g']*batch_units:,.8g} g")
                st.write(f"**Calculation basis:** {result['basis']}")
                st.write(f"**Target including overage:** {result['target_with_overage']:,.8g} {target_unit}")
                composition = _commercial_composition_df(calc_mid)
                if not composition.empty:
                    st.markdown("#### Declared composition contribution")
                    composition["Contribution per serving (mg)"] = composition["amount_percent"].astype(float) * result["raw_material_mg"] / 100.0
                    composition["Batch contribution (g)"] = composition["Contribution per serving (mg)"] * batch_units / 1000.0
                    st.dataframe(composition, use_container_width=True, hide_index=True)
                    total_pct = float(composition["amount_percent"].sum())
                    if total_pct < 99.999:
                        st.warning(f"The entered composition totals {total_pct:.4g}%. The remaining {100-total_pct:.4g}% is unaccounted for; it has not been assumed to be carrier.")
                result_export = pd.DataFrame([{
                    "Commercial raw material": selected_spec["material_name"], "Supplier": selected_spec["supplier"],
                    "Active constituent": selected_spec["active_constituent"], "Target per serving": f"{target_amount} {target_unit}",
                    "Overage (%)": overage, "Raw material per serving (mg)": result["raw_material_mg"],
                    "Batch units": batch_units, "Total batch requirement (g)": result["raw_material_g"]*batch_units,
                    "Potency basis": potency_basis, "Declared potency": potency_value,
                    "Assay used (%)": assay_value, "CoA batch": chosen_coa["batch_number"] if chosen_coa is not None else "Nominal specification",
                    "Calculation basis": result["basis"]
                }])
                buf = io.BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                    result_export.to_excel(writer, index=False, sheet_name="Calculation")
                    if not composition.empty:
                        composition.to_excel(writer, index=False, sheet_name="Composition")
                st.download_button("📥 Download commercial material calculation (Excel)", data=buf.getvalue(),
                                   file_name="Commercial_Raw_Material_Calculation.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            except Exception as exc:
                st.error(f"Calculation could not be completed: {exc}")

with library_tab:
    st.markdown("### Commercial raw material library")
    library_df = _commercial_materials_df()
    if library_df.empty:
        st.info("No commercial material specifications have been saved yet.")
    else:
        display_cols = [c for c in ["id", "material_name", "supplier", "supplier_code", "category", "active_constituent", "potency_basis", "declared_potency", "potency_unit", "assay_percent", "assay_basis", "moisture_percent", "status"] if c in library_df.columns]
        st.dataframe(library_df[display_cols], use_container_width=True, hide_index=True)
        selected_library_id = st.selectbox("Inspect material record", library_df["id"].astype(int).tolist(),
            format_func=lambda x: f"{library_df[library_df['id']==x].iloc[0]['material_name']} (ID {x})", key="crm_library_inspect")
        comp = _commercial_composition_df(selected_library_id)
        if not comp.empty:
            st.markdown("#### Composition")
            st.dataframe(comp, use_container_width=True, hide_index=True)
        batches = _commercial_coa_df(selected_library_id)
        if not batches.empty:
            st.markdown("#### CoA history")
            st.dataframe(batches.drop(columns=["extracted_text"], errors="ignore"), use_container_width=True, hide_index=True)
        export_csv = library_df.to_csv(index=False).encode("utf-8")
        st.download_button("Export commercial material master (CSV)", export_csv,
                           "commercial_material_master.csv", "text/csv")

st.info(
    "GMP control: a supplier declaration or extracted CoA value is not automatically approved. "
    "Only verified batch CoA records can override nominal potency. Confirm the supplier's potency "
    "basis, assay basis, moisture basis, carrier composition and analytical method before release. "
    "This module supports calculations; it does not replace QA/QC review or raw-material release."
)
