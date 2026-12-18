<#
 bilan_local.ps1 (v2) — controle et mesures du projet avec LM Studio, 100 % en local. A copier dans D:\Mujam-OCR.
 Usage :   .\bilan_local.ps1 <etape> [-Profil <nom>] [-Pages "<pages>"]

   controle    tests + lint + validation (= .\run.ps1 release) ; ~5 min ; sans modele
   analyser    --analyser sur chaque PDF de la racine : disposition des pages ; sans modele ; ~1 min
   charger     demarre le serveur LM Studio et charge google/gemma-4-12b-qat (contexte 16384, 1 requete a la fois)
   essai       lit quelques pages de chaque livre avec son profil (ou d'UN seul : -Profil, pages au choix : -Pages)
   resume      pour chaque sortie_essai_* : lignes, genres, et POURQUOI les lignes sont « a verifier » (sans modele)
   comparer    gemma + qwen3-vl-8b + olmocr-2-7b, MEME session : autotest (Geoffroy) + cibles (Abdur)
   benchmark   arabe sur zones recadrees, 3 modeles (accord entre lecteurs, vote majoritaire)
   statut      avancement des extractions
   tout        controle + analyser + charger + essai + resume + comparer

 Rien n'est versionne par ce script. Les PDF ne doivent jamais etre commites.
#>
param([Parameter(Position = 0)][string]$Etape = "aide",
      [string]$Modele = "google/gemma-4-12b-qat",
      [string]$Url = "http://localhost:1234",
      [string]$Profil = "",
      [string]$Pages = "")

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = "1"

# Pages d'essai par livre (pages PDF a l'interieur de la plage du profil). "auto:<racine du fichier d'analyse>:<page de depart>" = les 2 premieres pages non vides
# a partir de la page de depart, d'apres analyse\<racine>_analyse.json (lance d'abord « analyser »).
$PagesEssai = @{
    "geoffroy_livre_des_prenoms_arabes"       = "55-57"
    "abdur_rahman_dictionary_of_muslim_names" = "8-9"
    "hakim_dictionary_of_muslim_names"        = "25-26"
    "haddadou_prenoms_amazighs"               = "30-31"
    "hareeri_dictionary_of_islamic_names"     = "70,130-131,200"
    "penoncourt_dictionnaire_des_prenoms"     = "30-31"
    "treasury_of_muslim_names"                = "20-21"
    "usmani_islamic_names"                    = "auto:islamicnamesbyshaykhimaranashrafusmani:60"
}

function Titre([string]$t) { Write-Host ""; Write-Host "=== $t ===" -ForegroundColor Cyan }

function Trouver-Lms {
    $c = Get-Command lms -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $p = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
    if (Test-Path -LiteralPath $p) { return $p }
    return $null
}

function Resoudre-Pages([string]$spec) {
    if ($spec -notlike "auto:*") { return $spec }
    $morceaux = $spec.Split(":")
    $f = "analyse\$($morceaux[1])_analyse.json"
    $depuis = [int]$morceaux[2]
    if (-not (Test-Path -LiteralPath $f)) { return "$depuis-$($depuis + 1)" }
    $an = Get-Content -LiteralPath $f -Raw -Encoding UTF8 | ConvertFrom-Json
    $lab = @($an.par_page)
    $res = @()
    for ($i = $depuis; ($i -le $lab.Count) -and ($res.Count -lt 2); $i++) { if ($lab[$i - 1] -ne "vide") { $res += $i } }
    if ($res.Count -eq 0) { return "$depuis-$($depuis + 1)" }
    return ($res -join ",")
}

function Etape-Controle {
    Titre "controle : lint + validation + tests (run.ps1 release)"
    & .\run.ps1 release
    if ($LASTEXITCODE -ne 0) { Write-Host "ECHEC du controle : ne commite rien." -ForegroundColor Red; return $false }
    return $true
}

function Etape-Charger {
    Titre "charger : $Modele"
    $lms = Trouver-Lms
    if (-not $lms) { Write-Host "lms introuvable : ouvre LM Studio une fois, ou ajoute C:\Users\<toi>\.lmstudio\bin au PATH." -ForegroundColor Red; return $false }
    & $lms server start
    & $lms unload --all
    & $lms load $Modele --context-length 16384 --parallel 1 --gpu max --identifier $Modele -y
    if ($LASTEXITCODE -ne 0) { Write-Host "Chargement impossible (memoire ? modele absent ?)." -ForegroundColor Red; return $false }
    & $lms ps
    return $true
}

function Etape-Analyser {
    Titre "analyser : disposition des pages de chaque PDF (aucun modele)"
    $pdfs = Get-ChildItem -LiteralPath "." -Filter "*.pdf" -File
    if (-not $pdfs) { Write-Host "Aucun PDF a la racine." -ForegroundColor Yellow; return }
    foreach ($f in $pdfs) {
        Write-Host ""; Write-Host ">>> $($f.Name)" -ForegroundColor Green
        python extraire_prenoms_llm.py $f.FullName --analyser
    }
    Write-Host ""; Write-Host "Resultats : dossier analyse\ (brouillons de profil : analyse\brouillon_*.json)."
}

function Etape-Essai {
    Titre "essai : quelques pages de chaque livre avec son profil ($Modele)"
    $noms = @($PagesEssai.Keys | Sort-Object)
    if ($Profil) { $noms = @($Profil) }
    $resume = @()
    foreach ($nom in $noms) {
        $spec = $Pages
        if (-not $spec) { $spec = $PagesEssai[$nom] }
        if (-not $spec) { Write-Host "Pas de pages d'essai pour $nom : donne -Pages." -ForegroundColor Yellow; continue }
        $pages = Resoudre-Pages $spec
        $sortie = "sortie_essai_$nom"
        Write-Host ""; Write-Host ">>> $nom  (pages $pages)" -ForegroundColor Green
        # sans PDF en argument : un profil explicite retrouve lui-meme son PDF a la racine
        python extraire_prenoms_llm.py --cli --profil $nom --url $Url --modele $Modele --sortie $sortie --pages $pages --essais 3 --reflexion non
        $resume += [pscustomobject]@{ Profil = $nom; Pages = $pages; Code = $LASTEXITCODE; Sortie = $sortie }
    }
    Titre "resume des essais"
    $resume | Format-Table -AutoSize
    Write-Host "Code 0 = lecture faite. Pour comprendre les lignes « a verifier » :  .\bilan_local.ps1 resume"
}

function Etape-Resume {
    Titre "resume : lignes, genres et raisons des « a verifier » (sans modele)"
    $dossiers = @(Get-ChildItem -LiteralPath "." -Directory -Filter "sortie_essai_*")
    if ($Profil) { $dossiers = @($dossiers | Where-Object { $_.Name -eq "sortie_essai_$Profil" }) }
    if (-not $dossiers) { Write-Host "Aucun dossier sortie_essai_* : lance d'abord « essai »." -ForegroundColor Yellow; return }
    foreach ($d in $dossiers) {
        $csv = Join-Path $d.FullName "prenoms_arabes.csv"
        if (-not (Test-Path -LiteralPath $csv)) { Write-Host ">>> $($d.Name) : pas de prenoms_arabes.csv" -ForegroundColor Yellow; continue }
        $rows = @(Import-Csv -LiteralPath $csv -Encoding UTF8)
        $sansArabe = @($rows | Where-Object { -not $_.'prénom_arab_diacritiques' }).Count
        Write-Host ""; Write-Host ">>> $($d.Name) : $($rows.Count) lignes, $sansArabe sans arabe" -ForegroundColor Green
        $rows | Group-Object genre | Sort-Object Count -Descending | ForEach-Object { Write-Host ("    genre [{0}] : {1}" -f $_.Name, $_.Count) }
        $raisons = @($rows | ForEach-Object { $_.'à_vérifier' -split ";" } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($raisons.Count -eq 0) { Write-Host "    aucun drapeau" }
        $raisons | Group-Object | Sort-Object Count -Descending | ForEach-Object { Write-Host ("    drapeau : {0} x {1}" -f $_.Count, $_.Name) }
        $rows | Select-Object -First 3 | ForEach-Object { Write-Host ("    ex. : {0}  |  {1}  |  {2}" -f $_.'prénom_fr', $_.'prénom_arab_diacritiques', $_.genre) }
    }
}

function Etape-Comparer {
    Titre "comparer : 3 modeles dans la meme session"
    $geo = Get-ChildItem -LiteralPath "." -Filter "lelivredesprenom0000geof*.pdf" -File | Select-Object -First 1
    $cache = "sortie_abdur_rahman_dictionary_of_muslim_names"
    $modeles = "google/gemma-4-12b-qat,qwen/qwen3-vl-8b,allenai/olmocr-2-7b"
    if ($geo -and (Test-Path -LiteralPath (Join-Path $cache "cache"))) {
        python comparer_modeles.py $geo.FullName --modeles $modeles --taches "autotest,cibles" --cache $cache --delai-chargement 1800
    } elseif ($geo) {
        Write-Host "Cache Abdur ($cache) absent : autotest seul." -ForegroundColor Yellow
        python comparer_modeles.py $geo.FullName --modeles $modeles --taches autotest --delai-chargement 1800
    } else {
        Write-Host "PDF de Geoffroy absent de la racine : rien a comparer." -ForegroundColor Yellow
    }
    Write-Host ""; Write-Host "Rapport : comparaison\comparaison_modeles.md"
}

function Etape-Benchmark {
    Titre "benchmark : lecture de l'arabe sur zones recadrees (echantillon 1/2)"
    python benchmark_arabe.py --sans-installation --echantillon 2 --candidats "lm:google/gemma-4-12b-qat" "lm:qwen/qwen3-vl-8b" "lm:allenai/olmocr-2-7b"
}

switch ($Etape) {
    "controle"  { [void](Etape-Controle) }
    "charger"   { [void](Etape-Charger) }
    "analyser"  { Etape-Analyser }
    "essai"     { Etape-Essai }
    "resume"    { Etape-Resume }
    "comparer"  { Etape-Comparer }
    "benchmark" { Etape-Benchmark }
    "statut"    { python extraire_prenoms_llm.py --statut }
    "tout" {
        if (-not (Etape-Controle)) { break }
        Etape-Analyser
        if (-not (Etape-Charger)) { break }
        Etape-Essai
        Etape-Resume
        Etape-Comparer
    }
    default { Get-Help -Detailed $PSCommandPath | Out-Host }
}
