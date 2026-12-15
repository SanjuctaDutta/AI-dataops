"""Create a key pair for logging in to Snowflake.

Run: python create_snowflake_key.py
For Airflow: python create_snowflake_key.py dataops_airflow

The private key is saved outside the project so it can't be committed.
"""

import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEY_FOLDER = Path.home() / ".snowflake"


def main(path: Path):

    path.parent.mkdir(parents=True, exist_ok=True)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()
    )

    # O_EXCL refuses to replace a key that is already in use.
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit(f"{path} already exists. Delete it to start again.")

    with os.fdopen(handle, "wb") as file:
        file.write(private)

    public = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()

    print(f"Private key saved to {path}. Never share this file.\n")
    print("Public key, to paste into the SQL file:\n")
    print("".join(public.splitlines()[1:-1]))


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "dataops_reader"
    main(KEY_FOLDER / f"{name}.p8")
