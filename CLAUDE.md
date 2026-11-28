# SIGNBRIDGE AI — çalışma kuralları

TİD işaretlerini kameradan tanıyıp Türkçe cümleye çeviren hackathon prototipi
(IZUVERSE 2026, teslim 29 Kasım 2026 akşamı). Tema: afet ve kriz anında iletişim.

## Kararlar
- Kapsam: sınırlı sayıda izole işaret + 8–12 doğrulanmış afet cümlesi. Serbest
  ve sürekli TİD çevirisi iddia edilmez.
- Mimari: tarayıcı kareleri WebSocket ile yerel FastAPI'ye yollar; backend
  MediaPipe Holistic ile nokta çıkarır, küçük bir model işareti tahmin eder,
  cümle katmanı işaret dizisini Türkçe cümleye çevirir.
- Video dosyaları ve canlı kamera aynı landmark koduyla işlenir (`ml/`).
- Sesli okuma tarayıcının ses motoruyla; tonlama kelimeye göre (acil/soru/normal).
  Yüzden duygu tahmini yapılmaz.
- Başarı, eğitimde hiç görülmemiş kişinin kayıtlarıyla ölçülür. Sentetik veri
  test setine girmez.
- Tanıyıcı: en yakın şablon (sinir ağı yok). İşaret başına 5-10 tekrarla
  çalışması için seçildi. Daha çok kişi ve tekrar gelince yeniden değerlendirilir.
- Kapsam (28 Kasım akşamı kararı): 50 kelime + 10 cümle; çekim sırası
  `docs/cekim-listesi.md` içinde (taslak, K1'in gözden geçirmesi bekleniyor).
- Cümleler bütün olarak tanınır: her cümle `CUMLE_01`…`CUMLE_10` kimliğiyle
  tek bir sınıftır (grup = cumle), kelimelerle aynı tanıyıcıdan geçer. Bu,
  sürekli işaret dili çevirisi değildir; sistem başka cümle kuramaz.
- K1 = takımın özgün kayıtları. K2 = internetten alınan referans videolar;
  yalnızca karşılaştırma içindir, `data/k2_landmarks/` altında durur ve
  eğitime GİRMEZ. Düzen: `docs/k2-karsilastirma.md`.
- Kelime listesi (`ml/vocabulary.csv`) 84 satır: 56 afet/sağlık kelimesi, 7
  selamlaşma, 11 harf (A-İ), 10 cümle. Kaydı olanlar: 11 harf ve 9 kelime.

## Kurallar
- Büyük değişiklikten, silmeden ve mimari değişiminden önce ne yapılacağını
  açıkla ve onay al.
- Her özelliği çalıştırıp dene; çalışmayanı tamamlanmış gibi sunma.
- TİD dil bilgisi, veri lisansları ve model başarısı hakkında doğrulanmamış
  bilgi üretme. Veri kaynağını olduğundan farklı gösterme.
- `data/`, `models/` ve `.env` depoya girmez. API anahtarı koda yazılmaz.
- Açıklamalar yazılım mühendisliği 3. sınıf düzeyinde, sade olsun.

## Arayüz–backend sözleşmesi
Backend `http://localhost:8000`, arayüz `http://localhost:5500` (CORS bu adrese
ve `http://127.0.0.1:5500` adresine açık). İki taraf da tanımadığı mesaj
türlerini yok sayar.

WebSocket `ws://localhost:8000/ws`
- Tarayıcı → sunucu, ikili mesaj: JPEG kare, saniyede ~15, AYNALANMAMIŞ.
  640x480 ya da kameranın kendi oranı; görüntü esnetilmez. Backend en-boy
  oranını kareden okur.
- Tarayıcı → sunucu, metin mesajı: `{"type": "reset"}` — biriken işaret
  dizisini siler.
- Sunucu → tarayıcı: `{"type": "prediction", "gloss": "YARDIM", "confidence": 0.91}`
  Her karede değil, işaret tamamlanınca BİR KEZ gönderilir. Aynı işaret art
  arda iki kez gelirse kullanıcı iki kez yapmıştır; arayüz tekrarı elemez.
- Sunucu → tarayıcı: `{"type": "sentence", "id": "...", "glosses": [...],
  "text": "...", "tone": "acil|soru|normal"}`
  Eller yaklaşık 1,2 sn dinlenince gönderilir. Arayüz ekrandaki diziyi `glosses`
  ile değiştirir; sonraki `prediction` yeni bir dizi başlatır.

- Sunucu → tarayıcı: `{"type": "status", "framing": "ok|too_close|no_person"}`
  Kadraj durumu değişince gönderilir. `too_close`: omuzların altında yer yok,
  eller kadraja girmiyor (kişi fazla yakın ya da kamera yukarı bakıyor).
  Arayüz bu durumda "Geri çekilin, belinize kadar görünün" gibi bir uyarı gösterir.

Kayıt modu (yalnızca `GET /kayit` sayfası kullanır; ana arayüzü ilgilendirmez):
tarayıcı `{"type": "record", "label": "MERHABA", "person": "emir"}`,
`{"type": "record_stop"}`, `{"type": "record_undo", ...}` yollar; sunucu
`record_state`, `recorded` ve `error` mesajlarıyla yanıtlar. Kayıt açıkken
tamamlanan işaretler sınıflandırılmaz, `data/landmarks/` altına yazılır.
`GET /dataset` kayıt sayılarını, `POST /train` güncel ölçüm özetini döndürür.

Sahte tahmin modu: sunucuda `models/sign_templates.npz` yoksa `prediction` ve
`sentence` mesajlarında `"stub": true` bulunur; bu tahminler gerçek tanıma değildir.
Arayüz bu durumda ekranda "sahte tahmin modu" uyarısı gösterir.

HTTP
- `GET /health` → `{"ok": true, "model": "knn-20isaret-1kisi", "stub": false}`
  (şablon dosyası yoksa `"model": "stub", "stub": true`)
- `POST /feedback` gövde `{"id": "...", "correct": true}` ya da
  `{"id": "...", "correct": false, "corrected_text": "..."}`. `corrected_text`
  isteğe bağlı; boş metin "yok" sayılır. Yanıt `{"ok": true}`.
- `GET /vocabulary` → `[{"id": "AGRI", "turkce": "Ağrı", "ton": "normal"}, ...]`
  Kaynağı `ml/vocabulary.csv`. Arayüz eşlemeyi buradan alır; kendi kopyası
  yalnızca demo modu içindir.

## Çalıştırma
- Sunucu: `uvicorn backend.main:app --port 8000` (kök klasörden)
- Testler: `pytest -q`
- Landmark çıkarımı: `python ml/extract_landmarks.py`
- Tanıyıcıyı kurma: `python ml/train.py` → `models/sign_templates.npz`
- Kayıt sayfası: sunucu açıkken `http://localhost:8000/kayit`
- Ölçüm: `python ml/evaluate.py` (precision, recall, F1; karışıklık matrisi `data/kontrol/`)
- K2 karşılaştırma: `python ml/compare_k2.py` → `annotations/k2_sayisal.csv`
- `ml/features.py` hem eğitimde hem canlı tanımada kullanılır; değiştirince
  `ml/train.py` yeniden çalıştırılmalı, yoksa eski şablonlar yeni özellikle uyuşmaz.
- `ml/landmarks.py` hem video işleme hem canlı sunucu tarafından kullanılır;
  değiştirince ikisini de dene.

## Ortam
Python 3.11, conda ortamı `signbridge`. MediaPipe 1.2.3: eski `mp.solutions`
arayüzü yok, `mediapipe.tasks` içindeki `HolisticLandmarker` kullanılır.
