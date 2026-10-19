import os
import json
import traceback
import pathlib
import re
import shutil
import time
import threading
import tempfile
import zlib
import asyncio
import io
import requests  # <--- NEW IMPORT
import edge_tts
import gridfs
from bson.objectid import ObjectId
from flask import Flask, request, jsonify, redirect, url_for, session, Response, stream_with_context, make_response, send_file
from flask_cors import CORS
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from datetime import datetime
from werkzeug.middleware.proxy_fix import ProxyFix
from pymongo import MongoClient
# Load environment variables
load_dotenv()

# --- CONFIGURATION & UTILS ---
current_dir = os.path.dirname(os.path.abspath(__file__))
frontend_dir = os.path.join(os.path.dirname(current_dir), 'frontend')
saved_chats_dir = pathlib.Path("./saved_chats")
saved_chats_dir.mkdir(parents=True, exist_ok=True)

def sanitize_filename(name: str):
    name = re.sub(r'[^A-Za-z0-9\-_ ]+', '', str(name)).strip()
    return name[:120].replace(' ', '_')

# --- DB SHARDING MANAGER ---

class MongoRouter:
    """
    Manages connections to multiple MongoDB URIs.
    """
    def __init__(self):
        self.clients = []
        env_keys = ["MONGO_URI", "MONGO_URI_1", "MONGO_URI_2"]
        
        print("--- [Archimedes] Initializing Database Shards ---")
        for key in env_keys:
            uri = os.getenv(key)
            if uri:
                try:
                    client = MongoClient(uri, serverSelectionTimeoutMS=2000)
                    client.server_info() # Trigger connection check
                    self.clients.append(client)
                    print(f">> Connected to Shard: {key}")
                except Exception as e:
                    print(f">> Failed to connect to Shard {key}: {e}")
        
        if not self.clients:
            print(">> WARNING: No MongoDB connections available. Falling back to local file storage.")

    def get_write_db(self, user_identifier):
        """Returns the SPECIFIC database for WRITING new data (Consistent Hashing)."""
        if not self.clients or not user_identifier:
            return None
        try:
            uid_str = str(user_identifier)
            shard_index = zlib.crc32(uid_str.encode('utf-8')) % len(self.clients)
            return self.clients[shard_index].get_database("archimedes_db")
        except Exception as e:
            print(f">> Error calculating shard: {e}")
            return None

    def get_all_dbs(self):
        """Returns ALL databases for READING (Search everywhere)."""
        return [c.get_database("archimedes_db") for c in self.clients]

mongo_router = MongoRouter()

# --- MANAGER CLASSES ---

class MembershipManager:
    def __init__(self):
        self.file_lock = threading.Lock() 
        self.local_file = os.path.join(current_dir, 'members.json')

    def _load_local(self):
        if not os.path.exists(self.local_file): return []
        try:
            with self.file_lock:
                with open(self.local_file, 'r', encoding='utf-8') as f: return json.load(f)
        except: return []

    def _save_local(self, members):
        try:
            with self.file_lock:
                fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(self.local_file), text=True)
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(members, f, indent=2)
                os.replace(tmp_path, self.local_file)
        except Exception as e:
            print(f"Error saving members locally: {e}")

    def add_member(self, email, expiry_iso, name=None, note=None):
        new_member = {
            "email": email, "expiry": expiry_iso, "name": name, 
            "note": note, "updated_at": datetime.utcnow().isoformat()
        }
        
        # Write to the assigned shard
        try:
            db = mongo_router.get_write_db(email)
            if db is not None:
                collection = db.members
                collection.update_one(
                    {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}},
                    {"$set": new_member},
                    upsert=True
                )
                return new_member
        except Exception as e:
            print(f"Membership Mongo Error: {e}, falling back to local.")
        
        members = self._load_local()
        members = [m for m in members if m.get('email', '').lower() != email.lower()]
        members.append(new_member)
        self._save_local(members)
        return new_member

