<#
 Raccourcis du projet (PowerShell). Usage : .\run.ps1 <commande>
   test        tous les tests (PDF_LIVRE détecté automatiquement s'il est à la racine)
   rapide      seulement le groupe de tests rapides (python -m unittest ...)
   lint        ruff
   valider     contrat de données, profils, version
   caches      liste les dossiers sortie* et le nombre de fichiers de leur dossier cache
   suivi       historique + porte de qualité sur comparaison\comparaison_modeles.json
   release     contrôles avant d'étiqueter : lint + valider (avec la version du code) + tests
   docker      construit l'image mujam-ocr:local
   aide        cette aide
#>
param([Parameter(Position = 0)][string]$Commande = "aide")

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = "1"

$groupe = @("test_schema_sortie", "test_profils", "test_revue_manuelle", "test_comparer_modeles", "test_francais", "test_profil_choix",
            "test_benchmark_arabe", "test_passe_arabe", "test_verif_anglais", "test_pdf_introuvable", "test_controle_pdf", "test_json_repare", "test_analyse_pdf", "test_devops", "test_v5110")

function Executer([string]$Libelle, [scriptblock]$Bloc) {
    Write-Host "`n=== $Libelle ===" -ForegroundColor Cyan
    & $Bloc
    if ($LASTEXITCODE -ne 0) { throw "$Libelle : échec (code $LASTEXITCODE)" }
}

function Trouver-Livre {
    if ($env:PDF_LIVRE -and (Test-Path -LiteralPath $env:PDF_LIVRE)) { return }
    $f = Get-ChildItem -LiteralPath . -Filter "lelivredesprenom0000geof*.pdf" -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($f) { $env:PDF_LIVRE = $f.FullName; Write-Host "PDF_LIVRE = $($f.FullName)" }
    else { Write-Host "PDF de Geoffroy introuvable à la racine : les tests qui en dépendent seront IGNORÉS (ils ne prouvent donc rien)." -ForegroundColor Yellow }
}

switch ($Commande) {
    "rapide"  { Executer "tests rapides" { python -m unittest @groupe } }
    "lint"    { Executer "ruff" { python -m ruff check . } }
    "valider" { Executer "validation du projet" { python ci/valider_projet.py } }
    "caches" {
        Get-ChildItem -Directory -Filter "sortie*" | ForEach-Object {
            $n = @(Get-ChildItem (Join-Path $_.FullName "cache") -File -ErrorAction SilentlyContinue).Count
            "$($_.Name) : $n fichier(s) dans cache"
        }
    }
    "suivi"   { Executer "suivi des modèles" { python mlops/suivi_modeles.py comparaison/comparaison_modeles.json } }
    "test" {
        Trouver-Livre
        Executer "tests rapides" { python -m unittest @groupe }
        Executer "tests du moteur" { python test_extraire_prenoms_llm.py }
        Executer "tests de l'interface" { python test_prenoms_tui.py }
    }
    "release" {
        $v = (python ci/valider_projet.py --version-code).Trim()
        Executer "lint" { python -m ruff check . }
        Executer "validation (version $v)" { python ci/valider_projet.py --release "v$v" }
        Trouver-Livre
        Executer "tests rapides" { python -m unittest @groupe }
        Executer "tests du moteur" { python test_extraire_prenoms_llm.py }
        Executer "tests de l'interface" { python test_prenoms_tui.py }
        Write-Host "`nPrêt : git add -A ; git commit -m `"v$v : ...`" ; git push ; git tag v$v ; git push origin v$v" -ForegroundColor Green
    }
    "docker"  { Executer "docker build" { docker build -t mujam-ocr:local . } }
    default   { Get-Content -LiteralPath $PSCommandPath -TotalCount 12 }
}
