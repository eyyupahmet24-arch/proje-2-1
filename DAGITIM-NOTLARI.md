# Arama 2.1 dağıtım notları

## Vikipedi verisi

Windows paketindeki Türkçe Vikipedi metinleri, Vikipedi katkıda bulunanlarının eseridir. Paket, 1 Kasım 2026 tarihli Wikimedia dışa aktarımının ana makale alanını kullanır. Yönlendirmeler ayıklanmış, Viki işaretlemesi temizlenmiş ve metin yerel arama için sıkıştırılıp dizinlenmiştir. Belge penceresindeki **Vikipedi’de aç** düğmesi kaynak revizyona ve sayfanın geçmişine erişim sağlar.

İşlenmiş Vikipedi metinleri CC BY-SA 4.0 lisansıyla sunulur. Paket yalnızca makale metinlerini içerir. Arayüzde ağdan yüklenen görsellerin kaynak ve lisans bilgilerine **Görsel kaynağı** düğmesinden erişilir.

[Wikimedia veri kaynağı](https://dumps.wikimedia.org/other/mediawiki_content_current/trwiki/2026-11-01/xml/bzip2/) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [Wikimedia kullanım koşulları](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)

## Windows paketindeki bağımlılıklar

Qt, PySide6 ve Shiboken, Qt Company ve diğer katkıda bulunanların eseridir. Dağıtım LGPL 3.0 koşullarıyla ayrı, dinamik olarak yüklenen DLL ve PYD dosyalarını kullanır. Bu dosyalar kurulumun `_internal` klasöründe uyumlu derlemelerle değiştirilebilir. LGPL kapsamındaki bileşenleri değiştirmek ve değişiklikleri hata ayıklamak için tersine mühendislik yapılabilir. LGPL ve GPL metinleri kurulumun `licenses` klasöründedir.

Sürüm 2.1.0, Qt, PySide6 ve Shiboken 6.12.1 ile oluşturulmuştur. Python lisansı `licenses/Python-LICENSE.txt` dosyasındadır. PyStemmer, lxml, mwparserfromhell, zstandard, Pillow ve PyInstaller bildirimleri `_internal` altındaki ilgili `.dist-info` klasörlerindedir.

[Qt 6.12.1 kaynak arşivi](https://download.qt.io/official_releases/qt/6.12/6.12.1/single/qt-everywhere-src-6.12.1.tar.xz) · [PySide6 ve Shiboken 6.12.1 kaynak arşivi](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/pyside-setup-everywhere-src-6.12.1.tar.xz) · [Qt lisans bilgisi](https://doc.qt.io/qt-6.12/licensing.html)