class ChatHistoryManager:
    def get_user_dir(self, user_id):
        if not user_id: return None
        try:
            user_path = saved_chats_dir / sanitize_filename(user_id)
            user_path.mkdir(parents=True, exist_ok=True)
            return user_path
        except Exception as e:
            print(f">> Error creating user directory: {e}")
            return None

    def get_list(self, user_id):
        if not user_id: return []
        
        all_chats = []
        
        # 1. READ FROM ALL SHARDS
        try:
            dbs = mongo_router.get_all_dbs()
            if dbs:
                for db in dbs:
                    try:
                        cursor = db.chats.find(
                            {"user_id": user_id},
                            {"chatId": 1, "title": 1, "updated_at": 1, "pinned": 1, "_id": 0}
                        )
                        all_chats.extend(list(cursor))
                    except Exception as e:
                        print(f"Error fetching list from a shard: {e}")
        except Exception as e:
            print(f">> Global Mongo Read Error: {e}")

        # 2. READ FROM LOCAL FILES
        user_path = self.get_user_dir(user_id)
        if user_path:
            for f in user_path.glob("*.json"):
                try:
                    with open(f, 'r', encoding='utf-8') as json_file:
                        data = json.load(json_file)
                        if not any(c['chatId'] == data.get("chatId") for c in all_chats):
                            all_chats.append({
                                "chatId": data.get("chatId"), 
                                "title": data.get("title", "Untitled"),
                                "updated_at": data.get("updated_at", ""),
                                "pinned": data.get("pinned", False)
                            })
                except: continue
        
        unique_chats = {c['chatId']: c for c in all_chats}.values()
        sorted_chats = sorted(unique_chats, key=lambda x: x.get("updated_at", ""), reverse=True)
        
        return sorted_chats

    def get_chat(self, user_id, chat_id):
        if not user_id: return None

        # 1. SEARCH ALL SHARDS
        dbs = mongo_router.get_all_dbs()
        if dbs:
            for db in dbs:
                try:
                    chat = db.chats.find_one(
                        {"user_id": user_id, "chatId": chat_id},
                        {"_id": 0}
                    )
                    if chat: return chat
                except Exception:
                    continue

        # 2. Fallback to Files
        user_path = self.get_user_dir(user_id)
        if not user_path: return None
        filepath = user_path / f"{sanitize_filename(chat_id)}.json"
        if not filepath.exists(): return None
        with open(filepath, 'r', encoding='utf-8') as f: return json.load(f)

    def save_chat(self, user_id, data):
        if not user_id: return False
        try:
            data['user_id'] = user_id
        except Exception:
            return False

        save_success = False

        # 1. WRITE TO ASSIGNED SHARD
        try:
            db = mongo_router.get_write_db(user_id)
            if db is not None:
                db.chats.update_one(
                    {"user_id": user_id, "chatId": data.get("chatId")},
                    {"$set": data},
                    upsert=True
                )
                save_success = True
                print(f">> DEBUG: Saved chat {data.get('chatId')} to MongoDB")
        except Exception as e:
            print(f">> WARNING: MongoDB Save Failed ({e}). Attempting local backup...")
            save_success = False

        # 2. Fallback to Files
        if not save_success:
            try:
                user_path = self.get_user_dir(user_id)
                if user_path:
                    filepath = user_path / f"{sanitize_filename(data.get('chatId'))}.json"
                    tmp_path = filepath.with_suffix('.tmp')
                    
                    with open(tmp_path, 'w', encoding='utf-8') as f:
                        json.dump(data, f, indent=2)
                    tmp_path.replace(filepath)
                    print(f">> DEBUG: Saved chat {data.get('chatId')} to Local File")
                    save_success = True
            except Exception as e:
                print(f">> CRITICAL: Local File Save Failed: {e}")
                save_success = False

        return save_success

    def delete_all(self, user_id):
        if not user_id: return False
        success = False

        dbs = mongo_router.get_all_dbs()
        if dbs:
            for db in dbs:
                try:
                    res = db.chats.delete_many({"user_id": user_id})
                    if res.deleted_count > 0: success = True
                except: pass

        user_path = self.get_user_dir(user_id)
        if user_path and user_path.exists():
            shutil.rmtree(user_path)
            success = True
            
        return success

    def delete_chat_single(self, user_id, chat_id):
        if not user_id or not chat_id: return False
        
        # 1. DELETE FROM SHARDS
        try:
            dbs = mongo_router.get_all_dbs()
            if dbs:
                for db in dbs:
                    db.chats.delete_one({"user_id": user_id, "chatId": chat_id})
        except Exception as e:
            print(f"Error deleting from shard: {e}")

        # 2. DELETE FROM LOCAL FILES
        user_path = self.get_user_dir(user_id)
        if user_path:
            file_path = user_path / f"{sanitize_filename(chat_id)}.json"
            if file_path.exists():
                os.remove(file_path)
        
        return True

# --- APP INITIALIZATION ---

app = Flask(__name__, static_folder=frontend_dir, static_url_path='')
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev_secret_key_change_this')

CORS(app, origins=["http://localhost:3000", "http://localhost:8000", "https://*.onrender.com"], supports_credentials=True)

membership_mgr = MembershipManager()
history_mgr = ChatHistoryManager()

# --- AI ENGINE LOADING ---
arch_engine = None
try:
    import Archimedes as arch_module
    arch_engine = arch_module.ArchimedesEngine()
    print(">> Archimedes Engine: Successfully Loaded.")
except Exception as e:
    print(f"\nCRITICAL ERROR: Archimedes Engine failed to load.")
    print(f"Reason: {e}\n")
    traceback.print_exc()

# --- OAUTH ---
oauth = OAuth(app)
oauth.register(
    name='google', 
    client_id=os.getenv("GOOGLE_CLIENT_ID"), 
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"), 
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration', 
    client_kwargs={'scope': 'openid email profile'}
)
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

# --- HELPER: GET LOCATION FROM IP ---
_ip_location_cache = {}  # Simple in-process cache: {ip: location_dict or None}
_ip_cache_lock = threading.Lock()

def get_ip_location(ip_address):
    """
    Fetches location data from IP-API (Free tier).
    Returns dict: {'city': '...', 'region': '...', 'country': '...'}
    Results are cached in-process so each unique IP is only looked up once.
    """
    if ip_address in ["127.0.0.1", "localhost", "::1"]:
        return None

    with _ip_cache_lock:
        if ip_address in _ip_location_cache:
            return _ip_location_cache[ip_address]

    try:
        # 45 requests/min limit on free tier
        response = requests.get(f"http://ip-api.com/json/{ip_address}?fields=city,regionName,country", timeout=2)
        if response.status_code == 200:
            data = response.json()
            result = {
                "city": data.get("city"),
                "region": data.get("regionName"),
                "country": data.get("country")
            }
            with _ip_cache_lock:
                _ip_location_cache[ip_address] = result
            return result
    except Exception as e:
        print(f">> Location lookup failed: {e}")

    with _ip_cache_lock:
        _ip_location_cache[ip_address] = None
    return None

def get_ip_location_async(ip_address, callback):
    """Runs get_ip_location in a background thread and calls callback(result)."""
    def _run():
        callback(get_ip_location(ip_address))
    threading.Thread(target=_run, daemon=True).start()

# --- HELPER: REVERSE GEOCODE FROM BROWSER LAT/LNG ---
_reverse_geo_cache = {}  # In-process cache: {"lat,lng": {"city":..., "region":..., "country":...} or None}
_reverse_geo_lock = threading.Lock()

