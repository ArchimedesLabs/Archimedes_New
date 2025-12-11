import os
import json
import traceback
import pathlib
import re
import shutil
import time
from flask import Flask, request, jsonify, redirect, url_for, session, Response, stream_with_context, make_response
from flask_cors import CORS
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from datetime import datetime, timedelta
# [CRITICAL FOR RENDER] Import ProxyFix to handle HTTPS behind a proxy
from werkzeug.middleware.proxy_fix import ProxyFix
# Import MongoDB Client
from pymongo import MongoClient

# Load environment variables
load_dotenv()

# --- MEMBERSHIP STORE LOGIC (CLOUD DATABASE) ---
try:
    mongo_uri = os.getenv("MONGO_URI")
    if not mongo_uri:
        raise Exception("No MONGO_URI found")

    client = MongoClient(mongo_uri)
    db = client.get_database("archimedes_db")
    members_collection = db.members

    def add_member(email, expiry_iso, name=None, note=None):
        members_collection.delete_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        new_member = {
            "email": email, 
            "expiry": expiry_iso, 
            "name": name, 
            "note": note, 
            "updated_at": datetime.utcnow().isoformat()
        }
        members_collection.insert_one(new_member)
        new_member.pop('_id', None)
        return new_member

    def get_member(email):
        member = members_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        if member:
            member.pop('_id', None) 
        return member

    def remove_member(email):
        result = members_collection.delete_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        return result.deleted_count > 0

    def list_members():
        members = list(members_collection.find())
        for m in members:
            m.pop('_id', None)
        return members

except Exception as e:
    # --- FALLBACK: LOCAL FILE SYSTEM ---
    MEMBERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'members.json')

    def _load_members():
        if not os.path.exists(MEMBERS_FILE): return []
        try:
            with open(MEMBERS_FILE, 'r', encoding='utf-8') as f: return json.load(f)
        except: return []

    def _save_members(members):
        try:
            with open(MEMBERS_FILE, 'w', encoding='utf-8') as f: json.dump(members, f, indent=2)
        except Exception: pass

    def add_member(email, expiry_iso, name=None, note=None):
        members = _load_members()
        members = [m for m in members if m.get('email', '').lower() != email.lower()]
        new_member = {"email": email, "expiry": expiry_iso, "name": name, "note": note, "updated_at": datetime.utcnow().isoformat()}
        members.append(new_member)
        _save_members(members)
        return new_member

    def get_member(email):
        members = _load_members()
        return next((m for m in members if m.get('email', '').lower() == email.lower()), None)

    def remove_member(email):
        members = _load_members()
        initial_len = len(members)
        members = [m for m in members if m.get('email', '').lower() != email.lower()]
        if len(members) < initial_len:
            _save_members(members)
            return True
        return False
        
    def list_members():
        return _load_members()

# --- FOLDER CONFIGURATION ---
current_dir = os.path.dirname(os.path.abspath(__file__))
frontend_dir = os.path.join(os.path.dirname(current_dir), 'frontend')

app = Flask(__name__, static_folder=frontend_dir, static_url_path='')
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev_secret_key_change_this')
CORS(app, origins=["http://localhost:3000", "http://localhost:8000", "https://*.onrender.com"], supports_credentials=True)

try:
    import Archimedes as arch
except Exception as e:
    arch = None
    print("Error importing Archimedes module:", e)

# --- OAuth Configuration ---
oauth = OAuth(app)
oauth.register(name='google', client_id=os.getenv("GOOGLE_CLIENT_ID"), client_secret=os.getenv("GOOGLE_CLIENT_SECRET"), server_metadata_url='https://accounts.google.com/.well-known/openid-configuration', client_kwargs={'scope': 'openid email profile'})
oauth.register(name='github', client_id=os.getenv("GITHUB_CLIENT_ID"), client_secret=os.getenv("GITHUB_CLIENT_SECRET"), api_base_url='https://api.github.com/', access_token_url='https://github.com/login/oauth/access_token', authorize_url='https://github.com/login/oauth/authorize', client_kwargs={'scope': 'user:email'}, userinfo_endpoint='https://api.github.com/user/emails')

