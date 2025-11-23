# Archimedes.py  (FULLY FIXED – works with your website)
import os
import traceback
from dotenv import load_dotenv

# --- Cloud API Libraries -------------------------------------------------
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from huggingface_hub import InferenceClient

# --- Load Environment Variables -----------------------------------------
load_dotenv()

if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN not found in .env file.")
    exit()

os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Cloud API] Specialist Coder Team ---")
print("Using Hugging Face Inference APIs (serverless).\n")

# --- 2. Initialize Models ------------------------------------------------
try:
    def hf_chat(kwargs: dict) -> ChatHuggingFace:
        endpoint = HuggingFaceEndpoint(**kwargs)
        return ChatHuggingFace(llm=endpoint)

    # DRAFTER
    drafter_llm = hf_chat({
        "repo_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
        "task": "text-generation",
        "temperature": 0.7,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
    })

    # CRITIC – Llama-3-8B-Instruct via proper chat_completion
    class Llama3Critic:
        def __init__(self):
            self.client = InferenceClient(
                model="meta-llama/Meta-Llama-3-8B-Instruct",
                token=os.getenv("HF_TOKEN")
            )
            print("Critic initialized: meta-llama/Meta-Llama-3-8B-Instruct (chat_completion)")

        def generate(self, prompt: str) -> str:
            try:
                resp = self.client.chat_completion(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=1024,
                    temperature=0.4,
                    top_p=0.95,
                    stream=False
                )
                return resp.choices[0].message.content.strip()
            except Exception as e:
                return f"[Critic Error: {e}]"

    critic_llm = Llama3Critic()

    # REFINER
    refiner_llm = hf_chat({
        "repo_id": "Qwen/Qwen2.5-Coder-32B-Instruct",
        "task": "text-generation",
        "temperature": 0.6,
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
        "repetition_penalty": 1.1,
    })

    print("All models ready!\n")

except Exception as e:
    print(f"Model init failed: {e}")
    traceback.print_exc()
    exit()

# --- 3. Prompt Templates -------------------------------------------------
drafter_prompt = ChatPromptTemplate.from_messages([
    ("system", "You are an expert coder. Write a complete first draft. Output only code and comments."),
    ("human", "USER REQUEST: {request}\nFIRST DRAFT:")
])

critic_prompt = ChatPromptTemplate.from_template("""
You are a harsh but fair code critic. Provide a concise 3-5 bullet list of flaws or improvements.

ORIGINAL REQUEST: {request}
DRAFT:
{draft}

CRITIQUE (3-5 bullets):
""")

refiner_prompt = ChatPromptTemplate.from_messages([
    ("system", "You are a senior developer. Fix every issue from the CRITIQUE and fulfill the ORIGINAL REQUEST perfectly. Output only the final code."),
    ("human", "ORIGINAL REQUEST: {request}\n\nDRAFT:\n{draft}\n\nCRITIQUE:\n{critique}\n\nFINAL POLISHED VERSION:")
])

explainer_prompt = ChatPromptTemplate.from_template("""
You are a helpful assistant explaining generated code.

User request: {request}
Final code:
{final_version}

Provide a friendly Markdown explanation with these exact sections:
1. **Overview**
2. **Libraries Needed**
3. **How to Run**

YOUR HELPFUL EXPLANATION:
""")

title_prompt = ChatPromptTemplate.from_template("""
Create a short 2-6 word title for this coding request.

USER REQUEST: {request}
FINAL CODE:
{final_version}

Return ONLY the title.
""")

# --- 4. Chains -----------------------------------------------------------
drafter_chain = drafter_prompt | drafter_llm | StrOutputParser()
refiner_chain = refiner_prompt | refiner_llm | StrOutputParser()

# THESE ARE THE EXACT NAMES YOUR WEBSITE EXPECTS
def critic_chain(request: str, draft: str) -> str:
    prompt = critic_prompt.format(request=request, draft=draft)
    return critic_llm.generate(prompt)

def explainer_chain(request: str, final_version: str) -> str:
    prompt = explainer_prompt.format(request=request, final_version=final_version)
    return critic_llm.generate(prompt)

def title_chain(request: str, final_version: str) -> str:
    prompt = title_prompt.format(request=request, final_version=final_version)
    return critic_llm.generate(prompt)

# --- 5. CLI Main Loop (optional – your web backend probably imports the chains above) ---
def main():
    print("="*60)
    print("   ARCHIMEDES AI - SPECIALIST CODER TEAM")
    print("="*60)
    print("Type 'exit' to quit.\n")

    while True:
        try:
            req = input("Your Coding Prompt: ").strip()
            if req.lower() == "exit":
                break
            if not req:
                continue

            print("\nSTEP 1 – DRAFTING")
            draft = drafter_chain.invoke({"request": req})
            print(draft)

            print("\nSTEP 2 – CRITIQUING")
            critique = critic_chain(req, draft)
            print(critique)

            print("\nSTEP 3 – REFINING")
            final = refiner_chain.invoke({"request": req, "draft": draft, "critique": critique})
            print("\nFINAL CODE")
            print(final)

            print("\nTitle:", title_chain(req, final))
            print("\n" + "="*80 + "\n")

        except KeyboardInterrupt:
            break
        except Exception as e:
            traceback.print_exc()

if __name__ == "__main__":
    main()