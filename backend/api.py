# api.py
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
from langchain_core.messages import HumanMessage, AIMessage
from datetime import datetime, timedelta
# [CRITICAL FOR RENDER] Import ProxyFix to handle HTTPS behind a proxy
from werkzeug.middleware.proxy_fix import ProxyFix
# [NEW] Import MongoDB Client
from pymongo import MongoClient

# New imports for OCR endpoint
import base64
import io
try:
    from PIL import Image
except Exception:
    Image = None
try:
    import pytesseract
except Exception:
    pytesseract = None
import requests

# Load environment variables
load_dotenv()

# --- MEMBERSHIP STORE LOGIC (CLOUD DATABASE) ---
try:
    # 1. Try to Connect to MongoDB (Render/Cloud)
    mongo_uri = os.getenv("MONGO_URI")
    
    if not mongo_uri:
        # If no key found, raise error to trigger the local file fallback below
        raise Exception("No MONGO_URI found in environment variables.")

    # Connect to Atlas
    client = MongoClient(mongo_uri)
    db = client.get_database("archimedes_db") # The database name
    members_collection = db.members           # The collection (like a table)

    print("--- STORAGE: Connected to MongoDB Atlas (Cloud) ---")

    # --- CLOUD FUNCTIONS ---
    def add_member(email, expiry_iso, name=None, note=None):
        # 1. Delete existing entry for this email (to avoid duplicates)
        members_collection.delete_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        
        # 2. Prepare new member data
        new_member = {
            "email": email, 
            "expiry": expiry_iso, 
            "name": name, 
            "note": note, 
            "updated_at": datetime.utcnow().isoformat()
        }
        
        # 3. Insert into Cloud
        members_collection.insert_one(new_member)
        
        # Remove MongoDB specific ID before returning to frontend
        new_member.pop('_id', None)
        return new_member

    def get_member(email):
        # Find one, case-insensitive
        member = members_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        if member:
            member.pop('_id', None) # Clean data
        return member

    def remove_member(email):
        result = members_collection.delete_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
        return result.deleted_count > 0

    def list_members():
        # Get all, convert to list
        members = list(members_collection.find())
        for m in members:
            m.pop('_id', None)
        return members

except Exception as e:
    # --- FALLBACK: LOCAL FILE SYSTEM (FOR LOCAL TESTING) ---
    print(f"--- STORAGE WARNING: Using Local File System. Reason: {e} ---")
    
    MEMBERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'members.json')

    def _load_members():
        if not os.path.exists(MEMBERS_FILE):
            # Create empty file if missing to avoid errors
            try:
                with open(MEMBERS_FILE, 'w', encoding='utf-8') as f:
                    json.dump([], f)
            except:
                pass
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
        except Exception as e:
            print(f"Error saving members locally: {e}")

    def add_member(email, expiry_iso, name=None, note=None):
        members = _load_members()
        # Remove existing if any
        members = [m for m in members if m.get('email', '').lower() != email.lower()]
        new_member = {
            "email": email, 
            "expiry": expiry_iso, 
            "name": name, 
            "note": note, 
            "updated_at": datetime.utcnow().isoformat()
        }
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

def sanitize_filename(name: str):
    name = re.sub(r'[^A-Za-z0-9\-_ ]+', '', str(name)).strip()
    name = name.replace(' ', '_')
    return name[:120]

def get_user_identifier():
    user = session.get('user')
    return user.get('email') if user else None

@app.route("/")
def index():
    return app.send_static_file('index.html')

# --- [NEW] ROUTE FOR DESIGN PAGE ---
@app.route("/design")
def design_page():
    return app.send_static_file('design.html')
# -----------------------------------

