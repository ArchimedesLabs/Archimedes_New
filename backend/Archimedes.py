import os
import traceback
import json
from dotenv import load_dotenv

# --- Cloud API Libraries -------------------------------------------------
from langchain_huggingface import ChatHuggingFace
from langchain_huggingface import HuggingFaceEndpoint
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

# --- Load Environment Variables -----------------------------------------
load_dotenv()

if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN (Hugging Face token) not found in .env file.")
else:
    os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Archimedes] Standard AI Mode ---")

# --- Initialize Models -------------------------
chat_chain = None
coder_chain = None
router_chain = None

try:
    def hf_chat(endpoint_kwargs: dict) -> ChatHuggingFace:
        endpoint = HuggingFaceEndpoint(**endpoint_kwargs)
        return ChatHuggingFace(llm=endpoint)

    # === CODER: Qwen 2.5 Coder (7B) ===
    coder_endpoint_kwargs = {
        "repo_id": "Qwen/Qwen2.5-Coder-7B-Instruct",
        "task": "text-generation",
        "temperature": 0.5,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
    }
    coder_llm = hf_chat(coder_endpoint_kwargs)

    # === CHAT / ROUTER: Llama 3.1 8B Instruct ===
    chat_endpoint_kwargs = {
        "repo_id": "meta-llama/Llama-3.1-8B-Instruct",
        "task": "text-generation",
        "temperature": 0.7,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
    }
    chat_llm = hf_chat(chat_endpoint_kwargs)

    # --- Prompts ------------------------------------------------
    
    # --- CODER ---
    coder_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are an expert software developer. "
         "Provide clean, efficient, and well-commented code. "
         "If the user asks for a file or script, output it in markdown code blocks (e.g., ```python ... ```)."),
        ("human", 
         "HISTORY: {history}\n\n"
         "USER REQUEST: {request}")
    ])

    # --- CHAT ---
    chat_prompt = ChatPromptTemplate.from_messages([
        ("system", 
         "You are Archimedes, a helpful and intelligent AI assistant. "
         "You can analyze code, explain complex topics, and chat in a friendly manner. "
         "Be concise and helpful."),
        ("human", 
         "HISTORY: {history}\n\n"
         "USER MESSAGE: {request}")
    ])

    # --- ROUTER ---
    router_prompt_template = """
You are an intent classifier and title generator. Analyze the user's request.

1. Classify the request into 'CODE' or 'CHAT'.
   - Return "CODE" if the user asks to WRITE code, CREATE a file, REFACTOR, or FIX a bug.
   - Return "CHAT" for everything else (questions, greetings, explanations).

2. Create a concise title (2-6 words) for this conversation based on the request.

You MUST return ONLY a JSON object. Do not output markdown code blocks.
Format:
{{"intent": "CODE" or "CHAT", "title": "The Generated Title"}}

USER REQUEST: {request}
"""
    router_prompt = ChatPromptTemplate.from_template(router_prompt_template)

    # --- Chains -----------------------------------------------------------
    coder_chain = coder_prompt | coder_llm | StrOutputParser()
    chat_chain = chat_prompt | chat_llm | StrOutputParser()
    router_chain = router_prompt | chat_llm | StrOutputParser()

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()