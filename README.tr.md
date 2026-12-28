# Agora

[English](README.md)

Agora, yapay zekâ karakterleriyle sesli düşünmek için bir Windows masaüstü uygulaması. Bir fikri birlikte tartışmak için masa açabilir ya da bir karakterle baş başa konuşabilirsin. Her karakterin kişiliğini ve onu canlandıran modeli seçebilirsin.

## Kurulum ve açılış

Windows x64 yükleyicisini [GitHub Sürümleri (en son)](https://github.com/n3vrb/agora/releases/latest) sayfasından indirip çalıştır ve Başlat menüsünden **Agora**’yı aç. Yükleyici masaüstü kısayolu sunar ve gerekiyorsa Microsoft Edge WebView2’yi kurar. Python hizmeti pakete dahildir. Bu sürümün yükleyicisi imzasızdır, Windows SmartScreen uyarı gösterebilir.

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
- **Serbest tartışma** modunda ilk karakterler aynı anda yazar: biri sana doğrudan cevap verir, biri fikrini büyütür, en fazla biri itiraz eder. Sonra birbirlerine tepki verirler. Son söz alan bir sonuç, taslak ya da sıradaki adımı bırakıp sana bir soru sorar. **Otomatik** seçiliyken tur, yazdığına göre 1–8 mesaj sürer ve yeni bir şey çıkmazsa erken biter. İstersen 2–10 arasında kesin bir üst sınır da seçebilirsin. Adıyla çağırdığın karakterler ve `/oyla` bu sınıra girmez.
- Masaya eklediğin dosyalar masanın hafızasında kalır. Dosyalar ve eski mesajlar bir kez özetlenir, karakterler bu ortak özeti kullanır. Kaynak görmek için “kaynağı ne?” diye sor.
- **Durdur** ile turu kapat.
- **Karakterler** bölümünden ad, avatar, kişilik yönergesi, ilgi alanları, ton, üslup ve bakış açısı düzenlenebilir. Karakter tanımlarını JSON olarak içe veya dışa aktarabilirsin.
- **Ayarlar → Hafıza** açık sohbette arama yapar. **Görünüm** bölümünden Türkçe ve İngilizce arasında veya açık ve koyu tema arasında geçiş yapabilirsin.

## Yerel veriler

Sohbetler ve ayarlar `%USERPROFILE%\.agora` altında saklanır. Veri konumunu `AGORA_DATA` ile değiştirebilirsin. Yerel hizmet `127.0.0.1` adresinde çalışır. Masaüstü uygulaması boş bir bağlantı noktası kullanır. **Altay**, Entegrasyonlar bölümünde kapalı bir önizleme olarak görünür. Bağlantı ayrıntılarını [Altay entegrasyonu](docs/altay.md) belgesinde bulabilirsin.

İlk çalıştırma, aynı veri klasöründe önceki Agora sürümünün ayarlarını ve mesajlarını içe aktarır. SQLite günlüğüne yazılmış ve onaylanmış kayıtlar da aktarılır. Agora özgün dosyaları değiştirmeden okur ve kopyalarını `legacy-backups` klasörüne alır. Aktarılan veriler ve yeni sohbetler `agora-v2.sqlite3` dosyasında saklanır. Hermes tabanlı eski Agora açıksa önce onu kapat ve aktarımdan sonra sohbetlere bu sürümden devam et. Yeni kurulumlar Hermes’ten bağımsız çalışır.

## Kaynaktan çalıştırma ve derleme

Windows’ta Python 3.10 veya üzeri ile `pypdf`, `Pillow 13.0.0` ve `pypdfium2 5.15.2` kuruluysa kaynak dizininden `Agora.cmd` dosyasını açabilir ya da şu komutu kullanabilirsin.

```powershell
python -m pip install pypdf==6.19.0 Pillow==13.0.0 pypdfium2==5.15.2
python -X utf8 agora.py --open
```

Kaynaktan başlatıldığında varsayılan bağlantı noktası 8741’dir. Ayrı bir örnek açmak için `AGORA_PORT` ve `AGORA_DATA` kullan. Arka uç testlerini `python -X utf8 -m unittest -v test_agora test_documents test_monitor test_ocr` ile çalıştır.

Yerel 1.3.2 x64 yükleyicisini derlemek için PowerShell 7, Python (`pypdf`, `Pillow 13.0.0` ve `pypdfium2 5.15.2` ile), Node.js ve npm, Rust MSVC ve Visual Studio C++ Build Tools gerekir.

```powershell
pwsh -File .\desktop\build.ps1
```

Yerel derleme yükleyiciyi `desktop/dist/Agora_1.3.2_x64-setup.exe` yoluna yazar. Derleme seçenekleri için [Windows paketleme](desktop/README.md) belgesine bak.

## Belge paylaşımı ve canlı kotalar

Mesaj alanındaki ataşla PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), TXT, MD, CSV veya görsel ekle. Dosya başına sınır 50 MB, mesaj başına on dosya. Aynı dosya ikinci kez eklenmez, yeni sürümü için değiştirme seçeneği sunulur. Herkese açık bir sayfanın adresini de ekleyebilirsin; sayfa doğrudan bilgisayarından açılır, giriş isteyen sayfalar okunmaz. Uzun belgelerde bir bölüm atlandıysa ataş menüsü bunu gösterir ve kalanını işletebilirsin. Belgeyi kaldırmak için ataş menüsündeki silme işlemini kullan. Seçimden çıkarmak yalnızca sonraki turlarda paylaşımı durdurur.

