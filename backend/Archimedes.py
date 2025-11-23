# Archimedes.py  (FIXED: Critic now uses proper chat_completion for Llama-3-Instruct)
import os
import traceback
from dotenv import load_dotenv

# --- Cloud API Libraries -------------------------------------------------
from langchain_huggingface import ChatHuggingFace
from langchain_huggingface import HuggingFaceEndpoint
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from huggingface_hub import InferenceClient

# --- Load Environment Variables -----------------------------------------
load_dotenv()

# --- 1. Check for API Keys ---------------------------------------------
if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN (Hugging Face token) not found in .env file.")
    exit()

os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Cloud API] Specialist Coder Team ---")
print("Using Hugging Face Inference APIs (serverless).")
print("This will NOT use your local RAM.\n")

# --- 2. Initialize Your "Team" of Cloud Models -------------------------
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

    # === CRITIC: Meta-Llama-3-8B-Instruct via chat_completion (FIXED) ===
    class Llama3Critic:
        def __init__(self):
            self.client = InferenceClient(
                model="meta-llama/Meta-Llama-3-8B-Instruct",
                token=os.getenv("HF_TOKEN")
            )
            print("Critic initialized: meta-llama/Meta-Llama-3-8B-Instruct (chat_completion mode)")

        def generate(self, prompt: str) -> str:
            messages = [{"role": "user", "content": prompt}]
            try:
                response = self.client.chat_completion(
                    messages=messages,
                    max_tokens=1024,
                    temperature=0.4,
                    top_p=0.95,
                    stream=False
                )
                return response.choices[0].message.content.strip()
            except Exception as e:
                return f"[Critic Error: {str(e)}]"

    critic_llm = Llama3Critic()

    # === REFINER: Qwen2.5-Coder-32B-Instruct ===
    refiner_endpoint_kwargs = {
        "repo_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
        "task": "text-generation",
        "temperature": 0.6,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
        "repetition_penalty": 1.1,
    }
    refiner_llm = hf_chat(refiner_endpoint_kwargs)

    print("All models initialized successfully!")
    print("Drafter: Qwen2.5-Coder-32B | Critic: Meta-Llama-3-8B-Instruct (chat) | Refiner: Qwen2.5-Coder-32B")

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    print("\nPossible fixes:")
    print("  • Verify HF_TOKEN in .env (get from https://huggingface.co/settings/tokens).")
    print("  • Ensure you have accepted the Meta Llama 3 license on Hugging Face.")
    print("  • Update packages: pip install -U huggingface-hub langchain-huggingface langchain")
    traceback.print_exc()
    exit()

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

explainer_prompt_template = """
You are a helpful AI assistant. Your job is to explain a 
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

title_prompt_template = """
You are an assistant whose job is to create a short descriptive chat title for a conversation.
Given the user's original request and the final generated response, produce a concise
title of 2-6 words that the user would recognize in their chat history.

USER REQUEST: {request}

FINAL RESPONSE:
{final_version}

Return ONLY the title (no punctuation at the end).
"""
title_prompt = ChatPromptTemplate.from_template(title_prompt_template)

# --- 4. Chains -----------------------------------------------------------
drafter_chain = drafter_prompt | drafter_llm | StrOutputParser()
refiner_chain = refiner_prompt | refiner_llm | StrOutputParser()

# Updated critic invoke using the fixed Llama3Critic class
def critic_chain_invoke(inputs: dict) -> str:
    prompt_str = critic_prompt.format(request=inputs["request"], draft=inputs["draft"])
    return critic_llm.generate(prompt_str)

# Reuse critic for explainer and title (works fine)
def explainer_chain_invoke(inputs: dict) -> str:
    prompt_str = explainer_prompt.format(request=inputs["request"], final_version=inputs["final_version"])
    return critic_llm.generate(prompt_str)

def title_chain_invoke(inputs: dict) -> str:
    prompt_str = title_prompt.format(request=inputs["request"], final_version=inputs["final_version"])
    return critic_llm.generate(prompt_str)

# --- 5. Main Loop --------------------------------------------------------
def main():
    print("\n" + "="*60)
    print("   ARCHIMEDES AI - SPECIALIST CODER TEAM")
    print("="*60)
    print("Drafter: Qwen2.5-Coder | Critic: Meta-Llama-3.1 (8B Instruct) | Refiner: Qwen2.5-Coder")
    print("Type 'exit' to quit.\n")

    while True:
        try:
            original_request = input("Your Coding Prompt: ").strip()
            if original_request.lower() == "exit":
                print("Goodbye!")
                break
            if not original_request:
                print("Please enter a valid request.\n")
                continue

            # ---- DRAFT ----
            print("\n" + "="*30 + " STEP 1: DRAFTING " + "="*30)
            print("[Team]: Calling Drafter (Qwen 2.5 Coder)…")
            draft = drafter_chain.invoke({"request": original_request})
            print("\n--- FIRST DRAFT ---")
            print(draft)

            # ---- CRITIQUE ----
            print("\n" + "="*30 + " STEP 2: CRITIQUING " + "="*30)
            print("[Team]: Calling Critic (Meta-Llama-3.1 via chat_completion)…")
            critique = critic_chain_invoke({"request": original_request, "draft": draft})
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

            # --- Generate Short Title ---
            try:
                title = title_chain_invoke({"request": original_request, "final_version": final_version})
                print("\n--- GENERATED TITLE ---")
                print(title.strip())
            except Exception as e:
                print("Title generation failed:", e)
                title = "Untitled Conversation"

            print("\n" + "="*80 + "\n")

        except KeyboardInterrupt:
            print("\n\nStopped by user.")
            break
        except Exception as e:
            print("\n--- AN ERROR OCCURRED ---")
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Details: {e}")
            print("Try a shorter prompt or check your HF quota.")
            traceback.print_exc()

if __name__ == "__main__":
    main()