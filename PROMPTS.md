# RobotReady — Agent prompts (Codex / Antigravity / other)

## First session: paste the entire block below into your coding agent
> Bu klasör RobotReady teknik MVP'sinin başlangıç paketidir. Önce AGENTS.md, MASTER_PLAN.md, DATA_CONTRACT.md, TASKS.md ve PROJECT_STATE.md dosyalarını birlikte oku. Mevcut çalışma dizinini ve araç/runtime durumunu incele. Var olan dosyaları veya kullanıcı değişikliklerini silme. AGENTS.md'deki yaklaşımı tüm oturum boyunca uygula. Yalnızca M0 — Foundation aşamasını tamamla: Python modüler proje iskeletini, tipli veri modellerini, iki hipotetik robot profilini, en az 8 segmentli açıkça sentetik test ağını ve otomatik testleri gerçek dosyalar halinde oluştur. Şimdilik arayüz, büyük model ağırlıkları, ücretli API, cloud deployment ve saha çalışması yok. Proje AI modeline bağlı olmadan lokal çalışabilmeli. Plan vermekle kalma; dosyaları yaz, mümkünse testleri çalıştır, gerçek çıktıları bildir, README ve PROJECT_STATE.md güncelle. Eksik/mümkün olmayan şeyleri uydurma. M0 kabul kriterleri sonunda özetle, sonraki tek adımı göster ve M1'e otomatik geçme. Türkçe iletişim kur.
 
## Follow-up milestones (paste only when previous gate is complete)
**M1:** PROJECT_STATE.md ve TASKS.md'yi oku. M1'i uygula: robot profiline özgü hard constraint, coverage ve belirsizlik işleyen skorlayıcı, graph routing ve offline CLI demo. Tüm edge-case testlerini çalıştır, dur. Mock ve sentetik veriyi belirt. Sonuçta değişen dosyaları ve test komutlarını yaz.
 
**M2:** Repo durumu ve önceki testleri kontrol et. M2'yi uygula. FastAPI ve küçük izinli GeoJSON/OSM veri içe aktarma katmanı oluştur. Bilinmeyeni null bırak; kaldırım verisi yoksa varsayma. Bağlantı engelliyse açıkça bildir. API testlerini çalıştır, state ve docs güncelle.
 
**M3:** M3'ü uygula. Önce mevcut cihazı ve uygun lisanslı model/checkpoint seçeneklerini doğrula; bir gerçek görüntü modeli seç. Ağırlıklar büyükse/ücret gerekiyorsa onay al. Gerçek inference ile mock'u ayır. İzinli görüntü üzerinde gerçek model çalıştır, sonuçları kaydet. Görselden metrik ölçüm uydurma. Model çalışmıyorsa doğru şekilde BLOCKED olarak kaydet. Test et ve dur.
 
**M4:** M4'ü uygula. Minimal profesyonel web dashboard'u gerçek API ile bağla. Profil değişikliği, segment detayı, kaynak/coverage, rota ve no-path durumları çalışmalı. Harita ile veri kaynağı uyumlu ve atıflı olsun; veri ve tile yoksa dürüst fallback. Sentetik veri etiketini kaldırma. Test et ve dur.
 
**M5:** M5'i uygula. Uygulamayı temiz kurulum koşulunda doğrula, testleri ve demo talimatlarını kaydet. Hataları düzelt, kabul kriterlerini açıkça karşılaştır. Yapmadığın şeyi tamamlandı diye işaretleme. Devam backlog'u bırak.

## Resume / switch agent
> RobotReady'nin mevcut repo sürümünü devral. AGENTS.md, PROJECT_STATE.md, TASKS.md ve son diff/log'u oku. Son testleri tekrar çalıştırabiliyorsan çalıştır. Önceki ajanla aynı hedef ve veri sözleşmesine bağlı kal. Bitmemiş en erken milestone'u belirle; mevcut işi silmeden yalnızca onu tamamla. Aşama değişikliği ve maliyetli işlemler için kullanıcıya danış. Çıkışta state dosyasını güncelle.

## Independent reviewer
> Kod yazmaya başlamadan RobotReady'nin son milestone'unu bağımsız incele. Veri sözleşmesi, belirsizlik, sentetik veri etiketleri, lisans, erişim koşulları, skor/routing edge case'leri, testlerin gerçekten yürütülüp yürütülmediği ve yeniden üretilebilirlik açısından somut dosya/satır bazlı bulgular çıkar. Önce kritik sorunları sıralayıp düzeltme önerisi ver; kullanıcı istemeden kapsamlı refactor yapma.

## Usage
1. Extract this kit into a new local RobotReady directory (not into an unrelated existing repo).
2. Open the same folder in your coding agent (Codex or Antigravity); grant access to that folder. No need to open both simultaneously.
3. Paste first-session prompt. Inspect changes and test output.
4. Save changes in Git if desired; start next milestone only after the gate passes.
5. When moving to another agent, use the same repository snapshot and the resume prompt. PROJECT_STATE.md is the handoff source of truth; do not let two agents edit the same files concurrently.
