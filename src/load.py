"""Load and normalize the two public sources.

1. NYSERDA "Statewide Distributed Solar Projects: Beginning 2000" (data.ny.gov wgsj-jt5f),
   filtered to utility == "Con Ed". One row per interconnected project, with substation and circuit.
2. Con Edison "EV Non Network Feeders" ArcGIS feature service (CECONY_EVM_Feeders_Prod).
   Layer 0: summer load headroom per feeder (one row per feeder segment, repeated).
   Layer 3: substation level data, including DG connected and queued MW.
"""
import csv, glob, json, os, re, subprocess
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
UA = "research-bot admin@example.com"
ARCGIS = "https://services.arcgis.com/ciPnsNFi1JLWVjva/arcgis/rest/services/CECONY_EVM_Feeders_Prod/FeatureServer"
NYSERDA = "https://data.ny.gov/resource/wgsj-jt5f.csv?$limit=500000&utility=Con%20Ed"


def norm_sub(s):
    """'Bensonhurst No. 2' and 'BENSONHURST NO.2' -> 'BENSONHURST NO.2'."""
    s = (s or "").upper().strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"NO\.?\s*(\d)", r"NO.\1", s)
    return s


def norm_circuit(s):
    return re.sub(r"\s+", "", (s or "").upper())


def fetch(force=False):
    """Download raw files into data/raw (gitignored). Uses curl so it honors system certs."""
    os.makedirs(os.path.join(RAW, "coned_arcgis"), exist_ok=True)
    dg = os.path.join(RAW, "nyserda_dg_coned.csv")
    if force or not os.path.exists(dg):
        subprocess.run(["curl", "-sL", "-A", UA, "-o", dg, NYSERDA], check=True)
    for layer in (0, 3):
        out = os.path.join(RAW, "coned_arcgis", f"l{layer}_0.json")
        if os.path.exists(out) and not force:
            continue
        n = json.loads(subprocess.run(
            ["curl", "-s", "-A", UA, f"{ARCGIS}/{layer}/query?where=1%3D1&returnCountOnly=true&f=json"],
            capture_output=True, text=True, check=True).stdout)["count"]
        for off in range(0, n, 2000):
            subprocess.run(["curl", "-s", "-m", "60", "-A", UA, "-o",
                            os.path.join(RAW, "coned_arcgis", f"l{layer}_{off}.json"),
                            f"{ARCGIS}/{layer}/query?where=1%3D1&outFields=*&returnGeometry=false"
                            f"&resultOffset={off}&resultRecordCount=2000&orderByFields=OBJECTID&f=json"],
                           check=True)


def _layer(layer):
    files = glob.glob(os.path.join(RAW, "coned_arcgis", f"l{layer}_*.json"))
    files.sort(key=lambda p: int(os.path.basename(p).split("_")[1][:-5]))
    for f in files:
        for ft in json.load(open(f))["features"]:
            yield ft["attributes"]


def load_feeders():
    """One record per (substation, feeder). Headroom is constant across a feeder's segments."""
    out = {}
    for a in _layer(0):
        k = (norm_sub(a["SUBSTATION"]), norm_circuit(a["FEEDER_ID"]))
        if k not in out:
            out[k] = dict(substation=k[0], circuit=k[1], xfmr_mw=a["TOTAL_XFMR_CAPACITY"],
                          kv=a["VOLTAGE_KV"], subst_peak=a["SUBST_PEAK"],
                          summer_headroom=a["EV_HEADROOM"], winter_headroom=a["ELEC_HEADROOM"],
                          segments=0)
        out[k]["segments"] += 1
    return list(out.values())


def load_substations():
    out = {}
    for a in _layer(3):
        k = norm_sub(a["SUBSTATION"])
        if k not in out:
            out[k] = dict(substation=k, connected_mw=a["CONNECTED"], queued_mw=a["QUEUED"],
                          total_mw=a["TOTAL"], subst_peak=a["SUBST_PEAK"],
                          bank_capacity=a["BANK_SUBSTATION_CAPACITY"], load_zone=a["LOAD_ZONE"],
                          v_protection=a["V_PROTECTION_THRESHOLD"], dg_analysis=a["DG_ANALYSIS"],
                          summer_cap=a["SUBST_SUMMER_CAP"], winter_cap=a["SUBST_WINTER_CAP"])
    return out


def load_dg():
    rows = []
    with open(os.path.join(RAW, "nyserda_dg_coned.csv")) as f:
        for r in csv.DictReader(f):
            rows.append(dict(
                id=r["project_id"], date=r["interconnection_date"][:10], year=int(r["interconnection_date"][:4]),
                division=r["division"], substation=norm_sub(r["substation"]), circuit=norm_circuit(r["circuit_id"]),
                kw=float(r["pv_system_size_kwac"] or 0), storage_kw=float(r["energy_storage_system_size_kwac"] or 0),
                developer=r["developer"], metering=r["metering_method"],
                n=int(float(r["number_of_projects"] or 1))))
    return rows
