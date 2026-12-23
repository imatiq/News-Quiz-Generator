// Connects the static pages to the FastAPI backend. If a request fails or returns
// nothing, the page keeps its built-in sample content.
(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const get = (url, opts) => fetch(url, opts).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const nice = (d) => d ? new Date(d + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '';
  const warn = (e) => console.warn('Backend unavailable, showing sample content:', e);

  // Home and search pages
  async function loadArticles() {
    const search = !!$('#results-grid');
    const items = await get('/api/ui/articles?limit=' + (search ? 50 : 6));
    if (!items.length) return;
    const cards = $$(search ? '#results-grid article' : '#front-page article');
    const template = cards[cards.length - 1];
    while (search && cards.length < items.length) {
      const copy = template.cloneNode(true);
      template.parentNode.insertBefore(copy, cards[cards.length - 1].nextSibling);
      cards.push(copy);
    }
    Object.keys(ARTICLE_DATA).forEach((key) => delete ARTICLE_DATA[key]);
    cards.forEach((card, i) => {
      const a = items[i];
      if (!a) return card.remove();
      const id = 'a' + (i + 1);
      const source = 'Express Tribune · ' + nice(a.date);
      ARTICLE_DATA[id] = { ...a, source };
      $('h2, h3', card).textContent = a.title;
      $('span[data-design-text-token="label-md"]', card).textContent = a.desk;
      $('p', card).textContent = 'Express Tribune, ' + nice(a.date);
      if (search) card.dataset.desk = a.desk;
      const actions = [openArticleModal, openSummaryModal, openQuizModal];
      $$('button', card).forEach((button, n) => {
        button.removeAttribute('onclick');
        button.onclick = () => actions[n](id);
        if (n === 2) button.disabled = !a.quiz.length;
      });
    });
    if (search) applyFilters();
  }

  function fillQuestion(field, item, name) {
    $('legend', field).textContent = item.q;
    const box = $('label', field).parentNode;
    const template = $('label', box);
    box.replaceChildren(...item.options.map((text, i) => {
      const label = template.cloneNode(true);
      const input = $('input', label);
      input.name = name;
      input.value = i;
      input.checked = false;
      delete input.dataset.correct;
      if (i === item.answer) input.dataset.correct = 'true';
      $('span', label).textContent = text;
      return label;
    }));
  }

  // Today's quiz (the page scores exactly 6 questions)
  async function loadDaily() {
    const items = await get('/api/ui/questions?limit=6');
    if (items.length < 6) return;
    $$('#daily-quiz-form fieldset').forEach((field, i) => {
      $('span[data-design-text-token="label-md"]', field).textContent = items[i].desk;
      fillQuestion(field, items[i], 'q' + (i + 1));
    });
  }

  // Take a quiz
  async function loadCustom() {
    const items = await get('/api/ui/questions?limit=50');
    if (!items.length) return;
    const grid = $('#quiz-questions-grid');
    const template = $('fieldset', grid);
    grid.replaceChildren(...items.map((item, i) => {
      const field = template.cloneNode(true);
      Object.assign(field.dataset, { date: item.date, source: 'Express Tribune', category: item.desk });
      $('span[data-design-text-token="label-md"]', field).textContent =
        [item.desk, 'Express Tribune', nice(item.date)].filter(Boolean).join(' · ');
      fillQuestion(field, item, 'cq' + (i + 1));
      return field;
    }));
    const dates = items.map((q) => q.date).filter(Boolean).sort();
    for (const [id, value] of [['#filter-date-from', dates[0]], ['#filter-date-to', dates.at(-1)]]) {
      $(id).value = $(id).defaultValue = value || '';
    }
    applyQuizFilters();
  }

  // News assistant
  async function ask(question) {
    const body = $('#ask-answer-body');
    const label = $('#ask-source-label');
    const link = $('#ask-source-link');
    $('#ask-question-heading').textContent = question;
    $('#ask-news-input').value = question;
    body.textContent = 'Searching the news…';
    label.textContent = '';
    link.removeAttribute('href');
    try {
      const data = await get('/api/ui/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }) });
      body.textContent = data.answer;
      const source = data.sources[0];
      if (source) {
        label.textContent = ['Source 1', source.date].filter(Boolean).join(', ');
        if (/^https?:\/\//.test(source.url)) link.href = source.url;
      }
    } catch (e) {
      warn(e);
      body.textContent = 'The news assistant is unavailable right now. Please try again.';
    }
  }

  if ($('#ask-news')) {
    window.loadPrompt = (question) => ask(question);
    window.handleAskSubmit = (event) => {
      event.preventDefault();
      const question = $('#ask-news-input').value.trim();
      if (question) ask(question);
    };
  }
  if ($('#front-page') || $('#results-grid')) loadArticles().catch(warn);
  if ($('#daily-quiz-form')) loadDaily().catch(warn);
  if ($('#quiz-questions-grid')) loadCustom().catch(warn);
})();
