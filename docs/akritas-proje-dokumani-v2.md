# Akritas — Proje Teknik ve Ürün Dökümanı (v2.0 — Strateji & Kuşatma Sürümü)

> **Claude Code Talimatı:** Bu doküman `akritas-backend` (Python/Django/DRF/PostgreSQL) ve `akritas-frontend` (Vue 3/Pinia/Tailwind CSS) repolarının tek doğruluk kaynağıdır (Single Source of Truth). Tüm iş kuralları, yetenekler, komşuluk grafiği, kuşatma mekaniği ve süre doğrulamaları **backend** üzerinde çalışır; frontend ve ileride geliştirilecek iOS (SwiftUI) istemcisi yalnızca REST API uçlarını tüketir.

---

## 1. Proje Özeti ve Mimari
**Akritas**, İstanbul'un 7 stratejik ilçesi ve tarihi yarımadanın 5 sur kapısı/semti üzerinde geçen, iki oyunculu, süreye ve aktif karakter taktiklerine dayalı bir bilgi ve fetih oyunudur.

* **Backend Stack:** Python 3.12+, Django 5+, Django REST Framework (DRF), PostgreSQL 16, Gunicorn, Docker
* **Frontend Stack:** Vue.js 3 (Composition API), Vite, Pinia, Vue Router, Tailwind CSS
* **Deployment (DigitalOcean App Platform):**
  * `akritas-frontend` → **Static Site** (CDN + Otomatik SSL)
  * `akritas-backend` → **Web Service / App** (Dockerfile tabanlı konteyner, Port `8080`)
  * Veritabanı → **DigitalOcean Managed PostgreSQL**
* **Mobil Uyumluluk:** İki ayrı repo yapısı korunur; tüm endpoints `/api/v1/` altında OpenAPI (`drf-spectacular`) şeması ile sunulur.

---

## 2. Repository Yapısı

```text
akritas-backend/
├── config/                 # Django settings (base/local/prod), URLs, CORS, OpenAPI
├── apps/
│   ├── players/            # Kayıtsız giriş (username + avatar_pawn), session_token
│   ├── questions/          # 5 kategori, soru havuzu, ardışık max 2 kategori motoru
│   ├── matches/            # Oyun odası, 7 ilçe haritası, 5 sur kapısı kuşatması, 8 piyon yetenekleri
│   └── realtime/           # Oda durum senkronizasyonu (Polling / SSE)
├── Dockerfile
├── .dockerignore
├── entrypoint.sh
├── manage.py
├── requirements.txt
└── CLAUDE.md

akritas-frontend/
├── src/
│   ├── api/                # Axios/Fetch servisleri (VITE_API_BASE_URL)
│   ├── stores/             # Pinia stores (playerStore, matchStore)
│   ├── components/
│   │   ├── map/            # 7 ilçeli İstanbul SVG haritası + 5 Sur Kapısı Kuşatma Paneli
│   │   ├── quiz/           # 15 sn (veya Mehter etkili 9 sn) soru/tahmin modalı
│   │   ├── pawns/          # 8 Osmanlı Piyonu seçici ve aktif taktik yetenek butonları
│   │   └── ui/             # Pastel tasarım sistemi bileşenleri
│   ├── views/              # Giriş (Piyon Seçimi), Lobi, Oyun Tahtası, Maç Sonu Özeti
│   └── router/
├── package.json
└── CLAUDE.md
```

---

## 3. Oyun Kuralları ve Strateji Dinamikleri

### 3.1. Kayıtsız Giriş ve Piyon Seçimi
* Kayıt olma, şifre veya e-posta doğrulaması **yoktur**.
* Oyuncu ana ekranda `username` (2–20 karakter) girer ve **8 Osmanlı Piyonundan** birini seçer:
  1. `yeniceri` (**Yeniçeri**)
  2. `timarli_sipahi` (**Tımarlı Sipahi**)
  3. `lagimci` (**Lağımcı**)
  4. `akinci` (**Akıncı**)
  5. `topcu` (**Topçu**)
  6. `mehter` (**Mehter**)
  7. `seyhulislam` (**Şeyhülislam**)
  8. `kazasker` (**Kazasker**)
