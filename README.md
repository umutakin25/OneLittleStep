# One Little Step

**Seanslar arasında evde, bir küçük adım daha.**

One Little Step, özel eğitim alan çocukların velilerine evdeki sıradan eşyalarla yapılabilecek kısa, güvenli ve kişiye özel etkinlikler önerir; sonuçları öğretmene haftalık rapor olarak taşır. Teşhis koymaz, tedavi iddiası taşımaz.

Meta × YTÜ Startup House hackathonu projesi.

**Canlı:** https://app.onelittlestep.app

---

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

- Backend birim testleri: 340+ (`cd backend; pytest -q`)
- Frontend: 95 (`cd frontend; npm test`)
- QA kabul testleri: 240+ (`cd qa; pytest -q`)

## Ekip

Umut Akın · Eyüphan Bayraktar · Taha Seymen · Hasan

## Not

Etkinlikler oyun içindir; teşhis ya da değerlendirme değildir. Malzemelerin çocuk için uygun olduğunu veli onaylar ve etkinlik boyunca çocuğun yanında olur.
