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

print("--- [Archimedes] Multi-Model Orchestration Mode ---")

# --- Initialize Models -------------------------
chains = {}
router_chain = None

try:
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
    # Excellent all-rounder, good for understanding intent and general convo.
    general_llm = get_hf_chat("meta-llama/Llama-3.1-8B-Instruct", temperature=0.7)

    # === 2. CODER: Qwen 2.5 Coder (7B) ===
    # State-of-the-art open coding model.
    coder_llm = get_hf_chat("Qwen/Qwen2.5-Coder-7B-Instruct", temperature=0.2)

    # === 3. MATH & LOGIC: Phi-3.5 Mini ===
    # High math/reasoning benchmark for its size.
    math_llm = get_hf_chat("microsoft/Phi-3.5-mini-instruct", temperature=0.1)

    # === 4. CREATIVE WRITING: Gemma 2 9B ===
    # Known for high-quality creative output and storytelling.
    creative_llm = get_hf_chat("google/gemma-2-9b-it", temperature=0.9)

    # --- Prompts ------------------------------------------------

    # --- ROUTER PROMPT ---
    # Decides the model and REFINES the prompt.
    router_template = """
You are the Archimedes Orchestrator. Your job is to analyze the user's request and assign it to the best specialist AI model.

Available Specialists:
1. CODE: For programming, debugging, writing scripts, HTML/CSS, SQL.
2. MATH: For complex calculations, logic puzzles, physics, scientific reasoning.
3. STORY: For poems, creative writing, roleplay, fiction, nuanced artistic text.
4. CHAT: For general questions, greetings, history, facts, or casual conversation.

Instructions:
1. Review the CONVERSATION HISTORY to understand context (e.g., if user says "fix it", look at the previous code).
2. Determine the Intent (CODE, MATH, STORY, or CHAT).
3. Generate a concise Title (2-6 words).
4. Refine the Prompt: Rewrite the user's prompt to be optimized for the specialist model. 
   - For CODE: Add "Include comments and error handling." if missing.
   - For MATH: Add "Think step-by-step."
   - For STORY: Add "Be descriptive and engaging."
   - IMPORTANT: If the user refers to previous context (e.g., "change the color"), rewrite the prompt to include that context explicitly.
5. Return ONLY a JSON object.

Format:
{{
  "intent": "CODE" (or MATH, STORY, CHAT),
  "title": "Conversation Title",
  "refined_prompt": "The optimized prompt string here"
}}

CONVERSATION HISTORY:
{history}

CURRENT USER REQUEST: {request}
"""
    router_prompt = ChatPromptTemplate.from_template(router_template)

    # --- SPECIALIST PROMPTS ---
    
    # 1. CODER
    coder_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert software developer. Provide clean, efficient, and well-commented code. Output files in markdown code blocks. Use the History to understand context."),
        ("human", "HISTORY: {history}\n\nTASK: {request}")
    ])

    # 2. MATH
    math_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a mathematician and logic expert. Solve problems step-by-step to ensure accuracy. Show your work clearly."),
        ("human", "HISTORY: {history}\n\nPROBLEM: {request}")
    ])

    # 3. STORY
    creative_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a creative writer and storyteller. Use evocative language, good pacing, and vivid imagery."),
        ("human", "HISTORY: {history}\n\nTOPIC: {request}")
    ])

    # 4. CHAT (General)
    general_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are Archimedes, a helpful AI assistant. Answer concisely and accurately."),
        ("human", "HISTORY: {history}\n\nMESSAGE: {request}")
    ])

    # --- Chains Construction ----------------------------------------------
    router_chain = router_prompt | general_llm | StrOutputParser()
    
    chains = {
        "CODE": coder_prompt | coder_llm | StrOutputParser(),
        "MATH": math_prompt | math_llm | StrOutputParser(),
        "STORY": creative_prompt | creative_llm | StrOutputParser(),
        "CHAT": general_prompt | general_llm | StrOutputParser()
    }

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()