* Backend benzersiz `player_id` ve `session_token` üretir.

### 3.2. Sorular, Kategoriler ve 15 Saniye Kuralı
Oyunda **5 kategori** vardır:
1. `general_knowledge` — **Genel Kültür** (4 şıklı)
2. `chemistry` — **Kimya** (4 şıklı)
3. `closest_guess` — **En Yakını Tahmin Etme** (Sayısal değer tahmini)
4. `history` — **Tarih** (4 şıklı)
5. `pop_culture` — **Popüler Kültür** (4 şıklı)

**Kurallar:**
* **Kategori Rastgeleliği:** Her turda kategori rastgele seçilir; ancak **art arda maksimum 2 kez** aynı kategoriden soru gelebilir (`recent_categories[-1] == recent_categories[-2]` ise o kategori bir sonraki tur havuzundan çıkarılır).
* **Süre Sınırı:** Standart cevaplama süresi **15 saniyedir** (Mehter yeteneği aktifse **9 saniye**). Backend `question_started_at` üzerinden süreyi (+1.5 sn ağ toleransı ile) doğrular.
* **En Yakını Tahmin Etme (`closest_guess`):**
  * *Faz 1 (Boş İlçe Fethetme):* Tahmin, gerçek cevabın `numeric_tolerance_ratio` (varsayılan ±%20) aralığındaysa doğru sayılır.
  * *Faz 2 / Kuşatma / Kazasker Düellosu:* Her iki oyuncuya 15 saniye içinde aynı soru sorulur; gerçek değere mutlak farkı (`|tahmin - gercek|`) daha küçük olan kazanır (eşitlikte daha hızlı yanıtlayan kazanır).

### 3.3. Harita, Komşuluk Ağı ve 7 İstanbul İlçesi
Harita 7 ilçeden oluşur ve gerçek İstanbul coğrafyasına uygun komşuluk grafiğiyle çalışır:

| Kod | İlçe Adı | Kapsam / Not | Yaka | Doğrudan Komşuları |
| :--- | :--- | :--- | :--- | :--- |
| `bakirkoy` | **Bakırköy** | Zeytinburnu'nu da kapsar | Avrupa | `fatih` |
| `fatih` | **Fatih** | Tarihi Yarımada (Köprübaşı) | Avrupa | `bakirkoy`, `beyoglu`, `kadikoy` *(deniz hattı)* |
| `beyoglu` | **Beyoğlu** | Merkez | Avrupa | `fatih`, `sisli`, `besiktas` |
| `sisli` | **Şişli** | Merkez | Avrupa | `beyoglu`, `besiktas` |
| `besiktas` | **Beşiktaş** | Merkez (Köprübaşı) | Avrupa | `beyoglu`, `sisli`, `uskudar` *(Boğaz hattı)* |
| `uskudar` | **Üsküdar** | Merkez (Köprübaşı) | Anadolu | `besiktas` *(Boğaz hattı)*, `kadikoy` |
| `kadikoy` | **Kadıköy** | Merkez (Köprübaşı) | Anadolu | `uskudar`, `fatih` *(deniz hattı)* |

* **Komşuluk Kuralı (Faz 2):** Oyuncu, yalnızca **kendi sahip olduğu ilçelerden en az birine komşu olan** rakip ilçelere meydan okuyabilir. *(İstisna: Oyuncunun hiç ilçesi kalmamışsa veya `Lağımcı` yeteneğini kullandıysa haritadaki herhangi bir rakip ilçeye saldırabilir.)*

### 3.4. Oyun Fazları: Fetih, Meydan Okuma ve Başkent Sur Kapıları Kuşatması

