Write-Host "=== 1. Formatting and Linter (Ruff) ===" -ForegroundColor Cyan
ruff format --check .
ruff check .

Write-Host "
=== 2. Type Checking (Mypy) ===" -ForegroundColor Cyan
mypy ui controllers core data main.py

Write-Host "
=== 3. Architecture & Layer Contracts (Import Linter) ===" -ForegroundColor Cyan
lint-imports

Write-Host "
=== 4. Cognitive Complexity (Complexipy) ===" -ForegroundColor Cyan
complexipy ui controllers core data --max-complexity-allowed 15

Write-Host "
=== 5. Dead Code Detection (Vulture) ===" -ForegroundColor Cyan
vulture

Write-Host "
=== 6. Security Check (Bandit) ===" -ForegroundColor Cyan
bandit -r ui controllers core data -q

Write-Host "
=== 7. Tests & Coverage (Pytest) ===" -ForegroundColor Cyan
pytest --cov=core --cov=controllers --cov=data --cov-report=term-missing