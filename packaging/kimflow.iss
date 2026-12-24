; The Windows installer. It installs for the current user only, so it needs no administrator password.
[Setup]
AppId={{6C1C1B0E-6E0B-4C55-9B7E-5D0F6B1A7C42}
AppName=KimFlow
AppVersion={#AppVersion}
AppPublisher=KimFlow
DefaultDirName={localappdata}\Programs\KimFlow
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=KimFlowIsRunning
OutputDir=..\dist
OutputBaseFilename=KimFlow-Setup
SetupIconFile=kimflow.ico
UninstallDisplayIcon={app}\kimflow.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[InstallDelete]
; Start clean, because updating the YouTube reader changes files that the installer put here.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\frontend"

[Files]
Source: "..\build\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "kimflow.ico"; DestDir: "{app}"

[Dirs]
Name: "{%USERPROFILE}\Videos\KimFlow\library"; Flags: uninsneveruninstall
Name: "{%USERPROFILE}\Videos\KimFlow\music"; Flags: uninsneveruninstall

[Tasks]
Name: desktopicon; Description: "Put KimFlow on the desktop"

[Icons]
Name: "{userprograms}\KimFlow\KimFlow"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\run.py"""; WorkingDir: "{app}"; IconFilename: "{app}\kimflow.ico"; AppUserModelID: "KimFlow"
Name: "{userprograms}\KimFlow\My clips and music"; Filename: "{%USERPROFILE}\Videos\KimFlow"
Name: "{userdesktop}\KimFlow"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\run.py"""; WorkingDir: "{app}"; IconFilename: "{app}\kimflow.ico"; AppUserModelID: "KimFlow"; Tasks: desktopicon

[Run]
Filename: "{app}\python\python.exe"; Parameters: "-m compileall -q ""{app}\python\Lib"" ""{app}\backend"""; StatusMsg: "Preparing KimFlow for a faster start..."; Flags: runhidden
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\run.py"""; WorkingDir: "{app}"; Description: "Start KimFlow"; Flags: postinstall nowait skipifsilent
; After an update from inside KimFlow, open it again.
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\run.py"""; WorkingDir: "{app}"; Flags: nowait; Check: Updating

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
{ backend\updates.py starts this installer with /WAITFOR=<its process number>, and then closes KimFlow. }
function OpenProcess(Access: LongWord; Inherit: LongWord; Id: LongWord): LongWord; external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Handle: LongWord; Milliseconds: LongWord): LongWord; external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: LongWord): LongWord; external 'CloseHandle@kernel32.dll stdcall';

function Updating: Boolean;
begin
  Result := ExpandConstant('{param:WAITFOR|}') <> '';
end;

function InitializeSetup: Boolean;
var
  Handle: LongWord;
begin
  if Updating then begin
    Handle := OpenProcess($100000, 0, StrToIntDef(ExpandConstant('{param:WAITFOR|}'), 0));
    if Handle <> 0 then begin
      WaitForSingleObject(Handle, 30000);
      CloseHandle(Handle);
    end;
  end;
  Result := True;
end;
