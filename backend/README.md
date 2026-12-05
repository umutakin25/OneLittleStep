# OneLittleStep · Backend

FastAPI + SQLite + Pydantic. Ortak API sözleşmesi v3'ü (`/api/v1`) uygular. Model çağrıları tek bir OpenRouter istemcisinden geçer: Glimmer (fotoğraf), Spark (plan) ve Spark (not analizi) ayrı fonksiyonlardır.

Komutlar Windows PowerShell içindir. Hepsi `backend/` dizininde çalıştırılır.

## Kurulum

Python 3.12 gerekir.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

`requirements.txt` doğrudan bağımlılıkları sabitler, `requirements.lock.txt` ise ortamın tam dökümüdür.

## Ayarlar

Ayarlar `backend/.env` dosyasından ya da ortam değişkenlerinden okunur (ortam değişkeni önceliklidir). Bütün liste ve açıklamalar `.env.example` içinde.

- `APP_MODE=mock`: dış ağ çağrısı yapılmaz, test kancaları (dosya adı önekleri, mock not analizi, `X-Test-Fault`) açıktır. Kod ayarları boşsa geliştirme varsayılanları kullanılır ve logda uyarı çıkar.
- `APP_MODE=live`: `OPENROUTER_API_KEY`, `GLIMMER_MODEL`, `SPARK_MODEL`, `TEACHER_CODE`, `PARENT_CODE`, `INVITE_CODE`, `INVITE_CODE_2` (`INVITE_CODE` ile aynı olamaz), `SESSION_SECRET`, `APP_ORIGIN` zorunludur. Biri eksikse sunucu başlamaz ve eksik ayarları adıyla yazar. Test kancaları yok sayılır.

## Sunucuyu başlatma

Mock mod (varsayılan):

```powershell
$env:APP_MODE="mock"
python -m uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Live mod:

```powershell
$env:APP_MODE="live"
$env:OPENROUTER_API_KEY="sk-or-..."
python -m uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

`--no-access-log` kullanın: uvicorn'un erişim logu sorgu dizesini (ör. `/kayit?davet=…`) yazar. Uygulamanın kendi logu yalnız istek kimliği, aşama, yol, durum, süre ve hata sınıfını içerir; fotoğraf, veli notu ve model gövdesi loglanmaz.

Geliştirmede Vite `/api` isteklerini `http://localhost:8000` adresine iletir.

## Derlenmiş arayüzü sunma (tek origin)

```powershell
cd ..\frontend
npm run build
cd ..\backend
$env:FRONTEND_DIST="..\frontend\dist"
python -m uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

`/api` rotaları önce gelir. Diğer GET yolları `FRONTEND_DIST` içinde dosya varsa onu, yoksa `index.html` döner (`/kayit?davet=…` gibi SPA yolları dahil). Bilinmeyen `/api/...` yolları JSON 404 döner.

## Tünel (Cloudflare Quick Tunnel)

```powershell
cloudflared tunnel --url http://localhost:8000
```

Çıkan `https://….trycloudflare.com` adresini `APP_ORIGIN` listesine ekleyin, `COOKIE_SECURE=true` yapın ve backend'i yeniden başlatın:

```powershell
$env:APP_ORIGIN="https://ornek.trycloudflare.com,http://localhost:8000"
$env:COOKIE_SECURE="true"
```

Doğrulama kaydı (2026-12-05, **mock**): derlenmiş arayüz `FRONTEND_DIST` ile sunuldu, Quick Tunnel HTTPS adresinden `/`, `/kayit?davet=…`, `/ogretmen`, `manifest.webmanifest` ve `sw.js` açıldı. Kayıt, `Secure` çerez, ön tanıma, fotoğraf, plan, alternatif yöntem, not ile sonuç, idempotent tekrar, yedek kodla giriş, öğretmen paneli ve notu ile yabancı Origin reddi tünel üzerinden geçti. Gerçek telefonda PWA kurulumu **doğrulanmadı**.

## Seed sıfırlama

```powershell
python -m app.cli reset-db
```

Veritabanı dosyası silinir ve seed yeniden kurulur. Sunucu her başlangıçta şemayı ve seed'i idempotent olarak kurar; `INVITE_CODE`, `INVITE_CODE_2` ve `PARENT_CODE` değerleri ortamdan eşitlenir.

Seed (kurgusal): öğretmen "Elif Hanım" (Demo Rehabilitasyon Merkezi), öğrenci `s_demo` ("Deniz"), ön tanıması tamamlanmış demo veli "Ayşe Hanım" (`PARENT_CODE`), örnek bir öğretmen notu. Test seed'i: `s_other`, `pl_other`, `at_other` hiçbir koddan erişilemeyen ayrı bir ilişkidedir.

