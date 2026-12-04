# QA sonuçları

Her satırda kontrolün nasıl koşulduğu yazılır: **mock** (APP_MODE=mock, test kancaları) ya da **live** (OpenRouter). Mock sonuçları canlı model kalitesinin kanıtı değildir.

## Koşu 1 · Bağımsız API testleri, backend dalına karşı (2026-12-05)

### Ortam ve commit'ler

| Öğe | Değer |
|---|---|
| QA dalı | `qa/e2e` (bu commit) |
| Backend | `origin/feat/backend` @ `bef26e8cc4a53c48a43b380163185cc2c13f1428` |
| Frontend | `origin/feat/frontend` henüz uzak repoda yok |
| Entegrasyon dalı | henüz açılmadı (frontend dalı bekleniyor) |
| İşletim sistemi | macOS (Darwin 25.6, arm64) |
| Python | 3.12.16 (backend `requirements-dev.txt` ile) |
| Mod | **mock**; her test sunucusu geçici SQLite ile açıldı |

### Komutlar

```
git archive origin/feat/backend backend | tar -x -C <geçici>
cd <geçici>/backend; python -m venv .venv; pip install -r requirements-dev.txt
cd qa
$env:QA_BACKEND_DIR="<geçici>\backend"
python -m pytest api -q
```

Sonuç: **143 geçti, 1 xfail, 0 kaldı** (12 s). e2e: 20 test atlandı (derlenmiş frontend yok).

Ek: backend'in kendi testleri aynı commit'te `python -m pytest -q` → 108 geçti. İsim maskeleme kanıtı `backend/tests/test_masking.py` (11 test, geçti); büyük/küçük harf, Türkçe İ/ı ve ekler ("Deniz'in", "Denizle", "DENİZ'İN") kapsanıyor.

### Kontroller

| Alan | Kontrol | Mod | Durum |
|---|---|---|---|
| Sözleşme | Kâhin ile "Bilinen durumlar" ve "Uyarlama örneği" tutarlı | sunucusuz | geçti |
| Oturum | `/health` mode, hatalı davet 401 `INVALID_INVITE_CODE`, hatalı kod 401 `INVALID_ACCESS_CODE` | mock | geçti |
| Oturum | Kayıt 201 + 6 haneli yedek kod → çıkış 204 → yedek kodla giriş | mock | geçti |
| Oturum | Veli çerezi Max-Age ≈ 30 gün (giriş ve kayıt), öğretmen ≈ 12 saat, HttpOnly, SameSite=Lax | mock | geçti |
| Oturum | Yabancı Origin ile yazma 403, izinli Origin kabul | mock | geçti |
| Oturum | Giriş ve kayıtta hız sınırı (429) | mock | geçti |
| Ön tanıma | Tamamlanmadan home `onboarding_completed:false`, diğer veli uçları 403 `ONBOARDING_REQUIRED` | mock | geçti |
| Ön tanıma | consent yok/false 422, eksik cevap 422, geçersiz değer 422, yaşta `unknown` yok | mock | geçti |
| Ön tanıma | `summary` şablonlarla birebir, `unknown` için satır yok | mock | geçti |
| Ön tanıma | "eksik", "gecikme", "iyileştirme" hiçbir yanıtta yok | mock | geçti |
| Ön tanıma | `suggested` / `support_level` kuralları, güncelleme önerileri değiştiriyor, önerilenler önce | mock | geçti |
| Plan | İstekte hedef yok; `goal_id`, `goal_title`, `goal_reason` dolu | mock | geçti |
| Temel akış | Düğme yolu: `image.jpg` → analiz → plan → "Yardımla yaptı", `analysis_source: parent` | mock | geçti |
| Temel akış | Not yolu: PNG (galeri) → plan → serbest not, `analysis_source: mock` | mock | geçti |
| Rapor | Her sonuçtan sonra `total`, `outcomes`, `by_goal` doğru artıyor; veli ve öğretmen raporu aynı | mock | geçti |
| Öğretmen | Not velinin ana sayfasında; not 1–500 karakter; hedef atama ucu yok (404/405) | mock | geçti |
| Sonuç | outcome+note birlikte / ikisi de yok 422; not 0 ve 1001 karakter 422 | mock | geçti |
| Not analizi | Mock kurallar (tablo + kural sırası + Türkçe küçültme), özet metni | mock | geçti |
| Not analizi | `X-Test-Fault: spark_timeout/spark_invalid` → `unclear`, `[]`, `null`, `none` | mock | geçti |
| İdempotency | Aynı içerik 200 aynı kayıt; farklı içerik 409 `ATTEMPT_ALREADY_RECORDED`; 8 eşzamanlı istekte tek kayıt | mock | geçti |
| Yetki | Anonim 401, ters rol 403, sahte çerez 401 | mock | geçti |
| Yetki | `s_other`, `pl_other` 404; `at_other` listelerde yok; analiz kimliği başka oturumda geçersiz | mock | geçti |
| Veri | SQLite'ta görüntü/base64 yok, logda veli notu ve base64 görüntü yok | mock | geçti |
| Fotoğraf | GIF 415, sahte JPEG 415, 5 MiB üstü 413, alan yok 422; JPEG/PNG/WebP kabul | mock | geçti |
| Fotoğraf | Önekler: safe/öneksiz, scissors (`excluded: h_scissors`), pair, unsafe, unknown, invalid, timeout | mock | geçti |
| Fotoğraf | Riskli girişte fotoğrafa dayalı plan yok; elle seçim (`analysis_id: null`) çalışıyor | mock | geçti |
| Plan arızası | `spark_timeout/invalid/unauthorized` → doğrulanmış `fallback` (adımlar `fallback_actions` ile birebir) ya da 503 | mock | geçti |
| Uyarlama | "Bilinen durumlar" 4 satır + "Başka yöntem dene" aynı hedefte, `R_ALTERNATIVE` | mock | geçti |
| Uyarlama | "Uyarlama örneği" sırası; hedef dengeleniyor, aynı hedefte yöntem değişiyor | mock | geçti |
| Uyarlama | `pair_` + 1 deneme: alternatif 409 `NO_ELIGIBLE_METHOD`, mevcut plan geçerli | mock | geçti |
| Uyarlama | `R_PREV_NOT_DONE`, `unclear` sonrası `R_FIRST_TRY`, `G_ONLY_ELIGIBLE`, `G_NOT_SUGGESTED`, profil etkisi | mock | geçti |
| Uyarlama | İlk planda hiç uygun çift yok → 409 | — | **xfail**: katalogla üretilemiyor (Bulgu S-1) |
| Arayüz | Playwright (QR kayıt, capture, iki yol, riskli foto, alternatif, SW önbelleği, paket taraması) | — | bekliyor (frontend dalı yok) |
| Canlı | Glimmer + Spark provası | — | bekliyor (anahtar ve izin yok) |

