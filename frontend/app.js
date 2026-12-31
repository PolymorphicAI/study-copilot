// Global Constants
// The backend serves this page at /app. Opened as a file, it can only run offline demos.
const OPENED_AS_FILE = window.location.protocol === 'file:';
const APP_URL = "http://localhost:8000/app";
const API_BASE = "/api";

// Application States
let activeTab = 'topic';
let selectedDifficultyVal = 'intermediate';
let selectedPdfFile = null;
let selectedFloatingPdfFile = null;
let studyCardsList = [];
let currentCardIndex = 0;
let isServerOnline = false;
let currentSessionId = null;
let bookmarkedCardIds = new Set();

// Quotes list for engaging loading spinner transitions
const loadingQuotes = [
  "\"Intellect is not a static state. It's a muscle that grows with challenges.\"",
  "\"An investment in knowledge pays the best interest.\" — Benjamin Franklin",
  "\"Learning is the only thing the mind never exhausts, never fears, and never regrets.\" — Leonardo da Vinci",
  "\"The beautiful thing about learning is nobody can take it away from you.\" — B.B. King",
  "\"Gemini is currently mapping key points into micro-learning segments...\"",
  "\"Did you know? Short-interval study cards increase recall rates by 150%!\"",
  "\"Compiling code examples, writing quizzes, and detailing takeaway cards...\""
];
let quoteIntervalId = null;

// Initialize application on load
window.addEventListener('DOMContentLoaded', () => {
  if (OPENED_AS_FILE) switchToServedPage();
  checkBackendConnection();
  initDragAndDrop();
  setupKeyboardListeners();
  
  // Periodically check api connection health
  setInterval(checkBackendConnection, 10000);
});

// Opened as a file: move to the backend's copy of the page if it is running
async function switchToServedPage() {
  try {
    await fetch(APP_URL, { mode: 'no-cors' });
    window.location.replace(APP_URL);
  } catch (err) {
    // Backend not running: stay here in offline demo mode
  }
}

// Check API availability
async function checkBackendConnection() {
  const dot = document.getElementById('status-dot');
  const text = document.getElementById('status-text');
  try {
    if (OPENED_AS_FILE) throw new Error();
    const res = await fetch("/", { method: 'GET' });
    if (res.ok) {
      const info = await res.json();
      isServerOnline = true;
      dot.className = "status-dot online";
      text.innerText = info.offline_mode ? "Sandbox Mode" : "AI Online";
    } else {
      throw new Error();
    }
  } catch (err) {
    isServerOnline = false;
    dot.className = "status-dot offline";
    text.innerText = "Backend Offline";
  }
}

// Toggle Input forms tabs on splash
function switchTab(tab) {
  activeTab = tab;
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(cont => cont.classList.remove('active'));
  
  // Highlight active button and content area
  const btnIndex = tab === 'topic' ? 0 : (tab === 'pdf' ? 1 : 2);
  document.querySelectorAll('.tab-btn')[btnIndex].classList.add('active');
  document.getElementById(`tab-${tab}`).classList.add('active');
}

// Handle Difficulty changes
function selectDifficulty(diff) {
  selectedDifficultyVal = diff;
  document.querySelectorAll('.diff-option').forEach(opt => opt.classList.remove('active'));
  document.querySelector(`.diff-option[data-val="${diff}"]`).classList.add('active');
}

// Set Drag and Drop Handlers
function initDragAndDrop() {
  const dropzone = document.getElementById('pdf-dropzone');
  
  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    }, false);
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
    }, false);
  });

  dropzone.addEventListener('drop', (e) => {
    const dt = e.dataTransfer;
    const files = dt.files;
    if (files.length > 0 && files[0].type === "application/pdf") {
      selectedPdfFile = files[0];
      document.getElementById('pdf-file-name').innerText = `Selected file: ${files[0].name}`;
      showToast("PDF drag-dropped successfully!");
    } else {
      showToast("Please drop a valid PDF document.", true);
    }
  });
}

function handleFileSelect(event) {
  const file = event.target.files[0];
  if (file && file.type === "application/pdf") {
    selectedPdfFile = file;
    document.getElementById('pdf-file-name').innerText = `Selected file: ${file.name}`;
  } else {
    showToast("Invalid file selection. PDF only.", true);
  }
}