#### Faz 1: Boş Bölgeleri Fethetme (`conquest`)
* Maç başında 7 ilçe sahipsizdir. Sırası gelen oyuncu 15 saniyelik soruyu doğru bilirse boş ilçelerden dilediği **1 ilçeyi** seçip alır. Yanılırsa sıra rakibe geçer.
* 7 ilçenin tamamı dolduğunda oyun otomatik olarak **Faz 2**'ye geçer.

#### Faz 2: Meydan Okuma ve Ceza Devri (`challenge`)
* Sırası gelen oyuncu komşuluk ağına uygun bir rakip ilçeyi hedef seçip meydan okur.
* **Doğru bilirse:** Hedef ilçeyi rakibinden alır.
* **Yanlış bilirse / süre dolarsa:** Ceza olarak **kendi sahip olduğu ilçelerden birini seçip rakibine devretmek** zorundadır (tek ilçesi varsa otomatik devredilir).

#### Faz 3: Başkent Kuşatması — 5 Sur Kapısı (`capital_siege`)
* Bir oyuncu **7 ilçenin tamamını** ele geçirdiğinde (7–0 üstünlük) oyun hemen bitmez; rakibin **Başkent Kuşatması** tetiklenir.
* Başkenti savunan oyuncunun önünde **5 Tarihi Sur Kapısı / Semt** bulunur (sırayla veya savunmacının belirlediği savunma düzeniyle):
  1. `yedikule` — **Yedikule Kapısı**
  2. `samatya` — **Samatya Kapısı**
  3. `balat` — **Balat Kapısı**
  4. `eminonu` — **Eminönü Kapısı**
  5. `sultanahmet` — **Sultanahmet (Son Kale / İç Saray)**
* **Kuşatma Mekaniği:**
  * Saldıran oyuncu her turda kalan sur kapılarından birine saldırır ve 15 saniyelik soru açılır.
  * **Saldıran doğru bilirse:** Hedef **Sur Kapısı parçalanır** (`is_breached = True`) ve bir sonraki kapıya geçilir.
  * **5 Sur Kapısının tamamı parçalandığında:** Saldıran oyuncu **Başkenti fetheder** ve maçı **nakavt (Tam Fetih)** ile anında kazanır!
  * **Saldıran yanlış bilirse (veya süre dolarsa):** Savunmacı **karşı taarruz** kazanır ve haritadaki 7 ilçeden dilediği **1 ilçeyi geri alarak** kuşatmayı kırar; oyun yeniden **Faz 2 (`challenge`)** aşamasına döner (parçalanmış sur kapıları o maç boyunca hasarlı kalır, sonraki kuşatmada kaldığı yerden devam edilir).

### 3.5. 8 Piyonun Aktif Taktik Yetenekleri (Maç Başına 1 Kullanım)
Her oyuncu maç içinde kendi turunda (veya tetikleme anında) seçtiği piyonun özel yeteneğini **1 kez** aktive edebilir:

