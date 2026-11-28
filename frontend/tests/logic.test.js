// Çalıştırma (frontend/ klasöründe):  node --test tests/logic.test.js
// Ek paket gerekmez; Node'un kendi test aracı kullanılır.
const test = require('node:test');
const assert = require('node:assert');
const L = require('../logic.js');
const MockSocket = require('../mock.js');
const VOCABULARY = require('../vocabulary.js');
const fs = require('node:fs');
const path = require('node:path');

test('prediction mesajı çözülür', () => {
  const r = L.parseMessage('{"type":"prediction","gloss":"YARDIM","confidence":0.91}');
  assert.strictEqual(r.ok, true);
  assert.deepStrictEqual(r.msg, { type: 'prediction', gloss: 'YARDIM', confidence: 0.91, stub: false });
});

test('"stub": true olan mesajlar sahte tahmin olarak işaretlenir', () => {
  const p = L.parseMessage('{"type":"prediction","gloss":"YARDIM","confidence":0.91,"stub":true}');
  assert.strictEqual(p.msg.stub, true);
  const s = L.parseMessage(
    JSON.stringify({ type: 'sentence', id: 'a', glosses: ['SU'], text: 'Su.', tone: 'normal', stub: true })
  );
  assert.strictEqual(s.msg.stub, true);
  const real = L.parseMessage(JSON.stringify({ type: 'sentence', id: 'a', glosses: ['SU'], text: 'Su.', tone: 'normal' }));
  assert.strictEqual(real.msg.stub, false);
});

test('sentence mesajı çözülür, bilinmeyen ton normal olur', () => {
  const r = L.parseMessage(
    JSON.stringify({ type: 'sentence', id: 'abc123', glosses: ['BEN', 'YARDIM', 'ISTEMEK'], text: 'Yardım istiyorum.', tone: 'acil' })
  );
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.msg.tone, 'acil');

  const r2 = L.parseMessage(JSON.stringify({ type: 'sentence', id: 'x', glosses: [], text: 'Merhaba.', tone: 'sevinçli' }));
  assert.strictEqual(r2.msg.tone, 'normal');
});

test('kadraj (status) mesajı çözülür, bilinmeyen değer reddedilir', () => {
  const close = L.parseMessage('{"type":"status","framing":"too_close"}');
  assert.deepStrictEqual(close.msg, { type: 'status', framing: 'too_close' });
  assert.strictEqual(L.parseMessage('{"type":"status","framing":"no_person"}').msg.framing, 'no_person');
  assert.strictEqual(L.parseMessage('{"type":"status","framing":"ok"}').msg.framing, 'ok');
  assert.strictEqual(L.parseMessage('{"type":"status","framing":"baska"}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"status"}').ok, false);
});

test('bütün olarak tanınan cümle kimliği ekranda cümle olarak gösterilir', () => {
  assert.strictEqual(L.displayLabel('CUMLE_08', VOCABULARY), 'Hamileyim.');
  assert.strictEqual(L.displayLabel('HARF_C_CENGELLI', VOCABULARY), 'Ç');
});

test('bozuk mesajlar reddedilir', () => {
  assert.strictEqual(L.parseMessage('bu json değil').ok, false);
  assert.strictEqual(L.parseMessage('null').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"prediction","gloss":"","confidence":0.5}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"prediction","gloss":"EV","confidence":"0.5"}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"prediction","gloss":"EV","confidence":1.5}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"sentence","id":"a","glosses":"BEN","text":"x"}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"sentence","glosses":[],"text":"x"}').ok, false);
  assert.strictEqual(L.parseMessage('{"type":"baska"}').ok, false);
});

test('aynı işaret art arda gelirse elenmez, her biri diziye eklenir', () => {
  let seq = [];
  seq = L.addGloss(seq, 'BEN', 0.7);
  seq = L.addGloss(seq, 'BEN', 0.9);
  seq = L.addGloss(seq, 'YARDIM', 0.6);
  assert.deepStrictEqual(seq, [
    { gloss: 'BEN', confidence: 0.7 },
    { gloss: 'BEN', confidence: 0.9 },
    { gloss: 'YARDIM', confidence: 0.6 },
  ]);
});

test('cümle gelince dizi sunucunun listesiyle değişir, bilinen güvenler korunur', () => {
  const previous = [{ gloss: 'BEN', confidence: 0.9 }, { gloss: 'YARDIM', confidence: 0.6 }];
  assert.deepStrictEqual(L.sequenceFromSentence(['BEN', 'YARDIM', 'ISTEMEK'], previous), [
    { gloss: 'BEN', confidence: 0.9 },
    { gloss: 'YARDIM', confidence: 0.6 },
    { gloss: 'ISTEMEK', confidence: null },
  ]);
  // Tekrarlanan işaretlerde güven sıraya göre eşlenir.
  const repeated = [{ gloss: 'EVET', confidence: 0.8 }, { gloss: 'EVET', confidence: 0.6 }];
  assert.deepStrictEqual(L.sequenceFromSentence(['EVET', 'EVET'], repeated), repeated);
});