function handleFloatingFileSelect(event) {
  const file = event.target.files[0];
  if (file && file.type === "application/pdf") {
    selectedFloatingPdfFile = file;
    document.getElementById('floating-pdf-file-name').innerText = `Selected file: ${file.name}`;
  } else {
    showToast("Invalid file selection. PDF only.", true);
  }
}

// Dynamic quote rotation inside loader
function startQuoteLoader() {
  const loader = document.getElementById('generator-loader');
  const quoteText = document.getElementById('loader-quote');
  loader.style.display = 'block';
  
  let index = 0;
  quoteIntervalId = setInterval(() => {
    index = (index + 1) % loadingQuotes.length;
    quoteText.innerText = loadingQuotes[index];
  }, 3000);
}

function stopQuoteLoader() {
  clearInterval(quoteIntervalId);
  document.getElementById('generator-loader').style.display = 'none';
}

// Submit Configuration forms
async function submitConfiguration() {
  const topicInput = document.getElementById('topic-input').value.trim();
  const numCards = parseInt(document.getElementById('num-cards-input').value) || 5;
  const pdfFileInput = document.getElementById('pdf-file-input');
  const notesTitle = document.getElementById('notes-title').value.trim();
  const notesInput = document.getElementById('notes-input').value.trim();

  // Form validation
  if (activeTab === 'topic' && !topicInput) {
    showToast("Please enter a study topic.", true);
    return;
  }
  if (activeTab === 'pdf' && !selectedPdfFile) {
    showToast("Please choose or drag-drop a PDF file.", true);
    return;
  }
  if (activeTab === 'notes' && !notesInput) {
    showToast("Please write or paste notes content.", true);
    return;
  }

  if (numCards < 3 || numCards > 10) {
    showToast("Choose between 3 and 10 cards.", true);
    return;
  }

  startQuoteLoader();
  document.getElementById('submit-btn').disabled = true;

  let fetchPromise;

  if (!isServerOnline) {
    showToast("Running Sandbox Mocks: Backend server offline.", false);
    // Emulate local timeout mock generator
    fetchPromise = new Promise((resolve) => {
      setTimeout(() => {
        const topic = activeTab === 'topic' ? topicInput : (activeTab === 'pdf' ? selectedPdfFile.name : notesTitle || "My Notes");
        resolve({
          ok: true,
          json: async () => ({
            success: false,
            session_id: "sandbox_" + Math.random().toString(36).substr(2, 9),
            cards: getSandboxMockCards(topic, selectedDifficultyVal, num_cards_value = numCards),
            total_cards: numCards
          })
        });
      }, 2500);
    });
  } else {
    // Construct standard Form/JSON POST request parameters
    if (activeTab === 'topic') {
      fetchPromise = fetch(`${API_BASE}/generate-cards`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          topic: topicInput,
          difficulty: selectedDifficultyVal,
          num_cards: numCards
        })
      });
    } else if (activeTab === 'pdf') {
      const formData = new FormData();
      formData.append("file", selectedPdfFile);
      formData.append("difficulty", selectedDifficultyVal);
      formData.append("num_cards", numCards);
      fetchPromise = fetch(`${API_BASE}/upload-pdf`, {
        method: 'POST',
        body: formData
      });
    } else if (activeTab === 'notes') {
      fetchPromise = fetch(`${API_BASE}/upload-notes?difficulty=${selectedDifficultyVal}&num_cards=${numCards}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text_content: notesInput,
          title: notesTitle || "Paste Notes"
        })
      });
    }
  }

  try {
    const response = await fetchPromise;
    if (!response.ok) throw new Error(await readErrorMessage(response));
    
    const data = await response.json();
    
    studyCardsList = data.cards;
    currentSessionId = data.session_id;
    currentCardIndex = 0;
    
    renderStudySession();
    
    if (data.success) {
      showDeckToast(data, "AI cards successfully generated!");
    } else {
      showToast("Serving local learning sandbox cards.");
    }
  } catch (err) {
    showToast(describeError(err), true);
    console.error(err);
  } finally {
    stopQuoteLoader();
    document.getElementById('submit-btn').disabled = false;
  }
}

// Sandbox Local Mocks for Offline operations
function getSandboxMockCards(topic, difficulty, count) {
  const output = [];
  const cardTypes = ['concept', 'code', 'quiz', 'takeaway', 'challenge'];
  const timestamp = new Date().toISOString();
  
  for(let i = 0; i < count; i++) {
    const type = cardTypes[i % cardTypes.length];
    let card = {
      id: `sb_card_${i}_${Math.random().toString(36).substr(2, 6)}`,
      type: type,
      timestamp: timestamp
    };
    
    if (type === 'concept') {
      card.title = `Understanding: ${topic}`;
      card.content = `Here is a foundational breakdown of ${topic} at an ${difficulty} level.\n\nStudying this topic requires focusing on its fundamental components and understanding how information moves. For a deep understanding, review related code constructs and attempt exercises.`;
    } else if (type === 'code') {
      card.title = `Functional Implementation: ${topic}`;
      card.content = `Take a look at the following syntax implementation. Read the inline code comments to understand the application logic.`;
      card.code_example = `// Standard example code for ${topic}\nfunction initializeModule(config) {\n  console.log("Setting up ${topic} on", config.env);\n  // Simulate system execution latency\n  return new Promise((resolve) => {\n    setTimeout(() => resolve(true), 1000);\n  });\n}`;
    } else if (type === 'quiz') {
      card.title = `Module Validation Test`;
      card.content = `What is one of the main advantages of mastering a technical concept like '${topic}' at a ${difficulty} difficulty?`;
      card.quiz_options = [
        { option: "A", text: "It increases processing capability directly on the CPU hardware.", correct: false },
        { option: "B", text: "It boosts logic abstraction and problem-solving structures.", correct: true },
        { option: "C", text: "It automatically optimizes cloud network protocols.", correct: false },
        { option: "D", text: "It removes structural syntax differences across programming ecosystems.", correct: false }
      ];
      card.local_mock_explanation = "Abstractions allow complex environments to be broken down, making code maintenance and structural design simpler.";
    } else if (type === 'takeaway') {
      card.title = `Key takeaways: ${topic}`;
      card.content = `1. Small intervals of studying improve retention.\n2. Apply the concepts practically immediately by coding examples.\n3. Make sure to test your validation accuracy regularly!`;
    } else if (type === 'challenge') {
      card.title = `Hands-on Code Challenge`;
      card.content = `Task: Refactor this block to make it print the status code of the setup parameters.`;
      card.code_example = `// TODO: Refactor initializeModule code here\nconst result = await initializeModule({ env: 'staging' });\nif (result) {\n  // Print configuration status message\n}`;
    }
    output.push(card);
  }
  return output;
}

