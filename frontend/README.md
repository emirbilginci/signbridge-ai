# SIGNBRIDGE AI — arayüz (frontend)

Tek sayfalık arayüz: kamera, tanınan işaret dizisi, altyazı, tonlamalı sesli okuma
ve Doğru/Yanlış geri bildirimi. Saf HTML, CSS ve JavaScript; kurulum ya da derleme yok.

## Çalıştırma

Kamera izni için sayfa `http://localhost` üzerinden açılmalı. `frontend/` klasöründe:

```powershell
python -m http.server 5500
```

Sonra tarayıcıda (Chrome ya da Edge):

| Adres | Ne yapar |
| --- | --- |
| `http://localhost:5500/` | **Demo modu.** Backend gerekmez; sahte sunucu örnek mesaj üretir. |
| `http://localhost:5500/?mode=live` | **Canlı mod.** `ws://localhost:8000/ws` adresindeki gerçek backend'e bağlanır. |

"Kamerayı başlat"a basın ve kamera iznini verin.

## Demo modu hakkında

Demo modunda **hiçbir model çalışmaz ve kamera görüntüsü incelenmez.** `mock.js`
içindeki üç sabit örnek cümle sırayla gösterilir; ekranın üstünde sürekli
"DEMO VERİSİ" yazar. Bu mod yalnızca arayüzü geliştirmek içindir, jüriye
tanıma sonucu olarak gösterilmez. Örnek cümleler TİD doğrulamasından geçmemiştir.

Demo modunda geri bildirim sunucuya gönderilmez; ekranda bu açıkça yazar.

## Dosyalar

| Dosya | Görev |
| --- | --- |
| `index.html` | Sayfa iskeleti |
| `style.css` | Görünüm (koyu, yüksek kontrast, mobil uyumlu) |
| `vocabulary.js` | İşaret id'si → Türkçe yazım (`ml/vocabulary.csv` kopyası) |
| `logic.js` | DOM'a dokunmayan mantık: mesaj denetimi, ton ayarı, geri bildirim gövdesi |
| `mock.js` | Sahte sunucu (WebSocket ile aynı arayüz) |
| `app.js` | Kamera, bağlantı, altyazı, ses, geri bildirim |
| `katki.html`, `katki.js` | "Öğren ve katkı ver" sayfası: örnek video, kamera, tekrar kaydı |
| `tests/logic.test.js` | `logic.js` ve `mock.js` testleri |

Adresler ve kare hızı `app.js` başındaki `CONFIG` içinde.

## Backend sözleşmesi

Sözleşmenin aslı depo kökündeki `CLAUDE.md` dosyasındadır. Arayüzün yaptıkları:

- Tarayıcı → sunucu: WebSocket üzerinden ikili JPEG kareler, saniyede ~15.
  Kare kameranın kendi en-boy oranıyla gider (genişlik en fazla 640), **esnetilmez.**
  Ekrandaki görüntü aynalıdır ama **gönderilen kare aynalanmaz.**
- "Temizle" düğmesi sunucuya `{"type":"reset"}` metin mesajını yollar.
- Sunucu → tarayıcı:
  `{"type":"prediction","gloss":"YARDIM","confidence":0.91}`
  `{"type":"sentence","id":"abc123","glosses":[...],"text":"...","tone":"acil"}`
  (`tone`: `acil` | `soru` | `normal`; başka değer gelirse `normal` sayılır)
- Her `prediction` diziye eklenir. Aynı işaret art arda iki kez gelirse iki kez
  yazılır; arayüz tekrarı elemez.
- Mesajda `"stub": true` varsa ekranın üstünde "SAHTE TAHMİN MODU" uyarısı çıkar:
  model henüz eğitilmemiştir, gösterilen işaretler gerçek tanıma değildir.
- Geri bildirim: `POST http://localhost:8000/feedback`
  Doğru: `{"id":"abc123","correct":true}`
  Yanlış: `{"id":"abc123","correct":false,"corrected_text":"..."}` (metin boş olabilir)

