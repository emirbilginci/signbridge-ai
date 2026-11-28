# SIGNBRIDGE AI

Türk İşaret Dili (TİD) işaretlerini kameradan tanıyıp Türkçe cümleye çeviren,
altyazı ve sesle veren bir prototip. IZUVERSE Hackathon 2026 kapsamında
geliştirilmektedir. Kullanım senaryosu: afet ve kriz anında erişilebilir iletişim.

> **Durum:** Geliştirme aşamasında. Veri hazırlama aracı ve sunucu iskeleti
> çalışıyor. Tanıma modeli henüz eğitilmedi: sunucu şu an **sahte tahmin**
> üretir (mesajlarda `"stub": true`). Arayüz geliştiriliyor.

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
`"stub": true` görüyorsanız sunucu sahte tahmin modundadır: eller kalkıp
indiğinde gerçekten bir işaret algılar, ama hangi işaret olduğunu bilmez ve
örnek cümlelerin işaretlerini sırayla gönderir. Model eğitilince bu kısım
gerçek tahminle değişecek.

Sunucu, kullanıcının her işaretten sonra ellerini kısa süre indirdiğini
varsayar. Eller yaklaşık 2 saniye aşağıda kalınca cümle tamamlanır.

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

## Veri kaynakları

- **Takım kayıtları:** Ekip üyelerinin kendi çektiği videolar.
- **Güncel Türk İşaret Dili Sözlüğü:** İşaretlerin doğrulanması için referans
  olarak kullanılır. Sözlük videoları bu depoda yer almaz.
  Makaroğlu, B., & Dikyuva, H. (Ed.). (2017). *Güncel Türk İşaret Dili Sözlüğü*.
  Ankara: Aile ve Sosyal Hizmetler Bakanlığı. https://tidsozluk.aile.gov.tr

## Güvenlik

API anahtarları yalnızca `.env` dosyasında tutulur; `.env` depoya gönderilmez.
