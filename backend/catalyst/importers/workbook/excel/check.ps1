# Checks a workbook in Excel itself: opens it in a hidden Excel of its own, works every formula out
# again, looks for Excel errors (#N/A, #SPILL!, ...) and for a repaired file, and saves it if asked.
# Run by ./check, which copies the files to Windows and back. Writes what it found as JSON.
param([Parameter(Mandatory)][string]$In, [string]$Out)

$ErrorActionPreference = 'Stop'
$found = [ordered]@{ ok = $true; problems = @() }
function Problem($text) { $found.ok = $false; $found.problems += $text }
function Seconds($since) { [math]::Round(((Get-Date) - $since).TotalSeconds, 2) }
# Waits (up to a minute) for any Excel started by a program, as this one is, to finish quitting: one
# still quitting from a check just before can break this one (Excel takes a few seconds to quit). An
# Excel opened by a person isn't started this way, so isn't waited for.
function WaitForOtherExcels {
  for ($i = 0; $i -lt 60; $i++) {
    $running = Get-CimInstance Win32_Process -Filter "Name='EXCEL.EXE'" | Where-Object { $_.CommandLine -match '/automation' }
    if (-not $running) { return }
    Start-Sleep -Seconds 1
  }
}

WaitForOtherExcels

# When Excel is busy with something of its own, it refuses requests ("Call was rejected by callee").
# This tells Windows to try each again, every fifth of a second, for up to two minutes.
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("00000016-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IOleMessageFilter {
  [PreserveSig] int HandleInComingCall(int callType, IntPtr caller, int tickCount, IntPtr interfaceInfo);
  [PreserveSig] int RetryRejectedCall(IntPtr callee, int tickCount, int rejectType);
  [PreserveSig] int MessagePending(IntPtr callee, int tickCount, int pendingType);
}
public class RetryWhenBusy : IOleMessageFilter {
  [DllImport("Ole32.dll")] static extern int CoRegisterMessageFilter(IOleMessageFilter filter, out IOleMessageFilter old);
  public static void Start() { IOleMessageFilter old; CoRegisterMessageFilter(new RetryWhenBusy(), out old); }
  public static void Stop() { IOleMessageFilter old; CoRegisterMessageFilter(null, out old); }
  public int HandleInComingCall(int callType, IntPtr caller, int tickCount, IntPtr interfaceInfo) { return 0; }
  public int RetryRejectedCall(IntPtr callee, int tickCount, int rejectType) { return rejectType == 2 && tickCount < 120000 ? 200 : -1; }
  public int MessagePending(IntPtr callee, int tickCount, int pendingType) { return 2; }
}
"@
[RetryWhenBusy]::Start()

$excel = New-Object -ComObject Excel.Application
try {
  $excel.Visible = $false
  $excel.DisplayAlerts = $false
  $excel.AskToUpdateLinks = $false
  $excel.EnableEvents = $false
  $found.excel = "$($excel.Version) build $($excel.Build)"

  $start = Get-Date
  try {
    $book = $excel.Workbooks.Open($In, 0, $false)
  } catch {
    Problem "Excel couldn't open it (it would have said the file needs repairing): $($_.Exception.Message)"
    throw
  }
  $found.open_seconds = Seconds $start
  # A file Excel had to repair opens as "name [Repaired]" (with no message, as alerts are off).
  $found.window = $excel.ActiveWindow.Caption
  if ($found.window -match 'Repaired') { Problem "Excel repaired the file as it opened it: $($found.window)" }

  $start = Get-Date
  $excel.CalculateFull()
  $found.calc_seconds = Seconds $start

  $found.names = [ordered]@{}
  foreach ($name in $book.Names) {
    try { $found.names[$name.Name] = $name.RefersToRange.Text } catch { $found.names[$name.Name] = $name.RefersTo }
  }

  $found.sheets = @()
  foreach ($sheet in $book.Worksheets) {
    $used = $sheet.UsedRange
    $s = [ordered]@{ name = $sheet.Name; used = $used.Address($false, $false); tables = @(); formula_count = 0; formulas = @() }
    foreach ($table in $sheet.ListObjects) { $s.tables += "$($table.Name) $($table.Range.Address($false, $false))" }
    $s.errors = [int]$sheet.Evaluate("SUMPRODUCT(--ISERROR($($used.Address())))")  # on this sheet, whichever is active
    if ($s.errors -gt 0) {
      $s.error_cells = @()
      $values = $used.Value2
      :rows for ($r = 1; $r -le $values.GetLength(0); $r++) {
        for ($c = 1; $c -le $values.GetLength(1); $c++) {
          if ($values[$r, $c] -is [int]) {
            $cell = $used.Cells($r, $c)
            $s.error_cells += "$($cell.Address($false, $false)) $($cell.Text)"
            if ($s.error_cells.Count -ge 10) { break rows }
          }
        }
      }
      Problem "$($sheet.Name) has $($s.errors) cell(s) showing an Excel error, e.g. $($s.error_cells[0])"
    }
    try {
      $cells = $used.SpecialCells(-4123)  # the cells with formulas
      $s.formula_count = $cells.Count
      foreach ($cell in $cells) {
        $line = "$($cell.Address($false, $false)) $($cell.Formula2)"
        if ($cell.HasSpill) { $line += "  (spills over $($cell.SpillingToRange.Address($false, $false)))" }
        $s.formulas += $line
        if ($s.formulas.Count -ge 12) { break }
      }
    } catch {}  # no formulas
    $found.sheets += $s
  }

  if ($Out) {
    $start = Get-Date
    $book.SaveAs($Out, 51)  # 51: an Excel workbook (.xlsx)
    $found.save_seconds = Seconds $start
  }
  $book.Close($false)
} catch {
  if ($found.ok) { Problem "$($_.Exception.Message) (check.ps1, line $($_.InvocationInfo.ScriptLineNumber))" }
} finally {
  $excel.Quit()
  [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
  # Excel only quits once nothing here refers to it any more.
  Remove-Variable -Name book, sheet, used, table, cells, cell, name -ErrorAction SilentlyContinue
  [GC]::Collect()
  [GC]::WaitForPendingFinalizers()
  [RetryWhenBusy]::Stop()
}
$found | ConvertTo-Json -Depth 5
if (-not $found.ok) { exit 1 }
