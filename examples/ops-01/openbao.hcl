ui           = true
disable_mlock = true
api_addr     = "https://vault.example.internal"
cluster_addr = "https://openbao:8201"

storage "raft" {
  path    = "/openbao/file"
  node_id = "ops-01"
}

# TLS terminates at Caddy on the dedicated vault bridge.
listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = true
}