def sanitize_filename(name: str):
    name = re.sub(r'[^A-Za-z0-9\-_ ]+', '', str(name)).strip()
    return name[:120].replace(' ', '_')

def get_user_identifier():
    user = session.get('user')
    return user.get('email') if user else None

@app.route("/")
def index():
    return app.send_static_file('index.html')

@app.route("/api/health", methods=["GET"])
def health():
    ok = arch is not None
    user = session.get('user')
    return make_response(jsonify({"ok": ok, "user": user, "is_plus": True}))

@app.route("/auth_popup")
def auth_popup():
    return """
    <!doctype html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Sign In - Archimedes</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
        <style>
            body {
                background-color: #161618;
                color: #ececf1;
                font-family: 'Inter', -apple-system, sans-serif;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                height: 100vh;
                margin: 0;
            }
            h3 { 
                margin-bottom: 24px; 
                font-weight: 600; 
                font-size: 20px;
                letter-spacing: -0.5px;
            }
            .btn-auth {
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 12px;
                width: 260px;
                padding: 12px;
                margin-bottom: 12px;
                background-color: #252526;
                border: 1px solid rgba(255,255,255,0.1);
                border-radius: 8px;
                color: #fff;
                text-decoration: none;
                font-size: 14px;
                font-weight: 500;
                transition: all 0.2s;
                cursor: pointer;
            }
            .btn-auth:hover { 
                background-color: #2a2a2f; 
                border-color: rgba(255,255,255,0.2); 
            }
            .icon { width: 20px; height: 20px; }
        </style>
    </head>
    <body>
        <h3>Sign in to Archimedes</h3>
        
        <a href="/login/google" class="btn-auth">
            <svg class="icon" viewBox="0 0 24 24">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
            </svg>
            <span>Sign in with Google</span>
        </a>

        <a href="/login/github" class="btn-auth">
            <svg class="icon" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
            </svg>
            <span>Sign in with GitHub</span>
        </a>
    </body>
    </html>
    """

@app.route('/login/<name>')
def login(name):
    client = oauth.create_client(name)
    if not client: return f"Provider {name} not configured", 404
    redirect_uri = url_for('auth', name=name, _external=True)
    return client.authorize_redirect(redirect_uri)

@app.route('/auth/<name>')
def auth(name):
    client = oauth.create_client(name)
    try:
        token = client.authorize_access_token()
        user_info = {}
        if name == 'google':
            userinfo = token.get('userinfo') or client.get('userinfo').json()
            user_info = {'email': userinfo.get('email'), 'name': userinfo.get('name'), 'picture': userinfo.get('picture')}
        elif name == 'github':
            profile = client.get('user').json()
            emails = client.get('user/emails').json()
            primary = next((e for e in emails if e.get('primary')), emails[0])
            user_info = {'email': primary.get('email'), 'name': profile.get('name') or profile.get('login'), 'picture': profile.get('avatar_url')}
        
        session.permanent = True
        session['user'] = user_info
        return "<script>window.close();</script>"
    except Exception as e:
        return f"Auth failed: {str(e)}", 400

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

@app.route("/api/history", methods=["GET"])
def get_history():
    user_id = get_user_identifier()
    if not user_id: return jsonify([])
    saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
    if not saved_dir.exists(): return jsonify([])
    chats = []
    for f in saved_dir.glob("*.json"):
        try:
            with open(f, 'r') as json_file:
                data = json.load(json_file)
                chats.append({"chatId": data.get("chatId"), "title": data.get("title", "Untitled")})
        except: continue
    return jsonify(chats)

