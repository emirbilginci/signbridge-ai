# SIGNBRIDGE AI — sunum taslağı

Bu bir taslaktır. `[...]` içindeki yerler henüz bilinmiyor; doldurulmadan sunuma
girmez. Ölçülmemiş başarı oranı, doğrulanmamış TİD bilgisi ve kaynağı olmayan
istatistik yazılmaz.

Süre ve biçim: `[YUSUF: kaç dakika, slayt şablonu var mı?]`
Aşağıdaki sıra yaklaşık 5 dakikalık bir sunuma göre kuruldu; süre kısaysa 6. ve
8. slaytlar birleştirilir.

---

## 1. Açılış

**SIGNBRIDGE AI** — İletişimde engel yok, kriz anında kimse yalnız değil.

- Takım: `[isimler ve görevler]`
- IZUVERSE Hackathon 2026 · Tema: afet ve kriz anında iletişim

## 2. Problem

- Afet anında işaret dili kullanan biri, işaret dili bilmeyen bir görevliye
  derdini hızlıca anlatmak zorunda kalabilir.
- O an çevirmen bulmak çoğu zaman mümkün değildir.
- `[İsteğe bağlı: kaynağı gösterilebilen bir veri ya da gerçek bir olay. Kaynak
  yoksa bu madde çıkarılır.]`

Söylenecek: sorunu tek bir sahneyle anlat (enkaz başı, hastane girişi gibi);
rakam uydurma.

## 3. Çözüm

Kameradan Türk İşaret Dili (TİD) işaretlerini tanıyıp Türkçe cümleye çeviren,
altyazı ve sesle veren bir prototip.

- Kamera karşısında işaret yapılır.
- Tanınan işaretler ekranda sırayla görünür.
- Eller inince cümle oluşur: büyük altyazı + sesli okuma.
- Acil cümleler kırmızı vurgulanır ve farklı tonda okunur.

## 4. Nasıl çalışıyor

```
Tarayıcı (kamera) --kareler--> Yerel sunucu --> el/vücut noktaları --> işaret tahmini
                                                                          |
Altyazı + ses  <------------- Türkçe cümle <------ cümle katmanı <--------+
```

- Görüntü bilgisayardan dışarı çıkmaz; sunucu aynı bilgisayarda çalışır.
- Nokta çıkarımı: MediaPipe Holistic.
- Küçük bir model noktalardan işareti tahmin eder.
- Cümle katmanı işaret dizisini Türkçe cümleye çevirir.
- Sesli okuma tarayıcının kendi ses motoruyla yapılır.

## 5. Canlı demo

Gösterilecek akış (prova edilmiş cümlelerle):

1. Kamerayı başlat, bağlantı durumunu göster.
2. `[TİD bilen ekip üyesinin doğruladığı 2–3 cümle; ör. bir acil, bir soru]`
3. Bir cümleye "Yanlış" de, düzeltmeyi yaz: geri bildirim kaydedilir.

Demo öncesi kontrol: kamera izni, Türkçe ses, hoparlör, sunucu açık mı.
Yedek: canlı demo çalışmazsa önceden alınmış ekran kaydı gösterilir ve kayıt
olduğu söylenir.

**Model yetişmezse:** sunucu "sahte tahmin modu"nda kalır ve arayüz bunu ekranda
yazar. Bu durumda jüriye açıkça söylenir: "Şu an gördüğünüz, işaretin
yapıldığını algılayan ama hangi işaret olduğunu henüz tanımayan sürümdür."
Sahte tahmin, tanıma sonucu gibi sunulmaz.

## 6. Kapsam ve dürüst sınırlar

- Sistem sınırlı sayıda izole işareti tanır: `[EMİR: gerçekten tanınan işaret
  sayısı ve listesi]`
- Bu işaretlerden kurulan `[sayı]` cümle TİD bilen ekip üyemizce doğrulandı.
- Serbest ve sürekli TİD çevirisi yapmaz; bu uzun vadeli hedeftir.
- Yüzden duygu tahmini yapılmaz; ton, kelimeye göre belirlenir.

## 7. Ölçüm

- Başarı, eğitimde hiç görülmemiş bir kişinin kayıtlarıyla ölçülür.
- Sonuç: `[EMİR: ölçülen doğruluk, kaç kişi, kaç işaret, kaç örnek]`
- Ölçüm yapılamadıysa bu slayt "henüz ölçülmedi, şu yüzden" diye sunulur;
  rakam yazılmaz.

Veri: ekip üyelerinin kendi çektiği videolar. İşaretlerin doğrulanmasında Güncel
Türk İşaret Dili Sözlüğü referans alındı (kaynak ana README'de).

## 8. Sırada ne var

- Daha fazla işaret ve daha fazla kişiden kayıt.
- Kullanıcı geri bildirimleriyle (Doğru/Yanlış) hataların incelenmesi.
- Telefon tarayıcısında kullanım.
- `[Takımın eklemek istediği başka hedef]`

## 9. Kapanış

- Tek cümlelik özet: afet anında işaret dili kullanan biriyle görevli arasında
  ilk iletişimi kuran bir köprü.
- Depo: https://github.com/emirbilginci/signbridge-ai
- Sorular.

---

## Doldurulacaklar listesi

| Ne | Kimden |
| --- | --- |
| Sunum süresi ve biçimi | Yusuf (hackathon kuralları) |
| Takım üyeleri ve görevleri | Yusuf |
| Gerçekten tanınan işaretlerin listesi | Emir |
| Ölçülen başarı ve nasıl ölçüldüğü | Emir |
| Doğrulanmış demo cümleleri | TİD bilen ekip üyesi |
| Problem slaytı için kaynaklı veri (varsa) | Takım |
