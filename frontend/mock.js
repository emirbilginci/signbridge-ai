// mock.js — backend hazır olana kadar kullanılan SAHTE sunucu.
// Gerçek WebSocket ile aynı arayüzü taşır (onopen, onmessage, onclose, send, close),
// böylece app.js hangi sunucuyla konuştuğunu bilmek zorunda kalmaz.
//
// DİKKAT: Buradaki işaretler ve cümleler sabit örnek veridir. Kamera görüntüsü
// incelenmez, hiçbir model çalışmaz. Arayüz bu modda ekrana "DEMO VERİSİ" yazar.
// Cümleler TİD bilen ekip üyesince doğrulanmış senaryolar değildir; yalnızca
// arayüzün üç tonlamayı da denemesi için seçildi.
(function (root) {
  'use strict';

  const SCENARIOS = [
    // gloss değerleri ml/vocabulary.csv içindeki id'lerdir (deneme = evet olanlardan seçildi).
    { glosses: ['BEN', 'YARDIM', 'ISTEMEK'], text: 'Yardım istiyorum.', tone: 'acil', confidences: [0.93, 0.91, 0.86] },
    { glosses: ['HASTANE', 'NEREDE'], text: 'Hastane nerede?', tone: 'soru', confidences: [0.88, 0.79] },
    { glosses: ['BEN', 'SU', 'ISTEMEK'], text: 'Su istiyorum.', tone: 'normal', confidences: [0.9, 0.84, 0.82] },
  ];

  class MockSocket {
    constructor(options) {
      const o = options || {};
      this.stepMs = o.stepMs !== undefined ? o.stepMs : 1400; // iki işaret arası
      this.sentenceDelayMs = o.sentenceDelayMs !== undefined ? o.sentenceDelayMs : 700; // son işaretten cümleye
      this.pauseMs = o.pauseMs !== undefined ? o.pauseMs : 5000; // cümleden sonraki bekleme
      this.idleMs = o.idleMs !== undefined ? o.idleMs : 1000; // bu kadar süre kare gelmezse dur
      this.tickMs = o.tickMs !== undefined ? o.tickMs : 100;
      const openMs = o.openMs !== undefined ? o.openMs : 150;

      this.readyState = MockSocket.CONNECTING;
      this.bufferedAmount = 0;
      this.framesReceived = 0;
      this.onopen = null;
      this.onmessage = null;
      this.onclose = null;
      this.onerror = null;

      this._lastFrameAt = 0;
      this._queue = [];
      this._wait = this.stepMs;
      this._scenarioIndex = 0;
      this._sentenceCounter = 0;
      this._timer = null;

      this._openTimer = setTimeout(() => {
        if (this.readyState !== MockSocket.CONNECTING) return;
        this.readyState = MockSocket.OPEN;
        if (this.onopen) this.onopen({});
        this._timer = setInterval(() => this._tick(), this.tickMs);
      }, openMs);
    }

    // Tarayıcı buraya JPEG kare (ikili veri) ya da metin mesajı yollar.
    // Karenin içeriğine bakılmaz; yalnızca "kamera açık ve kare geliyor"
    // bilgisini tutarız. Metin mesajlarından yalnızca {"type":"reset"} tanınır:
    // yarım kalan örnek cümle bırakılır, sıradaki cümle baştan başlar.
    send(data) {
      if (this.readyState !== MockSocket.OPEN) return;
      if (typeof data === 'string') {
        let msg = null;
        try {
          msg = JSON.parse(data);
        } catch (e) {
          /* tanınmayan metin yok sayılır */
        }
        if (msg && msg.type === 'reset') {
          this._queue = [];
          this._wait = this.stepMs;
        }
        return;
      }
      this.framesReceived += 1;
      this._lastFrameAt = Date.now();
    }

    close() {
      if (this.readyState === MockSocket.CLOSED) return;
      clearTimeout(this._openTimer);
      clearInterval(this._timer);
      this.readyState = MockSocket.CLOSED;
      if (this.onclose) this.onclose({});
    }

    _tick() {
      // Kare gelmiyorsa (kamera kapalıysa) hiçbir şey üretme.
      if (Date.now() - this._lastFrameAt > this.idleMs) return;
      this._wait -= this.tickMs;
      if (this._wait > 0) return;
      if (this._queue.length === 0) this._fillQueue();
      const step = this._queue.shift();
      this._wait = step.after;
      if (this.onmessage) this.onmessage({ data: JSON.stringify(step.msg) });
    }

    _fillQueue() {
      const s = SCENARIOS[this._scenarioIndex % SCENARIOS.length];
      this._scenarioIndex += 1;
      this._sentenceCounter += 1;
      s.glosses.forEach((gloss, i) => {
        const last = i === s.glosses.length - 1;
        this._queue.push({
          msg: { type: 'prediction', gloss: gloss, confidence: s.confidences[i] },
          after: last ? this.sentenceDelayMs : this.stepMs,
        });
      });
      this._queue.push({
        msg: {
          type: 'sentence',
          id: 'demo-' + this._sentenceCounter,
          glosses: s.glosses.slice(),
          text: s.text,
          tone: s.tone,
        },
        after: this.pauseMs,
      });
    }
  }

  MockSocket.CONNECTING = 0;
  MockSocket.OPEN = 1;
  MockSocket.CLOSING = 2;
  MockSocket.CLOSED = 3;
  MockSocket.SCENARIOS = SCENARIOS;

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = MockSocket;
  } else {
    root.MockSocket = MockSocket;
  }
})(typeof window !== 'undefined' ? window : globalThis);
