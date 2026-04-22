"""
Coatinc Verzinkerij – Planning Optimizer
Versie: 1.1

Wijzigingen v1.1:
  - Manuur/ton stap 0,1 (was 0,5)
  - KG altijd gehele getallen met duizendtalscheidingsteken
  - Filter Verzinkt?: alleen 'Niet verzinkt' en lege waarden (te plannen orders)
  - Nieuw tabblad 'Te herplannen' met verplaatste orders (oud naar nieuw)
"""

import json
import os
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# ─────────────────────────────────────────────────────────────────────────────
APP_VERSION = "1.3"
APP_TITLE = "Coatinc Verzinkerij – Planning Optimizer"

SEGMENT_CONSTRUCTIE = "Constructie"
SEGMENT_SERIE = "Serie"
SEGMENT_MAATWERK = "Maatwerk en toelevering"
KNOWN_SEGMENTS = [SEGMENT_CONSTRUCTIE, SEGMENT_SERIE, SEGMENT_MAATWERK]
SEGMENT_OVERIG = "Overig"

st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(APP_TITLE)
st.caption(f"versie {APP_VERSION}")

_logo_path = os.path.join(os.path.dirname(__file__), "assets", "coatinc_logo.png")
if os.path.exists(_logo_path):
    st.sidebar.image(_logo_path, width=280)

st.markdown(
    """<style>
    div[data-testid='stDataFrame'] div[role='gridcell']{
        white-space: normal !important;
        line-height: 1.15em;
        padding: 0.18rem 0.28rem !important;
        font-size: 0.84rem !important;
    }
    div[data-testid='stDataFrame'] [data-testid='stHeaderCell'] {
        padding: 0.2rem 0.3rem !important;
        font-size: 0.82rem !important;
    }
    div[data-testid='stDataFrame'] { max-width: fit-content; }
    div[data-testid="stMetric"] {
        background: #f0f4fa;
        border: 1px solid #c8d8ee;
        padding: 12px 14px;
        border-radius: 10px;
    }
    </style>""",
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# Persistence
# ─────────────────────────────────────────────────────────────────────────────
APP_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "verzinkerij_settings.json"


def easter_sunday(year: int) -> pd.Timestamp:
    a = year % 19; b = year // 100; c = year % 100
    d = b // 4; e = b % 4; f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i = c // 4; k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return pd.Timestamp(year=year, month=month, day=day)


def nl_holidays_for_year(year: int) -> list[pd.Timestamp]:
    easter = easter_sunday(year)
    return sorted([
        pd.Timestamp(year=year, month=1, day=1),
        easter + timedelta(days=1),
        pd.Timestamp(year=year, month=4, day=27),
        pd.Timestamp(year=year, month=5, day=5),
        easter + timedelta(days=39),
        easter + timedelta(days=49),
        easter + timedelta(days=50),
        pd.Timestamp(year=year, month=12, day=25),
        pd.Timestamp(year=year, month=12, day=26),
    ])


def default_holiday_text() -> str:
    current_year = pd.Timestamp.now(tz=ZoneInfo("Europe/Amsterdam")).year
    dates = []
    for y in range(current_year - 1, current_year + 3):
        dates.extend(nl_holidays_for_year(y))
    return "\n".join(sorted({d.strftime("%Y-%m-%d") for d in dates}))


def load_persisted() -> dict:
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"holiday_text": default_holiday_text()}


def save_persisted(data: dict) -> None:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


persisted = load_persisted()
if "holiday_text" not in st.session_state:
    st.session_state["holiday_text"] = persisted.get("holiday_text", default_holiday_text())


def parse_holidays(txt: str) -> set[pd.Timestamp]:
    dates = set()
    for line in txt.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            dates.add(pd.to_datetime(line).normalize())
        except Exception:
            pass
    return dates


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────
st.sidebar.header("Capaciteit")
max_kg_per_dag = st.sidebar.number_input(
    "Max KG per dag", value=110_000, step=5_000, min_value=1_000,
    help="Hard capaciteitsplafond van de verzinkerij per werkdag.",
)

st.sidebar.subheader("Manuur-gewichten per segment")
st.sidebar.caption(
    "Gewogen gemiddelde manuur/ton (mh/t) per segment. Stap: 0,1."
)
# FIX 1: stap 0.1
mht_constructie = st.sidebar.number_input(
    "Manuur/ton – Constructie", value=3.0, step=0.1, min_value=0.1, format="%.1f"
)
mht_serie = st.sidebar.number_input(
    "Manuur/ton – Serie", value=4.5, step=0.1, min_value=0.1, format="%.1f"
)
mht_maatwerk = st.sidebar.number_input(
    "Manuur/ton – Maatwerk en toelevering", value=5.5, step=0.1, min_value=0.1, format="%.1f"
)

MANUUR_WEIGHTS = {
    SEGMENT_CONSTRUCTIE: mht_constructie,
    SEGMENT_SERIE: mht_serie,
    SEGMENT_MAATWERK: mht_maatwerk,
    SEGMENT_OVERIG: mht_serie,
}

st.sidebar.subheader("Leverdatum/buffer")
extra_buffer = st.sidebar.number_input(
    "Extra hard buffer (bovenop standaard, werkdagen)", value=0, step=1, min_value=0,
    help="0 = geen extra buffer. Poetscategorie bepaalt automatisch de buffer: "
         "Geen → 2 werkdagen, A/B/A+B → 3 werkdagen.",
)
st.sidebar.subheader("Fixeren")
fixeer_morgen = st.sidebar.checkbox("Fixeer ook volgende werkdag", value=True)
fixeer_overmorgen = st.sidebar.checkbox("Fixeer ook 2e volgende werkdag", value=False)

