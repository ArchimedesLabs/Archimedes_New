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
    # --- SEARCH TOOL: TAVILY ---
    try:
        from langchain_tavily import TavilySearchResults
        if os.getenv("TAVILY_API_KEY"):
            search_tool = TavilySearchResults(max_results=5)
            print(">> Search Module: Active (Tavily AI)")
        else:
            print(">> Warning: TAVILY_API_KEY not found in .env")
            search_tool = None
    except ImportError:
        try:
            from langchain_community.tools.tavily_search import TavilySearchResults
            if os.getenv("TAVILY_API_KEY"):
                search_tool = TavilySearchResults(max_results=5)
                print(">> Search Module: Active (Community Fallback)")
        except:
            print(">> Warning: 'langchain-tavily' not found.")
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

    # === 1. GENERAL & ROUTING: Llama 3.1 8B Instruct ===
    general_llm = get_hf_chat("meta-llama/Llama-3.1-8B-Instruct", temperature=0.7)

    # === 2. CODER: Qwen 2.5 Coder ===
    coder_llm = get_hf_chat("Qwen/Qwen2.5-Coder-7B-Instruct", temperature=0.2)

    # === 3. MATH: Phi-3.5 Mini ===
    math_llm = get_hf_chat("microsoft/Phi-3.5-mini-instruct", temperature=0.1)

    # === 4. STORY: Gemma 2 9B ===
    creative_llm = get_hf_chat("google/gemma-2-9b-it", temperature=0.9)

    # --- Prompts ------------------------------------------------

    # --- 1. MAIN ROUTER PROMPT ---
    search_option = "4. SEARCH: For explicit search requests (e.g., 'Google this', 'Find news')." if search_tool else ""
    
    router_template = f"""
You are the Archimedes Orchestrator. Assign the user's request to the best specialist.

Specialists:
1. CODE: Programming, debugging, HTML/CSS.
2. MATH: Calculations, logic, physics.
3. STORY: Creative writing, poems, fiction.
{search_option}
5. CHAT: For everything else (General questions, history, greetings, facts).

Instructions:
1. Determine Intent.
2. Generate a concise Title.
3. Refine Prompt:
   - CODE: Add "Include comments."
   - MATH: Add "Step-by-step."
   - SEARCH: Create a precise search query.
4. Return ONLY JSON.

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

    # --- 2. SPECIALIST PROMPTS ---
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

    # --- 3. SMART SEARCH LOGIC (The "Brain Check") ---
    
    # A. Search Execution Chain
    search_response_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a helpful assistant with access to real-time info. "
                   "Answer strictly based on the provided Search Results. "
                   "If it is a list/table, format it as Markdown."),
        ("human", "HISTORY: {history}\n\nSEARCH RESULTS: {context}\n\nUSER QUESTION: {request}")
    ])

    def run_search_logic(inputs):
        query = inputs.get("request", "")
        history = inputs.get("history", "")
        results = "Search tool not active."
        if search_tool:
            try:
                raw_results = search_tool.invoke(query)
                results = json.dumps(raw_results, indent=2)
            except Exception as e:
                results = f"Search failed: {e}"
        return {"context": results, "request": query, "history": history}

    search_chain_full = RunnableLambda(run_search_logic) | search_response_prompt | general_llm | StrOutputParser()

    # B. Normal Chat Chain
    general_chat_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are Archimedes. Answer concisely."),
        ("human", "HISTORY: {history}\n\nMESSAGE: {request}")
    ])
    normal_chat_chain = general_chat_prompt | general_llm | StrOutputParser()

    # C. "Smart Chat" Router (Decides: Do I need search?)
    decision_prompt = ChatPromptTemplate.from_template("""
        Does the following user request require REAL-TIME or EXTERNAL information (like news, weather, sports scores, current stock prices, or recent events after 2023)?
        
        Request: {request}
        
        Answer ONLY "YES" or "NO".
    """)
    decision_chain = decision_prompt | general_llm | StrOutputParser()

    def smart_chat_routing_logic(inputs):
        """If CHAT model sees a need for real-time info, it redirects to SEARCH."""
        if not search_tool:
            return normal_chat_chain
            
        try:
            # Quick check: Does this need search?
            decision = decision_chain.invoke(inputs)
            if "YES" in decision.strip().upper():
                return search_chain_full
            else:
                return normal_chat_chain
        except:
            return normal_chat_chain

    # --- Chains Construction ----------------------------------------------
    router_chain = router_prompt | general_llm | StrOutputParser()
    
    # We use RunnableLambda to route dynamically at runtime
    smart_chat_chain = RunnableLambda(smart_chat_routing_logic)

    chains = {
        "CODE": coder_prompt | coder_llm | StrOutputParser(),
        "MATH": math_prompt | math_llm | StrOutputParser(),
        "STORY": creative_prompt | creative_llm | StrOutputParser(),
        "SEARCH": search_chain_full,      # Explicit search intent
        "CHAT": smart_chat_chain          # Implicit search (Smart Chat)
    }

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()