/* Table memory: the dialog, the pinned bar and the pin hooks. Uses app.js globals. */
(() => {
  'use strict';

  const LIMITS = {instructions: 2000, notes: 2000, doc: 1400};
  const PIN_LIMIT = 20;
  const S = {
    title: ['Masanın hafızası', 'Table memory'],
    lead: ['Buradakileri masadaki herkes görür; her mesajla birlikte gönderilir.', 'Everyone at this table sees this; it is sent along with every message.'],
    instructions: ['Masa talimatı', 'Table instructions'],
    instructionsHelp: ['Bu masanın üslubu, amacı ve kuralları.', 'The tone, goal and rules for this table.'],
    instructionsHint: ['Örn. Kısa yazın. Amacımız kulüp fikrini sınamak; her fikre bir itiraz gelsin.', 'E.g. Keep it short. We are testing the club idea; every idea gets one objection.'],
    pins: ['Sabitlenenler', 'Pinned'],
    noPins: ['Henüz bir şey sabitlenmedi. Bir mesajdaki raptiyeye basınca herkesin hatırlayacağı karar olarak burada durur.', 'Nothing pinned yet. Use the pin on a message to keep it here as a decision everyone remembers.'],
    unpin: ['Sabitlemeyi kaldır', 'Unpin'],
    goTo: ['Mesaja git', 'Go to message'],
    pinFull: ['En fazla 20 mesaj sabitlenebilir. Önce birini kaldır.', 'You can pin up to 20 messages. Unpin one first.'],
    gone: ['Bu mesaj sohbette bulunamadı.', 'That message is no longer in the chat.'],
    files: ['Dosya özetleri', 'File summaries'],
    noFiles: ['Bu masada dosya yok.', 'No files at this table.'],
    waiting: ['Henüz özet yok. Bir sonraki mesajından sonra hazırlanır.', 'No summary yet. It is prepared after your next message.'],
    noModel: ['Henüz özet yok. Hazırlanması için masadaki bir karaktere model seçmen gerekiyor.', 'No summary yet. A character at this table needs a model before it can be prepared.'],
    noText: ['Dosyada okunabilir metin yok; özet çıkarılmaz.', 'No readable text in this file, so no summary is made.'],
    forgotten: ['Özet unutuldu, yeniden çıkarılmayacak. Dosyanın adı ve sorunla ilgili parçaları yine gider.', 'Summary forgotten; it will not be remade. The file name and passages matching your question are still sent.'],
    edit: ['Düzenle', 'Edit'],
    write: ['Elle yaz', 'Write one'],
    forget: ['Unut', 'Forget'],
    forgetSure: ['Evet, unut', 'Yes, forget'],
    redo: ['Yeniden çıkar', 'Remake'],
    redoSure: ['Evet, yeniden çıkar', 'Yes, remake'],
    more: ['Tamamını göster', 'Show all'],
    less: ['Kısalt', 'Show less'],
    summaryOf: ['Özet', 'Summary'],
    notes: ['Sohbet notları', 'Conversation notes'],
    notesHelp: ['Sohbet uzayınca (yaklaşık 24 mesajdan sonra) eski kısım burada kendiliğinden özetlenir. Silersen yeni mesajlar birikene kadar boş kalır.', 'Once the chat grows (after about 24 messages) the older part is summarized here automatically. If you clear it, it stays empty until new messages pile up.'],
    notesHint: ['Henüz not yok. İstersen kendin de yazabilirsin.', 'No notes yet. You can also write your own.'],
    save: ['Kaydet', 'Save'],
    saved: ['Kaydedildi', 'Saved'],
    revert: ['Vazgeç', 'Discard'],
    cancel: ['İptal', 'Cancel'],
    draft: ['Kaydedilmedi', 'Not saved'],
    tooLong: ['Çok uzun', 'Too long'],
    guard: ['Kaydedilmemiş değişiklikler var.', 'You have unsaved changes.'],
    guardSave: ['Kaydet ve kapat', 'Save and close'],
    guardDrop: ['Kaydetmeden kapat', 'Close without saving'],
    guardStay: ['Yazmaya devam et', 'Keep editing'],
    loading: ['Yükleniyor…', 'Loading…'],
    retry: ['Tekrar dene', 'Try again'],
    pinned: ['Sabitlendi', 'Pinned'],
    hideBar: ['Şeridi gizle', 'Hide this bar'],
    openMemory: ['Masanın hafızasını aç', 'Open table memory'],
  };
  const t = key => S[key][language === 'en' ? 1 : 0];
  const PIN_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4h6l-1 5 3 3v2H7v-2l3-3-1-5ZM12 14v6"/></svg>';

  let data = null;          // last table_get result, for the table in dataId
  let dataId = null;
  let requestNumber = 0;
  let pinKey = '';
  let afterClose = null;
  const drafts = new Map(); // "group|field" -> unsaved text; survives closing and refreshing
  const editing = new Set();
  const expanded = new Set();
  const busyPins = new Set();

  const currentId = () => group?.id ?? null;
  const loaded = () => data && dataId === currentId();
  const draftKey = field => `${dataId}|${field}`;
  const isOpen = () => modal.open && modal.classList.contains('memory-modal');
  const length = text => [...text.trim()].length;
  const dirtyFields = () => [...drafts.keys()].filter(key => key.startsWith(dataId + '|')).map(key => key.slice(dataId.length + 1));
  const saved = field => field.startsWith('doc:')
    ? data.files.find(file => 'doc:' + file.id === field)?.digest ?? ''
    : data[field];

  /* ---------- data ---------- */

  function apply(result, id) {
    if (id !== currentId()) return;
    requestNumber++;
    data = result;
    dataId = id;
    // A draft that matches what is stored, or belongs to a removed file, is no longer unsaved.
    for (const field of dirtyFields()) {
      const gone = field.startsWith('doc:') && !data.files.some(file => 'doc:' + file.id === field);
      if (gone || drafts.get(draftKey(field)).trim() === saved(field)) drafts.delete(draftKey(field));
    }
    announcePins();
    renderBar();
    if (isOpen()) update();
  }

  function announcePins() {
    const key = loaded() ? data.pins.map(pin => pin.at).join(',') : '';
    if (key === pinKey) return;
    pinKey = key;
    document.dispatchEvent(new CustomEvent('agora:pins'));
  }

  async function request(action, body = {}) {
    const id = currentId();
    const result = await api(action, {...body, id});
    apply(result, id);
    return result;
  }

  async function refresh() {
    const id = currentId();
    if (!id) return;
    const number = ++requestNumber;
    try {
      const result = await api('table_get', {id});
      if (number === requestNumber) apply(result, id);
    } catch (error) {
      if (isOpen() && !loaded()) showLoadError(error.message);
    }
  }

  function reset() {
    if (dataId && dataId !== currentId()) {
      if (isOpen()) modal.close();
      data = null;
      dataId = null;
      editing.clear();
      expanded.clear();
      announcePins();
      renderBar();
    }
    // The page sets the new table before calling this; wait for it to finish switching.
    queueMicrotask(refresh);
  }

  const isPinned = at => Boolean(loaded() && data.pins.some(pin => pin.at === at));

  async function pin(at) {
    const id = currentId();
    if (!id || busyPins.has(at)) return;
    busyPins.add(at);
    try {
      if (!loaded()) await refresh();
      if (!loaded() || id !== currentId()) return;
      const existing = data.pins.find(item => item.at === at);
      if (existing) await request('unpin', {pin: existing.id});
      else if (data.pins.length >= PIN_LIMIT) status.textContent = t('pinFull');
      else {
        await request('pin', {at});
        forgetDismissal();
        renderBar();
      }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      busyPins.delete(at);
    }
  }

  async function unpin(pinId) {
    const index = [...modal.querySelectorAll('[data-memory="unpin"]')].findIndex(item => item.dataset.n === pinId);
    try {
      await request('unpin', {pin: pinId});
      // The pressed button is gone; keep the keyboard in the list.
      const rest = modal.querySelectorAll('[data-memory="unpin"]');
      (rest[Math.min(index, rest.length - 1)] ?? part('[data-input="instructions"]'))?.focus({preventScroll: true});
    } catch (error) {
      showError(error);
      refresh();
    }
  }

  /* ---------- pinned bar ---------- */

  const bar = document.createElement('div');
  bar.id = 'memory-bar';
  bar.hidden = true;
  document.querySelector('main > header')?.after(bar);

  const dismissKey = () => 'agora-pinbar-' + dataId;
  const forgetDismissal = () => { try { sessionStorage.removeItem(dismissKey()); } catch { /* private mode */ } };
  const dismissed = latest => { try { return sessionStorage.getItem(dismissKey()) === latest; } catch { return false; } };
  const authorOf = item => {
    const current = name(item.i);
    return current === '—' ? item.author || current : current;
  };

  function renderBar() {
    const latest = loaded() ? data.pins[data.pins.length - 1] : null;
    if (!latest || dismissed(latest.id)) {
      bar.hidden = true;
      bar.innerHTML = '';
      return;
    }
    const count = data.pins.length;
    bar.hidden = false;
    bar.innerHTML = `<button type="button" class="memory-bar-open" title="${esc(t('openMemory'))}">${PIN_ICON}
      <span class="memory-bar-text"><strong>${esc(authorOf(latest))}:</strong> ${esc(latest.t)}</span>
      ${count > 1 ? `<span class="memory-bar-count" aria-label="${esc(t('pinned') + ': ' + count)}">${count}</span>` : ''}</button>
      <button type="button" class="icon memory-bar-hide" aria-label="${esc(t('hideBar'))}" title="${esc(t('hideBar'))}">${icon('x')}</button>`;
  }

  bar.addEventListener('click', event => {
    if (event.target.closest('.memory-bar-hide')) {
      try { sessionStorage.setItem(dismissKey(), data.pins[data.pins.length - 1].id); } catch { /* private mode */ }
      bar.hidden = true;
      $('input').focus();
    } else if (event.target.closest('.memory-bar-open')) open();
  });

  /* ---------- dialog ---------- */

  const part = selector => modal.querySelector(selector);

  async function open() {
    if (!currentId()) return;
    setModal(t('title'), `<p class="memory-loading" role="status">${esc(t('loading'))}</p>`, 'memory-modal');
    await refresh();
  }

  function showLoadError(message) {
    part('.modal-content').innerHTML = `<p class="form-error" role="alert">${esc(message)}</p>
      <button type="button" class="secondary" data-memory="reload">${esc(t('retry'))}</button>`;
  }

  function textSection(field, titleKey, helpKey, hintKey, rows) {
    return `<section class="memory-section" data-field="${field}">
      <h3 id="memory-${field}-title">${esc(t(titleKey))}</h3>
      <p class="memory-help" id="memory-${field}-help">${esc(t(helpKey))}</p>
      <textarea data-input="${field}" data-k="input-${field}" rows="${rows}" aria-labelledby="memory-${field}-title" aria-describedby="memory-${field}-help" placeholder="${esc(t(hintKey))}"></textarea>
      ${editorFoot(field)}</section>`;
  }

  function editorFoot(field, cancel = false) {
    return `<div class="memory-foot" data-foot="${esc(field)}">
      <span class="memory-count"></span><span class="memory-state" role="status"></span>
      <button type="button" class="secondary" data-memory="revert" data-n="${esc(field)}" ${cancel ? 'data-always="1"' : ''}>${esc(t(cancel ? 'cancel' : 'revert'))}</button>
      <button type="button" class="primary" data-memory="save" data-n="${esc(field)}">${esc(t('save'))}</button></div>
      <p class="form-error" data-error="${esc(field)}" role="alert" hidden></p>`;
  }

  function skeleton() {
    part('.modal-content').innerHTML = `<div class="memory">
      <p class="memory-lead">${esc(t('lead'))}</p>
      ${textSection('instructions', 'instructions', 'instructionsHelp', 'instructionsHint', 4)}
      <section class="memory-section" data-list="pins"></section>
      <section class="memory-section" data-list="files"></section>
      ${textSection('notes', 'notes', 'notesHelp', 'notesHint', 5)}
      </div>
      <div class="memory-guard" role="alertdialog" aria-label="${esc(t('guard'))}" hidden><p>${esc(t('guard'))}</p><div>
        <button type="button" class="primary" data-memory="guard-save">${esc(t('guardSave'))}</button>
        <button type="button" class="secondary" data-memory="guard-drop">${esc(t('guardDrop'))}</button>
        <button type="button" data-memory="guard-stay">${esc(t('guardStay'))}</button></div></div>`;
  }

  function update() {
    if (!loaded()) return;
    if (!part('.memory')) skeleton();
    const focused = document.activeElement?.dataset?.k;
    const selection = focused && document.activeElement.selectionStart != null
      ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
    renderPins();
    renderFiles();
    for (const field of ['instructions', 'notes']) {
      const area = part(`[data-input="${field}"]`);
      const value = drafts.get(draftKey(field)) ?? data[field];
      if (area.value !== value) area.value = value;
      updateFoot(field);
    }
    if (focused && document.activeElement?.dataset?.k !== focused) {
      const target = part(`[data-k="${CSS.escape(focused)}"]`);
      target?.focus({preventScroll: true});
      if (selection) target?.setSelectionRange?.(...selection);
    }
  }

  function updateFoot(field, note = '') {
    const foot = part(`[data-foot="${CSS.escape(field)}"]`);
    if (!foot) return;
    const area = part(`[data-input="${CSS.escape(field)}"]`);
    const limit = LIMITS[field.startsWith('doc:') ? 'doc' : field];
    const size = length(area.value);
    const dirty = drafts.has(draftKey(field));
    const count = foot.querySelector('.memory-count');
    count.textContent = `${size} / ${limit}`;
    count.classList.toggle('over', size > limit);
    foot.querySelector('.memory-state').textContent = size > limit ? t('tooLong') : dirty ? t('draft') : note;
    const revert = foot.querySelector('[data-memory="revert"]');
    const save = foot.querySelector('[data-memory="save"]');
    revert.hidden = !dirty && !revert.dataset.always;
    save.hidden = !dirty;
    save.disabled = size > limit;
  }

  function renderPins() {
    const pins = data.pins;
    part('[data-list="pins"]').innerHTML = `<h3>${esc(t('pins'))}${pins.length ? ` <span class="memory-n">${pins.length} / ${PIN_LIMIT}</span>` : ''}</h3>
      ${pins.length ? `<ul class="memory-list">${[...pins].reverse().map(item => `<li class="memory-pin">
        <button type="button" class="memory-pin-go" data-memory="goto" data-n="${esc(item.id)}" data-k="goto-${esc(item.id)}" title="${esc(t('goTo'))}">
          <span class="memory-pin-meta"><strong>${esc(authorOf(item))}</strong> <time>${esc(asTime(item.ts))}</time></span>
          <span class="memory-pin-text">${esc(item.t)}</span></button>
        <button type="button" class="icon" data-memory="unpin" data-n="${esc(item.id)}" data-k="unpin-${esc(item.id)}" aria-label="${esc(t('unpin') + ': ' + item.t.slice(0, 40))}" title="${esc(t('unpin'))}">${icon('x')}</button></li>`).join('')}</ul>
        <p class="form-error" data-error="pins" role="alert" hidden></p>`
      : `<p class="memory-empty">${esc(t('noPins'))}</p>`}`;
  }

  function renderFiles() {
    const hasModel = group.ids.some(id => state.models?.[id]);
    part('[data-list="files"]').innerHTML = `<h3>${esc(t('files'))}</h3>
      ${data.files.length ? `<ul class="memory-list">${data.files.map(file => fileRow(file, hasModel)).join('')}</ul>`
      : `<p class="memory-empty">${esc(t('noFiles'))}</p>`}`;
    for (const file of data.files) {
      const field = 'doc:' + file.id;
      if (!editing.has(field) && !drafts.has(draftKey(field))) continue;
      part(`[data-input="${CSS.escape(field)}"]`).value = drafts.get(draftKey(field)) ?? file.digest ?? '';
      updateFoot(field);
    }
    for (const toggle of modal.querySelectorAll('[data-memory="expand"]')) {
      const text = toggle.previousElementSibling;
      toggle.hidden = !expanded.has(toggle.dataset.n) && text.scrollHeight <= text.clientHeight + 1;
    }
  }

  function fileRow(file, hasModel) {
    const field = 'doc:' + file.id;
    const action = (kind, label, extra = '') =>
      `<button type="button" class="memory-link" data-memory="${kind}" data-n="${esc(file.id)}" data-k="${kind}-${esc(file.id)}" aria-label="${esc(label + ': ' + file.name)}" ${extra}>${esc(label)}</button>`;
    const title = `<strong class="memory-file-name">${esc(file.name)}</strong>`;
    if (editing.has(field) || drafts.has(draftKey(field))) {
      return `<li class="memory-file">${title}
        <textarea data-input="${esc(field)}" data-k="input-${esc(field)}" rows="5" aria-label="${esc(t('summaryOf') + ': ' + file.name)}"></textarea>
        ${editorFoot(field, true)}</li>`;
    }
    let body, actions;
    if (file.digest) {
      const open = expanded.has(file.id);
      body = `<p class="memory-summary${open ? ' open' : ''}">${esc(file.digest)}</p>
        <button type="button" class="memory-link memory-expand" data-memory="expand" data-n="${esc(file.id)}" data-k="expand-${esc(file.id)}" aria-expanded="${open}">${esc(t(open ? 'less' : 'more'))}</button>`;
      actions = action('edit', t('edit')) + action('forget', t('forget')) + (file.chars ? action('redo', t('redo')) : '');
    } else {
      const forgotten = file.digest === '';
      body = `<p class="memory-status">${esc(t(forgotten ? 'forgotten' : !file.chars ? 'noText' : hasModel ? 'waiting' : 'noModel'))}</p>`;
      actions = action('edit', t('write')) + (forgotten && file.chars ? action('redo', t('redo'), 'data-direct="1"') : '')
        + (!forgotten && file.chars ? action('forget', t('forget')) : '');
    }
    return `<li class="memory-file">${title}${body}<div class="memory-file-actions">${actions}</div></li>`;
  }

  /* ---------- actions ---------- */

  function showError(error, field) {
    const line = (field && part(`[data-error="${CSS.escape(field)}"]`)) || part('[data-error="instructions"]');
    if (!line) return;
    line.textContent = error.message;
    line.hidden = false;
    line.scrollIntoView({block: 'nearest'});
  }

  async function save(field) {
    const key = draftKey(field);
    const value = drafts.get(key);
    if (value === undefined) return true;
    if (length(value) > LIMITS[field.startsWith('doc:') ? 'doc' : field]) {
      part(`[data-input="${CSS.escape(field)}"]`)?.focus();
      return false;
    }
    const control = part(`[data-memory="save"][data-n="${CSS.escape(field)}"]`);
    if (control) control.disabled = true;
    const doc = field.startsWith('doc:') ? field.slice(4) : null;
    try {
      if (doc) {
        editing.delete(field);
        await request('table_digest', {doc, text: value.trim()});
      } else await request('table_save', {[field]: value});
      // Keep whatever was typed while the request was on its way.
      if (drafts.get(key) === value) drafts.delete(key);
      if (isOpen() && loaded()) {
        update();
        if (doc) part(`[data-k="edit-${CSS.escape(doc)}"]`)?.focus({preventScroll: true});
        else updateFoot(field, t('saved'));
      }
      return true;
    } catch (error) {
      if (doc) editing.add(field);
      if (control) control.disabled = false;
      showError(error, field);
      return false;
    }
  }

  function revert(field) {
    drafts.delete(draftKey(field));
    editing.delete(field);
    update();
    if (field.startsWith('doc:')) part(`[data-k="edit-${CSS.escape(field.slice(4))}"]`)?.focus({preventScroll: true});
    else part(`[data-input="${field}"]`).focus({preventScroll: true});
  }

  // Forgetting or remaking throws a summary away, so it takes a second press.
  function confirmed(control, label) {
    if (control.dataset.direct || control.dataset.armed) return true;
    control.dataset.armed = '1';
    const original = control.textContent;
    control.textContent = t(label);
    control.classList.add('armed');
    control.addEventListener('blur', () => {
      delete control.dataset.armed;
      control.textContent = original;
      control.classList.remove('armed');
    }, {once: true});
    control.focus();
    return false;
  }

  async function setDigest(doc, text) {
    try {
      await request('table_digest', {doc, text});
      part(`[data-k="edit-${CSS.escape(doc)}"]`)?.focus({preventScroll: true});
    } catch (error) {
      showError(error);
      refresh();
    }
  }

  function showGuard(then) {
    afterClose = then ?? null;
    const guard = part('.memory-guard');
    guard.hidden = false;
    part('[data-memory="guard-save"]').focus();
  }

  function closeThen(then) {
    if (dirtyFields().length) return showGuard(then);
    modal.close();
    then?.();
  }

  function goTo(item) {
    closeThen(() => {
      const message = $('message-' + item.at);
      if (!message || history[item.at]?.ts !== item.ts) {
        status.textContent = t('gone');
        return;
      }
      // The dialog gives focus back to its opener as it closes, so move afterwards.
      setTimeout(() => {
        message.scrollIntoView({block: 'center'});
        message.focus({preventScroll: true});
        message.classList.add('memory-flash');
        setTimeout(() => message.classList.remove('memory-flash'), 2200);
      });
    });
  }

  async function onClick(control) {
    const kind = control.dataset.memory;
    const value = control.dataset.n;
    if (kind === 'reload') return open();
    if (!loaded()) return;
    if (kind === 'save') await save(value);
    else if (kind === 'revert') revert(value);
    else if (kind === 'unpin') await unpin(value);
    else if (kind === 'goto') goTo(data.pins.find(item => item.id === value));
    else if (kind === 'edit') {
      editing.add('doc:' + value);
      update();
      part(`[data-input="${CSS.escape('doc:' + value)}"]`).focus();
    } else if (kind === 'expand') {
      if (!expanded.delete(value)) expanded.add(value);
      update();
    } else if (kind === 'forget') {
      if (confirmed(control, 'forgetSure')) await setDigest(value, '');
    } else if (kind === 'redo') {
      if (confirmed(control, 'redoSure')) await setDigest(value, null);
    } else if (kind === 'guard-stay') {
      part('.memory-guard').hidden = true;
      part(`[data-input="${CSS.escape(dirtyFields()[0] ?? 'instructions')}"]`)?.focus();
    } else if (kind === 'guard-drop') {
      for (const field of dirtyFields()) drafts.delete(draftKey(field));
      editing.clear();
      const then = afterClose;
      modal.close();
      then?.();
    } else if (kind === 'guard-save') {
      const then = afterClose;
      for (const field of dirtyFields()) {
        if (!await save(field)) {
          part('.memory-guard').hidden = true;
          return;
        }
      }
      modal.close();
      then?.();
    }
  }

  // Listening on the dialog runs before app.js's document handler, so closing can be held back.
  modal.addEventListener('click', event => {
    if (!isOpen()) return;
    if (event.target.closest('[data-action="dismiss"]')) {
      if (loaded() && part('.memory') && dirtyFields().length) {
        event.stopPropagation();
        showGuard();
      }
      return;
    }
    const control = event.target.closest('[data-memory]');
    if (control) onClick(control);
  });
  modal.addEventListener('cancel', event => {
    if (isOpen() && loaded() && part('.memory') && dirtyFields().length) {
      event.preventDefault();
      showGuard();
    }
  });
  modal.addEventListener('input', event => {
    const field = event.target.dataset?.input;
    if (!isOpen() || !field || !loaded()) return;
    if (event.target.value.trim() === saved(field)) drafts.delete(draftKey(field));
    else drafts.set(draftKey(field), event.target.value);
    const line = part(`[data-error="${CSS.escape(field)}"]`);
    if (line) line.hidden = true;
    updateFoot(field);
  });
  modal.addEventListener('keydown', event => {
    const field = event.target.dataset?.input;
    if (isOpen() && field && event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      save(field);
    }
  });
  modal.addEventListener('close', () => { if (!modal.open) editing.clear(); });
  window.addEventListener('beforeunload', event => { if (drafts.size) event.preventDefault(); });

  // The bar's labels and names follow the language setting.
  new MutationObserver(renderBar).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});

  window.agoraMemory = {reset, open, pin, isPinned, refresh};
})();
