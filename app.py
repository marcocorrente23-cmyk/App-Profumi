import base64
import hashlib
import html
import hmac
import io
import json
import logging
import os
import shutil
import re
import secrets
from tempfile import NamedTemporaryFile
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

from landing_components import (
    render_feature_section,
    render_hero_left,
    render_how_it_works,
    render_landing_footer,
    render_landing_header,
    render_preview_section,
)
from landing_theme import inject_landing_theme
from ui.shell import render_context_panel as render_global_context_panel, render_shell_header, render_shell_layout
from pages.dashboard import render_dashboard_page
from pages.ingredienti import render_ingredienti_page
from pages.formula_editor import render_formula_page
from pages.ifra_page import render_page as render_ifra_page
try:
    import fcntl  # Unix
except ImportError:  # Windows
    fcntl = None
    import msvcrt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
import subprocess
import urllib.request
import urllib.parse
import unicodedata
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.charts.barcharts import VerticalBarChart

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
INGREDIENTS_FILE = DATA_DIR / "ingredients.json"
FRAGRANCES_FILE = DATA_DIR / "fragrances.json"
USERS_FILE = DATA_DIR / "users.json"
COMPANY_FILE = DATA_DIR / "company_profile.json"
USER_DATA_ROOT = DATA_DIR / "users"
DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "")
LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCK_SECONDS = int(os.getenv("LOGIN_LOCK_SECONDS", "300"))
SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", "60"))
ALLOW_SELF_SIGNUP = os.getenv("ALLOW_SELF_SIGNUP", "true").strip().lower() in {"1", "true", "yes"}
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
STORAGE_BACKEND = os.getenv(
    "STORAGE_BACKEND",
    "supabase" if (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY) else "local",
).strip().lower()
DAILY_BACKUP_ENABLED = os.getenv("DAILY_BACKUP_ENABLED", "true").strip().lower() in {"1", "true", "yes"}
BACKUP_RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "14"))
SIGNUP_CAPTCHA_ENABLED = os.getenv("SIGNUP_CAPTCHA_ENABLED", "true").strip().lower() in {"1", "true", "yes"}
VAULT_KDF_N = int(os.getenv("VAULT_KDF_N", "32768"))
VAULT_KDF_R = int(os.getenv("VAULT_KDF_R", "8"))
VAULT_KDF_P = int(os.getenv("VAULT_KDF_P", "1"))
INGREDIENT_COLUMNS = [
    "nome",
    "tipo",
    "costo_ml",
    "descrizione",
    "boccetta_ml",
    "giacenza_ml",
    "nota_olfattiva",
    "famiglia_olfattiva",
    "inci",
    "cas_number",
    "allergene_ue",
    "ifra_categoria",
    "max_ifra_percent",
]
DROP_ML = 0.05
NOTE_OPTIONS = ["testa", "cuore", "fondo", "n/d"]
OLFAMILY_OPTIONS = [
    "Esperidata (Agrumata)",
    "Fiorita (Floreale)",
    "Fougère",
    "Chypre (Cipriata)",
    "Legnosa (Boisé)",
    "Ambrata (Orientale)",
    "Cuoiata",
    "Gourmand",
    "Acquatica (Marina)",
    "Fruttata",
    "Verde",
    "Aromatica",
    "N/D",
]
FAMILY_COLOR_MAP = {
    "Esperidata (Agrumata)": "#FFD54F",  # giallo agrumi
    "Fiorita (Floreale)": "#EC407A",  # rosa floreale
    "Fougère": "#4CAF50",  # verde felce
    "Chypre (Cipriata)": "#8D6E63",  # muschiato/terroso
    "Legnosa (Boisé)": "#6D4C41",  # legno
    "Ambrata (Orientale)": "#FF8F00",  # ambra/orientale
    "Cuoiata": "#5D4037",  # cuoio
    "Gourmand": "#8E24AA",  # dolce intenso
    "Acquatica (Marina)": "#29B6F6",  # blu acqua
    "Fruttata": "#FF7043",  # arancio frutta
    "Verde": "#66BB6A",  # verde erbaceo
    "Aromatica": "#26A69A",  # verde aromatico
    "N/D": "#9CA3AF",
}
NOTE_COLOR_MAP = {"testa": "#F8961E", "cuore": "#F3722C", "fondo": "#577590"}
IFRA_CATEGORY_OPTIONS = ["N/D", "4", "5A", "5B", "9", "10A", "10B", "11A", "11B"]

DATA_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)
USER_DATA_ROOT.mkdir(exist_ok=True)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("perfumer_studio")


def _is_cloud_backend() -> bool:
    return STORAGE_BACKEND == "supabase" and bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)