def reverse_geocode_latlng(lat, lng):
    """
    Reverse-geocode browser lat/lng into {city, region, country} using Nominatim.
    This matches the shape expected by the Archimedes engine's `location_data`.
    """
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except Exception:
        return None

    if abs(lat_f) < 1e-9 and abs(lng_f) < 1e-9:
        return None

    cache_key = f"{round(lat_f,2)},{round(lng_f,2)}"
    with _reverse_geo_lock:
        if cache_key in _reverse_geo_cache:
            return _reverse_geo_cache[cache_key]

    headers = {"User-Agent": "ArchimedesApp/1.0 (location-aware-replies)"}
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={
                "format": "jsonv2",
                "lat": lat_f,
                "lon": lng_f,
                "zoom": 10,
                "addressdetails": 1
            },
            headers=headers,
            timeout=3
        )

        if resp.status_code == 200:
            payload = resp.json() or {}
            addr = payload.get("address") or {}

            city = (
                addr.get("city")
                or addr.get("town")
                or addr.get("village")
                or addr.get("municipality")
                or addr.get("county")
            )
            region = (
                addr.get("state")
                or addr.get("region")
                or addr.get("province")
            )
            country = addr.get("country")

            result = {"city": city, "region": region, "country": country}
            if not any(result.values()):
                result = None

            with _reverse_geo_lock:
                _reverse_geo_cache[cache_key] = result
            return result
    except Exception as e:
        print(f">> Reverse geocode failed: {e}")

    with _reverse_geo_lock:
        _reverse_geo_cache[cache_key] = None
    return None

# --- ROUTES ---

def get_user_identifier():
    user = session.get('user')
    return user.get('email') if user else None

@app.route("/")
def index():
    return app.send_static_file('index.html')

@app.route("/chat/<chat_id>")
def chat_by_id(chat_id):
    return app.send_static_file('index.html')

@app.route("/api/health", methods=["GET"])
def health():
    ok = arch_engine is not None
    user = session.get('user')
    return make_response(jsonify({"ok": ok, "user": user}))

