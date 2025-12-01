# Archimedes.py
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

# --- 1. Check for API Keys ---------------------------------------------

if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN (Hugging Face token) not found in .env file.")
    # Do NOT exit, otherwise Flask crashes.
else:
    os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Cloud API] Specialist Coder Team ---")
print("Using Hugging Face Inference APIs (serverless) for all roles.")
print("This will NOT use your local RAM.\n")

# --- 2. Initialize Your "Team" of Cloud Models -------------------------
drafter_chain = None
critic_chain = None
refiner_chain = None
title_chain = None
explainer_chain = None
# [NEW] Router, Architect and Chat Chains
router_chain = None
chat_chain = None
architect_chain = None

try:
    # Helper to build a ChatHuggingFace from a HuggingFaceEndpoint
    def hf_chat(endpoint_kwargs: dict) -> ChatHuggingFace:
        endpoint = HuggingFaceEndpoint(**endpoint_kwargs)
        return ChatHuggingFace(llm=endpoint)

    # === DRAFTER: Qwen 2.5 Coder (32B) ===
    drafter_endpoint_kwargs = {
        "repo_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
        "task": "text-generation",
        "temperature": 0.7,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
    }
    drafter_llm = hf_chat(drafter_endpoint_kwargs)

    # === CRITIC/ROUTER/CHAT/ARCHITECT: Llama 3.1 8B Instruct ===
    critic_endpoint_kwargs = {
        "repo_id": "meta-llama/Llama-3.1-8B-Instruct",
        "task": "text-generation",
        "temperature": 0.4,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
    }
    critic_llm = hf_chat(critic_endpoint_kwargs)

    # === REFINER: Qwen2.5-Coder-32B-Instruct ===
    refiner_endpoint_kwargs = {
        "repo_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
        "task": "text-generation",
        "temperature": 0.6,
        "max_new_tokens": 2048,
        "top_p": 0.9,
        "do_sample": True,
        "repetition_penalty": 1.1,
    }
    refiner_llm = hf_chat(refiner_endpoint_kwargs)

    print("All models initialized successfully!")
    print("Drafter: Qwen2.5-Coder | Critic/Chat/Architect: Llama 3.1 8B | Refiner: Qwen2.5-Coder")

    # --- 3. Prompt Templates ------------------------------------------------
    
    # --- DRAFTER ---
    drafter_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are an expert coder. Write a complete first draft for the following request. "
         "Provide only the code and necessary comments, no conversational preamble."),
        ("human", "USER REQUEST: {request}\nFIRST DRAFT:")
    ])

    # --- CRITIC ---
    critic_prompt_template = """
You are a harsh but fair code critic. Your job is to review the DRAFT
and see how well it matches the ORIGINAL REQUEST.
Check for:
1. Syntax errors or logical flaws.
2. Missing libraries/imports.
3. If it correctly implements the requested Hugging Face models.
4. Security or efficiency issues.

ORIGINAL REQUEST: {request}
DRAFT:
{draft}

CRITIQUE (3-5 bullets):
"""
    critic_prompt = ChatPromptTemplate.from_template(critic_prompt_template)

    # --- REFINER (UPDATED FOR INSTRUCTIONS.TXT) ---
    refiner_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are a senior developer. Your job is to create a final, polished version of the DRAFT. "
         "You must address all the points in the CRITIQUE and ensure the final version perfectly fulfills "
         "the ORIGINAL REQUEST. \n\n"
         "OUTPUT REQUIREMENTS:\n"
         "1. The Python Backend (app.py).\n"
         "2. The HTML Frontend (index.html).\n"
         "3. A file named 'instructions.txt' containing brief steps on how to install libraries and run the app.\n"
         "Output ONLY these 3 files in standard markdown code blocks."),
        ("human",
         "ORIGINAL REQUEST: {request}\n\nDRAFT:\n{draft}\n\nCRITIQUE:\n{critique}\n\nFINAL POLISHED VERSION:")
    ])

    # --- EXPLAINER ---
    explainer_prompt_template = """
You are a helpful AI assistant (Llama 3.1). Your job is to explain a 
piece of code that was just generated for a user.

The user's original request was: {request}

The final code generated is:
{final_version}

Your explanation must be clear, friendly, and formatted using Markdown.
"""
    explainer_prompt = ChatPromptTemplate.from_template(explainer_prompt_template)

    # --- ROUTER ---
    router_prompt_template = """
You are an intent classifier and title generator. Analyze the user's request.

1. Classify the request into 'CODE' or 'CHAT'.
   - Return "CODE" if the user asks to WRITE code, CREATE a file, REFACTOR, FIX a bug, or GENERATE a project.
   - Return "CHAT" if the user is asking for an EXPLANATION, analyzing code, general questions, or greeting.

2. Create a concise title (2-6 words) for this conversation based on the request.

You MUST return ONLY a JSON object. Do not output markdown code blocks.
Format:
{{"intent": "CODE" or "CHAT", "title": "The Generated Title"}}

USER REQUEST: {request}
"""
    router_prompt = ChatPromptTemplate.from_template(router_prompt_template)

    # --- CHAT ---
    chat_prompt = ChatPromptTemplate.from_messages([
        ("system", 
         "You are Archimedes, a helpful and intelligent AI assistant. "
         "You can analyze code, explain complex topics, and chat in a friendly manner."),
        ("human", "{request}")
    ])

    # --- [NEW] ARCHITECT PROMPT (For Design Mode) ---
    architect_prompt_template = """
You are an expert AI Architect. Your goal is to design a custom AI system based on the user's request.
You must select the best FREE Hugging Face inference models for the task.

Available Free Models:
- meta-llama/Llama-3.1-8B-Instruct (General Intelligence, Chat, Reasoning)
- meta-llama/Llama-3.2-3B-Instruct (Fast, lightweight, mobile-friendly)
- mistralai/Mistral-7B-Instruct-v0.3 (Good logic, creative writing)
- microsoft/Phi-3.5-mini-instruct (Very fast, small footprint, math/logic)
- Qwen/Qwen2.5-Coder-32B-Instruct (Coding specialist)
- Qwen/Qwen2.5-72B-Instruct (Advanced reasoning - might be slow)

USER REQUEST: {request}

INSTRUCTIONS:
1. Analyze the request to determine the persona and capability needed.
2. Select one or more models from the list above. You can use multiple (syncing them) if complex reasoning is needed (e.g. one for thinking, one for speaking).
3. Draft a technical blueprint for the "Coding Team" to implement.
   - The blueprint must ask for a SINGLE Python file (Flask app) and a SINGLE HTML file (Frontend).
   - Specify the `repo_id` to use in `HuggingFaceEndpoint`.
   - Define the specific System Prompt to give the new AI its personality.

OUTPUT:
A detailed prompt for the coding team that says: "Create a complete Flask application..." containing the specific model selection and system prompt.
"""
    architect_prompt = ChatPromptTemplate.from_template(architect_prompt_template)


    # --- 4. Chains -----------------------------------------------------------
    drafter_chain = drafter_prompt | drafter_llm | StrOutputParser()
    critic_chain  = critic_prompt  | critic_llm  | StrOutputParser()
    refiner_chain = refiner_prompt | refiner_llm | StrOutputParser()

    explainer_chain = explainer_prompt | critic_llm | StrOutputParser()
    router_chain = router_prompt | critic_llm | StrOutputParser()
    chat_chain = chat_prompt | critic_llm | StrOutputParser()
    
    # New Architect Chain
    architect_chain = architect_prompt | critic_llm | StrOutputParser()

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()

# --- 5. Main Loop (CLI) --------------------------------------------------------
if __name__ == "__main__":
    print("This module is intended to be imported by api.py")