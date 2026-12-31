import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

from .config import load_folder, save_folder
from .encrypt import EncryptionError, encrypt_in_place, is_encrypted


def select_folder() -> Path:
    """設定済みのフォルダーを返す。未設定または移動・削除済みなら再指定を求めて保存する。"""
    folder = load_folder()
    while folder is None or not folder.is_dir():
        value = input("対象フォルダーのパスを入力してください: ").strip()
        if not value:
            continue
        folder = Path(value).expanduser().resolve()
        if not folder.is_dir():
            print("フォルダーが見つかりません。")
            continue
        save_folder(folder)
    return folder


def list_pdfs(folder: Path) -> list[Path]:
    """指定フォルダー直下のPDFを、シンボリックリンクを除いてファイル名順に返す。"""
    return sorted(
        (
            path for path in folder.iterdir()
            if path.suffix.lower() == ".pdf" and path.is_file(follow_symlinks=False)
        ),
        key=lambda path: (path.name.casefold(), path.name),
    )


def select_pdf(files: list[Path]) -> Path | None:
    """番号に対応するPDFのパスを返す。qで終了する場合はNoneを返す。"""
    for number, path in enumerate(files, 1):
        print(f"  {number}) {path.name}")
    while True:
        choice = input("暗号化するPDFを選んでください（番号 / qで終了）: ").strip()
        if choice.lower() == "q":
            return None
        if choice.isdecimal() and len(choice) <= len(str(len(files))):
            number = int(choice)
            if 1 <= number <= len(files):
                return files[number - 1]
        print("一覧にある番号を入力してください。")


def read_password() -> str:
    """パスワードを非表示で2回入力させ、空欄と長さを確認して一致した値を返す。"""
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        while True:
            password = getpass("パスワードを入力してください: ")
            if not password:
                print("パスワードは空にできません。")
                continue
            if len(password.encode("utf-8")) > 127:
                print("パスワードはUTF-8で127バイト以内にしてください。")
                continue
            if password == getpass("確認のためもう一度入力してください: "):
                return password
            print("パスワードが一致しません。")


def run() -> None:
    """暗号化済みのPDFは選び直しを求め、未暗号化のPDFを1件処理して終了する。"""
    folder = select_folder()
    print(f"対象フォルダー: {folder}")
    while files := list_pdfs(folder):
        path = select_pdf(files)
        if path is None:
            return
        if is_encrypted(path):
            print("このPDFはすでに暗号化されています。")
            continue
        print(f"置き換えるファイル: {path}")
        encrypt_in_place(path, read_password())
        print(f"暗号化が完了しました: {path}")
        return
    print("PDFが見つかりません。")


def main() -> int:
    """CLIを実行し、正常終了時は0、処理失敗時は1、入力中断時は130を返す。"""
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("\n中断しました。", file=sys.stderr)
        return 130
    except GetPassWarning:
        print("パスワードを非表示で入力できる端末で実行してください。", file=sys.stderr)
        return 1
    except (OSError, EncryptionError) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
