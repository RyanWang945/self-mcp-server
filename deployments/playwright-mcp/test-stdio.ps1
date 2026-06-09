$ErrorActionPreference = "Stop"

$image = "docker.xuanyuan.run/mcp/playwright:latest"
$query = "model context protocol"
$searchUrl = "https://www.google.com/search?q=$([uri]::EscapeDataString($query))"

$messages = @(
  @{
    jsonrpc = "2.0"
    id = 1
    method = "initialize"
    params = @{
      protocolVersion = "2024-11-05"
      capabilities = @{}
      clientInfo = @{
        name = "self-mcp-server-playwright-local-test"
        version = "0.1.0"
      }
    }
  },
  @{
    jsonrpc = "2.0"
    method = "notifications/initialized"
    params = @{}
  },
  @{
    jsonrpc = "2.0"
    id = 2
    method = "tools/list"
    params = @{}
  },
  @{
    jsonrpc = "2.0"
    id = 3
    method = "tools/call"
    params = @{
      name = "browser_navigate"
      arguments = @{
        url = $searchUrl
      }
    }
  },
  @{
    jsonrpc = "2.0"
    id = 4
    method = "tools/call"
    params = @{
      name = "browser_evaluate"
      arguments = @{
        function = "() => ({ title: document.title, url: location.href, text: document.body.innerText.slice(0, 1000) })"
      }
    }
  }
)

$inputLines = $messages |
  ForEach-Object { $_ | ConvertTo-Json -Depth 20 -Compress }

$inputLines | docker run --rm -i `
  $image `
  --headless `
  --no-sandbox
