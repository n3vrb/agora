(() => {
  'use strict';

  const MAX_SELECTED = 10;
  const MAX_FILE_BYTES = 50 * 1024 * 1024;
  const MAX_PARALLEL_UPLOADS = 2;
  const READ_CHUNK = 3 * 256 * 1024; // a multiple of 3, so base64 pieces can be joined
  const IMAGE_EXTS = new Set(['jpg', 'jpeg', 'png', 'webp']);
  const OLD_OFFICE_EXTS = new Set(['doc', 'xls', 'ppt']);
  const ALLOWED_EXTS = new Set(['pdf', 'docx', 'pptx', 'xlsx', 'txt', 'md', 'csv', 'jpg', 'jpeg', 'png', 'webp']);
  const IMAGE_MIME_TO_EXT = {
    'image/jpeg': 'jpg',
    'image/jpg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp'
  };
  const ACCEPT_ATTR = '.pdf,.docx,.pptx,.xlsx,.doc,.ppt,.xls,.txt,.md,.csv,.jpg,.jpeg,.png,.webp,application/pdf,text/plain,text/markdown,text/csv,image/jpeg,image/png,image/webp';
  const VISION_MODES = ['eco', 'direct', 'council'];
  const SAFE_IMAGE_DATA_URL_RE = /^data:image\/(?:png|jpeg|webp);base64,[\w+/=]+$/;

  const STRINGS = {
    attachTip: ['Belge veya görsel ekle', 'Attach documents or images'],
    attachActiveTip: ['Seçili ekleri yönet', 'Manage selected attachments'],
    modalTitle: ['Belgeler, görseller ve bağlantılar', 'Documents, images and links'],
    infoTitle: ['Dosyaların bu bilgisayarda saklanır', 'Your files are stored on this computer'],
    infoLocal: [
      'Dosyalar burada okunur; taranmış sayfalar için de bu bilgisayardaki OCR kullanılır. Modellere yalnızca Gönder’e bastıktan sonra, sohbet için gereken metin ve seçtiğin moda göre görseller gider.',
      'Files are read here, and scanned pages use this computer’s OCR. Models get only the text a chat needs, and images according to the chosen mode, after you press Send.'
    ],
    infoSummary: [
      'İlk mesajdan sonra her dosya, masadaki karakterlerden birinin modeliyle bir kez özetlenir; özet masanın hafızasında kalır.',
      'After your first message, each file is summarized once by the model of one character at this table; the summary stays in the table’s memory.'
    ],
    infoLinks: [
      'Bağlantılar doğrudan bu bilgisayardan açılır. Oturum açmayı gerektiren sayfalar okunamaz.',
      'Links are fetched directly from this computer. Pages that need signing in can’t be read.'
    ],
    dropTitle: ['Dosya bırak, seç ya da Ctrl+V ile yapıştır', 'Drop, choose or paste (Ctrl+V) files'],
    dropHint: [
      'PDF, Word, Excel, PowerPoint, metin, CSV, görsel · Dosya başına 50 MB · Mesaj başına 10',
      'PDF, Word, Excel, PowerPoint, text, CSV, images · 50 MB each · 10 per message'
    ],
    chooseFile: ['Dosya seç', 'Choose file'],
    chatDropTitle: ['Bu masaya eklemek için bırak', 'Drop to attach to this table'],
    chatDropHint: [
      'PDF, Word, Excel, PowerPoint, metin, CSV, görsel · 50 MB’a kadar',
      'PDF, Word, Excel, PowerPoint, text, CSV, images · up to 50 MB'
    ],
    listTitle: ['Masadaki ekler', 'Table attachments'],
    selectedLabel: ['Seçili', 'Selected'],
    loading: ['Ekler yükleniyor…', 'Loading attachments…'],
    empty: [
      'Bu masada henüz ek yok. Dosya ya da web bağlantısı ekleyebilir, sohbete sürükleyip bırakabilirsin.',
      'No attachments at this table yet. Add a file or a web link, or drop one onto the chat.'
    ],
    clearSelection: ['Seçimi temizle', 'Clear selection'],
    done: ['Tamam', 'Done'],
    close: ['Kapat', 'Close'],
    deselectTip: ['Seçimden kaldır', 'Deselect'],
    manageTip: ['Ekleri yönet', 'Manage attachments'],
    previewTip: ['Görseli önizle', 'Preview image'],
    previewTitle: ['Görsel önizleme', 'Image preview'],
    closePreview: ['Önizlemeyi kapat', 'Close preview'],
    previewLocalNote: [
      'Yerel önizleme · Gönder’e basana kadar buluta gönderilmez',
      'Local preview · Not sent to the cloud until you press Send'
    ],
    deleteTip: ['Eki masadan sil', 'Delete attachment from table'],
    confirmDelete: ['Sil', 'Delete'],
    cancel: ['Vazgeç', 'Cancel'],
    deleting: ['Siliniyor…', 'Deleting…'],
    pageOne: ['sayfa', 'page'],
    pageMany: ['sayfa', 'pages'],
    charMany: ['karakter', 'chars'],
    visualOne: ['görsel', 'visual'],
    visualMany: ['görsel', 'visuals'],
    imageLabel: ['Görsel', 'Image'],
    screenshotPrefix: ['ekran-goruntusu', 'screenshot'],
    visionModeLabel: ['Görsel modu', 'Vision mode'],
    visionEco: ['Ekonomik', 'Eco'],
    visionDirect: ['Doğrudan', 'Direct'],
    visionCouncil: ['Konsey', 'Council'],
    visionHighUsage: ['Yüksek kullanım', 'High usage'],
    visionEcoTip: [
      'Varsayılan · Dengeli kullanım; Gönder’e basana kadar buluta gönderilmez',
      'Default · Balanced usage; stays local until you press Send'
    ],
    visionDirectTip: [
      'Görselleri @etiket veya yanıtla (reply) hedeflenen karaktere doğrudan gönderir',
      'Sends visuals directly to the character targeted via @mention or reply'
    ],
    visionCouncilTip: [
      'Yüksek kullanım · Görselleri aktif karakterlerle ayrı ayrı ve bağımsız paylaşır',
      'High usage · Shares visuals independently with each active character'
    ],
    visionEcoDesc: [
      'Görseller Gönder’e basana kadar buluta gönderilmez. Metni okunabilen sayfalar yalnızca görselini sorduğunda incelenir; sonradan tek karaktere doğrudan inceletmek için /incele veya "@Feynman sen de bir incele" yazabilirsin.',
      'Visuals stay local until you press Send. Pages with readable text are inspected as images only when you ask about their visuals; later, use /incele or natural phrasing like "@Feynman sen de bir incele" to have a character inspect directly.'
    ],
    visionDirectDesc: [
      'Doğrudan mod: Görseller @etiket veya yanıtla (reply) hedeflediğin karaktere gider. Örn: /incele veya "@Feynman sen de bir incele". Gönderimden sonra Ekonomik moda döner.',
      'Direct mode: Targets via @mention or reply so that character inspects the visuals directly. E.g. /incele or "@Feynman sen de bir incele". Resets to Eco after sending.'
    ],
    visionCouncilDesc: [
      'Yüksek kullanım · Konsey modu: Görseller masadaki aktif karakterlerle ayrı ayrı paylaşılır ve daha fazla model kotası harcar. Gönderimden sonra Ekonomik moda döner.',
      'High usage · Council mode: Shares images independently with each active character (explicit high usage). Resets to Eco after sending.'
    ],
    visionModelLabel: ['Görsel modeli', 'Vision model'],
    visionModelAuto: ['Otomatik', 'Auto'],
    visionModelChange: ['Değiştir', 'Change'],
    visionModelTip: [
      'Görsel modeli tercihini aç (Ayarlar → Modeller)',
      'Open vision model preference (Settings → Models)'
    ],
    inspectBtn: ['/incele', '/incele'],
    inspectTip: ['Mesaja /incele ekle', 'Insert /incele into message'],
    dismissNotice: ['Bildirimi kapat', 'Dismiss notice'],
    errType: [
      'Bu dosya türü desteklenmiyor. PDF, Word, Excel, PowerPoint, TXT, MD, CSV veya görsel ekle.',
      'This file type isn’t supported. Add PDF, Word, Excel, PowerPoint, TXT, MD, CSV or an image.'
    ],
    errOldOffice: [
      'Eski Office biçimi okunamıyor. Dosyayı açıp yeni biçimde kaydet (.docx, .xlsx, .pptx) ve tekrar ekle.',
      'The old Office format can’t be read. Open the file, save it in the new format (.docx, .xlsx, .pptx) and add it again.'
    ],
    errImageCorrupt: [
      'Dosya geçerli bir JPG, PNG veya WebP görseli değil.',
      'File is not a valid JPG, PNG, or WebP image.'
    ],
    errSize: ['Dosya 50 MB sınırını aşıyor.', 'File exceeds the 50 MB limit.'],
    errEmpty: ['Boş dosya yüklenemez.', 'Empty files cannot be uploaded.'],
    errRead: ['Dosya okunamadı. Tekrar dene.', 'Could not read the file. Please try again.'],
    errUpload: ['Yüklenemedi. Uygulamanın açık olduğunu kontrol edip tekrar dene.', 'Upload failed. Check that the app is running and try again.'],
    errNoGroup: ['Önce bir sohbet seç.', 'Select a conversation first.'],
    errUrl: ['Geçerli bir web adresi yaz (https://…).', 'Enter a valid web address (https://…).'],
    hintLimit: [
      'Mesaj başına en fazla 10 ek seçebilirsin. Önce birini kaldır.',
      'You can select up to 10 attachments per message. Deselect one first.'
    ],
    hintUploadedNotSelected: [
      'Masaya eklendi. 10 ek zaten seçili olduğu için seçilmedi.',
      'Added to this table. Not selected because 10 attachments already are.'
    ],
    hintUploaded: ['Eklendi ve seçildi. Gönder’e basınca kullanılır.', 'Attached and selected. Used when you press Send.'],
    hintPasted: ['Ekran görüntüsü eklendi ve seçildi.', 'Screenshot attached and selected.'],
    hintRemembered: [
      'Dosyalar artık masanın hafızasında. Sonraki mesajlarda tekrar eklemene gerek yok.',
      'This table now remembers the files. You don’t need to attach them again.'
    ],
    hintDeleted: ['Ek masadan silindi.', 'Attachment deleted from this table.'],
    hintReplaced: ['Eski dosya yenisiyle değiştirildi.', 'The old file was replaced.'],
    hintCancelled: ['Yükleme iptal edildi.', 'Upload cancelled.'],
    hintPastedUrl: ['Bağlantı panodan alındı. Eklemek için “Bağlantıyı ekle”ye bas.', 'Link taken from the clipboard. Press “Add link” to add it.'],
    hintLinkAdded: ['Bağlantı eklendi ve seçildi.', 'Link added and selected.'],
    hintLinkUpdated: ['Sayfanın kopyası yenilendi.', 'The stored copy of the page was refreshed.'],
    uploadsLabel: ['Yüklemeler', 'Uploads'],
    stQueued: ['Sırada', 'Waiting'],
    stChecking: ['Kontrol ediliyor…', 'Checking…'],
    stReading: ['Hazırlanıyor…', 'Preparing…'],
    stSending: ['Yükleniyor', 'Uploading'],
    stProcessing: ['İşleniyor…', 'Processing…'],
    stDuplicate: ['Bu dosya zaten masada; var olan seçildi.', 'This file is already at the table; the existing one was selected.'],
    stDuplicateFull: ['Bu dosya zaten masada.', 'This file is already at the table.'],
    conflictTitle: ['Aynı adda başka bir dosya var', 'Another file with this name exists'],
    conflictReplace: ['Değiştir', 'Replace'],
    conflictBoth: ['İkisini de tut', 'Keep both'],
    cancelUpload: ['Yüklemeyi iptal et', 'Cancel upload'],
    cancelLocked: ['Değiştirme tamamlanıyor, iptal edilemez', 'Replacement is finishing and can’t be cancelled'],
    retry: ['Tekrar dene', 'Retry'],
    linkLabel: ['Web sayfası ekle', 'Add a web page'],
    linkAdd: ['Bağlantıyı ekle', 'Add link'],
    linkBusy: ['Sayfa okunuyor…', 'Reading page…'],
    linkNote: [
      'Herkese açık sayfalar okunur. Oturum açmayı gerektiren sayfalar okunamaz.',
      'Public pages are read. Pages that need signing in can’t be read.'
    ],
    refreshTip: ['Sayfayı yeniden oku', 'Read the page again'],
    copyTip: ['Başka masaya kopyala', 'Copy to another table'],
    copyTarget: ['Hedef masa', 'Target table'],
    copyDo: ['Kopyala', 'Copy'],
    copyBusy: ['Kopyalanıyor…', 'Copying…'],
    copyNone: ['Kopyalanacak başka masa yok.', 'There is no other table to copy to.'],
    copyDone: ['Kopyalandı:', 'Copied to'],
    copyExists: ['Bu dosya zaten orada:', 'Already at'],
    directChat: ['özel', 'direct'],
    moreBtn: ['Kalanını da işle', 'Process the rest'],
    moreBusy: ['İşleniyor…', 'Processing…'],
    partial: ['Dosyanın bir kısmı işlenmedi.', 'Part of the file was not processed.'],
    slideOne: ['slayt', 'slide'],
    slideMany: ['slayt', 'slides'],
    sheetOne: ['sayfa', 'sheet'],
    sheetMany: ['sayfa', 'sheets'],
    linkBadge: ['WEB', 'WEB'],
    visionShort: ['Görsel', 'Images'],
    visionToggleTip: ['Görsel modu ayrıntıları', 'Vision mode details']
  };

  const ICONS = {
    paperclip: 'M21.44 11.05l-8.49 8.49a5.5 5.5 0 0 1-7.78-7.78l9.19-9.19a3.5 3.5 0 0 1 4.95 4.95l-9.2 9.19a1.5 1.5 0 0 1-2.12-2.12l8.49-8.48',
    x: 'M6 6l12 12M6 18 18 6',
    upload: 'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
    check: 'M5 13l4 4L19 7',
    trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
    shield: 'M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3zm-2.5 9.2 1.8 1.8 3.7-3.8',
    image: 'M4 5h16v14H4zM9 10a1.5 1.5 0 1 0 .01 0M5 17l4.5-4.5 3 3 2.5-2.5L19 17',
    eye: 'M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6-10-6-10-6Zm10-2.5a2.5 2.5 0 1 0 .01 0',
    sliders: 'M4 7h10m4 0h2M4 17h4m4 0h8M14 5v4M8 15v4',
    alert: 'M12 4 3 19h18L12 4Zm0 5.5v4.5m0 3h.01',
    file: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
    slides: 'M3 5h18v11H3zM12 16v4m-4 0h8',
    grid: 'M4 5h16v14H4zM4 10h16M4 15h16M10 5v14',
    link: 'M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-6-.5l-3 3A4 4 0 0 0 10.700 18.200l1-1',
    refresh: 'M20 11a8 8 0 0 0-14-4L4 9m0-5v5h5M4 13a8 8 0 0 0 14 4l2-2m0 5v-5h-5',
    copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
    chevron: 'M8 10l4 4 4-4'
  };

  let groupToken = 0;
  let loadRequestId = 0;
  let groupDocs = [];
  let docsLoaded = false;
  let docsLoading = false;
  let selectedIds = [];
  const docMeta = new Map(); // String(id) -> {id, name, pages, chars, visual_count, isImage, preview}
  const docPreviews = new Map(); // String(id) -> {url, owned, width, height}
  let confirmDeleteKey = null;
  let deletingKey = null;
  let previewKey = null;
  let uploads = []; // every table's running, waiting and failed uploads
  let uploadSeq = 0;
  const storedHashes = new Set(); // "group:sha" stored by this page, so a cancel never removes them
  let linkDraft = '';
  let linkBusy = false;
  let linkError = '';
  let refreshingKey = null;
  let copyKey = null;
  let copyTarget = '';
  let copyBusy = false;
  const moreBusy = new Set();
  let infoOpen = false;
  let visionOpen = false;
  let noticeDocKey = null; // the inline notice offers "process the rest" for this file
  let modalError = '';
  let modalHint = '';
  let inlineNotice = '';
  let inlineNoticeKind = ''; // 'info' | 'error' | 'busy'
  let inlineNoticeTimer = null;
  let currentVisionMode = 'eco';
  let chatDragDepth = 0;
  let pasteSeq = 0;

  let chipsEl = null;
  let trayEl = null;
  let uploadsEl = null;
  let visionBarEl = null;
  let inlineNoticeEl = null;
  let attachBtn = null;
  let dropOverlayEl = null;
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

  function isPreviewModalOpen() {
    const dialog = getModal();
    return !!(dialog && dialog.open && dialog.classList.contains('doc-preview-modal'));
  }

  function isOtherModalOpen() {
    if (window.agoraVision?.isOtherModalOpen) return window.agoraVision.isOtherModalOpen();
    const dialog = getModal();
    return !!(dialog && dialog.open && !dialog.classList.contains('doc-modal') && !dialog.classList.contains('doc-preview-modal'));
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

  function isImageExt(ext) {
    return IMAGE_EXTS.has(String(ext ?? '').toLowerCase());
  }

  function safeImageDataUrl(value) {
    return typeof value === 'string' && SAFE_IMAGE_DATA_URL_RE.test(value) ? value : '';
  }

  function formatNumber(n) {
    const num = Number(n);
    if (!Number.isFinite(num)) return '0';
    return num.toLocaleString(getLang() === 'en' ? 'en-US' : 'tr-TR');
  }

  function isVisualDoc(doc) {
    if (!doc) return false;
    return !!(doc.isImage || (doc.kind !== 'link' && isImageExt(getExt(doc.name))) || Number(doc.visual_count) > 0);
  }

  function docByKey(k) {
    return docMeta.get(k) || groupDocs.find(item => keyOf(item.id) === k) || null;
  }

  function hasSelectedVisuals() {
    return selectedIds.some(id => isVisualDoc(docByKey(keyOf(id))));
  }

  function getPreviewEntry(k) {
    const local = docPreviews.get(k);
    if (local && local.url) return local;
    const meta = docByKey(k);
    if (meta && meta.preview) {
      return { url: meta.preview, owned: false, width: 0, height: 0 };
    }
    return null;
  }

  function getPreviewUrl(k) {
    return getPreviewEntry(k)?.url || '';
  }

  function setLocalPreview(k, file) {
    revokePreview(k);
    const url = URL.createObjectURL(file);
    const entry = { url, owned: true, width: 0, height: 0 };
    docPreviews.set(k, entry);
    const token = groupToken;
    const img = new Image();
    img.onload = () => {
      if (token !== groupToken || docPreviews.get(k) !== entry) return;
      entry.width = img.naturalWidth || 0;
      entry.height = img.naturalHeight || 0;
      if (isDocModalOpen() && previewKey === k) renderModalBody();
      else if (isPreviewModalOpen() && previewKey === k) openPreviewModal(k);
    };
    img.src = url;
  }

  function revokePreview(k) {
    const prev = docPreviews.get(k);
    if (prev && prev.owned && prev.url) {
      try { URL.revokeObjectURL(prev.url); } catch (_) {}
    }
    docPreviews.delete(k);
  }

  function revokeAllPreviews() {
    for (const k of Array.from(docPreviews.keys())) {
      revokePreview(k);
    }
  }

  function kindOf(doc) {
    const known = ['pdf', 'docx', 'pptx', 'xlsx', 'text', 'csv', 'image', 'link'];
    if (known.includes(doc?.kind)) return doc.kind;
    const ext = getExt(doc?.name);
    if (isImageExt(ext)) return 'image';
    if (ext === 'txt' || ext === 'md') return 'text';
    return known.includes(ext) ? ext : 'text';
  }

  function domainOf(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, '');
    } catch (_) {
      return '';
    }
  }

  function badgeHtml(doc) {
    const kind = kindOf(doc);
    const icon = { pptx: 'slides', xlsx: 'grid', csv: 'grid', image: 'image', link: 'link' }[kind] || 'file';
    const label = kind === 'link' ? t('linkBadge')
      : kind === 'text' || kind === 'image' ? (getExt(doc.name) || (kind === 'image' ? 'IMG' : 'TXT'))
        : kind;
    return `<span class="doc-ext kind-${kind}">${svgIcon(icon)}${escapeHtml(label)}</span>`;
  }

  // Turkish possessive ending for a number as it is read aloud: 80'i, 16'sı, 40'ı.
  function trSuffix(n) {
    if (n % 10) return ['', 'i', 'si', 'ü', 'ü', 'i', 'sı', 'si', 'i', 'u'][n % 10];
    if (n % 100) return ['', 'u', 'si', 'u', 'ı', 'si', 'ı', 'i', 'i', 'ı'][(n % 100) / 10];
    return n === 0 ? 'ı' : n % 1000 ? 'ü' : 'i';
  }

  function limitsText(doc) {
    const l = doc?.limits;
    if (!l) return '';
    const parts = [];
    const en = getLang() === 'en';
    const pages = Number(l.pages), scanned = Number(l.scanned);
    const found = Number(l.visuals_found), kept = Number(l.visuals_kept);
    if (pages > scanned) {
      parts.push(en ? `scanned ${scanned} of ${pages} pages` : `${pages} sayfanın ${scanned}’${trSuffix(scanned)} tarandı`);
    }
    if (found > kept) {
      parts.push(en ? `kept ${kept} of ${found} images` : `${found} görselin ${kept}’${trSuffix(kept)} alındı`);
    }
    if (!parts.length) return t('partial');
    const text = parts.join(', ');
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function formatStats(doc) {
    const parts = [];
    const pages = Number(doc?.pages);
    const chars = Number(doc?.chars);
    const visuals = Number(doc?.visual_count);
    const kind = kindOf(doc);
    const preview = doc?.id != null ? getPreviewEntry(keyOf(doc.id)) : null;
    const count = (n, one, many) => `${formatNumber(n)} ${t(n === 1 ? one : many)}`;

    if (kind === 'image') {
      parts.push(t('imageLabel'));
      if (preview && preview.width > 0 && preview.height > 0) parts.push(`${preview.width}×${preview.height}`);
      if (chars > 0) parts.push(`${formatNumber(chars)} ${t('charMany')}`);
      if (visuals > 1) parts.push(`${formatNumber(visuals)} ${t('visualMany')}`);
      return parts.join(' · ');
    }

    if (kind === 'link') {
      const domain = domainOf(doc.url);
      if (domain) parts.push(domain);
    } else if (pages > 0) {
      const unit = kind === 'pptx' ? ['slideOne', 'slideMany'] : kind === 'xlsx' ? ['sheetOne', 'sheetMany'] : ['pageOne', 'pageMany'];
      parts.push(count(pages, ...unit));
    }
    if (chars > 0) parts.push(`${formatNumber(chars)} ${t('charMany')}`);
    if (visuals > 0) parts.push(count(visuals, 'visualOne', 'visualMany'));
    return parts.join(' · ');
  }

  function normalizeDoc(raw) {
    if (!raw || raw.id == null) return null;
    const name = String(raw.name ?? '');
    const kind = kindOf({ kind: raw.kind, name });
    const isImg = kind === 'image';
    const pagesNum = Number(raw.pages);
    const charsNum = Number(raw.chars);
    const rawVc = raw.visual_count;
    const hasVc = rawVc !== undefined && rawVc !== null && rawVc !== '' && Number.isFinite(Number(rawVc));
    const visualCount = hasVc ? Math.max(0, Math.floor(Number(rawVc))) : (isImg ? 1 : 0);
    const preview = safeImageDataUrl(raw.preview) || safeImageDataUrl(raw.thumbnail) || '';
    return {
      id: raw.id,
      name,
      kind,
      url: typeof raw.url === 'string' && /^https?:\/\//i.test(raw.url) ? raw.url : '',
      limits: raw.limits && typeof raw.limits === 'object' ? raw.limits : null,
      pages: Number.isFinite(pagesNum) && pagesNum > 0 ? Math.floor(pagesNum) : 0,
      chars: Number.isFinite(charsNum) && charsNum > 0 ? Math.floor(charsNum) : 0,
      visual_count: visualCount,
      isImage: isImg,
      preview
    };
  }

  function rememberDoc(doc) {
    if (!doc) return;
    const k = keyOf(doc.id);
    const existing = docMeta.get(k);
    if (existing && !doc.preview && existing.preview) {
      doc = { ...doc, preview: existing.preview };
    }
    docMeta.set(k, doc);
  }

  function isSelected(id) {
    const k = keyOf(id);
    return selectedIds.some(item => keyOf(item) === k);
  }

  function syncVisionModeForSelection() {
    if (!hasSelectedVisuals()) {
      currentVisionMode = 'eco';
    }
  }

  function setVisionMode(mode) {
    if (!VISION_MODES.includes(mode)) return;
    currentVisionMode = mode;
    render();
  }

  function resetVisionMode() {
    if (currentVisionMode === 'eco') return;
    currentVisionMode = 'eco';
    render();
  }

  function toggleSelect(id) {
    const k = keyOf(id);
    const idx = selectedIds.findIndex(item => keyOf(item) === k);
    modalError = '';
    modalHint = '';
    if (idx >= 0) {
      selectedIds.splice(idx, 1);
      syncVisionModeForSelection();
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
    syncVisionModeForSelection();
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function clearSelected() {
    if (!selectedIds.length) return;
    selectedIds = [];
    currentVisionMode = 'eco';
    modalError = '';
    modalHint = '';
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function showInlineNotice(text, kind = 'info', autoClearMs = 0, docKey = null) {
    noticeDocKey = docKey;
    if (inlineNoticeTimer) {
      clearTimeout(inlineNoticeTimer);
      inlineNoticeTimer = null;
    }
    inlineNotice = text;
    inlineNoticeKind = kind;
    render();
    if (autoClearMs > 0 && text) {
      inlineNoticeTimer = setTimeout(() => {
        inlineNoticeTimer = null;
        if (inlineNotice === text) {
          inlineNotice = '';
          inlineNoticeKind = '';
          render();
        }
      }, autoClearMs);
    }
  }

  function clearInlineNotice() {
    if (inlineNoticeTimer) {
      clearTimeout(inlineNoticeTimer);
      inlineNoticeTimer = null;
    }
    if (!inlineNotice) return;
    inlineNotice = '';
    inlineNoticeKind = '';
    render();
  }

  async function verifySignature(file, ext) {
    if (!isImageExt(ext)) return true; // Office and text files are checked by the server
    try {
      const buf = await file.slice(0, 16).arrayBuffer();
      const b = new Uint8Array(buf);
      if (ext === 'png') {
        return b.length >= 8 &&
          b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4E && b[3] === 0x47 &&
          b[4] === 0x0D && b[5] === 0x0A && b[6] === 0x1A && b[7] === 0x0A;
      }
      if (ext === 'jpg' || ext === 'jpeg') {
        return b.length >= 3 && b[0] === 0xFF && b[1] === 0xD8 && b[2] === 0xFF;
      }
      return b.length >= 12 &&
        b[0] === 0x52 && b[1] === 0x49 && b[2] === 0x46 && b[3] === 0x46 &&
        b[8] === 0x57 && b[9] === 0x45 && b[10] === 0x42 && b[11] === 0x50;
    } catch (_) {
      return false;
    }
  }

  function validateFile(name, size) {
    const ext = getExt(name);
    if (OLD_OFFICE_EXTS.has(ext)) return 'errOldOffice';
    if (!ALLOWED_EXTS.has(ext)) return 'errType';
    if (size <= 0) return 'errEmpty';
    if (size > MAX_FILE_BYTES) return 'errSize';
    return '';
  }

  function makeScreenshotName(ext) {
    const now = new Date();
    const pad = n => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    pasteSeq = (pasteSeq + 1) % 1000;
    const suffix = pasteSeq > 1 ? `-${pasteSeq}` : '';
    return `${t('screenshotPrefix')}-${stamp}${suffix}.${ext}`;
  }

  function preparePastedFile(file) {
    if (!file) return null;
    const mime = String(file.type || '').toLowerCase();
    const mimeExt = IMAGE_MIME_TO_EXT[mime] || '';
    const origName = String(file.name || '').trim();
    const origExt = getExt(origName);
    const isGenericName = !origName || /^(?:image|blob|screenshot|pasted|clipboard)(?:\.[a-z0-9]+)?$/i.test(origName);

    if (mimeExt && (isGenericName || !isImageExt(origExt))) {
      const nextName = makeScreenshotName(mimeExt);
      try {
        return new File([file], nextName, { type: mime || `image/${mimeExt === 'jpg' ? 'jpeg' : mimeExt}` });
      } catch (_) {
        file._agoraName = nextName;
        return file;
      }
    }
    return file;
  }

  function fileNameOf(file) {
    return String(file?._agoraName || file?.name || '');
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

  function groupKey() {
    const current = getGroup();
    return current && current.id != null ? current.id : null;
  }

  function uploadsHere() {
    const id = groupKey();
    return uploads.filter(item => item.groupId === id);
  }

  function isUploading() {
    return uploadsHere().some(item => !['conflict', 'error', 'duplicate'].includes(item.status));
  }

  function refreshUploadViews() {
    render();
    if (isDocModalOpen()) renderModalBody();
  }

  function removeUpload(item) {
    uploads = uploads.filter(other => other !== item);
  }

  function setStatus(item, status) {
    item.status = status;
    refreshUploadViews();
  }

  function handleFiles(fileList, options = {}) {
    const source = options.source || 'modal'; // 'modal' | 'drop' | 'paste'
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const groupId = groupKey();
    if (groupId === null) {
      const err = t('errNoGroup');
      modalError = err;
      if (isDocModalOpen()) renderModalBody();
      else showInlineNotice(err, 'error');
      return;
    }

    modalError = '';
    modalHint = '';
    for (const rawFile of files) {
      const file = source === 'paste' ? preparePastedFile(rawFile) : rawFile;
      if (!file) continue;
      const name = fileNameOf(file) || 'file';
      const errorKey = validateFile(name, file.size);
      uploads.push({
        uid: String(++uploadSeq), groupId, file, name, source,
        status: errorKey ? 'error' : 'queued',
        errorKey, error: '', progress: 0, sha: null, fixed: !!errorKey
      });
    }
    refreshUploadViews();
    pump();
  }

  function pump() {
    let active = uploads.filter(item => item.busy).length;
    for (const item of uploads) {
      if (active >= MAX_PARALLEL_UPLOADS) break;
      if (item.busy || (item.status !== 'queued' && item.status !== 'ready')) continue;
      item.busy = true;
      active++;
      runUpload(item)
        .catch(error => {
          if (item.cancelled) return;
          item.error = error?.message || '';
          item.errorKey = item.error ? '' : 'errUpload';
          setStatus(item, 'error');
        })
        .finally(() => {
          item.busy = false;
          pump();
        });
    }
  }

  async function sha256(file) {
    if (!window.crypto?.subtle) return '';
    const digest = await window.crypto.subtle.digest('SHA-256', await file.arrayBuffer());
    return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
  }

  function readChunk(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        resolve(result.slice(result.indexOf(',') + 1));
      };
      reader.onerror = () => reject(new Error(t('errRead')));
      reader.readAsDataURL(blob);
    });
  }

  // The request body is assembled piece by piece so a 50 MB file never blocks the page.
  async function uploadBody(item) {
    const head = { id: item.groupId, name: item.name };
    if (item.replace) head.replace = item.replace;
    if (item.force) head.force = true;
    const parts = [JSON.stringify(head).slice(0, -1) + ',"data":"'];
    for (let at = 0; at < item.file.size; at += READ_CHUNK) {
      parts.push(new Blob([await readChunk(item.file.slice(at, at + READ_CHUNK))]));
      if (item.cancelled) return null;
    }
    parts.push('"}');
    return new Blob(parts, { type: 'application/json' });
  }

  function postUpload(item, body) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      item.xhr = xhr;
      xhr.open('POST', '/doc_upload');
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.upload.onprogress = event => {
        if (item.status !== 'sending' || !event.lengthComputable) return;
        item.progress = Math.round(event.loaded / event.total * 100);
        paintProgress(item);
      };
      xhr.upload.onload = () => {
        if (!item.cancelled) setStatus(item, 'processing');
      };
      xhr.onload = () => {
        let result = null;
        try { result = JSON.parse(xhr.responseText); } catch (_) {}
        if (xhr.status === 200 && result) resolve(result);
        else reject(new Error(result?.error || t('errUpload')));
      };
      xhr.onerror = () => reject(new Error(t('errUpload')));
      xhr.onabort = () => resolve(null);
      xhr.send(body);
    });
  }

  async function runUpload(item) {
    if (item.status === 'queued') {
      setStatus(item, 'checking');
      if (!await verifySignature(item.file, getExt(item.name))) {
        item.errorKey = 'errImageCorrupt';
        item.fixed = true;
        setStatus(item, 'error');
        return;
      }
      item.sha = await sha256(item.file);
      if (item.cancelled) return;
      if (item.sha) {
        let found = {};
        try {
          found = await docApi('doc_check', { id: item.groupId, name: item.name, sha256: item.sha });
        } catch (_) {
          // The upload itself repeats both checks, so a failed pre-check is not fatal.
        }
        if (item.cancelled) return;
        if (found.duplicate) return finishDuplicate(item, found.duplicate);
        if (found.conflict) return askConflict(item, found.conflict);
      }
    }

    setStatus(item, 'reading');
    const body = await uploadBody(item);
    if (!body || item.cancelled) return;
    item.progress = 0;
    item.startedAt = Date.now();
    setStatus(item, 'sending');
    const result = await postUpload(item, body).catch(error => {
      if (item.cancelled) return null;
      throw error;
    });
    if (!result) return;
    if (item.cancelled) {
      // Cancelled after the server already had the bytes: remove what it just stored.
      if (result.id && !result.duplicate && !item.replace) removeStored(item.groupId, result.id);
      return;
    }
    if (result.conflict) return askConflict(item, result.conflict);
    if (result.duplicate) return finishDuplicate(item, result);
    finishStored(item, result);
  }

  function askConflict(item, conflict) {
    item.conflict = conflict;
    setStatus(item, 'conflict');
    if (isDocModalOpen()) {
      const active = document.activeElement;
      if (!active || !/^(INPUT|SELECT)$/.test(active.tagName)) {
        getModal().querySelector(`[data-doc-action="conflict-both"][data-doc-id="${item.uid}"]`)?.focus();
      }
    }
  }

  async function removeStored(groupId, docId) {
    try {
      await docApi('doc_delete', { id: groupId, doc: docId });
    } catch (_) {}
    if (groupId === groupKey() && isDocModalOpen()) refreshDocs();
  }

  // An aborted request normally stores nothing; this catches the case where the bytes had already arrived.
  function sweepAborted(item) {
    if (!item.sha || item.replace) return;
    setTimeout(async () => {
      const mine = `${item.groupId}:${item.sha}`;
      if (storedHashes.has(mine) || uploads.some(other => other.sha === item.sha && other.groupId === item.groupId)) return;
      try {
        const found = await docApi('doc_check', { id: item.groupId, name: item.name, sha256: item.sha });
        const made = Number(found.duplicate?.created_at);
        if (made >= item.startedAt - 1000) removeStored(item.groupId, found.duplicate.id);
      } catch (_) {}
    }, 2000);
  }

  function cancelUpload(item) {
    if (item.status === 'processing' && item.replace) return;
    item.cancelled = true;
    removeUpload(item);
    // While processing, the request stays open so the response tells us what to delete.
    if (item.status === 'sending' && item.xhr) {
      item.xhr.abort();
      sweepAborted(item);
    }
    const hint = t('hintCancelled');
    modalHint = hint;
    showInlineNotice(hint, 'info', 3000);
    if (isDocModalOpen()) renderModalBody();
    pump();
  }

  function selectDoc(id) {
    if (isSelected(id)) return true;
    if (selectedIds.length >= MAX_SELECTED) return false;
    selectedIds.push(id);
    return true;
  }

  function forgetDoc(k) {
    groupDocs = groupDocs.filter(item => keyOf(item.id) !== k);
    selectedIds = selectedIds.filter(item => keyOf(item) !== k);
    docMeta.delete(k);
    revokePreview(k);
    if (previewKey === k) previewKey = null;
  }

  function finishDuplicate(item, meta) {
    const doc = item.groupId === groupKey() ? normalizeDoc(meta) : null;
    if (!doc) {
      removeUpload(item);
      return;
    }
    upsertGroupDoc(doc);
    docsLoaded = true;
    item.name = doc.name;
    item.full = !selectDoc(doc.id);
    setStatus(item, 'duplicate');
    setTimeout(() => {
      if (!uploads.includes(item)) return;
      removeUpload(item);
      refreshUploadViews();
    }, 8000);
  }

  function finishStored(item, meta) {
    removeUpload(item);
    if (item.sha) storedHashes.add(`${item.groupId}:${item.sha}`);
    const doc = item.groupId === groupKey() ? normalizeDoc(meta) : null;
    if (!doc) {
      refreshUploadViews();
      return;
    }
    if (item.replace && keyOf(item.replace) !== keyOf(doc.id)) forgetDoc(keyOf(item.replace));
    if (doc.isImage) setLocalPreview(keyOf(doc.id), item.file);
    upsertGroupDoc(doc);
    docsLoaded = true;
    const selected = selectDoc(doc.id);
    const limits = limitsText(doc);
    const hint = !selected ? t('hintUploadedNotSelected')
      : item.replace ? t('hintReplaced')
        : item.source === 'paste' ? t('hintPasted') : t('hintUploaded');
    modalHint = hint;
    if (limits) showInlineNotice(`${doc.name}: ${limits}.`, 'info', 0, keyOf(doc.id));
    else if (!docByKey(noticeDocKey)?.limits) showInlineNotice(hint, 'info', 4500); // keep a pending "process the rest" offer
    syncVisionModeForSelection();
    if (isDocModalOpen()) renderModalBody();
  }

  async function processRest(k) {
    const doc = docByKey(k);
    const groupId = groupKey();
    if (!doc || moreBusy.has(k)) return;
    moreBusy.add(k);
    modalError = '';
    refreshUploadViews();
    const token = groupToken;
    try {
      const next = normalizeDoc(await docApi('doc_more', { id: groupId, doc: doc.id }));
      if (token !== groupToken || !next) return;
      upsertGroupDoc(next);
      const rest = limitsText(next);
      if (noticeDocKey === k) clearInlineNotice();
      if (rest) showInlineNotice(`${next.name}: ${rest}.`, 'info', 0, keyOf(next.id));
      else showInlineNotice(`${next.name}: ${formatStats(next)}`, 'info', 5000);
    } catch (e) {
      if (token !== groupToken) return;
      modalError = e?.message || t('errUpload');
      showInlineNotice(modalError, 'error');
    } finally {
      moreBusy.delete(k);
      refreshUploadViews();
    }
  }

  function parseUrl(text) {
    const value = String(text || '').trim();
    if (!value || /\s/.test(value)) return '';
    const full = /^https?:\/\//i.test(value) ? value
      : /^[^/@:]+\.[a-z]{2,}(?:[/?#].*)?$/i.test(value) ? `https://${value}` : '';
    try {
      return full && new URL(full).hostname ? full : '';
    } catch (_) {
      return '';
    }
  }

  async function addLink(url, oldKey = null) {
    const groupId = groupKey();
    if (groupId === null || linkBusy || refreshingKey) return;
    linkError = '';
    modalError = '';
    modalHint = '';
    if (!url) {
      linkError = t('errUrl');
      renderModalBody();
      return;
    }
    if (oldKey) refreshingKey = oldKey;
    else linkBusy = true;
    renderModalBody();
    const token = groupToken;
    try {
      const raw = await docApi('doc_link', { id: groupId, url });
      if (token !== groupToken) return;
      const doc = normalizeDoc(raw);
      if (!doc) return;
      const existed = !!(oldKey || raw.duplicate || docByKey(keyOf(doc.id)));
      const wasSelected = oldKey && isSelected(oldKey);
      if (oldKey && oldKey !== keyOf(doc.id)) forgetDoc(oldKey);
      upsertGroupDoc(doc);
      docsLoaded = true;
      const selected = (oldKey && !wasSelected) || selectDoc(doc.id);
      if (!oldKey) linkDraft = '';
      modalHint = existed ? t('hintLinkUpdated') : selected ? t('hintLinkAdded') : t('hintUploadedNotSelected');
      const limits = limitsText(doc);
      if (limits) showInlineNotice(`${doc.name}: ${limits}.`, 'info', 0, keyOf(doc.id));
    } catch (e) {
      if (token !== groupToken) return;
      if (oldKey) modalError = e?.message || t('errUpload');
      else linkError = e?.message || t('errUpload');
    } finally {
      linkBusy = false;
      refreshingKey = null;
      if (token === groupToken) refreshUploadViews();
    }
  }

  function otherTables() {
    try {
      return (state?.groups ?? [])
        .filter(item => item.id !== groupKey())
        .map(item => ({
          id: item.id,
          name: item.ids?.length === 1 ? `${name(item.ids[0])} (${t('directChat')})` : item.name
        }));
    } catch (_) {
      return [];
    }
  }

  async function copyDoc() {
    const doc = docByKey(copyKey);
    const tables = otherTables();
    const target = tables.find(item => String(item.id) === copyTarget) || tables[0];
    if (!doc || !target || copyBusy) return;
    copyBusy = true;
    modalError = '';
    modalHint = '';
    renderModalBody();
    const token = groupToken;
    try {
      const copied = await docApi('doc_copy', { id: groupKey(), doc: doc.id, to: target.id });
      if (token !== groupToken) return;
      copyKey = null;
      modalHint = `${t(copied?.duplicate ? 'copyExists' : 'copyDone')} ${target.name}`;
    } catch (e) {
      if (token !== groupToken) return;
      modalError = e?.message || t('errUpload');
    } finally {
      copyBusy = false;
      if (token === groupToken && isDocModalOpen()) renderModalBody();
    }
  }

  function uploadStatusText(item) {
    switch (item.status) {
      case 'queued':
      case 'ready': return t('stQueued');
      case 'checking': return t('stChecking');
      case 'reading': return t('stReading');
      case 'sending': return `${t('stSending')} ${getLang() === 'en' ? `${item.progress}%` : `%${item.progress}`}`;
      case 'processing': return t('stProcessing');
      case 'duplicate': return t(item.full ? 'stDuplicateFull' : 'stDuplicate');
      case 'conflict': return t('conflictTitle');
      default: return item.errorKey ? t(item.errorKey) : item.error;
    }
  }

  function uploadRowHtml(item) {
    const uid = item.uid;
    const running = ['queued', 'ready', 'checking', 'reading', 'sending', 'processing'].includes(item.status);
    const locked = item.status === 'processing' && !!item.replace;
    const closeLabel = running ? t(locked ? 'cancelLocked' : 'cancelUpload') : t('dismissNotice');
    let extra = '';
    if (running) {
      const value = item.status === 'processing' ? '' : ` value="${item.status === 'sending' ? item.progress : 0}"`;
      extra = `<progress max="100"${value} aria-label="${escapeHtml(item.name)}"></progress>`;
    } else if (item.status === 'conflict') {
      const choice = (action, key, cls) => `<button type="button" class="${cls} doc-mini" data-doc-action="${action}" data-doc-id="${uid}" aria-label="${escapeHtml(`${t(key)}: ${item.name}`)}">${escapeHtml(t(key))}</button>`;
      extra = `<div class="doc-upload-choices" role="group" aria-label="${escapeHtml(`${t('conflictTitle')}: ${item.name}`)}">
        ${choice('conflict-replace', 'conflictReplace', 'secondary')}
        ${choice('conflict-both', 'conflictBoth', 'secondary')}
        ${choice('upload-cancel', 'cancel', 'secondary')}
      </div>`;
    } else if (item.status === 'error' && !item.fixed) {
      extra = `<div class="doc-upload-choices"><button type="button" class="secondary doc-mini" data-doc-action="upload-retry" data-doc-id="${uid}">${escapeHtml(t('retry'))}</button></div>`;
    }
    return `<div class="doc-upload is-${item.status}" data-upload="${uid}">
      <div class="doc-upload-line">
        <strong title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</strong>
        <small class="doc-upload-status"${item.status === 'error' ? ' role="alert"' : ''}>${escapeHtml(uploadStatusText(item))}</small>
        ${item.status === 'conflict' ? '' : `<button type="button" class="doc-inline-dismiss" data-doc-action="upload-cancel" data-doc-id="${uid}" title="${escapeHtml(closeLabel)}" aria-label="${escapeHtml(`${closeLabel}: ${item.name}`)}"${locked ? ' disabled' : ''}>${svgIcon('x')}</button>`}
      </div>
      ${extra}
    </div>`;
  }

  function paintProgress(item) {
    for (const row of document.querySelectorAll(`[data-upload="${item.uid}"]`)) {
      const bar = row.querySelector('progress');
      if (bar) bar.value = item.progress;
      const text = row.querySelector('.doc-upload-status');
      if (text) text.textContent = uploadStatusText(item);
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
      forgetDoc(targetKey);
      storedHashes.clear();
      if (noticeDocKey === targetKey) clearInlineNotice();
      confirmDeleteKey = null;
      syncVisionModeForSelection();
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
      for (const cachedKey of Array.from(docPreviews.keys())) {
        if (!validKeys.has(cachedKey)) revokePreview(cachedKey);
      }
      selectedIds = selectedIds
        .filter(id => validKeys.has(keyOf(id)))
        .slice(0, MAX_SELECTED);
      syncVisionModeForSelection();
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

  function currentVisionModelText() {
    const label = window.agoraVision?.getModelLabel?.() || '';
    return label || t('visionModelAuto');
  }

  function renderInlinePreviewHtml(targetKey) {
    if (!targetKey) return '';
    const doc = docByKey(targetKey);
    const previewUrl = getPreviewUrl(targetKey);
    if (!doc || !previewUrl) return '';
    const stats = formatStats(doc);
    return `<div class="doc-inline-preview">
      <div class="doc-inline-preview-head">
        <div class="doc-inline-preview-title">
          <strong>${escapeHtml(doc.name)}</strong>
          ${stats ? `<small>${escapeHtml(stats)}</small>` : ''}
        </div>
        <button type="button" class="icon doc-preview-close" data-doc-action="close-preview" title="${escapeHtml(t('closePreview'))}" aria-label="${escapeHtml(t('closePreview'))}">${svgIcon('x')}</button>
      </div>
      <div class="doc-inline-preview-frame">
        <img src="${escapeHtml(previewUrl)}" alt="${escapeHtml(doc.name)}">
      </div>
      <small class="doc-preview-note">${escapeHtml(t('previewLocalNote'))}</small>
    </div>`;
  }

  function openPreviewModal(targetKey) {
    const doc = docByKey(targetKey);
    const previewUrl = getPreviewUrl(targetKey);
    if (!doc || !previewUrl) {
      openModal();
      return;
    }
    previewKey = targetKey;
    const stats = formatStats(doc);
    const body = `<div class="doc-preview-modal-body">
      <div class="doc-preview-stage">
        <img src="${escapeHtml(previewUrl)}" alt="${escapeHtml(doc.name)}">
      </div>
      <div class="doc-preview-meta">
        <div>
          <strong>${escapeHtml(doc.name)}</strong>
          ${stats ? `<small>${escapeHtml(stats)}</small>` : ''}
          <small class="doc-preview-note">${escapeHtml(t('previewLocalNote'))}</small>
        </div>
      </div>
      <div class="form-actions doc-footer">
        <button type="button" class="secondary" data-doc-action="open">${escapeHtml(t('manageTip'))}</button>
        <div class="doc-footer-right">
          <button type="button" class="primary" data-doc-action="close-modal">${escapeHtml(t('close'))}</button>
        </div>
      </div>
    </div>`;

    const dialog = getModal();
    if (!dialog) return;
    if (typeof setModal === 'function') {
      setModal(t('previewTitle'), body, 'doc-preview-modal');
    } else {
      dialog.className = 'doc-preview-modal';
      dialog.innerHTML = `<div class="modal-head"><h2 id="modal-title">${escapeHtml(t('previewTitle'))}</h2><button type="button" class="icon" data-doc-action="close-modal" title="${escapeHtml(t('close'))}" aria-label="${escapeHtml(t('close'))}">${svgIcon('x')}</button></div><div class="modal-content">${body}</div>`;
      if (!dialog.open) dialog.showModal();
    }
    ensureModalCloseListener();
  }

  function limitsHtml(doc) {
    const text = limitsText(doc);
    if (!text) return '';
    const k = keyOf(doc.id);
    const busy = moreBusy.has(k);
    return `<div class="doc-item-extra doc-limits">
      <span>${svgIcon('alert')}${escapeHtml(text)}.</span>
      <button type="button" class="secondary doc-mini" data-doc-action="more" data-doc-id="${escapeHtml(k)}"${busy ? ' disabled aria-busy="true"' : ''}>${escapeHtml(t(busy ? 'moreBusy' : 'moreBtn'))}</button>
    </div>`;
  }

  function copyHtml(doc) {
    const k = keyOf(doc.id);
    if (copyKey !== k) return '';
    const safeKey = escapeHtml(k);
    const tables = otherTables();
    const cancel = `<button type="button" class="secondary doc-mini" data-doc-action="copy-cancel" data-doc-id="${safeKey}">${escapeHtml(t('cancel'))}</button>`;
    if (!tables.length) return `<div class="doc-item-extra"><small>${escapeHtml(t('copyNone'))}</small>${cancel}</div>`;
    return `<div class="doc-item-extra">
      <label class="doc-copy-label" for="doc-copy-target">${escapeHtml(t('copyTarget'))}</label>
      <select id="doc-copy-target"${copyBusy ? ' disabled' : ''}>${tables.map(item => `<option value="${escapeHtml(item.id)}"${String(item.id) === copyTarget ? ' selected' : ''}>${escapeHtml(item.name)}</option>`).join('')}</select>
      <button type="button" class="primary doc-mini" data-doc-action="copy-do" data-doc-id="${safeKey}"${copyBusy ? ' disabled aria-busy="true"' : ''}>${escapeHtml(t(copyBusy ? 'copyBusy' : 'copyDo'))}</button>
      ${cancel}
    </div>`;
  }

  function renderDocItem(doc) {
    const k = keyOf(doc.id);
    const selected = isSelected(doc.id);
    const capped = !selected && selectedIds.length >= MAX_SELECTED;
    const isConfirming = confirmDeleteKey === k;
    const isDeleting = deletingKey === k;
    const stats = formatStats(doc);
    const previewUrl = getPreviewUrl(k);
    const safeKey = escapeHtml(k);
    const safeName = escapeHtml(doc.name);
    const action = (act, icon, tip, cls, extra = '') => `<button type="button" class="icon doc-row-btn ${cls}" data-doc-action="${act}" data-doc-id="${safeKey}" title="${escapeHtml(t(tip))}" aria-label="${escapeHtml(`${t(tip)}: ${doc.name}`)}" ${extra}>${svgIcon(icon)}</button>`;

    let actionsHtml;
    if (isDeleting) {
      actionsHtml = `<small>${escapeHtml(t('deleting'))}</small>`;
    } else if (isConfirming) {
      actionsHtml = `
        <button type="button" class="danger doc-mini" data-doc-action="confirm-delete" data-doc-id="${safeKey}">${escapeHtml(t('confirmDelete'))}</button>
        <button type="button" class="secondary doc-mini" data-doc-action="cancel-delete" data-doc-id="${safeKey}">${escapeHtml(t('cancel'))}</button>`;
    } else {
      actionsHtml = [
        previewUrl ? action('preview', 'eye', 'previewTip', previewKey === k ? 'is-active' : '') : '',
        doc.url ? action('refresh', 'refresh', 'refreshTip', refreshingKey === k ? 'is-busy' : '', refreshingKey === k ? 'disabled aria-busy="true"' : '') : '',
        action('copy', 'copy', 'copyTip', copyKey === k ? 'is-active' : '', `aria-expanded="${copyKey === k}"`),
        action('ask-delete', 'trash', 'deleteTip', '')
      ].join('');
    }

    const thumbHtml = previewUrl
      ? `<img class="doc-item-thumb" src="${escapeHtml(previewUrl)}" alt="" width="38" height="38">`
      : (doc.isImage ? `<span class="doc-item-thumb doc-item-thumb-fallback" aria-hidden="true">${svgIcon('image')}</span>` : '');

    return `<div class="doc-item${selected ? ' is-selected' : ''}${capped ? ' is-capped' : ''}">
      <button type="button" class="doc-item-toggle" data-doc-action="toggle" data-doc-id="${safeKey}" aria-pressed="${selected ? 'true' : 'false'}" ${isDeleting ? 'disabled' : ''}>
        <span class="doc-check" aria-hidden="true">${svgIcon('check')}</span>
        ${thumbHtml}
        <span class="doc-item-meta">
          <span class="doc-item-name">
            ${badgeHtml(doc)}
            <strong title="${safeName}">${safeName}</strong>
          </span>
          ${stats ? `<small>${escapeHtml(stats)}</small>` : ''}
        </span>
      </button>
      <div class="doc-item-actions">${actionsHtml}</div>
      ${limitsHtml(doc)}
      ${copyHtml(doc)}
    </div>`;
  }

  function buildModalBodyHtml() {
    const count = selectedIds.length;
    const counterClass = count >= MAX_SELECTED ? ' is-full' : count > 0 ? ' is-active' : '';
    const rows = uploadsHere().map(uploadRowHtml).join('');

    let listHtml;
    if (docsLoading && !docsLoaded) {
      listHtml = `<p class="notice" role="status">${escapeHtml(t('loading'))}</p>`;
    } else if (!groupDocs.length) {
      listHtml = `<p class="notice">${escapeHtml(t('empty'))}</p>`;
    } else {
      listHtml = groupDocs.map(renderDocItem).join('');
    }

    return `<div class="doc-modal-body">
      <details class="doc-info"${infoOpen ? ' open' : ''}>
        <summary>${svgIcon('shield')}<strong>${escapeHtml(t('infoTitle'))}</strong>${svgIcon('chevron')}</summary>
        <p>${escapeHtml(t('infoLocal'))}</p>
        <p>${escapeHtml(t('infoSummary'))}</p>
        <p>${escapeHtml(t('infoLinks'))}</p>
      </details>

      <div class="doc-dropzone" id="doc-dropzone">
        <div class="doc-dropzone-lead">
          <span class="doc-dropzone-icon">${svgIcon('upload')}</span>
          <div class="doc-dropzone-text">
            <strong>${escapeHtml(t('dropTitle'))}</strong>
            <small>${escapeHtml(t('dropHint'))}</small>
          </div>
        </div>
        <button type="button" class="secondary doc-upload-btn" data-doc-action="pick">${escapeHtml(t('chooseFile'))}</button>
        <input type="file" id="doc-file-input" accept="${ACCEPT_ATTR}" multiple hidden>
      </div>

      <form class="doc-link" id="doc-link-form" novalidate>
        <label for="doc-link-input">${escapeHtml(t('linkLabel'))}</label>
        <div class="doc-link-row">
          <input id="doc-link-input" type="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://" value="${escapeHtml(linkDraft)}" aria-describedby="doc-link-note"${linkBusy ? ' readonly' : ''}>
          <button type="submit" class="secondary" data-doc-action="add-link"${linkBusy ? ' disabled aria-busy="true"' : ''}>${escapeHtml(t(linkBusy ? 'linkBusy' : 'linkAdd'))}</button>
        </div>
        ${linkError ? `<p class="form-error" role="alert">${escapeHtml(linkError)}</p>` : ''}
        <small id="doc-link-note">${escapeHtml(t('linkNote'))}</small>
      </form>

      ${rows ? `<div class="doc-uploads" role="region" aria-label="${escapeHtml(t('uploadsLabel'))}">${rows}</div>` : ''}
      ${modalError ? `<p class="form-error" role="alert">${escapeHtml(modalError)}</p>` : ''}
      ${modalHint ? `<p class="doc-feedback doc-hint" role="status">${escapeHtml(modalHint)}</p>` : ''}

      ${renderInlinePreviewHtml(previewKey)}

      <div class="doc-list-head">
        <h3>${escapeHtml(t('listTitle'))}</h3>
        <span class="doc-counter${counterClass}">${escapeHtml(t('selectedLabel'))}: ${count} / ${MAX_SELECTED}</span>
      </div>

      <div class="doc-list">${listHtml}</div>

      <div class="doc-vision-pref-row">
        <div class="doc-vision-pref-info">
          <span class="doc-vision-pref-icon">${svgIcon('eye')}</span>
          <div>
            <strong>${escapeHtml(t('visionModelLabel'))}</strong>
            <small>${escapeHtml(currentVisionModelText())}</small>
          </div>
        </div>
        <button type="button" class="secondary doc-vision-pref-btn" data-doc-action="open-vision-settings" title="${escapeHtml(t('visionModelTip'))}">${svgIcon('sliders')}${escapeHtml(t('visionModelChange'))}</button>
      </div>

      <div class="form-actions doc-footer">
        ${count > 0 ? `<button type="button" class="secondary" data-doc-action="clear-all">${escapeHtml(t('clearSelection'))}</button>` : ''}
        <div class="doc-footer-right">
          <button type="button" class="primary" data-doc-action="close-modal">${escapeHtml(t('done'))}</button>
        </div>
      </div>
    </div>`;
  }

  // Which control had the keyboard focus, so a re-render can give it back.
  function focusMark(container) {
    const el = document.activeElement;
    if (!el || !container.contains(el)) return null;
    if (el.id) return { selector: `#${CSS.escape(el.id)}`, start: el.selectionStart, end: el.selectionEnd };
    if (el.tagName === 'SUMMARY') return { selector: 'summary' };
    const { docAction, docId, visionMode } = el.dataset;
    return docAction ? { action: docAction, id: docId, mode: visionMode } : null;
  }

  function restoreFocus(container, mark) {
    if (!mark) return;
    let target = null;
    if (mark.selector) {
      target = container.querySelector(mark.selector);
    } else {
      const next = { 'ask-delete': 'confirm-delete', 'cancel-delete': 'ask-delete', 'copy-cancel': 'copy' }[mark.action] || mark.action;
      const candidates = Array.from(container.querySelectorAll(`[data-doc-action="${next}"]`));
      target = candidates.find(el => el.dataset.docId === mark.id && el.dataset.visionMode === mark.mode) || null;
    }
    if (!target || target.disabled) return;
    target.focus({ preventScroll: true });
    if (mark.start != null) {
      try { target.setSelectionRange(mark.start, mark.end); } catch (_) {} // url inputs refuse it
    }
  }

  function bindModalEvents() {
    const dialog = getModal();
    if (!dialog) return;

    const fileInput = dialog.querySelector('#doc-file-input');
    if (fileInput) {
      fileInput.addEventListener('change', ev => {
        const picked = ev.target.files;
        if (picked && picked.length) {
          handleFiles(picked, { source: 'modal' });
        }
        ev.target.value = '';
      });
    }

    const linkInput = dialog.querySelector('#doc-link-input');
    if (linkInput) linkInput.addEventListener('input', () => { linkDraft = linkInput.value; });
    dialog.querySelector('#doc-link-form')?.addEventListener('submit', ev => {
      ev.preventDefault();
      addLink(parseUrl(linkDraft));
    });
    const copySelect = dialog.querySelector('#doc-copy-target');
    if (copySelect) copySelect.addEventListener('change', () => { copyTarget = copySelect.value; });
    const info = dialog.querySelector('.doc-info');
    if (info) info.addEventListener('toggle', () => { infoOpen = info.open; });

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
        ev.stopPropagation();
        dropzone.classList.remove('dragover');
        if (ev.dataTransfer?.files?.length) {
          handleFiles(ev.dataTransfer.files, { source: 'modal' });
        }
      });
    }
  }

  function renderModalBody() {
    const dialog = getModal();
    if (!dialog || !dialog.classList.contains('doc-modal')) return;
    const titleEl = dialog.querySelector('#modal-title');
    if (titleEl) titleEl.textContent = t('modalTitle');
    const content = dialog.querySelector('.modal-content');
    if (!content) return;
    const mark = focusMark(content);
    const scroll = content.querySelector('.doc-list')?.scrollTop || 0;
    content.innerHTML = buildModalBodyHtml();
    bindModalEvents();
    const list = content.querySelector('.doc-list');
    if (list) list.scrollTop = scroll;
    restoreFocus(content, mark);
  }

  function openModal() {
    if (!getGroup()) return;
    const dialog = getModal();
    if (!dialog) return;

    confirmDeleteKey = null;
    previewKey = null;
    copyKey = null;
    linkError = '';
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
      previewKey = null;
      modalError = '';
      modalHint = '';
    });
  }

  function ensureDropOverlay() {
    const main = document.querySelector('main');
    if (!main) return null;
    if (!dropOverlayEl || !dropOverlayEl.isConnected) {
      dropOverlayEl = document.getElementById('chat-drop-overlay');
      if (!dropOverlayEl) {
        dropOverlayEl = document.createElement('div');
        dropOverlayEl.id = 'chat-drop-overlay';
        dropOverlayEl.className = 'chat-drop-overlay';
        dropOverlayEl.hidden = true;
        dropOverlayEl.setAttribute('aria-hidden', 'true');
        main.insertBefore(dropOverlayEl, main.firstChild);
      }
    }
    dropOverlayEl.innerHTML = `<div class="chat-drop-card">
      <span class="chat-drop-icon">${svgIcon('upload')}</span>
      <strong>${escapeHtml(t('chatDropTitle'))}</strong>
      <small>${escapeHtml(t('chatDropHint'))}</small>
    </div>`;
    return dropOverlayEl;
  }

  function setChatDropVisible(visible) {
    const el = ensureDropOverlay();
    if (!el) return;
    el.hidden = !visible;
    el.setAttribute('aria-hidden', visible ? 'false' : 'true');
    const main = document.querySelector('main');
    if (main) main.classList.toggle('is-file-dragover', visible);
  }

  function ensureDom() {
    const composer = document.getElementById('composer');
    const line = document.getElementById('line');
    if (!composer || !line) return false;

    const quoteEl = document.getElementById('quote');

    if (!inlineNoticeEl || !inlineNoticeEl.isConnected) {
      inlineNoticeEl = document.getElementById('doc-inline-notice');
      if (!inlineNoticeEl) {
        inlineNoticeEl = document.createElement('div');
        inlineNoticeEl.id = 'doc-inline-notice';
        inlineNoticeEl.className = 'doc-inline-notice';
        inlineNoticeEl.hidden = true;
        if (quoteEl && quoteEl.parentNode === composer) {
          quoteEl.insertAdjacentElement('afterend', inlineNoticeEl);
        } else {
          composer.insertBefore(inlineNoticeEl, composer.firstChild);
        }
      }
    }

    if (!trayEl || !trayEl.isConnected) {
      // Chips and the one-line vision control share a row to leave the chat its space.
      trayEl = document.createElement('div');
      trayEl.id = 'doc-tray';
      chipsEl = document.createElement('div');
      chipsEl.id = 'doc-chips';
      chipsEl.className = 'doc-chips';
      chipsEl.hidden = true;
      visionBarEl = document.createElement('div');
      visionBarEl.id = 'doc-vision-bar';
      visionBarEl.className = 'doc-vision-bar';
      visionBarEl.hidden = true;
      trayEl.append(chipsEl, visionBarEl);
      inlineNoticeEl.insertAdjacentElement('afterend', trayEl);
      uploadsEl = document.createElement('div');
      uploadsEl.id = 'doc-uploads';
      uploadsEl.className = 'doc-uploads';
      uploadsEl.hidden = true;
      uploadsEl.setAttribute('role', 'region');
      trayEl.insertAdjacentElement('afterend', uploadsEl);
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

    ensureDropOverlay();
    ensureModalCloseListener();
    return true;
  }

  function setHtml(el, html) {
    if (el._agoraHtml === html) return;
    const mark = focusMark(el);
    el._agoraHtml = html;
    el.innerHTML = html;
    restoreFocus(el, mark);
  }

  function renderVisionBar() {
    if (!visionBarEl) return;
    if (!hasSelectedVisuals()) {
      visionOpen = false;
      setHtml(visionBarEl, '');
      visionBarEl.hidden = true;
      visionBarEl.classList.remove('is-council', 'is-open');
      return;
    }

    const mode = currentVisionMode;
    const names = { eco: 'visionEco', direct: 'visionDirect', council: 'visionCouncil' };
    const tips = { eco: 'visionEcoTip', direct: 'visionDirectTip', council: 'visionCouncilTip' };
    const descs = { eco: 'visionEcoDesc', direct: 'visionDirectDesc', council: 'visionCouncilDesc' };
    const modelText = currentVisionModelText();
    const high = `<span class="doc-vision-high">${escapeHtml(t('visionHighUsage'))}</span>`;
    const radio = value => `<button type="button" class="doc-vision-mode${mode === value ? ' is-active' : ''}" role="radio" aria-checked="${mode === value}" tabindex="${mode === value ? 0 : -1}" data-doc-action="vision-mode" data-vision-mode="${value}" title="${escapeHtml(t(tips[value]))}">${escapeHtml(t(names[value]))}</button>`;

    const line = `<div class="doc-vision-line">
      <button type="button" class="doc-vision-toggle" data-doc-action="vision-toggle" aria-expanded="${visionOpen}" title="${escapeHtml(t('visionToggleTip'))}">
        ${svgIcon(mode === 'council' ? 'alert' : 'eye')}<span>${escapeHtml(t('visionShort'))}: ${escapeHtml(t(names[mode]))}</span>${mode === 'council' ? high : ''}${svgIcon('chevron')}
      </button>
      ${mode !== 'council' ? `<button type="button" class="doc-inspect-btn" data-doc-action="insert-inspect" title="${escapeHtml(t('inspectTip'))}">${escapeHtml(t('inspectBtn'))}</button>` : ''}
    </div>`;
    const details = !visionOpen ? '' : `<div class="doc-vision-details">
      <div class="doc-vision-top">
        <div class="doc-vision-modes" role="radiogroup" aria-label="${escapeHtml(t('visionModeLabel'))}">${VISION_MODES.map(radio).join('')}</div>
        <button type="button" class="doc-vision-model-btn" data-doc-action="open-vision-settings" title="${escapeHtml(t('visionModelTip'))}" aria-label="${escapeHtml(`${t('visionModelLabel')}: ${modelText}`)}">
          ${svgIcon('sliders')}<span>Model:</span><span class="doc-vision-model-val">${escapeHtml(modelText)}</span>
        </button>
      </div>
      <small class="doc-vision-desc">${escapeHtml(t(descs[mode]))}</small>
    </div>`;

    visionBarEl.hidden = false;
    visionBarEl.classList.toggle('is-council', mode === 'council');
    visionBarEl.classList.toggle('is-open', visionOpen);
    setHtml(visionBarEl, line + details);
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
    attachBtn.classList.toggle('is-uploading', isUploading());
    setHtml(attachBtn, svgIcon('paperclip') +
      (count > 0 ? `<span class="doc-badge" aria-hidden="true">${count}</span>` : ''));

    if (inlineNotice) {
      const doc = noticeDocKey ? docByKey(noticeDocKey) : null;
      const busy = moreBusy.has(noticeDocKey);
      const more = doc?.limits
        ? `<button type="button" class="secondary doc-mini" data-doc-action="more" data-doc-id="${escapeHtml(noticeDocKey)}"${busy ? ' disabled aria-busy="true"' : ''}>${escapeHtml(t(busy ? 'moreBusy' : 'moreBtn'))}</button>`
        : '';
      inlineNoticeEl.hidden = false;
      inlineNoticeEl.className = `doc-inline-notice is-${inlineNoticeKind || 'info'}`;
      inlineNoticeEl.setAttribute('role', inlineNoticeKind === 'error' ? 'alert' : 'status');
      setHtml(inlineNoticeEl, `<span>${escapeHtml(inlineNotice)}</span>${more}<button type="button" class="doc-inline-dismiss" data-doc-action="dismiss-notice" title="${escapeHtml(t('dismissNotice'))}" aria-label="${escapeHtml(t('dismissNotice'))}">${svgIcon('x')}</button>`);
    } else {
      inlineNoticeEl.hidden = true;
      setHtml(inlineNoticeEl, '');
    }

    const rows = uploadsHere().map(uploadRowHtml).join('');
    uploadsEl.hidden = !rows;
    uploadsEl.setAttribute('aria-label', t('uploadsLabel'));
    setHtml(uploadsEl, rows);

    chipsEl.hidden = !count;
    setHtml(chipsEl, selectedIds.map(id => {
      const k = keyOf(id);
      const doc = docByKey(k) || { id, name: k, visual_count: 0, isImage: false };
      const stats = formatStats(doc);
      const limits = limitsText(doc);
      const fullTip = [doc.name, stats, limits].filter(Boolean).join(' · ');
      const previewUrl = getPreviewUrl(k);
      const isVisual = isVisualDoc(doc);
      const vc = Number(doc.visual_count) || 0;
      const safeKey = escapeHtml(k);

      const thumbBtn = previewUrl
        ? `<button type="button" class="doc-chip-thumb-btn" data-doc-action="preview" data-doc-id="${safeKey}" title="${escapeHtml(t('previewTip'))}" aria-label="${escapeHtml(t('previewTip') + ': ' + doc.name)}"><img class="doc-chip-thumb" src="${escapeHtml(previewUrl)}" alt="" width="24" height="24"></button>`
        : '';
      const pdfVisualPill = !doc.isImage && vc > 0
        ? `<span class="doc-visual-pill" title="${escapeHtml(`${formatNumber(vc)} ${t(vc === 1 ? 'visualOne' : 'visualMany')}`)}">${svgIcon('image')}${escapeHtml(formatNumber(vc))}</span>`
        : '';

      return `<span class="doc-chip${isVisual ? ' is-visual' : ''}">
        ${thumbBtn}
        <button type="button" class="doc-chip-main" data-doc-action="open" data-doc-id="${safeKey}" title="${escapeHtml(fullTip)}" aria-label="${escapeHtml(`${t('manageTip')}: ${doc.name}${limits ? `. ${limits}` : ''}`)}">
          ${previewUrl ? '' : badgeHtml(doc)}
          <span class="doc-chip-name">${escapeHtml(doc.name)}</span>
          ${pdfVisualPill}
          ${limits ? `<span class="doc-chip-warn">${svgIcon('alert')}</span>` : ''}
        </button>
        <button type="button" class="doc-chip-remove" data-doc-action="deselect" data-doc-id="${safeKey}" title="${escapeHtml(t('deselectTip'))}" aria-label="${escapeHtml(t('deselectTip') + ': ' + doc.name)}">${svgIcon('x')}</button>
      </span>`;
    }).join(''));

    renderVisionBar();
  }

  function renderMessageDocs(docs) {
    if (!Array.isArray(docs) || !docs.length) return '';
    return `<div class="bubble-docs">${docs.map(item => {
      const k = item?.id != null ? keyOf(item.id) : '';
      const cached = k ? docByKey(k) : null;
      const name = String(item?.name ?? cached?.name ?? '');
      const previewUrl = k ? getPreviewUrl(k) : safeImageDataUrl(item?.preview || item?.thumbnail);
      const rawVc = item?.visual_count ?? cached?.visual_count;
      const vc = Number.isFinite(Number(rawVc)) && Number(rawVc) > 0 ? Math.floor(Number(rawVc)) : 0;
      const isImg = isImageExt(getExt(name));
      const thumbHtml = previewUrl
        ? `<img class="bubble-doc-thumb" src="${escapeHtml(previewUrl)}" alt="" width="24" height="24">`
        : '';
      const visualBadge = !isImg && vc > 0
        ? `<span class="bubble-doc-visual">${escapeHtml(formatNumber(vc))} ${escapeHtml(t(vc === 1 ? 'visualOne' : 'visualMany'))}</span>`
        : '';
      return `<span class="bubble-doc" title="${escapeHtml(name)}">${thumbHtml}<span class="bubble-doc-name">${previewUrl ? '' : '↳ '}${escapeHtml(name)}</span>${visualBadge}</span>`;
    }).join('')}</div>`;
  }

  function reset() {
    groupToken++;
    loadRequestId++;
    groupDocs = [];
    docsLoaded = false;
    docsLoading = false;
    selectedIds = [];
    docMeta.clear();
    revokeAllPreviews();
    confirmDeleteKey = null;
    deletingKey = null;
    previewKey = null;
    linkDraft = '';
    linkError = '';
    linkBusy = false;
    refreshingKey = null;
    copyKey = null;
    copyBusy = false;
    visionOpen = false;
    modalError = '';
    modalHint = '';
    currentVisionMode = 'eco';
    chatDragDepth = 0;
    setChatDropVisible(false);
    clearInlineNotice();

    if (isDocModalOpen() || isPreviewModalOpen()) {
      const dialog = getModal();
      if (dialog) dialog.close();
    }
    render();
  }

  function ids() {
    return selectedIds.slice(0, MAX_SELECTED);
  }

  // The table remembers its files, so the composer starts empty after each message.
  function sent() {
    visionOpen = false;
    if (!selectedIds.length) return;
    clearSelected();
    showInlineNotice(t('hintRemembered'), 'info', 5000);
  }

  function visionMode() {
    return hasSelectedVisuals() ? currentVisionMode : 'eco';
  }

  function hasDraggedFiles(ev) {
    const types = ev.dataTransfer?.types;
    if (!types) return false;
    return Array.from(types).includes('Files');
  }

  function bindChatDragDrop() {
    const main = document.querySelector('main');
    if (!main) return;

    window.addEventListener('dragover', ev => {
      if (hasDraggedFiles(ev)) ev.preventDefault();
    });
    window.addEventListener('drop', ev => {
      if (hasDraggedFiles(ev)) {
        ev.preventDefault();
        chatDragDepth = 0;
        setChatDropVisible(false);
      }
    });

    main.addEventListener('dragenter', ev => {
      if (!getGroup() || isDocModalOpen() || isPreviewModalOpen() || isOtherModalOpen()) return;
      if (!hasDraggedFiles(ev)) return;
      ev.preventDefault();
      chatDragDepth++;
      setChatDropVisible(true);
    });

    main.addEventListener('dragover', ev => {
      if (!getGroup() || isDocModalOpen() || isPreviewModalOpen() || isOtherModalOpen()) return;
      if (!hasDraggedFiles(ev)) return;
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
      if (chatDragDepth <= 0) chatDragDepth = 1;
      setChatDropVisible(true);
    });

    main.addEventListener('dragleave', ev => {
      if (chatDragDepth <= 0) return;
      chatDragDepth = Math.max(0, chatDragDepth - 1);
      if (chatDragDepth === 0 || !main.contains(ev.relatedTarget)) {
        chatDragDepth = 0;
        setChatDropVisible(false);
      }
    });

    main.addEventListener('drop', ev => {
      if (!hasDraggedFiles(ev)) return;
      ev.preventDefault();
      ev.stopPropagation();
      chatDragDepth = 0;
      setChatDropVisible(false);
      if (!getGroup() || isDocModalOpen() || isPreviewModalOpen() || isOtherModalOpen()) return;
      if (ev.dataTransfer?.files?.length) {
        handleFiles(ev.dataTransfer.files, { source: 'drop' });
      }
    });

    window.addEventListener('dragend', () => {
      chatDragDepth = 0;
      setChatDropVisible(false);
    });
  }

  function isPasteAllowedTarget(target) {
    if (isDocModalOpen()) return true;
    if (isOtherModalOpen() || isPreviewModalOpen()) return false;
    const composer = document.getElementById('composer');
    const el = target && target.nodeType === 1 ? target : document.activeElement;
    if (!el) return true;
    if (composer && composer.contains(el)) return true;
    const tag = el.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || el.isContentEditable) return false;
    return true;
  }

  function extractClipboardFiles(clipboardData) {
    const collected = [];
    const seen = new Set();
    if (!clipboardData) return collected;

    if (clipboardData.items && clipboardData.items.length) {
      for (const item of Array.from(clipboardData.items)) {
        if (item.kind !== 'file') continue;
        const file = item.getAsFile();
        if (!file) continue;
        const sig = `${file.name}|${file.size}|${file.type}`;
        if (!seen.has(sig)) {
          seen.add(sig);
          collected.push(file);
        }
      }
    }
    if (!collected.length && clipboardData.files && clipboardData.files.length) {
      for (const file of Array.from(clipboardData.files)) {
        const sig = `${file.name}|${file.size}|${file.type}`;
        if (!seen.has(sig)) {
          seen.add(sig);
          collected.push(file);
        }
      }
    }
    return collected;
  }

  function handlePaste(event) {
    if (!getGroup()) return;
    if (!isPasteAllowedTarget(event.target)) return;
    const clipboardData = event.clipboardData;
    if (!clipboardData) return;

    const files = extractClipboardFiles(clipboardData);
    if (!files.length) {
      // A lone address pasted into the attachment dialog is offered as a link.
      const url = isDocModalOpen() && !/^(INPUT|TEXTAREA|SELECT)$/.test(event.target?.tagName || '')
        ? parseUrl(clipboardData.getData('text/plain')) : '';
      if (!url) return;
      event.preventDefault();
      linkDraft = url;
      linkError = '';
      modalHint = t('hintPastedUrl');
      renderModalBody();
      getModal().querySelector('[data-doc-action="add-link"]')?.focus();
      return;
    }

    const plainText = clipboardData.getData('text/plain');
    const inputEl = document.getElementById('input');
    if (plainText && plainText.trim() && document.activeElement === inputEl) {
      // Preserve normal text pasting when clipboard carries text into the message box
      return;
    }

    const imageFiles = files.filter(file => {
      const mime = String(file.type || '').toLowerCase();
      return Boolean(IMAGE_MIME_TO_EXT[mime]) || isImageExt(getExt(file.name));
    });

    // If clipboard contains supported image(s), upload them; if it only contains an unsupported file and no text, show clear error
    event.preventDefault();
    if (imageFiles.length) {
      handleFiles(imageFiles, { source: 'paste' });
    } else {
      handleFiles(files, { source: 'paste' });
    }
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
      case 'preview':
        if (isDocModalOpen()) {
          previewKey = previewKey === docId ? null : docId;
          renderModalBody();
        } else {
          openPreviewModal(docId);
        }
        return;
      case 'close-preview':
        previewKey = null;
        if (isDocModalOpen()) renderModalBody();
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
      case 'add-link':
        return; // the form's submit handler does it
      case 'refresh': {
        const found = docByKey(docId);
        if (found?.url) addLink(found.url, docId);
        return;
      }
      case 'more':
        processRest(docId);
        return;
      case 'copy':
        copyKey = copyKey === docId ? null : docId;
        copyTarget = String(otherTables()[0]?.id ?? '');
        confirmDeleteKey = null;
        modalError = '';
        modalHint = '';
        renderModalBody();
        getModal().querySelector('#doc-copy-target')?.focus();
        return;
      case 'copy-cancel':
        copyKey = null;
        renderModalBody();
        return;
      case 'copy-do':
        copyDoc();
        return;
      case 'upload-cancel':
      case 'upload-retry':
      case 'conflict-replace':
      case 'conflict-both': {
        const item = uploads.find(other => other.uid === docId);
        if (!item) return;
        if (act === 'upload-cancel') {
          if (['error', 'duplicate'].includes(item.status)) {
            removeUpload(item);
            refreshUploadViews();
          } else {
            cancelUpload(item);
          }
          return;
        }
        if (act === 'upload-retry') {
          item.error = item.errorKey = '';
          item.status = item.replace || item.force ? 'ready' : 'queued';
        } else {
          if (act === 'conflict-replace') item.replace = item.conflict.id;
          else item.force = true;
          item.status = 'ready';
        }
        refreshUploadViews();
        pump();
        return;
      }
      case 'ask-delete':
        copyKey = null;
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
      case 'vision-toggle':
        visionOpen = !visionOpen;
        renderVisionBar();
        return;
      case 'vision-mode':
        setVisionMode(control.dataset.visionMode || 'eco');
        return;
      case 'open-vision-settings': {
        const dialog = getModal();
        if (dialog && dialog.open && (dialog.classList.contains('doc-modal') || dialog.classList.contains('doc-preview-modal'))) {
          dialog.close();
        }
        window.agoraVision?.openSettings?.();
        return;
      }
      case 'insert-inspect':
        window.agoraVision?.insertInspect?.();
        return;
      case 'dismiss-notice':
        clearInlineNotice();
        return;
      case 'close-modal': {
        const dialog = getModal();
        if (dialog && dialog.open) dialog.close();
        return;
      }
    }
  }

  // Arrow keys move through the vision modes, as radio groups do.
  function handleRadioKeys(event) {
    const current = event.target.closest?.('.doc-vision-mode');
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!current || !step) return;
    event.preventDefault();
    const next = VISION_MODES[(VISION_MODES.indexOf(current.dataset.visionMode) + step + VISION_MODES.length) % VISION_MODES.length];
    setVisionMode(next);
    visionBarEl.querySelector(`[data-vision-mode="${next}"]`)?.focus();
  }

  function init() {
    render();
    bindChatDragDrop();
    document.addEventListener('click', handleDocClick);
    document.addEventListener('paste', handlePaste);
    document.addEventListener('keydown', handleRadioKeys);

    const observer = new MutationObserver(() => {
      render();
      if (isDocModalOpen()) renderModalBody();
      else if (isPreviewModalOpen() && previewKey) openPreviewModal(previewKey);
    });
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['lang']
    });
  }

  window.agoraDocs = {
    reset,
    ids,
    sent,
    render,
    visionMode,
    resetVisionMode,
    hasVisuals: hasSelectedVisuals,
    previewOf: id => getPreviewUrl(keyOf(id)),
    metaOf: id => docByKey(keyOf(id)),
    renderMessageDocs
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
