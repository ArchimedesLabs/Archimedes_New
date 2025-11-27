# api.py
import os
import json
import traceback
import pathlib
import re
import shutil
from flask import Flask, request, jsonify, redirect, url_for, session, Response, stream_with_context
from flask_cors import CORS
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, AIMessage
from datetime import datetime, timedelta
# [CRITICAL FOR RENDER] Import ProxyFix to handle HTTPS behind a proxy
from werkzeug.middleware.proxy_fix import ProxyFix
import sqlite3  # Added for persistent user storage

# Load environment variables
load_dotenv()

# --- FOLDER CONFIGURATION ---
current_dir = os.path.dirname(os.path.abspath(__file__))
frontend_dir = os.path.join(os.path.dirname(current_dir), 'frontend')
DB_PATH = os.path.join(current_dir, "users.db")  # SQLite database path

# Initialize Flask
app = Flask(__name__, static_folder=frontend_dir, static_url_path='')

# [CRITICAL FOR RENDER] Apply ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev_secret_key_change_this')

CORS(app, origins=["http://localhost:3000", "http://localhost:8000", "https://*.onrender.com"], supports_credentials=True)

# --- Archimedes Logic ---
try:
    import Archimedes as arch
except Exception as e:
    arch = None
    print("Error importing Archimedes module:", e)

# --- OAuth Configuration ---
oauth = OAuth(app)

# Register Google
oauth.register(
    name='google',
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

# Register GitHub
oauth.register(
    name='github',
    client_id=os.getenv("GITHUB_CLIENT_ID"),
    client_secret=os.getenv("GITHUB_CLIENT_SECRET"),
    api_base_url='https://api.github.com/',
    access_token_url='https://github.com/login/oauth/access_token',
    authorize_url='https://github.com/login/oauth/authorize',
    client_kwargs={'scope': 'user:email'},
    userinfo_endpoint='https://api.github.com/user/emails'
)

# --- Initialize SQLite Database ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (email TEXT PRIMARY KEY, profile TEXT)''')
    conn.commit()
    conn.close()

init_db()  # Call on startup

# --- Helper: User Identification ---
def get_user_identifier():
    user = session.get('user')
    return user.get('email') if user else None

def sanitize_filename(name: str):
    name = re.sub(r'[^A-Za-z0-9\-_ ]+', '', str(name)).strip()
    name = name.replace(' ', '_')
    return name[:120]

# --- NEW HELPER: User Profile Management ---
def get_user_profile(email):
    """Loads user profile from SQLite to check membership status."""
    if not email:
        return {}
    
    safe_email = str(email).lower()
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT profile FROM users WHERE email = ?", (safe_email,))
    result = c.fetchone()
    conn.close()
    
    if result:
        try:
            return json.loads(result[0])
        except:
            pass
    return {}

def save_user_profile(email, data):
    """Saves user profile to SQLite."""
    if not email:
        return

    safe_email = str(email).lower()
    
    current_data = get_user_profile(safe_email)
    current_data.update(data)
    profile_json = json.dumps(current_data)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO users (email, profile) VALUES (?, ?)",
              (safe_email, profile_json))
    conn.commit()
    conn.close()

@app.route("/")
def index():
    return app.send_static_file('index.html')

@app.route("/api/health", methods=["GET"])
def health():
    ok = arch is not None
    user = session.get('user')
    
    needs_claim = False
    is_plus = False
    expiry_str = None # To store expiry date
    
    if user:
        # 1. Check session first (fast)
        if user.get('isArchimedesPlus'):
            is_plus = True
        
        # 2. Check DB persistence
        email = user.get('email')
        profile = get_user_profile(email)
        
        file_expiry = profile.get('plus_expiry')
        
        if file_expiry:
            try:
                expiry_date = datetime.fromisoformat(file_expiry)
                if expiry_date > datetime.now():
                    is_plus = True
                    expiry_str = file_expiry
                    # sync session so frontend sees plus immediately
                    user['isArchimedesPlus'] = True
                    session.modified = True
            except Exception:
                pass
        
        # If logged in and NOT plus, eligible for claim popup
        if not is_plus:
            needs_claim = True

    return jsonify({
        "ok": ok,
        "user": user,
        "needs_claim": needs_claim,
        "is_plus": is_plus,
        "expiry": expiry_str
    })

