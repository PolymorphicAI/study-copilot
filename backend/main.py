"""
Study Copilot - AI-Powered Learning Platform
Main FastAPI Backend - Gemini Version with Model Detection
"""

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator
from typing import Annotated, List, Literal, Optional
import google.generativeai as genai
import os
from datetime import datetime
import json
import uuid

import bootstrap
import web

bootstrap.init()

# Text models to use, best first. The "latest" aliases follow Google's current
# release, so they keep working when a specific version is retired.
PREFERRED_MODELS = [
    'models/gemini-flash-latest',
    'models/gemini-flash-lite-latest',
    'models/gemini-pro-latest',
]

def pick_model(available_models):
    """Return the best usable model, or None. Never guesses: many models can't write text."""
    return next((m for m in PREFERRED_MODELS if m in available_models), None)

# Check for API Key at startup
api_key = os.environ.get("GOOGLE_API_KEY")
if not api_key:
    print("\n" + "="*70)
    print("⚠️  WARNING: GOOGLE_API_KEY not found!")
    print("="*70)
    print("\nTo enable Gemini AI features:")
    print("1. Get your API key from: https://makersuite.google.com/app/apikey")
    print("2. Set it in your terminal:")
    print("   export GOOGLE_API_KEY='your-key-here'")
    print("3. Restart this script")
    print("\nRunning in OFFLINE MODE with fallback cards.")
    print("="*70 + "\n")
    OFFLINE_MODE = True
    MODEL_NAME = None
else:
    print("\n✅ GOOGLE_API_KEY found! Configuring Gemini AI...")
    try:
        genai.configure(api_key=api_key)
        print("✅ Gemini API configured successfully!")
        
        # List available models and find the best one
        print("\n📋 Checking available models...")
        available_models = []
        try:
            models = genai.list_models()
            for model in models:
                # Print available models
                if 'generateContent' in model.supported_generation_methods:
                    available_models.append(model.name)
                    print(f"   ✓ {model.name}")
            
            MODEL_NAME = pick_model(available_models)
            if MODEL_NAME:
                print(f"\n✅ Selected model: {MODEL_NAME}")
                OFFLINE_MODE = False
            else:
                print("\n❌ No compatible models found!")
                OFFLINE_MODE = True
                MODEL_NAME = None
        
        except Exception as e:
            print(f"⚠️  Could not list models: {e}")
            print("Trying the preferred model directly...")
            try:
                test_model = genai.GenerativeModel(PREFERRED_MODELS[0].replace('models/', ''))
                test_model.generate_content("test")
                MODEL_NAME = PREFERRED_MODELS[0]
                OFFLINE_MODE = False
                print(f"✅ Using fallback model: {MODEL_NAME}")
            except:
                OFFLINE_MODE = True
                MODEL_NAME = None
            
    except Exception as e:
        print(f"⚠️  Error configuring Gemini: {e}")
        print("Running in OFFLINE MODE with fallback cards.")
        OFFLINE_MODE = True
        MODEL_NAME = None

app = FastAPI(title="Study Copilot API", version="1.0.0")

web.setup(app)

# ============= DATA MODELS =============

MAX_PDF_BYTES = 20 * 1024 * 1024

Difficulty = Literal["beginner", "intermediate", "advanced"]
CardCount = Annotated[int, Field(ge=3, le=10)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200_000)]
CardText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class QuizOption(BaseModel):
    option: CardText
    text: CardText
    correct: bool

class StudyCard(BaseModel):
    """A card as returned by the AI; IDs and timestamps are added afterwards"""
    type: Literal["concept", "code", "quiz", "takeaway", "challenge"]
    title: CardText
    content: CardText
    code_example: Optional[str] = None
    quiz_options: Optional[List[QuizOption]] = None

    @model_validator(mode="after")
    def check_quiz(self):
        if self.type == "quiz":
            options = self.quiz_options or []
            letters = {o.option for o in options}
            if len(options) < 2 or len(letters) != len(options) or sum(o.correct for o in options) != 1:
                raise ValueError("a quiz needs distinct options and exactly one correct answer")
        return self

class GenerateCardsRequest(BaseModel):
    topic: ShortText
    difficulty: Difficulty = "beginner"
    num_cards: CardCount = 5

class QuizAnswerRequest(BaseModel):
    card_id: str
    selected_answer: str

class UploadNotesRequest(BaseModel):
    text_content: LongText
    title: ShortText

# ============= IN-MEMORY STORAGE =============

study_sessions = {}
user_progress = {
    "cards_viewed": set(),
    "quizzes_correct": 0,
    "quizzes_attempted": 0,
    "bookmarks": [],
    "study_streak": 0
}

