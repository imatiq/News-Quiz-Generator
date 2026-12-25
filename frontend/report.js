// Fills the Quiz report with the signed-in reader's saved attempts
(() => {
  const root = document.getElementById('quiz-report');
  const $$ = (s, r = root) => [...r.querySelectorAll(s)];
  const find = (tag, text) => $$(tag).find((e) => e.textContent.trim().startsWith(text));
  const value = (label, text) => { const el = find('span', label)?.nextElementSibling; if (el) el.textContent = text; };
  const pct = (n) => n === null ? '—' : Math.round(n) + '%';
  const mean = (list) => list.length ? list.reduce((s, a) => s + a.percentage, 0) / list.length : null;
  const date = (d, opts = { day: 'numeric', month: 'short' }) => new Date(d).toLocaleDateString('en-GB', opts);

  function rows(first, items) {
    const template = first.parentNode.parentNode;
    const box = template.parentNode;
    box.replaceChildren(...items.map((c) => {
      const row = template.cloneNode(true);
      const [name, score] = $$('span', row);
      name.textContent = c.category;
      score.textContent = pct(c.percentage);
      const bar = row.lastElementChild.firstElementChild;
      if (bar) bar.style.width = c.percentage + '%';
      return row;
    }));
  }

  function chart(attempts) {
    const svg = root.querySelector('svg[viewBox="0 0 640 200"]');
    const groups = $$('g', svg);
    const last = attempts.slice(-groups.length);
    const points = last.map((a, i) => [last.length > 1 ? 72 + i * 528 / (last.length - 1) : 336, 160 - a.percentage * 1.4]);
    const line = points.map((p) => p.join(',')).join(' ');
    svg.querySelector('polyline').setAttribute('points', line);
    svg.querySelector('polygon').setAttribute('points', last.length ? `${line} ${points.at(-1)[0]},160 ${points[0][0]},160` : '');
    groups.forEach((g, i) => {
      if (!last[i]) return g.remove();
      const [x, y] = points[i];
      const a = last[i];
      const read = () => setTrendReadout(`${date(a.started_at)} · ${pct(a.percentage)} (${a.correct} / ${a.total})`);
      g.removeAttribute('onmouseover');
      g.removeAttribute('onfocus');
      g.onmouseover = g.onfocus = read;
      g.querySelector('circle').setAttribute('cx', x);
      g.querySelector('circle').setAttribute('cy', y);
      const texts = $$('text', g);
      texts.forEach((t) => t.setAttribute('x', x));
      texts.at(-1).textContent = date(a.started_at);
      if (texts.length > 1) texts[0].remove();
      if (i === last.length - 1) read();
    });
    if (!last.length) setTrendReadout('No attempts yet');
  }

  function review(items) {
    const cards = $$('article[data-review-type]');
    const template = cards[0];
    const box = template.parentNode;
    const list = items.map((d) => {
      const card = template.cloneNode(true);
      const skipped = d.your_answer === null;
      card.dataset.reviewType = skipped ? 'skipped' : 'wrong';
      card.hidden = false;
      card.querySelector('span').textContent = skipped ? 'Skipped question' : 'Wrong answer';
      card.querySelector('h4').textContent = d.question;
      card.querySelector('p').textContent = `Your answer: ${d.your_answer ?? 'Skipped'} · Correct: ${d.correct_answer}`;
      return card;
    });
    cards.forEach((c) => c.remove());
    box.append(...list);
    const skipped = items.filter((d) => d.your_answer === null).length;
    const wrong = items.length - skipped;
    const counts = { All: items.length, 'Wrong answers (': wrong, 'Skipped questions': skipped };
    for (const [label, n] of Object.entries(counts)) {
      const tab = find('button', label);
      if (tab) tab.textContent = `${tab.textContent.split('(')[0].trim()} (${n})`;
    }
    const note = $$('p').find((p) => p.textContent.includes('from recent editions'));
    if (note) note.textContent = `${wrong} wrong · ${skipped} skipped from your recent quizzes`;
  }

  function show(d) {
    const { attempts, by_category: desks, overall } = d;
    const ranked = [...desks].sort((a, b) => b.percentage - a.percentage);
    const latest = attempts.at(-1);
    const days = new Set(attempts.map((a) => new Date(a.started_at).toDateString()));
    let streak = 0;
    for (const day = new Date(); days.has(day.toDateString()); day.setDate(day.getDate() - 1)) streak += 1;
    const age = (a) => (Date.now() - new Date(a.started_at)) / 864e5;
    const week = mean(attempts.filter((a) => age(a) < 7));
    const before = mean(attempts.filter((a) => age(a) >= 7 && age(a) < 14));

    $$('span')[0].textContent = `${d.user.username} · ${date(Date.now(), { month: 'long', year: 'numeric' })}`;
    value('Average score', attempts.length ? pct(overall.average) : '—');
    value('Quizzes completed', overall.attempts);
    value('Daily streak', streak + (streak === 1 ? ' day' : ' days'));
    value('Strongest desk', ranked[0] ? `${ranked[0].category} (${pct(ranked[0].percentage)})` : '—');

    const weakBox = find('h3', 'Weak topics').nextElementSibling;
    rows(find('h3', 'Accuracy by category').nextElementSibling.querySelector('span'), ranked);
    const weakRow = weakBox.firstElementChild;
    weakBox.replaceChildren(...ranked.slice(-2).reverse().map((c) => {
      const row = weakRow.cloneNode(true);
      const [name, score] = $$('span', row);
      name.textContent = c.category;
      score.textContent = pct(c.percentage);
      return row;
    }));

    find('h3', find('span', 'Latest attempt').nextElementSibling.textContent.trim()).textContent =
      latest ? `${latest.category}: ${latest.correct} / ${latest.total}` : 'No quiz taken yet';
    find('p', 'Completed').textContent = latest ? `Completed ${date(latest.started_at)} · ${pct(latest.percentage)} accuracy` : 'Take a quiz to see your results.';
    value('This week', pct(week));
    value('Last week', pct(before));
    value('Reader average', pct(d.reader_average));
    const diff = find('span', '+12%');
    if (diff) diff.textContent = week === null || before === null ? 'No comparison yet' : `${week >= before ? '+' : ''}${Math.round(week - before)}% vs last week`;
    ['Avg per question', 'Total time', 'Fastest'].forEach((l) => value(l, '—'));
    chart(attempts);
    review(d.review);
  }

  fetch('/api/ui/report').then((r) => {
    // guests have no saved records, so show an empty report instead of sample data
    if (r.status === 401) return { user: { username: 'Guest' }, overall: { attempts: 0, average: 0 }, attempts: [], by_category: [], review: [], reader_average: null };
    if (!r.ok) throw new Error(r.status);
    return r.json();
  })
    .then(show).catch((e) => console.warn('Quiz report not loaded:', e));
})();
