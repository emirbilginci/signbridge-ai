// logic.js — arayüzün DOM'a dokunmayan saf mantığı.
// Hem tarayıcıda (window.SignLogic) hem Node testlerinde (require) çalışır.
(function (root) {
  'use strict';

  // Tonlama ayarları: tarayıcının ses motoruna verilecek hız ve perde.
  // Ton, backend'in "sentence" mesajındaki "tone" alanından gelir; arayüz tahmin etmez.
  const TONES = {
    acil: { label: 'ACİL', icon: '⚠', rate: 1.15, pitch: 1.15 },
    soru: { label: 'SORU', icon: '?', rate: 1.0, pitch: 1.3 },
    normal: { label: 'NORMAL', icon: '•', rate: 1.0, pitch: 1.0 },
  };

  function normalizeTone(tone) {
    return Object.prototype.hasOwnProperty.call(TONES, tone) ? tone : 'normal';
  }

  function toneSettings(tone) {
    return TONES[normalizeTone(tone)];
  }

  // Sunucudan gelen ham metni çözer ve sözleşmeye uyup uymadığını denetler.
  // Dönüş: { ok: true, msg } ya da { ok: false, error }
  function parseMessage(raw) {
    let msg;
    try {
      msg = JSON.parse(raw);
    } catch (e) {
      return { ok: false, error: 'JSON çözülemedi' };
    }
    if (!msg || typeof msg !== 'object') {
      return { ok: false, error: 'Mesaj bir nesne değil' };
    }

    if (msg.type === 'prediction') {
      if (typeof msg.gloss !== 'string' || msg.gloss.trim() === '') {
        return { ok: false, error: 'prediction: gloss eksik' };
      }
      if (typeof msg.confidence !== 'number' || msg.confidence < 0 || msg.confidence > 1) {
        return { ok: false, error: 'prediction: confidence 0–1 arasında sayı olmalı' };
      }
      return {
        ok: true,
        msg: { type: 'prediction', gloss: msg.gloss, confidence: msg.confidence, stub: msg.stub === true },
      };
    }

    if (msg.type === 'status') {
      const framing = msg.framing;
      if (framing !== 'ok' && framing !== 'too_close' && framing !== 'no_person') {
        return { ok: false, error: 'status: bilinmeyen framing değeri: ' + framing };
      }
      return { ok: true, msg: { type: 'status', framing: framing } };
    }

    if (msg.type === 'sentence') {
      if (typeof msg.id !== 'string' || msg.id === '') {
        return { ok: false, error: 'sentence: id eksik' };
      }
      if (!Array.isArray(msg.glosses) || !msg.glosses.every((g) => typeof g === 'string')) {
        return { ok: false, error: 'sentence: glosses metin dizisi olmalı' };
      }
      if (typeof msg.text !== 'string' || msg.text.trim() === '') {
        return { ok: false, error: 'sentence: text eksik' };
      }
      return {
        ok: true,
        msg: {
          type: 'sentence',
          id: msg.id,
          glosses: msg.glosses.slice(),
          text: msg.text,
          tone: normalizeTone(msg.tone),
          stub: msg.stub === true,
        },
      };
    }

    return { ok: false, error: 'Bilinmeyen mesaj türü: ' + String(msg.type) };
  }

  // Backend'in "işaret yok" sınıfı (ml/extract_landmarks.py içindeki BOS_LABEL).
  // Gelirse ekrandaki diziye eklenmez.
  const IDLE_GLOSS = 'BOS';

  // İşaret dizisi [{ gloss, confidence }] biçiminde tutulur.
  // Sunucu her işaret için "prediction" mesajını BİR KEZ yollar. Aynı işaret art
  // arda iki kez gelirse kullanıcı onu iki kez yapmıştır; ikisi de diziye eklenir.
  function addGloss(sequence, gloss, confidence) {
    return sequence.concat([{ gloss: gloss, confidence: confidence }]);
  }

  // "sentence" mesajındaki işaret listesi sunucunun son sözüdür. Ekrandaki dizi
  // onunla değiştirilir. Güven değeri, ekrandaki dizide AYNI SIRADA aynı işaret
  // varsa korunur; yoksa null olur (yüzde yazılmaz).
  function sequenceFromSentence(glosses, previous) {
    return glosses.map((g, i) => ({
      gloss: g,
      confidence: previous[i] && previous[i].gloss === g ? previous[i].confidence : null,
    }));
  }

  // GET /vocabulary yanıtını ([{ id, turkce, ton }, ...]) id -> Türkçe yazım
  // eşlemesine çevirir. Yanıt beklenen biçimde değilse null döner.
  function vocabularyFromList(list) {
    if (!Array.isArray(list) || list.length === 0) return null;
    const map = {};
    for (const row of list) {
      if (!row || typeof row.id !== 'string' || typeof row.turkce !== 'string') return null;
      map[row.id] = row.turkce;
    }
    return map;
  }

  // Sunucuya gidecek karenin boyutu. Görüntü ESNETİLMEZ: en-boy oranı kameranınki
  // ile aynı kalır. Genişlik maxWidth'ten büyükse oran korunarak küçültülür.
  function frameSize(videoWidth, videoHeight, maxWidth) {
    if (!(videoWidth > 0) || !(videoHeight > 0)) return null;
    if (videoWidth <= maxWidth) return { width: videoWidth, height: videoHeight };
    return { width: maxWidth, height: Math.round((videoHeight * maxWidth) / videoWidth) };
  }

  // ---------------- Acil durum SMS'i ----------------
  // Yalnızca bu işaret yapılınca acil kişilere SMS gider (ml/vocabulary.csv: ACIL).
  const EMERGENCY_GLOSS = 'ACIL';

  // Türkiye cep numarasını SMS servisinin beklediği biçime çevirir: 905XXXXXXXXX.
  // "0532 123 45 67", "+90 532 123 45 67", "5321234567" kabul edilir.
  // Cep numarası değilse (112 gibi kısa numaralar dahil) null döner.
  function normalizePhone(input) {
    let digits = String(input || '').replace(/\D/g, '');
    if (digits.startsWith('0090')) digits = digits.slice(4);
    else if (digits.startsWith('90') && digits.length === 12) digits = digits.slice(2);
    else if (digits.startsWith('0')) digits = digits.slice(1);
    return /^5\d{9}$/.test(digits) ? '90' + digits : null;
  }

  // Numarayı ekranda kısmen gizleyerek gösterir: 90532•••••67
  function maskPhone(phone) {
    const p = String(phone || '');
    return p.length < 7 ? p : p.slice(0, 5) + '•••••' + p.slice(-2);
  }

  // Konum -> harita bağlantısı. Konum yoksa null.
  function mapsLink(position) {
    if (!position || typeof position.latitude !== 'number' || typeof position.longitude !== 'number') return null;
    return 'https://maps.google.com/?q=' + position.latitude.toFixed(5) + ',' + position.longitude.toFixed(5);
  }

  // Acil SMS metni. Sunucu başına "[ACİL] ", sonuna " — SIGNBRIDGE AI" ekler.
  // Konumun doğruluğu (± metre) da yazılır; tarayıcı konumu kaba olabilir.
  function buildEmergencyText(position) {
    const base = 'İşaret diliyle acil yardım çağrısı yapıldı.';
    const link = mapsLink(position);
    if (!link) return base + ' Konum paylaşılmadı.';
    const accuracy =
      typeof position.accuracy === 'number' && position.accuracy > 0
        ? ' (yaklaşık ±' + Math.round(position.accuracy) + ' m)'
        : '';
    return base + ' Konum: ' + link + accuracy;
  }

  // ---------------- Katkı (kayıt) sayfası ----------------
  // Takma adı sunucunun dosya adında kullandığı biçime çevirir: "Ayşe K." -> "aysek".
  // backend/recording.py içindeki clean_person ile aynı kural.
  function cleanPerson(name) {
    const map = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', Ç: 'c', Ğ: 'g', İ: 'i', Ö: 'o', Ş: 's', Ü: 'u', I: 'i' };
    return String(name || '')
      .replace(/[çğıöşüÇĞİÖŞÜI]/g, (c) => map[c])
      .toLowerCase()
      .replace(/[^a-z0-9]/g, '')
      .slice(0, 20);
  }

  // İşaret kimliğinden sekmeyi bulur: cümle, harf ya da kelime.
  // ACİL işareti SMS'i tetiklediği için cümlelerle birlikte, herkese çektirilir.
  // BOS ("işaret yok") ayrı sekmededir: rastgele hareket kayıtları, tanıyıcının
  // boş kamerada ya da gelişigüzel harekette işaret uydurmasını azaltır.
  function signGroup(id) {
    if (id === IDLE_GLOSS) return 'bos';
    if (/^CUMLE_/.test(id) || id === EMERGENCY_GLOSS) return 'cumle';
    if (/^HARF_/.test(id)) return 'harf';
    return 'kelime';
  }

  // id -> ekranda gösterilecek Türkçe yazım (ISTEMEK -> İstemek).
  // Listede olmayan id gelirse id'nin kendisi gösterilir.
  function displayLabel(gloss, vocabulary) {
    if (vocabulary && Object.prototype.hasOwnProperty.call(vocabulary, gloss)) {
      return vocabulary[gloss];
    }
    return gloss;
  }

  function formatConfidence(confidence) {
    return '%' + Math.round(confidence * 100);
  }

  // POST /feedback gövdesi.
  function buildFeedback(id, correct, correctedText) {
    if (correct) {
      return { id: id, correct: true };
    }
    return { id: id, correct: false, corrected_text: (correctedText || '').trim() };
  }

  function pickTurkishVoice(voices) {
    if (!voices) return null;
    for (const v of voices) {
      if (v.lang && v.lang.toLowerCase().startsWith('tr')) return v;
    }
    return null;
  }

  // Adres çubuğunda ?mode=live varsa gerçek backend'e bağlanılır; yoksa demo verisi.
  function getMode(search) {
    const m = /[?&]mode=([^&]+)/.exec(search || '');
    return m && m[1] === 'live' ? 'live' : 'mock';
  }

  const api = {
    TONES,
    normalizeTone,
    toneSettings,
    parseMessage,
    IDLE_GLOSS,
    EMERGENCY_GLOSS,
    normalizePhone,
    maskPhone,
    mapsLink,
    buildEmergencyText,
    cleanPerson,
    signGroup,
    addGloss,
    sequenceFromSentence,
    vocabularyFromList,
    frameSize,
    displayLabel,
    formatConfidence,
    buildFeedback,
    pickTurkishVoice,
    getMode,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  } else {
    root.SignLogic = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
