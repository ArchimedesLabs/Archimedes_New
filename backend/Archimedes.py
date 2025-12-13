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
        print("--- [Archimedes] Initializing Engine (Multi-Model System) ---")
        
        # --- API KEY ROTATION LOGIC ---
        # Scans environment for any variable starting with OPENROUTER_API_KEY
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

        # --- MODEL FLEET (All Free Tier on OpenRouter) ---
        self.models = {
            # The Brain / Router
            "default": "meta-llama/llama-3.3-70b-instruct:free",
            
            # The Specialist: Coding & Technical
            "coder": "qwen/qwen-2.5-coder-32b-instruct:free",
            
            # The Specialist: Math, Logic & Deep Thought
            "reasoner": "deepseek/deepseek-r1:free",
            
            # The Specialist: Creative Writing & Roleplay
            "creative": "mistralai/mistral-small-24b-instruct-2501:free"
        }

    def _get_llm(self, model_id, temperature=0.7, api_key=None):
        """Returns a configured ChatOpenAI instance for OpenRouter with Random Key Rotation."""
        
        # Select a random key from the available pool if not explicitly provided
        if api_key:
            selected_key = api_key
        else:
            selected_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")

        return ChatOpenAI(
            model=model_id,
            openai_api_key=selected_key,
            openai_api_base="https://openrouter.ai/api/v1",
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
        Efficiently determines if the user wants real-time information.
        """
        if not self.search_tool:
            return False
            
        # Triggers for "Latest Information" and Real-time data
        triggers = [
            "who is", "who won", "price", "weather", "news", "latest", 
            "current", "today", "score", "match", "stock", "when is",
            "recently", "2024", "2025", "live", "schedule", "result",
            "vs", "update", "release date", "top", "leader", "stats",
            "prediction", "odds", "ucl", "champions league", "cup", "game"
        ]
        return any(t in query.lower() for t in triggers)

    def process_request(self, user_prompt, history_str, mode="momentum"):
        """
        Main generator function that streams the AI response with FAILOVER support.
        """
        try:
            # 1. Yield initial status
            yield json.dumps({"status": "Thinking..."}) + "\n"

            # 2. Smart Search Decision
            search_context = ""
            if self._should_search(user_prompt):
                yield json.dumps({"status": "Surfing the web..."}) + "\n"
                try:
                    raw_results = self.search_tool.invoke(user_prompt)
                    
                    # Send Sources to Frontend
                    if isinstance(raw_results, list):
                        ui_sources = []
                        for res in raw_results:
                            ui_sources.append({
                                "url": res.get('url'),
                                "title": res.get('title') or res.get('url')
                            })
                        yield json.dumps({"sources": ui_sources}) + "\n"

                    # Format Context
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

            # --- ROUTING LOGIC (Precision Mode Only) ---
            target_model = self.models["default"]
            final_prompt_text = user_prompt
            
            if mode == "precision":
                yield json.dumps({"status": "Analyzing complexity..."}) + "\n"
                
                # ROUTER PROMPT
                router_system = (
                    "You are the Master Router for Archimedes. Your job is to analyze the user request "
                    "and select the best AI model to handle it. \n"
                    "Available Models:\n"
                    "1. 'coder': For Python, HTML, CSS, JavaScript, debugging, or technical docs.\n"
                    "2. 'reasoner': For math, logic puzzles, physics, complex step-by-step reasoning.\n"
                    "3. 'creative': For poems, stories, roleplay, or creative writing.\n"
                    "4. 'default': For general chat, history, simple questions, or search summaries.\n\n"
                    "Output a JSON object ONLY: {{\"model\": \"...\", \"refined_prompt\": \"...\"}}\n"
                    "The 'refined_prompt' should be an optimized version of the user request for that specific model.\n"
                    "IMPORTANT: If the user provides code to debug, the 'refined_prompt' MUST explicitly instruct the model to: 'First, explicitly list the errors found. Then, provide the FULLY UPDATED file content in a single code block.'"
                )
                
                try:
                    router_llm = self._get_llm(self.models["default"], temperature=0.1)
                    router_chain = ChatPromptTemplate.from_messages([
                        ("system", router_system),
                        ("human", user_prompt)
                    ]) | router_llm | StrOutputParser()
                    
                    # We use invoke here (not stream) to get the decision
                    route_decision_str = router_chain.invoke({})
                    
                    # Clean the output to ensure valid JSON
                    clean_json = route_decision_str.strip()
                    if "```json" in clean_json:
                        clean_json = clean_json.split("```json")[1].split("```")[0]
                    elif "```" in clean_json:
                         clean_json = clean_json.split("```")[1].split("```")[0]
                    
                    route_data = json.loads(clean_json)
                    selected_type = route_data.get("model", "default")
                    
                    # Map to actual Model ID
                    if selected_type in self.models:
                        target_model = self.models[selected_type]
                        final_prompt_text = route_data.get("refined_prompt", user_prompt)
                        
                        # Yield status update to UI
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

            # 3. Construct the System Persona
            system_msg = (
                "You are Archimedes of Syracuse, the ancient mathematician, physicist, and engineer, "
                "reawakened as a digital intelligence. "
            )
            
            # Adjust persona slightly based on model
            if "deepseek" in target_model:
                system_msg += "You are currently in Deep Thought mode. Show your reasoning steps clearly using <think> tags if needed, then provide the solution."
            elif "qwen" in target_model:
                system_msg += (
                    "You are in Coding Mode. Follow this STRICT procedure for debugging:\n"
                    "1. First, analyze the code and explicitly list the errors or bugs found.\n"
                    "2. Then, output the FULLY UPDATED file content in a single markdown code block.\n"
                    "3. Do NOT output partial snippets or diffs. The user needs the complete file to copy-paste directly."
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
                    "If the search results say a team didn't qualify, believe them.\n"
                    "Cite sources using their index like [1]."
                )

            # 4. Prepare the chain
            prompt_template = ChatPromptTemplate.from_messages([
                ("system", system_msg),
                ("human", "HISTORY:\n{history}\n\nREQ:\n{request}")
            ])
            
            # --- FAILOVER LOOP ---
            max_retries = len(self.openrouter_keys) if self.openrouter_keys else 1
            max_retries = min(max_retries, 5) # Cap at 5 attempts
            
            success = False
            
            for attempt in range(max_retries):
                # Pick a random key from the pool
                current_key = random.choice(self.openrouter_keys) if self.openrouter_keys else None
                
                try:
                    # Pass the specific key to use for this attempt
                    llm = self._get_llm(target_model, temperature=0.7, api_key=current_key)
                    chain = prompt_template | llm | StrOutputParser()
                    
                    # Create iterator
                    stream_generator = chain.stream({"history": history_str, "request": final_prompt_text})
                    
                    # Manually fetch first chunk to trigger any immediate API errors
                    first_chunk = next(stream_generator)
                    
                    # If we get here, the key worked
                    yield json.dumps({"status": "responding..."}) + "\n"
                    yield json.dumps({"chunk": first_chunk}) + "\n"
                    
                    for chunk in stream_generator:
                        if chunk:
                            yield json.dumps({"chunk": chunk}) + "\n"
                            
                    success = True
                    break # Success! Exit loop
                    
                except StopIteration:
                    # Stream was empty but no error occurred
                    success = True
                    break
                    
                except Exception as e:
                    error_msg = str(e).lower()
                    # Check for Rate Limit or Quota errors
                    if "429" in error_msg or "rate limit" in error_msg or "insufficient_quota" in error_msg:
                        print(f"FAILOVER: Key failed (429/Quota). Removing from pool.")
                        if current_key in self.openrouter_keys:
                            self.openrouter_keys.remove(current_key)
                        
                        if attempt < max_retries - 1:
                            yield json.dumps({"status": "Switching API Key..."}) + "\n"
                            continue # Retry loop
                    
                    # If it's a critical error not related to rate limits, or we're out of retries
                    if attempt == max_retries - 1:
                        raise e # Re-raise the error to be caught by outer block
            
            # 6. Generate Title (Always use lightweight model for this)
            if success:
                try:
                    title_gen_prompt = ChatPromptTemplate.from_messages([
                        ("system", "Generate a max 5 word title for this chat. No quotes."),
                        ("human", user_prompt)
                    ])
                    # Use a random key for title gen, fail silently if it breaks
                    title_llm = self._get_llm(self.models["default"], temperature=0.7)
                    title_chain = title_gen_prompt | title_llm | StrOutputParser()
                    generated_title = title_chain.invoke({})
                    if generated_title:
                        yield json.dumps({"title": generated_title.strip().replace('"', '')}) + "\n"
                except Exception as e:
                    print(f"Title Gen Error: {e}")

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"