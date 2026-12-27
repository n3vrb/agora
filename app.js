const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
  ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));

const copy = {
  brand: ['Fikir masası', 'A table for ideas'], close: ['Kapat', 'Close'],
  chats: ['Sohbetler', 'Conversations'], groups: ['Masalar', 'Tables'],
  newGroup: ['Yeni masa', 'New table'], editGroup: ['Masayı düzenle', 'Edit table'],
  direct: ['Baş başa', 'One to one'], participants: ['Katılımcılar', 'Participants'],
  theme: ['Temayı değiştir', 'Switch theme'], settings: ['Ayarlar', 'Settings'],
  characters: ['Karakterler', 'Characters'], appearance: ['Görünüm', 'Appearance'],
  connections: ['Bağlantılar', 'Connections'], models: ['Modeller', 'Models'],
  integrations: ['Entegrasyonlar', 'Integrations'], memory: ['Hafıza', 'Memory'],
  usage: ['Kullanım', 'Usage'], about: ['Bu masada', 'At this table'],
  fiction: ['Karakterler yapay zekâ tarafından canlandırılır.', 'The characters are portrayed by AI.'],
  typeHere: ['Aklından ne geçiyor?', 'What’s on your mind?'],
  message: ['Mesaj', 'Message'], send: ['Gönder', 'Send'], stop: ['Durdur', 'Stop'],
  mention: ['Bir karaktere söz ver', 'Invite a character to speak'],
  deep: ['Bu tur için ayrıntılı yanıt iste', 'Ask for a detailed reply this turn'],
  auto: ['Serbest tartışma', 'Free discussion'], round: ['Sırayla sohbet', 'Take turns'],
  limit: ['Tartışma mesaj sınırı', 'Discussion message limit'],
  max: ['En fazla', 'Up to'], autoLimit: ['Otomatik', 'Automatic'],
  autoLimitHint: ['Konuya göre 1–8 mesaj', '1–8 messages, depending on the topic'], shortcut: ['Enter ↵ gönder · Shift + Enter yeni satır', 'Enter ↵ to send · Shift + Enter for a new line'],
  you: ['Sen', 'You'], reply: ['Yanıtla', 'Reply'], cancelReply: ['Yanıtı iptal et', 'Cancel reply'],
  sending: ['Gönderiliyor…', 'Sending…'], switching: ['Sohbet açılıyor…', 'Opening conversation…'],
  thinking: ['yazıyor…', 'is writing…'], retry: ['Tekrar dene', 'Try again'],
  wait: ['Yükleniyor…', 'Loading…'], save: ['Kaydet', 'Save'], saved: ['Kaydedildi.', 'Saved.'],
  selectTwo: ['En az iki karakter seç.', 'Select at least two characters.'],
  groupName: ['Masa adı', 'Table name'], openDirect: ['Baş başa konuş', 'Start a direct chat'],
  model: ['Model', 'Model'], provider: ['Sağlayıcı', 'Provider'],
  noModel: ['Model seçilmedi', 'No model selected'],
  fromList: ['Listeden model seç', 'Choose a listed model'],
  customModel: ['Model kimliği', 'Model ID'],
  modelHint: ['Seçim karakterin tüm sohbetleri için geçerli.', 'This choice applies to the character in every conversation.'],
  characterModels: ['Karakter modelleri', 'Character models'],
  visionModel: ['Görsel inceleme modeli', 'Vision model'],
  visionModelAuto: ['Otomatik', 'Auto'],
  visionModelAutoFull: ['Otomatik (en uygun model)', 'Auto (best available model)'],
  visionModelDesc: [
    'Eklenen görselleri ve ekran görüntülerini incelemek için tercih edilen model. Otomatik seçiliyken uygun bir model kendiliğinden seçilir. GitHub Copilot görsel inceleme için kullanılmaz.',
    'Preferred model for inspecting attached images and screenshots. Auto picks a suitable model automatically. GitHub Copilot is excluded from vision.'
  ],
  visionModelHint: [
    'Görseller Gönder’e basana kadar buluta gönderilmez. Sohbette /incele veya "@Feynman sen de bir incele" yazarak tek bir karakterin doğrudan incelemesini isteyebilirsin.',
    'Visuals stay local until you press Send. In chat, use /incele or "@Feynman sen de bir incele" to ask a specific character to inspect directly.'
  ],
  visionModelsRefresh: ['Görsel modellerini yenile', 'Refresh vision models'],
  visionCopilotExcluded: ['GitHub Copilot görsel inceleme için desteklenmez.', 'GitHub Copilot is not supported for vision.'],
  attachmentOnly: ['Ek', 'Attachment'],
  modelSetup: ['Sohbete başlamak için bir model bağla.', 'Connect a model to start chatting.'],
  setup: ['Kuruluma başla', 'Set up models'],
  setupTitle: ['Kendi hesabınla bağlan', 'Connect with your own account'],
  setupIntro: ['Kullandığın sağlayıcının yerel oturumu veya Ollama ile başla. Ardından bir karaktere model ata.', 'Start with your provider’s local sign-in or Ollama. Then assign a model to a character.'],
  connectHint: ['Kurulum ve giriş için sağlayıcının kendi terminalini kullan. Bu ekrandan bağlantı durumunu yenileyebilirsin.', 'Use the provider’s own terminal to set up and sign in. You can refresh the connection status here.'],
  refresh: ['Durumu yenile', 'Refresh status'], finish: ['Kurulumu tamamla', 'Finish setup'],
  signIn: ['Oturum aç', 'Sign in'],
  signInOpened: ['Açılan terminalde oturum aç, ardından bağlantı durumunu yenile.', 'Sign in using the terminal that opened, then refresh the connection status.'],
  skip: ['Daha sonra', 'Later'], chooseModel: ['Karaktere model ata', 'Assign a model to a character'],
  applyUnassigned: ['Aynı modeli henüz modeli olmayan tüm karakterlere uygula', 'Use this model for every character without one'],
  enabled: ['Etkin', 'Enabled'], optional: ['İsteğe bağlı', 'Optional'],
  available: ['Erişilebilir', 'Available'], unavailable: ['Erişilemiyor', 'Unavailable'],
  signedIn: ['Oturum açık', 'Signed in'], signedOut: ['Oturum kapalı', 'Signed out'],
  unverified: ['Oturum doğrulanmadı', 'Sign-in unverified'],
  allow: ['Etkinleştir', 'Enable'],
  ownAccount: ['Yanıtlar kendi hesabının kotasını kullanır.', 'Replies use your own account’s allowance.'],
  local: ['Yerel', 'Local'], noProvider: ['İsteğe bağlı sağlayıcıyı etkinleştirmek için Bağlantılar bölümünü aç.', 'Open Connections to enable the optional provider.'],
  language: ['Dil', 'Language'], light: ['Açık', 'Light'], dark: ['Koyu', 'Dark'],
  usageTitle: ['Kaydedilen yanıtlar', 'Recorded replies'],
  usageInfo: ['Agora’da kaydedilen model yanıtlarının sayısı.', 'Model replies recorded by Agora.'],
  usageAll: ['Tüm sohbetler', 'All conversations'], usageHere: ['Bu sohbet', 'This conversation'],
  replies: ['Yanıt', 'Replies'], noUsage: ['Henüz kaydedilmiş model yanıtı yok.', 'There are no recorded model replies yet.'],
  byProvider: ['Sağlayıcıya göre', 'By provider'], byModel: ['Modele göre', 'By model'],
  memorySearch: ['Bu sohbette ara', 'Search this conversation'], search: ['Ara', 'Search'],
  noMemory: ['Eşleşen mesaj bulunamadı.', 'No messages matched.'],
  anySpeaker: ['Tüm konuşmacılar', 'All speakers'], memoryCount: ['eşleşme', 'matches'],
  jump: ['Mesaja git', 'Jump to message'],
  altayIntro: ['Altay ile ileride ortak bağlam kullanılabilecek. Bu sürümde bağlantı kapalı.', 'Shared context with Altay is planned. The connection is off in this version.'],
  routerBilling: ['OpenRouter kendi API anahtarını kullanır. Model çağrıları hesabına ücret yansıtabilir.', 'OpenRouter uses your API key. Model calls can incur charges on your account.'],
  preview: ['Önizleme', 'Preview'], disabled: ['Kapalı', 'Off'],
  newCharacter: ['Yeni karakter', 'New character'], editCharacter: ['Karakteri düzenle', 'Edit character'],
  import: ['İçe aktar', 'Import'], export: ['Dışa aktar', 'Export'], archive: ['Arşivle', 'Archive'],
  archiveConfirm: ['Karakteri arşivle?', 'Archive this character?'],
  archiveInfo: ['Karakteri yeni sohbetlerde ve katılımcı seçiminde gizle.', 'Hide the character from new chats and participant selection.'],
  imported: ['Karakterler içe aktarıldı.', 'Characters imported.'],
  name: ['Ad', 'Name'], role: ['Rol', 'Role'], behavior: ['Davranış ve konuşma tarzı', 'Behavior and conversation style'],
  roleName: ['Karakter rolü', 'Character role'], prompt: ['Kişilik ve davranış yönergesi', 'Personality and behavior instructions'],
  topics: ['Konular ve ilgi alanları', 'Topics and interests'], tone: ['Ton', 'Tone'],
  sharedMemory: ['Masadaki geçmişi', 'Exchanges at this table'],
  style: ['Üslup', 'Style'], perspective: ['Bakış açısı', 'Perspective'],
  avatar: ['Avatar', 'Avatar'], uploadAvatar: ['Görsel yükle', 'Upload image'], clearAvatar: ['Görseli kaldır', 'Remove image'],
  avatarError: ['PNG, JPEG veya WebP biçiminde, en fazla 128 KB boyutunda bir görsel seç.', 'Choose a PNG, JPEG, or WebP image up to 128 KB.'],
  importError: ['Geçerli bir Agora karakter JSON dosyası seç.', 'Choose a valid Agora character JSON file.'],
  importFile: ['Karakter JSON dosyası', 'Character JSON file'],
  member: ['karakter', 'character'], members: ['karakter', 'characters'],
  everyone: ['Herkes', 'Everyone'], mentionWho: ['Kime söz verelim?', 'Who should speak?'],
  typingMany: ['yazıyor…', 'are writing…'],
  today: ['Bugün', 'Today'], yesterday: ['Dün', 'Yesterday'],
  react: ['Tepki ver', 'React'], pin: ['Sabitle', 'Pin'], unpin: ['Sabitlemeyi kaldır', 'Unpin'],
  messageTools: ['Mesaj işlemleri', 'Message actions'], tableMemory: ['Masa hafızası', 'Table memory'],
  vote: ['Masada oylama başlat', 'Ask the table to vote'], tally: ['Oylama sonucu', 'Vote result'],
  unread: ['okunmamış', 'unread'], newBelow: ['yeni mesaj', 'new message'], newBelowMany: ['yeni mesaj', 'new messages'],
  notify: ['Bildirimler', 'Notifications'],
  notifyHint: ['Pencere gizliyken yeni mesajları bildir.', 'Tell me about new messages while the window is hidden.'],
  notifyAsking: ['İzin bekleniyor…', 'Waiting for permission…'],
  notifyDenied: ['Bildirim izni verilmedi. Tarayıcı ya da Windows bildirim ayarlarından izin verip yeniden dene.', 'Permission was not granted. Allow notifications in the browser or Windows settings, then try again.'],
  notifyUnavailable: ['Bu pencere bildirim göstermeyi desteklemiyor. Sekme başlığındaki sayaç çalışmaya devam eder.', 'This window cannot show notifications. The counter in the title still works.'],
  emptyTitle: ['Masada ne var?', 'What’s on the table?'],
  emptyCopy: ['Bir fikir ortaya at ya da @ ile sözü birine ver.', 'Bring an idea to the table or use @ to invite someone to speak.'],
  directCopy: ['Bu sohbet yalnızca bu karakterle aranızda kalır.', 'A separate conversation with this character.'],
  starterLabel: ['Sohbeti başlat', 'Start the conversation'],
  starters: [
    ['Bir fikri ne zaman savunmayı bırakmalı?', 'When should you stop defending an idea?'],
    ['Yapay zekâ merakımızı köreltiyor mu?', 'Is AI making us less curious?'],
    ['Boş zamanımız artsa daha yaratıcı olur muyduk?', 'Would more free time make us more creative?']
  ]
};

