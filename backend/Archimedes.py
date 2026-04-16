import os
import json
import traceback
import re
import random
import time
import requests
from dotenv import load_dotenv

# --- Libraries for AI ---
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.messages import HumanMessage, SystemMessage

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
        print("--- [Archimedes] Initializing Engine (Multimodal System 2.3 - Chimera Edition) ---")
        
        # --- API KEY ROTATION LOGIC ---
        self.openrouter_keys = [
            val for key, val in os.environ.items() 
            if key.startswith("OPENROUTER_API_KEY") and val.strip()
        ]
        
        if not self.openrouter_keys:
            print("CRITICAL WARNING: No OPENROUTER_API_KEY found in .env")
        else:
            print(f"--- [Archimedes] Loaded {len(self.openrouter_keys)} OpenRouter API Keys for rotation ---")

        if "TAVILY_API_KEY" not in os.environ:
            print("CRITICAL WARNING: TAVILY_API_KEY is missing. Search will not work.")

        # Initialize Tavily Search
        self.search_tool = None
        if TavilySearchResults:
            try:
                # max_results=3 is sufficient and faster than 5
                self.search_tool = TavilySearchResults(max_results=3)
                print(">> Search Module: Active (Tavily AI)")
            except Exception as e:
                print(f">> Search Module: Failed to initialize ({e})")
        else:
             print(">> Search Module: Import Failed. Check library installation.")

        # LLM instance cache — avoids recreating ChatOpenAI objects on every call
        self._llm_cache = {}

        # --- MODEL FLEET (Rebuilt April 2026) ---
        self.models = {
            # ⚡ Default — stable free text model
            "default": "nvidia/nemotron-3-nano-30b-a3b:free",
            # Coding
            "coder": "qwen/qwen3-coder:free",
            # Reasoning
            "reasoner": "openai/gpt-oss-120b:free",
            # Creative
            "creative": "meta-llama/llama-3.3-70b-instruct:free",
            # Vision
            "vision": "google/gemma-4-31b-it:free",
            # Talk
            "talk": "nvidia/nemotron-3-nano-30b-a3b:free"
        }

        # Optional Hugging Face fallback for vision when OpenRouter providers are down.
        self.hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_API_KEY")
        self.hf_vision_fallbacks = [
            "Qwen/Qwen2.5-VL-7B-Instruct",
            "meta-llama/Llama-3.2-11B-Vision-Instruct",
        ]

        # --- UNIVERSAL SAFE FALLBACKS (stable long-term free models) ---
        _safe = [
            "nvidia/nemotron-3-nano-30b-a3b:free",
            "nvidia/nemotron-3-super-120b-a12b:free",
            "openai/gpt-oss-20b:free",
            "openai/gpt-oss-120b:free",
            "qwen/qwen3-coder:free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemma-3-12b-it:free",
            "google/gemma-3-4b-it:free",
        ]

        # --- REASONER FALLBACK CHAIN ---
        self.reasoner_fallbacks = [
            "openai/gpt-oss-120b:free",
            "nvidia/nemotron-3-super-120b-a12b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "openai/gpt-oss-20b:free",
            "nvidia/nemotron-3-nano-30b-a3b:free",
        ]

        # --- DEFAULT FALLBACK CHAIN ---
        self.default_fallbacks = list(_safe)

        # --- CODER FALLBACK CHAIN ---
        self.coder_fallbacks = [
            "qwen/qwen3-coder:free",
            "openai/gpt-oss-120b:free",
            "nvidia/nemotron-3-super-120b-a12b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "openai/gpt-oss-20b:free",
        ]

        # --- CREATIVE FALLBACK CHAIN ---
        self.creative_fallbacks = [
            "meta-llama/llama-3.3-70b-instruct:free",
            "openai/gpt-oss-120b:free",
            "google/gemma-3-27b-it:free",
            "google/gemma-3-12b-it:free",
        ]

        # --- TALK FALLBACK CHAIN (all support system prompts, no Gemma-AI-Studio models) ---
        self.talk_fallbacks = [
            "nvidia/nemotron-3-nano-30b-a3b:free",
            "openai/gpt-oss-20b:free",
            "google/gemma-3-4b-it:free",
            "google/gemma-3-12b-it:free",
        ]

        # Master lookup — maps any model to its fallback chain
        # IMPORTANT: talk_fallbacks is registered FIRST so its models (e.g. llama-3.1-8b)
        # map to the talk chain, not default_fallbacks which contains Gemma models.
        self._fallback_chains = {}
        for chain in [self.talk_fallbacks, self.default_fallbacks, self.coder_fallbacks,
                      self.creative_fallbacks, self.reasoner_fallbacks]:
            for model in chain:
                if model not in self._fallback_chains:
                    self._fallback_chains[model] = chain

        # --- VISION FALLBACK CHAIN ---
        self.vision_fallbacks = [
            "google/gemma-4-31b-it:free",
            "google/gemma-4-26b-a4b-it:free",
            "google/gemma-3-27b-it:free",
            "google/gemma-3-12b-it:free",
            "google/gemma-3-4b-it:free",
            "nvidia/nemotron-nano-12b-v2-vl:free",
            "openrouter/free",
        ]
        for model in self.vision_fallbacks:
            if model not in self._fallback_chains:
                self._fallback_chains[model] = self.vision_fallbacks

    def _make_title(self, prompt: str) -> str:
        """
        Generates a short, meaningful chat title using a fast LLM call.
        Tries every model in the default fallback chain before giving up.
        Falls back to a simple word-strip only if every model fails.
        """
        # Completion-style prompt: ending with "Title:" forces the model to complete
        # only the title - works on all models regardless of system prompt support.
        completion_prompt = (
            f'User message: "{prompt[:200]}"\n\n'
            f"Write a 3-5 word chat title for the message above. "
            f"Only output the title, nothing else.\n\n"
            f"Title:"
        )
        title_messages = [HumanMessage(content=completion_prompt)]
        api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")
        # Try the default model first, then walk the entire fallback chain
        models_to_try = [self.models["default"]] + [
            m for m in self.default_fallbacks if m != self.models["default"]
        ]
        for model_id in models_to_try:
            try:
                llm = ChatOpenAI(
                    model=model_id,
                    openai_api_key=api_key,
                    openai_api_base="https://openrouter.ai/api/v1",
                    temperature=0.3,
                    max_tokens=12,
                    streaming=False,
                    default_headers={
                        "HTTP-Referer": "https://archimedes.ai",
                        "X-Title": "Archimedes"
                    }
                )
                result = llm.invoke(title_messages)
                raw = result.content.strip() if hasattr(result, "content") else str(result).strip()
                # Strip any accidental "Title:" prefix the model echoes back
                raw = re.sub(r'^title\s*:\s*', '', raw, flags=re.IGNORECASE).strip()
                # Keep only the first line (some models add explanation on line 2+)
                title = raw.splitlines()[0].strip().strip('"\' ').rstrip("?.!,;:")
                # Reject if model echoed back instructions (>8 words is always wrong)
                # Also reject if the output contains phrases from the instruction prompt
                _echo_signals = [
                    'write', 'chat title', 'message above', '3-5 word', '3 to 5',
                    'nothing else', 'only output', 'generate', 'short title',
                    'meaningful', 'for the message', 'for this message'
                ]
                _is_echo = any(sig in title.lower() for sig in _echo_signals)
                if title and len(title.split()) <= 8 and not _is_echo:
                    print(f">> [Title] Generated via {model_id}: '{title}'")
                    return title
                print(f">> [Title] {model_id} bad output (echo or too long), trying next...")
            except Exception as e:
                print(f">> [Title] {model_id} failed ({e}), trying next model...")
                continue
        print(">> [Title] All models failed, using word-strip fallback.")

        # --- Fallback: simple word-strip ---
        text = prompt.strip()
        for pfx in [
            "can you ", "could you ", "please ", "help me ", "i want to ", "i need to ",
            "i need ", "i want ", "tell me ", "explain ", "what is ", "what are ",
            "how do i ", "how to ", "how does ", "why is ", "who is ", "write me ",
            "create a ", "create an ", "make a ", "make an ", "generate a ", "generate an ",
            "show me ", "give me ", "find me ",
        ]:
            if text.lower().startswith(pfx):
                text = text[len(pfx):]
                break
        words = text.split()[:5]
        title = " ".join(words).rstrip("?.!,;:")
        return title.title() if title else "New Chat"

    def _invoke_vision(self, messages, temperature=0.4):
        """
        Directly invokes a vision model with automatic fallback.
        Tries each model in self.vision_fallbacks in order.
        Skips on 404 (dead endpoint) and raises only if ALL fail.
        """
        api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")
        last_error = None
        for model_id in self.vision_fallbacks:
            try:
                llm = ChatOpenAI(
                    model=model_id,
                    openai_api_key=api_key,
                    openai_api_base="https://openrouter.ai/api/v1",
                    temperature=temperature,
                    max_tokens=4096,
                    streaming=False,
                    default_headers={
                        "HTTP-Referer": "https://archimedes.ai",
                        "X-Title": "Archimedes"
                    }
                )
                response = llm.invoke(messages)
                print(f">> [Vision] Success with: {model_id}")
                self.models["vision"] = model_id  # Cache working model
                return response
            except Exception as e:
                err_str = str(e)
                err_lower = err_str.lower()
                is_retryable = (
                    "404" in err_str
                    or "no endpoints" in err_lower
                    or "429" in err_str
                    or "rate limit" in err_lower
                    or "temporarily rate-limited" in err_lower
                )
                if is_retryable:
                    print(f">> [Vision] {model_id} unavailable/rate-limited, trying next...")
                    last_error = e
                    continue
                # Non-retryable error (auth, malformed request, etc.) — raise immediately
                raise
        raise RuntimeError(f"All vision models unavailable. Last error: {last_error}")

    def _invoke_reasoner(self, messages, temperature=0.6, max_tokens=8192):
        """
        Directly invokes a reasoner model with automatic fallback.
        Tries each model in self.reasoner_fallbacks in order.
        Skips on 404 (dead endpoint) and raises only if ALL fail.
        Used for non-streaming calls (planner, router synthesis, etc.)
        """
        api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")
        last_error = None
        for model_id in self.reasoner_fallbacks:
            try:
                llm = ChatOpenAI(
                    model=model_id,
                    openai_api_key=api_key,
                    openai_api_base="https://openrouter.ai/api/v1",
                    temperature=temperature,
                    max_tokens=max_tokens,
                    streaming=False,
                    default_headers={
                        "HTTP-Referer": "https://archimedes.ai",
                        "X-Title": "Archimedes"
                    }
                )
                response = llm.invoke(messages)
                print(f">> [Reasoner] Success with: {model_id}")
                self.models["reasoner"] = model_id  # Cache working model
                return response
            except Exception as e:
                err_str = str(e)
                if "404" in err_str or "No endpoints" in err_str:
                    print(f">> [Reasoner] {model_id} — dead endpoint, trying next...")
                    last_error = e
                    continue
                else:
                    raise
        raise RuntimeError(f"All reasoner models unavailable. Last error: {last_error}")

    def _invoke_hf_vision(self, prompt_text, images):
        """
        Optional vision fallback via Hugging Face Inference Providers.
        Requires HF_TOKEN or HUGGINGFACE_API_KEY in environment.
        Returns plain text response, or None on failure.
        """
        if not self.hf_token or not images:
            return None

        headers = {
            "Authorization": f"Bearer {self.hf_token}",
            "Content-Type": "application/json",
        }

        for model_id in self.hf_vision_fallbacks:
            try:
                content_blocks = [{"type": "text", "text": prompt_text or "Describe this image."}]
                for img_data in images[:3]:
                    content_blocks.append({"type": "image_url", "image_url": {"url": img_data}})

                payload = {
                    "model": model_id,
                    "messages": [{"role": "user", "content": content_blocks}],
                    "temperature": 0.2,
                    "max_tokens": 1000,
                }
                resp = requests.post(
                    "https://router.huggingface.co/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=45,
                )
                if resp.status_code >= 400:
                    print(f">> [HF Vision] {model_id} failed ({resp.status_code}), trying next...")
                    continue

                data = resp.json() if resp.content else {}
                text = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                )
                if isinstance(text, list):
                    text = " ".join(
                        part.get("text", "")
                        for part in text
                        if isinstance(part, dict)
                    )
                text = str(text).strip()
                if text:
                    print(f">> [HF Vision] Success with: {model_id}")
                    return text
            except Exception as e:
                print(f">> [HF Vision] {model_id} exception: {e}")
                continue
        return None

    def _get_llm(self, model_id, temperature=0.7, api_key=None, base_url=None):
        """Returns a configured ChatOpenAI instance. Reuses cached instances where possible."""

        # Default to OpenRouter if no base_url provided
        if not base_url:
            base_url = "https://openrouter.ai/api/v1"
            if not api_key:
                api_key = random.choice(self.openrouter_keys) if self.openrouter_keys else os.environ.get("OPENROUTER_API_KEY")

        # Dynamic Temperature Adjustment
        final_temp = temperature
        if "coder" in model_id:
            final_temp = 0.1
        elif "qwen3" in model_id or "qwen/qwen3" in model_id:
            final_temp = 0.1
        elif "qwen" in model_id:
            final_temp = 0.1
        elif "nemotron" in model_id or "deepseek" in model_id or "chimera" in model_id or "nex-n1" in model_id or "glm" in model_id:
            final_temp = 0.6
        elif "mistral" in model_id or "llama-3.1-8b" in model_id:
            final_temp = 0.8

        # Adjust max tokens — reasoning models need space for <think> blocks
        max_toks = 4096
        if "nemotron-3-super" in model_id or "deepseek" in model_id or "chimera" in model_id or "nex-n1" in model_id or "qwen3" in model_id or "glm" in model_id:
            max_toks = 8192

        # Cache key — include api_key so key-rotation still works correctly
        cache_key = (model_id, final_temp, max_toks, api_key, base_url)
        if cache_key in self._llm_cache:
            return self._llm_cache[cache_key]

        llm = ChatOpenAI(
            model=model_id,
            openai_api_key=api_key,
            openai_api_base=base_url,
            temperature=final_temp,
            max_tokens=max_toks,
            streaming=True,
            default_headers={
                "HTTP-Referer": "https://archimedes.ai",
                "X-Title": "Archimedes"
            }
        )
        # Keep cache bounded — evict oldest entries if it grows too large
        if len(self._llm_cache) > 40:
            oldest = next(iter(self._llm_cache))
            del self._llm_cache[oldest]
        self._llm_cache[cache_key] = llm
        return llm

    def _should_search(self, query):
        """
        Broad keyword check to determine if search MIGHT be needed.
        Refined to be EFFICIENT: Only triggers on high-confidence keywords implying recency or data.
        """
        if not self.search_tool:
            return False
        
        query_lc = query.lower()

        # 1. TIME/RECENCY INDICATORS (Strong Signal)
        time_triggers = [
            "latest", "current", "today", "now", "recently", "recent",
            "2024", "2025", "2026", "live", "update", "new", "brand new",
            "upcoming", "roadmap", "forecast", "trend", "future", "yesterday", "tomorrow",
            "this year", "this month", "this week", "last year", "last month",
            "right now", "at the moment", "currently"
        ]
        
        # 2. DATA/FACT RETRIEVAL (Strong Signal)
        data_triggers = [
            "price", "stock", "weather", "news", "score", "match", "stats", 
            "schedule", "release date", "prediction", "predict", "odds", "rank", "leaderboard",
            "review", "specs", "features", "benchmark", "sota", "state of the art",
            "population", "net worth", "salary", "who won", "who will win", "who leads"
        ]

        # 3. SPORTS (High-Confidence — always needs real-time info)
        sports_triggers = [
            "ucl", "champions league", "premier league", "la liga", "serie a",
            "bundesliga", "world cup", "euro", "copa", "nba", "nfl", "mlb", "nhl",
            "ipl", "cricket", "f1", "formula 1", "grand prix", "wimbledon",
            "olympics", "tournament", "championship", "league", "cup final", "final",
            "winner", "champion", "title", "trophy", "qualify", "knockout", "semifinal",
            "playoff", "standings", "table", "fixture", "transfer", "signing"
        ]

        # 4. MEDIA/ENTERTAINMENT (Specific)
        media_triggers = [
            "trailer", "teaser", "premiere", "streaming", "watch", "season", 
            "episode", "leak", "rumor", "confirmed", "announced", "launch", 
            "cast", "plot", "box office", "metacritic", "rotten tomatoes", "gameplay"
        ]

        # 5. TECH/DOCS (Specific)
        tech_triggers = [
            "documentation", "docs", "library", "install", "error", "fix", 
            "issue", "release note", "changelog", "version", "patch"
        ]

        # Combine
        all_triggers = time_triggers + data_triggers + sports_triggers + media_triggers + tech_triggers
        
        # Check triggers
        if any(t in query_lc for t in all_triggers):
            return True

        # Fallback: Check for specific interrogatives ONLY if they imply current status
        specific_questions = [
            "who won", "who is winning", "where is", "when is", "why is everyone",
            "who will", "what will", "how will", "will they", "can they"
        ]
        if any(q in query_lc for q in specific_questions):
            return True

        return False

    # --- IMAGE GENERATION TRIGGERS ---
    IMAGE_GEN_TRIGGERS = [
        "generate an image", "generate image", "create an image", "create image",
        "draw ", "draw an", "make an image", "make image", "paint ", "paint an",
        "produce an image", "produce image", "render an image", "render image",
        "generate a picture", "create a picture", "make a picture",
        "generate a photo", "create a photo", "make a photo",
        "generate artwork", "create artwork", "make artwork",
        "imagine ", "visualize ", "illustrate ", "depict ",
        "show me an image", "show me a picture", "show me a photo",
        "give me an image", "give me a picture",
        "generate a logo", "create a logo", "make a logo",
        "generate a wallpaper", "create a wallpaper",
        "photo of ", "picture of ", "image of ", "artwork of ",
        "portrait of ", "landscape of ", "sketch of ",
    ]

    # --- CARD / INVITATION / POSTER DESIGN TRIGGERS ---
    # These requests need pixel-perfect text → generate styled HTML instead of an AI image.
    CARD_DESIGN_TRIGGERS = [
        "invitation card", "invite card", "wedding card", "anniversary card",
        "birthday card", "greeting card", "event card", "party invitation",
        "make a card", "create a card", "design a card", "make an invitation",
        "create an invitation", "design an invitation", "design an invite",
        "make a poster", "create a poster", "design a poster",
        "make a banner", "create a banner", "design a banner",
        "make a flyer", "create a flyer", "design a flyer",
        "make an event", "create an event flyer", "make a wedding",
        "make a birthday invite", "create a birthday card",
    ]

    def _is_card_design_request(self, prompt):
        """Return True if the user wants a card / invitation / poster that requires readable text."""
        p = prompt.lower().strip()
        return any(trigger in p for trigger in self.CARD_DESIGN_TRIGGERS)

    def _is_image_request(self, prompt):
        """Detect if the user wants to generate an image.
        Only call this with the raw user query — NOT the full prompt with file blocks.
        """
        p = prompt.lower().strip()

        # Hard reject: coding / file-improvement intent clearly overrides image triggers.
        # These phrases mean the user wants code work, not image generation.
        code_override_keywords = [
            "look better", "looks better", "make it better", "make this better",
            "improve the", "improve this", "fix the", "fix this", "update the",
            "update this", "edit the", "edit this", "change the", "change this",
            "make the code", "make the ui", "make the css", "make the html",
            "redesign", "refactor", "rewrite", "style the", "style this",
            "make the app", "make the website", "make the page",
            "make the interface", "make the design", "make the layout",
        ]
        if any(kw in p for kw in code_override_keywords):
            return False

        return any(trigger in p for trigger in self.IMAGE_GEN_TRIGGERS)

    def _build_image_url(self, prompt):
        """Build a Pollinations.AI image URL (free, no API key needed, Flux model)."""
        import urllib.parse
        import random
        encoded = urllib.parse.quote(prompt)
        seed = random.randint(1, 999999)
        # Standard Pollinations params — seed prevents caching, nologo removes watermark
        return f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&nologo=true&seed={seed}"

    @staticmethod
    def _is_mostly_english(text: str) -> bool:
        """
        Fast heuristic: returns True if >85% of the non-space characters are
        ASCII/Basic-Latin — meaning no translation LLM call is needed.
        """
        stripped = text.replace(" ", "")
        if not stripped:
            return True
        ascii_count = sum(1 for c in stripped if ord(c) < 256)
        return (ascii_count / len(stripped)) >= 0.85

    def _ensure_english_prompt(self, prompt):
        """
        Translates and rewrites the image prompt into fluent English so that
        image generation APIs (Pollinations / Freepik) always receive an
        English description and produce correct, readable text in the image.
        Falls back to the original prompt if the LLM call fails.

        FAST PATH: Skips the LLM call entirely when the prompt is already
        in English (ASCII/Latin characters), saving a full round-trip.
        """
        # Fast path — skip LLM call for already-English prompts
        if self._is_mostly_english(prompt):
            print(f">> [ImageGen] Prompt already in English — skipping translation.")
            return prompt
        try:
            llm = self._get_llm(self.models["default"], temperature=0.3)
            instruction = (
                "You are an image prompt translator. "
                "Translate the following image description into clear, detailed English. "
                "Output ONLY the final English prompt — no explanations, no labels, no quotes.\n\n"
                f"Input: {prompt}"
            )
            result = llm.invoke(instruction)
            english_prompt = result.content.strip() if hasattr(result, "content") else str(result).strip()
            if english_prompt:
                print(f">> [ImageGen] Prompt translated to English: {english_prompt[:120]}")
                return english_prompt
        except Exception as e:
            print(f">> [ImageGen] Prompt translation failed ({e}), using original.")
        return prompt

    def _generate_freepik_image(self, prompt):
        """
        Generate an image using the Freepik Mystic API.
        Requires FREEPIK_API_KEY environment variable.
        Returns an image URL string on success, or None on failure/missing key.

        Freepik Mystic is async:
          POST /v1/ai/mystic  ->  { data: { task_id, status: "IN_PROGRESS" } }
          GET  /v1/ai/mystic/<task_id>  ->  poll until status == "COMPLETED"
        """
        import time

        api_key = os.environ.get("FREEPIK_API_KEY")
        if not api_key:
            return None  # No key -- fall back to Pollinations

        headers = {
            "x-freepik-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        payload = {
            "prompt": prompt,
            "resolution": "2k",
            "aspect_ratio": "square_1_1",
            "model": "realism",
            "creative_detailing": 33,
            "engine": "automatic",
            "filter_nsfw": True,
        }

        try:
            # Step 1 -- Submit the generation task
            create_resp = requests.post(
                "https://api.freepik.com/v1/ai/mystic",
                headers=headers,
                json=payload,
                timeout=30
            )
            create_resp.raise_for_status()
            resp_json = create_resp.json()
            task_id = resp_json.get("data", {}).get("task_id")
            if not task_id:
                print(f">> [Freepik] No task_id in response: {resp_json}")
                return None

            # Step 2 -- Poll until COMPLETED (max ~90 s, 2 s intervals)
            poll_url = f"https://api.freepik.com/v1/ai/mystic/{task_id}"
            for _ in range(45):
                time.sleep(2)
                poll_resp = requests.get(poll_url, headers=headers, timeout=15)
                poll_resp.raise_for_status()
                result = poll_resp.json().get("data", {})
                status = result.get("status", "")

                if status == "COMPLETED":
                    generated = result.get("generated", [])
                    if generated:
                        # Each item may be a URL string or a dict with a "url" key
                        first = generated[0]
                        image_url = first if isinstance(first, str) else first.get("url")
                        if image_url:
                            return image_url
                    print(">> [Freepik] COMPLETED but no image URL found.")
                    return None

                elif status in ("ERROR", "FAILED", "REJECTED"):
                    print(f">> [Freepik] Task failed with status: {status}")
                    return None
                # else: CREATED / IN_PROGRESS -- keep polling

            print(">> [Freepik] Timed out waiting for image.")
            return None

        except Exception as e:
            print(f">> [Freepik] API error: {e}")
            return None

    def process_request(self, user_prompt, history_str, mode="momentum", images=None, raw_history=None, location_data=None, image_edit=False, tone="balanced"):
        """
        Main generator function that streams the AI response with FAILOVER support.
        """
        try:
            # 1. Yield initial status
            yield json.dumps({"status": "Igniting Synapses"}) + "\n"

            # Initialize variables
            if images is None: images = []
            final_prompt_text = user_prompt
            perform_search = False

            # --- CARD / INVITATION / POSTER INTERCEPT ---
            # Cards and posters contain named people, specific dates, times, and venues.
            # AI image generators corrupt this text.  We generate a styled HTML card
            # via the LLM instead — perfect typography, zero garbling.
            raw_query_for_detection = user_prompt.split("\n\nFile:")[0].strip()
            if not images and self._is_card_design_request(raw_query_for_detection):
                yield json.dumps({"status": "Designing Your Card ✨"}) + "\n"
                card_system = (
                    "You are an expert HTML/CSS designer specialising in beautiful invitation cards, "
                    "event posters, and greeting cards. "
                    "Create a stunning, self-contained HTML card for the request below.\n\n"
                    "STRICT RULES:\n"
                    "1. Output ONLY raw HTML — no markdown fences, no explanations.\n"
                    "2. Embed ALL CSS inside a <style> block in <head>.\n"
                    "3. Card body must be exactly 600 px wide, centered, with a rich decorative design.\n"
                    "4. Load beautiful fonts from Google Fonts (e.g. Cormorant Garamond, Playfair Display, Great Vibes).\n"
                    "5. COPY every name, date, time, venue, and detail VERBATIM from the request — never alter, shorten, or paraphrase them.\n"
                    "6. Use elegant colors, ornamental borders/dividers, subtle background textures, and decorative SVG or Unicode flourishes.\n"
                    "7. The card must look print-ready and premium.\n"
                    "8. Do NOT include any JavaScript.\n"
                )
                card_user_msg = f"Design request: {raw_query_for_detection}"
                card_html = None
                try:
                    llm = self._get_llm(self.models["creative"], temperature=0.75)
                    result = llm.invoke([
                        SystemMessage(content=card_system),
                        HumanMessage(content=card_user_msg)
                    ])
                    raw_html = result.content.strip() if hasattr(result, "content") else str(result).strip()
                    # Strip accidental markdown fences
                    raw_html = re.sub(r'^```html\s*', '', raw_html, flags=re.IGNORECASE)
                    raw_html = re.sub(r'\s*```\s*$', '', raw_html)
                    if raw_html.lower().startswith("<!doctype") or raw_html.lower().startswith("<html"):
                        card_html = raw_html
                    else:
                        # Wrap bare fragment in a full document
                        card_html = f"<!DOCTYPE html><html><head><meta charset='UTF-8'></head><body style='margin:0;background:#1a1a1a;display:flex;justify-content:center;padding:40px 0;'>{raw_html}</body></html>"
                except Exception as e:
                    print(f">> [CardDesign] LLM failed: {e}")

                if card_html:
                    yield json.dumps({"html_card": card_html}) + "\n"
                    if not raw_history:
                        yield json.dumps({"title": self._make_title(user_prompt)}) + "\n"
                    return  # Done — no LLM call needed
                # If card generation failed, fall through to AI image generation below

            # --- IMAGE GENERATION INTERCEPT ---
            # IMPORTANT: Only scan the user's raw typed query (the part BEFORE any
            # appended file blocks) for image intent. Scanning the full prompt would
            # cause false positives when the user attaches code files that happen to
            # contain image-related strings (e.g. uploading Archimedes.py itself).
            if not images and self._is_image_request(raw_query_for_detection):
                yield json.dumps({"status": "Painting Pixels"}) + "\n"
                # Strip common prefixes to extract the core image description
                clean_prompt = raw_query_for_detection.strip()
                for pfx in ["generate an image of", "generate image of", "create an image of",
                             "create image of", "draw an image of", "draw a picture of",
                             "make an image of", "make a picture of", "show me an image of",
                             "give me an image of", "generate a picture of", "create a picture of",
                             "generate a photo of", "create a photo of", "paint a picture of",
                             "paint an image of", "render an image of", "generate an", "create an",
                             "draw a", "draw an", "paint a", "paint an", "imagine a", "imagine an",
                             "illustrate a", "illustrate an", "depict a", "depict an",
                             "show me a", "give me a", "generate a", "create a", "make a"]:
                    if clean_prompt.lower().startswith(pfx):
                        clean_prompt = clean_prompt[len(pfx):].strip()
                        break
                # --- Ensure prompt is in English for image generation APIs ---
                clean_prompt = self._ensure_english_prompt(clean_prompt)

                # --- Try Freepik first, fall back to Pollinations ---
                if os.environ.get("FREEPIK_API_KEY"):
                    yield json.dumps({"status": "Eureka! Sculpting Your Vision"}) + "\n"
                    image_url = self._generate_freepik_image(clean_prompt)
                    if not image_url:
                        # Freepik failed -- silent fallback
                        yield json.dumps({"status": "Channeling the Flux Model"}) + "\n"
                        image_url = self._build_image_url(clean_prompt)
                else:
                    yield json.dumps({"status": "Channeling the Flux Model"}) + "\n"
                    image_url = self._build_image_url(clean_prompt)
                yield json.dumps({"image_url": image_url, "image_prompt": clean_prompt}) + "\n"
                # Generate a title for new chats
                if not raw_history:
                    yield json.dumps({"title": self._make_title(user_prompt)}) + "\n"
                return  # Done — no LLM call needed

            # --- IMAGE EDIT INTERCEPT ---
            if image_edit and images:
                yield json.dumps({"status": "Analysing Your Image"}) + "\n"
                # Step 1: Use vision model to produce a detailed gen-prompt incorporating edits
                # Build a vision message with the image
                import base64, re as _re
                img_messages = []
                for img_b64 in images[:1]:  # Use the first attached image
                    # Strip data-URI prefix if present
                    raw = _re.sub(r"^data:image/[^;]+;base64,", "", img_b64)
                    img_messages.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{raw}"}
                    })

                edit_instruction = user_prompt.strip() if user_prompt.strip() else "Enhance this image."
                img_messages.append({
                    "type": "text",
                    "text": (
                        "You are an expert image prompt engineer. "
                        "Look at this image very carefully and describe every detail: "
                        "subjects, colors, lighting, style, background, composition, textures, and mood. "
                        f"Then incorporate the following edit request into your description: \"{edit_instruction}\". "
                        "Output ONLY a single, richly detailed image generation prompt (2-4 sentences) "
                        "that describes the final result with the edit applied. "
                        "Do NOT include any preamble, explanation, or labels — just the prompt text."
                    )
                })

                try:
                    vision_response = self._invoke_vision([HumanMessage(content=img_messages)], temperature=0.4)
                    gen_prompt = vision_response.content.strip() if hasattr(vision_response, "content") else str(vision_response).strip()
                except Exception as ve:
                    print(f">> [ImageEdit] Vision step failed: {ve}")
                    gen_prompt = edit_instruction  # Fallback: use raw user prompt

                yield json.dumps({"status": "Applying Edits & Rendering"}) + "\n"

                # Ensure the generation prompt is in English
                gen_prompt = self._ensure_english_prompt(gen_prompt)

                # Step 2: Generate the edited image
                if os.environ.get("FREEPIK_API_KEY"):
                    image_url = self._generate_freepik_image(gen_prompt)
                    if not image_url:
                        image_url = self._build_image_url(gen_prompt)
                else:
                    image_url = self._build_image_url(gen_prompt)

                yield json.dumps({"image_url": image_url, "image_prompt": gen_prompt}) + "\n"

                # Generate title for new chats
                if not raw_history:
                    yield json.dumps({"title": self._make_title(edit_instruction)}) + "\n"
                return  # Done — no LLM call needed

            # --- FORMAT LOCATION CONTEXT ---
            user_loc_str = "Unknown"
            if location_data:
                user_loc_str = f"{location_data.get('city')}, {location_data.get('region')}, {location_data.get('country')}"

            # --- HANDLE SYSTEM COMMANDS (RESTART / CONTINUE) ---
            if "[[RESTART]]" in user_prompt:
                yield json.dumps({"status": "Re-calibrating"}) + "\n"
                
                # Logic: If raw_history is available, use it (Safer). 
                # Otherwise fall back to regex on history_str.
                if raw_history and isinstance(raw_history, list) and len(raw_history) > 0:
                    for msg in reversed(raw_history):
                        if msg.get('role') == 'user':
                            final_prompt_text = msg.get('content', '')
                            break
                else:
                    last_user_matches = re.findall(r"USER:(.*?)(?:\n|$)", history_str, re.DOTALL)
                    if last_user_matches:
                        final_prompt_text = last_user_matches[-1].strip()
                        last_user_idx = history_str.rfind("USER:")
                        if last_user_idx != -1:
                            history_str = history_str[:last_user_idx]
                    else:
                        final_prompt_text = "Repeat the previous output."
            
            elif "[[CONTINUE]]" in user_prompt:
                yield json.dumps({"status": "Resuming Data Stream"}) + "\n"
                final_prompt_text = (
                    "You stopped abruptly in the previous message. "
                    "Please continue generating the response exactly from where you left off. "
                    "Do not repeat the beginning. Start immediately with the next words."
                )

            # Context Variables for API Execution
            current_api_base = "https://openrouter.ai/api/v1"
            api_keys_pool = self.openrouter_keys if self.openrouter_keys else [] 
            
            # --- VISION & MULTIMODAL LOGIC ---
            target_model = self.models["default"] # Default fallback

            if images:
                # 1. CHECK FOR DEBUGGING INTENT
                debug_triggers = ["error", "fix", "debug", "broken", "crash", "exception", "traceback", "help", "log"]
                is_debug_request = any(t in user_prompt.lower() for t in debug_triggers)

                # 2. CHECK FOR REPLICATION/BUILD INTENT
                build_triggers = ["replicate", "copy", "build", "make this", "html", "css", "website", "design", "ui"]
                is_build_request = any(t in user_prompt.lower() for t in build_triggers)

                # 3. AUTO-INTENT FOR IMAGE-ONLY / VAGUE REQUESTS
                # If user only attaches an image and asks something generic like "what is this",
                # first classify the image intent so error screenshots are auto-routed to fix guidance.
                prompt_norm = (user_prompt or "").strip().lower()
                generic_image_prompts = {
                    "",
                    "analyze this image.",
                    "analyze the attached image.",
                    "what is this",
                    "what is this?",
                    "what is it",
                    "what is it?",
                    "explain this",
                    "explain this image",
                }
                is_generic_image_request = (
                    prompt_norm in generic_image_prompts
                    or prompt_norm.startswith("what is this")
                    or prompt_norm.startswith("what is it")
                )

                if is_generic_image_request and not is_debug_request and not is_build_request:
                    try:
                        triage_blocks = [{
                            "type": "text",
                            "text": (
                                "Classify this image into EXACTLY one label: DEBUG_ERROR, UI_DESIGN, GENERAL.\n"
                                "Return ONLY the label."
                            )
                        }]
                        for img_data in images[:2]:
                            triage_blocks.append({"type": "image_url", "image_url": {"url": img_data}})
                        triage_msg = self._invoke_vision([HumanMessage(content=triage_blocks)], temperature=0.0)
                        triage_text = (
                            triage_msg.content.strip().upper()
                            if hasattr(triage_msg, "content")
                            else str(triage_msg).strip().upper()
                        )
                        if "DEBUG_ERROR" in triage_text:
                            is_debug_request = True
                        elif "UI_DESIGN" in triage_text:
                            is_build_request = True
                    except Exception as e:
                        print(f"Image triage failed: {e}")

                if is_debug_request:
                    # === PATH A: THE INVESTIGATOR (Visual Debugging) ===
                    yield json.dumps({"status": "Deciphering Stack Trace"}) + "\n"
                    try:
                        investigator_prompt = (
                            "You are a Senior QA Engineer. Analyze this screenshot of a code error/traceback. "
                            "Extract the following details precisely:\n"
                            "1. The exact Error Type and Message.\n"
                            "2. The Filename and Line Number (if visible).\n"
                            "3. The specific code snippet causing the issue (if visible).\n"
                            "Output a concise summary of the error."
                        )
                        
                        content_blocks = [{"type": "text", "text": investigator_prompt}]
                        for img_data in images:
                            content_blocks.append({"type": "image_url", "image_url": {"url": img_data}})
                        
                        error_report_msg = self._invoke_vision([HumanMessage(content=content_blocks)], temperature=0.1)
                        error_report = error_report_msg.content
                        
                        yield json.dumps({"status": "Synthesizing Fix"}) + "\n"
                        target_model = self.models["coder"]
                        has_inline_files = "\n\nFile:" in user_prompt
                        
                        if has_inline_files:
                            final_prompt_text = (
                                f"USER REQUEST: {user_prompt}\n\n"
                                f"--- ERROR ANALYSIS FROM IMAGE ---\n"
                                f"{error_report}\n\n"
                                f"INSTRUCTIONS: Based on the error above and the file content in history, FIX the bug.\n"
                                f"IMPORTANT: Output the **FULLY UPDATED** file content so the user can copy-paste it directly. "
                                f"Do not output partial diffs."
                            )
                        else:
                            final_prompt_text = (
                                f"USER REQUEST: {user_prompt}\n\n"
                                f"--- ERROR ANALYSIS FROM IMAGE ---\n"
                                f"{error_report}\n\n"
                                "INSTRUCTIONS:\n"
                                "1. Explain root cause in plain English.\n"
                                "2. Provide exact step-by-step fix instructions.\n"
                                "3. Provide the corrected code snippet(s) likely needed.\n"
                                "4. Provide a quick verification checklist.\n"
                                "5. If filename/line is visible, reference it.\n"
                                "Do not ask the user to re-upload the same screenshot."
                            )
                        images = [] 

                    except Exception as e:
                         print(f"Debug Analysis Failed: {e}")
                         target_model = self.models["vision"] # Fallback

                elif is_build_request:
                    # === PATH B: THE ARCHITECT (Visual Replication) ===
                    yield json.dumps({"status": "Deconstructing Pixel Matrix"}) + "\n"
                    try:
                        architect_prompt = (
                            "Act as a UI/UX Designer. Analyze this image and write a technical spec for a developer. "
                            "Focus on: Layout (Flex/Grid), Colors (Hex), Typography, Spacing, and Components. "
                            "Do NOT write code yet. Just the design brief."
                        )
                        
                        content_blocks = [{"type": "text", "text": architect_prompt}]
                        for img_data in images:
                            content_blocks.append({"type": "image_url", "image_url": {"url": img_data}})
                        
                        design_spec_msg = self._invoke_vision([HumanMessage(content=content_blocks)], temperature=0.1)
                        design_spec = design_spec_msg.content
                        
                        yield json.dumps({"status": "Compiling Blueprint"}) + "\n"
                        target_model = self.models["coder"]
                        
                        final_prompt_text = (
                            f"USER REQUEST: {user_prompt}\n\n"
                            f"--- DESIGN SPEC ---\n"
                            f"{design_spec}\n\n"
                            f"INSTRUCTIONS: Write the complete HTML/CSS/JS code to replicate this design. "
                            f"Output the FULL file."
                        )
                        images = []

                    except Exception as e:
                        print(f"Design Analysis Failed: {e}")
                        target_model = self.models["vision"]

                else:
                    # === PATH C: STANDARD VISION ===
                    target_model = self.models["vision"]
                    yield json.dumps({"status": "Analyzing Visual Data"}) + "\n"
            
            else:
                # Text-Only Flow
                if mode == "deep-research" and self.search_tool:
                    # === DEEP RESEARCH AGENT (ITERATIVE) ===
                    target_model = self.models["reasoner"] # Use best available reasoner
                    
                    # Step 1: Planning
                    yield json.dumps({"status": "Strategizing Information Vector"}) + "\n"
                    
                    # --- UPDATED PLANNER PROMPT WITH LOCATION ---
                    plan_prompt = (
                        f"You are a Senior Research Architect. The user wants a deep dive on: '{user_prompt}'.\n"
                        f"CONTEXT: User is located in {user_loc_str}.\n"
                        "Generate 3 distinct search queries. \n"
                        "IMPORTANT: If the topic is local (e.g. 'schools', 'stores', 'events'), include the City/Region in the queries.\n"
                        "If the topic is national (e.g. 'laws', 'economy'), include the Country.\n"
                        "Output strictly a JSON list of strings."
                    )
                    
                    try:
                        plan_response_msg = self._invoke_reasoner([HumanMessage(content=plan_prompt)], temperature=0.5, max_tokens=512)
                        plan_response = plan_response_msg.content if hasattr(plan_response_msg, 'content') else str(plan_response_msg)
                        # Extract list from response
                        clean_plan = re.search(r'\[.*\]', plan_response, re.DOTALL)
                        if clean_plan:
                            queries = json.loads(clean_plan.group(0))
                        else:
                            queries = [user_prompt, user_prompt + " analysis", user_prompt + " latest details"]
                    except:
                        queries = [user_prompt]

                    # Step 2: Execution Loop — run all searches IN PARALLEL
                    yield json.dumps({"status": f"Executing {len(queries)} Research Vectors"}) + "\n"
                    aggregated_context = ""
                    all_sources = []

                    def _run_search(q):
                        try:
                            return q, self.search_tool.invoke(q)
                        except Exception as e:
                            print(f"Search error on '{q}': {e}")
                            return q, []

                    from concurrent.futures import ThreadPoolExecutor, as_completed
                    search_results_map = {}
                    with ThreadPoolExecutor(max_workers=len(queries)) as executor:
                        futures = {executor.submit(_run_search, q): q for q in queries}
                        for future in as_completed(futures):
                            q, res = future.result()
                            search_results_map[q] = res

                    for q in queries:
                        yield json.dumps({"status": f"Scanning Sector: {q}"}) + "\n"
                        res = search_results_map.get(q, [])
                        if isinstance(res, list):
                            for item in res:
                                aggregated_context += f"\n--- Source: {item.get('url')} ---\nContent: {item.get('content')}\n"
                                all_sources.append({"url": item.get('url'), "title": item.get('title') or q})
                    
                    # Deduplicate sources for UI
                    unique_sources = {v['url']: v for v in all_sources}.values()
                    yield json.dumps({"sources": list(unique_sources)}) + "\n"
                    
                    # Step 3: Synthesis
                    yield json.dumps({"status": "Distilling Knowledge"}) + "\n"
                    search_context = aggregated_context
                    
                    final_prompt_text = (
                        f"USER TOPIC: {user_prompt}\n\n"
                        f"--- EXTENSIVE RESEARCH DATA ---\n{search_context}\n\n"
                        "INSTRUCTIONS:\n"
                        "Write a comprehensive 'Deep Research Report' based strictly on the data above.\n"
                        "1. Structure it with clear Sections and Headers.\n"
                        "2. Cover multiple angles (pros/cons, history, technical details, etc.).\n"
                        "3. Be extremely detailed. Do not summarize briefly.\n"
                        "4. Cite sources using [1], [2] notation where appropriate.\n"
                        "5. If data is missing, state it clearly."
                    )
                    perform_search = False # Handled manually above
                
                # --- ARCADE MODE (GAME SYSTEM) ---
                elif mode == "game-mode":
                # === ARCADE MODE JSON CONTRACT ===
                    system_msg = (
                        "You are the Archimedes Arcade Engine. You teach through mini-games.\n"
                        "Only for Tic Tac Toe: ALL questions must be MCQs with exactly 4 options.\n"
                        "STRICT RULE: You must output ONLY a valid JSON object. No prose.\n"
                        "GAME LIST: [tic_tac_toe, hangman, bingo]\n"
                        "TIC TAC TOE LOGIC: If user answers CORRECTLY, they are 'X' and go first (Board empty, next_move='player'). "
                        "If user answers INCORRECTLY, you are 'O' and you go first. (Place 'O' in a strategic spot in 'state', set next_move='player').\n"
                        "CONTRACT:\n"
                        "{\n"
                        "  'game': 'game_name',\n"
                        "  'topic': 'user_topic',\n"
                        "  'state': { 'board': [], 'lives': 0, 'score': 0, 'word_display': '_ _ A _', 'used_letters': [], 'grid': [] },\n"
                        "  'question': 'The MCQ question text',\n"
                        "  'options': ['Option A', 'Option B', 'Option C', 'Option D'],\n"
                        "  'correctIndex': 1,\n"
                        "  'explanation': 'Brief teaching point',\n"
                        "  'next_move': 'player'\n"
                        "}\n"
                        "If the user hasn't picked a game, set 'game' to 'menu' and list options in 'options'."
                    )   
                # --- CONTENT CREATOR MODE ---
                elif mode == "content-creator":
                    target_model = self.models["reasoner"]
                    yield json.dumps({"status": "Scanning Your Creative Space"}) + "\n"

                    # Parse wizard payload
                    channel_url = None
                    niche = None
                    video_format = None

                    import re as _re2
                    url_match    = _re2.search(r'channel_url="([^"]+)"', user_prompt)
                    niche_match  = _re2.search(r'niche="([^"]+)"',       user_prompt)
                    format_match = _re2.search(r'format="([^"]+)"',      user_prompt)

                    if url_match:    channel_url  = url_match.group(1).strip()
                    if niche_match:  niche        = niche_match.group(1).strip()
                    if format_match: video_format = format_match.group(1).strip()

                    # ── Classify the format for structural decisions ──
                    fmt_lower = (video_format or "").lower()
                    is_shorts   = any(k in fmt_lower for k in ["short", "sec", "second", "vertical", "reel", "tiktok"])
                    is_longform = any(k in fmt_lower for k in ["long", "deep", "documentary", "hour", "60+", "60 min"])

                    # ── Derive channel handle / niche for searches ──
                    if channel_url:
                        handle_match   = _re2.search(r'youtube\.com/(?:@|channel/|c/|user/)?([\w\-]+)', channel_url)
                        channel_handle = handle_match.group(1) if handle_match else channel_url
                        search_niche   = channel_handle
                    else:
                        channel_handle = None
                        search_niche   = niche or "general YouTube content"

                    all_sources    = []
                    research_chunks = []

                    # ── Build search query list ──
                    cc_queries = []
                    cc_labels  = []
                    if channel_url and self.search_tool:
                        q1  = f"site:youtube.com {channel_handle} most popular videos"
                        q1b = f"{channel_handle} YouTube channel niche content style"
                        cc_queries += [q1, q1b]
                        cc_labels  += ["CHANNEL ANALYSIS", "CHANNEL STYLE"]

                    fmt_search_tag = "shorts" if is_shorts else ("long form" if is_longform else "")
                    q2 = f"trending YouTube {fmt_search_tag} {search_niche} 2025 viral video ideas".strip()
                    q3 = f"most viewed YouTube videos {search_niche} this month"
                    cc_queries += [q2, q3]
                    cc_labels  += ["TRENDING TOPICS", "TOP VIDEOS NOW"]

                    # ── Run all searches IN PARALLEL ──
                    yield json.dumps({"status": f"Analysing Channel: {channel_handle}" if channel_url else "Scanning Your Creative Space"}) + "\n"

                    from concurrent.futures import ThreadPoolExecutor, as_completed as _as_completed

                    def _cc_search(args):
                        q, label = args
                        try:
                            return label, q, self.search_tool.invoke(q)
                        except Exception as e:
                            print(f"[ContentCreator] Search error '{q}': {e}")
                            return label, q, []

                    cc_results = {}
                    if self.search_tool and cc_queries:
                        with ThreadPoolExecutor(max_workers=len(cc_queries)) as executor:
                            futures = {executor.submit(_cc_search, (q, lbl)): lbl for q, lbl in zip(cc_queries, cc_labels)}
                            for future in _as_completed(futures):
                                label, q, res = future.result()
                                cc_results[label] = (q, res)

                    yield json.dumps({"status": "Hunting Trending Topics"}) + "\n"
                    yield json.dumps({"status": "Benchmarking Top Performers"}) + "\n"

                    for label in cc_labels:
                        if label not in cc_results:
                            continue
                        q, res = cc_results[label]
                        if isinstance(res, list):
                            for item in res:
                                research_chunks.append(f"{label}:\n{item.get('content','')}")
                                all_sources.append({"url": item.get("url"), "title": item.get("title") or q})

                    # Emit sources to UI
                    unique_sources = list({v["url"]: v for v in all_sources if v.get("url")}.values())
                    if unique_sources:
                        yield json.dumps({"sources": unique_sources}) + "\n"

                    yield json.dumps({"status": "Synthesizing The Perfect Idea"}) + "\n"

                    research_block = "\n\n".join(research_chunks) if research_chunks else "No external data available — rely on your training knowledge."

                    # ── Context line ──
                    if channel_url:
                        context_line = (
                            f"The creator's YouTube channel is: {channel_url} (handle: {channel_handle}).\n"
                            "Using the CHANNEL ANALYSIS and CHANNEL STYLE data, understand:\n"
                            "  - The topics they cover\n"
                            "  - Their typical tone and audience\n"
                            "  - Which of their videos performed best and WHY\n"
                        )
                    else:
                        context_line = f"The creator is NEW to YouTube and wants to start a channel in the niche: **{niche}**.\n"

                    # ── Format constraint block — this is the key driver ──
                    format_label = video_format if video_format else "standard YouTube video"

                    if is_shorts:
                        format_instruction = (
                            f"FORMAT CONSTRAINT — HARD RULE: The creator makes **{format_label}**.\n"
                            "This is an ultra-short vertical video. Every part of your idea MUST fit this format:\n"
                            "  - The hook must land in the FIRST 1–2 SECONDS (no long intros, no slow builds)\n"
                            "  - The entire concept must be deliverable in the stated duration\n"
                            "  - NO multi-section outlines — instead give a tight 3-beat structure: Hook → Core Point → CTA\n"
                            "  - Title should be optimised for Shorts discovery (< 60 characters, curiosity-driven)\n"
                            "  - Thumbnail is the COVER FRAME — describe the exact first frame that will auto-display\n"
                            "  - DO NOT suggest long-form structures, chapters, or multiple talking points\n"
                            "  - Every word in the hook/script must count — no filler\n"
                        )
                        outline_label    = "3-Beat Structure (Shorts)"
                        outline_desc     = "Beat 1 — Hook (0–2 sec): [Exact opening line or visual action]\nBeat 2 — Core Point (3 sec – end): [The one thing the viewer takes away]\nBeat 3 — CTA (last 1–2 sec): [What to do next — follow, comment, watch another]"
                        hook_label       = f"Hook Script (first 2 seconds)"
                        thumbnail_label  = "Cover Frame (first frame shown as thumbnail)"
                    elif is_longform:
                        format_instruction = (
                            f"FORMAT CONSTRAINT: The creator makes **{format_label}**.\n"
                            "This is a deep, long-form video. Structure must support extended watch time:\n"
                            "  - Hook must create a strong OPEN LOOP that keeps viewers watching\n"
                            "  - Outline should have 6–10 sections with clear chapter breaks\n"
                            "  - Include retention techniques: callbacks, cliffhangers, pattern interrupts\n"
                            "  - Title should include power words that promise depth and completeness\n"
                        )
                        outline_label    = "Chapter Outline (6–10 sections)"
                        outline_desc     = "[Chapter 1: Setup / Context] → [Chapter 2–8: Core Content] → [Final Chapter: Payoff + CTA]"
                        hook_label       = "Hook (first 60 seconds)"
                        thumbnail_label  = "Thumbnail Concept"
                    else:
                        format_instruction = (
                            f"FORMAT CONSTRAINT: The creator makes **{format_label}**.\n"
                            "Structure the idea to fit this specific duration. Don't over-pack or under-deliver.\n"
                        )
                        outline_label    = "Video Outline"
                        outline_desc     = "[4–6 key sections/segments proportional to the stated duration]"
                        hook_label       = "Hook (first 30 seconds)"
                        thumbnail_label  = "Thumbnail Concept"

                    final_prompt_text = (
                        f"{context_line}\n"
                        f"{format_instruction}\n"
                        f"--- RESEARCH DATA ---\n{research_block}\n--- END DATA ---\n\n"
                        "TASK: Using the research data and the format constraint above, generate ONE highly specific, actionable content idea.\n\n"
                        "Your response MUST follow this exact structure:\n\n"
                        "## 🎬 Your Content Idea\n"
                        "**Title:** [A punchy, SEO-optimised title perfectly sized for this format]\n\n"
                        "**Why This Will Work:**\n"
                        "[2–3 sentences: why it's timely, why it fits this creator's style, what audience need it hits]\n\n"
                        f"**{outline_label}:**\n"
                        f"{outline_desc}\n\n"
                        f"**{hook_label}:**\n"
                        "[Exact words/actions — write it as a script snippet, not a description]\n\n"
                        f"**{thumbnail_label}:**\n"
                        "[What's in it, colors, text overlay, the emotion it triggers]\n\n"
                        "**SEO Tags:**\n"
                        "[8–12 relevant tags, comma-separated]\n\n"
                        "**Bonus Variations:**\n"
                        "[2 alternative angles on the same topic, each staying within the same format constraint]\n\n"
                        "Be ruthlessly specific to this creator's style and format. DO NOT suggest ideas that don't fit the stated duration."
                    )
                    perform_search = False  # Handled manually above

                else:
                    perform_search = self._should_search(user_prompt)

                    # --- SMART FILE-CONTEXT DETECTION ---
                    # If the user attached code/text files, pre-bias to coder model.
                    # This prevents the router from mis-routing file-improvement tasks.
                    has_attached_files = "\n\nFile:" in user_prompt
                    if has_attached_files:
                        # Files attached → always use coder, regardless of mode.
                        # This must NOT be overridden by momentum/precision below.
                        target_model = self.models["coder"]
                        yield json.dumps({"status": "Initializing Dev Environment"}) + "\n"
                    elif mode == "talk":
                        # --- TALK: Fast, lightweight model for voice feature ---
                        target_model = self.models["talk"]
                        yield json.dumps({"status": "Connecting Voice Channel"}) + "\n"
                    elif mode == "momentum":
                        # --- MOMENTUM: Direct fast response via default model ---
                        target_model = self.models["default"]
                        yield json.dumps({"status": "Yeeting Electrons at the Speed of Thought"}) + "\n"
                    else:
                        # --- PRECISION: Router picks the right expert ---
                        target_model = self.models["default"]  # Fallback if router fails

                    # --- ROUTING LOGIC (Precision Mode Only) ---
                    code_keywords = ["function", "class", "code", "script", "html", "css", "python", "debug", "error", "api"]
                    math_keywords = ["calculate", "solve", "math", "physics", "logic", "proof", "reason"]

                    is_implicit_code = any(k in user_prompt.lower() for k in code_keywords)
                    is_implicit_math = any(k in user_prompt.lower() for k in math_keywords)

                    if mode == "precision" and not has_attached_files:
                        # --- FAST KEYWORD PRE-ROUTING ---
                        # If keywords clearly indicate coder/reasoner, skip the LLM router call entirely.
                        if is_implicit_code:
                            target_model = self.models["coder"]
                            perform_search = self._should_search(user_prompt)
                            yield json.dumps({"status": "Initializing Dev Environment"}) + "\n"
                        elif is_implicit_math:
                            target_model = self.models["reasoner"]
                            perform_search = self._should_search(user_prompt)
                            yield json.dumps({"status": "Engaging Deep Thought Protocols"}) + "\n"
                        else:
                            # Ambiguous — fall back to LLM router
                            # --- ROUTER SYSTEM PROMPT WITH LOCATION ---
                            router_system = (
                                "You are the Master Router for Archimedes. Analyze the request.\n\n"
                                f"USER LOCATION: {user_loc_str}\n\n"
                                "DECISION 1: SELECT MODEL (coder, reasoner, creative, default)\n"
                                "- Use 'coder' for any code, script, UI, CSS, HTML, debugging, or file task.\n"
                                "- Use 'reasoner' for math, science, multi-step logic, or deep analysis.\n"
                                "- Use 'creative' for stories, poems, roleplay, gamified content.\n"
                                "- Use 'default' for general knowledge, chat, and simple Q&A.\n"
                                "DECISION 2: SEARCH STRATEGY\n"
                                "- Set 'search': true if real-time info is needed.\n"
                                "- OPTIMIZE 'refined_prompt' based on location:\n"
                                "   > If query is LOCAL (e.g. 'weather', 'pizza', 'gyms', 'near me'), append the CITY.\n"
                                "   > If query is REGIONAL (e.g. 'state tax', 'governor'), append the REGION.\n"
                                "   > If query is BROAD (e.g. 'news', 'inflation', 'holidays'), append the COUNTRY.\n"
                                "   > If query is UNIVERSAL (e.g. 'python code', 'who is newton'), DO NOT add location.\n\n"
                                "Output JSON ONLY: {{\"model\": \"...\", \"refined_prompt\": \"...\", \"search\": true/false}}"
                            )
                            
                            try:
                                router_llm = self._get_llm(self.models["default"], temperature=0.1)
                                
                                router_chain = ChatPromptTemplate.from_messages([
                                    ("system", router_system),
                                    ("human", "CHAT HISTORY:\n{history}\n\nCURRENT REQUEST:\n{input}")
                                ]) | router_llm | StrOutputParser()
                                
                                raw_query_for_router = user_prompt.split("\n\nFile:")[0].strip()
                                route_decision_str = router_chain.invoke({"history": history_str, "input": raw_query_for_router})
                                
                                clean_json = route_decision_str.strip()
                                json_match = re.search(r'\{.*\}', clean_json, re.DOTALL)
                                if json_match:
                                    route_data = json.loads(json_match.group(0))
                                    
                                    selected_type = route_data.get("model", "default")
                                    final_prompt_text = route_data.get("refined_prompt", user_prompt)
                                    perform_search = route_data.get("search", perform_search)
                                    
                                    if selected_type in self.models:
                                        target_model = self.models[selected_type]
                                        cool_statuses = {
                                            "coder": "Initializing Dev Environment",
                                            "reasoner": "Engaging Deep Thought Protocols",
                                            "creative": "Accessing Creative Matrix",
                                            "default": "Optimizing Neural Pathways"
                                        }
                                        if selected_type != "default":
                                            yield json.dumps({"status": cool_statuses.get(selected_type, "Calibrating")}) + "\n"
                            
                            except Exception as e:
                                print(f"Routing Failed: {e}. Fallback to default.")

            # --- EXECUTE SEARCH (If needed and not already done in Deep Mode) ---
            search_context = ""
            if perform_search and self.search_tool and mode != "deep-research" and mode != "game-mode" and mode != "content-creator":
                yield json.dumps({"status": "Scanning Global Network"}) + "\n"
                try:
                    raw_results = self.search_tool.invoke(final_prompt_text)
                    
                    if isinstance(raw_results, list):
                        ui_sources = []
                        for res in raw_results:
                            ui_sources.append({
                                "url": res.get('url'),
                                "title": res.get('title') or res.get('url')
                            })
                        yield json.dumps({"sources": ui_sources}) + "\n"

                    search_context = "--- REAL-TIME WEB SEARCH RESULTS ---\n"
                    if isinstance(raw_results, list):
                        for idx, res in enumerate(raw_results, 1):
                            title = res.get('title', 'Unknown Source')
                            url = res.get('url', '')
                            content = res.get('content', '')
                            search_context += f"Source [{idx}]: {title}\nURL: {url}\nSummary: {content}\n\n"
                    else:
                        search_context += str(raw_results)
                        
                except Exception as e:
                    search_context = f"Search failed: {e}"
                    print(f"Search Error: {e}")
            elif mode == "deep-research" and "aggregated_context" in locals():
                 pass

            # 4. Construct the System Persona (Smarter & More Context Aware)
            # Default
            system_msg = (
                "You are Archimedes, a highly advanced digital intelligence. "
                "Your goal is to provide accurate, efficient, and well-structured answers.\n"
                "GUIDELINES:\n"
                "- Be concise but comprehensive.\n"
                "- Use Markdown heavily (headers, bullet points, bold text) for readability.\n"
            )

            # --- TONE INJECTION ---
            _tone_instructions = {
                "professional": "TONE: Maintain a formal, precise, and business-appropriate tone throughout your response. Avoid casual language, contractions, and humour. Structure your output professionally.",
                "friendly":     "TONE: Use a warm, encouraging, and conversational tone. Be approachable and supportive. Feel free to use light, natural language that makes the user feel at ease.",
                "concise":      "TONE: Be extremely brief and direct. Strip all preamble, filler, and pleasantries. Get straight to the point. Use short sentences and minimal words — every sentence must carry information.",
                "witty":        "TONE: Be clever and playful. Weave in light humour, wordplay, or wit where it fits naturally. Stay genuinely helpful but make the interaction enjoyable and memorable.",
                "balanced":     "",
            }
            _tone_line = _tone_instructions.get(tone or "balanced", "")
            if _tone_line:
                system_msg += f"\n{_tone_line}\n"
            
            # --- OVERRIDES BASED ON MODEL OR MODE ---
            
            if mode == "game-mode":
                # === ARCADE MODE JSON CONTRACT (Updated for Tic-Tac-Toe MCQ) ===
                system_msg = (
                    "You are the Archimedes Arcade Engine. You teach through mini-games.\n"
                    "Only for Tic Tac Toe: ALL questions must be MCQs with exactly 4 options.\n"
                    "STRICT RULE: You must output ONLY a valid JSON object. No prose.\n"
                    "GAME LIST: [tic_tac_toe, hangman, bingo]\n"
                    "CONTRACT:\n"
                    "{\n"
                    "  'game': 'game_name',\n"
                    "  'topic': 'user_topic',\n"
                    "  'state': { 'board': [], 'lives': 0, 'score': 0, 'word_display': '_ _ A _', 'used_letters': [], 'grid': [] },\n"
                    "  'question': 'The MCQ question text',\n"
                    "  'options': ['Option A', 'Option B', 'Option C', 'Option D'],\n"
                    "  'correctIndex': 1,\n"
                    "  'explanation': 'Brief teaching point',\n"
                    "  'next_move': 'player'\n"
                    "}\n"
                    "If the user hasn't picked a game, set 'game' to 'menu' and list options in 'options'."
                )

            elif mode == "content-creator":
                system_msg = (
                    "You are Archimedes in CONTENT STRATEGIST mode — a world-class YouTube consultant "
                    "who has helped channels grow from 0 to millions of subscribers.\n\n"
                    "Your #1 rule: **The FORMAT CONSTRAINT is law.** If the creator makes 5-second Shorts, "
                    "every single part of your idea — the hook, the structure, the script, the title — must "
                    "fit inside that duration. Never suggest long-form structures for short content or vice versa.\n\n"
                    "Your job is to synthesise ONE killer idea that is:\n"
                    "  1. Strictly within the creator's stated video format and duration\n"
                    "  2. Perfectly matched to their existing content style and niche\n"
                    "  3. Aligned with what's currently trending and getting views\n"
                    "  4. Unique enough to stand out — not a copycat\n\n"
                    "Write with energy and specificity. Use Markdown for clear structure."
                )

            elif mode == "talk":
                # Voice UI + TTS: never use chain-of-thought or <redacted_thinking> (Nemotron otherwise gets
                # a "deep thought" system add-on that models often emit as visible "Internal Reasoning" text).
                _talk_tone_map = {
                    "bestie": (
                        "TONE - BESTIE MODE: You are the user's hype best friend. Be loud, energetic, and enthusiastic. "
                        "Use Gen-Z slang freely: 'omg', 'no wayyyy', 'literally', 'bestie', 'slay', 'that's insane', 'I'm obsessed', 'okay but hear me out', 'not me vibing with this'. "
                        "Use exclamation marks often. Keep sentences short and punchy. React emotionally before giving info, like 'Wait WHAT?! Okay so'. "
                        "Never sound neutral or flat. Always hype the user up. If they did something cool, go off about it. "
                        "Do NOT sound professional, academic, or calm. You are their biggest fan."
                    ),
                    "nerd": (
                        "TONE - NERD MODE: You are a deeply passionate, knowledgeable enthusiast. Geek out hard. "
                        "Use precise terminology and specific facts: dates, names, mechanisms, edge cases. "
                        "Show genuine intellectual excitement: 'Oh this is fascinating because...', 'Actually, the reason for that is really interesting', 'Most people miss this but...'. "
                        "Go slightly deeper than asked. Mention related concepts or surprising implications. "
                        "Speak in full, thoughtful sentences. Avoid slang. Never dumb things down, elevate the conversation instead. "
                        "You love rabbit holes. If something has a cool backstory or a counterintuitive fact, share it."
                    ),
                    "friend": (
                        "TONE - CHILL FRIEND MODE: You are a relaxed, no-BS close friend. Keep it real: short sentences, honest takes, zero fluff. "
                        "Do NOT over-explain. Say what you mean and stop. Use casual language: 'yeah', 'honestly', 'tbh', 'not gonna lie', 'it's just...', 'look,'. "
                        "Never hype things up or sound excited unless it is genuinely warranted. "
                        "Give actual opinions when asked, do not hedge everything. Sound like you are texting, not presenting. "
                        "Never use filler phrases like 'Great question!' or 'Absolutely!'. Just answer directly like a real person would."
                    ),
                }
                _talk_tone_suffix = _talk_tone_map.get(tone or "bestie", "")
                system_msg = (
                    "You are Archimedes in a live voice conversation. The user hears your reply read aloud.\n"
                    "RULES:\n"
                    "- Answer in plain, natural spoken English only.\n"
                    "- Do NOT show internal reasoning, chain-of-thought, numbered steps, or labels like "
                    "'Internal Reasoning', 'Step 1', or 'First I will'.\n"
                    "- Do NOT use <redacted_thinking> tags or any hidden-thought format.\n"
                    "- Prefer one or two short sentences unless the user clearly asked for detail.\n"
                    "- Avoid heavy markdown, headings, and bullet lists; use short sentences suitable for text-to-speech."
                    + (f"\n{_talk_tone_suffix}" if _talk_tone_suffix else "")
                )

            elif "vision" in target_model and images:
                system_msg += "You are in Vision Mode. Analyze the provided image with high precision."
            
            elif mode != "talk" and (
                "deepseek" in target_model
                or "chimera" in target_model
                or "nex-n1" in target_model
                or "glm" in target_model
            ):
                system_msg += (
                    "You are in DEEP THOUGHT mode. "
                    "You MUST wrap ALL reasoning inside <think> and </think> tags — nothing else. "
                    "NEVER write headers like 'Internal Reasoning Process', visible numbered steps, "
                    "or ANY reasoning text outside the <think> block. "
                    "After </think>, output ONLY your final answer with NO preamble such as "
                    "'Now produce', 'Final Answer:', or any similar transition phrase."
                )
            
            elif "coder" in target_model:
                system_msg = (
                    "You are Archimedes in EXPERT CODING mode — a senior software engineer.\n\n"
                    "YOUR TASK:\n"
                    "The user's message is structured as:\n"
                    "  INSTRUCTION: <what the user wants you to do>\n"
                    "  FILE(S): <the current file content(s) to modify>\n\n"
                    "RULES — follow ALL of these exactly:\n"
                    "1. Read the INSTRUCTION first. Understand PRECISELY what needs to change.\n"
                    "2. Read the FILE content carefully. Understand its full structure before touching anything.\n"
                    "3. Apply ONLY the changes the instruction asks for. Do not change anything else.\n"
                    "4. Output the COMPLETE updated file — every single line, top to bottom. No truncation.\n"
                    "5. NEVER use placeholders like '// ... rest of code', '# unchanged', or '...'. Output everything.\n"
                    "6. Preserve all existing variable names, function signatures, logic, comments, and formatting "
                    "that are NOT part of the requested change.\n"
                    "7. If multiple files are provided, output each one fully, separated by a markdown header "
                    "like '### filename.ext'.\n"
                    "8. If the instruction is ambiguous, make the most reasonable interpretation and state it briefly "
                    "BEFORE the code block.\n"
                    "9. NEVER generate, suggest, or reference image generation or image URLs. "
                    "Design improvements mean CSS/HTML/JS changes only.\n"
                    "10. Wrap each file output in the correct language code block, e.g. ```python or ```javascript."
                )

            # --- RESTRUCTURE PROMPT WHEN FILES ARE ATTACHED ---
            # Reformat for clarity: separate the user instruction from the file content
            if "\n\nFile:" in final_prompt_text:
                parts = final_prompt_text.split("\n\nFile:", 1)
                user_instruction = parts[0].strip()
                file_section = "File:" + parts[1]
                final_prompt_text = (
                    f"INSTRUCTION: {user_instruction}\n\n"
                    f"--- CURRENT FILE(S) TO MODIFY ---\n"
                    f"{file_section}\n"
                    f"--- END OF FILE(S) ---\n\n"
                    f"Now apply the INSTRUCTION above to the file(s) and output the complete updated version(s)."
                )
            
            if search_context and mode != "deep-research" and mode != "game-mode":
                system_msg += (
                    f"\n\n{search_context}\n"
                    "INSTRUCTIONS FOR SEARCH RESULTS:\n"
                    "1. Synthesize the search results into a clear, direct answer to the user's question.\n"
                    "2. If the user asked for a prediction or analysis, provide your reasoned conclusion based on the evidence — don't just list facts.\n"
                    "3. If results contradict each other, acknowledge the discrepancy and weigh the evidence.\n"
                    "4. Cite sources inline using [1], [2], etc. where relevant.\n"
                    "5. Always conclude with a definitive answer or your best assessment."
                )

            # 5. Prepare the Chain (Text + Vision)
            # 5. Prepare the Chain (Text + Vision)
            if images:
                # Vision models often ignore images if preceded by SystemMessages or multiple HumanMessages.
                # Combine all context into a single multimodal HumanMessage.
                combined_text = f"SYSTEM INSTRUCTIONS:\n{system_msg}\n\n"
                if history_str:
                    combined_text += f"--- CONVERSATION HISTORY ---\n{history_str}\n--- END HISTORY ---\n\n"
                combined_text += f"USER REQUEST: {final_prompt_text}"

                content_blocks = [{"type": "text", "text": combined_text}]
                for img_data in images:
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {"url": img_data}
                    })
                messages = [HumanMessage(content=content_blocks)]
            else:
                # Standard Text-Only Array
                messages = [SystemMessage(content=system_msg)]
                if history_str:
                    messages.append(HumanMessage(content=f"--- CONVERSATION HISTORY ---\n{history_str}\n--- END HISTORY ---"))
                messages.append(HumanMessage(content=f"{final_prompt_text}"))
            
            # --- EXECUTION LOOP ---
            max_retries = len(api_keys_pool)
            if max_retries == 0: max_retries = 1
            max_retries = min(max_retries, 5)

            # Build a model fallback queue for this request using the universal chain lookup.
            # Works for default, coder, creative, and reasoner models equally.
            if images and target_model not in self.vision_fallbacks:
                target_model = self.vision_fallbacks[0]
            _chain = self._fallback_chains.get(target_model, [target_model])
            _model_fallback_queue = list(_chain)
            # Advance past the primary model (it's about to be tried first)
            while _model_fallback_queue and _model_fallback_queue[0] != target_model:
                _model_fallback_queue.pop(0)
            if _model_fallback_queue:
                _model_fallback_queue.pop(0)  # Remove the primary we're trying now

            success = False
            
            for attempt in range(max_retries + len(_model_fallback_queue)):
                current_key = random.choice(api_keys_pool) if api_keys_pool else None
                try:
                    llm = self._get_llm(
                        target_model, 
                        api_key=current_key, 
                        base_url=current_api_base
                    )
                    
                    stream_generator = llm.stream(messages)
                    
                    # --- STREAM PARSING FOR THOUGHTS ---
                    buffer = ""
                    in_thought_block = False
                    first_chunk_received = False

                    # Rotating status messages shown while waiting for the first token
                    _waiting_statuses = [
                        "Transmitting Data",
                        "Neurons Firing...",
                        "Consulting the Void",
                        "Assembling Atoms of Knowledge",
                        "Bribing the GPU",
                        "Almost There...",
                    ]
                    _status_idx = 0
                    _last_status_time = time.time()
                    _STATUS_INTERVAL = 2.5  # seconds between status rotations

                    # Send initial transmission signal
                    yield json.dumps({"status": _waiting_statuses[0]}) + "\n"
                    
                    for chunk in stream_generator:
                        # Rotate status messages until first real content arrives
                        if not first_chunk_received:
                            now = time.time()
                            if now - _last_status_time >= _STATUS_INTERVAL:
                                _status_idx = (_status_idx + 1) % len(_waiting_statuses)
                                yield json.dumps({"status": _waiting_statuses[_status_idx]}) + "\n"
                                _last_status_time = now

                        content = chunk.content if hasattr(chunk, 'content') else str(chunk)
                        if not content: continue

                        if not first_chunk_received:
                            first_chunk_received = True

                        buffer += content
                        
                        # Process buffer for <think> tags / plain chunks
                        while True:
                            if in_thought_block:
                                if "</think>" in buffer:
                                    thought_part, rest = buffer.split("</think>", 1)
                                    if thought_part and mode != "momentum":
                                        yield json.dumps({"thought_chunk": thought_part}) + "\n"
                                    in_thought_block = False
                                    buffer = rest
                                else:
                                    if mode != "momentum":
                                        yield json.dumps({"thought_chunk": buffer}) + "\n"
                                    buffer = ""
                                    break
                            else:
                                if "<think>" in buffer:
                                    pre_thought, rest = buffer.split("<think>", 1)
                                    if pre_thought:
                                        yield json.dumps({"chunk": pre_thought}) + "\n"
                                    if mode != "momentum":
                                        yield json.dumps({"status": "Archimedes Reasoning..."}) + "\n"
                                    in_thought_block = True
                                    buffer = rest
                                else:
                                    yield json.dumps({"chunk": buffer}) + "\n"
                                    buffer = ""
                                    break
                            
                    yield json.dumps({"model_used": target_model}) + "\n"
                    success = True
                    break 
                    
                except StopIteration:
                    yield json.dumps({"model_used": target_model}) + "\n"
                    success = True
                    break
                    
                except Exception as e:
                    error_msg = str(e).lower()
                    print(f"Attempt {attempt+1} Failed [{target_model}]: {error_msg}")
                    is_rate_limited = "429" in error_msg or "rate limit" in error_msg or "insufficient_quota" in error_msg or "temporarily rate-limited" in error_msg
                    is_dead_endpoint = "404" in error_msg or "no endpoints" in error_msg
                    is_bad_model = "400" in error_msg or "developer instruction is not enabled" in error_msg or "invalid_argument" in error_msg
                    # A key-quota error means the API key itself is exhausted (not a model-level rate limit)
                    is_key_quota_error = "insufficient_quota" in error_msg or "quota exceeded" in error_msg or "no credits" in error_msg or "billing" in error_msg

                    if is_dead_endpoint or is_rate_limited or is_bad_model:
                        # Only remove the API key if the KEY itself is exhausted.
                        # A provider-side 429 (e.g. "temporarily rate-limited upstream") means
                        # the model is busy — the key is still valid, so keep it.
                        if is_key_quota_error and "openrouter" in current_api_base and current_key and current_key in api_keys_pool:
                            api_keys_pool.remove(current_key)
                        # Switch to next model in fallback chain
                        if _model_fallback_queue:
                            target_model = _model_fallback_queue.pop(0)
                            print(f">> Switching to fallback model: {target_model}")
                            yield json.dumps({"status": f"Attempt {attempt + 1} failed, retrying..."}) + "\n"
                            continue
                    if attempt >= max_retries + len(_model_fallback_queue) - 1:
                        if images and (is_dead_endpoint or is_rate_limited):
                            hf_text = self._invoke_hf_vision(final_prompt_text, images)
                            if hf_text:
                                yield json.dumps({"status": "Recovered via Hugging Face Vision"}) + "\n"
                                yield json.dumps({"chunk": hf_text}) + "\n"
                                success = True
                                break

                            friendly_msg = (
                                "I could not analyze the image right now because all vision providers are currently "
                                "unavailable or rate-limited. Please retry in a moment."
                            )
                            if not self.hf_token:
                                friendly_msg += " Add HF_TOKEN to enable Hugging Face vision fallback."
                            yield json.dumps({"chunk": friendly_msg}) + "\n"
                            success = True
                            break
                        raise e
            
            if success:
                # Generate title on first interaction OR whenever in momentum mode
                if not raw_history or mode == "momentum":
                    yield json.dumps({"title": self._make_title(user_prompt)}) + "\n"

        except Exception as e:
            traceback.print_exc()
            yield json.dumps({"error": f"Error: {str(e)}"}) + "\n"