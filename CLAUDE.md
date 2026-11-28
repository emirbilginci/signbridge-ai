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

## Kurallar
- Büyük değişiklikten, silmeden ve mimari değişiminden önce ne yapılacağını
  açıkla ve onay al.
- Her özelliği çalıştırıp dene; çalışmayanı tamamlanmış gibi sunma.
- TİD dil bilgisi, veri lisansları ve model başarısı hakkında doğrulanmamış
  bilgi üretme. Veri kaynağını olduğundan farklı gösterme.
- `data/`, `models/` ve `.env` depoya girmez. API anahtarı koda yazılmaz.
- Açıklamalar yazılım mühendisliği 3. sınıf düzeyinde, sade olsun.

## Arayüz–backend sözleşmesi (taslak)
WebSocket `ws://localhost:8000/ws`; tarayıcı JPEG kare yollar (~15 fps).
- `{"type": "prediction", "gloss": "YARDIM", "confidence": 0.91}`
- `{"type": "sentence", "id": "...", "glosses": [...], "text": "...", "tone": "acil|soru|normal"}`
Geri bildirim: `POST /feedback` `{"id": "...", "correct": false, "corrected_text": "..."}`

## Ortam
Python 3.11, conda ortamı `signbridge`. MediaPipe 1.2.3: eski `mp.solutions`
arayüzü yok, `mediapipe.tasks` içindeki `HolisticLandmarker` kullanılır.
