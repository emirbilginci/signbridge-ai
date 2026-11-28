// katki.js — "Öğren ve katkı ver" sayfası.
// Gönüllü bir işaret seçer, örnek videoyu izler ve işareti kameraya tekrarlar.
// Her tekrar sunucunun kayıt modu ile data/landmarks/ altına yazılır (görüntü
// değil, yalnızca el/kol/omuz noktaları). Sunucu sözleşmesi: CLAUDE.md, "Kayıt modu".
//
// Bu sayfa gerçek sunucu ister; demo modu yoktur. Kamera ve bağlantı kodu
// app.js'tekinin kısa bir kopyasıdır: çalışan ana sayfaya dokunmamak için
// ortak dosyaya taşınmadı.
(function () {
  'use strict';

  const L = window.SignLogic;

  const CONFIG = {
    api: 'http://localhost:8000',
    wsUrl: 'ws://localhost:8000/ws',
    fps: 15,
    width: 640,
    height: 480,
    jpegQuality: 0.7,
    maxBufferedBytes: 1000000,
    reconnectMs: 2000,
    target: 5, // bir işaret için hedeflenen tekrar sayısı
    weakHands: 0.5, // eller karelerin bu oranından azında görüldüyse tekrar zayıf sayılır
    mediaDir: 'media/', // örnek videolar: media/<ISARET_ID>.mp4 (depoya girmez)
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    serverError: $('server-error'),
    whoForm: $('who-form'),
    person: $('person'),
    consent: $('consent'),
    whoStatus: $('who-status'),
    pickStep: $('pick-step'),
    signList: $('sign-list'),
    progress: $('progress'),
    practiceStep: $('practice-step'),
    practiceName: $('practice-name'),
    practiceHint: $('practice-hint'),
    refVideo: $('ref-video'),
    refMissing: $('ref-missing'),
    video: $('video'),
    videoFrame: $('video-frame'),
    videoPlaceholder: $('video-placeholder'),
    recBadge: $('rec-badge'),
    framingWarning: $('framing-warning'),
    cameraError: $('camera-error'),
    canvas: $('capture-canvas'),
    count: $('count'),
    target: $('target'),
    recNote: $('rec-note'),
    cameraBtn: $('camera-btn'),
    recBtn: $('rec-btn'),
    undoBtn: $('undo-btn'),
    nextBtn: $('next-btn'),
    datasetSummary: $('dataset-summary'),
    trainBtn: $('train-btn'),
    trainStatus: $('train-status'),
    tabs: Array.from(document.querySelectorAll('.tab')),
  };

  const state = {
    person: '', // temizlenmiş takma ad; boşsa 1. adım tamamlanmamıştır
    vocabulary: [], // [{ id, turkce }]
    counts: {}, // { işaret: { kişi: tekrar sayısı } }
    group: 'cumle',
    selected: null, // seçili işaret id'si
    cameraOn: false,
    stream: null,
    socket: null,
    frameTimer: null,
    reconnectTimer: null,
    encoding: false,
    recording: false,
  };

  const FRAMING_TEXT = {
    too_close: 'Geri çekilin, belinize kadar görünün.',
    no_person: 'Kişi görünmüyor. Kameranın karşısına geçin.',
  };

  // ------------------------------------------------------------------
  // Sunucudan veri
  // ------------------------------------------------------------------
  function showServerError(show) {
    el.serverError.textContent = 'Sunucuya ulaşılamadı. Bu sayfa, sunucu bu bilgisayarda açıkken çalışır.';
    el.serverError.hidden = !show;
  }

  async function loadVocabulary() {
    try {
      const response = await fetch(CONFIG.api + '/vocabulary');
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const list = await response.json();
      state.vocabulary = list.filter((v) => v && typeof v.id === 'string' && typeof v.turkce === 'string');
      showServerError(false);
    } catch (err) {
      // Sunucu yoksa yerel kopyayla liste yine görünür; kayıt için sunucu şart.
      const local = window.SIGN_VOCABULARY || {};
      state.vocabulary = Object.keys(local).map((id) => ({ id: id, turkce: local[id] }));
      showServerError(true);
    }
    // "İşaret yok" sınıfı kelime listesinde yer almaz ama sunucu kaydını kabul eder.
    state.vocabulary = state.vocabulary
      .filter((v) => v.id !== L.IDLE_GLOSS)
      .concat([{ id: L.IDLE_GLOSS, turkce: 'İşaret değil: gelişigüzel hareket' }]);
    renderSigns();
  }

  const IDLE_HINT =
    'Burada işaret YAPMAYIN. Saçınızı düzeltin, kolunuzu kaşıyın, bir şeye uzanın, el sallayın. ' +
    'Her hareketten sonra ellerinizi indirin. Bu kayıtlar, sistemin gelişigüzel hareketi işaret sanmamasını sağlar.';

  async function loadDataset() {
    try {
      const response = await fetch(CONFIG.api + '/dataset');
      if (!response.ok) throw new Error('HTTP ' + response.status);
      state.counts = await response.json();
    } catch (err) {
      /* sayılar eski kalır; kayıt sırasında sunucudan gelen sayı zaten gösterilir */
    }
    renderSigns();
    renderDatasetSummary();
  }

  function myCount(id) {
    return (state.counts[id] || {})[state.person] || 0;
  }

  function nameOf(id) {
    const row = state.vocabulary.find((v) => v.id === id);
    return row ? row.turkce : id;
  }

  // ------------------------------------------------------------------
  // 1. adım: takma ad ve izin
  // ------------------------------------------------------------------
  el.whoForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const person = L.cleanPerson(el.person.value);
    if (!person) {
      el.whoStatus.textContent = 'Bir takma ad yazın (harf ve rakam).';
      el.person.focus();
      return;
    }
    if (!el.consent.checked) {
      el.whoStatus.textContent = 'Devam etmek için izin kutusunu işaretleyin.';
      el.consent.focus();
      return;
    }
    if (state.recording) send({ type: 'record_stop' });
    state.person = person;
    el.whoStatus.textContent = 'Kayıtlar "' + person + '" adıyla saklanacak.';
    el.pickStep.hidden = false;
    loadDataset();
    el.pickStep.scrollIntoView({ block: 'start' });
  });

  // ------------------------------------------------------------------
  // 2. adım: işaret listesi
  // ------------------------------------------------------------------
  function signsInGroup(group) {
    return state.vocabulary.filter((v) => L.signGroup(v.id) === group);
  }

  function renderSigns() {
    el.signList.textContent = '';
    signsInGroup(state.group).forEach((sign) => {
      const done = myCount(sign.id);
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'sign-card';
      button.dataset.id = sign.id;
      button.setAttribute('aria-pressed', String(sign.id === state.selected));
      if (done >= CONFIG.target) button.dataset.done = 'true';

      const name = document.createElement('span');
      name.className = 'sign-name';
      name.textContent = sign.turkce;
      const count = document.createElement('span');
      count.className = 'sign-count';
      count.textContent = done >= CONFIG.target ? '✓ ' + done + ' tekrar' : done + ' / ' + CONFIG.target;

      button.appendChild(name);
      button.appendChild(count);
      button.addEventListener('click', () => selectSign(sign.id));
      li.appendChild(button);
      el.signList.appendChild(li);
    });

    if (state.person) {
      const all = signsInGroup(state.group);
      const finished = all.filter((s) => myCount(s.id) >= CONFIG.target).length;
      el.progress.textContent = all.length + ' işaretten ' + finished + ' tanesini tamamladınız.';
    }
  }

  el.tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      state.group = tab.dataset.group;
      el.tabs.forEach((t) => t.setAttribute('aria-pressed', String(t === tab)));
      renderSigns();
    });
  });

  function selectSign(id) {
    if (state.recording) send({ type: 'record_stop' });
    state.selected = id;
    el.practiceStep.hidden = false;
    el.practiceName.textContent = nameOf(id);
    el.practiceHint.textContent = id === L.IDLE_GLOSS ? IDLE_HINT : '';
    el.practiceHint.hidden = id !== L.IDLE_GLOSS;
    el.count.textContent = String(myCount(id));
    el.target.textContent = String(CONFIG.target);
    setNote(state.cameraOn ? 'Örneği izleyin, hazır olunca kaydı başlatın.' : 'Kamerayı başlatın, sonra kaydı başlatın.');
    loadReference(id);
    renderSigns();
    refreshButtons();
    el.practiceStep.scrollIntoView({ block: 'start' });
  }

  // Örnek video: media/<ID>.mp4 varsa oynatılır; yoksa yerine açıklama görünür.
  function loadReference(id) {
    el.refVideo.hidden = true;
    el.refMissing.hidden = false;
    el.refMissing.textContent =
      id === L.IDLE_GLOSS
        ? 'Örnek yok: bu bölümde işaret yapılmaz.'
        : 'Bu işaret için örnek video yok. Ekip üyesi işareti gösterecek.';
    el.refVideo.onloadeddata = () => {
      if (state.selected !== id) return;
      el.refVideo.hidden = false;
      el.refMissing.hidden = true;
      el.refVideo.play().catch(() => {});
    };
    el.refVideo.onerror = () => {
      el.refVideo.hidden = true;
      el.refMissing.hidden = false;
    };
    el.refVideo.src = CONFIG.mediaDir + encodeURIComponent(id) + '.mp4';
  }

  el.nextBtn.addEventListener('click', () => {
    const list = signsInGroup(state.group);
    if (list.length === 0) return;
    const index = list.findIndex((s) => s.id === state.selected);
    // Önce sıradaki tamamlanmamış işarete git; hepsi tamamsa bir sonrakine.
    for (let step = 1; step <= list.length; step++) {
      const candidate = list[(index + step) % list.length];
      if (myCount(candidate.id) < CONFIG.target) return selectSign(candidate.id);
    }
    selectSign(list[(index + 1) % list.length].id);
  });

  // ------------------------------------------------------------------
  // 3. adım: kamera, bağlantı, kayıt
  // ------------------------------------------------------------------
  function setNote(text, kind) {
    el.recNote.textContent = text;
    el.recNote.dataset.kind = kind || 'info';
  }

  function refreshButtons() {
    const connected = !!state.socket && state.socket.readyState === 1;
    el.recBtn.disabled = !state.cameraOn || !connected || !state.selected;
    el.recBtn.textContent = state.recording ? 'Kaydı durdur' : 'Kaydı başlat';
    el.recBtn.setAttribute('aria-pressed', String(state.recording));
    el.undoBtn.disabled = !connected || !state.selected || Number(el.count.textContent) === 0;
    el.recBadge.hidden = !state.recording;
    el.videoFrame.dataset.recording = String(state.recording);
  }

  function cameraErrorMessage(err) {
    switch (err && err.name) {
      case 'NotAllowedError':
        return 'Kamera izni verilmedi. Adres çubuğundaki kamera simgesinden izin verip tekrar deneyin.';
      case 'NotFoundError':
        return 'Kamera bulunamadı. Kameranın takılı olduğundan emin olun.';
      case 'NotReadableError':
        return 'Kamera başka bir uygulama tarafından kullanılıyor olabilir.';
      default:
        return 'Kamera açılamadı. Sayfayı http://localhost üzerinden açın.';
    }
  }

  async function startCamera() {
    el.cameraError.hidden = true;
    el.cameraBtn.disabled = true; // izin beklenirken ikinci kez açılmasın
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('mediaDevices yok');
      state.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: CONFIG.width }, height: { ideal: CONFIG.height } },
        audio: false,
      });
    } catch (err) {
      el.cameraError.textContent = cameraErrorMessage(err);
      el.cameraError.hidden = false;
      el.cameraBtn.disabled = false;
      return;
    }
    el.cameraBtn.disabled = false;
    el.video.srcObject = state.stream;
    el.video.play().catch(() => {});
    state.cameraOn = true;
    el.videoFrame.dataset.on = 'true';
    el.videoPlaceholder.hidden = true;
    el.cameraBtn.textContent = 'Kamerayı durdur';
    el.cameraBtn.setAttribute('aria-pressed', 'true');
    connect();
    state.frameTimer = setInterval(sendFrame, Math.round(1000 / CONFIG.fps));
    setNote('Bağlanıyor…');
  }

  function stopCamera() {
    if (state.recording) send({ type: 'record_stop' });
    state.cameraOn = false;
    state.recording = false;
    clearInterval(state.frameTimer);
    clearTimeout(state.reconnectTimer);
    if (state.stream) state.stream.getTracks().forEach((t) => t.stop());
    state.stream = null;
    el.video.srcObject = null;
    el.videoFrame.dataset.on = 'false';
    el.videoPlaceholder.hidden = false;
    el.framingWarning.hidden = true;
    el.cameraBtn.textContent = 'Kamerayı başlat';
    el.cameraBtn.setAttribute('aria-pressed', 'false');
    const s = state.socket;
    state.socket = null;
    if (s) {
      try {
        s.close();
      } catch (e) {
        /* zaten kapalı */
      }
    }
    setNote('Kamerayı başlatın, sonra kaydı başlatın.');
    refreshButtons();
    loadDataset();
  }

  function sendFrame() {
    const s = state.socket;
    if (!state.cameraOn || !s || s.readyState !== 1) return;
    if (state.encoding || s.bufferedAmount > CONFIG.maxBufferedBytes) return;
    if (el.video.readyState < 2) return;
    // Kare kameranın kendi en-boy oranıyla, aynalanmadan gönderilir.
    const size = L.frameSize(el.video.videoWidth, el.video.videoHeight, CONFIG.width);
    if (!size) return;
    if (el.canvas.width !== size.width) el.canvas.width = size.width;
    if (el.canvas.height !== size.height) el.canvas.height = size.height;
    el.canvas.getContext('2d').drawImage(el.video, 0, 0, size.width, size.height);
    state.encoding = true;
    el.canvas.toBlob(
      (blob) => {
        state.encoding = false;
        if (blob && state.socket === s && s.readyState === 1) s.send(blob);
      },
      'image/jpeg',
      CONFIG.jpegQuality
    );
  }

  function send(message) {
    if (state.socket && state.socket.readyState === 1) state.socket.send(JSON.stringify(message));
  }

  function connect() {
    clearTimeout(state.reconnectTimer);
    let s;
    try {
      s = new WebSocket(CONFIG.wsUrl);
    } catch (err) {
      scheduleReconnect();
      return;
    }
    state.socket = s;
    s.onopen = () => {
      if (state.socket !== s) return;
      showServerError(false);
      setNote(state.selected ? 'Hazır. Örneği izleyin, sonra kaydı başlatın.' : 'Hazır. Bir işaret seçin.');
      refreshButtons();
    };
    s.onmessage = (event) => {
      if (state.socket !== s || typeof event.data !== 'string') return;
      let m;
      try {
        m = JSON.parse(event.data);
      } catch (e) {
        return;
      }
      if (m && typeof m === 'object') handleMessage(m);
    };
    s.onclose = () => {
      if (state.socket !== s) return;
      state.socket = null;
      state.recording = false; // sunucu kayıt durumunu bağlantıyla birlikte unutur
      el.framingWarning.hidden = true;
      refreshButtons();
      if (state.cameraOn) {
        setNote('Sunucu bağlantısı koptu, yeniden deneniyor…', 'warn');
        scheduleReconnect();
      }
    };
    s.onerror = () => {
      /* onclose zaten tetiklenir */
    };
  }

  function scheduleReconnect() {
    clearTimeout(state.reconnectTimer);
    state.reconnectTimer = setTimeout(() => {
      if (state.cameraOn && !state.socket) connect();
    }, CONFIG.reconnectMs);
  }

  // Sunucudan gelen mesajlar. Tanınmayan türler yok sayılır (sözleşme).
  function handleMessage(m) {
    if (m.type === 'status') {
      const text = FRAMING_TEXT[m.framing];
      el.framingWarning.textContent = text ? '⚠ ' + text : '';
      el.framingWarning.hidden = !text;
    } else if (m.type === 'record_state') {
      state.recording = m.recording === true;
      if (state.recording) {
        if (typeof m.count === 'number') el.count.textContent = String(m.count);
        setNote('Kayıt açık. İşareti yapın, sonra ellerinizi indirin.', 'ok');
      } else {
        loadDataset();
      }
      refreshButtons();
    } else if (m.type === 'recorded') {
      if (m.label !== state.selected) return;
      el.count.textContent = String(m.count);
      state.counts[m.label] = Object.assign({}, state.counts[m.label], { [state.person]: m.count });
      if (m.undone) {
        setNote('Son tekrar silindi.');
      } else if (typeof m.hands === 'number' && m.hands < CONFIG.weakHands) {
        setNote(
          'Kaydedildi, ama elleriniz karelerin yalnızca %' +
            Math.round(m.hands * 100) +
            "'inde görüldü. Işığı ve kadrajı kontrol edin; bu tekrarı silmek isteyebilirsiniz.",
          'warn'
        );
      } else if (m.count >= CONFIG.target) {
        send({ type: 'record_stop' });
        setNote('Bu işaret tamamlandı. Teşekkürler! Sonraki işarete geçebilirsiniz.', 'ok');
      } else {
        setNote(m.count + '. tekrar kaydedildi. Ellerinizi indirip yeniden yapın.', 'ok');
      }
      renderSigns();
      refreshButtons();
    } else if (m.type === 'error') {
      setNote(String(m.message || 'Sunucu hata bildirdi.'), 'bad');
    }
  }

  el.cameraBtn.addEventListener('click', () => {
    if (state.cameraOn) stopCamera();
    else startCamera();
  });

  el.recBtn.addEventListener('click', () => {
    if (!state.selected || !state.person) return;
    if (state.recording) send({ type: 'record_stop' });
    else send({ type: 'record', label: state.selected, person: state.person });
  });

  el.undoBtn.addEventListener('click', () => {
    if (!state.selected || !state.person) return;
    send({ type: 'record_undo', label: state.selected, person: state.person });
  });

  // ------------------------------------------------------------------
  // Ekip: veri özeti ve tanıyıcıyı güncelleme
  // ------------------------------------------------------------------
  function renderDatasetSummary() {
    const people = new Set();
    let total = 0;
    let signs = 0;
    Object.keys(state.counts).forEach((label) => {
      signs += 1;
      Object.keys(state.counts[label]).forEach((person) => {
        people.add(person);
        total += state.counts[label][person];
      });
    });
    el.datasetSummary.textContent =
      total === 0
        ? 'Bu bilgisayarda henüz kayıt yok.'
        : 'Bu bilgisayarda ' + signs + ' işaret için ' + people.size + ' kişiden toplam ' + total + ' tekrar var.';
  }

  el.trainBtn.addEventListener('click', async () => {
    el.trainBtn.disabled = true;
    el.trainStatus.textContent = 'Tanıyıcı güncelleniyor…';
    try {
      const response = await fetch(CONFIG.api + '/train', { method: 'POST' });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'HTTP ' + response.status);
      el.trainStatus.textContent =
        'Tanıyıcı güncellendi. Yeni kayıtlar, canlı çeviri sayfası yeniden bağlanınca kullanılır.';
    } catch (err) {
      el.trainStatus.textContent = 'Güncellenemedi: ' + err.message;
    }
    el.trainBtn.disabled = false;
  });

  window.addEventListener('beforeunload', () => {
    if (state.cameraOn) stopCamera();
  });

  // ------------------------------------------------------------------
  // Başlangıç
  // ------------------------------------------------------------------
  el.target.textContent = String(CONFIG.target);
  refreshButtons();
  loadVocabulary().then(loadDataset);
})();