@app.route("/api/health", methods=["GET"])
def health():
    ok = arch is not None
    user = session.get('user')
    
    needs_claim = False
    is_plus = False
    expiry_str = None
    
    if user:
        # 1. Check existing session data
        if user.get('isArchimedesPlus'):
            is_plus = True
            expiry_str = user.get('plus_expiry') or expiry_str

        # 2. Force check Membership Store (Source of Truth)
        # (This now checks MongoDB if connected, or File if local)
        email = user.get('email')
        if email:
            try:
                member = get_member(email)
                if member:
                    member_expiry = member.get('expiry')
                    if member_expiry:
                        try:
                            # Verify if expiry is still valid
                            expiry_date = datetime.fromisoformat(member_expiry)
                            if expiry_date > datetime.now():
                                is_plus = True
                                expiry_str = member_expiry
                                
                                # Sync update to session
                                session['user']['isArchimedesPlus'] = True
                                session['user']['plus_expiry'] = member_expiry
                                session.modified = True
                        except Exception:
                            # invalid date format - ignore
                            pass
            except Exception:
                traceback.print_exc()

        if not is_plus:
            needs_claim = True

    resp = make_response(jsonify({
        "ok": ok,
        "user": user,
        "needs_claim": needs_claim,
        "is_plus": is_plus,
        "expiry": expiry_str
    }))
    
    # Prevent caching of health check to ensure immediate state updates
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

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
    expiry_iso = expiry_date.isoformat()

    try:
        add_member(email, expiry_iso, name=user.get('name'))
    except Exception:
        traceback.print_exc()
        return jsonify({"error": "Failed to persist membership"}), 500
    
    # Update session immediately
    session['user']['isArchimedesPlus'] = True
    session['user']['plus_expiry'] = expiry_iso
    session.modified = True

    return jsonify({"success": True, "expiry": expiry_iso})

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
                background-size: contain;
                background-repeat: no-repeat;
                background-position: center;
            }
            /* Google Logo SVG */
            .btn-google::before {
                background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Cpath fill='%23EA4335' d='M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z'/%3E%3Cpath fill='%234285F4' d='M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z'/%3E%3Cpath fill='%23FBBC05' d='M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z'/%3E%3Cpath fill='%2334A853' d='M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z'/%3E%3C/svg%3E");
            }
            /* GitHub Logo SVG */
            .btn-github::before {
                background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z'/%3E%3C/svg%3E");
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
    redirect_uri = url_for('auth', name=name, _external=True)
    return client.authorize_redirect(redirect_uri)

@app.route('/auth/<name>')
def auth(name):
    """
    OAuth callback. Normalizes session user data (ensures 'email', 'name', 'picture'),
    lowercases email for JSON store lookups, and syncs plus state from membership_store.
    """
    client = oauth.create_client(name)
    try:
        token = client.authorize_access_token()
        user_info = {}

        if name == 'google':
            userinfo = token.get('userinfo')
            if not userinfo:
                try:
                    resp = client.get('userinfo')
                    userinfo = resp.json()
                except Exception:
                    userinfo = {}
            user_info = {
                'email': userinfo.get('email'),
                'name': userinfo.get('name') or userinfo.get('email'),
                'picture': userinfo.get('picture')
            }

        elif name == 'github':
            resp = client.get('user')
            profile = resp.json() or {}
            email_resp = client.get('user/emails')
            emails = email_resp.json() if email_resp is not None else []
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

        if user_info.get('email'):
            user_info['email'] = user_info['email'].lower().strip()
        else:
            return "Authentication failed: email not available from provider.", 400

        session.permanent = True # Ensure session persists
        session['user'] = {
            'email': user_info.get('email'),
            'name': user_info.get('name') or user_info.get('email'),
            'picture': user_info.get('picture')
        }

        # Sync membership info from JSON store
        try:
            member = get_member(user_info['email'])
            if member:
                member_expiry = member.get('expiry')
                if member_expiry:
                    try:
                        expiry_date = datetime.fromisoformat(member_expiry)
                        if expiry_date > datetime.now():
                            session['user']['isArchimedesPlus'] = True
                            session['user']['plus_expiry'] = member_expiry
                            session.modified = True
                    except Exception:
                        pass
        except Exception:
            traceback.print_exc()

        return "<script>window.close();</script>"

    except Exception as e:
        traceback.print_exc()
        return f"Auth failed: {str(e)}", 400

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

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

# -------------------- VISION / OCR ENDPOINT --------------------
@app.route("/api/vision", methods=["POST"])
def vision_ocr():
    """
    Accepts either:
     - JSON { images: [ { name: 'file.png', content: 'data:image/png;base64,.....' }, ... ] }
     - multipart/form-data with file fields
    Returns:
     { success: True, results: [ { name: 'file.png', text: '...extracted text...' }, ... ] }
    """
    try:
        results = []
        # Multipart/form-data file upload
        if request.files:
            for key in request.files:
                f = request.files.get(key)
                name = sanitize_filename(f.filename or "file")
                raw = f.read()
                text = _ocr_bytes(raw)
                results.append({"name": name, "text": text})
            return jsonify({"success": True, "results": results})

        # Otherwise expect JSON with base64 images
        data = request.get_json(silent=True) or {}
        images = data.get("images") or []
        if not images:
            return jsonify({"success": False, "error": "No images provided"}), 400

        for img_obj in images:
            name = sanitize_filename(img_obj.get("name", "image"))
            content = img_obj.get("content", "")
            # content may be data URL "data:image/png;base64,..."
            if isinstance(content, str) and content.startswith("data:"):
                try:
                    base64_part = content.split(",", 1)[1]
                except Exception:
                    base64_part = content
            else:
                base64_part = content

            raw = None
            if base64_part:
                try:
                    raw = base64.b64decode(base64_part)
                except Exception:
                    raw = None

            if raw:
                text = _ocr_bytes(raw)
            else:
                text = ""

            results.append({"name": name, "text": text})

        return jsonify({"success": True, "results": results})

    except Exception as e:
        traceback.print_exc()
        # IMPORTANT: Return JSON error so frontend doesn't hang
        return jsonify({"success": False, "error": str(e), "results": []}), 500


def _ocr_bytes(raw_bytes: bytes) -> str:
    """
    Try OCR using Hugging Face API (TrOCR) first.
    Fallback to local pytesseract or OCR.space if needed.
    Returns extracted text (may be empty string).
    """
    
    # 1) Try Hugging Face API (Microsoft TrOCR - specialized for printed text)
    # This acts as the "Image Reader AI" using your free HF Token.
    hf_token = os.getenv("HF_TOKEN")
    if hf_token:
        try:
            # Using microsoft/trocr-base-printed for reading printed text/code
            API_URL = "https://api-inference.huggingface.co/models/microsoft/trocr-base-printed"
            headers = {"Authorization": f"Bearer {hf_token}"}
            
            # Sending raw bytes directly with a TIMEOUT to prevent hanging
            response = requests.post(API_URL, headers=headers, data=raw_bytes, timeout=10)
            
            if response.status_code == 200:
                # Response is usually [{'generated_text': '...'}]
                result_json = response.json()
                if isinstance(result_json, list) and len(result_json) > 0:
                    text = result_json[0].get('generated_text', '')
                    if text:
                        return text.strip()
            else:
                print(f"HF Vision API Warning: {response.text}")
        except Exception as e:
            print("HF Vision API call failed:", e)

    # 2) Fallback: Try pytesseract + PIL if available
    try:
        if Image is not None and pytesseract is not None:
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            text = pytesseract.image_to_string(img)
            return text.strip()
    except Exception as e:
        # continue to fallback
        print("pytesseract OCR failed:", e)

    # 3) Fallback: OCR.space if API key in env
    ocr_space_key = os.getenv("OCR_SPACE_API_KEY")
    if ocr_space_key:
        try:
            # OCR.space accepts file via multipart.
            files = {"file": ("upload.png", io.BytesIO(raw_bytes))}
            payload = {"apikey": ocr_space_key, "language": "eng", "isOverlayRequired": False}
            r = requests.post("https://api.ocr.space/parse/image", data=payload, files=files, timeout=15)
            if r.ok:
                resp = r.json()
                parsed = []
                for entry in resp.get("ParsedResults") or []:
                    parsed_text = entry.get("ParsedText") or ""
                    parsed.append(parsed_text)
                return "\n".join(parsed).strip()
        except Exception as e:
            print("OCR.space call failed:", e)

    # 4) Nothing available — return empty string
    return ""

# -------------------- END VISION / OCR --------------------

@app.route("/api/ask", methods=["POST"])
def ask():
    # If the Archimedes module failed to load, return error
    if arch is None:
        return jsonify({"error": "Backend not initialized. Check server logs."}), 500
    
    data = request.get_json(force=True) or {}
    prompt = data.get("prompt")
    # Note: 'mode' and 'history' are available if needed
    
    if not prompt:
        return jsonify({"error": "Missing 'prompt'"}), 400

    def generate():
        try:
            # 1. DRAFTER STEP
            yield json.dumps({"status": "Drafting initial solution..."}) + "\n"
            draft = arch.drafter_chain.invoke({"request": prompt})
            
            # 2. CRITIC STEP
            yield json.dumps({"status": "Reviewing code logic..."}) + "\n"
            critique = arch.critic_chain.invoke({"request": prompt, "draft": draft})
            
            # 3. REFINER STEP
            yield json.dumps({"status": "Polishing final code..."}) + "\n"
            final_response = arch.refiner_chain.invoke({
                "request": prompt, 
                "draft": draft, 
                "critique": critique
            })
            
            # SEND FINAL RESULT
            yield json.dumps({"chunk": final_response}) + "\n"

            # 4. GENERATE TITLE (Optional)
            try:
                # We yield a title so the frontend sidebar updates
                new_title = arch.title_chain.invoke({"request": prompt, "final_version": final_response})
                yield json.dumps({"title": new_title}) + "\n"
            except:
                pass

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": str(e)}) + "\n"

    return Response(stream_with_context(generate()), mimetype="application/json")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)))