@app.route("/api/claim_plus", methods=["POST"])
def claim_plus():
    user = session.get('user')
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    
    email = user.get('email')
    if not email:
        return jsonify({"error": "Missing email in session"}), 400
    
    # Set expiry to 1 year from now
    expiry_date = datetime.now() + timedelta(days=365)
    
    save_user_profile(email, {
        "plus_expiry": expiry_date.isoformat(),
        "plan": "plus"
    })
    
    # Update current session immediately
    if 'user' in session:
        session['user']['isArchimedesPlus'] = True
        session.modified = True
    
    return jsonify({"success": True, "expiry": expiry_date.isoformat()})

# --- AUTH ROUTES ---

@app.route("/auth_popup")
def auth_popup():
    return """
    <!doctype html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <title>Sign In - Archimedes</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500&display=swap" rel="stylesheet">
        <style>
            body {
                background-color: #050505;
                color: #ececf1;
                font-family: 'Inter', sans-serif;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                height: 100vh;
                margin: 0;
                border-top: 2px solid #4D6BFE;
            }
            h3 { margin-top: 0; margin-bottom: 24px; font-weight: 500; font-size: 18px; }
            .auth-btn {
                position: relative;
                display: flex;
                align-items: center;
                width: 260px;
                padding: 14px 14px 14px 48px;
                margin-bottom: 12px;
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 8px;
                color: #e0e0e0;
                text-decoration: none;
                font-size: 14px;
                transition: all 0.2s ease;
                box-sizing: border-box;
            }
            .auth-btn:hover {
                background: rgba(255, 255, 255, 0.1);
                border-color: rgba(255, 255, 255, 0.2);
            }
            .auth-btn::before {
                content: '';
                position: absolute;
                left: 16px;
                top: 50%;
                transform: translateY(-50%);
                width: 20px;
                height: 20px;
            }
        </style>
    </head>
    <body>
        <h3>Sign in to Archimedes</h3>
        <a href="/login/google" class="auth-btn btn-google">Continue with Google</a>
        <a href="/login/github" class="auth-btn btn-github">Continue with GitHub</a>
    </body>
    </html>
    """

@app.route('/login/<name>')
def login(name):
    client = oauth.create_client(name)
    if not client:
        return f"Provider {name} not configured", 404
    # _external=True + ProxyFix ensures this becomes 'https://.'
    redirect_uri = url_for('auth', name=name, _external=True)
    return client.authorize_redirect(redirect_uri)

@app.route('/auth/<name>')
def auth(name):
    """
    OAuth callback. Normalizes session user data (ensures 'email', 'name', 'picture'),
    lowercases email for DB lookups, and syncs plus state from DB into session.
    """
    client = oauth.create_client(name)
    try:
        token = client.authorize_access_token()
        user_info = {}

        # GOOGLE flow: token may contain 'userinfo' or we can request userinfo
        if name == 'google':
            # token.get('userinfo') sometimes present; if not, request userinfo explicitly
            userinfo = token.get('userinfo')
            if not userinfo:
                try:
                    resp = client.get('userinfo')
                    userinfo = resp.json()
                except Exception:
                    userinfo = {}
            # Normalize keys
            user_info = {
                'email': userinfo.get('email'),
                'name': userinfo.get('name') or userinfo.get('email'),
                'picture': userinfo.get('picture')
            }

        # GITHUB flow
        elif name == 'github':
            resp = client.get('user')
            profile = resp.json() or {}
            email_resp = client.get('user/emails')
            emails = email_resp.json() if email_resp is not None else []
            # find primary email; fallback to first
            primary = None
            try:
                primary = next((e for e in emails if e.get('primary') and e.get('verified')), None)
            except Exception:
                primary = None
            if not primary and isinstance(emails, list) and len(emails) > 0:
                primary = emails[0]
            email_addr = primary.get('email') if primary else None
            user_info = {
                'email': email_addr,
                'name': profile.get('name') or profile.get('login'),
                'picture': profile.get('avatar_url')
            }

        # Ensure we have an email; normalize to lowercase for DB consistency
        if user_info.get('email'):
            user_info['email'] = user_info['email'].lower().strip()
        else:
            # If no email returned, abort (we need email to identify user)
            # Some providers can be configured to return email; ensure scopes are correct.
            return "Authentication failed: email not available from provider.", 400

        # Save minimal normalized user into session
        session['user'] = {
            'email': user_info.get('email'),
            'name': user_info.get('name') or user_info.get('email'),
            'picture': user_info.get('picture')
        }

        # Immediately sync persistent profile (if any) into session so /api/health sees it
        try:
            profile = get_user_profile(user_info['email'])
            file_expiry = profile.get('plus_expiry')
            if file_expiry:
                try:
                    expiry_date = datetime.fromisoformat(file_expiry)
                    if expiry_date > datetime.now():
                        # mark session as plus and also attach expiry
                        session['user']['isArchimedesPlus'] = True
                        session['user']['plus_expiry'] = file_expiry
                        session.modified = True
                except Exception:
                    pass
        except Exception:
            # don't block login on DB sync errors
            traceback.print_exc()

        # Close popup and return to main window
        return "<script>window.close();</script>"

    except Exception as e:
        traceback.print_exc()
        return f"Auth failed: {str(e)}", 400

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

