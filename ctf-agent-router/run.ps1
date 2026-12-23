param(
    [Parameter(Position=0, Mandatory=$true)]
    [ValidateSet('setup','train','predict','evaluate','cv')]
    [string]$Command,
    [string]$InputCsv = '.\data\prediction_input_template.csv',
    [string]$OutputCsv = '.\reports\predictions.csv',
    [int]$TopK = 3
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
Set-Location $Root
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

if ($Command -eq 'setup') {
    if (-not (Test-Path $VenvPython)) {
        python -m venv (Join-Path $Root '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
    }
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw 'Could not update pip.' }
    & $VenvPython -m pip install -r (Join-Path $Root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    Write-Host 'Setup complete. Try: powershell -ExecutionPolicy Bypass -File .\run.ps1 train'
    exit 0
}

if (Test-Path $VenvPython) { $Python = $VenvPython } else { $Python = (Get-Command python -ErrorAction Stop).Source }

switch ($Command) {
    'train' {
        & $Python (Join-Path $Root 'train_tool_router.py')
        if ($LASTEXITCODE -ne 0) { throw 'Training failed.' }
    }
    'predict' {
        $ResolvedInput = (Resolve-Path -LiteralPath $InputCsv -ErrorAction Stop).Path
        if ([IO.Path]::IsPathRooted($OutputCsv)) { $ResolvedOutput = $OutputCsv } else { $ResolvedOutput = Join-Path $Root $OutputCsv }
        & $Python (Join-Path $Root 'predict_csv.py') --input $ResolvedInput --output $ResolvedOutput --top-k $TopK
        if ($LASTEXITCODE -ne 0) { throw 'CSV prediction failed.' }
    }
    'evaluate' {
        if (-not (Test-Path (Join-Path $Root 'models\tool_router.joblib'))) { throw 'Train first: powershell -ExecutionPolicy Bypass -File .\run.ps1 train' }
        & $Python (Join-Path $Root 'evaluate_heldout_categories.py')
        if ($LASTEXITCODE -ne 0) { throw 'Held-out model comparison failed.' }
        & $Python (Join-Path $Root 'evaluate_unseen_challenges.py')
        if ($LASTEXITCODE -ne 0) { throw 'Held-out category evaluation failed.' }
        & $Python (Join-Path $Root 'evaluate_unseen_tool_test.py')
        if ($LASTEXITCODE -ne 0) { throw 'Held-out tool-family evaluation failed.' }
    }
    'cv' {
        & $Python (Join-Path $Root 'evaluate_category_models.py')
        if ($LASTEXITCODE -ne 0) { throw 'Category cross-validation failed.' }
        & $Python (Join-Path $Root 'evaluate_tool_router.py')
        if ($LASTEXITCODE -ne 0) { throw 'Tool-family cross-validation failed.' }
    }
}