Metin çıkarma bilgisayarında bir kez yapılır. Çıkarılan metin yerel veri klasöründe masa bazında saklanır. 1.1.1 sürümünden itibaren Windows OCR metinsiz sayfaları bilgisayarında otomatik okur. Windows’ta bir OCR dili kurulu olmalıdır. Özel adları ve sayıları asıl belgeyle karşılaştır. Her turda soruyla ilgili bölümler veya özet için farklı sayfalardan örnekler seçilir. Toplam 4.200 karaktere kadar aynı alıntı her yanıt veren modele gönderilir. Her çağrı sağlayıcı kotasını kullanır. Bu yöntem belgenin tümünü incelemeyi garanti etmez. Sohbete yazılmış alıntılar dosya silindiğinde geçmişte kalır.

**Ayarlar → Modeller** altında karaktere sağlayıcı ve model seç. Codex ve Antigravity seçenekleri yerel araçlardan alınır. **Kullanım** paneli açıkken yaklaşık dakikada bir yenilenir. CLI tarafından bildirilen kalan yüzdeler ve yenilenme zamanı, Agora yanıt sayılarından ayrı gösterilir. Kota bilgisi bulunamadığında sağlayıcı hesabını kontrol et. Antigravity içindeki Claude ve GPT kotası, doğrudan bağlanan Claude ve ChatGPT hesaplarından ayrıdır.

## Grup sohbeti ve masa hafızası

Karakterler yazarken de mesaj gönderebilirsin; grup yarım kalanı bırakıp yeni mesajına döner. Mesajlara emoji bırakabilir, önemli olanları sabitleyebilir, `/oyla <soru>` ile herkesten kısa bir oy isteyebilirsin. Bir oylama, masadaki her karakter için bir model çağrısı yapar.

**Masanın hafızası** panelinde masa talimatını, sabitlenen mesajları, dosya özetlerini ve sohbet notlarını görür ve düzenlersin. Bunlar her mesajla birlikte karakterlerin modellerine gönderilir. Uzun dosyalar bir kez, uzayan sohbetler ise aralıklarla bir model tarafından özetlenir.

## Görsel analizi ve PDF görselleri (1.2.0)

1.2.0 sürümü, **PDF** dosyalarının yanında **JPG**, **PNG** ve **WEBP** görsellerini destekler. Görselleri dosya yükleyerek, `Ctrl+V` ile ekran görüntüsü yapıştırarak veya sohbete sürükleyip bırakarak ekleyebilirsin.

- **Varsayılan ekonomik tek analizör ve grup önbelleği:** Varsayılan akışta tek bir analizör model (otomatik seçilen veya senin belirlediğin belirli bir model) görseli bir kez inceler. Üretilen görsel açıklaması grup (masa) bazında önbelleğe alınır ve katılımcılarla paylaşılır; böylece görsel her turda her modele tekrar gönderilmez.
- **Doğrudan ve konsey incelemesi:** Belirli bir karakterin görseli doğrudan incelemesi için `@Feynman /incele` veya `@Feynman sen de bir incele` yazabilirsin. Konsey düzeyinde doğrudan inceleme yalnızca görsel girdiyi destekleyen modellerle sınırlıdır ve görsel birden fazla modele gönderildiği için daha yüksek kota ve maliyet oluşturur.
- **Veri akışı, yerel depolama ve gizlilik:** Özgün görsel içerik, seçilen model veya modellere (analizör, doğrudan çağrılan karakter veya desteklenen konsey üyeleri) yeniden boyutlandırılarak gönderilir. Yüklenen dosyalar, çıkarılan görseller ve önbelleğe alınan açıklamalar yerel Agora veri klasöründe saklanır. Bulut sağlayıcıları yeniden boyutlandırılmış görseli kendi hesabın üzerinden alır; hassas veya özel görselleri bulut modellerine göndermekten kaçın.
- **Sınırlar ve belirsizlik:** Görsel analiz küçük yazıları, sayıları, etiketleri veya grafikleri yanlış okuyabilir; önemli ayrıntıları asıl görsel veya PDF ile doğrula. PDF’lerdeki tüm grafikler otomatik olarak algılanmayabilir (örneğin bazı vektör çizimler veya karmaşık düzenler atlanabilir). 1.2.0 öncesinde yüklenen eski PDF’lerdeki görseller için dosyanın yeniden yüklenmesi gerekebilir. Agora doğruluk, eksiksiz algılama veya kota/maliyet konusunda genel bir garanti vermez; sonuçlar ve kullanım seçilen model(ler)e ve sağlayıcı sınırlarına bağlıdır.