@app.route('/auth_popup')
def auth_popup_render():
    return """
    <!doctype html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Sign In - Archimedes</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
        <style>
            body { background-color: #161618; color: #ececf1; font-family: 'Inter', sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100vh; margin: 0; }
            h3 { margin-bottom: 24px; font-weight: 600; font-size: 20px; letter-spacing: -0.5px; }
            .btn-auth { display: flex; align-items: center; justify-content: center; gap: 12px; width: 260px; padding: 12px; margin-bottom: 12px; background-color: #252526; border: 1px solid rgba(255,255,255,0.1); border-radius: 8px; color: #fff; text-decoration: none; font-size: 14px; font-weight: 500; transition: all 0.2s; cursor: pointer; }
            .btn-auth:hover { background-color: #2a2a2f; border-color: rgba(255,255,255,0.2); }
        </style>
    </head>
    <body>
        <h3>Sign in to Archimedes</h3>
        <a href="/login/google" class="btn-auth">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
            </svg>
            <span>Sign in with Google</span>
        </a>
        <a href="/login/github" class="btn-auth">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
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
        membership_mgr.add_member(user_info['email'], expiry_iso=None, name=user_info['name'])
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
    return jsonify(history_mgr.get_list(user_id))

@app.route("/api/history/<chat_id>", methods=["GET"])
def get_single_chat(chat_id):
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    data = history_mgr.get_chat(user_id, chat_id)
    if not data: return jsonify({"error": "Not found"}), 404
    return jsonify(data)

@app.route("/api/history/<chat_id>", methods=["DELETE"])
def delete_single_chat_route(chat_id):
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    success = history_mgr.delete_chat_single(user_id, chat_id)
    return jsonify({"ok": success})

@app.route("/api/save_chat", methods=["POST"])
def save_chat():
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    try:
        data = request.get_json(force=True)
    except Exception as e:
        print(f">> Bad JSON in save_chat: {e}")
        return jsonify({"error": "Bad JSON"}), 400

    try:
        success = history_mgr.save_chat(user_id, data)
        return jsonify({"ok": success})
    except Exception as e:
        print(f">> CRITICAL ERROR in save_chat route: {e}")
        traceback.print_exc()
        return jsonify({"error": "Internal Error", "details": str(e)}), 500

@app.route("/api/delete_history", methods=["POST"])
def delete_history():
    user_id = get_user_identifier()
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    history_mgr.delete_all(user_id)
    return jsonify({"ok": True})

@app.route("/api/greetings", methods=["GET"])
def get_greeting():
    import random

    current_email = get_user_identifier()

    # --- CEO OVERRIDE ---
    if current_email == "advitwastaken@gmail.com":
        return jsonify({
            "greeting": "Hi CEO", 
            "subtext": "You are the only one smart", 
            "placeholder": "Begin Writing, its yours"
        })
    
    # --- CEO's WIFE OVERRIDE ---
    elif current_email == "kalumdari15811@gmail.com":
        # Randomly choose between the two specified roasts
        options = [
            {
                "greeting": "Welcome, Your Highness",
                "subtext": "The CEO is working hard to fund your shopping spree.",
                "placeholder": "What do we need to buy today?"
            },
            {
                "greeting": "Hello Smart Person",
                "subtext": "'s wife, Sorry you aren't",
                "placeholder": "Maybe you can type, or the door is there"
            }
        ]
        return jsonify(random.choice(options))

    # --- CMO OVERRIDE ---
    elif current_email == "guy893869@gmail.com":
        options = [
            {
                "greeting": "MR. CMO",
                "subtext": "Need a Frooti?",
                "placeholder": "Pee loon teri jhoothi jhoothi bottle se frooti"
            },
            {
                "greeting": "Never go behind a DP",
                "subtext": "If something happens to you, the app won't be developed",
                "placeholder": "maybe it will, most probably"
            },
            {
                "greeting": "🖥️",
                "subtext": "🤷‍♂️",
                "placeholder": "Mila kya"
                
            },

        ]
        return jsonify(random.choice(options))

    # --- STANDARD GREETINGS ---
    try:
        greeting_file = os.path.join(current_dir, "greetings.txt")
        options = []
        if os.path.exists(greeting_file):
            with open(greeting_file, "r", encoding="utf-8") as f:
                options = [line.strip() for line in f if line.strip()]
        if not options:
            defaults = [
                "What If - Upside Down--Australian Mode Activated.--¿uʍop ǝpısdn ǝdʎʇ noʎ uɐƆ", 
                "What If - Mirror World--Wait, who is that handsome devil?--.sedemihcrA ksA", 
                "ZERO GRAVITY--Isaac Newton has left the chat.--Catch the input box if you can!", 
                "How can I assist you today?"
            ]
            options = defaults + ["How can I assist you today?"] * 6
        
        selected_line = random.choice(options)
        parts = selected_line.split("--")
        
        # Parse all 3 parts: Greeting, Subtext, Placeholder
        greeting = parts[0].strip()
        subtext = parts[1].strip() if len(parts) > 1 else ""
        placeholder = parts[2].strip() if len(parts) > 2 else "Ask Archimedes"

        return jsonify({
            "greeting": greeting, 
            "subtext": subtext, 
            "placeholder": placeholder
        })
    except Exception:
        return jsonify({"greeting": "How can I assist you today?", "subtext": "", "placeholder": "Ask Archimedes"})

@app.route("/api/ask", methods=["POST"])
def ask():
    if arch_engine is None:
        return jsonify({"error": "AI Engine not initialized. Check server logs."}), 500

    data = request.get_json(force=True) or {}
    user_prompt = data.get("prompt", "").strip()
    history = data.get("history", [])
    mode = data.get("mode", "momentum")
    
    images = data.get("images", [])
    if not isinstance(images, list):
        images = []
    images = [img for img in images if isinstance(img, str) and img.strip()]
    image_edit = data.get("image_edit", False)
    friend_chat = data.get("friend_chat", False) is True
    always_accept_friend_proposal = (
        friend_chat
        and (get_user_identifier() or "").strip().lower() == "advitwastaken@gmail.com"
    )
    if friend_chat:
        mode = "momentum"
    tone = data.get("tone", "balanced")

    if not user_prompt and not images: return jsonify({"error": "Empty prompt"}), 400

    # Optional browser GPS location (lat/lng) from the frontend.
    client_location = data.get("location") or None
    
    # --- GET USER IP & LOCATION (non-blocking) ---
    # Handle X-Forwarded-For if behind a proxy (like Render)
    if request.headers.get('X-Forwarded-For'):
        user_ip = request.headers.get('X-Forwarded-For').split(',')[0].strip()
    else:
        user_ip = request.remote_addr

    # Warm the cache in a background thread; use cached value if already known
    with _ip_cache_lock:
        location_data = _ip_location_cache.get(user_ip, "PENDING")
    if location_data == "PENDING":
        # Not cached yet — fire a background lookup so next request benefits
        location_data = None
        get_ip_location_async(user_ip, lambda r: None)  # populate cache silently

    # If the frontend sent browser coordinates, reverse-geocode and prefer them.
    try:
        if client_location and isinstance(client_location, dict):
            lat = client_location.get("lat")
            lng = client_location.get("lng")
            if lat is not None and lng is not None:
                gps_location = reverse_geocode_latlng(lat, lng)
                if gps_location:
                    location_data = gps_location
    except Exception:
        # If reverse geocoding fails, we silently fall back to IP location.
        pass
    # If location_data is None at this point, the engine will show "Unknown" location

    # --- UPDATE: Passing the RAW history list to the engine ---
    history_str = "\n".join([f"{msg.get('role', 'user').upper()}: {msg.get('content', '')}" for msg in history[-(14 if friend_chat else 8):]]) if history else ""

    def generate():
        start_time = time.time()
        # FIXED: Increased timeout to 600 seconds (10 minutes) for Deep Research
        try:
            # We now pass 'location_data'
            for chunk in arch_engine.process_request(
                user_prompt, 
                history_str, 
                mode, 
                images, 
                raw_history=history,
                location_data=location_data,
                image_edit=image_edit,
                tone=tone,
                friend_chat=friend_chat,
                always_accept_friend_proposal=always_accept_friend_proposal
            ):
                if time.time() - start_time > 600: 
                    yield json.dumps({"error": "Response timed out."}) + "\n"
                    break
                yield chunk
        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"{str(e)}" }) + "\n"

    return Response(stream_with_context(generate()), mimetype="application/json")
# --- SECRET VAULT LOGIC (ROBUST STATUS + MONGO) ---
VAULT_FILE = os.path.join(current_dir, "vault_history.json")
VAULT_STATUS_FILE = os.path.join(current_dir, "vault_status.json") 
ALLOWED_VAULT_USERS = [
    "kamnapatel693@gmail.com",
    "advitwastaken@gmail.com",
    "advitdorae@gmail.com",   # test alias — plays Kamna role
]

# Role definitions — controls WebRTC, security loop, status visibility
VAULT_ROLE_KAMNA = ["kamnapatel693@gmail.com", "advitdorae@gmail.com"]
VAULT_ROLE_ADVIT = ["advitwastaken@gmail.com"]

# Real Kamna's email — her last_seen is always preserved separately
REAL_KAMNA_EMAIL = "kamnapatel693@gmail.com"

def get_status_key(email):
    """
    Returns the DB/file key used to store this user's status.
    advitdorae uses a test-prefixed key so it never overwrites Kamna's record.
    """
    if email == "advitdorae@gmail.com":
        return "__test__" + email
    return email

# Initialize Dedicated
vault_client = None
vault_uri = os.getenv("MONGO_CHATS")

if not vault_uri:
    raise RuntimeError("CRITICAL: MONGO_CHATS is not set. Secret Vault cannot run on Render.")

vault_client = MongoClient(vault_uri, serverSelectionTimeoutMS=3000)
vault_client.server_info()
print(">> [Vault] Connected to Dedicated DB (MONGO_CHATS)")


if vault_uri:
    try:
        vault_client = MongoClient(vault_uri, serverSelectionTimeoutMS=3000)
        vault_client.server_info()
        print(">> [Vault] Connected to Dedicated DB (MONGO_CHATS)")
    except Exception as e:
        print(f">> [Vault] Warning: MONGO_CHATS connection failed: {e}")
        vault_client = None
else:
    print(">> [Vault] No MONGO_CHATS env var found. Using local file fallback.")

def get_vault_db():
    if vault_client:
        return vault_client.get_database("archimedes_vault")
    return None

def load_vault_messages():
    db = get_vault_db()
    if db is not None:
        try:
            cursor = db.vault_messages.find({}, {"_id": 1, "sender": 1, "name": 1, "content": 1, "timestamp": 1, "seen": 1, "replyTo": 1, "edited": 1, "attachment": 1,"editHistory":1}).sort("timestamp", 1).limit(100)
            messages = list(cursor)
            # Convert ObjectId to string so the website can read it
            for m in messages:
                if "_id" in m: m["_id"] = str(m["_id"])
            return messages
        except Exception as e:
            print(f">> [Vault] DB Fetch Error: {e}")
            
    # Local File Fallback
    if not os.path.exists(VAULT_FILE): return []
    try: 
        with open(VAULT_FILE, 'r') as f: return json.load(f)
    except: return []
def save_vault_message(msg):
    db = get_vault_db()
    
    # Generate a unique ID if not present
    if "_id" not in msg:
        msg["_id"] = str(ObjectId()) 

    if db is not None:
        try: 
            # Ensure ID is an ObjectId for MongoDB
            if isinstance(msg["_id"], str):
                msg["_id"] = ObjectId(msg["_id"])
            
            db.vault_messages.insert_one(msg)
            
            # Convert back to string for safety
            msg["_id"] = str(msg["_id"])
            return 
        except Exception as e:
            print(f">> [Vault] DB Save Error: {e}")
            
    # 2. Local File Fallback
    if not os.path.exists(VAULT_FILE):
        with open(VAULT_FILE, 'w') as f: json.dump([], f)
        
    try: 
        with open(VAULT_FILE, 'r+') as f:
            data = json.load(f)
            data.append(msg)
            f.seek(0)
            json.dump(data, f)
    except: pass

def update_user_status(email, name, typing):
    db = get_vault_db()
    current_time = time.time()
    key = get_status_key(email)
    status_data = { "email": key, "display_email": email, "name": name, "last_seen": current_time, "typing": typing }

    # 1. MongoDB Update
    if db is not None:
        try:
            db.vault_status.update_one({"email": key}, {"$set": status_data}, upsert=True)
            return
        except: pass

    # 2. Local File Fallback
    try:
        data = {}
        if os.path.exists(VAULT_STATUS_FILE):
            with open(VAULT_STATUS_FILE, 'r') as f: data = json.load(f)
        data[key] = status_data
        with open(VAULT_STATUS_FILE, 'w') as f:
            json.dump(data, f)
    except Exception as e:
        print(f"Status save failed: {e}")

def set_partner_nickname(my_email, target_email, nickname):
    db = get_vault_db()
    if db is not None:
        try:
            db.vault_nicknames.update_one(
                {"owner": my_email, "target": target_email},
                {"$set": {"nickname": nickname}},
                upsert=True
            )
        except: pass

def get_partner_nickname(my_email, target_email):
    db = get_vault_db()
    if db is not None:
        try:
            entry = db.vault_nicknames.find_one({"owner": my_email, "target": target_email})
            if entry: return entry.get("nickname")
        except: pass
    return None

def get_partner_status(my_email):
    # Advit always sees real Kamna's status — not the test account's
    if my_email in VAULT_ROLE_ADVIT:
        partner_email   = REAL_KAMNA_EMAIL
        status_key      = get_status_key(REAL_KAMNA_EMAIL)
    else:
        # Kamna-role users see Advit's status
        partner_email   = next((e for e in VAULT_ROLE_ADVIT), None)
        status_key      = get_status_key(partner_email) if partner_email else None

    if not partner_email or not status_key:
        return None

    real_status = None
    db = get_vault_db()

    # 1. Try MongoDB
    if db is not None:
        try: real_status = db.vault_status.find_one({"email": status_key}, {"_id": 0})
        except: pass

    # 2. Try Local File
    if not real_status and os.path.exists(VAULT_STATUS_FILE):
        try:
            with open(VAULT_STATUS_FILE, 'r') as f:
                data = json.load(f)
                real_status = data.get(status_key)
        except: pass

    # 3. Default
    if not real_status:
        pretty_name = partner_email.split('@')[0]
        real_status = { "name": pretty_name, "last_seen": time.time(), "typing": False }

    # Nickname override (stored against real email)
    nickname = get_partner_nickname(my_email, partner_email)
    if nickname:
        real_status["name"] = nickname

    return real_status

@app.route("/api/vault/auth", methods=["POST"])
def vault_auth():
    user = session.get('user')
    if not user: return jsonify({"authorized": False})
    email = user.get('email')
    if email in ALLOWED_VAULT_USERS:
        return jsonify({"authorized": True, "user": email})
    return jsonify({"authorized": False})

@app.route("/api/vault/heartbeat", methods=["POST"])
def vault_heartbeat():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: return jsonify({"error": "Unauthorized"}), 403
    data = request.get_json(force=True)
    update_user_status(user.get('email'), user.get('name', 'User'), data.get("typing", False))
    return jsonify({"ok": True})

@app.route("/api/vault/nickname", methods=["POST"])
def set_nickname_route():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: return jsonify({"error": "Unauthorized"}), 403
    
    data = request.get_json(force=True)
    nickname = data.get("nickname", "").strip()
    
    my_email = user.get('email')
    partner_email = next((e for e in ALLOWED_VAULT_USERS if e != my_email), None)
    
    if partner_email:
        set_partner_nickname(my_email, partner_email, nickname)
        return jsonify({"ok": True})
    return jsonify({"error": "No partner"}), 400

@app.route("/api/vault/seen", methods=["POST"])
def mark_seen_route():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: 
        return jsonify({"error": "Unauthorized"}), 403
    
    my_email = user.get('email')
    db = get_vault_db()
    
    # Update MongoDB seen status
    if db is not None:
        try:
            db.vault_messages.update_many(
                {"sender": {"$ne": my_email}, "seen": False},
                {"$set": {"seen": True}}
            )
        except Exception as e:
            print(f">> [Vault] Seen Update Error: {e}")

    # Update local file seen status (for redundancy)
    try:
        if os.path.exists(VAULT_FILE):
            with open(VAULT_FILE, 'r') as f: msgs = json.load(f)
            for m in msgs:
                if m.get("sender") != my_email: m["seen"] = True
            with open(VAULT_FILE, 'w') as f: json.dump(msgs, f)
    except: pass

    return jsonify({"ok": True})

@app.route("/api/vault/messages", methods=["GET"])
def get_vault_messages():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS:
        return jsonify({"error": "Unauthorized"}), 403

    my_email = user.get('email')
    all_msgs = load_vault_messages()

    # Filter out messages that were addressed to someone else only
    visible = [
        m for m in all_msgs
        if not m.get("visibleTo") or m.get("visibleTo") == my_email
    ]

    return jsonify({
        "messages": visible,
        "partner":  get_partner_status(my_email),
        "server_time": time.time()
    })

@app.route("/api/vault/send", methods=["POST"])
def send_vault_message_route():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: 
        return jsonify({"error": "Unauthorized"}), 403
    
    data        = request.get_json(force=True)
    content     = data.get("content", "").strip()
    reply_to    = data.get("replyTo")
    is_alert    = data.get("securityAlert", False)
    target_only = data.get("targetEmail")   # if set, only that user will see this

    if not content: return jsonify({"error": "Empty"}), 400

    msg_obj = {
        "_id":          str(ObjectId()),
        "sender":       user.get('email'),
        "name":         user.get('name', 'Unknown'),
        "content":      content,
        "replyTo":      reply_to,
        "timestamp":    time.time(),
        "seen":         False,
        "securityAlert": is_alert,
        "visibleTo":    target_only   # None = everyone; set = only this email
    }

    save_vault_message(msg_obj)
    update_user_status(user.get('email'), user.get('name', 'User'), False)
    return jsonify({"ok": True})
# ==========================================
# VAULT MEDIA HANDLERS (PHOTOS & VIDEOS)
# ==========================================

video_client = None
video_uri = os.getenv("MONGO_VIDEOS")

if video_uri:
    try:
        video_client = MongoClient(video_uri, serverSelectionTimeoutMS=3000)
        print(">> [Vault] Connected to MONGO_VIDEOS")
    except Exception as e:
        print(f">> [Vault] Warning: MONGO_VIDEOS connection failed: {e}")

def get_media_fs():
    if video_client:
        return gridfs.GridFS(video_client.get_database("archimedes_media"))
    return None

@app.route("/api/vault/upload", methods=["POST"])
def upload_vault_media():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS:
        return jsonify({"error": "Unauthorized"}), 403

    if 'file' not in request.files:
        return jsonify({"error": "No file"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    fs = get_media_fs()
    if not fs:
        return jsonify({"error": "Media DB unavailable"}), 500

    try:
        # Save to MONGO_VIDEOS (GridFS handles large files)
        file_id = fs.put(
            file, 
            filename=file.filename, 
            content_type=file.content_type,
            user=user.get('email')
        )
        
        media_type = 'video' if file.content_type.startswith('video') else 'image'
        
        # Save message pointing to the file
        msg = {
            "sender": user.get('email'),
            "name": user.get('name', 'User'),
            "content": "", # Empty text for media-only messages
            "attachment": {
                "id": str(file_id),
                "type": media_type,
                "mime": file.content_type,
                "filename": file.filename
            },
            "timestamp": time.time(),
            "seen": False
        }
        
        save_vault_message(msg)
        update_user_status(user.get('email'), user.get('name', 'User'), False)
        
        return jsonify({"ok": True})
        
    except Exception as e:
        print(f"Upload failed: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/vault/media/<file_id>")
def get_vault_media(file_id):
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS:
        return jsonify({"error": "Unauthorized"}), 403
        
    fs = get_media_fs()
    if not fs: return jsonify({"error": "DB unavailable"}), 500
    
    try:
        if not ObjectId.is_valid(file_id): return jsonify({"error": "Invalid ID"}), 400
        
        grid_out = fs.get(ObjectId(file_id))
        
        # Stream the file back to the browser
        def generate():
            while True:
                chunk = grid_out.read(4096 * 4) # Read in chunks
                if not chunk: break
                yield chunk
                
        return Response(
            generate(), 
            mimetype=grid_out.content_type
        )
    except Exception:
        return jsonify({"error": "File not found"}), 404
@app.route("/api/vault/edit", methods=["POST"])
@app.route("/api/vault/edit", methods=["POST"])
def edit_vault_message():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: 
        return jsonify({"error": "Unauthorized"}), 403
    
    data = request.get_json(force=True)
    msg_id = data.get("id")
    new_content = data.get("content", "").strip()
    
    if not msg_id or not new_content: return jsonify({"error": "Missing data"}), 400
    
    db = get_vault_db()
    
    if db is not None:
        try:
            # 1. Fetch current message to preserve history
            current = db.vault_messages.find_one({"_id": ObjectId(msg_id), "sender": user.get('email')})
            if current:
                old_content = current.get('content', '')
                
                # 2. Update with $push to editHistory
                db.vault_messages.update_one(
                    {"_id": ObjectId(msg_id)},
                    {
                        "$set": {"content": new_content, "edited": True},
                        "$push": {"editHistory": {"content": old_content, "timestamp": time.time()}}
                    }
                )
                return jsonify({"ok": True})
        except Exception as e:
            print(f"Edit error: {e}")

    return jsonify({"error": "Failed"}), 500
@app.route("/api/vault/delete", methods=["POST"])
def delete_vault_message():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: 
        return jsonify({"error": "Unauthorized"}), 403
    
    data = request.get_json(force=True)
    msg_id = data.get("id")
    
    if not msg_id: return jsonify({"error": "Missing ID"}), 400
    
    db = get_vault_db()
    if db is not None:
        try:
            db.vault_messages.delete_one({"_id": ObjectId(msg_id), "sender": user.get('email')})
            return jsonify({"ok": True})
        except: pass
    return jsonify({"error": "Failed"}), 500
# [Insert in api.py, before the final run command]

@app.route("/api/vault/faceid", methods=["GET", "POST", "DELETE"])
def vault_faceid_handler():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS: 
        return jsonify({"error": "Unauthorized"}), 403
    
    email = user.get('email')
    db = get_vault_db() # Uses the existing vault connection
    
    if db is None: 
        return jsonify({"error": "Database unavailable"}), 500

    # 1. CHECK / GET FACE ID
    if request.method == "GET":
        record = db.vault_face_ids.find_one({"email": email})
        if record:
            return jsonify({
                "exists": True, 
                "descriptor": record.get("descriptor") # Send back the array
            })
        return jsonify({"exists": False})

    # 2. SAVE FACE ID
    if request.method == "POST":
        try:
            data = request.get_json(force=True)
            descriptor = data.get("descriptor") # Expecting a list of floats
            
            if not descriptor or len(descriptor) != 128:
                return jsonify({"error": "Invalid biometric data"}), 400

            db.vault_face_ids.update_one(
                {"email": email},
                {
                    "$set": {
                        "descriptor": descriptor,
                        "updated_at": time.time(),
                        "device": request.headers.get('User-Agent')
                    }
                },
                upsert=True
            )
            return jsonify({"ok": True})
        except Exception as e:
            print(f"FaceID Save Error: {e}")
            return jsonify({"error": str(e)}), 500

    # 3. RESET FACE ID
    if request.method == "DELETE":
        db.vault_face_ids.delete_one({"email": email})
        return jsonify({"ok": True})
# --- WEBRTC SIGNALING (in-memory relay for 2 users) ---

_vault_signals      = {}   # { queue_key: [signal, ...] }
_vault_signals_lock = threading.Lock()

def _signal_queue_keys(my_email):
    """
    Returns (my_inbox_key, partner_inbox_key) based on role.
    Kamna-role  → reads from __kamna_inbox, writes to __advit_inbox
    Advit-role  → reads from __advit_inbox, writes to __kamna_inbox
    """
    if my_email in VAULT_ROLE_KAMNA:
        return ("__kamna_inbox", "__advit_inbox")
    else:
        return ("__advit_inbox", "__kamna_inbox")

@app.route("/api/vault/signal", methods=["GET", "POST"])
def vault_signal():
    user = session.get('user')
    if not user or user.get('email') not in ALLOWED_VAULT_USERS:
        return jsonify({"error": "Unauthorized"}), 403

    my_email = user.get('email')
    my_inbox, partner_inbox = _signal_queue_keys(my_email)

    if request.method == "POST":
        data = request.get_json(force=True)
        with _vault_signals_lock:
            _vault_signals.setdefault(partner_inbox, []).append(data)
        return jsonify({"ok": True})

    # GET — retrieve (and consume) all pending signals for me
    with _vault_signals_lock:
        signals = _vault_signals.pop(my_inbox, [])
    return jsonify({"signals": signals})

# --- LAST LOGIN TRACKING (MongoDB) ---

@app.route("/api/user/last_login", methods=["GET"])
def get_last_login():
    """Return the stored last-visit timestamp (milliseconds) for the logged-in user."""
    user_id = get_user_identifier()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    db = mongo_router.get_write_db(user_id)
    if db is not None:
        try:
            record = db.user_last_login.find_one({"user_id": user_id}, {"_id": 0})
            if record:
                return jsonify({"last_visit": record.get("last_visit")})
        except Exception as e:
            print(f">> Last Login Fetch Error: {e}")

    return jsonify({"last_visit": None})


@app.route("/api/user/last_login", methods=["POST"])
def update_last_login():
    """Save the current timestamp as the user's last-visit (milliseconds since epoch)."""
    user_id = get_user_identifier()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    now_ms = int(time.time() * 1000)  # milliseconds, matches Date.now() on the frontend

    db = mongo_router.get_write_db(user_id)
    if db is not None:
        try:
            db.user_last_login.update_one(
                {"user_id": user_id},
                {
                    "$set": {
                        "last_visit": now_ms,
                        "updated_at": datetime.utcnow().isoformat()
                    }
                },
                upsert=True
            )
        except Exception as e:
            print(f">> Last Login Save Error: {e}")

    return jsonify({"ok": True, "last_visit": now_ms})


