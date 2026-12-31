# Study Copilot Setup & Installation Guide 🛠️

Follow this step-by-step guide to set up the Study Copilot platform on your local machine.

---

## 📌 Prerequisites

Before starting, ensure you have the following installed:
- **Python**: Version 3.11 or higher.
- **Web Browser**: Any modern web browser (Google Chrome, Firefox, Microsoft Edge, Safari).

---

## 🔑 Step 1: Get a Google Gemini API Key

1. Go to the [Google AI Studio (formerly Makersuite)](https://aistudio.google.com/).
2. Log in using your Google account.
3. Click **Create API Key**.
4. Copy the generated API key (it will begin with `AIzaSy`).

---

## 💻 Step 2: Backend Setup

### 1. Open the terminal
Open your terminal (Command Prompt/PowerShell on Windows, Terminal on macOS/Linux) and navigate to the project directory:
```bash
# Navigate to the Study Copilot folder
cd "path/to/Study Copilot"
```

### 2. Create a Python Virtual Environment
Creating a virtual environment isolates dependencies for this project:
- **Windows**:
  ```powershell
  python -m venv venv
  venv\Scripts\activate
  ```
- **macOS / Linux**:
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

### 3. Install Dependencies
Run the command below to install FastAPI, pypdf, Gemini integrations, and related packages:
```bash
pip install -r backend/requirements.txt
```

### 4. Configure Environment Variables
1. Go to the `backend/` directory.
2. Duplicate or rename `.env.example` to `.env`.
3. Open `.env` in a text editor and add your Gemini API Key:
   ```env
   GOOGLE_API_KEY=AIzaSyYourActualKeyGoesHere
   PORT=8000
   ```

---

## 🚀 Step 3: Run the Application

### 1. Start the FastAPI Server
With your virtual environment active, run:
```bash
# From the root directory:
python backend/main.py
```
Or run directly through uvicorn:
```bash
cd backend
uvicorn main:app --reload --port 8000
```
You should see output indicating that the backend server is running:
`INFO:     Uvicorn server running on http://127.0.0.1:8000 (Press CTRL+C to quit)`

*Note: You can verify the API is running by opening `http://localhost:8000/docs` in your browser to view the interactive API swagger documentation.*

### 2. Open the Frontend Application
1. Open `http://localhost:8000/app` in your browser. (Double-clicking `frontend/index.html` also works: it switches to that address if the server is running, and otherwise runs an offline demo.)
2. Look at the top right of the page: you should see a green status dot with **"AI Online"** (or **"Sandbox Mode"** if running locally without a key).
3. Type in a topic, choose a difficulty, and click **Start Learning**!

---

## ✅ Running the Tests

```bash
pip install -r backend/requirements-dev.txt
python -m pytest backend/tests
```
The tests need no API key and make no AI calls.

---

## 🔧 Troubleshooting

### 1. "Backend Offline" indicator in the browser
- Check if your FastAPI terminal process crashed. If so, restart it with `python backend/main.py`.
- Ensure the server is listening on port `8000` and that you opened the page at `http://localhost:8000/app`. The server only accepts connections from this computer.
- If port `8000` is already in use, close the other program or set another `PORT` in `backend/.env` and open that port instead. (Double-clicking the HTML file only finds the server on port 8000.)
- If you opened the HTML file directly before starting the server, reload the page.

### 2. "Sandbox Mode" and placeholder cards
- This means your API key is missing or invalid. The terminal shows the reason when the server starts. Check that the `.env` file exists in the `backend/` folder and contains `GOOGLE_API_KEY=AIzaSy...` (without spaces around the `=` sign).
- Restart the FastAPI server after changing the `.env` file for the new configuration to load.

### 3. PDF upload fails
- Ensure the file you are uploading is a valid, readable PDF. Scan/OCR-less image-only PDFs may not extract text successfully using `pypdf`.
- Only the first 200,000 characters of a PDF (roughly 70-100 pages) are used; the app tells you when a document was cut.

### 4. Starting over
- Your history is stored in `backend/study_copilot.db`. To erase it, stop the server and delete that file. To back it up, copy it.

### 5. Keyboard controls are not working
- Click anywhere on the webpage body outside of input textareas or input text forms. Focus needs to be on the document body for keydown event listeners to trigger.
