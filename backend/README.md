# OneLittleStep · Backend

FastAPI + SQLite + Pydantic. Ortak API sözleşmesi v5.3'ü (`/api/v1`) uygular: e-postalı giriş, işletme/öğretmen/veli davetleri; canlı modda etkinliği Spark yazar. Model çağrıları tek bir OpenRouter istemcisinden geçer: Glimmer (fotoğraf), Spark (etkinlik üretimi) ve Spark (not analizi) ayrı fonksiyonlardır.

Canlı adres: **https://app.onelittlestep.app** (Cloudflare Tunnel servisi → bu makinedeki `127.0.0.1:8000`; arayüz ve API aynı origin'den).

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

Ayarlar `backend/.env` dosyasından ya da ortam değişkenlerinden okunur (ortam değişkeni önceliklidir). Bütün liste ve açıklamalar `.env.example` içinde. `.env` repoya girmez; anahtarları yalnız bu dosyaya yazın.

| Ayar | Anlamı |
|---|---|
| `APP_MODE` | `mock` (varsayılan): dış ağ çağrısı yok (mail dahil), test kancaları (dosya adı önekleri, mock not analizi, `X-Test-Fault`, `GET /test/outbox`) açık. `live`: Glimmer ve Spark gerçek çağrılır, test kancaları yok sayılır. |
| `OPENROUTER_API_KEY` ya da `GLIMMER_API_KEY` + `SPARK_API_KEY` | Canlıda zorunlu. Ayrı anahtar verilirse ortak anahtarın yerine geçer. |
| `GLIMMER_MODEL`, `SPARK_MODEL` | Canlıda zorunlu model adları. |
| `SESSION_SECRET` | Canlıda zorunlu. Mock'ta boşsa geliştirme varsayılanı kullanılır, logda uyarı çıkar. |
| `APP_ORIGIN` | İzinli Origin listesi (virgülle). Canlı: `https://app.onelittlestep.app,http://localhost:8000`. |
| `COOKIE_SECURE` | HTTPS'te `true`. |
| `FRONTEND_DIST` | Derlenmiş arayüz klasörü (canlı: `../frontend/dist`). |
| `MAIL_MODE` | `console` (varsayılan, mail logda) ya da `resend`. |
| `RESEND_API_KEY`, `MAIL_FROM` | `MAIL_MODE=resend` için zorunlu. Gönderen: `OneLittleStep <giris@mail.onelittlestep.app>`. |
| `APP_PUBLIC_URL` | Davet bağlantılarının kökü (canlı: `https://app.onelittlestep.app`; boşsa `APP_ORIGIN` listesinin ilki). |
| `DEMO_MODE` | `true` iken `POST /auth/demo` (sahne yedeği girişi) açık. |
| `KVKK_ENFORCE` | `1` iken KVKK onayı olmayan kullanıcıya veli fotoğraf/analiz, plan ve deneme uçlarında, öğretmen not ucunda 403 `consent_required`. Varsayılan `0` (kapalı, davranış değişmez). |
| `AUTH_IP_LIMIT` | Aynı IP'den 15 dakikada giriş isteği sınırı (varsayılan 60; herkes aynı WiFi'daysa artırın). |
| `REASONING_EFFORT` | Model çağrılarındaki `reasoning.effort` (varsayılan `low`). |
| `SQLITE_PATH` | Veritabanı dosyası (varsayılan `data/onelittlestep.sqlite3`). |

Canlıda zorunlu ayarlardan biri eksikse sunucu başlamaz ve eksikleri adıyla yazar.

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

## Canlı yayın (app.onelittlestep.app)