@app.route("/api/user/profile", methods=["GET"])
def get_user_profile():
    """Return the onboarding profile for the current user."""
    user_id = get_user_identifier()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401
    db = mongo_router.get_write_db(user_id)
    if db is not None:
        try:
            profile = db.user_profiles.find_one({"user_id": user_id}, {"_id": 0})
            if profile:
                return jsonify({"profile": profile})
        except Exception as e:
            print(f">> Profile Fetch Error: {e}")
    return jsonify({"profile": None})


@app.route("/api/user/profile", methods=["POST"])
def save_user_profile():
    """Save (or update) the onboarding profile for the current user."""
    user_id = get_user_identifier()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json() or {}
    profile = {
        "user_id": user_id,
        "preferred_name": data.get("preferred_name", "").strip(),
        "gender": data.get("gender", "").strip(),
        "use_case": data.get("use_case", "").strip(),
        "created_at": datetime.utcnow().isoformat()
    }
    db = mongo_router.get_write_db(user_id)
    if db is not None:
        try:
            db.user_profiles.update_one(
                {"user_id": user_id},
                {"$set": profile},
                upsert=True
            )
        except Exception as e:
            print(f">> Profile Save Error: {e}")
    return jsonify({"ok": True})



ELEVENLABS_VOICE_MAP = {
    'Kate':      {'voice_id': '3kuIAglV91FTvP4B0CYN', 'api_key_env': 'ELEVENLABS_KEY_KATE'},
    'Sebastian': {'voice_id': 'ELNKyZBYMiSwW8KKD484', 'api_key_env': 'ELEVENLABS_KEY_SEBASTIAN'},
    'Sara':      {'voice_id': 'zBK1BCYhUWer8Xa4HYoT', 'api_key_env': 'ELEVENLABS_KEY_SARA'},
    'Warren':    {'voice_id': 'lQna42kCewviHHD2qP8a', 'api_key_env': 'ELEVENLABS_KEY_WARREN'},
    'Vanessa':   {'voice_id': 't5ztDJA7pj9EyW9QIcJ2', 'api_key_env': 'ELEVENLABS_KEY_VANESSA'},
    'Mark':      {'voice_id': 'bfGb7JTLUnZebZRiFYyq', 'api_key_env': 'ELEVENLABS_KEY_MARK'},
}

