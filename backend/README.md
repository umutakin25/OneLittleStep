# OneLittleStep · Backend

FastAPI + SQLite + Pydantic. Ortak API sözleşmesi v5.1'i (`/api/v1`) uygular: e-postalı giriş, işletme/öğretmen/veli davetleri; canlı modda etkinliği Spark yazar. Model çağrıları tek bir OpenRouter istemcisinden geçer: Glimmer (fotoğraf), Spark (etkinlik üretimi) ve Spark (not analizi) ayrı fonksiyonlardır.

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

- `APP_MODE=mock`: dış ağ çağrısı yapılmaz (mail dahil), test kancaları (dosya adı önekleri, mock not analizi, `X-Test-Fault`, `GET /test/outbox`) açıktır. `SESSION_SECRET` ve `APP_ORIGIN` boşsa geliştirme varsayılanları kullanılır ve logda uyarı çıkar.
- `APP_MODE=live`: `OPENROUTER_API_KEY`, `GLIMMER_MODEL`, `SPARK_MODEL`, `SESSION_SECRET`, `APP_ORIGIN` zorunludur. Biri eksikse sunucu başlamaz ve eksik ayarları adıyla yazar. Test kancaları yok sayılır.
- `MAIL_MODE=console` (varsayılan) ya da `resend`. `resend` için `RESEND_API_KEY` ve `MAIL_FROM` zorunludur. `APP_PUBLIC_URL` davet bağlantılarının köküdür (boşsa `APP_ORIGIN` listesinin ilki). `DEMO_MODE=true` iken `POST /auth/demo` açıktır.
- Eski `TEACHER_CODE`, `PARENT_CODE`, `INVITE_CODE`, `INVITE_CODE_2` ayarları v4'te kullanılmaz (`.env`'de kalmaları zararsızdır).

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

`--no-access-log` kullanın: uvicorn'un erişim logu yolları (ör. `/davet/{token}` bağlantısı tarayıcıdan açıldığında) yazar. Uygulamanın kendi logu yalnız istek kimliği, aşama, yol, durum, süre ve hata sınıfını içerir; fotoğraf, veli notu ve model gövdesi loglanmaz.

Geliştirmede Vite `/api` isteklerini `http://localhost:8000` adresine iletir.

## Derlenmiş arayüzü sunma (tek origin)

