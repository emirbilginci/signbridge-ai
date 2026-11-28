# SIGNBRIDGE AI

Türk İşaret Dili (TİD) işaretlerini kameradan tanıyıp Türkçe cümleye çeviren,
altyazı ve sesle veren bir prototip. IZUVERSE Hackathon 2026 kapsamında
geliştirilmektedir. Kullanım senaryosu: afet ve kriz anında erişilebilir iletişim.

> **Durum:** Geliştirme aşamasında. Veri hazırlama, şablon tabanlı tanıyıcı ve
> sunucu çalışıyor. Tanıyıcı şu an tek kişinin kayıtlarıyla kurulu; başka
> kişilerdeki başarısı ölçülmedi. Arayüz geliştiriliyor.

## Kapsam

Sistem sınırlı sayıda izole işareti ve bunlardan kurulan, TİD bilen bir ekip
üyesinin doğruladığı cümleleri hedefler. Serbest ve sürekli TİD çevirisi
yapmaz; bu, uzun vadeli hedeftir.

## Klasör yapısı

| Klasör | İçerik |
|---|---|
| `ml/` | Landmark çıkarımı, veri çoğaltma, model eğitimi ve ölçüm |
| `backend/` | FastAPI sunucusu, cümle katmanı, geri bildirim kayıtları |
| `tests/` | Backend testleri |
| `annotations/` | K1–K2 karşılaştırma kayıtları |
| `frontend/` | Kamera arayüzü, altyazı, sesli okuma |
| `data/` | Videolar ve landmark dosyaları (depoya gönderilmez) |
| `docs/` | Sunum ve belgeler |

## Kurulum

```bash
conda create -n signbridge python=3.11
conda activate signbridge
pip install -r requirements.txt
bash scripts/download_models.sh
```

Windows'ta son satır yerine: `.\scripts\download_models.ps1`

## Sunucuyu çalıştırma

Proje kök klasöründe:

```bash
uvicorn backend.main:app --port 8000
```

Kontrol için tarayıcıda `http://localhost:8000/health` adresini açın.
`models/sign_templates.npz` varsa sunucu gerçek tanıyıcıyı kullanır
(`"stub": false`). Dosya yoksa sahte tahmin moduna geçer (`"stub": true`):
eller kalkıp indiğinde bir işaret algılar ama hangisi olduğunu bilmez, örnek
cümlelerin işaretlerini sırayla gönderir. Şablon dosyası depoda yoktur;
`python ml/train.py` ile, kayıtların bulunduğu bilgisayarda üretilir.

Sunucu, kullanıcının her işaretten sonra ellerini kısa süre indirdiğini
varsayar. Eller yaklaşık 1,2 saniye aşağıda kalınca cümle tamamlanır. Beş saniyeden
uzun süren hareketler işaret sayılmaz.

## Testler

```bash
pytest -q
```

Testler kamera gerektirmez.

## Veri hazırlama

1. Videoları şu adlarla yerleştirin:
   - `data/raw/takim/ISARET_kisi.mp4` (örnek: `YARDIM_ayse.mp4`)
   - `data/raw/sozluk/ISARET.mp4`
   - `data/raw/takim/BOS_kisi.mp4` ("işaret yok" kaydı)
2. Her videoda aynı işaret art arda tekrarlanır; tekrarlar arasında eller
   yaklaşık bir saniye aşağıda durur.
3. Landmark çıkarımını çalıştırın:

```bash
python ml/extract_landmarks.py
```

Araç her video için kaç tekrar bulduğunu yazar ve her tekrarı
`data/landmarks/<ISARET>/<kisi>_<no>.npz` olarak kaydeder.

Telefonla dik çekilen videolar otomatik olarak düzeltilir. Kayıt sonunda
kişinin kameraya yaklaştığı parça tekrar sayılmaz.

## Web kamerasından kayıt

Sunucu çalışırken tarayıcıda `http://localhost:8000/kayit` adresini açın.
Kişi adını yazın, işareti seçin, **Kaydı başlat**'a basın ve işareti 5–8 kez
yapın; her tekrardan sonra kolunuzu indirin. Her tekrar otomatik ayrılır ve
`data/landmarks/` altına kaydedilir. Görüntü saklanmaz, yalnızca iskelet
noktaları yazılır.

Kayıtlar demoda kullanılacak kamera, ışık ve mesafeyle alınmalıdır. "İşaret
yok" seçeneğiyle saç düzeltme, yüze dokunma gibi rastgele hareketler de
kaydedilebilir; tanıyıcı bunlara benzeyen hareketleri işaret saymaz.

Kayıttan sonra sayfadaki **Tanıyıcıyı güncelle** düğmesi `ml/train.py` ile
aynı işi yapar ve ölçüm özetini gösterir.

## Tanıyıcıyı kurma ve ölçme

```bash
python ml/train.py
```

Kaydedilmiş tekrarlardan `models/sign_templates.npz` dosyasını üretir ve
"tekrar dışarıda" ölçümünü yazar. Yöntem en yakın şablondur: yeni işaret,
kendisine en çok benzeyen kayıtlı tekrarın etiketini alır. Güven değeri
düşükse işaret ekrana gönderilmez.

```bash
python ml/evaluate.py
```

Hangi işaretlerin birbirine karıştığını gösterir. En az iki kişinin kaydı
varsa "kişi dışarıda" ölçümünü de yapar; başka kişilerdeki başarıyı gösteren
tek ölçüm budur.

## Referans videolarla karşılaştırma (K2)

Takım kayıtları (K1), internetten alınan referans videolarla (K2) iki yoldan
karşılaştırılır: iskelet hareketlerinin sayısal benzerliği
(`python ml/compare_k2.py`) ve görsel inceleme. Düzen ve sınırlar
`docs/k2-karsilastirma.md` içinde. K2 videoları eğitimde kullanılmaz ve bu
depoda yer almaz. Bu karşılaştırma uzman doğrulaması değildir.

### Mevcut ölçüm (28 Kasım 2026)

20 işaret (11 harf, 9 kelime), 1 kişi, 123 tekrar.

| Ölçüm | Sonuç |
|---|---|
| Tekrar dışarıda, aynı kişi | 121/123 doğru |
| Videolar canlı akış gibi oynatıldığında, hiç görülmemiş 40 tekrar | 40/40 doğru; 32'si güven eşiğini geçti, yanlış gösterilen yok |
| Başka kişi | ölçülmedi |
| Web kamerasıyla gerçek kullanım | ölçülmedi |

Bu sayılar aynı kişinin, aynı oturumda, aynı ışıkta çektiği videolardan
gelir; gerçek kullanımdaki başarıyı göstermez.

## Veri kaynakları

- **Takım kayıtları:** Ekip üyelerinin kendi çektiği videolar.
- **Güncel Türk İşaret Dili Sözlüğü:** İşaretlerin doğrulanması için referans
  olarak kullanılır. Sözlük videoları bu depoda yer almaz.
  Makaroğlu, B., & Dikyuva, H. (Ed.). (2017). *Güncel Türk İşaret Dili Sözlüğü*.
  Ankara: Aile ve Sosyal Hizmetler Bakanlığı. https://tidsozluk.aile.gov.tr

## Güvenlik

API anahtarları yalnızca `.env` dosyasında tutulur; `.env` depoya gönderilmez.
