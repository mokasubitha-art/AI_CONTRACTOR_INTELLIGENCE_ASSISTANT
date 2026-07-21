import sqlite3
import os
from datetime import datetime
from cryptography.fernet import Fernet

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database.db')
KEY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'secret.key')

# --- Encryption Helper ---
def _get_encryption_key():
    """Retrieve or generate encryption key for sensitive user details like API keys."""
    if os.path.exists(KEY_PATH):
        with open(KEY_PATH, 'rb') as key_file:
            return key_file.read()
    else:
        key = Fernet.generate_key()
        with open(KEY_PATH, 'wb') as key_file:
            key_file.write(key)
        return key

def encrypt_data(data: str) -> str:
    """Encrypt plain text data using Fernet."""
    if not data:
        return ""
    key = _get_encryption_key()
    fernet = Fernet(key)
    return fernet.encrypt(data.encode('utf-8')).decode('utf-8')

def decrypt_data(encrypted_data: str) -> str:
    """Decrypt Fernet encrypted data."""
    if not encrypted_data:
        return ""
    key = _get_encryption_key()
    fernet = Fernet(key)
    try:
        return fernet.decrypt(encrypted_data.encode('utf-8')).decode('utf-8')
    except Exception:
        return ""

# --- Connection Helper ---
def get_db_connection():
    """Establish a connection to the SQLite database with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enable foreign keys
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

# --- Initialize Schema ---
def init_db():
    """Initialize SQLite tables for the application schema."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            encrypted_api_key TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Documents table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            upload_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    ''')
    
    # Chat History table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            doc_id INTEGER,
            user_query TEXT NOT NULL,
            ai_response TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (doc_id) REFERENCES documents (id) ON DELETE CASCADE
        )
    ''')
    
    conn.commit()
    conn.close()

# --- Flask-Login User Model Integration ---
class User:
    def __init__(self, id, username, email, password_hash, encrypted_api_key, created_at):
        self.id = id
        self.username = username
        self.email = email
        self.password_hash = password_hash
        self.encrypted_api_key = encrypted_api_key
        self.created_at = created_at

    @property
    def is_authenticated(self):
        return True

    @property
    def is_active(self):
        return True

    @property
    def is_anonymous(self):
        return False

    def get_id(self):
        return str(self.id)

    @property
    def decrypted_api_key(self):
        return decrypt_data(self.encrypted_api_key)

# --- User Database Operations ---
def create_user(username, email, password_hash):
    """Register a new user."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username, email, password_hash)
        )
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()

def get_user_by_id(user_id):
    """Retrieve user details by ID and return a User object."""
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if row:
        return User(**dict(row))
    return None

def get_user_by_username(username):
    """Retrieve user details by Username."""
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    if row:
        return User(**dict(row))
    return None

def get_user_by_email(email):
    """Retrieve user details by Email."""
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if row:
        return User(**dict(row))
    return None

def update_user_api_key(user_id, plain_api_key):
    """Encrypt and update the user's API key."""
    conn = get_db_connection()
    encrypted_key = encrypt_data(plain_api_key)
    conn.execute(
        "UPDATE users SET encrypted_api_key = ? WHERE id = ?",
        (encrypted_key, user_id)
    )
    conn.commit()
    conn.close()

def update_user_password(user_id, new_password_hash):
    """Update user's password hash."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (new_password_hash, user_id)
    )
    conn.commit()
    conn.close()

# --- Document Operations ---
def add_document(user_id, filename, file_path):
    """Register an uploaded document."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO documents (user_id, filename, file_path) VALUES (?, ?, ?)",
        (user_id, filename, file_path)
    )
    conn.commit()
    doc_id = cursor.lastrowid
    conn.close()
    return doc_id

def get_documents_by_user(user_id):
    """Get list of uploaded documents for a specific user."""
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT * FROM documents WHERE user_id = ? ORDER BY upload_timestamp DESC",
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_document_by_id(doc_id):
    """Fetch details of a single document."""
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def delete_document(doc_id, user_id):
    """Delete document details and associated chat history (via foreign key cascades)."""
    conn = get_db_connection()
    # Fetch file path first to delete on disk
    row = conn.execute("SELECT file_path FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id)).fetchone()
    if row:
        file_path = row['file_path']
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass
        conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
        conn.commit()
        success = True
    else:
        success = False
    conn.close()
    return success

# --- Chat History Operations ---
def add_chat_message(user_id, doc_id, user_query, ai_response):
    """Log a chat query-response session."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO chat_history (user_id, doc_id, user_query, ai_response) VALUES (?, ?, ?, ?)",
        (user_id, doc_id, user_query, ai_response)
    )
    conn.commit()
    chat_id = cursor.lastrowid
    conn.close()
    return chat_id

def get_chat_history(user_id, doc_id=None):
    """Retrieve chat history logs for a user, optionally filtered by document ID."""
    conn = get_db_connection()
    if doc_id is not None:
        rows = conn.execute(
            "SELECT * FROM chat_history WHERE user_id = ? AND doc_id = ? ORDER BY timestamp ASC",
            (user_id, doc_id)
        ).fetchall()
    else:
        # Get history where doc_id is null (general chat)
        rows = conn.execute(
            "SELECT * FROM chat_history WHERE user_id = ? AND doc_id IS NULL ORDER BY timestamp ASC",
            (user_id,)
        ).fetchall()
    conn.close()
    return [dict(row) for row in rows]

def clear_chat_history(user_id, doc_id=None):
    """Delete chat history for a user, optionally filtered by document ID."""
    conn = get_db_connection()
    if doc_id is not None:
        conn.execute(
            "DELETE FROM chat_history WHERE user_id = ? AND doc_id = ?",
            (user_id, doc_id)
        )
    else:
        conn.execute(
            "DELETE FROM chat_history WHERE user_id = ? AND doc_id IS NULL",
            (user_id,)
        )
    conn.commit()
    conn.close()
