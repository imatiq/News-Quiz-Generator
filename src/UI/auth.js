// Login popup (every page) and profile page
(() => {
  // long popups scroll inside the window
  document.head.insertAdjacentHTML('beforeend', '<style>[role="dialog"] > div { max-height: calc(100vh - 2rem); max-height: calc(100dvh - 2rem); overflow-y: auto; overscroll-behavior: contain; }</style>');
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];

  async function api(path, method = 'GET', body) {
    const r = await fetch('/api/auth' + path, {
      method, headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = data.detail;
      throw Object.assign(new Error(Array.isArray(d) ? d.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(', ') : d || 'Request failed'), { status: r.status });
    }
    return data;
  }

  // The pages' login popup keeps a localStorage flag; the server session is the source of truth.
  function setLoggedIn(on) {
    try {
      if (on) localStorage.setItem('newsprep_logged_in', 'true');
      else localStorage.removeItem('newsprep_logged_in');
    } catch (e) {}
    syncAuthUI();
  }
  const status = (text) => { $('#auth-status-text').textContent = text; $('#auth-status').hidden = false; };

  window.handleAuthSubmit = async (event, message, isAuthSuccess) => {
    event.preventDefault();
    if (!isAuthSuccess) return status('Password reset is not available yet.');
    const signup = !$('#auth-signup-view').hidden;
    const value = (id) => $('#auth-' + id).value;
    try {
      if (signup) await api('/register', 'POST', { name: value('signup-username').trim(), email: value('signup-email'), password: value('signup-password') });
      else await api('/login', 'POST', { email: value('login-email'), password: value('login-password') });
      setLoggedIn(true);
      status(message);
      setTimeout(() => location.reload(), 600);
    } catch (e) { status(e.message); }
  };

  window.handleSignOut = async () => {
    await api('/logout', 'POST').catch(() => {});
    setLoggedIn(false);
    openAuthModal('login');
  };

  // guests browse freely: the popup opens only when they ask for the profile
  api('/me').then(() => { setLoggedIn(true); closeAuthModal(); })
    .catch((e) => { if (e.status === 401) setLoggedIn(false); });

  if (!$('#profile-workspace')) return;

  const fail = (e) => e.status === 401 ? (setLoggedIn(false), openAuthModal('login')) : alert(e.message);
  const save = (changes) => api('/me', 'PATCH', changes).catch(fail);
  const day = (d) => d ? new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '';
  const meta = (u) => ['@' + u.username, u.city, 'Member since ' + new Date(u.created_at).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })].filter(Boolean).join(' · ');
  const groups = { followed_desks: 'Followed news desks', preferred_sources: 'Preferred news sources' };
  const chips = (label) => $$(`[aria-label="${label}"][role="group"] button`);
  const count = () => { $('#saved-count-label').textContent = `${$$('.bm-item').length} saved articles`; };
  let user;

  function show() {
    $('#profile-display-name').textContent = user.display_name || user.username;
    $('#profile-meta-line').textContent = meta(user);
    $('#input-name').value = user.display_name || user.username;
    $('#input-city').value = user.city || '';
  }

  api('/me').then((data) => {
    user = data;
    show();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeValue.includes('Signed in as')) node.nodeValue = 'Signed in as ' + user.email;
    }
    for (const [key, label] of Object.entries(groups)) {
      chips(label).forEach((button) => {
        const wanted = !!user[key]?.includes(button.querySelector('span:last-child').textContent.trim());
        if ((button.getAttribute('aria-pressed') === 'true') !== wanted) toggleChip(button);
        button.addEventListener('click', () => save({
          [key]: chips(label).filter((b) => b.getAttribute('aria-pressed') === 'true')
            .map((b) => b.querySelector('span:last-child').textContent.trim()),
        }));
      });
    }
    const grid = $('#bookmarks-grid');
    const template = $('.bm-item', grid);
    Object.keys(ARTICLE_DATA).forEach((k) => delete ARTICLE_DATA[k]);
    grid.replaceChildren(...user.bookmarks.map((a) => {
      const card = template.cloneNode(true);
      const id = 'b' + a.id;
      const source = 'Express Tribune, ' + day(a.published_at);
      ARTICLE_DATA[id] = { desk: a.desk, title: a.title, source, paragraphs: a.content.split('\n').filter(Boolean) };
      card.dataset.articleId = a.id;
      $('span[data-design-text-token="label-md"]', card).textContent = a.desk;
      $('h3', card).textContent = a.title;
      $('p', card).textContent = source;
      const read = $$('button', card)[1];
      read.removeAttribute('onclick');
      read.onclick = () => openArticleModal(id);
      return card;
    }));
    count();
  }).catch(fail);

  window.saveProfileEdit = async (event) => {
    event.preventDefault();
    const changes = { display_name: $('#input-name').value.trim() || undefined, city: $('#input-city').value.trim() };
    try {
      await api('/me', 'PATCH', changes);
      user = await api('/me');
      show();
      $('#edit-profile-form').hidden = true;
    } catch (e) { fail(e); }
  };

  window.removeBookmark = async (button) => {
    const card = button.closest('.bm-item');
    try {
      await api('/bookmarks/' + card.dataset.articleId, 'DELETE');
      card.remove();
      count();
    } catch (e) { fail(e); }
  };

})();
