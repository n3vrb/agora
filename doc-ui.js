(() => {
  'use strict';

  const MAX_SELECTED = 3;
  const MAX_FILE_BYTES = 12 * 1024 * 1024;
  const ALLOWED_EXTS = new Set(['pdf', 'txt', 'md', 'csv']);
  const ACCEPT_ATTR = '.pdf,.txt,.md,.csv,application/pdf,text/plain,text/markdown,text/csv';

  const STRINGS = {
    attachTip: ['Belge ekle veya seç', 'Attach or select documents'],
    attachActiveTip: ['Seçili belgeleri yönet', 'Manage selected documents'],
    modalTitle: ['Belgeler', 'Documents'],
    infoTitle: ['Yerel metin çıkarımı · Yalnızca ilgili bölümler paylaşılır', 'Local extraction · Only relevant extracts are shared'],
    infoBody: [
      'Belgeler bu masada paylaşılır ve metinleri cihazında yerel olarak çıkarılır. Dosyanın tamamı yerine yalnızca konuşmayla ilgili bölümler aktif karakterlere gönderilir. En fazla 3 belge seçebilirsin; seçimin kaldırana kadar korunur.',
      'Documents are shared at this table and their text is extracted locally on your device. Only relevant extracts—not the full file—go to active characters. Select up to 3 documents; your selection stays active until deselected.'
    ],
    dropTitle: ['Belge yükle veya buraya sürükle', 'Upload a document or drop it here'],
    dropHint: ['PDF, TXT, MD veya CSV · En fazla 12 MB', 'PDF, TXT, MD, or CSV · Up to 12 MB each'],
    chooseFile: ['Dosya seç', 'Choose file'],
    uploading: ['Yükleniyor ve yerel metin çıkarılıyor…', 'Uploading & extracting locally…'],
    listTitle: ['Masadaki belgeler', 'Table documents'],
    selectedLabel: ['Seçili', 'Selected'],
    loading: ['Belgeler yükleniyor…', 'Loading documents…'],
    empty: [
      'Bu masada henüz belge yok. Yukarıdan PDF, TXT, MD veya CSV dosyası yükleyebilirsin.',
      'No documents at this table yet. Upload a PDF, TXT, MD, or CSV file above.'
    ],
    clearSelection: ['Seçimi temizle', 'Clear selection'],
    done: ['Tamam', 'Done'],
    close: ['Kapat', 'Close'],
    deselectTip: ['Seçimden kaldır', 'Deselect'],
    manageTip: ['Belgeleri aç', 'Open documents'],
    deleteTip: ['Belgeyi masadan sil', 'Delete document from table'],
    confirmDelete: ['Sil', 'Delete'],
    cancel: ['Vazgeç', 'Cancel'],
    deleting: ['Siliniyor…', 'Deleting…'],
    pageOne: ['sayfa', 'page'],
    pageMany: ['sayfa', 'pages'],
    charMany: ['karakter', 'chars'],
    errType: [
      'Yalnızca PDF, TXT, MD veya CSV dosyaları desteklenir.',
      'Only PDF, TXT, MD, or CSV files are supported.'
    ],
    errSize: [
      'Dosya 12 MB sınırını aşıyor.',
      'File exceeds the 12 MB limit.'
    ],
    errEmpty: [
      'Boş dosya yüklenemez.',
      'Empty files cannot be uploaded.'
    ],
    errRead: [
      'Dosya okunamadı. Tekrar dene.',
      'Could not read the file. Please try again.'
    ],
    errNoGroup: [
      'Önce bir sohbet seç.',
      'Select a conversation first.'
    ],
    hintLimit: [
      'En fazla 3 belge seçebilirsin. Yenisini seçmek için önce birini kaldır.',
      'You can select up to 3 documents. Deselect one to choose another.'
    ],
    hintUploadedNotSelected: [
      'Belge masaya eklendi. En fazla 3 belge seçili olabileceği için otomatik seçilmedi.',
      'Document uploaded to this table. It was not auto-selected because 3 documents are already selected.'
    ],
    hintUploaded: [
      'Belge eklendi ve seçildi.',
      'Document uploaded and selected.'
    ],
    hintDeleted: [
      'Belge masadan silindi.',
      'Document deleted from this table.'
    ]
  };

  const ICONS = {
    paperclip: 'M21.44 11.05l-8.49 8.49a5.5 5.5 0 0 1-7.78-7.78l9.19-9.19a3.5 3.5 0 0 1 4.95 4.95l-9.2 9.19a1.5 1.5 0 0 1-2.12-2.12l8.49-8.48',
    x: 'M6 6l12 12M6 18 18 6',
    upload: 'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
    check: 'M5 13l4 4L19 7',
    trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
    shield: 'M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3zm-2.5 9.2 1.8 1.8 3.7-3.8'
  };

  let groupToken = 0;
  let loadRequestId = 0;
  let groupDocs = [];
  let docsLoaded = false;
  let docsLoading = false;
  let selectedIds = [];
  const docMeta = new Map(); // String(id) -> {id, name, pages, chars}
  let confirmDeleteKey = null;
  let deletingKey = null;
  let uploadingCount = 0;
  let modalError = '';
  let modalHint = '';

  let chipsEl = null;
  let attachBtn = null;
  let modalCloseBound = false;

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    }[ch]));
  }

  function svgIcon(name) {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
  }

  function getLang() {
    try {
      if (typeof language !== 'undefined' && language) {
        return language === 'en' ? 'en' : 'tr';
      }
    } catch (_) {}
    return document.documentElement.lang === 'en' ? 'en' : 'tr';
  }

  function t(key) {
    const entry = STRINGS[key];
    if (!entry) return key;
    return entry[getLang() === 'en' ? 1 : 0];
  }

  function getGroup() {
    try {
      if (typeof group !== 'undefined' && group) return group;
    } catch (_) {}
    return window.group ?? null;
  }

  function getModal() {
    try {
      if (typeof modal !== 'undefined' && modal) return modal;
    } catch (_) {}
    return document.getElementById('modal');
  }

  function isDocModalOpen() {
    const dialog = getModal();
    return !!(dialog && dialog.open && dialog.classList.contains('doc-modal'));
  }

  function docApi(actionName, payload = {}) {
    const fn = typeof api === 'function' ? api : window.api;
    if (typeof fn !== 'function') {
      return Promise.reject(new Error('API helper unavailable'));
    }
    const current = getGroup();
    const data = current && current.id != null
      ? { id: current.id, ...payload }
      : { ...payload };
    return fn(actionName, data);
  }

  function keyOf(id) {
    return String(id);
  }

  function getExt(filename) {
    const text = String(filename ?? '').trim();
    const dot = text.lastIndexOf('.');
    if (dot <= 0 || dot === text.length - 1) return '';
    return text.slice(dot + 1).toLowerCase();
  }

  function formatNumber(n) {
    const num = Number(n);
    if (!Number.isFinite(num)) return '0';
    return num.toLocaleString(getLang() === 'en' ? 'en-US' : 'tr-TR');
  }

  function formatStats(doc) {
    const parts = [];
    const pages = Number(doc?.pages);
    const chars = Number(doc?.chars);
    if (Number.isFinite(pages) && pages > 0) {
      parts.push(`${formatNumber(pages)} ${t(pages === 1 ? 'pageOne' : 'pageMany')}`);
    }
    if (Number.isFinite(chars) && chars > 0) {
      parts.push(`${formatNumber(chars)} ${t('charMany')}`);
    }
    return parts.join(' · ');
  }

  function normalizeDoc(raw) {
    if (!raw || raw.id == null) return null;
    return {
      id: raw.id,
      name: String(raw.name ?? ''),
      pages: raw.pages ?? 0,
      chars: raw.chars ?? 0
    };
  }

  function rememberDoc(doc) {
    if (!doc) return;
    docMeta.set(keyOf(doc.id), doc);
  }

  function isSelected(id) {
    const k = keyOf(id);
    return selectedIds.some(item => keyOf(item) === k);
  }

  function toggleSelect(id) {
    const k = keyOf(id);
    const idx = selectedIds.findIndex(item => keyOf(item) === k);
    modalError = '';
    modalHint = '';
    if (idx >= 0) {
      selectedIds.splice(idx, 1);
      render();
      if (isDocModalOpen()) renderModalBody();
      return;
    }
    if (selectedIds.length >= MAX_SELECTED) {
      modalHint = t('hintLimit');
      if (isDocModalOpen()) renderModalBody();
      return;
    }
    selectedIds.push(id);
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function deselectByKey(targetKey) {
    const next = selectedIds.filter(item => keyOf(item) !== targetKey);
    if (next.length === selectedIds.length) return;
    selectedIds = next;
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function clearSelected() {
    if (!selectedIds.length) return;
    selectedIds = [];
    modalError = '';
    modalHint = '';
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = typeof reader.result === 'string' ? reader.result : '';
        const comma = result.indexOf(',');
        if (comma < 0) {
          reject(new Error(t('errRead')));
          return;
        }
        resolve(result.slice(comma + 1));
      };
      reader.onerror = () => reject(new Error(t('errRead')));
      reader.readAsDataURL(file);
    });
  }

  function validateFile(file) {
    const ext = getExt(file?.name);
    if (!ALLOWED_EXTS.has(ext)) return t('errType');
    if (!file || file.size <= 0) return t('errEmpty');
    if (file.size > MAX_FILE_BYTES) return t('errSize');
    return '';
  }

  function upsertGroupDoc(doc) {
    const k = keyOf(doc.id);
    rememberDoc(doc);
    const idx = groupDocs.findIndex(item => keyOf(item.id) === k);
    if (idx >= 0) {
      groupDocs[idx] = doc;
    } else {
      groupDocs.unshift(doc);
    }
  }

  async function handleFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    if (!getGroup()) {
      modalError = t('errNoGroup');
      if (isDocModalOpen()) renderModalBody();
      return;
    }

    const token = groupToken;
    modalError = '';
    modalHint = '';

    for (const file of files) {
      if (token !== groupToken) return;
      const err = validateFile(file);
      if (err) {
        modalError = `${file.name}: ${err}`;
        if (isDocModalOpen()) renderModalBody();
        continue;
      }

      uploadingCount++;
      if (isDocModalOpen()) renderModalBody();

      try {
        const base64 = await readFileBase64(file);
        if (token !== groupToken) return;
        const uploaded = normalizeDoc(await docApi('doc_upload', {
          name: file.name,
          data: base64
        }));
        if (token !== groupToken) return;
        if (uploaded) {
          upsertGroupDoc(uploaded);
          docsLoaded = true;
          if (!isSelected(uploaded.id)) {
            if (selectedIds.length < MAX_SELECTED) {
              selectedIds.push(uploaded.id);
              modalHint = t('hintUploaded');
            } else {
              modalHint = t('hintUploadedNotSelected');
            }
          }
          render();
        }
      } catch (e) {
        if (token !== groupToken) return;
        modalError = e?.message || t('errRead');
      } finally {
        if (token === groupToken) {
          uploadingCount = Math.max(0, uploadingCount - 1);
          if (isDocModalOpen()) renderModalBody();
        }
      }
    }
  }

  async function confirmDelete(targetKey) {
    if (!getGroup() || deletingKey) return;
    const doc = groupDocs.find(item => keyOf(item.id) === targetKey);
    if (!doc) return;

    const token = groupToken;
    deletingKey = targetKey;
    modalError = '';
    modalHint = '';
    if (isDocModalOpen()) renderModalBody();

    try {
      await docApi('doc_delete', { doc: doc.id });
      if (token !== groupToken) return;
      groupDocs = groupDocs.filter(item => keyOf(item.id) !== targetKey);
      selectedIds = selectedIds.filter(item => keyOf(item) !== targetKey);
      docMeta.delete(targetKey);
      confirmDeleteKey = null;
      modalHint = t('hintDeleted');
      render();
    } catch (e) {
      if (token !== groupToken) return;
      modalError = e?.message || t('errRead');
    } finally {
      if (token === groupToken) {
        deletingKey = null;
        if (isDocModalOpen()) renderModalBody();
      }
    }
  }

  async function refreshDocs() {
    if (!getGroup()) return;
    const token = groupToken;
    const req = ++loadRequestId;
    docsLoading = true;
    modalError = '';
    if (isDocModalOpen()) renderModalBody();

    try {
      const response = await docApi('docs');
      if (token !== groupToken || req !== loadRequestId) return;
      const list = Array.isArray(response)
        ? response
        : (Array.isArray(response?.docs) ? response.docs : []);
      groupDocs = list.map(normalizeDoc).filter(Boolean);
      const validKeys = new Set();
      for (const doc of groupDocs) {
        rememberDoc(doc);
        validKeys.add(keyOf(doc.id));
      }
      selectedIds = selectedIds
        .filter(id => validKeys.has(keyOf(id)))
        .slice(0, MAX_SELECTED);
      docsLoaded = true;
      render();
    } catch (e) {
      if (token !== groupToken || req !== loadRequestId) return;
      modalError = e?.message || t('errRead');
    } finally {
      if (token === groupToken && req === loadRequestId) {
        docsLoading = false;
        if (isDocModalOpen()) renderModalBody();
      }
    }
  }

  function renderDocItem(doc) {
    const k = keyOf(doc.id);
    const selected = isSelected(doc.id);
    const capped = !selected && selectedIds.length >= MAX_SELECTED;
    const isConfirming = confirmDeleteKey === k;
    const isDeleting = deletingKey === k;
    const ext = getExt(doc.name) || 'DOC';
    const stats = formatStats(doc);
    const safeKey = escapeHtml(k);
    const safeName = escapeHtml(doc.name);
    const safeExt = escapeHtml(ext);

    let actionsHtml;
    if (isDeleting) {
      actionsHtml = `<small>${escapeHtml(t('deleting'))}</small>`;
    } else if (isConfirming) {
      actionsHtml = `
        <button type="button" class="danger doc-confirm-btn" data-doc-action="confirm-delete" data-doc-id="${safeKey}">${escapeHtml(t('confirmDelete'))}</button>
        <button type="button" class="secondary doc-cancel-btn" data-doc-action="cancel-delete" data-doc-id="${safeKey}">${escapeHtml(t('cancel'))}</button>`;
    } else {
      actionsHtml = `
        <button type="button" class="icon doc-delete-btn" data-doc-action="ask-delete" data-doc-id="${safeKey}" title="${escapeHtml(t('deleteTip'))}" aria-label="${escapeHtml(t('deleteTip') + ': ' + doc.name)}">${svgIcon('trash')}</button>`;
    }

    return `<div class="doc-item${selected ? ' is-selected' : ''}${capped ? ' is-capped' : ''}">
      <button type="button" class="doc-item-toggle" data-doc-action="toggle" data-doc-id="${safeKey}" aria-pressed="${selected ? 'true' : 'false'}" ${isDeleting ? 'disabled' : ''}>
        <span class="doc-check" aria-hidden="true">${svgIcon('check')}</span>
        <span class="doc-item-meta">
          <span class="doc-item-name">
            <span class="doc-ext">${safeExt}</span>
            <strong title="${safeName}">${safeName}</strong>
          </span>
          ${stats ? `<small>${escapeHtml(stats)}</small>` : ''}
        </span>
      </button>
      <div class="doc-item-actions">${actionsHtml}</div>
    </div>`;
  }

  function buildModalBodyHtml() {
    const count = selectedIds.length;
    const counterClass = count >= MAX_SELECTED ? ' is-full' : count > 0 ? ' is-active' : '';
    const isUploading = uploadingCount > 0;

    let listHtml;
    if (docsLoading && !docsLoaded) {
      listHtml = `<p class="notice" role="status">${escapeHtml(t('loading'))}</p>`;
    } else if (!groupDocs.length) {
      listHtml = `<p class="notice">${escapeHtml(t('empty'))}</p>`;
    } else {
      listHtml = groupDocs.map(renderDocItem).join('');
    }

    return `<div class="doc-modal-body">
      <div class="doc-info">
        <span class="doc-info-icon">${svgIcon('shield')}</span>
        <div class="doc-info-copy">
          <strong>${escapeHtml(t('infoTitle'))}</strong>
          <p>${escapeHtml(t('infoBody'))}</p>
        </div>
      </div>

      <div class="doc-dropzone${isUploading ? ' uploading' : ''}" id="doc-dropzone">
        <div class="doc-dropzone-lead">
          <span class="doc-dropzone-icon">${svgIcon('upload')}</span>
          <div class="doc-dropzone-text">
            <strong>${escapeHtml(isUploading ? t('uploading') : t('dropTitle'))}</strong>
            <small>${escapeHtml(t('dropHint'))}</small>
          </div>
        </div>
        <button type="button" class="secondary doc-upload-btn" data-doc-action="pick" ${isUploading ? 'disabled' : ''}>${escapeHtml(t('chooseFile'))}</button>
        <input type="file" id="doc-file-input" accept="${ACCEPT_ATTR}" multiple hidden>
      </div>

      ${modalError ? `<p class="form-error" role="alert">${escapeHtml(modalError)}</p>` : ''}
      ${modalHint ? `<p class="doc-feedback doc-hint" role="status">${escapeHtml(modalHint)}</p>` : ''}

      <div class="doc-list-head">
        <h3>${escapeHtml(t('listTitle'))}</h3>
        <span class="doc-counter${counterClass}">${escapeHtml(t('selectedLabel'))}: ${count} / ${MAX_SELECTED}</span>
      </div>

      <div class="doc-list">${listHtml}</div>

      <div class="form-actions doc-footer">
        ${count > 0 ? `<button type="button" class="secondary" data-doc-action="clear-all">${escapeHtml(t('clearSelection'))}</button>` : ''}
        <div class="doc-footer-right">
          <button type="button" class="primary" data-doc-action="close-modal">${escapeHtml(t('done'))}</button>
        </div>
      </div>
    </div>`;
  }

  function bindModalEvents() {
    const dialog = getModal();
    if (!dialog) return;

    const fileInput = dialog.querySelector('#doc-file-input');
    if (fileInput) {
      fileInput.addEventListener('change', ev => {
        const picked = ev.target.files;
        if (picked && picked.length) {
          handleFiles(picked);
        }
        ev.target.value = '';
      });
    }

    const dropzone = dialog.querySelector('#doc-dropzone');
    if (dropzone) {
      dropzone.addEventListener('dragover', ev => {
        ev.preventDefault();
        dropzone.classList.add('dragover');
      });
      dropzone.addEventListener('dragleave', ev => {
        if (!dropzone.contains(ev.relatedTarget)) {
          dropzone.classList.remove('dragover');
        }
      });
      dropzone.addEventListener('drop', ev => {
        ev.preventDefault();
        dropzone.classList.remove('dragover');
        if (uploadingCount > 0) return;
        if (ev.dataTransfer?.files?.length) {
          handleFiles(ev.dataTransfer.files);
        }
      });
    }
  }

  function renderModalBody() {
    const dialog = getModal();
    if (!dialog || !dialog.classList.contains('doc-modal')) return;
    const active = document.activeElement;
    const focusAction = active && dialog.contains(active) ? active.dataset?.docAction : '';
    const focusId = active && dialog.contains(active) ? active.dataset?.docId : '';

    const titleEl = dialog.querySelector('#modal-title');
    if (titleEl) titleEl.textContent = t('modalTitle');
    const content = dialog.querySelector('.modal-content');
    if (!content) return;
    content.innerHTML = buildModalBodyHtml();
    bindModalEvents();

    if (focusAction) {
      let nextAction = focusAction;
      if (focusAction === 'ask-delete') nextAction = 'confirm-delete';
      else if (focusAction === 'cancel-delete') nextAction = 'ask-delete';
      const candidates = content.querySelectorAll(`[data-doc-action="${nextAction}"]`);
      const target = focusId
        ? Array.from(candidates).find(el => el.dataset.docId === focusId)
        : candidates[0];
      if (target && !target.disabled) target.focus({ preventScroll: true });
    }
  }

  function openModal() {
    if (!getGroup()) return;
    const dialog = getModal();
    if (!dialog) return;

    confirmDeleteKey = null;
    modalError = '';
    modalHint = '';

    if (typeof setModal === 'function') {
      setModal(t('modalTitle'), buildModalBodyHtml(), 'doc-modal');
    } else {
      dialog.className = 'doc-modal';
      dialog.innerHTML = `<div class="modal-head"><h2 id="modal-title">${escapeHtml(t('modalTitle'))}</h2><button type="button" class="icon" data-doc-action="close-modal" title="${escapeHtml(t('close'))}" aria-label="${escapeHtml(t('close'))}">${svgIcon('x')}</button></div><div class="modal-content">${buildModalBodyHtml()}</div>`;
      if (!dialog.open) dialog.showModal();
    }

    bindModalEvents();
    ensureModalCloseListener();
    refreshDocs();
  }

  function ensureModalCloseListener() {
    if (modalCloseBound) return;
    const dialog = getModal();
    if (!dialog) return;
    modalCloseBound = true;
    dialog.addEventListener('close', () => {
      confirmDeleteKey = null;
      modalError = '';
      modalHint = '';
    });
  }

  function ensureDom() {
    const composer = document.getElementById('composer');
    const line = document.getElementById('line');
    if (!composer || !line) return false;

    if (!chipsEl || !chipsEl.isConnected) {
      chipsEl = document.getElementById('doc-chips');
      if (!chipsEl) {
        chipsEl = document.createElement('div');
        chipsEl.id = 'doc-chips';
        chipsEl.className = 'doc-chips';
        chipsEl.hidden = true;
        const quoteEl = document.getElementById('quote');
        if (quoteEl && quoteEl.parentNode === composer) {
          quoteEl.insertAdjacentElement('afterend', chipsEl);
        } else {
          composer.insertBefore(chipsEl, composer.firstChild);
        }
      }
    }

    if (!attachBtn || !attachBtn.isConnected) {
      attachBtn = document.getElementById('doc-attach');
      if (!attachBtn) {
        attachBtn = document.createElement('button');
        attachBtn.type = 'button';
        attachBtn.id = 'doc-attach';
        attachBtn.className = 'doc-attach';
        attachBtn.dataset.docAction = 'open';
        const spacer = line.querySelector('.composer-spacer');
        if (spacer) {
          line.insertBefore(attachBtn, spacer);
        } else {
          line.appendChild(attachBtn);
        }
      }
    }

    ensureModalCloseListener();
    return true;
  }

  function render() {
    if (!ensureDom()) return;

    const count = selectedIds.length;
    const tipText = count > 0
      ? `${t('attachActiveTip')} (${count}/${MAX_SELECTED})`
      : t('attachTip');

    attachBtn.title = tipText;
    attachBtn.setAttribute('aria-label', tipText);
    attachBtn.setAttribute('aria-haspopup', 'dialog');
    attachBtn.classList.toggle('has-docs', count > 0);
    attachBtn.innerHTML = svgIcon('paperclip') +
      (count > 0 ? `<span class="doc-badge" aria-hidden="true">${count}</span>` : '');

    if (!count) {
      chipsEl.innerHTML = '';
      chipsEl.hidden = true;
      return;
    }

    chipsEl.hidden = false;
    chipsEl.innerHTML = selectedIds.slice(0, MAX_SELECTED).map(id => {
      const k = keyOf(id);
      const doc = docMeta.get(k) || groupDocs.find(item => keyOf(item.id) === k) || { id, name: k };
      const ext = getExt(doc.name) || 'DOC';
      const stats = formatStats(doc);
      const fullTip = stats ? `${doc.name} · ${stats}` : doc.name;
      const safeKey = escapeHtml(k);
      return `<span class="doc-chip">
        <button type="button" class="doc-chip-main" data-doc-action="open" title="${escapeHtml(fullTip)}" aria-label="${escapeHtml(t('manageTip') + ': ' + doc.name)}">
          <span class="doc-ext">${escapeHtml(ext)}</span>
          <span class="doc-chip-name">${escapeHtml(doc.name)}</span>
        </button>
        <button type="button" class="doc-chip-remove" data-doc-action="deselect" data-doc-id="${safeKey}" title="${escapeHtml(t('deselectTip'))}" aria-label="${escapeHtml(t('deselectTip') + ': ' + doc.name)}">${svgIcon('x')}</button>
      </span>`;
    }).join('');
  }

  function reset() {
    groupToken++;
    loadRequestId++;
    groupDocs = [];
    docsLoaded = false;
    docsLoading = false;
    selectedIds = [];
    docMeta.clear();
    confirmDeleteKey = null;
    deletingKey = null;
    uploadingCount = 0;
    modalError = '';
    modalHint = '';

    if (isDocModalOpen()) {
      const dialog = getModal();
      if (dialog) dialog.close();
    }
    render();
  }

  function ids() {
    return selectedIds.slice(0, MAX_SELECTED);
  }

  function handleDocClick(event) {
    const control = event.target.closest('[data-doc-action]');
    if (!control) return;
    const act = control.dataset.docAction;
    const docId = control.dataset.docId ?? '';

    switch (act) {
      case 'open':
        openModal();
        return;
      case 'deselect':
        deselectByKey(docId);
        return;
      case 'pick': {
        const inputEl = getModal()?.querySelector('#doc-file-input');
        if (inputEl) inputEl.click();
        return;
      }
      case 'toggle': {
        const found = groupDocs.find(item => keyOf(item.id) === docId);
        if (found) toggleSelect(found.id);
        return;
      }
      case 'ask-delete':
        confirmDeleteKey = docId;
        modalError = '';
        modalHint = '';
        if (isDocModalOpen()) renderModalBody();
        return;
      case 'cancel-delete':
        confirmDeleteKey = null;
        if (isDocModalOpen()) renderModalBody();
        return;
      case 'confirm-delete':
        confirmDelete(docId);
        return;
      case 'clear-all':
        clearSelected();
        return;
      case 'close-modal': {
        const dialog = getModal();
        if (dialog && dialog.open) dialog.close();
        return;
      }
    }
  }

  function init() {
    render();
    document.addEventListener('click', handleDocClick);

    const observer = new MutationObserver(() => {
      render();
      if (isDocModalOpen()) renderModalBody();
    });
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['lang']
    });
  }

  window.agoraDocs = {
    reset,
    ids,
    render
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