// Render cards list on screens transitions
function renderStudySession() {
  // Hide configuration and show platform screen
  document.getElementById('splash-screen').classList.add('hidden');
  document.getElementById('main-app').classList.remove('hidden');

  const viewport = document.getElementById('cards-viewport');
  const dotsContainer = document.getElementById('dots-container');
  
  viewport.innerHTML = '';
  dotsContainer.innerHTML = '';

  studyCardsList.forEach((card, index) => {
    // Create card element wrapper
    const slide = document.createElement('div');
    slide.className = 'card-slide';
    slide.dataset.id = card.id;
    slide.dataset.index = index;

    let typeIcon = '📚';
    if (card.type === 'code') typeIcon = '💻';
    if (card.type === 'quiz') typeIcon = '🎯';
    if (card.type === 'takeaway') typeIcon = '💡';
    if (card.type === 'challenge') typeIcon = '🚀';

    let innerContent = `
      <div class="learning-card" data-type="${escapeHTML(card.type)}" id="card-inner-${card.id}">
        <div class="card-header">
          <div class="card-badge">${typeIcon}</div>
          <div class="card-title">${escapeHTML(card.title)}</div>
        </div>
        <div class="card-body">${escapeHTML(card.content)}</div>
    `;

    // Render type specific views
    if (card.type === 'code' || card.type === 'challenge') {
      innerContent += `
        <div class="code-container">
          <button class="copy-btn" onclick="copyCodeText(this)">Copy</button>
          <pre class="code-content"><code>${escapeHTML(card.code_example || '')}</code></pre>
        </div>
      `;
    } else if (card.type === 'quiz') {
      innerContent += `
        <div class="quiz-options">
      `;
      card.quiz_options.forEach((opt, oIndex) => {
        innerContent += `
          <button class="quiz-opt-btn" onclick="checkQuizAnswer('${card.id}', ${index}, ${oIndex}, this)">
            <span>${escapeHTML(opt.text)}</span>
            <span class="quiz-feedback-icon"></span>
          </button>
        `;
      });
      innerContent += `
        </div>
        <div class="quiz-explanation-overlay" id="explanation-${card.id}">
          <h4 id="exp-header-${card.id}">
            <span id="exp-header-icon-${card.id}"></span>
            Explanation
          </h4>
          <p id="exp-text-${card.id}"></p>
        </div>
        <div class="autoscroll-bar-container" id="timer-${card.id}">
          <div class="autoscroll-progress"></div>
        </div>
      `;
    }

    innerContent += `
        <div style="font-size:0.75rem; color:var(--text-muted); margin-top:auto; padding-top:10px; text-align:right;">
          Updated: ${new Date(card.timestamp).toLocaleTimeString()}
        </div>
      </div>
    `;
    slide.innerHTML = innerContent;
    viewport.appendChild(slide);

    // Render progress nav indicators
    const dotWrapper = document.createElement('div');
    dotWrapper.className = `dot-wrapper ${index === 0 ? 'active' : ''}`;
    dotWrapper.id = `dot-wrap-${index}`;
    dotWrapper.innerHTML = `
      <div class="indicator-dot" onclick="scrollToCardIndex(${index})"></div>
      <div class="dot-tooltip">${typeIcon} ${escapeHTML(card.title)}</div>
    `;
    dotsContainer.appendChild(dotWrapper);
  });

  // Reset scroll viewport
  viewport.scrollTop = 0;
  
  // Bind IntersectionObservers to cards list to track screen swipes
  setupIntersectionObserver();
  
  // Trigger card view API call for the first card
  if (studyCardsList.length > 0) {
    logCardViewed(studyCardsList[0].id);
  }
}