| Piyon | Yetenek Adı | Aktif Etki ve Stratejik Risk/Ödül |
| :--- | :--- | :--- |
| **Akıncı** | *Yıldırım Baskını* | Turu doğru bilirse sırayı rakibe vermez, **üst üste 2. saldırıyı** yapar. **Risk:** 2. saldırıda yanılırsa ceza olarak **2 ilçe** kaybeder. |
| **Lağımcı** | *Sur Altı Tüneli* | Komşuluk ve Boğaz kuralını yok sayarak haritadaki **herhangi bir rakip ilçeye** doğrudan saldırır (veya kuşatmada 1 kapıyı direkt hedef seçer). |
| **Topçu** | *Ağır Bombardman* | Fethettiği ilçeye **1 tur kuşatma kilidi (dokunulmazlık)** koyar; rakip bir sonraki turda bu ilçeye karşı saldırı yapamaz. |
| **Yeniçeri** | *Garnizon Tahkimatı* | Kendi ilçelerinden birini tahkim eder (`fortified = True`). Rakip bu ilçeyi düşürmek için tek soru yerine **arka arkaya 2 soruyu** bilmek zorundadır. |
| **Mehter** | *Hücum Marşı* | Rakibin sıradaki turundan önce basılır; rakibin süresini **15 sn'den 9 sn'ye** düşürür ve soru açılana kadar kategori etiketini gizler. |
| **Şeyhülislam** | *Fetva* | Rastgele kategori seçimini iptal eder; oyuncu **5 kategoriden istediğini** kendi seçer. |
| **Tımarlı Sipahi** | *Süvari Manevrası* | Faz 2'de soru bilemeyip ceza olarak ilçe devretmesi gerektiğinde aktif edilir; **ilçe devretme cezasını iptal eder** ve sıra rakibe geçer. |
| **Kazasker** | *Hüküm Bozma* | Yanlış cevap verip ilçe kaybedeceği an tetiklenir; cezayı durdurup durumu iki oyuncu arasında **tek soruluk "En Yakını Tahmin"** düellosuna taşır. |

### 3.6. Maç Süresi ve Oyun Sonu
* Maç toplam süresi **300 saniye (5 dakika)** olarak başlar.
* Süre dolmadan **5 Sur Kapısını** yıkan oyuncu **Tam Fetih** ile kazanır.
* 5 dakika dolduğunda kimse başkenti düşürememişse, haritada **daha fazla ilçeye sahip olan oyuncu** kazanır. İlçe sayıları eşitse (ör. 3–3 veya 0–0 kuşatma anında süre biterse) parçalanan sur kapısı sayısına bakılır; o da eşitse maç **berabere** biter.

---

## 4. Veritabanı Şeması (PostgreSQL)

```sql
-- 1. Oyuncular
Player (
  id UUID PK,
  username VARCHAR(20) NOT NULL,
  pawn_type VARCHAR(20) NOT NULL, -- yeniceri, timarli_sipahi, lagimci, akinci, topcu, mehter, seyhulislam, kazasker
  session_token VARCHAR(64) UNIQUE NOT NULL,
  created_at TIMESTAMPTZ
)

-- 2. Soru Havuzu
Question (
  id UUID PK,
  category VARCHAR(30) NOT NULL, -- general_knowledge, chemistry, closest_guess, history, pop_culture
  question_type VARCHAR(20) NOT NULL, -- multiple_choice | numeric_guess
  prompt TEXT NOT NULL,
  options JSONB NULL,
  correct_option_index SMALLINT NULL,
  numeric_answer DOUBLE PRECISION NULL,
  numeric_tolerance_ratio DOUBLE PRECISION DEFAULT 0.20,
  unit_label VARCHAR(30) NULL,
  is_active BOOLEAN DEFAULT TRUE
)

-- 3. Maç Oturumu
Match (
  id UUID PK,
  room_code VARCHAR(6) UNIQUE NOT NULL,
  player1_id UUID FK(Player),
  player2_id UUID FK(Player) NULL,
  current_turn_player_id UUID FK(Player) NULL,
  phase VARCHAR(20) DEFAULT 'waiting', -- waiting | conquest | challenge | capital_siege | finished
  status VARCHAR(20) DEFAULT 'waiting', -- waiting | in_progress | completed
  duration_seconds INT DEFAULT 300,
  started_at TIMESTAMPTZ NULL,
  ends_at TIMESTAMPTZ NULL,
  player1_ability_used BOOLEAN DEFAULT FALSE,
  player2_ability_used BOOLEAN DEFAULT FALSE,
  mehter_debuff_target_id UUID FK(Player) NULL,
  winner_id UUID FK(Player) NULL,
  win_reason VARCHAR(30) NULL, -- capital_conquered | most_districts | draw
  recent_categories JSONB DEFAULT '[]'
)

-- 4. Harita İlçeleri (Her maç için 7 kayıt)
MatchDistrict (
  id UUID PK,
  match_id UUID FK(Match),
  district_code VARCHAR(20) NOT NULL, -- bakirkoy, fatih, beyoglu, sisli, besiktas, uskudar, kadikoy
  owner_id UUID FK(Player) NULL,
  is_fortified BOOLEAN DEFAULT FALSE, -- Yeniçeri tahkimatı
  locked_until_turn INT NULL, -- Topçu kuşatma kilidi
  updated_at TIMESTAMPTZ,
  UNIQUE(match_id, district_code)
)

-- 5. Başkent Sur Kapıları (Her maçta her iki oyuncu için 5'er kayıt = 10 kayıt)
MatchCapitalGate (
  id UUID PK,
  match_id UUID FK(Match),
  defender_id UUID FK(Player),
  gate_code VARCHAR(20) NOT NULL, -- yedikule, samatya, balat, eminonu, sultanahmet
  gate_order SMALLINT NOT NULL, -- 1..5
  is_breached BOOLEAN DEFAULT FALSE,
  breached_at TIMESTAMPTZ NULL,
  UNIQUE(match_id, defender_id, gate_code)
)

-- 6. Tur ve Taktik Geçmişi
MatchTurn (
  id UUID PK,
  match_id UUID FK(Match),
  turn_number INT NOT NULL,
  attacker_id UUID FK(Player),
  defender_id UUID FK(Player) NULL,
  turn_mode VARCHAR(20) NOT NULL, -- conquest | challenge | siege | kazasker_duel
  target_district_code VARCHAR(20) NULL,
  target_gate_code VARCHAR(20) NULL,
  activated_ability VARCHAR(30) NULL,
  question_id UUID FK(Question),
  time_limit_seconds INT DEFAULT 15,
  question_started_at TIMESTAMPTZ NOT NULL,
  attacker_answer JSONB NULL,
  defender_answer JSONB NULL,
  is_attacker_correct BOOLEAN NULL,
  resolved_at TIMESTAMPTZ NULL
)
```