st.sidebar.subheader("Kalender")
exclude_weekends = st.sidebar.checkbox("Weekenden uitsluiten", value=True)
exclude_holidays = st.sidebar.checkbox("Feestdagen / sluitingsdagen uitsluiten", value=True)
st.sidebar.caption("NL-feestdagen zijn vooraf ingevuld. Aanpasbaar per regel.")
holiday_text = st.sidebar.text_area(
    "Feestdagen en sluitingsdagen (YYYY-MM-DD, één per regel)",
    key="holiday_text", height=220,
)
_s, _r = st.sidebar.columns(2)
if _s.button("Opslaan lijst", use_container_width=True):
    save_persisted({"holiday_text": st.session_state["holiday_text"]})
    st.sidebar.success("Opgeslagen.")
if _r.button("Reset NL", use_container_width=True):
    st.session_state["holiday_text"] = default_holiday_text()
    save_persisted({"holiday_text": st.session_state["holiday_text"]})
    st.rerun()

st.sidebar.subheader("Optimizer")
optimizer_methode = st.sidebar.selectbox(
    "Methode",
    ["Heuristiek – Laagste manuur/ton variatie (aanbevolen)",
     "Heuristiek – Vroegste deadline eerst (basis)"],
    index=0,
)
toon_reserveringen = st.sidebar.checkbox(
    "Reserveringen meenemen in planning", value=True,
    help="Als uitgevinkt worden alleen Definitieve orders meegenomen.",
)

# ─────────────────────────────────────────────────────────────────────────────
# Upload
# ─────────────────────────────────────────────────────────────────────────────
uploaded = st.file_uploader(
    "Upload Power BI export (Excel)", type=["xlsx"],
)

if not uploaded:
    st.info(
        "**Verwachte kolommen**: Nummer · Debiteurnaam · Gewicht [kg] · Segment · "
        "Aanleverdatum · Leverdatum (naar klant) · Type order · Verzinkt? · Poetscategorie\n\n"
        "Upload de Power BI export om te starten."
    )
    st.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────
def is_workday(d: pd.Timestamp, holidays_set: set) -> bool:
    dn = pd.Timestamp(d).normalize()
    return dn.weekday() < 5 and dn not in holidays_set


def subtract_workdays(d: pd.Timestamp, n: int, holidays_set: set) -> pd.Timestamp:
    if pd.isna(d):
        return pd.NaT
    cur = pd.Timestamp(d).normalize()
    count = 0
    while count < int(n):
        cur -= timedelta(days=1)
        if is_workday(cur, holidays_set):
            count += 1
    return cur


def add_workdays(d: pd.Timestamp, n: int, holidays_set: set) -> pd.Timestamp:
    if pd.isna(d):
        return pd.NaT
    cur = pd.Timestamp(d).normalize()
    count = 0
    while count < int(n):
        cur += timedelta(days=1)
        if is_workday(cur, holidays_set):
            count += 1
    return cur


def make_working_days(start, end, excl_we: bool, holidays_set: set, excl_hol: bool):
    out = []
    for d in pd.date_range(start=start, end=end, freq="D"):
        dn = d.normalize()
        if excl_we and dn.weekday() >= 5:
            continue
        if excl_hol and dn in holidays_set:
            continue
        out.append(dn)
    return out


def next_planning_days(base: pd.Timestamp, n: int, excl_we: bool, holidays_set: set, excl_hol: bool):
    out = []
    cur = pd.Timestamp(base).normalize()
    while len(out) < n:
        cur += timedelta(days=1)
        if excl_we and cur.weekday() >= 5:
            continue
        if excl_hol and cur in holidays_set:
            continue
        out.append(cur)
    return out


def canonicalize_segment(s) -> str:
    if pd.isna(s):
        return SEGMENT_OVERIG
    s = str(s).strip()
    if s in KNOWN_SEGMENTS:
        return s
    for ks in KNOWN_SEGMENTS:
        if ks.lower() in s.lower():
            return ks
    return SEGMENT_OVERIG


def est_manuur_per_ton(kg_per_seg: dict) -> float:
    """Gewogen gemiddelde manuur/ton: som(mht_seg * kg_seg) / totaal_kg.
    
    Voorbeeld: Constructie 144.878 kg × 2,0 = 289.756
               Maatwerk   131.155 kg × 5,5 = 721.352,5
               Totaal mh  1.163.516,5 / 314.135 kg = 3,7 mh/ton
    """
    total_kg = sum(kg_per_seg.values())
    if total_kg <= 0:
        return 0.0
    total_mh = sum(MANUUR_WEIGHTS.get(seg, mht_serie) * kg for seg, kg in kg_per_seg.items())
    return total_mh / total_kg


def fmt_kg(x) -> str:
    """FIX 2: geheel getal met punt als duizendtalscheider (NL-stijl)."""
    try:
        return f"{int(round(float(x))):,}".replace(",", ".")
    except Exception:
        return str(x)


