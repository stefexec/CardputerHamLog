import os
import re
from datetime import datetime, timezone

from config_manager import load_user_config
from language import get_string
from logger import adif_compliant_raw, load_records
from paths import data_path, write_atomic
from version import VERSION

def export_today_adif(log_file, lang="en"):
    return export_by_date_adif(log_file, datetime.now(timezone.utc), lang)

def export_by_date_adif(log_file, export_date, lang="en"):
    """Returns (filename, message). The filename is None if nothing was exported."""
    adif_date = export_date.strftime('%Y%m%d')
    iso_date = export_date.strftime('%Y-%m-%d')

    records = [
        adif_compliant_raw(r)
        for r in load_records(log_file)
        if r.fields.get("QSO_DATE") == adif_date
    ]
    if not records:
        return None, f"{get_string(lang, 'export_no_qsos')} {iso_date}"

    # Portable callsigns such as DL1ABC/P contain a slash
    callsign = re.sub(r"[^A-Za-z0-9-]", "_", load_user_config()["station_callsign"]) or "NOCALL"
    filename = data_path("logs", f"{callsign}-{iso_date}.adi")
    if os.path.realpath(filename) == os.path.realpath(log_file):
        filename = data_path("logs", f"{callsign}-{iso_date}-export.adi")

    header = (
        "ADIF from CardputerHamLog\n"
        "<adif_ver:5>3.1.4\n"
        "<programid:15>CardputerHamLog\n"
        f"<programversion:{len(VERSION)}>{VERSION}\n"
        "<eoh>\n\n"
    )
    try:
        write_atomic(filename, header + "\n".join(records) + "\n")
    except OSError as e:
        print(f"Export to {filename} failed: {e}")
        return None, get_string(lang, "write_failed")

    return filename, f"{get_string(lang, 'export_done')}: {len(records)} QSOs"
