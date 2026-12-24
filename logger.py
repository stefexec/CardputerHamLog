import os
import re
from datetime import datetime, timezone
from typing import NamedTuple

from paths import write_atomic

CANONICAL_ADIF_ORDER = (
    "CALL",
    "RST_SENT",
    "RST_RCVD",
    "QSO_DATE",
    "TIME_ON",
    "BAND",
    "MODE",
    "SUBMODE",
    "FREQ",
)

# How the modes offered by the app are stored in ADIF. Modes that are not listed are valid
# ADIF modes already. Names unknown to ADIF are kept in an application-defined field.
APP_MODE = "APP_CARDPUTERHAMLOG_MODE"
ADIF_MODES = {
    "NFM": {"MODE": "FM", APP_MODE: "NFM"},
    "NAM": {"MODE": "AM", APP_MODE: "NAM"},
    "LSB": {"MODE": "SSB", "SUBMODE": "LSB"},
    "USB": {"MODE": "SSB", "SUBMODE": "USB"},
    "CW-R": {"MODE": "CW", APP_MODE: "CW-R"},
    "DMR": {"MODE": "DIGITALVOICE", "SUBMODE": "DMR"},
    "DSTAR": {"MODE": "DIGITALVOICE", "SUBMODE": "DSTAR"},
    "C4FM": {"MODE": "DIGITALVOICE", "SUBMODE": "C4FM"},
    "FUSION": {"MODE": "DIGITALVOICE", "SUBMODE": "C4FM", APP_MODE: "FUSION"},
    "P25": {"MODE": "DIGITALVOICE", APP_MODE: "P25"},
    "PSK31": {"MODE": "PSK", "SUBMODE": "PSK31"},
    "PSK63": {"MODE": "PSK", "SUBMODE": "PSK63"},
    "FT4": {"MODE": "MFSK", "SUBMODE": "FT4"},
    "JS8": {"MODE": "MFSK", "SUBMODE": "JS8"},
}

# Band limits in MHz as defined by the ADIF specification (wider than some regional band plans).
BANDS = (
    ("2190m", 0.1357, 0.1378),
    ("630m", 0.472, 0.479),
    ("160m", 1.8, 2.0),
    ("80m", 3.5, 4.0),
    ("60m", 5.06, 5.45),
    ("40m", 7.0, 7.3),
    ("30m", 10.1, 10.15),
    ("20m", 14.0, 14.35),
    ("17m", 18.068, 18.168),
    ("15m", 21.0, 21.45),
    ("12m", 24.89, 24.99),
    ("10m", 28.0, 29.7),
    ("8m", 40.0, 45.0),
    ("6m", 50.0, 54.0),
    ("4m", 70.0, 71.0),
    ("2m", 144.0, 148.0),
    ("1.25m", 222.0, 225.0),
    ("70cm", 420.0, 450.0),
    ("33cm", 902.0, 928.0),
    ("23cm", 1240.0, 1300.0),
    ("13cm", 2300.0, 2450.0),
    ("9cm", 3300.0, 3500.0),
    ("6cm", 5650.0, 5925.0),
    ("3cm", 10000.0, 10500.0),
)

_EOH = re.compile(r"<EOH>", re.IGNORECASE)
_TAG = re.compile(r"<(?:(EOR)|(\w+):(\d+)(?::[^<>]*)?)>", re.IGNORECASE)


class AdifRecord(NamedTuple):
    raw: str
    fields: dict


# --- Reading and writing ADIF files ---
def _parse_records(text):
    records = []
    fields = {}
    start = pos = 0

    def finish(end):
        nonlocal fields, start
        raw = text[start:end].strip()
        if fields:
            records.append(AdifRecord(raw, fields))
        fields, start = {}, end

    while match := _TAG.search(text, pos):
        pos = match.end()
        if match.group(1):
            finish(pos)
            continue
        name = match.group(2).upper()
        if name == "CALL" and "CALL" in fields:  # previous record has no <EOR>
            finish(match.start())
        value = text[pos : pos + int(match.group(3))]
        # Some programs count bytes instead of characters; never read into the next tag.
        next_tag = _TAG.search(text, pos) if "<" in value else None
        if next_tag:
            value = value[: next_tag.start() - pos]
        fields[name] = value.strip()
        pos += len(value)
    finish(len(text))
    return records