# ============= HELPER FUNCTIONS =============

def add_card_metadata(cards: List[dict]) -> List[dict]:
    """Give each card a unique, URL-safe ID and a timestamp"""
    for card in cards:
        card['id'] = uuid.uuid4().hex
        card['timestamp'] = datetime.now().isoformat()
    return cards

def save_session(prefix: str, topic: str, difficulty: str, cards: List[dict]) -> str:
    """Store a generated deck and return its session ID"""
    session_id = f"{prefix}_{uuid.uuid4().hex}"
    study_sessions[session_id] = {
        "session_id": session_id,
        "topic": topic,
        "difficulty": difficulty,
        "cards": cards,
        "created_at": datetime.now().isoformat(),
        "offline_mode": OFFLINE_MODE
    }
    return session_id

def find_card(card_id: str) -> dict:
    """Look up a card across all sessions, or raise a 404"""
    for session in study_sessions.values():
        for card in session['cards']:
            if card['id'] == card_id:
                return card
    raise HTTPException(status_code=404, detail="Card not found")

def parse_cards(response_text: str) -> List[dict]:
    """Extract the JSON array from an AI response, keeping only valid cards"""
    start, end = response_text.find("["), response_text.rfind("]")
    raw_cards = json.loads(response_text[start:end + 1])
    
    cards = []
    for raw in raw_cards:
        try:
            cards.append(StudyCard.model_validate(raw).model_dump(exclude_none=True))
        except ValidationError as e:
            print(f"⚠️  Skipping invalid card: {e}")
    if not cards:
        raise ValueError("no valid cards in the response")
    return cards

def ask_gemini(prompt: str) -> List[dict]:
    """Send a prompt to Gemini and return validated cards, or raise a 502"""
    try:
        print(f"🤖 Generating cards with {MODEL_NAME}...")
        model = genai.GenerativeModel(MODEL_NAME.replace('models/', ''))
        response_text = model.generate_content(prompt).text
    except Exception as e:
        print(f"❌ Gemini request failed: {e}")
        raise HTTPException(
            status_code=502,
            detail="The AI request failed. Check your API key, quota and connection (details are in the server log)."
        )
    
    try:
        cards = parse_cards(response_text)
    except (ValueError, TypeError) as e:
        print(f"❌ Could not read the AI response: {e}")
        raise HTTPException(status_code=502, detail="The AI returned cards in an unusable format. Please try again.")
    
    print(f"✅ Generated {len(cards)} cards")
    return add_card_metadata(cards)

def generate_cards_with_ai(topic: str, difficulty: str, num_cards: int) -> List[dict]:
    """
    Use Gemini to generate study cards based on topic
    """
    
    if OFFLINE_MODE or not MODEL_NAME:
        print(f"📖 OFFLINE MODE: Using fallback cards for '{topic}'")
        return get_fallback_cards(topic)
    
    prompt = f"""Generate exactly {num_cards} study cards for the topic: "{topic}" at {difficulty} level.

Create a mix of different card types:
1. Concept explanation cards (explain key ideas simply)
2. Code example cards (working code snippets with explanations)
3. Quiz cards (multiple choice with 4 options)
4. Key takeaway cards (summarize important points)
5. Practice challenge cards (hands-on exercises)

Return ONLY a JSON array with this exact structure (NO markdown, NO code blocks):
[
  {{
    "type": "concept",
    "title": "What is [Topic]?",
    "content": "Clear explanation here..."
  }},
  {{
    "type": "code",
    "title": "Simple Example",
    "content": "Explanation of what the code does",
    "code_example": "# Python code here\\nprint('hello')"
  }},
  {{
    "type": "quiz",
    "title": "Test Your Knowledge",
    "content": "What is the main purpose of [concept]?",
    "quiz_options": [
      {{"option": "A", "text": "Answer 1", "correct": false}},
      {{"option": "B", "text": "Answer 2", "correct": true}},
      {{"option": "C", "text": "Answer 3", "correct": false}},
      {{"option": "D", "text": "Answer 4", "correct": false}}
    ]
  }},
  {{
    "type": "takeaway",
    "title": "Key Points",
    "content": "1. Point one\\n2. Point two\\n3. Point three"
  }},
  {{
    "type": "challenge",
    "title": "Build This!",
    "content": "Description of hands-on challenge"
  }}
]

Make it engaging, practical, and easy to understand. Use real examples. Return ONLY valid JSON."""

    return ask_gemini(prompt)