@app.route("/api/history/<chat_id>", methods=["GET"])
def get_single_chat(chat_id):
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    filepath = pathlib.Path("./saved_chats") / sanitize_filename(user_id) / f"{sanitize_filename(chat_id)}.json"
    if not filepath.exists(): return jsonify({"error": "Not found"}), 404
    with open(filepath, 'r') as f: return jsonify(json.load(f))

@app.route("/api/save_chat", methods=["POST"])
def save_chat():
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(force=True)
    saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
    saved_dir.mkdir(parents=True, exist_ok=True)
    with open(saved_dir / f"{sanitize_filename(data.get('chatId'))}.json", "w") as f:
        json.dump(data, f, indent=2)
    return jsonify({"ok": True})

@app.route("/api/delete_history", methods=["POST"])
def delete_history():
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    saved_dir = pathlib.Path("./saved_chats") / sanitize_filename(user_id)
    if saved_dir.exists(): shutil.rmtree(saved_dir)
    return jsonify({"ok": True})

@app.route("/api/greetings", methods=["GET"])
def get_greeting():
    import random
    try:
        greeting_file = os.path.join(current_dir, "greetings.txt")
        options = []
        if os.path.exists(greeting_file):
            with open(greeting_file, "r", encoding="utf-8") as f:
                options = [line.strip() for line in f if line.strip()]
        
        if not options:
            defaults = ["What If - Upside Down", "What If - Mirror World", "ZERO GRAVITY", "How can I assist you today?"]
            options = defaults + ["How can I assist you today?"] * 6
            
        selected_line = random.choice(options)
        parts = selected_line.split("--")
        main_text = parts[0].strip()
        sub_text = parts[1].strip() if len(parts) > 1 else ""

        return jsonify({"greeting": main_text, "subtext": sub_text})
        
    except Exception as e:
        print(f"Error loading greetings: {e}")
        return jsonify({"greeting": "How can I assist you today?", "subtext": ""})

@app.route("/api/ask", methods=["POST"])
def ask():
    if arch is None:
        return jsonify({"error": "Backend not initialized."}), 500
    
    data = request.get_json(force=True) or {}
    prompt = data.get("prompt")
    history = data.get("history", [])
    
    if not prompt: return jsonify({"error": "Missing 'prompt'"}), 400

    def generate():
        try:
            # Format history string for models (Last 8 messages to keep context window manageable)
            history_str = ""
            if history:
                for msg in history[-8:]:
                    role = "USER" if msg.get('role') == 'user' else "AI"
                    content = msg.get('content', '')
                    history_str += f"{role}: {content}\n\n"

            # 1. Router Step: Decide Intent and Refine Prompt
            router_raw = ""
            intent = "CHAT"
            final_prompt = prompt
            
            try:
                # Pass history to router so it understands context
                for chunk in arch.router_chain.stream({"request": prompt[:1500], "history": history_str}):
                    router_raw += chunk
                    yield json.dumps({"thinking": chunk}) + "\n"
                
                clean_json = router_raw.replace('```json', '').replace('```', '').strip()
                parsed_router = json.loads(clean_json)
                
                intent = parsed_router.get("intent", "CHAT").upper()
                final_prompt = parsed_router.get("refined_prompt", prompt)
                
                # Send title to frontend to update UI
                yield json.dumps({"title": parsed_router.get("title", "Conversation")}) + "\n"
                
            except Exception as e:
                print("Router error:", e)
                # Fallback to defaults if router output is malformed
                intent = "CHAT"
                final_prompt = prompt

            # 2. Execution Step: Select Specialist
            yield json.dumps({"status": f"Calling {intent} specialist..."}) + "\n"
            
            # Select appropriate chain, default to CHAT if intent not found
            selected_chain = arch.chains.get(intent, arch.chains["CHAT"])
            
            # Pass formattted history string to specialist
            for chunk in selected_chain.stream({"request": final_prompt, "history": history_str}):
                yield json.dumps({"chunk": chunk}) + "\n"

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": str(e)}) + "\n"

    response = Response(stream_with_context(generate()), mimetype="application/json")
    return response

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)))