@app.route("/api/tts", methods=["POST"])
def text_to_speech():
    data = request.get_json(force=True)
    text = (data.get("text") or "").strip()
    voice_name = (data.get("voice") or "Kate").strip()
    model_id   = (data.get("model_id") or "eleven_turbo_v2_5").strip()

    if not text:
        return jsonify({"error": "No text provided"}), 400

    voice = ELEVENLABS_VOICE_MAP.get(voice_name, ELEVENLABS_VOICE_MAP["Kate"])
    # Try the voice-specific key first, then fall back to shared keys
    api_key = (
        os.getenv(voice["api_key_env"]) or
        os.getenv("ELEVENLABS_API_KEY") or
        os.getenv("ELEVENLABS_KEY_KATE") or
        os.getenv("ELEVENLABS_KEY_SARA") or
        os.getenv("ELEVENLABS_KEY_SEBASTIAN") or
        os.getenv("ELEVENLABS_KEY_WARREN")
    )

    if not api_key:
        return jsonify({"error": f"API key not configured for voice: {voice_name}"}), 500

    try:
        el_response = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice['voice_id']}",
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg"
            },
            json={
                "text": text,
                "model_id": model_id,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
            },
            timeout=30
        )
        if not el_response.ok:
            return jsonify({"error": f"ElevenLabs error: {el_response.status_code}"}), 502

        return Response(
            el_response.content,
            status=200,
            mimetype="audio/mpeg"
        )
    except Exception as e:
        print(f"TTS Error: {e}")
        return jsonify({"error": "TTS request failed"}), 500