```powershell
cd ..\frontend
npm run build
cd ..\backend
$env:FRONTEND_DIST="..\frontend\dist"
python -m uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

`/api` rotaları önce gelir. Diğer GET yolları `FRONTEND_DIST` içinde dosya varsa onu, yoksa `index.html` döner (`/davet/{token}` gibi SPA yolları dahil). Bilinmeyen `/api/...` yolları JSON 404 döner.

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

Veritabanı dosyası silinir ve seed yeniden kurulur. Sunucu her başlangıçta şemayı, seed'i ve eski veritabanı taşımasını idempotent olarak kurar.

Seed (kurgusal, e-postalar `.test`): işletme `c_demo` "Demo Rehabilitasyon Merkezi", yöneticisi `yonetici@demo.test`; öğretmen "Elif Hanım" `elif@demo.test`; öğrenciler `s_demo` ("Deniz") ve `s_demo2` ("Ela", velisi yok); ön tanıması tamamlanmış veli "Ayşe Hanım" `ayse@demo.test`; örnek bir öğretmen notu. Test seed'i: ikinci işletme `c_other` (`diger-yonetici@demo.test`, öğretmen "Ece Hanım" `diger@demo.test`), `s_other`, `pl_other`, `at_other`.

## Giriş ve davetler (v4)

- Giriş: `POST /auth/request-code {email}` (her durumda 202) → maildeki 6 haneli kod → `POST /auth/verify-code {email, code}`. Kod 10 dakika, tek kullanımlık, en fazla 5 yanlış deneme; yeni kod eskisini geçersiz kılar. Hız sınırı: aynı adrese 15 dakikada 3 kod, aynı IP'den 15 dakikada `AUTH_IP_LIMIT` istek (varsayılan 60; etkinlikte herkes aynı WiFi'dan bağlanıyorsa artırın). Mock'ta kod `GET /api/v1/test/outbox` içinde görünür.
- İlk işletme ve yönetici arayüzden oluşturulmaz:

```powershell
python -m app.cli create-center --name "Merkez adı" --admin-email yonetici@ornek.com
```

  Komut yöneticiye davet maili atar ve bağlantıyı ekrana da yazar (7 gün, tek kullanımlık).
- Yönetici öğretmeni (`POST /admin/invites`), öğretmen veliyi (`POST /teacher/students/{id}/invites`) davet eder. Mail gönderilemezse yanıt yine 201'dir ve `link` elden paylaşılabilir; log'a `mail_error` düşer.
- Eski (v3) veritabanı açılınca: öğretmenlere işletme, öğretmen ve velilere kullanıcı kaydı, veli–öğrenci bağı oluşturulur; eski kodla açılmış oturumlar kapanır. Seed dışındaki taşınan hesapların e-postası yoktur; girebilmeleri için yeniden davet edilmeleri gerekir.

## Testler

```powershell
python -m pytest -q
```

- `tests/test_rules.py`: uygunluk, deterministik seçim, "Bilinen durumlar" ve "Uyarlama örneği", Spark plan doğrulaması.
- `tests/test_masking.py`: not maskeleme (büyük/küçük harf, Türkçe İ/ı, ekler: "Deniz'in", "Denizle", "DENİZ'İN").
- `tests/test_api.py`: mock modda bütün uç noktalar, hata gövdeleri, yetki, idempotency, eşzamanlı kayıt, fotoğraf doğrulama.
- `tests/test_generator.py`: v5/v5.1 etkinlik üretimi (sahte Spark): hedef uygunluğu ve sırası, denetleyici (yabancı malzeme, yasak terim, 4 adım, 161 karakter, link, emoji, verbal hedefte `model`, renk), yeniden deneme, iki ret ve 20 sn aşımı → fallback, 15 kalıbın Türkçe çıktısı, öğretmen notu (maskeli, son 3), `based_on_note`, Glimmer rengi, hedef rotasyonu, mock `gen_` öneki.
- `tests/test_auth.py`: v4 kod akışı, hız sınırı, davetler, yetki zinciri, demo girişi, outbox, mail hataları, `create-center`, v3 → v4 taşıma.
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
  api.py         /api/v1 veli ve öğretmen uç noktaları (ön tanıma, analiz, plan, sonuç, panel)
  auth.py        v4 giriş kodu, davetler, yönetici ve öğretmen yönetim uç noktaları
  deps.py        oturum, rol kontrolü, hız sınırı
  mail.py        mail arayüzü: console ve Resend
  db.py          şema, taşıma, seed, test seed'i
  config.py      ayarlar
  catalog.py     content/*.json yükleyici, Türkçe büyük/küçük harf
  profile.py     ön tanıma doğrulama, özet, hedef türetme
  report.py      haftalık rapor (öğretmen ve veli ortak)
  photo.py       fotoğraf çözme, sınırlar, yeniden kodlama, üst veri temizliği
  security.py    hash, belirteç, hız sınırı
  ai/
    client.py    tek OpenRouter istemcisi
    vision.py    Glimmer + sunucu güvenlik kararı + mock önekleri
    rules.py     eski kalıp yolu: uygunluk, deterministik seçim (mock ve canlıdaki son çare)
    generator.py v5 etkinlik üretimi: hedef sırası, Spark, denetleyici, fallback kalıpları, mock gen_
    notes.py     Spark not analizi + mock kuralları
    masking.py   öğrenci adı maskeleme
content/         sürümlü demo katalog (uzman incelemesinden geçmemiştir)
```

## Sözleşmeye göre notlar