def render_df(df_in: pd.DataFrame, height: int | str = "content"):
    df2 = df_in.copy()
    for c in df2.columns:
        low = str(c).lower()
        if "datum" in low or low.endswith("dag") or low == "dag":
            try:
                if pd.api.types.is_datetime64_any_dtype(df2[c]):
                    df2[c] = pd.to_datetime(df2[c], errors="coerce").dt.strftime("%d-%m-%Y")
            except Exception:
                pass
        # KG-kolommen: FIX 2
        if any(kw in low for kw in ["kg", "constructie kg", "serie kg", "maatwerk kg", "overig kg"]):
            try:
                df2[c] = df2[c].apply(lambda v: fmt_kg(v) if pd.notna(v) and str(v) not in ("", "nan") else "")
            except Exception:
                pass
    st.dataframe(df2, use_container_width=False, hide_index=True, height=height)


# ─────────────────────────────────────────────────────────────────────────────
# Inlezen & opschonen
# ─────────────────────────────────────────────────────────────────────────────
raw = pd.read_excel(uploaded)

required_cols = ["Nummer", "Gewicht [kg]", "Leverdatum (naar klant)", "Segment"]
missing = [c for c in required_cols if c not in raw.columns]
if missing:
    st.error(f"Kolommen ontbreken in het bestand: {', '.join(missing)}")
    st.stop()

df = raw.copy()

# FIX 3: Filter Verzinkt? → alleen 'Niet verzinkt' en lege waarden (nog te verzinken)
if "Verzinkt?" in df.columns:
    verzinkt_str = df["Verzinkt?"].astype(str).str.strip().str.lower()
    mask_te_plannen = verzinkt_str.isin(["niet verzinkt", "nan", "", "none", "nat"])
    df = df[mask_te_plannen].copy()
    if df.empty:
        st.warning(
            "Na filteren op 'Niet verzinkt / leeg' zijn er geen orders meer over. "
            "Controleer of de kolom 'Verzinkt?' de juiste waarden bevat ('Niet verzinkt')."
        )
        st.stop()

# Filter op Type order
if "Type order" in df.columns and not toon_reserveringen:
    df = df[df["Type order"].astype(str).str.lower() == "definitief"].copy()

# Normalize dates
for col in ["Aanleverdatum", "Leverdatum (naar klant)", "Verzinkdatum corr. "]:
    if col in df.columns:
        df[col] = pd.to_datetime(df[col], errors="coerce")
        try:
            if getattr(df[col].dt, "tz", None) is not None:
                df[col] = df[col].dt.tz_convert("Europe/Amsterdam").dt.tz_localize(None)
        except Exception:
            df[col] = pd.to_datetime(df[col].astype(str), errors="coerce")
        df[col] = df[col].dt.normalize()

# FIX 2: KG als integer
df["Gewicht_kg"] = pd.to_numeric(df["Gewicht [kg]"], errors="coerce").fillna(0).round(0).astype(int)
df["Segment_norm"] = df["Segment"].apply(canonicalize_segment)
df["_HasPoets"] = False
if "Poetscategorie" in df.columns:
    df["_HasPoets"] = df["Poetscategorie"].astype(str).str.strip().str.lower() != "geen"

df = df.reset_index(drop=True)
df["_RowID"] = df.index

# ─────────────────────────────────────────────────────────────────────────────
# Kalender
# ─────────────────────────────────────────────────────────────────────────────
holidays = parse_holidays(st.session_state["holiday_text"])
vandaag = pd.Timestamp.now(tz=ZoneInfo("Europe/Amsterdam")).normalize().tz_localize(None)

volgende_werkdagen = next_planning_days(vandaag, 2, exclude_weekends, holidays, exclude_holidays)
volgende_werkdag = volgende_werkdagen[0] if volgende_werkdagen else vandaag + timedelta(days=1)
tweede_volgende_werkdag = volgende_werkdagen[1] if len(volgende_werkdagen) >= 2 else volgende_werkdag + timedelta(days=1)

# ─────────────────────────────────────────────────────────────────────────────
# Vensters & datums
# ─────────────────────────────────────────────────────────────────────────────
df["_Buffer"] = df.apply(
    lambda r: (3 if r["_HasPoets"] else 2) + extra_buffer,
    axis=1,
)

df["LaatsteToegestaneDag"] = df.apply(
    lambda r: subtract_workdays(r["Leverdatum (naar klant)"], int(r["_Buffer"]), holidays),
    axis=1,
)

start_plan = (vandaag + timedelta(days=1)).normalize()


def vroegste_dag(row) -> pd.Timestamp:
    e = start_plan
    aanlever = row.get("Aanleverdatum", pd.NaT)
    if pd.notna(aanlever):
        e = max(e, pd.Timestamp(aanlever).normalize() + timedelta(days=1))
    return e


df["VroegsteDag"] = df.apply(vroegste_dag, axis=1)

if "Verzinkdatum corr. " in df.columns:
    df["OudeVerzinkdatum"] = df["Verzinkdatum corr. "].copy()
else:
    df["OudeVerzinkdatum"] = df.apply(
        lambda r: subtract_workdays(r["Leverdatum (naar klant)"], int(r["_Buffer"]), holidays),
        axis=1,
    )

df["Gefixeerd"] = df["OudeVerzinkdatum"].dt.normalize().le(vandaag).fillna(False)
if fixeer_morgen:
    df.loc[df["OudeVerzinkdatum"].dt.normalize() == volgende_werkdag, "Gefixeerd"] = True
if fixeer_overmorgen:
    df.loc[df["OudeVerzinkdatum"].dt.normalize() == tweede_volgende_werkdag, "Gefixeerd"] = True

