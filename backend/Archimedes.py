# Archimedes.py
import os
import traceback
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
# [NEW] Router and Chat Chains
router_chain = None
chat_chain = None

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

    # === CRITIC/ROUTER/CHAT: Llama 3.1 8B Instruct ===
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
    print("Drafter: Qwen2.5-Coder | Critic/Chat: Llama 3.1 8B | Refiner: Qwen2.5-Coder")

    # --- 3. Prompt Templates ------------------------------------------------
    drafter_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are an expert coder. Write a complete first draft for the following request. "
         "Provide only the code and necessary comments, no conversational preamble."),
        ("human", "USER REQUEST: {request}\nFIRST DRAFT:")
    ])

    critic_prompt_template = """
You are a harsh but fair code critic. Your job is to review the DRAFT
and see how well it matches the ORIGINAL REQUEST.
Provide a concise, 3-5 bullet point list of flaws, logical errors,
or areas for improvement. Be specific.

ORIGINAL REQUEST: {request}
DRAFT:
{draft}

CRITIQUE (3-5 bullets):
"""
    critic_prompt = ChatPromptTemplate.from_template(critic_prompt_template)

    refiner_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are a senior developer. Your job is to create a final, polished version of the DRAFT. "
         "You must address all the points in the CRITIQUE and ensure the final version perfectly fulfills "
         "the ORIGINAL REQUEST. Output only the final, complete code."),
        ("human",
         "ORIGINAL REQUEST: {request}\n\nDRAFT:\n{draft}\n\nCRITIQUE:\n{critique}\n\nFINAL POLISHED VERSION:")
    ])

    # --- PROMPT TEMPLATE FOR EXPLAINER ---
    explainer_prompt_template = """
You are a helpful AI assistant (Llama 3.1). Your job is to explain a 
piece of code that was just generated for a user.

The user's original request was: {request}

The final code generated is:
{final_version}

Your explanation must be clear, friendly, and formatted using Markdown.
You MUST include these three sections:
1.  **Overview**: A brief, one-sentence overview of what this code does.
2.  **Libraries Needed**: A bulleted list of any libraries the user must install
    (e.g., `pip install streamlit`). If it only uses standard Python libraries, say so.
3.  **How to Run**: Clear, step-by-step instructions.
    - Tell them what to save the file as (e.g., "Save this code as `app.py`"). 
    - Tell them the exact command to run in their terminal.

YOUR HELPFUL EXPLANATION:
"""
    explainer_prompt = ChatPromptTemplate.from_template(explainer_prompt_template)

    # --- [REMOVED SEPARATE TITLE PROMPT] ---
    # The title generation is now handled inside the Router to save API calls.

    # --- [UPDATED] ROUTER PROMPT ---
    # Now returns JSON with both Intent and Title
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

    # --- [UPDATED] GENERAL CHAT PROMPT ---
    chat_prompt = ChatPromptTemplate.from_messages([
        ("system", 
         "You are Archimedes, a helpful and intelligent AI assistant. "
         "You can analyze code, explain complex topics, and chat in a friendly manner."),
        ("human", "{request}")
    ])

    # --- 4. Chains -----------------------------------------------------------
    drafter_chain = drafter_prompt | drafter_llm | StrOutputParser()
    critic_chain  = critic_prompt  | critic_llm  | StrOutputParser()
    refiner_chain = refiner_prompt | refiner_llm | StrOutputParser()

    explainer_chain = explainer_prompt | critic_llm | StrOutputParser()
    
    # Router now handles title, so title_chain is technically separate but we keep the variable for safety
    # We won't use it in the optimized flow.

    # New Chains using Llama (Critic LLM is fast enough for this)
    router_chain = router_prompt | critic_llm | StrOutputParser()
    chat_chain = chat_prompt | critic_llm | StrOutputParser()

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    print("\nPossible fixes:")
    print("  • Verify HF_TOKEN in .env (get from [https://huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)).")
    print("  • You may need to accept the license agreement for Llama 3.1 on Hugging Face website.")
    print("  • Update packages: pip install -U langchain-huggingface huggingface-hub")
    traceback.print_exc()
    # DO NOT EXIT HERE. Let Flask start, so it can report the error to the user via API.

# --- 5. Main Loop --------------------------------------------------------
def main():
    import json
    print("\n" + "="*60)
    print("   ARCHIMEDES AI - SPECIALIST CODER TEAM")
    print("="*60)
    print("Drafter: Qwen 2.5 Coder | Critic: Llama 3.1 8B | Refiner: Qwen 2.5 Coder")
    print("Type 'exit' to quit.\n")

    while True:
        try:
            original_request = input("Your Prompt: ").strip()
            if original_request.lower() == "exit":
                print("Goodbye!")
                break
            if not original_request:
                print("Please enter a valid request.\n")
                continue
            
            # CLI Router Logic
            print("Routing & Titling...")
            router_raw = router_chain.invoke({"request": original_request})
            
            # Simple cleanup to handle potential Markdown from LLM
            clean_json = router_raw.replace('```json', '').replace('```', '').strip()
            
            intent = "CHAT"
            title = "New Chat"
            
            try:
                data = json.loads(clean_json)
                intent = data.get("intent", "CHAT").upper()
                title = data.get("title", "New Chat")
            except:
                # Fallback if JSON parsing fails
                intent = "CHAT"
                print(f"Router parsing failed. Raw: {router_raw}")

            print(f"Intent: {intent} | Title: {title}")

            if "CHAT" in intent:
                print("--- CHAT MODE ---")
                res = chat_chain.invoke({"request": original_request})
                print(res)
            else:
                if not drafter_chain:
                    print("Error: Chains are not initialized. Check your API token.")
                    continue

                # ---- DRAFT ----
                print("\n" + "="*30 + " STEP 1: DRAFTING " + "="*30)
                print("[Team]: Calling Drafter (Qwen 2.5 Coder)…")
                draft = drafter_chain.invoke({"request": original_request})
                print("\n--- FIRST DRAFT ---")
                print(draft)

                # ---- CRITIQUE ----
                print("\n" + "="*30 + " STEP 2: CRITIQUING " + "="*30)
                print("[Team]: Calling Critic (Llama 3.1 8B)…")
                critique = critic_chain.invoke({"request": original_request, "draft": draft})
                print("\n--- CRITIQUE ---")
                print(critique)

                # ---- REFINE ----
                print("\n" + "="*30 + " STEP 3: REFINING " + "="*30)
                print("[Team]: Calling Refiner (Qwen 2.5 Coder)…")
                final_version = refiner_chain.invoke({
                    "request": original_request,
                    "draft": draft,
                    "critique": critique
                })
                print("\n" + "==="*15 + " FINAL POLISHED VERSION " + "==="*15)
                print(final_version)

            print("\n" + "="*80 + "\n")

        except KeyboardInterrupt:
            print("\n\nStopped by user.")
            break
        except Exception as e:
            print("\n--- AN ERROR OCCURRED ---")
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Details: {e}")
            print("Try a shorter prompt, check quota, or update packages.")
            traceback.print_exc()

if __name__ == "__main__":
    main()