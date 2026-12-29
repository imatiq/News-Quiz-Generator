// Connects the static pages to the FastAPI backend. If a request fails or returns
// nothing, the page keeps its built-in sample content.
(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const get = (url, opts) => fetch(url, opts).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const nice = (d) => d ? new Date(d + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '';
  const warn = (e) => console.warn('Backend unavailable, showing sample content:', e);

  // Home and search pages
  // Home page: lead story, then one section per category with a "See more" button
  const SECTIONS = [
    { slug: 'current-affairs-pk', title: 'Current Affairs', first: 7 },
    { slug: 'political', title: 'Political Affairs', first: 6 },
    { slug: 'international', title: 'International Affairs', first: 6 },
  ];
  const MORE = 6;                                  // articles added by each "See more" click
  const CARD = 'border-t border-light-outline-variant dark:border-dark-outline-variant pt-gutter-md flex flex-col justify-between gap-gutter-md';
  const LINK = 'font-label text-label-md text-light-primary dark:text-dark-primary hover:underline';
  const SEE_MORE = 'inline-flex items-center justify-center border border-light-primary dark:border-dark-primary text-light-primary dark:text-dark-primary hover:bg-light-surface-container dark:hover:bg-dark-surface-container disabled:opacity-60 px-gutter-lg py-gutter-sm rounded-md font-label text-label-lg transition-colors duration-state-change';

  function wire(card, a) {                         // register the article and connect Read / Summarise / Quiz me
    const key = 'a' + a.id;
    ARTICLE_DATA[key] = { ...a, source: 'Express Tribune · ' + nice(a.date) };
    const actions = [openArticleModal, openSummaryModal, openQuizModal];
    $$('button', card).forEach((button, n) => {
      button.removeAttribute('onclick');
      button.onclick = () => actions[n](key);
      if (n === 2) button.disabled = !a.quiz.length;
    });
  }

  function makeCard(a) {
    const card = document.createElement('article');
    card.className = CARD;
    card.innerHTML = `<div class="flex flex-col gap-gutter-xs">
        <span data-design-text-token="label-md" class="font-label text-label-md text-light-primary dark:text-dark-primary"></span>
        <h3 data-design-text-token="headline-sm" class="font-headline text-headline-sm text-light-on-surface dark:text-dark-on-surface text-balance"></h3>
        <p data-design-text-token="body-md" class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant"></p>
      </div>
      <div class="flex items-center gap-gutter-md">
        <button type="button" class="${LINK}">Read</button>
        <button type="button" class="${LINK}">Summarise</button>
        <button type="button" class="${LINK}">Quiz me</button>
      </div>`;
    $('span', card).textContent = a.desk;
    $('h3', card).textContent = a.title;
    $('p', card).textContent = 'Express Tribune, ' + nice(a.date);
    wire(card, a);
    return card;
  }

  function buildSection(sec, leadId) {
    const section = document.createElement('section');
    section.setAttribute('aria-labelledby', 'sec-' + sec.slug);
    section.className = 'flex flex-col gap-gutter-lg';
    section.innerHTML = `<h2 id="sec-${sec.slug}" data-design-text-token="headline-md" class="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface border-b border-light-outline-variant dark:border-dark-outline-variant pb-gutter-xs"></h2>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-gutter-xl"></div>
      <p class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant" hidden></p>
      <div class="flex justify-center"><button type="button" class="${SEE_MORE}" hidden>See more</button></div>`;
    $('h2', section).textContent = sec.title;
    const grid = $('div', section), note = $('p', section), button = $('button', section);
    let offset = 0;

    async function load() {
      const size = offset ? MORE : sec.first;
      button.disabled = true; button.textContent = 'Loading…';
      try {
        // ask for one extra article: if it comes back, there is more to show
        const items = await get(`/api/ui/articles?category=${sec.slug}&limit=${size + 1}&offset=${offset}` +
                                (leadId ? `&exclude=${leadId}` : ''));
        const shown = items.slice(0, size);
        shown.forEach((a) => grid.append(makeCard(a)));
        offset += shown.length;
        note.hidden = offset > 0;
        if (!offset) note.textContent = 'No articles in this section yet.';
        button.hidden = items.length <= size;
        button.textContent = 'See more';
      } catch (e) {
        warn(e);
        button.hidden = !offset;
        button.textContent = offset ? 'Could not load more. Try again' : 'See more';
        note.hidden = !!offset; note.textContent = offset ? '' : 'Articles could not be loaded.';
      } finally { button.disabled = false; }
    }
    button.onclick = load;
    return { section, load };
  }

  async function loadHome() {
    const lead = (await get('/api/ui/articles?limit=1'))[0];
    Object.keys(ARTICLE_DATA).forEach((key) => delete ARTICLE_DATA[key]);
    if (lead) {                                    // the big story at the top
      const card = $('#front-page article');
      $('h2', card).textContent = lead.title;
      $('span[data-design-text-token="label-md"]', card).textContent = lead.desk;
      $('p', card).textContent = 'Express Tribune, ' + nice(lead.date);
      wire(card, lead);
    }
    const box = $('#category-sections');
    const built = SECTIONS.map((sec) => buildSection(sec, lead && lead.id));
    box.replaceChildren(...built.map((b) => b.section));
    await Promise.all(built.map((b) => b.load()));
  }

  async function loadArticles() {
    const search = !!$('#results-grid');
    if (!search) return loadHome();
    const items = await get('/api/ui/articles?limit=50');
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

  // After "Check answers": the correct answer, the source fact and the explanation
  const RED = '#e5484d', GREEN = '#16a34a';
  const paint = (el, color) => {
    el.style.setProperty('color', color, 'important');
    el.style.fontWeight = color ? '600' : '';
    const input = $('input', el);
    if (input) input.style.accentColor = color;
  };
  const clearMarks = (root) => {
    $$('label', root).forEach((label) => paint(label, ''));
    $$('.quiz-answer', root).forEach((e) => e.remove());
  };

  function reveal(field, correct, picked, item) {
    clearMarks(field);
    // correct answer in green, a wrong choice in red
    for (const label of $$('label', field)) {
      const text = $('span', label).textContent.trim();
      if (text === correct.trim()) paint(label, GREEN);
      else if (text === picked.trim()) paint(label, RED);
    }
    const box = document.createElement('div');
    box.className = 'quiz-answer font-body text-body-md text-light-on-surface dark:text-dark-on-surface flex flex-col gap-gutter-sm';
    const lines = [(picked === correct ? '✓ Correct. ' : '✗ Wrong. ') + 'Correct answer: ' + correct];
    if (item.fact) lines.push('Fact: ' + item.fact);
    if (item.explanation && item.explanation !== item.fact) lines.push('Why: ' + item.explanation);
    box.append(...lines.map((text) => Object.assign(document.createElement('p'), { textContent: text })));
    paint(box.firstChild, picked === correct ? GREEN : RED);
    field.append(box);
  }

  function fillQuestion(field, item, name) {
    $('legend', field).textContent = item.q;
    field.info = item;
    clearMarks(field);
    const box = $('label', field).parentNode;
    const template = $('label', box);
    box.replaceChildren(...item.options.map((text, i) => {
      const label = template.cloneNode(true);
      const input = $('input', label);
      input.name = name;
      input.value = i;
      input.checked = false;
      input.dataset.option = item.option_ids[i];
      field.dataset.quiz = item.quiz_id;
      delete input.dataset.correct;
      if (i === item.answer) input.dataset.correct = 'true';
      $('span', label).textContent = text;
      return label;
    }));
  }

  // Today's quiz: only questions from today's news, never the built-in sample ones
  async function loadDaily() {
    const form = $('#daily-quiz-form');
    const note = document.createElement('p');
    note.textContent = "Checking today's quiz…";
    form.before(note);
    form.hidden = true;
    let items;
    try {
      items = await get('/api/ui/questions?today=true&limit=500');
    } catch (e) {
      note.textContent = "Today's quiz could not be loaded. Please try again.";
      return warn(e);
    }
    if (!items.length) {
      note.textContent = 'No quiz is available today.';
      return;
    }
    const template = $('fieldset', form);
    const grid = template.parentNode;
    grid.replaceChildren(...items.map((item, i) => {
      const field = template.cloneNode(true);
      $('span[data-design-text-token="label-md"]', field).textContent = item.desk;
      fillQuestion(field, item, 'q' + (i + 1));
      return field;
    }));
    note.remove();
    form.hidden = false;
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

  // Daily quiz and Take a quiz: show answers under each question
  const pageForm = $('#daily-quiz-form') || $('#custom-quiz-form');
  pageForm?.addEventListener('submit', () => {
    const fields = $$('fieldset', pageForm).filter((f) => !f.hidden);
    // the daily quiz is only marked once every question is answered
    if (pageForm.id === 'daily-quiz-form' && !fields.every((f) => $('input:checked', f))) return;
    for (const field of fields) {
      const picked = $('input:checked', field);
      const right = $('input[data-correct="true"]', field);
      if (!picked || !right) continue;
      const text = (input) => $('span', input.closest('label')).textContent.trim();
      reveal(field, text(right), text(picked), field.info || {});
    }
  });
  pageForm?.addEventListener('reset', () => clearMarks(pageForm));

  // Save attempts so the Quiz report has data
  const form = $('#daily-quiz-form') || $('#custom-quiz-form');
  let lastSaved = '';
  form?.addEventListener('submit', () => {
    const daily = form.id === 'daily-quiz-form';
    const answers = $$('fieldset[data-quiz]', form).filter((f) => !f.hidden).map((f) => {
      const picked = $('input:checked', f);
      return { quiz_id: Number(f.dataset.quiz), option_id: picked ? Number(picked.dataset.option) : null };
    }).filter((a) => daily || a.option_id);
    const key = JSON.stringify(answers);
    if (!answers.some((a) => a.option_id) || key === lastSaved) return;
    lastSaved = key;
    get('/api/ui/attempts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ answers }) })
      .catch((e) => { lastSaved = ''; console.warn('Attempt not saved:', e); });
  });

  // Quick quiz popup: save the score and handle articles that have no questions yet
  const popup = $('#quiz-modal');
  if (popup) {
    const open = window.openQuizModal;
    let saved = '';
    window.openQuizModal = (id) => {
      open(id);
      saved = '';
      const empty = !ARTICLE_DATA[id]?.quiz.length;
      $('button[type="submit"]', popup).disabled = empty;
      if (empty) $('#quiz-modal-questions').textContent = 'No quiz is available for this article yet.';
    };
    $('form', popup).addEventListener('submit', () => {
      const quiz = ARTICLE_DATA[activeArticleId]?.quiz || [];
      const fields = $$('#quiz-modal-questions fieldset');
      if (fields.length && fields.every((f) => $('input:checked', f))) {
        fields.forEach((field, i) => reveal(field, quiz[i].options[quiz[i].answer],
          quiz[i].options[Number($('input:checked', field).value)], quiz[i]));
      }
      const answers = quiz.map((q, i) => {
        const picked = $(`input[name="mq${i}"]:checked`, popup);
        return q.quiz_id && picked ? { quiz_id: q.quiz_id, option_id: q.option_ids[Number(picked.value)] } : null;
      });
      const key = JSON.stringify(answers);
      if (!answers.length || answers.includes(null) || key === saved) return;
      saved = key;
      get('/api/ui/attempts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ answers }) })
        .catch((e) => { saved = ''; console.warn('Attempt not saved:', e); });
    });
  }

  // Summary popup: show the stored summary, or generate and save it on first open
  if ($('#summary-modal')) {
    const openSummary = window.openSummaryModal;
    window.openSummaryModal = async (key) => {
      openSummary(key);
      const item = ARTICLE_DATA[key];
      if (!item?.id || item.lead) return;
      const lead = $('#summary-modal-lead');
      lead.textContent = 'Writing the summary…';
      try {
        item.pending ||= get(`/api/ui/articles/${item.id}/summary`, { method: 'POST' });
        Object.assign(item, await item.pending);
        if (activeArticleId === key && !$('#summary-modal').hidden) openSummary(key);
      } catch (e) {
        warn(e);
        delete item.pending;
        if (activeArticleId === key) lead.textContent = 'The summary is unavailable right now. Please try again.';
      }
    };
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

  // Home: today's quiz box shows the real question count; scores only when logged in
  function loadHomeQuiz() {
    const count = $('#home-quiz-count'), scores = $('#home-quiz-scores'), title = $('#todays-quiz-section h2');
    get('/api/ui/questions?today=true&limit=500').then((items) => {
      if (items.length) count.textContent = `${items.length} question${items.length === 1 ? '' : 's'} from today's paper.`;
      else { count.textContent = 'No quiz is available today.'; title.textContent = "Today's quiz isn't ready yet"; }
    }).catch((e) => { warn(e); count.textContent = "Today's quiz could not be loaded."; });
    get('/api/ui/report').then((r) => {         // numbers come straight from the database
      const { attempts, average } = r.overall;
      scores.textContent = attempts
        ? `Your scores: ${attempts} attempt${attempts === 1 ? '' : 's'}, ${Math.round(average)}% average`
        : 'Your scores: no attempts yet.';
      scores.hidden = false;
    }).catch(() => {});                          // not logged in: show nothing
  }
  if ($('#todays-quiz-section')) loadHomeQuiz();
})();