def get_fallback_cards(topic: str) -> List[dict]:
    """Placeholder cards for offline mode (no working API key)"""
    return add_card_metadata([
        {
            "type": "concept",
            "title": f"Introduction to {topic}",
            "content": f"Welcome to {topic}! This is a placeholder card shown because the Gemini AI is currently unavailable. To see real AI-generated content, ensure your GOOGLE_API_KEY is properly set and your API has access to Gemini models."
        },
        {
            "type": "code",
            "title": "Sample Code",
            "content": "Here's an example of how to work with this topic",
            "code_example": f"# Example code for {topic}\nprint('Learning {topic}!')\n# Replace with real content when AI is available"
        },
        {
            "type": "quiz",
            "title": "Quick Quiz",
            "content": f"What is {topic}?",
            "quiz_options": [
                {"option": "A", "text": "Definition or concept 1", "correct": False},
                {"option": "B", "text": "The correct definition", "correct": True},
                {"option": "C", "text": "Alternative definition", "correct": False},
                {"option": "D", "text": "Another alternative", "correct": False}
            ]
        },
        {
            "type": "takeaway",
            "title": "Key Points",
            "content": f"Remember these key points about {topic}:\n1. First important concept\n2. Second important concept\n3. Third important concept"
        },
        {
            "type": "challenge",
            "title": "Practice Challenge",
            "content": f"Try to apply {topic} in a real-world scenario. Think about how you can use these concepts today!"
        }
    ])

def process_pdf_text(file_content: bytes) -> str:
    """Extract text from PDF (using PyPDF2)"""
    import PyPDF2
    import io
    
    try:
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_content))
        text = "".join(page.extract_text() for page in pdf_reader.pages)
    except Exception as e:
        print(f"❌ Could not read PDF: {e}")
        raise HTTPException(status_code=400, detail="This PDF could not be read. It may be damaged or password-protected.")
    
    if not text.strip():
        raise HTTPException(status_code=422, detail="No text found in this PDF. Scanned or image-only PDFs are not supported.")
    return text

def generate_cards_from_notes(notes_text: str, title: str, difficulty: str, num_cards: int) -> List[dict]:
    """Generate study cards from user's notes using Gemini"""
    
    if OFFLINE_MODE or not MODEL_NAME:
        print(f"📖 OFFLINE MODE: Using fallback cards for notes")
        return get_fallback_cards(title)
    
    prompt = f"""You are a study assistant. I have these notes titled "{title}":

{notes_text[:3000]}  

Generate exactly {num_cards} engaging study cards at {difficulty} level from this content. Mix different types:
- Concept explanations for key ideas
- Code examples if there's any code
- Quiz questions to test understanding
- Key takeaways summarizing main points
- Practice challenges

Return ONLY valid JSON (NO markdown formatting), matching this structure:
[
  {{"type": "concept", "title": "...", "content": "..."}},
  {{"type": "code", "title": "...", "content": "...", "code_example": "..."}},
  {{"type": "quiz", "title": "...", "content": "Question?", "quiz_options": [
    {{"option": "A", "text": "...", "correct": false}},
    {{"option": "B", "text": "...", "correct": true}},
    {{"option": "C", "text": "...", "correct": false}},
    {{"option": "D", "text": "...", "correct": false}}
  ]}},
  {{"type": "takeaway", "title": "...", "content": "..."}},
  {{"type": "challenge", "title": "...", "content": "..."}}
]"""

    return ask_gemini(prompt)

# ============= API ENDPOINTS =============

@app.get("/")
async def root():
    """Health check"""
    mode = "OFFLINE SANDBOX" if OFFLINE_MODE else "CONNECTED TO GEMINI"
    return {
        "status": "running",
        "app": "Study Copilot API",
        "version": "1.0.0",
        "ai_provider": "Google Gemini",
        "mode": mode,
        "model": MODEL_NAME,
        "offline_mode": OFFLINE_MODE,
        "message": "To unlock dynamic real-time AI study cards, please set your GOOGLE_API_KEY and ensure your API has access to Gemini models." if OFFLINE_MODE else "✅ Connected to Gemini AI!"
    }

@app.post("/api/generate-cards")
async def generate_cards(request: GenerateCardsRequest):
    """
    Generate study cards for a topic using Gemini
    """
    cards = generate_cards_with_ai(
        topic=request.topic,
        difficulty=request.difficulty,
        num_cards=request.num_cards
    )
    session_id = save_session("session", request.topic, request.difficulty, cards)
    
    return {
        "success": True,
        "session_id": session_id,
        "cards": cards,
        "total_cards": len(cards),
        "offline_mode": OFFLINE_MODE,
        "message": "⚠️ Offline mode - using placeholder cards" if OFFLINE_MODE else "✅ Generated by Gemini AI"
    }

