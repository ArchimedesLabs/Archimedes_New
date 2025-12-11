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
        # Fallback to local if no URI provided
        raise Exception("No MONGO_URI found in environment variables.")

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
        if not os.path.exists(MEMBERS_FILE):
            return []
        try:
            with open(MEMBERS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return []

    def _save_members(members):
        try:
            with open(MEMBERS_FILE, 'w', encoding='utf-8') as f:
                json.dump(members, f, indent=2)
        except Exception:
            pass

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
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Sign In</title><style>body{background:#050505;color:#ececf1;font-family:sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh}a{color:#fff;text-decoration:none;border:1px solid #333;padding:10px 20px;margin:5px;border-radius:5px}</style></head><body><h3>Sign in</h3><a href="/login/google">Google</a><a href="/login/github">GitHub</a></body></html>"""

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
        # 1. Define the path to greetings.txt
        greeting_file = os.path.join(current_dir, "greetings.txt")
        options = []
        
        # 2. Try to read from file
        if os.path.exists(greeting_file):
            with open(greeting_file, "r", encoding="utf-8") as f:
                options = [line.strip() for line in f if line.strip()]
        
        # 3. If file is missing or empty, fallback to defaults + Easter Eggs
        if not options:
            defaults = [
                "What If - Upside Down", 
                "What If - Mirror World", 
                "ZERO GRAVITY", 
                "How can I assist you today?"
            ]
            # Weigh standard greeting higher so Easter eggs are rare
            options = defaults + ["How can I assist you today?"] * 6
            
        selected_line = random.choice(options)
        
        # Split by '--' to separate main greeting from subtext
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
            # 1. Router Step
            router_raw = ""
            intent = "CHAT"
            try:
                for chunk in arch.router_chain.stream({"request": prompt[:1000]}):
                    router_raw += chunk
                    yield json.dumps({"thinking": chunk}) + "\n"
                
                clean_json = router_raw.replace('```json', '').replace('```', '').strip()
                parsed_router = json.loads(clean_json)
                intent = parsed_router.get("intent", "CHAT").upper()
                yield json.dumps({"title": parsed_router.get("title", "Conversation")}) + "\n"
                
            except Exception:
                intent = "CHAT"

            # 2. Execution Step
            if intent == "CODE":
                yield json.dumps({"status": "Generating code..."}) + "\n"
                for chunk in arch.coder_chain.stream({"request": prompt, "history": str(history)}):
                    yield json.dumps({"chunk": chunk}) + "\n"
            else:
                yield json.dumps({"status": "Thinking..."}) + "\n"
                for chunk in arch.chat_chain.stream({"request": prompt, "history": str(history)}):
                    yield json.dumps({"chunk": chunk}) + "\n"

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": str(e)}) + "\n"

    response = Response(stream_with_context(generate()), mimetype="application/json")
    return response

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)))