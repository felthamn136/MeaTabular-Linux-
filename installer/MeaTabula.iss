#ifndef BuildDir
  #define BuildDir AddBackslash(SourcePath) + "..\dist\MeaTabularBP"
#endif
#ifndef BackupTool
  #define BackupTool "..\dist\installer-tools\MeaTabulaBackup.exe"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist\installer"
#endif
#ifndef AppId
  #define AppId "MeaTabula.Personal.Beta"
#endif
#ifdef AppVersion
  #error AppVersion is read from the application build and must not be overridden.
#endif
#define VersionFile FileOpen(AddBackslash(BuildDir) + "_internal\bp_app\assets\app_version.txt")
#if !VersionFile
  #error The application build is missing its version file. Rebuild the application first.
#endif
#define AppVersion Trim(FileRead(VersionFile))
#call FileClose(VersionFile)
#if AppVersion == ""
  #error The application build version file is empty.
#endif

[Setup]
AppId={#AppId}
AppName=Mea Tabula Beta
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Mea Tabula Beta
DefaultGroupName=Mea Tabula Beta
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=MeaTabula-Beta-Setup-{#AppVersion}
SetupIconFile=..\bp_app\assets\mea_tabula_application_icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\MeaTabularBP.exe
#ifdef SignedBuild
SignTool=MeaTabulaSign
SignedUninstaller=yes
#endif

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Excludes: "*.sqlite*,*.db,*.db-*,*.db3,*.db3-*,*.s3db,*.s3db-*,*.csv,ubpm.json,device.json,appearance.json,.primary-database-required"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#BackupTool}"; Flags: dontcopy

[Icons]
Name: "{group}\Mea Tabula Beta"; Filename: "{app}\MeaTabularBP.exe"
Name: "{autodesktop}\Mea Tabula Beta"; Filename: "{app}\MeaTabularBP.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MeaTabularBP.exe"; Description: "Launch Mea Tabula"; Flags: nowait postinstall skipifsilent

[Code]
var
  RemoveUserData: Boolean;
  DatabaseFolder, TransferFolder: String;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
  ErrorFile: String;
  Lines: TArrayOfString;
begin
  Result := '';
  if FindWindowByWindowName('MeaTabularBP') <> 0 then begin
    Result := 'Close all copies of Mea Tabula before installing, then try again.';
    exit;
  end;
  ErrorFile := ExpandConstant('{tmp}\backup-error.txt');
  ExtractTemporaryFile('MeaTabulaBackup.exe');
  if not Exec(ExpandConstant('{tmp}\MeaTabulaBackup.exe'),
      '--error-file "' + ErrorFile + '"', '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then begin
    Result := 'Could not start the database backup. No application files were installed.';
  end else if ExitCode <> 0 then begin
    Result := 'The database backup failed. No application files were installed.';
    if LoadStringsFromFile(ErrorFile, Lines) and (GetArrayLength(Lines) > 0) then
      Result := Result + #13#10#13#10 + Lines[0];
  end;
end;

function InitializeUninstall: Boolean;
var
  Home, LocalData: String;
begin
  Result := True;
  RemoveUserData := False;
  if UninstallSilent then
    exit;

  Home := GetEnv('USERPROFILE');
  LocalData := GetEnv('LOCALAPPDATA');
  if Home = '' then begin
    MsgBox('The user profile could not be located. Uninstall will keep all personal data.',
      mbInformation, MB_OK);
    exit;
  end;
  DatabaseFolder := AddBackslash(Home) + 'MeaTabula-Beta';
  if LocalData = '' then
    TransferFolder := AddBackslash(Home) + '.mea-tabular-bp-beta'
  else
    TransferFolder := AddBackslash(LocalData) + 'MeaTabularBP-Beta';

  if MsgBox('Do you also want to remove all personal data in these folders?' + #13#10#13#10 +
      DatabaseFolder + #13#10 + TransferFolder + #13#10#13#10 +
      'This includes the database, backups, settings, transfer files and any other files in these folders. ' +
      'Copies saved elsewhere and the Windows Bluetooth pairing will not be removed.' + #13#10#13#10 +
      'Choose No to keep your data.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
    exit;

  if MsgBox('Permanently remove these folders and their contents? This cannot be undone. ' +
      'Linked folders are not followed, so their contents may remain.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
    exit;

  if FindWindowByWindowName('MeaTabularBP') <> 0 then begin
    MsgBox('Close all copies of Mea Tabula before removing personal data, then uninstall again.',
      mbError, MB_OK);
    Result := False;
    exit;
  end;
  RemoveUserData := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Failed: String;
begin
  if (CurUninstallStep <> usPostUninstall) or not RemoveUserData then
    exit;
  if FindWindowByWindowName('MeaTabularBP') <> 0 then begin
    MsgBox('Mea Tabula is open, so personal data was not removed. Close it and remove the data folders manually:' + #13#10 +
      DatabaseFolder + #13#10 + TransferFolder, mbError, MB_OK);
    exit;
  end;
  Failed := '';
  if DirExists(DatabaseFolder) then begin
    if not DelTree(DatabaseFolder, True, True, True) then
      Failed := DatabaseFolder;
  end else if FileExists(DatabaseFolder) then
    Failed := DatabaseFolder;
  if DirExists(TransferFolder) then begin
    if not DelTree(TransferFolder, True, True, True) then
      Failed := Failed + #13#10 + TransferFolder;
  end else if FileExists(TransferFolder) then
    Failed := Failed + #13#10 + TransferFolder;
  if Failed <> '' then
    MsgBox('Some personal data could not be removed. Check these folders manually:' + #13#10 +
      Failed, mbError, MB_OK);
end;