// View port observers for swipes
function setupIntersectionObserver() {
  const cards = document.querySelectorAll('.card-slide');
  const options = {
    root: document.getElementById('cards-viewport'),
    threshold: 0.55 // card in view if 55%+ visible
  };

  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const index = parseInt(entry.target.dataset.index);
        const cardId = entry.target.dataset.id;
        
        // Set current states
        currentCardIndex = index;
        
        // Update indicator dots navigation classes
        document.querySelectorAll('.dot-wrapper').forEach((w, dIdx) => {
          if (dIdx === index) w.classList.add('active');
          else w.classList.remove('active');
        });

        // Update bookmarks state button outline
        updateBookmarkButton(cardId);

        // Call viewed API
        logCardViewed(cardId);
      }
    });
  }, options);

  cards.forEach(c => observer.observe(c));
}

// Sync the bookmark button with the current card's saved state
function updateBookmarkButton(cardId) {
  const isBookmarked = bookmarkedCardIds.has(cardId);
  const bookmarkBtn = document.getElementById('bookmark-btn');
  if (isBookmarked) {
    bookmarkBtn.classList.add('active-bookmark');
    bookmarkBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z"/></svg>`;
  } else {
    bookmarkBtn.classList.remove('active-bookmark');
    bookmarkBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M17 3H7c-1.1 0-1.99.9-1.99 2L5 21l7-3 7 3V5c0-1.1-.9-2-2-2zm0 15l-5-2.18L7 18V5h10v13z"/></svg>`;
  }
}

// Register card read to backend
async function logCardViewed(cardId) {
  if (!isServerOnline) return; // Silent return on sandbox offline mode
  try {
    await fetch(`${API_BASE}/view/${cardId}`, { method: 'POST' });
  } catch (err) {
    console.error("Failed to log card view:", err);
  }
}

// Scroll by code indexes
function scrollToCardIndex(index) {
  const slides = document.querySelectorAll('.card-slide');
  if (slides[index]) {
    slides[index].scrollIntoView({ behavior: 'smooth' });
    currentCardIndex = index;
  }
}

