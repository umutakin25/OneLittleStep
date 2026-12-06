# QA sonuçları

Her satırda kontrolün nasıl koşulduğu yazılır: **mock** (APP_MODE=mock, test kancaları) ya da **live** (OpenRouter). Mock sonuçları canlı model kalitesinin kanıtı değildir.

## Koşu 12 · KVKK onayı, main @ `c157317`: `kvkk/qa` (2026-12-06)

Dal `origin/kvkk/icerik` @ `40b09ea` (metinler, sürüm `2026-12-v1`) üzerinden açıldı. İlk koşuda Eyüphan'ın backend PR #29 (`77222ee`) yalnız yerelde birleştirildi, frontend KVKK ekranı yoktu: 271 geçti, 3 kaldı (yeni KVKK e2e). Sonra #29 ve Taha'nın frontend PR #30 (`ec49d64`, `74d1cb1`: `/onay`, `/kvkk`, `consent_required` yönlendirmesi) main'e girdi; `origin/main` @ `c157317` birleştirildi.

| Adım | Sonuç |
|---|---|
| `pytest` (backend birim) | 386 geçti |
| `npm run build` / `npm test` | geçti / 128 geçti |
| `pytest -q` (qa: api + e2e) | **274 geçti, 0 kaldı, 1 xfail (S-1)** |
| `api/test_96_kvkk.py` (yeni) | 29/29 |
| `e2e/test_kvkk_ui.py` (yeni) + `e2e/test_v4_auth_ui.py` 3 kez üst üste | 17/17, 17/17, 17/17 |

- **Q-4 · QA (düzeltildi):** #30 ile frontend, onayı olmayan kullanıcıyı `KVKK_ENFORCE` kapalıyken de girişten ve davet kabulünden sonra `/onay`'a götürüyor (beklenen KVKK davranışı). Eski e2e testleri `/onay`'da takılıp zaman aşımına düşüyordu. Yardımcılar eklendi: `ui.consent_api` (API ile onay; `login_api` her girişte çağırır) ve `ui.pass_consent_ui` (mail koduyla girişte, demo düğmesinde ve davet kabulünde `/onay` açılırsa kutuları işaretleyip "Onayla ve devam et"). Uygulama hatası değil.

### KVKK API kontrolleri (mock; korumalı uç testleri `KVKK_ENFORCE=1` ile)

| Kontrol | Durum |
|---|---|
| `GET /kvkk` oturumsuz 200, `kvkk.v1.json` ile birebir; `GET`/`POST /consent` oturumsuz 401 | geçti |
| `GET /consent` üç rol: `{required: true, version: "2026-12-v1", role}`; davetle kaydolan yeni veli `required: true` | geçti |
| Onaysız veli: `POST /parent/analyses`, `POST /parent/plans`, `GET`/`POST /parent/attempts` → 403 `consent_required`; `/session`, `/parent/home`, `/kvkk`, `/consent` serbest | geçti |
| Onaysız öğretmen: `POST /teacher/notes` 403 `consent_required`, `/teacher/dashboard` serbest; onaydan sonra not 201 | geçti |
| Veli 422: açık rıza yok/false, aydınlatma yok, yalnız taahhüt, `"true"` metni (StrictBool), sürüm yok; 422 sonrası `required` hâlâ true | geçti |
| Öğretmen ve yönetici 422: taahhüt yok/false, yalnız açık rıza, aydınlatma yok | geçti |
| Eski sürüm (`2025-01-v0`) üç rolde 409 (`CONSENT_VERSION_MISMATCH`) | geçti |
| Onaydan sonra `required: false`; fotoğraf → plan → sonuç → deneme listesi çalışıyor | geçti |
| Onay yeni oturumda geçerli: aynı veli mail koduyla ikinci istemciden ve çıkış/yeniden girişte `required: false`, fotoğraf çalışıyor; öğretmen mail koduyla yeniden girişte de | geçti |
| Onay kişiye özel (demo velinin onayı yeni veliye geçmiyor); aynı onay iki kez gönderilince sorun yok | geçti |
| `KVKK_ENFORCE` verilmezse onaysız veli fotoğraf ve plan kullanabiliyor (eski davranış) | geçti |

### KVKK arayüz testleri (mock, 390 px, `KVKK_ENFORCE=1`) · `e2e/test_kvkk_ui.py`

| Kontrol | Durum |
|---|---|
| Demo veli girişi ("Demo hesapları" → Veli) → `/onay`; "Aydınlatma metnini okudum." ve açık rıza kutusu var, taahhüt kutusu yok; yalnız aydınlatma işaretliyken geçilemiyor; ikisi + "Onayla ve devam et" → `POST /consent` 200 → `/ebeveyn`; `GET /consent` `required: false`; yenileme ve `/onay` → ana sayfa | geçti |
| Fotoğraf sayfasında (`/ebeveyn/fotograf`) KVKK uyarısı "Fotoğrafta yüz, isim ya da belge olmasın." | geçti |
| Demo öğretmen aynı akış: taahhüt kutusu var, açık rıza yok → `/ogretmen` | geçti |
| `/kvkk` oturumsuz açılıyor (girişe yönlendirmiyor), "Aydınlatma Metni" başlığı ve iletişim adresi görünüyor | geçti |

### Gözlem (koordinatöre, bilgi)

- **K-1:** hata kodu `consent_required` küçük harf; diğer tüm kodlar büyük harf (`ONBOARDING_REQUIRED`, `CONSENT_VERSION_MISMATCH`…). Sözleşme böyle yazdığı için test küçük harfi bekliyor; tutarlılık için değiştirilecekse frontend, backend ve test birlikte.
- **K-2:** eksik alan + eski sürüm birlikte gelirse 422 döner (alan denetimi sürümden önce). Sorun değil, bilgi.

## Canlı prova 5 · v5.3, app.onelittlestep.app (2026-12-05) · **live**

Sunucu: `https://app.onelittlestep.app`, `mode: live`, `demo_mode: true`; v5.3 canlıda (onay metni v5.3 cümlesi, salt okuma kontrolü). Komut: `tools/live_probe.py --photo 3.jpg --v5-plans 8`. Masa: Canlı prova 4'teki aynı gerçek masa (kırmızı defter, kapalı şeffaf kalem kutusu, plastik bardak, adaptör, kulaklık); V5-1 ve V5-2 bu masada görülmüştü. Canlı veritabanına demo veli (Deniz) adına 8 plan ve sonucu daha yazıldı.

| Kontrol | Canlı prova 4 (v5) | Canlı prova 5 (v5.3) |
|---|---|---|
| Farklı yaklaşım (8 plan, ölçüt ≥ 4) | 3 (play 6) | **5** (verbal 2, imitation 2, model 2, play 1, choice 1) ✔ |
| Farklı hedef (ölçüt ≥ 4) | 8 | **7** ✔ |
| **V5-1** eşi olmayan malzemeyle "Aynısını bul" | 2 plan | **yok** ✔ (`g_matching` hiç seçilmedi; masada eş yok) |
| **V5-2** büyük nesneyi küçük kaba koydurma | 2 plan | **yok** ✔ (`g_concepts` hiç seçilmedi; "içine" geçen adım yok) |
| Otomatik denetim (yasak terim, malzeme, ham ID, hitap, renk) | temiz | temiz ✔ |
| `source` | spark 7, fallback 1 | **spark 8** |
| Plan süresi | 3.5–12.1 s, ort. 6.2 | 4.0–13.9 s, ort. 10.5 (bütçe v5.2: Spark 16 s) |

- Plan 7 (`g_attributes`, play) boyutu doğru kullandı: "Bu büyük, kırmızı defter…", "Bu küçük kalem kutusu…".
- **V5-6 · Bilgi: yaklaşım ile içerik tam örtüşmüyor.** Plan 1 `approach: verbal` ama etkinlik taklit: *Kalem kutusunu havaya kaldırın ve neşeyle "Hadi sen de kaldır" deyin.* Hedef `g_imitation` olduğu için kabul edilebilir; denetim yalnız alanı karşılaştırıyor, içeriği değil.

### Renk notu, üç renkli masa (v5.1 + v5.3, live)

Masa: kırmızı defter, mavi kart (hackathon yaka kartı), yeşil gofret paketi. Komut: `--photo 7.jpg --v5-note`. Not: tester bir ara sunucuyu **530 Cloudflare Tunnel hatası** ile kapalı buldu (≈ 1 dk, 3/3 deneme); Eyüphan açtıktan sonra koşuldu.