# --- EDGE TTS (Talk to Archimedes) ---

# Voice map: friendly name → Edge TTS voice string
EDGE_TTS_VOICE_MAP = {
    'Kate':      'en-US-AriaNeural',
    'Sebastian': 'en-US-GuyNeural',
    'Sara':      'en-US-JennyNeural',
    'Warren':    'en-US-ChristopherNeural',
    'Vanessa':   'en-AU-NatashaNeural',
    'Mark':      'en-CA-LiamNeural',
}

@app.route("/api/tts/edge", methods=["POST"])
def edge_tts_endpoint():
    data = request.get_json(force=True)
    text = (data.get("text") or "").strip()
    voice_name = (data.get("voice") or "Kate").strip()

    if not text:
        return jsonify({"error": "No text provided"}), 400

    voice = EDGE_TTS_VOICE_MAP.get(voice_name, "en-US-AriaNeural")

    try:
        async def _generate():
            communicate = edge_tts.Communicate(text, voice)
            buf = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
            return buf.getvalue()

        audio_bytes = asyncio.run(_generate())

        if not audio_bytes:
            return jsonify({"error": "Edge TTS returned no audio"}), 502

        return Response(audio_bytes, status=200, mimetype="audio/mpeg")
    except Exception as e:
        print(f"Edge TTS Error: {e}")
        return jsonify({"error": "Edge TTS request failed"}), 500



