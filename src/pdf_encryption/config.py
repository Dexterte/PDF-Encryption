import json
import tomllib
from pathlib import Path

CONFIG_FILE = (
    Path.home() / "Library" / "Application Support" / "pdf_encryption" / "config.toml"
)


def load_folder() -> Path | None:
    """設定から対象フォルダーの絶対パスを読み込み、未設定や形式不正の場合はNoneを返す。"""
    try:
        with CONFIG_FILE.open("rb") as stream:
            folder = tomllib.load(stream).get("folder")
    except FileNotFoundError, tomllib.TOMLDecodeError:
        return None
    if isinstance(folder, str) and Path(folder).is_absolute():
        return Path(folder)
    return None


def save_folder(folder: Path) -> None:
    """対象フォルダーのパスを次回起動用のTOML設定に保存する。"""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    value = json.dumps(str(folder), ensure_ascii=False)
    CONFIG_FILE.write_text(f"folder = {value}\n", encoding="utf-8")
