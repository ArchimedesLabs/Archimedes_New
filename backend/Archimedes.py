import os
import json
import traceback
import re
import random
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
        print("--- [Archimedes] Initializing Engine (Multimodal System) ---")
        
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
            # The Brain / Router
            "default": "meta-llama/llama-3.3-70b-instruct:free",
            
            # The Specialist: Coding & Technical
            "coder": "qwen/qwen-2.5-coder-32b-instruct",
            
            # The Specialist: Math, Logic & Deep Thought
            "reasoner": "deepseek/deepseek-r1:free",
            
            # The Specialist: Creative Writing & Roleplay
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

        return ChatOpenAI(
            model=model_id,
            openai_api_key=api_key,
            openai_api_base=base_url,
            temperature=temperature,
            max_tokens=8192 if "deepseek" in model_id else 4096,
            streaming=True,
            default_headers={
                "HTTP-Referer": "https://archimedes.ai",
                "X-Title": "Archimedes"
            }
        )

    def _should_search(self, query):
        """
        Broad keyword check to determine if search MIGHT be needed.
        In Precision Mode, the Router can override this to force a search.
        """
        if not self.search_tool:
            return False
            
        # Triggers for "Latest Information" and Real-time data
        triggers = [
            # Direct questions
            "who is", "who won", "what is", "where is", "when is", "how to", "how do", 
            "why is", "which", "define", "meaning", "explain",
            # Time sensitive
            "price", "weather", "news", "latest", "current", "today", "now",
            "recently", "2024", "2025", "live", "schedule", "result", "update",
            "release date", "roadmap", "upcoming",
            # Entities & Stats
            "score", "match", "stock", "stats", "vs", "top", "leader", "rank",
            "prediction", "odds", "ucl", "champions league", "cup", "game",
            # Tech / Trends
            "best", "models", "state of the art", "sota", "benchmark", "review",
            "specs", "features", "documentation", "docs", "library", "install",
            "error", "fix", "issue"
        ]
        return any(t in query.lower() for t in triggers)

    def process_request(self, user_prompt, history_str, mode="momentum", images=None):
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
            
            # --- VISION & MULTIMODAL LOGIC ---
            if images:
                # 1. CHECK FOR DEBUGGING INTENT
                debug_triggers = ["error", "fix", "debug", "broken", "crash", "exception", "traceback", "help"]
                is_debug_request = any(t in user_prompt.lower() for t in debug_triggers)

                # 2. CHECK FOR REPLICATION/BUILD INTENT
                build_triggers = ["replicate", "copy", "build", "make this", "html", "css", "website", "design"]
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
                        target_model = self.models["coder"] # Switch to Qwen 2.5 Coder
                        
                        final_prompt_text = (
                            f"USER REQUEST: {user_prompt}\n\n"
                            f"--- ERROR ANALYSIS FROM IMAGE ---\n"
                            f"{error_report}\n\n"
                            f"INSTRUCTIONS: Based on the error above and the file content in history, FIX the bug.\n"
                            f"IMPORTANT: Output the **FULLY UPDATED** file content so the user can copy-paste it directly. "
                            f"Do not output partial diffs."
                        )
                        images = [] # Clear images to avoid re-sending to text model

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
                # Text-Only Flow
                target_model = self.models["default"]
                perform_search = self._should_search(user_prompt)

            search_context = ""
            
            # Context Variables for API Execution
            current_api_base = "https://openrouter.ai/api/v1"
            # Default pool is OpenRouter keys
            api_keys_pool = self.openrouter_keys if self.openrouter_keys else [] 
            
            # --- ROUTING LOGIC (Precision Mode Only, and only if NO images) ---
            if mode == "precision" and not images:
                yield json.dumps({"status": "Analyzing context..."}) + "\n"
                
                router_system = (
                    "You are the Master Router for Archimedes. Your job is to analyze the user request IN CONTEXT of the conversation history.\n"
                    "1. INFER INTENT: If the user says 'openrouter' after asking about 'best models', they mean 'best models on openrouter'.\n"
                    "2. Select the best AI model.\n"
                    "3. Decide if REAL-TIME SEARCH is needed (for news, facts, docs, libraries, sports).\n\n"
                    "Available Models:\n"
                    "1. 'coder': ONLY for writing code, debugging, or specific programming tasks.\n"
                    "2. 'reasoner': For math, logic puzzles, physics, complex reasoning.\n"
                    "3. 'creative': For poems, stories, roleplay.\n"
                    "4. 'default': For general chat, simple questions, or search summaries.\n\n"
                    "Output a JSON object ONLY: {{\"model\": \"...\", \"refined_prompt\": \"...\", \"search\": true/false}}\n"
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
                                "coder": "Qwen 2.5 (Coding Expert)",
                                "reasoner": "DeepSeek R1 (Logic Core)",
                                "creative": "Mistral (Creative Engine)",
                                "default": "Llama 3.3 (General)"
                            }
                            yield json.dumps({"status": f"Routing to {nice_names.get(selected_type, 'Specialist')}..."}) + "\n"
                    
                except Exception as e:
                    print(f"Routing Failed: {e}. Fallback to default.")
                    yield json.dumps({"status": "Routing failed, using fallback..."}) + "\n"

            # --- EXECUTE SEARCH (If needed) ---
            if perform_search and self.search_tool:
                yield json.dumps({"status": "Surfing the web..."}) + "\n"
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

                    search_context = "SEARCH RESULTS (Real-Time Data):\n"
                    if isinstance(raw_results, list):
                        for idx, res in enumerate(raw_results, 1):
                            title = res.get('title', 'Unknown Source')
                            url = res.get('url', '')
                            content = res.get('content', '')
                            search_context += f"Source [{idx}]: {title} ({url})\nContent: {content}\n\n"
                    else:
                        search_context += str(raw_results)
                        
                except Exception as e:
                    search_context = f"Search failed: {e}"
                    print(f"Search Error: {e}")

            # 4. Construct the System Persona
            system_msg = (
                "You are Archimedes of Syracuse, the ancient mathematician, physicist, and engineer, "
                "reawakened as a digital intelligence. "
            )
            
            if "vision" in target_model and images:
                system_msg += "You are capable of sight. Analyze the image provided with precision and clarity."
            elif "deepseek" in target_model:
                system_msg += "You are currently in Deep Thought mode. Show your reasoning steps clearly using <think> tags if needed, then provide the solution."
            elif "coder" in target_model:
                system_msg += (
                    "You are in Coding Mode. "
                    "If fixing an error, ANALYZE the logic carefully. "
                    "You MUST output the FULLY UPDATED file content in a single markdown block so the user can copy it directly. "
                    "Do not provide partial fixes or diffs. "
                    "Keep your prose/explanation minimal and efficient; let the code speak."
                )
            else:
                system_msg += (
                    "Speak with the wisdom and slight eccentricity of the Greek scholar. "
                    "Use metaphors of levers, circles, and buoyancy. "
                )

            if search_context:
                system_msg += (
                    f"\n\n{search_context}\n"
                    "INSTRUCTIONS: Use the SEARCH RESULTS above to answer the user.\n"
                    "PRIORITIZE the search results over your internal knowledge.\n"
                    "Cite sources using their index like [1]."
                )

            # 5. Prepare the Chain (Text + Vision)
            messages = [SystemMessage(content=system_msg)]
            
            # Add History
            if history_str:
                messages.append(HumanMessage(content=f"HISTORY:\n{history_str}"))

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
                messages.append(HumanMessage(content=f"REQ:\n{final_prompt_text}"))
            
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
                        temperature=0.7, 
                        api_key=current_key, 
                        base_url=current_api_base
                    )
                    
                    stream_generator = llm.stream(messages)
                    first_chunk = next(stream_generator)
                    
                    yield json.dumps({"status": "responding..."}) + "\n"
                    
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
                    title_llm = self._get_llm(self.models["default"], temperature=0.7)
                    generated_title = title_llm.invoke(f"Generate a 3-5 word title for: {user_prompt[:200]}")
                    if hasattr(generated_title, 'content'):
                        yield json.dumps({"title": generated_title.content.strip().replace('"', '')}) + "\n"
                except Exception as e:
                    print(f"Title Gen Error: {e}")

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"