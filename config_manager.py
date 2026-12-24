import os
from encryption_utils import encrypt_password, decrypt_password, generate_key, KEY_FILE
from paths import data_path, resolve_data_path, write_atomic

USER_CONFIG_FILE = data_path("config", "config.txt")
APP_STATE_FILE = data_path("config", "session.gurk")

_APP_STATE_DEFAULTS = {
    "freq": "145.500",
    "mode": "FM",
    "my_sota": "",
    "sota_ref": "",
    "my_pota": "",
    "pota_ref": "",
    "stx_string": "001",
    "srx_string": "",
}

def _read_key_values(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return dict(line.strip().split('=', 1) for line in f if '=' in line)

def save_app_state(state):
    write_atomic(APP_STATE_FILE, "".join(
        f"{key}={state.get(key, default)}\n" for key, default in _APP_STATE_DEFAULTS.items()
    ))

def load_app_state():
    state = dict(_APP_STATE_DEFAULTS)
    if os.path.exists(APP_STATE_FILE):
        # Versions before 0.1.2 cleared the values of inactive modes, use the defaults for those
        stored = _read_key_values(APP_STATE_FILE)
        state.update({key: value for key, value in stored.items() if value})
    return state

_USER_CONFIG_DEFAULTS = {
    "station_callsign": "NOCALL",
    "logfile": data_path("logs", "hamputer_adif_log.adi"),
    "my_gridsquare": "",
    "tx_pwr": "",
    "itu_zone": "",
    "cq_zone": "",
    "sota_mode": "0",
    "pota_mode": "0",
    "contest_mode": "0",
    "language": "en",
    "lookup_provider": "hamdb",
    "qrz_username": "",
    "qrz_password": "",
    "lookup_auto": "0",
    "display_off": "60",
    "theme_bg": "20,20,30",
    "theme_text": "200,200,200",
    "theme_box": "100,100,120",
    "theme_highlight": "100,255,100",
    "theme_typing": "255,165,0",
    "theme_dupe": "100,255,100",
    "theme_popup_bg": "40,40,60",
    "theme_popup_border": "150,150,170",
    "theme_separator": "60,60,70",
    "theme_detail_bg": "30,30,40",
    "theme_scrollbar_track": "40,40,60",
    "theme_scrollbar_handle": "80,80,100",
    "theme_log_header": "180,180,180",
}

def save_user_config(config):
    lines = []
    for key, default in _USER_CONFIG_DEFAULTS.items():
        value = config.get(key, default)
        if key == 'qrz_password' and value:
            if not os.path.exists(KEY_FILE):
                generate_key()
            value = encrypt_password(value)
        lines.append(f"{key}={value}\n")
    write_atomic(USER_CONFIG_FILE, "".join(lines), mode=0o600)

def _load_password(value):
    try:
        return decrypt_password(value)
    except Exception:
        # A Fernet token whose key is gone is useless; anything else is a plain-text password.
        return "" if value.startswith("gAAAA") else value

def load_user_config():
    config = dict(_USER_CONFIG_DEFAULTS)
    if os.path.exists(USER_CONFIG_FILE):
        stored = _read_key_values(USER_CONFIG_FILE)
        config.update({key: value for key, value in stored.items() if key in config})
        if config["qrz_password"]:
            config["qrz_password"] = _load_password(config["qrz_password"])
    config["logfile"] = resolve_data_path(config["logfile"])
    return config