const paths = {
  x:'M6 6l12 12M6 18 18 6', plus:'M12 5v14M5 12h14',
  menu:'M4 6h16M4 12h16M4 18h16', up:'M12 19V5m-6 6 6-6 6 6',
  edit:'M14 5l5 5M4 20l5-1L21 7l-4-4L5 15Z', sidebar:'M3 5h18v14H3zM15 5v14',
  users:'M15 21v-2a6 5 0 0 0-12 0v2M9 3a4 4 0 1 0 .01 0M16 3a4 4 0 0 1 0 8M18 15q4 1 4 6',
  reply:'m9 5-6 6 6 6m-5-6h9q7 0 8 8', diagonal:'M6 18 18 6M8 6h10v10',
  moon:'M20 16A9 9 0 0 1 8 4a9 9 0 1 0 12 12Z',
  sun:'M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2',
  idea:'M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9ZM10 21h4',
  temple:'M2 8l10-5 10 5ZM5 11v7m5-7v7m4-7v7m5-7v7M3 21h18',
  lab:'M8 3h8M10 3v7L4 20q0 1 2 1h12q2 0 2-1l-6-10V3M8 14h8',
  sparkle:'M12 2q0 10 10 10-10 0-10 10 0-10-10-10 10 0 10-10Z',
  portrait:'M4 4h16v16H4zM12 7.5a2.5 2.5 0 1 0 .01 0M7 18v-1c0-3 10-3 10 0v1',
  settings:'m10 2-.8 3-2.8 1.6-3-.8-2 3.4 2.3 2.2v3.2L1.4 17l2 3.4 3-.8 2.8 1.6.8 2.8h4l.8-2.8 2.8-1.6 3 .8 2-3.4-2.3-2.4v-3.2l2.3-2.2-2-3.4-3 .8L14.8 5 14 2zM12 9a3 3 0 1 0 .01 0',
  link:'M10 13a4 4 0 0 0 6 .5l4-4a4 4 0 0 0-5.7-5.7L12 6m0 12-2.3 2.2A4 4 0 0 1 4 14.5l4-4a4 4 0 0 1 6 .5',
  layers:'m12 3 9 5-9 5-9-5Zm9 9-9 5-9-5m18 4-9 5-9-5',
  history:'M3 12a9 9 0 1 1 2 6M3 5v7h7m2-5v5l3 2',
  chart:'M4 5v15h16M8 16v-4m4 4V8m4 8v-6',
  plug:'M9 3v5m6-5v5M6 8h12m-1 0v4a5 5 0 0 1-10 0V8m5 9v4',
  smile:'M12 3a9 9 0 1 0 .01 0M8.5 14.5q3.500 3 7 0M9 9.5v.5m6-.5v.5',
  pin:'M9 3h6l-1 6 4 4H6l4-4ZM12 13v8',
  book:'M12 6c-2-2-6-2-8-1v14c2-1 6-1 8 1 2-2 6-2 8-1V5c-2-1-6-1-8 1Zm0 0v14',
  down:'M12 5v14m-6-6 6 6 6-6',
  chevron:'m9 6 6 6-6 6', stop:'M6 6h12v12H6z',
  compass:'M12 3a9 9 0 1 0 .01 0M15 9l-2 4-4 2 2-4z',
  bolt:'m13 2-8 12h7l-1 8 8-12h-7z',
  feather:'M20 4c-5-3-12 0-12 7v4h4c7 0 10-7 8-11zM4 20 16 8',
  upload:'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  refresh:'M20 7v5h-5M4 17v-5h5m11-1a8 8 0 0 0-13-5M4 13a8 8 0 0 0 13 5'
};

const defaultsEn = ['Questioner', 'Inventor', 'Philosopher', 'Physicist', 'Strategist', 'Skeptic', 'Psychologist', 'Engineer', 'Dreamer', 'Thought partner'];
const defaultsTr = ['Sorgulayıcı', 'Mucit', 'Filozof', 'Fizikçi', 'Stratejist', 'Şüpheci', 'Psikolog', 'Mühendis', 'Hayalperest', 'Düşünce ortağı'];
const providerNames = {codex:'ChatGPT · Codex', claude:'Claude · Claude Code', gemini:'Gemini · Antigravity', ollama:'Ollama', copilot:'GitHub Copilot', openrouter:'OpenRouter'};
const providerCommands = {codex:'codex login', claude:'claude auth login --claudeai', gemini:'agy login', ollama:'ollama serve · ollama pull <model>', copilot:'copilot → /login', openrouter:'OPENROUTER_API_KEY'};
const modelDefaults = {codex:'', claude:'sonnet', gemini:'gemini-4-neon-low', ollama:'', copilot:'', openrouter:''};
const navIcons = ['temple', 'moon', 'idea', 'compass', 'bolt', 'lab'];

const modal = $('modal'), feed = $('feed'), input = $('input'), status = $('status');
let language = 'tr', state = null, group = null, history = [], quoted = null;
let epoch = 0, busy = false, loading = false, providerData = null, monitorModels = [], settingsTab = 'connections';
const drafts = new Map();
const EMOJIS = ['👍', '❤️', '😂', '🤔', '😮', '👎'];
const writing = new Set(), rows = new Map(), pending = [], inFlightDocs = new Set();
let sendChain = Promise.resolve(), overview = {}, overviewTimer = 0, overviewSeq = 0, seenSent = '';
let unseenBelow = 0, hiddenCount = 0, stick = true, typingShown = '';

const tr = key => copy[key]?.[language === 'en' ? 1 : 0] ?? key;
const starter = index => copy.starters[index][language === 'en' ? 1 : 0];
const icon = key => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
const tip = title => `title="${esc(title)}" aria-label="${esc(title)}"`;
const button = (action, body, id = '', cls = '', attributes = '') =>
  `<button type="button" class="${cls}" data-action="${action}" data-n="${esc(id)}" ${attributes}>${body}</button>`;
const iconButton = (action, symbol, title, id = '', cls = 'icon') => button(action, icon(symbol), id, cls, tip(title));
const characters = () => state?.characters ?? [];
const person = id => characters().find(c => c.id === id);
const name = id => id < 0 ? tr('you') : person(id)?.name ?? state?.people?.[id]?.[0] ?? '—';
const role = id => {
  const value = person(id)?.role ?? state?.people?.[id]?.[1] ?? '';
  return language === 'en' && value === defaultsTr[id] ? defaultsEn[id] : value;
};
const model = id => state?.models?.[id] ?? null;
const visionModel = () => typeof state?.vision_model === 'string' ? state.vision_model.trim() : '';
const isCopilotModel = value => {
  const clean = String(value ?? '').trim().toLowerCase();
  return clean === 'copilot' || clean.startsWith('copilot:');
};
const family = value => value?.split(':')[0];
const provider = value => providerNames[family(value)] ?? family(value) ?? tr('noModel');
const modelLabel = value => value ? provider(value) + (value.includes(':') ? ' · ' + value.slice(value.indexOf(':') + 1) : '') : tr('noModel');
const safeAvatar = source => /^data:image\/(?:png|jpeg|webp);base64,[\w+/=]+$/.test(source ?? '');
function avatar(id, size = 38) {
  const character = person(id);
  if (safeAvatar(character?.avatar)) return `<img class="avatar uploaded" alt="" width="${size}" height="${size}" style="--size:${size}px" src="${character.avatar}">`;
  if (id >= 0 && id < 10) return `<span class="avatar portrait" aria-hidden="true" style="--size:${size}px;--position:${id % 5 * 25}% ${id < 5 ? 0 : 100}%"></span>`;
  const initial = name(id).split(/\s+/).slice(0, 2).map(word => Array.from(word)[0]).join('');
  return `<span class="avatar monogram" aria-hidden="true" style="--size:${size}px">${esc(initial)}</span>`;
}

