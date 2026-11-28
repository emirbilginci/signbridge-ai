# SIGNBRIDGE AI — sunum taslağı

Bu bir taslaktır. `[...]` içindeki yerler henüz bilinmiyor; doldurulmadan sunuma
girmez. Ölçülmemiş başarı oranı, doğrulanmamış TİD bilgisi ve kaynağı olmayan
istatistik yazılmaz.

Sunum: saat 14.00. Süre: `[YUSUF: kaç dakika?]`. Sunum bilgisayarı: Emir'in Mac'i.
Aşağıdaki sıra yaklaşık 5 dakikaya göre kuruldu; süre kısaysa 4. ve 8. slaytlar atılır.

---

## 1. Açılış

**SIGNBRIDGE AI** — İletişimde engel yok, kriz anında kimse yalnız değil.

- Takım: `[isimler ve görevler]`
- IZUVERSE Hackathon 2026 · Tema: afet ve kriz anında iletişim

## 2. Problem

- Afet anında işaret dili kullanan biri, işaret dili bilmeyen bir görevliye
  derdini saniyeler içinde anlatmak zorunda kalabilir.
- O an çevirmen bulmak çoğu zaman mümkün değildir.
- `[İsteğe bağlı: kaynağı gösterilebilen bir veri ya da gerçek bir olay. Kaynak
  yoksa bu madde çıkarılır.]`

Söylenecek: sorunu tek bir sahneyle anlat ("enkaz başında, annesi içeride");
rakam uydurma.

## 3. Çözüm: üç şeyi birden yapar

1. **Çevirir.** Kameraya yapılan işaret Türkçe altyazıya döner ve sesli okunur.
   Acil cümlede ekran kırmızı olur.
2. **Haber verir.** ACİL işareti yapılınca kayıtlı acil kişilere konumla birlikte
   SMS gider.
3. **Kullanıldıkça gelişir.** "Öğren ve katkı ver" sayfasında gönüllüler işareti
   izleyip tekrarlar; kayıtlar tanıyıcıya eklenir.

## 4. Nasıl çalışıyor

```
Tarayıcı (kamera) --kareler--> Yerel sunucu --> el/kol noktaları --> işaret tahmini
                                                                        |
Altyazı + ses  <------------- Türkçe cümle <-----------------------------+
      |
      +--> ACİL işareti --> 3 sn geri sayım --> SMS (konum + acil kişiler)
```

- Kamera görüntüsü internete gönderilmez; aynı bilgisayardaki sunucuda işlenir.
- Nokta çıkarımı: MediaPipe Holistic. Yüz kullanılmaz; omuz, dirsek, bilek ve
  iki elin noktaları kullanılır.
- Tanıyıcı: en yakın şablon yöntemi (sinir ağı yok). Az örnekle çalışması için seçildi.
- Sesli okuma: tarayıcının kendi ses motoru. Ton (acil/soru/normal) kelimeye göre.
- SMS: hackathon'un sağladığı SMS servisi üzerinden.

## 5. Canlı demo (asıl bölüm)

Sıra (prova edilecek, toplam `[süre]`):

1. Kamerayı başlat. Üstte "Canlı tanıma" yazdığını göster.
2. Fırat bir selamlaşma kelimesi yapar → altyazı ve ses.
3. Fırat bir cümle yapar (`[doğrulanmış cümle, ör. "Annem içeride."]`) → kırmızı
   acil tabela.
4. **Jüri anı:** bir jüri üyesinin cep numarası acil kişi olarak girilir.
   Fırat ACİL işaretini yapar → ekranda 3-2-1 geri sayım → jüri üyesinin
   telefonuna konumlu SMS gelir.
5. "Öğren ve katkı ver" sayfası açılır: bir gönüllü örnek videoyu izleyip bir
   tekrar kaydeder, sayaç artar.

Demoda söylenecekler:
- "112 satırı simülasyondur; gerçek acil hattına deneme mesajı göndermiyoruz."
- "Yanlış tanımaya karşı SMS'ten önce 3 saniyelik iptal süresi var."

Demoda YAPILMAYACAKLAR:
- Jüriye işaret yaptırılmaz (TİD bilmeyen kişide sonuç öngörülemez).
- Demo modu (`?mode=live` olmadan açılan sayfa) tanıma sonucu gibi gösterilmez.

Demo öncesi kontrol listesi:
- [ ] `git pull`, sunucu açık, üstte "Canlı tanıma" (sahte tahmin modu DEĞİL)
- [ ] Chrome'da kamera ve konum izni verilmiş
- [ ] Türkçe ses var, hoparlör açık
- [ ] SMS ayarı yapılmış; kendi numaramıza bir deneme SMS'i gelmiş
- [ ] Hata ayıklama modu (`SIGNBRIDGE_DEBUG`) kapalı
- [ ] Fırat'ın duracağı yer işaretli; kadraj uyarısı çıkmıyor
- [ ] Yedek: çalışan sistemin ekran kaydı hazır

Yedek: canlı demo çalışmazsa önceden alınmış ekran kaydı gösterilir ve kayıt
olduğu söylenir.

## 6. Ölçüm

