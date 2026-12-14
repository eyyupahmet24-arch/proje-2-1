#ifndef BundleRoot
  #error BundleRoot is required
#endif
#ifndef BrandRoot
  #error BrandRoot is required
#endif

[Setup]
AppId={{2B07E5A7-81AB-4E9B-8C22-B66322E7FA5E}
AppName=Arama 2.1
AppVersion=2.1
AppPublisher=Arama 2.1
AppComments=Türkçe Vikipedi arama ve sorgu gözlem uygulaması
DefaultDirName={localappdata}\Programs\Arama21
DefaultGroupName=Arama 2.1
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern light
WizardSizePercent=110,110
WizardImageFile={#BrandRoot}\welcome.png
WizardSmallImageFile={#BrandRoot}\wizard.png
SetupIconFile={#BrandRoot}\Arama21.ico
UninstallDisplayIcon={app}\Arama21.exe
OutputBaseFilename=Arama21-Kurulum
Compression=lzma2/fast
SolidCompression=yes
DisableWelcomePage=no
DisableProgramGroupPage=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Messages]
WelcomeLabel2=Arama 2.1 ve yerel Türkçe Vikipedi dizini bu bilgisayara kurulacak.%n%nKurulumdan sonra arama ve belge okuma çevrimdışı kullanılabilir.
InstallingLabel=Uygulama ve Vikipedi dizini seçtiğin klasöre kopyalanıyor.
FinishedHeadingLabel=Arama 2.1 hazır

[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; Flags: unchecked

[Files]
Source: "{#BundleRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Arama 2.1"; Filename: "{app}\Arama21.exe"
Name: "{autodesktop}\Arama 2.1"; Filename: "{app}\Arama21.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Arama21.exe"; Description: "Arama 2.1’i aç"; Flags: nowait postinstall skipifsilent

[Code]
var
  CopyProgress: TNewStaticText;

procedure InitializeWizard;
begin
  CopyProgress := TNewStaticText.Create(WizardForm);
  CopyProgress.Parent := WizardForm.InstallingPage;
  CopyProgress.Left := WizardForm.ProgressGauge.Left;
  CopyProgress.Top := WizardForm.ProgressGauge.Top + WizardForm.ProgressGauge.Height + ScaleY(12);
  CopyProgress.Caption := 'Dosyalar hazırlanıyor…';
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var
  Percent: Integer;
begin
  if MaxProgress > 0 then begin
    Percent := Round(100.0 * CurProgress / MaxProgress);
    CopyProgress.Caption := Format('Kurulum ilerlemesi  %d%%', [Percent]);
  end;
end;
