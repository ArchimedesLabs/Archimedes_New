import os
import json
import traceback
import re
import random
import time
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
            # The Brain: Meta Llama 3.3 70B (Smartest Free Open Model for general chat)
            "default": "meta-llama/llama-3.3-70b-instruct:free",
            
            # The Specialist: Coding (Qwen is consistently best for code)
            "coder": "qwen/qwen-2.5-coder-32b-instruct:free",
            
            # The Specialist: Deep Research / Reasoning
            # UPDATED: Switched to TNG DeepSeek R1T2 Chimera (from your screenshot)
            # This model is optimized for reasoning (<think> tags) and speed.
            "reasoner": "tngtech/deepseek-r1t2-chimera:free",
            
            # The Specialist: Creative Writing
            "creative": "mistralai/mistral-small-24b-instruct-2501:free",
            
            # The Specialist: Vision
            "vision": "amazon/nova-2-lite-v1:free"
        }

    def _get_llm(self, model_id, temperature=0.7, api_key=None, base_url=None):
        """Returns a configured ChatOpenAI instance. Supports OpenRouter."""
        
        # Default to OpenRouter if no base_url provided
        if not base_url:
            base_url = "https://openrouter.ai/api/v1"
            if not api_key:
                api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")

        # Dynamic Temperature Adjustment
        final_temp = temperature
        if "coder" in model_id or "qwen" in model_id:
            final_temp = 0.2  # Code needs precision
        elif "deepseek" in model_id or "chimera" in model_id:
            final_temp = 0.6  # Reasoning needs slight flexibility but focus
        elif "mistral" in model_id:
            final_temp = 0.8  # Creativity needs randomness

        # Adjust max tokens
        # DeepSeek/Chimera models support large context, allowing ample room for <think> blocks
        max_toks = 4096
        if "deepseek" in model_id or "chimera" in model_id:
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
        """
        if not self.search_tool:
            return False
            
        # Expanded Triggers for "Latest Information"
        triggers = [
            "who is", "who won", "what is", "where is", "when is", "how to", "how do", 
            "why is", "which", "define", "meaning", "explain",
            "price", "weather", "news", "latest", "current", "today", "now",
            "recently", "2024", "2025", "live", "schedule", "result", "update",
            "release date", "roadmap", "upcoming", "forecast", "trend",
            "score", "match", "stock", "stats", "vs", "top", "leader", "rank",
            "prediction", "odds", "ucl", "champions league", "cup", "game",
            "best", "models", "state of the art", "sota", "benchmark", "review",
            "specs", "features", "documentation", "docs", "library", "install",
            "error", "fix", "issue", "release note"
        ]
        return any(t in query.lower() for t in triggers)

    def process_request(self, user_prompt, history_str, mode="momentum", images=None, raw_history=None):
        """
        Main generator function that streams the AI response with FAILOVER support.
        """
        try:
            # 1. Yield initial status
            yield json.dumps({"status": "Thinking..."}) + "\n"

            # Initialize variables
            if images is None: images = []
            final_prompt_text = user_prompt
            perform_search = False
            
            # --- HANDLE SYSTEM COMMANDS (RESTART / CONTINUE) ---
            if "[[RESTART]]" in user_prompt:
                yield json.dumps({"status": "Regenerating..."}) + "\n"
                
                # Logic: If raw_history is available, use it (Safer). 
                # Otherwise fall back to regex on history_str.
                if raw_history and isinstance(raw_history, list) and len(raw_history) > 0:
                    # Find the last message with role='user'
                    # We iterate backwards
                    for msg in reversed(raw_history):
                        if msg.get('role') == 'user':
                            final_prompt_text = msg.get('content', '')
                            # Adjust history_str logic is tricky here without rebuilding it, 
                            # but usually 'final_prompt_text' is enough for the LLM context 
                            # if we just exclude the very last bot error.
                            break
                else:
                    # Legacy Regex Fallback
                    last_user_matches = re.findall(r"USER:(.*?)(?:\n|$)", history_str, re.DOTALL)
                    if last_user_matches:
                        final_prompt_text = last_user_matches[-1].strip()
                        last_user_idx = history_str.rfind("USER:")
                        if last_user_idx != -1:
                            history_str = history_str[:last_user_idx]
                    else:
                        final_prompt_text = "Repeat the previous output."
            
            elif "[[CONTINUE]]" in user_prompt:
                yield json.dumps({"status": "Continuing..."}) + "\n"
                final_prompt_text = (
                    "You stopped abruptly in the previous message. "
                    "Please continue generating the response exactly from where you left off. "
                    "Do not repeat the beginning. Start immediately with the next words."
                )

            # Context Variables for API Execution
            current_api_base = "https://openrouter.ai/api/v1"
            api_keys_pool = self.openrouter_keys if self.openrouter_keys else [] 
            
            # --- VISION & MULTIMODAL LOGIC ---
            if images:
                # 1. CHECK FOR DEBUGGING INTENT
                debug_triggers = ["error", "fix", "debug", "broken", "crash", "exception", "traceback", "help", "log"]
                is_debug_request = any(t in user_prompt.lower() for t in debug_triggers)

                # 2. CHECK FOR REPLICATION/BUILD INTENT
                build_triggers = ["replicate", "copy", "build", "make this", "html", "css", "website", "design", "ui"]
                is_build_request = any(t in user_prompt.lower() for t in build_triggers)

                if is_debug_request:
                    # === PATH A: THE INVESTIGATOR (Visual Debugging) ===
                    yield json.dumps({"status": "Reading Error Logs..."}) + "\n"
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
                        
                        yield json.dumps({"status": "Patching Code..."}) + "\n"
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
                    yield json.dumps({"status": "Scanning Design Specs..."}) + "\n"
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
                        
                        yield json.dumps({"status": "Constructing..."}) + "\n"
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
                    yield json.dumps({"status": "Analyzing Image..."}) + "\n"
            
            else:
                # Text-Only Flow - Check for Deep Research Mode
                if mode == "deep-research" and self.search_tool:
                    # === DEEP RESEARCH AGENT (ITERATIVE) ===
                    target_model = self.models["reasoner"] # Chimera Model for Synthesis
                    
                    # Step 1: Planning
                    yield json.dumps({"status": "Planning research strategy..."}) + "\n"
                    planner_llm = self._get_llm(self.models["reasoner"], temperature=0.5)
                    
                    plan_prompt = (
                        f"You are a Senior Research Architect. The user wants a deep dive on: '{user_prompt}'.\n"
                        "Generate 3 distinct, specific, and high-value search queries that would cover different aspects of this topic comprehensively.\n"
                        "Output strictly a JSON list of strings. Example: [\"query1\", \"query2\", \"query3\"]"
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
                    yield json.dumps({"status": f"Executing {len(queries)} research cycles..."}) + "\n"
                    aggregated_context = ""
                    all_sources = []
                    
                    for i, q in enumerate(queries):
                        yield json.dumps({"status": f"Researching: {q}..."}) + "\n"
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
                    yield json.dumps({"status": "Synthesizing Deep Report..."}) + "\n"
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

                else:
                    # Standard Momentum/Precision Mode
                    target_model = self.models["default"]
                    perform_search = self._should_search(user_prompt)

                    # --- ROUTING LOGIC (Precision Mode OR Complex Queries) ---
                    code_keywords = ["function", "class", "code", "script", "html", "css", "python", "debug", "error", "api"]
                    math_keywords = ["calculate", "solve", "math", "physics", "logic", "proof", "reason"]
                    
                    is_implicit_code = any(k in user_prompt.lower() for k in code_keywords)
                    is_implicit_math = any(k in user_prompt.lower() for k in math_keywords)

                    if mode == "precision" or is_implicit_code or is_implicit_math and not images:
                        if mode == "precision":
                            yield json.dumps({"status": "Analyzing intent..."}) + "\n"
                        
                        # Enhanced Router Prompt
                        router_system = (
                            "You are the Master Router for Archimedes. Analyze the request.\n"
                            "Select the BEST model based on the following rules:\n"
                            "1. 'coder': writing code, debugging, explaining programming concepts, HTML/CSS.\n"
                            "2. 'reasoner': math problems, logic puzzles, physics, complex step-by-step reasoning.\n"
                            "3. 'creative': poems, stories, roleplay, creative writing.\n"
                            "4. 'default': general chat, summaries, simple questions, search-based queries.\n\n"
                            "Also determine if SEARCH is needed (true/false) for real-time info.\n"
                            "Output a JSON object ONLY: {{\"model\": \"...\", \"refined_prompt\": \"...\", \"search\": true/false}}"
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
                                
                                if route_data.get("search") is True:
                                    perform_search = True
                                
                                if selected_type in self.models:
                                    target_model = self.models[selected_type]
                                    nice_names = {
                                        "coder": "Qwen 2.5 (Coding)",
                                        "reasoner": "DeepSeek Chimera (Reasoning)",
                                        "creative": "Mistral (Creative)",
                                        "default": "Llama 3.3 (General)"
                                    }
                                    if selected_type != "default":
                                        yield json.dumps({"status": f"Routing to {nice_names.get(selected_type, 'Specialist')}..."}) + "\n"
                            
                        except Exception as e:
                            print(f"Routing Failed: {e}. Fallback to default.")

            # --- EXECUTE SEARCH (If needed and not already done in Deep Mode) ---
            search_context = ""
            if perform_search and self.search_tool and mode != "deep-research":
                yield json.dumps({"status": "Searching the web..."}) + "\n"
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
            system_msg = (
                "You are Archimedes, a highly advanced digital intelligence. "
                "Your goal is to provide accurate, efficient, and well-structured answers.\n"
                "GUIDELINES:\n"
                "- Be concise but comprehensive.\n"
                "- Use Markdown heavily (headers, bullet points, bold text) for readability.\n"
            )
            
            if "vision" in target_model and images:
                system_msg += "You are in Vision Mode. Analyze the provided image with high precision."
            elif "deepseek" in target_model:
                system_msg += (
                    "You are in DEEP THOUGHT mode. "
                    "You must output your internal reasoning process within <think> tags before the final answer. "
                    "Break down the problem logically."
                )
            elif "coder" in target_model:
                system_msg += (
                    "You are in CODING mode. "
                    "1. Provide complete, functional code.\n"
                    "2. Do not leave placeholders like '// ... rest of code'.\n"
                    "3. If updating a file, output the FULL file content.\n"
                    "4. Use best practices and modern syntax."
                )
            
            if search_context and mode != "deep-research":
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
                    first_chunk = next(stream_generator)
                    
                    yield json.dumps({"status": "Responding..."}) + "\n"
                    
                    if hasattr(first_chunk, 'content'):
                        yield json.dumps({"chunk": first_chunk.content}) + "\n"
                    else:
                        yield json.dumps({"chunk": str(first_chunk)}) + "\n"
                    
                    for chunk in stream_generator:
                        content = chunk.content if hasattr(chunk, 'content') else str(chunk)
                        if content:
                            yield json.dumps({"chunk": content}) + "\n"
                            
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
                    # Generate title only if it's the start of a chat or very short history
                    if len(history_str) < 500:
                        title_llm = self._get_llm(self.models["default"], temperature=0.7)
                        generated_title = title_llm.invoke(f"Generate a 3-5 word title for: {user_prompt[:200]}")
                        if hasattr(generated_title, 'content'):
                            yield json.dumps({"title": generated_title.content.strip().replace('"', '')}) + "\n"
                except Exception as e:
                    print(f"Title Gen Error: {e}")

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"