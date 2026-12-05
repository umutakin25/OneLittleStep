# One Little Step

**Seanslar arasında evde, bir küçük adım daha.**

One Little Step, özel eğitim alan çocukların velilerine evdeki sıradan eşyalarla yapılabilecek kısa, güvenli ve kişiye özel etkinlikler önerir; sonuçları öğretmene haftalık rapor olarak taşır. Teşhis koymaz, tedavi iddiası taşımaz.

Meta × YTÜ Startup House hackathonu projesi.

**Canlı:** https://app.onelittlestep.app

---

## Neden?

Türkiye'de 3.315 özel eğitim ve rehabilitasyon merkezinde yaklaşık 550 bin çocuk destek eğitimi alıyor. Devletin karşıladığı eğitim ayda 8 saat bireysel ve 4 saat grup dersi. Ayın geri kalanında çocuk evde; veli merkezde çalışılan beceriyi evde nasıl sürdüreceğini çoğu zaman bilmiyor.

One Little Step bu boşluğu dolduruyor: öğretmenin notunu, evde ne varsa onunla yapılacak günlük bir etkinliğe çeviriyor. Aile hiçbir şey satın almıyor.


## Nasıl çalışır?

1. **Veli evdeki malzemelerin fotoğrafını çeker.** Muse Glimmer fotoğraftaki nesneleri adıyla, boyutuyla ve rengiyle tanır. Sabit bir listeyle sınırlı değildir.
2. **Sunucu güvenliği denetler.** Pil, mıknatıs, bozuk para gibi nesneler fotoğrafı reddettirir; kablo, cam, kesici, elektrikli cihaz gibi nesneler etkinlikten çıkarılır. Bu kararı model değil sunucu kuralları verir.
3. **Muse Spark etkinliği yazar.** Çocuğun ön tanımasına, bu haftaki denemelere ve **öğretmenin son notlarına** bakarak (ör. "renk ayırt etme üzerine çalışın") o malzemelere özel yeni bir etkinlik üretir. Etkinlik kalıptan seçilmez.
4. **Sunucu etkinliği denetler.** Yalnız onaylanan malzemeler, 1–3 adım, yasak eylem yok (ağza alma, fırlatma, su, ısı, kesme…), teşhis dili yok, masada olmayan renk yok. Geçmezse bir kez daha üretilir, yine geçmezse 15 güvenli kalıptan biri kullanılır.
5. **Veli sonucu girer:** üç düğmeden biriyle ya da kendi cümleleriyle (yazarak veya sesle). Serbest not Spark ile özetlenir.
6. **Öğretmen haftalık raporu görür**, veliye not yazar; sistem bir sonraki etkinliği buna göre uyarlar.

## Roller ve giriş

Şifre yoktur; herkes e-postasına gelen tek kullanımlık 6 haneli kodla girer.

| Rol | Ne yapar | Sayfa |
|---|---|---|
| Merkez yöneticisi | Öğretmenleri e-postayla davet eder, erişimi kapatır | `/yonetim` |
| Öğretmen | Öğrenci ekler, veliyi davet eder, haftalık raporu görür, not yazar | `/ogretmen` |
| Veli | Fotoğraf → etkinlik → sonuç | `/ebeveyn` |

Davetler kişiye özel, tek kullanımlık ve 7 gün geçerlidir. Demo sunucusunda giriş ekranının altında hazır **demo hesapları** vardır (kurgusal veri).

## Mimari

```
Telefon (PWA, React + Vite + TypeScript)
        │ HTTPS
Cloudflare Tunnel → app.onelittlestep.app
        │
FastAPI + SQLite ── kimlik, yetki, güvenlik kuralları, rapor
        │
OpenRouter ── Muse Glimmer (görsel tanıma) · Muse Spark (etkinlik ve not analizi)
        │
Resend ── giriş kodu ve davet e-postaları
```

- Fotoğraflar saklanmaz. Modellere çocuğun adı gitmez; öğretmen ve veli notlarındaki adlar maskelenir.
- Model çağrılarının süre bütçesi vardır (Glimmer 20 sn, Spark üretim 16 sn); aşılırsa güvenli yedek yola düşülür.

## Klasörler

| Klasör | İçerik |
|---|---|
| `frontend/` | PWA arayüzü, mock API istemcisi |
| `backend/` | FastAPI uygulaması, güvenlik kuralları, katalog (`backend/content/`) |
| `qa/` | Bağımsız kabul testleri (API + Playwright), canlı prova sonuçları (`qa/RESULTS.md`) |
| `docs/` | Ortak API sözleşmesi ve rol görev dosyaları |

## Yerelde çalıştırma

Ayrıntılar her klasörün README dosyasında. Kısaca:

```powershell
# Backend (mock mod, dış ağ çağrısı yok)
cd backend
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:get_app --factory --port 8000

# Frontend (mock API ile)
cd frontend
npm ci
npm run dev
```

Canlı mod için `backend/.env` içinde `APP_MODE=live`, OpenRouter ve Resend anahtarları gerekir. Anahtarlar repoya girmez.

## Testler

- Backend birim testleri: 350 (`cd backend; pytest -q`)
- Frontend: 100 (`cd frontend; npm test`)
- QA kabul testleri: 200+ API testi ve Playwright uçtan uca testleri (`cd qa; pytest -q`); canlı prova sonuçları `qa/RESULTS.md`

## İş modeli

Müşteri merkez, kullanıcı öğretmen ve veli.

| | Öğrenci başına aylık |
|---|---|
| Bizim maliyetimiz (günde 30–40 dk kullanım, ~330 etkinlik) | ~225 TL |
| Merkeze fiyat | 449 TL |
| Merkezin veliye fiyatı | 899 TL (merkeze %100 kazanç) |

Bir ay boyunca her gün evde çalışma, tek bir özel eğitim seansından ucuz. Hedef: 12. ayda 50 merkez ve 3.000 öğrenci.

## Yol haritası

**Demodan sonra (1–3 ay):** İstanbul'da 3 merkezle ücretsiz pilot · sistemi bulut sunucuya taşıma ve demo modunu kapatma · KVKK açık rıza ve aydınlatma metinleri · paketli yiyecek filtresi ve gerçek cihaz testleri.

**Sonra:** veli ve öğretmen için ilerleme ekranı · öğretmenin BEP hedeflerinden haftalık ev planı (BEP asistanı) · devlet okullarındaki özel eğitim sınıfları · velinin izniyle anonim araştırma verisi.

## Ekip

| | Rol |
|---|---|
| Umut Akın | Koordinasyon ve ürün |
| Eyüphan Bayraktar | Backend ve yapay zekâ |
| Taha Seymen | Frontend ve mobil arayüz |
| Hasan Çelik | Test ve kalite |

## Not

Etkinlikler oyun içindir; teşhis ya da değerlendirme değildir. Malzemelerin çocuk için uygun olduğunu veli onaylar ve etkinlik boyunca çocuğun yanında olur.