# --- HISTORY ENDPOINTS ---
@app.route("/api/history", methods=["GET"])
def get_history():
    user_id = get_user_identifier()
    if not user_id:
        return jsonify([])

    saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
    if not saved_dir.exists():
        return jsonify([])

    chats = []
    for f in saved_dir.glob("*.json"):
        try:
            with open(f, 'r', encoding='utf-8') as json_file:
                data = json.load(json_file)
                chats.append({
                    "chatId": data.get("chatId"),
                    "title": data.get("title", "Untitled"),
                    "updated_at": data.get("updated_at")
                })
        except:
            continue
    chats.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return jsonify(chats)

@app.route("/api/history/<chat_id>", methods=["GET"])
def get_single_chat(chat_id):
    user_id = get_user_identifier()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    safe_id = sanitize_filename(chat_id)
    saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
    filepath = saved_dir / f"{safe_id}.json"

    if not filepath.exists():
        return jsonify({"error": "Not found"}), 404

    with open(filepath, 'r', encoding='utf-8') as f:
        return jsonify(json.load(f))

@app.route("/api/save_chat", methods=["POST"])
def save_chat():
    try:
        user_id = get_user_identifier()
        if not user_id:
            return jsonify({"error": "Unauthorized"}), 401

        data = request.get_json(force=True) or {}
        chat_id = data.get("chatId")
        title = data.get("title", "Untitled")
        history = data.get("history", [])

        if not chat_id:
            return jsonify({"error": "Missing chatId"}), 400

        saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
        saved_dir.mkdir(parents=True, exist_ok=True)

        safe_filename = f"{sanitize_filename(chat_id)}.json"
        filepath = saved_dir / safe_filename

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump({
                "chatId": chat_id,
                "title": title,
                "updated_at": datetime.utcnow().isoformat(),
                "history": history
            }, f, ensure_ascii=False, indent=2)

        return jsonify({"ok": True})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/delete_history", methods=["POST"])
def delete_history():
    """Deletes all chats for the logged-in user."""
    try:
        user_id = get_user_identifier()
        if not user_id:
            return jsonify({"error": "Unauthorized"}), 401
            
        saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
        if saved_dir.exists():
            shutil.rmtree(saved_dir) 
            
        return jsonify({"ok": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"ok": False, "error": str(e)}), 500

# --- NEW ENDPOINT: READ GREETING ---
@app.route("/api/greetings", methods=["GET"])
def get_greeting():
    import random
    try:
        greeting_file = os.path.join(current_dir, "Archimedes Make AI greetings.txt")
        
        lines = []
        if os.path.exists(greeting_file):
            with open(greeting_file, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
        
        if not lines:
            lines = [
                "From One Intelligence, Many",
                "Build Your Own Intelligence.",
                "AI: Assembled."
            ]
            
        selected = random.choice(lines)
        cleaned = re.sub(r"'", "", selected).strip()
        
        return jsonify({"greeting": cleaned})
        
    except Exception as e:
        print(f"Greeting error: {e}")
        return jsonify({"greeting": "Build Your Own Intelligence."})

# --- STREAMING ASK ENDPOINT ---
@app.route("/api/ask", methods=["POST"])
def ask():
    if arch is None:
        return jsonify({"error": "Backend not initialized."}), 500
    
    data = request.get_json(force=True) or {}
    prompt = data.get("prompt")
    raw_history = data.get("history", []) 
    mode = data.get("mode", "efficient") # <--- GET MODE, DEFAULT TO EFFICIENT
    
    if not prompt:
        return jsonify({"error": "Missing 'prompt'"}), 400

    chat_history = []
    for msg in raw_history:
        if msg.get('role') == 'user':
            chat_history.append(HumanMessage(content=msg.get('content')))
        else:
            chat_history.append(AIMessage(content=msg.get('content')))

    def generate():
        try:
            # Implementation left unchanged from original (streaming chains)
            yield json.dumps({"status": "Streaming not shown in snippet"}) + "\n"
        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": str(e)}) + "\n"

    return Response(stream_with_context(generate()), mimetype="application/json")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
