import os
import secrets
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pikepdf

type FileVersion = tuple[int, int, int, int, int]

# pikepdfの既定ではページの追加・削除・並べ替えが制限される。
UNRESTRICTED = pikepdf.Permissions(modify_assembly=True)


class EncryptionError(Exception):
    pass


@dataclass(frozen=True)
class SourcePdf:
    """元のPDFと、パスワード入力前のファイル情報を保持する。"""

    path: Path
    pdf: pikepdf.Pdf
    version: FileVersion

    @property
    def has_restrictions(self) -> bool:
        """印刷・編集などの操作が一つでも制限されているかを返す。"""
        return self.pdf.is_encrypted and self.pdf.allow != UNRESTRICTED


def file_version(path: Path) -> FileVersion:
    """処理中のファイルの差し替えや更新を検出するため、識別情報、サイズ、更新時刻、属性変更時刻を返す。"""
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def open_source_pdf(path: Path, read_current_password: Callable[[], str]) -> SourcePdf:
    """必要に応じて開封用パスワードを求める。呼び出し側でsource.pdfを閉じる。"""
    original = file_version(path)
    password = ""
    while True:
        if path.is_symlink() or not path.is_file() or file_version(path) != original:
            raise EncryptionError("対象ファイルが無効か、処理中に変更されました。")
        try:
            pdf = pikepdf.open(path, password=password, attempt_recovery=False)
        except pikepdf.PasswordError:
            if password:
                print("現在のパスワードが違います。もう一度入力してください。")
            password = read_current_password()
            continue
        except pikepdf.PdfError as error:
            raise EncryptionError(f"PDFを読み込めません: {path}") from error

        source = SourcePdf(path, pdf, original)
        if not pdf.is_encrypted or pdf.user_password_matched or source.has_restrictions:
            return source
        pdf.close()
        print("開封用パスワードを入力してください。")
        password = read_current_password()


def verify_pdf(path: Path, password: str, page_count: int) -> None:
    """開封用パスワードが必要で、ページ数が一致し、操作制限がないことを確認する。"""
    try:
        with pikepdf.open(path):
            raise EncryptionError("パスワードなしでPDFを開けます。")
    except pikepdf.PasswordError:
        pass

    with pikepdf.open(path, password=password, attempt_recovery=False) as pdf:
        if (
            not pdf.user_password_matched
            or len(pdf.pages) != page_count
            or pdf.allow != UNRESTRICTED
        ):
            raise EncryptionError("暗号化後のPDFの検証に失敗しました。")


def encrypt_in_place(source: SourcePdf, password: str) -> None:
    """暗号化した一時ファイルの検証に成功し、元のPDFに変更を検出しなかった場合だけ置き換える。"""
    path = source.path
    if not password:
        raise EncryptionError("対象ファイルまたはパスワードが無効です。")

    temporary = None
    try:
        page_count = len(source.pdf.pages)
        encryption = pikepdf.Encryption(
            owner=secrets.token_hex(32),
            user=password,
            allow=UNRESTRICTED,
            R=6,
            aes=True,
        )
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            source.pdf.save(output, encryption=encryption)
            output.flush()
            os.fsync(output.fileno())

        verify_pdf(temporary, password, page_count)
        if file_version(path) != source.version:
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