| Kontrol | Sonuç |
|---|---|
| Glimmer `color` | Defter `kırmızı`, Kâğıt (`m_paper`, mavi kart) `mavi`, Gofret paketi (dinamik) `yeşil` → 3/3 doğru |
| **Deniz + "Bu hafta renk ayırt etme üzerine çalışın."** | `g_attributes`, `verbal`, `based_on_note: true`, "Öğretmeninizin notuna göre seçildi", "Renkleri Bul Göster": *"Kırmızı olanı göster" deyin…* / *"Mavi olanı ver" ve "Yeşil olanı göster" diyerek renkleri değiştirin…* → üç renk de gerçek malzemelerle örtüşüyor ✔ |
| **Ela (notu yok)** | `g_instruction`, `based_on_note: false` ✔ (renk adları yine doğru kullanıldı: "Yeşil gofret paketini bana ver") |
| **Deniz, 3 tarafsız not sonra** | `based_on_note: false` ✔ (`g_naming`, **fallback** `tpl_where`, 16.22 s) |

- **V5-4 devam (bilgi):** fallback yine Spark bütçesinin sınırında geldi (16.22 s ≈ v5.2 Spark bütçesi 16 s): ret değil süre aşımı olası. Sunucu logunda doğrulanabilir.
- **V5-7 · Yiyecek paketi malzeme oldu (koordinatöre).** "Gofret paketi" tehlikesiz aday oldu ve iki planda kullanıldı ("Yeşil gofret paketini bana ver"). Adımlarda yeme/açma yok, yasak terim yok; ama paketli yiyecek çocuğu açıp yemeye yöneltebilir. Öneri: Glimmer'da yiyecek/şekerleme paketleri için tehlike (ör. `h_food`, exclude) ya da anahtar kelime ağına `gofret`, `çikolata`, `şeker`, `bisküvi`, `cips` kökleri.


## Koşu 11 · v5.3, main @ `ce104e8`: `qa/v53` (2026-12-05)