---

## 5. REST API Tasarımı (Mobile-Ready / `/api/v1/`)

* `GET /api/v1/health/` — DigitalOcean App Platform sağlık kontrolü.
* `POST /api/v1/players/guest/` — `username` ve `pawn_type` ile giriş yapar, `player_id` ve `session_token` döner.
* `POST /api/v1/matches/` — Yeni oda oluşturur (`room_code` döner).
* `POST /api/v1/matches/{room_code}/join/` — İkinci oyuncu katılır, 7 ilçe ve 5'er sur kapısı initialize edilir, maç başlar.
* `GET /api/v1/matches/{id}/state/` — 7 ilçenin sahipliği/tahkimat/kilit durumu, her iki oyuncunun 5 sur kapısının durumu, kalan maç süresi, yetenek kullanım hakları ve aktif tur bilgisini döner.
* `POST /api/v1/matches/{id}/abilities/activate/` — Oyuncunun piyon yeteneğini aktif eder (`ability_type`, opsiyonel `target_district_code` veya `chosen_category`).
* `POST /api/v1/matches/{id}/turns/start/` — Turu başlatır (`target_district_code` veya kuşatma fazında `target_gate_code` alır), 15 sn (veya Mehter etkili 9 sn) soruyu döner.
* `POST /api/v1/matches/{id}/turns/{turn_id}/answer/` — Cevabı gönderir ve doğrular.
* `POST /api/v1/matches/{id}/districts/claim/` — Faz 1'de kazanılan boş ilçeyi alır (veya kuşatma kırıldığında savunmacının geri aldığı ilçeyi işler).
* `POST /api/v1/matches/{id}/districts/forfeit/` — Faz 2'de bilemeyen oyuncunun rakibine devretmek üzere seçtiği kendi ilçesini transfer eder.
* **OpenAPI:** `drf-spectacular` ile `/api/schema/` ve `/api/docs/` otomatik yayınlanır.

