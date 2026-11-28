// app.js — sayfayı yöneten kod: kamera, sunucu bağlantısı, altyazı, ses, geri bildirim.
(function () {
  'use strict';

  const L = window.SignLogic;
  // id -> Türkçe yazım. Başlangıçta vocabulary.js içindeki yerel kopya kullanılır;
  // canlı modda sunucunun GET /vocabulary yanıtı gelince onunla değiştirilir.
  let vocabulary = window.SIGN_VOCABULARY || {};

  // ---- Ayarlar (sözleşme: depo kökündeki CLAUDE.md) ----
  const CONFIG = {
    wsUrl: 'ws://localhost:8000/ws',
    feedbackUrl: 'http://localhost:8000/feedback',
    vocabularyUrl: 'http://localhost:8000/vocabulary',
    healthUrl: 'http://localhost:8000/health',
    smsUrl: 'http://localhost:8000/sms',
    emergencyCountdownS: 3, // ACİL işaretinden sonra SMS'ten önce iptal için tanınan süre
    emergencyCooldownMs: 60000, // SMS gittikten sonra bu süre boyunca yenisi gönderilmez
    locationTimeoutMs: 8000,
    fps: 15,
    width: 640, // kameradan istenen boyut ve gönderilen karenin en büyük genişliği
    height: 480,
    jpegQuality: 0.7,
    reconnectMs: 2000,
    maxBufferedBytes: 1000000, // sunucu yetişemiyorsa kare biriktirme, atla
    historyLimit: 8,
  };

  // 'mock' = sahte sunucu (varsayılan), 'live' = gerçek backend (?mode=live)
  const MODE = L.getMode(window.location.search);

  const $ = (id) => document.getElementById(id);
  const el = {
    modeBanner: $('mode-banner'),
    video: $('video'),
    videoFrame: $('video-frame'),
    videoPlaceholder: $('video-placeholder'),
    canvas: $('capture-canvas'),
    cameraBtn: $('camera-btn'),
    cameraError: $('camera-error'),
    cameraStatus: $('camera-status'),
    connStatus: $('conn-status'),
    frameCount: $('frame-count'),
    lastGloss: $('last-gloss'),
    lastConfidence: $('last-confidence'),
    glossList: $('gloss-list'),
    glossEmpty: $('gloss-empty'),
    subtitlePanel: $('subtitle-panel'),
    subtitle: $('subtitle'),
    toneBadge: $('tone-badge'),
    speakBtn: $('speak-btn'),
    muteBtn: $('mute-btn'),
    voiceNote: $('voice-note'),
    correctBtn: $('correct-btn'),
    wrongBtn: $('wrong-btn'),
    correctionForm: $('correction-form'),
    correctionInput: $('correction-input'),
    correctionCancel: $('correction-cancel'),
    feedbackStatus: $('feedback-status'),
    historyList: $('history-list'),
    historyEmpty: $('history-empty'),
    clearBtn: $('clear-btn'),
    framingWarning: $('framing-warning'),
    contactsForm: $('contacts-form'),
    contact1: $('contact-1'),
    contact2: $('contact-2'),
    shareLocation: $('share-location'),
    contactsStatus: $('contacts-status'),
    emergencyPanel: $('emergency-panel'),
    emergencyMessage: $('emergency-message'),
    emergencyList: $('emergency-list'),
    emergencyText: $('emergency-text'),
    emergencyCancel: $('emergency-cancel'),
    emergencyNow: $('emergency-now'),
    emergencyClose: $('emergency-close'),
    emergencyCount: $('emergency-count'),
  };

  const EMPTY_SUBTITLE = 'Kamerayı başlatın ve işaret yapın. Cümle burada görünür.';

  const state = {
    cameraOn: false,
    stream: null,
    frameTimer: null,
    encoding: false,
    socket: null,
    reconnectTimer: null,
    framesSent: 0,
    sequence: [], // ekrandaki işaret dizisi
    sequenceClosed: false, // cümle geldiyse sıradaki işaret yeni dizi başlatır
    sentence: null, // { id, text, tone, glosses, feedback }
    history: [],
    muted: false,
    stub: false, // sunucu "stub": true yolladıysa tahminler sahtedir
    vocabularyLoaded: false, // canlı modda liste sunucudan alındı mı
  };

  // ------------------------------------------------------------------
  // Durum satırları (renk + simge + yazı; yalnızca renge güvenmiyoruz)
  // ------------------------------------------------------------------
  const STATUS_ICONS = { on: '●', off: '○', wait: '◐', error: '▲' };

  function setStatus(node, stateName, text) {
    node.dataset.state = stateName;
    node.querySelector('.status-icon').textContent = STATUS_ICONS[stateName] || '○';
    node.querySelector('.status-text').textContent = text;
  }

  function showModeBanner() {
    if (MODE === 'mock') {
      el.modeBanner.dataset.mode = 'mock';
      el.modeBanner.textContent = 'Demo verisi: model bağlı değil, işaretler örnek';
    } else if (state.stub) {
      el.modeBanner.dataset.mode = 'stub';
      el.modeBanner.textContent = '⚠ Sahte tahmin modu: model yüklü değil, işaretler gerçek tanıma değil';
    } else {
      el.modeBanner.dataset.mode = 'live';
      el.modeBanner.textContent = 'Canlı tanıma';
    }
  }

  // Sunucu mesajındaki "stub" alanına göre uyarıyı açar ya da kapatır.
  function setStub(isStub) {
    if (state.stub === isStub) return;
    state.stub = isStub;
    showModeBanner();
  }

  // Canlı modda bağlanır bağlanmaz sunucuya sorar: model gerçek mi, sahte mi?
  // Böylece uyarı ilk tahmini beklemeden görünür. Sorulamazsa bir şey değişmez;
  // gelen mesajlardaki "stub" alanı yine denetlenir.
  async function checkHealth() {
    if (MODE !== 'live') return;
    try {
      const response = await fetch(CONFIG.healthUrl);
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const health = await response.json();
      setStub(Boolean(health && health.stub === true));
    } catch (err) {
      console.warn('Sunucu durumu (/health) alınamadı:', err.message);
    }
  }

  // Canlı modda kelime listesini sunucudan alır. Alınamazsa yerel kopya kalır
  // ve bir sonraki bağlantıda yeniden denenir.
  async function loadVocabulary() {
    if (MODE !== 'live' || state.vocabularyLoaded) return;
    try {
      const response = await fetch(CONFIG.vocabularyUrl);
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const map = L.vocabularyFromList(await response.json());
      if (!map) throw new Error('beklenmeyen yanıt biçimi');
      vocabulary = map;
      state.vocabularyLoaded = true;
      renderSequence();
      renderHistory();
      if (state.sequence.length > 0) {
        el.lastGloss.textContent = label(state.sequence[state.sequence.length - 1].gloss);
      }
    } catch (err) {
      console.warn('Kelime listesi sunucudan alınamadı, yerel kopya kullanılıyor:', err.message);
    }
  }

  // ------------------------------------------------------------------
  // Kamera
  // ------------------------------------------------------------------
  function cameraErrorMessage(err) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return 'Bu sayfa kameraya erişemiyor. Sayfayı http://localhost üzerinden açın (bkz. README).';
    }
    switch (err && err.name) {
      case 'NotAllowedError':
        return 'Kamera izni verilmedi. Adres çubuğundaki kamera simgesinden izin verip tekrar deneyin.';
      case 'NotFoundError':
        return 'Kamera bulunamadı. Kameranın takılı olduğundan emin olun.';
      case 'NotReadableError':
        return 'Kamera başka bir uygulama tarafından kullanılıyor olabilir.';
      default:
        return 'Kamera açılamadı: ' + (err && err.message ? err.message : 'bilinmeyen hata');
    }
  }

  async function startCamera() {
    el.cameraError.hidden = true;
    setStatus(el.cameraStatus, 'wait', 'İzin bekleniyor…');
    // İzin beklenirken düğmeye tekrar basılırsa kamera iki kez açılmasın.
    el.cameraBtn.disabled = true;
    try {
      await openCamera();
    } finally {
      el.cameraBtn.disabled = false;
    }
  }

  async function openCamera() {
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error('mediaDevices yok');
      }
      state.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: CONFIG.width }, height: { ideal: CONFIG.height } },
        audio: false,
      });
    } catch (err) {
      setStatus(el.cameraStatus, 'error', 'Açılamadı');
      el.cameraError.textContent = cameraErrorMessage(err);
      el.cameraError.hidden = false;
      return;
    }

    el.video.srcObject = state.stream;
    // play() beklenmez: kamera ilk kareyi geç verirse düğme kilitli kalmasın.
    // Kare hazır olana kadar sendFrame zaten göndermez (readyState denetimi).
    el.video.play().catch(() => {
      /* autoplay engellenirse video yine de srcObject ile gösterilir */
    });

    state.cameraOn = true;
    el.videoFrame.dataset.on = 'true';
    el.videoPlaceholder.hidden = true;
    el.cameraBtn.textContent = 'Kamerayı durdur';
    el.cameraBtn.setAttribute('aria-pressed', 'true');
    setStatus(el.cameraStatus, 'on', 'Açık');

    connect();
    state.frameTimer = setInterval(sendFrame, Math.round(1000 / CONFIG.fps));
  }

  function stopCamera() {
    state.cameraOn = false;
    clearInterval(state.frameTimer);
    state.frameTimer = null;
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
    el.video.srcObject = null;
    el.videoFrame.dataset.on = 'false';
    el.videoPlaceholder.hidden = false;
    el.cameraBtn.textContent = 'Kamerayı başlat';
    el.cameraBtn.setAttribute('aria-pressed', 'false');
    setStatus(el.cameraStatus, 'off', 'Kapalı');
    disconnect();
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }

  // Videodan bir kare alır, JPEG'e çevirir ve sunucuya yollar.
  function sendFrame() {
    const s = state.socket;
    if (!state.cameraOn || !s || s.readyState !== 1) return;
    if (state.encoding) return; // önceki kare hâlâ sıkıştırılıyor
    if (s.bufferedAmount > CONFIG.maxBufferedBytes) return; // sunucu geride, bu kareyi atla
    if (el.video.readyState < 2) return; // video henüz kare vermiyor

    // Kare kameranın kendi en-boy oranıyla gönderilir; görüntü esnetilmez.
    const size = L.frameSize(el.video.videoWidth, el.video.videoHeight, CONFIG.width);
    if (!size) return;
    if (el.canvas.width !== size.width) el.canvas.width = size.width;
    if (el.canvas.height !== size.height) el.canvas.height = size.height;

    const ctx = el.canvas.getContext('2d');
    ctx.drawImage(el.video, 0, 0, size.width, size.height);
    state.encoding = true;
    el.canvas.toBlob(
      (blob) => {
        state.encoding = false;
        if (!blob || state.socket !== s || s.readyState !== 1) return;
        s.send(blob);
        state.framesSent += 1;
        el.frameCount.textContent = String(state.framesSent);
      },
      'image/jpeg',
      CONFIG.jpegQuality
    );
  }

  // ------------------------------------------------------------------
  // Sunucu bağlantısı (gerçek WebSocket ya da MockSocket)
  // ------------------------------------------------------------------
  function connect() {
    clearTimeout(state.reconnectTimer);
    setStatus(el.connStatus, 'wait', 'Bağlanıyor…');

    let s;
    try {
      s = MODE === 'mock' ? new window.MockSocket() : new WebSocket(CONFIG.wsUrl);
    } catch (err) {
      setStatus(el.connStatus, 'error', 'Bağlantı kurulamadı');
      scheduleReconnect();
      return;
    }
    state.socket = s;

    s.onopen = () => {
      if (state.socket !== s) return;
      setStatus(el.connStatus, 'on', MODE === 'mock' ? 'Demo sunucusu (sahte veri)' : 'Bağlı');
      checkHealth();
      loadVocabulary();
    };
    s.onmessage = (event) => {
      if (state.socket !== s) return; // eski bağlantıdan geciken mesajı yok say
      if (typeof event.data !== 'string') return;
      handleMessage(event.data);
    };
    s.onclose = () => {
      if (state.socket !== s) return;
      state.socket = null;
      el.framingWarning.hidden = true; // bağlantı yokken kadraj bilgisi de yok
      if (state.cameraOn) {
        setStatus(el.connStatus, 'error', 'Bağlantı koptu, yeniden deneniyor…');
        resetSequence(); // yarım kalan dizi yeni bağlantıya taşınmasın
        scheduleReconnect();
      } else {
        setStatus(el.connStatus, 'off', 'Bağlı değil');
      }
    };
    s.onerror = () => {
      /* ayrıntı tarayıcı konsolunda; onclose zaten tetiklenir */
    };
  }

  function scheduleReconnect() {
    clearTimeout(state.reconnectTimer);
    state.reconnectTimer = setTimeout(() => {
      if (state.cameraOn && !state.socket) connect();
    }, CONFIG.reconnectMs);
  }

  function disconnect() {
    clearTimeout(state.reconnectTimer);
    const s = state.socket;
    state.socket = null;
    if (s) {
      try {
        s.close();
      } catch (e) {
        /* zaten kapalı */
      }
    }
    setStatus(el.connStatus, 'off', 'Bağlı değil');
    el.framingWarning.hidden = true; // kamera kapalıyken eski kadraj uyarısı kalmasın
  }

  // ------------------------------------------------------------------
  // Gelen mesajlar
  // ------------------------------------------------------------------
  // Kadraj uyarısı: sunucu too_close / no_person gönderince kırmızı bant göster.
  const FRAMING_MESSAGES = {
    too_close: 'Geri çekilin — belinize kadar görünün',
    no_person: 'Kamera görüntüsünde kimse yok',
  };

  function updateFramingWarning(framing) {
    if (framing === 'ok') {
      el.framingWarning.hidden = true;
    } else {
      el.framingWarning.textContent = '⚠ ' + (FRAMING_MESSAGES[framing] || framing);
      el.framingWarning.hidden = false;
    }
  }

  function handleMessage(raw) {
    const result = L.parseMessage(raw);
    if (!result.ok) {
      console.warn('Sözleşmeye uymayan mesaj atlandı:', result.error, raw);
      return;
    }
    if (result.msg.type === 'status') {
      updateFramingWarning(result.msg.framing);
      return;
    }
    setStub(result.msg.stub);
    if (result.msg.type === 'prediction') onPrediction(result.msg);
    else onSentence(result.msg);
  }

  function label(gloss) {
    return L.displayLabel(gloss, vocabulary);
  }

  function onPrediction(msg) {
    if (msg.gloss === L.IDLE_GLOSS) return; // "işaret yok" tahmini ekrana yazılmaz
    if (state.sequenceClosed) {
      state.sequence = [];
      state.sequenceClosed = false;
    }
    state.sequence = L.addGloss(state.sequence, msg.gloss, msg.confidence);
    el.lastGloss.textContent = label(msg.gloss);
    el.lastConfidence.textContent = '(güven ' + L.formatConfidence(msg.confidence) + ')';
    renderSequence();
    if (msg.gloss === L.EMERGENCY_GLOSS) startEmergency();
  }

  function onSentence(msg) {
    // Cümledeki işaret listesi sunucunun son sözüdür; ekrandaki diziyi onunla eşitle.
    state.sequence = L.sequenceFromSentence(msg.glosses, state.sequenceClosed ? [] : state.sequence);
    state.sequenceClosed = true;
    state.sentence = { id: msg.id, text: msg.text, tone: msg.tone, glosses: msg.glosses, feedback: null };
    state.history.unshift(state.sentence);
    state.history = state.history.slice(0, CONFIG.historyLimit);

    renderSequence();
    renderSentence();
    renderHistory();
    speak(msg.text, msg.tone);
  }

  function resetSequence() {
    state.sequence = [];
    state.sequenceClosed = false;
    el.lastGloss.textContent = '—';
    el.lastConfidence.textContent = '';
    renderSequence();
  }

  // ------------------------------------------------------------------
  // Ekrana çizim
  // ------------------------------------------------------------------
  function renderSequence() {
    el.glossList.textContent = '';
    state.sequence.forEach((item) => {
      const li = document.createElement('li');
      const name = document.createElement('span');
      name.className = 'gloss-name';
      name.textContent = label(item.gloss);
      li.appendChild(name);
      if (item.confidence !== null) {
        const conf = document.createElement('span');
        conf.className = 'gloss-conf';
        conf.textContent = L.formatConfidence(item.confidence);
        conf.setAttribute('aria-label', 'güven ' + L.formatConfidence(item.confidence));
        li.appendChild(conf);
      }
      el.glossList.appendChild(li);
    });
    el.glossEmpty.hidden = state.sequence.length > 0;
  }

  function renderSentence() {
    const s = state.sentence;
    closeCorrectionForm();
    if (!s) {
      el.subtitlePanel.dataset.tone = 'none';
      el.subtitle.textContent = EMPTY_SUBTITLE;
      el.toneBadge.hidden = true;
      el.speakBtn.disabled = true;
      el.correctBtn.disabled = true;
      el.wrongBtn.disabled = true;
      el.feedbackStatus.textContent = '';
      return;
    }
    const tone = L.toneSettings(s.tone);
    el.subtitlePanel.dataset.tone = s.tone;
    el.subtitle.textContent = s.text;
    el.toneBadge.hidden = false;
    el.toneBadge.dataset.tone = s.tone;
    el.toneBadge.textContent = tone.icon + ' ' + tone.label;
    el.speakBtn.disabled = false;
    el.correctBtn.disabled = s.feedback !== null;
    el.wrongBtn.disabled = s.feedback !== null;
    el.feedbackStatus.textContent = '';
  }

  function feedbackLabel(feedback) {
    if (feedback === 'correct') return '✓ doğru işaretlendi';
    if (feedback === 'wrong') return '✗ yanlış işaretlendi';
    return '';
  }

  function span(className, text) {
    const node = document.createElement('span');
    node.className = className;
    node.textContent = text;
    return node;
  }

  function renderHistory() {
    el.historyList.textContent = '';
    state.history.forEach((s) => {
      const li = document.createElement('li');
      li.dataset.tone = s.tone;
      const text = document.createElement('div');
      text.className = 'history-text';
      text.textContent = s.text;
      const meta = document.createElement('div');
      meta.className = 'history-meta';
      // Ton etiketi, işaretler (yapıldıkları sırayla) ve varsa geri bildirim.
      if (s.tone !== 'normal') meta.appendChild(span('history-tag', L.toneSettings(s.tone).label));
      meta.appendChild(span('history-signs', s.glosses.map(label).join(' → ')));
      if (s.feedback) meta.appendChild(span('history-feedback', feedbackLabel(s.feedback)));
      li.appendChild(text);
      li.appendChild(meta);
      el.historyList.appendChild(li);
    });
    el.historyEmpty.hidden = state.history.length > 0;
  }

  // ------------------------------------------------------------------
  // Sesli okuma (tarayıcının kendi ses motoru)
  // ------------------------------------------------------------------
  let turkishVoice = null;

  function loadVoices() {
    if (!window.speechSynthesis) {
      el.voiceNote.textContent = 'Bu tarayıcı sesli okumayı desteklemiyor; yalnızca altyazı gösterilecek.';
      el.voiceNote.hidden = false;
      el.muteBtn.disabled = true;
      return;
    }
    const voices = window.speechSynthesis.getVoices();
    turkishVoice = L.pickTurkishVoice(voices);
    if (voices.length > 0 && !turkishVoice) {
      el.voiceNote.textContent =
        'Türkçe ses bulunamadı; okuma tarayıcının varsayılan sesiyle yapılacak ve telaffuz bozuk olabilir.';
      el.voiceNote.hidden = false;
    } else {
      el.voiceNote.hidden = true;
    }
  }

  function speak(text, tone) {
    if (state.muted || !window.speechSynthesis) return;
    const settings = L.toneSettings(tone);
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'tr-TR';
    if (turkishVoice) utterance.voice = turkishVoice;
    utterance.rate = settings.rate;
    utterance.pitch = settings.pitch;
    window.speechSynthesis.cancel(); // önceki cümle hâlâ okunuyorsa kes
    window.speechSynthesis.speak(utterance);
  }

  // ------------------------------------------------------------------
  // Geri bildirim
  // ------------------------------------------------------------------
  function closeCorrectionForm() {
    el.correctionForm.hidden = true;
    el.correctionInput.value = '';
  }

  async function sendFeedback(correct, correctedText) {
    const s = state.sentence;
    if (!s || s.feedback !== null) return;
    const body = L.buildFeedback(s.id, correct, correctedText);

    el.correctBtn.disabled = true;
    el.wrongBtn.disabled = true;
    closeCorrectionForm();

    if (MODE === 'mock') {
      // Demo modunda gerçek sunucu yok; istek atılmaz, bunu açıkça söyleriz.
      console.info('Demo modu, gönderilmeyen geri bildirim:', body);
      s.feedback = correct ? 'correct' : 'wrong';
      el.feedbackStatus.textContent = 'Demo modu: geri bildirim alındı ama sunucuya gönderilmedi.';
      renderHistory();
      return;
    }

    el.feedbackStatus.textContent = 'Gönderiliyor…';
    try {
      const response = await fetch(CONFIG.feedbackUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw new Error('HTTP ' + response.status);
      s.feedback = correct ? 'correct' : 'wrong';
      if (state.sentence === s) el.feedbackStatus.textContent = 'Geri bildirim gönderildi. Teşekkürler.';
      renderHistory();
    } catch (err) {
      // Gönderilemediyse butonları geri aç ki kullanıcı yeniden deneyebilsin.
      if (state.sentence === s) {
        el.feedbackStatus.textContent = 'Geri bildirim gönderilemedi (' + err.message + '). Tekrar deneyin.';
        el.correctBtn.disabled = false;
        el.wrongBtn.disabled = false;
      }
    }
  }

  // ------------------------------------------------------------------
  // Acil durum SMS'i
  // Yalnızca ACİL işareti yapılınca çalışır: kayıtlı acil kişilere, istenirse
  // konumla birlikte SMS gider. Yanlış tanımaya karşı önce geri sayım gösterilir;
  // kullanıcı "İptal"e basabilir. 112'ye gerçek SMS GÖNDERİLMEZ (simülasyon).
  // ------------------------------------------------------------------
  const CONTACTS_KEY = 'signbridge.contacts';
  const emergency = { phase: 'idle', timer: null, secondsLeft: 0, position: null, lastSentAt: 0 };

  function readContacts() {
    try {
      const saved = JSON.parse(window.localStorage.getItem(CONTACTS_KEY) || '{}');
      return {
        phones: Array.isArray(saved.phones) ? saved.phones.filter((p) => L.normalizePhone(p)) : [],
        shareLocation: saved.shareLocation === true,
      };
    } catch (e) {
      return { phones: [], shareLocation: false };
    }
  }

  function loadContacts() {
    const c = readContacts();
    el.contact1.value = c.phones[0] || '';
    el.contact2.value = c.phones[1] || '';
    el.shareLocation.checked = c.shareLocation;
    el.contactsStatus.textContent =
      c.phones.length > 0 ? c.phones.length + ' kişi kayıtlı.' : 'Henüz kişi kaydedilmedi.';
  }

  function saveContacts() {
    const phones = [];
    let invalid = false;
    [el.contact1, el.contact2].forEach((input) => {
      const raw = input.value.trim();
      const phone = L.normalizePhone(raw);
      input.setAttribute('aria-invalid', String(raw !== '' && !phone));
      if (raw !== '' && !phone) invalid = true;
      if (phone && !phones.includes(phone)) phones.push(phone);
    });
    if (invalid) {
      el.contactsStatus.textContent = 'Geçersiz numara. Cep telefonu yazın (ör. 0532 123 45 67).';
      return;
    }
    try {
      window.localStorage.setItem(
        CONTACTS_KEY,
        JSON.stringify({ phones: phones, shareLocation: el.shareLocation.checked })
      );
    } catch (e) {
      el.contactsStatus.textContent = 'Kaydedilemedi: tarayıcı depolamaya izin vermiyor.';
      return;
    }
    el.contactsStatus.textContent =
      phones.length > 0 ? 'Kaydedildi: ' + phones.length + ' kişi.' : 'Kaydedildi: kişi yok, SMS gönderilmez.';
    // Konum izni şimdi sorulsun ki acil anında izin penceresi vakit kaybettirmesin.
    if (el.shareLocation.checked) getPosition();
  }

  // Tarayıcıdan konumu ister. Alınamazsa null döner (izin yok, zaman aşımı, destek yok).
  function getPosition() {
    return new Promise((resolve) => {
      if (!navigator.geolocation) return resolve(null);
      navigator.geolocation.getCurrentPosition(
        (pos) =>
          resolve({ latitude: pos.coords.latitude, longitude: pos.coords.longitude, accuracy: pos.coords.accuracy }),
        () => resolve(null),
        { enableHighAccuracy: true, timeout: CONFIG.locationTimeoutMs, maximumAge: 60000 }
      );
    });
  }

  function emergencyRow(name, stateName, stateText) {
    const li = document.createElement('li');
    li.dataset.state = stateName;
    const who = document.createElement('span');
    who.textContent = name;
    const what = document.createElement('span');
    what.className = 'state';
    what.textContent = stateText;
    li.appendChild(who);
    li.appendChild(what);
    return li;
  }

  function showEmergency(message, rows, text, buttons) {
    el.emergencyPanel.hidden = false;
    el.emergencyMessage.textContent = message;
    el.emergencyList.textContent = '';
    rows.forEach((row) => el.emergencyList.appendChild(row));
    el.emergencyText.textContent = text || '';
    el.emergencyCancel.hidden = buttons !== 'countdown';
    el.emergencyNow.hidden = buttons !== 'countdown';
    el.emergencyClose.hidden = buttons !== 'close';
    // Görünüm: geri sayım ve gönderim ekranı tam kırmızı; sonuç ve bilgi sade kutu.
    const kind =
      buttons === 'countdown' ? 'countdown' : buttons === 'none' ? 'sending' : rows.length > 0 ? 'result' : 'info';
    el.emergencyPanel.dataset.kind = kind;
    el.emergencyCount.hidden = kind !== 'countdown';
    el.emergencyCount.textContent = kind === 'countdown' ? String(emergency.secondsLeft) : '';
  }

  function simulatedRow() {
    return emergencyRow('112 Acil Çağrı', 'simulated', 'simülasyon — gerçek SMS gönderilmedi');
  }

  // ACİL işareti tanındı: gönderilebilir mi diye bak, uygunsa geri sayımı başlat.
  function startEmergency() {
    if (emergency.phase !== 'idle') return; // zaten sayıyor ya da gönderiyor
    if (MODE === 'mock') {
      showEmergency('Demo modu: SMS gönderilmez.', [], 'Bu cümleler örnek veridir.', 'close');
      return;
    }
    if (state.stub) {
      showEmergency(
        'Sahte tahmin modu: SMS gönderilmez.',
        [],
        'Model yüklü değil; bu ACİL işareti gerçek tanıma değildir.',
        'close'
      );
      return;
    }
    if (Date.now() - emergency.lastSentAt < CONFIG.emergencyCooldownMs) {
      showEmergency('Acil SMS az önce gönderildi.', [], 'Bir dakika içinde yeniden gönderilmez.', 'close');
      return;
    }
    const contacts = readContacts();
    if (contacts.phones.length === 0) {
      showEmergency(
        'ACİL işareti algılandı ama kayıtlı acil kişi yok.',
        [],
        '"Acil durum kişileri" bölümüne numara ekleyin.',
        'close'
      );
      return;
    }

    emergency.phase = 'countdown';
    emergency.secondsLeft = CONFIG.emergencyCountdownS;
    emergency.position = null;
    // Konum geri sayım sırasında alınır ki gönderim gecikmesin.
    if (contacts.shareLocation) {
      getPosition().then((pos) => {
        emergency.position = pos;
      });
    }
    renderCountdown(contacts);
    emergency.timer = setInterval(() => {
      emergency.secondsLeft -= 1;
      if (emergency.secondsLeft <= 0) sendEmergency();
      else renderCountdown(contacts);
    }, 1000);
  }

  function renderCountdown(contacts) {
    const rows = contacts.phones.map((p) => emergencyRow(L.maskPhone(p), 'waiting', 'bekliyor'));
    rows.push(emergencyRow('112 Acil Çağrı', 'simulated', 'simülasyon'));
    showEmergency(
      'ACİL işareti algılandı. ' + emergency.secondsLeft + ' saniye içinde SMS gönderilecek.',
      rows,
      contacts.shareLocation ? 'Konum eklenecek.' : 'Konum eklenmeyecek.',
      'countdown'
    );
  }

  function cancelEmergency() {
    if (emergency.phase !== 'countdown') return;
    clearInterval(emergency.timer);
    emergency.phase = 'idle';
    showEmergency('SMS iptal edildi.', [], '', 'close');
  }

  // Tek bir numaraya SMS yollar. Dönüş: { ok: true } ya da { ok: false, reason }
  async function postSms(to, text) {
    try {
      const response = await fetch(CONFIG.smsUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text, tone: 'acil', to: to }),
      });
      if (!response.ok) {
        // Sunucu nedeni "detail" alanında yazar (ör. SMS servisi yapılandırılmamış).
        let reason = 'HTTP ' + response.status;
        try {
          const problem = await response.json();
          if (problem && typeof problem.detail === 'string') reason = problem.detail;
        } catch (e) {
          /* gövde JSON değilse durum kodu yeter */
        }
        return { ok: false, reason: reason };
      }
      const data = await response.json();
      return data && data.ok ? { ok: true } : { ok: false, reason: 'sunucu onaylamadı' };
    } catch (err) {
      return { ok: false, reason: 'sunucuya ulaşılamadı' };
    }
  }

  async function sendEmergency() {
    if (emergency.phase !== 'countdown') return;
    clearInterval(emergency.timer);
    emergency.phase = 'sending';
    const contacts = readContacts();
    const text = L.buildEmergencyText(contacts.shareLocation ? emergency.position : null);

    const rows = contacts.phones.map((p) => emergencyRow(L.maskPhone(p), 'waiting', 'gönderiliyor…'));
    showEmergency('SMS gönderiliyor…', rows.concat([simulatedRow()]), 'Mesaj: [ACİL] ' + text, 'none');

    const results = await Promise.all(contacts.phones.map((p) => postSms(p, text)));
    const sent = results.filter((r) => r.ok).length;
    const resultRows = contacts.phones.map((p, i) =>
      results[i].ok
        ? emergencyRow(L.maskPhone(p), 'sent', '✓ gönderildi')
        : emergencyRow(L.maskPhone(p), 'failed', '✗ gönderilemedi: ' + results[i].reason)
    );
    if (sent > 0) emergency.lastSentAt = Date.now();
    emergency.phase = 'idle';
    showEmergency(
      sent === contacts.phones.length
        ? 'Acil SMS gönderildi.'
        : sent > 0
          ? 'Acil SMS kısmen gönderildi.'
          : 'Acil SMS gönderilemedi.',
      resultRows.concat([simulatedRow()]),
      'Mesaj: [ACİL] ' + text,
      'close'
    );
  }

  // ------------------------------------------------------------------
  // Olay bağlama
  // ------------------------------------------------------------------
  el.cameraBtn.addEventListener('click', () => {
    if (state.cameraOn) stopCamera();
    else startCamera();
  });

  el.speakBtn.addEventListener('click', () => {
    if (!state.sentence) return;
    const wasMuted = state.muted;
    state.muted = false; // "Tekrar oku" açık bir istek; ses kapalı olsa da oku
    speak(state.sentence.text, state.sentence.tone);
    state.muted = wasMuted;
  });

  el.muteBtn.addEventListener('click', () => {
    state.muted = !state.muted;
    el.muteBtn.textContent = state.muted ? 'Ses: Kapalı' : 'Ses: Açık';
    el.muteBtn.setAttribute('aria-pressed', String(state.muted));
    if (state.muted && window.speechSynthesis) window.speechSynthesis.cancel();
  });

  el.correctBtn.addEventListener('click', () => sendFeedback(true));

  el.wrongBtn.addEventListener('click', () => {
    if (!state.sentence) return;
    el.correctionForm.hidden = false;
    el.correctionInput.value = state.sentence.text;
    el.correctionInput.focus();
    el.correctionInput.select();
  });

  el.correctionCancel.addEventListener('click', closeCorrectionForm);

  el.contactsForm.addEventListener('submit', (event) => {
    event.preventDefault();
    saveContacts();
  });
  el.emergencyCancel.addEventListener('click', cancelEmergency);
  el.emergencyNow.addEventListener('click', sendEmergency);
  el.emergencyClose.addEventListener('click', () => {
    el.emergencyPanel.hidden = true;
  });

  el.correctionForm.addEventListener('submit', (event) => {
    event.preventDefault();
    sendFeedback(false, el.correctionInput.value);
  });

  el.clearBtn.addEventListener('click', () => {
    // Sunucuda biriken işaret dizisi de silinsin (sözleşmedeki "reset" mesajı).
    const s = state.socket;
    if (s && s.readyState === 1) s.send(JSON.stringify({ type: 'reset' }));
    state.sentence = null;
    state.history = [];
    resetSequence();
    renderSentence();
    renderHistory();
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  });

  window.addEventListener('beforeunload', () => {
    if (state.cameraOn) stopCamera();
  });

  // ------------------------------------------------------------------
  // Başlangıç
  // ------------------------------------------------------------------
  showModeBanner();
  loadContacts();
  renderSequence();
  renderSentence();
  renderHistory();
  loadVoices();
  if (window.speechSynthesis) {
    window.speechSynthesis.addEventListener('voiceschanged', loadVoices);
  }
})();
