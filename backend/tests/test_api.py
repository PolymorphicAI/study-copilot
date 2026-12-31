"""API contract tests. They run without an API key, so no AI provider is called."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import PyPDF2
import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
# An empty value stops backend/.env from supplying a real key.
os.environ["GOOGLE_API_KEY"] = ""

import bootstrap  # noqa: E402
import main  # noqa: E402
import web  # noqa: E402

client = TestClient(main.app, base_url="http://localhost")

CONCEPT = {"type": "concept", "title": "T", "content": "C"}


@pytest.fixture(autouse=True)
def reset_state():
    main.study_sessions.clear()
    main.user_progress.update(
        cards_viewed=set(), quizzes_correct=0, quizzes_attempted=0, bookmarks=[]
    )


@pytest.fixture
def fake_ai(monkeypatch):
    """Pretend a key is set. Assign .reply (text or an exception); read .prompts."""

    class FakeAI:
        reply = json.dumps([CONCEPT])
        prompts = []

        def __init__(self, name):
            pass

        def generate_content(self, prompt):
            FakeAI.prompts.append(prompt)
            if isinstance(FakeAI.reply, Exception):
                raise FakeAI.reply
            return type("Response", (), {"text": FakeAI.reply})

    monkeypatch.setattr(main, "OFFLINE_MODE", False)
    monkeypatch.setattr(main, "MODEL_NAME", "models/fake")
    monkeypatch.setattr(main.genai, "GenerativeModel", FakeAI)
    return FakeAI


def post_pdf(content, name="doc.pdf", **data):
    return client.post(
        "/api/upload-pdf", files={"file": (name, content, "application/pdf")}, data=data
    )


def blank_pdf():
    writer = PyPDF2.PdfWriter()
    writer.add_blank_page(200, 200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def generate(topic="Python"):
    res = client.post(
        "/api/generate-cards", json={"topic": topic, "difficulty": "advanced"}
    )
    assert res.status_code == 200
    return res.json()


def quiz_in(deck):
    return next(c for c in deck["cards"] if c["type"] == "quiz")


def test_quiz_options_have_letter_text_and_correct_flag():
    options = quiz_in(generate())["quiz_options"]
    assert [o["option"] for o in options] == ["A", "B", "C", "D"]
    assert all(isinstance(o["text"], str) for o in options)
    assert sum(o["correct"] for o in options) == 1


def test_answers_are_checked_by_letter_and_counted():
    card_id = quiz_in(generate())["id"]

    def answer(letter):
        return client.post(
            "/api/check-answer", json={"card_id": card_id, "selected_answer": letter}
        ).json()

    assert answer("B")["correct"] is True
    wrong = answer("A")
    assert wrong["correct"] is False
    assert wrong["correct_answer"] == "B"
    progress = client.get("/api/progress").json()
    assert (progress["quizzes_correct"], progress["quizzes_attempted"]) == (1, 2)


def test_bookmark_toggles_and_progress_lists_the_card():
    card = generate()["cards"][0]
    url = f"/api/bookmark/{card['id']}"
    assert client.post(url).json()["bookmarked"] is True
    assert client.get("/api/progress").json()["bookmarks"] == [
        {"id": card["id"], "title": card["title"], "type": card["type"]}
    ]
    assert client.post(url).json()["bookmarked"] is False
    assert client.get("/api/progress").json()["bookmarks"] == []


def test_each_card_view_counts_once():
    first, second = generate()["cards"][:2]
    for card in (first, first, second):
        assert client.post(f"/api/view/{card['id']}").status_code == 200
    assert client.get("/api/progress").json()["cards_viewed"] == 2


@pytest.mark.parametrize("action", ["view", "bookmark"])
def test_unknown_card_is_404(action):
    assert client.post(f"/api/{action}/nope").status_code == 404


def test_card_ids_are_unique_and_work_in_urls():
    cards = generate("C/C++ basics")["cards"] + generate("C/C++ basics")["cards"]
    assert len({c["id"] for c in cards}) == len(cards)
    assert client.post(f"/api/bookmark/{cards[0]['id']}").status_code == 200


def test_every_source_appears_in_session_history(monkeypatch):
    monkeypatch.setattr(main, "process_pdf_text", lambda content: "text")

    ids = {
        generate("Topic")["session_id"]: ("Topic", "advanced"),
        client.post(
            "/api/upload-notes?difficulty=intermediate&num_cards=3",
            json={"text_content": "text", "title": "Notes"},
        ).json()["session_id"]: ("Notes", "intermediate"),
        post_pdf(b"x", "doc.PDF", difficulty="advanced", num_cards="3").json()[
            "session_id"
        ]: ("doc.PDF", "advanced"),
    }
    listed = client.get("/api/sessions").json()["sessions"]
    assert {s["session_id"]: (s["topic"], s["difficulty"]) for s in listed} == ids

    for session_id, (topic, _) in ids.items():
        session = client.get(f"/api/session/{session_id}").json()
        assert (session["session_id"], session["topic"]) == (session_id, topic)


def test_upload_settings_reach_the_ai_prompt(fake_ai):
    fake_ai.prompts.clear()
    res = client.post(
        "/api/upload-notes?difficulty=advanced&num_cards=7",
        json={"text_content": "text", "title": "Notes"},
    )
    assert res.json()["cards"][0]["title"] == "T"
    assert "exactly 7" in fake_ai.prompts[0]
    assert "advanced level" in fake_ai.prompts[0]
    assert '"quiz_options"' in fake_ai.prompts[0]


@pytest.mark.parametrize(
    "reply",
    [RuntimeError("secret detail"), "Sorry, I can't.", "[]", '["text"]', '[{"type": "quiz"}]'],
)
def test_ai_failure_is_an_error_not_a_placeholder_deck(fake_ai, reply):
    fake_ai.reply = reply
    responses = [
        client.post("/api/generate-cards", json={"topic": "Python"}),
        client.post("/api/upload-notes", json={"text_content": "text", "title": "N"}),
    ]
    for res in responses:
        assert res.status_code == 502
        assert "secret detail" not in res.json()["detail"]
    assert client.get("/api/sessions").json()["sessions"] == []


def test_invalid_ai_cards_are_dropped(fake_ai):
    def quiz(*correct):
        options = [
            {"option": letter, "text": letter, "correct": c} for letter, c in zip("ABCD", correct)
        ]
        return {"type": "quiz", "title": "Q", "content": "?", "quiz_options": options}

    fake_ai.reply = "Here you go:\n```json\n" + json.dumps(
        [
            CONCEPT,
            quiz(True, False),
            quiz(False, False),
            quiz(True, True),
            {**CONCEPT, "type": '"><script>'},
            {"type": "concept", "title": "no content"},
        ]
    ) + "\n```"
    assert [c["type"] for c in generate()["cards"]] == ["concept", "quiz"]


def test_model_choice_never_falls_back_to_a_non_text_model():
    speech = "models/gemini-2.5-flash-preview-tts"
    assert main.pick_model([speech, "models/gemini-flash-latest"]) == "models/gemini-flash-latest"
    assert main.pick_model([speech]) is None


def test_missing_key_is_reported_as_offline_mode():
    assert generate()["offline_mode"] is True


@pytest.mark.parametrize(
    "body",
    [
        {"topic": "   "},
        {"topic": "x" * 201},
        {"topic": "ok", "num_cards": 2},
        {"topic": "ok", "num_cards": 11},
        {"topic": "ok", "difficulty": "expert"},
    ],
)
def test_bad_topic_requests_are_rejected(body):
    assert client.post("/api/generate-cards", json=body).status_code == 422


def test_bad_uploads_are_rejected(monkeypatch):
    notes = {"text_content": "text", "title": "N"}
    assert client.post("/api/upload-notes?num_cards=99", json=notes).status_code == 422
    assert client.post("/api/upload-notes", json={**notes, "text_content": " "}).status_code == 422
    assert post_pdf(b"x", num_cards="99").status_code == 422
    assert post_pdf(b"x", difficulty="expert").status_code == 422
    assert post_pdf(b"x", "notes.txt").status_code == 400
    assert post_pdf(b"not a pdf").status_code == 400
    no_text = post_pdf(blank_pdf())
    assert no_text.status_code == 422
    assert "No text found" in no_text.json()["detail"]
    monkeypatch.setattr(main, "MAX_PDF_BYTES", 10)
    assert post_pdf(b"x" * 11).status_code == 413


def test_page_is_served_and_other_sites_are_refused():
    page = client.get("/app")
    assert page.status_code == 200
    assert "<title>" in page.text

    def bookmark(origin):
        return client.post("/api/bookmark/nope", headers={"Origin": origin}).status_code

    assert bookmark("http://localhost") == 404  # allowed through; the card is unknown
    assert bookmark("https://evil.example") == 403
    assert bookmark("null") == 403

    cross_site = client.get("/api/sessions", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in cross_site.headers
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert web.HOST == "127.0.0.1"


def test_env_file_is_loaded_without_overriding_real_variables(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("SC_TEST_NEW=from_file\nSC_TEST_SET=from_file\n")
    monkeypatch.setattr(bootstrap, "__file__", str(tmp_path / "bootstrap.py"))
    monkeypatch.setenv("SC_TEST_SET", "from_shell")
    # Register the variable with monkeypatch so it is removed afterwards.
    monkeypatch.setenv("SC_TEST_NEW", "")
    monkeypatch.delenv("SC_TEST_NEW")
    bootstrap.init()
    assert os.environ["SC_TEST_NEW"] == "from_file"
    assert os.environ["SC_TEST_SET"] == "from_shell"


@pytest.mark.parametrize("module", ["main", "main_grok", "main_huggingface"])
def test_backend_starts_when_output_is_not_utf8(module):
    keys = ("GOOGLE_API_KEY", "XAI_API_KEY", "GROK_API_KEY", "HUGGINGFACE_API_KEY", "HF_TOKEN")
    env = {**os.environ, **dict.fromkeys(keys, ""), "PYTHONIOENCODING": "cp1252"}
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"], cwd=BACKEND, env=env, capture_output=True
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
