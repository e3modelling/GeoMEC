import sys
from pathlib import Path
import pandas as pd
import re
import time
import shutil

DEBUG = True
def dbg(*a):
    if DEBUG:
        print(*a)

# ----------------------- PATHS -----------------------
p = Path(__file__).resolve()
BASE_DIR = None

# Project root
for cand in [p.parent, *p.parents]:
    if (cand / "base_data").exists() and (cand / "base_data" / "input_py").exists():
        BASE_DIR = cand
        break

if BASE_DIR is None:
    raise RuntimeError(f"Cannot locate project root from {p}")

BASE_DATA_DIR = BASE_DIR / "base_data"
INPUT_PY_DIR = BASE_DATA_DIR / "input_py"
sys.path.insert(0, str(INPUT_PY_DIR))

CONFIG_PATH     = BASE_DIR / "config.xlsx"
NUTS2_POP_PATH  = BASE_DATA_DIR / "nuts2_population_2024.csv"

ZENODO_PATH     = BASE_DATA_DIR / "Zenodo_GENeSYS-MOD"
FUEL_MAPPING    = BASE_DATA_DIR / "fuels_mapping_GenMOD.csv"
RECORD_ID       = "17249700"

OUT_CSV         = BASE_DATA_DIR / "output_files"

POTENTIALS_PATH = BASE_DATA_DIR / "potentials"
SHP_PATH        = BASE_DATA_DIR / "shape_files" / "NUTS_RG_01M_2024_3035.shp"
INDUSTRIAL_DIR  = BASE_DATA_DIR / "II-sim - Industrial data set"

# ----------------------- IMPORTS -----------------------
from get_eurostat import get_gdp, get_population
from retrieve_scenario_data import retrieve_zenodo_GenMOD, get_fuel_prices, get_emissions_factors
import calculate_RES_potentials as res
import csv_parser as csvp

# ----------------------- CONFIG -----------------------
ALLOWED_SCENARIOS = {
    "Go RES v1.2",
    "NECPEssentials v1.2",
    "REPowerEU++ v1.2",
    "Trinity v1.2",
}

def _norm_key(k: str) -> str:
    return re.sub(r"\s+", " ", str(k).strip().lower())

def _to_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and pd.isna(v):
        return ""
    if pd.isna(v):
        return ""
    return str(v).strip()

def read_config(path: Path) -> dict:
    if not path.exists():
        return {}
    df = pd.read_excel(path, header=None)
    if df.shape[1] < 2:
        return {}
    df = df.iloc[:, :2].dropna(how="all")
    out = {}
    for k, v in df.itertuples(index=False):
        if pd.isna(k):
            continue
        out[_norm_key(k)] = _to_str(v)
    return out

def parse_list(val: str) -> list[str]:
    if not val:
        return []
    parts = re.split(r"[,\;\|]+", val)
    return [p.strip() for p in parts if p.strip()]

def normalize_countries(countries: list[str]) -> list[str]:
    out = []
    for c in countries:
        c = str(c).strip().upper()
        if len(c) >= 2 and re.fullmatch(r"[A-Z]{2}", c[:2]):
            out.append(c[:2])
    seen = set()
    resu = []
    for x in out:
        if x not in seen:
            seen.add(x)
            resu.append(x)
    return resu

def parse_scenario(cfg: dict) -> str:
    keys = ["scenario name", "scenario", "scenario_name", "model version", "model_version", "version"]
    for k in keys:
        if k in cfg and cfg[k]:
            val = cfg[k].strip()
            if val not in ALLOWED_SCENARIOS:
                raise ValueError(f"Config error {val}")
            return val
    return ""

def parse_countries(cfg: dict) -> list[str]:
    for k in ("country", "countries", "geo"):
        if k in cfg and cfg[k]:
            return parse_list(cfg[k])
    for k in cfg.keys():
        if k.startswith(("country", "countries", "geo")) and cfg.get(k):
            return parse_list(cfg[k])
    return []

def parse_horizon_max_year(cfg: dict) -> int | None:
    def _pick(*keys: str) -> str:
        for k in keys:
            v = cfg.get(k, "")
            if v:
                return str(v).strip()
        return ""

    h = _pick("horizon", "end year", "end_year", "to year", "to_year")
    if not h:
        return None

    m = re.match(r"^\s*(\d{4})\s*[-–]\s*(\d{4})\s*$", h)
    if m:
        return max(int(m.group(1)), int(m.group(2)))

    if re.fullmatch(r"\d{4}", h):
        return int(h)

    return None