- Backend bu makinede `127.0.0.1:8000`'de `.env` ile (`APP_MODE=live`, `FRONTEND_DIST=../frontend/dist`) çalışır; komut yukarıdaki gibidir (`--no-access-log`).
- Dış adres, Windows servisi olarak kurulu **Cloudflare named tunnel** (`cloudflared`, otomatik başlar) ile `app.onelittlestep.app` → `http://localhost:8000` yönlenir. Servis bir kez yönetici olarak `cloudflared.exe service install <tünel belirteci>` ile kurulur; belirteç Cloudflare panelindedir, repoya girmez. Durum: `Get-Service cloudflared`.
- Güncelleme sırası: veritabanını yedekle (`data/onelittlestep.sqlite3.bakN`) → `git fetch origin; git merge origin/main` → arayüz değiştiyse `cd ..\frontend; npm ci; npm run build; cd ..\backend` → testler → uvicorn'u yeniden başlat → `https://app.onelittlestep.app/api/v1/health`. Geri dönüş: yedeği geri koy, önceki main commit'ine dön, yeniden başlat. Tünele ve `.env`'e dokunulmaz.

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

  Komut yöneticiye davet maili atar ve bağlantıyı ekrana da yazar (7 gün, tek kullanımlık). Canlıda `.env` okunur; mail `MAIL_MODE`'a göre gider.
- Yönetici öğretmeni (`POST /admin/invites`), öğretmen veliyi (`POST /teacher/students/{id}/invites`) davet eder. Mail gönderilemezse yanıt yine 201'dir ve `link` elden paylaşılabilir; log'a `mail_error` düşer.
- Eski (v3) veritabanı açılınca: öğretmenlere işletme, öğretmen ve velilere kullanıcı kaydı, veli–öğrenci bağı oluşturulur; eski kodla açılmış oturumlar kapanır. Seed dışındaki taşınan hesapların e-postası yoktur; girebilmeleri için yeniden davet edilmeleri gerekir.

## KVKK onayı

Metinler `content/kvkk.v1.json` içinde (sürüm, iletişim, aydınlatma metni, onay kutusu, veli açık rıza, personel taahhüdü, fotoğraf uyarısı).

- `GET /kvkk`: oturumsuz; dosya içeriği olduğu gibi.
- `GET /consent`: `{required, version, role}`; kullanıcının güncel sürüm için onayı yoksa `required: true`.
- `POST /consent {version, aydinlatma, acik_riza, taahhut}`: `aydinlatma` herkes için, `acik_riza` veli için, `taahhut` öğretmen ve yönetici için `true` olmalı (yoksa 422 `VALIDATION_ERROR`); sürüm güncel değilse 409 `CONSENT_VERSION_MISMATCH`. Başarılıysa `consents` tablosuna yeni satır eklenir (güncelleme ve silme yok), yanıt `{required: false}`.
- `KVKK_ENFORCE=1` iken onaysız kullanıcıya `POST /parent/analyses`, `POST /parent/plans`, `GET`/`POST /parent/attempts` ve `POST /teacher/notes` 403 `consent_required` döner. Giriş uçları, `/kvkk` ve `/consent` her zaman serbesttir.

## Testler

```powershell
python -m pytest -q
```

Dış ağ kullanılmaz; canlı mod sahte bir OpenRouter istemcisiyle sınanır.

- `tests/test_rules.py`: eski kalıp yolu (mock): uygunluk, deterministik seçim, "Bilinen durumlar" ve "Uyarlama örneği".
- `tests/test_masking.py`: not maskeleme (büyük/küçük harf, Türkçe İ/ı, ekler: "Deniz'in", "Denizle", "DENİZ'İN").
- `tests/test_api.py`: mock modda bütün uç noktalar, hata gövdeleri, yetki, idempotency, eşzamanlı kayıt, fotoğraf doğrulama.
- `tests/test_generator.py`: v5–v5.3 etkinlik üretimi: hedef uygunluğu ve sırası, eşleştirme (pair ya da aynı adlı 2 malzeme), boyut ("kaptan küçük"), sunucunun yaklaşım seçimi ve dönüşümü, denetleyici (yabancı malzeme, yasak terim, 4 adım, 161 karakter, link, emoji, verbal hedefte `model`, renk, `approach_mismatch`), yeniden deneme ve 16/22/6 sn bütçeleri, fallback, 15 kalıbın Türkçe çıktısı, öğretmen notu (maskeli, son 3), `based_on_note`, Glimmer rengi ve boyutu, onay metni, mock `gen_` öneki.
- `tests/test_auth.py`: v4 kod akışı, hız sınırı (`AUTH_IP_LIMIT`), davetler, ayrılmış velinin yeniden daveti, yetki zinciri, demo girişi, outbox, mail hataları, `create-center`, v3 → v4 taşıma.
- `tests/test_vision.py`: Glimmer kuralları (6 adım), ad doğrulaması, `phrase_acc` yedeği, renk, kalem kutusu muafiyeti, mock önekleri.
- `tests/test_kvkk.py`: `/kvkk`, `/consent` (rol bazlı zorunlu alanlar, 422, 409, sürüm), `KVKK_ENFORCE` açık/kapalı 403 davranışı, serbest uçlar, `consents` tablosunun yalnız eklenmesi.
- `tests/test_live_paths.py`: canlı mod mantığı (Glimmer kararları, dinamik malzeme, not analizi, aşama bütçeleri).