max_lever = df["Leverdatum (naar klant)"].max()
if pd.isna(max_lever):
    st.error("Geen geldige leverdatums gevonden.")
    st.stop()

horizon_end = (max_lever + timedelta(days=14)).normalize()
working_days = make_working_days(start_plan, horizon_end, exclude_weekends, holidays, exclude_holidays)

locked_days: set[pd.Timestamp] = set()
locked_days.update(
    pd.to_datetime(df.loc[df["Gefixeerd"], "OudeVerzinkdatum"], errors="coerce")
    .dt.normalize().dropna().unique()
)
if fixeer_morgen:
    locked_days.add(volgende_werkdag)
if fixeer_overmorgen:
    locked_days.add(tweede_volgende_werkdag)

candidate_days = [d for d in working_days if d not in locked_days]

if not candidate_days:
    st.error("Geen planbare dagen in de horizon.")
    st.stop()

fixed_rows = df[df["Gefixeerd"]].copy()
fixed_rows["_VZ_N"] = pd.to_datetime(fixed_rows["OudeVerzinkdatum"], errors="coerce").dt.normalize()
fixed_kg_per_seg_day: dict[tuple, float] = (
    fixed_rows.groupby(["_VZ_N", "Segment_norm"])["Gewicht_kg"].sum().to_dict()
)

# ─────────────────────────────────────────────────────────────────────────────
# Optimizer
# ─────────────────────────────────────────────────────────────────────────────
def solve(df_in: pd.DataFrame, methode: str):
    dfh = df_in.copy()

    day_kg_seg: dict[pd.Timestamp, dict[str, float]] = {}
    for d in candidate_days:
        day_kg_seg[d] = {}
        for seg in KNOWN_SEGMENTS + [SEGMENT_OVERIG]:
            day_kg_seg[d][seg] = float(fixed_kg_per_seg_day.get((d, seg), 0.0))

    def total_kg(d):
        return sum(day_kg_seg[d].values())

    # Globale target = gewogen gemiddelde manuur/ton over alle orders
    target_num = sum(
        MANUUR_WEIGHTS.get(r["Segment_norm"], mht_serie) * r["Gewicht_kg"]
        for _, r in dfh.iterrows()
    )
    target_kg_total = dfh["Gewicht_kg"].sum()
    target_mht = (target_num / target_kg_total) if target_kg_total > 0 else mht_serie

    new_dates: dict = {}
    unplanned_reason: dict = {}

    sort_by_deadline = dfh.sort_values(
        ["LaatsteToegestaneDag", "Gewicht_kg"],
        ascending=[True, False], na_position="last",
    )

    for idx, row in sort_by_deadline.iterrows():
        if row["Gefixeerd"]:
            new_dates[idx] = row["OudeVerzinkdatum"]
            continue

        feas = [
            d for d in candidate_days
            if d >= row["VroegsteDag"]
            and pd.notna(row["LaatsteToegestaneDag"])
            and d <= row["LaatsteToegestaneDag"]
        ]

        if not feas:
            new_dates[idx] = pd.NaT
            if (pd.notna(row["VroegsteDag"]) and pd.notna(row["LaatsteToegestaneDag"])
                    and row["VroegsteDag"] > row["LaatsteToegestaneDag"]):
                unplanned_reason[idx] = "Venster ongeldig: vroegste dag na uiterste dag"
            else:
                unplanned_reason[idx] = "Geen planbare dag binnen leverdatum-venster"
            continue

        kg = float(row["Gewicht_kg"])
        seg = row["Segment_norm"]
        best_day = None
        best_score = float("inf")

        for d in feas:
            if total_kg(d) + kg > max_kg_per_dag:
                continue
            if methode.startswith("Heuristiek – Laagste"):
                sim = dict(day_kg_seg[d])
                sim[seg] = sim.get(seg, 0.0) + kg
                score = abs(est_manuur_per_ton(sim) - target_mht) + (d - candidate_days[0]).days * 0.0001
            else:
                score = (d - candidate_days[0]).days
            if score < best_score:
                best_score = score
                best_day = d

        if best_day is None:
            new_dates[idx] = pd.NaT
            unplanned_reason[idx] = "KG-capaciteit op alle haalbare dagen vol"
            continue

        new_dates[idx] = best_day
        day_kg_seg[best_day][seg] = day_kg_seg[best_day].get(seg, 0.0) + kg

    return new_dates, unplanned_reason


new_dates, unplanned_reason = solve(df, optimizer_methode)

df["NieuweVerzinkdatum"] = pd.to_datetime(
    pd.Series(new_dates, dtype="object").reindex(df.index), errors="coerce"
).dt.normalize()

df["NieuwePoetsdatum"] = df.apply(
    lambda r: add_workdays(r["NieuweVerzinkdatum"], 1, holidays)
    if r["_HasPoets"] and pd.notna(r["NieuweVerzinkdatum"]) else pd.NaT,
    axis=1,
)

df["Niet_planbaar_reden"] = df.index.map(lambda i: unplanned_reason.get(i, ""))
df["Gewijzigd"] = (
    df["NieuweVerzinkdatum"].dt.normalize().ne(df["OudeVerzinkdatum"].dt.normalize())
    & ~df["Gefixeerd"]
)

