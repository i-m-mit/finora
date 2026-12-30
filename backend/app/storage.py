"""Offline workspace lifecycle. Only a random identifier and wrapped key live outside SQLCipher."""

import fcntl
import secrets
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from keyring.backends.macOS import Keyring

from app import database as db
from app.domain import Profile

SERVICE = "Finora.local.v1"
HOME = Path.home() / "Library/Application Support/Finora"
BACKUP = b"FINORA-BACKUP-1"
WRAP = b"FINORA-LOCAL-1"


class KeyStore(Protocol):
    def get_password(self, service: str, username: str) -> str | None: ...
    def set_password(self, service: str, username: str, password: str) -> None: ...
    def delete_password(self, service: str, username: str) -> None: ...


def system_store() -> KeyStore:
    return Keyring()  # type: ignore[no-untyped-call]


def derive(password: str, salt: bytes, device: bytes | None) -> bytes:
    return Argon2id(
        salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536, secret=device
    ).derive(password.encode())


def seal(
    data: bytes, password: str, context: bytes, device: bytes | None = None
) -> bytes:
    if len(password.strip()) < 12 or len(password) > 256:
        raise ValueError("Use 12 to 256 characters, excluding surrounding spaces.")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return (
        salt
        + nonce
        + AESGCM(derive(password, salt, device)).encrypt(nonce, data, context)
    )


def unseal(
    blob: bytes, password: str, context: bytes, device: bytes | None = None
) -> bytes:
    return AESGCM(derive(password, blob[:16], device)).decrypt(
        blob[16:28], blob[28:], context
    )


class Workspace:
    def __init__(self, root: Path, store: KeyStore):
        self.root = root
        self.store = store
        self.active = root / "profile"
        self.path = self.active / "finora.db"
        self.envelope = self.active / "unlock.enc"

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)
        with (self.root / ".lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def _credentials(self) -> tuple[bytes, bytes, bytes]:
        blob = self.envelope.read_bytes()
        identifier = blob[:16]
        value = self.store.get_password(SERVICE, identifier.hex())
        if not value:
            raise RuntimeError("Keychain unavailable")
        return identifier, bytes.fromhex(value), blob[16:]

    def unlock(self, password: str) -> bytes:
        identifier, device, blob = self._credentials()
        return unseal(blob, password, WRAP + identifier, device)

    def change(self, password: str, replacement: str) -> None:
        identifier, device, blob = self._credentials()
        key = unseal(blob, password, WRAP + identifier, device)
        data = identifier + seal(key, replacement, WRAP + identifier, device)
        temp = self.envelope.with_suffix(".new")
        temp.write_bytes(data)
        temp.replace(self.envelope)

    def create(
        self,
        password: str,
        *,
        profile: Profile | None = None,
        archive: bytes | None = None,
    ) -> bytes:
        if self.active.exists():
            raise FileExistsError("Workspace already exists")
        identifier, device = secrets.token_bytes(16), secrets.token_bytes(32)
        key = archive[:32] if archive else secrets.token_bytes(32)
        envelope = identifier + seal(key, password, WRAP + identifier, device)
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            stage = Path(tmp)
            path = stage / "finora.db"
            if archive:
                path.write_bytes(archive[32:])
            with db.transaction(path, key, create=True) as con:
                db.migrate(con, path)
                if profile:
                    db.save(con, profile, initial=True)
                else:
                    db.load(con)
                    db.audit(con, "restore")
                if (
                    con.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok"
                    or con.exec_driver_sql("PRAGMA foreign_key_check").first()
                ):
                    raise RuntimeError("Database check failed")
            (stage / "unlock.enc").write_bytes(envelope)
            self.store.set_password(SERVICE, identifier.hex(), device.hex())
            try:
                if self.store.get_password(SERVICE, identifier.hex()) != device.hex():
                    raise RuntimeError("Keychain check failed")
                stage.rename(self.active)
            except Exception:
                self.store.delete_password(SERVICE, identifier.hex())
                raise
        return key

    def backup(self, password: str, recovery: str) -> bytes:
        # Caller owns the workspace lock. Close the rollback-journal DB before copying.
        key = self.unlock(password)
        with db.transaction(self.path, key) as con:
            db.load(con)
        return BACKUP + seal(key + self.path.read_bytes(), recovery, BACKUP)

    def restore(self, data: bytes, recovery: str, password: str) -> None:
        if not data.startswith(BACKUP):
            raise ValueError("Invalid backup")
        self.create(password, archive=unseal(data[len(BACKUP) :], recovery, BACKUP))
