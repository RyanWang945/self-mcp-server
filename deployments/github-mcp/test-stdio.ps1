$ErrorActionPreference = "Stop"

$image = "docker.xuanyuan.run/mcp/github:latest"

$messages = @(
  @{
    jsonrpc = "2.0"
    id = 1
    method = "initialize"
    params = @{
      protocolVersion = "2024-11-05"
      capabilities = @{}
      clientInfo = @{
        name = "self-mcp-server-local-test"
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
  }
)

$inputLines = $messages |
  ForEach-Object { $_ | ConvertTo-Json -Depth 20 -Compress }

$inputLines | docker run --rm -i `
  --env GITHUB_PERSONAL_ACCESS_TOKEN `
  $image