# ─────────────────────────────────────────────────────────────────────────────
# KPI helpers
# ─────────────────────────────────────────────────────────────────────────────
def dagoverzicht(df_in: pd.DataFrame, datumkol: str) -> pd.DataFrame:
    rows = df_in[df_in[datumkol].notna()].copy()
    rows["_D"] = rows[datumkol].dt.normalize()
    result = []
    for d, g in rows.groupby("_D"):
        tot_kg = int(round(g["Gewicht_kg"].sum()))
        kg_per_seg = g.groupby("Segment_norm")["Gewicht_kg"].sum().to_dict()
        result.append({
            "Dag": d,
            "Orders": len(g),
            "Totaal KG": tot_kg,
            "Belasting %": round(tot_kg / max_kg_per_dag * 100, 1),
            "Constructie KG": int(round(kg_per_seg.get(SEGMENT_CONSTRUCTIE, 0))),
            "Serie KG": int(round(kg_per_seg.get(SEGMENT_SERIE, 0))),
            "Maatwerk KG": int(round(kg_per_seg.get(SEGMENT_MAATWERK, 0))),
            "Overig KG": int(round(kg_per_seg.get(SEGMENT_OVERIG, 0))),
            "Est. manuur/ton": round(est_manuur_per_ton(kg_per_seg), 2),
        })
    return pd.DataFrame(result).sort_values("Dag").reset_index(drop=True)


def bereken_kpi(df_in: pd.DataFrame, datumkol: str) -> dict:
    rows = df_in[df_in[datumkol].notna()].copy()
    rows["_D"] = rows[datumkol].dt.normalize()
    dag_mht, dag_kg = [], []
    for _, g in rows.groupby("_D"):
        tot_kg = g["Gewicht_kg"].sum()
        kg_per_seg = g.groupby("Segment_norm")["Gewicht_kg"].sum().to_dict()
        dag_mht.append(est_manuur_per_ton(kg_per_seg))
        dag_kg.append(tot_kg)
    if not dag_mht:
        return {"avg_mht": 0, "std_mht": 0, "avg_kg": 0, "std_kg": 0,
                "min_kg": 0, "max_kg": 0, "n_dagen": 0}
    s = pd.Series(dag_mht)
    kg_s = pd.Series(dag_kg)
    return {
        "avg_mht": round(s.mean(), 2),
        "std_mht": round(s.std(), 2),
        "avg_kg": int(round(kg_s.mean())),
        "std_kg": int(round(kg_s.std())),
        "min_kg": int(round(kg_s.min())),
        "max_kg": int(round(kg_s.max())),
        "n_dagen": len(dag_mht),
    }


kpi_oud = bereken_kpi(df, "OudeVerzinkdatum")
kpi_nieuw = bereken_kpi(df, "NieuweVerzinkdatum")

# FIX 4: Te herplannen = verplaatste, niet-gefixeerde orders
herplan_df = df[df["Gewijzigd"] & df["NieuweVerzinkdatum"].notna()].copy()
herplan_df["Verplaatsrichting"] = herplan_df.apply(
    lambda r: "Eerder" if r["NieuweVerzinkdatum"] < r["OudeVerzinkdatum"] else "Later",
    axis=1,
)

# ─────────────────────────────────────────────────────────────────────────────
# Tabs
# ─────────────────────────────────────────────────────────────────────────────
tabs = st.tabs([
    "📊 KPI vergelijking",
    "📅 Dagoverzicht – Nieuw",
    "📅 Dagoverzicht – Oud",
    "🔄 Te herplannen",
    "📋 Detailplanning",
    "⚠️ Niet planbaar",
    "⚙️ Instellingen",
])

# ── Tab 0: KPI ────────────────────────────────────────────────────────────────
with tabs[0]:
    st.subheader("KPI vergelijking: huidige vs. geoptimaliseerde planning")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Gem. manuur/ton (nieuw)", f"{kpi_nieuw['avg_mht']:.2f}",
                  delta=f"{kpi_nieuw['avg_mht'] - kpi_oud['avg_mht']:+.2f} vs. oud",
                  delta_color="inverse")
    with c2:
        st.metric("Std. manuur/ton (nieuw)", f"{kpi_nieuw['std_mht']:.2f}",
                  delta=f"{kpi_nieuw['std_mht'] - kpi_oud['std_mht']:+.2f} vs. oud",
                  delta_color="inverse")
    with c3:
        st.metric("Gem. KG per dag (nieuw)", fmt_kg(kpi_nieuw["avg_kg"]),
                  delta=fmt_kg(kpi_nieuw["avg_kg"] - kpi_oud["avg_kg"]))
    with c4:
        st.metric("Std. KG per dag (nieuw)", fmt_kg(kpi_nieuw["std_kg"]),
                  delta=fmt_kg(kpi_nieuw["std_kg"] - kpi_oud["std_kg"]),
                  delta_color="inverse")

    st.markdown("---")
    st.subheader("Segmentverdeling totaal")
    seg_t = df.groupby("Segment_norm")["Gewicht_kg"].sum().reset_index()
    seg_t.columns = ["Segment", "Totaal KG"]
    seg_t["Totaal KG"] = seg_t["Totaal KG"].round(0).astype(int)
    seg_t["% van totaal"] = (seg_t["Totaal KG"] / seg_t["Totaal KG"].sum() * 100).round(1)
    seg_t["Est. manuur/ton"] = seg_t["Segment"].map(MANUUR_WEIGHTS).round(1)
    render_df(seg_t)

    st.markdown("---")
    st.subheader("KPI detail")
    render_df(pd.DataFrame([
        {"KPI": "Gem. manuur/ton per dag (gewogen gem.)",
         "Oud": kpi_oud["avg_mht"], "Nieuw": kpi_nieuw["avg_mht"],
         "Verschil": round(kpi_nieuw["avg_mht"] - kpi_oud["avg_mht"], 2)},
        {"KPI": "Std. afwijking manuur/ton",
         "Oud": kpi_oud["std_mht"], "Nieuw": kpi_nieuw["std_mht"],
         "Verschil": round(kpi_nieuw["std_mht"] - kpi_oud["std_mht"], 2)},
        {"KPI": "Gem. KG per dag",
         "Oud": kpi_oud["avg_kg"], "Nieuw": kpi_nieuw["avg_kg"],
         "Verschil": kpi_nieuw["avg_kg"] - kpi_oud["avg_kg"]},
        {"KPI": "Std. afwijking KG per dag",
         "Oud": kpi_oud["std_kg"], "Nieuw": kpi_nieuw["std_kg"],
         "Verschil": kpi_nieuw["std_kg"] - kpi_oud["std_kg"]},
        {"KPI": "Min KG per dag",
         "Oud": kpi_oud["min_kg"], "Nieuw": kpi_nieuw["min_kg"],
         "Verschil": kpi_nieuw["min_kg"] - kpi_oud["min_kg"]},
        {"KPI": "Max KG per dag",
         "Oud": kpi_oud["max_kg"], "Nieuw": kpi_nieuw["max_kg"],
         "Verschil": kpi_nieuw["max_kg"] - kpi_oud["max_kg"]},
        {"KPI": "Aantal geplande werkdagen",
         "Oud": kpi_oud["n_dagen"], "Nieuw": kpi_nieuw["n_dagen"],
         "Verschil": kpi_nieuw["n_dagen"] - kpi_oud["n_dagen"]},
    ]))

