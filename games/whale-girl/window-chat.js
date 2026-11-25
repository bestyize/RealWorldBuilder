// The visit lives in this page. Closing the conversation keeps completed turns.
export function windowChat(panel, getBook, sitQuietly) {
  const form = panel.querySelector('.chat-compose');
  const input = form.querySelector('input');
  const send = form.querySelector('[type=submit]');
  const topics = panel.querySelector('.chat-topics');
  const error = panel.querySelector('.chat-error');
  const said = panel.querySelector('.chat-said');
  const line = panel.querySelector('p[role=status]');
  const turns = [];
  let request;
  let hasSignal = false;
  let supported = false;
  let session = 0;

  function topicPairs() {
    const book = getBook();
    const pairs = [hasSignal
      ? ['一长一短是什么意思？', '是船长的“看见啦”。以前雾大的时候，我趴在这儿数，总怕漏掉短的那一下。']
      : ['你常在这里听潮吗？', '嗯。我写信写到忘了时间，就来这儿坐坐。听见水声，才想起茶也该添了。']];
    pairs.push(book ? book.conversation[0] : ['你小时候也住在海边吗？', '住呀。枕头贴着窗子，夜里听见缆绳敲船舷，我就知道涨潮了。']);
    return pairs;
  }
  function remember(question, answer) {
    turns.push({ role: 'user', content: question }, { role: 'assistant', content: answer });
    said.textContent = '你说：“' + question + '”';
    line.textContent = answer;
  }
  function controls() {
    input.disabled = !supported || !!request;
    send.disabled = input.disabled || !input.value.trim();
    for (const button of topics.children) button.disabled = !!request;
  }
  function close() {
    session++;
    request?.abort();
    request = undefined;
    delete panel.dataset.chatting;
    error.textContent = '';
    said.textContent = '';
  }
  async function open(signalled) {
    if ('chatting' in panel.dataset) return;
    const current = ++session;
    hasSignal = signalled;
    panel.dataset.chatting = '';
    panel.querySelector('h2').hidden = false;
    const book = getBook();
    said.textContent = turns.length ? '你说：“' + turns.at(-2).content + '”' : '';
    line.textContent = turns.at(-1)?.content || (signalled ? '船尾第二下闪得好短。你看见了吗？'
      : book ? '你刚才翻到的' + book.item + '，我还记得。你想问它的事吗？' : '坐近一点吧。刚才一路走来，你在想什么？');
    topics.replaceChildren(...topicPairs().map(([question, answer]) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = question;
      button.onclick = () => {
        if (supported) error.textContent = '';
        remember(question, answer);
      };
      return button;
    }));
    controls();
    topics.firstElementChild.focus({ preventScroll: true });
    try {
      const res = await fetch('./chat-status', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
      const ready = res.ok && (await res.json()).ready === true;
      if (current !== session) return;
      supported = ready;
    } catch {
      if (current !== session) return;
      supported = false;
    }
    controls();
    if (!supported) error.textContent = '当前是故事模式。可选话题继续聊，自由输入需打开本地 AI 书房。';
  }
  form.onsubmit = async event => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || request || !supported) return;
    const active = new AbortController();
    request = active;
    const timeout = setTimeout(() => active.abort(), 60000);
    const previous = line.textContent;
    const previousSaid = said.textContent;
    said.textContent = '你说：“' + question + '”';
    line.textContent = '溟月想了想……';
    error.textContent = '';
    controls();
    try {
      const book = getBook();
      const res = await fetch('./chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: active.signal,
        body: JSON.stringify({ messages: [...turns.slice(-24), { role: 'user', content: question }],
          signalSeen: hasSignal, keepsake: book ? book.item + '。手记：' + book.note : '',
          lastLine: previous }),
      });
      if (!res.ok) throw new Error('chat unavailable');
      const { reply } = await res.json();
      if (typeof reply !== 'string' || !reply.trim()) throw new Error('empty reply');
      if (request !== active) return;
      remember(question, reply.trim());
      input.value = '';
    } catch {
      if (request !== active) return;
      line.textContent = previous;
      said.textContent = previousSaid;
      error.textContent = '这次没接上。可以重发这句话，或点一个话题。';
    } finally {
      clearTimeout(timeout);
      if (request === active) {
        request = undefined;
        controls();
        input.focus({ preventScroll: true });
      }
    }
  };
  input.addEventListener('input', controls);
  input.onkeydown = event => {
    if (event.key === 'Enter' && (event.isComposing || event.keyCode === 229)) event.preventDefault();
  };
  panel.querySelector('[data-pause-chat]').onclick = () => { close(); sitQuietly(); };
  return { open, close, get active() { return 'chatting' in panel.dataset; } };
}
