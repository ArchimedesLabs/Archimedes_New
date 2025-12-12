import os
import traceback
import json
from dotenv import load_dotenv

# --- Cloud API Libraries -------------------------------------------------
from langchain_huggingface import ChatHuggingFace
from langchain_huggingface import HuggingFaceEndpoint
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda

# --- Load Environment Variables -----------------------------------------
load_dotenv()

if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN (Hugging Face token) not found in .env file.")
else:
    os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Archimedes] Multi-Model Orchestration Mode ---")

# --- Initialize Models -------------------------
chains = {}
router_chain = None
search_tool = None

try:
    # --- SEARCH TOOL: TAVILY (Updated Package) ---
    try:
        # Try importing from the new recommended package first
        from langchain_tavily import TavilySearchResults
        
        if os.getenv("TAVILY_API_KEY"):
            # max_results=5 helps get full sports tables
            search_tool = TavilySearchResults(max_results=5)
            print(">> Search Module: Active (Tavily AI)")
        else:
            print(">> Warning: TAVILY_API_KEY not found in .env")
            search_tool = None
            
    except ImportError:
        # Fallback if the new package isn't installed
        try:
            from langchain_community.tools.tavily_search import TavilySearchResults
            if os.getenv("TAVILY_API_KEY"):
                search_tool = TavilySearchResults(max_results=5)
                print(">> Search Module: Active (Community Version)")
        except ImportError:
            print(">> Warning: 'langchain-tavily' not found. Run: pip install langchain-tavily")
            search_tool = None
    except Exception as e:
        print(f">> Search Module Error: {e}")
        search_tool = None

    def get_hf_chat(repo_id, temperature=0.7):
        """Helper to create a ChatHuggingFace instance."""
        endpoint = HuggingFaceEndpoint(
            repo_id=repo_id,
            task="text-generation",
            temperature=temperature,
            max_new_tokens=4096,
            top_p=0.9,
            do_sample=True,
        )
        return ChatHuggingFace(llm=endpoint)

    # === 1. ROUTER & GENERAL CHAT: Llama 3.1 8B Instruct ===
    general_llm = get_hf_chat("meta-llama/Llama-3.1-8B-Instruct", temperature=0.7)

    # === 2. CODER: Qwen 2.5 Coder (7B) ===
    coder_llm = get_hf_chat("Qwen/Qwen2.5-Coder-7B-Instruct", temperature=0.2)

    # === 3. MATH & LOGIC: Phi-3.5 Mini ===
    math_llm = get_hf_chat("microsoft/Phi-3.5-mini-instruct", temperature=0.1)

    # === 4. CREATIVE WRITING: Gemma 2 9B ===
    creative_llm = get_hf_chat("google/gemma-2-9b-it", temperature=0.9)

    # --- Prompts ------------------------------------------------

    # --- ROUTER PROMPT ---
    search_option = "4. SEARCH: For current events, news, sports scores, live tables, weather." if search_tool else ""
    
    # CRITICAL FIX: We use double braces {{ }} for the JSON format so Python doesn't think it's a variable.
    router_template = f"""
You are the Archimedes Orchestrator. Analyze the request and assign the best specialist.

Available Specialists:
1. CODE: For programming, debugging, HTML/CSS.
2. MATH: For calculations, logic, physics.
3. STORY: For creative writing, fiction.
{search_option}
5. CHAT: For general greetings, history, philosophy.

Instructions:
1. Review HISTORY for context.
2. Determine Intent.
3. Generate a concise Title.
4. Refine Prompt:
   - CODE: Add "Include comments."
   - MATH: Add "Step-by-step."
   - SEARCH: Create a precise search query (e.g., "current UEFA Champions League table standings").
5. Return ONLY JSON.

Format:
{{{{
  "intent": "CODE", 
  "title": "Topic", 
  "refined_prompt": "Optimized prompt"
}}}}

CONVERSATION HISTORY:
{{history}}

CURRENT USER REQUEST: {{request}}
"""
    router_prompt = ChatPromptTemplate.from_template(router_template)

    # --- SPECIALIST PROMPTS ---
    coder_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert developer. Output markdown code."),
        ("human", "HISTORY: {history}\n\nTASK: {request}")
    ])

    math_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a mathematician. Solve step-by-step."),
        ("human", "HISTORY: {history}\n\nPROBLEM: {request}")
    ])

    creative_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a creative writer."),
        ("human", "HISTORY: {history}\n\nTOPIC: {request}")
    ])

    general_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are Archimedes. Answer concisely."),
        ("human", "HISTORY: {history}\n\nMESSAGE: {request}")
    ])

    # Search Response Prompt
    search_response_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a helpful assistant with access to real-time info. "
                   "Answer strictly based on the provided Search Results. "
                   "If asking for a table (like sports standings), format the data into a Markdown table."),
        ("human", "HISTORY: {history}\n\nSEARCH RESULTS: {context}\n\nUSER QUESTION: {request}")
    ])

    # --- Helper Function for Search Chain ---
    def run_search_logic(inputs):
        query = inputs.get("request", "")
        history = inputs.get("history", "")
        results = "Search tool not active."
        
        if search_tool:
            try:
                # Get raw results
                raw_results = search_tool.invoke(query)
                # Convert to string so LLM can read it
                results = json.dumps(raw_results, indent=2)
            except Exception as e:
                print(f"Search API Error: {e}")
                results = f"Search failed: {e}"
            
        return {"context": results, "request": query, "history": history}

    # --- Chains Construction ----------------------------------------------
    router_chain = router_prompt | general_llm | StrOutputParser()
    
    chains = {
        "CODE": coder_prompt | coder_llm | StrOutputParser(),
        "MATH": math_prompt | math_llm | StrOutputParser(),
        "STORY": creative_prompt | creative_llm | StrOutputParser(),
        "CHAT": general_prompt | general_llm | StrOutputParser()
    }

    if search_tool:
        # Build the search chain
        chains["SEARCH"] = RunnableLambda(run_search_logic) | search_response_prompt | general_llm | StrOutputParser()

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()