Add-Type -AssemblyName System.Windows.Forms
$dlg = New-Object System.Windows.Forms.SaveFileDialog
$dlg.Title = "Куда сохранить установщик VoiceAgentSetup.exe"
$dlg.Filter = "Исполняемый файл (*.exe)|*.exe"
$dlg.FileName = "VoiceAgentSetup.exe"

if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
    $outExe = $dlg.FileName
    $srcDir = "C:\voice_agent\install"
    $sedPath = "C:\voice_agent\build.sed"

    $sedContent = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$outExe
FriendlyName=Voice AI Assistant Setup v1.2
AppLaunched=cmd.exe /c install.bat
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="install.bat"
FILE1="agent.py"
FILE2="settings_gui.py"
[SourceFiles]
SourceFiles0=$srcDir
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
"@
    [System.IO.File]::WriteAllText($sedPath, $sedContent, [System.Text.Encoding]::GetEncoding(1251))
    Start-Process "iexpress.exe" -ArgumentList "/N $sedPath" -Wait
    Remove-Item $sedPath -Force -ErrorAction SilentlyContinue
    Write-Host "Готово! Установщик сохранён: $outExe" -ForegroundColor Green
}