---

## 6. UI/UX ve Pastel Tasarım Sistemi

| Kullanım Alanı | Renk Adı | Hex Kodu |
| :--- | :--- | :--- |
| Ana Arka Plan | Sıcak Krem / Kırık Beyaz | `#FAF8F5` |
| Kart & Modal Yüzeyi | Saf Yumuşak Beyaz | `#FFFFFF` |
| Ana Metin & Konturlar | Koyu Antrasit / Lacivert | `#242438` |
| **Oyuncu 1 (Bölge Rengi)** | Pastel Mercan / Şeftali | `#FF8A80` |
| **Oyuncu 2 (Bölge Rengi)** | Pastel Turkuaz / Nane | `#64DFDF` |
| **Sahipsiz İlçe Rengi** | Sıcak Taş Grisi | `#E5E0D8` |
| **Sur Kapısı (Sağlam / Yıkık)** | Pastel Altın `#FFE082` / Kül `#CFD8DC` | — |
| Kategori: Genel Kültür | Pastel Lavanta | `#BDB2FF` |
| Kategori: Kimya | Pastel Nane Yeşili | `#9BF6FF` |
| Kategori: En Yakını Tahmin | Pastel Kayısı | `#FFD6A5` |
| Kategori: Tarih | Pastel Sarı | `#FDFFB6` |
| Kategori: Popüler Kültür | Pastel Pembe | `#FFADAD` |

* **Görsel Dil:** Piyon kartları ve Mevlanakapı logosuyla uyumlu kalın koyu konturlu (`2.5px #242438`), yuvarlatılmış düz vektör (flat vector) illüstrasyon dili.
* **Başkent Kuşatması Arayüzü:** Bir oyuncu 7 ilçeyi tamamladığında ekranın üst/yan bölümünde **5 Sur Kapısı Kuşatma Şeridi** (`Yedikule → Samatya → Balat → Eminönü → Sultanahmet`) açılır; her yıkılan kapıda taş/tuğla kırılma animasyonu gösterilir.

---

## 7. DigitalOcean App Platform Deployment

* **Frontend (Static Site):** `akritas.<domain>.com` → `akritas-frontend` (`npm ci && npm run build` → `dist/`, Catchall Document: `index.html`, Env: `VITE_API_BASE_URL`).
* **Backend (Web Service / App):** `api.akritas.<domain>.com` → `akritas-backend` (`Dockerfile` ile port `8080`, Health Check: `/api/v1/health/`).
* **Veritabanı:** DigitalOcean Managed PostgreSQL (`DATABASE_URL`).

**`Dockerfile` (`akritas-backend`):**
```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev gcc && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x /app/entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/entrypoint.sh"]
```

**`entrypoint.sh`:**
```sh
#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8080} --workers 2 --threads 4 --timeout 60
```

---

## 8. Claude Code Uygulama Sırası
1. **Backend Çekirdek & Docker:** Django + DRF + PostgreSQL, `Dockerfile`, `entrypoint.sh`, `/api/v1/health/`, modeller (`Player`, `Question`, `Match`, `MatchDistrict`, `MatchCapitalGate`, `MatchTurn`) ve 5 kategoride seed verisi.
2. **Oyun & Kuşatma Motoru:** Komşuluk grafiği doğrulaması, ardışık max 2 kategori seçici, 15/9 sn süre kontrolü, 8 piyon aktif yetenek servisleri ve 5 sur kapısı kuşatma geçişleri + `pytest` testleri.
3. **Frontend & Harita/Kuşatma UI:** Piyon seçimi, pastel tema, 7 ilçeli interaktif İstanbul SVG haritası, aktif yetenek kartları ve 5 Sur Kapısı kuşatma barı.
4. **Uçtan Uca Test & DigitalOcean Deploy:** Oda eşleşme döngüsü ve App Platform Static Site + Docker App yayınlama.
---

