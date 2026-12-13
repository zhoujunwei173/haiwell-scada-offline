<#
.SYNOPSIS
Decrypt or encrypt a Haiwell Scada .hwdev project.

.DESCRIPTION
Copies every table, index, view and trigger between a plain SQLite database
and a SQLCipher container using the vendor System.Data.SQLite provider.

This script must run under 32-bit Windows PowerShell because the Haiwell
provider is x86. If launched from 64-bit PowerShell, it relaunches itself.

.PARAMETER Mode
dec = encrypted input -> plain SQLite output
enc = plain SQLite input -> encrypted .hwdev output

.PARAMETER InPath
Source project or SQLite database.

.PARAMETER OutPath
Destination file. An existing file is overwritten.

.PARAMETER Password
Optional SQLCipher password. Defaults to the verified Haiwell key.

.PARAMETER ProviderPath
Optional path to System.Data.SQLite.dll.
#>
param(
  [Parameter(Mandatory=$true)][ValidateSet("dec","enc")][string]$Mode,
  [Parameter(Mandatory=$true)][string]$InPath,
  [Parameter(Mandatory=$true)][string]$OutPath,
  [string]$Password = '$HW@gZ25dzv*u0.nT$bhBl5!eFbS',
  [string]$ProviderPath = ""
)

$ErrorActionPreference = "Stop"