Başarı, eğitimde kaydı HİÇ olmayan kişilerle ölçülür.

- Kelimeler (yalnızca bir kişinin kayıtlarıyla eğitildi):
  `[kaç kişi denedi, kaç kelime, kaç deneme, kaçı doğru]`
- Cümleler (gönüllü kayıtlarıyla eğitildi):
  `[eğitimde kaç kişi; kaydı olmayan kaç kişi denedi; kaç denemenin kaçı doğru]`
- Yanlış alarm: `[boş kamerada / rastgele harekette kaç kez tahmin çıktı]`
- Karışan işaretler: `[varsa hangileri]`

Sayım yapılamadıysa bu slayt "henüz ölçülmedi, şu yüzden" diye sunulur; rakam
yazılmaz. "Denedik, iyiydi" bir ölçüm değildir.

## 7. Kapsam ve dürüst sınırlar

- Sistem sınırlı sayıda izole işareti tanır: `[EMİR: sunum anında gerçekten
  tanınan kelime, harf ve cümle sayısı]`
- Cümleler bütün olarak tanınır; sistem kendi başına yeni cümle kuramaz.
  Serbest ve sürekli TİD çevirisi yapmaz; bu uzun vadeli hedeftir.
- Cümle kayıtlarının bir kısmı TİD bilmeyen gönüllülerin, TİD bilen ekip üyemizin
  gösterdiği işareti taklit etmesiyle toplandı.
- Yüzden duygu tahmini yapılmaz.
- Konum tarayıcıdan alınır; bilgisayarda yüzlerce metre sapabilir. SMS'te
  yaklaşık doğruluk da yazılır.
- 112 bağlantısı simülasyondur.
- Doğru/Yanlış geri bildirimi kaydedilir ve ekipçe incelenir; modeli
  kendiliğinden eğitmez. Model, yeni kayıt eklenip güncellenince gelişir.
- `[Tabloda olmayan işaret dizilerinde cümleyi yapay zekâ yazıyorsa burada
  söylenir; kapatıldıysa bu madde çıkarılır. EMİR karar verecek.]`

## 8. Veri ve gizlilik

- Veri: ekip üyelerinin ve gönüllülerin kendi kayıtları. `[TİD sözlüğü videoları
  eğitime girdiyse burada açıkça yazılır ve lisansı belirtilir; girmediyse
  "yalnızca karşılaştırma için kullanıldı" denir. EMİR netleştirecek.]`
- Gönüllülerden izin alınır. Kayıtlarda görüntü saklanmaz; yalnızca el, kol ve
  omuz noktalarının konumu saklanır.
- Acil kişi numaraları yalnızca kullanıcının tarayıcısında durur.

## 9. Sırada ne var

- Daha çok kişiden, TİD kullanıcılarının kendisinden kayıt.
- Görevlinin cevabının sağır kişiye yazıyla ulaşması (iki yönlü iletişim).
- Telefonda kullanım.
- Kamu kurumlarıyla iş birliği ve e-Devlet entegrasyonu **hedefi**; 112 ile resmî
  kanaldan bağlantı. (Hedef olarak söylenir, yapılmış gibi değil.)

## 10. Kapanış

- Tek cümle: afet anında işaret dili kullanan biriyle görevli arasında ilk
  iletişimi kuran ve yakınlarına haber veren bir köprü.
- Depo: https://github.com/emirbilginci/signbridge-ai
- Sorular.

---

## Jüri sorabilir

| Soru | Kısa cevap |
| --- | --- |
| Herkeste çalışıyor mu? | Ölçtüğümüz kadarını söylüyoruz: `[6. slayttaki sayı]`. Daha çok kişiden veriyle artacak. |
| Neden sinir ağı değil? | Elimizde işaret başına birkaç tekrar vardı; en yakın şablon az veriyle çalışıyor. Veri arttıkça yeniden değerlendireceğiz. |
| Yanlış alarm olursa? | 3 saniyelik iptal süresi ve bir dakikalık tekrar engeli var. 112'ye gerçek mesaj gitmiyor. |
| Görüntüler nereye gidiyor? | Hiçbir yere; aynı bilgisayarda işleniyor, kayıtta yalnızca noktalar saklanıyor. |
| Gerçek TİD mi bu? | İşaretleri TİD bilen ekip üyemiz gösterdi ve doğruladı. Sistem dil bilgisi çevirisi yapmıyor, sınırlı sayıda işareti tanıyor. |
| İnternet yoksa? | Tanıma yerelde çalışır. SMS için bağlantı gerekir. |

## Doldurulacaklar listesi

| Ne | Kimden |
| --- | --- |
| Sunum süresi ve biçimi | Yusuf |
| Takım üyeleri ve görevleri | Yusuf |
| Tanınan işaretlerin sayısı (sunum anında) | Emir |
| Ölçüm sayıları (6. slayt) | Deneme yapan herkes; Emir toplar |
| Doğrulanmış demo cümlesi | Fırat |
| Claude ile cümle üretme açık mı kapalı mı | Emir |
| TİD sözlüğü videoları eğitime girdi mi | Emir |
| Problem slaytı için kaynaklı veri (varsa) | Takım |