## 9. Uygulama Notları (gerçekleşen kararlar)

Bu bölüm dokümanın belirsiz bıraktığı yerlerde kodda verilen kararları kaydeder. Kodla çelişirse kod geçerlidir.

* **Piyon anahtarı:** `sipahi` (dokümandaki `timarli_sipahi` yerine; veritabanında kayıtlı olduğu için korundu). Diğerleri aynı.
* **Renkler:** Bölge/piyon rengi oyuncu sırasına değil **karaktere** bağlıdır (frontend `data/avatars.ts`). Aynı karakter seçilirse ikinci oyuncuya yedek renk verilir.
* **Yetenekler** (`apps/matches/abilities.py`, durum `Match.effects`, uç `POST /matches/{id}/abilities/activate/`):
  * Akıncı: yalnızca meydan okuma aşamasında, kendi sırasında, soru başlamadan önce kuşanılır. İlk saldırı kazanılırsa ikinci saldırı hakkı doğar. İkinci saldırıda yanılırsa oyuncu seçtiği ilçeye ek olarak **rastgele bir ilçe daha** kaybeder (ilçe kalmadıysa kaybedecek bir şey yoktur).
  * Lağımcı: komşuluğu yok sayar; kuşatmada istediği sur kapısını seçer.
  * Topçu: fetih/meydan okumada kazanılan ilçe, kazanılan turdan sonraki **1 turda** saldırıya kapalıdır.
  * Yeniçeri: kendi ilçesini tahkim eder (`target_district_code`); saldıran art arda 2 soruyu bilmelidir (2. soru, 1. sonucu gösterildikten ~4 sn sonra başlar). Tahkimat ilçe düşünce kalkar. Kuşatma başlayınca tüm tahkimat/kilitler silinir.
  * Mehter: rakibin **saldırı olarak** başlattığı bir sonraki turda süre 9 sn ve kategori gizli (süre, o turun savunanı için de 9 sn'dir).
  * Şeyhülislam: `chosen_category` ile bir sonraki sorunun kategorisini seçer.
  * Sipahi / Kazasker: yalnızca meydan okumayı kaybedip **ilçe devri seçimi beklerken** kullanılır. Sipahi cezayı iptal eder, sıra rakibe geçer. Kazasker tek soruluk `closest_guess` düellosu açar; kazanan ilçesini korur, kaybeden normal cezayı çeker.
  * Kuşanılmış yetenek, tur başlatılmadan süre dolarsa iade edilir. Bilgisayarın yeteneği yoktur.
* **Komşuluk:** kendi ilçesine komşu rakip ilçeye saldırılır. Uygun hedef yoksa (hepsi kilitliyse) kural gevşetilir.
* **Kuşatma:** bir oyuncu hiç ilçesi kalmayınca rakibi 7-0 ile kuşatmayı başlatır; saldıran sırayı kaybetmez, kapılar sırayla yıkılır. Saldıran yanılırsa savunan, saldıranın bir ilçesini geri alır (`districts/claim/`, `kind=retake`), faz tekrar `challenge`, sıra savunana geçer. Kapı hasarı maç boyunca kalıcıdır. Süre dolarsa ilçe sayısı, eşitse yıkılan kapı sayısı karar verir.
* **Bitiş nedenleri:** `time_up`, `capital_conquered`, `forfeit`, `disconnect`, `expired`, `cancelled` (`all_conquered` artık üretilmez).
* **Zorluk:** sorular `difficulty` (1-3) taşır. Kuşatmada kapılar sırayla 1,1,2,2,3 zorlukta sorulur; normal oyunda tur ilerledikçe zorlaşır.
* **Joker:** oyuncu başına maçta bir kez, soru ekranındayken: çoktan seçmelide iki yanlış şık elenir, sayısal tahminde ±%50 aralık ipucu görünür (yalnızca kullanana).
