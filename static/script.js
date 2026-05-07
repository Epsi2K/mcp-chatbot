/* ── Config ─────────────────────────────────────────────────── */
marked.use({ breaks: true, gfm: true });

/* ── DOM refs ───────────────────────────────────────────────── */
const messagesArea = document.getElementById('messages');
const welcome      = document.getElementById('welcome');
const input        = document.getElementById('question-input');
const sendBtn      = document.getElementById('send-btn');
const clearBtn     = document.getElementById('clear-btn');

/* ── State ──────────────────────────────────────────────────── */
let isLoading = false;

/* ── Input auto-resize ──────────────────────────────────────── */
input.addEventListener('input', () => {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 160) + 'px';
  sendBtn.disabled = !input.value.trim() || isLoading;
});

/* ── Keyboard ───────────────────────────────────────────────── */
input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    if (!sendBtn.disabled) sendQuestion();
  }
});

/* ── Button handlers ────────────────────────────────────────── */
sendBtn.addEventListener('click', sendQuestion);
clearBtn.addEventListener('click', clearChat);

/* ── Suggestion clicks ──────────────────────────────────────── */
document.querySelectorAll('.suggestions li').forEach(li => {
  li.addEventListener('click', () => {
    if (isLoading) return;
    input.value = li.dataset.q;
    input.dispatchEvent(new Event('input'));
    sendQuestion();
  });
});

/* ══════════════════════════════════════════════════════════════
   CORE LOGIC
   ══════════════════════════════════════════════════════════════ */

async function sendQuestion() {
  const q = input.value.trim();
  if (!q || isLoading) return;

  isLoading = true;
  sendBtn.disabled = true;
  input.value = '';
  input.style.height = 'auto';

  hideWelcome();
  appendUserMessage(q);
  const typingEl = appendTyping();
  scrollToBottom();

  try {
    const res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q }),
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);

    const data = await res.json();
    typingEl.remove();
    appendBotMessage(data.answer, data.pathway);
  } catch (err) {
    typingEl.remove();
    appendBotMessage(
      'Something went wrong while fetching a response. Please try again.',
      null
    );
  } finally {
    isLoading = false;
    sendBtn.disabled = !input.value.trim();
    input.focus();
    scrollToBottom();
  }
}

function clearChat() {
  document.querySelectorAll('.message-row, .typing-row').forEach(el => el.remove());
  showWelcome();
  input.focus();
}

/* ══════════════════════════════════════════════════════════════
   DOM BUILDERS
   ══════════════════════════════════════════════════════════════ */

function appendUserMessage(text) {
  const row = document.createElement('div');
  row.className = 'message-row user';
  row.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
  messagesArea.appendChild(row);
}

function appendBotMessage(text, pathway) {
  const row = document.createElement('div');
  row.className = 'message-row bot';

  const content = pathway
    ? `<div class="bubble">${marked.parse(text)}</div>
       <div class="message-meta">
         ${pathwayBadge(pathway)}
         <span class="msg-time">${timestamp()}</span>
       </div>`
    : `<div class="bubble">${marked.parse(text)}</div>
       <div class="message-meta">
         <span class="msg-time">${timestamp()}</span>
       </div>`;

  row.innerHTML = content;
  messagesArea.appendChild(row);
}

function appendTyping() {
  const row = document.createElement('div');
  row.className = 'typing-row';
  row.innerHTML = `
    <div class="typing-bubble">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>`;
  messagesArea.appendChild(row);
  return row;
}

/* ── Pathway badge ──────────────────────────────────────────── */
const PATHWAY_LABELS = {
  sql:    'SQL Query',
  rag:    'Semantic Search',
  system: 'System Metrics',
};

function pathwayBadge(pathway) {
  const label = PATHWAY_LABELS[pathway] ?? pathway;
  const cls   = pathway in PATHWAY_LABELS ? pathway : '';
  return `<span class="pathway-badge ${cls}">${label}</span>`;
}

/* ── Helpers ────────────────────────────────────────────────── */
function hideWelcome() {
  welcome?.classList.add('hidden');
}

function showWelcome() {
  welcome?.classList.remove('hidden');
}

function scrollToBottom() {
  messagesArea.scrollTo({ top: messagesArea.scrollHeight, behavior: 'smooth' });
}

function timestamp() {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function escapeHtml(str) {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