## Canlı model doğrulama

```powershell
$env:OPENROUTER_API_KEY="sk-or-..."
python -m app.cli probe-models
```

Kurgusal bir görselle bir Glimmer çağrısı ve bir Spark metin çağrısı yapar, süreleri ve doğrulama sonucunu yazar. Glimmer çağrısı toplam 20, Spark çağrısı toplam 12 saniyelik bütçeyle (etkinlik üretimi `stage=spark_generate` 16 sn), otomatik retry olmadan ve `reasoning: {effort: "low"}` ile gider (`REASONING_EFFORT` ile değiştirilebilir).

## Yapı

```
app/
  main.py        uygulama, Origin kontrolü, loglama, SPA sunumu
  api.py         /api/v1 veli ve öğretmen uç noktaları (ön tanıma, analiz, plan, sonuç, panel)
  auth.py        v4 giriş kodu, davetler, yönetici ve öğretmen yönetim uç noktaları
  deps.py        oturum, rol kontrolü, hız sınırı
  mail.py        mail arayüzü: console ve Resend
  db.py          şema, taşıma, seed, test seed'i
  cli.py         reset-db, probe-models, create-center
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
- Glimmer (v3.1, yarı açık tanıma): model en fazla 8 nesneyi `{name, phrase, phrase_acc, size, graspable, kind, hazard_ids, catalog_id}` olarak bildirir; karar `app/ai/vision.py::decide_analysis` içindeki 6 adımlık sunucu kuralıyla verilir. Katalogda olmayan nesneler için `d_` ile başlayan dinamik malzemeler oluşur; analiz kaydında (`analyses.dynamic_materials`) 15 dakika tutulur, planlar malzeme adlarının kopyasını (`plans.materials`) saklar. Şüpheli `phrase_acc` yerine adımlarda "{phrase} nesnesini" kullanılır. v5.1: her nesnede `color` (11 renk ya da null); adayın rengi analiz kaydında (`analyses.candidate_colors`) tutulur ve `Material.color` olarak döner. v5.3: adayın boyutu da (`analyses.candidate_sizes`) tutulur; yalnız Spark'a ve uygunluk kurallarına gider, `Material` biçimi değişmez. L-3b: "kalem kutusu" ve "kalemlik" anahtar kelime ağından muaftır, tek başına kalem `h_sharp` kalır.
- `excluded` etiketinde nesne adı yalnız ad doğrulamasından geçerse gösterilir; geçmezse tehlike etiketi ya da "Küçük nesne" / "Boyutu belirsiz nesne" yazılır.
- Eski veritabanlarına yeni sütunlar ve v4 tabloları başlangıçta otomatik eklenir (`app/db.py::migrate`, `migrate_data`).
- E-postası başka bir hesapta kullanılan adrese davet 409 `EMAIL_IN_USE` döner. İstisna: hiçbir öğrenciye aktif bağı kalmamış (öğretmenin çıkardığı) velinin adresine veli daveti 201 döner; kabulde aynı hesap yeni öğrenciye bağlanır, adı güncellenir. Ön tanıma velinin o anki öğrencisine aittir: başka bir çocuğa bağlanan veli ön tanımayı yeniden doldurur.

## Etkinlik üretimi (v5 – v5.3)

- **Yalnız `APP_MODE=live`.** Mock yol ve "Bilinen durumlar" değişmez (eski 2 hedef, 5 kalıp); mock'ta v5 için `gen_` fotoğraf öneki vardır (`safe_` adayları, sabit "İçine, dışına" etkinliği; "Başka yöntem dene" → "Benim yaptığımı yap").
- İçerik: `content/goals.v2.json` (10 hedef), `content/safety_terms.v1.json` (yasak terimler; `*` ile biten kök, diğerleri tam kelime), `content/fallback_templates.v1.json` (15 kalıp), `content/materials.v1.json` (her girdide `size`: `small|medium|large`). `methods.v1.json` kalıplarında `approach`, `approach_labels` ve `G_TEACHER_NOTE` var.
- **Hedef uygunluğu:** en az `min_materials` malzeme (`pair_ok` hedefte tek bir `pair` da olur) ve `needs_tags`. v5.3: `g_matching` yalnız bir `pair` ya da adı (Türkçe küçük harf, kırpılmış) aynı 2 malzemeyle (`needs_same_label`; `tpl_match_choice` kalıbı da). `container` gereken hedef ve kalıplarda (`g_concepts`, `tpl_put_in`, `tpl_in_out`) kabın boyutu biliniyor ve ötekinden kesin büyük olmalı ("kaptan küçük"; `small` < `medium` < `large`, `unsure` bilinmiyor). Boyut fotoğraf adayında Glimmer'dan, elle seçimde katalogdan gelir; kalıplarda `{o_acc}` kaptan küçük malzemedir.
- **Yaklaşım (v5.3, sunucu seçer):** beş yaklaşımdan dışlananlar çıkarılır (`exclude_method_id`'deki yaklaşım; hedef `verbal` ise `model`; bu hedefte son sonucu `not_done` olan, başka seçenek kaldıkça). Kalanlardan öğrencinin son 10 planında en az kullanılan, eşitlikte en uzun süredir kullanılmayan, o da eşitse `verbal, model, choice, imitation, play` sırası. Her uygun hedef `eligible_goals` içinde `approach` ile gider; Spark o yaklaşımı kullanmazsa `approach_mismatch` reddi. Kısıt yokken aynı öğrencinin 5 planı 5 farklı yaklaşım alır.
- **Akış** (`app/ai/generator.py`): uygun hedefler sıralanır (bu haftaki deneme az → `suggested` → katalog) → Spark (`stage=spark_generate`, 16 sn; `temperature` 0.7) hedefi seçip etkinliği yazar; her malzemenin `tags`, `color`, `size` değeri gider → `validate_generated` → ret olursa ve en az 6 sn kaldıysa bir kez daha (mesaja `Previous answer was rejected: <kod>. Fix it.`) → toplam 22 sn → fallback kalıbı → o da tutmazsa eski kalıp yolu → 409. Ret ve fallback sebepleri log'a yalnız kod olarak yazılır (`gen_reject=banned_term`, `gen_fallback=model_timeout`).
- **Denetim kodları:** `schema`, `step_length`, `goal_not_eligible`, `based_on_note_without_notes`, `excluded_approach`, `reason_code`, `material_not_confirmed`, `material_not_in_steps`, `banned_term`, `forbidden_content`, `support_level`, `color_mismatch`, `approach_mismatch`.
- Spark'a son 3 öğretmen notu (tarih sınırı yok, yeniden eskiye, `days_ago`) gider; çocuk adı `[çocuk]`, velinin adı `[veli]` ile maskelenir (veli adı maskelemesi sözleşmede yok, güvenli taraf: seed notu "Merhaba Ayşe Hanım" ile başlıyor). Fotoğraf, ham veli notu ve kimlikler gitmez.
- Plan: `title`, `approach`, `based_on_note` alanları. Spark etkinliğinde `method_id` = `gen_{approach}`, `method_version` = 0; fallback kalıbında `tpl_…`. "Başka yöntem dene"de `gen_X` için hedef, bu öğrencinin o yöntemle kurulan son planından alınır; bulunamazsa 422.
- Ana sayfadaki `goals` listesi yalnız ön tanımaya bağlı iki hedefi gösterir (bilgi amaçlı); 10 hedef rapor ve panelde katalog başlıklarıyla görünür.
- Ön tanıma onay metni (`content/onboarding.v1.json` `consent_text`, v5.3) fotoğrafların, notların ve öğretmen notlarının adlar gizlenerek yapay zekâyla işlendiğini ve fotoğrafların saklanmadığını söyler.