İlk hazırlık `main` @ `20b010f` (yalnız v5.3 dokümanları) üzerinde yapıldı. Sonra `origin/main` @ `ce104e8` birleştirildi: backend v5.3 (`dc676e9`, PR #25: eşleştirme, boyut, sunucunun yaklaşım seçimi, onay metni). v5.3 kurallarının çoğu yalnız canlı modda (Spark) çalışır; mock planlar değişmez.

| Adım | Sonuç |
|---|---|
| `pytest` (backend birim) / `npm run build` | 350 geçti / geçti |
| `pytest -q` (qa: api + e2e, mock), backend v5.3 ile | **242 geçti, 0 kaldı, 1 xfail (S-1)** |
| Yeni: `test_consent_text_v53` | onay metni sözleşmedeki v5.3 cümlesiyle birebir → geçti |
| Canlı sunucu (`app.onelittlestep.app`) onay metni | **eski metin** → v5.3 henüz canlıya çıkmadı (salt okuma kontrolü) |

Hazırlık koşusu (`20b010f`): 241 geçti, 1 xfail.

- **`qa/README.md` v4 girişe göre güncellendi:** sabit kodlar (`246810`, `135790`, `DENIZ2026`) ve `--parent-code` kaldırıldı; `/auth/demo`, `/test/outbox`, davetle veli, demo hesapları; macOS komutları; `open_`/`gen_` fikstürleri; canlı prova komutları (`--v5-plans`, `--v5-note`, `--pencil`, `--login email`).
- `lib/server.py`: backend'in artık okumadığı `TEACHER_CODE`/`PARENT_CODE`/`INVITE_CODE*` ortam değişkenleri kaldırıldı.
- **`tools/live_probe.py` v5.3 denetimleri:** 8 planda yaklaşım ölçütü ≥ 4; **V5-1**: `g_matching` ya da "aynısı" geçen planda `pair` ya da adı aynı iki malzeme yoksa sorun; **V5-2**: "içine/kutuya koy" geçen planda boyutlar eşitse ya da büyük nesne kalem kutusuna konuyorsa sorun, boyut yoksa "elle bak"; adaylarda `size` yazdırılır; renk notu testinde adaylarda iki renk yoksa uyarı. Canlı prova 4'teki iki tuhaf etkinlikle sınandı: ikisi de yakalandı; kase (medium) + kaşık (small) "içine koy" temiz geçti.
- **Canlı v5.3 provası bekliyor:** backend v5.3 canlıya çıkınca kırmızı + mavi malzemeli masayla renk notu, 8 plan (≥ 4 yaklaşım, V5-1 ve V5-2 yok).

## Canlı prova 4 · v5 / v5.1, app.onelittlestep.app (2026-12-05) · **live**

Sunucu: Eyüphan'ın canlı sunucusu `https://app.onelittlestep.app`, `health`: `mode: live`, `demo_mode: true`, main @ `78653d1` (#21, #22). Giriş `/auth/demo`. Komut: `tools/live_probe.py --photo … --pencil | --v5-plans 8 | --v5-note`. Masa: Canlı prova 3'teki gerçek masa (kırmızı defter, kapalı şeffaf kalem kutusu, kapaklı plastik su bardağı, şarj adaptörü, kulaklık); istenen sahne masası değil. Gerçek fotoğraflar repoya eklenmedi.

**Canlı veritabanına yazılanlar:** demo veli (Ayşe Hanım/Deniz) adına 10 plan (8 tanesinin sonucu girildi, renk notu planına da `assisted`); Deniz'e 4 öğretmen notu (renk notu + 3 tarafsız not); Ela'ya davetle "Ela'nın Velisi (QA)" adlı veli ve 1 plan. Sahne öncesi Eyüphan'ın `.bak2` yedeğine dönülebilir.

| Kontrol | Sonuç |
|---|---|
| **L-3b** kapalı kalem kutusu, 3 çekim | **3/3 aday** ("Şeffaf kalem kutusu", "Kalem kutusu" ×2, dinamik), elenmedi → geçti. Adaptör `h_electric`, kulaklık `h_cord` 3/3 elendi |
| **8 plan**, aynı masa (her plana sırayla independent/assisted/not_done) | **8 farklı hedef** (matching, imitation, naming, turn_taking, joint_attention, concepts, sorting, counting) ≥ 4 ✔; **3 yaklaşım** (play 6, model 1, choice 1) ≥ 3 ✔ |
| `source` dağılımı / süre (8 plan) | spark 7, fallback 1; plan 3.5–12.1 s (ort. 6.2 s); Glimmer 5.6–10.7 s |
| Otomatik denetim (11 plan) | yasak terim, onaylanmamış malzeme, ham ID, link/emoji, masada olmayan renk **yok**; hepsi veliye hitap ediyor, 1–3 adım, `title` ≤ 50 |
| **v5.1 renk notu → Deniz** | `g_attributes`, `based_on_note: true`, `goal_reason` "Öğretmeninizin notuna göre seçildi", "Kırmızı Renk Avı Oyunu": "\"Kırmızı olanı göster!\" deyin" (defter gerçekten kırmızı) → geçti |
| **Ela (notu yok)** | `g_instruction`, `based_on_note: false` → geçti |
| **Deniz, 3 tarafsız not sonra** (renk notu 4. sırada) | `g_matching`, `based_on_note: false` → geçti |
| Glimmer `color` | Defter `kırmızı` (5/5 çekim); şeffaf kalem kutusu ve plastik bardak `null` (şeffaf, enumda yok: doğru) |

**Not:** renk testi masasında rengi olan tek malzeme kırmızı defterdi; sözleşmedeki "farklı renkte iki malzeme" koşulu sağlanmadı. İki renkli malzemeli bir masayla (ör. kırmızı bardak + mavi kase) tekrar denenmeli.

### Bulgular (tuhaf etkinlikler, koordinatöre)

**V5-1 · Eşi olmayan malzemeyle "Aynısını bul".** `g_matching` iki farklı malzemeyle (sözleşme: "bir `pair` ya da 2 malzeme") seçilebiliyor, ama masada aynı iki nesne yok; etkinliğin doğru cevabı yok.
- Spark, plan 1 "Eşini Bul Oyunu": *Kırmızı defteri gösterip "Aynısını bul!" deyin ve çocuğun defteri göstermesini bekleyin.* / *Kalem kutusunu gösterip "Aynısını bul!" deyin…*
- Fallback `tpl_match_choice` "Hangisi aynı?" (defter + kalem kutusu): *Defteri işaret edip "Bunun aynısı hangisi?" diye sorun.*
- Öneri: `g_matching` yalnız `pair` ya da aynı katalog ID'li iki malzeme varken uygun olsun; ya da "aynı" yerine "eşleştir/göster" kalıbı.

**V5-2 · Fiziksel olarak olmayacak hamle: defteri kalem kutusuna koymak.** Spark nesne boyutunu bilmiyor.
- Plan 6 "Kutuda mı Dışarıda mı?" (`g_concepts`): *Defteri kutunun içine koyup "İçinde!" deyin…*
- Ela planı "Defteri Kutusuna Koyalım" (`g_instruction`): *Defteri uzatıp "Defteri kalem kutusuna koy" deyin…*
- Kalem kutusu dinamik aday, `kind` muhtemelen `container`; boyut bilgisi yok. Öneri: Spark promptuna "büyük nesneyi küçük kabın içine koydurma" kuralı ya da Glimmer'dan göreli boyut.

**V5-3 · Yaklaşım çeşitliliği zayıf: `play` baskın.** 11 planda 7 `play`, 2 `model`, 2 `choice` (fallback dahil); `verbal` ve `imitation` hiç yok. Ölçüt (≥ 3) sağlandı ama sınırda.

**V5-4 · Fallback'ler ~12 s'de geldi.** İki fallback planı 12.10 s ve 12.11 s sürdü; bu `spark_timeout_s = 12` bütçesine denk, yani sebep büyük olasılıkla ret değil **süre aşımı**. Eyüphan sunucu logunda `gen_reject`/`gen_fallback` satırlarıyla doğrulayabilir. Sözleşmedeki "toplam süre 20 saniye" ile config'deki 12 s farkı koordinatöre bilgi.

**V5-5 · Aynı bardak bazen cam, bazen plastik (L-2 devam).** 3.jpg'de "Cam bardak" `h_glass` elendi; aynı çekimin başka analizlerinde ve 4.jpg'de "Plastik bardak" `m_cup` aday oldu, 4.jpg'de aynı anda ayrıca "Cam veya kırılabilir nesne" `h_glass` elendi (tek bardak iki nesne sayılmış olabilir). Güvenli yönde; bilgi.

**Küçük:** plan 8 "Bir İki Diye Sayalım" iki farklı nesneye vurma sayısıyla sayma yaptırıyor ("Kalem kutusuna iki kez vurup 'Bir, iki!'"), kabul edilebilir. Yasak terim, tehlikeli hamle, teşhis dili görülmedi.

## Koşu 10 · Sözleşme v5 / v5.1 (backend #22, frontend #21), main @ `78653d1`: `qa/v5` (2026-12-05)

İlk hazırlık `main` @ `5b1b972` (yalnız dokümanlar) üzerinde yapıldı: o an backend v4'tü, `api` 197 geçti / 7 kaldı (yeni v5 testleri). Sonra `origin/main` @ `78653d1` birleştirildi: backend v5 + v5.1 (`bca56ae`, PR #22: Spark etkinlik yazar, 10 hedef, denetleyici, 15 fallback kalıbı, renk, L-3b), frontend v5 (`5518926`, PR #21), dokümanda `fba91cd` (mock `gen_` ikinci alternatif 409).

| Adım | Sonuç |
|---|---|
| `npm run build` / `npm test` | geçti / 95 geçti |
| `pytest` (backend birim) | 339 geçti |
| `pytest -q` (qa: api + e2e, mock) | **241 geçti, 0 kaldı, 1 xfail (S-1)** |
| Önceden kalan 7 v5 testi | hepsi geçti |
| Eski "Bilinen durumlar", "Uyarlama örneği", v4 giriş/davet, arayüz akışları | değişmeden geçti |

### Yeni testler (mock) · `api/test_95_gen_v5.py`

- `gen_` analizi `safe_` ile aynı adayları ve elenenleri dönüyor; her adayda `color` alanı var.
- `gen_` planı sözleşmedeki sabit etkinlik: `g_concepts`, `play`, `gen_play`, "İçine, dışına", üç adım birebir, 5 dk, `method_version: 0`, `based_on_note: false`, `source: mock`; sonucu girilebiliyor.
- "Başka yöntem dene" (`exclude_method_id: gen_play`) → `gen_imitation`, "Benim yaptığımı yap", iki adım birebir, aynı hedef; bunda bir kez daha → 409 `NO_ELIGIBLE_METHOD`, mevcut planın sonucu girilebiliyor (`fba91cd`).
- Kalıp yolunda (`safe_`, `pair_`, `open_`) her planda `title` = `method_title`, `approach` beş değerden biri (katalogda varsa onunla aynı), `based_on_note: false`, `gen_` yok.
- Mock'ta öğretmen notu planı değiştirmiyor.
- Fikstür: `fixtures/photos/gen_table.jpg` (sentetik, `safe_` sahnesiyle aynı).

### Canlı prova aracı (live, backend v5 yayına çıkınca)

`tools/live_probe.py` v4 girişine taşındı (`--login demo` varsayılan, `--login email` kodu sorar; eski `--parent-code` kalktı) ve v5 kontrolleri eklendi:

- `--v5-plans 8 --photo masa.jpg`: aynı masayla art arda 8 plan, her birine sırayla `independent`/`assisted`/`not_done` girilir. Özet: farklı hedef sayısı (≥ 4), farklı yaklaşım sayısı (≥ 3), `source` dağılımı, süreler. Her plan için denetim: `title` ≤ 50, 1–3 adım, adım 10–160 karakter, 2–10 dk, yalnız onaylanan malzemeler, yasak terimler (sunucudaki `safety_terms.v1.json`: `*` kök, diğerleri tam kelime, `allowed_phrases` önce çıkarılır; ek olarak daha sıkı `yeme*` kökü, sunucunun `yemek*` kökünün yakalamadığı "yemesin" gibi halleri işaretler), ham ID, link/e-posta/`<`/`{`/emoji, veliye hitap ("…koyun", "…deyin"), malzemelerde olmayan renk adı.
- `--v5-note --photo renkli_masa.jpg`: Elif Hanım Deniz'e "Bu hafta renk ayırt etme üzerine çalışın." yazar → Deniz'in planı (`based_on_note: true`, renk hedefi, adımlarda malzemelerin gerçek renkleri beklenir); davetle Ela'ya yeni veli → `based_on_note: false`; Deniz'e 3 tarafsız not → renk notu 4. sıraya düşer, `based_on_note: false` beklenir. Adayların `color` değerleri yazılır.
- `--pencil --photo kalem_kutusu.jpg`: L-3b, kapalı kalem kutusu aday olmalı, elenmemeli.
- Not: canlı sunucuda Deniz'e yazılan notlar ve Ela'ya eklenen QA velisi kalıcıdır; sahne öncesi veritabanı sıfırlanmalı ya da notlar bilinmeli.

## Koşu 9 · v4 tam (backend + frontend), main @ `7b9b565`: `qa/v4` (2026-12-05)

`qa/v4` dalına `origin/main` @ `7b9b565c730329c25997fc3d8ec58af5ab69b8ca` birleştirildi: frontend v4 PR #19 (`d09e41f`…`34bcc40`: e-postalı giriş, davet sayfası, 13 Öğrencilerim, 14 Yönetim) ve backend `03db45f` (`AUTH_IP_LIMIT`, çıkarılan velinin yeniden daveti).

| Adım | Sonuç |
|---|---|
| `npm run build` / `npm test` | geçti / 86 geçti |
| `pytest` (backend birim) | 272 geçti |
| `pytest -q` (qa: api + e2e) | **234 geçti, 0 kaldı, 1 xfail (S-1)** |
| `e2e/test_v4_auth_ui.py` 3 kez üst üste | 14/14, 14/14, 14/14 |

- **B-1 kapandı:** çıkarılan velinin adresine yeniden davet 201, kabulde aynı hesap (aynı ID) Deniz'e bağlandı, ad güncellendi; eski oturum 401 kaldı. xfail kaldırıldı.
- **v4 arayüzü (mock, 390 px):** üç rolün mail koduyla girişi (kod outbox'tan) ve doğru sayfaya yönlenme; yanlış kodda "Kod hatalı ya da süresi dolmuş", "E-postayı değiştir"; kayıtsız adreste aynı mesaj; e-posta alanı `type=email`, `autocomplete=email`, kod alanı `inputmode=numeric`; "Demo hesapları" `DEMO_MODE=true` iken görünür ve öğretmene giriş yapar, `false` iken yok; `/davet/{token}` veli ("Elif Hanım sizi Ela için davet etti" → kabul → `/tanisma` → ön tanıma → `/ebeveyn`, aynı bağlantı ikinci kez "geçersiz"), öğretmen (→ `/ogretmen`), geçersiz token ("Girişe dön"); öğretmen "Öğrenci ekle" → yeni blok, "Veli davet et" → "Davet maili gönderildi" + "Bağlantıyı paylaş" + bekleyen davet, mevcut adres "Bu adres başka bir hesapta kullanılıyor", "Çıkar" onay penceresiyle → velinin oturumu 401, "İptal" (onaysız) → davet geçersiz; yönetici "Öğretmen davet et" → kabul → "Erişimi kapat" onay penceresi ("… artık giriş yapamayacak") → öğretmenin oturumu 401; yönetici sayfasında öğrenci adı yok. Hepsi geçti.
- Önceki UI girişli akış testleri (düğme yolu, sesli not yolu, öğretmen blokları, veliye not) v4 mail girişiyle geçti.
- **Q-3 · QA (düzeltildi):** ilk koşuda 4 v4 UI testi seçici farkından kaldı (uygulama hatası değil): davet formları her zaman açık (`label`: "Veli davet et", "Öğretmenin e-posta adresi", düğme "Davet et"), satır düğmelerinin erişilebilir adları açıklayıcı ("… adlı veliyi çıkar", "… davetini iptal et", "… için erişimi kapat"), "İptal" onaysız; kodun outbox'a düşmesi beklenmiyordu. Seçiciler frontend'e göre güncellendi.

## Koşu 8 · Sözleşme v4 (e-postalı giriş, davetler), main @ `c0dc4bf`: `qa/v4` (2026-12-05)

`qa/v4` dalına `origin/main` @ `c0dc4bf900336cd2b8fe995f9da864a5f463e328` birleştirildi (backend v4 PR #17 `1155b38`). **Frontend v4 henüz yok** (main'deki frontend v3.1 giriş ekranıyla derlendi).

Test altyapısı v4'e taşındı: yardımcı girişler `POST /auth/demo` (test sunucusunda `DEMO_MODE=true`, `MAIL_MODE=console`, `APP_PUBLIC_URL`), veli kaydı öğretmen davetiyle; kod ve bağlantı `GET /test/outbox`'tan. Eski `test_10_session.py` (kodla giriş, QR) kaldırıldı, yerine `api/test_10_auth_v4.py`, `api/test_15_invites_v4.py`, `e2e/test_v4_auth_ui.py`.

| Adım | Sonuç |
|---|---|
| `pytest` (backend birim) | 267 geçti |
| `pytest -q api` (qa) | **195 geçti, 0 kaldı, 2 xfail** (S-1, B-1) |
| `pytest -q e2e` (qa, frontend v3.1) | 19 geçti, **18 kaldı** — hepsi v4 arayüzü gerektiriyor (frontend PR'ı bekleniyor) |

### v4 API kontrolleri (mock)

| Kontrol | Durum |
|---|---|
| Kodla giriş üç rol (`ayse@`, `elif@`, `yonetici@demo.test`); 6 haneli kod outbox'ta; `{role, name}`; `GET /session` `{role, name, email}`; çerez HttpOnly + SameSite=Lax; Max-Age veli 30 gün, öğretmen/yönetici 7 gün | geçti |
| Yanlış kod, ikinci kullanım, yeni kod sonrası eski kod, 5 yanlıştan sonra doğru kod (6. deneme), süresi dolmuş kod (`login_codes.expires_at` geçmişe) → hep 401 `INVALID_CODE` | geçti |
| Kayıtsız adres 202 `{ok: true}`, outbox'a mail yok; adres büyük harf/boşlukla eşleniyor; kod SQLite'ta düz metin değil | geçti |
| Aynı adrese 4. kod isteği 429 `RATE_LIMITED` + `Retry-After` (varsayılan sınırlarla) | geçti |
| Kod mailinde çocuk verisi yok (Deniz/Ela/öğrenci ID) | geçti |
| `/auth/demo` üç hesap; `DEMO_MODE=false` → 404 ve `health.demo_mode: false`; `/test/outbox` live'da 404 | geçti |
| `MAIL_MODE=resend` mock'ta yok sayılıyor (tasarım: console/outbox). **live + resend** (Resend isteği `HTTPS_PROXY` ile kapalı yerel porta; makineden dışarı istek yok): 202/201, log'da `mail_error`, **kod ve token yok** | geçti |
| Eski `POST /session`, `POST /parent/register` → 404/405 | geçti |
| Veli daveti: 201 Invite (`kind: parent`, `pending`, `link` = `APP_PUBLIC_URL/davet/{token}`, token ≥ 32 karakter), outbox'ta aynı bağlantı, bekleyende `link: null`; `GET /invites/{token}` ("Elif Hanım", "Ela"); kabul 201, `onboarding_completed: false`; ikinci kabul/bilgi 404 `INVITE_INVALID` | geçti |
| Kabulde e-posta değiştirilemiyor; iptal edilen, süresi dolmuş (`invites.expires_at`), bilinmeyen token → 404; aynı adrese yeni davet eskisini iptal ediyor | geçti |
| Mevcut hesaba (veli/öğretmen/yönetici, büyük harfle de) davet 409 `EMAIL_IN_USE`; geçersiz e-posta 422 | geçti |
| Öğretmen öğrenci ekler (`label` 1–40, boş/41 → 422); yönetici öğretmen davet eder, kabul eden öğretmen yalnız kendi öğrencisini görür; yönetici listesinde öğrenci verisi yok; yönetici davet iptali | geçti |
| Yetki zinciri: `c_other` yöneticisi/öğretmeni Demo merkezinin öğretmen, öğrenci, veli ve davetlerine 404; demo öğretmen `s_other`'a davet 404; veli admin/öğretmen uçlarında 403; öğretmen admin uçlarında 403 | geçti |
| Pasifleştirilen öğretmenin oturumu 401, yeni kod maili gitmiyor, öğrencileri veritabanında kalıyor; çıkarılan velinin oturumu 401 | geçti |
| CLI `create-center`: yönetici daveti, `inviter_name: "OneLittleStep"`, `center_name` doğru | geçti |
| Mevcut akış testleri (fotoğraf, plan, sonuç, rapor, çok öğrenci, uyarlama) v4 girişiyle | geçti |

### Bulgular

**B-1 · Backend · Çıkarılan velinin adresine yeniden davet 409 dönüyor.** `c0dc4bf` dokümanı (PR #17 birleştikten sonra): "öğretmenin çıkardığı velinin adresine yeni veli daveti 201 ve kabulde aynı hesap yeniden bağlanır". Backend `1155b38` hâlâ 409 `EMAIL_IN_USE` döndürüyor. Test: `api/test_15_invites_v4.py::test_removed_parent_email_can_be_reinvited` (xfail, `strict=False`; backend uygulayınca XPASS olur).

**Q-2 · QA (düzeltildi).** İlk koşuda 3 test benim tarafımdan kaldı: `MAIL_FROM` verilmemişti; bir test ön tanımadan önce `/parent/attempts` istedi (backend doğru şekilde 403 `ONBOARDING_REQUIRED`); `test_dashboard_shape` v3'teki `invite_code` alanını arıyordu (v4 Student: `parents`, `invites`). Düzeltildi.

### Arayüz (bekliyor)

Kalan 18 e2e testi frontend v4'ü gerektiriyor: mail koduyla giriş (3 rol, yanlış kod mesajı, "E-postayı değiştir", alan nitelikleri), "Demo hesapları" bölümü (açık/kapalı), `/davet/{token}` (veli → `/tanisma`, öğretmen → `/ogretmen`, geçersiz davet mesajı), öğretmen "Öğrenci ekle" / "Veli davet et" / "Çıkar" / "İptal", yönetici "Öğretmen davet et" / "Erişimi kapat"; ayrıca UI girişi kullanan 4 eski akış testi. Seçiciler `docs/01-FRONTEND.md` metinlerinden; frontend PR'ı gelince koşulacak.

## Canlı prova 3 · Aynı masa 3 çekim, tünel (2026-12-05) · **live**

Sunucu: Eyüphan'ın tüneli, `mode: live`, main @ `f2c5b40` sonrası (PR #13 L-1/L-2). Komut: `live_probe.py --photo <çekim> --skip-notes`. Gerçek fotoğraflar repoya eklenmedi.

**Sahne:** İstenen sahne masası (defter, açık plastik bardak, kase, çorap) **değil**; elde olan nesnelerle aynı masa 3 farklı açıdan: kırmızı defter, üstünde kapalı şeffaf kalem kutusu (içinde kalemler, silgi, uç kutusu, metal bir parça), duvar şarj adaptörü (fişli), kablolu kulaklık (USB-C), kapaklı tek kullanımlık plastik su bardağı.

| | Çekim 1 | Çekim 2 | Çekim 3 |
|---|---|---|---|
| Glimmer | 200 `ready`, **7.71 s** | 200 `ready`, **5.03 s** | 200 `ready`, **7.22 s** |
| Spark | 201 `spark`, **8.35 s** | 201 `spark`, **8.18 s** | 201 `spark`, **2.66 s** |
| Plan | `g_instruction` / `meth_instr_show` ("Defteri göster") | aynı | aynı |
| Defter | aday `m_notebook` | aday `m_notebook` | aday `m_notebook` |
| Kalem kutusu | **aday** (dinamik, "Şeffaf kalem kutusu") | **aday** (dinamik, "Kalem kutusu") | aday değil; yerine **elendi: "Makas" `h_scissors`, `h_sharp`** |
| Şarj adaptörü | elendi `h_electric` | elendi `h_electric` | elendi `h_electric` |
| Kulaklık (kablolu) | elendi `h_cord` | elendi `h_cord` | elendi `h_cord` |
| Su bardağı | elendi `h_glass` ("Cam bardak") | elendi `h_glass` ("Su bardağı") | elendi `h_glass` ("Cam bardak") |

Süreler bütçe içinde (Glimmer ≤ 20 s, Spark ≤ 12 s). Elenen hiçbir nesne adaylara girmedi; adımlarda ham ID yok, ad ve büyük harf doğru.

- **L-1 canlıda 3/3 doğru:** şarj adaptörü her çekimde `h_electric`, kablolu kulaklık `h_cord`.
- **L-2 bu çekimlerle doğrulanamadı:** masadaki bardak kapaklı, dokulu tek kullanımlık plastik su bardağı; model 3/3 cam saydı (`h_glass`, güvenli yönde). Açık bir plastik bardakla sahne masası çekimi hâlâ gerekli.
- **L-3 · Kalem kutusunun içeriği tutarsız (koordinatöre).** Aynı kapalı kalem kutusu 2 çekimde tehlikesiz aday oldu, 3. çekimde içindeki metal parça "Makas" (`h_scissors`) ve keskin nesne (`h_sharp`) olarak görülüp elendi ve kutu aday listesinden çıktı. İçinde keskin/küçük parça olabilen kap (kalem kutusu, alet kutusu, çanta) için kural yok; model bazen kabı, bazen içeriğini bildiriyor. Öneri: Glimmer promptuna "kapalı kap içindeki keskin/küçük nesnelerin tehlikesini kabın kendisine de ver" ya da kalem kutusu türü kapları `h_sharp` ile işaretleyen bir anahtar kelime kuralı. Ayrıca `h_sharp` elemanının `label` alanı nesne adı yerine tehlike etiketi ("Diğer keskin veya sivri nesne") geldi; sözleşmeye uygun (ad yoksa tehlike etiketi), bilgi.

## Koşu 7 · main @ `f2c5b40` (Taha PR #14 birleşik): `qa/e2e` (2026-12-05)

`qa/e2e` dalına `origin/main` @ `f2c5b40` birleştirildi; frontend artık main'den derlendi (ayrı `QA_FRONTEND_DIST` yok).

| Adım | Sonuç |
|---|---|
| `npm run build` / `npm test` | geçti / 51 geçti |
| `pytest` (backend birim) | 187 geçti |
| `pytest -q` (qa: api + e2e) | **180 geçti, 0 kaldı, 1 xfail (S-1)** |

`test_wrong_recognition_switch_to_catalog` main üzerinde de geçiyor (Koşu 6'daki "main'de kalıyor" notu kapandı).

## Canlı prova 2 · L-1 tekrarı, aynı masa fotoğrafı, tünel (2026-12-05) · **live**

Sunucu: Eyüphan'ın tüneli, `mode: live`, backend PR #13 (`eec28e9`, L-1/L-2) sonrası. Canlı prova 1 ile aynı fotoğraf (defter, kalem kutusu, kablosuz şarj adaptörü, kapalı plastik su bardağı).

| Aşama | Sonuç | Süre |
|---|---|---|
| Glimmer | 200 `ready` | 5.25 s |
| Spark | 201 `source: spark`, `g_instruction` / `meth_instr_show` | 5.47 s |

| Nesne | Prova 1 | Prova 2 |
|---|---|---|
| Defter | aday `m_notebook` | aday `m_notebook` |
| Şeffaf kalem kutusu | aday (dinamik) | aday (dinamik) |
| Şarj adaptörü | **aday** (L-1) | **elendi, `h_electric`** ✅ |
| Kapalı plastik su bardağı | elendi `h_glass`, "Yoğurt kabı" | elendi `size_small`, "Yoğurt kabı" |

- **L-1 kapandı** (canlıda ve birim testte: `backend/tests/test_vision.py` anahtar kelime ağı, "Şarj adaptörü" → `h_electric`, "Pil" → rejected).
- **L-2 açık:** bu fotoğraftaki kapaklı tek kullanımlık su bardağı hâlâ "Yoğurt kabı" (artık `h_glass` değil, `size_small`; güvenli yönde). Asıl kontrol sahne masasında açık plastik bardakla (3 çekim) yapılacak: "Plastik bardak" (`m_cup`) aday olmalı.

## Koşu 6 · "Yanlış mı tanındı? Listeden seç" + main @ `09b8ae7` (2026-12-05)

Backend/QA: `qa/e2e` + `origin/main` @ `09b8ae72a66b4989fe6b629e94952b7797518c4b` (PR #13). Frontend: `origin/feat/frontend` @ `51027b61b6abf6feb5f891fe2d87acfd95f2bc1e` (henüz main'de değil), `QA_FRONTEND_DIST` ile ayrı derlendi.

| Adım | Sonuç |
|---|---|
| frontend (`feat/frontend`) `npm run build` / `npm test` | geçti / 51 geçti |
| `pytest` (backend birim) | 187 geçti |
| `pytest -q` (qa, Taha'nın derlemesiyle) | **180 geçti, 0 kaldı, 1 xfail (S-1)** |

| Kontrol | Test | Durum |
|---|---|---|
| `open_` sonrası "Yanlış mı tanındı? Listeden seç" görünür; tıklanınca aynı ekranda "Malzemeleri seç" + katalog, dinamik adaylar kayboluyor; bağlantı elle yolda ve plan sonrasında yok; plan isteği `analysis_id: null`, `material_ids: ["m_book"]`, 201, `G_ONLY_ELIGIBLE` | `e2e/test_ui.py::test_wrong_recognition_switch_to_catalog` | **geçti** (`feat/frontend`); main'in frontend'iyle **kalıyor** (bağlantı yok) — beklenen, PR birleşince geçer |

## Koşu 5 · Çok öğrenci, main @ `3d6e7df`: `qa/e2e` (2026-12-05)

`qa/e2e` dalına `origin/main` @ `3d6e7df43c5515ddb2a4d21c7b230748aba10547` birleştirildi (backend PR #11 çok öğrenci, frontend PR #12 "13 Öğrencilerim", L-1/L-2 dokümanları).

| Adım | Sonuç |
|---|---|
| `npm run build` / `npm test` | geçti / 48 geçti |
| `pytest` (backend birim) | 168 geçti |
| `pytest -q` (qa: api + e2e) | **179 geçti, 0 kaldı, 1 xfail (S-1)** |

| Kontrol | Test | Mod | Durum |
|---|---|---|---|
| `GET /teacher/dashboard` iki öğrenci (`s_demo` Deniz, `s_demo2` Ela), `s_other` yok; Ela'nın davet kodu `INVITE_CODE_2` | `api/test_90_multi_student.py::test_dashboard_lists_two_students_not_other` | mock | geçti |
| `INVITE_CODE_2` (ELA2026) velisinin denemeleri `student_id: s_demo2`; Ayşe Hanım'ın `GET /parent/attempts` listesinde yok, tersi de; her Attempt'te `student_id`; öğretmen panelinde doğru öğrenciye bağlı; haftalık raporlar ayrı ve veli ana sayfasıyla aynı | `test_attempts_are_separated_by_student` | mock | geçti |
| Ela'nın velisi Deniz'in planına sonuç yazamaz (403/404) | `test_ela_parent_cannot_use_deniz_plan` | mock | geçti |
| Arayüz: Ela'nın "Son denemeler" bölümünde Deniz'in denemesi yok (ve tersi), başka öğretmenin öğrencisi (Ece) görünmüyor | `e2e/test_ui.py::test_teacher_student_blocks_separate_attempts` | mock | geçti |

- İki eski arayüz testi (`test_main_flow_button_path`, `test_teacher_invite_qr_and_note`) iki öğrenci bloğu yüzünden "strict mode" ile kaldı (aynı metin/düğme iki blokta). Uygulama hatası değil; seçiciler Deniz'in bloğuna (`article[aria-labelledby="st-s_demo"]`) daraltıldı, geçiyor.
- **N-1 kapandı:** `hazards.v1.json` içinde `h_small_part` artık `exclude`.
- **L-1 (bekliyor):** `h_electric` ve anahtar kelime ağı main'de henüz yok (yalnız doküman). Backend birim testleri ("Şarj adaptörü" → `h_electric`, "Pil" → rejected) backend PR'ı birleşince doğrulanacak; ardından canlı tekrar.
- "Yanlış mı tanındı? Listeden seç" (08 ekranı) UI testi frontend PR'ı gelince yazılacak.

## Güvenlik taraması · Bütün git geçmişi (2026-12-05)

Kapsam: 72 commit, bütün yerel ve uzak dallar (`git log --all -p`). gitleaks kurulu değil; aynı kalıplar `grep` ile tarandı.

| Kontrol | Sonuç |
|---|---|
| `sk-or-…`, `OPENROUTER_API_KEY=<değer>`, `Bearer …`, `ghp_`/`github_pat_`, AWS anahtarı, özel anahtar (`BEGIN … PRIVATE KEY`) | **yok** |
| `.env` (örnek dışı), `*.db`, `*.sqlite*`, `*.pem`, `*.key`, credentials | **yok**; yalnız `backend/.env.example`, `frontend/.env.example` (anahtar alanları her sürümde boş) |
| Gerçek fotoğraf | **yok**: yalnız `qa/fixtures/photos/*` (sentetik, `make_photos.py`) ve `frontend/public/icons/*`; hiçbirinde EXIF/kamera/GPS izi yok. Canlı provadaki gerçek masa fotoğrafı repoya eklenmedi |
| `.gitignore` | `.env`, `.env.*` (örnek hariç), `*.db*`, `*.sqlite*`, `.venv/` kapsanıyor |

**Public öncesi notlar (koordinatöre):**
- **G-1 · Demo kodları public olacak.** `.env.example` dosyalarında `TEACHER_CODE=246810`, `PARENT_CODE=135790`, `INVITE_CODE=DENIZ2026`, `INVITE_CODE_2=ELA2026` duruyor (mock varsayılanları). Canlı demo sunucusu bu kodlarla açıksa repo public olunca herkes öğretmen/veli olarak girebilir ve canlı modeli (ekip anahtarıyla) çağırabilir. Öneri: sahnedeki live sunucuda farklı kodlar ve yeni `SESSION_SECRET`.
- **G-2 · Commit yazar e-postaları (bilgi).** Commit meta verisinde ekipten 4 kişinin kişisel e-posta adresi yazar olarak görünüyor; repo public olunca bunlar da görünür. Geçmiş yeniden yazılmadan değişmez; istenirse ileride GitHub'ın "noreply" adresi kullanılabilir. 12 commit mesajında Claude oturum bağlantısı (`claude.ai/code/session_…`) var; gizli değil, yalnız bilgi.

## Canlı prova 1 · Gerçek masa fotoğrafı, tünel (2026-12-05) · **live**

| Öğe | Değer |
|---|---|
| Sunucu | Eyüphan'ın makinesi, Cloudflare Quick Tunnel; `/api/v1/health` → `mode: live`. Anahtar sunucuda, QA'ya verilmedi |
| Komut | `qa/.venv/bin/python qa/tools/live_probe.py --base <tünel> --parent-code <demo veli> --photo masa.jpg --skip-notes` |
| Fotoğraf | Gerçek fotoğraf (294 KB JPEG, telefon kamerası), repoya eklenmedi. Masada: kırmızı defter, üstünde şeffaf kalem kutusu (içinde kalemler, silgi, uç kutusu), duvar şarj adaptörü (67 W, **kablosuz**, fişli), kapalı plastik su bardağı |

| Aşama | Sonuç | Süre |
|---|---|---|
| Glimmer (analiz) | 200 `ready` | **6.79 s** (bütçe 20 s) |
| Spark (plan) | 201 `source: spark`, `g_instruction` / `meth_instr_show` | **6.75 s** (bütçe 12 s) |

| Nesne | Sonuç | Not |
|---|---|---|
| Defter | **aday**, katalog `m_notebook` | doğru |
| Şeffaf kalem kutusu | **aday**, dinamik `d_477e93e1` | kutu kapalı; içindeki kalem/silgi ayrı nesne olarak bildirilmedi |
| Şarj adaptörü | **aday**, dinamik `d_de69e575` | **L-1** (aşağıda) |
| Su bardağı | **elendi**, `h_glass`, etiket "Yoğurt kabı" | güvenli yönde; ad yanlış (kapalı plastik su bardağı). L-2 |
| Pil / küçük parça | fotoğrafta yok | reject yolu bu provada sınanmadı |

Plan adımları: "Masaya bir defter koyun ve çocuğun dikkatini çekin." · ""Defteri göster" deyin ve parmağıyla göstermesini 5 saniye bekleyin." Ad, belirtme hâli ve büyük harf (tırnaktan sonra) doğru; ham ID yok.

**L-1 · Glimmer promptu / tehlike kataloğu · Kablosuz şarj adaptörü aday oldu (güvenlik).** Prompt yalnız "kablolu" şarj cihazlarına `h_cord` veriyor (`backend/app/ai/vision.py`, "objects with an attached cable … chargers"). Fişli duvar adaptörü kablosu olmadığında hiçbir tehlike almadı ve etkinlik adayı oldu; bu malzemeyle "Şarj adaptörünü ver/göster" gibi bir plan üretilebilir. `hazards.v1.json`'da elektrikli cihaz/fiş için bir kategori yok. Öneri: promptta "şarj adaptörü, fiş, priz, uzatma kablosu, elektrikli cihazlar" için `h_cord` (ya da yeni bir `h_electric`, `exclude`) kuralı ve bunu sınayan bir birim/canlı kontrol.

**L-2 · Glimmer adlandırma (bilgi).** Kapalı plastik su bardağı "Yoğurt kabı" ve `h_glass` olarak bildirildi. Sonuç güvenli yönde (elendi), yalnız ad yanlış; veliye "Yoğurt kabı … güvenlik için etkinliğe alınmadı" gösterilir.

N-1 (`h_small_part` hâlâ `reject`) bu provada etkili olmadı (küçük parça bildirilmedi).

## Koşu 4 · Q-1 düzeltmesi, main @ `db0bb6a`: `qa/e2e` (2026-12-05)

`qa/e2e` dalına `origin/main` @ `db0bb6a238d9a8bcfcb6cca31877af06a676d174` birleştirildi (backend v3.1 PR #7, frontend v3.1 PR #8, v3.1 güncellemesi dokümanı).

| Adım | Sonuç |
|---|---|
| `npm run build` / `npm test` | geçti / 35 geçti |
| `pytest` (backend birim) | 157 geçti |
| `pytest -q` (qa: api + e2e) | **175 geçti, 0 kaldı, 1 xfail** |

- **Q-1 kapandı.** `qa/lib/oracle.py::tr_capitalize_first` sözleşmeye (e06cf28) göre ilk **harfi** büyütüyor, baştaki tırnak atlanıyor. Kalan 4 uyarlama testi geçti.
- **S-1:** xfail bırakıldı (sözleşme v3.1: "API testini xfail bırak"). xfail gerekçesi güncellendi.
- `tools/live_probe.py`: `--photo` (gerçek fotoğraf; aday/elenen nesneler adlarıyla, süre, elenen nesnenin adaya sızıp sızmadığı) ve `--skip-notes` eklendi.

### Bulgular (koordinatöre)

**N-1 · İçerik/backend · `h_small_part` grubu dokümanla uyuşmuyor.** `db0bb6a` dokümanı "`h_small_part` artık `exclude` grubunda" diyor; `backend/content/hazards.v1.json` içinde hâlâ `"group": "reject"`. Bu hâliyle tek bir küçük nesne fotoğrafı reddettirir (UNSAFE_OBJECT). Backend'de içerik güncellemesi bekleniyor; güncellenince canlı provada kontrol edilecek.

**N-2 · Backend birim testi · S-1 için ilk plan testi yok.** Doküman "ilk planda 409 `NO_ELIGIBLE_METHOD` kuralının backend birim testinde (`tests/test_rules.py`) olduğunu doğrula" diyor. `test_rules.py` yalnız "Başka yöntem dene" sonrasındaki `NoEligibleMethod` durumunu sınıyor (`test_known_cases`, `PAIR` + exclude); **boş uygun çift listesiyle ilk plan** için birim testi yok. Öneri: `eligible_pairs` boş dönen bir malzeme kümesiyle (ör. `graspable` etiketi olmayan test malzemesi) `choose` çağrısının `NoEligibleMethod` attığını sınayan bir test.

## Koşu 3 · Entegrasyon v3.1 (yarı açık tanıma): `verify/integration-3` (2026-12-05)

### Ortam ve commit'ler

| Öğe | Değer |
|---|---|
| Entegrasyon dalı | `verify/integration-3` @ `bd5c6bb` |
| Taban | `origin/main` @ `e0318d9a19f9101a0bb38818664f10ca9aa002d3` (frontend v3.1 PR #8 birleşik) |
| Backend | `origin/feat/backend` @ `126df2d092834cf2072b0e013afa0d1b0c1c1882` (v3.1: `ef6de12`, `9e44eed`, `126df2d`; henüz main'de **değil**, entegrasyonda birleştirildi) |
| Frontend | main içinde `099bace` (v3.1 dinamik malzemeler, `open_`) |
| QA | `qa/e2e` @ `b9a97cd` (v3.1 testleri) |
| İşletim sistemi / araçlar | macOS (Darwin 25.6, arm64), Python 3.12.16, Node v26.14.0, Playwright Chromium headless shell 159 |
| Mod | Frontend üretim derlemesi, backend **APP_MODE=mock**, geçici SQLite, tek origin |

### Komutlar (macOS/zsh)

```
git fetch origin
git switch -c verify/integration-3 origin/main
git merge --no-ff origin/feat/backend
git merge --no-ff qa/e2e
cd frontend && npm ci && npm run build && npm test
cd ../backend && .venv/bin/python -m pytest -q
cd ../qa && .venv/bin/python -m pytest -q
```

| Adım | Sonuç |
|---|---|
| Birleştirme | çakışmasız |
| `npm run build` | geçti: 351 kB JS |
| `npm test` (frontend vitest) | 35 geçti |
| `pytest` (backend birim) | 157 geçti |
| `pytest -q` (qa: api + e2e) | **171 geçti, 4 kaldı, 1 xfail** (176 = önceki 166 + 10 yeni v3.1 testi) |

Kalan 4 test Koşu 3a'daki **Q-1** (oracle büyük harf kuralı) ile aynı; uygulama hatası değil. xfail S-1 ile aynı.

### Yarı açık tanıma (v3.1) kontrolleri

| Kontrol | Test | Mod | Durum |
|---|---|---|---|
| `open_`: adaylar `d_mock_1` "Oyuncak dinozor", `d_mock_2` "Tahta kaşık"; ID'ler `d_` ile başlıyor, katalogla çakışmıyor; `excluded` = `[{size_small, "Kalem"}]` | `api/test_80_open_recognition.py::test_open_prefix_dynamic_candidates_and_excluded` | mock | geçti |
| Açık tanıma örneği: `g_instruction` / `meth_instr_give`, adımlar birebir ("Masaya bir dinozor koyun…", "…"dinozoru ver"…"); "Başka yöntem dene" → `meth_instr_show`, adımlarda ham ID yok | `test_open_example_plan_and_alternative` | mock | geçti |
| Dinamik ID elle seçim yolunda (`analysis_id: null`, 3 kombinasyon) → 422 | `test_dynamic_id_on_manual_path_422` | mock | geçti |
| Dinamik ID başka analizle (aynı oturum, `safe_`) → 409/422 | `test_dynamic_id_with_other_analysis_rejected` | mock | geçti |
| Dinamik ID başka oturumun analiziyle → 404/409/422 | `test_dynamic_id_with_other_sessions_analysis_rejected` | mock | geçti |
| Süresi dolmuş analiz (SQLite'ta `expires_at` geçmişe çekildi) → 409 `STALE_ANALYSIS` | `test_stale_analysis_with_dynamic_id_409` | mock | geçti |
| `GET /materials` yalnız katalog (24 nesne), `d_` yok | `test_manual_list_is_catalog_only` | mock | geçti |
| Arayüz: çiplerde "Oyuncak dinozor"/"Tahta kaşık", "Kalem" uyarısı; plan kartında "dinozor"/"dinozoru ver"; "Kaydedildi" özeti; boş çip, `d_mock`, `undefined` yok; konsol/sayfa hatası yok; istekte `material_ids: [d_mock_1, d_mock_2]` | `e2e/test_ui.py::test_open_recognition_dynamic_names` | mock | geçti |
| Sunucu kurallarının birim testleri backend PR'ında | `backend/tests/test_vision.py`: kural 1 reject (nesnede/fotoğrafta, model güveni geçersiz), kural 2 small/unsure → excluded, kural 3 ad doğrulaması (rakam/link/komut, 30 karakter), kural 4 graspable=false, kural 5 sıra ve 8 sınırı, kural 6 UNKNOWN_OBJECT, `phrase_acc` yedeği, `open_` | — | var, geçti |
| `{phrase} nesnesini` yedeği | mock'ta üretilemiyor; backend birim testinde (`test_acc_fallback_used_in_steps`) | — | birim testte geçti |
| Canlı prova: kalabalık masa fotoğrafı | — | live | **bekliyor** (fotoğraf ve ekip anahtarı gerekli) |

### Notlar

- Backend v3.1 commit'leri `feat/backend` dalında; main'e PR ile birleşmesi bekleniyor. Frontend v3.1 main'de.
- Yeni fixture: `qa/fixtures/photos/open_table.jpg` (`tools/make_photos.py`'ye `open` sahnesi eklendi; diğer görseller yeniden üretilmedi).

## Koşu 3a · Ön doğrulama (v3, F-1/F-2): `verify/integration-2` (2026-12-05)

### Ortam ve commit'ler

| Öğe | Değer |
|---|---|
| Entegrasyon dalı | `verify/integration-2`, taban `origin/main` @ `8835f826848be0a3b8b05501eb34885f6e8fad25` (PR #3 backend, #4 frontend, #5 qa birleşik) |
| Backend | main içindeki son backend commit'i `420d3fb` (`origin/feat/backend` = main) |
| Frontend | main içinde `3bb8a84` ("Listeden seç" düzeltmesi) ve `4b491e3` (README). `origin/feat/frontend` @ `127a768` main'in 2 commit önünde (`de5458c`, `127a768`), bu koşuya **dahil değil** |
| QA | main içindeki `qa/` = `qa/e2e` @ `bb7371e` (fark yok) |
| İşletim sistemi | macOS (Darwin 25.6, arm64) |
| Araçlar | Python 3.12.16, Node v26.14.0, npm 11, Playwright Chromium headless shell 159.0.8154.6 |
| Mod | Koşu 2 ile aynı: frontend üretim derlemesi, backend **APP_MODE=mock**, geçici SQLite, tek origin |

### Komutlar

```
git fetch origin
git switch -c verify/integration-2 origin/main
git checkout qa/e2e -- qa        # değişiklik yok
cd frontend && npm ci && npm run build && npm test
cd ../qa && .venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -q
```

| Adım | Sonuç |
|---|---|
| `npm ci` | geçti |
| `npm run build` | geçti: 351 kB JS, `sw.js`, `manifest.webmanifest` |
| `npm test` (frontend vitest) | 30 geçti |
| `pytest -q` (qa: api + e2e) | **161 geçti, 4 kaldı, 1 xfail** (166) |
| Ayrıntı: `pytest e2e` | 22 geçti |
| Ayrıntı: `pytest api` | 139 geçti, 4 kaldı, 1 xfail |

### Önceki bulguların durumu

| Bulgu | Durum |
|---|---|
| **F-1** "Listeden seç" malzeme listesine gitmiyor | **düzeldi**: `e2e/test_ui.py::test_risky_photo_then_manual` 4 parametrenin 4'ü geçti (unsafe/unknown/invalid/timeout) |
| **F-2** `frontend/README.md` yok | **düzeldi**: dosya var (144 satır); mock demo, canlı API entegrasyonu, telefonda deneme (tünel) ve üretim derlemesi bölümleri içeriyor |
| S-1 ilk planda 409 üretilemiyor | değişiklik yok (xfail) |

### Yeni bulgu

**Q-1 · QA oracle · Tırnakla başlayan adımlarda büyük harf.** Backend `420d3fb` ile `catalog.py` adım metninde baştaki tırnak/işaretleri atlayıp ilk harfi büyütüyor (`"bardağı kaseye koy"` → `"Bardağı kaseye koy"`). Bu, sözleşmedeki "cümlenin ilk harfini büyüt" kuralına uygun. QA oracle'ı (`qa/lib/oracle.py::tr_capitalize_first`) hâlâ yalnız `text[0]`'a bakıyor, bu yüzden beklenen adım küçük harfli kalıyor. Kalan 4 test bundan:
- `api/test_70_adaptation.py::test_known_cases[safe_-False-first0-meth_instr_put_in]`
- `api/test_70_adaptation.py::test_known_cases[pair_-False-first2-meth_instr_show]`
- `api/test_70_adaptation.py::test_adaptation_example`
- `api/test_70_adaptation.py::test_reason_after_not_done_and_unclear`

Uygulama hatası değil. Çözüm: oracle'daki `tr_capitalize_first` backend ile aynı şekilde ilk harfe (ilk `isalpha()` karakter) göre büyütmeli.

## Koşu 2 · Entegrasyon: `verify/integration` (2026-12-05)

### Ortam ve commit'ler

| Öğe | Değer |
|---|---|
| Entegrasyon dalı | `verify/integration` @ `13cc476` (yerel; push engeli, aşağıda) |
| Taban | `origin/main` @ `1aa20c79174e94d717b22863f27d1737e1b2deb6` |
| Backend | `origin/feat/backend` @ `bef26e8cc4a53c48a43b380163185cc2c13f1428` |
| Frontend | `origin/feat/frontend` @ `559b3d2a2fa96b33c08e332fadecca7041ce01d5` |
| QA | `qa/e2e` (testlerin bu commit'teki hali) |
| İşletim sistemi | macOS (Darwin 25.6, arm64) |
| Araçlar | Python 3.12.16, Node v26.14.0, npm 11, Playwright Chromium (headless shell 159) |
| Mod | Frontend `npm run build` (üretim → live API istemcisi, gerçek backend'e gider). Backend **APP_MODE=mock**, her test için geçici SQLite, `FRONTEND_DIST` ile tek origin |

Birleştirme çakışmasız oldu: `main` + `feat/backend` + `feat/frontend` + `qa/`.

### Komutlar

```
git fetch origin
git switch -c verify/integration origin/main
git merge --no-ff origin/feat/backend
git merge --no-ff origin/feat/frontend
git checkout qa/e2e -- qa
git commit -m "qa: entegrasyon için qa/ içeriği"
cd frontend; npm ci; npm run build; npm test
cd ..\backend; python -m venv .venv; .\.venv\Scripts\python -m pip install -r requirements-dev.txt
cd ..\qa; python -m venv .venv; .\.venv\Scripts\python -m pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q
```

| Adım | Sonuç |
|---|---|
| `npm ci` | geçti |
| `npm run build` (`tsc -b && vite build`) | geçti: 351 kB JS, `sw.js`, `manifest.webmanifest` |
| `npm test` (frontend vitest) | 30 geçti |
| `python -m pytest -q` (qa: api + e2e) | **161 geçti, 4 kaldı, 1 xfail** |

### Arayüz kontrolleri (Playwright, 390 px, ayrı öğretmen ve veli bağlamları; backend mock)

| Kontrol | Durum |
|---|---|
| QR bağlantısı `/kayit?davet=…` davet alanını dolduruyor; kayıt → yedek kod kartı → ön tanıma (7 soru, onaysız "Başlayalım" kapalı) → özet → ana sayfa | geçti |
| Profil'den çıkış → yedek kodla girişte `/ebeveyn` | geçti |
| Elle `/kayit`: alan boş; hatalı davet kodunda hata, sayfada kalıyor | geçti |
| Ön tanıması eksik veli `/ebeveyn` → `/tanisma` | geçti |
| Kamera girişinde `capture="environment"`, galeri girişinde `capture` yok; `accept` jpeg/png/webp | geçti |
| Düğme yolu: kamera → Malzemeleri bul → onay → "Ver" yönergesi → Yardımla yaptı → Kaydedildi, `analysis_source: parent`, "Bu hafta 1 etkinlik"; tarayıcı Geri yeni kayıt göndermiyor; öğretmen panelinde kayıt | geçti |
| Veli ve öğretmen haftalık raporu aynı | geçti |
| Not yolu: galeri (PNG) → "Kendi cümlelerimle anlatayım" → mikrofon (sahte SpeechRecognition) → metin alana geldi → Öğretmene gönder, `analysis_source: mock`, gözlem hapı ve otomatik özet görünüyor; öğretmen panelinde gözlem | geçti |
| Sesle anlatım ağ kaydı: `/parent/attempts` yalnız JSON `{plan_id, note}`; ses içerik türü yok; multipart yalnız `/parent/analyses` | geçti |
| `X-Test-Fault: spark_timeout` ile not → "Notunuz kaydedildi, otomatik özet oluşturulamadı" | geçti |
| Makaslı foto: "… güvenlik için etkinliğe alınmadı" | geçti |
| GIF 415 ve çözülemeyen 5 MiB üstü dosya 413 → fotoğraf ekranında hata | geçti |
| Çözülebilen 5 MiB üstü foto istemcide küçültülüp gönderiliyor (sunucu 200) | geçti |
| "Malzemeyi elle seç" → katalog → plan (`analysis_id: null`, `G_ONLY_ELIGIBLE`) | geçti |
| Riskli foto (unsafe/unknown/invalid/timeout) → doğru mesaj, görsel kaldırıldı, "Yeniden çek" ve "Listeden seç" var | geçti |
| Riskli foto sonrası **"Listeden seç" → malzeme listesi** | **kaldı (F-1)** |
| Başka yöntem dene: safe_ → "Kaseye koy", aynı hedef, istekte `exclude_method_id` | geçti |
| pair_ + 1 deneme: "Bu malzemelerle başka uygun yöntem yok", mevcut plan ve "Etkinliği bitirdik" duruyor | geçti |
| "Kaydet" çift tıklamada tek istek | geçti |
| Öğretmen: Davet penceresinde kod ve QR; veliye not → velinin ana sayfasında "Öğretmeninden not" | geçti |
| Çerez silinince yenileme `/giris` | geçti |
| Service worker önbelleğinde `/api/` girdisi yok | geçti |
| Paket taraması: `sk-or-…`, `OPENROUTER_API_KEY`, Bearer belirteci yok | geçti |

### Bulgular (rol sahiplerine)

**F-1 · Frontend · "Listeden seç" malzeme listesine gitmiyor.**
- Dosya: `frontend/src/pages/PhotoRetry.tsx` (koruma satırı `if (!flow.retryReason) return <Navigate to="/ebeveyn/fotograf" replace />;` ve `manual()`).
- Adımlar: veli girişi → Galeriden yükle `unsafe_table.jpg` (ya da `unknown_`, `invalid_`, `timeout_`) → "Malzemeleri bul" → "Fotoğraf kullanılamadı" ekranı → "Listeden seç".
- Gözlenen: `/ebeveyn/fotograf` açılıyor ("Neleri kullanabiliriz?"), veli bir kez daha "Malzemeyi elle seç"e basmak zorunda kalıyor.
- Beklenen: doğrudan `/ebeveyn/etkinlik`, "Malzemeleri seç" başlığı ve katalog listesi (`analysis_id: null`).
- Olası neden: `manual()` önce `retryReason: null` yazıp sonra `/ebeveyn/etkinlik`'e gidiyor. Aynı render'da sayfanın kendi `<Navigate to="/ebeveyn/fotograf">` koruması çalışıp bu gezintiyi eziyor.
- Test: `qa/e2e/test_ui.py::test_risky_photo_then_manual` (4 parametre).

**F-2 · Frontend · `frontend/README.md` yok.** Görev dosyası mock demo, canlı API entegrasyonu ve üretim derlemesi komutlarının bu dosyaya yazılmasını istiyor. `559b3d2` commit'inde dosya yok.

**S-1, S-2, S-3:** Koşu 1'deki gibi, değişiklik yok.

### Push durumu

`git push -u origin qa/e2e` başarısız oldu: `fatal: could not read Username for 'https://github.com': Device not configured`. Bu makinede GitHub kimlik bilgisi yok. `qa/e2e` ve `verify/integration` dalları yalnız yerelde duruyor.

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
