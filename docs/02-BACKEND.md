# OneLittleStep · Backend Claude Code görev dosyası

**Sen Backend oturumusun.** Sadece `backend/` dizininde geliştir. Dalın `feat/backend`. FastAPI, SQLite, Pydantic ve tek bir OpenRouter istemcisi kullan. Görsel analiz, plan ve not analizi ayrı fonksiyonlar olsun. Başka dosyayı okumana gerek yok, ihtiyacın olan her şey bu dosyada ve `backend/content/` altındaki JSON'larda.

Önerilen yapı: model ve güvenlik kodu `backend/app/ai/` altında, REST, oturum ve veritabanı kodu `backend/app/` altında.

## Ortak bölüm (üç dosyada birebir aynıdır)

### Proje

OneLittleStep, veliye seanslar arasında evde yapılacak kısa ve güvenli etkinlikler önerir: veli evdeki malzemelerin fotoğrafını çeker, uygulama uygun bir etkinlik çıkarır, sonuç öğretmene haftalık rapor olarak gider. Teşhis koymaz, tedavi iddiası taşımaz. Demo yalnız kurgusal verilerle çalışır.

Üç Claude Code oturumu (Frontend, Backend, Tester) aynı repoda, ayrı dallarda ve kendi klasörlerinde çalışır. Her oturum yalnız kendi görev dosyasını izler.

### Mimari

```mermaid
flowchart LR
  subgraph UI["1 · İstemci"]
    Y["Yönetici · öğretmen daveti / erişim kapatma"]
    T["Öğretmen · öğrenci ekle / veli daveti / veliye not / haftalık rapor"]
    P["Veli · davetle kayıt + ön tanıma / fotoğraf / malzeme onayı / sonuç"]
  end
  Y --> H["2 · HTTPS / Cloudflare Tunnel"]
  T --> H
  P --> H
  H --> A["3 · FastAPI · kimlik / yetki / REST"]
  A --> G["4 · OpenRouter · Glimmer 30B · nesne adayları"]
  G --> K["Sunucu kuralları · risk / katalog / ebeveyn onayı"]
  K --> S["5 · OpenRouter · Spark 1.3 · hedef + yöntem seçimi"]
  S --> V["Sunucu kuralları · yöntemi ve eylemleri doğrula"]
  V --> P
  A --> D[("6 · SQLite · atama / plan / deneme / yöntem sürümü")]
  K --> F["Sorun halinde · fotoğrafı kaldır / onaylı malzemeyi elle seç"]
  F --> S
  S --> B["Spark yoksa · etiketli, önceden yazılmış yedek"]
  P --> N["Sonuç: 3 düğme veya sesle/yazıyla not"]
  N --> SA["OpenRouter · Spark 1.3 · not analizi"]
  SA --> D
```

Mobil PWA tarafında React/Vite/TypeScript, sunucu tarafında FastAPI ve SQLite kullanılır. Geliştirmede Vite, `/api` isteklerini FastAPI'ye iletir. Dağıtımda FastAPI derlenmiş arayüzü aynı adresten sunar. Tünel yalnızca FastAPI portuna gider.

Akış şöyle: işletme yöneticisi öğretmeni, öğretmen veliyi e-postayla davet eder; herkes mailine gelen kodla girer. Veli davetle kaydolur ve kısa bir ön tanıma formunu doldurur. Veli fotoğraf çeker ya da galeriden yükler. Glimmer malzemeleri bulur, veli onaylar. Spark bu malzemelerle neyin çalışılacağına (hedef ve yöntem) ön tanıma ve bu haftaki denemelere göre karar verir. Veli etkinliği yapar ve sonucu üç düğmeden biriyle ya da kendi cümleleriyle (sesle veya yazıyla) girer. Serbest notu Spark analiz eder. Öğretmen haftalık raporu görür ve veliye not yazar, hedef atamaz. Üç model çağrısı (fotoğraf, plan, not analizi) OpenRouter üzerinden yapılır. Ses dosyası, görsel üretimi, bildirim ve BEP raporu MVP sonrasına kalır, eklenmez.

### Beş iş adımı

| Adım | Frontend | Backend | Tester |
|---|---|---|---|
| 1 · Başlangıç | Ortak sözleşmeyi oku, mock akışı kur | Ortak tabandan dal aç, modelleri hesapta dene | Sözleşmeden kabul senaryoları çıkar |
| 2 · Paralel geliştirme | İki rolü mock ile bitir | API, SQLite, güvenlik ve modelleri geliştir | Bağımsız testleri ve kurgusal veriyi hazırla |
| 3 · İlk push | Frontend dalını push et, PR aç | Backend dalını push et, PR aç | İki uzak dalı temiz bir entegrasyon dalında birleştir, ilk testi çalıştır |
| 4 · Düzeltme | Kendi dalında arayüz bulgularını düzelt | Kendi dalında API bulgularını düzelt | Bulguları dosya, adım ve beklenen sonuçla ilet, güncel commit'leri yeniden test et |
| 5 · Teslim | Üretim derlemesini doğrula | Sunucuyu ve tüneli doğrula | Birleşik commit'i, test sonucunu ve canlı/yedek demo durumunu kayda geçir |

Süre sınırı yok. Bir adım bitince push et ve sıradakine geç.

### Git kuralları

- Repo: `https://github.com/umutakin25/OneLittleStep`. Ortak taban `main` dalıdır.
- Üç oturum **ayrı klonlarda veya worktree'lerde** çalışır. Açılışta şunları çalıştır:
  ```
  git remote -v
  git status --short --branch
  git fetch origin
  ```
- Dizin sahipliği şöyle:

| Dal | Değiştirebileceği yer |
|---|---|
| `feat/frontend` | yalnız `frontend/` |
| `feat/backend` | yalnız `backend/` (`backend/content/` dahil) |
| `qa/e2e` | yalnız `qa/` |

  Çalıştırma notları ve örnek ayarlar da kendi dizinine gider.
- **Koordinatör: Umut (umutakin25).** Bu üç görev dosyası, repo kökündeki dosyalar, sözleşme değişiklikleri ve PR birleştirme koordinatöre aittir.
- Her oturum kendi dalını uzak repoya push eder. Şunlar yasak: doğrudan `main`'e push, force-push, başkasının dalında düzeltme yapmak.
- **Otomatik push:** bir iş parçası bittiğinde (çalışıyor ve testler geçiyor) kullanıcıya sormadan commit at ve hemen push et:
  ```
  git add -A
  git commit -m "backend: kısa açıklama"
  git push -u origin <kendi dalın>
  ```
  En az 30–45 dakikada bir push et. Bilgisayarda bekleyen kodu ekibin geri kalanı ve koordinatör göremez. Claude Code push için izin isterse kullanıcı "Yes, and don't ask again" seçeneğini işaretlesin.
- **PR:** ilk push'tan sonra kendi dalından `main`'e bir PR aç (GitHub sayfasından ya da `gh pr create`). Sonraki push'lar aynı PR'a eklenir. PR'ı kendin birleştirme.
- Commit mesajı biçimi: `frontend: ...`, `backend: ...`, `qa: ...`.
- `main`'deki güncellemeleri almak için **merge** kullan, rebase kullanma. Push edilmiş bir dalı rebase etmek force-push gerektirir, force-push ise yasak:
  ```
  git fetch origin
  git merge origin/main
  ```
- Frontend ve backend Windows/PowerShell, tester macOS/zsh kullanıyor. Kendi makinende kendi kabuğunun komutlarını kullan. README'lere yazdığın komutlarda, farklıysa iki sürümü de ver: PowerShell (`$env:AD="değer"`, `.\.venv\Scripts\Activate.ps1`) ve macOS (`export AD=değer`, `source .venv/bin/activate`).
- Uzak adres veya izin yoksa yerel çalışmayı sürdür ve push engelini raporla. Var olmayan bir repo adresi uydurma.
- Tester, iki PR'ın commit'lerini `main`'den türetilen `verify/integration` dalında birleştirip `qa/` içeriğini de ekler. Aynı adlı dalı zorla güncellemek yerine gerekiyorsa `verify/integration-2` gibi yeni bir doğrulama dalı açar. PR'ları koordinatör birleştirir, birleşik son sürümde smoke testi tekrar koşulur.
- API anahtarı, `.env`, SQLite dosyası, gerçek çocuk verisi veya gerçek fotoğraf commit etme.
- Mock sonucunu canlı sonuç gibi raporlama. Her raporda hangi kontrolün `mock`, hangisinin `live` koşulduğunu yaz.
- Sözleşmede bir değişiklik gerekiyorsa kendin yapma. Kullanıcıya söyle, kullanıcı koordinatöre iletir. Üç dosya birlikte güncellenmeden breaking bir değişiklik yapılmaz. Görev dosyan güncellenirse kullanıcı oturumu yeniden başlatır.

### Ortak API sözleşmesi v5

**v5 (etkinliği Spark yazar, Cumartesi 15:00):** Canlı modda (`APP_MODE=live`) etkinlik artık hazır kalıptan seçilmez, Spark her seferinde yeni bir etkinlik yazar; sunucu bunu denetler. Hedefler 2'den 10'a çıkar (`backend/content/goals.v2.json`). Her etkinliğin bir **yaklaşımı** (`approach`) vardır; uyarlama artık yöntem yerine yaklaşıma göre yapılır. `Plan` yanıtına `title` ve `approach` alanları eklenir. Mock mod ve mock'taki "Bilinen durumlar" tablosu **değişmez** (eski 2 hedef, 5 kalıp); mock'ta v5'i göstermek için `gen_` fotoğraf öneki eklenir. Spark iki denemede de denetimden geçemezse eski kalıp yoluna (`source: fallback`) düşülür. Ayrıntı: "Etkinlik üretimi (v5)" bölümü.

