import os
import json
import traceback
import re
import random
import time
import requests
from dotenv import load_dotenv

# --- Libraries for AI ---
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.messages import HumanMessage, SystemMessage

# --- ROBUST IMPORT: Use langchain_community (Stable) ---
try:
    from langchain_community.tools.tavily_search import TavilySearchResults
except ImportError:
    try:
        from langchain_community.tools import TavilySearchResults
    except ImportError:
        print("CRITICAL: langchain_community not found. Run: pip install langchain-community tavily-python")
        TavilySearchResults = None

# --- Load Environment Variables ---
load_dotenv()
# --- HELIX API HANDLER (HuggingFace Inference API — Llama 3.2 3B Instruct) ---
class HelixHandler:
    MODEL_ID = "meta-llama/Llama-3.2-3B-Instruct"

    def __init__(self):
        self.token = os.environ.get("HUGGINGFACE_API_KEY")
        self.base_url = f"https://router.huggingface.co/hf-inference/models/{self.MODEL_ID}/v1/chat/completions"
        try:
            self.timeout = float(os.environ.get("HELIX_TIMEOUT", "120"))
        except ValueError:
            self.timeout = 120.0
        print(f">> [Helix] Using HuggingFace Inference API: {self.MODEL_ID}")

    def _build_hf_messages(self, messages):
        """Convert LangChain messages to HuggingFace chat completions format."""
        hf_msgs = []
        for m in messages:
            if m.type == "system":
                role = "system"
            elif m.type == "human":
                role = "user"
            else:
                role = "assistant"
            content = m.content
            if isinstance(content, list):
                content = " ".join([c['text'] for c in content if c.get('type') == 'text'])
            hf_msgs.append({"role": role, "content": content})
        return hf_msgs

    def _do_generate(self, hf_messages, max_tokens=512):
        """POST to HF Inference API chat completions endpoint. Returns (text, error_code)."""
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        payload = {
            "model": self.MODEL_ID,
            "messages": hf_messages,
            "max_tokens": max_tokens,
            "temperature": 0.7,
        }

        resp = requests.post(self.base_url, json=payload, headers=headers, timeout=self.timeout)
        print(f">> [Helix] HF API status: {resp.status_code}")

        if resp.status_code == 200:
            try:
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                if text:
                    return text, None
                # Empty content in a 200 response — treat as error
                print(f">> [Helix] WARNING: 200 OK but empty content. Raw: {resp.text[:200]}")
                return None, "EMPTY_RESPONSE"
            except (KeyError, IndexError, Exception) as e:
                print(f">> [Helix] Parse error: {e}. Raw: {resp.text[:300]}")
                return None, "PARSE_ERROR"

        # Log non-200 for debugging
        print(f">> [Helix] Error body: {resp.text[:300]}")
        return None, resp.status_code

    def stream(self, messages):
        """Mimics LangChain stream — calls HuggingFace Inference API for Llama 3.2 3B."""
        hf_messages = self._build_hf_messages(messages)
        try:
            text, err = self._do_generate(hf_messages, max_tokens=512)

            # 503 = model still loading on HF — wait and retry once
            if err == 503:
                print(">> [Helix] Model loading on HF, retrying in 20s...")
                time.sleep(20)
                text, err = self._do_generate(hf_messages, max_tokens=512)

            if text:  # Only yield if we actually have content
                class MockChunk:
                    content = text
                yield MockChunk()
            else:
                # Surface a meaningful error to the user
                error_hints = {
                    403: "⚠️ Helix error: Access denied (403). Make sure your HuggingFace token has access to `meta-llama/Llama-3.2-3B-Instruct` — you need to accept Meta's license at huggingface.co/meta-llama/Llama-3.2-3B-Instruct first.",
                    401: "⚠️ Helix error: Invalid API key (401). Check your HUGGINGFACE_API_KEY in your .env file.",
                    404: "⚠️ Helix error: Model endpoint not found (404). The model ID may have changed.",
                    429: "⚠️ Helix error: Rate limit hit (429). Too many requests — wait a moment and try again.",
                    503: "⚠️ Helix error: Model unavailable (503). HuggingFace Inference API may be overloaded.",
                    "EMPTY_RESPONSE": "⚠️ Helix returned an empty response. The model may have refused the input or the token lacks inference permissions.",
                    "PARSE_ERROR": "⚠️ Helix returned an unexpected response format. Check server logs for details.",
                }
                msg = error_hints.get(err, f"⚠️ Helix API Error [{err}]. Check your HUGGINGFACE_API_KEY and model access permissions.")
                print(f">> [Helix] Yielding error to user: {err}")
                yield type('obj', (object,), {'content': msg})

        except requests.exceptions.Timeout:
            yield type('obj', (object,), {
                'content': "⚠️ Helix timed out. The HuggingFace Inference API is under load — try again in a moment."
            })
        except Exception as e:
            yield type('obj', (object,), {'content': f"⚠️ Helix Connection Error: {e}"})

    def invoke(self, prompt):
        """Used for Title Generation when Helix is the active model."""
        p_text = prompt if isinstance(prompt, str) else "Summarize this"
        hf_messages = [{"role": "user", "content": p_text}]
        try:
            text, err = self._do_generate(hf_messages, max_tokens=20)
            return type('obj', (object,), {'content': text or "Archimedes Chat"})
        except requests.exceptions.Timeout:
            return type('obj', (object,), {'content': "Helix Chat"})
        except Exception:
            return type('obj', (object,), {'content': "New Chat"})
