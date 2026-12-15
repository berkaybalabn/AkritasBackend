# Akritas — Proje Teknik ve Ürün Dökümanı (v1.2)

## 1. Proje Özeti
**Akritas**, İstanbul'un 7 merkezi ilçesi üzerinde geçen, iki oyunculu, süreye ve stratejiye dayalı bir bilgi ve bölge fetih oyunudur. Oyuncular 15 saniyelik turlarda 5 farklı kategoriden gelen soruları yanıtlayarak önce haritadaki boş ilçeleri fetheder, ardından rakibin ilçelerine meydan okuyarak harita hakimiyeti kurmaya çalışır.

* **Backend Stack:** Python 3.12+, Django 5+, Django REST Framework (DRF), PostgreSQL 16 (Gunicorn + Docker)
* **Frontend Stack:** Vue.js 3 (Composition API), Vite, Pinia, Vue Router, Tailwind CSS
* **Deployment & Altyapı:** DigitalOcean App Platform
  * `akritas-frontend` → **Static Site** (CDN + Otomatik SSL)
  * `akritas-backend` → **Web Service / App** (Dockerfile tabanlı konteyner)
  * Veritabanı → **DigitalOcean Managed PostgreSQL**
* **Mimari Yaklaşım:** Ayrı iki repository (`akritas-backend` ve `akritas-frontend`), %100 API-first backend (ileride geliştirilecek iOS/SwiftUI mobil istemcisiyle birebir uyumlu).

---

## 2. Repository Yapısı
Proje iki bağımsız repository olarak konumlandırılır:

```text
akritas-backend/
├── config/                 # Django ayarları (base/local/prod), URL yönlendirmeleri, CORS, OpenAPI
├── apps/
│   ├── players/            # Kayıtsız kullanıcı adı & oturum token yönetimi
│   ├── questions/          # 5 kategori, soru havuzu ve rastgele seçim motoru
│   ├── matches/            # Oyun odası, 7 ilçe harita durumu, fetih & meydan okuma motoru
│   └── realtime/           # Oda durum senkronizasyonu (Polling / SSE / Channels)
├── Dockerfile              # DigitalOcean App Platform Web Service imajı
├── .dockerignore           # Gereksiz dosyaları imaj dışında tutar
├── entrypoint.sh           # migrate + collectstatic + gunicorn başlatıcı
├── manage.py
├── requirements.txt
└── CLAUDE.md

akritas-frontend/
├── src/
│   ├── api/                # Axios/Fetch istemcisi (VITE_API_BASE_URL tabanlı)
│   ├── stores/             # Pinia state yönetimi (playerStore, matchStore)
│   ├── components/
│   │   ├── map/            # İnteraktif 7 ilçeli İstanbul SVG haritası
│   │   ├── quiz/           # 15 sn geri sayım, çoktan seçmeli & sayısal tahmin kartları
│   │   └── ui/             # Pastel butonlar, rozetler, skor ve süre çubukları
│   ├── views/              # Giriş, Lobi/Oda Eşleşme, Oyun Ekranı, Maç Sonu Özeti
│   └── router/
├── public/
│   └── _redirects          # veya App Platform Static Site catch-all kuralı (/* -> /index.html)
├── package.json
└── CLAUDE.md
```

---

## 3. Oyun Kuralları ve İş Mantığı

### 3.1. Kullanıcı Girişi (Auth-Free / Hızlı Giriş)
* Kayıt olma, şifre, e-posta veya doğrulama akışı **yoktur**.
* Kullanıcı ana ekranda yalnızca `username` (2–20 karakter) girerek oyuna başlar.
* Backend benzersiz bir `player_id` ve hafif bir oturum anahtarı (`session_token`) üretir; istemci bunu `localStorage` (mobilde `Keychain`/`UserDefaults`) içinde saklar.

### 3.2. Kategoriler ve Seçim Algoritması
Oyunda **5 kategori** bulunur:
1. `general_knowledge` — **Genel Kültür**
2. `chemistry` — **Kimya**
3. `closest_guess` — **En Yakını Tahmin Etme** (Sayısal değer tahmini)
4. `history` — **Tarih**
5. `pop_culture` — **Popüler Kültür**

