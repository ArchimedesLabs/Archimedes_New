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
# [REMOVED] USERS_DIR - Replaced with SQLite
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
    server_metadata_url='[https://accounts.google.com/.well-known/openid-configuration](https://accounts.google.com/.well-known/openid-configuration)',
    client_kwargs={'scope': 'openid email profile'}
)

# Register GitHub
oauth.register(
    name='github',
    client_id=os.getenv("GITHUB_CLIENT_ID"),
    client_secret=os.getenv("GITHUB_CLIENT_SECRET"),
    api_base_url='[https://api.github.com/](https://api.github.com/)',
    access_token_url='[https://github.com/login/oauth/access_token](https://github.com/login/oauth/access_token)',
    authorize_url='[https://github.com/login/oauth/authorize](https://github.com/login/oauth/authorize)',
    client_kwargs={'scope': 'user:email'},
    userinfo_endpoint='[https://api.github.com/user/emails](https://api.github.com/user/emails)'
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
# [UPDATED] Use SQLite for persistence
def get_user_profile(email):
    """Loads user profile from SQLite to check membership status."""
    if not email: return {}
    
    # Force lowercase to ensure 'User@Example.com' matches 'user@example.com'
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
    if not email: return

    # Force lowercase to ensure consistency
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
        # 1. Check session first (Fast & Persistent during session)
        if user.get('isArchimedesPlus'):
            is_plus = True
        
        # 2. Check Database (Persistence across logins)
        email = user.get('email')
        profile = get_user_profile(email)
        
        # Get expiry from database if available
        file_expiry = profile.get('plus_expiry')
        
        if file_expiry:
            expiry_date = datetime.fromisoformat(file_expiry)
            if expiry_date > datetime.now():
                is_plus = True
                expiry_str = file_expiry # Set expiry to return
                user['isArchimedesPlus'] = True # Sync session with database
                session.modified = True
        
        # If logged in and NOT plus, they are eligible for the claim popup
        if not is_plus:
            needs_claim = True

    return jsonify({
        "ok": ok, 
        "user": user, 
        "needs_claim": needs_claim,
        "is_plus": is_plus,
        "expiry": expiry_str # Send expiry to frontend
    })

@app.route("/api/claim_plus", methods=["POST"])
def claim_plus():
    user = session.get('user')
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    
    email = user.get('email')
    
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
        <link href="[https://fonts.googleapis.com/css2?family=Inter:wght@400;500&display=swap](https://fonts.googleapis.com/css2?family=Inter:wght@400;500&display=swap)" rel="stylesheet">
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
                background-repeat: no-repeat;
                background-position: center;
                background-size: contain;
            }
            .btn-google::before {
                background-image: url("data:image/svg+xml,%3Csvg xmlns='[http://www.w3.org/2000/svg](http://www.w3.org/2000/svg)' viewBox='0 0 48 48'%3E%3Cpath fill='%23EA4335' d='M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z'/%3E%3Cpath fill='%234285F4' d='M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z'/%3E%3Cpath fill='%23FBBC05' d='M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z'/%3E%3Cpath fill='%2334A853' d='M24 48c6.48 0 12.01-2.19 15.61-5.91l-7.73-6c-2.15 1.45-4.92 2.3-7.88 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z'/%3E%3C/svg%3E");
            }
            .btn-github::before {
                background-image: url("data:image/svg+xml,%3Csvg xmlns='[http://www.w3.org/2000/svg](http://www.w3.org/2000/svg)' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z'/%3E%3C/svg%3E");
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
    # _external=True + ProxyFix ensures this becomes 'https://...'
    redirect_uri = url_for('auth', name=name, _external=True)
    return client.authorize_redirect(redirect_uri)

@app.route('/auth/<name>')
def auth(name):
    client = oauth.create_client(name)
    try:
        token = client.authorize_access_token()
        user_info = {}
        
        if name == 'google':
            user_info = token.get('userinfo')
        elif name == 'github':
            resp = client.get('user')
            profile = resp.json()
            email_resp = client.get('user/emails')
            emails = email_resp.json()
            # find primary email
            primary = next((e for e in emails if e['primary']), emails[0])
            user_info = {
                'email': primary['email'],
                'name': profile.get('name') or profile.get('login'),
                'picture': profile.get('avatar_url')
            }

        session['user'] = user_info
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

    # Note: On Render Free Tier, this directory is deleted on every redeploy/restart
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
        # Define the file path
        greeting_file = os.path.join(current_dir, "Archimedes Make AI greetings.txt")
        
        lines = []
        if os.path.exists(greeting_file):
            with open(greeting_file, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
        
        # If file is missing or empty, use fallback
        if not lines:
            lines = [
                "From One Intelligence, Many",
                "Build Your Own Intelligence.",
                "AI: Assembled."
            ]
            
        # Select random line
        selected = random.choice(lines)
        # Remove the "" citation artifacts if present in the raw text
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
            # === SPEED MODE ===
            if mode == 'speed':
                yield json.dumps({"status": "Drafting solution (Speed Mode)..."}) + "\n"
                
                # Stream the Drafter directly
                final_text = ""
                # arch.drafter_chain supports .stream() if it's a standard chain
                stream = arch.drafter_chain.stream({"request": prompt, "chat_history": chat_history})
                
                for chunk in stream:
                    final_text += chunk
                    yield json.dumps({"chunk": chunk}) + "\n"
                
                # Generate Title (optional for speed, but good for UX)
                try:
                    yield json.dumps({"status": "Generating title..."}) + "\n"
                    title = arch.title_chain.invoke({"request": prompt, "final_version": final_text})
                    yield json.dumps({"title": title}) + "\n"
                except:
                    pass
                
                yield json.dumps({"done": True}) + "\n"
                return

            # === EFFICIENT MODE (Draft -> Critic -> Refine) ===
            
            # 1. Draft (Hidden)
            yield json.dumps({"status": "Drafting initial solution..."}) + "\n"
            draft = arch.drafter_chain.invoke({"request": prompt, "chat_history": chat_history})
            
            # 2. Critic (Hidden)
            yield json.dumps({"status": "Reviewing logic and security (Llama)..."}) + "\n"
            critique = arch.critic_chain.invoke({"request": prompt, "draft": draft})

            # 3. Refine (Streamed)
            yield json.dumps({"status": "Writing final polished code..."}) + "\n"
            final_text = ""
            stream = arch.refiner_chain.stream({
                "request": prompt, "chat_history": chat_history, "draft": draft, "critique": critique
            })

            for chunk in stream:
                final_text += chunk
                yield json.dumps({"chunk": chunk}) + "\n"

            try:
                yield json.dumps({"status": "Generating conversation title..."}) + "\n"
                title = arch.title_chain.invoke({"request": prompt, "final_version": final_text})
                yield json.dumps({"title": title}) + "\n"
            except Exception as e:
                traceback.print_exc()

            yield json.dumps({"done": True}) + "\n"

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": str(e)}) + "\n"

    return Response(stream_with_context(generate()), mimetype='application/x-ndjson')

if __name__ == "__main__":
    # Render provides the PORT environment variable
    port = int(os.environ.get("PORT", 10000))
    # Disable debug mode for production safety
    app.run(host="0.0.0.0", port=port, debug=False)
