"""Encryption, and how two PCs prove to each other that they know the code.

The host makes its own certificate. Nobody vouches for it, so the code has to: both sides mix the code with the
certificate they see. The client shows one half of the result and the host answers with the other half. A PC in
between has another certificate, so what it gets to see is of no use at the real host.
"""
import datetime
import hashlib
import ssl
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def make_identity():
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SimpleDisplay")])
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                   .serial_number(x509.random_serial_number())
                   .not_valid_before(datetime.datetime(2020, 1, 1)).not_valid_after(datetime.datetime(2120, 1, 1))
                   .sign(key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    return (key.private_bytes(pem, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())
            + certificate.public_bytes(pem))


class Identity:
    def __init__(self, folder):
        file = folder / "identity.pem"
        try:
            self.load(file)
        except (OSError, ValueError):  # not there yet, or broken
            pem = make_identity()
            try:
                folder.mkdir(parents=True, exist_ok=True)
                file.write_bytes(pem)
                self.load(file)
            except OSError:
                with tempfile.TemporaryDirectory() as other:
                    Path(other, "identity.pem").write_bytes(pem)
                    self.load(Path(other, "identity.pem"))

    def load(self, file):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_3
        self.context.load_cert_chain(file)
        text = file.read_text()
        self.digest = digest(ssl.PEM_cert_to_DER_cert(text[text.index("-----BEGIN CERTIFICATE"):]))


def client_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # prove() checks it instead
    return context


def digest(certificate):
    return hashlib.sha256(certificate).hexdigest()


def prove(code, host_digest):
    """128 hex digits: the first half is what the client says, the second half what the host answers.

    Slow on purpose (about a tenth of a second), so nobody tries all codes while a client waits for the answer.
    """
    return hashlib.scrypt(code.encode(), salt=bytes.fromhex(host_digest), n=2 ** 15, r=8, p=1,
                          maxmem=64 * 1024 * 1024, dklen=64).hex()