**Kategori Değişim Kuralı:**
* Her turda kategori rastgele (`random`) seçilir.
* **Art arda maksimum 2 kez** aynı kategoriden soru gelebilir.
* Son 2 sorunun kategorisi aynıysa (`history[-1] == history[-2]`), bir sonraki turda o kategori aday havuzundan geçici olarak çıkarılır ve kalan 4 kategori arasından rastgele seçim yapılır.
* Aynı maç içinde daha önce sorulmuş sorular tekrar sorulmaz.

### 3.3. Soru Tipleri ve 15 Saniye Kuralı
* **Süre Sınırı:** Her sorunun cevaplama süresi **15 saniyedir**. Backend `question_started_at` zaman damgasını tutar; 15 saniyeyi (ağ gecikmesi için +1.5 sn tolerans hariç) aşan cevaplar geçersiz/yanlış sayılır.
* **Standart Kategoriler (Genel Kültür, Kimya, Tarih, Popüler Kültür):** 4 şıklı çoktan seçmeli yapı. Doğru şıkkı işaretleyen kazanır.
* **En Yakını Tahmin Etme (`closest_guess`):** Sayısal cevabı olan sorular sorulur (ör. *"Boğaziçi Köprüsü'nün uzunluğu kaç metredir?"*).
  * *Faz 1 (Boş Yer Fethetme):* Soruyu yanıtlayan oyuncunun tahmini, gerçek değere tanımlı tolerans aralığı (ör. ±%20) içindeyse doğru sayılır.
  * *Faz 2 (Meydan Okuma):* Aynı soru hem saldıran hem savunan oyuncuya 15 saniye içinde sorulur. Gerçek cevaba mutlak farkı (`|tahmin - gercek_deger|`) daha küçük olan oyuncu turu kazanır. Eşitlik durumunda daha hızlı yanıt veren kazanır.

### 3.4. Harita ve 7 İstanbul İlçesi
Harita 7 stratejik bölgeden oluşur:

| Kod | İlçe / Bölge Adı | Kapsam Notu | Yaka |
| :--- | :--- | :--- | :--- |
| `fatih` | **Fatih** | Tarihi Yarımada | Avrupa |
| `bakirkoy` | **Bakırköy** | Zeytinburnu'nu da kapsar | Avrupa |
| `beyoglu` | **Beyoğlu** | Merkez | Avrupa |
| `sisli` | **Şişli** | Merkez | Avrupa |
| `besiktas` | **Beşiktaş** | Merkez | Avrupa |
| `uskudar` | **Üsküdar** | Merkez | Anadolu |
| `kadikoy` | **Kadıköy** | Merkez | Anadolu |

### 3.5. Oyun Fazları (Fetih ve Meydan Okuma)

#### Faz 1: Boş Bölgeleri Fethetme
* Maç başında 7 ilçenin tamamı sahipsizdir (`owner = null`).
* Sırası gelen oyuncuya 15 saniyelik bir soru yöneltilir.
* **Doğru bilirse:** Haritada henüz sahipsiz olan ilçelerden dilediği **1 ilçeyi** seçer ve ilçenin sahibi olur. Ardından sıra rakibe geçer.
* **Yanlış bilirse veya süre dolarsa:** İlçe alamaz, sıra doğrudan rakibe geçer.
* 7 ilçenin tamamı sahiplenildiği anda oyun otomatik olarak **Faz 2**'ye geçer.

#### Faz 2: Meydan Okuma ve Ceza Devri
* Sırası gelen oyuncu, **rakibinin sahip olduğu** ilçelerden birini hedef seçerek **meydan okur**.
* Soru açılır (15 saniye):
  * **Meydan okuyan oyuncu doğru bilirse:** Hedeflenen ilçe rakibinden alınır ve meydan okuyan oyuncuya geçer.
  * **Meydan okuyan oyuncu yanlış bilirse (veya süre dolarsa):** Ceza olarak **kendi sahip olduğu ilçelerden birini seçip rakibine devretmek** zorundadır. *(Oyuncunun elinde yalnızca 1 ilçe varsa seçim ekranı atlanır ve o ilçe otomatik rakibe devredilir; oyuncunun 0 ilçesi kalırsa rakip tüm haritayı fethettiği için maç erken biter.)*