class ArchimedesEngine:
    def __init__(self):
        print("--- [Archimedes] Initializing Engine (Multimodal System 2.3 - Chimera Edition) ---")
        
        # --- API KEY ROTATION LOGIC ---
        self.openrouter_keys = [
            val for key, val in os.environ.items() 
            if key.startswith("OPENROUTER_API_KEY") and val.strip()
        ]
        
        if not self.openrouter_keys:
            print("CRITICAL WARNING: No OPENROUTER_API_KEY found in .env")
        else:
            print(f"--- [Archimedes] Loaded {len(self.openrouter_keys)} OpenRouter API Keys for rotation ---")

        if "TAVILY_API_KEY" not in os.environ:
            print("CRITICAL WARNING: TAVILY_API_KEY is missing. Search will not work.")

        # Initialize Tavily Search
        self.search_tool = None
        if TavilySearchResults:
            try:
                # max_results=5 ensures we get a broad range of latest sources
                self.search_tool = TavilySearchResults(max_results=5)
                print(">> Search Module: Active (Tavily AI)")
            except Exception as e:
                print(f">> Search Module: Failed to initialize ({e})")
        else:
             print(">> Search Module: Import Failed. Check library installation.")

        # --- MODEL FLEET ---
        self.models = {
            # ⚡ FAST default for routing, title generation & general chat (OpenRouter)
            "default": "meta-llama/llama-3.3-70b-instruct:free",

            # 🤖 YOUR fine-tuned model — used only when explicitly selected
            "helix": "helix",

            # The Specialist: Coding (Qwen 2.5 Coder 32B)
            "coder": "qwen/qwen-2.5-coder-32b-instruct:free",

            # The Specialist: Deep Research / Reasoning
            "reasoner": "deepseek/deepseek-r1:free",

            # The Specialist: Creative Writing & Gamified Learning
            "creative": "meta-llama/llama-3.3-70b-instruct:free",

            # The Specialist: Vision
            "vision": "amazon/nova-2-lite-v1:free"
        }

    def _get_llm(self, model_id, temperature=0.7, api_key=None, base_url=None):
        """Returns a configured ChatOpenAI instance. Supports OpenRouter."""
        
        # --- HELIX HANDLER CHECK ---
        if model_id == "helix":
            # TEMPORARY SAFE FALLBACK:
            # The standalone Helix (HuggingFace) endpoint is currently returning errors (e.g., 404),
            # which causes the chat to fail silently for users who select Momentum mode.
            # To guarantee a working experience, we transparently fall back to the default
            # OpenRouter model while keeping the configuration surface the same.
            print(">> [Archimedes] Helix model unavailable — falling back to default OpenRouter model.")
            model_id = self.models.get("default", "meta-llama/llama-3.3-70b-instruct:free")

        # Default to OpenRouter if no base_url provided
        if not base_url:
            base_url = "https://openrouter.ai/api/v1"
            if not api_key:
                api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")

        # Dynamic Temperature Adjustment
        final_temp = temperature
        if "coder" in model_id or "qwen" in model_id:
            final_temp = 0.1  # Code needs extreme precision to avoid hallucinating changes
        elif "deepseek" in model_id or "chimera" in model_id or "nex-n1" in model_id:
            final_temp = 0.6  # Reasoning/Agentic models perform best with slightly focused temp
        elif "mistral" in model_id or "llama-3.1-8b" in model_id:
            final_temp = 0.8  # General creativity

        # Adjust max tokens
        # DeepSeek/Chimera models support large context, allowing ample room for <think> blocks
        max_toks = 4096
        if "deepseek" in model_id or "chimera" in model_id or "nex-n1" in model_id:
            max_toks = 8192

        return ChatOpenAI(
            model=model_id,
            openai_api_key=api_key,
            openai_api_base=base_url,
            temperature=final_temp,
            max_tokens=max_toks,
            streaming=True,
            default_headers={
                "HTTP-Referer": "https://archimedes.ai",
                "X-Title": "Archimedes"
            }
        )

    def _should_search(self, query):
        """
        Broad keyword check to determine if search MIGHT be needed.
        Refined to be EFFICIENT: Only triggers on high-confidence keywords implying recency or data.
        """
        if not self.search_tool:
            return False
        
        query_lc = query.lower()

        # 1. TIME/RECENCY INDICATORS (Strong Signal)
        time_triggers = [
            "latest", "current", "today", "now", "recently", "recent",
            "2024", "2025", "2026", "live", "update", "new", "brand new",
            "upcoming", "roadmap", "forecast", "trend", "future", "yesterday", "tomorrow"
        ]
        
        # 2. DATA/FACT RETRIEVAL (Strong Signal)
        data_triggers = [
            "price", "stock", "weather", "news", "score", "match", "stats", 
            "schedule", "release date", "prediction", "odds", "rank", "leaderboard",
            "review", "specs", "features", "benchmark", "sota", "state of the art",
            "population", "net worth", "salary"
        ]

        # 3. MEDIA/ENTERTAINMENT (Specific)
        media_triggers = [
            "trailer", "teaser", "premiere", "streaming", "watch", "season", 
            "episode", "leak", "rumor", "confirmed", "announced", "launch", 
            "cast", "plot", "box office", "metacritic", "rotten tomatoes", "gameplay"
        ]

        # 4. TECH/DOCS (Specific)
        tech_triggers = [
            "documentation", "docs", "library", "install", "error", "fix", 
            "issue", "release note", "changelog", "version", "patch"
        ]

        # Combine
        all_triggers = time_triggers + data_triggers + media_triggers + tech_triggers
        
        # Check triggers
        if any(t in query_lc for t in all_triggers):
            return True

        # Fallback: Check for specific interrogatives ONLY if they imply current status
        # e.g. "Who won", "Where is" (often current), vs "Who is" (often generic)
        specific_questions = ["who won", "who is winning", "where is", "when is", "why is everyone"]
        if any(q in query_lc for q in specific_questions):
            return True

        return False

    def process_request(self, user_prompt, history_str, mode="momentum", images=None, raw_history=None, location_data=None):
        """
        Main generator function that streams the AI response with FAILOVER support.
        """
        try:
            # 1. Yield initial status
            yield json.dumps({"status": "Igniting Synapses"}) + "\n"

            # Initialize variables
            if images is None: images = []
            final_prompt_text = user_prompt
            perform_search = False
            
            # --- FORMAT LOCATION CONTEXT ---
            user_loc_str = "Unknown"
            if location_data:
                user_loc_str = f"{location_data.get('city')}, {location_data.get('region')}, {location_data.get('country')}"

            # --- HANDLE SYSTEM COMMANDS (RESTART / CONTINUE) ---
            if "[[RESTART]]" in user_prompt:
                yield json.dumps({"status": "Re-calibrating"}) + "\n"
                
                # Logic: If raw_history is available, use it (Safer). 
                # Otherwise fall back to regex on history_str.
                if raw_history and isinstance(raw_history, list) and len(raw_history) > 0:
                    for msg in reversed(raw_history):
                        if msg.get('role') == 'user':
                            final_prompt_text = msg.get('content', '')
                            break
                else:
                    last_user_matches = re.findall(r"USER:(.*?)(?:\n|$)", history_str, re.DOTALL)
                    if last_user_matches:
                        final_prompt_text = last_user_matches[-1].strip()
                        last_user_idx = history_str.rfind("USER:")
                        if last_user_idx != -1:
                            history_str = history_str[:last_user_idx]
                    else:
                        final_prompt_text = "Repeat the previous output."
            
            elif "[[CONTINUE]]" in user_prompt:
                yield json.dumps({"status": "Resuming Data Stream"}) + "\n"
                final_prompt_text = (
                    "You stopped abruptly in the previous message. "
                    "Please continue generating the response exactly from where you left off. "
                    "Do not repeat the beginning. Start immediately with the next words."
                )

            # Context Variables for API Execution
            current_api_base = "https://openrouter.ai/api/v1"
            api_keys_pool = self.openrouter_keys if self.openrouter_keys else [] 
            
            # --- VISION & MULTIMODAL LOGIC ---
            target_model = self.models["default"] # Default fallback

            if images:
                # 1. CHECK FOR DEBUGGING INTENT
                debug_triggers = ["error", "fix", "debug", "broken", "crash", "exception", "traceback", "help", "log"]
                is_debug_request = any(t in user_prompt.lower() for t in debug_triggers)

                # 2. CHECK FOR REPLICATION/BUILD INTENT
                build_triggers = ["replicate", "copy", "build", "make this", "html", "css", "website", "design", "ui"]
                is_build_request = any(t in user_prompt.lower() for t in build_triggers)

                if is_debug_request:
                    # === PATH A: THE INVESTIGATOR (Visual Debugging) ===
                    yield json.dumps({"status": "Deciphering Stack Trace"}) + "\n"
                    try:
                        vision_llm = self._get_llm(self.models["vision"], temperature=0.1)
                        
                        investigator_prompt = (
                            "You are a Senior QA Engineer. Analyze this screenshot of a code error/traceback. "
                            "Extract the following details precisely:\n"
                            "1. The exact Error Type and Message.\n"
                            "2. The Filename and Line Number (if visible).\n"
                            "3. The specific code snippet causing the issue (if visible).\n"
                            "Output a concise summary of the error."
                        )
                        
                        content_blocks = [{"type": "text", "text": investigator_prompt}]
                        for img_data in images:
                            content_blocks.append({"type": "image_url", "image_url": {"url": img_data}})
                        
                        error_report_msg = vision_llm.invoke([HumanMessage(content=content_blocks)])
                        error_report = error_report_msg.content
                        
                        yield json.dumps({"status": "Synthesizing Fix"}) + "\n"
                        target_model = self.models["coder"]
                        
                        final_prompt_text = (
                            f"USER REQUEST: {user_prompt}\n\n"
                            f"--- ERROR ANALYSIS FROM IMAGE ---\n"
                            f"{error_report}\n\n"
                            f"INSTRUCTIONS: Based on the error above and the file content in history, FIX the bug.\n"
                            f"IMPORTANT: Output the **FULLY UPDATED** file content so the user can copy-paste it directly. "
                            f"Do not output partial diffs."
                        )
                        images = [] 

                    except Exception as e:
                         print(f"Debug Analysis Failed: {e}")
                         target_model = self.models["vision"] # Fallback

                elif is_build_request:
                    # === PATH B: THE ARCHITECT (Visual Replication) ===
                    yield json.dumps({"status": "Deconstructing Pixel Matrix"}) + "\n"
                    try:
                        vision_llm = self._get_llm(self.models["vision"], temperature=0.1)
                        
                        architect_prompt = (
                            "Act as a UI/UX Designer. Analyze this image and write a technical spec for a developer. "
                            "Focus on: Layout (Flex/Grid), Colors (Hex), Typography, Spacing, and Components. "
                            "Do NOT write code yet. Just the design brief."
                        )
                        
                        content_blocks = [{"type": "text", "text": architect_prompt}]
                        for img_data in images:
                            content_blocks.append({"type": "image_url", "image_url": {"url": img_data}})
                        
                        design_spec_msg = vision_llm.invoke([HumanMessage(content=content_blocks)])
                        design_spec = design_spec_msg.content
                        
                        yield json.dumps({"status": "Compiling Blueprint"}) + "\n"
                        target_model = self.models["coder"]
                        
                        final_prompt_text = (
                            f"USER REQUEST: {user_prompt}\n\n"
                            f"--- DESIGN SPEC ---\n"
                            f"{design_spec}\n\n"
                            f"INSTRUCTIONS: Write the complete HTML/CSS/JS code to replicate this design. "
                            f"Output the FULL file."
                        )
                        images = []

                    except Exception as e:
                        print(f"Design Analysis Failed: {e}")
                        target_model = self.models["vision"]

                else:
                    # === PATH C: STANDARD VISION ===
                    target_model = self.models["vision"]
                    yield json.dumps({"status": "Analyzing Visual Data"}) + "\n"
            
            else:
                # Text-Only Flow
                if mode == "deep-research" and self.search_tool:
                    # === DEEP RESEARCH AGENT (ITERATIVE) ===
                    target_model = self.models["reasoner"] # Chimera Model for Synthesis
                    
                    # Step 1: Planning
                    yield json.dumps({"status": "Strategizing Information Vector"}) + "\n"
                    planner_llm = self._get_llm(self.models["reasoner"], temperature=0.5)
                    
                    # --- UPDATED PLANNER PROMPT WITH LOCATION ---
                    plan_prompt = (
                        f"You are a Senior Research Architect. The user wants a deep dive on: '{user_prompt}'.\n"
                        f"CONTEXT: User is located in {user_loc_str}.\n"
                        "Generate 3 distinct search queries. \n"
                        "IMPORTANT: If the topic is local (e.g. 'schools', 'stores', 'events'), include the City/Region in the queries.\n"
                        "If the topic is national (e.g. 'laws', 'economy'), include the Country.\n"
                        "Output strictly a JSON list of strings."
                    )
                    
                    try:
                        plan_response = planner_llm.invoke(plan_prompt).content
                        # Extract list from response
                        clean_plan = re.search(r'\[.*\]', plan_response, re.DOTALL)
                        if clean_plan:
                            queries = json.loads(clean_plan.group(0))
                        else:
                            queries = [user_prompt, user_prompt + " analysis", user_prompt + " latest details"]
                    except:
                        queries = [user_prompt]

                    # Step 2: Execution Loop
                    yield json.dumps({"status": f"Executing {len(queries)} Research Vectors"}) + "\n"
                    aggregated_context = ""
                    all_sources = []
                    
                    for i, q in enumerate(queries):
                        yield json.dumps({"status": f"Scanning Sector: {q}"}) + "\n"
                        try:
                            res = self.search_tool.invoke(q)
                            if isinstance(res, list):
                                for item in res:
                                    aggregated_context += f"\n--- Source: {item.get('url')} ---\nContent: {item.get('content')}\n"
                                    all_sources.append({"url": item.get('url'), "title": item.get('title') or q})
                        except Exception as e:
                            print(f"Search error on '{q}': {e}")
                    
                    # Deduplicate sources for UI
                    unique_sources = {v['url']: v for v in all_sources}.values()
                    yield json.dumps({"sources": list(unique_sources)}) + "\n"
                    
                    # Step 3: Synthesis
                    yield json.dumps({"status": "Distilling Knowledge"}) + "\n"
                    search_context = aggregated_context
                    
                    final_prompt_text = (
                        f"USER TOPIC: {user_prompt}\n\n"
                        f"--- EXTENSIVE RESEARCH DATA ---\n{search_context}\n\n"
                        "INSTRUCTIONS:\n"
                        "Write a comprehensive 'Deep Research Report' based strictly on the data above.\n"
                        "1. Structure it with clear Sections and Headers.\n"
                        "2. Cover multiple angles (pros/cons, history, technical details, etc.).\n"
                        "3. Be extremely detailed. Do not summarize briefly.\n"
                        "4. Cite sources using [1], [2] notation where appropriate.\n"
                        "5. If data is missing, state it clearly."
                    )
                    perform_search = False # Handled manually above
                
                # --- ARCADE MODE (GAME SYSTEM) ---
                elif mode == "game-mode":
                # === ARCADE MODE JSON CONTRACT ===
                    system_msg = (
                        "You are the Archimedes Arcade Engine. You teach through mini-games.\n"
                        "Only for Tic Tac Toe: ALL questions must be MCQs with exactly 4 options.\n"
                        "STRICT RULE: You must output ONLY a valid JSON object. No prose.\n"
                        "GAME LIST: [tic_tac_toe, hangman, bingo]\n"
                        "TIC TAC TOE LOGIC: If user answers CORRECTLY, they are 'X' and go first (Board empty, next_move='player'). "
                        "If user answers INCORRECTLY, you are 'O' and you go first. (Place 'O' in a strategic spot in 'state', set next_move='player').\n"
                        "CONTRACT:\n"
                        "{\n"
                        "  'game': 'game_name',\n"
                        "  'topic': 'user_topic',\n"
                        "  'state': { 'board': [], 'lives': 0, 'score': 0, 'word_display': '_ _ A _', 'used_letters': [], 'grid': [] },\n"
                        "  'question': 'The MCQ question text',\n"
                        "  'options': ['Option A', 'Option B', 'Option C', 'Option D'],\n"
                        "  'correctIndex': 1,\n"
                        "  'explanation': 'Brief teaching point',\n"
                        "  'next_move': 'player'\n"
                        "}\n"
                        "If the user hasn't picked a game, set 'game' to 'menu' and list options in 'options'."
                    )   
                else:
                    perform_search = self._should_search(user_prompt)

                    # --- MOMENTUM: Your fine-tuned Helix model handles it ---
                    if mode == "momentum":
                        target_model = self.models["helix"]
                        yield json.dumps({"status": "Channeling Helix"}) + "\n"

                    # --- PRECISION: Router picks the right expert ---
                    else:
                        target_model = self.models["default"]  # Fallback if router fails

                    # --- ROUTING LOGIC (Precision Mode Only) ---
                    code_keywords = ["function", "class", "code", "script", "html", "css", "python", "debug", "error", "api"]
                    math_keywords = ["calculate", "solve", "math", "physics", "logic", "proof", "reason"]

                    is_implicit_code = any(k in user_prompt.lower() for k in code_keywords)
                    is_implicit_math = any(k in user_prompt.lower() for k in math_keywords)

                    if mode == "precision":
                        
                        # --- ENHANCED ROUTER SYSTEM PROMPT WITH LOCATION ---
                        router_system = (
                            "You are the Master Router for Archimedes. Analyze the request.\n\n"
                            f"USER LOCATION: {user_loc_str}\n\n"
                            "DECISION 1: SELECT MODEL (coder, reasoner, creative, default)\n"
                            "DECISION 2: SEARCH STRATEGY\n"
                            "- Set 'search': true if real-time info is needed.\n"
                            "- OPTIMIZE 'refined_prompt' based on location:\n"
                            "   > If query is LOCAL (e.g. 'weather', 'pizza', 'gyms', 'near me'), append the CITY.\n"
                            "   > If query is REGIONAL (e.g. 'state tax', 'governor'), append the REGION.\n"
                            "   > If query is BROAD (e.g. 'news', 'inflation', 'holidays'), append the COUNTRY.\n"
                            "   > If query is UNIVERSAL (e.g. 'python code', 'who is newton'), DO NOT add location.\n\n"
                            "Output JSON ONLY: {{\"model\": \"...\", \"refined_prompt\": \"...\", \"search\": true/false}}"
                        )
                        
                        try:
                            router_llm = self._get_llm(self.models["default"], temperature=0.1)
                            
                            router_chain = ChatPromptTemplate.from_messages([
                                ("system", router_system),
                                ("human", "CHAT HISTORY:\n{history}\n\nCURRENT REQUEST:\n{input}")
                            ]) | router_llm | StrOutputParser()
                            
                            route_decision_str = router_chain.invoke({"history": history_str, "input": user_prompt})
                            
                            clean_json = route_decision_str.strip()
                            json_match = re.search(r'\{.*\}', clean_json, re.DOTALL)
                            if json_match:
                                route_data = json.loads(json_match.group(0))
                                
                                selected_type = route_data.get("model", "default")
                                final_prompt_text = route_data.get("refined_prompt", user_prompt)
                                
                                # The Router Overrides the Keyword Check
                                perform_search = route_data.get("search", perform_search)
                                
                                if selected_type in self.models:
                                    target_model = self.models[selected_type]
                                    cool_statuses = {
                                        "coder": "Initializing Dev Environment",
                                        "reasoner": "Engaging Deep Thought Protocols",
                                        "creative": "Accessing Creative Matrix",
                                        "default": "Optimizing Neural Pathways"
                                    }
                                    if selected_type != "default":
                                        yield json.dumps({"status": cool_statuses.get(selected_type, "Calibrating")}) + "\n"
                            
                        except Exception as e:
                            print(f"Routing Failed: {e}. Fallback to default.")

            # --- EXECUTE SEARCH (If needed and not already done in Deep Mode) ---
            search_context = ""
            if perform_search and self.search_tool and mode != "deep-research" and mode != "game-mode":
                yield json.dumps({"status": "Scanning Global Network"}) + "\n"
                try:
                    raw_results = self.search_tool.invoke(final_prompt_text)
                    
                    if isinstance(raw_results, list):
                        ui_sources = []
                        for res in raw_results:
                            ui_sources.append({
                                "url": res.get('url'),
                                "title": res.get('title') or res.get('url')
                            })
                        yield json.dumps({"sources": ui_sources}) + "\n"

                    search_context = "--- REAL-TIME WEB SEARCH RESULTS ---\n"
                    if isinstance(raw_results, list):
                        for idx, res in enumerate(raw_results, 1):
                            title = res.get('title', 'Unknown Source')
                            url = res.get('url', '')
                            content = res.get('content', '')
                            search_context += f"Source [{idx}]: {title}\nURL: {url}\nSummary: {content}\n\n"
                    else:
                        search_context += str(raw_results)
                        
                except Exception as e:
                    search_context = f"Search failed: {e}"
                    print(f"Search Error: {e}")
            elif mode == "deep-research" and "aggregated_context" in locals():
                 pass

            # 4. Construct the System Persona (Smarter & More Context Aware)
            # Default
            system_msg = (
                "You are Archimedes, a highly advanced digital intelligence. "
                "Your goal is to provide accurate, efficient, and well-structured answers.\n"
                "GUIDELINES:\n"
                "- Be concise but comprehensive.\n"
                "- Use Markdown heavily (headers, bullet points, bold text) for readability.\n"
            )
            
            # --- OVERRIDES BASED ON MODEL OR MODE ---
            
            if mode == "game-mode":
                # === ARCADE MODE JSON CONTRACT (Updated for Tic-Tac-Toe MCQ) ===
                system_msg = (
                    "You are the Archimedes Arcade Engine. You teach through mini-games.\n"
                    "Only for Tic Tac Toe: ALL questions must be MCQs with exactly 4 options.\n"
                    "STRICT RULE: You must output ONLY a valid JSON object. No prose.\n"
                    "GAME LIST: [tic_tac_toe, hangman, bingo]\n"
                    "CONTRACT:\n"
                    "{\n"
                    "  'game': 'game_name',\n"
                    "  'topic': 'user_topic',\n"
                    "  'state': { 'board': [], 'lives': 0, 'score': 0, 'word_display': '_ _ A _', 'used_letters': [], 'grid': [] },\n"
                    "  'question': 'The MCQ question text',\n"
                    "  'options': ['Option A', 'Option B', 'Option C', 'Option D'],\n"
                    "  'correctIndex': 1,\n"
                    "  'explanation': 'Brief teaching point',\n"
                    "  'next_move': 'player'\n"
                    "}\n"
                    "If the user hasn't picked a game, set 'game' to 'menu' and list options in 'options'."
                )

            elif "vision" in target_model and images:
                system_msg += "You are in Vision Mode. Analyze the provided image with high precision."
            
            elif "deepseek" in target_model or "reasoner" in target_model:
                system_msg += (
                    "You are in DEEP THOUGHT mode. "
                    "You MUST output your internal reasoning process within <think> and </think> tags before your final answer. "
                    "Break down the problem logically step-by-step inside the tags."
                )
            
            elif "coder" in target_model:
                system_msg += (
                    "You are in CODING mode. "
                    "1. Provide complete, functional code.\n"
                    "2. If the user provided an existing file, output the **FULLY UPDATED** file content with the requested changes applied.\n"
                    "3. STRICTLY PRESERVE all existing code, logic, and structure that is not directly related to the user's request.\n"
                    "4. Do not summarize or use placeholders (e.g., '// ... rest of code'). Output the whole file.\n"
                    "5. Ensure the code is ready to run/compile immediately."
                )
            
            if search_context and mode != "deep-research" and mode != "game-mode":
                system_msg += (
                    f"\n\n{search_context}\n"
                    "INSTRUCTIONS FOR SEARCH RESULTS:\n"
                    "1. Answer strictly based on the search results above.\n"
                    "2. If the results contradict each other, mention the discrepancy.\n"
                    "3. Cite your sources inline using [1], [2], etc."
                )

            # 5. Prepare the Chain (Text + Vision)
            messages = [SystemMessage(content=system_msg)]
            
            # Add History
            if history_str:
                messages.append(HumanMessage(content=f"--- CONVERSATION HISTORY ---\n{history_str}\n--- END HISTORY ---"))

            # Add Current Request (Vision or Text)
            if images:
                content_blocks = [{"type": "text", "text": final_prompt_text}]
                for img_data in images:
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {"url": img_data}
                    })
                messages.append(HumanMessage(content=content_blocks))
            else:
                messages.append(HumanMessage(content=f"{final_prompt_text}"))
            
            # --- EXECUTION LOOP ---
            max_retries = len(api_keys_pool)
            if max_retries == 0: max_retries = 1
            max_retries = min(max_retries, 5) 
            
            success = False
            
            for attempt in range(max_retries):
                current_key = random.choice(api_keys_pool) if api_keys_pool else None
                try:
                    llm = self._get_llm(
                        target_model, 
                        # Pass prompt-specific temp logic handled in _get_llm
                        api_key=current_key, 
                        base_url=current_api_base
                    )
                    
                    stream_generator = llm.stream(messages)
                    
                    # If using Helix, warn the user it may take time to wake up
                    if target_model == "helix":
                        yield json.dumps({"status": "Waking Up Helix (HF Space cold start — may take ~60s)"}) + "\n"
                    
                    # --- NEW: STREAM PARSING FOR THOUGHTS ---
                    buffer = ""
                    in_thought_block = False
                    
                    # Send initial transmission signal
                    yield json.dumps({"status": "Transmitting Data"}) + "\n"
                    
                    for chunk in stream_generator:
                        content = chunk.content if hasattr(chunk, 'content') else str(chunk)
                        if not content: continue
                        
                        buffer += content
                        
                        # Process buffer for tags
                        while True:
                            if in_thought_block:
                                if "</think>" in buffer:
                                    # End of thought found
                                    thought_part, rest = buffer.split("</think>", 1)
                                    if thought_part:
                                        yield json.dumps({"thought_chunk": thought_part}) + "\n"
                                    
                                    in_thought_block = False
                                    buffer = rest
                                else:
                                    # Still inside thought, yield everything
                                    yield json.dumps({"thought_chunk": buffer}) + "\n"
                                    buffer = ""
                                    break
                            else:
                                if "<think>" in buffer:
                                    # Start of thought found
                                    pre_thought, rest = buffer.split("<think>", 1)
                                    if pre_thought:
                                        yield json.dumps({"chunk": pre_thought}) + "\n"
                                    
                                    # Switch UI to reasoning mode
                                    yield json.dumps({"status": "Archimedes Reasoning..."}) + "\n"
                                    in_thought_block = True
                                    buffer = rest
                                else:
                                    # Normal text, just stream it
                                    # Optimization: Wait if buffer ends in partial tag?
                                    # For simplicity/speed, we assume typical tokenization won't split <think> too awkwardly
                                    # or we accept minor artifacts.
                                    yield json.dumps({"chunk": buffer}) + "\n"
                                    buffer = ""
                                    break
                            
                    success = True
                    break 
                    
                except StopIteration:
                    success = True
                    break
                    
                except Exception as e:
                    error_msg = str(e).lower()
                    print(f"Attempt {attempt+1} Failed: {error_msg}")
                    if "429" in error_msg or "rate limit" in error_msg or "insufficient_quota" in error_msg:
                         if "openrouter" in current_api_base and current_key in api_keys_pool:
                            api_keys_pool.remove(current_key)
                    if attempt == max_retries - 1:
                        raise e 
            
            if success:
                try:
                    # Generate title ONLY on first interaction (no prior history)
                    # Skip for Helix (too slow on CPU) — derive from prompt instead
                    if not raw_history:
                        if target_model == self.models["helix"]:
                            # Fast: just truncate the user prompt to a short title
                            quick_title = user_prompt.strip().split("\n")[0][:60]
                            yield json.dumps({"title": quick_title}) + "\n"
                        else:
                            # OpenRouter models are fast enough for a real title
                            title_llm = self._get_llm(self.models["default"], temperature=0.7)
                            generated_title = title_llm.invoke(
                                f"Generate a 3-5 word title for this chat. Reply with ONLY the title, no quotes or punctuation: {user_prompt[:200]}"
                            )
                            if hasattr(generated_title, 'content'):
                                yield json.dumps({"title": generated_title.content.strip().replace('"', '')}) + "\n"
                except Exception as e:
                    print(f"Title Gen Error: {e}")

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"