### Bulgular

**S-1 · Sözleşme/katalog (koordinatöre).** Sözleşme "Hiç uygun çift yoksa ilk plan isteği 409 `NO_ELIGIBLE_METHOD`" diyor ve teslim kapısında bekleniyor. Ama `materials.v1.json` içindeki her malzeme `graspable` etiketli ve `meth_instr_give` her iki destek düzeyini kabul ediyor. Bu yüzden katalogdan seçilebilecek herhangi bir malzemeyle en az bir uygun çift her zaman var. Bu durum API üzerinden üretilemiyor (`api/test_70_adaptation.py::test_no_eligible_first_plan_409_not_reachable_with_catalog`, xfail). Kural backend'in birim testinde (`tests/test_rules.py`) doğrudan sınanabilir. Öneri: ya bir mock test kancası eklenmeli (ör. `X-Test-Fault: no_eligible` ya da `graspable` olmayan bir test malzemesi), ya da bu madde kapıdan çıkarılıp birim testiyle kanıtlanmalı.

**S-2 · Sözleşme metni (koordinatöre, bilgi).** Görev dosyasında "SQLite'ta ve logda fotoğraf ya da veli notu olmamalı" yazıyor. Not öğretmene gösterildiği için SQLite'ta saklanmak zorunda. Test şöyle yorumlandı: SQLite'ta fotoğraf yok, logda ne fotoğraf ne not var.

**S-3 · Sözleşme dışı kod (bilgi).** Backend, hız sınırında 429 `RATE_LIMITED` ve `Retry-After` döndürüyor. Bu kod sözleşmenin hata tablosunda yok (backend README'sinde belirtilmiş). Frontend'in bu durumu ele alıp almadığı e2e aşamasında kontrol edilecek.

Uygulama hatası bulunmadı.

## Canlı demo durumu

Doğrulanmadı. Ekip anahtarı ve izin olmadan canlı model çağrısı yapılmadı. Mobil HTTPS (tünel), iOS/Android tarayıcı, sesle dikte ve "Ana ekrana ekle": **doğrulanmadı**.
