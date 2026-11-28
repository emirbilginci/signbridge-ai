# K1 – K2 karşılaştırma düzeni

K1: takım üyesinin çektiği özgün videolar. K2: internetten alınan referans
TİD videoları. Amaç, K1'in yaptığı işaretin referansa benzeyip benzemediğini
kayıt altına almak. Takımda TİD uzmanı yoktur; bu karşılaştırma **uzman
onayı değildir** ve öyle sunulmaz.

## Dosya düzeni

| Ne | Nerede | Ad |
|---|---|---|
| K1 videosu | `data/raw/takim/` | `KELIME_k1.mp4` |
| K2 videosu | `data/raw/sozluk/` | `KELIME.mp4` |
| Sayısal sonuç | `annotations/k2_sayisal.csv` | araç üretir |
| Görsel inceleme sonucu | `annotations/comparison_results.csv` | elle doldurulur |

Aynı kelime adı iki klasörü eşleştirir. `data/` depoya girmez; K2 videoları
paylaşılmaz. K2 kayıtları `data/k2_landmarks/` altına yazılır ve tanıyıcının
eğitimine girmez.

## Kullanım izni

Her K2 videosu için kaynağı `comparison_results.csv` dosyasındaki `k2_kaynak`
sütununa yazın. Bir videonun izlenebilir olması indirme ya da eğitimde
kullanma izni anlamına gelmez. K2 bu projede yalnızca karşılaştırma içindir.

## 1. Sayısal karşılaştırma

```bash
python ml/extract_landmarks.py
python ml/compare_k2.py
```

Her K2 videosu için: aynı kelimenin K1 tekrarlarına uzaklık, K1'in bütün
kelimeleri arasında kaçıncı sırada çıktığı ve bir değerlendirme
(`uyumlu`, `belirsiz`, `farkli_gorunuyor`). Yalnızca kol duruşu ve el şeklini
ölçer; yüz ifadesini ölçmez. `uyumlu` çıkması işaretin doğru olduğunu
kanıtlamaz; `farkli_gorunuyor` çıkması farklı bir varyant, farklı el ya da
hatalı çekim anlamına gelebilir.

## 2. Görsel karşılaştırma (ChatGPT)

Sayısal sonuçta `belirsiz` ya da `farkli_gorunuyor` çıkanlardan başlayın.
K1 ve K2 videosunu aynı konuşmaya yükleyip şu metni gönderin:

```text
İki video yüklüyorum. Birincisi (K1) bizim çektiğimiz, ikincisi (K2) referans.
İkisinin de Türk İşaret Dili'nde "<KELİME>" işaretini gösterdiği söyleniyor.
Videoları görebildiğin ölçüde karşılaştır ve yalnızca şu başlıklarla yanıtla:

1. Benzer görünen hareket özellikleri
2. Tespit ettiğin farklılıklar
3. El ve parmak pozisyonu (her iki video için ayrı ayrı, sonra fark)
4. Hareketin yönü ve sırası
5. İşaretin yapıldığı yer (yüz, göğüs, karın hizası; tek el ya da iki el)
6. Görüntü kalitesi (ikisi için)
7. Genel görsel uyum: yüksek / orta / düşük
8. Tekrar çekim önerir misin: evet / hayır, neden
9. Bu değerlendirmeden ne kadar eminsin: yüksek / orta / düşük

Göremediğin ya da emin olmadığın şeyi tahmin etme; "göremedim" yaz.
Videonun kaç karesini inceleyebildiğini belirt. İşaretin dilsel olarak doğru
olup olmadığına karar verme; yalnızca iki videonun görsel benzerliğini anlat.
```

Yanıtı `annotations/comparison_results.csv` dosyasına bir satır olarak girin
(`inceleyen` sütununa "ChatGPT" yazın).

## Sınırlar

- ChatGPT videoyu seyrek karelerle görür; hızlı parmak hareketini kaçırabilir.
- Aynı kelimenin birden fazla TİD varyantı olabilir; fark hata demek değildir.
- Görsel ya da sayısal benzerlik dilsel doğruluğu kanıtlamaz.
- Sunumda "referans videolarla karşılaştırıldı" denir, "doğrulandı" denmez.
