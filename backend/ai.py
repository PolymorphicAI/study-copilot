"""Everything that talks to Google Gemini."""

from google import genai
from google.genai import errors, types

# Text models in the order to try them. Flash-Lite comes first because it writes a
# deck in a few seconds; the others are slower and used if it fails. The "latest"
# aliases follow Google's current release, so they survive model retirements.
PREFERRED_MODELS = [
    "models/gemini-flash-lite-latest",
    "models/gemini-flash-latest",
    "models/gemini-pro-latest",
]

# The SDK defaults to "v1", which does not offer the "latest" aliases.
HTTP_OPTIONS = types.HttpOptions(api_version="v1beta", timeout=45_000)


def usable_models(available_models):
    """Return the preferred models that are available. Never guesses: many can't write text."""
    return [m for m in PREFERRED_MODELS if m in available_models]


def connect(api_key):
    """Return (client, models to try), or (None, []) if there is no usable key or model."""
    if not api_key:
        print("⚠️  GOOGLE_API_KEY not found: using placeholder cards.")
        print("   Get a key from https://aistudio.google.com/ and add it to backend/.env")
        return None, []

    client = genai.Client(api_key=api_key, http_options=HTTP_OPTIONS)
    try:
        models = usable_models([m.name for m in client.models.list()])
    except errors.APIError as e:
        if e.code in (400, 401, 403):
            print(f"❌ Google rejected the API key: {e}")
            return None, []
        print(f"⚠️  Could not list models: {e}")
        models = PREFERRED_MODELS
    except Exception as e:
        # Probably a network problem. Stay online: later requests may succeed,
        # and report a clear error if they don't.
        print(f"⚠️  Could not list models: {e}")
        models = PREFERRED_MODELS

    if not models:
        print("❌ None of the supported Gemini models are available to this key.")
        return None, []
    print(f"✅ Using Gemini models: {', '.join(models)}")
    return client, models


async def generate_json(client, models, prompt: str) -> str:
    """Return JSON text from the first model that answers, without blocking other requests."""
    for model in models:
        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            if not response.text:
                raise ValueError("Gemini returned no text")
            print(f"✅ {model} answered")
            return response.text
        except Exception as e:
            # Models can be overloaded or out of quota independently of each other.
            print(f"⚠️  {model} failed: {e!r}")
    raise RuntimeError("every Gemini model failed")
