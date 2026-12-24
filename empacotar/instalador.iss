; Uso: iscc /DVersao=0.2.0 empacotar\instalador.iss
#ifndef Versao
  #error Informe a versão com /DVersao=
#endif

[Setup]
; Nunca mude o AppId: é ele que faz uma versão nova instalar por cima da antiga.
AppId={{6E0B8C52-3F0A-4C4E-9A57-1D7C5E2B9F34}
AppName=Lara Search
AppVersion={#Versao}
AppVerName=Lara Search {#Versao}
DefaultDirName={localappdata}\Programs\Lara Search
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=LaraSearchAberto
SetupIconFile=icone.ico
UninstallDisplayIcon={app}\LaraSearch.exe
UninstallDisplayName=Lara Search
OutputDir=..\dist
OutputBaseFilename=Instalar Lara Search {#Versao}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[InstallDelete]
; Tira os arquivos da versão anterior. O índice e as configurações ficam em outra pasta.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\LaraSearch\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Lara Search"; Filename: "{app}\LaraSearch.exe"
Name: "{autodesktop}\Lara Search"; Filename: "{app}\LaraSearch.exe"

[Run]
Filename: "{app}\LaraSearch.exe"; Description: "Abrir o Lara Search agora"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Etapa: TUninstallStep);
var
  Pasta: String;
begin
  if Etapa = usPostUninstall then
  begin
    Pasta := ExpandConstant('{localappdata}\Lara Search');
    if DirExists(Pasta) then
      if SuppressibleMsgBox('Apagar também o índice de busca e as configurações?' + #13#10#13#10 +
        'Seus documentos não serão apagados. Se for instalar o Lara Search de novo, escolha Não.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(Pasta, True, True, True);
  end;
end;
