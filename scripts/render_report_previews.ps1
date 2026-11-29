param([Parameter(Mandatory)][string]$Deck, [Parameter(Mandatory)][string]$OutputDir)
$ErrorActionPreference = 'Stop'
$application = New-Object -ComObject PowerPoint.Application
$presentation = $null
try {
  $presentation = $application.Presentations.Open($Deck, -1, 0, 0)
  foreach ($num in 1..$presentation.Slides.Count) {
    $target = Join-Path $OutputDir ('slide-{0:D2}.png' -f $num)
    $presentation.Slides.Item($num).Export($target, 'PNG', 1280, 720)
  }
} finally {
  if ($null -ne $presentation) {
    $presentation.Close()
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($presentation)
  }
  [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($application)
}
