import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "zapbot.db")


def get_db_connection():
    """Membuka koneksi ke SQLite dengan foreign keys aktif."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Membuat tabel chat_sessions dan messages, atau memperbarui skema lama."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Cek jika tabel messages versi lama sudah ada tanpa kolom session_id
    existing_cols = [
        row["name"] for row in cursor.execute("PRAGMA table_info(messages)").fetchall()
    ]
    if existing_cols and "session_id" not in existing_cols:
        cursor.execute("DROP TABLE messages")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL DEFAULT 'Obrolan Baru',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'model')),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


def create_session(title="Obrolan Baru"):
    """Membuat sesi obrolan baru dan mengembalikan ID sesi."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO chat_sessions (title) VALUES (?)", (title,))
    session_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return session_id


def get_all_sessions():
    """Mengambil semua sesi obrolan urut dari yang paling baru diperbarui."""
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT id, title, created_at, updated_at
        FROM chat_sessions
        ORDER BY updated_at DESC, id DESC
    """).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_session(session_id):
    """Mengambil detail satu sesi obrolan berdasarkan ID."""
    conn = get_db_connection()
    row = conn.execute(
        "SELECT id, title, created_at, updated_at FROM chat_sessions WHERE id = ?",
        (session_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_session_title(session_id, title):
    """Memperbarui judul sesi obrolan."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE chat_sessions SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (title, session_id),
    )
    conn.commit()
    conn.close()


def delete_session(session_id):
    """Menghapus sesi beserta seluruh pesannya (ON DELETE CASCADE)."""
    conn = get_db_connection()
    conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
    conn.commit()
    conn.close()


def add_message(session_id, role, content):
    """Menyimpan pesan baru dan memperbarui timestamp sesi."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
        (session_id, role, content),
    )
    conn.execute(
        "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (session_id,),
    )
    msg_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return msg_id


def get_messages_by_session(session_id, limit=None):
    """Mengambil riwayat pesan pada sesi tertentu urut secara kronologis."""
    conn = get_db_connection()
    if limit:
        rows = conn.execute("""
            SELECT id, session_id, role, content, created_at
            FROM (
                SELECT id, session_id, role, content, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
        """, (session_id, limit)).fetchall()
    else:
        rows = conn.execute("""
            SELECT id, session_id, role, content, created_at
            FROM messages
            WHERE session_id = ?
            ORDER BY id ASC
        """, (session_id,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]