def read_adif(log_file):
    """Returns (header, records). Raises OSError if the file exists but cannot be read."""
    if not os.path.exists(log_file):
        return "", []
    with open(log_file, "rb") as f:
        data = f.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    text = text.replace("\r\n", "\n")

    eoh = _EOH.search(text)
    first_tag = _TAG.search(text)
    if eoh:
        body_start = eoh.end()
    else:
        body_start = first_tag.start() if first_tag else len(text)
    return text[:body_start], _parse_records(text[body_start:])


def load_records(log_file):
    """Records for display only: an unreadable file counts as empty."""
    try:
        return read_adif(log_file)[1]
    except OSError as e:
        print(f"Could not read {log_file}: {e}")
        return []


# --- Modes ---
def mode_fields(name):
    """ADIF fields for a mode name of the app, e.g. USB -> MODE=SSB, SUBMODE=USB."""
    return {"MODE": name, "SUBMODE": "", APP_MODE: "", **ADIF_MODES.get(name.upper(), {})}


def mode_name(fields):
    """The mode as shown in the app, for current records as well as those written before 0.1.2."""
    return fields.get(APP_MODE) or fields.get("SUBMODE") or fields.get("MODE", "")


def normalize_mode(fields):
    """Converts a record written before 0.1.2 (e.g. MODE=USB) to valid ADIF modes."""
    mode = fields.get("MODE", "")
    if mode.upper() in ADIF_MODES and not fields.get("SUBMODE"):
        return {**fields, **mode_fields(mode)}
    return fields


def adif_compliant_raw(record):
    fields = normalize_mode(record.fields)
    if fields is record.fields:
        return record.raw
    return format_adif_record(fields, auto_band=False).strip()


# --- Dupe check ---
def worked_key(band, fields):
    """Band and mode as they count for a dupe: USB and LSB are both SSB, but FT4 is not JS8."""
    fields = normalize_mode(fields)
    mode = fields.get("MODE", "").upper()
    if mode == "MFSK":
        mode = fields.get("SUBMODE", "").upper() or mode
    return band.lower(), mode


def load_worked_calls(log_file):
    """Maps each callsign in the log to the set of its worked_key()s."""
    worked = {}
    for record in load_records(log_file):
        call = record.fields.get("CALL", "").upper()
        if call:
            band = record.fields.get("BAND") or get_band_from_freq(record.fields.get("FREQ", ""))
            worked.setdefault(call, set()).add(worked_key(band, record.fields))
    return worked


def _sort_key(record):
    date_str = record.fields.get("QSO_DATE", "")
    time_str = record.fields.get("TIME_ON", "")
    if len(date_str) == 8 and len(time_str) in (4, 6) and (date_str + time_str).isdigit():
        return date_str + time_str.ljust(6, "0")
    return ""


def _write_adif(log_file, header, records):
    lines = [header.rstrip() + "\n"] if header.strip() else []
    for record in sorted(records, key=_sort_key):
        raw = record.raw
        if not raw.upper().endswith("<EOR>"):
            raw += " <EOR>"
        lines.append(raw + "\n")
    write_atomic(log_file, "".join(lines))


def format_adif_record(qso_dict, auto_band=True):
    data = {k: str(v).strip() for k, v in qso_dict.items() if v is not None}
    if "CALL" in data:
        data["CALL"] = data["CALL"].upper()
    freq = data.get("FREQ", "").replace(",", ".")
    if freq:
        data["FREQ"] = freq
        if auto_band:
            band = get_band_from_freq(freq)
            if band != "N/A":
                data["BAND"] = band

    ordered_keys = [k for k in CANONICAL_ADIF_ORDER if k in data]
    ordered_keys.extend(k for k in data if k not in CANONICAL_ADIF_ORDER)

    parts = []
    for k in ordered_keys:
        val = data[k]
        if val != "":
            parts.append(f"<{k}:{len(val)}>{val}")
    parts.append("<EOR>")
    return " ".join(parts) + "\n"