// Keyboard Listeners (ArrowUp/ArrowDown, 1-4 for quizzes)
function setupKeyboardListeners() {
  window.addEventListener('keydown', (e) => {
    // Ignore key actions if typing inside splash forms
    const tag = e.target.tagName.toLowerCase();
    if (tag === 'input' || tag === 'textarea') return;

    const slidesCount = studyCardsList.length;
    if (slidesCount === 0) return;

    if (e.key === 'ArrowDown' || e.key === 'PageDown') {
      e.preventDefault();
      if (currentCardIndex < slidesCount - 1) {
        scrollToCardIndex(currentCardIndex + 1);
      }
    } else if (e.key === 'ArrowUp' || e.key === 'PageUp') {
      e.preventDefault();
      if (currentCardIndex > 0) {
        scrollToCardIndex(currentCardIndex - 1);
      }
    } else if (['1', '2', '3', '4'].includes(e.key)) {
      // If current card is active quiz card, check answer
      const currentCardObj = studyCardsList[currentCardIndex];
      if (currentCardObj && currentCardObj.type === 'quiz') {
        const index = parseInt(e.key) - 1;
        const container = document.querySelectorAll('.card-slide')[currentCardIndex];
        const buttons = container.querySelectorAll('.quiz-opt-btn');
        if (buttons[index] && !buttons[index].disabled) {
          buttons[index].click();
        }
      }
    }
  });
}

