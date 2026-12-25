import hashlib
import hmac
import secrets

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
        salt = bytes.fromhex(salt_hex)
    except ValueError:      # not a scrypt hash, e.g. a row inserted by hand
        return False
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), digest_hex)


def add_user(cur, username: str, email: str, password: str) -> int:
    """Naya user banata hai. Username/email pehle se ho to ValueError."""
    username, email = username.strip(), email.strip().lower()

    cur.execute(
        "SELECT id FROM users WHERE username = %s OR email = %s", (username, email)
    )
    if cur.fetchone():
        raise ValueError("Username or email already exists")

    cur.execute(
        "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
        (username, email, hash_password(password)),
    )
    return cur.lastrowid


def delete_user(cur, user_id: int) -> bool:
    """User delete karta hai (uske quiz_attempts aur answers bhi CASCADE se delete).
    True = delete hua, False = user mila hi nahi."""
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
    return cur.rowcount > 0


def user_by_id(cur, user_id: int) -> dict | None:
    """User ki info dict mein (password_hash nahi), na mile to None."""
    cur.execute(
        "SELECT id, username, email, created_at FROM users WHERE id = %s", (user_id,)
    )
    row = cur.fetchone()
    if row is None:
        return None
    return dict(zip(("id", "username", "email", "created_at"), row))


# conn = get_connection()
# cur = conn.cursor()
# try:
#     uid = add_user(cur, "atiq", "atiq@example.com", "mypassword123")
#     conn.commit()
#
#     print(user_by_id(cur, uid))
#     # {'id': 1, 'username': 'atiq', 'email': 'atiq@example.com', 'created_at': ...}
#
#     # delete_user(cur, uid)
#     conn.commit()
# except Exception:
#     conn.rollback()
#     raise
# finally:
#     cur.close()
#     conn.close()