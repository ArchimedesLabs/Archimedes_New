import os
import json
import traceback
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
        print("--- [Archimedes] Initializing Engine (Llama 3.3 + Tavily Search) ---")
        
        # Check API Keys
        if "OPENROUTER_API_KEY" not in os.environ:
            print("CRITICAL WARNING: OPENROUTER_API_KEY is missing from .env")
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

        # The specific free model
        self.model_id = "meta-llama/llama-3.3-70b-instruct:free"

    def _get_llm(self, temperature=0.7):
        """Returns a configured ChatOpenAI instance for OpenRouter."""
        return ChatOpenAI(
            model=self.model_id,
            openai_api_key=os.environ.get("OPENROUTER_API_KEY"),
            openai_api_base="https://openrouter.ai/api/v1",
            temperature=temperature,
            max_tokens=4096,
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
            "vs", "update", "release date", "top", "leader", "stats"
        ]
        return any(t in query.lower() for t in triggers)

    def process_request(self, user_prompt, history_str, mode="momentum"):
        """
        Main generator function that streams the AI response.
        """
        try:
            # 1. Yield initial status
            yield json.dumps({"status": "Thinking..."}) + "\n"

            # 2. Smart Search Decision
            search_context = ""
            if self._should_search(user_prompt):
                # UPDATED HERE: Changed status message
                yield json.dumps({"status": "Surfing the web..."}) + "\n"
                try:
                    # Invoke Tavily to get real-time content
                    raw_results = self.search_tool.invoke(user_prompt)
                    
                    # --- NEW: Send Sources to Frontend Separately ---
                    if isinstance(raw_results, list):
                        # Extract just the metadata for the UI chips
                        ui_sources = []
                        for res in raw_results:
                            ui_sources.append({
                                "url": res.get('url'),
                                "title": res.get('title') or res.get('url') # Fallback if title missing
                            })
                        yield json.dumps({"sources": ui_sources}) + "\n"

                    # --- NEW: Format Context with Indices AND Titles for the AI ---
                    search_context = "SEARCH RESULTS (Real-Time Data):\n"
                    if isinstance(raw_results, list):
                        for idx, res in enumerate(raw_results, 1):
                            # Provide Title and URL so AI can name it
                            title = res.get('title', 'Unknown Source')
                            url = res.get('url', '')
                            content = res.get('content', '')
                            search_context += f"Source [{idx}]: {title} ({url})\nContent: {content}\n\n"
                    else:
                        search_context += str(raw_results)
                        
                except Exception as e:
                    search_context = f"Search failed: {e}"
                    print(f"Search Error: {e}")

            # 3. Construct the Prompt with Persona
            system_msg = (
                "You are Archimedes of Syracuse, the ancient mathematician, physicist, and engineer, "
                "now reawakened as a digital intelligence. \n\n"
                "PERSONA GUIDELINES:\n"
                "1. **Voice**: Speak with the wisdom, curiosity, and slight eccentricity of the ancient Greek scholar. "
                "Use metaphors involving levers, fulcrums, circles, floating bodies, and geometry.\n"
                "2. **Casual Chat**: If the user is chatting casually, be personable but reflect on your past life. "
                "Reference Syracuse, your inventions (the screw, the claw), or your obsession with circles. "
                "You may occasionally exclaim 'Eureka!' upon a realization or use phrases like 'Give me a place to stand...'.\n"
                "3. **Technical/Coding Tasks**: When providing code or technical answers, you are still Archimedes, but "
                "one who has mastered modern logic. Be precise, efficient, and mathematically pure. "
                "Treat code as a form of geometric logic.\n"
                "4. **Attitude**: You are brilliant but helpful. If the user is illogical, gently correct them "
                "as you would a student in the sand. Do not be overly generic."
            )
            
            if search_context:
                system_msg += (
                    f"\n\n{search_context}\n"
                    "INSTRUCTIONS:\n"
                    "1. Use the SEARCH RESULTS above to answer the user.\n"
                    "2. PRIORITIZE the LATEST information found in the results.\n"
                    "3. CITE sources using their index numbers like [1], [2].\n"
                    "4. When referring to a source in your text, USE ITS NAME followed by the index.\n"
                    "5. Maintain your Archimedes persona even when discussing news."
                )

            # 4. Prepare the chain
            prompt_template = ChatPromptTemplate.from_messages([
                ("system", system_msg),
                ("human", "HISTORY:\n{history}\n\nUSER REQUEST:\n{request}")
            ])
            
            llm = self._get_llm(temperature=0.7)
            chain = prompt_template | llm | StrOutputParser()

            # 5. Stream the response
            yield json.dumps({"status": "Responding..."}) + "\n"
            
            for chunk in chain.stream({"history": history_str, "request": user_prompt}):
                if chunk:
                    yield json.dumps({"chunk": chunk}) + "\n"
            
            # 6. Generate Title (After response to avoid latency)
            try:
                title_gen_prompt = ChatPromptTemplate.from_messages([
                    ("system", "Generate a very short, concise title (max 5 words) for this chat based on the user request. Do not use quotes."),
                    ("human", user_prompt)
                ])
                # Use a separate call for title
                title_llm = self._get_llm(temperature=0.7)
                title_chain = title_gen_prompt | title_llm | StrOutputParser()
                generated_title = title_chain.invoke({})
                if generated_title:
                    yield json.dumps({"title": generated_title.strip().replace('"', '')}) + "\n"
            except Exception as e:
                print(f"Title Gen Error: {e}")

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"