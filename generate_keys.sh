#!/bin/bash
# Gera o par de chaves RSA usado para assinar (privada) e validar (pública) os JWTs.
# A chave privada NUNCA sai do auth-service. A chave pública é distribuída via /oauth/.well-known/jwks.json.
set -e
mkdir -p keys
openssl genrsa -out keys/private.pem 2048
openssl rsa -in keys/private.pem -pubout -out keys/public.pem
chmod 600 keys/private.pem
echo "Chaves geradas em ./keys (private.pem, public.pem)"