def _running_on_render() -> bool:
    return bool(os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID") or os.getenv("RENDER_INSTANCE_ID"))


def ensure_persistent_storage_ready() -> tuple[bool, str]:
    if _is_cloud_backend():
        return True, ""
    if _running_on_render():
        return (
            False,
            "Deploy Render rilevato ma storage cloud non configurato: imposta STORAGE_BACKEND=supabase, SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY.",
        )
    return True, ""


def _supabase_headers() -> dict[str, str]:
    return {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
    }


def _supabase_request(method: str, endpoint: str, query: str = "", payload: object | None = None) -> object:
    if not _is_cloud_backend():
        raise RuntimeError("Supabase backend non configurato")

    base = SUPABASE_URL.rstrip("/")
    url = f"{base}{endpoint}"
    if query:
        url = f"{url}?{query}"

    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    headers = _supabase_headers()

    # Fix 409: durante upsert via PostgREST (on_conflict=...) richiedi merge duplicate
    if method.upper() == "POST" and "on_conflict=" in (query or ""):
        headers["Prefer"] = "resolution=merge-duplicates"

    req = urllib.request.Request(url=url, method=method.upper(), headers=headers, data=data)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw


def _state_key(path: Path) -> str:
    return f"json::{path.as_posix()}"


def _supabase_read_json(path: Path, default):
    key = urllib.parse.quote(_state_key(path), safe="")
    query = f"key=eq.{key}&select=payload"
    rows = _supabase_request("GET", "/rest/v1/app_state", query=query)
    if isinstance(rows, list) and rows:
        return rows[0].get("payload", default)
    return default


def _supabase_write_json(path: Path, payload) -> None:
    row = [{"key": _state_key(path), "payload": payload, "updated_at": datetime.utcnow().isoformat()}]
    _supabase_request("POST", "/rest/v1/app_state", query="on_conflict=key", payload=row)


def save_report_binary(filename: str, pdf_bytes: bytes, username: str | None = None) -> None:
    if _is_cloud_backend():
        key = f"report::{sanitize_username(username or current_username()) or 'anon'}::{filename}"
        row = [{
            "key": key,
            "content_b64": base64.b64encode(pdf_bytes).decode("ascii"),
            "size": len(pdf_bytes),
            "updated_at": datetime.utcnow().isoformat(),
        }]
        _supabase_request("POST", "/rest/v1/app_blobs", query="on_conflict=key", payload=row)
        return
    output_path = get_user_storage_paths(username)["reports"] / filename
    output_path.write_bytes(pdf_bytes)


def list_reports(username: str | None = None) -> list[dict]:
    if _is_cloud_backend():
        uname = sanitize_username(username or current_username()) or "anon"
        like_val = urllib.parse.quote(f"report::{uname}::%", safe="")
        rows = _supabase_request(
            "GET",
            "/rest/v1/app_blobs",
            query=f"key=like.{like_val}&select=key,size,updated_at&order=updated_at.desc",
        )
        out = []
        for r in (rows or []):
            key = str(r.get("key", ""))
            out.append({
                "name": key.split("::")[-1],
                "size": int(r.get("size", 0) or 0),
                "updated_at": r.get("updated_at", ""),
            })
        return out
    pdfs = sorted(get_user_storage_paths(username)["reports"].glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "path": p, "size": p.stat().st_size, "updated_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat()} for p in pdfs]


def load_report_binary(filename: str, username: str | None = None) -> bytes:
    if _is_cloud_backend():
        uname = sanitize_username(username or current_username()) or "anon"
        key = urllib.parse.quote(f"report::{uname}::{filename}", safe="")
        rows = _supabase_request("GET", "/rest/v1/app_blobs", query=f"key=eq.{key}&select=content_b64")
        if isinstance(rows, list) and rows:
            return base64.b64decode(rows[0].get("content_b64", ""))
        raise FileNotFoundError(filename)
    return (get_user_storage_paths(username)["reports"] / filename).read_bytes()




def delete_report(filename: str, username: str | None = None) -> None:
    if _is_cloud_backend():
        uname = sanitize_username(username or current_username()) or "anon"
        key = urllib.parse.quote(f"report::{uname}::{filename}", safe="")
        _supabase_request("DELETE", "/rest/v1/app_blobs", query=f"key=eq.{key}")
        return
    (get_user_storage_paths(username)["reports"] / filename).unlink(missing_ok=True)

def delete_all_reports(username: str | None = None) -> None:
    if _is_cloud_backend():
        uname = sanitize_username(username or current_username()) or "anon"
        like_val = urllib.parse.quote(f"report::{uname}::%", safe="")
        _supabase_request("DELETE", "/rest/v1/app_blobs", query=f"key=like.{like_val}")
        return
    for pdf in get_user_storage_paths(username)["reports"].glob("*.pdf"):
        pdf.unlink(missing_ok=True)


def maybe_run_daily_backup() -> None:
    if not DAILY_BACKUP_ENABLED:
        return
    meta_path = DATA_DIR / "system_meta.json"
    today = datetime.utcnow().strftime("%Y-%m-%d")
    meta = read_json_locked(meta_path, {"last_backup_date": ""})
    if isinstance(meta, dict) and meta.get("last_backup_date") == today:
        return
    try:
        if _is_cloud_backend():
            states = _supabase_request("GET", "/rest/v1/app_state", query="select=key,payload,updated_at") or []
            blobs = _supabase_request("GET", "/rest/v1/app_blobs", query="select=key,size,updated_at") or []
            row = [{"backup_date": today, "payload": {"states": states, "blobs": blobs}, "created_at": datetime.utcnow().isoformat()}]
            _supabase_request("POST", "/rest/v1/app_backups", query="on_conflict=backup_date", payload=row)
            # retention cloud
            if BACKUP_RETENTION_DAYS > 0:
                cutoff = (datetime.utcnow() - pd.Timedelta(days=BACKUP_RETENTION_DAYS)).strftime("%Y-%m-%d")
                _supabase_request("DELETE", "/rest/v1/app_backups", query=f"backup_date=lt.{cutoff}")
        else:
            backup_dir = Path("backups")
            backup_dir.mkdir(exist_ok=True)
            payload = {
                "users": read_json_locked(USERS_FILE, []),
                "date": today,
            }
            (backup_dir / f"backup_{today}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            if BACKUP_RETENTION_DAYS > 0:
                for f in backup_dir.glob("backup_*.json"):
                    date_part = f.stem.replace("backup_", "")
                    if date_part < (datetime.utcnow() - pd.Timedelta(days=BACKUP_RETENTION_DAYS)).strftime("%Y-%m-%d"):
                        f.unlink(missing_ok=True)
        meta["last_backup_date"] = today
        write_json_locked(meta_path, meta)
    except Exception as exc:
        logger.warning("Backup giornaliero non riuscito: %s", exc)


def _locked_file(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    else:
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
    return handle


def _unlock_file(handle) -> None:
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    else:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def read_json_locked(path: Path, default, *, fail_on_cloud_error: bool = False):
    if _is_cloud_backend():
        try:
            return _supabase_read_json(path, default)
        except Exception as exc:
            logger.warning("Lettura cloud fallita per %s: %s", path, exc)
            if fail_on_cloud_error:
                raise
            return default
    lock_path = Path(str(path) + ".lock")
    handle = _locked_file(lock_path)
    try:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return default
    finally:
        _unlock_file(handle)
        handle.close()


def write_json_locked(path: Path, payload) -> None:
    if _is_cloud_backend():
        _supabase_write_json(path, payload)
        return
    lock_path = Path(str(path) + ".lock")
    handle = _locked_file(lock_path)
    try:
        with NamedTemporaryFile("w", delete=False, encoding="utf-8", dir=str(path.parent), suffix=".tmp") as tmp:
            json.dump(payload, tmp, ensure_ascii=False, indent=2)
            tmp_path = Path(tmp.name)
        tmp_path.replace(path)
    finally:
        _unlock_file(handle)
        handle.close()


def current_username() -> str:
    try:
        return str(st.session_state.get("auth_user", "")).strip()
    except Exception:
        return ""


def get_user_storage_paths(username: str | None = None) -> dict[str, Path]:
    uname = sanitize_username(username or current_username())
    if not uname:
        return {
            "ingredients": INGREDIENTS_FILE,
            "fragrances": FRAGRANCES_FILE,
            "reports": REPORTS_DIR,
            "vault": DATA_DIR / "vault.enc.json",
        }
    user_dir = USER_DATA_ROOT / uname
    reports_dir = user_dir / "reports"
    user_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    return {
        "ingredients": user_dir / "ingredients.json",
        "fragrances": user_dir / "fragrances.json",
        "reports": reports_dir,
        "vault": user_dir / "vault.enc.json",
    }


def _vault_default() -> dict:
    return {
        "ingredients": [],
        "accords": [],
        "fragrances": [],
        "favorites": [],
        "company_profile": {
            "company_name": "",
            "vat_number": "",
            "contact_email": "",
            "address": "",
        },
    }


def _derive_stream_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 200000, dklen=32)


def _xor_stream(data: bytes, key: bytes, nonce: bytes) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < len(data):
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(a ^ b for a, b in zip(data, out[: len(data)]))


def _vault_encrypt_bytes(plaintext: bytes, passphrase: str) -> tuple[bytes, dict]:
    openssl_bin = shutil.which("openssl")
    if openssl_bin:
        proc = subprocess.run(
            [
                openssl_bin,
                "enc",
                "-aes-256-cbc",
                "-pbkdf2",
                "-iter",
                "200000",
                "-salt",
                "-pass",
                f"pass:{passphrase}",
            ],
            input=plaintext,
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout, {"name": "openssl-pbkdf2", "iter": 200000}

    # Fallback pure-python cipher for environments without OpenSSL binary (e.g. Windows portable setups)
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    key = _derive_stream_key(passphrase, salt)
    ciphertext = _xor_stream(plaintext, key, nonce)
    tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    packed = nonce + tag + ciphertext
    return packed, {
        "name": "py-sha256-stream-v1",
        "iter": 200000,
        "salt_b64": base64.b64encode(salt).decode("utf-8"),
    }


def _vault_decrypt_bytes(ciphertext: bytes, passphrase: str, kdf_meta: dict | None = None) -> bytes:
    kdf_meta = kdf_meta or {}
    algo = kdf_meta.get("name", "openssl-pbkdf2")

    if algo == "py-sha256-stream-v1":
        salt_b64 = kdf_meta.get("salt_b64", "")
        if not salt_b64:
            raise ValueError("Metadati vault mancanti")
        salt = base64.b64decode(salt_b64)
        key = _derive_stream_key(passphrase, salt)
        nonce = ciphertext[:16]
        tag = ciphertext[16:48]
        body = ciphertext[48:]
        expected = hmac.new(key, nonce + body, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise ValueError("Passphrase vault non valida o dati corrotti")
        return _xor_stream(body, key, nonce)

    openssl_bin = shutil.which("openssl")
    if not openssl_bin:
        raise ValueError("OpenSSL non trovato: impossibile decifrare questo vault legacy")

    proc = subprocess.run(
        [
            openssl_bin,
            "enc",
            "-d",
            "-aes-256-cbc",
            "-pbkdf2",
            "-iter",
            "200000",
            "-pass",
            f"pass:{passphrase}",
        ],
        input=ciphertext,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError("Passphrase vault non valida o dati corrotti")
    return proc.stdout


def load_encrypted_vault(passphrase: str, username: str | None = None) -> dict:
    vault_file = get_user_storage_paths(username)["vault"]
    payload = read_json_locked(vault_file, {})
    if not payload:
        return _vault_default()
    try:
        ciphertext = base64.b64decode(payload["ciphertext"])
        plain = _vault_decrypt_bytes(ciphertext, passphrase, payload.get("kdf", {}))
        data = json.loads(plain.decode("utf-8"))
        if isinstance(data, dict):
            base = _vault_default()
            base.update(data)
            return base
    except Exception:
        raise ValueError("Passphrase vault non valida o dati corrotti")
    return _vault_default()


def save_encrypted_vault(vault_data: dict, passphrase: str, username: str | None = None) -> None:
    vault_file = get_user_storage_paths(username)["vault"]
    plaintext = json.dumps(vault_data, ensure_ascii=False).encode("utf-8")
    ciphertext, kdf_meta = _vault_encrypt_bytes(plaintext, passphrase)
    payload = {
        "version": 1,
        "kdf": kdf_meta,
        "ciphertext": base64.b64encode(ciphertext).decode("utf-8"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json_locked(vault_file, payload)


def load_ingredients(username: str | None = None) -> pd.DataFrame:
    vault_data = st.session_state.get("vault_data", _vault_default())
    raw = vault_data.get("ingredients", [])
    if raw:
        try:
            df = pd.DataFrame(raw)
            df = df.loc[:, ~df.columns.duplicated()].copy()
            if not df.empty:
                for col in INGREDIENT_COLUMNS:
                    if col not in df.columns:
                        df[col] = (
                            ""
                            if col in {"nome", "tipo", "descrizione", "nota_olfattiva", "famiglia_olfattiva", "inci", "cas_number", "ifra_categoria"}
                            else 0.0
                        )
                df["boccetta_ml"] = pd.to_numeric(df["boccetta_ml"], errors="coerce").fillna(0.0)
                df["giacenza_ml"] = pd.to_numeric(df["giacenza_ml"], errors="coerce").fillna(0.0)
                missing_stock = (df["giacenza_ml"] <= 0) & (df["boccetta_ml"] > 0)
                df.loc[missing_stock, "giacenza_ml"] = df.loc[missing_stock, "boccetta_ml"]
                return df[INGREDIENT_COLUMNS]
        except Exception:
            pass
    return pd.DataFrame(columns=INGREDIENT_COLUMNS)


def save_ingredients(df: pd.DataFrame, username: str | None = None) -> None:
    cleaned = normalize_columns(df)
    vault_data = st.session_state.get("vault_data", _vault_default())
    vault_data["ingredients"] = cleaned.fillna("").to_dict(orient="records")
    st.session_state["vault_data"] = vault_data
    passphrase = st.session_state.get("vault_passphrase", "")
    if passphrase:
        save_encrypted_vault(vault_data, passphrase, username)


def load_accords(username: str | None = None) -> list[dict]:
    vault_data = st.session_state.get("vault_data", _vault_default())
    data = vault_data.get("accords", [])
    if isinstance(data, list):
        return data
    return []


def save_accords(items: list[dict], username: str | None = None) -> None:
    vault_data = st.session_state.get("vault_data", _vault_default())
    vault_data["accords"] = items
    st.session_state["vault_data"] = vault_data
    passphrase = st.session_state.get("vault_passphrase", "")
    if passphrase:
        save_encrypted_vault(vault_data, passphrase, username)


def accords_to_ingredient_df(accords: list[dict]) -> pd.DataFrame:
    rows = []
    for a in accords:
        components = a.get("ingredienti", []) if isinstance(a.get("ingredienti", []), list) else []
        max_ifra_values = [
            float(c.get("max_ifra_percent", 0.0) or 0.0)
            for c in components
            if float(c.get("max_ifra_percent", 0.0) or 0.0) > 0
        ]
        rows.append(
            {
                "nome": a.get("nome", "").strip(),
                "tipo": "accordo",
                "costo_ml": float(a.get("costo_ml", 0.0)),
                "descrizione": a.get("descrizione", ""),
                "boccetta_ml": 0.0,
                "giacenza_ml": 999999.0,
                "nota_olfattiva": a.get("nota_olfattiva", "cuore"),
                "famiglia_olfattiva": a.get("famiglia_olfattiva", "Aromatica"),
                "inci": " + ".join(sorted({str(c.get("inci", "")).strip() for c in components if str(c.get("inci", "")).strip()})),
                "cas_number": " + ".join(sorted({str(c.get("cas_number", "")).strip() for c in components if str(c.get("cas_number", "")).strip()})),
                "allergene_ue": any(bool(c.get("allergene_ue", False)) for c in components),
                "ifra_categoria": "miscela",
                "max_ifra_percent": min(max_ifra_values) if max_ifra_values else 0.0,
                "componenti_accordo": components,
                "diluizione_percent": float(a.get("diluizione_percent", 100.0)),
            }
        )
    if not rows:
        return pd.DataFrame(columns=INGREDIENT_COLUMNS)
    accords_df = normalize_columns(pd.DataFrame(rows))
    accords_df["componenti_accordo"] = [row.get("componenti_accordo", []) for row in rows]
    accords_df["diluizione_percent"] = [float(row.get("diluizione_percent", 100.0)) for row in rows]
    return accords_df


def expand_accords_in_recipe(recipe_df: pd.DataFrame) -> pd.DataFrame:
    if recipe_df.empty:
        return recipe_df.copy()

    expanded_rows: list[dict] = []
    for _, row in recipe_df.iterrows():
        row_data = row.to_dict()
        is_accord = str(row_data.get("tipo", "")).strip().lower() == "accordo"
        components = row_data.get("componenti_accordo", [])
        if not is_accord or not isinstance(components, list) or not components:
            expanded_rows.append(row_data)
            continue

        accord_ml = float(row_data.get("ml", 0.0) or 0.0)
        accord_ppm = float(row_data.get("parti_per_mille", 0.0) or 0.0)
        dilution_factor = max(0.0, min(1.0, float(row_data.get("diluizione_percent", 100.0) or 100.0) / 100.0))
        for comp in components:
            ratio = float(comp.get("percentuale", 0.0) or 0.0) / 100.0
            if ratio <= 0:
                continue
            comp_row = dict(row_data)
            comp_row["nome"] = str(comp.get("nome", "")).strip()
            comp_row["tipo"] = "olio essenziale"
            comp_row["ml"] = accord_ml * dilution_factor * ratio
            comp_row["parti_per_mille"] = accord_ppm * dilution_factor * ratio
            comp_row["inci"] = str(comp.get("inci", "")).strip()
            comp_row["cas_number"] = str(comp.get("cas_number", "")).strip()
            comp_row["allergene_ue"] = bool(comp.get("allergene_ue", False))
            comp_row["ifra_categoria"] = str(comp.get("ifra_categoria", "N/D") or "N/D")
            comp_row["max_ifra_percent"] = float(comp.get("max_ifra_percent", 0.0) or 0.0)
            expanded_rows.append(comp_row)

    return pd.DataFrame(expanded_rows)


def load_fragrances(username: str | None = None) -> list[dict]:
    vault_data = st.session_state.get("vault_data", _vault_default())
    data = vault_data.get("fragrances", [])
    if isinstance(data, list):
        return data
    return []


def save_fragrances(items: list[dict], username: str | None = None) -> None:
    vault_data = st.session_state.get("vault_data", _vault_default())
    vault_data["fragrances"] = items
    st.session_state["vault_data"] = vault_data
    passphrase = st.session_state.get("vault_passphrase", "")
    if passphrase:
        save_encrypted_vault(vault_data, passphrase, username)


def sanitize_username(username: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "_", username.strip().lower())
    return cleaned or ""


def hash_password(password: str, salt: str | None = None) -> str:

    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return f"{salt}${pwd_hash.hex()}"


def verify_password(password: str, stored_value: str) -> bool:
    if "$" not in stored_value:
        return False
    salt, expected = stored_value.split("$", 1)
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000).hex()
    return secrets.compare_digest(candidate, expected)


def is_strong_password(password: str) -> tuple[bool, str]:
    if len(password) < 10:
        return False, "Password minima 10 caratteri."
    if not re.search(r"[A-Z]", password):
        return False, "La password deve contenere almeno una lettera maiuscola."
    if not re.search(r"[a-z]", password):
        return False, "La password deve contenere almeno una lettera minuscola."
    if not re.search(r"\d", password):
        return False, "La password deve contenere almeno un numero."
    if not re.search(r"[^A-Za-z0-9]", password):
        return False, "La password deve contenere almeno un carattere speciale."
    return True, ""


def _signup_captcha_question() -> tuple[str, int]:
    a = int(secrets.randbelow(8) + 2)
    b = int(secrets.randbelow(8) + 2)
    return f"Quanto fa {a} + {b}?", a + b


def load_users() -> list[dict]:
    data = read_json_locked(USERS_FILE, [])
    if isinstance(data, list):
        return data
    return []


def save_users(items: list[dict]) -> None:
    write_json_locked(USERS_FILE, items)


def ensure_default_admin() -> bool:
    try:
        users = read_json_locked(USERS_FILE, [], fail_on_cloud_error=True)
    except Exception as exc:
        logger.error("Bootstrap admin saltato: impossibile leggere utenti da storage: %s", exc)
        return False

    if not isinstance(users, list):
        users = []

    if users:
        return True

    strong, _ = is_strong_password(DEFAULT_ADMIN_PASSWORD)
    if not DEFAULT_ADMIN_USERNAME or not strong:
        return False

    users = [{
        "username": DEFAULT_ADMIN_USERNAME,
        "password_hash": hash_password(DEFAULT_ADMIN_PASSWORD),
        "role": "admin",
        "failed_attempts": 0,
        "lock_until_ts": 0,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }]
    save_users(users)
    logger.info("Bootstrap admin creato da variabili ambiente.")
    return True


def load_company_profile() -> dict:
    default = _vault_default()["company_profile"].copy()
    vault_data = st.session_state.get("vault_data", _vault_default())
    loaded = vault_data.get("company_profile", {})
    if isinstance(loaded, dict):
        default.update(loaded)
    return default


def save_company_profile(profile: dict) -> None:
    vault_data = st.session_state.get("vault_data", _vault_default())
    vault_data["company_profile"] = profile
    st.session_state["vault_data"] = vault_data
    passphrase = st.session_state.get("vault_passphrase", "")
    if passphrase:
        save_encrypted_vault(vault_data, passphrase, current_username())


def render_bootstrap_admin_panel() -> bool:
    st.warning("Primo avvio: crea l'account amministratore per iniziare.")
    st.caption("Questa schermata appare solo finché non esiste un admin.")
    with st.form("bootstrap_admin_form", clear_on_submit=False):
        admin_user = st.text_input("Username admin", value="admin")
        admin_pwd = st.text_input("Password admin", type="password")
        admin_pwd_confirm = st.text_input("Conferma password admin", type="password")
        create_std = st.checkbox("Crea anche un account user standard")
        std_user = st.text_input("Username user", value="user", disabled=not create_std)
        std_pwd = st.text_input("Password user", type="password", disabled=not create_std)
        std_pwd_confirm = st.text_input("Conferma password user", type="password", disabled=not create_std)
        submit = st.form_submit_button("Crea amministratore")

    if submit:
        if len(admin_user.strip()) < 3:
            st.error("Username admin minimo 3 caratteri.")
            return False
        if admin_pwd != admin_pwd_confirm:
            st.error("Le password admin non coincidono.")
            return False
        strong_admin, msg_admin = is_strong_password(admin_pwd)
        if not strong_admin:
            st.error(f"Password admin: {msg_admin}")
            return False

        users = load_users()
        if users:
            st.info("Admin già presente. Effettua il login.")
            return True

        new_users = [
            {
                "username": admin_user.strip(),
                "password_hash": hash_password(admin_pwd),
                "role": "admin",
                "failed_attempts": 0,
                "lock_until_ts": 0,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        ]

        if create_std:
            if len(std_user.strip()) < 3:
                st.error("Username user minimo 3 caratteri.")
                return False
            if std_pwd != std_pwd_confirm:
                st.error("Le password user non coincidono.")
                return False
            strong_std, msg_std = is_strong_password(std_pwd)
            if not strong_std:
                st.error(f"Password user: {msg_std}")
                return False
            new_users.append(
                {
                    "username": std_user.strip(),
                    "password_hash": hash_password(std_pwd),
                    "role": "user",
                    "failed_attempts": 0,
                    "lock_until_ts": 0,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
            )

        save_users(new_users)
        st.success("Account amministratore creato. Ora puoi accedere.")
        st.rerun()
    return False


def render_auth_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class='auth-big-header'>
            <div class='auth-big-title'>{title}</div>
            <div class='auth-big-subtitle'>{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_app_shell_header(username: str) -> bool:
    st.markdown(
        """
        <div class='app-shell-header'>
            <div class='app-shell-brand'><span class='logo'>E</span><span>Evanthè Studio</span></div>
            <div class='app-shell-nav'>
                <span>Dashboard</span><span>Formula editor</span><span>Accord builder</span><span>Piramide</span><span>Report</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns([6, 2])
    with c2:
        st.caption(f"Utente: {username}")
        return st.button("Logout", key="logout_btn")


def render_context_panel(catalog_df: pd.DataFrame, accords_list: list, fragrances_list: list, reports_cache: list) -> None:
    st.markdown("<div class='context-card'><h4>⚡ Pannello rapido</h4>", unsafe_allow_html=True)
    st.caption("Formule recenti")
    if fragrances_list:
        for frag in list(reversed(fragrances_list[-3:])):
            st.markdown(f"• **{frag.get('nome_fragranza', 'Senza nome')}**")
    else:
        st.caption("Nessuna formula recente")
    st.caption("Riepilogo")
    st.markdown(f"Ingredienti: **{len(catalog_df)}** · Accordi: **{len(accords_list)}** · Report: **{len(reports_cache)}**")
    st.markdown("Suggerimento: apri *Crea Profumo* per avviare una nuova formula.")
    st.markdown("</div>", unsafe_allow_html=True)


def render_top_controls(username: str) -> bool:
    left, right = st.columns([7, 2])
    with left:
        st.markdown("<div class='app-shell-header'><div class='app-shell-brand'><span class='logo'>E</span><span>Evanthè Studio</span></div></div>", unsafe_allow_html=True)
    with right:
        st.caption(f"Utente: {username}")
        return st.button("Logout", key="logout_btn")


def render_top_quick_strip(catalog_df: pd.DataFrame, accords_list: list, fragrances_list: list, reports_cache: list) -> None:
    recent = fragrances_list[-1].get("nome_fragranza", "Nessuna") if fragrances_list else "Nessuna"
    st.markdown(
        f"""
        <div class='top-quick-scroll'>
            <div class='top-quick-track'>
                <div class='context-card top-quick-item'><b>Ingredienti</b><br/>{len(catalog_df)}</div>
                <div class='context-card top-quick-item'><b>Accordi</b><br/>{len(accords_list)}</div>
                <div class='context-card top-quick-item'><b>Ultima formula</b><br/>{recent}</div>
                <div class='context-card top-quick-item'><b>Report</b><br/>{len(reports_cache)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )



def render_login_panel() -> bool:
    users = load_users()
    inject_landing_theme(st.session_state.get("theme_mode", "Auto"))
    render_landing_header()

    hero_col, auth_col = st.columns([1.3, 1], gap="large")
    with hero_col:
        render_hero_left()
    with auth_col:
        st.markdown("<div class='landing-card'>", unsafe_allow_html=True)
        st.markdown("### Accesso")
        tab_signin, tab_signup = st.tabs(["Accedi", "Crea account"])

        with tab_signin:
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input("Username / Email")
                password = st.text_input("Password", type="password")
                submit = st.form_submit_button("Accedi")

            if submit:
                uname = username.strip().lower()
                now_ts = datetime.now().timestamp()
                user_idx = next((i for i, u in enumerate(users) if u.get("username", "").lower() == uname), None)
                user = users[user_idx] if user_idx is not None else None

                if user is not None and float(user.get("lock_until_ts", 0)) > now_ts:
                    wait_s = int(float(user.get("lock_until_ts", 0)) - now_ts)
                    st.error(f"Troppi tentativi. Riprova tra {wait_s}s.")
                    return False

                if not user or not verify_password(password, user.get("password_hash", "")):
                    if user is not None:
                        attempts = int(user.get("failed_attempts", 0)) + 1
                        user["failed_attempts"] = attempts
                        if attempts >= LOGIN_MAX_ATTEMPTS:
                            lock_seconds = max(LOGIN_LOCK_SECONDS, 1800) if attempts >= (LOGIN_MAX_ATTEMPTS * 2) else LOGIN_LOCK_SECONDS
                            user["lock_until_ts"] = now_ts + lock_seconds
                            st.error("Account temporaneamente bloccato per troppi tentativi.")
                            logger.warning("Lockout utente=%s tentativi=%s durata=%ss", uname, attempts, lock_seconds)
                        else:
                            left = LOGIN_MAX_ATTEMPTS - attempts
                            st.error(f"Credenziali non valide. Tentativi rimasti: {left}.")
                        users[user_idx] = user
                        save_users(users)
                    else:
                        st.error("Credenziali non valide.")
                        logger.warning("Login fallito per utente inesistente=%s", uname)
                    return False

                user["failed_attempts"] = 0
                user["lock_until_ts"] = 0
                users[user_idx] = user
                save_users(users)
                logger.info("Login riuscito utente=%s", uname)
                st.session_state["auth_user"] = user["username"]
                st.session_state["auth_role"] = user.get("role", "user")
                st.session_state["vault_unlocked"] = False
                st.session_state["vault_passphrase"] = ""
                st.session_state["vault_data"] = _vault_default()
                st.session_state["last_activity_ts"] = now_ts
                st.success("Login effettuato.")
                st.rerun()

        with tab_signup:
            if ALLOW_SELF_SIGNUP:
                if SIGNUP_CAPTCHA_ENABLED and "signup_captcha_answer" not in st.session_state:
                    q, ans = _signup_captcha_question()
                    st.session_state["signup_captcha_question"] = q
                    st.session_state["signup_captcha_answer"] = ans
                with st.form("signup_form", clear_on_submit=True):
                    new_user = st.text_input("Nuovo username")
                    new_pwd = st.text_input("Nuova password", type="password")
                    captcha_input = ""
                    if SIGNUP_CAPTCHA_ENABLED:
                        captcha_input = st.text_input(st.session_state.get("signup_captcha_question", "Verifica anti-bot"))
                    submit_signup = st.form_submit_button("Crea account")
                if submit_signup:
                    if len(new_user.strip()) < 3:
                        st.warning("Username minimo 3 caratteri.")
                    elif any(u.get("username", "").lower() == new_user.strip().lower() for u in users):
                        st.warning("Username già presente.")
                    elif SIGNUP_CAPTCHA_ENABLED and str(captcha_input).strip() != str(st.session_state.get("signup_captcha_answer", "")):
                        st.warning("Verifica anti-bot non valida.")
                        q, ans = _signup_captcha_question()
                        st.session_state["signup_captcha_question"] = q
                        st.session_state["signup_captcha_answer"] = ans
                    else:
                        strong, msg = is_strong_password(new_pwd)
                        if not strong:
                            st.warning(msg)
                        else:
                            users.append({
                                "username": new_user.strip(),
                                "password_hash": hash_password(new_pwd),
                                "role": "user",
                                "failed_attempts": 0,
                                "lock_until_ts": 0,
                                "created_at": datetime.now().isoformat(timespec="seconds"),
                            })
                            save_users(users)
                            if SIGNUP_CAPTCHA_ENABLED:
                                q, ans = _signup_captcha_question()
                                st.session_state["signup_captcha_question"] = q
                                st.session_state["signup_captcha_answer"] = ans
                            st.success("Account creato. Ora puoi accedere.")
            else:
                st.info("Registrazione pubblica disabilitata. Chiedi all'amministratore la creazione dell'account.")

        st.caption("Gli account amministratore sono gestiti separatamente.")
        st.markdown("</div>", unsafe_allow_html=True)

    render_feature_section()
    render_preview_section()
    render_how_it_works()
    render_landing_footer()
    return False




def render_vault_unlock_panel(username: str) -> bool:
    render_auth_header(
        "Sblocco vault",
        "Inserisci la passphrase personale per accedere ai dati cifrati del tuo laboratorio.",
    )
    st.markdown("### Vault cifrato")
    st.info("La passphrase protegge i tuoi dati cifrati. Conservala con cura: è necessaria per sbloccare il tuo vault.")
    vault_path = get_user_storage_paths(username)["vault"]
    if _is_cloud_backend():
        vault_exists = bool(read_json_locked(vault_path, {}))
    else:
        vault_exists = vault_path.exists()

    with st.form("vault_unlock_form", clear_on_submit=False):
        label = "Passphrase vault" if vault_exists else "Crea passphrase vault"
        passphrase = st.text_input(label, type="password")
        confirm = st.text_input("Conferma passphrase" if not vault_exists else "", type="password") if not vault_exists else ""
        submit = st.form_submit_button("Sblocca" if vault_exists else "Crea e sblocca")

    if submit:
        if len(passphrase) < 10:
            st.error("Passphrase minima 10 caratteri.")
            return False
        if not vault_exists and passphrase != confirm:
            st.error("Le passphrase non coincidono.")
            return False
        try:
            if vault_exists:
                vault_data = load_encrypted_vault(passphrase, username)
            else:
                vault_data = _vault_default()
                save_encrypted_vault(vault_data, passphrase, username)
            st.session_state["vault_passphrase"] = passphrase
            st.session_state["vault_data"] = vault_data
            st.session_state["vault_unlocked"] = True
            st.session_state["loaded_for_user"] = ""
            st.success("Vault sbloccato.")
            st.rerun()
        except ValueError:
            st.error("Passphrase errata o vault corrotto.")
            logger.warning("Tentativo unlock vault fallito utente=%s", username)
    return False


def _normalize_header_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    text = text.lower().replace("\n", " ").replace("_", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_numeric_series(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype(str)
        .str.replace(",", ".", regex=False)
        .str.replace(r"[^0-9.\-]", "", regex=True)
    )
    return pd.to_numeric(cleaned, errors="coerce").fillna(0.0)


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {
        "name": "nome",
        "ingredient": "nome",
        "nome ingrediente": "nome",
        "nome": "nome",
        "categoria": "tipo",
        "category": "tipo",
        "tipo": "tipo",
        "tipo olio essenziale solvente fissativo": "tipo",
        "cost": "costo_ml",
        "costo": "costo_ml",
        "prezzo": "costo_ml",
        "costo per ml": "costo_ml",
        "costo per ml eur": "costo_ml",
        "costo ml": "costo_ml",
        "costo ml eur": "costo_ml",
        "costo per ml euro": "costo_ml",
        "description": "descrizione",
        "breve descrizione": "descrizione",
        "descrizione": "descrizione",
        "boccetta": "boccetta_ml",
        "boccetta ml": "boccetta_ml",
        "boccetta in ml": "boccetta_ml",
        "bottle ml": "boccetta_ml",
        "bottle_ml": "boccetta_ml",
        "bottle size": "boccetta_ml",
        "bottle size ml": "boccetta_ml",
        "dimensione boccetta": "boccetta_ml",
        "dimensione boccetta ml": "boccetta_ml",
        "dimensione flacone": "boccetta_ml",
        "dimensione flacone ml": "boccetta_ml",
        "dimensione bottiglia": "boccetta_ml",
        "dimensione bottiglia ml": "boccetta_ml",
        "capacita boccetta": "boccetta_ml",
        "capacita flacone": "boccetta_ml",
        "capacita bottiglia": "boccetta_ml",
        "capacita": "boccetta_ml",
        "capacity": "boccetta_ml",
        "volume flacone": "boccetta_ml",
        "volume bottiglia": "boccetta_ml",
        "stock ml": "giacenza_ml",
        "stock_ml": "giacenza_ml",
        "giacenza": "giacenza_ml",
        "giacenza ml": "giacenza_ml",
        "nota": "nota_olfattiva",
        "note": "nota_olfattiva",
        "olfactory note": "nota_olfattiva",
        "nota olfattiva": "nota_olfattiva",
        "nota olfattiva testa cuore fondo": "nota_olfattiva",
        "famiglia": "famiglia_olfattiva",
        "family": "famiglia_olfattiva",
        "olfactory family": "famiglia_olfattiva",
        "famiglia olfattiva": "famiglia_olfattiva",
        "inci name": "inci",
        "inci_name": "inci",
        "inci": "inci",
        "cas": "cas_number",
        "cas number": "cas_number",
        "cas_number": "cas_number",
        "allergen ue": "allergene_ue",
        "allergene ue": "allergene_ue",
        "allergene_ue": "allergene_ue",
        "ifra category": "ifra_categoria",
        "ifra categoria": "ifra_categoria",
        "ifra": "ifra_categoria",
        "ifra max": "max_ifra_percent",
        "max ifra": "max_ifra_percent",
        "max ifra percent": "max_ifra_percent",
        "max_ifra_percent": "max_ifra_percent",
    }
    def _infer_column(normalized_name: str) -> str:
        if normalized_name in rename_map:
            return rename_map[normalized_name]
        tokens = set(normalized_name.split())
        if "costo" in tokens and "ml" in tokens:
            return "costo_ml"
        if {"dimensione", "boccetta"}.issubset(tokens):
            return "boccetta_ml"
        if {"quantita", "boccetta"}.issubset(tokens):
            return "boccetta_ml"
        bottle_tokens = {"boccetta", "flacone", "bottiglia", "bottle"}
        size_tokens = {"dimensione", "capacita", "capacity", "quantita", "volume", "size"}
        if bottle_tokens.intersection(tokens) and (size_tokens.intersection(tokens) or "ml" in tokens):
            return "boccetta_ml"
        if ("flacone" in tokens or "bottiglia" in tokens) and "ml" in tokens:
            return "boccetta_ml"
        return normalized_name

    canonical_columns = set(INGREDIENT_COLUMNS)
    renamed = {}
    for col in df.columns:
        col_name = str(col)
        if col_name in canonical_columns:
            renamed[col] = col_name
            continue
        renamed[col] = _infer_column(_normalize_header_name(col_name))
    df = df.rename(columns=renamed)

    for col in [
        "nome",
        "tipo",
        "costo_ml",
        "descrizione",
        "boccetta_ml",
        "giacenza_ml",
        "nota_olfattiva",
        "famiglia_olfattiva",
        "inci",
        "cas_number",
        "allergene_ue",
        "ifra_categoria",
        "max_ifra_percent",
    ]:
        if col not in df.columns:
            df[col] = (
                ""
                if col in {"nome", "tipo", "descrizione", "nota_olfattiva", "famiglia_olfattiva", "inci", "cas_number", "ifra_categoria"}
                else 0.0
            )

    result = df.loc[:, ~df.columns.duplicated()].copy()
    result = result[INGREDIENT_COLUMNS].copy()
    result["nome"] = result["nome"].astype(str).str.strip()

    tipo_raw = result["tipo"].astype(str).str.strip().str.lower()
    result["tipo"] = "olio essenziale"
    result.loc[tipo_raw.str.contains("solvent", na=False), "tipo"] = "solvente"
    result.loc[tipo_raw.str.contains("fissativ", na=False), "tipo"] = "fissativo"
    result["descrizione"] = result["descrizione"].astype(str).str.strip()

    result["costo_ml"] = _parse_numeric_series(result["costo_ml"])
    result["boccetta_ml"] = _parse_numeric_series(result["boccetta_ml"])
    result["giacenza_ml"] = _parse_numeric_series(result["giacenza_ml"])

    result["nota_olfattiva"] = result["nota_olfattiva"].astype(str).str.strip().str.lower()
    note_raw = result["nota_olfattiva"]
    result.loc[note_raw.str.contains("testa", na=False), "nota_olfattiva"] = "testa"
    result.loc[note_raw.str.contains("cuore", na=False), "nota_olfattiva"] = "cuore"
    result.loc[note_raw.str.contains("fondo", na=False), "nota_olfattiva"] = "fondo"

    result["famiglia_olfattiva"] = result["famiglia_olfattiva"].astype(str).str.strip()
    fam_raw = result["famiglia_olfattiva"].astype(str).str.lower()
    family_keyword_map = {
        "esperid": "Esperidata (Agrumata)",
        "agrum": "Esperidata (Agrumata)",
        "fior": "Fiorita (Floreale)",
        "flore": "Fiorita (Floreale)",
        "fougere": "Fougère",
        "cipri": "Chypre (Cipriata)",
        "chypre": "Chypre (Cipriata)",
        "legnos": "Legnosa (Boisé)",
        "boise": "Legnosa (Boisé)",
        "ambra": "Ambrata (Orientale)",
        "orient": "Ambrata (Orientale)",
        "cuoi": "Cuoiata",
        "gourmand": "Gourmand",
        "acquat": "Acquatica (Marina)",
        "marin": "Acquatica (Marina)",
        "frutt": "Fruttata",
        "verde": "Verde",
        "aromat": "Aromatica",
    }
    for kw, fam in family_keyword_map.items():
        result.loc[fam_raw.str.contains(kw, na=False), "famiglia_olfattiva"] = fam

    oils_mask = result["tipo"] == "olio essenziale"
    result.loc[oils_mask & (result["nota_olfattiva"] == ""), "nota_olfattiva"] = "cuore"
    result.loc[oils_mask & (~result["nota_olfattiva"].isin(NOTE_OPTIONS)), "nota_olfattiva"] = "cuore"
    result.loc[oils_mask & (result["famiglia_olfattiva"] == ""), "famiglia_olfattiva"] = "Aromatica"
    result.loc[oils_mask & (~result["famiglia_olfattiva"].isin(OLFAMILY_OPTIONS)), "famiglia_olfattiva"] = "Aromatica"
    result.loc[~oils_mask, "nota_olfattiva"] = "n/d"
    result.loc[~oils_mask, "famiglia_olfattiva"] = "N/D"

    result["inci"] = result["inci"].astype(str).str.strip()
    result["cas_number"] = result["cas_number"].astype(str).str.strip()
    result["allergene_ue"] = result["allergene_ue"].astype(str).str.strip().str.lower().isin(["true", "1", "si", "sì", "yes"])
    result["ifra_categoria"] = result["ifra_categoria"].astype(str).str.strip().replace({"": "N/D"})
    result.loc[~result["ifra_categoria"].isin(IFRA_CATEGORY_OPTIONS), "ifra_categoria"] = "N/D"
    result["max_ifra_percent"] = _parse_numeric_series(result["max_ifra_percent"])

    missing_stock = (result["giacenza_ml"] <= 0) & (result["boccetta_ml"] > 0)
    result.loc[missing_stock, "giacenza_ml"] = result.loc[missing_stock, "boccetta_ml"]
    result = result[result["nome"] != ""]
    return result


def stock_badge(row: pd.Series) -> str:
    capacity = float(row.get("boccetta_ml", 0.0))
    stock = float(row.get("giacenza_ml", 0.0))
    if capacity <= 0:
        return "⚪ N/D"
    ratio = stock / capacity
    if stock <= 0:
        return "🔴 Finita"
    if ratio <= 0.2:
        return "🟠 Quasi finita"
    return "🟢 OK"


def stock_percent(row: pd.Series) -> int:
    capacity = float(row.get("boccetta_ml", 0.0))
    stock = float(row.get("giacenza_ml", 0.0))
    if capacity <= 0:
        return 0
    return max(0, min(100, int(round((stock / capacity) * 100))))


def restore_inventory(ingredients_df: pd.DataFrame, recipe_df: pd.DataFrame) -> pd.DataFrame:
    updated_catalog = ingredients_df.copy()
    recipe_for_stock = expand_accords_in_recipe(recipe_df)
    for _, row in recipe_for_stock.iterrows():
        mask = updated_catalog["nome"] == row["nome"]
        updated_catalog.loc[mask, "giacenza_ml"] = updated_catalog.loc[mask, "giacenza_ml"] + float(row.get("ml", 0.0))
    updated_catalog["stato"] = updated_catalog.apply(stock_badge, axis=1)
    return updated_catalog


def deduct_inventory(ingredients_df: pd.DataFrame, recipe_df: pd.DataFrame) -> pd.DataFrame:
    updated_catalog = ingredients_df.copy()
    recipe_for_stock = expand_accords_in_recipe(recipe_df)
    for _, row in recipe_for_stock.iterrows():
        mask = updated_catalog["nome"] == row["nome"]
        updated_catalog.loc[mask, "giacenza_ml"] = (
            updated_catalog.loc[mask, "giacenza_ml"] - row["ml"]
        ).clip(lower=0)
    updated_catalog["stato"] = updated_catalog.apply(stock_badge, axis=1)
    return updated_catalog


def parse_uploaded_file(uploaded_file) -> pd.DataFrame:
    suffix = Path(uploaded_file.name).suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(uploaded_file)
    elif suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(uploaded_file)
    elif suffix == ".json":
        df = pd.read_json(uploaded_file)
    elif suffix == ".txt":
        df = pd.read_csv(uploaded_file, sep=None, engine="python")
    elif suffix == ".docx":
        from docx import Document

        doc = Document(uploaded_file)
        rows = []
        for table in doc.tables:
            headers = [cell.text.strip() for cell in table.rows[0].cells]
            for row in table.rows[1:]:
                values = [cell.text.strip() for cell in row.cells]
                rows.append(dict(zip(headers, values)))
        df = pd.DataFrame(rows)
    else:
        raise ValueError(
            "Formato non supportato. Usa CSV, Excel, JSON, TXT o DOCX con tabella ingredienti."
        )

    if df.empty:
        raise ValueError("Il file non contiene righe valide.")

    return normalize_columns(df)


def _build_pdf_fallback_charts(recipe_df: pd.DataFrame) -> list:
    charts = []
    if recipe_df is None or recipe_df.empty:
        return charts

    local = recipe_df.copy()
    local["ml"] = pd.to_numeric(local.get("ml", 0.0), errors="coerce").fillna(0.0)
    local = local[local["ml"] > 0].sort_values("ml", ascending=False).head(8)
    if local.empty:
        return charts

    # Pie chart fallback
    pie_d = Drawing(420, 220)
    pie = Pie()
    pie.x = 20
    pie.y = 20
    pie.width = 180
    pie.height = 180
    pie.data = [float(v) for v in local["ml"].tolist()]
    pie.labels = [str(n)[:22] for n in local["nome"].tolist()]
    pie.sideLabels = True
    pie_d.add(String(230, 195, "Distribuzione ingredienti (fallback)", fontName="Helvetica-Bold", fontSize=10))
    pie_d.add(pie)
    charts.append(pie_d)

    # Note bar fallback if available
    if "nota_olfattiva" in recipe_df.columns:
        note = recipe_df.copy()
        note["ml"] = pd.to_numeric(note.get("ml", 0.0), errors="coerce").fillna(0.0)
        note_group = note.groupby(note.get("nota_olfattiva", "N/D").astype(str))["ml"].sum().sort_values(ascending=False)
        if not note_group.empty:
            bar_d = Drawing(420, 220)
            bar = VerticalBarChart()
            bar.x = 40
            bar.y = 40
            bar.height = 140
            bar.width = 330
            bar.data = [[float(v) for v in note_group.tolist()]]
            bar.categoryAxis.categoryNames = [str(x)[:12] for x in note_group.index.tolist()]
            bar.valueAxis.valueMin = 0
            bar.valueAxis.valueMax = max(1.0, max(note_group.tolist()) * 1.2)
            bar.valueAxis.valueStep = max(0.5, bar.valueAxis.valueMax / 4)
            bar.bars[0].fillColor = colors.HexColor("#3b82f6")
            bar_d.add(String(40, 195, "Bilanciamento note olfattive (fallback)", fontName="Helvetica-Bold", fontSize=10))
            bar_d.add(bar)
            charts.append(bar_d)

    return charts



def build_pdf_report(
    recipe_df: pd.DataFrame,
    total_ml: float,
    pie_chart_png: bytes | None,
    note_bar_png: bytes | None,
    family_bar_png: bytes | None,
    export_unit: str,
    created_by: str = "",
    compliance_payload: dict | None = None,
) -> bytes:
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4)
    styles = getSampleStyleSheet()

    total_cost = recipe_df["costo_totale_eur"].sum()
    company = load_company_profile()

    story = [
        Paragraph("Resoconto Fragranza", styles["Title"]),
        Spacer(1, 0.4 * cm),
        Paragraph(f"Data: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles["Normal"]),
        Paragraph(f"Utente: {created_by or '-'}", styles["Normal"]),
        Paragraph(f"Volume finale: {total_ml:.2f} ml", styles["Normal"]),
        Paragraph(f"Peso finale stimato: {total_ml:.2f} g", styles["Normal"]),
        Paragraph(f"Costo totale: € {total_cost:.2f}", styles["Normal"]),
        Paragraph(f"Unità formula esportata: {export_unit}", styles["Normal"]),
        Spacer(1, 0.2 * cm),
        Paragraph(f"Azienda: {company.get('company_name','') or '-'}", styles["Normal"]),
        Paragraph(f"P.IVA: {company.get('vat_number','') or '-'}", styles["Normal"]),
        Paragraph(f"Contatto: {company.get('contact_email','') or '-'}", styles["Normal"]),
        Spacer(1, 0.4 * cm),
    ]

    if pie_chart_png:
        pie_stream = io.BytesIO(pie_chart_png)
        pie_img = Image(pie_stream, width=12 * cm, height=7 * cm)
        story.extend([pie_img, Spacer(1, 0.3 * cm)])
    if note_bar_png:
        note_stream = io.BytesIO(note_bar_png)
        note_img = Image(note_stream, width=12 * cm, height=6 * cm)
        story.extend([note_img, Spacer(1, 0.3 * cm)])
    if family_bar_png:
        family_stream = io.BytesIO(family_bar_png)
        family_img = Image(family_stream, width=12 * cm, height=6 * cm)
        story.extend([family_img, Spacer(1, 0.5 * cm)])

    if not any([pie_chart_png, note_bar_png, family_bar_png]):
        fallback_charts = _build_pdf_fallback_charts(recipe_df)
        for ch in fallback_charts:
            story.extend([ch, Spacer(1, 0.25 * cm)])

    if export_unit == "Parti per mille":
        table_data = [["Ingrediente", "Tipo", "Parti‰", "drops", "Costo €"]]
        for _, row in recipe_df.iterrows():
            table_data.append(
                [
                    row["nome"],
                    row["tipo"],
                    f"{row['parti_per_mille']:.2f}",
                    f"{row['drops']:.1f}",
                    f"{row['costo_totale_eur']:.2f}",
                ]
            )
    elif export_unit == "ml":
        table_data = [["Ingrediente", "Tipo", "ml", "drops", "Costo €"]]
        for _, row in recipe_df.iterrows():
            table_data.append(
                [
                    row["nome"],
                    row["tipo"],
                    f"{row['ml']:.2f}",
                    f"{row['drops']:.1f}",
                    f"{row['costo_totale_eur']:.2f}",
                ]
            )
    elif export_unit == "g":
        table_data = [["Ingrediente", "Tipo", "g", "Costo €"]]
        for _, row in recipe_df.iterrows():
            table_data.append(
                [
                    row["nome"],
                    row["tipo"],
                    f"{row['ml']:.2f}",
                    f"{row['costo_totale_eur']:.2f}",
                ]
            )
    else:
        table_data = [["Ingrediente", "Tipo", "Parti‰", "ml", "drops", "Costo €"]]
        for _, row in recipe_df.iterrows():
            table_data.append(
                [
                    row["nome"],
                    row["tipo"],
                    f"{row['parti_per_mille']:.2f}",
                    f"{row['ml']:.2f}",
                    f"{row['drops']:.1f}",
                    f"{row['costo_totale_eur']:.2f}",
                ]
            )

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(table)

    if compliance_payload:
        story.extend([Spacer(1, 0.4 * cm), Paragraph("Conformità IFRA / Sicurezza", styles["Heading2"])])
        story.append(Paragraph(f"Categoria prodotto: {compliance_payload.get('category', '-')}", styles["Normal"]))
        status = compliance_payload.get("summary", {}).get("status", "N/D")
        story.append(Paragraph(f"Stato compliance: {status}", styles["Normal"]))
        viol = compliance_payload.get("violations", [])
        if viol:
            comp_table_data = [["Materiale", "Limite %", "Valore %", "Delta %", "Severity"]]
            for v in viol:
                comp_table_data.append([
                    str(v.get("materiale", "-")),
                    str(v.get("limite", "-")),
                    str(v.get("valore", "-")),
                    str(v.get("delta", "-")),
                    str(v.get("severity", "-")),
                ])
            comp_table = Table(comp_table_data, repeatRows=1)
            comp_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]))
            story.extend([Spacer(1, 0.2 * cm), comp_table])
        story.extend([Spacer(1, 0.2 * cm), Paragraph("Valutazione indicativa basata sui dati disponibili; verificare con documentazione ufficiale.", styles["Italic"])])

    doc.build(story)
    output.seek(0)
    return output.getvalue()


def create_pie_figure(recipe_df: pd.DataFrame, mode: str):
    chart_df = recipe_df.copy()
    if "famiglia_olfattiva" not in chart_df.columns:
        chart_df["famiglia_olfattiva"] = "Aromatica"
    chart_df["famiglia_olfattiva"] = chart_df["famiglia_olfattiva"].where(
        chart_df["famiglia_olfattiva"].isin(OLFAMILY_OPTIONS), "Aromatica"
    )
    pie_value_col = "parti_per_mille" if mode == "Parti per mille" else "ml"
    pie_title = (
        "Distribuzione fragranza (parti‰)" if mode == "Parti per mille" else "Distribuzione fragranza (ml)"
    )
    fig = px.pie(
        chart_df,
        values=pie_value_col,
        names="nome",
        color="famiglia_olfattiva",
        color_discrete_map=FAMILY_COLOR_MAP,
        title=pie_title,
    )
    fig.update_traces(textposition="inside")
    fig.update_layout(template="plotly_white", legend_title_text="Famiglia")
    return fig


def create_note_bar_figure(recipe_df: pd.DataFrame):
    recipe_df = recipe_df.copy()
    if "nota_olfattiva" not in recipe_df.columns:
        recipe_df["nota_olfattiva"] = "cuore"
    if "ml" not in recipe_df.columns:
        recipe_df["ml"] = 0.0
    recipe_df = recipe_df[recipe_df["nota_olfattiva"].astype(str).str.lower() != "n/d"]
    if recipe_df.empty:
        recipe_df = pd.DataFrame({"nota_olfattiva": ["testa", "cuore", "fondo"], "ml": [0.0, 0.0, 0.0]})
    note_df = recipe_df.groupby("nota_olfattiva", as_index=False)["ml"].sum()
    note_df["nota_olfattiva"] = pd.Categorical(
        note_df["nota_olfattiva"], categories=NOTE_OPTIONS, ordered=True
    )
    note_df = note_df.sort_values("nota_olfattiva")
    fig = px.bar(
        note_df,
        x="ml",
        y="nota_olfattiva",
        color="nota_olfattiva",
        color_discrete_map=NOTE_COLOR_MAP,
        title="Distribuzione note olfattive (testa/cuore/fondo)",
        labels={"nota_olfattiva": "Nota", "ml": "ml totali"},
        orientation="h",
    )
    fig.update_layout(yaxis={"categoryorder": "array", "categoryarray": list(reversed(NOTE_OPTIONS))})
    fig.update_layout(template="plotly_white", showlegend=False)
    return fig


def create_family_bar_figure(recipe_df: pd.DataFrame):
    recipe_df = recipe_df.copy()
    if "famiglia_olfattiva" not in recipe_df.columns:
        recipe_df["famiglia_olfattiva"] = "Aromatica"
    if "ml" not in recipe_df.columns:
        recipe_df["ml"] = 0.0
    recipe_df = recipe_df[recipe_df["famiglia_olfattiva"].astype(str).str.lower() != "n/d"]
    if recipe_df.empty:
        recipe_df = pd.DataFrame({"famiglia_olfattiva": ["Aromatica"], "ml": [0.0]})
    fam_df = recipe_df.groupby("famiglia_olfattiva", as_index=False)["ml"].sum()
    fam_df["famiglia_olfattiva"] = fam_df["famiglia_olfattiva"].where(
        fam_df["famiglia_olfattiva"].isin(OLFAMILY_OPTIONS), "Aromatica"
    )
    fam_df = fam_df.sort_values("ml", ascending=False)
    fig = px.bar(
        fam_df,
        x="ml",
        y="famiglia_olfattiva",
        color="famiglia_olfattiva",
        color_discrete_map=FAMILY_COLOR_MAP,
        title="Distribuzione famiglie olfattive",
        labels={"famiglia_olfattiva": "Famiglia", "ml": "ml totali"},
        orientation="h",
    )
    fig.update_layout(template="plotly_white", legend_title_text="Famiglia")
    return fig


def render_family_grouped_view(df: pd.DataFrame, title: str) -> None:
    st.markdown(f"#### {title}")
    local_df = df.copy()
    if "famiglia_olfattiva" not in local_df.columns:
        local_df["famiglia_olfattiva"] = "Aromatica"
    if "nota_olfattiva" not in local_df.columns:
        local_df["nota_olfattiva"] = "cuore"
    if "ml" not in local_df.columns:
        local_df["ml"] = 0.0

    for family in OLFAMILY_OPTIONS:
        group = local_df[local_df["famiglia_olfattiva"] == family]
        if group.empty:
            continue
        color = FAMILY_COLOR_MAP.get(family, "#CCCCCC")
        total_ml = float(group["ml"].sum())
        st.markdown(
            f"<div style='padding:8px;border-left:8px solid {color};background:#11182710;border-radius:6px;'><b>{family}</b> · {total_ml:.2f} ml</div>",
            unsafe_allow_html=True,
        )
        for _, row in group.sort_values("ml", ascending=False).iterrows():
            st.write(
                f"• **{row.get('nome','-')}** · {row.get('ml', 0.0):.2f} ml · nota {row.get('nota_olfattiva', '-') }"
            )




def inject_modern_css(theme_mode: str = "Auto") -> None:
    theme_override = ""
    if theme_mode == "Chiaro":
        theme_override = """
        :root {
            --bg: #f3f5fb;
            --fg: #111827;
            --surface: #ffffff;
            --muted: #6b7280;
            --card-border: #dbe2f0;
            --topbar: radial-gradient(120% 180% at 0% 0%, #ffffff 0%, #f3f7ff 40%, #eef6ff 100%);
            --bottomnav: #ffffff;
            --accent-a: #4f46e5;
            --accent-b: #0ea5e9;
            --accent-c: #10b981;
            --section-soft: #f8faff;
            --tab-text: #0f172a;
            --input-text: #111827;
            --btn-text: #f8fafc;
            --field-bg: #f6f8ff;
            --field-text: #111827;
        }
        """
    elif theme_mode == "Scuro":
        theme_override = """
        :root {
            --bg: #0c101a;
            --fg: #f3f4f6;
            --surface: #151b2b;
            --muted: #9ca3af;
            --card-border: #2d3650;
            --topbar: radial-gradient(120% 180% at 0% 0%, #1b2236 0%, #1b2744 45%, #162338 100%);
            --bottomnav: #151b2b;
            --accent-a: #818cf8;
            --accent-b: #38bdf8;
            --accent-c: #34d399;
            --section-soft: #131a2a;
            --tab-text: #f8fafc;
            --input-text: #f3f4f6;
            --btn-text: #f8fafc;
            --field-bg: #1f2433;
            --field-text: #f3f4f6;
        }
        """
    st.markdown(
        """
        <style>
        :root {
            --bg: #f3f5fb;
            --fg: #111827;
            --surface: #ffffff;
            --muted: #6b7280;
            --card-border: #dbe2f0;
            --topbar: radial-gradient(120% 180% at 0% 0%, #ffffff 0%, #f3f7ff 40%, #eef6ff 100%);
            --bottomnav: #ffffff;
            --accent-a: #4f46e5;
            --accent-b: #0ea5e9;
            --accent-c: #10b981;
            --section-soft: #f8faff;
            --tab-text: #0f172a;
            --input-text: #111827;
            --btn-text: #f8fafc;
            --field-bg: #f6f8ff;
            --field-text: #111827;
        }
        @media (prefers-color-scheme: dark) {
            :root {
                --bg: #0c101a;
                --fg: #f3f4f6;
                --surface: #151b2b;
                --muted: #9ca3af;
                --card-border: #2d3650;
                --topbar: radial-gradient(120% 180% at 0% 0%, #1b2236 0%, #1b2744 45%, #162338 100%);
                --bottomnav: #151b2b;
                --accent-a: #818cf8;
                --accent-b: #38bdf8;
                --accent-c: #34d399;
                --section-soft: #131a2a;
                --tab-text: #f8fafc;
                --input-text: #f3f4f6;
                --btn-text: #f8fafc;
                --field-bg: #1f2433;
                --field-text: #f3f4f6;
            }
        }
        html, body, .stApp {
            overscroll-behavior: none;
            background: radial-gradient(circle at 12% 8%, color-mix(in srgb, var(--accent-a) 18%, transparent), transparent 30%),
                        radial-gradient(circle at 88% 16%, color-mix(in srgb, var(--accent-b) 18%, transparent), transparent 32%),
                        radial-gradient(circle at 50% 95%, color-mix(in srgb, var(--accent-c) 16%, transparent), transparent 36%),
                        var(--bg);
            background-attachment: fixed;
            color: var(--fg);
            user-select: none;
            -webkit-user-select: none;
        }
        html, body { background-color: var(--bg) !important; }
        .stApp::before {
            content:"";
            position:fixed;
            inset:0;
            pointer-events:none;
            z-index:0;
            background-image: linear-gradient(transparent 97%, color-mix(in srgb, var(--accent-b) 10%, transparent) 100%);
            background-size: 100% 28px;
            opacity:.25;
        }
        .block-container { position:relative; z-index:1; padding-top: .65rem; padding-bottom: calc(5rem + env(safe-area-inset-bottom)); max-width: min(1720px, 96vw); }
        .app-shell-header {position:sticky; top:8px; z-index:20; display:flex; align-items:center; justify-content:space-between; gap:12px; padding:12px 16px; border-radius:16px; border:1px solid color-mix(in srgb, var(--card-border) 80%, var(--accent-b)); background:linear-gradient(130deg, color-mix(in srgb, var(--surface) 94%, transparent), color-mix(in srgb, var(--section-soft) 90%, var(--accent-a) 10%)); box-shadow:0 10px 30px rgba(2,6,23,.18); margin-bottom:8px;}
        .app-shell-brand {display:flex; align-items:center; gap:12px; font-weight:900; letter-spacing:.25px; font-size:1.55rem; line-height:1.1;}
        .app-shell-brand .logo {width:36px; height:36px; border-radius:12px; display:inline-flex; align-items:center; justify-content:center; background:linear-gradient(135deg,var(--accent-a),var(--accent-b)); color:white; font-size:1rem;}
        .app-shell-nav {display:flex; gap:14px; color:var(--muted); font-size:.9rem;}
        .context-card {background:linear-gradient(150deg, color-mix(in srgb, var(--surface) 88%, transparent), color-mix(in srgb, var(--section-soft) 90%, var(--accent-c) 10%)); border:1px solid color-mix(in srgb, var(--card-border) 75%, var(--accent-b)); border-radius:14px; padding:14px; box-shadow:0 12px 24px rgba(2,6,23,.14);}
        .top-quick-scroll {margin: -4px 0 8px 0; overflow-x:auto; overflow-y:hidden; padding-bottom:4px;}
        .top-quick-track {display:flex; gap:12px; min-width:max-content;}
        .top-quick-item {min-width:260px;}
        .top-quick-scroll::-webkit-scrollbar {height:8px;}
        .top-quick-scroll::-webkit-scrollbar-thumb {background: color-mix(in srgb, var(--accent-b) 35%, var(--card-border)); border-radius:999px;}
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stMetricDelta"] {color: var(--fg) !important;}
        .stButton button {color: var(--btn-text) !important;}
        .stButton button p {color: var(--btn-text) !important;}
        .stMarkdown, .stCaption, .stText, p, label, span {color: var(--fg);}
        .stTextInput input, .stTextArea textarea, [data-baseweb="select"] > div {border-radius:12px !important;}
        .stDataFrame, .stTable {border:1px solid var(--card-border); border-radius:12px; overflow:hidden;}
        [data-testid="stHeader"] { background: transparent !important; height: 0 !important; }
        [data-testid="stToolbar"], #MainMenu, footer { visibility: hidden !important; height: 0 !important; }
        .section-wrap {background:linear-gradient(140deg, color-mix(in srgb, var(--section-soft) 88%, transparent), color-mix(in srgb, var(--surface) 90%, var(--accent-a) 10%)); border:1px solid color-mix(in srgb, var(--card-border) 80%, var(--accent-b)); border-radius:16px; padding:16px; margin:10px 0 14px 0; box-shadow:0 10px 30px rgba(15,23,42,.10); backdrop-filter: blur(2px);}
        .section-title {display:flex; align-items:center; gap:8px; font-weight:700; font-size:16px; margin-bottom:8px; color:var(--fg);}
        .section-title .dot {width:10px; height:10px; border-radius:999px; background:linear-gradient(180deg,var(--accent-a),var(--accent-b));}
        .section-subtle {font-size:12px; color:var(--muted); margin-top:-4px; margin-bottom:10px;}
        .kpi-wrap [data-testid="stMetric"] {background:var(--surface); border:1px solid var(--card-border); border-radius:12px; padding:8px;}
        .divider-palette {height:3px; border-radius:999px; background:linear-gradient(90deg,var(--accent-a),var(--accent-b),var(--accent-c)); margin:6px 0 10px 0; opacity:.9;}
        .stButton button, .stTabs [role="tab"], [data-baseweb="select"] { user-select: none; -webkit-user-select: none; }
        .stTabs [role="tablist"] {
            gap:10px;
            background: color-mix(in srgb, var(--surface) 74%, transparent);
            border:1px solid color-mix(in srgb, var(--card-border) 80%, var(--accent-b));
            padding:10px;
            border-radius:14px;
            box-shadow: inset 0 1px 0 rgba(255,255,255,.15), 0 10px 28px rgba(15,23,42,.12);
            backdrop-filter: blur(4px);
        }
        .stTabs [role="tab"] {
            background:linear-gradient(145deg, color-mix(in srgb, var(--surface) 90%, transparent), color-mix(in srgb, var(--surface) 82%, var(--accent-a) 18%));
            border:1px solid color-mix(in srgb, var(--card-border) 75%, var(--accent-a));
            border-radius:12px;
            padding:.42rem .86rem;
            transition:all .2s ease;
            color:var(--tab-text) !important;
        }
        .stTabs [role="tab"] p { color:var(--tab-text) !important; }
        .stTabs [role="tab"]:hover { transform: translateY(-1px); border-color: color-mix(in srgb, var(--accent-b) 55%, var(--card-border)); }
        .stTabs [aria-selected="true"] {
            background:linear-gradient(120deg, color-mix(in srgb, var(--accent-a) 28%, var(--surface)), color-mix(in srgb, var(--accent-b) 24%, var(--surface)));
            border-color: #ffffff;
            box-shadow:0 0 0 2px color-mix(in srgb, #ffffff 28%, transparent), 0 8px 24px rgba(79,70,229,.25);
            color:var(--tab-text) !important;
        }
        .stTabs [aria-selected="true"] p { color:var(--tab-text) !important; }
        .stTabs [data-baseweb="tab-highlight"] { background:#ffffff !important; height:3px !important; border-radius:999px; }

        .stTextInput input, .stTextArea textarea, .stNumberInput input, .stSelectbox [data-baseweb="select"] * {
            color: var(--field-text) !important;
            -webkit-text-fill-color: var(--field-text) !important;
        }
        .stTextInput input::placeholder, .stTextArea textarea::placeholder {
            color: color-mix(in srgb, var(--field-text) 60%, transparent) !important;
            -webkit-text-fill-color: color-mix(in srgb, var(--field-text) 60%, transparent) !important;
        }
        .stTextInput > div > div,
        .stNumberInput > div > div,
        .stTextArea textarea,
        .stSelectbox > div > div,
        .stMultiSelect > div > div,
        [data-baseweb="select"] > div {
            background: var(--field-bg) !important;
            color: var(--field-text) !important;
            border:1px solid color-mix(in srgb, var(--card-border) 75%, var(--accent-b)) !important;
        }
        .stNumberInput button {
            background: color-mix(in srgb, var(--field-bg) 88%, var(--accent-a) 12%) !important;
            color: var(--field-text) !important;
            border:1px solid color-mix(in srgb, var(--card-border) 70%, var(--accent-b)) !important;
        }
        .stNumberInput button p, .stNumberInput button span, .stNumberInput button svg {
            color: var(--field-text) !important;
            fill: var(--field-text) !important;
        }
        .stAlert, .stSuccess, .stWarning, .stError, [data-testid="stAlertContainer"] {
            color: var(--field-text) !important;
        }

        .stTextInput > div > div,
        .stNumberInput > div > div,
        .stTextArea textarea,
        .stSelectbox > div > div,
        [data-baseweb="select"] > div,
        .stMultiSelect > div > div {
            background: color-mix(in srgb, var(--surface) 86%, var(--accent-a) 14%) !important;
            border:1px solid color-mix(in srgb, #ffffff 65%, var(--accent-b)) !important;
            color: var(--fg) !important;
        }
        .stDataFrame, [data-testid="stDataFrame"] {
            border:1px solid color-mix(in srgb, var(--card-border) 70%, var(--accent-b));
            border-radius:12px;
            background: color-mix(in srgb, var(--surface) 92%, transparent);
            overflow:hidden;
        }
        details[data-testid="stExpander"] {
            background: linear-gradient(130deg, color-mix(in srgb, var(--surface) 90%, transparent), color-mix(in srgb, var(--surface) 84%, var(--accent-b) 16%));
            border:1px solid color-mix(in srgb, var(--card-border) 75%, var(--accent-c));
            border-radius:12px;
        }
        .stAlert {
            border-radius:12px;
            border:1px solid color-mix(in srgb, var(--card-border) 70%, var(--accent-b));
            backdrop-filter: blur(3px);
        }
        .selectable-text, .selectable-text * { user-select: text !important; -webkit-user-select: text !important; }
        .atelier-topbar {
            position: relative;
            overflow: hidden;
            background: var(--topbar);
            border: 1px solid color-mix(in srgb, var(--accent-b) 35%, var(--card-border));
            border-radius: 18px;
            padding: 16px 20px;
            display:flex; align-items:center; gap:14px; margin-bottom: 18px;
            box-shadow: 0 14px 28px rgba(15,23,42,.18), inset 0 1px 0 rgba(255,255,255,.45);
        }
        .atelier-topbar::before {
            content:"";
            position:absolute;
            inset:-35% -10% auto auto;
            width:340px;
            height:340px;
            border-radius:50%;
            background: radial-gradient(circle, rgba(79,70,229,.26), rgba(14,165,233,.14) 55%, transparent 70%);
            pointer-events:none;
        }
        .atelier-topbar::after {
            content:"";
            position:absolute;
            inset:auto auto -45% -8%;
            width:300px;
            height:300px;
            border-radius:50%;
            background: radial-gradient(circle, rgba(16,185,129,.18), transparent 70%);
            pointer-events:none;
        }
        .atelier-logo {
            width:48px;
            height:48px;
            border-radius:14px;
            background: linear-gradient(135deg,#4f46e5,#0ea5e9 55%,#10b981);
            color:white;
            display:flex;
            align-items:center;
            justify-content:center;
            font-size:24px;
            font-weight:700;
            box-shadow: 0 8px 18px rgba(79,70,229,.35);
            z-index:1;
        }
        .atelier-brand { z-index:1; }
        .atelier-brand-title { font-size:34px; font-weight:800; line-height:1; letter-spacing:.2px; }
        .atelier-brand-subtitle { color: var(--muted); font-size:18px; }
        .atelier-card {
            background: var(--surface); color:var(--fg); border-radius:12px; padding:10px; border:1px solid var(--card-border);
            margin-bottom: 8px;
        }
        .atelier-chip { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; border:1px solid #d1d5db; color:#374151; }
        .atelier-bottomnav {
            position: fixed; left: 0; right: 0; bottom: 0; z-index: 999;
            background: var(--bottomnav); border-top:1px solid #2e3138;
            color:#9ca3af; text-align:center; padding:10px 0 calc(10px + env(safe-area-inset-bottom)); font-size:14px;
        }
        .fav-row {display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;border-radius:10px;background:linear-gradient(90deg,#eef2ff,#f0fdf4);border:1px solid #dbeafe;margin-bottom:8px;}
        .fav-main{font-size:13px;color:#111827;}
        .fav-remove{opacity:0;transition:opacity .2s;}
        .fav-row:hover .fav-remove{opacity:1;}
        .section-wrap { animation: slidein .14s ease; }
        @keyframes slidein { from { transform: translateY(4px); opacity: .96; } to { transform: translateY(0); opacity: 1; } }
        .auth-shell {position:relative;overflow:hidden;border:1px solid color-mix(in srgb, #ffffff 72%, var(--accent-a));border-radius:22px;padding:24px;background:linear-gradient(135deg,color-mix(in srgb, var(--surface) 92%, #111827), color-mix(in srgb, var(--surface) 82%, var(--accent-a) 18%));box-shadow:0 24px 60px rgba(15,23,42,.25);}
        .auth-shell::before {content:"";position:absolute;inset:0;background-image:linear-gradient(115deg, rgba(14,165,233,.14), rgba(79,70,229,.12), rgba(16,185,129,.12));pointer-events:none;}
        .auth-grid {display:grid;grid-template-columns:1.15fr .85fr;gap:20px;position:relative;z-index:1;}
        .auth-hero {position:relative;border-radius:16px;min-height:320px;padding:24px;overflow:hidden;border:1px solid color-mix(in srgb, var(--accent-b) 35%, transparent);background:linear-gradient(140deg, rgba(2,6,23,.6), rgba(15,23,42,.55)), url('https://images.unsplash.com/photo-1615634262417-99ba2f79d9f7?auto=format&fit=crop&w=1400&q=80') center/cover no-repeat;}
        .auth-hero h2 {margin:0;font-size:32px;line-height:1.1;color:#fff;}
        .auth-hero p {color:#dbeafe;max-width:520px;font-size:14px;}
        .auth-chips {display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;}
        .auth-chip {padding:6px 10px;border-radius:999px;border:1px solid rgba(191,219,254,.45);background:rgba(15,23,42,.36);color:#e2e8f0;font-size:12px;backdrop-filter: blur(4px);}
        .auth-pulse {position:absolute;right:20px;bottom:20px;width:120px;height:120px;border-radius:50%;background:radial-gradient(circle,rgba(56,189,248,.5),rgba(79,70,229,.12) 55%,transparent 70%);animation:pulseGlow 4s ease-in-out infinite;}
        .auth-panel {position:relative;z-index:1;background:color-mix(in srgb, var(--surface) 88%, #0b1020);border:1px solid color-mix(in srgb, #ffffff 60%, var(--card-border));border-radius:16px;padding:16px;}
        .auth-panel h4 {margin:0 0 6px 0;}
        .auth-sub {color:var(--muted);font-size:13px;margin-bottom:8px;}
        .auth-shell { display:none !important; }
        .auth-big-header {
            border:1px solid color-mix(in srgb, #ffffff 40%, var(--accent-b));
            border-radius:20px;
            padding:22px 24px;
            margin: 6px 0 14px 0;
            background: linear-gradient(135deg, color-mix(in srgb, var(--surface) 88%, #0f172a), color-mix(in srgb, var(--surface) 76%, var(--accent-b) 24%));
            box-shadow: 0 18px 34px rgba(8,20,40,.28);
        }
        .auth-big-title { font-size: 42px; font-weight: 800; line-height: 1.05; color: #ffffff; }
        .auth-big-subtitle { margin-top: 8px; font-size: 18px; color: #cbd5e1; max-width: 880px; }
        @keyframes pulseGlow {0%,100%{transform:scale(1);opacity:.7;}50%{transform:scale(1.12);opacity:1;}}
        .desktop-side-art {
            position: fixed;
            top: 120px;
            width: min(280px, 18vw);
            z-index: 0;
            border-radius: 18px;
            border: 1px solid color-mix(in srgb, #ffffff 20%, var(--accent-b));
            background: linear-gradient(150deg, color-mix(in srgb, var(--surface) 70%, transparent), color-mix(in srgb, var(--surface) 82%, var(--accent-a) 18%));
            box-shadow: 0 20px 36px rgba(3,10,26,.28);
            overflow: hidden;
            backdrop-filter: blur(4px);
        }
        .desktop-side-art.left { left: 18px; }
        .desktop-side-art.right { right: 18px; }
        .desktop-side-art .hero {
            height: 140px;
            background: linear-gradient(120deg, rgba(79,70,229,.55), rgba(14,165,233,.45), rgba(16,185,129,.35));
        }
        .desktop-side-art .content { padding: 12px; }
        .desktop-side-art .title { font-weight: 700; color: #e5e7eb; margin-bottom: 6px; font-size: 14px; }
        .desktop-side-art .line { font-size: 12px; color: #cbd5e1; margin-bottom: 4px; }
        @media (max-width: 1024px) {.auth-grid {grid-template-columns:1fr;} .auth-hero{min-height:220px;} .block-container{padding-top:.35rem;} .atelier-bottomnav{font-size:12px;padding:8px 0 calc(8px + env(safe-area-inset-bottom));} .desktop-side-art{display:none !important;}}
        @media (max-width: 768px) {
            .atelier-brand-title{font-size:30px;}
            .atelier-brand-subtitle{font-size:16px;}
            .section-wrap{padding:12px;}
            .stTabs [role="tablist"]{padding:8px;gap:6px;}
             .stTabs [role="tab"]{padding:.32rem .62rem;font-size:.9rem;}
            .auth-big-title{font-size:30px;}
            .auth-big-subtitle{font-size:15px;}
        }
        .stApp { padding-top: env(safe-area-inset-top); }
        </style>
        """ + (f"<style>{theme_override}</style>" if theme_override else ""),
        unsafe_allow_html=True,
    )


def inject_mobile_bootstrap() -> None:
    components.html(
        """
        <script>
        (function() {
          const viewport = document.querySelector('meta[name="viewport"]');
          if (viewport) viewport.setAttribute('content','width=device-width, initial-scale=1.0, viewport-fit=cover');
          let startY = 0;
          let pulling = false;
          window.addEventListener('touchstart', (e) => {
            if (window.scrollY === 0) {
              startY = e.touches[0].clientY;
              pulling = true;
            }
          }, {passive:true});
          window.addEventListener('touchmove', (e) => {
            if (!pulling) return;
            const delta = e.touches[0].clientY - startY;
            if (delta > 90 && window.scrollY === 0) {
              pulling = false;
              window.location.reload();
            }
          }, {passive:true});
          window.addEventListener('touchend', () => { pulling = false; }, {passive:true});
        })();
        </script>
        """,
        height=0,
    )




def compute_catalog_value(df: pd.DataFrame) -> float:
    if df.empty:
        return 0.0
    local_df = normalize_columns(df)
    return float((local_df["giacenza_ml"] * local_df["costo_ml"]).sum())


def low_stock_items(df: pd.DataFrame, threshold: float = 0.2) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=INGREDIENT_COLUMNS)
    local_df = normalize_columns(df)
    valid = local_df[local_df["boccetta_ml"] > 0].copy()
    if valid.empty:
        return pd.DataFrame(columns=INGREDIENT_COLUMNS)
    valid["ratio"] = valid["giacenza_ml"] / valid["boccetta_ml"]
    return valid[valid["ratio"] <= threshold].sort_values("ratio", ascending=True)



def build_regulatory_check(recipe_df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if recipe_df.empty:
        return pd.DataFrame(), []
    local = expand_accords_in_recipe(recipe_df)
    if "parti_per_mille" not in local.columns and "ml" in local.columns:
        total_ml = float(local["ml"].sum())
        local["parti_per_mille"] = (local["ml"] / total_ml * 1000.0) if total_ml > 0 else 0.0
    local["percent_formula"] = local["parti_per_mille"] / 10.0
    local["max_ifra_percent"] = pd.to_numeric(local.get("max_ifra_percent", 0.0), errors="coerce").fillna(0.0)
    local["conformita_ifra"] = local.apply(
        lambda r: "OK" if float(r.get("max_ifra_percent", 0.0)) <= 0 or float(r.get("percent_formula", 0.0)) <= float(r.get("max_ifra_percent", 0.0)) else "SUPERA",
        axis=1,
    )
    cols = [
        "nome",
        "inci",
        "cas_number",
        "parti_per_mille",
        "percent_formula",
        "ifra_categoria",
        "max_ifra_percent",
        "conformita_ifra",
    ]
    for c in cols:
        if c not in local.columns:
            local[c] = "" if c in {"nome", "inci", "cas_number", "ifra_categoria", "conformita_ifra"} else 0.0

    allergeni = local[local.get("allergene_ue", False) == True]["nome"].astype(str).tolist() if "allergene_ue" in local.columns else []
    return local[cols], allergeni

def render_ingredient_cards(df: pd.DataFrame, search_term: str, filter_tipo: str, filter_family: str, filter_note: str) -> None:
    local_df = normalize_columns(df)
    if search_term:
        local_df = local_df[local_df["nome"].str.contains(search_term, case=False, na=False)]
    if filter_tipo != "Tutti":
        local_df = local_df[local_df["tipo"] == filter_tipo]
    if filter_family != "Tutte":
        local_df = local_df[local_df["famiglia_olfattiva"] == filter_family]
    if filter_note != "Tutte":
        local_df = local_df[local_df["nota_olfattiva"] == filter_note]
    if local_df.empty:
        st.info("Nessun ingrediente per i filtri selezionati.")
        return

    c1, c2, c3 = st.columns(3)
    cols = [c1, c2, c3]
    for idx, (_, row) in enumerate(local_df.iterrows()):
        with cols[idx % 3]:
            color = FAMILY_COLOR_MAP.get(row.get("famiglia_olfattiva", "Aromatica"), "#CCCCCC")
            stock = float(row.get("giacenza_ml", 0.0))
            bottle = float(row.get("boccetta_ml", 0.0))
            st.markdown(
                f"""
                <div class='atelier-card' style='border-left:4px solid {color};'>
                    <div style='display:flex;justify-content:space-between;align-items:center;gap:6px;'>
                        <div style='font-size:14px;font-weight:700'>{row.get('nome','-')}</div>
                        <div style='font-size:11px;color:#6b7280'>{stock:.0f}/{bottle:.0f} ml</div>
                    </div>
                    <div style='margin:4px 0'><span class='atelier-chip'>{str(row.get('tipo','')).title()}</span></div>
                    <div class='selectable-text' style='font-size:12px;color:#6b7280'>Nota: {row.get('nota_olfattiva','-')} · Famiglia: {row.get('famiglia_olfattiva','-')}</div>
                    <div style='font-size:12px;color:#374151;text-align:right'><b>€{float(row.get('costo_ml',0.0)):.2f}/ml</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

def section_header(title: str, subtitle: str = "") -> None:
    st.markdown("<div class='section-wrap'>", unsafe_allow_html=True)
    st.markdown(f"<div class='section-title'><span class='dot'></span>{title}</div>", unsafe_allow_html=True)
    if subtitle:
        st.markdown(f"<div class='section-subtle'>{subtitle}</div>", unsafe_allow_html=True)
    st.markdown("<div class='divider-palette'></div>", unsafe_allow_html=True)


def section_footer() -> None:
    st.markdown("</div>", unsafe_allow_html=True)


def render_desktop_side_art() -> None:
    st.markdown(
        """
        <div class='desktop-side-art left'>
            <div class='hero'></div>
            <div class='content'>
                <div class='title'>Piramide olfattiva</div>
                <div class='line'>Testa · Cuore · Fondo</div>
                <div class='line'>Bilanciamento live formula</div>
                <div class='line'>Costo e scorte sempre visibili</div>
            </div>
        </div>
        <div class='desktop-side-art right'>
            <div class='hero'></div>
            <div class='content'>
                <div class='title'>Atelier board</div>
                <div class='line'>Accordi riutilizzabili</div>
                <div class='line'>Conformità IFRA / UE</div>
                <div class='line'>Report PDF professionali</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_modular_workspace(current_user: str, catalog_df: pd.DataFrame, accords_list: list, fragrances_list: list, reports_cache: list) -> dict | None:
    render_shell_header(current_user)
    if "app_page" not in st.session_state:
        st.session_state["app_page"] = "dashboard"

    active_formula_df = pd.DataFrame(st.session_state.get("recipe_items", []))
    tip = "Apri Formula editor per costruire o correggere la formula." if active_formula_df.empty else "Formula attiva pronta per check IFRA."
    stats = {
        "note_split": "N/A",
        "items": len(active_formula_df),
        "warnings": 0,
        "tip": tip,
    }

    new_page, main_col, context_col, logout = render_shell_layout(st.session_state["app_page"])
    st.session_state["app_page"] = new_page
    if logout:
        st.session_state["auth_user"] = ""
        st.session_state["auth_role"] = ""
        st.session_state["last_activity_ts"] = 0
        st.session_state["loaded_for_user"] = ""
        st.session_state["vault_unlocked"] = False
        st.session_state["vault_passphrase"] = ""
        st.session_state["vault_data"] = _vault_default()
        st.rerun()

    with context_col:
        render_global_context_panel(stats)

    compliance_payload = None
    with main_col:
        if new_page == "dashboard":
            render_dashboard_page(
                catalog_df,
                accords_list,
                fragrances_list,
                reports_cache,
                compute_catalog_value(catalog_df),
                low_stock_items(catalog_df),
            )
        elif new_page == "ingredienti":
            render_ingredienti_page(
                catalog_df,
                lambda df: (save_ingredients(df, current_user), st.session_state.__setitem__("ingredients", normalize_columns(df))),
                lambda: st.session_state.__setitem__("ingredients", load_ingredients(current_user)),
            )
        elif new_page == "formula":
            ingredient_names = sorted(catalog_df.get("nome", pd.Series([], dtype=str)).astype(str).tolist()) if not catalog_df.empty else []
            compliance_payload = render_formula_page(active_formula_df, ingredient_names)
            st.session_state["last_compliance_payload"] = compliance_payload
        elif new_page == "ifra":
            compliance_payload = render_ifra_page(active_formula_df)
            st.session_state["last_compliance_payload"] = compliance_payload
        else:
            st.info("Sezione in migrazione al nuovo layout. Usa Dashboard, Ingredienti, Formula editor o IFRA.")

    return compliance_payload



def app() -> None:
    st.set_page_config(page_title="Evanthè", layout="wide")
    admin_ready = ensure_default_admin()
    st.session_state["theme_mode"] = "Scuro"
    inject_modern_css("Scuro")
    inject_mobile_bootstrap()
    storage_ok, storage_msg = ensure_persistent_storage_ready()
    if not storage_ok:
        st.error(storage_msg)
        st.info("Completa la configurazione dello storage cloud e riavvia il servizio.")
        st.stop()
    maybe_run_daily_backup()

    if "auth_user" not in st.session_state:
        st.session_state["auth_user"] = ""
    if "auth_role" not in st.session_state:
        st.session_state["auth_role"] = ""
    if "vault_unlocked" not in st.session_state:
        st.session_state["vault_unlocked"] = False
    if "vault_passphrase" not in st.session_state:
        st.session_state["vault_passphrase"] = ""
    if "vault_data" not in st.session_state:
        st.session_state["vault_data"] = _vault_default()

    if not st.session_state["auth_user"]:
        if not admin_ready and not load_users():
            render_bootstrap_admin_panel()
        else:
            render_login_panel()
        return

    current_user = st.session_state["auth_user"]
    if not st.session_state.get("vault_unlocked", False):
        st.markdown("## 🔐 Sblocco dati")
        st.caption("I tuoi dati sono cifrati e protetti dalla passphrase personale.")
        render_vault_unlock_panel(current_user)
        return

    if render_top_controls(current_user):
        st.session_state["auth_user"] = ""
        st.session_state["auth_role"] = ""
        st.session_state["last_activity_ts"] = 0
        st.session_state["loaded_for_user"] = ""
        st.session_state["vault_unlocked"] = False
        st.session_state["vault_passphrase"] = ""
        st.session_state["vault_data"] = _vault_default()
        st.rerun()

    now_ts = datetime.now().timestamp()
    last_activity = float(st.session_state.get("last_activity_ts", now_ts))
    if now_ts - last_activity > (SESSION_TIMEOUT_MINUTES * 60):
        st.session_state["auth_user"] = ""
        st.session_state["auth_role"] = ""
        st.session_state["last_activity_ts"] = 0
        st.session_state["loaded_for_user"] = ""
        st.session_state["vault_unlocked"] = False
        st.session_state["vault_passphrase"] = ""
        st.session_state["vault_data"] = _vault_default()
        st.warning("Sessione scaduta per inattività. Effettua nuovamente l'accesso.")
        st.rerun()
    st.session_state["last_activity_ts"] = now_ts

    if st.session_state.get("loaded_for_user") != current_user:
        st.session_state["ingredients"] = load_ingredients(current_user)
        st.session_state["accords"] = load_accords(current_user)
        st.session_state["fragrances"] = load_fragrances(current_user)
        st.session_state["recipe_items"] = []
        st.session_state["accord_recipe_items"] = []
        st.session_state["loaded_for_user"] = current_user
    if "ingredients" not in st.session_state:
        st.session_state["ingredients"] = load_ingredients(current_user)
    if "fragrances" not in st.session_state:
        st.session_state["fragrances"] = load_fragrances(current_user)
    if "accords" not in st.session_state:
        st.session_state["accords"] = load_accords(current_user)
    if "recipe_items" not in st.session_state:
        st.session_state["recipe_items"] = []
    if "accord_recipe_items" not in st.session_state:
        st.session_state["accord_recipe_items"] = []

    catalog_df = normalize_columns(st.session_state.get("ingredients", pd.DataFrame(columns=INGREDIENT_COLUMNS)))
    accords_list = st.session_state.get("accords", [])
    fragrances_list = st.session_state.get("fragrances", [])
    reports_cache = list_reports()

    render_top_quick_strip(catalog_df, accords_list, fragrances_list, reports_cache)

    tab_dashboard, tab_import, tab_accords, tab_create, tab_fragrances, tab_archive, tab_normative, tab_settings, tab_favorites = st.tabs(
        ["Dashboard", "Ingredienti", "Accordi", "Crea Profumo", "Le mie fragranze", "Report PDF", "Normative", "Impostazioni", "Preferiti"]
    )

    with tab_dashboard:
        section_header("✨ Dashboard", "Panoramica rapida: numeri chiave, avvisi e attività recenti")
        st.markdown("<div class='kpi-wrap'>", unsafe_allow_html=True)
        st.subheader("✨ Dashboard")
        low_stock_df = low_stock_items(catalog_df)

        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("Ingredienti", str(len(catalog_df)))
        k2.metric("Scorte critiche", str(len(low_stock_df)))
        k3.metric("Accordi", str(len(accords_list)))
        k4.metric("Fragranze", str(len(fragrances_list)))
        k5.metric("Report", str(len(reports_cache)))
        k6.metric("Valore stock", f"€ {compute_catalog_value(catalog_df):.2f}")
        st.markdown("</div>", unsafe_allow_html=True)

        q1, q2, q3 = st.columns([1,1,2])
        with q1:
            if st.button("↻ Aggiorna tutto", key="refresh_all_dashboard"):
                st.session_state["ingredients"] = load_ingredients(current_user)
                st.session_state["accords"] = load_accords(current_user)
                st.session_state["fragrances"] = load_fragrances(current_user)
                st.rerun()
        with q2:
            if st.button("➕ Nuova formula", key="dashboard_new_formula"):
                st.session_state["recipe_items"] = []
                st.success("Vai su Crea Profumo.")
        with q3:
            st.caption("Panoramica rapida per uso quotidiano.")

        st.markdown("### Avvisi scorte")
        if low_stock_df.empty:
            st.success("Nessuna criticità.")
        else:
            alert_view = low_stock_df[["nome", "giacenza_ml", "boccetta_ml", "famiglia_olfattiva"]].copy()
            alert_view["residuo_%"] = ((alert_view["giacenza_ml"] / alert_view["boccetta_ml"]) * 100).round(1)
            st.dataframe(alert_view, use_container_width=True, hide_index=True)

        st.markdown("### Attività recenti")
        if fragrances_list:
            recent = list(reversed(fragrances_list[-3:]))
            for item in recent:
                st.markdown(f"- **{item.get('nome_fragranza','Senza nome')}** · {item.get('data','-')} · € {float(item.get('costo_totale_eur',0.0)):.2f}")
        else:
            st.info("Nessuna fragranza salvata.")

        st.markdown("### Accordi")
        if accords_list:
            for item in list(reversed(accords_list[-3:])):
                st.markdown(
                    f"- **{item.get('nome','Accordo')}** · {item.get('nota_olfattiva','-')} · {item.get('famiglia_olfattiva','-')} · diluizione {float(item.get('diluizione_percent',100.0)):.0f}%"
                )
        else:
            st.info("Nessun accordo salvato.")
        section_footer()

    with tab_import:
        section_header("🧪 Ingredienti", "Catalogo, filtri e inventario in un solo posto")
        st.subheader("🧪 Ingredienti")
        import_view = st.radio("Vista", ["Inserimento", "Catalogo", "Editor"], horizontal=True, key="import_view_mode")
        if st.button("↻ Aggiorna", key="refresh_ingredients"):
            st.session_state["ingredients"] = load_ingredients(current_user)
            st.rerun()

        base_catalog = catalog_df.copy()

        if import_view == "Inserimento":
            st.markdown("### Aggiungi")
            with st.form("manual_ingredient_form", clear_on_submit=True):
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    manual_nome = st.text_input("Nome ingrediente")
                    manual_tipo = st.selectbox("Tipo", ["olio essenziale", "solvente", "fissativo"])
                    is_solvent_like = manual_tipo in {"solvente", "fissativo"}
                    manual_nota = st.selectbox("Nota olfattiva", NOTE_OPTIONS, disabled=is_solvent_like, help="Disabilitato per solventi/fissativi")
                with c2:
                    manual_fam = st.selectbox("Famiglia olfattiva", OLFAMILY_OPTIONS, disabled=is_solvent_like, help="Disabilitato per solventi/fissativi")
                    manual_costo = st.number_input("Costo/ml (€)", min_value=0.0, step=0.01)
                    manual_boccetta = st.number_input("Dimensione boccetta (ml)", min_value=0.0, step=1.0)
                with c3:
                    manual_giacenza = st.number_input("Giacenza attuale (ml)", min_value=0.0, step=0.1)
                    manual_inci = st.text_input("INCI")
                    manual_cas = st.text_input("CAS")
                with c4:
                    manual_ifra_category = st.selectbox("IFRA cat.", IFRA_CATEGORY_OPTIONS)
                    manual_ifra_max = st.number_input("Max IFRA %", min_value=0.0, step=0.1)
                    manual_allergene = st.checkbox("Allergene UE")
                    manual_descrizione = st.text_area("Descrizione")
                submitted_manual = st.form_submit_button("Aggiungi")
                if submitted_manual:
                    if not manual_nome.strip():
                        st.error("Nome obbligatorio.")
                    else:
                        new_row = pd.DataFrame([
                            {
                                "nome": manual_nome.strip(),
                                "tipo": manual_tipo,
                                "costo_ml": manual_costo,
                                "descrizione": manual_descrizione,
                                "boccetta_ml": manual_boccetta,
                                "giacenza_ml": manual_giacenza,
                                "nota_olfattiva": ("n/d" if is_solvent_like else manual_nota),
                                "famiglia_olfattiva": ("N/D" if is_solvent_like else manual_fam),
                                "inci": manual_inci,
                                "cas_number": manual_cas,
                                "allergene_ue": manual_allergene,
                                "ifra_categoria": manual_ifra_category,
                                "max_ifra_percent": manual_ifra_max,
                            }
                        ])
                        merged = pd.concat([normalize_columns(st.session_state["ingredients"]), new_row], ignore_index=True)
                        merged = normalize_columns(merged).drop_duplicates(subset=["nome"], keep="last")
                        st.session_state["ingredients"] = merged
                        save_ingredients(merged)
                        st.success("Salvato.")

            uploaded = st.file_uploader(
                "Carica file (CSV, Excel, JSON, TXT, DOCX)",
                type=["csv", "xlsx", "xls", "json", "txt", "docx"],
            )
            if uploaded is not None:
                try:
                    imported_df = parse_uploaded_file(uploaded)
                    st.success(f"Importate {len(imported_df)} righe dal file {uploaded.name}.")
                    st.dataframe(imported_df, use_container_width=True)
                    if st.button("Aggiungi al catalogo", type="primary"):
                        merged = pd.concat([normalize_columns(st.session_state["ingredients"]), imported_df], ignore_index=True)
                        merged = merged.drop_duplicates(subset=["nome"], keep="last")
                        st.session_state["ingredients"] = normalize_columns(merged)
                        save_ingredients(merged)
                        st.success("Salvato.")
                except Exception as exc:
                    st.error(f"Errore importazione: {exc}")

        if import_view == "Catalogo":
            st.markdown("### Catalogo rapido")
            if not base_catalog.empty:
                st.markdown("#### Rimuovi dal catalogo")
                with st.form("catalog_bulk_delete_form", clear_on_submit=False):
                    names_to_remove = st.multiselect(
                        "Seleziona ingredienti da eliminare",
                        options=sorted(base_catalog["nome"].astype(str).tolist()),
                        key="catalog_remove_names",
                    )
                    confirm_catalog_delete = st.checkbox("Confermo eliminazione selezionati", key="confirm_catalog_delete")
                    submit_catalog_delete = st.form_submit_button("🗑️ Elimina selezionati", disabled=not names_to_remove)

                if submit_catalog_delete:
                    if not confirm_catalog_delete:
                        st.warning("Conferma richiesta per eliminare gli ingredienti selezionati.")
                    else:
                        updated_catalog = base_catalog[~base_catalog["nome"].isin(names_to_remove)].copy()
                        clean = normalize_columns(updated_catalog)
                        st.session_state["ingredients"] = clean
                        save_ingredients(clean)
                        st.success(f"Eliminati {len(names_to_remove)} ingredienti dal catalogo.")
                        st.rerun()

                f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
                with f1:
                    card_search = st.text_input("Cerca ingredienti...", key="ingredient_cards_search")
                with f2:
                    card_filter = st.selectbox("Tipo", ["Tutti", "olio essenziale", "solvente", "fissativo"], key="ingredient_cards_filter")
                with f3:
                    family_options = ["Tutte"] + sorted(base_catalog["famiglia_olfattiva"].dropna().unique().tolist())
                    card_family = st.selectbox("Famiglia", family_options, key="ingredient_cards_family")
                with f4:
                    note_options = ["Tutte"] + sorted(base_catalog["nota_olfattiva"].dropna().unique().tolist())
                    card_note = st.selectbox("Nota", note_options, key="ingredient_cards_note")
                render_ingredient_cards(base_catalog, card_search, card_filter, card_family, card_note)
                chart_c1, chart_c2 = st.columns(2)
                with chart_c1:
                    fam_counts = base_catalog[base_catalog["tipo"] == "olio essenziale"].groupby("famiglia_olfattiva", as_index=False).size()
                    fam_counts = fam_counts.rename(columns={"size": "conteggio"}).sort_values("conteggio", ascending=False)
                    if not fam_counts.empty:
                        st.plotly_chart(px.bar(fam_counts, x="famiglia_olfattiva", y="conteggio", color="famiglia_olfattiva", color_discrete_map=FAMILY_COLOR_MAP, title="Conteggio per famiglia"), use_container_width=True, key="ingredients_family_count_chart")
                with chart_c2:
                    note_counts = base_catalog[base_catalog["tipo"] == "olio essenziale"].groupby("nota_olfattiva", as_index=False).size()
                    note_counts = note_counts.rename(columns={"size": "conteggio"}).sort_values("conteggio", ascending=False)
                    if not note_counts.empty:
                        st.plotly_chart(px.bar(note_counts, x="nota_olfattiva", y="conteggio", color="nota_olfattiva", color_discrete_map=NOTE_COLOR_MAP, title="Conteggio per nota"), use_container_width=True, key="ingredients_note_count_chart")
            else:
                st.info("Nessun ingrediente ancora presente.")

        if import_view == "Editor":
            st.markdown("### Catalogo")
            if base_catalog.empty:
                st.info("Nessun ingrediente da modificare.")
            else:
                catalog_view = base_catalog.loc[:, ~base_catalog.columns.duplicated()].copy()
                catalog_view["stato"] = catalog_view.apply(stock_badge, axis=1)
                catalog_view["residuo_percento"] = [stock_percent(row) for _, row in catalog_view.iterrows()]
                st.markdown("#### Modifica ingrediente salvato")
                ingredient_names = sorted(catalog_view["nome"].astype(str).tolist())
                selected_edit_name = st.selectbox(
                    "Seleziona ingrediente da modificare",
                    ingredient_names,
                    key="single_ingredient_editor_name",
                )
                selected_row = catalog_view[catalog_view["nome"] == selected_edit_name].iloc[0]
                with st.form("single_ingredient_editor_form"):
                    c1, c2 = st.columns(2)
                    with c1:
                        edit_nome = st.text_input("Nome", value=str(selected_row.get("nome", "")))
                        edit_tipo = st.selectbox(
                            "Tipo",
                            ["olio essenziale", "solvente", "fissativo"],
                            index=["olio essenziale", "solvente", "fissativo"].index(str(selected_row.get("tipo", "olio essenziale"))),
                        )
                        edit_costo = st.number_input("Costo/ml (€)", min_value=0.0, value=float(selected_row.get("costo_ml", 0.0)), step=0.01)
                        edit_boccetta = st.number_input("Dimensione boccetta (ml)", min_value=0.0, value=float(selected_row.get("boccetta_ml", 0.0)), step=1.0)
                        edit_giacenza = st.number_input("Giacenza attuale (ml)", min_value=0.0, value=float(selected_row.get("giacenza_ml", 0.0)), step=0.1)
                    with c2:
                        note_index = NOTE_OPTIONS.index(str(selected_row.get("nota_olfattiva", "cuore"))) if str(selected_row.get("nota_olfattiva", "cuore")) in NOTE_OPTIONS else NOTE_OPTIONS.index("cuore")
                        family_index = OLFAMILY_OPTIONS.index(str(selected_row.get("famiglia_olfattiva", "Aromatica"))) if str(selected_row.get("famiglia_olfattiva", "Aromatica")) in OLFAMILY_OPTIONS else OLFAMILY_OPTIONS.index("Aromatica")
                        disable_olfactory = edit_tipo in {"solvente", "fissativo"}
                        edit_nota = st.selectbox("Nota olfattiva", NOTE_OPTIONS, index=note_index, disabled=disable_olfactory)
                        edit_famiglia = st.selectbox("Famiglia olfattiva", OLFAMILY_OPTIONS, index=family_index, disabled=disable_olfactory)
                        edit_inci = st.text_input("INCI", value=str(selected_row.get("inci", "")))
                        edit_cas = st.text_input("CAS", value=str(selected_row.get("cas_number", "")))
                        edit_ifra = st.selectbox(
                            "IFRA cat.",
                            IFRA_CATEGORY_OPTIONS,
                            index=IFRA_CATEGORY_OPTIONS.index(str(selected_row.get("ifra_categoria", "N/D"))) if str(selected_row.get("ifra_categoria", "N/D")) in IFRA_CATEGORY_OPTIONS else IFRA_CATEGORY_OPTIONS.index("N/D"),
                        )
                        edit_max_ifra = st.number_input("Max IFRA %", min_value=0.0, value=float(selected_row.get("max_ifra_percent", 0.0)), step=0.1)

                    edit_desc = st.text_area("Descrizione", value=str(selected_row.get("descrizione", "")), height=80)
                    edit_allergene = st.checkbox("Allergene UE", value=bool(selected_row.get("allergene_ue", False)))
                    save_single = st.form_submit_button("💾 Salva modifiche ingrediente")

                if save_single:
                    updated_df = catalog_view.drop(columns=["stato", "residuo_percento"], errors="ignore").copy()
                    mask = updated_df["nome"] == selected_edit_name
                    updated_df.loc[mask, "nome"] = edit_nome.strip()
                    updated_df.loc[mask, "tipo"] = edit_tipo
                    updated_df.loc[mask, "costo_ml"] = edit_costo
                    updated_df.loc[mask, "boccetta_ml"] = edit_boccetta
                    updated_df.loc[mask, "giacenza_ml"] = edit_giacenza
                    updated_df.loc[mask, "nota_olfattiva"] = "n/d" if edit_tipo in {"solvente", "fissativo"} else edit_nota
                    updated_df.loc[mask, "famiglia_olfattiva"] = "N/D" if edit_tipo in {"solvente", "fissativo"} else edit_famiglia
                    updated_df.loc[mask, "inci"] = edit_inci.strip()
                    updated_df.loc[mask, "cas_number"] = edit_cas.strip()
                    updated_df.loc[mask, "allergene_ue"] = edit_allergene
                    updated_df.loc[mask, "ifra_categoria"] = edit_ifra
                    updated_df.loc[mask, "max_ifra_percent"] = edit_max_ifra
                    updated_df.loc[mask, "descrizione"] = edit_desc.strip()

                    clean = normalize_columns(updated_df)
                    st.session_state["ingredients"] = clean
                    save_ingredients(clean)
                    st.success("Ingrediente aggiornato con successo.")
                    st.rerun()

                with st.form("single_ingredient_delete_form", clear_on_submit=False):
                    confirm_single_delete = st.checkbox(
                        f"Confermo eliminazione ingrediente: {selected_edit_name}",
                        key="confirm_single_ingredient_delete",
                    )
                    submit_single_delete = st.form_submit_button("🗑️ Elimina ingrediente selezionato")

                if submit_single_delete:
                    if not confirm_single_delete:
                        st.warning("Conferma richiesta per eliminare l'ingrediente selezionato.")
                    else:
                        updated_df = catalog_view.drop(columns=["stato", "residuo_percento"], errors="ignore")
                        updated_df = updated_df[updated_df["nome"] != selected_edit_name].copy()
                        clean = normalize_columns(updated_df)
                        st.session_state["ingredients"] = clean
                        save_ingredients(clean)
                        st.success(f"Ingrediente '{selected_edit_name}' eliminato.")
                        st.rerun()

                with st.expander("Editor", expanded=True):
                    edited = st.data_editor(
                        catalog_view,
                        num_rows="dynamic",
                        use_container_width=True,
                        column_config={
                            "tipo": st.column_config.SelectboxColumn("tipo", options=["olio essenziale", "solvente", "fissativo"]),
                            "costo_ml": st.column_config.NumberColumn("costo/ml (€)", min_value=0.0, step=0.01),
                            "boccetta_ml": st.column_config.NumberColumn("Dimensione boccetta (ml)", min_value=0.0, step=1.0),
                            "giacenza_ml": st.column_config.NumberColumn("Giacenza attuale (ml)", min_value=0.0, step=0.1),
                            "nota_olfattiva": st.column_config.SelectboxColumn("Nota olfattiva", options=NOTE_OPTIONS),
                            "famiglia_olfattiva": st.column_config.SelectboxColumn("Famiglia olfattiva", options=OLFAMILY_OPTIONS),
                            "inci": st.column_config.TextColumn("INCI"),
                            "cas_number": st.column_config.TextColumn("CAS"),
                            "allergene_ue": st.column_config.CheckboxColumn("Allergene UE"),
                            "ifra_categoria": st.column_config.SelectboxColumn("IFRA cat.", options=IFRA_CATEGORY_OPTIONS),
                            "max_ifra_percent": st.column_config.NumberColumn("Max IFRA %", min_value=0.0, step=0.1),
                            "stato": st.column_config.TextColumn("Stato inventario", disabled=True),
                            "residuo_percento": st.column_config.ProgressColumn("Residuo boccetta", min_value=0, max_value=100, format="%d%%"),
                        },
                        key="catalog_editor",
                        disabled=["stato", "residuo_percento"],
                    )
                if st.button("Salva catalogo"):
                    clean = normalize_columns(edited)
                    clean = clean[clean["nome"].astype(str).str.strip() != ""]
                    st.session_state["ingredients"] = clean
                    save_ingredients(clean)
                    st.success("Salvato.")
                    st.rerun()
        section_footer()

    with tab_accords:
        section_header("🧩 Accordi", "Crea e salva accordi riutilizzabili nelle tue fragranze")
        st.subheader("🧩 Accordi")

        if st.button("↻ Aggiorna", key="refresh_accords"):
            st.session_state["accords"] = load_accords(current_user)
            st.session_state["accord_recipe_items"] = []
            st.rerun()

        accordi = list(st.session_state.get("accords", []))
        ingredient_options = sorted(catalog_df["nome"].astype(str).tolist())
        available_accord_names = set(ingredient_options)
        st.session_state["accord_recipe_items"] = [
            item for item in st.session_state.get("accord_recipe_items", []) if item.get("nome") in available_accord_names
        ]

        accord_view = st.radio(
            "Sottosezioni Accordi",
            ["Nuovo accordo", "Accordi salvati", "Modifica accordo"],
            horizontal=True,
            key="accord_view_mode",
        )

        if accord_view == "Nuovo accordo":
            st.markdown("### Nuovo accordo")
            c1, c2, c3 = st.columns(3)
            with c1:
                accord_name = st.text_input("Nome accordo", key="accord_name_input")
                accord_note = st.selectbox("Nota", NOTE_OPTIONS, index=1, key="accord_note_input")
            with c2:
                accord_family = st.selectbox("Famiglia", OLFAMILY_OPTIONS, index=11, key="accord_family_input")
                dilution_pct = st.number_input("Diluizione %", min_value=1.0, max_value=100.0, value=100.0, step=1.0, key="accord_dilution_input")
            with c3:
                accord_desc = st.text_area("Descrizione", height=80, key="accord_desc_input")

            accord_mode = st.radio(
                "Unità di inserimento accordo",
                options=["Parti per mille", "ml", "g"],
                horizontal=True,
                key="accord_mode_radio",
            )

            qty_label = "Parti per mille" if accord_mode == "Parti per mille" else ("ml" if accord_mode == "ml" else "g")
            step_value = 1.0 if accord_mode == "Parti per mille" else 0.1

            st.markdown("#### Cerca e aggiungi ingrediente")
            with st.form("accord_search_form", clear_on_submit=False):
                search_c1, search_c2, search_c3 = st.columns([3, 2, 1])
                with search_c1:
                    search_term_accord = st.text_input("Cerca ingrediente", key="accord_search_ingredient")
                with search_c2:
                    options = ["-- seleziona --"] + [
                        name for name in ingredient_options if not search_term_accord or search_term_accord.lower() in name.lower()
                    ]
                    selected_component = st.selectbox("Risultati", options=options, key="accord_select_ingredient")
                with search_c3:
                    submit_add_from_search = st.form_submit_button("Aggiungi")

            if submit_add_from_search:
                picked_component = selected_component
                if picked_component == "-- seleziona --" and len(options) > 1:
                    picked_component = options[1]
                if picked_component == "-- seleziona --":
                    st.warning("Seleziona un ingrediente da aggiungere.")
                else:
                    already = any(i.get("nome") == picked_component for i in st.session_state["accord_recipe_items"])
                    if already:
                        st.info(f"{picked_component} è già nell'accordo.")
                    else:
                        row = catalog_df[catalog_df["nome"] == picked_component].iloc[0].to_dict()
                        row["formula_input"] = 0.0
                        st.session_state["accord_recipe_items"].append(row)
                        st.toast(f"{picked_component} aggiunto: imposta la quantità qui sotto")

            st.markdown("#### Ingredienti selezionati (imposta quantità)")
            updated_accord_items = []
            for idx, item in enumerate(st.session_state.get("accord_recipe_items", [])):
                c1, c2, c3 = st.columns([3, 2, 1])
                with c1:
                    st.markdown(
                        f"**{item['nome']}** · {item.get('famiglia_olfattiva','Aromatica')} · nota {item.get('nota_olfattiva','cuore')}"
                    )
                with c2:
                    qty = st.number_input(
                        f"{qty_label} ({item['nome']})",
                        min_value=0.0,
                        step=step_value,
                        value=float(item.get("formula_input", 0.0)),
                        key=f"accord_formula_qty_{idx}_{accord_mode}",
                    )
                with c3:
                    remove = st.button("🗑️", key=f"remove_accord_formula_{idx}")
                if not remove:
                    new_item = dict(item)
                    new_item["formula_input"] = qty
                    updated_accord_items.append(new_item)

            if st.button("Svuota accordo", key="clear_accord_formula"):
                st.session_state["accord_recipe_items"] = []
                st.rerun()

            st.session_state["accord_recipe_items"] = updated_accord_items
            accord_recipe = pd.DataFrame(updated_accord_items)
            accord_recipe = accord_recipe[accord_recipe["formula_input"] > 0].copy() if not accord_recipe.empty else accord_recipe

            accord_total_ml = 0.0
            if accord_mode == "Parti per mille":
                total_parts = float(accord_recipe["formula_input"].sum()) if not accord_recipe.empty else 0.0
                m1, m2 = st.columns([1, 1])
                with m1:
                    st.metric("Totale parti‰", f"{total_parts:.2f} / 1000")
                with m2:
                    if total_parts > 1000:
                        st.error("Le parti superano 1000. Riduci i valori.")
                    elif total_parts <= 0:
                        st.warning("Inserisci quantità > 0.")
                    else:
                        st.success("Composizione valida.")
                accord_total_ml = st.number_input("Totale accordo (ml)", min_value=1.0, value=100.0, step=1.0, key="accord_total_ml")
                if not accord_recipe.empty and total_parts > 0:
                    accord_recipe["parti_per_mille"] = accord_recipe["formula_input"]
                    accord_recipe["ml"] = (accord_recipe["parti_per_mille"] / 1000.0) * accord_total_ml
            else:
                accord_total_ml = float(accord_recipe["formula_input"].sum()) if not accord_recipe.empty else 0.0
                m1, m2 = st.columns([1, 1])
                with m1:
                    unit_txt = "ml" if accord_mode == "ml" else "g"
                    st.metric("Totale accordo", f"{accord_total_ml:.2f} {unit_txt}")
                with m2:
                    if accord_total_ml <= 0:
                        st.warning("Inserisci quantità > 0.")
                    else:
                        st.success("Composizione valida.")
                if not accord_recipe.empty and accord_total_ml > 0:
                    accord_recipe["ml"] = accord_recipe["formula_input"]
                    accord_recipe["parti_per_mille"] = (accord_recipe["ml"] / accord_total_ml) * 1000.0

            save_accord_btn = st.button("Salva accordo", key="save_accord_btn")
            if save_accord_btn:
                if not accord_name.strip():
                    st.error("Inserisci il nome dell'accordo.")
                elif accord_recipe.empty or float(accord_recipe["ml"].sum()) <= 0:
                    st.error("Aggiungi almeno un ingrediente con quantità > 0.")
                else:
                    comp_rows = []
                    comp_total_ml = 0.0
                    comp_total_cost = 0.0
                    for _, ing_data in accord_recipe.iterrows():
                        qty_ml = float(ing_data.get("ml", 0.0) or 0.0)
                        if qty_ml <= 0:
                            continue
                        ing_cost_ml = float(ing_data.get("costo_ml", 0.0) or 0.0)
                        comp_total_ml += qty_ml
                        comp_total_cost += qty_ml * ing_cost_ml
                        comp_rows.append(
                            {
                                "nome": str(ing_data.get("nome", "")).strip(),
                                "ml": qty_ml,
                                "inci": str(ing_data.get("inci", "")).strip(),
                                "cas_number": str(ing_data.get("cas_number", "")).strip(),
                                "allergene_ue": bool(ing_data.get("allergene_ue", False)),
                                "ifra_categoria": str(ing_data.get("ifra_categoria", "N/D") or "N/D"),
                                "max_ifra_percent": float(ing_data.get("max_ifra_percent", 0.0) or 0.0),
                            }
                        )

                    if comp_total_ml <= 0:
                        st.error("Inserisci quantità > 0 per almeno un ingrediente.")
                    else:
                        for row in comp_rows:
                            row["percentuale"] = (row["ml"] / comp_total_ml) * 100.0
                        concentrate_cost_ml = comp_total_cost / comp_total_ml if comp_total_ml > 0 else 0.0
                        accord_cost_ml = concentrate_cost_ml * (float(dilution_pct) / 100.0)

                        new_accord = {
                            "nome": accord_name.strip(),
                            "nota_olfattiva": accord_note,
                            "famiglia_olfattiva": accord_family,
                            "diluizione_percent": float(dilution_pct),
                            "descrizione": accord_desc.strip(),
                            "costo_ml": float(accord_cost_ml),
                            "ingredienti": comp_rows,
                            "created_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
                        }

                        accordi = [a for a in accordi if a.get("nome", "").strip().lower() != accord_name.strip().lower()]
                        accordi.append(new_accord)
                        st.session_state["accords"] = accordi
                        st.session_state["accord_recipe_items"] = []
                        save_accords(accordi, current_user)
                        st.success("Accordo salvato.")
                        st.rerun()

        if accord_view in {"Accordi salvati", "Modifica accordo"}:
            st.markdown("### Accordi salvati")
            if not accordi:
                st.info("Non hai ancora creato accordi.")
            else:
                accord_rows = []
                for a in accordi:
                    accord_rows.append(
                        {
                            "Nome": a.get("nome", ""),
                            "Nota": a.get("nota_olfattiva", "-"),
                            "Famiglia": a.get("famiglia_olfattiva", "-"),
                            "Diluizione %": float(a.get("diluizione_percent", 100.0)),
                            "Costo/ml": float(a.get("costo_ml", 0.0)),
                            "Componenti": len(a.get("ingredienti", [])),
                        }
                    )
                st.dataframe(pd.DataFrame(accord_rows), use_container_width=True, hide_index=True)

                detail_name = st.selectbox(
                    "Apri dettaglio accordo",
                    options=[a.get("nome", "") for a in accordi],
                    key="detail_accord_name",
                )
                selected_accord = next((a for a in accordi if a.get("nome", "") == detail_name), None)
                if selected_accord:
                    st.caption(
                        f"Nota {selected_accord.get('nota_olfattiva','-')} · Famiglia {selected_accord.get('famiglia_olfattiva','-')} · Diluizione {float(selected_accord.get('diluizione_percent',100.0)):.0f}%"
                    )
                    comp_df = pd.DataFrame(selected_accord.get("ingredienti", []))
                    if not comp_df.empty:
                        comp_df["ml"] = pd.to_numeric(comp_df["ml"] if "ml" in comp_df.columns else 0.0, errors="coerce")
                        comp_df["ml"] = comp_df["ml"].fillna(0.0)
                        if "percentuale" not in comp_df.columns:
                            total_comp_ml = float(comp_df["ml"].sum())
                            comp_df["percentuale"] = (comp_df["ml"] / total_comp_ml * 100.0) if total_comp_ml > 0 else 0.0
                        comp_df["percentuale"] = pd.to_numeric(comp_df.get("percentuale", 0.0), errors="coerce").fillna(0.0)
                        comp_df["parti_per_mille"] = comp_df["percentuale"] * 10.0
                        comp_df["g"] = comp_df["ml"]

                        display_df = comp_df.copy()
                        display_df = display_df.rename(
                            columns={
                                "nome": "Ingrediente",
                                "parti_per_mille": "Parti per 1000",
                                "ml": "ml",
                                "g": "g",
                                "percentuale": "%",
                                "inci": "INCI",
                                "cas_number": "CAS",
                                "ifra_categoria": "IFRA",
                                "max_ifra_percent": "Max IFRA %",
                            }
                        )
                        show_cols = [
                            c for c in ["Ingrediente", "Parti per 1000", "ml", "g", "%", "INCI", "CAS", "IFRA", "Max IFRA %"] if c in display_df.columns
                        ]
                        with st.expander("Composizione accordo", expanded=True):
                            st.dataframe(display_df[show_cols], use_container_width=True, hide_index=True)
                    else:
                        st.info("Questo accordo non contiene componenti salvati.")

                    if accord_view == "Modifica accordo":
                        st.markdown("#### Modifica accordo selezionato")
                        edit_accord_cols = ["nome", "ml", "inci", "cas_number", "ifra_categoria", "max_ifra_percent", "allergene_ue"]
                        editable_comp = comp_df.copy() if not comp_df.empty else pd.DataFrame(columns=edit_accord_cols)
                        for col in edit_accord_cols:
                            if col not in editable_comp.columns:
                                editable_comp[col] = "" if col in {"nome", "inci", "cas_number", "ifra_categoria"} else 0.0
                        editable_comp["ml"] = pd.to_numeric(editable_comp["ml"], errors="coerce").fillna(0.0)
                        editable_comp["max_ifra_percent"] = pd.to_numeric(editable_comp["max_ifra_percent"], errors="coerce").fillna(0.0)
                        editable_comp["allergene_ue"] = editable_comp["allergene_ue"].astype(bool)
    
                        em1, em2, em3 = st.columns(3)
                        with em1:
                            edit_accord_name = st.text_input("Nome accordo (modifica)", value=str(selected_accord.get("nome", "")), key=f"edit_accord_name_{detail_name}")
                            edit_accord_note = st.selectbox(
                                "Nota (modifica)",
                                NOTE_OPTIONS,
                                index=NOTE_OPTIONS.index(str(selected_accord.get("nota_olfattiva", "cuore"))) if str(selected_accord.get("nota_olfattiva", "cuore")) in NOTE_OPTIONS else NOTE_OPTIONS.index("cuore"),
                                key=f"edit_accord_note_{detail_name}",
                            )
                        with em2:
                            edit_accord_family = st.selectbox(
                                "Famiglia (modifica)",
                                OLFAMILY_OPTIONS,
                                index=OLFAMILY_OPTIONS.index(str(selected_accord.get("famiglia_olfattiva", "Aromatica"))) if str(selected_accord.get("famiglia_olfattiva", "Aromatica")) in OLFAMILY_OPTIONS else OLFAMILY_OPTIONS.index("Aromatica"),
                                key=f"edit_accord_family_{detail_name}",
                            )
                            edit_accord_dilution = st.number_input(
                                "Diluizione % (modifica)",
                                min_value=1.0,
                                max_value=100.0,
                                value=float(selected_accord.get("diluizione_percent", 100.0)),
                                step=1.0,
                                key=f"edit_accord_dilution_{detail_name}",
                            )
                        with em3:
                            edit_accord_desc = st.text_area(
                                "Descrizione (modifica)",
                                value=str(selected_accord.get("descrizione", "")),
                                height=90,
                                key=f"edit_accord_desc_{detail_name}",
                            )
    
                        edited_comp_df = st.data_editor(
                            editable_comp[edit_accord_cols],
                            num_rows="dynamic",
                            use_container_width=True,
                            column_config={
                                "nome": st.column_config.TextColumn("Ingrediente"),
                                "ml": st.column_config.NumberColumn("ml", min_value=0.0, step=0.1),
                                "inci": st.column_config.TextColumn("INCI"),
                                "cas_number": st.column_config.TextColumn("CAS"),
                                "ifra_categoria": st.column_config.SelectboxColumn("IFRA", options=IFRA_CATEGORY_OPTIONS),
                                "max_ifra_percent": st.column_config.NumberColumn("Max IFRA %", min_value=0.0, step=0.1),
                                "allergene_ue": st.column_config.CheckboxColumn("Allergene UE"),
                            },
                            key=f"edit_accord_components_{detail_name}",
                        )
    
                        with st.form(f"save_accord_edit_form_{detail_name}", clear_on_submit=False):
                            confirm_edit_accord = st.checkbox("Confermo salvataggio modifiche accordo", key=f"confirm_edit_accord_{detail_name}")
                            submit_edit_accord = st.form_submit_button("💾 Salva modifiche accordo")
    
                        if submit_edit_accord:
                            if not confirm_edit_accord:
                                st.warning("Conferma richiesta per salvare le modifiche dell'accordo.")
                            elif not edit_accord_name.strip():
                                st.error("Il nome accordo non può essere vuoto.")
                            else:
                                existing_names = {a.get("nome", "").strip().lower() for a in accordi if a.get("nome", "") != selected_accord.get("nome", "")}
                                if edit_accord_name.strip().lower() in existing_names:
                                    st.error("Esiste già un altro accordo con questo nome.")
                                else:
                                    work_df = edited_comp_df.copy()
                                    work_df["nome"] = work_df["nome"].astype(str).str.strip()
                                    work_df["ml"] = pd.to_numeric(work_df["ml"], errors="coerce").fillna(0.0)
                                    work_df = work_df[(work_df["nome"] != "") & (work_df["ml"] > 0)].copy()
                                    if work_df.empty:
                                        st.error("Inserisci almeno un componente con quantità > 0.")
                                    else:
                                        total_ml = float(work_df["ml"].sum())
                                        work_df["percentuale"] = (work_df["ml"] / total_ml) * 100.0
    
                                        catalog_cost = catalog_df[["nome", "costo_ml"]].copy() if not catalog_df.empty else pd.DataFrame(columns=["nome", "costo_ml"])
                                        catalog_cost["nome"] = catalog_cost["nome"].astype(str).str.strip()
                                        cost_map = {r["nome"]: float(r["costo_ml"]) for _, r in catalog_cost.iterrows() if str(r["nome"]).strip() != ""}
                                        total_cost = 0.0
                                        comp_rows = []
                                        for _, crow in work_df.iterrows():
                                            c_name = str(crow.get("nome", "")).strip()
                                            c_ml = float(crow.get("ml", 0.0))
                                            c_cost_ml = float(cost_map.get(c_name, 0.0))
                                            total_cost += c_ml * c_cost_ml
                                            comp_rows.append(
                                                {
                                                    "nome": c_name,
                                                    "ml": c_ml,
                                                    "percentuale": float(crow.get("percentuale", 0.0)),
                                                    "inci": str(crow.get("inci", "")).strip(),
                                                    "cas_number": str(crow.get("cas_number", "")).strip(),
                                                    "allergene_ue": bool(crow.get("allergene_ue", False)),
                                                    "ifra_categoria": str(crow.get("ifra_categoria", "N/D") or "N/D"),
                                                    "max_ifra_percent": float(crow.get("max_ifra_percent", 0.0) or 0.0),
                                                }
                                            )
    
                                        concentrate_cost_ml = total_cost / total_ml if total_ml > 0 else 0.0
                                        updated_accord = {
                                            **selected_accord,
                                            "nome": edit_accord_name.strip(),
                                            "nota_olfattiva": edit_accord_note,
                                            "famiglia_olfattiva": edit_accord_family,
                                            "diluizione_percent": float(edit_accord_dilution),
                                            "descrizione": edit_accord_desc.strip(),
                                            "costo_ml": float(concentrate_cost_ml * (float(edit_accord_dilution) / 100.0)),
                                            "ingredienti": comp_rows,
                                        }
    
                                        updated_accordi = []
                                        for item in accordi:
                                            if item.get("nome", "") == selected_accord.get("nome", ""):
                                                updated_accordi.append(updated_accord)
                                            else:
                                                updated_accordi.append(item)
                                        st.session_state["accords"] = updated_accordi
                                        save_accords(updated_accordi, current_user)
                                        st.success("Accordo aggiornato con successo.")
                                        st.rerun()
                    if accord_view == "Accordi salvati":
                        with st.form("delete_accord_form", clear_on_submit=False):
                            remove_name = st.selectbox(
                                "Elimina accordo",
                                options=[a.get("nome", "") for a in accordi],
                                key="delete_accord_name",
                            )
                            confirm_delete_accord = st.checkbox("Confermo eliminazione accordo", key="confirm_delete_accord")
                            delete_accord_submit = st.form_submit_button("🗑️ Elimina accordo")

                        if delete_accord_submit:
                            if not confirm_delete_accord:
                                st.warning("Conferma l'eliminazione per procedere.")
                            else:
                                updated = [a for a in accordi if a.get("nome", "") != remove_name]
                                st.session_state["accords"] = updated
                                save_accords(updated, current_user)
                                st.success("Accordo eliminato.")
                                st.rerun()
        section_footer()

    with tab_create:
        section_header("🎯 Crea Profumo", "Componi formula, controlla bilanciamento e genera report")
        st.subheader("🎯 Creazione fragranza")
        accord_catalog_df = accords_to_ingredient_df(st.session_state.get("accords", []))
        ingredients = pd.concat([catalog_df.copy(), accord_catalog_df], ignore_index=True)
        ingredients = ingredients.drop_duplicates(subset=["nome"], keep="last")
        if ingredients.empty:
            st.info("Importa prima almeno un ingrediente nella sezione Ingredienti.")
        else:
            mode = st.radio(
                "Unità di inserimento formula",
                options=["Parti per mille", "ml", "g"],
                horizontal=True,
            )

            available_names = set(ingredients["nome"].tolist())
            st.session_state["recipe_items"] = [
                item for item in st.session_state.get("recipe_items", []) if item.get("nome") in available_names
            ]

            st.markdown("### Cerca ingrediente")
            with st.form("create_search_form", clear_on_submit=False):
                cflt1, cflt2, cflt3, cflt4 = st.columns([2, 1, 1, 1])
                with cflt1:
                    search_term = st.text_input("Cerca ingrediente", key="create_search_ingredient")
                with cflt2:
                    fam_filter_create = st.selectbox("Famiglia", ["Tutte"] + sorted(ingredients["famiglia_olfattiva"].dropna().unique().tolist()), key="create_family_filter")
                with cflt3:
                    note_filter_create = st.selectbox("Nota", ["Tutte"] + sorted(ingredients["nota_olfattiva"].dropna().unique().tolist()), key="create_note_filter")
                with cflt4:
                    submit_search_add = st.form_submit_button("Aggiungi ricerca")

            filtered = ingredients.copy()
            if search_term:
                filtered = filtered[filtered["nome"].str.contains(search_term, case=False, na=False)]
            if fam_filter_create != "Tutte":
                filtered = filtered[filtered["famiglia_olfattiva"] == fam_filter_create]
            if note_filter_create != "Tutte":
                filtered = filtered[filtered["nota_olfattiva"] == note_filter_create]

            if submit_search_add:
                if filtered.empty:
                    st.warning("Nessun ingrediente trovato con questi filtri.")
                else:
                    first_match = filtered.iloc[0]["nome"]
                    already = any(i.get("nome") == first_match for i in st.session_state["recipe_items"])
                    if already:
                        st.info(f"{first_match} è già in formula.")
                    else:
                        row = ingredients[ingredients["nome"] == first_match].iloc[0].to_dict()
                        row["formula_input"] = 0.0
                        st.session_state["recipe_items"].append(row)
                        st.toast(f"{first_match} aggiunto: imposta la quantità qui sotto")

            options = filtered["nome"].tolist()
            sel_c1, sel_c2 = st.columns([3,1])
            with sel_c1:
                selected_to_add = st.selectbox(
                    "Seleziona ingrediente",
                    options=["-- seleziona --"] + options,
                    key="create_select_ingredient",
                )
            with sel_c2:
                add_selected_btn = st.button("Aggiungi", key="create_add_selected_btn")
            if add_selected_btn and selected_to_add != "-- seleziona --":
                already = any(i.get("nome") == selected_to_add for i in st.session_state["recipe_items"])
                if not already:
                    row = ingredients[ingredients["nome"] == selected_to_add].iloc[0].to_dict()
                    row["formula_input"] = 0.0
                    st.session_state["recipe_items"].append(row)
                    st.toast(f"{selected_to_add} aggiunto")

            st.markdown("### Ingredienti selezionati")
            qty_label = "Parti per mille" if mode == "Parti per mille" else ("ml" if mode == "ml" else "g")
            step_value = 1.0 if mode == "Parti per mille" else 0.1
            updated_items = []
            for idx, item in enumerate(st.session_state.get("recipe_items", [])):
                c1, c2, c3 = st.columns([3, 2, 1])
                with c1:
                    st.markdown(
                        f"**{item['nome']}** · {item.get('famiglia_olfattiva','Aromatica')} · nota {item.get('nota_olfattiva','cuore')}"
                    )
                with c2:
                    qty = st.number_input(
                        f"{qty_label} ({item['nome']})",
                        min_value=0.0,
                        step=step_value,
                        value=float(item.get("formula_input", 0.0)),
                        key=f"formula_qty_{idx}_{mode}",
                    )
                with c3:
                    remove = st.button("🗑️", key=f"remove_formula_{idx}")
                if not remove:
                    new_item = dict(item)
                    new_item["formula_input"] = qty
                    updated_items.append(new_item)

            if st.button("Svuota formula", key="clear_formula"):
                st.session_state["recipe_items"] = []
                st.rerun()

            st.session_state["recipe_items"] = updated_items
            recipe = pd.DataFrame(updated_items)
            recipe = recipe[recipe["formula_input"] > 0].copy() if not recipe.empty else recipe

            if mode == "Parti per mille":
                total_parts = float(recipe["formula_input"].sum()) if not recipe.empty else 0.0
                c1, c2 = st.columns([1, 1])
                with c1:
                    st.metric("Totale parti‰", f"{total_parts:.2f} / 1000")
                with c2:
                    if total_parts > 1000:
                        st.error("Le parti superano 1000. Riduci i valori.")
                    elif total_parts == 0:
                        st.warning("Inserisci quantità > 0.")
                    else:
                        st.success("Composizione valida.")

                final_ml = st.number_input(
                    "Totale ml",
                    min_value=1.0,
                    value=100.0,
                    step=1.0,
                )
                if not recipe.empty and total_parts > 0:
                    recipe["parti_per_mille"] = recipe["formula_input"]
                    recipe["ml"] = (recipe["parti_per_mille"] / 1000.0) * final_ml
            else:
                final_ml = float(recipe["formula_input"].sum()) if not recipe.empty else 0.0
                c1, c2 = st.columns([1, 1])
                with c1:
                    unit_txt = "ml" if mode == "ml" else "g"
                    st.metric("Totale formula", f"{final_ml:.2f} {unit_txt}")
                with c2:
                    if final_ml <= 0:
                        st.warning("Inserisci quantità > 0.")
                    else:
                        st.success("Composizione valida.")
                if not recipe.empty and final_ml > 0:
                    recipe["ml"] = recipe["formula_input"]
                    recipe["parti_per_mille"] = (recipe["ml"] / final_ml) * 1000.0

            if not recipe.empty and final_ml > 0:
                recipe["drops"] = recipe["ml"] / DROP_ML
                recipe["costo_totale_eur"] = recipe["ml"] * recipe["costo_ml"]

                pie_fig = create_pie_figure(recipe, mode if mode in ["Parti per mille", "ml"] else "ml")
                st.plotly_chart(pie_fig, use_container_width=True, key="create_pie_chart")

                st.markdown("### Riepilogo")
                recipe["giacenza_prima_ml"] = recipe["giacenza_ml"]
                recipe["giacenza_dopo_ml"] = (recipe["giacenza_ml"] - recipe["ml"]).clip(lower=0)

                m1, m2, m3 = st.columns(3)
                m1.metric("Ingredienti", str(len(recipe)))
                unit_txt = "ml" if mode != "g" else "g"
                m2.metric("Totale", f"{final_ml:.2f} {unit_txt}")
                m3.metric("Costo", f"€ {recipe['costo_totale_eur'].sum():.2f}")

                with st.expander("Dettaglio", expanded=False):
                    st.dataframe(
                        recipe[
                            [
                                "nome",
                                "tipo",
                                "nota_olfattiva",
                                "famiglia_olfattiva",
                                "parti_per_mille",
                                "ml",
                                "drops",
                                "costo_totale_eur",
                                "giacenza_prima_ml",
                                "giacenza_dopo_ml",
                            ]
                        ],
                        use_container_width=True,
                    )

                note_bar_fig = create_note_bar_figure(recipe)
                family_bar_fig = create_family_bar_figure(recipe)
                st.plotly_chart(note_bar_fig, use_container_width=True, key="create_note_bar_chart")
                st.plotly_chart(
                    family_bar_fig, use_container_width=True, key="create_family_bar_chart"
                )

                fragrance_name = st.text_input(
                    "Nome fragranza",
                    value=f"Fragranza {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                    key="fragrance_name_input",
                )

                if st.button("Salva"):
                    rows = recipe.copy()
                    if "componenti_accordo" not in rows.columns:
                        rows["componenti_accordo"] = [[] for _ in range(len(rows))]
                    if "diluizione_percent" not in rows.columns:
                        rows["diluizione_percent"] = 100.0
                    rows = rows[
                        [
                            "nome",
                            "tipo",
                            "nota_olfattiva",
                            "famiglia_olfattiva",
                            "inci",
                            "cas_number",
                            "allergene_ue",
                            "ifra_categoria",
                            "max_ifra_percent",
                            "parti_per_mille",
                            "ml",
                            "drops",
                            "costo_totale_eur",
                            "componenti_accordo",
                            "diluizione_percent",
                        ]
                    ].copy()
                    payload = {
                        "nome_fragranza": fragrance_name.strip() or "Senza nome",
                        "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
                        "modalita_formula": mode,
                        "totale_ml": float(final_ml),
                        "costo_totale_eur": float(recipe["costo_totale_eur"].sum()),
                        "ingredienti": rows.to_dict(orient="records"),
                    }
                    st.session_state["fragrances"].append(payload)
                    save_fragrances(st.session_state["fragrances"])
                    st.session_state["saved_fragrance_index"] = len(st.session_state["fragrances"]) - 1

                    updated_catalog = deduct_inventory(st.session_state["ingredients"], recipe)
                    st.session_state["ingredients"] = updated_catalog
                    save_ingredients(updated_catalog)
                    st.success("Fragranza salvata.")
                    st.rerun()

                export_unit = st.selectbox(
                    "Unità report",
                    options=["Entrambe", "Parti per mille", "ml", "g"],
                    index=0,
                )

                if st.button("Esporta PDF", type="primary"):
                    pie_png = note_png = family_png = None
                    try:
                        pie_png = pie_fig.to_image(format="png", width=1000, height=650)
                        note_png = note_bar_fig.to_image(format="png", width=1000, height=500)
                        family_png = family_bar_fig.to_image(format="png", width=1000, height=500)
                    except Exception:
                        st.info("Il report verrà generato con i dati principali disponibili.")
                    pdf_bytes = build_pdf_report(
                        recipe,
                        final_ml,
                        pie_png,
                        note_png,
                        family_png,
                        export_unit,
                        created_by=st.session_state.get("auth_user", ""),
                        compliance_payload=st.session_state.get("last_compliance_payload"),
                    )
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"fragranza_{timestamp}.pdf"
                    save_report_binary(filename, pdf_bytes)
                    st.success(f"PDF salvato: {filename}")
                    st.download_button(
                        label="Scarica PDF",
                        data=pdf_bytes,
                        file_name=filename,
                        mime="application/pdf",
                    )
        section_footer()

    with tab_fragrances:
        section_header("📚 Le mie fragranze", "Elenco ordinato e dettaglio in due viste semplici")
        st.subheader("📚 Le mie fragranze")
        if st.button("↻ Aggiorna", key="refresh_fragrances"):
            st.session_state["fragrances"] = load_fragrances(current_user)
            st.rerun()

        fragrances = st.session_state.get("fragrances", [])
        if not fragrances:
            st.info("Non hai ancora salvato fragranze.")
        else:
            view_mode = st.radio("Vista", ["Elenco", "Dettaglio"], horizontal=True, key="fragrance_view_mode")
            options = [f"{item.get('nome_fragranza', 'Fragranza')}" for item in fragrances]

            if view_mode == "Elenco":
                list_rows = []
                for idx, item in enumerate(fragrances):
                    list_rows.append({
                        "#": idx + 1,
                        "Nome": item.get("nome_fragranza", "Fragranza"),
                        "Modalità": item.get("modalita_formula", "Parti per mille"),
                        "Totale": f"{float(item.get('totale_ml', 0.0)):.2f} ml",
                        "Costo": f"€ {float(item.get('costo_totale_eur', 0.0)):.2f}",
                    })
                st.dataframe(pd.DataFrame(list_rows), use_container_width=True, hide_index=True)
            else:
                selected_label = st.selectbox("Seleziona fragranza", options=options, key="saved_fragrance_selector")
                selected_idx = options.index(selected_label)
                selected = fragrances[selected_idx]
                selected_mode = selected.get("modalita_formula", "Parti per mille")
                selected_df = pd.DataFrame(selected.get("ingredienti", []))

                if not selected_df.empty:
                    if "nota_olfattiva" not in selected_df.columns:
                        selected_df["nota_olfattiva"] = "cuore"
                    if "famiglia_olfattiva" not in selected_df.columns:
                        selected_df["famiglia_olfattiva"] = "Aromatica"
                    if "parti_per_mille" not in selected_df.columns and "ml" in selected_df.columns:
                        total_ml_saved = float(selected.get("totale_ml", 0.0))
                        if total_ml_saved > 0:
                            selected_df["parti_per_mille"] = (selected_df["ml"] / total_ml_saved) * 1000.0
                        else:
                            selected_df["parti_per_mille"] = 0.0

                    k1, k2, k3 = st.columns(3)
                    k1.metric("Modalità", selected_mode)
                    k2.metric("Totale", f"{float(selected.get('totale_ml', 0.0)):.2f} ml")
                    k3.metric("Costo", f"€ {float(selected.get('costo_totale_eur', 0.0)):.2f}")

                    analysis_fig = create_pie_figure(selected_df, selected_mode if selected_mode in ["Parti per mille", "ml"] else "ml")
                    analysis_note_fig = create_note_bar_figure(selected_df)
                    analysis_family_fig = create_family_bar_figure(selected_df)
                    selected_chart_key = f"saved_{selected_idx}"
                    st.plotly_chart(analysis_fig, use_container_width=True, key=f"analysis_pie_chart_{selected_chart_key}")
                    st.plotly_chart(analysis_note_fig, use_container_width=True, key=f"analysis_note_chart_{selected_chart_key}")
                    st.plotly_chart(analysis_family_fig, use_container_width=True, key=f"analysis_family_chart_{selected_chart_key}")

                    with st.expander("Dettaglio", expanded=False):
                        st.dataframe(selected_df, use_container_width=True)

                    action_c1, action_c2 = st.columns([2, 1])
                    with action_c1:
                        export_saved_unit = st.selectbox(
                            "Unità export",
                            options=["Entrambe", "Parti per mille", "ml", "g"],
                            index=0,
                            key="saved_fragrance_export_unit",
                        )
                        if st.button("Esporta in report"):
                            pie_png = note_png = family_png = None
                            try:
                                pie_png = analysis_fig.to_image(format="png", width=1000, height=650)
                                note_png = analysis_note_fig.to_image(format="png", width=1000, height=500)
                                family_png = analysis_family_fig.to_image(format="png", width=1000, height=500)
                            except Exception:
                                st.info("Il report verrà generato con i dati principali disponibili.")
                            pdf_bytes = build_pdf_report(
                                selected_df,
                                float(selected.get("totale_ml", 0.0)),
                                pie_png,
                                note_png,
                                family_png,
                                export_saved_unit,
                                created_by=st.session_state.get("auth_user", ""),
                                compliance_payload=st.session_state.get("last_compliance_payload"),
                            )
                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = f"fragranza_salvata_{timestamp}.pdf"
                            save_report_binary(filename, pdf_bytes)
                            st.success(f"Report creato: {filename}")
                            st.download_button(
                                "Scarica PDF",
                                data=pdf_bytes,
                                file_name=filename,
                                mime="application/pdf",
                                key="download_saved_selected_pdf",
                            )
                    with action_c2:
                        with st.form(f"delete_selected_fragrance_form_{selected_idx}", clear_on_submit=False):
                            confirm_delete_selected_fragrance = st.checkbox(
                                "Confermo eliminazione fragranza", key=f"confirm_delete_selected_fragrance_{selected_idx}"
                            )
                            submit_delete_selected_fragrance = st.form_submit_button("Elimina")

                        if submit_delete_selected_fragrance:
                            if not confirm_delete_selected_fragrance:
                                st.warning("Conferma richiesta per eliminare la fragranza.")
                            else:
                                deleted_df = pd.DataFrame(selected.get("ingredienti", []))
                                if not deleted_df.empty and "ml" in deleted_df.columns:
                                    restored_catalog = restore_inventory(normalize_columns(st.session_state["ingredients"]), deleted_df)
                                    st.session_state["ingredients"] = restored_catalog
                                    save_ingredients(restored_catalog)
                                st.session_state["fragrances"].pop(selected_idx)
                                save_fragrances(st.session_state["fragrances"])
                                st.success("Fragranza eliminata e inventario ripristinato.")
                                st.rerun()
        section_footer()

    with tab_favorites:
        section_header("⭐ Elenco profumi preferiti", "Raccolta personale con valutazioni e stagionalità")
        st.subheader("⭐ Elenco profumi preferiti")

        with st.form("add_favorite_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                fav_name = st.text_input("Nome profumo")
                fav_producer = st.text_input("Produttore")
                fav_rating = st.slider("Valutazione generale", 0, 5, 3)
            with c2:
                fav_sillage = st.slider("Scia", 0, 5, 3)
                fav_diffusion = st.slider("Diffusione", 0, 5, 3)
                fav_seasons = st.multiselect("Stagionalità (0-4)", ["Primavera", "Estate", "Autunno", "Inverno"])
            add_fav = st.form_submit_button("Aggiungi preferito")
        if add_fav:
            if not fav_name.strip() or not fav_producer.strip():
                st.error("Inserisci nome profumo e produttore.")
            else:
                row = {
                    "nome_profumo": fav_name.strip(),
                    "produttore": fav_producer.strip(),
                    "valutazione_generale": int(fav_rating),
                    "scia": int(fav_sillage),
                    "diffusione": int(fav_diffusion),
                    "stagionalita": fav_seasons,
                    "created_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
                }
                vault_data = st.session_state.get("vault_data", _vault_default())
                fav_list = list(vault_data.get("favorites", []))
                fav_list.append(row)
                vault_data["favorites"] = fav_list
                st.session_state["vault_data"] = vault_data
                passphrase = st.session_state.get("vault_passphrase", "")
                if passphrase:
                    save_encrypted_vault(vault_data, passphrase, current_username())
                st.success("Preferito aggiunto.")
                st.rerun()

        favorites = st.session_state.get("vault_data", _vault_default()).get("favorites", [])
        if not favorites:
            st.info("Nessun preferito salvato.")
        else:
            for idx, item in enumerate(reversed(favorites)):
                real_idx = len(favorites) - 1 - idx
                name = html.escape(str(item.get("nome_profumo", "-")))
                producer = html.escape(str(item.get("produttore", "-")))
                rating = max(0, min(5, int(item.get("valutazione_generale", 0))))
                stars = "★" * rating + "☆" * (5 - rating)
                sillage = max(0, min(5, int(item.get("scia", 0))))
                trail = "●" * sillage + "○" * (5 - sillage)
                diffusion_score = max(0, min(5, int(item.get("diffusione", 0))))
                diffusion = "●" * diffusion_score + "○" * (5 - diffusion_score)
                seasons = ", ".join(item.get("stagionalita", [])) or "N/D"
                rc1, rc2 = st.columns([10, 1])
                with rc1:
                    st.markdown(
                        f"""
                        <div class='fav-row'>
                          <div class='fav-main'>
                            <b>{name}</b> · {producer}<br/>
                            <span style='color:#4f46e5'>Generale: {stars}</span> · 
                            <span style='color:#047857'>Scia: {trail}</span> · 
                            <span style='color:#9a3412'>Diffusione: {diffusion}</span> · 
                            <span style='color:#1d4ed8'>Stagioni: {html.escape(seasons)}</span>
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with rc2:
                    pending_idx = st.session_state.get("pending_fav_delete_idx", None)
                    if pending_idx == real_idx:
                        cdel1, cdel2 = st.columns(2)
                        with cdel1:
                            if st.button("✅", key=f"confirm_remove_fav_btn_{real_idx}"):
                                vault_data = st.session_state.get("vault_data", _vault_default())
                                fav_list = list(vault_data.get("favorites", []))
                                if 0 <= real_idx < len(fav_list):
                                    fav_list.pop(real_idx)
                                    vault_data["favorites"] = fav_list
                                    st.session_state["vault_data"] = vault_data
                                    passphrase = st.session_state.get("vault_passphrase", "")
                                    if passphrase:
                                        save_encrypted_vault(vault_data, passphrase, current_username())
                                st.session_state["pending_fav_delete_idx"] = None
                                st.rerun()
                        with cdel2:
                            if st.button("❌", key=f"cancel_remove_fav_btn_{real_idx}"):
                                st.session_state["pending_fav_delete_idx"] = None
                                st.rerun()
                    else:
                        if st.button("🗑️", key=f"remove_fav_btn_{real_idx}"):
                            st.session_state["pending_fav_delete_idx"] = real_idx
                            st.rerun()
        section_footer()

    with tab_archive:
        section_header("🧾 Report PDF", "Generazione e archivio in una vista più lineare")
        st.subheader("Report PDF")
        archive_view = st.radio("Vista", ["Genera da fragranza", "Archivio PDF"], horizontal=True, key="report_view_mode")

        fragrances = st.session_state.get("fragrances", [])
        if archive_view == "Genera da fragranza":
            if fragrances:
                rep_options = [f"{item.get('nome_fragranza', 'Fragranza')}" for item in fragrances]
                rep_selected_label = st.selectbox(
                    "Seleziona fragranza",
                    options=rep_options,
                    index=len(rep_options) - 1,
                    key="archive_saved_selector",
                )
                rep_selected = fragrances[rep_options.index(rep_selected_label)]
                rep_df = pd.DataFrame(rep_selected.get("ingredienti", []))
                if not rep_df.empty:
                    if "nota_olfattiva" not in rep_df.columns:
                        rep_df["nota_olfattiva"] = "cuore"
                    if "famiglia_olfattiva" not in rep_df.columns:
                        rep_df["famiglia_olfattiva"] = "Aromatica"
                    if "parti_per_mille" not in rep_df.columns and "ml" in rep_df.columns:
                        rep_total = float(rep_selected.get("totale_ml", 0.0))
                        rep_df["parti_per_mille"] = (rep_df["ml"] / rep_total * 1000.0) if rep_total > 0 else 0.0

                    archive_mode = rep_selected.get("modalita_formula", "Parti per mille")
                    archive_key = rep_options.index(rep_selected_label)
                    rep_pie = create_pie_figure(rep_df, archive_mode if archive_mode in ["Parti per mille", "ml"] else "ml")
                    rep_note = create_note_bar_figure(rep_df)
                    rep_family = create_family_bar_figure(rep_df)
                    st.plotly_chart(rep_pie, use_container_width=True, key=f"archive_pie_chart_{archive_key}")
                    st.plotly_chart(rep_note, use_container_width=True, key=f"archive_note_chart_{archive_key}")
                    st.plotly_chart(rep_family, use_container_width=True, key=f"archive_family_chart_{archive_key}")

                    export_unit = st.selectbox(
                        "Unità report",
                        options=["Entrambe", "Parti per mille", "ml", "g"],
                        index=0,
                        key="archive_export_unit",
                    )
                    if st.button("Genera PDF", key="archive_generate_pdf"):
                        pie_png = note_png = family_png = None
                        try:
                            pie_png = rep_pie.to_image(format="png", width=1000, height=650)
                            note_png = rep_note.to_image(format="png", width=1000, height=500)
                            family_png = rep_family.to_image(format="png", width=1000, height=500)
                        except Exception:
                            st.info("Il report verrà generato con i dati principali disponibili.")
                        pdf_bytes = build_pdf_report(
                            rep_df,
                            float(rep_selected.get("totale_ml", 0.0)),
                            pie_png,
                            note_png,
                            family_png,
                            export_unit,
                            created_by=st.session_state.get("auth_user", ""),
                            compliance_payload=st.session_state.get("last_compliance_payload"),
                        )
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        filename = f"report_archivio_{timestamp}.pdf"
                        save_report_binary(filename, pdf_bytes)
                        st.success(f"Report creato: {filename}")
                        st.download_button(
                            "Scarica PDF",
                            data=pdf_bytes,
                            file_name=filename,
                            mime="application/pdf",
                            key=f"download_archive_pdf_{timestamp}",
                        )
            else:
                st.info("Non hai fragranze salvate da cui generare report.")
        else:
            pdfs = reports_cache
            if not pdfs:
                st.info("Nessun report disponibile.")
            else:
                selected_pdf_name = st.selectbox(
                    "Seleziona file",
                    options=[p["name"] for p in pdfs],
                    key="pdf_archive_selector",
                )
                st.download_button(
                    "Apri / Scarica",
                    data=load_report_binary(selected_pdf_name),
                    file_name=selected_pdf_name,
                    mime="application/pdf",
                    key=f"download_{selected_pdf_name}",
                )
                with st.form("delete_selected_report_form", clear_on_submit=False):
                    confirm_delete_report = st.checkbox("Confermo eliminazione report", key="confirm_delete_report")
                    submit_delete_report = st.form_submit_button("Elimina report")

                if submit_delete_report:
                    if not confirm_delete_report:
                        st.warning("Conferma richiesta per eliminare il report.")
                    else:
                        delete_report(selected_pdf_name)
                        st.success("Report eliminato.")
                        st.info("Inventario invariato: la creazione/eliminazione report non modifica più le scorte.")
                        st.rerun()
        section_footer()


    with tab_normative:
        section_header("📜 Normative", "Checklist e verifiche di conformità formula")
        st.subheader("📜 Normative")
        st.markdown("### Controlli attivi")
        st.caption("Disattiva un controllo se non vuoi che venga applicato in questa verifica.")

        st.markdown("#### Cosa significano")
        st.markdown(
            """
            - **SDS (Scheda di Sicurezza)**: documento tecnico con rischi, manipolazione e stoccaggio della materia prima.
            - **IFRA**: indica i limiti d'uso raccomandati delle sostanze in base alla categoria del prodotto.
            - **Allergeni UE**: sostanze che, oltre soglia, vanno dichiarate in etichetta secondo normativa cosmetica UE.
            - **PIF / CPSR**: dossier informativo prodotto e valutazione sicurezza necessari per commercializzare un cosmetico.
            """
        )

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            apply_sds = st.checkbox("SDS", value=True)
        with c2:
            apply_ifra = st.checkbox("IFRA", value=True)
        with c3:
            apply_allergens = st.checkbox("Allergeni UE", value=True)
        with c4:
            apply_pif_cpsr = st.checkbox("PIF/CPSR", value=True)

        checklist_score = sum([apply_sds, apply_ifra, apply_allergens, apply_pif_cpsr])
        st.progress(checklist_score / 4.0)

        if not apply_sds:
            st.info("Controllo SDS disattivato: non viene considerato in questa verifica.")
        if not apply_pif_cpsr:
            st.info("Controllo PIF/CPSR disattivato: non viene considerato in questa verifica.")

        saved = st.session_state.get("fragrances", [])
        if saved:
            labels = [f"{x.get('nome_fragranza','Senza nome')} - {x.get('data','')}" for x in saved]
            picked = st.selectbox("Formula da verificare", options=labels, key="normative_formula_selector")
            f = saved[labels.index(picked)]
            fdf = pd.DataFrame(f.get("ingredienti", []))
            if not fdf.empty:
                for col in ["inci", "cas_number", "allergene_ue", "ifra_categoria", "max_ifra_percent"]:
                    if col not in fdf.columns:
                        fdf[col] = "" if col in {"inci", "cas_number", "ifra_categoria"} else 0.0
                if apply_ifra or apply_allergens:
                    check_df, allergeni = build_regulatory_check(fdf)
                else:
                    check_df, allergeni = pd.DataFrame(), []

                if apply_ifra:
                    if not check_df.empty:
                        st.markdown("### Verifica IFRA")
                        st.dataframe(check_df, use_container_width=True, hide_index=True)
                        if (check_df["conformita_ifra"] == "SUPERA").any():
                            st.error("Alcuni ingredienti superano il limite IFRA impostato.")
                        else:
                            st.success("Verifica IFRA: OK")
                else:
                    st.info("Verifica IFRA disattivata.")

                if apply_allergens:
                    st.markdown("### Allergeni UE")
                    if allergeni:
                        st.write(", ".join(sorted(set(allergeni))))
                    else:
                        st.info("Nessun allergene UE marcato in formula.")
                else:
                    st.info("Controllo allergeni UE disattivato.")
        else:
            st.info("Salva almeno una fragranza per la verifica normativa.")
        section_footer()


    with tab_settings:
        section_header("⚙️ Impostazioni", "Profilo, sicurezza e strumenti di manutenzione")
        st.subheader("⚙️ Impostazioni")
        settings_view = st.radio(
            "Area impostazioni",
            ["Azienda", "Sicurezza", "Commerciale", "Backup", "Account"],
            horizontal=True,
            key="settings_view_mode",
        )

        if settings_view == "Azienda":
            st.markdown("### Profilo azienda")
            company = load_company_profile()
            with st.form("company_profile_form"):
                company_name = st.text_input("Ragione sociale", value=company.get("company_name", ""))
                vat_number = st.text_input("P.IVA", value=company.get("vat_number", ""))
                contact_email = st.text_input("Email contatto", value=company.get("contact_email", ""))
                address = st.text_input("Indirizzo", value=company.get("address", ""))
                save_company_btn = st.form_submit_button("Salva profilo azienda")
            if save_company_btn:
                save_company_profile({
                    "company_name": company_name.strip(),
                    "vat_number": vat_number.strip(),
                    "contact_email": contact_email.strip(),
                    "address": address.strip(),
                })
                st.success("Profilo azienda aggiornato.")

        elif settings_view == "Sicurezza":
            st.markdown("### Sicurezza")
            users = load_users()
            current_user = st.session_state.get("auth_user", "")
            with st.form("change_password_form"):
                old_pwd = st.text_input("Password attuale", type="password")
                new_pwd = st.text_input("Nuova password", type="password")
                confirm_pwd = st.text_input("Conferma nuova password", type="password")
                pwd_submit = st.form_submit_button("Aggiorna password")
            if pwd_submit:
                user_idx = next((i for i, u in enumerate(users) if u.get("username") == current_user), None)
                if user_idx is None:
                    st.error("Utente non trovato.")
                elif not verify_password(old_pwd, users[user_idx].get("password_hash", "")):
                    st.error("Password attuale non valida.")
                elif new_pwd != confirm_pwd:
                    st.warning("La conferma password non coincide.")
                else:
                    strong, msg = is_strong_password(new_pwd)
                    if not strong:
                        st.warning(msg)
                    else:
                        users[user_idx]["password_hash"] = hash_password(new_pwd)
                        save_users(users)
                        st.success("Password aggiornata.")

        elif settings_view == "Commerciale":
            st.markdown("### Pronti alla commercializzazione")
            go_live_items = {
                "Etichetta con allergeni UE verificata": st.checkbox("Etichetta con allergeni UE verificata", key="go_live_label"),
                "Lotto produzione tracciato": st.checkbox("Lotto produzione tracciato", key="go_live_batch"),
                "SDS archiviate": st.checkbox("SDS archiviate", key="go_live_sds"),
                "PIF/CPSR aggiornati": st.checkbox("PIF/CPSR aggiornati", key="go_live_pif"),
            }
            ready_ratio = sum(go_live_items.values()) / max(len(go_live_items), 1)
            st.progress(ready_ratio)
            if ready_ratio < 1:
                st.caption("Completa tutti i punti per una checklist commerciale completa.")
            else:
                st.success("Checklist commerciale completa.")

        elif settings_view == "Backup":
            st.markdown("### Backup")
            ingredients_json = json.dumps(
                normalize_columns(st.session_state.get("ingredients", pd.DataFrame(columns=INGREDIENT_COLUMNS))).to_dict(orient="records"),
                ensure_ascii=False,
                indent=2,
            )
            fragrances_json = json.dumps(st.session_state.get("fragrances", []), ensure_ascii=False, indent=2)
            b1, b2 = st.columns(2)
            with b1:
                st.download_button(
                    "Scarica ingredienti (.json)",
                    data=ingredients_json,
                    file_name=f"ingredients_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json",
                    key="download_ingredients_backup",
                )
            with b2:
                st.download_button(
                    "Scarica fragranze (.json)",
                    data=fragrances_json,
                    file_name=f"fragrances_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json",
                    key="download_fragrances_backup",
                )
            st.markdown("### Ripristino")
            restore_file = st.file_uploader("Carica backup fragranze (.json)", type=["json"], key="restore_fragrances_uploader")
            if restore_file is not None and st.button("Ripristina fragranze", key="restore_fragrances_btn"):
                try:
                    restored = json.loads(restore_file.read().decode("utf-8"))
                    if not isinstance(restored, list):
                        raise ValueError("Formato non valido")
                    st.session_state["fragrances"] = restored
                    save_fragrances(restored)
                    st.success("Ripristino completato.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Errore ripristino: {exc}")

        elif settings_view == "Account":
            st.markdown("### Account")
            confirm_delete = st.checkbox("Confermo eliminazione account e dati", key="confirm_account_delete")
            if st.button("Elimina account", type="secondary", key="delete_account_btn"):
                if not confirm_delete:
                    st.warning("Conferma richiesta.")
                else:
                    save_fragrances([])
                    save_ingredients(pd.DataFrame(columns=INGREDIENT_COLUMNS))
                    delete_all_reports()
                    st.session_state["fragrances"] = []
                    st.session_state["ingredients"] = pd.DataFrame(columns=INGREDIENT_COLUMNS)
                    st.session_state["recipe_items"] = []
                    st.success("Account eliminato.")
                    st.rerun()

        section_footer()

    st.markdown(
        """
        <div class='atelier-bottomnav'>Dashboard · Ingredienti · Accordi · Crea · Fragranze · Report · Normative · Impostazioni · Preferiti</div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    app()
