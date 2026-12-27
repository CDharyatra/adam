"""The laptop's own certificate. Phones pin its fingerprint when they pair."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def certificate(folder: Path) -> tuple[Path, Path, str]:
    """(certificate file, key file, SHA-256 fingerprint), made once and then reused."""
    cert_file, key_file = Path(folder) / "link-cert.pem", Path(folder) / "link-key.pem"
    if not (cert_file.exists() and key_file.exists()):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Adam laptop")])
        now = datetime.now(timezone.utc)
        made = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1))
                .not_valid_after(now + timedelta(days=3650))
                .sign(key, hashes.SHA256()))
        cert_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        cert_file.write_bytes(made.public_bytes(serialization.Encoding.PEM))
    loaded = x509.load_pem_x509_certificate(cert_file.read_bytes())
    return cert_file, key_file, loaded.fingerprint(hashes.SHA256()).hex()
