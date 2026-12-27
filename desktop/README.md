# Agora Windows uygulaması

Agora’nın Windows x64 sürümü Tauri ve Microsoft Edge WebView2 kullanır. Yükleyici web arayüzünü ve PyInstaller ile paketlenmiş yerel hizmeti içerir. Kurulum için yönetici yetkisi ve ayrı bir Python kurulumu gerekmez. WebView2 eksikse yükleyici Microsoft’un kurulum aracını indirir.

## Yükleyiciyi derleme

Windows x64 üzerinde PowerShell 7, Python 3.11 veya üzeri, Node.js ve npm, Rust MSVC araç zinciri ve Visual Studio’nun C++ Build Tools bileşenleri gerekir. İlk derleme, paketleme araçları (`PyInstaller`, `@tauri-apps/cli`) ve paketlenen Python çalışma zamanı bağımlılıkları (`pypdf 6.19.0`, `Pillow 13.0.0`, `pypdfium2 5.15.2` ve `pypdfium2_raw` PDFium DLL ile lisans metadatası) için internet bağlantısı kullanır ve bunları `desktop/tooling/` altına indirir. Yerel Windows OCR betiği (`backend/ocr.ps1`) de PyInstaller paketine eklenir.

```powershell
pwsh -File .\desktop\build.ps1
```

Yükleyici `desktop/dist/Agora_1.3.1_x64-setup.exe` yoluna yazılır. Yalnızca uygulama ve yerel hizmetin yürütülebilir dosyalarını derlemek için `-SkipBundle` ekleyin. Bu iki dosya `desktop/work/target/x86_64-pc-windows-msvc/release/` altında birlikte çalışır.

## Kullanım

Başlat menüsünden **Agora**’yı açın. Yükleyicinin bitiş ekranından masaüstü kısayolu da oluşturabilirsiniz. Pencerenin kapatma düğmesi Agora’yı sistem tepsisine gizler. Pencereyi tepsi simgesiyle yeniden açın veya tepsi menüsündeki **Çıkış** ile uygulamayı ve yerel hizmeti kapatın. **Windows ile başlat** seçeneği tepsi menüsündedir ve varsayılan olarak kapalıdır.

İkinci kez açıldığında Agora mevcut pencereyi gösterir. Yerel hizmet yalnızca `127.0.0.1` üzerinde çalışır ve Windows boş bir bağlantı noktası atar. Agora verileri varsayılan olarak kullanıcı profilinin `.agora` klasöründe saklanır. `AGORA_DATA` ile başka bir veri klasörü seçilebilir.
