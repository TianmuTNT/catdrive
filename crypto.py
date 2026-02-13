import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from quantcrypt.kem import MLKEM_768


# File format:
# [x25519_ephemeral_pubkey 32B][mlkem_ciphertext][nonce 12B][encrypted_data][tag 16B]
# The mlkem ciphertext size is determined by MLKEM_768 param_sizes.

_kem = MLKEM_768()
_MLKEM_CT_SIZE = _kem.param_sizes.ct_size


def generate_keypair() -> tuple[dict, dict]:
    """Generate hybrid X25519 + MLKEM768 keypair.
    Returns (public_keys, private_keys) as base64 dicts.
    """
    x_sk = X25519PrivateKey.generate()
    x_pk = x_sk.public_key()

    ml_pk, ml_sk = _kem.keygen()

    public_keys = {
        "x25519": base64.b64encode(
            x_pk.public_bytes_raw()
        ).decode(),
        "mlkem768": base64.b64encode(ml_pk).decode(),
    }
    private_keys = {
        "x25519": base64.b64encode(
            x_sk.private_bytes_raw()
        ).decode(),
        "mlkem768": base64.b64encode(ml_sk).decode(),
    }
    return public_keys, private_keys


def encrypt_file(public_keys: dict, input_path: Path, output_path: Path) -> None:
    """Encrypt file using hybrid X25519 + MLKEM768."""
    # X25519: ephemeral key exchange
    x_peer_pk = X25519PublicKey.from_public_bytes(
        base64.b64decode(public_keys["x25519"])
    )
    x_eph_sk = X25519PrivateKey.generate()
    x_eph_pk_bytes = x_eph_sk.public_key().public_bytes_raw()
    x_shared = x_eph_sk.exchange(x_peer_pk)

    # MLKEM768: encapsulation
    ml_pk = base64.b64decode(public_keys["mlkem768"])
    ml_ct, ml_shared = _kem.encaps(ml_pk)

    # Derive symmetric key from combined shared secrets
    combined = x_shared + ml_shared
    sym_key = HKDF(
        algorithm=SHA256(),
        length=32,
        salt=None,
        info=b"catdrive-x25519-mlkem768",
    ).derive(combined)

    # AES-256-GCM encryption
    aesgcm = AESGCM(sym_key)
    nonce = os.urandom(12)
    plaintext = input_path.read_bytes()
    ciphertext = aesgcm.encrypt(nonce, plaintext, None)

    # Write: ephemeral_pk || mlkem_ct || nonce || ciphertext (includes tag)
    with open(output_path, "wb") as f:
        f.write(x_eph_pk_bytes)  # 32 bytes
        f.write(ml_ct)           # MLKEM_768 ciphertext
        f.write(nonce)           # 12 bytes
        f.write(ciphertext)      # encrypted data + 16 byte tag


def decrypt_file(private_keys: dict, input_path: Path, output_path: Path) -> None:
    """Decrypt file using hybrid X25519 + MLKEM768."""
    data = input_path.read_bytes()

    # Parse header
    offset = 0
    x_eph_pk_bytes = data[offset:offset + 32]
    offset += 32

    ml_ct = data[offset:offset + _MLKEM_CT_SIZE]
    offset += _MLKEM_CT_SIZE

    nonce = data[offset:offset + 12]
    offset += 12

    ciphertext = data[offset:]

    # X25519: recover shared secret
    x_sk = X25519PrivateKey.from_private_bytes(
        base64.b64decode(private_keys["x25519"])
    )
    x_eph_pk = X25519PublicKey.from_public_bytes(x_eph_pk_bytes)
    x_shared = x_sk.exchange(x_eph_pk)

    # MLKEM768: decapsulate
    ml_sk = base64.b64decode(private_keys["mlkem768"])
    ml_shared = _kem.decaps(ml_sk, ml_ct)

    # Derive symmetric key
    combined = x_shared + ml_shared
    sym_key = HKDF(
        algorithm=SHA256(),
        length=32,
        salt=None,
        info=b"catdrive-x25519-mlkem768",
    ).derive(combined)

    # AES-256-GCM decryption
    aesgcm = AESGCM(sym_key)
    plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    output_path.write_bytes(plaintext)