def apply_horizon_to_outputs(out_dir: Path, horizon_year: int) -> None:
    year_cols_priority = ["Year", "year", "t_all", "t"]

    for csv_path in out_dir.glob("*.csv"):
        try:
            df = pd.read_csv(csv_path)

            # long format filtering
            ycol = next((c for c in year_cols_priority if c in df.columns), None)
            if ycol is not None:
                y = pd.to_numeric(df[ycol], errors="coerce")
                before = df.shape
                df = df.loc[y.notna() & (y <= horizon_year)].copy()
                df.to_csv(csv_path, index=False)
                dbg(f"HORIZON FILTER (long) {csv_path.name}: {before} -> {df.shape} using {ycol} <= {horizon_year}")
                continue

            # wide format filtering
            year_cols = []
            for c in df.columns:
                s = str(c).strip()
                if re.fullmatch(r"\d{4}", s):
                    year_cols.append(int(s))

            if year_cols:
                keep_years = sorted([yy for yy in year_cols if yy <= horizon_year])
                keep_years_str = {str(yy) for yy in keep_years}

                keep_cols = [c for c in df.columns if str(c).strip() in keep_years_str]
                if "r" in df.columns:
                    keep_cols = ["r"] + keep_cols

                before = df.shape
                df2 = df.loc[:, keep_cols].copy()
                df2.to_csv(csv_path, index=False)
                dbg(f"HORIZON FILTER (wide) {csv_path.name}: {before} -> {df2.shape} cols<= {horizon_year}")
        except Exception as e:
            dbg(f"HORIZON FILTER SKIP {csv_path.name}: {e!r}")

def safe_token(s: str) -> str:
    s = str(s or "").strip()
    s = s.replace(" ", "_")
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "NA"

def get_cfg_first(cfg: dict, keys: list[str], default: str = "") -> str:
    for k in keys:
        v = cfg.get(k, "")
        if v:
            return str(v).strip()
    return default

def parse_int_flag(cfg: dict, keys: list[str], default: int = 0) -> int:
    v = get_cfg_first(cfg, keys, "")
    if v == "":
        return default
    try:
        return int(float(v))
    except Exception:
        return default

def build_run_folder_name(cfg: dict, scenario_name: str, countries: list[str], horizon_max: int | None) -> str:
    scen = safe_token(scenario_name)
    ctry = safe_token("-".join([c.strip().upper() for c in countries if str(c).strip()]))
    hz = str(horizon_max) if horizon_max is not None else safe_token(get_cfg_first(cfg, ["horizon"], "NA"))

    mip = parse_int_flag(cfg, ["miptype", "mip type"], default=0)
    n0b = parse_int_flag(cfg, ["nuts0bind", "nuts0 bind", "nuts0_bind"], default=0)
    fho = parse_int_flag(cfg, ["fullho", "full ho", "full_ho"], default=0)

    flags = f"{mip}{n0b}{fho}"  
    return f"{scen}_{ctry}_{hz}_{flags}"