def _replace_record(log_file, old_raw, new_raw=None):
    header, records = read_adif(log_file)
    for i, record in enumerate(records):
        if record.raw == old_raw:
            records[i : i + 1] = _parse_records(new_raw) if new_raw else []
            _write_adif(log_file, header, records)
            return True
    return False


def delete_qso_record(log_file, record):
    return _replace_record(log_file, record.raw)


def update_qso_record(log_file, record, updated_qso_dict, auto_band=True):
    return _replace_record(
        log_file, record.raw, format_adif_record(updated_qso_dict, auto_band=auto_band)
    )


# --- ADIF Logger ---
class ADIFLogger:
    def __init__(self, user_config):
        self.filename = user_config.get("logfile", "adif_export.adi")
        self.station_callsign = user_config.get("station_callsign", "").strip().upper()
        self.my_gridsquare = user_config.get("my_gridsquare", "")
        self.tx_pwr = user_config.get("tx_pwr", "")
        self.itu_zone = user_config.get("itu_zone", "")
        self.cq_zone = user_config.get("cq_zone", "")
        self.sota_mode = user_config.get("sota_mode", "0")
        self.pota_mode = user_config.get("pota_mode", "0")
        self.contest_mode = user_config.get("contest_mode", "0")

    def log_qso(self, call, rst_s, rst_r, band, mode, freq="", qso_datetime=None, my_sota_ref="", sota_ref="", my_pota_ref="", pota_ref="", stx_string="", srx_string="", **kwargs):
        """Adds a QSO to the log file. Raises OSError if it could not be saved."""
        if qso_datetime is None: qso_datetime = datetime.now(timezone.utc)

        qso = {
            "CALL": call,
            "RST_SENT": rst_s,
            "RST_RCVD": rst_r,
            "QSO_DATE": qso_datetime.strftime("%Y%m%d"),
            "TIME_ON": qso_datetime.strftime("%H%M"),
            "BAND": band,
            **mode_fields(mode),
            "FREQ": freq,
            "STATION_CALLSIGN": self.station_callsign,
            "MY_GRIDSQUARE": self.my_gridsquare,
            "TX_PWR": self.tx_pwr,
            "MY_ITU_ZONE": self.itu_zone,
            "MY_CQ_ZONE": self.cq_zone,
        }

        if self.sota_mode == "1":
            qso["MY_SOTA_REF"] = my_sota_ref
            qso["SOTA_REF"] = sota_ref
        elif self.pota_mode == "1":
            qso["MY_POTA_REF"] = my_pota_ref
            qso["POTA_REF"] = pota_ref
            # P2P tag is useful for some tools even if implied by both refs
            if my_pota_ref and pota_ref:
                qso["P2P"] = "YES"
        elif self.contest_mode == "1":
            # Numeric serials go to STX/SRX, everything else to STX_STRING/SRX_STRING
            qso["STX" if stx_string.isdigit() else "STX_STRING"] = stx_string
            qso["SRX" if srx_string.isdigit() else "SRX_STRING"] = srx_string

        qso.update(kwargs)

        header, records = read_adif(self.filename)
        if not header and not records:
            header = f"Cardputer Zero Ham Log - Station {self.station_callsign}\n<EOH>"
        records.extend(_parse_records(format_adif_record(qso, auto_band=False)))
        _write_adif(self.filename, header, records)
        print(f"[+] Logged: {call} on {band} ({freq} MHz) at {qso['QSO_DATE']} {qso['TIME_ON']}")


def get_band_from_freq(freq_str):
    try:
        freq = float(freq_str.replace(',', '.'))
    except (ValueError, AttributeError):
        return "N/A"
    for name, low, high in BANDS:
        if low <= freq <= high:
            return name
    return "N/A"
