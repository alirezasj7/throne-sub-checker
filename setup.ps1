$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m pip install PyYAML==6.0.3
if ($LASTEXITCODE) {throw 'PyYAML installation failed'}
if (!(Test-Path .\sing-box.exe)) {
  $package='sing-box-1.14.9-windows-amd64'
  curl.exe -fsSL "https://github.com/SagerNet/sing-box/releases/download/v1.14.9/$package.zip" -o core.zip
  if ((Get-FileHash core.zip).Hash -ne '51fe912f6b357aca1863a747e9e521603c922fdc1557eecbef5f1271186c76f1') {throw 'Archive checksum failed'}
  tar.exe -xf core.zip "$package/sing-box.exe"
  Copy-Item "$package/sing-box.exe" .
}