test('/vocabulary yanıtı id -> Türkçe yazım eşlemesine çevrilir', () => {
  const list = [{ id: 'AGRI', turkce: 'Ağrı', ton: 'normal' }, { id: 'YARDIM', turkce: 'Yardım', ton: 'acil' }];
  assert.deepStrictEqual(L.vocabularyFromList(list), { AGRI: 'Ağrı', YARDIM: 'Yardım' });
  assert.strictEqual(L.vocabularyFromList([]), null);
  assert.strictEqual(L.vocabularyFromList({ AGRI: 'Ağrı' }), null);
  assert.strictEqual(L.vocabularyFromList([{ id: 'AGRI' }]), null);
});

test('kare boyutu kameranın en-boy oranını korur', () => {
  assert.deepStrictEqual(L.frameSize(640, 480, 640), { width: 640, height: 480 });
  assert.deepStrictEqual(L.frameSize(1280, 720, 640), { width: 640, height: 360 });
  assert.deepStrictEqual(L.frameSize(320, 240, 640), { width: 320, height: 240 });
  assert.strictEqual(L.frameSize(0, 0, 640), null);
});

test('id ekranda Türkçe yazımıyla gösterilir', () => {
  assert.strictEqual(L.displayLabel('ISTEMEK', VOCABULARY), 'İstemek');
  assert.strictEqual(L.displayLabel('AGRI', VOCABULARY), 'Ağrı');
  assert.strictEqual(L.displayLabel('YARALI', VOCABULARY), 'Yaralı');
  assert.strictEqual(L.displayLabel('COCUK', VOCABULARY), 'Çocuk');
  assert.strictEqual(L.displayLabel('LISTEDE_YOK', VOCABULARY), 'LISTEDE_YOK');
});

test('vocabulary.js, ml/vocabulary.csv ile aynı', (t) => {
  const csvPath = path.join(__dirname, '..', '..', 'ml', 'vocabulary.csv');
  if (!fs.existsSync(csvPath)) return t.skip('ml/vocabulary.csv bulunamadı');
  const lines = fs.readFileSync(csvPath, 'utf8').replace(/^\uFEFF/, '').trim().split(/\r?\n/);
  const header = lines[0].split(',');
  const idCol = header.indexOf('id');
  const trCol = header.indexOf('turkce');
  const fromCsv = {};
  lines.slice(1).forEach((line) => {
    const cells = line.split(',');
    fromCsv[cells[idCol]] = cells[trCol];
  });
  assert.deepStrictEqual({ ...VOCABULARY }, fromCsv);
});

test('sahte sunucunun işaretleri kelime listesinde var', () => {
  MockSocket.SCENARIOS.forEach((s) => {
    s.glosses.forEach((g) => assert.ok(g in VOCABULARY, g + ' listede yok'));
    assert.strictEqual(s.glosses.length, s.confidences.length);
  });
});

test('güven yüzdesi ve ton ayarları', () => {
  assert.strictEqual(L.formatConfidence(0.91), '%91');
  assert.ok(L.toneSettings('acil').rate > L.toneSettings('normal').rate);
  assert.ok(L.toneSettings('soru').pitch > L.toneSettings('normal').pitch);
  assert.strictEqual(L.toneSettings('yok-böyle-ton').label, 'NORMAL');
});

test('geri bildirim gövdesi sözleşmeye uyar', () => {
  assert.deepStrictEqual(L.buildFeedback('abc123', true), { id: 'abc123', correct: true });
  assert.deepStrictEqual(L.buildFeedback('abc123', false, '  Doktor istiyorum.  '), {
    id: 'abc123',
    correct: false,
    corrected_text: 'Doktor istiyorum.',
  });
});

test('Türkçe ses seçimi ve mod', () => {
  assert.strictEqual(L.pickTurkishVoice([{ lang: 'en-US' }, { lang: 'tr-TR', name: 'T' }]).name, 'T');
  assert.strictEqual(L.pickTurkishVoice([{ lang: 'en-US' }]), null);
  assert.strictEqual(L.getMode(''), 'mock');
  assert.strictEqual(L.getMode('?mode=live'), 'live');
  assert.strictEqual(L.getMode('?x=1&mode=live'), 'live');
  assert.strictEqual(L.getMode('?mode=baska'), 'mock');
});

