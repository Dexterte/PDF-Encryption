import os
import secrets
import tempfile
from pathlib import Path

import pikepdf


class EncryptionError(Exception):
    pass


def is_encrypted(path: Path) -> bool:
    """PDFが暗号化済みか判定する。開く際にパスワードを要求された場合もTrueを返す。"""
    try:
        with pikepdf.open(path, attempt_recovery=False) as pdf:
            return pdf.is_encrypted
    except pikepdf.PasswordError:
        return True
    except pikepdf.PdfError as error:
        raise EncryptionError(f"PDFを読み込めません: {path}") from error


def file_version(path: Path) -> tuple[int, int, int, int, int]:
    """処理中のファイルの差し替えや更新を検出するため、識別情報、サイズ、更新時刻、属性変更時刻を返す。"""
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def verify_pdf(path: Path, password: str, page_count: int) -> None:
    """パスワードなしでは開けず、指定のパスワードで開けてページ数が元と一致することを確認する。"""
    if not is_encrypted(path):
        raise EncryptionError("PDFが暗号化されていません。")
    try:
        with pikepdf.open(path):
            raise EncryptionError("パスワードなしでPDFを開けます。")
    except pikepdf.PasswordError:
        pass

    with pikepdf.open(path, password=password, attempt_recovery=False) as pdf:
        if not pdf.user_password_matched or len(pdf.pages) != page_count:
            raise EncryptionError("暗号化後のPDFの検証に失敗しました。")


def encrypt_in_place(path: Path, password: str) -> None:
    """暗号化した一時ファイルの検証に成功し、元のPDFに変更を検出しなかった場合だけ置き換える。"""
    original = file_version(path)
    if path.is_symlink() or not path.is_file() or not password:
        raise EncryptionError("対象ファイルまたはパスワードが無効です。")

    temporary = None
    try:
        with pikepdf.open(path, attempt_recovery=False) as pdf:
            if pdf.is_encrypted:
                raise EncryptionError("このPDFはすでに暗号化されています。")
            page_count = len(pdf.pages)
            encryption = pikepdf.Encryption(
                owner=secrets.token_hex(32), user=password, R=6, aes=True
            )
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
                temporary = Path(output.name)
                pdf.save(output, encryption=encryption)
                output.flush()
                os.fsync(output.fileno())

        verify_pdf(temporary, password, page_count)
        if file_version(path) != original:
            raise EncryptionError(
                "処理中にPDFが変更されたため、置き換えを中止しました。"
            )
        os.replace(temporary, path)
        temporary = None
    except pikepdf.PasswordError as error:
        raise EncryptionError("PDFのパスワードを確認できませんでした。") from error
    except (pikepdf.PdfError, ValueError) as error:
        raise EncryptionError("PDFの暗号化または検証に失敗しました。") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