### 3.6. Maç Süresi ve Oyun Sonu
* Maç başladığında genel geri sayım sayacı (`MATCH_DURATION_SECONDS`) çalışır (varsayılan: **300 saniye / 5 dakika**, maç ayarlarından yapılandırılabilir).
* Süre dolduğunda aktif soru varsa tamamlanır ve maç biter.
* **Kazanan:** Süre sonunda **daha fazla ilçeye sahip olan oyuncu** kazanır (ör. 4–3, 5–2). İlçe sayıları eşitse sonuç **berabere** ilan edilir.

---

## 4. Veritabanı Şeması (PostgreSQL)

```sql
-- 1. Oyuncular (Kayıtsız hızlı giriş)
Player (
  id UUID PK,
  username VARCHAR(20) NOT NULL,
  session_token VARCHAR(64) UNIQUE NOT NULL,
  created_at TIMESTAMPTZ
)

-- 2. Soru Havuzu
Question (
  id UUID PK,
  category VARCHAR(30) NOT NULL, -- general_knowledge, chemistry, closest_guess, history, pop_culture
  question_type VARCHAR(20) NOT NULL, -- multiple_choice | numeric_guess
  prompt TEXT NOT NULL,
  options JSONB NULL, -- Çoktan seçmeli için ["A", "B", "C", "D"]
  correct_option_index SMALLINT NULL,
  numeric_answer DOUBLE PRECISION NULL, -- En yakını tahmin etme için
  numeric_tolerance_ratio DOUBLE PRECISION DEFAULT 0.20,
  unit_label VARCHAR(30) NULL, -- örn: "metre", "yıl", "°C"
  is_active BOOLEAN DEFAULT TRUE
)

-- 3. Maç Oturumu
Match (
  id UUID PK,
  room_code VARCHAR(6) UNIQUE NOT NULL,
  player1_id UUID FK(Player),
  player2_id UUID FK(Player) NULL,
  current_turn_player_id UUID FK(Player) NULL,
  phase VARCHAR(20) DEFAULT 'waiting', -- waiting | conquest | challenge | finished
  status VARCHAR(20) DEFAULT 'waiting', -- waiting | in_progress | completed
  duration_seconds INT DEFAULT 300,
  started_at TIMESTAMPTZ NULL,
  ends_at TIMESTAMPTZ NULL,
  winner_id UUID FK(Player) NULL,
  is_draw BOOLEAN DEFAULT FALSE,
  recent_categories JSONB DEFAULT '[]' -- Ardışık max 2 kategori kontrolü için
)

-- 4. Harita Bölge Sahipliği (Her maç için 7 satır)
MatchDistrict (
  id UUID PK,
  match_id UUID FK(Match),
  district_code VARCHAR(20) NOT NULL, -- fatih, bakirkoy, beyoglu, sisli, besiktas, uskudar, kadikoy
  owner_id UUID FK(Player) NULL,
  updated_at TIMESTAMPTZ,
  UNIQUE(match_id, district_code)
)

-- 5. Tur ve Soru Geçmişi
MatchTurn (
  id UUID PK,
  match_id UUID FK(Match),
  turn_number INT NOT NULL,
  attacker_id UUID FK(Player),
  defender_id UUID FK(Player) NULL,
  target_district_code VARCHAR(20) NULL, -- Faz 2 meydan okunan ilçe
  question_id UUID FK(Question),
  question_started_at TIMESTAMPTZ NOT NULL,
  attacker_answer JSONB NULL,
  defender_answer JSONB NULL,
  is_attacker_correct BOOLEAN NULL,
  transferred_district_code VARCHAR(20) NULL, -- Kazanılan veya ceza olarak verilen ilçe
  resolved_at TIMESTAMPTZ NULL
)
```

---