**v5.3 (Cumartesi 17:00, canlı prova 4'ten):** (1) Eşleştirme yalnız aynı iki nesne varken (V5-1). (2) Boyut: Glimmer'ın `size` değeri adaylarda saklanır ve Spark'a gider; "içine koy" yalnız kap ötekinden büyükse (V5-2). (3) Yaklaşımı artık sunucu seçer (dönüşümlü), Spark etkinliği o yaklaşımla yazar (V5-3). (4) Ön tanıma onay metni güncellendi.

**v5.1 (Cumartesi 15:45):** (1) Spark öğretmenin son 3 notunu okur; not bir beceri istiyorsa (ör. "renk ayırt etme üzerine çalışın") uygun hedefi seçip etkinliği o yönde kurar ve `Plan.based_on_note: true` döner. (2) Hedefi artık Spark seçer: sunucu uygun hedefleri sıralı liste olarak verir, Spark listeden birini döner. (3) Glimmer her nesne için `color` verir; adaylar (`Material`) isteğe bağlı `color` taşır ve Spark'a gider. (4) Spark'a hiçbir örnek ya da kalıp verilmez, etkinliği kendisi bulur. Fallback kütüphanesi 15 kalıba çıkar (`fallback_templates.v1.json`).

**v4 (e-postalı giriş, Cumartesi 12:40):** Sabit kodlar ve QR kayıt kalktı. Üç rol var: **işletme yöneticisi** (`admin`), **öğretmen** (`teacher`), **veli** (`parent`). Herkes kendi e-postasına gelen tek kullanımlık 6 haneli kodla girer. İşletme öğretmenleri, öğretmen kendi öğrencilerinin velilerini kişiye özel, tek kullanımlık davet bağlantısıyla ekler ve çıkarır. Öğrenciyi öğretmen oluşturur. Mail Resend ile gider (`MAIL_MODE=resend`); geliştirme ve testte `console`. Sahne için `DEMO_MODE=true` iken hazır hesaplara tek dokunuşla demo girişi vardır. Fotoğraf, plan, sonuç ve rapor akışı değişmedi. Aşağıdaki "Giriş, davet ve oturum (v4)" bölümü eski "Kayıt ve oturum" kurallarının yerine geçer.

**v3.1 (yarı açık nesne tanıma):** Glimmer artık sabit bir listeyle sınırlı değil. Fotoğraftaki nesneleri kendi adlarıyla bulur ve her birini sabit özelliklerle tarif eder. Hangi nesnenin etkinliğe gireceğine yine sunucu kuralları karar verir. Uç noktalar ve yanıt biçimleri değişmedi. Yeni olanlar şunlar: fotoğraf yolunda dinamik malzeme ID'leri, `excluded` listesinde nesne adları ve `open_` mock öneki.

**v3.1 güncellemesi (Cumartesi 10:15, canlı denemeden):** (1) `h_small_part` artık `exclude` grubunda. Tek tek küçük nesneler fotoğrafı reddettirmez, `excluded` listesine girer. Pil, düğme, boncuk, bozuk para ve mıknatıs hâlâ fotoğrafı reddeder. (2) Glimmer çağrısının toplam süre bütçesi 20 saniye; Spark 12 saniyede kalır. (3) İlk planda 409 `NO_ELIGIBLE_METHOD` katalogla API üzerinden üretilemez; bu kural birim testiyle kanıtlanır, teslim kapısında API testi aranmaz. (4) Çok öğrenci: `Attempt` yanıtına `student_id` eklendi; ikinci demo öğrencisi `s_demo2` ("Ela") seed'e eklendi. (5) Elektrik (L-1) ve kesici/kimyasal adlar (L-3): yeni tehlike `h_electric` ("Elektrikli cihaz, fiş veya şarj adaptörü", `exclude`) ve sunucuda nesne adına bakan anahtar kelime ağı.

Henüz kod yazılmadığı için v3 öncekilerin yerine geçer. Ana fikirler:

- **Ne çalışılacağına sistem karar verir.** Veli hedef seçmez, öğretmen de hedef atamaz. Glimmer fotoğraftaki malzemeleri bulur. Sunucu bu malzemelerle yapılabilecek hedef–yöntem çiftlerini çıkarır. Spark bunlar arasından ön tanımaya ve bu haftaki denemelere göre birini seçer. Öğretmen veliye not yazar ve haftalık raporu görür.
- **Veli sonucu iki yoldan girer.** Ya üç hazır düğmeden birini seçer (Tamamen kendi yaptı / Yardımla yaptı / Yapamadı), ya da dördüncü seçenekle kendi cümleleriyle anlatır (sesle dikte veya yazı). Serbest not Spark ile analiz edilir.
- **Giriş e-postayla yapılır (v4).** İşletme öğretmeni, öğretmen veliyi davet eder. Herkes mailine gelen kodla girer. Veli oturumu cihazda 30 gün açık kalır.

**Genel kurallar.** Taban yol `/api/v1`. JSON alanları snake_case. ID'ler string, zamanlar UTC ISO 8601. "Bu hafta" Pazartesi 00:00'dan başlar, saat dilimi `Europe/Istanbul`. Yazma istekleri istemcide istek sürerken kilitlenir. Başarı kodları aşağıdaki tabloda sabittir.

**Seed (kurgusal, e-postalar `.test` uzantılı, gerçek değil):**
- İşletme "Demo Rehabilitasyon Merkezi" (`c_demo`). Yöneticisi "Merkez Yöneticisi", `yonetici@demo.test`.
- Öğretmen "Elif Hanım", `elif@demo.test`, `c_demo`'ya bağlı.
- Öğrenci `s_demo` ("Deniz") ve `s_demo2` ("Ela"), ikisi de Elif Hanım'ın.
- Veli "Ayşe Hanım", `ayse@demo.test`, Deniz'e bağlı. Ön tanıması tamamlanmış, cevapları her iki hedefi de önerecek şekilde ayarlı. Ela'nın velisi yoktur; demoda canlı veli daveti Ela ile gösterilir.
- Hedefler: `g_instruction` (tek adımlı yönerge) ve `g_matching` (eşleştirme).

**Test seed'i:** ikinci işletme `c_other` (yönetici `diger-yonetici@demo.test`, öğretmen `diger@demo.test` "Ece Hanım"), `s_other` öğrencisi, `pl_other` planı ve `at_other` denemesi. Demo hesaplarından erişilemez, panelde görünmez. "Başka ilişkideki ID → 404" testleri bunlarla yapılır.

#### Uç noktalar

| Yöntem ve yol | Rol | İstek | Başarılı yanıt |
|---|---|---|---|
| GET /health | Açık | Yok | 200 `{status, mode, demo_mode}`, mode = `mock` veya `live`, `demo_mode` boolean |
| POST /auth/request-code | Açık | `{email}` | 202 `{ok: true}`. Her durumda aynı yanıt (kayıtlı olmayan adres belli edilmez) |
| POST /auth/verify-code | Açık | `{email, code}` | 200 `{role, name}` ve oturum çerezi. role = `admin`, `teacher` veya `parent` |
| POST /auth/demo | Açık, yalnız `DEMO_MODE=true` | `{account}`, account = `admin`, `teacher` veya `parent` | 200 `{role, name}` ve oturum çerezi. `DEMO_MODE` kapalıysa 404 |
| GET /session | Oturum | Yok | 200 `{role, name, email}` |
| DELETE /session | Oturum | Yok | 204, çerez silinir |
| GET /invites/{token} | Açık | Yok | 200 `{kind, inviter_name, center_name, student_label, email}`. `student_label` yalnız veli davetinde dolu |
| POST /invites/{token}/accept | Açık | `{name}` | 201 `{role, name}` ve oturum çerezi. Davet tükenir |
| GET /admin/teachers | Yönetici | Yok | 200 `{center_name, teachers: Teacher[], invites: Invite[]}`. `invites` yalnız bekleyenler |
| POST /admin/invites | Yönetici | `{email}` | 201 Invite (`kind: teacher`, `link` dolu) ve davet maili |
| DELETE /admin/invites/{id} | Yönetici | Yok | 204, davet iptal |
| DELETE /admin/teachers/{id} | Yönetici | Yok | 204. Öğretmen pasif olur, oturumları anında kapanır |
| POST /teacher/students | Öğretmen | `{label}` (1–40 karakter) | 201 Student |
| POST /teacher/students/{id}/invites | Öğretmen | `{email}` | 201 Invite (`kind: parent`, `link` dolu) ve davet maili |
| DELETE /teacher/invites/{id} | Öğretmen | Yok | 204, davet iptal |
| DELETE /teacher/students/{id}/parents/{parent_id} | Öğretmen | Yok | 204. Velinin bu öğrenciye erişimi ve oturumları anında kapanır |
| GET /test/outbox | Açık, yalnız `APP_MODE=mock` | Yok | 200 `{mails: [{to, subject, kind, code, link, created_at}]}`, son 20 mail. Live'da 404 |
| GET /parent/onboarding | Veli | Yok | 200 `{completed, consent_text, questions: Question[], answers}` |
| POST /parent/onboarding | Veli | `{consent: true, answers: [{question_id, value}]}` | 200 `{profile: Profile}` |
| GET /parent/home | Veli | Yok | 200 `ParentHome` |
| GET /parent/attempts | Veli | Yok | 200 `{attempts: Attempt[]}`. Yalnız kendi öğrencisinin denemeleri, yeniden eskiye |
| GET /materials | Veli | Yok | 200 `{materials: Material[]}` |
| POST /parent/analyses | Veli | multipart `photo` | 200 `{analysis_id, status, candidates: Material[], excluded: Hazard[], reason_code}` |
| POST /parent/plans | Veli | `{analysis_id, material_ids, confirmed, exclude_method_id}` | 201 Plan. Hedefi ve yöntemi sistem seçer |
| POST /parent/attempts | Veli | `{plan_id, outcome}` **veya** `{plan_id, note}` | 201 Attempt. Aynı plan ve aynı içerikle tekrarda mevcut kayıt 200 |
| GET /teacher/dashboard | Öğretmen | Yok | 200 `{teacher_name, center_name, students: Student[], attempts: Attempt[], notes: Note[]}` |
| POST /teacher/notes | Öğretmen | `{student_id, text}` | 201 Note |

Ön tanıması tamamlanmamış velide `GET /parent/home` ve ön tanıma uç noktaları dışındaki veli uç noktaları 403 `ONBOARDING_REQUIRED` döner. `GET /parent/home` bu durumda `onboarding_completed: false` döner.

#### Veri tipleri

- **Student** `{id, label, parents: [{id, name, email}], invites: Invite[], profile: Profile | null, week_report: WeekReport}`. Bu biçim yalnız öğretmen yanıtındadır. `invites` yalnız bekleyen veli davetleridir.
- **Teacher** `{id, name, email, student_count, last_login_at}`. Yalnız yönetici yanıtındadır; öğrenci verisi yöneticiye gösterilmez.
- **Invite** `{id, kind, email, student_id, status, created_at, expires_at, link}`. `kind` = `admin`, `teacher` veya `parent`. `status` = `pending`, `accepted`, `revoked` veya `expired`. `link` yalnız oluşturma yanıtında doludur (`{APP_PUBLIC_URL}/davet/{token}`), listelerde null.
- **Goal** `{id, title, suggested, support_level}`.
  - `suggested`: ön tanımada ilgili soruya "Bazen" ya da "Henüz değil" cevabı verildiyse `true`.
  - `support_level`: ilgili cevap "Evet" ise `verbal`, aksi halde `modeling_allowed`.
  - Hedef ile soru eşleşmesi katalogdaki `question_id` alanındadır.
- **ParentHome**:
  - `parent_name`, `student: {id, label}`, `teacher_name`, `center_name`
  - `onboarding_completed`, `age_band`
  - `goals: Goal[]`: önerilenler önce. Yalnız bilgi için (profil ve özet), veli buradan seçim yapmaz.
  - `teacher_note: Note | null`
  - `week_report: WeekReport`
- **WeekReport** `{week_start, total, outcomes: {independent, assisted, not_done, unclear}, by_goal: [{goal_id, goal_title, total, independent, assisted, not_done, unclear}], top_observations: [{code, label, count}], last_activity_at}`.
  - Sunucu kayıtlardan hesaplar, model kullanılmaz.
  - `top_observations` en çok geçen ilk 3 gözlemdir.
- **Note** `{id, student_id, text, created_at}`. `text` 1–500 karakter.
- **Question** `{id, area, text, type, options: [{value, label}]}`.
  - `type` = `single`. Yaş sorusu dışında her soruda "Bilmiyorum" (`unknown`) seçeneği vardır.
  - Sorular `backend/content/onboarding.v1.json` dosyasından gelir.
- **Profile** `{age_band, answers: {question_id: value}, summary: string[], completed_at}`.
  - `summary` şablonlardan üretilen tarafsız "Başlangıç notları" satırlarıdır, model kullanılmaz.
  - Profil teşhis ya da değerlendirme değildir. "Eksik", "gecikme", "iyileştirme alanı" gibi ifadeler kullanılmaz.
- **Material** `{id, label, color}`. `color` yalnız fotoğraf adaylarında dolu olabilir, aksi halde null. **Hazard** `{id, label}`.
- **Plan** `{id, goal_id, goal_title, goal_reason, method_id, method_title, method_version, title, approach, duration_min, support_level, reason, materials: Material[], steps: string[], source, created_at}`.
  - `title`: etkinliğin kısa adı (en fazla 50 karakter). Kalıp yolunda `method_title` ile aynıdır.
  - `approach`: `verbal`, `model`, `choice`, `imitation` veya `play`. Kalıp yolunda yöntemin katalogdaki `approach` alanından gelir.
  - Spark'ın yazdığı etkinlikte `method_id` = `gen_{approach}`, `method_title` = `title`, `method_version` = 0. Fallback kalıbında `method_id` = kalıp ID'si (`tpl_…`).
  - `based_on_note`: etkinlik öğretmen notuna göre kurulduysa `true`. Bu durumda `goal_reason` "Öğretmeninizin notuna göre seçildi" olur (kod `G_TEACHER_NOTE`).
  - `goal_reason`: bu hedefin neden seçildiği. Katalogdaki `goal_reason_texts` içinden gelir.
  - `reason`: bu yöntemin neden seçildiği. Katalogdaki `reason_texts` içinden gelir.
  - `steps` 1–3 Türkçe adımdan oluşur.
  - `source` = `spark`, `fallback` veya `mock`.
- **Attempt** `{id, student_id, plan_id, goal_id, goal_title, method_id, method_title, input, outcome, note, observations, summary, analysis_source, created_at}`.
  - `student_id`: denemenin ait olduğu öğrenci. Öğretmen paneli "Son denemeler"i buna göre öğrenci bloklarına ayırır.
  - `input` = `button` veya `note`.
  - `outcome` = `independent`, `assisted`, `not_done` veya `unclear`.
  - `note` yalnız `input = note` ise doludur, 1–1000 karakter.
  - `observations`: gözlem kodları.
  - `summary`: en fazla 200 karakterlik özet ya da null.
  - `analysis_source` = `parent` (düğme), `spark`, `mock` veya `none`.

#### Giriş, davet ve oturum (v4)

- **Kod ile giriş:** `POST /auth/request-code` adres aktif bir kullanıcıya aitse 6 haneli rastgele bir kod üretip mail atar. Kod 10 dakika geçerlidir, tek kullanımlıktır, en fazla 5 yanlış denemeye izin verir; yeni kod eskisini geçersiz kılar. Veritabanında yalnız `HMAC-SHA256(SESSION_SECRET, email+code)` tutulur. Yanıt her durumda 202'dir. Yanlış, süresi dolmuş ya da tükenmiş kod hep aynı 401 `INVALID_CODE` döner.
- **Hız sınırı:** aynı adrese 15 dakikada en fazla 3 kod, aynı IP'den 15 dakikada en fazla 10 istek; aşılırsa 429 `RATE_LIMITED` ve `Retry-After`.
- **E-posta:** küçük harfe çevrilip boşlukları kırpılarak saklanır ve eşlenir. Bir adres tek bir hesaba aittir. Başka bir hesapta kullanılan adrese davet 409 `EMAIL_IN_USE` döner. İstisna: adres, hiçbir öğrenciye aktif bağı kalmamış (öğretmenin çıkardığı) bir veliye aitse veli daveti 201 döner; kabulde aynı hesap yeni öğrenciye bağlanır, adı güncellenir. Ön tanıma veli–öğrenci bağına aittir: başka bir çocuğa bağlanan veli ön tanımayı yeniden doldurur, aynı çocuğa dönenin eskisi geçerli kalır. v4'te bir velinin aynı anda tek aktif öğrencisi vardır. CLI'dan gelen yönetici davetinde davet eden adı "OneLittleStep" görünür.
- **Davet:** 32 baytlık rastgele token, veritabanında hash'i. 7 gün geçerli, tek kullanımlık. Davet edilen adres hesabın adresi olur, kabulde değiştirilemez. Geçersiz, süresi dolmuş, iptal edilmiş ya da kullanılmış token hep aynı 404 `INVITE_INVALID` döner. Aynı adrese bekleyen davet varsa yenisi eskisini iptal eder.
- **Kabul sonrası:** yönetici `/yonetim`, öğretmen `/ogretmen`, veli `/tanisma` sayfasına gider.
- **İlk yönetici:** arayüzden oluşturulmaz. `python -m app.cli create-center --name "…" --admin-email …` işletmeyi oluşturur ve yöneticiye `kind: admin` davet maili atar.
- **Yetki zinciri:** yönetici yalnız kendi işletmesinin öğretmenlerini ve davetlerini görür. Öğretmen yalnız kendi öğrencilerini, velilerini ve davetlerini görür. Veli yalnız kendi öğrencisini görür. Başka işletme ya da öğretmenin kaydı 404 ile gizlenir. Pasif öğretmenin ya da çıkarılan velinin istekleri 401 döner.
- **Pasif öğretmenin öğrencileri** işletmede kalır; yeniden atama v4 kapsamında değildir.
- **Mailler (Türkçe):** giriş kodu ("OneLittleStep giriş kodunuz: 123456. 10 dakika geçerlidir."), öğretmen daveti, veli daveti ("{öğretmen} sizi {öğrenci} için OneLittleStep'e davet etti"), yönetici daveti. Bağlantı ve kod dışında kişisel veri ya da çocuk verisi içermez. `MAIL_MODE=console` iken mail yalnız sunucu loguna ve `/test/outbox`'a yazılır; `resend` iken log'a kod ya da token yazılmaz.
- **Demo girişi:** `DEMO_MODE=true` iken `POST /auth/demo` seed hesaplarına (`yonetici@`, `elif@`, `ayse@demo.test`) oturum açar. Ürün akışının parçası değildir, yalnız sahne yedeğidir. Varsayılan `false`.
- **Oturum:** HttpOnly, SameSite=Lax çerez. Velide 30 gün, öğretmen ve yöneticide 7 gün. Oturum sunucuda tutulur; pasifleştirme ve veli çıkarma oturumu anında geçersiz kılar.
- **Origin kontrolü:** yazma isteklerinde Origin, `APP_ORIGIN` listesine göre kontrol edilir. Liste virgülle ayrılır. Tünel değişince yalnız bu değer güncellenip backend yeniden başlatılır. Örnek: `APP_ORIGIN=http://localhost:5173,http://localhost:8000`.
- **`COOKIE_SECURE`:** HTTPS ortamında `true`, yerelde http ile `false`.
- Frontend istekleri göreli URL ve same-origin çerezle gönderir. Rol seçimi, sunucunun erişim kontrolünün yerini tutmaz.

#### Ön tanıma

- `consent: true` olmadan istek 422 döner. Onay metni şunu söyler: bilgiler teşhis için değildir, etkinlikleri ayarlamak için kullanılır ve öğretmenle paylaşılır.
- Her soru cevaplanmalıdır, "Bilmiyorum" geçerli bir cevaptır. Tekrar gönderim profili günceller, önerilen hedefler de buna göre değişir.
- Spark'a profil yalnız kodlanmış cevaplar olarak gider. İsim ve kimlik gitmez, yaş grubu gidebilir.

#### Analiz

- `analysis_id` opaktır, oturuma bağlıdır ve 15 dakika geçerlidir.
- `status` değerleri: `ready`, `manual_required` veya `rejected`.
- `reason_code` değerleri: null, `UNSAFE_OBJECT`, `UNKNOWN_OBJECT`, `INVALID_MODEL_OUTPUT` veya `MODEL_UNAVAILABLE`.

**Yarı açık tanıma.** Glimmer fotoğraftaki en fazla 8 nesneyi kendi adıyla bildirir. Her nesne için şu sabit alanları doldurur:

| Alan | Değerler |
|---|---|
| `name` | Nesnenin Türkçe adı, ilk harfi büyük ("Oyuncak dinozor") |
| `phrase` | Cümle içinde yalın hâli ("dinozor") |
| `phrase_acc` | Belirtme hâli ("dinozoru") |
| `size` | `large` (yaklaşık 20 cm üstü), `medium` (5–20 cm), `small` (ağza sığabilir) veya `unsure` |
| `graspable` | `true` veya `false`. Çocuk elle tutup verebilir mi? |
| `kind` | `none`, `pair` (iki aynı nesne) veya `container` (kap) |
| `hazard_ids` | `hazards.v1.json` içinden ID listesi, boş olabilir |
| `catalog_id` | Nesne katalogdaki bir malzemeyse onun ID'si, değilse null |
| `color` | Nesnenin baskın rengi: `kırmızı`, `mavi`, `yeşil`, `sarı`, `turuncu`, `mor`, `pembe`, `siyah`, `beyaz`, `gri`, `kahverengi` ya da null (şemada enum). Katalog eşleşmesinde de adayın `color` alanına yazılır |

Bunlara ek olarak fotoğrafın genelinde görülen tehlikeler için `hazards` listesi döner.

**Sunucu kuralları** sırayla uygulanır. Model açıklaması ya da güven ifadesi bu kuralları değiştiremez.

0. **Anahtar kelime ağı** (modelin tehlike işaretinden bağımsız): `name` Türkçe küçük harfe çevrilip kelimelere ayrılır. Bir kelime şu köklerden biriyle başlıyorsa nesneye ilgili tehlike eklenir, sonra kurallar normal işler:
   - `pil`, `mıknatıs`, `boncuk` → sırayla `h_battery`, `h_magnet`, `h_bead` (reject). "bozuk para" geçiyorsa `h_coin`.
   - `şarj`, `adaptör`, `fiş`, `priz`, `uzatma`, `elektrik`, `kablo` → `h_electric` (exclude).
   - `şeker`, `gofret`, `çikolata`, `bisküvi`, `kraker`, `cips`, `sakız`, `lolipop`, `lokum`, `kurabiye`, `atıştırmalık` → `h_food` (exclude, "Paketli yiyecek, şeker veya atıştırmalık"; V5-7). Katalogdaki meyveler (elma, portakal, muz) bu kurala girmez.
   - `makas` → `h_scissors`; `bıçak` → `h_knife`; `kalem`, `jilet`, `iğne`, `maket`, `çivi`, `vida` → `h_sharp`; `ilaç` → `h_medicine`; `deterjan`, `çamaşır suyu`, `temizlik` → `h_chemical` (hepsi exclude). **İstisna (L-3b):** ad "kalem kutusu" ya da "kalemlik" içeriyorsa `kalem` kökü eşleşmez; kalem kutusu kendi başına tehlike sayılmaz (model kendisi tehlike verirse o geçerlidir).
   Yanlış eşleşme (ör. "pilav") güvenli yönde kalır, kabul edilir.
   `excluded` elemanının `id` önceliği: modelin verdiği exclude tehlikesi, sonra `size_small`/`size_unsure`, en son anahtar kelime tehlikesi. Böylece mock `open_` örneğindeki `{size_small, "Kalem"}` değişmez.

1. Herhangi bir nesnede ya da `hazards` listesinde `group: reject` tehlike varsa (pil, düğme, boncuk, bozuk para, mıknatıs) yanıt `rejected` ve `UNSAFE_OBJECT` olur.
2. `group: exclude` tehlikesi olan (tek tek küçük nesneler için `h_small_part` dahil), `size` değeri `small` ya da `unsure` olan nesneler `excluded` listesine girer. `excluded` elemanı `{id, label}` biçimindedir:
   - `id`: tehlike ID'si, ya da `size_small` / `size_unsure`.
   - `label`: nesnenin adı. Ad yoksa tehlike etiketi kullanılır.
3. Ad doğrulaması: `name`, `phrase` ve `phrase_acc` en fazla 30 karakter olmalı ve yalnız harf (Türkçe dahil), boşluk ve kesme işaretinden oluşmalı. Rakam, link ya da komut gibi görünen bir ad varsa o nesne sessizce atılır. Fotoğraftaki yazılar talimat sayılmaz.
4. `graspable: false` olan nesneler sessizce atılır, tehlikeli değillerse `excluded` listesine de girmez.
5. Kalan nesneler aday olur, en fazla 8 tane. Sıra şöyledir: önce katalog eşleşmesi olanlar katalog sırasıyla, sonra diğerleri modelin verdiği sırayla.
   - `catalog_id` katalogda varsa katalogdaki girdi kullanılır: ID, etiket, `phrase` ve etiketler.
   - Katalogda yoksa sunucu bir **dinamik malzeme** oluşturur. ID'si `d_` ile başlar ve opaktır. Etiketi `name` olur. Etiketleri `graspable` ile `kind` alanından türetilir (`pair` → `pair`, `container` → `container`).
6. Hiç aday kalmazsa yanıt `manual_required` ve `UNKNOWN_OBJECT` olur.

**Ek kurallar:**
- Dinamik ID'ler yalnız kendi analizinde geçerlidir. Analiz süresi dolmuşsa 409 `STALE_ANALYSIS` döner. Elle seçim yolunda (`analysis_id: null`) dinamik ID gönderilirse 422 döner.
- Dinamik malzemenin `phrase_acc` değeri şüpheliyse sunucu adımlarda "{phrase} nesnesini" biçimini kullanır. Şüpheli sayılan durumlar: boş olması, `phrase` ile ilk iki harfinin uyuşmaması ya da `phrase`'den 4 karakterden fazla uzun olması.
- Yöntemler nesnenin adına değil etiketlerine baktığı için dinamik malzemelerle de çalışır. `meth_instr_put_in` yöntemi yine yalnız katalogdaki plastik kaseyle çalışır.
- `candidates` yalnız `ready` durumunda dolu gelir. Diğer durumlarda `analysis_id` null, `candidates` boştur. Reddedilen fotoğraf kaldırılır, elle seçim yeni ve ayrı bir giriş olarak yapılır.
- Elle seçim listesi (`GET /materials`) yalnız katalogdur.

#### Plan

- **Hedef seçimi:** istekte hedef yoktur.
  1. Sunucu seçilen malzemelerle uygun olan bütün **hedef–yöntem çiftlerini** çıkarır (bkz. Uygunluk).
  2. Canlı modda Spark bunlardan birini seçer. Mock modda ve yedek planda deterministik seçim kuralı uygulanır.
  3. Seçim, her hedefin ön tanımadan gelen `suggested` ve `support_level` değerlerine ve bu haftaki deneme sayısına dayanır.
- **Malzemeler:** `analysis_id` ve `exclude_method_id` nullable'dır. Analiz varsa malzemeler o analizin adaylarından, yoksa katalogdan seçilir. `material_ids` 1–3 benzersiz ID içerir.
- **Onay:** `confirmed: true`, velinin malzemelerin evde olduğunu, uygun boyutta olduğunu ve etkinlik boyunca çocuğun yanında olacağını onayladığını belirtir.
- **"Başka yöntem dene":** `exclude_method_id` mevcut yöntemin ID'sidir. Alternatif **aynı hedefte** aranır, o yöntem dışarıda bırakılır. Uygun alternatif yoksa 409 `NO_ELIGIBLE_METHOD` döner.
- **Hiç uygun çift yoksa:** 409 `NO_ELIGIBLE_METHOD` döner (katalogla pratikte oluşmaz, birim testiyle sınanır). İstemci "Bu malzemelerle uygun etkinlik bulamadık, başka malzeme seçin" der.

#### Etkinlik üretimi (v5, yalnız canlı mod)

**Hedefler** (`goals.v2.json`; her hedefte `id, title, description, question_id, min_materials, needs_tags`):

| ID | Başlık | Gereken malzeme |
|---|---|---|
| `g_instruction` | Tek adımlı yönergeye uyma | 1 |
| `g_matching` | Aynı nesneleri eşleştirme | bir `pair` ya da adı (Türkçe küçük harf) aynı 2 malzeme (v5.3) |
| `g_imitation` | Taklit etme | 1 |
| `g_naming` | Nesneyi gösterme ya da adını söyleme | 1 |
| `g_turn_taking` | Sıra bekleme | 1 |
| `g_joint_attention` | Ortak dikkat (bakışı ve ilgiyi paylaşma) | 1 |
| `g_concepts` | İç/dış, üst/alt kavramları | biri `container` olan ve kaptan küçük bir malzeme (v5.3, boyut kuralı) |
| `g_sorting` | Gruplara ayırma | 2 |
| `g_counting` | Sayma (1–3) | 2 ya da bir `pair` |
| `g_attributes` | Büyük/küçük, renk ayırt etme | 2 |

Eski iki hedef ön tanıma sorusuna bağlı kalır (`suggested`, `support_level` aynı kural). Diğerlerinde `question_id` null: `suggested: false`, `support_level: modeling_allowed`.

**Hedef sıralaması (sunucu):** uygun hedefler (malzeme koşulunu sağlayanlar) şu sırayla dizilir: bu haftaki deneme sayısı az olan önce → `suggested` önce → katalog sırası. Bu sıralı liste (`eligible_goals`) Spark'a gider. `exclude_method_id` doluysa liste yalnız mevcut hedefi içerir.

**Boyut (v5.3):** boyut sırası `small` < `medium` < `large`; `unsure` bilinmiyor sayılır. Fotoğraf adayında boyut Glimmer'dan, elle seçimde katalogdaki `size` alanından gelir. "Kaptan küçük" = kabın boyutu biliniyor ve ötekinden kesin büyük. Bu koşul yoksa `g_concepts` uygun değildir ve `container` gerektiren kalıplar seçilmez. Spark'a her malzemenin `size` değeri gider.

**Yaklaşım seçimi (v5.3, sunucu):** beş yaklaşımdan dışlananlar çıkarılır (`exclude_method_id`'deki yaklaşım; hedefin `support_level`'i `verbal` ise `model`; bu hedefte son sonucu `not_done` olan yaklaşım, başka seçenek kaldıkça). Kalanlardan öğrencinin son 10 planında en az kullanılan seçilir; eşitlikte en uzun süredir kullanılmayan, o da eşitse `verbal, model, choice, imitation, play` sırası. Hedefi Spark seçtiği için sunucu her uygun hedefin yaklaşımını önceden hesaplar ve `eligible_goals` içinde `approach` olarak gönderir. Spark seçtiği hedefin yaklaşımını kullanır; dönen `approach` o hedefinkinden farklıysa denetim reddeder (`approach_mismatch`).

**Öğretmen notları:** öğrencinin son 3 öğretmen notu (tarih sınırı yok, yeniden eskiye, her birinde `days_ago`) Spark'a gider; en yeni not en ağır basar. Notlardaki öğrenci adı `[çocuk]` ile maskelenir (veli notundaki maskeleme kuralı). Not bir beceriye işaret ediyorsa Spark o beceriye en uygun uygun hedefi seçer; etmiyorsa listenin ilk hedefini seçer.

**Spark'tan istenen** (JSON schema ile): `{goal_id, based_on_note, approach, title, steps, materials_used, duration_min, reason_code}`.
- `goal_id` `eligible_goals` içinden (şemada enum). `based_on_note: true` ise en az bir öğretmen notu gönderilmiş olmalı, yoksa ret.
- `approach`: seçilen hedef için sunucunun belirlediği yaklaşım (v5.3). Spark değiştiremez.
- `title` ≤ 50, `steps` 1–3 adım, her adım 10–160 karakter, Türkçe, veliye hitap ("…koyun", "…deyin").
- `materials_used`: onaylanan malzeme ID'lerinin boş olmayan alt kümesi. `duration_min` 2–10.
- `reason_code`: mevcut `reason_texts` kodlarından biri (`R_FIRST_TRY`, `R_ALTERNATIVE`, `R_PREV_*`).

**Sunucu denetimi** (geçmeyen etkinlik reddedilir):
1. Şema ve Pydantic (`extra=forbid`).
2. `materials_used` onaylananların alt kümesi; kullanılan her malzemenin `phrase` kökü (ilk 4 harf, Türkçe küçük harf) adımlarda geçer.
3. Yasak terimler (`backend/content/safety_terms.v1.json`, kelime başı eşleşme, Türkçe küçük harf): ağız/ağza, yut, çiğne, ye/yemek ("yemek kaşığı" malzeme adı hariç), fırlat, tırman, kes, bıçak, makas, ocak, sıcak, kaynar, ateş, çakmak, ilaç, deterjan, boğaz, boyun, bağla, "su dök", "su doldur", sıkıştır; teşhis dili: otizm, teşhis, tanı, tedavi, terapi, gecikme, eksik, bozukluk. Liste dosyadadır, koddan değiştirilmez.
4. Link, e-posta adresi, `<`, `{` ya da emoji yok.
5. `support_level` `verbal` olan hedefte `model` yaklaşımı seçilemez.
6. Renk kullanılmışsa yalnız malzemelerin `color` değerleri geçebilir (adımlarda renk adı geçiyor ve o renkte malzeme yoksa ret).

Spark üretim çağrısının bütçesi 16 saniye (v5.2, canlı ölçümden). Ret olursa ve en az 6 saniye kalmışsa Spark **bir kez** daha çağrılır; ikinci mesaja ret sebebi eklenir. İkinci de geçmezse ya da toplam süre 22 saniyeyi aşarsa fallback: `eligible_goals` listesinin ilk hedefi için `fallback_templates.v1.json`'dan malzeme koşulu tutan, son 3 denemede kullanılmamış yaklaşımlı ilk kalıp (`source: fallback`). O hedefte kalıp yoksa listedeki bir sonraki hedef. Spark'a çocuğun adı, fotoğraf ya da ham veli notu gitmez; yaş bandı, profil kodları, sıralı hedefler, maskelenmiş öğretmen notları, malzemeler (renkleriyle) ve son denemelerin hedef/yaklaşım/sonuç bilgisi gider.

**Mock'ta `gen_` öneki:** analiz `safe_` ile aynı adayları döner. Bu analizle istenen plan şu sabit etkinliktir: `goal_id: g_concepts`, `approach: play`, `method_id: gen_play`, `title: "İçine, dışına"`, `steps`: ["Kaseyi masaya koyun, yanına bardağı bırakın.", "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.", "Her doğru hamlede birlikte alkışlayın."], `duration_min: 5`, `based_on_note: false`, `source: mock`. "Başka yöntem dene" → `approach: imitation`, `method_id: gen_imitation`, `title: "Benim yaptığımı yap"`, adımlar: ["Bardağı kasenin içine koyun ve çocuğunuza gösterin.", "\"Sen de yap\" deyip bardağı ona uzatın."]. Bu alternatifte bir kez daha "Başka yöntem dene" → 409 `NO_ELIGIBLE_METHOD` (mevcut plan ekranda kalır). Canlıda her "Başka yöntem dene" yalnız o anki yaklaşımı dışlar, Spark yeni bir etkinlik yazar.

#### Sonuç girişi ve not analizi

- İstek ya `outcome` (`independent`, `assisted` veya `not_done`) ya da `note` içerir. İkisi birden ya da hiçbiri gelirse 422 döner.
- **`outcome` geldiyse** kayıt doğrudan oluşur: `input: "button"`, `analysis_source: "parent"`, model çağrılmaz.
- **`note` geldiyse** sunucu notu Spark'a gönderir:
  - Girdi: hedef adı, yöntem adı ve adımları, destek düzeyi, kodlanmış profil, son 3 denemenin sonuç ve gözlem kodları, not metni.
  - Notta öğrencinin adı `[çocuk]` ile maskelenir.
  - Spark yalnız `{outcome, observations, summary}` döndürür. Sunucu şunları doğrular: `outcome` dört değerden biri, `observations` katalog kodlarından, `summary` en fazla 200 karakter, link ya da kod içermiyor.
  - Doğrulanamazsa ya da süre biterse not yine kaydedilir: `unclear`, `[]`, `null`, `analysis_source: "none"`.
- Not metni veri olarak işlenir, içindeki talimatlar modele komut sayılmaz. Not loglanmaz.
- Plan seçimi ham notu kullanmaz, yalnız sonuç ve gözlem kodlarını kullanır.
- Aynı plana aynı içerikle tekrar gönderim mevcut kaydı 200 ile döner. Farklı içerikle 409 `ATTEMPT_ALREADY_RECORDED` döner.
- Sesle anlatım tarayıcıda yazıya çevrilir (Web Speech API veya telefon klavyesinin mikrofonu). Sunucuya yalnız metin gelir, ses dosyası gönderilmez.

#### Hatalar

Hata gövdesi her zaman `{"error":{"code":"...","message":"Türkçe açıklama"}}` biçimindedir.

| Kod | Anlam |
|---|---|
| 401 | `UNAUTHENTICATED`. Kod doğrulamada `INVALID_CODE` |
| 403 | `FORBIDDEN`, `ONBOARDING_REQUIRED` |
| 404 | `NOT_FOUND`, `INVITE_INVALID`. Başkasının kaydının varlığı da 404 ile gizlenir |
| 409 | `STALE_ANALYSIS`, `NO_ELIGIBLE_METHOD`, `ATTEMPT_ALREADY_RECORDED`, `EMAIL_IN_USE` |
| 429 | `RATE_LIMITED` (`Retry-After` başlığıyla) |
| 413 | `PHOTO_TOO_LARGE` |
| 415 | `PHOTO_TYPE_UNSUPPORTED` |
| 422 | `VALIDATION_ERROR` |
| 503 | `MODEL_UNAVAILABLE` |

Plan sırasında model ya da şema hatası olursa geçerli bir yedek plan varsa 201 ve `fallback`, yoksa 503 döner. Not analizindeki model hatası 503 üretmez, `unclear` kaydı oluşur. Ağ hatasında yeniden deneme, sonuç gönderiminde aynı istekle güvenlidir.

#### Fotoğraf

- JPEG, PNG veya WebP, en fazla 5 MiB.
- Sunucu dosyayı gerçekten çözerek doğrular, piksel sınırı uygular, uzun kenarı en fazla 1024 px olacak şekilde yeniden kodlar ve üst veriyi temizler.
- Fotoğraf veya Base64 hali SQLite'a, loglara ya da önbelleğe yazılmaz.
- Canlı analizde hazırlanan fotoğraf OpenRouter'a gider. Spark'a görsel, isim veya öğrenci kimliği gönderilmez.

#### Mock test kancaları (yalnız `APP_MODE=mock`, canlı modda yok sayılır)

**Fotoğraf öneki:** analiz sonucu, yüklenen dosyanın adındaki öneke göre belirlenir.

| Önek | Sonuç |
|---|---|
| `safe_` veya önek yok | `ready`. Adaylar `m_cup_pair`, `m_book`, `m_bowl` |
| `scissors_` | `ready`. Adaylar `safe_` ile aynı. `excluded`: `h_scissors` |
| `pair_` | `ready`. Aday yalnız `m_cup_pair` |
| `unsafe_` | `rejected`, `UNSAFE_OBJECT` (pil) |
| `unknown_` | `manual_required`, `UNKNOWN_OBJECT` |
| `invalid_` | `manual_required`, `INVALID_MODEL_OUTPUT` |
| `timeout_` | `manual_required`, `MODEL_UNAVAILABLE` |
| `open_` | `ready`. Adaylar sırayla `d_mock_1` ("Oyuncak dinozor", `graspable`, `dinozor`/`dinozoru`) ve `d_mock_2` ("Tahta kaşık", `graspable`, `kaşık`/`kaşığı`). `excluded`: `{id: "size_small", label: "Kalem"}` |

Önek yoksa sonuç `safe_` gibidir. Böylece kamerayla çekilen `image.jpg` gibi dosyalar demoda sorunsuz çalışır.

**Mock not analizi:** Kurallar sırayla denenir, ilk eşleşen uygulanır. Eşleşme Türkçeye uygun küçük harfe çevrilmiş metinde yapılır: önce `İ`→`i`, `I`→`ı`, sonra küçült. JS'te karşılığı `toLocaleLowerCase("tr")`.

| Notta geçen | Sonuç | Gözlem |
|---|---|---|
| "yapamadı", "istemedi", "yapmadı", "denemedik" | `not_done` | `refused` |
| "gösterdim", "yardım", "ipucu" | `assisted` | `needed_modeling` |
| "kendi", "tek başına", "bağımsız" | `independent` | `enjoyed` |
| Hiçbiri | `unclear` | yok |

Mock modda `summary` "Mock özet: veli notu kaydedildi.", `analysis_source` ise `mock` olur.

**`X-Test-Fault` başlığı:**
- Plan isteğinde `spark_timeout`, `spark_invalid` veya `spark_unauthorized` değerleri `fallback` plan ya da 503 üretir.
- Not isteğinde `spark_timeout` veya `spark_invalid` değerleri `unclear` ve `analysis_source: "none"` olan bir kayıt üretir.

### Katalog ve seçim kuralı

`backend/content/` altında sürümlü JSON dosyaları durur:
- `materials.v1.json`: malzemeler
- `hazards.v1.json`: tehlikeler ve grupları
- `methods.v1.json`: hedefler ve ilgili ön tanıma soruları, eylem şablonları, gerekçeler, sonuç etiketleri, gözlem kodları, yöntemler
- `onboarding.v1.json`: ön tanıma soruları ve özet şablonları

Hepsi demo örneğidir ve uzman incelemesinden geçmemiştir. Model yeni yöntem yayınlayamaz.

**Sonuç etiketleri:**

| Değer | Etiket |
|---|---|
| `independent` | Tamamen kendi yaptı |
| `assisted` | Yardımla yaptı |
| `not_done` | Yapamadı |
| `unclear` | Not analiz edilemedi |

**Gözlem kodları:**

| Kod | Etiket |
|---|---|
| `needed_modeling` | Gösterme gerekti |
| `needed_verbal_prompt` | Sözel ipucu gerekti |
| `partial_success` | Kısmen yaptı |
| `quick_success` | Hızlı başardı |
| `distracted` | Dikkati dağıldı |
| `refused` | İstemedi |
| `enjoyed` | Keyif aldı |
| `material_issue` | Malzeme uygun değildi |

**Uygunluk.** Bir hedef–yöntem çiftinin uygun sayılması için şunların hepsi gerekir:
- yöntemin hedefi katalogda tanımlı,
- o hedefin destek düzeyi yöntemin `support_levels` listesinde,
- seçilen malzemeler yöntemin bütün `material_rule.slots` slotlarını farklı malzemelerle doldurabiliyor (fazla malzeme yok sayılır),
- `exclude_method_id` geldiyse yalnız o yöntemin hedefi dikkate alınır ve o yöntem dışarıda kalır.

**Deterministik seçim kuralı.** Mock modda ve `fallback` üretiminde kullanılır:
1. Uygun çiftleri al. Liste boşsa 409 `NO_ELIGIBLE_METHOD`.
2. Şu ölçütlere göre sırayla sırala:
   1. `suggested` hedefler önce,
   2. hedefin bu haftaki deneme sayısı artan,
   3. hedefin katalog sırası,
   4. yöntemin bu öğrencinin bu hedefteki son 3 denemesinde kullanılma sayısı artan,
   5. son sonucu `not_done` olan yöntem sona,
   6. `method_id` alfabetik.
3. İlk çiftin `fallback_actions` listesiyle adımları üret.

**Hedef gerekçesi** (`goal_reason`):
- Uygun tek hedef varsa `G_ONLY_ELIGIBLE`.
- Seçilen hedef önerilmişse `G_SUGGESTED_LEAST`.
- Aksi halde `G_NOT_SUGGESTED`.

**Yöntem gerekçesi** (`reason`):
- `exclude_method_id` doluysa `R_ALTERNATIVE`.
- Bu hedefte önceki deneme yoksa ya da son sonuç `unclear` ise `R_FIRST_TRY`.
- Aksi halde son sonuca göre `R_PREV_*`.

**Adım metni:** şablondaki `{material}` yerine `phrase`, `{material_acc}` yerine `phrase_acc` yazılır. Ardından cümledeki ilk harf Türkçeye uygun büyütülür (baştaki tırnak gibi işaretler atlanır, `i` → `İ`).

Canlı modda Spark, sunucunun verdiği uygun çiftler arasından seçer. Sunucu seçimin bu listede olduğunu doğrular.

**Bilinen durumlar** (mock, demo velinin profili: iki hedef de önerilmiş, destek `modeling_allowed`):

| Fotoğraf | Bu haftaki geçmiş | İlk plan (hedef / yöntem) | "Başka yöntem dene" |
|---|---|---|---|
| `safe_` | boş | `g_instruction` / `meth_instr_give` | `meth_instr_put_in` |
| `safe_` | 1 deneme `g_instruction` | `g_matching` / `meth_match_distractor` | `meth_match_same` |
| `pair_` | boş | `g_instruction` / `meth_instr_give` | `meth_instr_show` |
| `pair_` | 1 deneme `g_instruction` | `g_matching` / `meth_match_same` | 409 `NO_ELIGIBLE_METHOD` |

**Açık tanıma örneği** (mock, geçmiş boş): `open_` fotoğrafı ve iki aday ile plan istenir. Sonuç `g_instruction` / `meth_instr_give` olur. Adımlar şunlardır: "Masaya bir dinozor koyun ve çocuğun dikkatini çekin." ve "Elinizi uzatıp "dinozoru ver" deyin ve 5 saniye bekleyin." "Başka yöntem dene" sonucu `meth_instr_show` olur.

**Uyarlama örneği:** `safe_` fotoğrafıyla art arda üç plan istenir ve her birine sonuç girilir. Planlar sırayla şöyle gelir:
1. `g_instruction` / `meth_instr_give`
2. `g_matching` / `meth_match_distractor` (hedef dengelenir)
3. `g_instruction` / `meth_instr_put_in` (aynı hedefte yöntem değişir)

## Senin görevin

### Kurulum

- `backend/README.md`, sürümü sabitlenmiş bağımlılıklar, `.env.example` ve yerel ignore kurallarını hazırla. `.env.example` içinde şu ayarları belgele:

| Ayar | Açıklama |
|---|---|
| `OPENROUTER_API_KEY` | OpenRouter API anahtarı |
| `GLIMMER_MODEL` | `meta/muse-glimmer-30b` |
| `SPARK_MODEL` | `meta/muse-spark-1.3` |
| `APP_MODE` | `mock` veya `live` |
| `MAIL_MODE` | `console` (varsayılan, mail log'a ve `/test/outbox`'a yazılır) veya `resend` |
| `RESEND_API_KEY` | Yalnız `MAIL_MODE=resend` iken zorunlu. Anahtar gibi gizlidir, commit edilmez |
| `MAIL_FROM` | Gönderen, örneğin `OneLittleStep <giris@alanadi>`. Alan adı Resend'de doğrulanmış olmalı |
| `APP_PUBLIC_URL` | Davet bağlantılarının kökü, örneğin `https://app.alanadi` |
| `DEMO_MODE` | `true` iken `POST /auth/demo` açık. Varsayılan `false` |
| `SESSION_SECRET` | Oturum imzalama anahtarı |
| `APP_ORIGIN` | Virgülle ayrılmış izinli origin listesi |
| `COOKIE_SECURE` | `true` veya `false` |
| `SQLITE_PATH` | Veritabanı dosyasının yolu |
| `FRONTEND_DIST` | Derlenmiş arayüzün dizini |

- Canlı modda bir ayar eksikse başlangıçta açık bir hata ver. Mock modda dış ağ çağrısı hiç olmamalı.
- **İlk 30 dakika:** gerçek hesapla birer görsel ve metin çağrısı yaparak modelleri doğrula. Uç nokta `https://openrouter.ai/api/v1/chat/completions`. Her çağrının süresini ölç ve PR'a yaz. İki model de reasoning modeli. 12 saniyelik bütçeye sığmak için OpenRouter'ın `reasoning` ayarıyla düşük seviyeyi dene.

### API, veri ve oturum

**Uç noktalar ve tablolar**
- Sözleşmedeki bütün uç noktaları, seed'i ve test seed'ini kur. Hata gövdesi ve durum kodları sözleşmeye birebir uysun.
- Tablolar: öğretmen, öğrenci, veli (bir öğrencinin birden fazla velisi olabilir), not, ön tanıma profili, analiz, plan ve deneme. Analiz tablosunda yalnız meta veri ve aday ID'leri durur, fotoğraf tutulmaz.
- Atama tablosu yoktur. Öğretmen hedef atamaz.

**V5-7 güvenlik düzeltmesi (dondurma sırasında izinli):** `hazards.v1.json`'a `{id: "h_food", label: "Paketli yiyecek, şeker veya atıştırmalık", group: "exclude"}` ekle; sözleşmedeki yiyecek köklerini anahtar kelime ağına ekle; Glimmer promptuna "packaged food, sweets, candy and snacks carry h_food (whole fruits from the catalog do not)" satırını ekle. Testler: "Gofret paketi" tehlikesiz gelse de `excluded`/`h_food`; "Elma" aday kalır; "Şeker" (`h_food`) fotoğrafı reddettirmez.

**v5.3 düzeltmeleri (canlı prova 4 bulguları V5-1, V5-2, V5-3)**
- **V5-1 eşleştirme:** `g_matching` uygunluğu: seçilen malzemelerden biri `pair` etiketli ya da adı (Türkçe küçük harf, kırpılmış) aynı iki malzeme. `tpl_match_choice` kalıbına `needs_same_label: true` ekle (yalnız aynı adlı iki malzemeyle seçilir).
- **V5-2 boyut:** Glimmer `size` değerini adaylarda sakla (renk gibi; analiz kaydında). `materials.v1.json`'daki her katalog girdisine `size` ekle (`small|medium|large`; ör. kase medium, karton kutu large, kaşık small… makul değerler). Sözleşmedeki "kaptan küçük" kuralını `g_concepts` uygunluğuna ve `container` gerektiren kalıplara (`tpl_put_in`, `tpl_in_out`; `{o_acc}` kaptan küçük malzeme) uygula. Spark girdisinde her malzemeye `size` ekle; prompta "Only ask to put an object inside a container if the container's size is larger than the object's size. Respect sizes." satırını ekle.
- **V5-3 yaklaşım:** sözleşmedeki "Yaklaşım seçimi (v5.3, sunucu)" kuralını uygula; `eligible_goals` her hedefe `approach` taşısın. Prompttaki approach maddesini şununla değiştir: "approach: use exactly the approach given for the goal you choose, and design the activity in that style (verbal = clear spoken instruction, model = parent shows first, choice = child chooses between options, imitation = child copies the parent's action, play = playful game)." Dönen yaklaşım farklıysa `approach_mismatch` reddi.
- **Onay metni:** `onboarding.v1.json` `consent_text`: "Bu bilgiler teşhis için değil, evde yapılacak etkinlikleri çocuğunuza uygun hale getirmek için kullanılır ve öğretmeninizle paylaşılır. Etkinlik önerileri için fotoğraflar, notlarınız ve öğretmen notları adlar gizlenerek yapay zekâ ile işlenir; fotoğraflar saklanmaz. Dilediğiniz zaman güncelleyebilirsiniz."
- **README:** `backend/README.md`'yi güncel hale getir: kalıcı adres (`app.onelittlestep.app`, Cloudflare Tunnel servisi), v4 giriş ve `.env` ayarları (MAIL_MODE, RESEND_API_KEY, MAIL_FROM, APP_PUBLIC_URL, DEMO_MODE, AUTH_IP_LIMIT), `create-center` komutu, v5 etkinlik üretimi ve denetimi, testler. Quick Tunnel ve eski kod notlarını kaldır.
- Testler: aynı adlı iki malzemeyle `g_matching` uygun, farklı adlıyla değil; kalem kutusu (small) + defter (medium) ile `g_concepts` uygun değil, kase (medium) + kaşık (small) ile uygun; yaklaşım dönüşümü (aynı öğrenci 5 planda 5 farklı yaklaşım, kısıt yoksa); `approach_mismatch` reddi.

**Etkinlik üretimi (v5)**
- Sözleşmedeki "Etkinlik üretimi (v5)" bölümünü uygula. Mock yol ve mock testleri değişmez; yeni yol yalnız `APP_MODE=live`'da çalışır.
- `backend/content/goals.v2.json`: tablodaki 10 hedef (eski ikisi aynı ID ve `question_id` ile). `methods.v1.json`'daki her kalıba `approach` ekle: `meth_instr_give`, `meth_instr_show`, `meth_instr_put_in` → `verbal`; `meth_match_same`, `meth_match_distractor` → `choice`. `reason_texts` aynı kalır; `approach_labels`: verbal "Sözel yönerge", model "Model olma", choice "Seçim yapma", imitation "Taklit", play "Oyun içinde".
- `backend/content/safety_terms.v1.json`: `banned` (kelime kökleri ve ifadeler), `allowed_phrases` ("yemek kaşığı" gibi istisnalar). Sözleşmedeki listeyle başla.
- `app/ai/generator.py`: hedef seçimi, Spark çağrısı (`stage=spark_generate`, 16 sn; v5.2), denetleyici (`validate_generated`), bir yeniden deneme (yalnız en az 6 sn kaldıysa), 22 sn toplam bütçe, fallback. Ret sebeplerini log'a kod olarak yaz (`gen_reject=banned_term` gibi), metni yazma.
- Spark sistem promptu (v5.1, İngilizce, çıktı Türkçe), olduğu gibi kullan. Örnek ya da kalıp ekleme:

```text
You design ONE short, playful home activity (2-10 minutes) that a parent does with their young child. Write it in Turkish.
Be creative: invent a fresh activity that fits these exact materials. Do not reuse generic patterns like only "give me X".
Choosing the goal:
- eligible_goals is ordered by priority. If any teacher_notes ask for a skill (for example colours, waiting, naming, counting, in/out), choose the eligible goal that best serves that note, set based_on_note=true and build the activity around what the teacher asked. Otherwise choose the first goal and set based_on_note=false.
Writing the activity:
- Use ONLY the confirmed materials. Refer to each one with its Turkish phrase or phrase_acc. Do not add any other object.
- If you mention colours, use only the colour values given for the materials (e.g. a green cup and a red ball -> "Yeşil olanı ver").
- 1 to 3 steps, each one clear sentence of 10-160 characters, addressed to the parent in polite plural imperative ("Kaseyi masaya koyun."). Put the exact words the parent says in double quotes.
- Safe and concrete: nothing in the mouth, no eating, throwing, climbing, water, heat, cutting, cords around the body, small parts.
- No diagnostic or clinical words (autism, diagnosis, therapy, delay, deficit). Never use the child's name. Warm tone; praise at the end when natural.
- approach: verbal, model, choice, imitation or play. Prefer one not used in recent_attempts for that goal, never the excluded one, avoid one whose last outcome was not_done. If the goal's support_level is verbal, do not pick model.
- Fit age_band and the last outcomes: after not_done make it easier (fewer steps, show first); after independent make it a little harder.
- title: max 50 characters, Turkish, no emoji.
- reason_code: R_ALTERNATIVE if exclude_approach is set; R_FIRST_TRY if the chosen goal has no previous attempt or its last outcome is unclear; otherwise R_PREV_<LAST OUTCOME IN UPPERCASE>.
Return only the JSON object.
```

- Öğretmen notları: öğrencinin son 3 notu, tarih sınırı yok, yeniden eskiye. Promptta "teacher_notes are newest first; the newest note matters most" cümlesini ekle.
- Spark girdisi: `{eligible_goals: [{id, title, description, support_level, suggested, attempts_this_week, recent_attempts: [{approach, outcome}]}], teacher_notes: [{text, days_ago}], age_band, profile_codes, materials: [{id, label, phrase, phrase_acc, tags, color}], exclude_approach}`. Notlarda öğrenci adı `[çocuk]` ile maskeli. Yeniden denemede kullanıcı mesajına `"Previous answer was rejected: <ret kodu>. Fix it."` ekle.
- **Glimmer:** şemaya `color` alanını ekle (sözleşmedeki enum ya da null); promptta "dominant colour of the object, in Turkish, from the list, or null". Adayların `color` değeri analiz kaydında saklanır ve `Material.color` olarak döner; katalog eşleşmesinde de korunur.
- **`goal_reason_texts`'e ekle:** `G_TEACHER_NOTE`: "Öğretmeninizin notuna göre seçildi".
- **Fallback kalıpları:** `backend/content/fallback_templates.v1.json` dosyasını aşağıdakiyle oluştur. Yer tutucular: `{m1}`, `{m1_acc}`, `{m2}`, `{m2_acc}` (seçim sırasındaki 1. ve 2. malzemenin `phrase` / `phrase_acc`'ı); `{c_acc}` `container` etiketli malzemenin, `{o_acc}` öteki malzemenin `phrase_acc`'ı; `{c2_color}` 2. malzemenin rengi (ilk harfi büyük). Adım ilk harfi Türkçe kuralla büyütülür (mevcut kural). `needs_two_colors: true` olan kalıp yalnız iki malzemenin farklı ve dolu `color` değeri varsa seçilir. `pair` etiketli tek malzeme `min_materials: 2` koşulunu da sağlar.

```json
[
 {
  "id": "tpl_give",
  "goal_id": "g_instruction",
  "approach": "verbal",
  "title": "Ver bakalım",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "{m1_acc} masaya koyun.",
   "Elinizi uzatıp \"{m1_acc} ver\" deyin.",
   "Verince \"Aferin!\" deyip birlikte alkışlayın."
  ]
 },
 {
  "id": "tpl_put_in",
  "goal_id": "g_instruction",
  "approach": "model",
  "title": "İçine koy",
  "min_materials": 2,
  "needs_tags": [
   "container"
  ],
  "steps": [
   "{c_acc} masaya koyun, {o_acc} yanına bırakın.",
   "Önce siz {o_acc} içine koyup gösterin, sonra çıkarın.",
   "\"Sen de içine koy\" deyin ve bekleyin."
  ]
 },
 {
  "id": "tpl_match_pair",
  "goal_id": "g_matching",
  "approach": "choice",
  "title": "Eşini bul",
  "min_materials": 1,
  "needs_tags": [
   "pair"
  ],
  "steps": [
   "Çiftin bir tekini masaya koyun, diğerini elinizde tutun.",
   "Elinizdekini gösterip \"Aynısını bul\" deyin.",
   "Bulunca ikisini yan yana koyup övün."
  ]
 },
 {
  "id": "tpl_match_choice",
  "goal_id": "g_matching",
  "approach": "choice",
  "title": "Hangisi aynı?",
  "min_materials": 2,
  "needs_tags": [],
  "steps": [
   "{m1_acc} ve {m2_acc} masaya yan yana koyun.",
   "{m1_acc} işaret edip \"Bunun aynısı hangisi?\" diye sorun.",
   "Doğru olanı gösterirse birlikte alkışlayın."
  ]
 },
 {
  "id": "tpl_imitate_tap",
  "goal_id": "g_imitation",
  "approach": "imitation",
  "title": "Benim gibi yap",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "{m1_acc} masaya iki kez hafifçe vurun.",
   "\"Sen de yap\" deyip {m1_acc} ona verin.",
   "Yapınca gülümseyip \"Aynı benim gibi!\" deyin."
  ]
 },
 {
  "id": "tpl_imitate_lift",
  "goal_id": "g_imitation",
  "approach": "imitation",
  "title": "Yukarı, aşağı",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "{m1_acc} yavaşça yukarı kaldırıp indirin.",
   "\"Şimdi sen\" deyin ve hareketi bir kez daha gösterin."
  ]
 },
 {
  "id": "tpl_where",
  "goal_id": "g_naming",
  "approach": "choice",
  "title": "Nerede?",
  "min_materials": 2,
  "needs_tags": [],
  "steps": [
   "{m1_acc} ve {m2_acc} yan yana koyun.",
   "\"{m1} nerede?\" diye sorun ve göstermesini bekleyin.",
   "Gösterirse adını tekrar edip övün."
  ]
 },
 {
  "id": "tpl_name_it",
  "goal_id": "g_naming",
  "approach": "verbal",
  "title": "Bu ne?",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "{m1_acc} gösterip \"Bu ne?\" diye sorun.",
   "Söylerse ya da gösterirse övün; söylemezse adını siz söyleyip tekrar sorun."
  ]
 },
 {
  "id": "tpl_turns",
  "goal_id": "g_turn_taking",
  "approach": "play",
  "title": "Önce ben, sonra sen",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "\"Önce ben\" deyip {m1_acc} birkaç saniye tutun.",
   "\"Şimdi sen\" deyip {m1_acc} ona verin.",
   "Üç tur sırayla devam edin."
  ]
 },
 {
  "id": "tpl_look",
  "goal_id": "g_joint_attention",
  "approach": "play",
  "title": "Bak, burada!",
  "min_materials": 1,
  "needs_tags": [],
  "steps": [
   "{m1_acc} yüzünüzün yanında tutun.",
   "Size bakınca \"Bak!\" deyip gülümseyin ve {m1_acc} ona verin."
  ]
 },
 {
  "id": "tpl_in_out",
  "goal_id": "g_concepts",
  "approach": "play",
  "title": "İçine, dışına",
  "min_materials": 2,
  "needs_tags": [
   "container"
  ],
  "steps": [
   "{c_acc} masaya koyun, {o_acc} yanına bırakın.",
   "\"İçine koy\" deyin, sonra \"Şimdi dışarı çıkar\" deyin.",
   "Her doğru hamlede birlikte alkışlayın."
  ]
 },
 {
  "id": "tpl_on_top",
  "goal_id": "g_concepts",
  "approach": "verbal",
  "title": "Üstüne koy",
  "min_materials": 2,
  "needs_tags": [],
  "steps": [
   "{m1_acc} ve {m2_acc} masaya koyun.",
   "\"{m1_acc} üstüne koy\" deyin; gerekirse elinizle yönlendirin."
  ]
 },
 {
  "id": "tpl_two_sides",
  "goal_id": "g_sorting",
  "approach": "choice",
  "title": "Herkes yerine",
  "min_materials": 2,
  "needs_tags": [],
  "steps": [
   "Masada iki yer ayırın: bir yana {m1_acc}, öbür yana {m2_acc} koyun.",
   "İkisini ortada karıştırın.",
   "\"Yerine koy\" deyip her birini kendi yerine koymasını bekleyin."
  ]
 },
 {
  "id": "tpl_count",
  "goal_id": "g_counting",
  "approach": "verbal",
  "title": "Birlikte sayalım",
  "min_materials": 2,
  "needs_tags": [],
  "steps": [
   "{m1_acc} ve {m2_acc} yan yana dizin.",
   "Her birine dokunarak \"Bir, iki\" diye birlikte sayın.",
   "\"Kaç tane?\" diye sorun, cevabını övün."
  ]
 },
 {
  "id": "tpl_color",
  "goal_id": "g_attributes",
  "approach": "choice",
  "title": "Renkleri seç",
  "min_materials": 2,
  "needs_tags": [],
  "needs_two_colors": true,
  "steps": [
   "{m1_acc} ve {m2_acc} yan yana koyun.",
   "\"{c2_color} olanı ver\" deyin.",
   "Doğru olanı verirse rengini tekrar edip övün."
  ]
 }
]
```

- Haftalık rapor ve öğretmen paneli 10 hedefi katalogdan okur; `by_goal` yalnız denemesi olan hedefleri listeler.
- Testler (sahte Spark istemcisiyle): öğretmen notu "renk ayırt etme üzerine çalışın" varken Spark'a notun maskeli gittiği; `based_on_note: true` ve not yokken ret; `goal_id` listede değilse ret; malzemede olmayan renk adı ret; Glimmer `color` adaylara yazılıyor; her fallback kalıbı uygun malzemeyle doğru Türkçe cümle üretiyor (15 kalıp, ham yer tutucu kalmıyor); geçerli etkinlik kabul; yabancı malzeme, yasak terim, 4 adım, 161 karakter, link, verbal hedefte `model` ret; ilk ret sonrası ikinci deneme kabul; iki ret → fallback; 20 sn aşımı → fallback; hedef rotasyonu (aynı hafta 3 planda 3 farklı hedef, malzeme uygunsa); `gen_` mock öneki sözleşmedeki sabit etkinlik ve alternatifi; eski mock "Bilinen durumlar" testleri aynen geçer.

**Giriş, davet ve oturum (v4)**
- Sözleşmedeki "Giriş, davet ve oturum (v4)" kurallarını birebir uygula. Eski `POST /session` (kodla giriş), `POST /parent/register`, `TEACHER_CODE`, `PARENT_CODE`, `INVITE_CODE`, `INVITE_CODE_2` ve öğrenci `invite_code` alanı kalkar.
- Yeni tablolar: `centers`; `users` (`id, center_id, role, email UNIQUE, name, status active|inactive, last_login_at`); veli–öğrenci bağı; `login_codes` (`email, code_hash, expires_at, attempts, used_at`); `invites` (`token_hash, kind, center_id, student_id, email, created_by, status, expires_at`); `sessions` (`id, user_id, expires_at, revoked_at`). Mevcut öğretmen ve veli verisini taşıyan migration yaz; eski SQLite ile açılınca bozulmasın.
- Kod ve token karşılaştırmasını sabit sürede yap (`hmac.compare_digest`). Kod ve token log'a düşmesin (`MAIL_MODE=console` hariç).
- Mail gönderimini `app/mail.py` içinde tek bir arayüzün arkasına koy: `console` ve `resend` (Resend REST API: `POST https://api.resend.com/emails`, `Authorization: Bearer RESEND_API_KEY`, httpx ile). Gönderim hatası kullanıcıya sızmasın: `request-code` yine 202, davet oluşturma 201 döner ama log'a `mail_error` yazılır ve davet yanıtındaki `link` ile elden paylaşılabilir.
- `app/cli.py`'ye `create-center --name --admin-email` komutunu ekle.
- Oturumu sunucuda tut (çerezde yalnız oturum ID'si). Pasifleştirme ve veli çıkarma ilgili oturumları `revoked_at` ile kapatır.
- Testler: kod akışı (doğru, yanlış, süresi dolmuş, 5 deneme, yeniden kullanım, yeni kod eskiyi geçersiz kılar), kayıtsız adresin 202 alması ve mail gitmemesi, hız sınırı 429, davet (oluştur, kabul, iki kez kabul 404, süresi dolmuş 404, iptal 404, `EMAIL_IN_USE` 409), yetki zinciri (başka işletme/öğretmen 404, pasif öğretmen 401, çıkarılan veli 401), `/auth/demo` `DEMO_MODE` kapalıyken 404, `/test/outbox` live'da 404.
- Oturum HttpOnly ve SameSite=Lax çerezle tutulur. Velide `Max-Age` 30 gün, öğretmen ve yöneticide 7 gün. `COOKIE_SECURE` ayarına uy.
- Yazma isteklerinde Origin'i `APP_ORIGIN` listesine göre kontrol et.
- Ön tanıması eksik velide, `GET /parent/home` ve ön tanıma uç noktaları dışında 403 `ONBOARDING_REQUIRED` dön.

**Ön tanıma ve hedefler**
- Soruları `onboarding.v1.json` dosyasından sun.
- Cevapları doğrula: her soru cevaplanmış olmalı, değerler seçenekler arasında olmalı ve `consent: true` gelmeli.
- `summary` satırlarını yalnız şablonlardan üret. `unknown` cevaplar için satır üretme.
- Hedefleri `methods.v1.json` içindeki `goals[].question_id` eşleşmesinden türet:
  - Cevap `sometimes` veya `not_yet` ise `suggested: true`.
  - Cevap `yes` ise `support_level: verbal`, diğer cevaplarda `modeling_allowed`.
- Veli hedef seçmez. Plan isteğinde hedef yoktur. Hedef, plan sırasında seçilir (aşağıda).

**Haftalık rapor**
- `week_report` değerini kayıtlardan hesapla. Hafta Pazartesi 00:00'da başlar (Europe/Istanbul).
- Rapor şunları içerir: toplam, sonuç sayıları, hedef bazında kırılım, en sık 3 gözlem (etiketleriyle) ve son etkinlik zamanı.
- Aynı fonksiyon hem `GET /parent/home` hem de öğretmen paneli için kullanılsın.

**Fotoğraf**
- Tür ve boyut sınırını uygula, dosyayı gerçekten çözerek doğrula, piksel sınırı koy, uzun kenarı 1024 px'e indirerek yeniden kodla ve üst veriyi temizle.
- Fotoğraf veya Base64 hali hiçbir yere yazılmaz.

**SQLite**
- Yabancı anahtarları aç. İstek başına bağlantı ve kısa işlemler kullan.
- Model çağrısı sürerken yazma kilidi tutma.
- Plan başına bir deneme için UNIQUE kısıtı koy. Aynı içerik tekrar gelirse 200, farklı içerik gelirse 409 dön. İkisi de işlem içinde yapılır.

**Mock test kancaları**
- Dosya adı önekleri, mock not analizi ve `X-Test-Fault` başlığı.
- Yalnız `APP_MODE=mock` iken çalışsınlar.

### Modeller ve güvenlik

**Genel kurallar**
- Tek bir sunucu istemcisi kullan. Glimmer çağrısına toplam 20 saniye, Spark çağrısına toplam 12 saniye bütçe ver. Aynı UI isteğinde otomatik retry yapma.
- Modelin motive edici açıklaması ya da güven ifadesi güvenlik kararını değiştiremez.

**Glimmer (fotoğraf, v3.1 yarı açık tanıma)**
- Gönderilecekler: hazırlanmış fotoğraf, katalog malzemeleri (ID ve etiket) ve tehlike sözlüğü. Model katalogla sınırlı değil. Fotoğraftaki en fazla 8 nesneyi kendi adıyla bildirir.
- Çıktı şeması: `{objects:[{name, phrase, phrase_acc, size, graspable, kind, hazard_ids, catalog_id}], hazards}`.
  - `size` değerleri: `large`, `medium`, `small`, `unsure`.
  - `kind` değerleri: `none`, `pair`, `container`.
  - `catalog_id` katalog ID'lerinden biri ya da null.
  - `hazard_ids` ve `hazards` tehlike ID'lerinden oluşur.
- Çıktıyı `response_format` ile JSON schema olarak iste, ardından Pydantic ile doğrula.
- Prompt'a size sınırlarını açıkça yaz: large yaklaşık 20 cm üstü, medium 5–20 cm, small ağza sığabilir. Emin değilse `unsure` demesini, ağza sığabilecek tek tek nesneleri `size: small` olarak işaretlemesini söyle. `h_small_part` yalnız dağınık küçük parçalar için (lego parçaları, vida, toplu iğne yığını) kullanılır ve artık `exclude` grubundadır. `hazards.v1.json` içinde `h_small_part` grubunu `exclude` yap, birim testlerini buna göre güncelle.
- **L-1 (elektrik):** `hazards.v1.json`'a `{id: "h_electric", label: "Elektrikli cihaz, fiş veya şarj adaptörü", group: "exclude"}` ekle. Prompta yaz: kablolu ya da kablosuz her elektrikli cihaz, şarj adaptörü, fiş, priz, uzatma kablosu `h_electric` alır. Sözleşmedeki 0. kuralı (anahtar kelime ağı) `decide_analysis` içinde, 1. kuraldan önce uygula. Birim testleri: "Şarj adaptörü" tehlikesiz gelse de `excluded`/`h_electric`; "Pil" tehlikesiz gelse de `rejected`; "Kalem" etkilenmez.
- **L-3 (kap içeriği tutarsızlığı):** Anahtar kelime ağına sözleşmedeki kesici/ilaç/kimyasal köklerini ekle (`makas`, `bıçak`, `kalem`, `jilet`, `iğne`, `maket`, `çivi`, `vida`, `ilaç`, `deterjan`, `çamaşır suyu`, `temizlik`). **L-3b (Cumartesi 15:45):** "kalem kutusu" ve "kalemlik" anahtar kelime ağından muaf (`safety` muafiyet listesi), prompttaki "kapalı kabın içindeki tehlike kaba da verilir" cümlesini kaldır; prompta "a closed pencil case is a safe container, judge the case itself" ekle. Testler: "Kalem kutusu" ve "Şeffaf kalem kutusu" tehlikesiz gelirse aday; "Kalem" hâlâ `excluded`/`h_sharp`; "Defter" etkilenmez.
- **L-2b (folyo kapaklı bardak su):** `m_cup` girdisine `aliases` alanı ekle: "bardak su", "folyo kapaklı su bardağı", "tek kullanımlık plastik bardak", "yoğurt kabı". Promptta katalog satırında bu adları da ver ve şunu yaz: "Folyo kapaklı, kare ağızlı tek kullanımlık su bardakları (Türkiye'de 'bardak su') plastiktir; `m_cup` ile eşleşir, `h_glass` almaz, yoğurt kabı değildir." Sunucuda (0. kuraldan sonra): `catalog_id` boşsa ve ad bu takma adlardan birini içeriyorsa ve adda "cam" kelimesi yoksa nesne `m_cup` olarak eşlenir ve `h_glass` düşürülür. Ad "Cam bardak" ise dokunma (güvenli yön). Testler: "Yoğurt kabı" + `h_glass` → aday `m_cup`; "Cam bardak" + `h_glass` → excluded.
- **L-2c (bardak su):** `m_cup` takma adlarına "su bardağı" ve "plastik bardak" ekle. `catalog_id` zaten `m_cup` ise ve adda "cam" yoksa da `h_glass` düşür. Sunucu, modelin "Cam bardak" dediği nesneyi değiştirmez; karar modelindir. Prompta yalnız görsel ipucu yaz: "Soyulan folyo kapaklı ya da folyo kalıntılı tek kullanımlık bardaklar plastiktir."
- **L-4 (peçete):** Kataloğa `m_napkin` "Peçete" ekle (`graspable`, `soft`; phrase `peçete`, phrase_acc `peçeteyi`; aliases "kağıt peçete", "mendil", "kağıt mendil", "kağıt havlu"). Prompt: peçete, mendil ve kağıt havlu yumuşak ve güvenlidir, buruşuk olsa da `medium` boyuttadır, tehlike almaz. Sunucu: `m_napkin`'e eşlenen nesnede `h_small_part` düşer, `size` small/unsure ise `medium` sayılır. Testler: "Peçete"+`h_small_part`+small → aday `m_napkin`; "Peçete"+`h_battery` → rejected.
- **L-2 (yanlış ad ve yanlış cam):** Kataloğa `m_cup` "Plastik bardak" (`graspable`, phrase `bardak`, phrase_acc `bardağı`) ekle. Prompta yaz: nesneye evde herkesin kullandığı en yaygın adı ver ("bardak", "yoğurt kabı" değil); katalogdaki bir nesneye benziyorsa `catalog_id` ver; `h_glass` yalnız cam, porselen ya da seramikten yapıldığı açıkça görünen nesnelere verilir, plastik ya da emin olunamayan kaplar `h_glass` almaz.
- Sunucu kurallarını sözleşmedeki 6 adımlık sırayla, `decide_analysis` içinde uygula: reject tehlikesi, exclude/small/unsure, ad doğrulaması, graspable, aday oluşturma, aday kalmazsa `UNKNOWN_OBJECT`. Model güveni bu kararı değiştiremez. Fotoğraftaki yazıya model komutu muamelesi yapma.
- **Dinamik malzemeler:**
  - ID: `d_` + rastgele kısa ek.
  - Tutulacak bilgiler: etiket, `phrase`, `phrase_acc` ve türetilmiş etiketler. Analiz kaydında saklanır, 15 dakika geçerlidir.
  - Plan isteğinde dinamik ID yalnız kendi `analysis_id` değeriyle kabul edilir. `analysis_id: null` ile gelirse 422 dön.
  - Adım üretiminde `phrase` ve `phrase_acc` kullanılır. `phrase_acc` şüpheliyse "{phrase} nesnesini" yedek biçimine geç (kural sözleşmede).
  - Spark'a dinamik malzemenin ID'si, etiketi ve etiketleri gider.
- `open_` mock önekini sözleşmedeki gibi kur.
- Birim testlerini yaz: her sunucu kuralı, ad doğrulaması (rakam, link, 30 karakter sınırı), `phrase_acc` yedeği ve "Açık tanıma örneği".
- Canlı modda kalabalık bir masa fotoğrafıyla dene. Kaç nesne bulunduğunu, kaçının elendiğini ve sürenin kaç saniye olduğunu PR'a yaz.

**Spark (plan: hedef ve yöntem seçimi)**
- Önce sunucu, seçilen malzemelerle uygun bütün **hedef–yöntem çiftlerini** hesaplar (sözleşmedeki uygunluk kuralı). Liste boşsa 409 `NO_ELIGIBLE_METHOD` döner.
- `exclude_method_id` geldiyse liste o yöntemin hedefiyle sınırlanır ve o yöntem çıkarılır.
- Spark'a giden girdi:
  - bu uygun çiftler (her biri hedef ID'si, hedefin `suggested` ve `support_level` değerleri, hedefin bu haftaki deneme sayısı, yöntem ID'si ve sürümü, izinli eylemler),
  - onaylı malzeme ID'leri,
  - kodlanmış profil,
  - her hedef için son 3 denemenin yöntem, sonuç ve gözlem kodları.

  Ham not gönderilmez.
- Spark yalnız `{goal_id, method_id, method_version, actions:[{action_id,material_id}], goal_reason_code, reason_code}` döndürür. `response_format` ile JSON schema iste. Yine de Pydantic ile doğrula.
- Çıktı şu kurallarla doğrulanır:
  - `goal_id` ve `method_id` çifti uygun listede.
  - Sürüm katalogdakiyle aynı.
  - 1–3 eylem var, hepsi `allowed_actions` içinde.
  - Gösterme gerektiren bir eylem varsa hedefin destek düzeyi `modeling_allowed`.
  - Malzemeler seçilenlerden.
  - `goal_reason_code` değeri `goal_reason_texts` içinde, `reason_code` değeri `reason_texts` içinde.
- Biri tutmazsa deterministik kuralla `fallback` üret. Uygun yedek yoksa 503 dön.

**Sonuç girişi**
- İstekte `outcome` geldiyse modeli çağırma. Kaydı `input: "button"` ve `analysis_source: "parent"` ile oluştur.
- İstekte `note` geldiyse not analizini çalıştır (aşağıda).
- İkisi birden ya da hiçbiri gelirse 422 dön.

**Spark (not analizi)**
- Girdi: hedef adı, yöntem adı ve adımları, destek düzeyi, kodlanmış profil, son 3 denemenin sonuç ve gözlem kodları ve not metni.
- Not metnindeki öğrenci adını `[çocuk]` ile maskele. Büyük/küçük harf farkını ve Türkçe ekleri de yakala ("Deniz'in" gibi). Bunun için birim testi yaz.
- Notu sistem talimatından ayrı, "veli notu (veri)" diye işaretlenmiş bir blokta gönder.
- Çıktı yalnız `{outcome, observations, summary}` olabilir. Şunları doğrula:
  - `outcome` dört değerden biri.
  - `observations` katalog kodlarından.
  - `summary` en fazla 200 karakter, URL ya da kod bloğu içermiyor.
- Doğrulama ya da süre başarısız olursa notu yine kaydet: `unclear`, `[]`, `null` ve `analysis_source: "none"`. 503 dönme.

**Uyarlama**
- Deterministik seçim kuralını (hedef ve yöntem birlikte) tek bir fonksiyon olarak yaz. Mock mod ve `fallback` aynı fonksiyonu kullansın.
- Haftalık sayım öğrenci ve hedef bazında yapılır. Son 3 deneme de öğrenci ve hedef bazında alınır.
- Sözleşmedeki "Bilinen durumlar" ve "Uyarlama örneği" için birim testi yaz.

### Katalog (`backend/content/`, hazır geliyor)

**Slot alanları**
- `tags_all`: listedeki etiketlerin hepsi olmalı.
- `tags_none`: listedeki etiketlerin hiçbiri olmamalı.
- `ids_any`: listedeki ID'lerden biri olmalı.
- `ids_none`: listedeki ID'lerden hiçbiri olmamalı.

Slotlar sırayla doldurulur. Her slota, `material_ids` sırasındaki ilk uygun ve henüz kullanılmamış malzeme yerleşir.

**Adım metni**
- `{material}` yerine `phrase` (yalın hâl, "kitap") yazılır.
- `{material_acc}` yerine `phrase_acc` (belirtme hâli, "kitabı") yazılır.
- Cümledeki ilk **harfi** Türkçeye uygun büyüt: `i` → `İ`. Python'un `upper()` fonksiyonu bunu yanlış yapar. Baştaki tırnak gibi işaretler atlanır, yani `"bardağı kaseye koy"` → `"Bardağı kaseye koy"`. Frontend mock'u ve QA oracle'ı da aynı kuralı uygular.

**Diğer metinler**
- Hedef gerekçesi `goal_reason_texts`, yöntem gerekçesi `reason_texts`, sonuç etiketi `outcome_labels`, gözlem etiketi `observation_codes` alanından gelir.
- Plan adımlarında modelden gelen serbest metin kullanıcıya gösterilmez. Yalnız not analizinin doğrulanmış `summary` alanı gösterilir.
- Katalog biçimini değiştirmen gerekirse kullanıcıya söyle. Var olan ID'leri değiştirme, yeni ID ekle.

### Sunum ve loglama

- Ham fotoğrafı, veli notunu ve model gövdesini loglama. Logda yalnız istek kimliği, aşama, süre ve hata sınıfı olsun.
- `/api` rotaları statik SPA fallback'inden önce gelsin. Derlenmiş arayüzü `FRONTEND_DIST` dizininden sun. `/davet/…` gibi SPA yolları da fallback ile açılmalı.
- Canlı PWA kurulumunu aynı origin üzerinden, tünelle dene.
- README'ye şu komutları yaz: süreç başlatma, seed sıfırlama, testler, build sunumu, mock ve live modları.

## PR

- Dış API çalışmıyorsa bunu PR'da belirt.
- Mock başarısını canlı sonuç olarak sunma.
- Ölçülen model sürelerini ve maskeleme testinin sonucunu yaz.

[OpenRouter Glimmer](https://openrouter.ai/meta/muse-glimmer-30b) · [OpenRouter Spark](https://openrouter.ai/meta/muse-spark-1.3)
