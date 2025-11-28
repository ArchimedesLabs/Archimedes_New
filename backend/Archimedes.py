# Archimedes.py
import os
import re
import traceback
import json
from dotenv import load_dotenv

# --- Cloud API Libraries -------------------------------------------------
from langchain_huggingface import ChatHuggingFace
from langchain_huggingface import HuggingFaceEndpoint
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from huggingface_hub import InferenceClient

# --- Load Environment Variables -----------------------------------------
load_dotenv()

if "HF_TOKEN" not in os.environ:
    print("Error: HF_TOKEN (Hugging Face token) not found in .env file.")
    exit()

os.environ["HUGGINGFACEHUB_API_TOKEN"] = os.getenv("HF_TOKEN")

print("--- [Cloud API] Archimedes Specialist Team ---")
print("Using Hugging Face Inference APIs (serverless) for all roles.")

# --- 1. VISION SPECIALIST (New) ----------------------------------------
# This model handles images so the main coder doesn't crash.
# It uses Qwen2-VL-7B-Instruct via direct API for reliability.
vision_client = InferenceClient(api_key=os.getenv("HF_TOKEN"))
VISION_MODEL_ID = "Qwen/Qwen2-VL-7B-Instruct"

def process_prompt_images(user_prompt):
    """
    Scans the prompt for base64 images. If found, sends them to Vision Specialist
    to get a description, then replaces the huge base64 string with the description.
    """
    # Regex to find our custom image block: [IMAGE_UPLOAD: name] ... [END_IMAGE]
    pattern = r"\[IMAGE_UPLOAD: (.*?)\]\n(data:image\/.*?;base64,.*?)\n\[END_IMAGE\]"
    
    matches = re.findall(pattern, user_prompt, re.DOTALL)
    
    if not matches:
        return user_prompt # No images, return original
    
    print("\n[Vision Specialist]: Analyzing attached images...")
    
    prompt_with_descriptions = user_prompt
    
    for filename, base64_data in matches:
        try:
            # Prepare message for Vision Model
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": base64_data}},
                        {"type": "text", "text": "Describe this image in detail for a developer. If it's code, transcribe it. If it's UI, describe the layout and colors."},
                    ],
                }
            ]
            
            # Call API
            completion = vision_client.chat_completion(
                model=VISION_MODEL_ID,
                messages=messages,
                max_tokens=1000,
            )
            
            description = completion.choices[0].message.content
            print(f"  -> Analyzed {filename}")
            
            # Replace the huge block with the clean description
            replacement = f"\n[Analyzed Image: {filename}]\nDescription:\n{description}\n"
            
            # Use strict replace to ensure we target the exact block
            block_to_replace = f"[IMAGE_UPLOAD: {filename}]\n{base64_data}\n[END_IMAGE]"
            prompt_with_descriptions = prompt_with_descriptions.replace(block_to_replace, replacement)
            
        except Exception as e:
            print(f"Vision analysis failed for {filename}: {e}")
            # Fallback: Just remove the huge data so we don't crash
            block_to_replace = f"[IMAGE_UPLOAD: {filename}]\n{base64_data}\n[END_IMAGE]"
            prompt_with_descriptions = prompt_with_descriptions.replace(block_to_replace, f"[Image {filename} could not be analyzed]")

    return prompt_with_descriptions

# --- 2. Initialize Coder Team ------------------------------------------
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

    # === CRITIC: Llama 3.1 8B Instruct ===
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
        "max_new_tokens": 4096,
        "top_p": 0.9,
        "do_sample": True,
        "repetition_penalty": 1.1,
    }
    refiner_llm = hf_chat(refiner_endpoint_kwargs)

    print("All models initialized successfully!")
    print("Drafter: Qwen2.5-Coder | Critic: Llama 3.1 8B | Refiner: Qwen2.5-Coder")

except Exception as e:
    print(f"Error initializing Cloud AI models: {e}")
    traceback.print_exc()
    exit()