test('sahte sunucu: kare gelmeden mesaj üretmez, gelince sırayla üretir', async () => {
  const fast = { stepMs: 20, sentenceDelayMs: 20, pauseMs: 20, idleMs: 60, tickMs: 5, openMs: 5 };
  const socket = new MockSocket(fast);
  const messages = [];
  let opened = false;
  socket.onopen = () => { opened = true; };
  socket.onmessage = (e) => messages.push(L.parseMessage(e.data));

  await new Promise((r) => setTimeout(r, 150));
  assert.strictEqual(opened, true);
  assert.strictEqual(messages.length, 0, 'kamera kapalıyken mesaj gelmemeli');

  const feeder = setInterval(() => socket.send(new Uint8Array(1)), 10); // kare = ikili veri
  // Sabit süre beklemek yerine üç cümle gelene kadar bekle (en çok 5 sn):
  // zamanlayıcılar yavaş bilgisayarda gecikebilir.
  const sentenceCount = () => messages.filter((m) => m.ok && m.msg.type === 'sentence').length;
  for (let i = 0; i < 250 && sentenceCount() < 3; i++) {
    await new Promise((r) => setTimeout(r, 20));
  }
  clearInterval(feeder);
  socket.close();

  assert.ok(messages.every((m) => m.ok), 'tüm sahte mesajlar sözleşmeye uymalı');
  const types = messages.map((m) => m.msg.type);
  assert.deepStrictEqual(types.slice(0, 4), ['prediction', 'prediction', 'prediction', 'sentence']);
  const first = messages[3].msg;
  assert.deepStrictEqual(first.glosses, messages.slice(0, 3).map((m) => m.msg.gloss));
  const tones = messages.filter((m) => m.msg.type === 'sentence').map((m) => m.msg.tone);
  assert.ok(tones.includes('acil') && tones.includes('soru') && tones.includes('normal'), 'üç ton da denenmeli');

  const countAfterClose = messages.length;
  await new Promise((r) => setTimeout(r, 100));
  assert.strictEqual(messages.length, countAfterClose, 'kapandıktan sonra mesaj gelmemeli');
});

test('telefon numarası SMS servisinin biçimine çevrilir', () => {
  assert.strictEqual(L.normalizePhone('0532 123 45 67'), '905321234567');
  assert.strictEqual(L.normalizePhone('+90 (532) 123-45-67'), '905321234567');
  assert.strictEqual(L.normalizePhone('5321234567'), '905321234567');
  assert.strictEqual(L.normalizePhone('00905321234567'), '905321234567');
  assert.strictEqual(L.normalizePhone('112'), null, '112 gibi kısa numaralara SMS gönderilmez');
  assert.strictEqual(L.normalizePhone('0212 123 45 67'), null, 'sabit hat kabul edilmez');
  assert.strictEqual(L.normalizePhone(''), null);
  assert.strictEqual(L.maskPhone('905321234567'), '90532•••••67');
});

test('acil SMS metni konumu ve doğruluğunu içerir', () => {
  assert.strictEqual(L.EMERGENCY_GLOSS, 'ACIL');
  assert.ok('ACIL' in VOCABULARY, 'ACIL kelime listesinde olmalı');
  const text = L.buildEmergencyText({ latitude: 41.012345, longitude: 28.976543, accuracy: 34.6 });
  assert.strictEqual(
    text,
    'İşaret diliyle acil yardım çağrısı yapıldı. Konum: https://maps.google.com/?q=41.01235,28.97654 (yaklaşık ±35 m)'
  );
  assert.strictEqual(L.buildEmergencyText(null), 'İşaret diliyle acil yardım çağrısı yapıldı. Konum paylaşılmadı.');
  assert.strictEqual(L.mapsLink({ latitude: 'x' }), null);
});

test('takma ad sunucunun dosya adı kuralına göre temizlenir', () => {
  assert.strictEqual(L.cleanPerson('Ayşe K.'), 'aysek');
  assert.strictEqual(L.cleanPerson('  İrem_Öz 07 '), 'iremoz07');
  assert.strictEqual(L.cleanPerson('IŞIK'), 'isik');
  assert.strictEqual(L.cleanPerson('!!!'), '');
  assert.strictEqual(L.cleanPerson('abcdefghijklmnopqrstuvwxyz').length, 20);
});

test('işaretler cümle, harf ve kelime sekmelerine ayrılır', () => {
  assert.strictEqual(L.signGroup('CUMLE_04'), 'cumle');
  assert.strictEqual(L.signGroup('ACIL'), 'cumle', 'ACİL herkese çektirilir, cümlelerle birlikte durur');
  assert.strictEqual(L.signGroup('HARF_C_CENGELLI'), 'harf');
  assert.strictEqual(L.signGroup('MERHABA'), 'kelime');
  const groups = Object.keys(VOCABULARY).map(L.signGroup);
  assert.ok(groups.includes('cumle') && groups.includes('harf') && groups.includes('kelime'));
});

test('"işaret yok" sınıfı ayrı sekmededir', () => {
  assert.strictEqual(L.signGroup('BOS'), 'bos');
  assert.strictEqual(L.signGroup(L.IDLE_GLOSS), 'bos');
});