- Hız sınırı aşılınca 429 `RATE_LIMITED` ve `Retry-After` döner (sözleşmenin hata tablosunda 429 yok).
- Origin başlığı olmayan yazma istekleri (curl, test istemcileri) kabul edilir; Origin varsa `APP_ORIGIN` listesinde olmalıdır, yoksa 403 `FORBIDDEN`.
- `analysis_id` başka bir oturumdan ya da hazır olmayan bir analizden gelirse 404 `NOT_FOUND`, süresi geçmişse 409 `STALE_ANALYSIS`.
- `GET /parent/onboarding` içindeki `answers`, `Profile.answers` ile aynı biçimdedir: `{question_id: value}` (tamamlanmadıysa `{}`).
- `week_report.by_goal` yalnız bu hafta denemesi olan hedefleri katalog (`goals.v2.json`) sırasıyla içerir (v5). `last_activity_at` öğrencinin en son deneme zamanıdır (yoksa `null`).
- Ön tanıma veli başınadır. Öğretmen panelindeki `Student.profile`, o öğrencinin en son tamamlanan profilidir.
- Plan `materials` alanı adımlarda kullanılan malzemelerdir (fazla seçilen malzemeler yok sayılır).
- Glimmer (v3.1, yarı açık tanıma): model en fazla 8 nesneyi `{name, phrase, phrase_acc, size, graspable, kind, hazard_ids, catalog_id}` olarak bildirir; karar `app/ai/vision.py::decide_analysis` içindeki 6 adımlık sunucu kuralıyla verilir. Katalogda olmayan nesneler için `d_` ile başlayan dinamik malzemeler oluşur; analiz kaydında (`analyses.dynamic_materials`) 15 dakika tutulur, planlar malzeme adlarının kopyasını (`plans.materials`) saklar. Şüpheli `phrase_acc` yerine adımlarda "{phrase} nesnesini" kullanılır. v5.1: her nesnede `color` (11 renk ya da null); adayın rengi analiz kaydında (`analyses.candidate_colors`) tutulur ve `Material.color` olarak döner. L-3b: "kalem kutusu" ve "kalemlik" anahtar kelime ağından muaftır, tek başına kalem `h_sharp` kalır.
- `excluded` etiketinde nesne adı yalnız ad doğrulamasından geçerse gösterilir; geçmezse tehlike etiketi ya da "Küçük nesne" / "Boyutu belirsiz nesne" yazılır.
- Eski veritabanlarına yeni sütunlar ve v4 tabloları başlangıçta otomatik eklenir (`app/db.py::migrate`, `migrate_data`).
- E-postası başka bir hesapta kullanılan adrese davet 409 `EMAIL_IN_USE` döner. İstisna: hiçbir öğrenciye aktif bağı kalmamış (öğretmenin çıkardığı) velinin adresine veli daveti 201 döner; kabulde aynı hesap yeni öğrenciye bağlanır, adı güncellenir. Ön tanıma velinin o anki öğrencisine aittir: başka bir çocuğa bağlanan veli ön tanımayı yeniden doldurur.

## Etkinlik üretimi (v5 / v5.1)

- **Yalnız `APP_MODE=live`.** Mock yol ve "Bilinen durumlar" değişmez (eski 2 hedef, 5 kalıp); mock'ta v5 için `gen_` fotoğraf öneki vardır (`safe_` adayları, sabit "İçine, dışına" etkinliği; "Başka yöntem dene" → "Benim yaptığımı yap").
- İçerik: `content/goals.v2.json` (10 hedef; `pair_ok` alanı "bir `pair` ya da 2 malzeme" koşulunu taşır), `content/safety_terms.v1.json` (yasak terimler; `*` ile biten kök, diğerleri tam kelime), `content/fallback_templates.v1.json` (15 kalıp). `methods.v1.json` kalıplarında `approach`, `approach_labels` ve `G_TEACHER_NOTE` var.
- Akış (`app/ai/generator.py`): uygun hedefler sıralanır (bu haftaki deneme az → `suggested` → katalog) → Spark (`stage=spark_generate`, 16 sn — v5.2, canlı ölçümden; `temperature` 0.7) hedefi seçip etkinliği yazar → `validate_generated` → ret olursa ve en az 6 sn kaldıysa bir kez daha (mesaja `Previous answer was rejected: <kod>. Fix it.`) → toplam 22 sn → fallback kalıbı → o da tutmazsa eski kalıp yolu. Ret ve fallback sebepleri log'a yalnız kod olarak yazılır (`gen_reject=banned_term`, `gen_fallback=model_timeout`).
- Spark'a son 3 öğretmen notu (tarih sınırı yok, yeniden eskiye, `days_ago`) gider; çocuk adı `[çocuk]`, velinin adı `[veli]` ile maskelenir (veli adı maskelemesi sözleşmede yok, güvenli taraf: seed notu "Merhaba Ayşe Hanım" ile başlıyor). Fotoğraf, ham veli notu ve kimlikler gitmez.
- Plan: `title`, `approach`, `based_on_note` alanları (`plans` tablosuna eklendi). Spark etkinliğinde `method_id` = `gen_{approach}`, `method_version` = 0; fallback kalıbında `tpl_…`. "Başka yöntem dene"de `gen_X` için hedef, bu öğrencinin o yöntemle kurulan son planından alınır; bulunamazsa 422.
- Ana sayfadaki `goals` listesi yalnız ön tanımaya bağlı iki hedefi gösterir (bilgi amaçlı); 10 hedef rapor ve panelde katalog başlıklarıyla görünür.