# --- 3. Prompt Templates ------------------------------------------------
drafter_prompt = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert coder. Write a complete first draft for the following request. "
     "If the user provided image descriptions, use them to guide your visual design. "
     "Provide only the code and necessary comments, no conversational preamble."),
    ("human", "USER REQUEST: {request}\nFIRST DRAFT:")
])

critic_prompt_template = """
You are a harsh but fair code critic. Review the DRAFT against the ORIGINAL REQUEST.
Provide a concise, 3-5 bullet point list of flaws, logical errors,
or areas for improvement.

ORIGINAL REQUEST: {request}
DRAFT:
{draft}

CRITIQUE (3-5 bullets):
"""
critic_prompt = ChatPromptTemplate.from_template(critic_prompt_template)

refiner_prompt = ChatPromptTemplate.from_messages([
    ("system",
     "You are a senior developer. Create a final, polished version of the DRAFT. "
     "Address the CRITIQUE. Output only the final, complete code."),
    ("human",
     "ORIGINAL REQUEST: {request}\n\nDRAFT:\n{draft}\n\nCRITIQUE:\n{critique}\n\nFINAL POLISHED VERSION:")
])

title_prompt_template = """
Create a concise title (2-6 words) for this request.
USER REQUEST: {request}
FINAL RESPONSE: {final_version}
Return ONLY the title.
"""
title_prompt = ChatPromptTemplate.from_template(title_prompt_template)

# --- 4. Chains -----------------------------------------------------------
drafter_chain = drafter_prompt | drafter_llm | StrOutputParser()
critic_chain  = critic_prompt  | critic_llm  | StrOutputParser()
refiner_chain = refiner_prompt | refiner_llm | StrOutputParser()
title_chain = title_prompt | critic_llm | StrOutputParser()

# --- 5. Pipeline for Web API ---------------------------------------------
def run_archimedes_pipeline(prompt_text):
    """
    Main entry point used by api.py. 
    Handles Image Analysis -> Drafting -> Critiquing -> Refining.
    Returns a generator for streaming.
    """
    
    # STEP 0: VISION ANALYSIS (The Fix)
    # Check if we need to describe images before drafting
    clean_prompt = process_prompt_images(prompt_text)
    
    # STEP 1: DRAFT
    yield json.dumps({"status": "Drafting initial solution..."}) + "\n"
    draft = drafter_chain.invoke({"request": clean_prompt})
    
    # STEP 2: CRITIC
    yield json.dumps({"status": "Reviewing code logic..."}) + "\n"
    critique = critic_chain.invoke({"request": clean_prompt, "draft": draft})
    
    # STEP 3: REFINE
    yield json.dumps({"status": "Polishing final code..."}) + "\n"
    final_response = refiner_chain.invoke({
        "request": clean_prompt, 
        "draft": draft, 
        "critique": critique
    })
    
    # Send Result
    yield json.dumps({"chunk": final_response}) + "\n"
    
    # Title
    try:
        new_title = title_chain.invoke({"request": clean_prompt, "final_version": final_response})
        yield json.dumps({"title": new_title}) + "\n"
    except:
        pass

# --- 6. Main Loop (CLI) --------------------------------------------------
def main():
    print("\n" + "="*60)
    print("   ARCHIMEDES AI - SPECIALIST CODER TEAM")
    print("="*60)
    print("Drafter: Qwen 2.5 Coder | Critic: Llama 3.1 8B | Refiner: Qwen 2.5 Coder")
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

            # In CLI mode, we don't have images uploaded via file input,
            # so we skip process_prompt_images unless you paste base64 manually.
            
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

            # --- Generate Short Title using Llama (title_chain) ---
            try:
                title = title_chain.invoke({"request": original_request, "final_version": final_version})
                print("\n--- GENERATED TITLE ---")
                print(title)
            except Exception as e:
                print("Title generation failed:", e)

            print("\n" + "="*80 + "\n")

        except KeyboardInterrupt:
            print("\n\nStopped by user.")
            break
        except Exception as e:
            print("\n--- AN ERROR OCCURRED ---")
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Details: {e}")
            traceback.print_exc()

if __name__ == "__main__":
    main()