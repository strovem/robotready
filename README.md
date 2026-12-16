# RobotReady (v0.1 — M1 Deterministic Core)

**RobotReady**, kentsel yaya segmentlerinin farklı tekerlekli servis/teslimat robotu profilleriyle fiziksel ve operasyonel uyumluluğunu değerlendirmek üzere tasarlanan, üretici bağımsız, kanıt-tabanlı bir karar destek prototipidir.

> [!IMPORTANT]
> Bu sürüm **M0 (Foundation)** ve **M1 (Deterministic Core)** aşamalarını içerir. FastAPI servisi, dış OSM içe aktarımı, görüntü modeli ağırlıkları ve harita arayüzü henüz etkin değildir. İçerilen robot profilleri hipotetiktir; test ağı tamamen sentetiktir. Hesaplanan rotalar yalnızca modellenmiş planlama çıktısıdır; saha doğrulaması, yasal onay veya güvenlik garantisi niteliği taşımaz.

## Mimari ve Dizin Yapısı

```text
robotready/
├── AGENTS.md                        # Kodlama ajanı kuralları
├── MASTER_PLAN.md                   # Kapsam ve modüler mimari
├── DATA_CONTRACT.md                 # Kanonik veri ve karar sözleşmesi v0.1
├── TASKS.md                         # Aşama (Milestone) kapıları
├── PROJECT_STATE.md                 # Oturum ilerleme ve test kayıtları
├── PROMPTS.md                       # Aşama ve devir promptları
├── .env.example                     # Güvenli lokal yapılandırma örneği
├── .gitignore
├── backend/
│   ├── pyproject.toml               # Python paket ve pytest tanımı
│   ├── requirements.lock.txt        # Çözümlenmiş bağımlılık sürümleri
│   ├── robotready/
│   │   ├── models.py                # Doğrulamalı Pydantic v2 domain modelleri
│   │   ├── cli.py                   # Çevrimdışı deterministik CLI demosu
│   │   ├── __main__.py              # `python3 -m robotready` giriş noktası
│   │   ├── core/
│   │   │   ├── profiles.py          # İki hipotetik robot profili (narrow/wider)
│   │   │   ├── score.py             # Saf deterministik segment skorlayıcı (M1)
│   │   │   └── route.py             # Strict NetworkX graf rota çözücü (M1)
│   │   ├── providers/
│   │   │   ├── geo/synthetic.py     # Sentetik ağ yükleyici ve graf kurucu
│   │   │   └── vision/              # M3 için ayrılmış arayüz paketi
│   │   └── api/                     # M2 için ayrılmış FastAPI paketi
│   └── tests/
│       ├── test_models.py           # Şema, birim, aralık, belirsizlik testleri
│       ├── test_profiles.py         # Hipotetik profil doğrulama testleri
│       ├── test_synthetic_fixture.py# Sentetik ağ ve graf bağlantı testleri
│       ├── test_score.py            # M1 eşik, kapsam, belirsizlik, monotonluk testleri
│       └── test_route.py            # M1 yeniden rotalama, no-path, CLI testleri
├── data/
│   ├── synthetic/
│   │   └── synthetic_pedestrian_network.json  # 10 düğüm, 11 segment sentetik ağ
│   └── manifests/
│       └── data_manifest.json       # Veri kaynağı ve lisans kayıtları
└── docs/
    ├── decisions/0001-m0-foundation-and-data-contract.md
    └── evaluation/README.md
```

## Kurulum, Testler ve Çevrimdışı CLI Demo

Önkoşul: Python 3.11+ (bu ortamda Python 3.12.16 doğrulandı). Çekirdek motor internet erişimi, yapay zekâ modeli, API anahtarı veya GPU gerektirmez.

```bash
# 1. Çekirdek ve geliştirici bağımlılıklarını kurun
pip install -r backend/requirements.lock.txt
pip install --no-build-isolation --no-deps -e ./backend

# 2. Tüm M0 + M1 otomatik testlerini çalıştırın
cd backend && pytest -v

# 3. Çevrimdışı CLI demosunu çalıştırın (tüm senaryolar ve iki robot profili)
python3 -m robotready.cli

# İsteğe bağlı: belirli bir profil / başlangıç-bitiş / JSON çıktı
python3 -m robotready.cli --profile wider_robot_v1 --start N_HUB --end N_DEST_A --format json
```

## Deterministik Karar ve Rotalama Mantığı (`RULE_VERSION = 0.1.0-exp`)

1. **Sert Kısıtlar (Hard Checks):** Yaya erişimi (`pedestrian_allowed`), fiziksel engel (`hard_blocked_obstruction` / `obstacle_rating_0_100 == 0`), uyumsuz yüzey (`surface_type`), net genişlik (`width_m + 2 * clearance_margin_m`), azami eğim (`max_abs_slope_pct`), azami basamak (`max_step_m`) ve gerekiyorsa ağ bağlantısı (`minimum_network_rating`) kısa devre yapılmadan değerlendirilir.
   - Herhangi bir sert kısıt ihlali → `blocked`
   - İhlal yok ancak sert kısıt verisi eksik/null veya eşik değer ölçüm belirsizlik aralığının (`uncertainty_interval`) içinde kalıyorsa → `unknown` (geçiş verilmez)
   - Tüm sert kısıtlar doğrulanıp geçerse → `compatible`
2. **Yumuşak Skorlama ve Kapsam (Coverage):** `width_suitability` (25), `surface_quality` (15), `slope_suitability` (15), `obstacle_rating` (20), `network_rating` (15), `crossing_rating` (10) ağırlıkları yalnızca bilinen uygulanabilir kriterler üzerinden normalize edilir. `coverage_0_1 < 0.60` ise `score_0_100 = null` döner; hiçbir yumuşak skor `blocked`/`unknown` durumunu geçersiz kılamaz.
3. **Rotalama (Strict Default):** Varsayılan `strict` mod yalnızca `compatible` ve `score_0_100 != null` olan segmentleri `cost = length_m * (1 + 2 * (100 - score) / 100)` maliyetiyle yönlü/yönsüz graf üzerinde çözer; uygun bağlı yol yoksa `no_path` döner.

## Veri, Lisans ve Bilinen Kısıtlar

- **Sentetik Veri Ayrımı:** `data/synthetic/synthetic_pedestrian_network.json` tamamen sentetik bir test fikstürüdür (`dataset_mode="synthetic"`, `is_synthetic=True`, `license_id="CC0-1.0-SYNTHETIC"`).
- **Hipotetik Profiller & Ağırlıklar:** `narrow_robot_v1`, `wider_robot_v1` ve skor ağırlıkları demo amaçlıdır; ampirik olarak doğrulanmış üretici veya saha limitleri değildir.
- **M2–M5 Beklemede:** HTTP API, izinli GeoJSON/OSM içe aktarma, gerçek görüntü modeli adaptörü ve yerel harita arayüzü sonraki aşamalardadır.