@app.post("/api/upload-pdf")
async def upload_pdf(
    file: UploadFile = File(...),
    difficulty: Annotated[Difficulty, Form()] = "beginner",
    num_cards: Annotated[CardCount, Form()] = 5
):
    """
    Upload a PDF and generate study cards from it
    """
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    content = await file.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF is too large (20 MB maximum)")
    
    text = process_pdf_text(content)
    print(f"✅ Extracted {len(text)} characters from PDF")
    
    cards = generate_cards_from_notes(text, file.filename, difficulty, num_cards)
    session_id = save_session("pdf_session", file.filename, difficulty, cards)
    
    return {
        "success": True,
        "session_id": session_id,
        "cards": cards,
        "source_file": file.filename,
        "offline_mode": OFFLINE_MODE
    }

@app.post("/api/upload-notes")
async def upload_notes(
    request: UploadNotesRequest,
    difficulty: Difficulty = "beginner",
    num_cards: CardCount = 5
):
    """
    Generate cards from pasted text notes
    """
    cards = generate_cards_from_notes(request.text_content, request.title, difficulty, num_cards)
    session_id = save_session("notes_session", request.title, difficulty, cards)
    
    return {
        "success": True,
        "session_id": session_id,
        "cards": cards,
        "offline_mode": OFFLINE_MODE
    }

@app.post("/api/check-answer")
async def check_answer(request: QuizAnswerRequest):
    """
    Check if a quiz answer is correct
    """
    card = find_card(request.card_id)
    if card['type'] != 'quiz':
        raise HTTPException(status_code=400, detail="Not a quiz card")
    
    # Check if answer is correct
    correct_option = None
    for option in card['quiz_options']:
        if option['correct']:
            correct_option = option
            break
    
    is_correct = correct_option['option'] == request.selected_answer
    
    # Update progress
    user_progress['quizzes_attempted'] += 1
    if is_correct:
        user_progress['quizzes_correct'] += 1
    
    return {
        "correct": is_correct,
        "correct_answer": correct_option['option'],
        "explanation": f"The correct answer is {correct_option['option']}: {correct_option['text']}"
    }

@app.post("/api/bookmark/{card_id}")
async def bookmark_card(card_id: str):
    """Toggle a card's bookmark"""
    find_card(card_id)
    bookmarks = user_progress['bookmarks']
    bookmarked = card_id not in bookmarks
    if bookmarked:
        bookmarks.append(card_id)
    else:
        bookmarks.remove(card_id)
    
    return {
        "success": True,
        "bookmarked": bookmarked,
        "total_bookmarks": len(bookmarks)
    }

@app.post("/api/view/{card_id}")
async def view_card(card_id: str):
    """Record that a card was viewed (each card counts once)"""
    find_card(card_id)
    user_progress['cards_viewed'].add(card_id)
    
    return {
        "success": True,
        "cards_viewed": len(user_progress['cards_viewed'])
    }

@app.get("/api/progress")
async def get_progress():
    """Get user's study progress"""
    accuracy = 0
    if user_progress['quizzes_attempted'] > 0:
        accuracy = (user_progress['quizzes_correct'] / user_progress['quizzes_attempted']) * 100
    
    bookmarks = [find_card(card_id) for card_id in user_progress['bookmarks']]
    
    return {
        "cards_viewed": len(user_progress['cards_viewed']),
        "quizzes_attempted": user_progress['quizzes_attempted'],
        "quizzes_correct": user_progress['quizzes_correct'],
        "accuracy": round(accuracy, 1),
        "study_streak": user_progress['study_streak'],
        "bookmarks": [
            {"id": card['id'], "title": card['title'], "type": card['type']}
            for card in bookmarks
        ]
    }

@app.get("/api/sessions")
async def get_sessions():
    """Get all study sessions"""
    return {
        "sessions": [
            {
                "session_id": sid,
                "topic": session['topic'],
                "difficulty": session['difficulty'],
                "num_cards": len(session['cards']),
                "created_at": session['created_at'],
                "offline_mode": session.get('offline_mode', False)
            }
            for sid, session in study_sessions.items()
        ]
    }

@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """Get specific study session"""
    if session_id not in study_sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return study_sessions[session_id]

if __name__ == "__main__":
    import uvicorn
    
    print("\n" + "="*70)
    print("🎓 Study Copilot Backend Starting...")
    print("="*70)
    print(f"Mode: {'🔴 OFFLINE SANDBOX' if OFFLINE_MODE else '🟢 CONNECTED TO GEMINI'}")
    if MODEL_NAME:
        print(f"Model: {MODEL_NAME}")
    print("Open the app: http://localhost:8000/app")
    print(f"API Docs: http://localhost:8000/docs")
    print("="*70 + "\n")
    
    uvicorn.run(app, host=web.HOST, port=8000)