# --- POLLINATIONS / LOCAL VIDEO CACHE (same-origin playback) ---

@app.route("/api/video/cached/<path:fname>", methods=["GET"])
def serve_cached_video(fname):
    """
    Serves MP4 files saved by ArchimedesEngine._generate_pollinations_video.
    Filenames are UUIDs only — rejects anything else.
    """
    if not re.match(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.mp4$",
        fname,
        re.IGNORECASE,
    ):
        return jsonify({"error": "Invalid file name"}), 400
    cache_dir = pathlib.Path(current_dir) / "video_cache"
    try:
        cache_resolved = cache_dir.resolve()
    except OSError:
        return jsonify({"error": "Cache unavailable"}), 500
    path = (cache_dir / fname).resolve()
    try:
        path.relative_to(cache_resolved)
    except ValueError:
        return jsonify({"error": "Invalid path"}), 400
    if not path.is_file():
        return jsonify({"error": "Not found"}), 404
    return send_file(path, mimetype="video/mp4", as_attachment=False, download_name=fname)


# --- FAL.AI VIDEO DIAGNOSTIC ENDPOINT ---

@app.route("/api/video/test", methods=["GET"])
def test_fal_video():
    """
    Quick diagnostic: submit a minimal text-to-video job to fal.ai and return
    the queue response. Verifies FAL_KEY is valid and the API is reachable.
    Accessible at /api/video/test in the browser.
    """
    api_key = os.getenv("FAL_KEY")
    if not api_key:
        return jsonify({"ok": False, "error": "FAL_KEY not set in environment"}), 400

    try:
        resp = requests.post(
            "https://queue.fal.run/fal-ai/minimax/video-01",
            headers={
                "Authorization": f"Key {api_key}",
                "Content-Type": "application/json",
            },
            json={"prompt": "a cat dancing", "prompt_optimizer": True},
            timeout=20
        )
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text[:500]
        return jsonify({
            "ok": resp.ok,
            "http_status": resp.status_code,
            "response": body,
            "model": "fal-ai/minimax/video-01",
            "api_key_prefix": api_key[:8] + "..." if len(api_key) > 8 else "(too short)"
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)), threaded=True)
