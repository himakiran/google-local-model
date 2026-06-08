const messagesEl = document.getElementById('messages');
const promptInput = document.getElementById('promptInput');
const sendBtn     = document.getElementById('sendBtn');
const statusDot   = document.getElementById('statusDot');

// Mark the API as ready (server only starts when Chrome + model are ready)
statusDot.classList.add('ready');

// Auto-grow textarea
promptInput.addEventListener('input', () => {
  promptInput.style.height = 'auto';
  promptInput.style.height = promptInput.scrollHeight + 'px';
});

// Send on ⌘↵ or Ctrl↵
promptInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    send();
  }
});

sendBtn.addEventListener('click', send);

function addBubble(role, text) {
  // Remove welcome message on first real message
  const welcome = messagesEl.querySelector('.welcome');
  if (welcome) welcome.remove();

  const row = document.createElement('div');
  row.className = `bubble-row ${role}`;

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text;

  row.appendChild(bubble);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return bubble;
}

function addTypingIndicator() {
  const row = document.createElement('div');
  row.className = 'bubble-row assistant';
  row.id = 'typing-row';

  const bubble = document.createElement('div');
  bubble.className = 'bubble typing';
  bubble.innerHTML = '<span></span><span></span><span></span>';

  row.appendChild(bubble);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

async function send() {
  const text = promptInput.value.trim();
  if (!text || sendBtn.disabled) return;

  sendBtn.disabled = true;
  promptInput.value = '';
  promptInput.style.height = 'auto';

  addBubble('user', text);
  const typingRow = addTypingIndicator();

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt: text }),
    });

    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    const reader  = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let assistantBubble = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop(); // hold incomplete line

      for (const line of lines) {
        if (line.startsWith('data: ') && line !== 'data: {}') {
          const payload = JSON.parse(line.slice(6));
          if (payload.text !== undefined) {
            if (!assistantBubble) {
              typingRow.remove();
              assistantBubble = addBubble('assistant', '');
            }
            assistantBubble.textContent = payload.text;
            messagesEl.scrollTop = messagesEl.scrollHeight;
          }
        } else if (line.startsWith('event: error')) {
          // error data arrives on next line — handled below
        } else if (line.startsWith('data: ') && line.includes('"error"')) {
          const payload = JSON.parse(line.slice(6));
          if (payload.error) {
            typingRow.remove();
            addBubble('assistant', `Error: ${payload.error}`);
          }
        }
      }
    }
  } catch (err) {
    typingRow.remove();
    addBubble('assistant', `Connection error: ${err.message}`);
  } finally {
    sendBtn.disabled = false;
    promptInput.focus();
  }
}