# ── Tab 1: Dagoverzicht Nieuw ─────────────────────────────────────────────────
with tabs[1]:
    st.subheader("Dagoverzicht – geoptimaliseerde planning")
    dag_nieuw = dagoverzicht(df, "NieuweVerzinkdatum")
    if dag_nieuw.empty:
        st.info("Geen orders gepland.")
    else:
        render_df(dag_nieuw)
        st.markdown("---")
        st.markdown("**Segmentverdeling per dag (KG)**")
        seg_dag = df[df["NieuweVerzinkdatum"].notna()].copy()
        seg_dag["_D"] = seg_dag["NieuweVerzinkdatum"].dt.strftime("%d-%m")
        pivot = seg_dag.pivot_table(
            index="_D", columns="Segment_norm", values="Gewicht_kg",
            aggfunc="sum", fill_value=0
        ).reset_index().rename(columns={"_D": "Dag"})
        for col in pivot.columns:
            if col != "Dag":
                pivot[col] = pivot[col].round(0).astype(int)
        render_df(pivot)

# ── Tab 2: Dagoverzicht Oud ───────────────────────────────────────────────────
with tabs[2]:
    st.subheader("Dagoverzicht – huidige (leverdatum-gebaseerde) planning")
    dag_oud_tbl = dagoverzicht(df, "OudeVerzinkdatum")
    if dag_oud_tbl.empty:
        st.info("Geen orders in oude planning.")
    else:
        render_df(dag_oud_tbl)

# ── Tab 3: Te herplannen (FIX 4) ─────────────────────────────────────────────
with tabs[3]:
    st.subheader("Te herplannen orders")
    st.caption(
        "Orders waarbij de geoptimaliseerde verzinkdatum afwijkt van de huidige datum. "
        "Gefixeerde orders zijn hier niet in opgenomen."
    )
    if herplan_df.empty:
        st.success("Geen orders zijn verplaatst door de optimizer.")
    else:
        n_eerder = (herplan_df["Verplaatsrichting"] == "Eerder").sum()
        n_later = (herplan_df["Verplaatsrichting"] == "Later").sum()
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Totaal verplaatst", len(herplan_df))
        col_b.metric("Eerder gepland ←", n_eerder)
        col_c.metric("Later gepland →", n_later)

        st.markdown("---")
        hp_cols = ["Nummer", "Debiteurnaam", "Segment_norm", "Gewicht_kg",
                   "OudeVerzinkdatum", "NieuweVerzinkdatum",
                   "Leverdatum (naar klant)", "Verplaatsrichting"]
        hp_cols = [c for c in hp_cols if c in herplan_df.columns]
        hp_rename = {
            "Segment_norm": "Segment",
            "Gewicht_kg": "Gewicht (kg)",
            "OudeVerzinkdatum": "Van (huidige datum)",
            "NieuweVerzinkdatum": "Naar (nieuwe datum)",
            "Leverdatum (naar klant)": "Leverdatum",
        }
        hp_show = herplan_df[hp_cols].rename(columns=hp_rename).sort_values(
            "Van (huidige datum)"
        ).reset_index(drop=True)
        render_df(hp_show, height=420)

        st.markdown("---")
        st.markdown("**KG-beweging per dag**")
        van_grp = (
            herplan_df.groupby(herplan_df["OudeVerzinkdatum"].dt.normalize())["Gewicht_kg"]
            .sum().round(0).astype(int).reset_index()
        )
        van_grp.columns = ["Datum", "KG verplaatst van"]
        naar_grp = (
            herplan_df.groupby(herplan_df["NieuweVerzinkdatum"].dt.normalize())["Gewicht_kg"]
            .sum().round(0).astype(int).reset_index()
        )
        naar_grp.columns = ["Datum", "KG verplaatst naar"]
        beweging = pd.merge(van_grp, naar_grp, on="Datum", how="outer").fillna(0)
        beweging["KG verplaatst van"] = beweging["KG verplaatst van"].astype(int)
        beweging["KG verplaatst naar"] = beweging["KG verplaatst naar"].astype(int)
        beweging = beweging.sort_values("Datum").reset_index(drop=True)
        render_df(beweging)

