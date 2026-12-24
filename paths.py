import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser("~/hamlog")


def app_path(*parts):
    return os.path.join(APP_DIR, *parts)


def data_path(*parts):
    return os.path.join(DATA_DIR, *parts)


def resolve_data_path(path_str):
    path_str = os.path.expanduser((path_str or "").strip())
    if not path_str:
        return data_path("logs", "hamputer_adif_log.adi")
    if os.path.isabs(path_str):
        return path_str
    clean = path_str[2:] if path_str.startswith("./") else path_str
    return os.path.join(DATA_DIR, clean)


def write_atomic(path, data, mode=0o644):
    """Replaces a file in one step, so a power loss leaves either the old or the new content."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    if isinstance(data, str):
        data = data.encode("utf-8", errors="replace")
    with open(os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)