async function api(action, data = {}) {
  if (["docs","doc_upload","doc_delete"].includes(action)) data.id ??= group.id;
  const response = await fetch('/' + action, {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || response.statusText);
  return result;
}

function applyLanguage() {
  document.documentElement.lang = language;
  updateTitle();
  document.querySelectorAll('[data-label]').forEach(el => { el.textContent = tr(el.dataset.label); });
  document.querySelectorAll('[data-tip]').forEach(el => {
    el.title = tr(el.dataset.tip);
    el.setAttribute('aria-label', el.title);
  });
  $('nav').setAttribute('aria-label', tr('chats'));
  input.placeholder = tr('typeHere');
  input.setAttribute('aria-label', tr('message'));
  $('vote').textContent = language === 'en' ? '/vote' : '/oyla';
  $('stop').setAttribute('aria-label', tr('stop'));
  $('limit').setAttribute('aria-label', tr('limit'));
  applyTheme();
}
function applyTheme() {
  const dark = (state?.theme ?? localStorage.getItem('agora-theme')) === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('theme').innerHTML = icon(dark ? 'sun' : 'moon');
  $('theme').setAttribute('aria-pressed', String(dark));
}
function useState(next) {
  state = next;
  group = state.groups.find(item => item.id === group?.id) ?? group;
  language = state.language === 'en' ? 'en' : 'tr';
  applyLanguage();
  window.agoraDocs?.render?.();
}
async function reloadState() {
  useState(await api('state'));
  draw();
  // Names and avatars may have changed: rebuild each message in place.
  rows.forEach(row => { row.sig = ''; });
  typingShown = '';
  timeline();
}
function setModal(title, body, cls = '') {
  modal.className = cls;
  modal.innerHTML = `<div class="modal-head"><h2 id="modal-title">${esc(title)}</h2>${iconButton('dismiss','x',tr('close'))}</div><div class="modal-content">${body}</div>`;
  if (!modal.open) modal.showModal();
}
const notice = text => `<p class="notice" role="status">${esc(text)}</p>`;
const errorLine = () => '<p class="form-error" role="alert" hidden></p>';
function setError(element, message) {
  const error = element.querySelector('.form-error');
  error.textContent = message;
  error.hidden = false;
}
function submit(form, callback) {
  form.addEventListener('submit', async ev => {
    ev.preventDefault();
    const control = form.querySelector('button[type="submit"]');
    control.disabled = true;
    try {
      await callback(new FormData(form));
    } catch (err) {
      setError(form, err.message);
    } finally {
      control.disabled = false;
    }
  });
}

function listTime(ts) {
  const label = dayLabel(ts);
  if (label === tr('today')) return clockTime(ts);
  if (label === tr('yesterday')) return label;
  return format(ts, {day:'numeric', month:'short'});
}
function navEntry(action, value, face, title, item, fallback, active) {
  const info = item ? overview[item.id] : null, last = info?.last;
  const one = item?.ids.length === 1;
  const preview = last
    ? (last.i < 0 ? tr('you') + ': ' : one ? '' : name(last.i) + ': ') + (last.t || tr('attachmentOnly'))
    : fallback;
  const unread = active && !document.hidden ? 0 : info?.unread ?? 0;
  return button(action, `<span class="entry-face">${face}</span><span class="entry-lines">
    <span class="entry-top"><strong>${esc(title)}</strong>${last ? `<time>${esc(listTime(last.ts))}</time>` : ''}</span>
    <span class="entry-bottom"><small>${esc(preview)}</small>${unread ? `<b class="badge">${unread > 99 ? '99+' : unread}<span class="sr-only"> ${tr('unread')}</span></b>` : ''}</span></span>`,
    value, 'nav-entry' + (active ? ' active' : '') + (unread ? ' unread' : ''), active ? 'aria-current="page"' : '');
}
function setList(element, html) {
  if (element.dataset.html === html) return;
  const focused = element.contains(document.activeElement) ? document.activeElement.dataset.n : null;
  element.innerHTML = element.dataset.html = html;
  if (focused != null) [...element.children].find(item => item.dataset.n === focused)?.focus({preventScroll:true});
}
function drawNav() {
  if (!state || !group) return;
  const lastAt = item => (item && overview[item.id]?.last?.ts) || 0;
  const tables = state.groups.filter(item => item.ids.length > 1)
    .map((item, index) => ({item, symbol: navIcons[index % navIcons.length]}))
    .sort((a, b) => lastAt(b.item) - lastAt(a.item));
  setList($('groups'), tables.map(({item, symbol}) =>
    navEntry('group', item.id, `<span class="table-symbol">${icon(symbol)}</span>`, item.name, item,
      item.ids.map(name).join(', '), group.id === item.id)).join(''));
  const direct = characters().filter(character => !character.archived)
    .map(({id}) => ({id, item: state.groups.find(item => item.ids.length === 1 && item.ids[0] === id)}))
    .sort((a, b) => lastAt(b.item) - lastAt(a.item));
  setList($('direct'), direct.map(({id, item}) =>
    navEntry('dm', id, avatar(id, 40), name(id), item, role(id), !!item && group.id === item.id)).join(''));
}
function subtitle() {
  if (writing.size) return [...writing].map(name).join(', ') + ' ' + tr(writing.size > 1 ? 'typingMany' : 'thinking');
  return tr(group.ids.length === 1 ? 'direct' : group.auto ? 'auto' : 'round');
}
function draw() {
  if (!state || !group) return;
  const one = group.ids.length === 1;
  drawNav();
  $('members').innerHTML = group.ids.map(id => button('profile', avatar(id, 39) +
    `<span class="person-lines"><strong>${esc(name(id))}</strong><small>${esc(role(id))}</small><small class="person-provider">${esc(modelLabel(model(id)))}</small></span>${icon('chevron')}`, id, 'person')).join('');
  $('member-count').textContent = group.ids.length + ' ' + tr(one ? 'member' : 'members');
  $('title').innerHTML = `<span class="header-symbol">${one ? avatar(group.ids[0], 36) : icon('temple')}</span><div><h1>${esc(one ? name(group.ids[0]) : group.name)}</h1><small id="subtitle" class="${writing.size ? 'is-typing' : ''}">${esc(subtitle())}</small></div>`;
  refreshMemoryButton();
  $('edit').hidden = one;
  $('auto').hidden = one;
  $('auto').setAttribute('aria-checked', String(group.auto));
  $('limit').hidden = one || !group.auto;
  $('limit').innerHTML = `<option value="0">${tr('autoLimit')}</option>` + Array.from({length:9}, (_, i) => `<option value="${i + 2}">${tr('max')} ${i + 2}</option>`).join('');
  $('limit').value = String(group.limit);
  $('limit').title = group.limit ? tr('limit') : tr('autoLimitHint');
  $('onboarding').innerHTML = state.onboarding ? '' :
    `<div class="setup-card"><span class="setup-symbol">${icon('link')}</span><span>${tr('modelSetup')}</span>${button('settings', tr('setup') + icon('chevron'), '', 'setup-action')}</div>`;
}

// Formatters are costly to create and a long table formats thousands of times.
const formats = new Map();
function format(ts, options) {
  const key = language + JSON.stringify(options);
  if (!formats.has(key)) formats.set(key, new Intl.DateTimeFormat(language === 'en' ? 'en-US' : 'tr-TR', options));
  return formats.get(key).format(ts);
}
const clockTime = ts => format(ts, {hour:'2-digit', minute:'2-digit'});
const asTime = ts => format(ts, {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'});
const nearBottom = () => feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
function toBottom() {
  feed.scrollTop = feed.scrollHeight;
  stick = true;
  unseenBelow = 0;
  showBelow();
}
function showBelow() {
  const control = $('jump-new');
  control.hidden = !unseenBelow;
  control.innerHTML = unseenBelow ? icon('down') + `<span>${unseenBelow} ${tr(unseenBelow > 1 ? 'newBelowMany' : 'newBelow')}</span>` : '';
}
function dayLabel(ts) {
  const date = new Date(ts), today = new Date();
  const days = Math.round((new Date(today.getFullYear(), today.getMonth(), today.getDate()) -
    new Date(date.getFullYear(), date.getMonth(), date.getDate())) / 86400000);
  if (days === 0) return tr('today');
  if (days === 1) return tr('yesterday');
  return format(ts, {day:'numeric', month:'long', ...(date.getFullYear() === today.getFullYear() ? {} : {year:'numeric'})});
}
const excerpt = message => message.t || (message.docs ?? []).map(d => d.name).join(', ') || tr('attachmentOnly');
function docsMarkup(docs) {
  if (!docs?.length) return '';
  return window.agoraDocs?.renderMessageDocs
    ? window.agoraDocs.renderMessageDocs(docs)
    : docs.map(d => '<small>↳ ' + esc(d.name) + '</small>').join('');
}
const who = id => id < 0 ? '' : `style="--who:var(--who-${id % 6})"`;
// `index` is null while a sent message is still on its way to the server.
function messageMarkup(message, index, grouped, docsHtml) {
  const me = message.i < 0, cited = history[message.q];
  // A vote without a reason repeats the label as its text; the badge already says it.
  const text = message.vote && message.t === message.vote ? '' : message.t;
  const clock = clockTime(message.ts);
  const stamp = `<span class="stamp" title="${esc(asTime(message.ts) + (message.model ? ' · ' + modelLabel(message.model) : ''))}"><span class="pin-mark">${icon('pin')}</span>${index === null ? '<span aria-hidden="true">🕓</span><span class="sr-only">' + tr('sending') + '</span>' : `<time>${esc(clock)}</time>`}</span>`;
  const head = !me && !grouped
    ? `<div class="message-meta"><strong>${esc(name(message.i))}</strong>${message.model ? `<small title="${esc(message.model)}">${esc(modelLabel(message.model))}</small>` : ''}</div>`
    : `<span class="sr-only">${esc(name(message.i))}: </span>`;
  const tools = index === null ? '' : `<div class="tools" role="group" aria-label="${tr('messageTools')}">
    <span class="react-wrap">${iconButton('picker', 'smile', tr('react'), index, 'tool')}<span class="picker"></span></span>
    ${!me && group.ids.includes(message.i) ? iconButton('reply', 'reply', tr('reply') + ' · ' + name(message.i), index, 'tool message-reply') : ''}
    ${iconButton('pin', 'pin', tr('pin'), index, 'tool pin-button')}</div>`;
  return `<article ${index === null ? '' : `id="message-${index}" data-at="${index}"`} class="message ${me ? 'me' : ''} ${grouped ? 'grouped' : 'first'} ${index === null ? 'pending' : ''}" tabindex="-1" ${who(message.i)}>
    ${me ? '' : grouped ? '<span class="avatar-gap"></span>' : avatar(message.i, 34)}<div class="message-content">
    <div class="bubble">${head}${message.vote ? `<span class="vote-badge">${esc(message.vote)}</span>` : ''}${cited ? `<button type="button" class="cited" data-action="jump" data-n="${message.q}" ${who(cited.i)}><strong>${esc(name(cited.i))}</strong><span>${esc(excerpt(cited))}</span></button>` : ''}
    ${text ? `<div class="text">${esc(text)}${docsHtml ? '' : stamp}</div>` : ''}${docsHtml}${docsHtml || !text ? stamp : ''}</div>
    <div class="reacts"></div>${tools}</div></article>`;
}
function reactionMarkup(message, index) {
  return Object.entries(message.r ?? {}).filter(([, ids]) => ids?.length).map(([emoji, ids]) => {
    const names = ids.map(name).join(', ');
    return button('react', `<span aria-hidden="true">${esc(emoji)}</span><span>${ids.length}</span>`, index, 'react-pill',
      `data-e="${esc(emoji)}" aria-pressed="${ids.includes(-1)}" title="${esc(names)}" aria-label="${esc(emoji + ' ' + ids.length + ': ' + names)}"`);
  }).join('');
}
function tallyMarkup(votes) {
  if (votes.length < 2) return '';
  const counts = new Map();
  for (const message of votes) {
    const key = message.vote.trim().toLocaleLowerCase(language);
    if (!counts.has(key)) counts.set(key, {label: message.vote.trim(), names: []});
    counts.get(key).names.push(name(message.i));
  }
  const entries = [...counts.values()].sort((a, b) => b.names.length - a.names.length);
  return `<section class="tally" aria-label="${tr('tally')}"><h3>${tr('tally')}</h3><ul>${entries.map(entry =>
    `<li title="${esc(entry.names.join(', '))}"><span>${esc(entry.label)}</span><strong>${entry.names.length}</strong>
    <span class="bar" aria-hidden="true"><span style="width:${Math.round(entry.names.length / entries[0].names.length * 100)}%"></span></span>
    <span class="sr-only">${esc(entry.names.join(', '))}</span></li>`).join('')}</ul></section>`;
}
function element(html) {
  const holder = document.createElement('template');
  holder.innerHTML = html.trim();
  return holder.content.firstElementChild;
}
function emptyFeed() {
  const one = group.ids.length === 1;
  const title = one ? (language === 'tr' ? name(group.ids[0]) + ' ile baş başa' : 'One to one with ' + name(group.ids[0])) : tr('emptyTitle');
  feed.innerHTML = `<div class="empty">
    <div class="hero-visual" aria-hidden="true"><span class="orbit"></span><span class="orbit-dot dot-one"></span><span class="orbit-dot dot-two"></span><div class="faces">${group.ids.slice(0, 5).map(id => avatar(id, one ? 76 : 56)).join('')}</div></div>
    <h2>${esc(title)}</h2><p>${tr(one ? 'directCopy' : 'emptyCopy')}</p>
    <div class="starter-grid" aria-label="${tr('starterLabel')}">${['compass','sparkle','idea'].map((symbol, i) =>
      button('starter', `<span class="starter-symbol">${icon(symbol)}</span><span>${esc(starter(i))}</span>${icon('diagonal')}`, i, 'starter')).join('')}</div>
    </div>`;
}
// Adds or replaces only the messages that changed; the rest of the feed is left alone.
// Scrolls to the newest message when asked to, or when the reader is already there.
function timeline(scroll = false) {
  if (!group || loading) return;
  const follow = scroll || nearBottom();
  const mine = pending.filter(item => item.g === group.id);
  if (!history.length && !mine.length) {
    rows.clear();
    typingShown = '';
    emptyFeed();
    return;
  }
  let list = feed.querySelector(':scope > .rows');
  if (!list) {
    feed.innerHTML = '<div class="rows"></div><div class="outbox"></div><div class="typing-list" aria-hidden="true"></div>';
    list = feed.firstElementChild;
    rows.clear();
    typingShown = '';
  }
  let previous = null, previousDay = '', after = null, votes = [];
  history.forEach((message, index) => {
    const date = new Date(message.ts).toDateString();
    const newDay = date !== previousDay;
    const day = newDay ? dayLabel(message.ts) : '';
    previousDay = date;
    const grouped = previous?.i === message.i && (!!message.more || (!newDay && message.ts - previous.ts < 300000));
    const docsHtml = docsMarkup(message.docs);
    const sig = JSON.stringify([language, message.i, message.ts, message.t, message.q, message.model, message.vote,
      grouped, day, docsHtml, group.ids.includes(message.i)]);
    let row = rows.get(index);
    if (!row || row.sig !== sig) {
      const node = element(`<div class="row">${newDay ? `<div class="day"><span>${esc(day)}</span></div>` : ''}
        ${messageMarkup(message, index, grouped, docsHtml)}<div class="tally-slot"></div></div>`);
      if (row) row.el.replaceWith(node);
      else if (after) after.after(node);
      else list.prepend(node);
      row = {el:node, sig, reacts:'', tally:''};
      rows.set(index, row);
      refreshPin(row, index);
    }
    const reacts = reactionMarkup(message, index);
    if (row.reacts !== reacts) row.el.querySelector('.reacts').innerHTML = row.reacts = reacts;
    if (message.vote) votes.push(message);
    else if (!message.more) votes = [];
    const next = history[index + 1];
    const tally = votes.length && !next?.vote && !next?.more ? tallyMarkup(votes) : '';
    if (row.tally !== tally) row.el.querySelector('.tally-slot').innerHTML = row.tally = tally;
    after = row.el;
    previous = message;
  });
  rows.forEach((row, index) => {
    if (!history[index]) { row.el.remove(); rows.delete(index); }
  });
  const outbox = feed.querySelector(':scope > .outbox');
  outbox.innerHTML = mine.map(item => messageMarkup(item.m, null, false, docsMarkup(item.m.docs))).join('');
  renderTyping();
  if (follow) toBottom();
}
function renderTyping() {
  const list = feed.querySelector(':scope > .typing-list');
  const ids = [...writing];
  if (!list || typingShown === ids.join()) return;
  const follow = nearBottom();
  typingShown = ids.join();
  list.innerHTML = ids.map(id => `<div class="typing" ${who(id)}>${avatar(id, 34)}<span class="bubble dots"><i></i><i></i><i></i></span></div>`).join('');
  if (follow) feed.scrollTop = feed.scrollHeight;
}
function showWriting() {
  const small = $('subtitle');
  if (small && group) {
    small.textContent = subtitle();
    small.classList.toggle('is-typing', !!writing.size);
  }
  const live = writing.size && group ? subtitle() : '';
  if ($('typing-live').textContent !== live) $('typing-live').textContent = live;
  renderTyping();
}
function refreshMemoryButton() {
  $('memory').hidden = !window.agoraMemory?.open;
}
function refreshPin(row, index) {
  const control = row.el.querySelector('.pin-button');
  if (!control) return;
  const pinned = !!window.agoraMemory?.isPinned?.(index);
  control.hidden = !window.agoraMemory?.pin;
  control.setAttribute('aria-pressed', String(pinned));
  control.title = tr(pinned ? 'unpin' : 'pin');
  control.setAttribute('aria-label', control.title);
  row.el.querySelector('.message').classList.toggle('pinned', pinned);
}
function quote(index = null) {
  quoted = index;
  const message = history[index];
  $('quote').innerHTML = message ? `<span>${esc(name(message.i))} · ${esc(excerpt(message))}</span>${iconButton('clearQuote','x',tr('cancelReply'))}` : '';
  if (message) input.focus();
}
function setActivity(text = '', nextBusy = false) {
  busy = nextBusy;
  if (!busy) writing.clear();
  status.textContent = text;
  $('stop').hidden = !busy;
  $('send').disabled = loading || !group;
  showWriting();
}

function updateTitle() {
  document.title = (hiddenCount ? `(${hiddenCount}) ` : '') + 'Agora · ' + tr('brand');
}
const notifyOn = () => (state?.notify ?? localStorage.getItem('agora-notify') === '1') &&
  'Notification' in window && Notification.permission === 'granted';
function announce(messages) {
  if (!document.hidden || !messages.length) return;
  hiddenCount += messages.length;
  updateTitle();
  if (!notifyOn()) return;
  const message = messages.at(-1);
  try {
    const toast = new Notification(group.ids.length > 1 ? `${name(message.i)} · ${group.name}` : name(message.i),
      {body: excerpt(message).slice(0, 160), tag: 'agora-' + group.id});
    toast.onclick = () => { window.focus(); toast.close(); };
  } catch {}
}
async function setNotify(on) {
  const note = $('notify-status');
  let message = '';
  if (on) {
    if (!('Notification' in window)) message = tr('notifyUnavailable');
    else {
      if (note) note.textContent = tr('notifyAsking');
      let permission = Notification.permission;
      try {
        // Some embedded windows never answer the request.
        if (permission === 'default') permission = await Promise.race([Notification.requestPermission(),
          new Promise(resolve => setTimeout(resolve, 30000, 'default'))]);
      } catch { permission = 'denied'; }
      if (permission !== 'granted') message = tr('notifyDenied');
    }
  }
  const value = on && !message;
  localStorage.setItem('agora-notify', value ? '1' : '0');
  await api('preferences', {notify: value}).then(useState);
  if (note?.isConnected) {
    note.textContent = message;
    $('notify').checked = value;
  }
}

function refreshOverview() {
  clearTimeout(overviewTimer);
  overviewTimer = setTimeout(loadOverview, 120);
}
async function loadOverview() {
  const request = ++overviewSeq;
  try {
    const data = await api('overview');
    if (request !== overviewSeq) return;
    overview = data.groups ?? {};
  } catch { return; }
  drawNav();
}
function markSeen() {
  if (!group || loading || document.hidden || !history.length) return;
  const key = group.id + ':' + history.length;
  if (overview[group.id]) overview[group.id].unread = 0;
  if (seenSent === key) return;
  seenSent = key;
  api('seen', {id:group.id, count:history.length}).then(refreshOverview, () => {});
}
// Applies one turn result: new messages and changed reactions.
function receive(result) {
  const items = result.ms ?? (result.m ? [{at:result.at, m:result.m}] : []);
  const reactions = result.reactions ?? [];
  if (!items.length && !reactions.length) return;
  const reading = !nearBottom();
  const arrived = [];
  for (const {at, m} of items) {
    if (!history[at]) arrived.push(m);
    history[at] = m;
  }
  for (const {at, r} of reactions) if (history[at]) history[at] = {...history[at], r};
  timeline();
  if (reading && arrived.length) {
    unseenBelow += arrived.length;
    showBelow();
  }
  if (arrived.length) {
    announce(arrived);
    markSeen();
    refreshOverview();
  }
}

function updateDrawers() {
  const narrow = matchMedia('(max-width: 1080px)').matches;
  const aside = $('aside');
  const navOpen = $('nav').classList.contains('open');
  const asideOpen = aside.classList.contains('open');
  $('toggle-members').setAttribute('aria-expanded', String(narrow ? asideOpen : !aside.classList.contains('off')));
  $('menu').setAttribute('aria-expanded', String(navOpen));
  $('scrim').hidden = !navOpen && !asideOpen;
}
function closeDrawers() {
  $('nav').classList.remove('open');
  $('aside').classList.remove('open');
  updateDrawers();
}
async function cancelTurn() {
  epoch++;
  const id = group?.id;
  const active = busy;
  setActivity();
  if (active && id) await api('stop', {id});
}
async function switchTo(next) {
  if (!next) return;
  const stopping = cancelTurn();
  const current = epoch;
  if (group) drafts.set(group.id, input.value);
  group = next;
  window.agoraDocs?.reset();
  window.agoraMemory?.reset?.();
  history = [];
  rows.clear();
  unseenBelow = 0;
  showBelow();
  quote();
  input.value = drafts.get(group.id) ?? '';
  resize();
  closeDrawers();
  loading = true;
  setActivity();
  draw();
  feed.innerHTML = `<div class="loading">${tr('switching')}</div>`;
  try {
    await stopping;
    await sendChain;
    const items = await api('history', {id:next.id});
    if (current !== epoch) return;
    history = items;
  } finally {
    if (current === epoch) {
      loading = false;
      setActivity();
      timeline(true);
      markSeen();
      refreshOverview();
    }
  }
}
// Characters in the same wave write at the same time. Each message appears as soon as it is ready.
async function converse(id, key, wave, current) {
  const waiting = [...wave], failures = [];
  async function worker() {
    while (waiting.length && current === epoch) {
      const speaker = waiting.shift();
      writing.add(speaker);
      showWriting();
      let result = {};
      try {
        result = await api('turn', {id, key, i: speaker});
      } catch (err) {
        if (current === epoch) failures.push(name(speaker) + ': ' + err.message);
      }
      if (current !== epoch) return;
      writing.delete(speaker);
      receive(result);
      if (result.failed != null) failures.push(name(result.failed) + ': ' + result.error);
      if (result.wave) waiting.push(...result.wave);
      showWriting();
    }
  }
  while (waiting.length && current === epoch) {
    await Promise.all(Array.from({length: Math.min(3, waiting.length)}, worker));
  }
  return failures;
}
// Parallel turns can report reactions out of order; the server's history has the final ones.
async function reconcileReactions(id, current) {
  const items = await api('history', {id}).catch(() => null);
  if (!items || current !== epoch || group.id !== id || loading) return;
  let changed = false;
  history.forEach((message, index) => {
    const r = items[index]?.r;
    if (!items[index] || JSON.stringify(message.r ?? {}) === JSON.stringify(r ?? {})) return;
    history[index] = {...message, r};
    changed = true;
  });
  if (changed) timeline();
}
// Puts an unsent message back where the reader can see it, without overwriting newer typing.
function restore(id, text, quoteIndex) {
  const merge = now => [text, now].filter(part => part?.trim()).join('\n');
  if (group?.id !== id || loading) {
    drafts.set(id, merge(drafts.get(id)));
    return;
  }
  input.value = merge(input.value);
  resize();
  if (quoted === null && quoteIndex !== null) quote(quoteIndex);
}
// Sending while characters are still writing is allowed: it starts a new round and the old one is ignored.
async function send(retry = false) {
  const message = input.value.trim();
  const docs = (window.agoraDocs?.ids?.() ?? []).filter(doc => !inFlightDocs.has(doc));
  if (loading || !group || (retry ? busy : !message && !docs.length)) return;
  const rawMode = window.agoraDocs?.visionMode?.() ?? 'eco';
  const vision_mode = rawMode === 'direct' || rawMode === 'council' ? rawMode : 'eco';
  const vision_model = isCopilotModel(visionModel()) ? '' : visionModel();
  const id = group.id, current = ++epoch, q = quoted, raw = input.value;
  let waitingItem = null;
  writing.clear();
  if (!retry) {
    waitingItem = {g:id, m:{i:-1, t:message, q, ts:Date.now(),
      docs: docs.map(doc => ({id:doc, name:window.agoraDocs?.metaOf?.(doc)?.name ?? tr('attachmentOnly')}))}};
    pending.push(waitingItem);
    docs.forEach(doc => inFlightDocs.add(doc));
    input.value = '';
    drafts.delete(id);
    resize();
    quote();
  }
  setActivity('', true);
  timeline(!retry);
  const settle = () => {
    if (!waitingItem) return;
    pending.splice(pending.indexOf(waitingItem), 1);
    docs.forEach(doc => inFlightDocs.delete(doc));
  };
  // One send at a time, so messages reach the table in the order they were written.
  const request = sendChain.then(() => api(retry ? 'continue' : 'send', {id, t:message, q, docs, vision_mode, vision_model}));
  sendChain = request.catch(() => {});
  try {
    let result;
    try {
      result = await request;
    } catch (err) {
      settle();
      if (!retry) restore(id, raw, q);
      if (group.id !== id || loading) return;
      timeline();
      if (current === epoch) setActivity(err.message);
      else status.textContent = err.message;
      return;
    }
    settle();
    if (!retry) {
      const selected = window.agoraDocs?.ids?.() ?? [];
      if (group.id === id && selected.every(doc => docs.includes(doc))) {
        window.agoraDocs?.sent?.();
        window.agoraDocs?.resetVisionMode?.();
      }
    }
    refreshOverview();
    if (group.id !== id || loading) return;
    history = result.h;
    timeline(!retry && current === epoch);
    markSeen();
    if (current !== epoch) return;
    const failures = await converse(id, result.key, result.wave ?? [result.next], current);
    if (current !== epoch) return;
    setActivity(failures.join(' · '));
    if (failures.length) offerRetry();
    await reconcileReactions(id, current);
  } catch (err) {
    if (current !== epoch) return;
    setActivity(err.message);
    offerRetry();
  }
}
function offerRetry() {
  if (history.at(-1)?.i === -1) status.insertAdjacentHTML('beforeend', button('retry', esc(tr('retry'))));
}
async function stopRound() {
  const id = group.id;
  await cancelTurn();
  const current = epoch;
  // Keep any reply that was finished just before the stop.
  const items = await api('history', {id});
  if (current !== epoch || group.id !== id || loading) return;
  history = items;
  timeline();
  markSeen();
  refreshOverview();
}

async function setMode(auto) {
  if (!group || loading) return;
  const id = group.id, limit = Number($('limit').value);
  await cancelTurn();
  const updated = await api('mode', {id,auto,limit});
  const item = state.groups.find(existing => existing.id === id);
  Object.assign(item, updated);
  draw();
}
function groupForm(edit) {
  const existing = edit ? group : null;
  setModal(tr(edit ? 'editGroup' : 'newGroup'), `<form class="form">
    <label class="field">${tr('groupName')}<input name="name" required maxlength="40" value="${esc(existing?.name)}"></label>
    <fieldset><legend>${tr('participants')}</legend><div class="check-grid">${characters().filter(character => !character.archived || existing?.ids.includes(character.id)).map(({id}) =>
    `<label class="check"><input type="checkbox" name="ids" value="${id}" ${existing?.ids.includes(id) ? 'checked' : ''}>${avatar(id, 30)}<span>${esc(name(id))}</span></label>`).join('')}</div></fieldset>
    <small>${tr('selectTwo')}</small>${errorLine()}<div class="form-actions"><button class="primary" type="submit">${tr('save')}</button></div></form>`);
  const form = modal.querySelector('form');
  submit(form, async values => {
    const ids = values.getAll('ids').map(Number);
    if (ids.length < 2) throw new Error(tr('selectTwo'));
    const saved = await api(edit ? 'edit' : 'create', {id:existing?.id,name:values.get('name'),ids});
    if (existing) Object.assign(existing, saved);
    else state.groups.push(saved);
    modal.close();
    await switchTo(existing ?? saved);
  });
}

function option(value, text, selected = false) {
  return `<option value="${esc(value)}" ${selected ? 'selected' : ''}>${esc(text)}</option>`;
}
function providerStatus(item) {
  if (!item.enabled) return tr('disabled');
  if (!item.available) return tr('unavailable');
  if (item.kind === 'local') return tr('available');
  if (item.authenticated == null) return tr('unverified');
  return tr(item.authenticated ? 'signedIn' : 'signedOut');
}
function providerRows() {
  return (providerData?.providers ?? []).map(item => `<div class="setting-card provider-card">
    <div><strong>${esc(item.name || providerNames[item.id])}</strong>
    <span class="pill ${item.enabled && item.available && item.authenticated !== false ? 'available' : ''}">${providerStatus(item)}</span>
    <small>${tr(item.id === 'openrouter' ? 'routerBilling' : item.kind === 'local' ? 'local' : item.kind === 'optional' ? 'optional' : 'ownAccount')}</small>
    <code>${esc(item.login_command ?? providerCommands[item.id])}</code></div>
    ${item.can_launch_login ? button('provider-login',tr('signIn'),item.id,'secondary') : ''}
    ${item.kind === 'optional' ? `<label class="setting-switch"><input type="checkbox" name="provider-enable" value="${esc(item.id)}" aria-label="${esc(item.name + ' · ' + tr('enabled'))}" ${item.enabled ? 'checked' : ''}><span class="switch"></span></label>` : ''}
    </div>`).join('');
}
function connectPanel() {
  return `<div class="setting-intro">
    <h3>${tr('setupTitle')}</h3><p>${tr('setupIntro')}</p><small>${tr('connectHint')}</small>
    <div class="inline-actions">${button('providers-refresh',icon('refresh') + tr('refresh'),'','secondary')}
    ${button('setting-tab',tr('chooseModel') + icon('chevron'),'models','secondary')}</div>
    </div>${errorLine()}<div id="provider-feedback"></div><div id="provider-rows" class="setting-stack">${providerData ? providerRows() : notice(tr('wait'))}</div>
    ${state.onboarding ? '' : `<div class="form-actions">${button('onboard-later',tr('skip'))}</div>`}`;
}
function visionModelGroups() {
  const current = visionModel();
  const currentFamily = current ? family(current) : '';
  const providersList = providerData?.providers ?? [];
  const enabledByProvider = new Map(providersList.map(entry => [entry.id, !!entry.enabled]));
  const namesByProvider = new Map(providersList.map(entry => [entry.id, entry.name || providerNames[entry.id] || entry.id]));
  const grouped = new Map();

  const canUseProvider = pid => {
    if (!pid || pid === 'copilot') return false;
    if (pid === currentFamily) return true;
    if (enabledByProvider.has(pid)) return enabledByProvider.get(pid);
    return pid !== 'openrouter' || state?.provider_settings?.openrouter === true;
  };

  const addModel = (rawId, rawName = '') => {
    const id = typeof rawId === 'string' ? rawId.trim() : '';
    if (!id || isCopilotModel(id)) return;
    const pid = family(id);
    if (!canUseProvider(pid)) return;
    if (!grouped.has(pid)) grouped.set(pid, new Map());
    const map = grouped.get(pid);
    const variant = id.includes(':') ? id.slice(id.indexOf(':') + 1) : '';
    const displayName = (typeof rawName === 'string' && rawName.trim())
      ? rawName.trim()
      : (variant || namesByProvider.get(pid) || providerNames[pid] || id);
    if (!map.has(id) || (rawName && rawName.trim() && map.get(id).name === variant)) {
      map.set(id, {id, name: displayName});
    }
  };

  for (const entry of providersList) {
    if (!entry || entry.id === 'copilot' || !canUseProvider(entry.id)) continue;
    for (const item of [...(entry.vision_models ?? []), ...(entry.models ?? [])]) {
      if (typeof item === 'string') addModel(item);
      else if (item?.id) addModel(item.id, item.name);
    }
  }
  for (const item of state?.vision_models ?? []) {
    if (typeof item === 'string') addModel(item);
    else if (item?.id) addModel(item.id, item.name);
  }
  for (const item of monitorModels) {
    if (typeof item === 'string') addModel(item);
    else if (item?.id) addModel(item.id, item.name);
  }
  for (const assigned of state?.models ?? []) {
    if (typeof assigned === 'string' && assigned.trim()) addModel(assigned);
  }
  if (current && !isCopilotModel(current)) addModel(current);

  const order = ['codex', 'claude', 'gemini', 'ollama', 'openrouter'];
  const keys = [...grouped.keys()].sort((a, b) => {
    const ia = order.indexOf(a), ib = order.indexOf(b);
    if (ia >= 0 || ib >= 0) return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    return a.localeCompare(b);
  });
  return keys.map(pid => ({
    providerId: pid,
    providerName: namesByProvider.get(pid) || providerNames[pid] || pid,
    models: [...grouped.get(pid).values()]
  })).filter(entry => entry.models.length > 0);
}
function visionModelOptionsHtml() {
  const current = isCopilotModel(visionModel()) ? '' : visionModel();
  const groups = visionModelGroups();
  return option('', tr('visionModelAutoFull'), !current) + groups.map(entry =>
    `<optgroup label="${esc(entry.providerName)}">${entry.models.map(item => {
      const variant = item.id.includes(':') ? item.id.slice(item.id.indexOf(':') + 1) : '';
      const label = !variant || item.name.toLowerCase() === variant.toLowerCase() || item.name === item.id
        ? item.name
        : `${item.name} (${variant})`;
      return option(item.id, label, item.id === current);
    }).join('')}</optgroup>`
  ).join('');
}
function updateVisionSelect() {
  const select = $('vision-model-select');
  if (!select) return;
  const current = isCopilotModel(visionModel()) ? '' : visionModel();
  select.innerHTML = visionModelOptionsHtml();
  select.value = current;
}
async function loadVisionModels(current = dialogVersion, force = false) {
  const statusEl = $('vision-model-status');
  if (force && statusEl) {
    statusEl.classList.remove('is-error');
    statusEl.textContent = tr('wait');
  }
  try {
    const [live, available] = await Promise.all([
      api('monitor').catch(() => ({models: monitorModels})),
      (force || !providerData) ? api('providers').catch(() => providerData || {providers: []}) : Promise.resolve(providerData)
    ]);
    if (Array.isArray(live?.models)) monitorModels = live.models.filter(item => item?.id && !isCopilotModel(item.id));
    if (available?.providers) providerData = available;
    if (current === dialogVersion) {
      updateVisionSelect();
      if (force && statusEl) statusEl.textContent = '';
    }
  } catch (err) {
    if (current === dialogVersion && statusEl) {
      statusEl.classList.add('is-error');
      statusEl.textContent = err.message;
    }
  }
}
async function saveVisionModel(nextModel) {
  const clean = typeof nextModel === 'string' ? nextModel.trim() : '';
  if (clean && isCopilotModel(clean)) throw new Error(tr('visionCopilotExcluded'));
  const res = await api('vision_settings', {model: clean});
  if (res && Array.isArray(res.groups) && Array.isArray(res.characters)) {
    useState(res);
  } else if (state) {
    state.vision_model = typeof res?.vision_model === 'string' ? res.vision_model.trim() : clean;
  }
  draw();
  window.agoraDocs?.render?.();
}
function modelsPanel() {
  return `<section class="vision-model-card" aria-labelledby="vision-model-heading">
    <h3 id="vision-model-heading">${tr('visionModel')}</h3>
    <p>${tr('visionModelDesc')}</p>
    <div class="vision-model-controls">
      <select id="vision-model-select" aria-label="${esc(tr('visionModel'))}">${visionModelOptionsHtml()}</select>
      ${iconButton('vision-refresh', 'refresh', tr('visionModelsRefresh'), '', 'icon vision-model-refresh')}
    </div>
    <small id="vision-model-status" class="vision-model-status" role="status"></small>
    <small class="vision-model-hint">${tr('visionModelHint')}</small>
  </section>
  <div class="setting-intro"><h3>${tr('characterModels')}</h3><p>${tr('modelHint')}</p></div>
    <div class="setting-stack">${characters().filter(character => !character.archived).map(({id}) =>
    button('assign', avatar(id, 36) + `<span><strong>${esc(name(id))}</strong><small>${esc(modelLabel(model(id)))}</small></span>${icon('chevron')}`, id, 'setting-card setting-person')).join('')}</div>
    ${state.onboarding ? '' : `<div class="form-actions">${button('onboard-later',tr('skip'))}${button('onboard',tr('finish'),'','primary')}</div>`}`;
}
function appearancePanel() {
  const selected = document.documentElement.dataset.theme;
  return `<div class="setting-stack">
    <div class="setting-card"><div><h3>${tr('appearance')}</h3></div>
    <div class="segmented">${['light','dark'].map(theme => button('setTheme', icon(theme === 'light' ? 'sun' : 'moon') + tr(theme), theme, '', `aria-pressed="${selected === theme}"`)).join('')}</div></div>
    <div class="setting-card"><div><h3>${tr('language')}</h3></div>
    <select id="language" aria-label="${tr('language')}">${option('tr','Türkçe', language === 'tr')}${option('en','English', language === 'en')}</select></div>
    <div class="setting-card"><div><h3>${tr('notify')}</h3><small>${tr('notifyHint')}</small><small id="notify-status" role="status"></small></div>
    <label class="setting-switch"><input type="checkbox" id="notify" aria-label="${tr('notify')}" ${notifyOn() ? 'checked' : ''}><span class="switch"></span></label></div>
    </div>`;
}
function integrationsPanel() {
  return `<div class="setting-card integration">
    <span class="setup-symbol">${icon('plug')}</span><div><strong>Altay</strong> <span class="pill">${tr('preview')}</span><small>${tr('altayIntro')}</small></div>
    <button type="button" class="secondary" disabled>${tr('disabled')}</button></div>`;
}
const tabs = [['connections','link'],['models','layers'],['appearance','sun'],['usage','chart'],['memory','history'],['integrations','plug']];
let dialogVersion = 0;
function settings(tab = 'connections') {
  settingsTab = tab;
  const current = ++dialogVersion;
  const panel = {connections:connectPanel, models:modelsPanel, appearance:appearancePanel, integrations:integrationsPanel};
  let contents;
  if (tab === 'usage') contents = `<section id="quota-live"></section><div class="setting-intro"><h3>${tr('usageTitle')}</h3><p>${tr('usageInfo')}</p>
    <select id="usage-scope" aria-label="${tr('usage')}">${option('all',tr('usageAll'))}${option('here',tr('usageHere'))}</select></div><div id="usage-results">${notice(tr('wait'))}</div>`;
  else if (tab === 'memory') contents = memoryPanel();
  else contents = panel[tab]();
  setModal(tr('settings'), `<div class="settings-layout"><nav class="settings-nav" aria-label="${tr('settings')}">
    ${tabs.map(([id,symbol]) => button('setting-tab', icon(symbol) + tr(id), id, '', `aria-pressed="${tab === id}"`)).join('')}</nav>
    <div id="settings-panel" class="settings-panel">${contents}</div></div>`, 'wide settings');
  if (tab === 'connections') loadProviders(current);
  if (tab === 'models') loadVisionModels(current);
  if (tab === 'usage') {loadUsage(current); showQuota();}
  if (tab === 'memory') {
    const form = $('memory-form');
    form.addEventListener('submit', event => {
      event.preventDefault();
      loadMemory(current);
    });
    loadMemory(current);
  }
}
async function loadProviders(current = dialogVersion) {
  try {
    providerData = await api('providers');
    if (current === dialogVersion && $('provider-rows')) $('provider-rows').innerHTML = providerRows();
  } catch (err) {
    if (current === dialogVersion && $('provider-rows')) $('provider-rows').innerHTML = notice(err.message);
  }
}
async function loadUsage(current = dialogVersion) {
  const result = $('usage-results');
  if (!result) return;
  result.innerHTML = notice(tr('wait'));
  const scope = $('usage-scope').value;
  try {
    const data = await api('usage', scope === 'here' ? {id:group.id} : {});
    if (current !== dialogVersion || !result.isConnected || $('usage-scope').value !== scope) return;
    if (!data.total) {
      result.innerHTML = notice(tr('noUsage'));
      return;
    }
    const rows = (label, entries, identify) => `<section class="usage-list"><h4>${tr(label)}</h4><table><tbody>
      ${entries.map(entry => `<tr><th scope="row">${esc(identify(entry))}</th><td>${Number(entry.count).toLocaleString(language)}</td></tr>`).join('')}</tbody></table></section>`;
    result.innerHTML = `<div class="usage-total"><strong>${Number(data.total).toLocaleString(language)}</strong><span>${tr('replies')}</span></div>
      ${rows('byProvider', data.by_provider, entry => provider(entry.provider))}
      ${rows('byModel', data.by_model, entry => modelLabel(entry.model))}`;
  } catch (err) {
    if (current === dialogVersion) result.innerHTML = notice(err.message);
  }
}
function memoryPanel() {
  return `<form id="memory-form" class="form">
    <label class="field">${tr('memorySearch')}<input type="search" name="query" autocomplete="off" maxlength="200"></label>
    <div class="field-row"><select name="speaker" aria-label="${tr('participants')}">${option('',tr('anySpeaker'))}${group.ids.map(id => option(id,name(id))).join('')}</select><button class="primary" type="submit">${tr('search')}</button></div>
    </form><div id="memory-results">${notice(tr('wait'))}</div>`;
}
let memoryRequest = 0;
async function loadMemory(current) {
  const form = $('memory-form'), result = $('memory-results');
  if (!form || !result) return;
  const request = ++memoryRequest;
  const values = new FormData(form), speaker = values.get('speaker');
  result.innerHTML = notice(tr('wait'));
  try {
    const data = await api('memory', {id:group.id,query:values.get('query'),character:speaker === '' ? undefined : Number(speaker),limit:60});
    if (request !== memoryRequest || current !== dialogVersion) return;
    result.innerHTML = data.messages.length ?
      `<small class="memory-count">${Number(data.total).toLocaleString(language)} ${tr('memoryCount')}</small>` +
      data.messages.map(item => button('jump', `<span><strong>${esc(name(item.i))}</strong> <time>${esc(asTime(item.ts))}</time><span class="fragment">${esc(item.t)}</span></span>${icon('diagonal')}`, item.index, 'setting-card memory-result', tip(tr('jump') + ' · ' + name(item.i)))).join('') :
      notice(tr('noMemory'));
  } catch (err) {
    if (request === memoryRequest && current === dialogVersion) result.innerHTML = notice(err.message);
  }
}

function characterGallery(message = '') {
  setModal(tr('characters'), `<div class="character-tools">
    ${button('character-new',icon('plus') + tr('newCharacter'),'','primary')}
    ${button('character-import',icon('upload') + tr('import'),'','secondary')}
    ${button('character-export',icon('download') + tr('export'),'','secondary')}
    <input id="import-file" type="file" accept=".json,application/json" aria-label="${tr('importFile')}" hidden></div>
    ${message ? notice(message) : ''}${errorLine()}
    <div class="gallery">${characters().filter(character => !character.archived).map(({id}) =>
      button('profile', avatar(id, 49) + `<span><strong>${esc(name(id))}</strong><small>${esc(role(id))}</small></span>${icon('chevron')}`, id, 'setting-card setting-person')).join('')}</div>`, 'wide');
  $('import-file').addEventListener('change', async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
      if (file.size > 9 * 1024 * 1024) throw new Error(tr('importError'));
      const parsed = JSON.parse(await file.text());
      const records = Array.isArray(parsed) ? parsed : parsed?.characters;
      if (!Array.isArray(records) || !records.length) throw new Error(tr('importError'));
      await api('character_import', {characters:records});
      await reloadState();
      characterGallery(tr('imported'));
    } catch (err) {
      setError(modal, err instanceof SyntaxError ? tr('importError') : err.message);
    }
    event.target.value = '';
  });
}
function characterForm(id = null) {
  const existing = id == null ? null : person(id);
  let image = existing?.avatar ?? null;
  const field = (key, value = '', max = 80) => `<label class="field">${tr(key)}<input name="${key}" maxlength="${max}" value="${esc(value)}"></label>`;
  setModal(tr(existing ? 'editCharacter' : 'newCharacter'), `<form class="form">
    <div class="avatar-edit"><span id="avatar-preview">${existing ? avatar(id,70) : `<span class="avatar monogram" style="--size:70px">${icon('portrait')}</span>`}</span>
    <div><strong>${tr('avatar')}</strong><div class="inline-actions">${button('avatar-open', tr('uploadAvatar'),'','secondary')}${button('avatar-clear',tr('clearAvatar'))}</div></div>
    <input id="avatar-file" type="file" accept="image/png,image/jpeg,image/webp" aria-label="${tr('uploadAvatar')}" hidden></div>
    <div class="field-row"><label class="field">${tr('name')}<input name="name" required maxlength="40" value="${esc(existing?.name)}"></label>
    ${field('role',existing?.role,80)}</div>
    <fieldset><legend>${tr('behavior')}</legend>
    <label class="field">${tr('prompt')}<textarea name="prompt" rows="4" required maxlength="4000">${esc(existing?.prompt)}</textarea></label>
    ${field('topics',existing?.topics,500)}
    <div class="field-row">${['tone','style','perspective'].map(key => field(key,existing?.traits?.[key],300)).join('')}</div></fieldset>
    ${errorLine()}<div class="form-actions">${button('characters',tr('characters'),'','secondary')}<button class="primary" type="submit">${tr('save')}</button></div></form>`, 'wide');
  const form = modal.querySelector('form');
  const updateAvatar = () => {
    $('avatar-preview').innerHTML = image ?
      `<img class="avatar uploaded" width="70" height="70" style="--size:70px" alt="" src="${image}">` :
      `<span class="avatar monogram" style="--size:70px">${icon('portrait')}</span>`;
  };
  form.querySelector('[data-action="avatar-clear"]').addEventListener('click', () => {
    image = null;
    $('avatar-file').value = '';
    updateAvatar();
  });
  $('avatar-file').addEventListener('change', event => {
    const file = event.target.files[0];
    if (!file) return;
    if (file.size > 128 * 1024 || !/^image\/(png|jpeg|webp)$/.test(file.type)) {
      setError(form,tr('avatarError'));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (!form.isConnected || !safeAvatar(reader.result)) return;
      image = reader.result;
      form.querySelector('.form-error').hidden = true;
      updateAvatar();
    };
    reader.readAsDataURL(file);
  });
  submit(form, async values => {
    const data = Object.fromEntries(values);
    const traits = Object.fromEntries(['tone','style','perspective'].map(key => [key,data[key].trim()]));
    await api('character_save', {character:{id:id ?? undefined, name:data.name.trim(), role:data.role.trim(), prompt:data.prompt.trim(), topics:data.topics.trim(), avatar:image, traits}});
    await reloadState();
    characterGallery(tr('saved'));
  });
}
function characterProfile(id) {
  const character = person(id);
  if (!character) return;
  const exchanges = history.flatMap(item => {
    const old = history[item.q];
    return old && old.i >= 0 && item.i >= 0 && item.i !== old.i && [old.i,item.i].includes(id) ? [[old,item]] : [];
  });
  const shared = exchanges.length ? `<details class="shared"><summary>${tr('sharedMemory')} (${exchanges.length})</summary>${exchanges.slice(-10).reverse().map(pair =>
    `<div class="notice">${pair.map(item => `<p><strong>${esc(name(item.i))}</strong> ${esc(item.t)}</p>`).join('')}</div>`).join('')}</details>` : '';
  setModal(tr('characters'), `<div class="profile-hero">${avatar(id,86)}<div><h3>${esc(name(id))}</h3><small>${esc(role(id))}</small></div></div>
    <div class="profile-copy">${esc(character.prompt)}</div>
    ${character.topics ? `<p class="trait"><strong>${tr('topics')}</strong> ${esc(character.topics)}</p>` : ''}
    ${['tone','style','perspective'].filter(key => character.traits?.[key]).map(key => `<p class="trait"><strong>${tr(key)}</strong> ${esc(character.traits[key])}</p>`).join('')}
    <div class="setting-card"><div><strong>${tr('model')}</strong><small>${esc(modelLabel(model(id)))}</small></div>${button('assign',tr('chooseModel'),id,'secondary')}</div>
    ${shared}
    <div class="inline-actions profile-actions">${!character.archived ? button('dm', tr('openDirect'), id, 'primary') : ''}
    ${button('character-edit',icon('edit') + tr('editCharacter'),id,'secondary')}
    ${button('character-export',icon('download') + tr('export'),id,'secondary')}
    ${!character.archived ? button('archive-confirm',tr('archive'),id,'danger') : ''}</div>`);
}
function archiveConfirm(id) {
  setModal(tr('archiveConfirm'), `<p>${tr('archiveInfo')}</p>${errorLine()}<div class="form-actions">
    ${button('profile',tr('close'),id,'secondary')}${button('archive',tr('archive'),id,'danger')}</div>`);
}
function exportCharacters(entries, id) {
  const object = new Blob([JSON.stringify(entries, null, 2)], {type:'application/json'});
  const link = document.createElement('a'), href = URL.createObjectURL(object);
  link.download = id === '' ? 'agora-characters.json' : 'agora-character.json';
  link.href = href;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
async function assignModel(id) {
  const token = ++dialogVersion;
  setModal(tr('chooseModel'), notice(tr('wait')));
  try {
    const current = model(id), selected = family(current) ?? '';
    const [live,available] = await Promise.all([api('monitor').catch(()=>({models:[]})),providerData || api('providers')]);
    providerData=available;
    if (Array.isArray(live?.models)) monitorModels = live.models.filter(item => item?.id && !isCopilotModel(item.id));
    if (token !== dialogVersion || !modal.open) return;
    const configured = providerData.providers.map(entry=>{
      const merged=new Map(entry.models.map(m=>[m.id,m]));
      for(const item of live.models) if(item.id.startsWith(entry.id+':')) merged.set(item.id,item);
      return {...entry,models:[...merged.values()]};
    }).filter(item => item.enabled || item.id === selected);
    setModal(tr('chooseModel'), `<form class="form"><div class="profile-hero">${avatar(id,52)}<div><h3>${esc(name(id))}</h3><small>${esc(role(id))}</small></div></div>
      <label class="field">${tr('provider')}<select name="provider">${option('',tr('noModel'), !selected)}
      ${configured.map(item => option(item.id,item.name ?? providerNames[item.id], selected === item.id)).join('')}</select></label>
      <label id="model-presets" class="field">${tr('fromList')}<select name="preset"></select></label>
      <label id="model-variant" class="field">${tr('customModel')}<input name="variant" maxlength="140" placeholder="${tr('model')}" autocomplete="off"></label>
      <label id="model-bulk" class="check"><input type="checkbox" name="bulk">${tr('applyUnassigned')}</label>
      <small>${tr('modelHint')}</small>${errorLine()}<div class="form-actions">${button('setting-tab',tr('models'),'models','secondary')}<button class="primary" type="submit">${tr('save')}</button></div></form>`);
    const form = modal.querySelector('form'), {provider:selector,preset,variant} = form.elements;
    const update = () => {
      const item = configured.find(entry => entry.id === selector.value);
      const listed = item?.models ?? [];
      $('model-presets').hidden = !listed.length;
      $('model-variant').hidden = !item;
      $('model-bulk').hidden = !item;
      preset.innerHTML = (listed.some(m=>m.id===selector.value)?'':option('', '—')) + listed.map(entry => {
        const value = entry.id === selector.value ? '' : entry.id.startsWith(selector.value + ':') ? entry.id.slice(selector.value.length + 1) : entry.id;
        return option(value,entry.name ?? value);
      }).join('');
      preset.value = variant.value;
      if(!variant.value && listed.length && !listed.some(m=>m.id===selector.value)){preset.selectedIndex=1;variant.value=preset.value;}
    };
    variant.value = current?.includes(':') ? current.slice(current.indexOf(':') + 1) : '';
    selector.addEventListener('change', () => {
      variant.value = modelDefaults[selector.value] ?? '';
      update();
    });
    preset.addEventListener('change', () => { variant.value = preset.value; });
    variant.addEventListener('input',()=>{preset.value=variant.value});
    update();
    submit(form, async () => {
      const value = selector.value ? selector.value + (variant.value.trim() ? ':' + variant.value.trim() : '') : null;
      await api('model', {i:id,model:value,all_unassigned:!!value && form.elements.bulk.checked});
      await reloadState();
      settings('models');
    });
  } catch (err) {
    if (token === dialogVersion && modal.open) setModal(tr('chooseModel'), notice(err.message));
  }
}

async function setPreference(data) {
  useState(await api('preferences', data));
  draw();
  timeline();
}
async function action(actionName, value, control) {
  switch (actionName) {
    case 'picker':
      control.closest('.message').classList.toggle('picking');
      requestAnimationFrame(() => fitPicker(control.nextElementSibling));
      return;
    case 'react': {
      const id = group.id, at = Number(value);
      const article = control.closest('.message');
      article?.classList.remove('open', 'picking');
      if (control.closest('.picker')) control.blur();
      const result = await api('react', {id, at, e:control.dataset.e});
      if (group.id !== id || !history[result.at]) return;
      history[result.at] = {...history[result.at], r:result.r};
      timeline();
      return;
    }
    case 'pin':
      control.closest('.message')?.classList.remove('open');
      await window.agoraMemory?.pin?.(Number(value));
      return;
    case 'memory':
      window.agoraMemory?.open?.();
      return;
    case 'below':
      toBottom();
      input.focus({preventScroll:true});
      return;
    case 'vote': {
      if (!/^\s*\/(oyla|vote)(\s|$)/i.test(input.value)) input.value = (language === 'en' ? '/vote ' : '/oyla ') + input.value.trimStart();
      resize();
      input.focus();
      return;
    }
    case 'menu':
      closeDrawers();
      $('nav').classList.add('open');
      updateDrawers();
      return;
    case 'close':
    case 'hideAll':
      closeDrawers();
      return;
    case 'hide':
      $('aside').classList.remove('open');
      $('aside').classList.add('off');
      updateDrawers();
      return;
    case 'members':
      if (matchMedia('(max-width: 1080px)').matches) {
        $('nav').classList.remove('open');
        $('aside').classList.toggle('open');
      } else $('aside').classList.toggle('off');
      updateDrawers();
      return;
    case 'dismiss':
      modal.close();
      return;
    case 'theme':
    case 'setTheme': {
      const theme = value || (document.documentElement.dataset.theme === 'light' ? 'dark' : 'light');
      localStorage.setItem('agora-theme', theme);
      if (state) await setPreference({theme});
      applyTheme();
      if (actionName === 'setTheme') settings('appearance');
      return;
    }
    case 'settings':
      closeDrawers();
      if (state && group) settings();
      return;
    case 'setting-tab':
      settings(value);
      return;
    case 'vision-refresh':
      await loadVisionModels(dialogVersion, true);
      return;
    case 'vision-settings':
      closeDrawers();
      if (state && group) {
        settings('models');
        $('vision-model-select')?.focus({preventScroll:true});
      }
      return;
    case 'providers-refresh':
      $('provider-rows').innerHTML = notice(tr('wait'));
      await loadProviders();
      return;
    case 'provider-login': {
      const data = await api('provider_login', {provider:value});
      if ($('provider-feedback')) $('provider-feedback').innerHTML = notice(data.launched ? tr('signInOpened') : data.command);
      return;
    }
    case 'onboard-later':
    case 'onboard':
      await setPreference({onboarding:true});
      modal.close();
      return;
    case 'characters':
      closeDrawers();
      if (state) characterGallery();
      return;
    case 'profile':
      characterProfile(Number(value));
      return;
    case 'assign':
      await assignModel(Number(value));
      return;
    case 'character-new':
      characterForm();
      return;
    case 'character-edit':
      characterForm(Number(value));
      return;
    case 'avatar-open':
      $('avatar-file').click();
      return;
    case 'character-import':
      $('import-file').click();
      return;
    case 'character-export':
      exportCharacters(await api('character_export', value === '' ? {} : {ids:[Number(value)]}), value);
      return;
    case 'archive-confirm':
      archiveConfirm(Number(value));
      return;
    case 'archive':
      await api('character_archive', {id:Number(value)});
      await reloadState();
      characterGallery();
      return;
    case 'new':
    case 'edit':
      if (state && group) groupForm(actionName === 'edit');
      return;
    case 'group':
      if (group.id !== value) await switchTo(state.groups.find(item => item.id === value));
      return;
    case 'dm': {
      const id = Number(value);
      modal.close();
      let next = state.groups.find(item => item.ids.length === 1 && item.ids[0] === id);
      if (!next) {
        next = await api('create', {ids:[id],name:name(id)});
        state.groups.push(next);
      }
      if (next.id !== group.id) await switchTo(next);
      else closeDrawers();
      return;
    }
    case 'auto':
      await setMode(!group.auto);
      return;
    case 'stop':
      await stopRound();
      return;
    case 'reply':
      control.closest('.message')?.classList.remove('open');
      quote(Number(value));
      return;
    case 'clearQuote':
      quote();
      input.focus();
      return;
    case 'retry':
      await send(true);
      return;
    case 'starter':
      input.value = starter(Number(value));
      resize();
      input.focus();
      return;
    case 'deep': {
      const text = input.value.trimEnd();
      if (!/(^|\s)\/detay(\s|$)/i.test(text)) input.value = (text ? text + ' ' : '') + '/detay ';
      resize();
      input.focus();
      return;
    }
    case 'mention':
      if (group) setModal(tr('mentionWho'), `<div class="setting-stack">
        ${group.ids.map(id => button('mention-pick', avatar(id,32) + esc(name(id)),id,'setting-card setting-person')).join('')}
        ${button('mention-pick','@' + tr('everyone'),-1,'setting-card setting-person')}</div>`);
      return;
    case 'mention-pick':
      modal.close();
      quote();
      input.value = '@' + (Number(value) < 0 ? 'herkes' : name(Number(value))) + ' ' + input.value;
      resize();
      input.focus();
      return;
    case 'jump': {
      modal.close();
      const message = $('message-' + value);
      stick = false;
      message?.scrollIntoView({block:'center'});
      message?.focus({preventScroll:true});
    }
  }
}
function showError(err) {
  if (modal.open) {
    if (!modal.querySelector('.form-error')) modal.querySelector('.modal-content').insertAdjacentHTML('afterbegin', errorLine());
    setError(modal, err.message);
  } else status.textContent = err.message;
}
function resize() {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 'px';
}
document.querySelectorAll('[data-icon]').forEach(element => { element.innerHTML = icon(element.dataset.icon); });
document.addEventListener('click', event => {
  const control = event.target.closest('[data-action]');
  if (control) action(control.dataset.action, control.dataset.n ?? '', control).catch(showError);
});
document.addEventListener('change', async event => {
  const control = event.target;
  try {
    if (control.id === 'language') {
      await setPreference({language:control.value});
      settings('appearance');
      $('language').focus();
    } else if (control.id === 'notify') {
      control.disabled = true;
      try {
        await setNotify(control.checked);
      } finally {
        control.disabled = false;
      }
    } else if (control.name === 'provider-enable') {
      control.disabled = true;
      try {
        await setPreference({[control.value]:control.checked});
        await loadProviders();
      } catch (err) {
        control.checked = !control.checked;
        throw err;
      } finally {
        control.disabled = false;
      }
    } else if (control.id === 'vision-model-select') {
      const previous = isCopilotModel(visionModel()) ? '' : visionModel();
      const statusEl = $('vision-model-status');
      control.disabled = true;
      if (statusEl) {
        statusEl.classList.remove('is-error');
        statusEl.textContent = tr('wait');
      }
      try {
        await saveVisionModel(control.value);
        if (statusEl && statusEl.isConnected) {
          statusEl.classList.remove('is-error');
          statusEl.textContent = tr('saved');
        }
      } catch (err) {
        control.value = previous;
        if (statusEl && statusEl.isConnected) {
          statusEl.classList.add('is-error');
          statusEl.textContent = err.message;
        } else {
          throw err;
        }
      } finally {
        control.disabled = false;
      }
    } else if (control.id === 'usage-scope') await loadUsage();
  } catch (err) {
    showError(err);
  }
});
modal.addEventListener('close', () => { if (!modal.open) dialogVersion++; });
$('composer').addEventListener('submit', event => { event.preventDefault(); send(); });
$('limit').addEventListener('change', () => setMode(true).catch(showError));
input.addEventListener('input', resize);
input.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    send();
  }
  if (event.key === 'Escape') quote();
});
matchMedia('(max-width: 1080px)').addEventListener('change', closeDrawers);
feed.addEventListener('scroll', () => {
  stick = nearBottom();
  if (stick && unseenBelow) {
    unseenBelow = 0;
    showBelow();
  }
  endPress();
}, {passive:true});
new ResizeObserver(() => { if (stick && feed.querySelector(':scope > .rows')) feed.scrollTop = feed.scrollHeight; }).observe(feed);