$is64 = [Environment]::Is64BitProcess
if ($is64) {
  $x86 = Join-Path $env:WINDIR "SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
  if (-not (Test-Path -LiteralPath $x86)) {
    throw "32-bit PowerShell not found: $x86"
  }
  $argList = @(
    "-NoProfile", "-ExecutionPolicy", "Bypass",
    "-File", "`"$PSCommandPath`"",
    "-Mode", $Mode,
    "-InPath", "`"$InPath`"",
    "-OutPath", "`"$OutPath`"",
    "-Password", "`"$Password`""
  )
  if ($ProviderPath) {
    $argList += @("-ProviderPath", "`"$ProviderPath`"")
  }
  & $x86 @argList
  exit $LASTEXITCODE
}

function Resolve-Provider([string]$explicit) {
  $filename = if ($explicit) { $explicit } else { $env:HAIWELL_SQLITE_DLL }
  if ($filename -notmatch '^[A-Za-z]:[\\/]' -or
      [IO.Path]::GetFileName($filename) -ine 'System.Data.SQLite.dll' -or
      !(Test-Path -LiteralPath $filename -PathType Leaf)) {
    throw 'A local Haiwell System.Data.SQLite.dll path is required.'
  }
  return (Resolve-Path -LiteralPath $filename).ProviderPath
}

$dll = Resolve-Provider $ProviderPath
Add-Type -Path $dll

function New-Conn([string]$path, [bool]$encrypted) {
  $cs = if ($encrypted) {
    "Data Source=$path;Version=3;Password=$Password;Pooling=False;"
  } else {
    "Data Source=$path;Version=3;Pooling=False;"
  }
  $c = New-Object System.Data.SQLite.SQLiteConnection($cs)
  $c.Open()
  return $c
}

function New-Cmd($conn, [string]$sql) {
  $c = $conn.CreateCommand()
  $c.CommandText = $sql
  return $c
}

function Exec($conn, [string]$sql) {
  $c = New-Cmd $conn $sql
  try { $null = $c.ExecuteNonQuery() } finally { $c.Dispose() }
}

function Read-Rows($conn, [string]$sql) {
  $c = New-Cmd $conn $sql
  $r = $null
  try {
    $r = $c.ExecuteReader()
    $out = New-Object System.Collections.ArrayList
    while ($r.Read()) {
      $row = New-Object object[] $r.FieldCount
      for ($i = 0; $i -lt $r.FieldCount; $i++) {
        if ($r.IsDBNull($i)) { $row[$i] = [DBNull]::Value }
        else { $row[$i] = $r.GetValue($i) }
      }
      [void]$out.Add($row)
    }
    return ,$out
  } finally {
    if ($r) { $r.Close() }
    $c.Dispose()
  }
}

function Quote-Ident([string]$name) {
  return '"' + $name.Replace('"', '""') + '"'
}

$InPath = (Resolve-Path -LiteralPath $InPath).Path
if (-not (Test-Path -LiteralPath $InPath -PathType Leaf)) {
  throw "Input is not a file: $InPath"
}
$outDir = Split-Path -Parent $OutPath
if ($outDir -and -not (Test-Path -LiteralPath $outDir)) {
  New-Item -ItemType Directory -Path $outDir | Out-Null
}
if (Test-Path -LiteralPath $OutPath) {
  Remove-Item -LiteralPath $OutPath -Force
}

$srcEnc = ($Mode -eq "dec")
$dstEnc = ($Mode -eq "enc")

$src = $null
$dst = $null
try {
  $src = New-Conn $InPath $srcEnc
  $dst = New-Conn $OutPath $dstEnc

  $sqlTables = "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL ORDER BY name"
  $tables = Read-Rows $src $sqlTables
  $okT = 0
  $failT = 0
  foreach ($row in $tables) {
    $name = [string]$row[0]
    $ddl = [string]$row[1]
    try {
      Exec $dst $ddl
      $cols = Read-Rows $src ("PRAGMA table_info(" + (Quote-Ident $name) + ")")
      $colNames = @($cols | ForEach-Object { [string]$_[1] })
      if ($colNames.Count -eq 0) { throw "table has no columns" }
      $colList = ($colNames | ForEach-Object { Quote-Ident $_ }) -join ","
      $placeholders = (1..$colNames.Count | ForEach-Object { "?" }) -join ","
      $select = "SELECT $colList FROM " + (Quote-Ident $name)
      $data = Read-Rows $src $select
      if ($data.Count -gt 0) {
        $tx = $dst.BeginTransaction()
        try {
          $insert = $dst.CreateCommand()
          $insert.Transaction = $tx
          $insert.CommandText = "INSERT INTO " + (Quote-Ident $name) + " ($colList) VALUES ($placeholders)"
          foreach ($cn in $colNames) {
            [void]$insert.Parameters.Add((New-Object System.Data.SQLite.SQLiteParameter($cn)))
          }
          foreach ($r in $data) {
            for ($i = 0; $i -lt $colNames.Count; $i++) {
              $insert.Parameters[$i].Value = $r[$i]
            }
            $null = $insert.ExecuteNonQuery()
          }
          $insert.Dispose()
          $tx.Commit()
        } catch {
          try { $tx.Rollback() } catch { }
          throw
        }
      }
      $okT++
    } catch {
      $failT++
      Write-Output ("TABLE-FAIL " + $name + " :: " + $_.Exception.Message)
    }
  }

  $sqlObjects = "SELECT type, name, sql FROM sqlite_master WHERE type IN ('index','view','trigger') AND sql IS NOT NULL ORDER BY CASE type WHEN 'index' THEN 0 WHEN 'view' THEN 1 ELSE 2 END, name"
  $objs = Read-Rows $src $sqlObjects
  $okO = 0
  $failO = 0
  foreach ($row in $objs) {
    try {
      Exec $dst ([string]$row[2])
      $okO++
    } catch {
      $failO++
      Write-Output ("OBJ-FAIL " + [string]$row[1] + " :: " + $_.Exception.Message)
    }
  }

  $src.Close(); $src = $null
  $dst.Close(); $dst = $null
  [System.Data.SQLite.SQLiteConnection]::ClearAllPools()

  $info = Get-Item -LiteralPath $OutPath
  $fs = [IO.File]::OpenRead($OutPath)
  try {
    $buf = New-Object byte[] 16
    $n = $fs.Read($buf, 0, 16)
  } finally { $fs.Close() }
  $head = (($buf[0..($n - 1)]) | ForEach-Object { $_.ToString("X2") }) -join ""

  Write-Output ("DONE mode=$Mode tables_ok=$okT tables_fail=$failT " + "objects_ok=$okO objects_fail=$failO size=" + $info.Length + " head=" + $head)

  if ($failT -ne 0 -or $failO -ne 0) { exit 2 }
  exit 0
} finally {
  if ($src) { try { $src.Close() } catch { } }
  if ($dst) { try { $dst.Close() } catch { } }
  [System.Data.SQLite.SQLiteConnection]::ClearAllPools()
}