# ── Tab 4: Detailplanning ────────────────────────────────────────────────────
with tabs[4]:
    st.subheader("Detailplanning – alle orders")
    detail_cols = ["Nummer", "Debiteurnaam", "Segment_norm", "Gewicht_kg",
                   "Aanleverdatum", "Leverdatum (naar klant)",
                   "OudeVerzinkdatum", "NieuweVerzinkdatum",
                   "NieuwePoetsdatum", "LaatsteToegestaneDag",
                   "Gefixeerd", "Gewijzigd"]
    detail_cols = [c for c in detail_cols if c in df.columns]
    rename_detail = {
        "Segment_norm": "Segment", "Gewicht_kg": "Gewicht (kg)",
        "OudeVerzinkdatum": "Huidige verzinkdatum",
        "NieuweVerzinkdatum": "Nieuwe verzinkdatum",
        "NieuwePoetsdatum": "Nieuwe poetsdatum",
        "LaatsteToegestaneDag": "Uiterste verzinkdatum",
    }
    render_df(df[detail_cols].rename(columns=rename_detail), height=480)

# ── Tab 5: Niet planbaar ─────────────────────────────────────────────────────
with tabs[5]:
    st.subheader("Niet planbare orders")
    niet_plan = df[df["NieuweVerzinkdatum"].isna() & ~df["Gefixeerd"]].copy()
    if niet_plan.empty:
        st.success("Alle orders zijn planbaar binnen de beschikbare horizon.")
    else:
        st.warning(f"{len(niet_plan)} order(s) konden niet worden ingepland.")
        np_cols = ["Nummer", "Segment_norm", "Gewicht_kg",
                   "Aanleverdatum", "Leverdatum (naar klant)",
                   "VroegsteDag", "LaatsteToegestaneDag", "Niet_planbaar_reden"]
        np_rename = {
            "Segment_norm": "Segment", "Gewicht_kg": "Gewicht (kg)",
            "VroegsteDag": "Vroegste dag", "LaatsteToegestaneDag": "Uiterste dag",
            "Niet_planbaar_reden": "Reden",
        }
        render_df(niet_plan[[c for c in np_cols if c in niet_plan.columns]].rename(columns=np_rename))

# ── Tab 6: Instellingen ──────────────────────────────────────────────────────
with tabs[6]:
    st.subheader("Actieve instellingen")
    render_df(pd.DataFrame([
        ("Max KG per dag", fmt_kg(max_kg_per_dag)),
        ("Buffer geen poetsen (werkdagen)", f"2 + {extra_buffer} extra = {2 + extra_buffer}"),
        ("Buffer met poetsen (werkdagen)", f"3 + {extra_buffer} extra = {3 + extra_buffer}"),
        ("Manuur/ton Constructie", f"{mht_constructie:.1f}"),
        ("Manuur/ton Serie", f"{mht_serie:.1f}"),
        ("Manuur/ton Maatwerk en toelevering", f"{mht_maatwerk:.1f}"),
        ("Optimizer methode", optimizer_methode),
        ("Fixeer volgende werkdag", "Ja" if fixeer_morgen else "Nee"),
        ("Fixeer 2e volgende werkdag", "Ja" if fixeer_overmorgen else "Nee"),
        ("Weekenden uitsluiten", "Ja" if exclude_weekends else "Nee"),
        ("Feestdagen uitsluiten", "Ja" if exclude_holidays else "Nee"),
        ("Reserveringen meenemen", "Ja" if toon_reserveringen else "Nee"),
        ("App versie", APP_VERSION),
        ("Aantal feestdagen/sluitingsdagen", len(holidays)),
    ], columns=["Instelling", "Waarde"]))

# ─────────────────────────────────────────────────────────────────────────────
# Export Excel
# ─────────────────────────────────────────────────────────────────────────────
output = BytesIO()

kpi_export_df = pd.DataFrame([
    {"KPI": "Gem. manuur/ton per dag (gewogen gem.)",
     "Oud": kpi_oud["avg_mht"], "Nieuw": kpi_nieuw["avg_mht"],
     "Verschil": round(kpi_nieuw["avg_mht"] - kpi_oud["avg_mht"], 2)},
    {"KPI": "Std. afwijking manuur/ton",
     "Oud": kpi_oud["std_mht"], "Nieuw": kpi_nieuw["std_mht"],
     "Verschil": round(kpi_nieuw["std_mht"] - kpi_oud["std_mht"], 2)},
    {"KPI": "Gem. KG per dag",
     "Oud": kpi_oud["avg_kg"], "Nieuw": kpi_nieuw["avg_kg"],
     "Verschil": kpi_nieuw["avg_kg"] - kpi_oud["avg_kg"]},
    {"KPI": "Std. afwijking KG per dag",
     "Oud": kpi_oud["std_kg"], "Nieuw": kpi_nieuw["std_kg"],
     "Verschil": kpi_nieuw["std_kg"] - kpi_oud["std_kg"]},
    {"KPI": "Min KG per dag",
     "Oud": kpi_oud["min_kg"], "Nieuw": kpi_nieuw["min_kg"],
     "Verschil": kpi_nieuw["min_kg"] - kpi_oud["min_kg"]},
    {"KPI": "Max KG per dag",
     "Oud": kpi_oud["max_kg"], "Nieuw": kpi_nieuw["max_kg"],
     "Verschil": kpi_nieuw["max_kg"] - kpi_oud["max_kg"]},
])