`gloss` değeri `ml/vocabulary.csv` içindeki `id`'dir (ör. `ISTEMEK`); ekranda
Türkçe yazımı (`İstemek`) gösterilir. Canlı modda eşleme sunucudan
(`GET /vocabulary`) alınır; alınamazsa `vocabulary.js` içindeki yerel kopya
kullanılır. Demo modunda her zaman yerel kopya kullanılır. Listede olmayan id
olduğu gibi yazılır. `BOS` (işaret yok) tahmini gelirse ekrana eklenmez.

**Kelime listesi değişirse:** `ml/vocabulary.csv` güncellendiğinde `vocabulary.js`
de güncellenmeli. Testler iki dosya farklıysa hata verir.

Sözleşmeye uymayan mesajlar ekrana yansıtılmaz, tarayıcı konsoluna uyarı yazılır.

## Acil durum SMS'i

- SMS **yalnızca ACİL işareti** tanınınca gider; elle gönderme düğmesi yoktur.
- Alıcılar: sol alttaki "Acil durum kişileri" bölümüne yazılan en çok iki cep
  numarası. Numaralar yalnızca bu tarayıcıda saklanır (localStorage).
- "Konumumu SMS'e ekle" işaretliyse mesaja harita bağlantısı ve yaklaşık
  doğruluk (± metre) eklenir. Tarayıcı konumu, özellikle bilgisayarda, kaba olabilir.
- Yanlış tanımaya karşı 3 saniyelik geri sayım gösterilir; "İptal" ile durdurulur.
  SMS gittikten sonra bir dakika boyunca yenisi gönderilmez.
- **112'ye gerçek SMS gönderilmez.** Ekrandaki "112" satırı simülasyondur.
- Demo modunda ve sahte tahmin modunda SMS gönderilmez.
- Gönderim sunucudaki `POST /sms` üzerinden yapılır; SMS servisi bilgileri
  sunucunun ortam değişkenlerindedir, arayüzde bulunmaz.

## Öğren ve katkı ver (`katki.html`)

- Gönüllü bir takma ad yazar, izin kutusunu işaretler, bir işaret seçer ve işareti
  kameraya tekrarlar. Her tekrar sunucunun kayıt moduyla `data/landmarks/` altına yazılır.
- Görüntü kaydedilmez; yalnızca el, kol ve omuz noktaları saklanır. (Sunucu
  `SIGNBRIDGE_DEBUG=1` ile açılmışsa son kareyi `data/logs/` altına yazar; gönüllü
  çekiminde bu mod kapalı olmalıdır.)
- Örnek videolar `frontend/media/<ISARET_ID>.mp4` adıyla konur (ör. `CUMLE_04.mp4`).
  Bu klasör depoya girmez; video yoksa sayfa yerine bir açıklama gösterir.
- Sayfa işaretin doğru yapılıp yapılmadığını ÖLÇMEZ. Yalnızca kadrajı ve ellerin
  karelerin ne kadarında görüldüğünü bildirir; doğruluğa TİD bilen ekip üyesi karar verir.
- "Tanıyıcıyı güncelle" sunucudaki `POST /train` adresini çağırır.
- Bu sayfa gerçek sunucu ister; demo modu yoktur.

## Testler

```powershell
node --test tests/logic.test.js
```

## Bilinen sınırlar

- Sesli okuma tarayıcının ses motoruna bağlıdır. Bilgisayarda Türkçe ses yoksa
  sayfa uyarı gösterir (Windows: Ayarlar → Saat ve dil → Konuşma → ses ekle).
- Ton farkı yalnızca hız ve perde ayarıyla verilir; fark belirgin ama sınırlıdır.
- Canlı mod, sahte tahmin modundaki backend'le denendi: bağlanma, sahte tahmin
  uyarısı, kare gönderimi, kelime listesinin alınması ve sunucu kapanıp açılınca
  yeniden bağlanma çalıştı. Gerçek kamerayla işaret yapılarak ve eğitilmiş modelle
  henüz denenmedi.