## Testler

```powershell
python -m pytest -q
```

- `tests/test_rules.py`: uygunluk, deterministik seçim, "Bilinen durumlar" ve "Uyarlama örneği", Spark plan doğrulaması.
- `tests/test_masking.py`: not maskeleme (büyük/küçük harf, Türkçe İ/ı, ekler: "Deniz'in", "Denizle", "DENİZ'İN").
- `tests/test_api.py`: mock modda bütün uç noktalar, hata gövdeleri, yetki, idempotency, eşzamanlı kayıt, fotoğraf doğrulama.
- `tests/test_vision.py`: v3.1 Glimmer kuralları (6 adım), ad doğrulaması, `phrase_acc` yedeği, `open_` mock öneki.
- `tests/test_live_paths.py`: canlı mod mantığı sahte bir OpenRouter istemcisiyle (dış ağ yok).

## Canlı model doğrulama

```powershell
$env:OPENROUTER_API_KEY="sk-or-..."
python -m app.cli probe-models
```

Kurgusal bir görselle bir Glimmer çağrısı ve bir Spark metin çağrısı yapar, süreleri ve doğrulama sonucunu yazar. Glimmer çağrısı toplam 20, Spark çağrısı toplam 12 saniyelik bütçeyle, otomatik retry olmadan ve `reasoning: {effort: "low"}` ile gider (`REASONING_EFFORT` ile değiştirilebilir).

## Yapı

```
app/
  main.py        uygulama, Origin kontrolü, loglama, SPA sunumu
  api.py         /api/v1 uç noktaları, oturum, kayıt
  db.py          şema, seed, test seed'i
  config.py      ayarlar
  catalog.py     content/*.json yükleyici, Türkçe büyük/küçük harf
  profile.py     ön tanıma doğrulama, özet, hedef türetme
  report.py      haftalık rapor (öğretmen ve veli ortak)
  photo.py       fotoğraf çözme, sınırlar, yeniden kodlama, üst veri temizliği
  security.py    hash, belirteç, hız sınırı
  ai/
    client.py    tek OpenRouter istemcisi
    vision.py    Glimmer + sunucu güvenlik kararı + mock önekleri
    rules.py     uygunluk, deterministik seçim, Spark çıktı doğrulaması
    planner.py   Spark plan
    notes.py     Spark not analizi + mock kuralları
    masking.py   öğrenci adı maskeleme
content/         sürümlü demo katalog (uzman incelemesinden geçmemiştir)
```

## Sözleşmeye göre notlar

- Hız sınırı aşılınca 429 `RATE_LIMITED` ve `Retry-After` döner (sözleşmenin hata tablosunda 429 yok).
- Origin başlığı olmayan yazma istekleri (curl, test istemcileri) kabul edilir; Origin varsa `APP_ORIGIN` listesinde olmalıdır, yoksa 403 `FORBIDDEN`.
- `analysis_id` başka bir oturumdan ya da hazır olmayan bir analizden gelirse 404 `NOT_FOUND`, süresi geçmişse 409 `STALE_ANALYSIS`.
- `GET /parent/onboarding` içindeki `answers`, `Profile.answers` ile aynı biçimdedir: `{question_id: value}` (tamamlanmadıysa `{}`).
- `week_report.by_goal` katalogdaki bütün hedefleri (sıfır olsa da) katalog sırasıyla içerir. `last_activity_at` öğrencinin en son deneme zamanıdır (yoksa `null`).
- Ön tanıma veli başınadır. Öğretmen panelindeki `Student.profile`, o öğrencinin en son tamamlanan profilidir.
- Plan `materials` alanı adımlarda kullanılan malzemelerdir (fazla seçilen malzemeler yok sayılır).
- Glimmer (v3.1, yarı açık tanıma): model en fazla 8 nesneyi `{name, phrase, phrase_acc, size, graspable, kind, hazard_ids, catalog_id}` olarak bildirir; karar `app/ai/vision.py::decide_analysis` içindeki 6 adımlık sunucu kuralıyla verilir. Katalogda olmayan nesneler için `d_` ile başlayan dinamik malzemeler oluşur; analiz kaydında (`analyses.dynamic_materials`) 15 dakika tutulur, planlar malzeme adlarının kopyasını (`plans.materials`) saklar. Şüpheli `phrase_acc` yerine adımlarda "{phrase} nesnesini" kullanılır.
- `excluded` etiketinde nesne adı yalnız ad doğrulamasından geçerse gösterilir; geçmezse tehlike etiketi ya da "Küçük nesne" / "Boyutu belirsiz nesne" yazılır.
- Eski veritabanlarına yeni sütunlar başlangıçta otomatik eklenir (`app/db.py::migrate`).