## 5. REST API Tasarımı (Mobile-Ready / `/api/v1/`)
Tüm iş kuralları backend üzerinde çalışır; Vue.js web arayüzü ve ileride yazılacak iOS (SwiftUI) uygulaması yalnızca bu uçları tüketir:

* `GET /api/v1/health/` — DigitalOcean App Platform sağlık kontrolü (`{"status": "ok", "db": "connected"}`).
* `POST /api/v1/players/guest/` — Kullanıcı adı ile giriş yapar, `player_id` ve `session_token` döner.
* `POST /api/v1/matches/` — Yeni oyun odası oluşturur ve 6 haneli `room_code` döner.
* `POST /api/v1/matches/{room_code}/join/` — İkinci oyuncu odaya katılır, maç başlar (`started_at` ve `ends_at` set edilir).
* `GET /api/v1/matches/{id}/state/` — Haritadaki 7 ilçenin sahipliğini, kalan maç süresini, aktif fazı, sıradaki oyuncuyu ve aktif tur bilgisini döner.
* `POST /api/v1/matches/{id}/turns/start/` — Sıradaki oyuncu için yeni tur ve kategori kuralına uygun rastgele soru üretir (Faz 2'de `target_district_code` alır).
* `POST /api/v1/matches/{id}/turns/{turn_id}/answer/` — 15 saniye içinde cevabı gönderir ve doğrular.
* `POST /api/v1/matches/{id}/districts/claim/` — Faz 1'de doğru bilen oyuncunun seçtiği boş ilçeyi üzerine alır.
* `POST /api/v1/matches/{id}/districts/forfeit/` — Faz 2'de bilemeyen oyuncunun rakibine devretmek üzere seçtiği kendi ilçesini transfer eder.
* **API Dokümantasyonu:** `drf-spectacular` ile `/api/schema/` ve `/api/docs/` otomatik üretilir (Swift model üretimi için hazır).

---

## 6. UI/UX ve Pastel Tasarım Sistemi
Gençlere hitap eden, enerjik ama uzun süreli bakışta gözü yormayan **pastel renk paleti** kullanılır:

| Kullanım Alanı | Renk Adı | Hex Kodu |
| :--- | :--- | :--- |
| Ana Arka Plan | Sıcak Krem / Kırık Beyaz | `#FAF8F5` |
| Kart & Modal Yüzeyi | Saf Yumuşak Beyaz | `#FFFFFF` |
| Ana Metin | Yumuşak Antrasit | `#2B2D42` |
| **Oyuncu 1 (Bölge Rengi)** | Pastel Mercan / Şeftali | `#FF8A80` |
| **Oyuncu 2 (Bölge Rengi)** | Pastel Turkuaz / Nane | `#64DFDF` |
| **Sahipsiz İlçe Rengi** | Sıcak Taş Grisi | `#E5E0D8` |
| Kategori: Genel Kültür | Pastel Lavanta | `#BDB2FF` |
| Kategori: Kimya | Pastel Nane Yeşili | `#9BF6FF` |
| Kategori: En Yakını Tahmin | Pastel Kayısı | `#FFD6A5` |
| Kategori: Tarih | Pastel Sarı | `#FDFFB6` |
| Kategori: Popüler Kültür | Pastel Pembe | `#FFADAD` |

* **Harita Bileşeni:** İstanbul Boğazı'nı ve 7 ilçeyi stilize, yuvarlatılmış hatlarla gösteren özel SVG harita. Hover durumunda ilçe hafif büyür, sahiplik değişiminde yumuşak renk geçiş animasyonu uygulanır.

---

## 7. DigitalOcean App Platform Deployment Mimarisi

Proje **DigitalOcean App Platform** üzerinde iki ayrı bileşen ve bir yönetilen veritabanı olarak yayınlanır:

* **Frontend (Static Site):** `akritas.<domain>.com` → `akritas-frontend` reposundan build edilir (`npm run build` → `dist/`). Docker gerektirmez, CDN üzerinden otomatik SSL ile sunulur. SPA yönlendirmeleri için **Catchall Document** olarak `index.html` tanımlanır.
* **Backend (Web Service / App):** `api.akritas.<domain>.com` → `akritas-backend` reposundaki `Dockerfile` kullanılarak konteyner olarak derlenir ve çalıştırılır. Hem Vue web istemcisi hem de ileride yazılacak iOS uygulaması bu adrese istek atar.
* **Veritabanı (Managed PostgreSQL):** DigitalOcean Managed PostgreSQL kümesi üzerinden `DATABASE_URL` ile backend uygulamasına bağlanır.

### 7.1. Backend Docker Yapılandırması (`akritas-backend`)
DigitalOcean App Platform'un standart HTTP portu olan **8080** üzerinden çalışacak şekilde aşağıdaki dosyalar repo kök dizininde bulunur:

**`Dockerfile`:**

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# PostgreSQL istemci ve derleme bağımlılıkları
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x /app/entrypoint.sh

EXPOSE 8080

ENTRYPOINT ["/app/entrypoint.sh"]
```

**`entrypoint.sh`:**
```bash
#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:${PORT:-8080} \
    --workers 2 \
    --threads 4 \
    --timeout 60
```

**`.dockerignore`:**
```text
.git
.gitignore
.env
.venv
venv
__pycache__
*.pyc
.pytest_cache
.DS_Store
staticfiles
```

### 7.2. Production Paketleri ve Ortam Değişkenleri
* **Backend (`requirements.txt` Production Ekleri):**
  * `gunicorn`
  * `psycopg[binary]`
  * `dj-database-url`
  * `django-cors-headers`
  * `whitenoise` (Django Admin ve `/api/docs/` statik dosyalarının konteyner içinden sunulması için)
* **Backend App Platform Ortam Değişkenleri:**
  * `DEBUG=False`
  * `SECRET_KEY=<güçlü-rastgele-anahtar>`
  * `DATABASE_URL=${db.DATABASE_URL}` (DigitalOcean Managed PostgreSQL bağlantısı)
  * `ALLOWED_HOSTS=api.akritas.<domain>.com`
  * `CORS_ALLOWED_ORIGINS=https://akritas.<domain>.com`
  * `CSRF_TRUSTED_ORIGINS=https://api.akritas.<domain>.com,https://akritas.<domain>.com`
* **App Platform Health Check Ayarı:**
  * HTTP Path: `/api/v1/health/` | Port: `8080`
* **Frontend Static Site Yapılandırması (`akritas-frontend`):**
  * **Build Command:** `npm ci && npm run build`
  * **Output Directory:** `dist`
  * **Catchall Document:** `index.html` (Vue Router `history` modu için zorunlu)
  * **Build-Time Environment Variable:** `VITE_API_BASE_URL=https://api.akritas.<domain>.com/api/v1`

---

## 8. Claude Code Geliştirme Planı
Projeyi Claude Code ile adım adım inşa ederken izlenecek sıra:
1. **Backend Kurulum & Docker Hazırlığı:** Django + DRF + PostgreSQL bağlantısı, `dj-database-url`, `whitenoise`, CORS ayarları, `/api/v1/health/` ucu, `Dockerfile`, `.dockerignore`, `entrypoint.sh` ve modeller (`Player`, `Question`, `Match`, `MatchDistrict`, `MatchTurn`) + 5 kategoride örnek soru `seed` komutu.
2. **Oyun Motoru & Birim Testleri:** Ardışık maksimum 2 kategori seçici, 15 sn süre doğrulama, Faz 1 fetih ve Faz 2 meydan okuma/ceza devri servisleri + `pytest` testleri.
3. **Frontend & İnteraktif SVG Harita:** Vue 3 + Pinia kurulumu, `VITE_API_BASE_URL` yapılandırması, pastel tema tokenları, 7 ilçeli SVG harita ve 15 saniyelik soru/tahmin modalı.
4. **Uçtan Uca Maç Döngüsü & App Platform Deploy:** Lobi, oda kodu ile eşleşme, otomatik durum yenileme, maç sonu skor ekranı ve DigitalOcean App Platform üzerinde Static Site + Docker App deploy.