// Keeps the emoji picker inside the feed on narrow screens.
function fitPicker(picker) {
  picker.style.translate = '';
  const box = picker.getBoundingClientRect(), area = feed.getBoundingClientRect();
  if (!box.width) return;
  const shift = Math.min(0, area.right - 8 - box.right) || Math.max(0, area.left + 8 - box.left);
  if (shift) picker.style.translate = shift + 'px';
}
// Message tools: the six emojis are created only when first needed.
function prepareTools(event) {
  const wrap = event.target.closest?.('.tools');
  if (!wrap) return;
  const article = wrap.closest('.message'), picker = wrap.querySelector('.picker');
  article.classList.toggle('below', article.getBoundingClientRect().top - feed.getBoundingClientRect().top < 56);
  if (!picker.firstChild) picker.innerHTML = EMOJIS.map(emoji =>
    button('react', emoji, article.dataset.at, '', `data-e="${emoji}" aria-label="${esc(tr('react') + ' ' + emoji)}"`)).join('');
  requestAnimationFrame(() => fitPicker(picker));
}
feed.addEventListener('pointerover', prepareTools);
feed.addEventListener('focusin', prepareTools);
let press = null;
function endPress() {
  clearTimeout(press?.timer);
  press = null;
}
function closeTools(except) {
  feed.querySelectorAll('.message.open, .message.picking').forEach(article => {
    if (article !== except) article.classList.remove('open', 'picking');
  });
}
document.addEventListener('pointerdown', event => closeTools(event.target.closest('.message')));
feed.addEventListener('pointerdown', event => {
  endPress();
  const article = event.target.closest('.message[data-at]');
  if (event.pointerType === 'mouse' || !article || event.target.closest('button, a')) return;
  press = {x:event.clientX, y:event.clientY, timer:setTimeout(() => {
    article.classList.add('open', 'picking');
    prepareTools({target:article.querySelector('.tools')});
    press = null;
  }, 450)};
});
feed.addEventListener('pointermove', event => {
  if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 10) endPress();
});
['pointerup', 'pointercancel'].forEach(type => feed.addEventListener(type, endPress));
document.addEventListener('keydown', event => { if (event.key === 'Escape') closeTools(); });
document.addEventListener('agora:pins', () => rows.forEach(refreshPin));
document.addEventListener('DOMContentLoaded', () => {
  refreshMemoryButton();
  rows.forEach(refreshPin);
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  hiddenCount = 0;
  updateTitle();
  markSeen();
  refreshOverview();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !modal.open) closeDrawers();
});
applyLanguage();
setActivity();
updateDrawers();
api('state').then(data => {
  if (!data.characters) data.characters = data.people.map(([name,role,prompt],id) => ({id,name,role,prompt}));
  useState(data);
  loadOverview();
  return switchTo(state.groups[0]);
}).catch(showError);

