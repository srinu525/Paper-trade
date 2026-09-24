# Test webhook with the new API key
$apiKey = "sk_WUGB57aBkTND0NDPjPLezeTc5jPslpLYYu9VbGDTmdU"
$url = "http://13.236.181.218/api/webhook/tradingview"

Write-Host "Testing webhook with symbol..." -ForegroundColor Cyan
$body1 = @{
    api_key = $apiKey
    action = "BUY"
    symbol = "64856"
} | ConvertTo-Json

try {
    $response1 = Invoke-RestMethod -Uri $url -Method POST -ContentType "application/json" -Body $body1
    Write-Host "Success with symbol:" -ForegroundColor Green
    $response1 | ConvertTo-Json
} catch {
    Write-Host "Error with symbol:" -ForegroundColor Red
    Write-Host $_.Exception.Message
}

Write-Host "`n---`n"

Write-Host "Testing webhook without symbol (using last order)..." -ForegroundColor Cyan
$body2 = @{
    api_key = $apiKey
    action = "BUY"
} | ConvertTo-Json

try {
    $response2 = Invoke-RestMethod -Uri $url -Method POST -ContentType "application/json" -Body $body2
    Write-Host "Success without symbol:" -ForegroundColor Green
    $response2 | ConvertTo-Json
} catch {
    Write-Host "Error without symbol:" -ForegroundColor Red
    Write-Host $_.Exception.Message
}