// Quiz evaluation handler
async function checkQuizAnswer(cardId, cardIndex, optIndex, buttonElement) {
  const slide = document.querySelectorAll('.card-slide')[cardIndex];
  const buttons = slide.querySelectorAll('.quiz-opt-btn');
  
  // Disable buttons to prevent duplicate submission
  buttons.forEach(btn => btn.disabled = true);

  let isCorrect = false;
  let explanation = "";
  let correctAnswer = "";

  const currentCard = studyCardsList[cardIndex];
  const selectedAnswer = currentCard.quiz_options[optIndex].option;

  const validateLocally = () => {
    const correctOption = currentCard.quiz_options.find(opt => opt.correct);
    correctAnswer = correctOption.option;
    isCorrect = (selectedAnswer === correctAnswer);
    explanation = currentCard.local_mock_explanation || `The correct answer is ${correctOption.option}: ${correctOption.text}`;
  };

  // Handle backend vs offline sandbox validations
  if (!isServerOnline) {
    validateLocally();
  } else {
    try {
      const res = await fetch(`${API_BASE}/check-answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          card_id: cardId,
          selected_answer: selectedAnswer
        })
      });
      
      if (!res.ok) throw new Error();
      
      const result = await res.json();
      isCorrect = result.correct;
      correctAnswer = result.correct_answer;
      explanation = result.explanation;
    } catch (e) {
      showToast("Connection lost. Validating locally...", true);
      validateLocally();
    }
  }

  // Render visual corrections
  buttons.forEach((btn, btnIndex) => {
    if (currentCard.quiz_options[btnIndex].option === correctAnswer) {
      btn.classList.add('correct');
      btn.querySelector('.quiz-feedback-icon').innerHTML = `✓`;
    } else if (btn === buttonElement && !isCorrect) {
      btn.classList.add('incorrect');
      btn.querySelector('.quiz-feedback-icon').innerHTML = `✗`;
    }
  });

  // Render quiz explanations block
  const explanationBlock = document.getElementById(`explanation-${cardId}`);
  const explanationHeader = document.getElementById(`exp-header-${cardId}`);
  const headerIcon = document.getElementById(`exp-header-icon-${cardId}`);
  const textBlock = document.getElementById(`exp-text-${cardId}`);

  if (isCorrect) {
    explanationBlock.className = "quiz-explanation-overlay correct-exp visible";
    headerIcon.innerHTML = `🌟 `;
    explanationHeader.innerHTML = `🌟 Correct!`;
  } else {
    explanationBlock.className = "quiz-explanation-overlay incorrect-exp visible";
    headerIcon.innerHTML = `⚠️ `;
    explanationHeader.innerHTML = `⚠️ Incorrect`;
  }
  textBlock.innerText = explanation;

  // Auto scroll countdown timer bar if answer was correct
  if (isCorrect) {
    const timerContainer = document.getElementById(`timer-${cardId}`);
    timerContainer.classList.add('active');

    setTimeout(() => {
      if (currentCardIndex < studyCardsList.length - 1) {
        scrollToCardIndex(currentCardIndex + 1);
      } else {
        showToast("Congratulations! You completed the study deck! 🎉");
      }
    }, 1500);
  }
}

// Toggle Bookmarking state on current active card
async function toggleBookmarkCurrent() {
  if (studyCardsList.length === 0) return;
  const card = studyCardsList[currentCardIndex];
  const cardId = card.id;

  if (!isServerOnline) {
    // Toggle locally in offline mode
    if (bookmarkedCardIds.has(cardId)) {
      bookmarkedCardIds.delete(cardId);
      showToast("Removed bookmark.");
    } else {
      bookmarkedCardIds.add(cardId);
      showToast("Saved card to bookmarks!");
    }
    updateBookmarkButton(cardId);
    return;
  }

  try {
    const res = await fetch(`${API_BASE}/bookmark/${cardId}`, { method: 'POST' });
    if (res.ok) {
      const status = await res.json();
      if (status.bookmarked) {
        bookmarkedCardIds.add(cardId);
        showToast("Saved card to bookmarks!");
      } else {
        bookmarkedCardIds.delete(cardId);
        showToast("Removed bookmark.");
      }
      updateBookmarkButton(cardId);
    } else {
      showToast("Bookmark operation failed.", true);
    }
  } catch (err) {
    showToast("Bookmark operation failed.", true);
  }
}

// Drawer modal windows controllers
async function openDrawerModal(type) {
  if (type === 'stats') {
    const drawer = document.getElementById('stats-drawer');
    drawer.classList.add('visible');
    
    // Fetch current statistics from API/local state
    await renderDrawerStatistics();
  }
}

function closeDrawerModal(type) {
  if (type === 'stats') {
    document.getElementById('stats-drawer').classList.remove('visible');
  }
}

// Fetch and populate stats metrics
async function renderDrawerStatistics() {
  const accuracyEl = document.getElementById('stats-accuracy');
  const streakEl = document.getElementById('stats-streak');
  const viewedEl = document.getElementById('stats-viewed');
  const quizRatioEl = document.getElementById('stats-quizzes');
  
  const bookmarksList = document.getElementById('drawer-bookmarks');
  const sessionsList = document.getElementById('drawer-sessions');

  if (!isServerOnline) {
    // Render mock states from storage
    streakEl.innerText = "–";
    viewedEl.innerText = studyCardsList.length > 0 ? (currentCardIndex + 1) : "0";
    accuracyEl.innerText = "–";
    quizRatioEl.innerText = "–";
    
    // Bookmarks
    bookmarksList.innerHTML = '';
    if (bookmarkedCardIds.size === 0) {
      bookmarksList.innerHTML = `<div class="empty-state">No saved cards yet. Click bookmark during study!</div>`;
    } else {
      bookmarkedCardIds.forEach(id => {
        const originalCard = studyCardsList.find(c => c.id === id);
        if (originalCard) {
          const item = document.createElement('div');
          item.className = 'list-item';
          item.onclick = () => {
            closeDrawerModal('stats');
            const cIdx = studyCardsList.findIndex(c => c.id === id);
            if (cIdx !== -1) scrollToCardIndex(cIdx);
          };
          item.innerHTML = `
            <div>
              <div class="list-item-title">${escapeHTML(originalCard.title)}</div>
              <div class="list-item-sub">${escapeHTML(originalCard.type.toUpperCase())}</div>
            </div>
            <div class="list-item-badge">Saved</div>
          `;
          bookmarksList.appendChild(item);
        }
      });
    }

    // Sessions list empty state
    sessionsList.innerHTML = `<div class="empty-state">Online features only. Start backend for history logs!</div>`;
    return;
  }

  try {
    // Fetch progress stats
    const pRes = await fetch(`${API_BASE}/progress`);
    const stats = await pRes.json();
    
    streakEl.innerText = stats.study_streak;
    viewedEl.innerText = stats.cards_viewed;
    accuracyEl.innerText = `${stats.accuracy}%`;
    quizRatioEl.innerText = `${stats.quizzes_correct}/${stats.quizzes_attempted}`;

    // Populate bookmarked items
    bookmarkedCardIds = new Set(stats.bookmarks.map(card => card.id));
    bookmarksList.innerHTML = '';
    if (stats.bookmarks.length === 0) {
      bookmarksList.innerHTML = `<div class="empty-state">No saved cards yet. Click bookmark during study!</div>`;
    } else {
      stats.bookmarks.forEach(card => {
        const item = document.createElement('div');
        item.className = 'list-item';
        item.onclick = () => {
          closeDrawerModal('stats');
          // Search in active studyCardsList
          const cIdx = studyCardsList.findIndex(c => c.id === card.id);
          if (cIdx !== -1) {
            scrollToCardIndex(cIdx);
          } else {
            loadSessionFromHistory(card.session_id, card.id);
          }
        };
        item.innerHTML = `
          <div>
            <div class="list-item-title">${escapeHTML(card.title)}</div>
            <div class="list-item-sub">${escapeHTML(card.type.toUpperCase())}</div>
          </div>
          <div class="list-item-badge">Go</div>
        `;
        bookmarksList.appendChild(item);
      });
    }

    // Fetch Sessions
    const sRes = await fetch(`${API_BASE}/sessions`);
    const sData = await sRes.json();
    
    sessionsList.innerHTML = '';
    if (sData.sessions.length === 0) {
      sessionsList.innerHTML = `<div class="empty-state">No past sessions found. Create one to begin.</div>`;
    } else {
      sData.sessions.forEach(sess => {
        const item = document.createElement('div');
        item.className = 'list-item';
        item.onclick = () => loadSessionFromHistory(sess.session_id);
        item.innerHTML = `
          <div>
            <div class="list-item-title">${escapeHTML(sess.topic)}</div>
            <div class="list-item-sub">${escapeHTML(sess.difficulty.toUpperCase())} • ${sess.num_cards} Cards</div>
          </div>
          <div class="list-item-badge">Load</div>
        `;
        sessionsList.appendChild(item);
      });
    }

  } catch (err) {
    console.error("Failed to load statistics panel:", err);
    showToast("Error retrieving progress analytics.", true);
  }
}

// Load a session from the drawer, optionally opening it at a specific card
async function loadSessionFromHistory(sessionId, cardId = null) {
  closeDrawerModal('stats');
  startQuoteLoader();
  try {
    const res = await fetch(`${API_BASE}/session/${sessionId}`);
    if (!res.ok) throw new Error();
    const data = await res.json();
    
    studyCardsList = data.cards;
    currentSessionId = data.session_id;
    currentCardIndex = 0;
    
    renderStudySession();
    const cardIndex = data.cards.findIndex(c => c.id === cardId);
    if (cardIndex > 0) scrollToCardIndex(cardIndex);
    showToast(`Loaded session: ${data.topic}`);
  } catch (err) {
    showToast("Failed to load past session.", true);
  } finally {
    stopQuoteLoader();
  }
}

// Reset home
function resetToSplash() {
  document.getElementById('main-app').classList.add('hidden');
  document.getElementById('splash-screen').classList.remove('hidden');
  studyCardsList = [];
}

// Floating overlay displays
function openUploadOverlay(type) {
  document.getElementById(`overlay-${type}`).classList.add('visible');
}

function closeUploadOverlay(type) {
  document.getElementById(`overlay-${type}`).classList.remove('visible');
  if (type === 'pdf') {
    selectedFloatingPdfFile = null;
    document.getElementById('floating-pdf-file-name').innerText = '';
  }
}

// Submit Notes Floating
async function submitFloatingNotes() {
  const title = document.getElementById('floating-notes-title').value.trim();
  const content = document.getElementById('floating-notes-input').value.trim();

  if (!content) {
    showToast("Notes text content is empty.", true);
    return;
  }

  closeUploadOverlay('notes');
  startQuoteLoader();

  if (!isServerOnline) {
    // Fallback mock session
    setTimeout(() => {
      studyCardsList = getSandboxMockCards(title || "Quick Notes", selectedDifficultyVal, 5);
      currentCardIndex = 0;
      renderStudySession();
      stopQuoteLoader();
      showToast("Notes parsed successfully (Sandbox Mock).");
    }, 2000);
    return;
  }

  try {
    const response = await fetch(`${API_BASE}/upload-notes?difficulty=${selectedDifficultyVal}&num_cards=5`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text_content: content,
        title: title || "Study Notes"
      })
    });
    
    if (!response.ok) throw new Error(await readErrorMessage(response));
    
    const data = await response.json();
    studyCardsList = data.cards;
    currentSessionId = data.session_id;
    currentCardIndex = 0;
    
    renderStudySession();
    showDeckToast(data, "Notes parsed successfully by AI!");
  } catch (err) {
    showToast(describeError(err), true);
  } finally {
    stopQuoteLoader();
  }
}

// Submit PDF Floating
async function submitFloatingPDF() {
  if (!selectedFloatingPdfFile) {
    showToast("Please choose a PDF document.", true);
    return;
  }

  closeUploadOverlay('pdf');
  startQuoteLoader();

  if (!isServerOnline) {
    setTimeout(() => {
      studyCardsList = getSandboxMockCards(`PDF: ${selectedFloatingPdfFile.name}`, selectedDifficultyVal, 5);
      currentCardIndex = 0;
      renderStudySession();
      stopQuoteLoader();
      showToast("PDF parsed successfully (Sandbox Mock).");
    }, 2000);
    return;
  }

  try {
    const formData = new FormData();
    formData.append("file", selectedFloatingPdfFile);
    formData.append("difficulty", selectedDifficultyVal);
    formData.append("num_cards", 5);

    const response = await fetch(`${API_BASE}/upload-pdf`, {
      method: 'POST',
      body: formData
    });
    
    if (!response.ok) throw new Error(await readErrorMessage(response));
    
    const data = await response.json();
    studyCardsList = data.cards;
    currentSessionId = data.session_id;
    currentCardIndex = 0;
    
    renderStudySession();
    showDeckToast(data, "PDF processed successfully by AI!");
  } catch (err) {
    showToast(describeError(err), true);
  } finally {
    stopQuoteLoader();
  }
}

// Utility Helpers

// Turn an API error response into a readable message
async function readErrorMessage(response) {
  const body = await response.json().catch(() => ({}));
  if (Array.isArray(body.detail)) {
    return body.detail.map(d => `${d.loc[d.loc.length - 1]}: ${d.msg}`).join("; ");
  }
  return body.detail || `The server returned an error (${response.status}).`;
}

// fetch() reports network failures as a TypeError
function describeError(err) {
  return err instanceof TypeError ? "Could not reach the backend. Is it still running?" : err.message;
}

// Announce a new deck, making it clear when the cards are only placeholders
function showDeckToast(data, successMessage) {
  if (data.offline_mode) {
    showToast("No working AI key: these are placeholder cards, not real content.", true);
  } else if (data.truncated) {
    showToast("This document is very long: only the first part was used.", true);
  } else {
    showToast(successMessage);
  }
}

function showToast(message, isError = false) {
  const toast = document.getElementById('toast-notif');
  const text = document.getElementById('toast-text');
  
  text.innerText = message;
  toast.style.borderColor = isError ? 'var(--danger)' : 'var(--primary)';
  
  toast.classList.add('visible');
  setTimeout(() => {
    toast.classList.remove('visible');
  }, 3000);
}

function copyCodeText(button) {
  const codeBlock = button.nextElementSibling.querySelector('code');
  const text = codeBlock.innerText;
  
  navigator.clipboard.writeText(text).then(() => {
    button.innerText = "Copied!";
    button.style.background = "var(--success)";
    setTimeout(() => {
      button.innerText = "Copy";
      button.style.background = "rgba(255, 255, 255, 0.1)";
    }, 1500);
  }).catch(err => {
    showToast("Failed to copy code.", true);
  });
}

function escapeHTML(str) {
  return String(str).replace(/[&<>'"]/g, 
    tag => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      "'": '&#39;',
      '"': '&quot;'
    }[tag] || tag)
  );
}