async function showQuota(){
  const box=$('quota-live');
  if(!modal.open||!box||box.dataset.pending)return;
  const en=language==='en';
  box.dataset.pending='1';
  if(!box.childNodes.length)box.textContent=tr('wait');
  try{
    const data=await api('monitor');
    if(Array.isArray(data?.models))monitorModels=data.models.filter(item=>item?.id&&!isCopilotModel(item.id));
    if(!box.isConnected)return;
    const time=v=>new Date(v*1000).toLocaleString(en?'en-GB':'tr-TR',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
    const rows=data.quotas.slice();
    for(const provider of ['codex','gemini','claude','copilot','openrouter']){
      if(!rows.some(x=>x.provider===provider))rows.push({provider,label:'',remaining:null});
    }
    box.innerHTML='<h3>'+(en?'Remaining allowance':'Kalan kota')+'</h3><small>'+(en?'Auto-refresh every minute while open · ':'Ekran açıkken dakikada bir yenilenir · ')+time(data.checked)+'</small>'+rows.map(r=>{
      const valid=Number.isFinite(r.remaining);
      const title=esc(providerNames[r.provider]??r.provider);
      const fallback=r.provider==='claude'?(en?'Check /usage in Claude Code':'Claude Code içinde /usage'):(en?'No quota reported':'Kota bilgisi yok');
      return '<div class="qrow"><div><b>'+title+'</b> '+esc(r.label||'')+'</div><strong>'+(valid?Math.round(r.remaining)+'%':fallback)+'</strong>'+(valid?'<progress max="100" value="'+r.remaining+'"></progress>':'')+(r.reset?'<small>'+(en?'Resets ':'Yenilenme ')+time(r.reset)+'</small>':'')+'</div>'
    }).join('');
  }catch{box.textContent=en?'Quota unavailable':'Kota bilgisi alınamadı'}
  finally{delete box.dataset.pending}
}
setInterval(()=>{if(!document.hidden)showQuota()},61000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)showQuota()});

window.agoraVision = {
  getModel: () => isCopilotModel(visionModel()) ? '' : visionModel(),
  getModelLabel: () => {
    const current = isCopilotModel(visionModel()) ? '' : visionModel();
    return current ? modelLabel(current) : '';
  },
  openSettings: () => {
    if (!state || !group) return;
    closeDrawers();
    settings('models');
    $('vision-model-select')?.focus({preventScroll:true});
  },
  insertInspect: () => {
    const text = input.value.trimEnd();
    if (!/(^|\s)\/incele(\s|$)/i.test(text)) input.value = (text ? text + ' ' : '') + '/incele ';
    resize();
    input.focus();
  },
  isOtherModalOpen: () => !!(modal && modal.open && !modal.classList.contains('doc-modal') && !modal.classList.contains('doc-preview-modal'))
};
