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
from datetime import datetime
# [CRITICAL FOR RENDER] Import ProxyFix to handle HTTPS behind a proxy
from werkzeug.middleware.proxy_fix import ProxyFix

# Load environment variables
load_dotenv()

# Initialize Flask
# We set static_folder='.' assuming index.html is in the same folder as api.py
app = Flask(__name__, static_folder='.', static_url_path='')

# [CRITICAL FOR RENDER] Apply ProxyFix
# This tells Flask to trust the "X-Forwarded-Proto" header from Render.
# Without this, url_for() generates 'http' links, breaking OAuth.
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev_secret_key_change_this')

CORS(app, origins=["http://localhost:3000", "http://localhost:8000", "https://*.onrender.com"], supports_credentials=True)

# --- Archimedes Logic ---
try:
    import Archimedes as arch
except Exception as e:
    arch = None
    print("Error importing Archimedes module:", e)
    # We don't print traceback here to keep logs clean unless needed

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

# --- Helper: User Identification ---
def get_user_identifier():
    """Returns email if logged in, else None."""
    user = session.get('user')
    return user.get('email') if user else None

def sanitize_filename(name: str):
    name = re.sub(r'[^A-Za-z0-9\-_ ]+', '', str(name)).strip()
    name = name.replace(' ', '_')
    return name[:120]

@app.route("/")
def index():
    return app.send_static_file('index.html')

@app.route("/api/health", methods=["GET"])
def health():
    ok = arch is not None
    user = session.get('user')
    return jsonify({"ok": ok, "user": user})

# --- AUTH ROUTES ---

@app.route("/auth_popup")
def auth_popup():
    return """
    <!doctype html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <title>Sign In - Archimedes</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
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
            .app-logo {
                width: 64px;
                height: 64px;
                border-radius: 14px;
                margin-bottom: 20px;
                object-fit: cover;
                box-shadow: 0 8px 20px rgba(0,0,0,0.5);
            }
            h3 { margin-top: 0; margin-bottom: 32px; font-weight: 600; font-size: 20px; letter-spacing: -0.5px; }
            .auth-btn {
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 12px;
                width: 280px;
                padding: 14px;
                margin-bottom: 12px;
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 10px;
                color: #e0e0e0;
                text-decoration: none;
                font-size: 14px;
                font-weight: 500;
                transition: all 0.2s ease;
            }
            .auth-btn:hover {
                background: rgba(255, 255, 255, 0.1);
                border-color: rgba(255, 255, 255, 0.2);
                transform: translateY(-1px);
            }
            .btn-icon {
                width: 20px;
                height: 20px;
                fill: currentColor;
            }
        </style>
    </head>
    <body>
        <img src="/logo.png" alt="Archimedes" class="app-logo">
        <h3>Sign in to Archimedes</h3>
        
        <a href="/login/google" class="auth-btn">
            <svg class="btn-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 16.133 0 12.48 0 5.867 0 .533 5.333.533 12S5.867 24 12.48 24c3.44 0 6.013-1.133 8.027-3.293 2.053-2.053 2.627-5.12 2.627-7.467 0-.76-.053-1.467-.173-2.147H12.48z"/></svg>
            Continue with Google
        </a>
        
        <a href="/login/github" class="auth-btn">
            <svg class="btn-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>
            Continue with GitHub
        </a>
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

# --- STREAMING ASK ENDPOINT ---
@app.route("/api/ask", methods=["POST"])
def ask():
    if arch is None:
        return jsonify({"error": "Backend not initialized."}), 500
    
    data = request.get_json(force=True) or {}
    prompt = data.get("prompt")
    raw_history = data.get("history", []) 
    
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
            yield json.dumps({"status": "Drafting initial solution..."}) + "\n"
            draft = arch.drafter_chain.invoke({"request": prompt, "chat_history": chat_history})
            
            yield json.dumps({"status": "Reviewing logic and security..."}) + "\n"
            critique = arch.critic_chain.invoke({"request": prompt, "draft": draft})

            yield json.dumps({"status": "Writing final code..."}) + "\n"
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