export_detail = df.copy().rename(columns={
    "Segment_norm": "Segment", "Gewicht_kg": "Gewicht (kg)",
    "OudeVerzinkdatum": "Huidige verzinkdatum",
    "NieuweVerzinkdatum": "Nieuwe verzinkdatum",
    "NieuwePoetsdatum": "Nieuwe poetsdatum",
    "LaatsteToegestaneDag": "Uiterste verzinkdatum",
    "VroegsteDag": "Vroegste verzinkdatum",
    "Niet_planbaar_reden": "Reden niet planbaar",
})
export_detail = export_detail.drop(
    columns=[c for c in export_detail.columns if c.startswith("_")], errors="ignore"
)

hp_exp = herplan_df.copy().rename(columns={
    "Segment_norm": "Segment", "Gewicht_kg": "Gewicht (kg)",
    "OudeVerzinkdatum": "Van (huidige datum)",
    "NieuweVerzinkdatum": "Naar (nieuwe datum)",
    "Leverdatum (naar klant)": "Leverdatum",
})
hp_exp_cols = ["Nummer", "Debiteurnaam", "Segment", "Gewicht (kg)",
               "Van (huidige datum)", "Naar (nieuwe datum)", "Leverdatum", "Verplaatsrichting"]
hp_exp = hp_exp[[c for c in hp_exp_cols if c in hp_exp.columns]]

seg_exp = df.groupby("Segment_norm")["Gewicht_kg"].sum().reset_index()
seg_exp.columns = ["Segment", "Totaal KG"]
seg_exp["Totaal KG"] = seg_exp["Totaal KG"].round(0).astype(int)
seg_exp["% van totaal"] = (seg_exp["Totaal KG"] / seg_exp["Totaal KG"].sum() * 100).round(1)

with pd.ExcelWriter(output, engine="openpyxl") as writer:
    export_detail.to_excel(writer, index=False, sheet_name="Resultaat")
    hp_exp.to_excel(writer, index=False, sheet_name="Te herplannen")
    dagoverzicht(df, "NieuweVerzinkdatum").to_excel(writer, index=False, sheet_name="Dagoverzicht nieuw")
    dagoverzicht(df, "OudeVerzinkdatum").to_excel(writer, index=False, sheet_name="Dagoverzicht oud")
    kpi_export_df.to_excel(writer, index=False, sheet_name="KPI vergelijking")
    seg_exp.to_excel(writer, index=False, sheet_name="Segmentverdeling")
    pd.DataFrame([
        ("Max KG per dag", max_kg_per_dag),
        ("Buffer geen poetsen (werkdagen)", 2 + extra_buffer),
        ("Buffer met poetsen (werkdagen)", 3 + extra_buffer),
        ("Manuur/ton Constructie", mht_constructie),
        ("Manuur/ton Serie", mht_serie),
        ("Manuur/ton Maatwerk en toelevering", mht_maatwerk),
        ("Optimizer methode", optimizer_methode),
        ("App versie", APP_VERSION),
    ], columns=["Instelling", "Waarde"]).to_excel(writer, index=False, sheet_name="Instellingen")

    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter

    wb = writer.book
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    thin = Side(style="thin", color="D9E2F3")
    hborder = Border(left=thin, right=thin, top=thin, bottom=thin)
    dborder = Border(bottom=thin)

    for wsname in wb.sheetnames:
        ws = wb[wsname]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.border = hborder
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 26
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.border = dborder
                cell.alignment = Alignment(vertical="top", wrap_text=False)
        for j, header in enumerate(ws[1], start=1):
            if header.value is None:
                continue
            h = str(header.value).lower()
            for row in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                c = row[0]
                if "datum" in h or h.endswith("dag") or h == "dag":
                    if hasattr(c.value, "year"):
                        c.number_format = "DD-MM-YYYY"
                # KG: geheel getal met punt als duizendtalscheider (NL: #.##0)
                if "kg" in h and isinstance(c.value, (int, float)):
                    c.number_format = "[$-413]#.##0"   # 413 = NL locale
                # Percentages en decimale getallen: komma als decimaalscheider
                if "%" in h and isinstance(c.value, (int, float)):
                    c.number_format = "[$-413]0,0"
                if "manuur" in h and isinstance(c.value, (int, float)):
                    c.number_format = "[$-413]0,00"
        for col_cells in ws.columns:
            col_letter = get_column_letter(col_cells[0].column)
            head = str(col_cells[0].value) if col_cells[0].value else ""
            lengths = [len(str(c.value)) for c in col_cells[1:] if c.value is not None]
            max_len = max([len(head)] + lengths) if lengths else len(head)
            ws.column_dimensions[col_letter].width = max(12, min(55, max_len + 2))

output.seek(0)
st.download_button(
    "⬇️ Download resultaat (Excel)",
    data=output.getvalue(),
    file_name="verzinkerij_planning_resultaat.xlsx",
    type="primary",
)
