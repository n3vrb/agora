# Agora

[English](README.md)

Agora, yapay zekâ karakterleriyle sesli düşünmek için bir Windows masaüstü uygulaması. Bir fikri birlikte tartışmak için masa açabilir ya da bir karakterle baş başa konuşabilirsin. Her karakterin kişiliğini ve onu canlandıran modeli seçebilirsin.

## Kurulum ve açılış

Windows x64 için [Agora_1.1.0_x64-setup.exe](https://github.com/n3vrb/agora/releases/download/v1.1.0/Agora_1.1.0_x64-setup.exe) yükleyicisini çalıştır ve Başlat menüsünden **Agora**’yı aç. Yükleyici masaüstü kısayolu sunar ve gerekiyorsa Microsoft Edge WebView2’yi kurar. Python hizmeti pakete dahildir. Bu sürümün yükleyicisi imzasızdır, Windows SmartScreen uyarı gösterebilir.

Pencereyi kapatınca Agora sistem tepsisine gizlenir. Tepsiden yeniden açabilir veya **Çıkış** ile uygulamayı ve yerel hizmeti kapatabilirsin. **Windows ile başlat** seçeneği tepsi menüsündedir ve varsayılan olarak kapalıdır. Uygulama masaüstü bilgisayarlar içindir. Telefon sürümü yoktur.

## Kendi modelini bağla

Hangi sağlayıcılara erişilebildiğini **Ayarlar → Bağlantılar** bölümünden kontrol et. Sağlayıcının komut satırı aracını ayrıca kur ve kendi hesabınla giriş yap. Durumu yeniledikten sonra **Modeller** bölümünden bir karaktere model ata. Karakterin model seçimi tüm masalarda ve baş başa sohbetlerde geçerlidir. Kurulum sırasında aynı modeli henüz modeli olmayan tüm karakterlere uygulayabilirsin.

| Sağlayıcı | Bağlantı |
| --- | --- |
| Codex üzerinden ChatGPT | Codex erişimi olan ChatGPT hesabınla `codex login` komutunu kullan. |
| Claude Code üzerinden Claude | Claude Code erişimi olan hesabınla `claude auth login --claudeai` komutunu kullan. |
| Google Antigravity üzerinden Gemini | Antigravity hesabınla `agy login` komutunu kullan. |
| Ollama | `ollama serve` komutuyla hizmeti aç, `ollama pull <model>` ile modeli kur ve Agora’da seç. |
| GitHub Copilot | İsteğe bağlı sağlayıcıyı etkinleştir ve Copilot CLI’da `/login` ile giriş yap. |
| OpenRouter | İsteğe bağlı ücretli sağlayıcıyı etkinleştir, Agora’yı başlatmadan önce kendi `OPENROUTER_API_KEY` ortam değişkenini ayarla ve bir model kimliği seç. |

Bulut sağlayıcıları, karakterlerin bağlama uygun yanıt verebilmesi için sohbet bağlamını alır. Yerel komut satırı oturumları kendi hesabındaki kota ve faturalandırma ayarlarını kullanır. **Kullanım** ekranı sağlayıcı ve model bazında kaydedilen yanıtları sayar. Kota ve ücret bilgisi için sağlayıcının hesap ekranına bak. Bir masadaki tüm katılımcılara Ollama modeli atadığında o sohbetin model istekleri bilgisayarında kalır.

## Sohbet ve karakterler

- En az iki karakterle masa oluştur veya bir masayı düzenle. Ayrı bir sohbet için **Baş başa** bölümünden karakter seç.
- **Yanıtla** ile bir mesajın yazarına söz ver veya **@** kullanarak katılımcıları çağır. `@herkes` tüm katılımcıları çağırır. Ayrıntılı cevap için `/detay` kullan.
- **Serbest tartışma** modunda karakterler 2–10 yanıtlık bir sınır içinde birbirlerine yanıt verebilir. **Durdur** ile turu kapat.
- **Karakterler** bölümünden ad, avatar, kişilik yönergesi, ilgi alanları, ton, üslup ve bakış açısı düzenlenebilir. Karakter tanımlarını JSON olarak içe veya dışa aktarabilirsin.
- **Ayarlar → Hafıza** açık sohbette arama yapar. **Görünüm** bölümünden Türkçe ve İngilizce arasında veya açık ve koyu tema arasında geçiş yapabilirsin.

## Yerel veriler

Sohbetler ve ayarlar `%USERPROFILE%\.agora` altında saklanır. Veri konumunu `AGORA_DATA` ile değiştirebilirsin. Yerel hizmet `127.0.0.1` adresinde çalışır. Masaüstü uygulaması boş bir bağlantı noktası kullanır. **Altay**, Entegrasyonlar bölümünde kapalı bir önizleme olarak görünür. Bağlantı ayrıntılarını [Altay entegrasyonu](docs/altay.md) belgesinde bulabilirsin.

İlk çalıştırma, aynı veri klasöründe önceki Agora sürümünün ayarlarını ve mesajlarını içe aktarır. SQLite günlüğüne yazılmış ve onaylanmış kayıtlar da aktarılır. Agora özgün dosyaları değiştirmeden okur ve kopyalarını `legacy-backups` klasörüne alır. Aktarılan veriler ve yeni sohbetler `agora-v2.sqlite3` dosyasında saklanır. Hermes tabanlı eski Agora açıksa önce onu kapat ve aktarımdan sonra sohbetlere bu sürümden devam et. Yeni kurulumlar Hermes’ten bağımsız çalışır.

## Kaynaktan çalıştırma ve derleme

Python 3.10 veya üzeri kuruluysa kaynak dizininden `Agora.cmd` dosyasını açabilir ya da şu komutu kullanabilirsin.

```powershell
python -m pip install pypdf==6.19.0
python -X utf8 agora.py --open
```

Kaynaktan başlatıldığında varsayılan bağlantı noktası 8741’dir. Ayrı bir örnek açmak için `AGORA_PORT` ve `AGORA_DATA` kullan. Arka uç testlerini `python -X utf8 -m unittest -v test_agora test_documents test_monitor` ile çalıştır.

x64 yükleyicisini derlemek için PowerShell 7, Python, Node.js ve npm, Rust MSVC ve Visual Studio C++ Build Tools gerekir.

```powershell
pwsh -File .\desktop\build.ps1
```

Yükleyici `desktop/dist/Agora_1.1.0_x64-setup.exe` yoluna yazılır. Derleme seçenekleri için [Windows paketleme](desktop/README.md) belgesine bak.

## Belge paylaşımı ve canlı kotalar

Mesaj alanındaki ataşla PDF, TXT, MD veya CSV ekle. Dosya başına sınır 12 MB. Bir masada aynı anda üç belge seçebilirsin. Belgeyi kaldırmak için ataş menüsündeki silme işlemini kullan. Seçimden çıkarmak yalnızca sonraki turlarda paylaşımı durdurur.

Metin çıkarma bilgisayarında bir kez yapılır. Çıkarılan metin yerel veri klasöründe masa bazında saklanır. Taranmış PDF’ler için önce OCR gerekir. Her turda soruyla ilgili bölümler veya özet için farklı sayfalardan örnekler seçilir. Toplam 4.200 karaktere kadar aynı alıntı her yanıt veren modele gönderilir. Her çağrı sağlayıcı kotasını kullanır. Bu yöntem belgenin tümünü incelemeyi garanti etmez. Sohbete yazılmış alıntılar dosya silindiğinde geçmişte kalır.

**Ayarlar → Modeller** altında karaktere sağlayıcı ve model seç. Codex ve Antigravity seçenekleri yerel araçlardan alınır. **Kullanım** paneli açıkken yaklaşık dakikada bir yenilenir. CLI tarafından bildirilen kalan yüzdeler ve yenilenme zamanı, Agora yanıt sayılarından ayrı gösterilir. Kota bilgisi bulunamadığında sağlayıcı hesabını kontrol et. Antigravity içindeki Claude ve GPT kotası, doğrudan bağlanan Claude ve ChatGPT hesaplarından ayrıdır.
