import os
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from google import genai
from google.genai import types

import db

# Muat variabel dari file .env
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "zapbot-default-secret")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

SYSTEM_INSTRUCTION = (
    "Kamu adalah Zapbot, asisten AI yang cerdas, cepat, ramah, dan membantu. "
    "Jawab pertanyaan pengguna secara jelas, rapi, dan terstruktur menggunakan format Markdown "
    "bila diperlukan. Gunakan Bahasa Indonesia secara default kecuali pengguna berbicara dalam bahasa lain."
)

# Inisiasi database saat aplikasi pertama kali dijalankan
db.init_db()


def get_gemini_client():
    """Mengembalikan instance client Gemini atau melempar error jika API Key belum diatur."""
    if not GEMINI_API_KEY or GEMINI_API_KEY == "masukkan_api_key_gemini_anda_disini":
        raise ValueError("GEMINI_API_KEY belum diisi di file .env.")
    return genai.Client(api_key=GEMINI_API_KEY)


def generate_short_title(text, max_length=38):
    """Membuat judul sesi otomatis dari pesan pertama pengguna."""
    clean_text = " ".join(text.strip().split())
    if len(clean_text) <= max_length:
        return clean_text
    return clean_text[:max_length].rstrip() + "..."


# ========================
# ROUTES HALAMAN
# ========================
@app.route("/")
def index():
    return render_template("index.html", model_name=GEMINI_MODEL)


# ========================
# ROUTES API SESI CHAT
# ========================
@app.route("/api/sessions", methods=["GET"])
def list_sessions():
    sessions = db.get_all_sessions()
    return jsonify({"sessions": sessions})


@app.route("/api/sessions", methods=["POST"])
def new_session():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "Obrolan Baru").strip() or "Obrolan Baru"
    session_id = db.create_session(title)
    session = db.get_session(session_id)
    return jsonify({"session": session}), 201


@app.route("/api/sessions/<int:session_id>", methods=["PATCH"])
def rename_session(session_id):
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Sesi tidak ditemukan."}), 404

    data = request.get_json(silent=True) or {}
    new_title = data.get("title", "").strip()
    if not new_title:
        return jsonify({"error": "Judul tidak boleh kosong."}), 400

    db.update_session_title(session_id, new_title)
    return jsonify({"session": db.get_session(session_id)})


@app.route("/api/sessions/<int:session_id>", methods=["DELETE"])
def remove_session(session_id):
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Sesi tidak ditemukan."}), 404

    db.delete_session(session_id)
    return jsonify({"message": "Sesi berhasil dihapus."})


@app.route("/api/sessions/<int:session_id>/messages", methods=["GET"])
def get_session_messages(session_id):
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Sesi tidak ditemukan."}), 404

    messages = db.get_messages_by_session(session_id)
    return jsonify({"session": session, "messages": messages})


# ========================
# ROUTE API CHAT GEMINI
# ========================
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    user_message = data.get("message", "").strip()
    session_id = data.get("session_id")

    if not user_message:
        return jsonify({"error": "Pesan tidak boleh kosong."}), 400

    # Buat sesi baru jika belum ada atau ID tidak valid
    session = db.get_session(session_id) if session_id else None
    is_new_session = False

    if not session:
        auto_title = generate_short_title(user_message)
        session_id = db.create_session(auto_title)
        session = db.get_session(session_id)
        is_new_session = True

    # Ambil 20 pesan terakhir sebagai konteks memori percakapan
    history = db.get_messages_by_session(session_id, limit=20)

    # Susun payload percakapan untuk Gemini API
    contents = [
        types.Content(
            role=msg["role"],
            parts=[types.Part.from_text(text=msg["content"])],
        )
        for msg in history
    ]
    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_message)],
        )
    )

    try:
        client = get_gemini_client()
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.7,
            ),
        )
        bot_reply = response.text or "Maaf, Zapbot tidak menerima balasan teks dari model."
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        return jsonify({"error": f"Gagal menghubungi Gemini API: {str(e)}"}), 500

    # Jika sesi sudah dibuat manual tapi masih kosong & berjudul default, ubah judulnya otomatis
    if not is_new_session and len(history) == 0 and session["title"] == "Obrolan Baru":
        db.update_session_title(session_id, generate_short_title(user_message))
        session = db.get_session(session_id)

    # Simpan pesan pengguna dan balasan model ke SQLite
    db.add_message(session_id, "user", user_message)
    db.add_message(session_id, "model", bot_reply)

    return jsonify({
        "session_id": session_id,
        "session_title": session["title"],
        "reply": bot_reply,
    })


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)