# ----------------------- MAIN -----------------------
if __name__ == "__main__":
    cfg = read_config(CONFIG_PATH)

    scenario_name = parse_scenario(cfg)
    countries = normalize_countries(parse_countries(cfg))
    nuts_level = 2

    dbg(
        "CONFIG PARSED:",
        f"scenario='{scenario_name}'",
        f"countries={countries}",
        f"nuts_level={nuts_level}",
    )
    dbg("LOADED res from:", getattr(res, "__file__", "<?>"))
    dbg("LOADED csvp from:", getattr(csvp, "__file__", "<?>"))

    if not scenario_name:
        raise ValueError("Config error: Scenario Name / Model Version not provided.")
    if not countries:
        raise ValueError("Config error: Country not provided.")

    OUT_CSV.mkdir(parents=True, exist_ok=True)

    run_started = time.time()

    horizon_max = parse_horizon_max_year(cfg)
    RUN_DIR = OUT_CSV / build_run_folder_name(cfg, scenario_name, countries, horizon_max)
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    dbg("RUN OUTPUT DIR:", RUN_DIR)

    if not FUEL_MAPPING.exists():
        raise FileNotFoundError(f"Missing fuel mapping CSV: {FUEL_MAPPING}")

    # 1) Zenodo cache guard
    needed_files = [
        ZENODO_PATH / "output_endogenous_fuelcosts.csv",
        ZENODO_PATH / "output_annual_energy_balance.csv",
    ]
    if not all(pp.exists() for pp in needed_files):
        dbg("Zenodo files missing -> downloading record:", RECORD_ID)
        retrieve_zenodo_GenMOD(RECORD_ID, str(BASE_DIR))
    else:
        dbg("Zenodo cache hit -> using:", ZENODO_PATH)

    # 2) Fuel prices
    get_fuel_prices(
        zenodo_path=str(ZENODO_PATH),
        scenario_name=scenario_name,
        countries=countries,
        save_path=str(RUN_DIR),
        fuel_mapping=str(FUEL_MAPPING),
    )

    # 2b) Emission factors
    import retrieve_scenario_data as rsd
    rsd.zenodo_path = str(ZENODO_PATH)  

    df_emi = get_emissions_factors(
        path=str(BASE_DIR),
        scenario_name=scenario_name,
        countries=countries,
        save_path=str(RUN_DIR),
        fuel_mapping=str(FUEL_MAPPING),
    )

    # 3) Eurostat 
    gdp0, gdp2 = get_gdp(countries=countries, base_data_path=str(BASE_DIR), save=False)
    pop0, pop2 = get_population(
        countries=countries,
        nuts2_pop_path=str(NUTS2_POP_PATH),
        base_data_path=str(BASE_DIR),
        save=False,
    )

    def _filter_country_r(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return df
        if "r" not in df.columns:
            return df
        r = df["r"].astype(str).str.strip().str.upper()
        r = r.str.replace("GR", "EL", regex=False)  
        return df.loc[r.str[:2].isin(set(countries))].copy()

    euro = {
        "gdp_nuts0": gdp0,
        "gdp_nuts2": gdp2,
        "pop_nuts0": pop0,
        "pop_nuts2": pop2,
    }

    for name, df in euro.items():
        df2 = _filter_country_r(df)
        (RUN_DIR / f"{name}.csv").write_text("") 
        df2.to_csv(RUN_DIR / f"{name}.csv", index=False)
        dbg(f"WROTE {name}.csv -> {df2.shape}")

    # 4) Industrial
    if hasattr(csvp, "create_industrial_data"):
        csvp.save_path = str(RUN_DIR)
        csvp.create_industrial_data(
            path=str(INDUSTRIAL_DIR),
            nuts_level=nuts_level,
            countries=countries,
        )
    else:
        raise AttributeError("csv_parser.py has no create_industrial_data().")

    # 5) RES
    res.countries = countries

    if hasattr(res, "calculate_capacity_potentials") and hasattr(res, "calculate_fuel_potentials"):
        wind_scenario_onshore = "OnWind_Ref_CapMW_CF20plus_EIGL.tif"
        wind_scenario_offshore = "enspreso2_offshore_wind_floating_REF_MW_CF30.tif"
        biomass_scenario = "ENS_Med"

        res.calculate_capacity_potentials(
            potentials_path=str(POTENTIALS_PATH),
            shp_path=str(SHP_PATH),
            country_codes=countries,
            NUTS_level=nuts_level,
            wind_scenario_onshore=wind_scenario_onshore,
            wind_scenario_offshore=wind_scenario_offshore,
            save_path=str(RUN_DIR),
        )
        res.calculate_fuel_potentials(
            potentials_path=str(POTENTIALS_PATH),
            potential_scenario=biomass_scenario,
            save_path=str(RUN_DIR),
        )

    elif hasattr(res, "calculate_potentials"):
        called = False
        for args in (
            dict(base_dir=BASE_DIR, save_path=RUN_DIR, countries=countries),
            dict(base_dir=BASE_DIR, save_path=RUN_DIR),
            dict(),
        ):
            try:
                res.calculate_potentials(**args)
                called = True
                break
            except TypeError:
                pass
        if not called:
            raise TypeError("calculate_potentials() exists but no compatible signature was found.")
    else:
        raise AttributeError("calculate_RES_potentials.py exposes neither capacity/fuel pipeline nor calculate_potentials().")

    #RUN_DIR Folder
    for csv_path in OUT_CSV.glob("*.csv"):
        try:
            if csv_path.stat().st_mtime >= (run_started - 2):
                dst = RUN_DIR / csv_path.name
                shutil.move(str(csv_path), str(dst))
                dbg(f"MOVED {csv_path.name} -> {dst}")
        except Exception as e:
            dbg(f"SKIP MOVE {csv_path.name}: {e!r}")

    # 6) Horizon filtering 
    if horizon_max is not None:
        apply_horizon_to_outputs(RUN_DIR, horizon_max)
    else:
        dbg("No Horizon found in config -> no horizon filtering applied")

    print("ALL CSVs written to:", RUN_DIR)
